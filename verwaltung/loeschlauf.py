"""Löscht Einträge, deren Speicherfrist abgelaufen ist."""

from django.db import transaction
from django.utils import timezone

from audit.models import Eintrag, protokollieren
from konten.ausscheiden import ausgeschiedene_loeschen
from register.models import Person


def vor_tagen(tage):
    return timezone.now() - timezone.timedelta(days=tage)


def abgelaufen(einstellungen):
    return {
        "register": Person.objects.filter(
            erfasst_am__lte=vor_tagen(einstellungen.register_frist_tage)
        ),
        "audit": Eintrag.objects.filter(zeitpunkt__lt=vor_tagen(einstellungen.audit_frist_tage)),
    }


def loeschlauf(einstellungen):
    with transaction.atomic():
        mengen = abgelaufen(einstellungen)
        anzahl = {}
        for name, menge in mengen.items():
            anzahl[name] = menge.count()
            menge.delete()
        ausgeschiedene_loeschen()
        protokollieren(Eintrag.Art.LOESCHLAUF, felder=anzahl)
    return anzahl
