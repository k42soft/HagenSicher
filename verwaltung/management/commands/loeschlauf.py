from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand
from django.utils import timezone

from verwaltung.loeschlauf import loeschlauf
from verwaltung.models import Einstellungen, Zustand


class Command(BaseCommand):
    help = "Löscht abgelaufene Einträge in Register und Audit. Läuft täglich."

    def handle(self, *args, **optionen):
        anzahl = loeschlauf(Einstellungen.laden())
        Session.objects.filter(expire_date__lt=timezone.now()).delete()
        text = f"Gelöscht: {anzahl['register']} im Register, {anzahl['audit']} im Audit."
        Zustand.melden(Zustand.Bereich.LOESCHLAUF, True, text)
        self.stdout.write(text)
