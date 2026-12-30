"""Überträgt docs/fortschritt.json in die Roadmap.

python werkzeuge/fortschritt.py              Roadmap aktualisieren
python werkzeuge/fortschritt.py --pruefen    nur prüfen, ob sie aktuell ist
python werkzeuge/fortschritt.py 1b.3=fertig  Stand setzen und Roadmap aktualisieren
"""

import datetime
import json
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
DATEN = WURZEL / "docs" / "fortschritt.json"
ROADMAP = WURZEL / "roadmap.md"
STAENDE = ("offen", "in Arbeit", "fertig")
BEREICH = re.compile(r"(<!-- fortschritt:anfang -->\n).*?(<!-- fortschritt:ende -->)", re.S)


def stand(pakete):
    staende = {p["stand"] for p in pakete}
    return staende.pop() if len(staende) == 1 else "in Arbeit"


def tabelle(daten):
    datum = datetime.date.fromisoformat(daten["aktualisiert"]).strftime("%d.%m.%Y")
    alle = [p for phase in daten["phasen"] for p in phase["pakete"]]
    fertig = sum(p["stand"] == "fertig" for p in alle)
    zeilen = [
        f"Stand {datum}: {fertig} von {len(alle)} Arbeitspaketen sind fertig.",
        "",
        "| Phase | Fertig | Stand |",
        "|---|---|---|",
    ]
    for phase in daten["phasen"]:
        pakete = phase["pakete"]
        anzahl = sum(p["stand"] == "fertig" for p in pakete)
        zeilen.append(
            f"| {phase['nr']}: {phase['titel']} | {anzahl} von {len(pakete)} | {stand(pakete)} |"
        )
    return "\n".join(zeilen) + "\n"


def main(argumente):
    daten = json.loads(DATEN.read_text())
    pruefen = "--pruefen" in argumente
    pakete = {p["nr"]: p for phase in daten["phasen"] for p in phase["pakete"]}
    for argument in argumente:
        if argument == "--pruefen":
            continue
        nr, _, neu = argument.partition("=")
        if nr not in pakete or neu not in STAENDE:
            sys.exit(f"Unbekannt: {argument}. Mögliche Stände: {', '.join(STAENDE)}")
        pakete[nr]["stand"] = neu
        daten["aktualisiert"] = datetime.date.today().isoformat()
    alt = ROADMAP.read_text()
    neu = BEREICH.sub(lambda m: m[1] + tabelle(daten) + m[2], alt)
    if pruefen:
        sys.exit("Die Roadmap ist nicht aktuell." if alt != neu else 0)
    DATEN.write_text(json.dumps(daten, ensure_ascii=False, indent=2) + "\n")
    ROADMAP.write_text(neu)


if __name__ == "__main__":
    main(sys.argv[1:])
