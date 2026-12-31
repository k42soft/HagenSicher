import hashlib
import secrets

import pyotp
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models, transaction
from django.db.models.functions import Lower

from verwaltung.models import Einstellungen


class BenutzerManager(BaseUserManager):
    def get_by_natural_key(self, email):
        return self.get(email=email.strip().lower())


class Benutzer(AbstractBaseUser):
    class Rolle(models.TextChoices):
        BENUTZER = "benutzer", "Benutzer"
        AUDITOR = "auditor", "Auditor"
        ADMIN = "admin", "Administrator"

    email = models.EmailField(
        "E-Mail", unique=True, error_messages={"unique": "Diese E-Mail-Adresse ist schon vergeben."}
    )
    vorname = models.CharField("Vorname", max_length=100)
    nachname = models.CharField("Nachname", max_length=100)
    orgakennziffer = models.CharField(
        "Orgakennziffer",
        max_length=50,
        validators=[RegexValidator(r"^[\w./ -]+$", "Bitte nur Buchstaben, Ziffern und . / - _")],
    )
    rolle = models.CharField("Rolle", max_length=20, choices=Rolle)
    is_active = models.BooleanField("Aktiv", default=True)
    # Das Konto wird gelöscht, sobald kein Eintrag im Register mehr von ihm stammt.
    ausgeschieden = models.BooleanField("Ausgeschieden", default=False)
    erstellt_am = models.DateTimeField(auto_now_add=True)

    fehlversuche = models.PositiveIntegerField(default=0)
    gesperrt_bis = models.DateTimeField(null=True, blank=True)

    faktor_geheimnis = models.CharField(max_length=64, blank=True)
    # Zeitfenster des letzten benutzten Codes: Jeder Code gilt nur einmal.
    faktor_fenster = models.BigIntegerField(default=0)

    USERNAME_FIELD = "email"
    objects = BenutzerManager()

    class Meta:
        ordering = ["nachname", "vorname"]
        constraints = [models.UniqueConstraint(Lower("orgakennziffer"), name="kennziffer_einmalig")]

    def __str__(self):
        return f"{self.vorname} {self.nachname}"

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        self.orgakennziffer = self.orgakennziffer.strip()
        with transaction.atomic():
            super().save(*args, **kwargs)
            VergebeneKennziffer.objects.get_or_create(
                wert=self.orgakennziffer.lower(), defaults={"benutzer": self}
            )

    @property
    def faktor_aktiv(self):
        return bool(self.faktor_geheimnis)

    @property
    def faktor_ist_pflicht(self):
        pflicht = Einstellungen.laden().faktor_pflicht
        if pflicht == Einstellungen.FaktorPflicht.ALLE:
            return True
        return (
            pflicht == Einstellungen.FaktorPflicht.ADMIN_AUDITOR
            and self.rolle != self.Rolle.BENUTZER
        )

    def code_pruefen(self, code, jetzt):
        """Prüft einen App-Code oder Wiederherstellungscode und verbraucht ihn."""
        code = "".join(code.split()).replace("-", "").lower()
        if code.isdecimal() and len(code) == 6:
            fenster = passendes_fenster(self.faktor_geheimnis, code, jetzt)
            if fenster is None:
                return False
            # Bedingtes Update, damit zwei gleichzeitige Anfragen denselben Code nicht nutzen.
            benutzt = Benutzer.objects.filter(pk=self.pk, faktor_fenster__lt=fenster).update(
                faktor_fenster=fenster
            )
            return benutzt == 1
        return self.codes.filter(pruefsumme=pruefsumme(code)).delete()[0] == 1

    def neue_codes(self):
        self.codes.all().delete()
        codes = [secrets.token_hex(8) for _ in range(10)]
        Wiederherstellungscode.objects.bulk_create(
            Wiederherstellungscode(benutzer=self, pruefsumme=pruefsumme(c)) for c in codes
        )
        return ["-".join(c[i : i + 4] for i in range(0, 16, 4)) for c in codes]

    def faktor_entfernen(self):
        self.faktor_geheimnis = ""
        self.save(update_fields=["faktor_geheimnis"])
        self.codes.all().delete()


def passendes_fenster(geheimnis, code, jetzt):
    """Erlaubt je ein Zeitfenster Abweichung, weil Uhren leicht verschieden gehen."""
    totp = pyotp.TOTP(geheimnis)
    aktuell = int(jetzt.timestamp()) // totp.interval
    for fenster in (aktuell - 1, aktuell, aktuell + 1):
        if secrets.compare_digest(totp.generate_otp(fenster), code):
            return fenster
    return None


def pruefsumme(code):
    # Die Codes sind lang und zufällig, eine einfache Prüfsumme genügt.
    return hashlib.sha256(code.encode()).hexdigest()


class Wiederherstellungscode(models.Model):
    benutzer = models.ForeignKey(Benutzer, on_delete=models.CASCADE, related_name="codes")
    pruefsumme = models.CharField(max_length=64)

    def __str__(self):
        return f"Code von {self.benutzer}"


class VergebeneKennziffer(models.Model):
    """Merkt sich jede je benutzte Orgakennziffer, damit sie niemand anderes erhält."""

    wert = models.CharField(max_length=50, unique=True)
    # Leer, wenn das Konto gelöscht ist. Die Kennziffer bleibt trotzdem vergeben.
    benutzer = models.ForeignKey(
        Benutzer, on_delete=models.SET_NULL, null=True, related_name="kennziffern"
    )

    def __str__(self):
        return self.wert
