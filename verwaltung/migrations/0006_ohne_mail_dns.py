from django.db import migrations


class Migration(migrations.Migration):
    """Entfernt die DNS-Einträge und den Hostnamen aus der Verwaltung.

    Die Spalte bleibt leer bestehen: Scheitert eine Aktualisierung, startet wieder die vorherige
    Fassung der Anwendung, und die liest sie noch.
    """

    dependencies = [
        ("verwaltung", "0005_gestaltung"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    [
                        "UPDATE verwaltung_einstellungen SET mail_dns = '{}'",
                        "ALTER TABLE verwaltung_einstellungen "
                        "ALTER COLUMN mail_dns SET DEFAULT '{}'",
                        "DELETE FROM verwaltung_zustand WHERE bereich = 'zertifikat'",
                    ],
                    "ALTER TABLE verwaltung_einstellungen ALTER COLUMN mail_dns DROP DEFAULT",
                ),
            ],
            state_operations=[
                migrations.RemoveField(model_name="einstellungen", name="mail_dns"),
            ],
        ),
    ]
