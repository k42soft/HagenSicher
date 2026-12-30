from django.core.exceptions import ValidationError

from verwaltung.models import Einstellungen


class Mindestlaenge:
    """Wie Djangos MinimumLengthValidator, aber in der Verwaltung einstellbar."""

    def validate(self, password, user=None):
        laenge = Einstellungen.laden().passwort_laenge
        if len(password) < laenge:
            raise ValidationError(f"Das Passwort braucht mindestens {laenge} Zeichen.")

    def get_help_text(self):
        laenge = Einstellungen.laden().passwort_laenge
        return f"Das Passwort braucht mindestens {laenge} Zeichen."
