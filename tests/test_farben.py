import base64
import re

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from audit.models import Eintrag
from hagensicher.farben import FLAECHE, SCHRIFT, kontrast, schema
from tests.test_verwaltung import eingaben
from verwaltung.models import Einstellungen, Logo


def css_adresse(client, seite="/anmelden/"):
    return re.search(r'href="(/farben/[^"]+)"', client.get(seite).text)[1]


@pytest.mark.django_db
def test_standardfarben_gelten_schon_vor_der_anmeldung(client):
    adresse = css_adresse(client)
    assert adresse == "/farben/002D72-0072CE-FFCD00.css"
    antwort = client.get(adresse)
    assert antwort["Content-Type"] == "text/css"
    assert "immutable" in antwort["Cache-Control"]
    assert "--primaer: #002D72;" in antwort.text
    assert "--akzent: #FFCD00;" in antwort.text


@pytest.mark.django_db
def test_admin_aendert_farben(als, client):
    admin = als("admin")
    assert (
        admin.post("/einstellungen/gestaltung/", eingaben(farbe_primaer="#aa1122")).status_code
        == 302
    )
    assert Einstellungen.laden().farbe_primaer == "#AA1122"
    assert css_adresse(client) == "/farben/AA1122-0072CE-FFCD00.css"
    eintrag = Eintrag.objects.get(art=Eintrag.Art.EINSTELLUNG)
    assert eintrag.angaben == {"felder": {"farbe_primaer": ["#002D72", "#AA1122"]}}
    # Nur eine andere Schreibweise ist keine Änderung.
    admin.post("/einstellungen/gestaltung/", eingaben(farbe_primaer="#aa1122"))
    assert Eintrag.objects.filter(art=Eintrag.Art.EINSTELLUNG).count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("falsch", ["", "red", "#12345", "#1234567", "#12345G", "#123;}"])
def test_ungueltige_farbe(als, falsch):
    assert (
        als("admin").post("/einstellungen/gestaltung/", eingaben(farbe_akzent=falsch)).status_code
        == 200
    )
    assert Einstellungen.laden().farbe_akzent == "#FFCD00"


@pytest.mark.parametrize(
    "farbe", ["#002D72", "#0072CE", "#FFCD00", "#FFFFFF", "#000000", "#808080", "#FF0000"]
)
def test_jede_farbe_bleibt_lesbar(farbe):
    s = schema(farbe, farbe, farbe)
    assert s["primaer"] == s["akzent"] == farbe
    assert kontrast(s["primaer"], s["auf-primaer"]) >= SCHRIFT
    for modus in (0, 1):
        assert kontrast(s["knopf"][modus], s["auf-knopf"][modus]) >= SCHRIFT
        for grund in (s["seite"][modus], s["karte"][modus]):
            assert kontrast(s["titel"][modus], grund) >= SCHRIFT
            assert kontrast(s["link"][modus], grund) >= SCHRIFT
            assert kontrast(s["knopf"][modus], grund) >= FLAECHE


# ------------------------------------------------------------------------ Logo

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 2"><path d="M0 0h4v2z"/></svg>'
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def hochladen(client, inhalt, name="logo.svg"):
    return client.post(
        "/einstellungen/logo/", {"logo": SimpleUploadedFile(name, inhalt)}, follow=True
    )


@pytest.mark.django_db
@pytest.mark.parametrize(("inhalt", "art"), [(SVG, "image/svg+xml"), (PNG, "image/png")])
def test_logo_hochladen_und_entfernen(als, client, inhalt, art):
    admin = als("admin")
    # Der Name der Datei spielt keine Rolle.
    assert "Das Logo ist gespeichert." in hochladen(admin, inhalt, "../x.html").text
    adresse = re.search(r'src="(/logo/[^"]+)"', client.get("/anmelden/").text)[1]
    antwort = client.get(adresse)
    assert (antwort.content, antwort["Content-Type"]) == (inhalt, art)
    assert "sandbox" in antwort["Content-Security-Policy"]
    assert "script" not in antwort["Content-Security-Policy"]
    assert antwort["X-Content-Type-Options"] == "nosniff"
    assert "Logo" in als("auditor").get("/audit/", {"art": "einstellung"}).text

    admin.post("/einstellungen/logo/", {"entfernen": "1"})
    assert "/logo/" not in client.get("/anmelden/").text
    assert client.get(adresse).status_code == 404
    assert not Logo.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "inhalt",
    [
        b"",
        b"GIF89a",
        b"<html/>",
        PNG[:40],
        SVG + b"<x",
        SVG.replace(b"<path", b"<script>alert(1)</script><path"),
        SVG.replace(b"<path", b"<path onclick='x'"),
        SVG.replace(b"<path", b"<a href='java\nscript:x'/><path"),
        SVG.replace(b"<path", b"<foreignObject/><path"),
        b'<!DOCTYPE svg [<!ENTITY a "b">]>' + SVG,
        SVG + b" " * 500 * 1024,
    ],
)
def test_unzulaessiges_logo(als, inhalt):
    assert 'class="meldung error"' in hochladen(als("admin"), inhalt).text
    assert Einstellungen.laden().logo == ""
    assert not Logo.objects.exists()


@pytest.mark.django_db
def test_logo_aendern_nur_administratoren(als):
    for rolle in ("benutzer", "auditor"):
        assert hochladen(als(rolle), SVG).status_code == 403
    assert not Logo.objects.exists()
