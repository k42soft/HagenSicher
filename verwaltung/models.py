from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models


def grenzen(kleinster, groesster):
    return [MinValueValidator(kleinster), MaxValueValidator(groesster)]


FARBWERT = RegexValidator(r"^#[0-9A-Fa-f]{6}\Z", "Bitte einen Farbwert im Format #RRGGBB.")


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
    sicherung_aktiv = models.BooleanField("Tägliche Datensicherung", default=False)
    # Die Muster lassen nichts durch, was sftp als Option oder Befehl verstehen könnte.
    sftp_host = models.CharField(
        "SFTP-Server",
        max_length=253,
        blank=True,
        validators=[RegexValidator(r"^[A-Za-z0-9][A-Za-z0-9.-]*\Z", "Bitte nur den Servernamen.")],
    )
    sftp_port = models.PositiveIntegerField("SFTP-Port", default=22, validators=grenzen(1, 65535))
    sftp_benutzer = models.CharField(
        "SFTP-Benutzer",
        max_length=64,
        blank=True,
        validators=[RegexValidator(r"^[A-Za-z0-9_][A-Za-z0-9._-]*\Z", "Ungültiger Benutzername.")],
    )
    sftp_ordner = models.CharField(
        "Ordner auf dem SFTP-Server",
        max_length=200,
        default=".",
        validators=[
            RegexValidator(
                r"^[A-Za-z0-9._/][A-Za-z0-9._/-]*\Z",
                "Bitte nur Buchstaben, Ziffern, Punkt, Schrägstrich, Binde- und Unterstrich.",
            )
        ],
    )
    farbe_primaer = models.CharField(
        "Primärfarbe", max_length=7, default="#002D72", validators=[FARBWERT]
    )
    farbe_sekundaer = models.CharField(
        "Sekundärfarbe", max_length=7, default="#0072CE", validators=[FARBWERT]
    )
    farbe_akzent = models.CharField(
        "Tertiär-/Akzentfarbe", max_length=7, default="#FFCD00", validators=[FARBWERT]
    )
    # Name des Logos in der Tabelle Logo, leer ohne Logo. Gesetzt über logo_aendern.
    logo = models.CharField("Logo", max_length=20, default="", blank=True, editable=False)
    # Öffentliche DNS-Einträge für den eigenen Mailserver, gesetzt mit mail_hinweise.
    mail_dns = models.JSONField(default=dict, blank=True, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="nur_eine_zeile"),
        ]

    def __str__(self):
        return "Einstellungen"

    @classmethod
    def laden(cls):
        return cls.objects.get_or_create(id=1)[0]

    def farben(self):
        return self.farbe_primaer, self.farbe_sekundaer, self.farbe_akzent


class Logo(models.Model):
    """Logo der Organisation. In der Datenbank überlebt es Aktualisierungen und wird gesichert.

    Eigene Tabelle, damit nicht jede Seite das Bild mitlädt.
    """

    name = models.CharField(max_length=20, primary_key=True)
    inhalt = models.BinaryField()

    def __str__(self):
        return self.name


class GeloeschteNummer(models.Model):
    """Gelöschter Eintrag des Registers, der noch aus den Datensicherungen verschwinden muss."""

    nummer = models.BigIntegerField(primary_key=True)

    def __str__(self):
        return str(self.nummer)


class Zustand(models.Model):
    """Letzter Stand einer Aufgabe im Betrieb, für die Übersicht der Administratoren."""

    class Bereich(models.TextChoices):
        LOESCHLAUF = "loeschlauf", "Löschlauf"
        SICHERUNG = "sicherung", "Datensicherung"
        EMAIL = "email", "E-Mail-Versand"
        ZERTIFIKAT = "zertifikat", "HTTPS-Zertifikat"

    bereich = models.CharField(max_length=20, choices=Bereich, primary_key=True)
    # Leer bedeutet: ließ sich von hier aus nicht prüfen.
    in_ordnung = models.BooleanField(null=True)
    text = models.CharField(max_length=300)
    zeitpunkt = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["bereich"]

    def __str__(self):
        return self.get_bereich_display()

    @classmethod
    def melden(cls, bereich, in_ordnung, text):
        cls.objects.update_or_create(
            bereich=bereich, defaults={"in_ordnung": in_ordnung, "text": text[:300]}
        )
