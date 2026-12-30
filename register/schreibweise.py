"""Suchformen: Verschiedene Schreibweisen desselben Namens ergeben eine gemeinsame Form."""

import unicodedata

# Umlaute kommen ausgeschrieben (Mueller) und ohne Punkte (Muller) vor.
AUSGESCHRIEBEN = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ø": "oe", "å": "aa"})
IMMER = str.maketrans(
    {"æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "ı": "i"}
)


def _vereinfachen(text):
    zerlegt = unicodedata.normalize("NFKD", text.translate(IMMER))
    # Akzente, Bindestriche, Leerzeichen und Apostrophe fallen weg.
    return "".join(z for z in zerlegt if z.isalnum())


def suchformen(name):
    # casefold macht aus ß ein ss, NFC fügt getrennt gespeicherte Punkte zu ä, ö, ü zusammen.
    klein = unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())
    return sorted({_vereinfachen(klein.translate(AUSGESCHRIEBEN)), _vereinfachen(klein)})
