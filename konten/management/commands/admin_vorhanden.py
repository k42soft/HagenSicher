import sys

from django.core.management.base import BaseCommand

from konten.models import Benutzer


class Command(BaseCommand):
    help = "Endet mit 0, wenn es schon einen Administrator gibt, sonst mit 3."

    def handle(self, *args, **optionen):
        sys.exit(0 if Benutzer.objects.filter(rolle=Benutzer.Rolle.ADMIN).exists() else 3)
