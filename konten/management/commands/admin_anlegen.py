from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from audit.models import Eintrag, protokollieren
from konten.models import Benutzer
from konten.nachrichten import passwort_link


class Command(BaseCommand):
    help = "Legt den ersten Administrator an und zeigt den Link zum Festlegen des Passworts."

    def add_arguments(self, parser):
        for name in ("email", "vorname", "nachname", "orgakennziffer"):
            parser.add_argument(f"--{name}", required=True)

    def handle(self, *args, email, vorname, nachname, orgakennziffer, **optionen):
        if Benutzer.objects.filter(rolle=Benutzer.Rolle.ADMIN).exists():
            raise CommandError(
                "Es gibt schon einen Administrator. Weitere Konten legt er in der Anwendung an."
            )
        konto = Benutzer(
            email=email.strip().lower(),
            vorname=vorname.strip(),
            nachname=nachname.strip(),
            orgakennziffer=orgakennziffer.strip(),
            rolle=Benutzer.Rolle.ADMIN,
        )
        konto.set_unusable_password()
        try:
            konto.full_clean()
        except ValidationError as fehler:
            raise CommandError("; ".join(fehler.messages)) from None
        with transaction.atomic():
            konto.save()
            protokollieren(Eintrag.Art.KONTO_NEU, konto=konto.pk, rolle=konto.rolle, weg="server")
        self.stdout.write(passwort_link(konto))
