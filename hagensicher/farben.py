"""Leitet aus den drei eingestellten Farben ein lesbares Farbschema ab.

Die Farben selbst bleiben unverändert. Nur wo sie als Schrift oder Schaltfläche auf einem Grund
stehen, werden sie so weit aufgehellt oder abgedunkelt, bis der Kontrast nach WCAG AA reicht.
"""

SCHRIFT = 4.5
TITEL = 7
FLAECHE = 3
WEISS = "#FFFFFF"
SCHWARZ = "#000000"


def _rgb(farbe):
    return [int(farbe[i : i + 2], 16) for i in (1, 3, 5)]


def mischen(farbe, ziel, anteil):
    """Anteil 0 ergibt die Farbe, Anteil 1 das Ziel."""
    paare = zip(_rgb(farbe), _rgb(ziel), strict=True)
    return "#" + "".join(f"{round(a + (b - a) * anteil):02X}" for a, b in paare)


def _helligkeit(farbe):
    werte = [w / 255 for w in _rgb(farbe)]
    r, g, b = (w / 12.92 if w <= 0.04045 else ((w + 0.055) / 1.055) ** 2.4 for w in werte)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def kontrast(a, b):
    dunkel, hell = sorted((_helligkeit(a), _helligkeit(b)))
    return (hell + 0.05) / (dunkel + 0.05)


def schrift_auf(grund):
    """Weiß, solange es lesbar ist, sonst Schwarz. Eines von beiden reicht immer."""
    return WEISS if kontrast(WEISS, grund) >= SCHRIFT else SCHWARZ


def anpassen(farbe, gruende, mindestens):
    """Verändert die Farbe nur so weit, bis sie sich von allen Gründen genug abhebt."""
    ziel = SCHWARZ if schrift_auf(gruende[0]) == SCHWARZ else WEISS
    for schritt in range(51):
        neu = mischen(farbe, ziel, schritt / 50)
        if all(kontrast(neu, g) >= mindestens for g in gruende):
            break
    return neu


def schema(primaer, sekundaer, akzent):
    """Alle Farben der Oberfläche: Name -> Wert oder Paar aus hell und dunkel."""
    seite = mischen(primaer, WEISS, 0.95), mischen(primaer, "#0D1117", 0.88)
    karte = WEISS, mischen(primaer, "#171C24", 0.88)

    def paar(farbe, mindestens):
        return tuple(
            anpassen(farbe, gruende, mindestens) for gruende in zip(seite, karte, strict=True)
        )

    knopf = paar(primaer, FLAECHE)
    return {
        "primaer": primaer,
        "auf-primaer": schrift_auf(primaer),
        "akzent": akzent,
        "auf-akzent": schrift_auf(akzent),
        "seite": seite,
        "karte": karte,
        "titel": paar(primaer, TITEL),
        "link": paar(sekundaer, SCHRIFT),
        "knopf": knopf,
        "auf-knopf": tuple(schrift_auf(k) for k in knopf),
    }


def stylesheet(*farben):
    zeilen = [
        f"  --{name}: {w if isinstance(w, str) else f'light-dark({w[0]}, {w[1]})'};\n"
        for name, w in schema(*farben).items()
    ]
    return ":root {\n" + "".join(zeilen) + "}\n"
