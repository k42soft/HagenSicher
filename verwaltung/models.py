from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


def grenzen(kleinster, groesster):
    return [MinValueValidator(kleinster), MaxValueValidator(groesster)]


class Einstellungen(models.Model):
    """Genau eine Zeile (id 1). Immer über Einstellungen.laden() lesen."""

    class FaktorPflicht(models.TextChoices):
        KEINE = "keine", "Niemand"
        ADMIN_AUDITOR = "admin_auditor", "Administratoren und Auditoren"
        ALLE = "alle", "Alle"

    # Der Schutz des Audits in der Datenbank liest audit_frist_tage (siehe audit/migrations).
    register_frist_tage = models.PositiveIntegerField(
        "Speicherfrist des Registers in Tagen", default=365, validators=grenzen(1, 3650)
    )
    audit_frist_tage = models.PositiveIntegerField(
        "Speicherfrist des Audits in Tagen", default=365, validators=grenzen(30, 3650)
    )
    max_treffer = models.PositiveIntegerField(
        "Höchste Trefferzahl einer Abfrage", default=10, validators=grenzen(1, 50)
    )
    abfragen_pro_stunde = models.PositiveIntegerField(
        "Abfragen pro Benutzer und Stunde", default=60, validators=grenzen(1, 1000)
    )
    fehlversuche = models.PositiveIntegerField(
        "Fehlversuche bis zur Sperre", default=5, validators=grenzen(3, 20)
    )
    sperre_minuten = models.PositiveIntegerField(
        "Dauer der Sperre in Minuten", default=15, validators=grenzen(1, 1440)
    )
    sitzung_minuten = models.PositiveIntegerField(
        "Abmeldung nach Minuten ohne Aktivität", default=30, validators=grenzen(5, 480)
    )
    passwort_laenge = models.PositiveIntegerField(
        "Mindestlänge des Passworts", default=12, validators=grenzen(10, 64)
    )
    faktor_pflicht = models.CharField(
        "Zweiter Faktor ist Pflicht für",
        max_length=20,
        choices=FaktorPflicht,
        default=FaktorPflicht.KEINE,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="nur_eine_zeile"),
        ]

    def __str__(self):
        return "Einstellungen"

    @classmethod
    def laden(cls):
        return cls.objects.get_or_create(id=1)[0]
