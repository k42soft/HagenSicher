import socket
import ssl
from email.utils import parsedate_to_datetime

from django.conf import settings
from django.utils import timezone

from verwaltung.models import Einstellungen, Zustand

Bereich = Zustand.Bereich
WARNUNG_TAGE = 14
UNBEKANNTER_AUSSTELLER = {18, 19, 20, 21}


def zertifikat_pruefen():
    if not settings.HTTPS:
        return
    try:
        kontext = ssl.create_default_context()
        with (
            socket.create_connection((settings.HOSTNAME, 443), timeout=10) as leitung,
            kontext.wrap_socket(leitung, server_hostname=settings.HOSTNAME) as tls,
        ):
            ende = parsedate_to_datetime(tls.getpeercert()["notAfter"])
    except ssl.SSLCertVerificationError as fehler:
        # Eine eigene Zertifizierungsstelle kennt dieser Server nicht, das ist keine Störung.
        stoerung = None if fehler.verify_code in UNBEKANNTER_AUSSTELLER else False
        # Die Meldung kann den Hostnamen nennen. Er gehört nicht in die Verwaltung.
        grund = str(fehler.verify_message).replace(settings.HOSTNAME, "Hostname")
        Zustand.melden(Bereich.ZERTIFIKAT, stoerung, f"Das Zertifikat: {grund}")
        return
    except (OSError, ValueError):
        # Hinter einem Reverse-Proxy ist die eigene Adresse von innen oft nicht erreichbar.
        text = "Die Anwendung ist über ihre Adresse von diesem Server aus nicht erreichbar."
        Zustand.melden(Bereich.ZERTIFIKAT, None, text)
        return
    tage = (ende - timezone.now()).days
    Zustand.melden(
        Bereich.ZERTIFIKAT,
        tage >= WARNUNG_TAGE,
        f"Gültig bis {timezone.localtime(ende):%d.%m.%Y}",
    )


def uebersicht():
    """Alle Bereiche. Eine Aufgabe, die seit über 26 Stunden nicht lief, gilt als gestört."""
    vorhanden = {z.bereich: z for z in Zustand.objects.all()}
    erwartet = {Bereich.LOESCHLAUF}
    if Einstellungen.laden().sicherung_aktiv:
        erwartet.add(Bereich.SICHERUNG)
    elif Bereich.SICHERUNG in vorhanden and vorhanden[Bereich.SICHERUNG].in_ordnung:
        del vorhanden[Bereich.SICHERUNG]
    ergebnis = []
    for bereich in Bereich:
        z = vorhanden.get(bereich)
        if z is None and bereich in erwartet:
            z = Zustand(bereich=bereich, in_ordnung=True, text="Läuft zum ersten Mal in der Nacht.")
        if z is None:
            continue
        veraltet = z.zeitpunkt and z.zeitpunkt < timezone.now() - timezone.timedelta(hours=26)
        if bereich in erwartet and veraltet:
            z.in_ordnung = False
            z.text = f"Lief zuletzt am {timezone.localtime(z.zeitpunkt):%d.%m.%Y um %H:%M} Uhr."
        ergebnis.append(z)
    return ergebnis
