from django.conf import settings
from django.db import models


class Eintrag(models.Model):
    """Protokolleintrag. Die Datenbank verhindert Änderungen und vorzeitiges Löschen."""

    class Art(models.TextChoices):
        ANMELDUNG = "anmeldung", "Anmeldung"
        ANMELDUNG_FEHLER = "anmeldung_fehler", "Anmeldung fehlgeschlagen"
        KONTO_GESPERRT = "konto_gesperrt", "Konto nach Fehlversuchen gesperrt"
        ABMELDUNG = "abmeldung", "Abmeldung"
        PASSWORT = "passwort", "Passwort gesetzt"  # noqa: S105
        PASSWORT_LINK = "passwort_link", "Link zum Setzen des Passworts erstellt"  # noqa: S105
        FAKTOR_EIN = "faktor_ein", "Zweiter Faktor eingerichtet"
        FAKTOR_AUS = "faktor_aus", "Zweiter Faktor entfernt"
        KONTO_NEU = "konto_neu", "Benutzer angelegt"
        KONTO_GEAENDERT = "konto_geaendert", "Benutzer geändert"
        KONTO_GELOESCHT = "konto_geloescht", "Benutzer gelöscht"
        VERWEIGERT = "verweigert", "Zugriff verweigert"
        ERFASSUNG = "erfassung", "Person erfasst"
        ABFRAGE = "abfrage", "Abfrage"
        ABFRAGE_LIMIT = "abfrage_limit", "Abfrage wegen Limit abgelehnt"
        AENDERUNG = "aenderung", "Eintrag geändert"
        LOESCHUNG = "loeschung", "Eintrag gelöscht"
        EINSTELLUNG = "einstellung", "Einstellung geändert"
        AKTUALISIERUNG = "aktualisierung", "Aktualisierung gestartet"
        LOESCHLAUF = "loeschlauf", "Löschlauf"
        SICHERUNG = "sicherung", "Datensicherung"

    zeitpunkt = models.DateTimeField("Zeitpunkt", auto_now_add=True, db_index=True)
    art = models.CharField("Aktion", max_length=30, choices=Art, db_index=True)
    # Leer bei Aktionen des Systems und bei Anmeldeversuchen ohne passendes Konto.
    benutzer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="Benutzer",
        # Die Kontonummer bleibt auch nach dem Löschen des Kontos stehen: Das Audit ist
        # unveränderbar, deshalb darf die Datenbank den Wert nicht leeren.
        on_delete=models.DO_NOTHING,
        db_constraint=False,
        null=True,
        blank=True,
        related_name="+",
    )
    orgakennziffer = models.CharField("Orgakennziffer", max_length=50, blank=True, db_index=True)
    grund = models.CharField("Grund", max_length=500, blank=True)
    angaben = models.JSONField("Angaben", default=dict)

    class Meta:
        ordering = ["-zeitpunkt", "-id"]

    def __str__(self):
        return f"{self.zeitpunkt:%d.%m.%Y %H:%M} {self.get_art_display()}"


def protokollieren(art, benutzer=None, *, grund="", **angaben):
    return Eintrag.objects.create(
        art=art,
        benutzer=benutzer,
        orgakennziffer=benutzer.orgakennziffer if benutzer else "",
        grund=grund,
        angaben=angaben,
    )
