from django import forms
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from audit.models import Eintrag, protokollieren
from konten.rechte import Rolle, nur_fuer
from verwaltung import aktualisierung as updater
from verwaltung.loeschlauf import abgelaufen
from verwaltung.models import Einstellungen
from verwaltung.sicherung import oeffentlicher_schluessel
from verwaltung.ueberwachung import uebersicht

GRUPPEN = {
    "Speicherfristen": ["register_frist_tage", "audit_frist_tage"],
    "Abfragen": ["max_treffer", "abfragen_pro_stunde"],
    "Anmeldung": [
        "faktor_pflicht",
        "passwort_laenge",
        "fehlversuche",
        "sperre_minuten",
        "sitzung_minuten",
    ],
    "Datensicherung": [
        "sicherung_aktiv",
        "sftp_host",
        "sftp_port",
        "sftp_benutzer",
        "sftp_ordner",
    ],
}


class EinstellungenFormular(forms.ModelForm):
    class Meta:
        model = Einstellungen
        fields = [f for felder in GRUPPEN.values() for f in felder]
        help_texts = {
            "register_frist_tage": "Gerechnet ab der Erfassung, gilt auch für bestehende Einträge.",
            "audit_frist_tage": "Mindestens 30 Tage.",
            "max_treffer": "Bei mehr Treffern zeigt die Abfrage keinen einzigen.",
            "sicherung_aktiv": "Jede Nacht verschlüsselt auf dem Server, 14 Tage aufbewahrt.",
            "sftp_host": "Für eine zusätzliche Kopie auf einem anderen Server.",
        }

    def clean(self):
        daten = super().clean()
        if daten.get("sftp_host") and not daten.get("sftp_benutzer"):
            self.add_error("sftp_benutzer", "Für den SFTP-Server ist ein Benutzer nötig.")
        return daten

    def gruppen(self):
        return [(titel, [self[f] for f in felder]) for titel, felder in GRUPPEN.items()]


@nur_fuer(Rolle.ADMIN)
@require_http_methods(["GET", "HEAD", "POST"])
@transaction.atomic
def einstellungen(request):
    Einstellungen.laden()
    aktuell = Einstellungen.objects.select_for_update().get(id=1)
    alt = {f: getattr(aktuell, f) for f in EinstellungenFormular.Meta.fields}
    formular = EinstellungenFormular(request.POST or None, instance=aktuell)
    if request.method == "POST" and formular.is_valid():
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
                {"formular": formular, "betroffen": betroffen},
            )
        if geaendert:
            formular.save()
            protokollieren(Eintrag.Art.EINSTELLUNG, request.user, felder=geaendert)
            messages.success(request, "Die Einstellungen sind gespeichert.")
        return redirect("einstellungen")
    return render(
        request,
        "verwaltung/einstellungen.html",
        {
            "formular": formular,
            "zustand": uebersicht(),
            "fassung": updater.fassung(),
            "mail_dns": aktuell.mail_dns,
            "ssh_schluessel": oeffentlicher_schluessel(),
        },
    )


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
