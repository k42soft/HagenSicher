from django.core.management.base import BaseCommand, CommandError

from verwaltung.models import Einstellungen
from verwaltung.sicherung import SicherungFehler, sichern, vorbereiten


class Command(BaseCommand):
    help = "Erstellt sofort eine verschlüsselte Datensicherung."

    def add_arguments(self, parser):
        parser.add_argument("--nur-vorbereiten", action="store_true")

    def handle(self, *args, nur_vorbereiten, **optionen):
        if nur_vorbereiten:
            vorbereiten()
            return
        try:
            self.stdout.write(str(sichern(Einstellungen.laden())))
        except SicherungFehler as fehler:
            raise CommandError(str(fehler)) from None
