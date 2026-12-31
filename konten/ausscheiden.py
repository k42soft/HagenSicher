"""Löscht Konten ausgeschiedener Benutzer, sobald kein Eintrag mehr von ihnen stammt."""

from django.db import transaction
from django.db.models import Exists, OuterRef

from audit.models import Eintrag, protokollieren
from konten.models import Benutzer
from register.models import Person


def eigene_eintraege(benutzer):
    return Person.objects.filter(erfasst_von=benutzer).count()


@transaction.atomic
def ausgeschiedene_loeschen():
    """Das Audit behält Orgakennziffer und Kontonummer und zeigt den Namen nicht mehr an."""
    faellig = Benutzer.objects.select_for_update().filter(
        ~Exists(Person.objects.filter(erfasst_von=OuterRef("pk"))),
        ausgeschieden=True,
        is_active=False,
    )
    for konto in faellig:
        protokollieren(Eintrag.Art.KONTO_GELOESCHT, konto=konto.pk, kennziffer=konto.orgakennziffer)
        konto.delete()
