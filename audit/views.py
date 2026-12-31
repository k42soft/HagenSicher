from django import forms
from django.core.exceptions import FieldDoesNotExist
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_safe

from audit.models import Eintrag
from konten.models import Benutzer
from konten.rechte import Rolle, nur_fuer
from verwaltung.models import Einstellungen


class Filter(forms.Form):
    von = forms.DateField(
        label="Von", required=False, widget=forms.DateInput(attrs={"type": "date"})
    )
    bis = forms.DateField(
        label="Bis", required=False, widget=forms.DateInput(attrs={"type": "date"})
    )
    art = forms.ChoiceField(
        label="Aktion", required=False, choices=[("", "Alle"), *Eintrag.Art.choices]
    )
    benutzer = forms.ModelChoiceField(
        label="Benutzer", required=False, queryset=Benutzer.objects.all(), empty_label="Alle"
    )
    kennziffer = forms.CharField(label="Orgakennziffer", required=False, max_length=50)

    def anwenden(self, eintraege):
        d = self.cleaned_data
        if d.get("von"):
            eintraege = eintraege.filter(zeitpunkt__date__gte=d["von"])
        if d.get("bis"):
            eintraege = eintraege.filter(zeitpunkt__date__lte=d["bis"])
        if d.get("art"):
            eintraege = eintraege.filter(art=d["art"])
        if d.get("benutzer"):
            eintraege = eintraege.filter(benutzer=d["benutzer"])
        if d.get("kennziffer"):
            eintraege = eintraege.filter(orgakennziffer__iexact=d["kennziffer"])
        return eintraege


BEZEICHNUNGEN = {
    "angezeigt": "Gezeigte Einträge",
    "anzahl": "Treffer",
    "audit": "Aus dem Audit gelöscht",
    "eintrag": "Eintrag",
    "fassung": "Bisherige Fassung",
    "felder": "Geändert",
    "geburtsdatum": "Geburtsdatum",
    "kennziffer": "Orgakennziffer",
    "konto": "Konto",
    "nachname": "Nachname",
    "register": "Aus dem Register gelöscht",
    "rolle": "Rolle",
    "ergebnis": "Ergebnis",
    "datei": "Datei",
    "seite": "Seite",
    "vorname": "Vorname",
    "weg": "Weg",
}


def bezeichnung(feld):
    if feld in BEZEICHNUNGEN:
        return BEZEICHNUNGEN[feld]
    try:
        return Einstellungen._meta.get_field(feld).verbose_name
    except FieldDoesNotExist:
        return feld.replace("_", " ").capitalize()


def lesbar(schluessel, wert, konten):
    """Bringt die Angaben eines Eintrags in Zeilen aus Bezeichnung und Text."""
    if schluessel == "suche":
        for feld, inhalt in wert.items():
            if feld == "geburtsdatum":
                inhalt = ".".join(reversed(inhalt.split("-")))
            yield BEZEICHNUNGEN.get(feld, feld), inhalt
    elif schluessel == "konto":
        yield "Konto", konten.get(wert, f"Nr. {wert}")
    elif isinstance(wert, dict):
        for feld, inhalt in wert.items():
            if isinstance(inhalt, list) and len(inhalt) == 2:
                inhalt = f"{inhalt[0]} → {inhalt[1]}"
            yield bezeichnung(feld), inhalt
    elif isinstance(wert, list):
        yield BEZEICHNUNGEN.get(schluessel, schluessel), ", ".join(map(str, wert)) or "keine"
    else:
        yield BEZEICHNUNGEN.get(schluessel, schluessel.capitalize()), wert


@nur_fuer(Rolle.AUDITOR)
@require_safe
def liste(request):
    formular = Filter(request.GET or None)
    eintraege = Eintrag.objects.select_related("benutzer")
    if formular.is_bound:
        eintraege = formular.anwenden(eintraege) if formular.is_valid() else eintraege.none()
    seite = Paginator(eintraege, 50).get_page(request.GET.get("seite"))
    konten = {b.pk: str(b) for b in Benutzer.objects.all()}
    for e in seite:
        e.zeilen = [z for k, w in e.angaben.items() for z in lesbar(k, w, konten)]
    werte = request.GET.copy()
    werte.pop("seite", None)
    return render(
        request,
        "audit/liste.html",
        {
            "formular": formular,
            "seite": seite,
            "filter": werte.urlencode(),
            "heute": timezone.localdate(),
        },
    )
