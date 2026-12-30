import logging
import threading

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

logger = logging.getLogger(__name__)


def passwort_link(benutzer):
    pfad = reverse(
        "passwort_setzen",
        args=[
            urlsafe_base64_encode(force_bytes(benutzer.pk)),
            default_token_generator.make_token(benutzer),
        ],
    )
    # Die Adresse kommt aus der Konfiguration, nie aus der Anfrage.
    return settings.BASIS_URL + pfad


def _senden(betreff, text, an):
    try:
        send_mail(betreff, text, None, [an])
    except Exception:
        logger.exception("Eine E-Mail konnte nicht versendet werden")


def senden(vorlage, betreff, an, **werte):
    """Verschickt nach Abschluss der Transaktion im Hintergrund.

    So lässt sich an der Antwortzeit nicht ablesen, ob es ein Konto gibt.
    """
    text = render_to_string(f"konten/mail/{vorlage}.txt", {**werte, "basis": settings.BASIS_URL})
    transaction.on_commit(
        lambda: threading.Thread(target=_senden, args=(betreff, text, an)).start()
    )


def einladen(benutzer):
    senden(
        "einladung",
        "Dein Zugang zu HagenSicher",
        benutzer.email,
        benutzer=benutzer,
        link=passwort_link(benutzer),
    )


def zuruecksetzen(benutzer):
    senden(
        "zuruecksetzen",
        "Passwort für HagenSicher setzen",
        benutzer.email,
        benutzer=benutzer,
        link=passwort_link(benutzer),
    )
