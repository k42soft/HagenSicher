"""Rechteprüfung. Jede Seite nennt ihre erlaubten Rollen, sonst ist sie gesperrt."""

import time

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from audit.models import Eintrag, protokollieren
from konten.models import Benutzer

Rolle = Benutzer.Rolle
ALLE_ROLLEN = frozenset(Rolle)
MAX_SITZUNG = 12 * 60 * 60


def oeffentlich(view):
    view.erlaubt = "oeffentlich"
    return view


def nur_fuer(*rollen, ohne_faktor=False):
    """ohne_faktor: auch erreichbar, solange ein vorgeschriebener zweiter Faktor fehlt."""

    def markieren(view):
        view.erlaubt = frozenset(rollen)
        view.ohne_faktor = ohne_faktor
        return view

    return markieren


angemeldet = nur_fuer(*ALLE_ROLLEN)


class RechteMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        antwort = self.get_response(request)
        # Personendaten dürfen nicht im Zwischenspeicher des Browsers bleiben.
        # no-transform: Dienste wie Cloudflare ersetzen E-Mail-Adressen sonst durch „email protected“.
        antwort.headers.setdefault("Cache-Control", "no-store, no-transform")
        return antwort

    def process_view(self, request, view, args, kwargs):
        erlaubt = getattr(view, "erlaubt", None)
        if erlaubt == "oeffentlich":
            return None
        if erlaubt is None:
            raise PermissionDenied("Für diese Seite sind keine Rechte festgelegt.")
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
        if time.time() - request.session.get("beginn", 0) > MAX_SITZUNG:
            logout(request)
            return redirect(settings.LOGIN_URL)
        if request.user.rolle not in erlaubt:
            protokollieren(Eintrag.Art.VERWEIGERT, request.user, seite=request.resolver_match.route)
            raise PermissionDenied
        if (
            not view.ohne_faktor
            and not request.user.faktor_aktiv
            and request.user.faktor_ist_pflicht
        ):
            return redirect(reverse("faktor_einrichten"))
        return None
