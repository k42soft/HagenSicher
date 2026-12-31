from django import forms
from django.utils import timezone

from register.models import Person, geburtsdatum_pruefen, name_pruefen

OHNE_VERVOLLSTAENDIGUNG = {"autocomplete": "off"}


class Datumsfeld(forms.DateField):
    def __init__(self, **kwargs):
        super().__init__(
            widget=forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "date", "min": "1900-01-01", **OHNE_VERVOLLSTAENDIGUNG},
            ),
            input_formats=["%Y-%m-%d", "%d.%m.%Y"],
            validators=[geburtsdatum_pruefen],
            **kwargs,
        )

    def widget_attrs(self, widget):
        return {**super().widget_attrs(widget), "max": timezone.localdate().isoformat()}


def name(bezeichnung, **kwargs):
    return forms.CharField(
        label=bezeichnung,
        max_length=100,
        validators=[name_pruefen],
        widget=forms.TextInput(attrs=OHNE_VERVOLLSTAENDIGUNG),
        **kwargs,
    )


def freitext(bezeichnung, hinweis):
    return forms.CharField(
        label=bezeichnung,
        max_length=500,
        help_text=hinweis,
        widget=forms.Textarea(attrs={"rows": 3, **OHNE_VERVOLLSTAENDIGUNG}),
    )


class PersonFormular(forms.ModelForm):
    vorname = name("Vorname")
    nachname = name("Nachname")
    geburtsdatum = Datumsfeld(label="Geburtsdatum")
    grund = freitext(
        "Erfassungsgrund",
        "Alle Benutzer sehen diesen Text bei einem Treffer. Bitte keine sensiblen Angaben "
        "wie Gesundheit, Religion oder Herkunft eintragen.",
    )

    class Meta:
        model = Person
        fields = ["vorname", "nachname", "geburtsdatum", "grund"]


class AenderungFormular(PersonFormular):
    begruendung = freitext(
        "Begründung der Änderung", "Steht im Änderungsverlauf, den alle Benutzer sehen."
    )
    fassung = forms.IntegerField(widget=forms.HiddenInput)


class LoeschFormular(forms.Form):
    begruendung = freitext(
        "Begründung", "Steht nur im Audit. Bitte den Namen der Person nicht nennen."
    )


class AbfrageFormular(forms.Form):
    nachname = name("Nachname")
    vorname = name("Vorname", required=False)
    geburtsdatum = Datumsfeld(label="Geburtsdatum", required=False)
    # Die Beschriftung sagt, was clean() verlangt.
    vorname.zusatz = geburtsdatum.zusatz = "Vorname oder Geburtsdatum ist nötig"
    grund = freitext("Grund der Abfrage", "Auditoren sehen diesen Text zusammen mit der Abfrage.")

    def clean(self):
        daten = super().clean()
        fehlerfrei = not {"vorname", "geburtsdatum"} & self.errors.keys()
        if fehlerfrei and not daten.get("vorname") and not daten.get("geburtsdatum"):
            self.add_error(None, "Bitte zum Nachnamen auch Vorname oder Geburtsdatum angeben.")
        return daten
