from django import template
from django.urls import reverse

from verwaltung.models import Einstellungen

register = template.Library()


@register.simple_tag
def gestaltung():
    """Adressen von Farbschema und Logo. Sie ändern sich mit dem Inhalt, der Browser darf
    beides also bis zur nächsten Änderung behalten."""
    e = Einstellungen.laden()
    return {
        "css": reverse("farben", args=[f[1:] for f in e.farben()]),
        "logo": reverse("logo", args=[e.logo]) if e.logo else "",
    }
