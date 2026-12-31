import re
import sys

from django.core.management.base import BaseCommand

from verwaltung.models import Einstellungen

EINTRAG = re.compile(r"^ +Name: (\S+)\n +Wert: (.+)$", re.MULTILINE)


class Command(BaseCommand):
    help = "Übernimmt die Ausgabe von installation/mail/pruefen.sh. Ohne Eingabe wird sie entfernt."

    def handle(self, *args, **optionen):
        text = sys.stdin.read()
        _, _, pruefung = text.partition("Ergebnis der Prüfung:")
        eintraege = [list(paar) for paar in EINTRAG.findall(text)]
        Einstellungen.laden()
        Einstellungen.objects.filter(id=1).update(
            mail_dns={
                "eintraege": eintraege,
                "pruefung": [zeile.strip() for zeile in pruefung.splitlines() if zeile.strip()],
            }
            if eintraege
            else {}
        )
