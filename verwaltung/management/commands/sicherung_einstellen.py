import re

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from audit.models import Eintrag, protokollieren
from verwaltung.models import Einstellungen

SFTP = re.compile(r"(?P<benutzer>[^@]+)@(?P<host>[^:/]+)(:(?P<port>\d+))?(/(?P<ordner>.*))?")
FELDER = ["sicherung_aktiv", "sftp_host", "sftp_port", "sftp_benutzer", "sftp_ordner"]


class Command(BaseCommand):
    help = "Schaltet die tägliche Datensicherung ein oder aus."

    def add_arguments(self, parser):
        parser.add_argument("aktiv", choices=["ja", "nein"])
        parser.add_argument("sftp", nargs="?", default="", help="benutzer@server:port/ordner")

    def handle(self, *args, aktiv, sftp, **optionen):
        e = Einstellungen.laden()
        alt = {f: getattr(e, f) for f in FELDER}
        e.sicherung_aktiv = aktiv == "ja"
        if sftp:
            teile = SFTP.fullmatch(sftp)
            if not teile:
                raise CommandError("Bitte das Ziel als benutzer@server:port/ordner angeben.")
            e.sftp_benutzer, e.sftp_host = teile["benutzer"], teile["host"]
            e.sftp_port, e.sftp_ordner = int(teile["port"] or 22), teile["ordner"] or "."
        try:
            e.full_clean()
        except ValidationError as fehler:
            raise CommandError("; ".join(fehler.messages)) from None
        geaendert = {f: [alt[f], getattr(e, f)] for f in FELDER if alt[f] != getattr(e, f)}
        if geaendert:
            with transaction.atomic():
                e.save()
                protokollieren(Eintrag.Art.EINSTELLUNG, felder=geaendert, weg="server")
