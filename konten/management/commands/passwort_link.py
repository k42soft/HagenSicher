from django.core.management.base import BaseCommand, CommandError

from audit.models import Eintrag, protokollieren
from konten.models import Benutzer
from konten.nachrichten import passwort_link


class Command(BaseCommand):
    help = "Notfall: zeigt einen Link, mit dem ein Benutzer sein Passwort neu festlegt."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, email, **optionen):
        konto = Benutzer.objects.filter(email=email.strip().lower(), is_active=True).first()
        if konto is None:
            raise CommandError("Zu dieser Adresse gibt es kein aktives Konto.")
        protokollieren(Eintrag.Art.PASSWORT_LINK, konto=konto.pk, weg="server")
        self.stdout.write(passwort_link(konto))
