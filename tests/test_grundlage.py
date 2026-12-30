import os
import subprocess
import sys

import pytest
from django.conf import settings
from django.db import DatabaseError, connection


@pytest.fixture(autouse=True)
def einfache_statische_dateien(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def test_startseite(client):
    antwort = client.get("/")
    assert antwort.status_code == 200
    assert "Personenregister" in antwort.text
    assert '<html lang="de">' in antwort.text


@pytest.mark.django_db
def test_zustand_ok(client):
    antwort = client.get("/zustand/")
    assert antwort.status_code == 200
    assert antwort.json() == {"status": "ok"}


def test_zustand_ohne_datenbank_verraet_nichts(client, monkeypatch):
    def fehler():
        raise DatabaseError("geheimer Hostname")

    monkeypatch.setattr(connection, "cursor", fehler)
    antwort = client.get("/zustand/")
    assert antwort.status_code == 503
    assert antwort.json() == {"status": "gestört"}


def test_fremder_hostname_wird_abgelehnt(client):
    assert client.get("/", headers={"host": "fremd.example"}).status_code == 400


@pytest.mark.parametrize("name", ["HS_SECRET_KEY", "HS_DB_PASSWORD"])
def test_start_ohne_geheimnis_schlaegt_fehl(name):
    umgebung = {k: v for k, v in os.environ.items() if k != name}
    ergebnis = subprocess.run(  # noqa: S603
        [sys.executable, "manage.py", "check"],
        cwd=settings.BASE_DIR,
        env=umgebung,
        capture_output=True,
        text=True,
    )
    assert ergebnis.returncode != 0
    assert name in ergebnis.stderr
