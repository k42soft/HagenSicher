import itertools

import pytest

from konten import nachrichten
from konten.models import Benutzer

PASSWORT = "Regenschirm-Wolke-42"  # noqa: S105
zaehler = itertools.count(1)


@pytest.fixture(autouse=True)
def testumgebung(settings, monkeypatch, tmp_path):
    settings.SICHERUNG_ORDNER = str(tmp_path / "sicherungen")
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }

    class Sofort:
        """Ersetzt den Hintergrund-Thread, damit Tests E-Mails sofort sehen."""

        def __init__(self, target, args=()):
            self.start = lambda: target(*args)

    monkeypatch.setattr("konten.nachrichten.threading.Thread", Sofort)
    # Der Ersatz läuft in der Datenbankverbindung des Tests, die offen bleiben muss.
    monkeypatch.setattr("konten.nachrichten._im_hintergrund", nachrichten._senden)


@pytest.fixture
def konto(db):
    def anlegen(rolle="benutzer", **werte):
        n = next(zaehler)
        werte = {
            "email": f"person{n}@example.com",
            "vorname": "Test",
            "nachname": f"Person{n}",
            "orgakennziffer": f"OKZ-{n}",
            "rolle": rolle,
            **werte,
        }
        neu = Benutzer(**werte)
        neu.set_password(PASSWORT)
        neu.save()
        return neu

    return anlegen


@pytest.fixture
def als(konto, client_factory):
    """Liefert einen angemeldeten Client für eine Rolle oder ein Konto."""

    def anmelden(wer="benutzer"):
        benutzer = konto(wer) if isinstance(wer, str) else wer
        c = client_factory()
        antwort = c.post("/anmelden/", {"email": benutzer.email, "passwort": PASSWORT})
        assert antwort.status_code == 302, antwort.text
        c.benutzer = benutzer
        return c

    return anmelden


@pytest.fixture
def client_factory():
    from django.test import Client

    return Client
