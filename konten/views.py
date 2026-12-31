import time
from urllib.parse import quote, urlencode, urlsplit

import pyotp
import segno
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.hashers import make_password
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_decode
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from audit.models import Eintrag, protokollieren
from konten import formulare, nachrichten
from konten.ausscheiden import ausgeschiedene_loeschen, eigene_eintraege
from konten.models import Benutzer
from konten.rechte import ALLE_ROLLEN, Rolle, angemeldet, nur_fuer, oeffentlich
from verwaltung.models import Einstellungen
from verwaltung.ueberwachung import uebersicht

Art = Eintrag.Art
ANMELDEFEHLER = (
    "E-Mail oder Passwort stimmen nicht. Nach mehreren Fehlversuchen ist das Konto "
    "vorübergehend gesperrt."
)
KACHELN = {
    Rolle.BENUTZER: [
        ("abfrage", "suche", "Person abfragen", "Das Register gezielt durchsuchen"),
        ("erfassen", "erfassen", "Person erfassen", "Einen neuen Eintrag anlegen"),
    ],
    Rolle.AUDITOR: [("audit", "audit", "Audit", "Abfragen und Änderungen nachvollziehen")],
    Rolle.ADMIN: [
        ("benutzer_liste", "benutzer", "Benutzer", "Konten anlegen und verwalten"),
        ("einstellungen", "einstellungen", "Einstellungen", "Fristen, Sicherheit, Gestaltung"),
    ],
}
CODE_FRIST = 5 * 60

formular_seite = require_http_methods(["GET", "HEAD", "POST"])


@nur_fuer(*ALLE_ROLLEN)
@require_safe
def startseite(request):
    stoerung = request.user.rolle == Rolle.ADMIN and any(
        z.in_ordnung is False for z in uebersicht()
    )
    kacheln = [
        {
            "adresse": reverse(ziel),
            "symbol": symbol,
            "titel": titel,
            "text": text,
            "gestoert": stoerung and ziel == "einstellungen",
        }
        for ziel, symbol, titel, text in [
            *KACHELN[request.user.rolle],
            ("konto", "konto", "Dein Konto", "Passwort und zweiter Faktor"),
        ]
    ]
    return render(request, "konten/startseite.html", {"kacheln": kacheln})


# ------------------------------------------------------------------ Anmeldung


def gesperrt(benutzer):
    return benutzer.gesperrt_bis is not None and benutzer.gesperrt_bis > timezone.now()


def fehlversuch(benutzer):
    """Zählt einen Fehlversuch. Der Aufrufer hält die Zeile des Benutzers gesperrt."""
    einstellungen = Einstellungen.laden()
    benutzer.fehlversuche += 1
    protokollieren(Art.ANMELDUNG_FEHLER, benutzer)
    if benutzer.fehlversuche >= einstellungen.fehlversuche:
        benutzer.fehlversuche = 0
        benutzer.gesperrt_bis = timezone.now() + timezone.timedelta(
            minutes=einstellungen.sperre_minuten
        )
        protokollieren(Art.KONTO_GESPERRT, benutzer)
    benutzer.save(update_fields=["fehlversuche", "gesperrt_bis"])


def passwort_pruefen(email, passwort):
    """Liefert den Benutzer oder None. Rechnet immer gleich viel, auch ohne passendes Konto."""
    benutzer = Benutzer.objects.select_for_update().filter(email=email.lower()).first()
    if benutzer is None or not benutzer.has_usable_password():
        make_password(passwort)
        if benutzer is None:
            protokollieren(Art.ANMELDUNG_FEHLER)
        else:
            fehlversuch(benutzer)
        return None
    richtig = benutzer.check_password(passwort)
    if not benutzer.is_active or gesperrt(benutzer):
        protokollieren(Art.ANMELDUNG_FEHLER, benutzer)
        return None
    if not richtig:
        fehlversuch(benutzer)
        return None
    return benutzer


def anmeldung_abschliessen(request, benutzer, ziel):
    Benutzer.objects.filter(pk=benutzer.pk).update(fehlversuche=0, gesperrt_bis=None)
    login(request, benutzer)
    request.session["beginn"] = time.time()
    request.session.set_expiry(Einstellungen.laden().sitzung_minuten * 60)
    protokollieren(Art.ANMELDUNG, benutzer)
    if not url_has_allowed_host_and_scheme(ziel, allowed_hosts=None):
        ziel = "startseite"
    return redirect(ziel)


@oeffentlich
@sensitive_post_parameters("passwort")
@formular_seite
def anmelden(request):
    if request.user.is_authenticated:
        return redirect("startseite")
    formular = formulare.AnmeldeFormular(request.POST or None)
    ziel = request.GET.get("next", "")
    if request.method == "POST" and formular.is_valid():
        with transaction.atomic():
            benutzer = passwort_pruefen(
                formular.cleaned_data["email"], formular.cleaned_data["passwort"]
            )
        if benutzer is None:
            formular.add_error(None, ANMELDEFEHLER)
        elif benutzer.faktor_aktiv:
            request.session.cycle_key()
            request.session["wartet_auf_code"] = [benutzer.pk, time.time(), ziel]
            return redirect("anmelden_code")
        else:
            return anmeldung_abschliessen(request, benutzer, ziel)
    return render(request, "konten/anmelden.html", {"formular": formular})


@oeffentlich
@formular_seite
def anmelden_code(request):
    pk, seit, ziel = request.session.get("wartet_auf_code", (None, 0, ""))
    if pk is None or time.time() - seit > CODE_FRIST:
        request.session.pop("wartet_auf_code", None)
        return redirect("anmelden")
    formular = formulare.CodeFormular(request.POST or None)
    if request.method == "POST" and formular.is_valid():
        with transaction.atomic():
            benutzer = Benutzer.objects.select_for_update().get(pk=pk)
            erlaubt = benutzer.is_active and not gesperrt(benutzer) and benutzer.faktor_aktiv
            richtig = erlaubt and benutzer.code_pruefen(
                formular.cleaned_data["code"], timezone.now()
            )
            if erlaubt and not richtig:
                fehlversuch(benutzer)
        if richtig:
            return anmeldung_abschliessen(request, benutzer, ziel)
        if not erlaubt or gesperrt(benutzer):
            del request.session["wartet_auf_code"]
            messages.error(request, ANMELDEFEHLER)
            return redirect("anmelden")
        formular.add_error("code", "Der Code stimmt nicht oder wurde schon benutzt.")
    return render(request, "konten/code.html", {"formular": formular})


@nur_fuer(*ALLE_ROLLEN, ohne_faktor=True)
@require_POST
def abmelden(request):
    protokollieren(Art.ABMELDUNG, request.user)
    logout(request)
    return redirect("anmelden")


# ------------------------------------------------------------------- Passwort


@oeffentlich
@formular_seite
def passwort_vergessen(request):
    formular = formulare.EmailFormular(request.POST or None)
    if request.method == "POST" and formular.is_valid():
        email = formular.cleaned_data["email"].lower()
        benutzer = Benutzer.objects.filter(email=email, is_active=True).first()
        # Höchstens eine Nachricht alle fünf Minuten, damit niemand Postfächer flutet.
        frisch = benutzer and Eintrag.objects.filter(
            art=Art.PASSWORT_LINK,
            benutzer=benutzer,
            zeitpunkt__gt=timezone.now() - timezone.timedelta(minutes=5),
            angaben__weg="angefordert",
        )
        if benutzer and not frisch.exists():
            protokollieren(Art.PASSWORT_LINK, benutzer, weg="angefordert")
            nachrichten.zuruecksetzen(benutzer)
        return render(request, "konten/passwort_vergessen_gesendet.html")
    return render(request, "konten/passwort_vergessen.html", {"formular": formular})


@oeffentlich
@sensitive_post_parameters()
@formular_seite
def passwort_setzen(request, uid, token):
    try:
        pk = int(urlsafe_base64_decode(uid))
    except (ValueError, OverflowError):
        pk = None
    benutzer = Benutzer.objects.filter(pk=pk, is_active=True).first()
    if token != "neu":  # noqa: S105
        # Der Schlüssel wandert in die Sitzung, damit er nicht in Verlauf und Referer bleibt.
        request.session["passwort_schluessel"] = token
        return redirect("passwort_setzen", uid, "neu")
    token = request.session.get("passwort_schluessel", "")
    if benutzer is None or not default_token_generator.check_token(benutzer, token):
        return render(request, "konten/link_ungueltig.html", status=410)
    formular = formulare.NeuesPasswort(benutzer, request.POST or None)
    if request.method == "POST" and formular.is_valid():
        with transaction.atomic():
            benutzer.set_password(formular.cleaned_data["neu"])
            benutzer.fehlversuche = 0
            benutzer.gesperrt_bis = None
            benutzer.save()
            protokollieren(Art.PASSWORT, benutzer, weg="link")
        del request.session["passwort_schluessel"]
        messages.success(request, "Das Passwort ist gesetzt. Du kannst dich jetzt anmelden.")
        return redirect("anmelden")
    return render(
        request, "konten/passwort_setzen.html", {"formular": formular, "benutzer": benutzer}
    )


# --------------------------------------------------------------- Eigenes Konto


@angemeldet
@require_safe
def konto(request):
    return render(request, "konten/konto.html", {"codes_uebrig": request.user.codes.count()})


@angemeldet
@sensitive_post_parameters()
@formular_seite
def passwort_aendern(request):
    formular = formulare.PasswortAendern(request.user, request.POST or None)
    if request.method == "POST" and formular.is_valid():
        with transaction.atomic():
            request.user.set_password(formular.cleaned_data["neu"])
            request.user.save()
            protokollieren(Art.PASSWORT, request.user, weg="konto")
        # Alle anderen Sitzungen enden durch das neue Passwort.
        update_session_auth_hash(request, request.user)
        messages.success(request, "Das Passwort ist geändert.")
        return redirect("konto")
    return render(request, "konten/passwort_aendern.html", {"formular": formular})


def faktor_adresse(geheimnis, email):
    """Adresse für Authenticator-Apps, aufgebaut wie in Apples Anleitung für Prüfcodes.

    Apples App „Passwörter“ erwartet als issuer die Domain und sucht damit den passenden Login.
    Andere Apps verlangen vor dem Doppelpunkt denselben Namen wie im issuer.
    """
    domain = urlsplit(settings.BASIS_URL).hostname
    werte = urlencode({"secret": geheimnis, "digits": 6, "period": 30, "issuer": domain})
    return f"otpauth://totp/{domain}:{quote(email, safe='@')}?{werte}"


@nur_fuer(*ALLE_ROLLEN, ohne_faktor=True)
@formular_seite
def faktor_einrichten(request):
    benutzer = request.user
    if benutzer.faktor_aktiv:
        return redirect("konto")
    geheimnis = request.session.setdefault("neues_geheimnis", pyotp.random_base32())
    formular = formulare.CodeFormular(request.POST or None)
    if request.method == "POST" and formular.is_valid():
        with transaction.atomic():
            benutzer.faktor_geheimnis = geheimnis
            benutzer.faktor_fenster = 0
            benutzer.save()
            richtig = benutzer.code_pruefen(formular.cleaned_data["code"], timezone.now())
            if richtig:
                codes = benutzer.neue_codes()
                protokollieren(Art.FAKTOR_EIN, benutzer)
            else:
                transaction.set_rollback(True)
        if richtig:
            del request.session["neues_geheimnis"]
            return render(request, "konten/codes.html", {"codes": codes})
        benutzer.faktor_geheimnis = ""
        formular.add_error("code", "Der Code stimmt nicht. Prüfe die Uhrzeit deines Geräts.")
    adresse = faktor_adresse(geheimnis, benutzer.email)
    return render(
        request,
        "konten/faktor_einrichten.html",
        {
            "formular": formular,
            "bild": segno.make(adresse, error="m").svg_data_uri(scale=5, border=4, light="#fff"),
            "apple_adresse": f"apple-{adresse}",
            "geheimnis": geheimnis,
            "geheimnis_lesbar": " ".join(geheimnis[i : i + 4] for i in range(0, len(geheimnis), 4)),
            "pflicht": benutzer.faktor_ist_pflicht,
        },
    )


@angemeldet
@formular_seite
def faktor_aendern(request, aktion):
    """aktion: codes (neue Wiederherstellungscodes) oder entfernen"""
    if not request.user.faktor_aktiv:
        return redirect("konto")
    formular = formulare.PasswortBestaetigung(request.user, request.POST or None)
    if request.method == "POST" and formular.is_valid():
        if aktion == "codes":
            with transaction.atomic():
                codes = request.user.neue_codes()
            return render(request, "konten/codes.html", {"codes": codes})
        with transaction.atomic():
            request.user.faktor_entfernen()
            protokollieren(Art.FAKTOR_AUS, request.user, weg="konto")
        messages.success(request, "Der zweite Faktor ist entfernt.")
        return redirect("konto")
    return render(request, "konten/faktor_aendern.html", {"formular": formular, "aktion": aktion})


# ---------------------------------------------------------- Benutzerverwaltung

nur_admin = nur_fuer(Rolle.ADMIN)


@nur_admin
@require_safe
def benutzer_liste(request):
    return render(request, "konten/benutzer_liste.html", {"liste": Benutzer.objects.all()})


@nur_admin
@formular_seite
def benutzer_neu(request):
    formular = formulare.BenutzerFormular(request.POST or None)
    if request.method == "POST" and formular.is_valid():
        with transaction.atomic():
            neu = formular.save(commit=False)
            neu.set_unusable_password()
            neu.save()
            protokollieren(
                Art.KONTO_NEU,
                request.user,
                konto=neu.pk,
                kennziffer=neu.orgakennziffer,
                rolle=neu.rolle,
            )
            nachrichten.einladen(neu)
        messages.success(request, f"{neu} ist angelegt. Die Einladung geht an {neu.email}.")
        return redirect("benutzer_liste")
    return render(request, "konten/benutzer_formular.html", {"formular": formular})


@nur_admin
@formular_seite
def benutzer_bearbeiten(request, pk):
    konto = get_object_or_404(Benutzer, pk=pk)
    selbst = konto == request.user
    alt = {f: getattr(konto, f) for f in formulare.BenutzerFormular.Meta.fields}
    formular = formulare.BenutzerFormular(
        request.POST or None, instance=konto, eigenes_konto=selbst
    )
    if request.method == "POST" and formular.is_valid():
        geaendert = [f for f in alt if alt[f] != formular.cleaned_data[f]]
        if geaendert:
            with transaction.atomic():
                konto = formular.save()
                protokollieren(
                    Art.KONTO_GEAENDERT,
                    request.user,
                    konto=konto.pk,
                    felder={f: [alt[f], getattr(konto, f)] for f in geaendert},
                )
                if "email" in geaendert:
                    nachrichten.senden(
                        "adresse_geaendert",
                        "Deine E-Mail-Adresse bei HagenSicher wurde geändert",
                        alt["email"],
                        benutzer=konto,
                    )
        messages.success(request, "Die Änderungen sind gespeichert.")
        return redirect("benutzer_liste")
    return render(
        request,
        "konten/benutzer_formular.html",
        {"formular": formular, "konto": Benutzer.objects.get(pk=pk), "selbst": selbst},
    )


@nur_admin
@require_POST
def benutzer_aktion(request, pk, aktion):
    konto = get_object_or_404(Benutzer, pk=pk)
    with transaction.atomic():
        if aktion == "sperren" and konto != request.user:
            konto.is_active = not konto.is_active
            konto.ausgeschieden = False
            konto.save(update_fields=["is_active", "ausgeschieden"])
            protokollieren(
                Art.KONTO_GEAENDERT, request.user, konto=pk, felder={"aktiv": konto.is_active}
            )
            text = "ist wieder aktiv" if konto.is_active else "ist gesperrt"
            messages.success(request, f"{konto} {text}.")
        elif aktion == "link" and konto.is_active:
            protokollieren(Art.PASSWORT_LINK, request.user, konto=pk, weg="verwaltung")
            if konto.has_usable_password():
                nachrichten.zuruecksetzen(konto)
            else:
                nachrichten.einladen(konto)
            messages.success(request, f"Der Link geht an {konto.email}.")
        elif aktion == "faktor" and konto != request.user:
            konto.faktor_entfernen()
            protokollieren(Art.FAKTOR_AUS, request.user, konto=pk, weg="verwaltung")
            messages.success(request, f"Der zweite Faktor von {konto} ist entfernt.")
        else:
            messages.error(request, "Das ist für dieses Konto nicht möglich.")
    return redirect("benutzer_bearbeiten", pk)


@nur_admin
@formular_seite
@transaction.atomic
def benutzer_ausscheiden(request, pk):
    konto = get_object_or_404(Benutzer.objects.select_for_update(), pk=pk)
    if konto == request.user:
        messages.error(request, "Das ist für dein eigenes Konto nicht möglich.")
        return redirect("benutzer_bearbeiten", pk)
    anzahl = eigene_eintraege(konto)
    if request.method == "POST":
        konto.is_active = False
        konto.ausgeschieden = True
        konto.save(update_fields=["is_active", "ausgeschieden"])
        protokollieren(Art.KONTO_GEAENDERT, request.user, konto=pk, felder={"ausgeschieden": True})
        ausgeschiedene_loeschen()
        if Benutzer.objects.filter(pk=pk).exists():
            messages.success(request, f"{konto} ist als ausgeschieden markiert.")
        else:
            messages.success(request, f"Das Konto von {konto} ist gelöscht.")
        return redirect("benutzer_liste")
    return render(request, "konten/ausscheiden.html", {"konto": konto, "anzahl": anzahl})


def zugriff_verweigert(request, exception=None):
    return render(request, "403.html", status=403)
