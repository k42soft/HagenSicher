"""Prüft ein hochgeladenes Logo.

SVG-Dateien können Skripte enthalten. Die Anwendung bindet das Logo deshalb nur als Bild ein, was
Skripte abschaltet, und liefert es mit einer Richtlinie aus, die auch beim direkten Öffnen alles
sperrt. Dateien mit Skripten lehnt schon diese Prüfung ab.
"""

import hashlib
from xml.parsers import expat

from django.core.exceptions import ValidationError

# Unter 1 MB, denn mehr nimmt nginx ohne eigene Einstellung nicht an.
HOECHSTENS_KB = 500
PNG_ANFANG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
PNG_ENDE = b"IEND\xaeB`\x82"
VERBOTEN = {"script", "foreignobject", "iframe", "object", "embed", "handler", "listener"}
SVG = "http://www.w3.org/2000/svg"


def _svg_pruefen(inhalt):
    wurzel = []

    def element(name, attribute):
        raum, _, kurz = name.rpartition(" ")
        if not wurzel:
            wurzel.append((raum, kurz))
        if kurz.lower() in VERBOTEN:
            raise ValidationError("Das SVG enthält Skripte oder fremde Inhalte.")
        for schluessel, wert in attribute.items():
            ohne_leer = "".join(wert.split()).lower()
            if schluessel.lower().startswith("on") or "javascript:" in ohne_leer:
                raise ValidationError("Das SVG enthält Skripte oder fremde Inhalte.")

    def entity(*_):
        raise ValidationError("Bitte speichere das Logo als einfaches SVG ohne Entities.")

    leser = expat.ParserCreate(namespace_separator=" ")
    leser.StartElementHandler = element
    leser.EntityDeclHandler = entity
    try:
        leser.Parse(inhalt, True)
    except (expat.ExpatError, ValueError, LookupError) as fehler:
        raise ValidationError("Die Datei ist kein gültiges SVG oder PNG.") from fehler
    if wurzel != [(SVG, "svg")]:
        raise ValidationError("Die Datei ist kein gültiges SVG oder PNG.")


def dateiname(inhalt):
    """Name aus Prüfsumme und Art. Entscheidend ist der Inhalt, nicht der Name der Datei."""
    if len(inhalt) > HOECHSTENS_KB * 1024:
        raise ValidationError(f"Das Logo darf höchstens {HOECHSTENS_KB} KB groß sein.")
    if inhalt.startswith(PNG_ANFANG) and inhalt.endswith(PNG_ENDE):
        art = "png"
    else:
        _svg_pruefen(inhalt)
        art = "svg"
    return f"{hashlib.sha256(inhalt).hexdigest()[:16]}.{art}"
