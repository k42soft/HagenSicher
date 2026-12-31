from getpass import getpass
from pathlib import Path
from subprocess import CalledProcessError

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from verwaltung.models import Einstellungen
from verwaltung.sicherung import SicherungFehler, saeubern, wiederherstellen


class Command(BaseCommand):
    help = "Ersetzt ALLE Daten durch eine Datensicherung."

    def add_arguments(self, parser):
        parser.add_argument("datei", type=Path)
        parser.add_argument(
            "--anderes-kennwort",
            action="store_true",
            help="fragt nach dem Kennwort, wenn die Sicherung von einem anderen Server stammt",
        )
        parser.add_argument("--ja", action="store_true", help="ohne Rückfrage")

    def handle(self, *args, datei, anderes_kennwort, ja, **optionen):
        if not datei.is_file():
            raise CommandError(f"{datei} gibt es nicht.")
        if not ja and input("Alle jetzigen Daten werden ersetzt. Fortfahren? [j/N] ") != "j":
            raise CommandError("Abgebrochen, es wurde nichts verändert.")
        kennwort = getpass("Kennwort der Datensicherung: ") if anderes_kennwort else None
        connection.close()
        try:
            wiederherstellen(datei, kennwort)
        except (SicherungFehler, OSError, CalledProcessError) as fehler:
            raise CommandError(str(fehler)) from None
        # Ältere Sicherungen können ältere Tabellen und inzwischen abgelaufene Einträge enthalten.
        call_command("migrate", interactive=False, verbosity=0)
        call_command("loeschlauf", stdout=self.stdout)
        try:
            saeubern(Einstellungen.laden())
        except SicherungFehler as fehler:
            self.stderr.write(str(fehler))
        self.stdout.write("Die Datensicherung ist wiederhergestellt.")
