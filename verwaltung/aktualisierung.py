"""Verbindung zum Updater (installation/hagensicher-aktualisieren).

Die Anwendung hat keine root-Rechte. Sie legt nur eine leere Datei als Auftrag ab und liest den
Stand, den der Updater schreibt.
"""

import time
from datetime import UTC, datetime
from pathlib import Path

from django.conf import settings

AKTIONEN = ("pruefen", "starten")
# So lange darf es dauern, bis systemd den Auftrag bemerkt.
WARTEZEIT = 2 * 60
# Etwas mehr als die Zeitgrenzen in hagensicher-aktualisieren.service.
HOECHSTDAUER = 40 * 60


def _zeitpunkt(sekunden):
    return datetime.fromtimestamp(int(sekunden), UTC)


def fassung():
    """Kennung und Datum der installierten Fassung, leer wenn unbekannt."""
    try:
        kennung, zeit = (settings.BASE_DIR / "FASSUNG").read_text().split()
        return {"kennung": kennung, "zeitpunkt": _zeitpunkt(zeit)}
    except (OSError, ValueError):
        return {}


def _auftrag(aktion):
    return Path(settings.UPDATER_AUFTRAG).with_suffix(f".{aktion}")


def beauftragen(aktion):
    _auftrag(aktion).touch()


def _wartet_seit():
    zeiten = []
    for aktion in AKTIONEN:
        try:
            zeiten.append(_auftrag(aktion).stat().st_mtime)
        except FileNotFoundError:
            continue
    return max(zeiten, default=None)


def stand():
    """Letzte Meldung des Updaters mit zustand, text und zeitpunkt, leer wenn es keine gibt."""
    jetzt = time.time()
    if (seit := _wartet_seit()) is not None:
        if jetzt - seit < WARTEZEIT:
            text = "Der Auftrag ist erteilt."
            return {"zustand": "laeuft", "text": text, "zeitpunkt": _zeitpunkt(seit)}
        text = "Der Updater auf dem Server antwortet nicht."
        return {"zustand": "fehler", "text": text, "zeitpunkt": _zeitpunkt(seit)}
    try:
        zeilen = Path(settings.UPDATER_STAND).read_text().splitlines()
        werte = dict(zeile.split("=", 1) for zeile in zeilen)
        ergebnis = {
            "zustand": werte["zustand"],
            "text": werte["text"],
            "zeitpunkt": _zeitpunkt(werte["zeit"]),
        }
    except (OSError, ValueError, KeyError):
        return {}
    if ergebnis["zustand"] == "laeuft":
        if jetzt - int(werte["zeit"]) > HOECHSTDAUER:
            ergebnis |= {"zustand": "fehler", "text": "Die Aktualisierung wurde abgebrochen."}
    elif werte.get("installiert") != fassung().get("kennung", ""):
        # Seitdem wurde von Hand aktualisiert, die Meldung ist überholt.
        return {}
    return ergebnis
