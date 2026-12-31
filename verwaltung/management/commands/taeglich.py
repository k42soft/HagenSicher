import logging

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from konten.models import Benutzer
from konten.nachrichten import sofort_senden
from verwaltung.models import Einstellungen, Zustand
from verwaltung.sicherung import SicherungFehler, alte_entfernen, saeubern, sichern
from verwaltung.ueberwachung import uebersicht, zertifikat_pruefen

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Alle täglichen Aufgaben: Löschlauf, Datensicherung, Überwachung"

    def handle(self, *args, **optionen):
        # Jede Aufgabe läuft, auch wenn eine andere scheitert.
        try:
            call_command("loeschlauf", stdout=self.stdout)
        except Exception:
            logger.exception("Der Löschlauf ist fehlgeschlagen")
            Zustand.melden(Zustand.Bereich.LOESCHLAUF, False, "Der Löschlauf ist fehlgeschlagen.")
        einstellungen = Einstellungen.laden()
        for aufgabe in (saeubern, sichern if einstellungen.sicherung_aktiv else alte_entfernen):
            try:
                aufgabe(einstellungen)
            except SicherungFehler:
                logger.exception("Die Datensicherung ist gestört")
        zertifikat_pruefen()
        gestoert = [z for z in uebersicht() if z.in_ordnung is False]
        if gestoert:
            admins = Benutzer.objects.filter(rolle=Benutzer.Rolle.ADMIN, is_active=True)
            for admin in admins:
                sofort_senden("stoerung", "Störung bei HagenSicher", admin.email, liste=gestoert)
            raise CommandError("Gestört: " + ", ".join(map(str, gestoert)))
