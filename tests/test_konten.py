import re

import pyotp
import pytest
from conftest import PASSWORT
from django.contrib.staticfiles.finders import find
from django.core import mail
from django.core.management import CommandError, call_command
from django.db import DatabaseError, connection, transaction
from django.utils import timezone
from freezegun import freeze_time

from audit.models import Eintrag, protokollieren
from hagensicher.urls import urlpatterns
from konten.models import Benutzer
from konten.rechte import oeffentlich
from konten.views import faktor_adresse
from verwaltung.models import Einstellungen

pytestmark = pytest.mark.django_db
Art = Eintrag.Art

# Seite: erlaubte Rollen. Fehlt hier eine Seite, schlägt der Test unten fehl.
RECHTE = {
    "startseite": {"benutzer", "auditor", "admin"},
    "abmelden": {"benutzer", "auditor", "admin"},
    "konto": {"benutzer", "auditor", "admin"},
    "passwort_aendern": {"benutzer", "auditor", "admin"},
    "faktor_einrichten": {"benutzer", "auditor", "admin"},
    "faktor_aendern": {"benutzer", "auditor", "admin"},
    "benutzer_liste": {"admin"},
    "benutzer_neu": {"admin"},
    "benutzer_bearbeiten": {"admin"},
    "benutzer_aktion": {"admin"},
    "benutzer_ausscheiden": {"admin"},
    "abfrage": {"benutzer"},
    "erfassen": {"benutzer"},
    "eintrag_aendern": {"benutzer"},
    "eintrag_loeschen": {"benutzer"},
    "einstellungen": {"admin"},
    "aktualisierung": {"admin"},
    "einstellungen_bereich": {"admin"},
    "logo_aendern": {"admin"},
    "audit": {"auditor"},
}
OEFFENTLICH = {
    "zustand",
    "farben",
    "logo",
    "anmelden",
    "anmelden_code",
    "passwort_vergessen",
    "passwort_setzen",
}


def test_rechte_jeder_seite():
    for eintrag in urlpatterns:
        erlaubt = eintrag.callback.erlaubt
        if erlaubt == "oeffentlich":
            assert eintrag.name in OEFFENTLICH
        else:
            assert erlaubt == RECHTE[eintrag.name], eintrag.name


def test_seite_ohne_rechte_ist_gesperrt(rf, konto):
    from django.core.exceptions import PermissionDenied

    from konten.rechte import RechteMiddleware

    anfrage = rf.get("/")
    anfrage.user = konto("admin")
    middleware = RechteMiddleware(lambda r: None)
    with pytest.raises(PermissionDenied):
        middleware.process_view(anfrage, lambda r: None, (), {})
    assert middleware.process_view(anfrage, oeffentlich(lambda r: None), (), {}) is None


@pytest.mark.parametrize("rolle", ["benutzer", "auditor"])
def test_verwaltung_nur_fuer_admins(als, rolle):
    c = als(rolle)
    for pfad in ("/benutzer/", "/benutzer/neu/", f"/benutzer/{c.benutzer.pk}/"):
        assert c.get(pfad).status_code == 403
    assert c.post(f"/benutzer/{c.benutzer.pk}/sperren/").status_code == 403
    assert Eintrag.objects.filter(art=Art.VERWEIGERT, benutzer=c.benutzer).count() == 4


def test_ohne_anmeldung_zur_anmeldeseite(client):
    antwort = client.get("/benutzer/")
    assert antwort.url == "/anmelden/?next=/benutzer/"


def test_seiten_werden_weder_gespeichert_noch_unterwegs_veraendert(als):
    assert als().get("/abfrage/").headers["Cache-Control"] == "no-store, no-transform"


# ------------------------------------------------------------------ Anmeldung


def test_anmelden_und_abmelden(als):
    c = als()
    assert c.get("/konto/").status_code == 200
    assert c.get("/abmelden/").status_code == 405
    c.post("/abmelden/")
    assert c.get("/konto/").status_code == 302
    arten = list(Eintrag.objects.order_by("id").values_list("art", flat=True))
    assert arten == [Art.ANMELDUNG, Art.ABMELDUNG]


def test_fremdes_ziel_nach_anmeldung_wird_ignoriert(client, konto):
    daten = {"email": konto().email.upper(), "passwort": PASSWORT}
    assert client.post("/anmelden/?next=https://boese.example/", daten).url == "/"


def test_meldung_verraet_kein_konto(client, konto):
    texte = set()
    for email in (konto().email, "niemand@example.com", konto(is_active=False).email):
        antwort = client.post("/anmelden/", {"email": email, "passwort": "falsch"})
        ohne_eingabe = antwort.text.replace(email, "")
        texte.add(re.sub(r'csrfmiddlewaretoken" value="\w+"', "", ohne_eingabe))
    assert len(texte) == 1


def test_sperre_nach_fehlversuchen(client, konto):
    benutzer = konto()
    richtig = {"email": benutzer.email, "passwort": PASSWORT}
    for _ in range(5):
        client.post("/anmelden/", {**richtig, "passwort": "falsch"})
    assert client.post("/anmelden/", richtig).status_code == 200
    assert Eintrag.objects.filter(art=Art.KONTO_GESPERRT, benutzer=benutzer).exists()
    with freeze_time(timezone.now() + timezone.timedelta(minutes=16)):
        assert client.post("/anmelden/", richtig).status_code == 302


def test_sitzung_endet_ohne_aktivitaet_und_nach_zwoelf_stunden(als):
    beginn = timezone.now()
    with freeze_time(beginn) as uhr:
        c = als()
        uhr.tick(29 * 60)
        assert c.get("/konto/").status_code == 200
        uhr.tick(31 * 60)
        assert c.get("/konto/").status_code == 302
        c = als(c.benutzer)
        for _ in range(26):
            uhr.tick(28 * 60)
            letzte = c.get("/konto/").status_code
        assert letzte == 302


def test_gesperrtes_konto_fliegt_sofort_raus(als):
    c = als()
    Benutzer.objects.filter(pk=c.benutzer.pk).update(is_active=False)
    assert c.get("/konto/").status_code == 302


# ------------------------------------------------------------------- Passwort


def link_aus(nachricht):
    return re.search(r"http\S+(/passwort-setzen/\S+)", nachricht.body)[1]


def neues_passwort(client, link, passwort="Leuchtturm-Kaffee-7"):  # noqa: S107
    ziel = client.get(link).url
    return client.post(ziel, {"neu": passwort, "wiederholung": passwort}), ziel


def test_passwort_zuruecksetzen(client, konto, django_capture_on_commit_callbacks):
    benutzer = konto()
    with django_capture_on_commit_callbacks(execute=True):
        bekannt = client.post("/passwort-vergessen/", {"email": benutzer.email})
        unbekannt = client.post("/passwort-vergessen/", {"email": "niemand@example.com"})
        client.post("/passwort-vergessen/", {"email": benutzer.email})
    assert bekannt.text == unbekannt.text
    assert [m.to for m in mail.outbox] == [[benutzer.email]]
    link = link_aus(mail.outbox[0])
    assert neues_passwort(client, link)[0].url == "/anmelden/"
    benutzer.refresh_from_db()
    assert benutzer.check_password("Leuchtturm-Kaffee-7")
    # Der Link gilt nur einmal.
    assert neues_passwort(client, link)[0].status_code == 410


def test_link_laeuft_ab(client, konto, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        client.post("/passwort-vergessen/", {"email": konto().email})
    with freeze_time(timezone.now() + timezone.timedelta(hours=26)):
        assert neues_passwort(client, link_aus(mail.outbox[0]))[0].status_code == 410


@pytest.mark.parametrize("schlecht", ["zu-kurz", "1234567890123", "password1234", "Mustermensch1"])
def test_schwache_passwoerter(als, schlecht):
    c = als()
    c.benutzer.nachname = "Mustermensch"
    c.benutzer.save()
    daten = {"passwort": PASSWORT, "neu": schlecht, "wiederholung": schlecht}
    assert c.post("/konto/passwort/", daten).status_code == 200


def test_neues_passwort_beendet_andere_sitzungen(als):
    c = als()
    andere = als(c.benutzer)
    neu = "Leuchtturm-Kaffee-7"
    daten = {"passwort": PASSWORT, "neu": neu, "wiederholung": neu}
    assert c.post("/konto/passwort/", daten).status_code == 302
    assert c.get("/konto/").status_code == 200
    assert andere.get("/konto/").status_code == 302


# -------------------------------------------------------------- Zweiter Faktor


def faktor_einrichten(c):
    c.get("/konto/zweiter-faktor/")
    geheimnis = c.session["neues_geheimnis"]
    antwort = c.post("/konto/zweiter-faktor/", {"code": pyotp.TOTP(geheimnis).now()})
    codes = re.findall(r"<code>([0-9a-f-]{19})</code>", antwort.text)
    assert len(codes) == 10
    return pyotp.TOTP(geheimnis), codes


def test_zweiter_faktor(als, client):
    with freeze_time(timezone.now()) as uhr:
        c = als()
        assert c.post("/konto/zweiter-faktor/", {"code": "000000"}).status_code == 200
        c.benutzer.refresh_from_db()
        assert not c.benutzer.faktor_aktiv
        totp, codes = faktor_einrichten(c)
        daten = {"email": c.benutzer.email, "passwort": PASSWORT}

        def mit_code(code):
            assert client.post("/anmelden/", daten).url == "/anmelden/code/"
            assert client.get("/konto/").status_code == 302
            ok = client.post("/anmelden/code/", {"code": code}).status_code == 302
            client.post("/abmelden/")
            return ok

        # Der Code vom Einrichten ist schon verbraucht.
        assert not mit_code(totp.now())
        uhr.tick(60)
        assert mit_code(totp.now())
        assert not mit_code(totp.now())
        assert mit_code(codes[0].upper())
        assert not mit_code(codes[0])


def test_falsche_codes_sperren_das_konto(als, client):
    c = als()
    _, codes = faktor_einrichten(c)
    client.post("/anmelden/", {"email": c.benutzer.email, "passwort": PASSWORT})
    for _ in range(5):
        client.post("/anmelden/code/", {"code": "000000"})
    assert client.post("/anmelden/code/", {"code": codes[0]}).url == "/anmelden/"
    assert client.get("/konto/").status_code == 302


@pytest.mark.parametrize(
    ("stufe", "betroffen"),
    [
        ("keine", set()),
        ("admin_auditor", {"admin", "auditor"}),
        ("alle", {"admin", "auditor", "benutzer"}),
    ],
)
def test_pflicht_zum_zweiten_faktor(als, stufe, betroffen):
    call_command("faktor_pflicht", stufe)
    for rolle in ("admin", "auditor", "benutzer"):
        antwort = als(rolle).get("/konto/")
        if rolle in betroffen:
            assert antwort.url == "/konto/zweiter-faktor/"
        else:
            assert antwort.status_code == 200


# ---------------------------------------------------------- Benutzerverwaltung

NEU = {
    "vorname": "Zoë",
    "nachname": "Beispiel",
    "email": "Zoe@Example.com",
    "orgakennziffer": " A-17 ",
    "rolle": "benutzer",
}


def test_benutzer_anlegen_und_einladen(als, client, django_capture_on_commit_callbacks):
    admin = als("admin")
    with django_capture_on_commit_callbacks(execute=True):
        assert admin.post("/benutzer/neu/", NEU).status_code == 302
    neu = Benutzer.objects.get(email="zoe@example.com")
    assert neu.orgakennziffer == "A-17"
    assert mail.outbox[0].to == ["zoe@example.com"]
    assert neues_passwort(client, link_aus(mail.outbox[0]))[0].status_code == 302
    daten = {"email": "zoe@example.com", "passwort": "Leuchtturm-Kaffee-7"}
    assert client.post("/anmelden/", daten).status_code == 302


def test_kennziffer_wird_nie_neu_vergeben(als, konto):
    admin = als("admin")
    alt = konto(orgakennziffer="B-1")
    assert "gehört schon" in admin.post("/benutzer/neu/", {**NEU, "orgakennziffer": "b-1"}).text
    alt.orgakennziffer = "B-2"
    alt.save()
    assert "gehört schon" in admin.post("/benutzer/neu/", {**NEU, "orgakennziffer": "B-1"}).text


def test_adressaenderung_benachrichtigt_alte_adresse(
    als, konto, django_capture_on_commit_callbacks
):
    admin, ziel = als("admin"), konto()
    alt = ziel.email
    daten = {
        "vorname": ziel.vorname,
        "nachname": ziel.nachname,
        "email": "neu@example.com",
        "orgakennziffer": ziel.orgakennziffer,
        "rolle": "auditor",
    }
    with django_capture_on_commit_callbacks(execute=True):
        admin.post(f"/benutzer/{ziel.pk}/", daten)
    assert mail.outbox[0].to == [alt]
    eintrag = Eintrag.objects.get(art=Art.KONTO_GEAENDERT)
    assert eintrag.angaben["felder"] == {
        "email": [alt, "neu@example.com"],
        "rolle": ["benutzer", "auditor"],
    }


def test_eigenes_konto_ist_geschuetzt(als):
    admin = als("admin")
    ich = admin.benutzer
    daten = {
        "vorname": "Neu",
        "nachname": ich.nachname,
        "email": ich.email,
        "orgakennziffer": ich.orgakennziffer,
        "rolle": "benutzer",
    }
    admin.post(f"/benutzer/{ich.pk}/", daten)
    admin.post(f"/benutzer/{ich.pk}/sperren/")
    ich.refresh_from_db()
    assert (ich.vorname, ich.rolle, ich.is_active) == ("Neu", "admin", True)


def test_admin_entfernt_zweiten_faktor(als):
    c = als()
    faktor_einrichten(c)
    als("admin").post(f"/benutzer/{c.benutzer.pk}/faktor/")
    c.benutzer.refresh_from_db()
    assert not c.benutzer.faktor_aktiv
    assert not c.benutzer.codes.exists()


# ------------------------------------------------------------ Audit und Server


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE audit_eintrag SET grund = 'x'",
        "DELETE FROM audit_eintrag",
        "TRUNCATE audit_eintrag",
    ],
)
def test_datenbank_schuetzt_das_audit(sql):
    protokollieren(Art.ANMELDUNG)
    with pytest.raises(DatabaseError, match="geschützt"), transaction.atomic():
        connection.cursor().execute("SET CONSTRAINTS ALL IMMEDIATE")
        connection.cursor().execute(sql)
    assert Eintrag.objects.count() == 1


def test_abgelaufene_audit_eintraege_sind_loeschbar():
    einstellungen = Einstellungen.laden()
    with freeze_time(timezone.now() - timezone.timedelta(days=100)):
        protokollieren(Art.ANMELDUNG)
    with pytest.raises(DatabaseError), transaction.atomic():
        Eintrag.objects.all().delete()
    einstellungen.audit_frist_tage = 99
    einstellungen.save()
    Eintrag.objects.all().delete()
    assert not Eintrag.objects.exists()


def test_befehle_auf_dem_server(client, capsys):
    angaben = ["--email=chef@example.com", "--vorname=A", "--nachname=B", "--orgakennziffer=1"]
    call_command("admin_anlegen", *angaben)
    link = capsys.readouterr().out.strip().removeprefix("http://localhost:8000")
    assert neues_passwort(client, link)[0].status_code == 302
    with pytest.raises(CommandError):
        call_command("admin_anlegen", *angaben)
    call_command("passwort_link", "Chef@example.com")
    assert "/passwort-setzen/" in capsys.readouterr().out
    with pytest.raises(CommandError):
        call_command("passwort_link", "niemand@example.com")


def test_stil_vorhanden():
    assert find("stil.css")


def test_adresse_fuer_authenticator_apps(settings):
    settings.BASIS_URL = "https://register.example.de"
    adresse = faktor_adresse("ABCDEFGH" * 4, "vor+nach@example.de")
    assert adresse == (
        "otpauth://totp/register.example.de:vor%2Bnach@example.de"
        f"?secret={'ABCDEFGH' * 4}&digits=6&period=30&issuer=register.example.de"
    )
    assert pyotp.parse_uri(adresse).name == "vor+nach@example.de"


def test_schluessel_laesst_sich_kopieren_und_oeffnen(als):
    c = als()
    seite = c.get("/konto/zweiter-faktor/").text
    geheimnis = c.session["neues_geheimnis"]
    assert f'id="schluessel" value="{geheimnis}"' in seite
    assert 'href="apple-otpauth://totp/localhost:' in seite
