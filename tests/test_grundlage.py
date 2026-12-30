import os
import subprocess
import sys
from ipaddress import ip_network

import pytest
from django.conf import settings
from django.db import DatabaseError, connection


@pytest.mark.django_db
def test_anmeldeseite(client):
    antwort = client.get("/anmelden/")
    assert antwort.status_code == 200
    assert "HagenSicher" in antwort.text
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
    assert client.get("/anmelden/", headers={"host": "fremd.example"}).status_code == 400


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


@pytest.mark.django_db
def test_nur_der_proxy_hat_zugriff(client, settings):
    def antwort(ip):
        return client.get("/anmelden/", REMOTE_ADDR=ip).status_code

    assert antwort("203.0.113.9") == 200
    settings.PROXY_NETZE = [ip_network("192.0.2.7"), ip_network("10.0.0.0/24")]
    assert [antwort(ip) for ip in ("192.0.2.7", "10.0.0.8", "127.0.0.1")] == [200] * 3
    assert antwort("203.0.113.9") == 403


@pytest.mark.django_db
def test_browser_darf_nur_eigene_inhalte_laden(client):
    kopf = client.get("/anmelden/").headers
    assert "default-src 'none'" in kopf["Content-Security-Policy"]
    assert kopf["X-Frame-Options"] == "DENY"
