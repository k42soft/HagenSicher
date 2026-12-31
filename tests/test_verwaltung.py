import datetime
import getpass
import os
import re
import shutil
import socket
import ssl
import subprocess
import time
from unittest.mock import Mock

import pytest
from django.core import mail
from django.core.management import CommandError, call_command
from django.utils import timezone
from freezegun import freeze_time

from audit.models import Eintrag, protokollieren
from konten.models import Benutzer
from konten.nachrichten import sofort_senden
from register.models import Aenderung, Person
from verwaltung.models import Einstellungen, GeloeschteNummer, Zustand
from verwaltung.sicherung import (
    SicherungFehler,
    gpg,
    oeffentlicher_schluessel,
    saeubern,
    vorbereiten,
)
from verwaltung.ueberwachung import uebersicht, zertifikat_pruefen
from verwaltung.views import BEREICHE

pytestmark = pytest.mark.django_db
Art = Eintrag.Art


def eingaben(**neu):
    e = Einstellungen.laden()
    felder = [f.name for f in Einstellungen._meta.fields if f.editable and f.name != "id"]
    return {**{f: getattr(e, f) for f in felder}, **neu}


@pytest.fixture
def person(konto):
    def vor(tage):
        wer = konto()
        p = Person.objects.create(
            vorname="Test",
            nachname="Beispiel",
            geburtsdatum=datetime.date(1990, 1, 1),
            grund="x",
            erfasst_von=wer,
            orgakennziffer=wer.orgakennziffer,
        )
        Person.objects.filter(pk=p.pk).update(
            erfasst_am=timezone.now() - timezone.timedelta(days=tage)
        )
        Aenderung.objects.create(
            person=p, benutzer=wer, orgakennziffer="1", feld="grund", alt="a", neu="b"
        )
        return p

    return vor


def test_standard_ist_ein_jahr():
    e = Einstellungen.laden()
    assert (e.register_frist_tage, e.audit_frist_tage) == (365, 365)


def test_einstellungen_gelten_sofort_und_stehen_im_audit(als):
    admin = als("admin")
    assert admin.post("/einstellungen/abfragen/", eingaben(max_treffer=3)).status_code == 302
    assert Einstellungen.laden().max_treffer == 3
    eintrag = Eintrag.objects.get(art=Art.EINSTELLUNG)
    assert (eintrag.benutzer, eintrag.angaben) == (
        admin.benutzer,
        {"felder": {"max_treffer": [10, 3]}},
    )
    assert "Höchste Trefferzahl" in als("auditor").get("/audit/").text


@pytest.mark.parametrize(
    ("bereich", "falsch"),
    [
        ("speicherfristen", {"register_frist_tage": 0}),
        ("speicherfristen", {"audit_frist_tage": 29}),
        ("anmeldung", {"passwort_laenge": 4}),
    ],
)
def test_unsinnige_werte(als, bereich, falsch):
    assert als("admin").post(f"/einstellungen/{bereich}/", eingaben(**falsch)).status_code == 200
    assert not Eintrag.objects.filter(art=Art.EINSTELLUNG).exists()


def test_verkuerzen_warnt_mit_anzahl(als, person):
    for tage in (10, 40, 50):
        person(tage)
    admin = als("admin")
    daten = eingaben(register_frist_tage=30)
    antwort = admin.post("/einstellungen/speicherfristen/", daten)
    assert "<strong>2</strong> Einträge im Personenregister" in antwort.text
    assert Einstellungen.laden().register_frist_tage == 365
    assert (
        admin.post("/einstellungen/speicherfristen/", {**daten, "bestaetigt": "1"}).status_code
        == 302
    )
    assert Einstellungen.laden().register_frist_tage == 30
    call_command("loeschlauf")
    assert Person.objects.count() == 1
    # Verlängern braucht keine Bestätigung.
    assert (
        admin.post("/einstellungen/speicherfristen/", eingaben(register_frist_tage=60)).status_code
        == 302
    )


def test_loeschlauf_an_der_grenze(person):
    behalten, weg = person(364), person(365)
    with freeze_time(timezone.now() - timezone.timedelta(days=364)):
        jung = protokollieren(Art.ANMELDUNG)
    with freeze_time(timezone.now() - timezone.timedelta(days=366)):
        alt = protokollieren(Art.ANMELDUNG)
    call_command("taeglich")
    assert list(Person.objects.all()) == [behalten]
    assert not Aenderung.objects.filter(person_id=weg.pk).exists()
    assert Eintrag.objects.filter(pk=jung.pk).exists()
    assert not Eintrag.objects.filter(pk=alt.pk).exists()
    lauf = Eintrag.objects.get(art=Art.LOESCHLAUF)
    assert lauf.angaben == {"felder": {"register": 1, "audit": 1}}


# ------------------------------------------------------------- Datensicherung


@pytest.fixture
def sicherungsordner(settings, tmp_path):
    settings.SICHERUNG_ORDNER = str(tmp_path / "sicherungen")
    settings.SICHERUNG_KENNWORT = "geheim"  # noqa: S105
    return tmp_path / "sicherungen"


def falscher_dump(tmp_path, monkeypatch, ende=0, inhalt="inhalt-der-datenbank"):
    """pg_dump der Testumgebung kann älter sein als die Datenbank, deshalb ein Ersatz."""
    programm = tmp_path / "pg_dump"
    (tmp_path / "inhalt").write_text(inhalt + "\n")
    programm.write_text(f"#!/bin/sh\ncat {tmp_path / 'inhalt'}\nexit {ende}\n")
    programm.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")


def test_sicherung_ist_verschluesselt(sicherungsordner, tmp_path, monkeypatch):
    falscher_dump(tmp_path, monkeypatch)
    call_command("sicherung")
    (datei,) = sicherungsordner.glob("*.gpg")
    assert b"inhalt" not in datei.read_bytes()
    assert "PRIVATE" not in oeffentlicher_schluessel()
    entschluesselt = gpg("--homedir", tmp_path, "--decrypt", datei, stdout=subprocess.PIPE)
    assert entschluesselt.communicate()[0] == b"inhalt-der-datenbank\n"
    assert Zustand.objects.get(bereich="sicherung").in_ordnung


def test_gescheiterte_sicherung_hinterlaesst_keine_datei(sicherungsordner, tmp_path, monkeypatch):
    falscher_dump(tmp_path, monkeypatch, ende=1)
    with pytest.raises(CommandError):
        call_command("sicherung")
    assert not list(sicherungsordner.glob("hagensicher-*"))
    assert not Zustand.objects.get(bereich="sicherung").in_ordnung


def test_alte_sicherungen_werden_entfernt(sicherungsordner, tmp_path, monkeypatch):
    falscher_dump(tmp_path, monkeypatch)
    sicherungsordner.mkdir()

    def name(tage):
        zeit = timezone.localtime() - timezone.timedelta(days=tage)
        return sicherungsordner / f"hagensicher-{zeit:%Y%m%d-%H%M%S}.dump.gpg"

    alt, jung, fremd = name(15), name(13), sicherungsordner / "notizen.txt"
    for datei in (alt, jung, fremd):
        datei.touch()
    call_command("sicherung")
    assert (alt.exists(), jung.exists(), fremd.exists()) == (False, True, True)


@pytest.mark.parametrize(
    "falsch",
    [
        {"sftp_host": "-oProxyCommand=x", "sftp_benutzer": "a"},
        {"sftp_host": "server", "sftp_benutzer": ""},
        {"sftp_host": "server", "sftp_benutzer": "a", "sftp_ordner": "x\nrm *"},
        {"sftp_host": "server", "sftp_benutzer": "a", "sftp_ordner": "-x"},
    ],
)
def test_sftp_angaben_werden_geprueft(als, falsch):
    assert (
        als("admin").post("/einstellungen/datensicherung/", eingaben(**falsch)).status_code == 200
    )
    assert Einstellungen.laden().sftp_host == ""


def test_sicherung_auf_dem_server_einstellen():
    call_command("sicherung_einstellen", "ja", "sicher@ziel.example.com:2222/ablage")
    e = Einstellungen.laden()
    werte = (e.sicherung_aktiv, e.sftp_benutzer, e.sftp_host, e.sftp_port, e.sftp_ordner)
    assert werte == (True, "sicher", "ziel.example.com", 2222, "ablage")
    with pytest.raises(CommandError):
        call_command("sicherung_einstellen", "ja", "a@-x")


@pytest.fixture
def sftp_server(sicherungsordner, tmp_path):
    """Ein echter SSH-Server auf diesem Rechner, der nur den eigenen Schlüssel annimmt."""
    sshd = shutil.which("sshd") or "/usr/sbin/sshd"
    if not os.path.exists(sshd):
        pytest.skip("Kein SSH-Server installiert")
    vorbereiten()
    with socket.socket() as frei:
        frei.bind(("127.0.0.1", 0))
        port = frei.getsockname()[1]
    host = tmp_path / "hostkey"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", host], check=True)
    erlaubt = tmp_path / "authorized_keys"
    erlaubt.write_text(oeffentlicher_schluessel())
    (tmp_path / "sshd_config").write_text(
        f"Port {port}\nListenAddress 127.0.0.1\nHostKey {host}\nAuthorizedKeysFile {erlaubt}\n"
        "StrictModes no\nPasswordAuthentication no\nPidFile none\n"
        "Subsystem sftp internal-sftp\n"
    )
    if os.geteuid() == 0:
        os.makedirs("/run/sshd", exist_ok=True)
    server = subprocess.Popen([sshd, "-D", "-e", "-f", tmp_path / "sshd_config"])
    for _ in range(50):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.1)
    ablage = tmp_path / "ablage"
    ablage.mkdir()
    yield f"{getpass.getuser()}@localhost:{port}/{ablage}", ablage
    server.terminate()
    server.wait()


def test_kopie_auf_sftp_server(sftp_server, tmp_path, monkeypatch):
    ziel, ablage = sftp_server
    falscher_dump(tmp_path, monkeypatch)
    alt = ablage / "hagensicher-20200101-000000.dump.gpg"
    fremd = ablage / "notizen.txt"
    alt.touch()
    fremd.touch()
    call_command("sicherung_einstellen", "ja", ziel)
    call_command("sicherung")
    assert (alt.exists(), fremd.exists()) == (False, True)
    assert len(list(ablage.glob("*.gpg"))) == 1
    assert "localhost" in Zustand.objects.get(bereich="sicherung").text


# ------------------------------- Gelöschte Einträge in den Sicherungen

ABZUG = """COPY public.audit_eintrag (id, art) FROM stdin;
7\tabfrage
\\.
COPY public.register_aenderung (id, person_id, alt) FROM stdin;
7\t8\tbleibt-verlauf
9\t7\tgeheim-verlauf
\\.
COPY public.register_person (id, vorname) FROM stdin;
7\tgeheim-person
8\tbleibt-person
77\tbleibt-auch
\\."""


def klartext(datei, tmp_path):
    p = gpg("--homedir", tmp_path, "--decrypt", datei, stdout=subprocess.PIPE)
    return p.communicate()[0].decode()


def test_geloeschter_eintrag_verschwindet_aus_allen_sicherungen(
    sftp_server, sicherungsordner, tmp_path, monkeypatch
):
    ziel, ablage = sftp_server
    falscher_dump(tmp_path, monkeypatch, inhalt=ABZUG)
    call_command("sicherung_einstellen", "ja", ziel)
    call_command("sicherung")
    (lokal,) = sicherungsordner.glob("*.gpg")
    assert "geheim" in klartext(lokal, tmp_path)
    GeloeschteNummer.objects.create(nummer=7)
    saeubern(Einstellungen.laden())
    for datei in (lokal, ablage / lokal.name):
        text = klartext(datei, tmp_path)
        assert "geheim" not in text
        assert text.count("bleibt") == 3
        assert "7\tabfrage" in text
    assert not GeloeschteNummer.objects.exists()
    assert not list(ablage.glob("*.teil"))


def test_saeubern_wird_nachgeholt(sicherungsordner, tmp_path, monkeypatch):
    falscher_dump(tmp_path, monkeypatch, inhalt=ABZUG)
    call_command("sicherung")
    call_command("sicherung_einstellen", "nein", "a@127.0.0.1:1")
    GeloeschteNummer.objects.create(nummer=7)
    with pytest.raises(SicherungFehler):
        saeubern(Einstellungen.laden())
    assert GeloeschteNummer.objects.exists()
    assert any(z.in_ordnung is False for z in uebersicht())
    Einstellungen.objects.update(sftp_host="")
    saeubern(Einstellungen.laden())
    assert not GeloeschteNummer.objects.exists()
    assert all(z.in_ordnung is not False for z in uebersicht())


def test_sicherung_im_frueheren_format_wird_ersetzt(sicherungsordner, tmp_path, monkeypatch):
    falscher_dump(tmp_path, monkeypatch)
    call_command("sicherung_einstellen", "ja")
    sicherungsordner.mkdir()
    frueher = sicherungsordner / f"hagensicher-{timezone.localtime():%Y%m%d}-000000.dump.gpg"
    frueher.touch()
    GeloeschteNummer.objects.create(nummer=7)
    saeubern(Einstellungen.laden())
    assert not frueher.exists()
    assert len(list(sicherungsordner.glob("*.sql.gpg"))) == 1


def test_jedes_loeschen_wird_vorgemerkt(person):
    alt, jung = person(400), person(1)
    call_command("loeschlauf")
    assert list(GeloeschteNummer.objects.values_list("nummer", flat=True)) == [alt.pk]
    nummer = jung.pk
    jung.delete()
    assert GeloeschteNummer.objects.filter(nummer=nummer).exists()


# ------------------------------------------------------ Ausgeschiedene Benutzer


def test_konto_verschwindet_mit_dem_letzten_eintrag(als, person):
    p = person(1)
    weg = p.erfasst_von
    fremd = person(1)
    Aenderung.objects.create(
        person=fremd, benutzer=weg, orgakennziffer=weg.orgakennziffer, feld="grund", alt="", neu=""
    )
    protokollieren(Art.ANMELDUNG, weg)
    admin = als("admin")
    seite = f"/benutzer/{weg.pk}/ausscheiden/"
    assert "<strong>1</strong>" in admin.get(seite).text
    admin.post(seite)
    weg.refresh_from_db()
    assert (weg.is_active, weg.ausgeschieden) == (False, True)

    Person.objects.filter(pk=p.pk).update(erfasst_am=timezone.now() - timezone.timedelta(days=366))
    call_command("loeschlauf")
    assert not Benutzer.objects.filter(pk=weg.pk).exists()
    assert Aenderung.objects.filter(orgakennziffer=weg.orgakennziffer, benutzer=None).exists()
    audit = als("auditor").get("/audit/", {"kennziffer": weg.orgakennziffer}).text
    assert "Gelöschtes Konto" in audit
    assert weg.nachname not in audit
    daten = {"email": "neu@example.com", "vorname": "A", "nachname": "B", "rolle": "benutzer"}
    daten["orgakennziffer"] = weg.orgakennziffer
    assert "war es früher" in admin.post("/benutzer/neu/", daten).text


def test_loeschen_von_hand_entfernt_das_konto_sofort(als, person):
    p = person(1)
    Benutzer.objects.filter(pk=p.erfasst_von_id).update(is_active=False, ausgeschieden=True)
    c = als()
    c.post("/abfrage/", {"nachname": "Beispiel", "vorname": "Test", "grund": "x"})
    c.post(f"/eintrag/{p.pk}/loeschen/", {"begruendung": "x"})
    assert not Benutzer.objects.filter(pk=p.erfasst_von_id).exists()


def test_gesperrte_und_eigene_konten_bleiben(als, konto):
    gesperrt = konto()
    Benutzer.objects.filter(pk=gesperrt.pk).update(is_active=False)
    admin = als("admin")
    admin.post(f"/benutzer/{admin.benutzer.pk}/ausscheiden/")
    call_command("loeschlauf")
    assert Benutzer.objects.filter(pk__in=[gesperrt.pk, admin.benutzer.pk]).count() == 2


def test_konto_ohne_eintraege_wird_sofort_geloescht(als, konto):
    weg = konto("auditor")
    als("admin").post(f"/benutzer/{weg.pk}/ausscheiden/")
    assert not Benutzer.objects.filter(pk=weg.pk).exists()
    assert Eintrag.objects.get(art=Art.KONTO_GELOESCHT).angaben["konto"] == weg.pk


# --------------------------------------------------------------- Überwachung


def test_stoerung_erscheint_und_geht_per_mail_an_admins(
    als, sicherungsordner, monkeypatch, tmp_path
):
    falscher_dump(tmp_path, monkeypatch, ende=1)
    admin = als("admin")
    als("auditor")
    call_command("sicherung_einstellen", "ja")
    with pytest.raises(CommandError, match="Datensicherung"):
        call_command("taeglich")
    assert [m.to for m in mail.outbox] == [[admin.benutzer.email]]
    assert "Datensicherung" in mail.outbox[0].body
    assert "Störung" in admin.get("/").text
    assert ">Gestört<" in admin.get("/einstellungen/").text


def test_ausgebliebener_loeschlauf_faellt_auf():
    call_command("loeschlauf")
    assert all(z.in_ordnung for z in uebersicht())
    with freeze_time(timezone.now() + timezone.timedelta(hours=27)):
        assert not uebersicht()[0].in_ordnung


def test_gescheiterter_versand_faellt_auf(settings):
    settings.EMAIL_BACKEND = "gibt.es.nicht"
    sofort_senden("stoerung", "x", "a@example.com", liste=[])
    assert not Zustand.objects.get(bereich="email").in_ordnung


@pytest.mark.parametrize(("code", "erwartet"), [(10, False), (20, None)])
def test_zertifikatsfehler(settings, monkeypatch, code, erwartet):
    settings.HTTPS = True
    fehler = ssl.SSLCertVerificationError("x")
    fehler.verify_code, fehler.verify_message = code, "Fehler"

    def verbinden(*args, **kwargs):
        raise fehler

    monkeypatch.setattr("verwaltung.ueberwachung.socket.create_connection", verbinden)
    zertifikat_pruefen()
    assert Zustand.objects.get(bereich="zertifikat").in_ordnung is erwartet


def test_einstellungen_nennen_keine_angaben_der_installation(als, settings, monkeypatch):
    settings.HTTPS, settings.HOSTNAME = True, "register.example.de"
    settings.BASIS_URL = "https://register.example.de"
    settings.DEFAULT_FROM_EMAIL = "absender@register.example.de"
    admin = als("admin")
    fehler = ssl.SSLCertVerificationError()
    fehler.verify_code = 62
    fehler.verify_message = "certificate is not valid for 'register.example.de'."
    for ausfall in (fehler, OSError()):
        monkeypatch.setattr(
            "verwaltung.ueberwachung.socket.create_connection", Mock(side_effect=ausfall)
        )
        zertifikat_pruefen()
        assert "zertifikat" in admin.get("/einstellungen/").text.lower()
        for seite in ["", *(f"{bereich}/" for bereich in BEREICHE)]:
            assert "register.example.de" not in admin.get(f"/einstellungen/{seite}").text


@pytest.fixture
def updater(settings, tmp_path):
    settings.UPDATER = True
    settings.BASE_DIR = tmp_path
    settings.UPDATER_AUFTRAG = str(tmp_path / "aktualisierung")
    settings.UPDATER_STAND = str(tmp_path / "stand")
    (tmp_path / "FASSUNG").write_text("abc1234def 1798700000\n")

    def melden(zustand, text="Meldung", installiert="abc1234def", vor=0):
        zeilen = f"zustand={zustand}\nzeit={int(time.time()) - vor}\ninstalliert={installiert}\n"
        (tmp_path / "stand").write_text(f"{zeilen}text={text}\n")

    melden.ordner = tmp_path
    return melden


SEITE = "/einstellungen/aktualisierung/"


def test_aktualisierung_legt_auftrag_ab_und_steht_im_audit(als, updater):
    admin = als("admin")
    assert "abc1234" in admin.get(SEITE).text
    assert admin.post(SEITE, {"aktion": "starten"}).status_code == 302
    assert (updater.ordner / "aktualisierung.starten").exists()
    assert Eintrag.objects.get(art=Art.AKTUALISIERUNG).benutzer == admin.benutzer
    seite = admin.get(SEITE).text
    assert "data-laeuft" in seite
    assert "Jetzt aktualisieren" not in seite
    # Ein zweiter Klick startet nichts Neues.
    admin.post(SEITE, {"aktion": "starten"})
    assert Eintrag.objects.filter(art=Art.AKTUALISIERUNG).count() == 1


def test_suche_nach_neuer_fassung_und_unbekannte_aktion(als, updater):
    admin = als("admin")
    admin.post(SEITE, {"aktion": "../boese"})
    assert not list(updater.ordner.glob("aktualisierung*"))
    admin.post(SEITE, {"aktion": "pruefen"})
    assert (updater.ordner / "aktualisierung.pruefen").exists()
    assert not Eintrag.objects.filter(art=Art.AKTUALISIERUNG).exists()


@pytest.mark.parametrize(
    ("meldung", "sichtbar"),
    [
        ({"zustand": "fehler", "text": "Grund <b> a=b"}, "Grund &lt;b&gt; a=b"),
        ({"zustand": "laeuft", "text": "Installiert gerade"}, "Installiert gerade"),
        ({"zustand": "laeuft", "vor": 3600}, "Die Aktualisierung wurde abgebrochen."),
    ],
)
def test_stand_der_aktualisierung(als, updater, meldung, sichtbar):
    updater(**meldung)
    assert sichtbar in als("admin").get(SEITE).text


def test_ueberholte_meldung_und_stummer_updater(als, updater):
    admin = als("admin")
    updater("neu", "Alte Meldung", installiert="anders")
    assert "Alte Meldung" not in admin.get(SEITE).text
    auftrag = updater.ordner / "aktualisierung.starten"
    auftrag.touch()
    os.utime(auftrag, (time.time() - 600,) * 2)
    seite = admin.get(SEITE).text
    assert "antwortet nicht" in seite
    assert "Jetzt aktualisieren" in seite


def test_aktualisierung_mit_docker_nur_als_befehl(als, updater, settings):
    settings.UPDATER = False
    admin = als("admin")
    assert "./install.sh" in admin.get(SEITE).text
    admin.post(SEITE, {"aktion": "starten"})
    assert not list(updater.ordner.glob("aktualisierung*"))


def test_jede_kachel_fuehrt_zu_einer_seite(als):
    for rolle, anzahl in (("benutzer", 3), ("auditor", 2), ("admin", 3)):
        c = als(rolle)
        ziele = re.findall(r'class="kachel" href="([^"]+)"', c.get("/").text)
        assert len(ziele) == anzahl
        assert all(c.get(z).status_code == 200 for z in ziele)
    bereiche = re.findall(r'class="kachel" href="([^"]+)"', c.get("/einstellungen/").text)
    assert len(bereiche) == 6
    assert all(c.get(b).status_code == 200 for b in bereiche)
    assert c.get("/einstellungen/unbekannt/").status_code == 404
