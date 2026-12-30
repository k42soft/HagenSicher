import datetime
import getpass
import os
import shutil
import socket
import ssl
import subprocess
import time

import pytest
from django.core import mail
from django.core.management import CommandError, call_command
from django.utils import timezone
from freezegun import freeze_time

from audit.models import Eintrag, protokollieren
from konten.nachrichten import sofort_senden
from register.models import Aenderung, Person
from verwaltung.models import Einstellungen, Zustand
from verwaltung.sicherung import gpg, oeffentlicher_schluessel, vorbereiten
from verwaltung.ueberwachung import uebersicht, zertifikat_pruefen

pytestmark = pytest.mark.django_db
Art = Eintrag.Art


def eingaben(**neu):
    e = Einstellungen.laden()
    felder = [f.name for f in Einstellungen._meta.fields if f.name != "id"]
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
    assert admin.post("/einstellungen/", eingaben(max_treffer=3)).status_code == 302
    assert Einstellungen.laden().max_treffer == 3
    eintrag = Eintrag.objects.get(art=Art.EINSTELLUNG)
    assert (eintrag.benutzer, eintrag.angaben) == (
        admin.benutzer,
        {"felder": {"max_treffer": [10, 3]}},
    )
    assert "Höchste Trefferzahl" in als("auditor").get("/audit/").text


@pytest.mark.parametrize(
    "falsch", [{"register_frist_tage": 0}, {"audit_frist_tage": 29}, {"passwort_laenge": 4}]
)
def test_unsinnige_werte(als, falsch):
    assert als("admin").post("/einstellungen/", eingaben(**falsch)).status_code == 200
    assert not Eintrag.objects.filter(art=Art.EINSTELLUNG).exists()


def test_verkuerzen_warnt_mit_anzahl(als, person):
    for tage in (10, 40, 50):
        person(tage)
    admin = als("admin")
    daten = eingaben(register_frist_tage=30)
    antwort = admin.post("/einstellungen/", daten)
    assert "<strong>2</strong> Einträge im Personenregister" in antwort.text
    assert Einstellungen.laden().register_frist_tage == 365
    assert admin.post("/einstellungen/", {**daten, "bestaetigt": "1"}).status_code == 302
    assert Einstellungen.laden().register_frist_tage == 30
    call_command("loeschlauf")
    assert Person.objects.count() == 1
    # Verlängern braucht keine Bestätigung.
    assert admin.post("/einstellungen/", eingaben(register_frist_tage=60)).status_code == 302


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


def falscher_dump(tmp_path, monkeypatch, ende=0):
    """pg_dump der Testumgebung kann älter sein als die Datenbank, deshalb ein Ersatz."""
    programm = tmp_path / "pg_dump"
    programm.write_text(f"#!/bin/sh\necho inhalt-der-datenbank\nexit {ende}\n")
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
    assert not [d for d in sicherungsordner.iterdir() if d.is_file()]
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
    assert als("admin").post("/einstellungen/", eingaben(**falsch)).status_code == 200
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
    assert "Gestört." in admin.get("/einstellungen/").text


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
