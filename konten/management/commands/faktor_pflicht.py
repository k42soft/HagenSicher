from django.core.management.base import BaseCommand
from django.db import transaction

from audit.models import Eintrag, protokollieren
from verwaltung.models import Einstellungen


class Command(BaseCommand):
    help = "Legt fest, für wen der zweite Faktor Pflicht ist."

    def add_arguments(self, parser):
        parser.add_argument("stufe", choices=Einstellungen.FaktorPflicht.values)

    def handle(self, *args, stufe, **optionen):
        einstellungen = Einstellungen.laden()
        if einstellungen.faktor_pflicht == stufe:
            return
        with transaction.atomic():
            alt, einstellungen.faktor_pflicht = einstellungen.faktor_pflicht, stufe
            einstellungen.save()
            protokollieren(
                Eintrag.Art.EINSTELLUNG, felder={"faktor_pflicht": [alt, stufe]}, weg="server"
            )
