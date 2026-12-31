from django import forms
from django.contrib.auth import password_validation

from konten.models import Benutzer, VergebeneKennziffer


class AnmeldeFormular(forms.Form):
    email = forms.EmailField(
        label="E-Mail",
        widget=forms.EmailInput(attrs={"autocomplete": "username", "autofocus": True}),
    )
    passwort = forms.CharField(
        label="Passwort",
        strip=False,
        max_length=1000,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )


class CodeFormular(forms.Form):
    code = forms.CharField(
        label="Code",
        max_length=40,
        widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "autofocus": True}),
    )


class MitBenutzer(forms.Form):
    def __init__(self, benutzer, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.benutzer = benutzer


class PasswortBestaetigung(MitBenutzer):
    passwort = forms.CharField(
        label="Dein Passwort",
        strip=False,
        max_length=1000,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def clean_passwort(self):
        wert = self.cleaned_data["passwort"]
        if not self.benutzer.check_password(wert):
            raise forms.ValidationError("Das Passwort stimmt nicht.")
        return wert


class NeuesPasswort(MitBenutzer):
    neu = forms.CharField(
        label="Neues Passwort",
        strip=False,
        max_length=1000,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    wiederholung = forms.CharField(
        label="Neues Passwort wiederholen",
        strip=False,
        max_length=1000,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, benutzer, *args, **kwargs):
        super().__init__(benutzer, *args, **kwargs)
        self.fields["neu"].help_text = " ".join(
            password_validation.password_validators_help_texts()
        )

    def clean(self):
        daten = super().clean()
        neu = daten.get("neu")
        if neu and daten.get("wiederholung") and neu != daten["wiederholung"]:
            self.add_error("wiederholung", "Die beiden Passwörter sind verschieden.")
        elif neu:
            try:
                password_validation.validate_password(neu, self.benutzer)
            except forms.ValidationError as fehler:
                self.add_error("neu", fehler)
        return daten


class PasswortAendern(PasswortBestaetigung, NeuesPasswort):
    field_order = ["passwort", "neu", "wiederholung"]


class EmailFormular(forms.Form):
    email = forms.EmailField(
        label="E-Mail", widget=forms.EmailInput(attrs={"autocomplete": "username"})
    )


class BenutzerFormular(forms.ModelForm):
    class Meta:
        model = Benutzer
        fields = ["vorname", "nachname", "email", "orgakennziffer", "rolle"]

    def __init__(self, *args, eigenes_konto=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["orgakennziffer"].help_text = "Gehört zu genau einer Person."
        if eigenes_konto:
            self.fields["rolle"].disabled = True
            self.fields["rolle"].help_text = "Die eigene Rolle lässt sich nicht ändern."

    def clean_email(self):
        return self.cleaned_data["email"].lower()

    def clean_orgakennziffer(self):
        wert = self.cleaned_data["orgakennziffer"]
        vergeben = VergebeneKennziffer.objects.filter(wert=wert.lower())
        if any(v.benutzer_id is None or v.benutzer_id != self.instance.pk for v in vergeben):
            raise forms.ValidationError(
                "Diese Orgakennziffer gehört schon zu einer anderen Person oder war es früher."
            )
        return wert
