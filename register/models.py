import datetime
import re

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from register.schreibweise import suchformen
from verwaltung.models import Einstellungen, GeloeschteNummer


def name_pruefen(wert):
    if not all(z.isalpha() or z in " -'’.`´" or _ist_akzent(z) for z in wert):
        raise ValidationError(
            "Bitte nur Buchstaben, Leerzeichen, Bindestrich, Apostroph und Punkt verwenden."
        )
    if not suchformen(wert)[0]:
        raise ValidationError("Bitte einen Namen angeben.")


def _ist_akzent(zeichen):
    return re.match(r"[\u0300-\u036f]", zeichen) is not None


def geburtsdatum_pruefen(wert):
    if wert > timezone.localdate():
        raise ValidationError("Das Geburtsdatum liegt in der Zukunft.")
    if wert < datetime.date(1900, 1, 1):
        raise ValidationError("Das Geburtsdatum liegt vor 1900.")


class PersonManager(models.Manager):
    def gueltig(self):
        """Nur Einträge innerhalb der Speicherfrist, auch wenn der Löschlauf noch aussteht."""
        frist = timezone.timedelta(days=Einstellungen.laden().register_frist_tage)
        return self.filter(erfasst_am__gt=timezone.now() - frist)

    def suchen(self, nachname, vorname="", geburtsdatum=None):
        treffer = self.gueltig().filter(nachname_formen__overlap=suchformen(nachname))
        if vorname:
            treffer = treffer.filter(vorname_formen__overlap=suchformen(vorname))
        if geburtsdatum:
            treffer = treffer.filter(geburtsdatum=geburtsdatum)
        return treffer


class Person(models.Model):
    vorname = models.CharField("Vorname", max_length=100, validators=[name_pruefen])
    nachname = models.CharField("Nachname", max_length=100, validators=[name_pruefen])
    geburtsdatum = models.DateField("Geburtsdatum", validators=[geburtsdatum_pruefen])
    grund = models.TextField("Erfassungsgrund", max_length=500)
    erfasst_am = models.DateTimeField("Erfasst am", auto_now_add=True, db_index=True)
    erfasst_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    orgakennziffer = models.CharField("Orgakennziffer", max_length=50)
    # Zählt Änderungen, damit niemand unbemerkt einen neueren Stand überschreibt.
    fassung = models.PositiveIntegerField(default=1)
    vorname_formen = ArrayField(models.CharField(max_length=200))
    nachname_formen = ArrayField(models.CharField(max_length=200))

    objects = PersonManager()

    class Meta:
        indexes = [GinIndex(fields=["nachname_formen"], name="person_nachname_formen")]

    def __str__(self):
        return f"Eintrag {self.pk}"

    def save(self, *args, **kwargs):
        self.vorname_formen = suchformen(self.vorname)
        self.nachname_formen = suchformen(self.nachname)
        super().save(*args, **kwargs)


@receiver(post_delete, sender=Person)
def aus_sicherungen_entfernen(instance, **kwargs):
    GeloeschteNummer.objects.get_or_create(nummer=instance.pk)


class Aenderung(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="aenderungen")
    zeitpunkt = models.DateTimeField(auto_now_add=True)
    # Leer, wenn das Konto gelöscht ist. Die Orgakennziffer bleibt stehen.
    benutzer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    orgakennziffer = models.CharField(max_length=50)
    feld = models.CharField(max_length=20)
    alt = models.TextField()
    neu = models.TextField()
    begruendung = models.TextField()

    class Meta:
        ordering = ["zeitpunkt", "id"]

    def __str__(self):
        return f"{self.person}: {self.feld}"

    @property
    def bezeichnung(self):
        return Person._meta.get_field(self.feld).verbose_name
