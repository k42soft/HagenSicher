from typing import NamedTuple

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from audit.models import Eintrag, protokollieren
from konten.rechte import Rolle, nur_fuer, oeffentlich
from verwaltung import aktualisierung as updater
from verwaltung.loeschlauf import abgelaufen
from verwaltung.logo import HOECHSTENS_KB, dateiname
from verwaltung.models import Einstellungen, Logo
from verwaltung.sicherung import oeffentlicher_schluessel
from verwaltung.ueberwachung import uebersicht

FARBEN = ["farbe_primaer", "farbe_sekundaer", "farbe_akzent"]


class Bereich(NamedTuple):
    titel: str
    symbol: str
    text: str
    felder: list


# Je Bereich eine Kachel und eine Seite. Der Text zeigt die geltenden Werte.
BEREICHE = {
    "speicherfristen": Bereich(
        "Speicherfristen",
        "uhr",
        "Register {e.register_frist_tage} Tage, Audit {e.audit_frist_tage} Tage",
        ["register_frist_tage", "audit_frist_tage"],
    ),
    "abfragen": Bereich(
        "Abfragen",
        "suche",
        "Höchstens {e.max_treffer} Treffer, {e.abfragen_pro_stunde} Abfragen pro Stunde",
        ["max_treffer", "abfragen_pro_stunde"],
    ),
    "anmeldung": Bereich(
        "Anmeldung",
        "schloss",
        "Passwort ab {e.passwort_laenge} Zeichen, zweiter Faktor Pflicht für: {faktor}",
        ["faktor_pflicht", "passwort_laenge", "fehlversuche", "sperre_minuten", "sitzung_minuten"],
    ),
    "datensicherung": Bereich(
        "Datensicherung",
        "sicherung",
        "Tägliche Sicherung ist {sicherung}",
        ["sicherung_aktiv", "sftp_host", "sftp_port", "sftp_benutzer", "sftp_ordner"],
    ),
    "gestaltung": Bereich("Gestaltung", "gestaltung", "Farben und Logo der Organisation", FARBEN),
    "email": Bereich("DNS-Einträge für E-Mails", "email", "Zum Kopieren für deine Domain", []),
}


class EinstellungenFormular(forms.ModelForm):
    class Meta:
        model = Einstellungen
        fields = [f for b in BEREICHE.values() for f in b.felder]
        help_texts = {
            "register_frist_tage": "Gerechnet ab der Erfassung, gilt auch für bestehende Einträge.",
            "audit_frist_tage": "Mindestens 30 Tage.",
            "max_treffer": "Bei mehr Treffern zeigt die Abfrage keinen einzigen.",
            "sicherung_aktiv": "Jede Nacht verschlüsselt auf dem Server, 14 Tage aufbewahrt.",
            "sftp_host": "Für eine zusätzliche Kopie auf einem anderen Server.",
            "farbe_primaer": "Kopfzeile, Überschriften und Schaltflächen. Standard: #002D72",
            "farbe_sekundaer": "Links und Markierung des aktiven Feldes. Standard: #0072CE",
            "farbe_akzent": "Streifen und Hervorhebungen. Standard: #FFCD00",
        }
        # farbwahl.js stellt neben jedes dieser Felder eine Farbauswahl.
        widgets = {
            f: forms.TextInput(
                attrs={"data-farbe": True, "pattern": "#[0-9A-Fa-f]{6}", "spellcheck": "false"}
            )
            for f in FARBEN
        }

    def clean(self):
        daten = super().clean()
        if daten.get("sftp_host") and not daten.get("sftp_benutzer"):
            self.add_error("sftp_benutzer", "Für den SFTP-Server ist ein Benutzer nötig.")
        for f in FARBEN:
            if f in daten:
                daten[f] = daten[f].upper()
        return daten


@nur_fuer(Rolle.ADMIN)
@require_safe
def einstellungen(request):
    e = Einstellungen.laden()
    werte = {
        "e": e,
        "faktor": e.get_faktor_pflicht_display(),
        "sicherung": "eingeschaltet" if e.sicherung_aktiv else "ausgeschaltet",
    }
    kacheln = [
        {
            "adresse": reverse("einstellungen_bereich", args=[name]),
            "symbol": b.symbol,
            "titel": b.titel,
            "text": b.text.format(**werte),
        }
        for name, b in BEREICHE.items()
        if name != "email" or e.mail_dns
    ]
    fassung = updater.fassung()
    kacheln.append(
        {
            "adresse": reverse("aktualisierung"),
            "symbol": "aktualisierung",
            "titel": "Aktualisierung",
            "text": f"Fassung vom {timezone.localtime(fassung['zeitpunkt']):%d.%m.%Y}"
            if fassung
            else "Neueste Fassung von GitHub installieren",
        }
    )
    return render(
        request, "verwaltung/einstellungen.html", {"kacheln": kacheln, "zustand": uebersicht()}
    )


@nur_fuer(Rolle.ADMIN)
@require_http_methods(["GET", "HEAD", "POST"])
@transaction.atomic
def einstellungen_bereich(request, bereich):
    Einstellungen.laden()
    aktuell = Einstellungen.objects.select_for_update().get(id=1)
    if bereich not in BEREICHE or (bereich == "email" and not aktuell.mail_dns):
        raise Http404
    titel, felder = BEREICHE[bereich].titel, BEREICHE[bereich].felder
    formular = None
    if felder:
        alt = {f: getattr(aktuell, f) for f in felder}
        klasse = forms.modelform_factory(Einstellungen, EinstellungenFormular, fields=felder)
        formular = klasse(request.POST or None, instance=aktuell)
    if request.method == "POST" and formular and formular.is_valid():
        geaendert = {
            f: [alt[f], formular.cleaned_data[f]] for f in alt if alt[f] != formular.cleaned_data[f]
        }
        verkuerzt = any(
            f.endswith("_frist_tage") and neu < vorher for f, (vorher, neu) in geaendert.items()
        )
        if verkuerzt and "bestaetigt" not in request.POST:
            # is_valid hat die neuen Werte schon in das Objekt übernommen, aber nicht gespeichert.
            betroffen = {name: menge.count() for name, menge in abgelaufen(aktuell).items()}
            return render(
                request,
                "verwaltung/bestaetigen.html",
                {"formular": formular, "betroffen": betroffen, "bereich": bereich},
            )
        if geaendert:
            formular.save()
            protokollieren(Eintrag.Art.EINSTELLUNG, request.user, felder=geaendert)
            messages.success(request, "Die Einstellungen sind gespeichert.")
        return redirect("einstellungen_bereich", bereich)
    return render(
        request,
        "verwaltung/bereich.html",
        {
            "bereich": bereich,
            "titel": titel,
            "formular": formular,
            "logo_kb": HOECHSTENS_KB,
            "mail_dns": aktuell.mail_dns,
            "ssh_schluessel": oeffentlicher_schluessel(),
        },
    )


@nur_fuer(Rolle.ADMIN)
@require_POST
@transaction.atomic
def logo_aendern(request):
    """Eigenes Formular, weil die Rückfrage zu den Speicherfristen keine Datei behalten könnte."""
    Einstellungen.laden()
    aktuell = Einstellungen.objects.select_for_update().get(id=1)
    alt, neu = aktuell.logo, ""
    if "entfernen" not in request.POST:
        datei = request.FILES.get("logo")
        if not datei:
            messages.error(request, "Bitte wähle zuerst eine Datei aus.")
            return redirect("einstellungen_bereich", "gestaltung")
        try:
            # Ein Byte mehr als erlaubt genügt, um eine zu große Datei zu erkennen.
            inhalt = datei.read(HOECHSTENS_KB * 1024 + 1)
            neu = dateiname(inhalt)
        except ValidationError as fehler:
            messages.error(request, fehler.message)
            return redirect("einstellungen_bereich", "gestaltung")
    if neu != alt:
        Logo.objects.all().delete()
        if neu:
            Logo.objects.create(name=neu, inhalt=inhalt)
        aktuell.logo = neu
        aktuell.save(update_fields=["logo"])
        felder = {"logo": [alt or "keins", neu or "keins"]}
        protokollieren(Eintrag.Art.EINSTELLUNG, request.user, felder=felder)
    messages.success(request, "Das Logo ist gespeichert." if neu else "Das Logo ist entfernt.")
    return redirect("einstellungen_bereich", "gestaltung")


@oeffentlich
@require_safe
def logo(request, name):
    bild = get_object_or_404(Logo, name=name)
    art = "image/png" if name.endswith(".png") else "image/svg+xml"
    antwort = HttpResponse(bytes(bild.inhalt), content_type=art)
    antwort.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"
    )
    antwort.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    return antwort


@nur_fuer(Rolle.ADMIN)
@require_http_methods(["GET", "HEAD", "POST"])
def aktualisierung(request):
    stand = updater.stand() if settings.UPDATER else {}
    if request.method == "POST":
        aktion = request.POST.get("aktion")
        if settings.UPDATER and aktion in updater.AKTIONEN and stand.get("zustand") != "laeuft":
            if aktion == "starten":
                bisher = updater.fassung().get("kennung", "")[:7] or "unbekannt"
                protokollieren(Eintrag.Art.AKTUALISIERUNG, request.user, fassung=bisher)
            updater.beauftragen(aktion)
        return redirect("aktualisierung")
    return render(
        request,
        "verwaltung/aktualisierung.html",
        {"moeglich": settings.UPDATER, "fassung": updater.fassung(), "stand": stand},
    )
