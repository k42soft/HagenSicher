"""Verschlüsselte Datensicherung mit freiwilliger Kopie auf einen SFTP-Server."""

import fcntl
import logging
import os
import re
import subprocess
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.utils import timezone

from audit.models import Eintrag, protokollieren
from verwaltung.models import Einstellungen, GeloeschteNummer, Zustand

AUFBEWAHRUNG_TAGE = 14
SAEUBERN_GESTOERT = "Gelöschte Einträge stecken noch in Sicherungen."
# .dump.gpg stammt aus früheren Fassungen. Daraus lassen sich keine einzelnen Einträge entfernen.
MUSTER = re.compile(r"hagensicher-(\d{8}-\d{6})\.(?:sql|dump)\.gpg")
# Tabellen mit Daten eines Registereintrags und die Spalte mit seiner Nummer
REGISTER = {b"register_person": b"id", b"register_aenderung": b"person_id"}
KOPIE = re.compile(rb"COPY public\.(\w+) \((.*)\) FROM stdin;\n")

logger = logging.getLogger(__name__)


class SicherungFehler(Exception):
    pass


def ordner():
    return Path(settings.SICHERUNG_ORDNER)


def schluesseldatei():
    return ordner() / "ssh" / "id_ed25519"


def oeffentlicher_schluessel():
    try:
        return schluesseldatei().with_suffix(".pub").read_text().strip()
    except OSError:
        return ""


def vorbereiten():
    """Legt den Ordner und den SSH-Schlüssel für den SFTP-Zugang an."""
    datei = schluesseldatei()
    datei.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not datei.exists():
        subprocess.run(  # noqa: S603
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "hagensicher", "-f", datei],  # noqa: S607
            check=True,
        )


def datenbank_zugang():
    db = settings.DATABASES["default"]
    argumente = ["-h", db["HOST"], "-p", str(db["PORT"]), "-U", db["USER"], "-d", db["NAME"]]
    return argumente, {**os.environ, "PGPASSWORD": db["PASSWORD"]}


def gpg(*argumente, kennwort=None, **optionen):
    """Startet gpg mit dem Kennwort über einen eigenen Kanal statt über die Befehlszeile."""
    kennwort = kennwort or settings.SICHERUNG_KENNWORT
    if not kennwort:
        raise SicherungFehler("HS_SICHERUNG_KENNWORT fehlt. Bitte install.sh erneut aufrufen.")
    lesen, schreiben = os.pipe()
    os.write(schreiben, kennwort.encode())
    os.close(schreiben)
    befehl = ["gpg", "--batch", "--quiet", "--no-symkey-cache", "--pinentry-mode", "loopback"]
    try:
        return subprocess.Popen(  # noqa: S603
            [*befehl, "--passphrase-fd", str(lesen), *argumente], pass_fds=[lesen], **optionen
        )
    finally:
        os.close(lesen)


@contextmanager
def sperre():
    """Sichern und Säubern dürfen nie gleichzeitig laufen, auch nicht in mehreren Prozessen."""
    ordner().mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(ordner() / ".sperre", "w") as datei:
        fcntl.flock(datei, fcntl.LOCK_EX)
        yield


def verschluesseln(heim, ziel, eingabe):
    return gpg(
        *("--homedir", heim, "--yes", "--symmetric", "--cipher-algo", "AES256"),
        *("--output", ziel),
        stdin=eingabe,
    )


def lokal_sichern():
    vorbereiten()
    ziel = ordner() / f"hagensicher-{timezone.localtime():%Y%m%d-%H%M%S}.sql.gpg"
    halb = ziel.with_suffix(".teil")
    argumente, umgebung = datenbank_zugang()
    try:
        with tempfile.TemporaryDirectory() as heim:
            dump = subprocess.Popen(  # noqa: S603
                ["pg_dump", "--no-owner", "--no-privileges", *argumente],  # noqa: S607
                env=umgebung,
                stdout=subprocess.PIPE,
            )
            verschluesselung = verschluesseln(heim, halb, dump.stdout)
            dump.stdout.close()
            codes = verschluesselung.wait(), dump.wait()
        if any(codes):
            raise SicherungFehler("Die Datenbank ließ sich nicht sichern.")
        halb.rename(ziel)
    finally:
        halb.unlink(missing_ok=True)
    return ziel


def ohne_eintraege(zeilen, nummern):
    """Lässt aus einem SQL-Abzug die Zeilen der genannten Registereinträge weg."""
    spalte = None
    for zeile in zeilen:
        if spalte is None:
            kopf = KOPIE.fullmatch(zeile)
            if kopf and kopf[1] in REGISTER:
                spalte = kopf[2].split(b", ").index(REGISTER[kopf[1]])
        elif zeile == b"\\.\n":
            spalte = None
        elif zeile.rstrip(b"\n").split(b"\t")[spalte] in nummern:
            continue
        yield zeile


def eintraege_entfernen(datei, nummern):
    """Schreibt eine Sicherung neu. Klartext liegt dabei nie auf der Festplatte."""
    halb = datei.with_suffix(".teil")
    try:
        with tempfile.TemporaryDirectory() as heim:
            lesen = gpg("--homedir", heim, "--decrypt", datei, stdout=subprocess.PIPE)
            schreiben = verschluesseln(heim, halb, subprocess.PIPE)
            with lesen.stdout, schreiben.stdin:
                schreiben.stdin.writelines(ohne_eintraege(lesen.stdout, nummern))
            codes = lesen.wait(), schreiben.wait()
        if any(codes):
            raise SicherungFehler(f"{datei.name} lässt sich nicht neu schreiben.")
        halb.replace(datei)
    finally:
        halb.unlink(missing_ok=True)


def saeubern(einstellungen):
    """Entfernt gelöschte Registereinträge aus allen Sicherungen, auch auf dem SFTP-Server."""
    with sperre():
        offen = list(GeloeschteNummer.objects.values_list("nummer", flat=True))
        if not offen:
            return
        try:
            dateien = [d for d in ordner().iterdir() if MUSTER.fullmatch(d.name)]
            frueher = [d for d in dateien if d.name.endswith(".dump.gpg")]
            aktuell = [d for d in dateien if d not in frueher]
            for datei in aktuell:
                eintraege_entfernen(datei, {str(n).encode() for n in offen})
            if frueher:
                if einstellungen.sicherung_aktiv:
                    aktuell.append(lokal_sichern())
                for datei in frueher:
                    datei.unlink()
            if einstellungen.sftp_host:
                fern = MUSTER.finditer(sftp(einstellungen, "ls -1"))
                veraltet = [m[0] for m in fern if m[0].endswith(".dump.gpg")]
                sftp(
                    einstellungen,
                    *(befehl for datei in aktuell for befehl in hochladen(datei)),
                    *(f"rm {name}" for name in veraltet),
                )
        except (SicherungFehler, OSError, subprocess.SubprocessError) as fehler:
            text = f"{SAEUBERN_GESTOERT} {fehler}"
            Zustand.melden(Zustand.Bereich.SICHERUNG, False, text)
            raise SicherungFehler(text) from fehler
        GeloeschteNummer.objects.filter(nummer__in=offen).delete()
        Zustand.objects.filter(
            bereich=Zustand.Bereich.SICHERUNG, text__startswith=SAEUBERN_GESTOERT
        ).delete()


def saeubern_im_hintergrund():
    """Wartet nicht auf das Ergebnis. Was scheitert, holt der nächste Lauf nach."""

    def ausfuehren():
        try:
            saeubern(Einstellungen.laden())
        except Exception:
            logger.exception("Gelöschte Einträge stecken noch in Datensicherungen")
        finally:
            connection.close()

    threading.Thread(target=ausfuehren).start()


def zu_alt(name):
    """Nur Dateien mit dem eigenen Namensmuster gelten als Sicherung."""
    treffer = MUSTER.fullmatch(name)
    if not treffer:
        return False
    alter = timezone.localtime().replace(tzinfo=None) - timezone.datetime.strptime(
        treffer[1], "%Y%m%d-%H%M%S"
    )
    return alter > timezone.timedelta(days=AUFBEWAHRUNG_TAGE)


def sftp(einstellungen, *befehle):
    datei = schluesseldatei()
    ergebnis = subprocess.run(  # noqa: S603
        [  # noqa: S607
            "sftp",
            "-q",
            "-b",
            "-",
            "-P",
            str(einstellungen.sftp_port),
            "-i",
            datei,
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=20",
            "-o",
            # Der erste Kontakt merkt sich den Server, danach fällt ein Austausch auf.
            "StrictHostKeyChecking=accept-new",
            "-o",
            f"UserKnownHostsFile={datei.parent / 'known_hosts'}",
            f"{einstellungen.sftp_benutzer}@{einstellungen.sftp_host}",
        ],
        input="\n".join([f"cd {einstellungen.sftp_ordner}", *befehle]) + "\n",
        capture_output=True,
        text=True,
        timeout=3600,
    )
    if ergebnis.returncode:
        letzte = (ergebnis.stderr.strip().splitlines() or ["unbekannter Fehler"])[-1]
        raise SicherungFehler(f"SFTP: {letzte}")
    return ergebnis.stdout


def hochladen(datei):
    """SFTP-Befehle, die eine Datei hochladen und eine gleichnamige ersetzen."""
    teil = f"{datei.name}.teil"
    return f"put {datei} {teil}", f"-rm {datei.name}", f"rename {teil} {datei.name}"


def fern_alte_entfernen(einstellungen):
    namen = MUSTER.finditer(sftp(einstellungen, "ls -1"))
    alte = [m[0] for m in namen if zu_alt(m[0])]
    if alte:
        sftp(einstellungen, *(f"rm {name}" for name in alte))


def lokal_alte_entfernen():
    for datei in ordner().iterdir():
        if zu_alt(datei.name):
            datei.unlink()


def alte_entfernen(einstellungen):
    """Auch bei abgeschalteter Sicherung verschwinden alte Dateien nach ihrer Frist."""
    try:
        with sperre():
            lokal_alte_entfernen()
            if einstellungen.sftp_host:
                fern_alte_entfernen(einstellungen)
    except (SicherungFehler, OSError, subprocess.SubprocessError) as fehler:
        Zustand.melden(Zustand.Bereich.SICHERUNG, False, str(fehler))
        raise SicherungFehler(str(fehler)) from fehler


def sichern(einstellungen):
    with sperre():
        return _sichern(einstellungen)


def _sichern(einstellungen):
    try:
        datei = lokal_sichern()
        lokal_alte_entfernen()
        text = f"{datei.name}, {datei.stat().st_size // 1024 + 1} KB auf dem Server"
        if einstellungen.sftp_host:
            sftp(einstellungen, *hochladen(datei))
            fern_alte_entfernen(einstellungen)
            text += f" und auf {einstellungen.sftp_host}"
    except (SicherungFehler, OSError, subprocess.SubprocessError) as fehler:
        Zustand.melden(Zustand.Bereich.SICHERUNG, False, str(fehler))
        protokollieren(Eintrag.Art.SICHERUNG, ergebnis="fehlgeschlagen")
        raise SicherungFehler(str(fehler)) from fehler
    Zustand.melden(Zustand.Bereich.SICHERUNG, True, text)
    protokollieren(Eintrag.Art.SICHERUNG, ergebnis="erfolgreich", datei=datei.name)
    return datei


def wiederherstellen(datei, kennwort=None):
    argumente, umgebung = datenbank_zugang()
    with tempfile.TemporaryDirectory() as heim:
        klartext, sql = Path(heim, "dump"), Path(heim, "sql")
        # Erst vollständig prüfen: Eine beschädigte Datei darf nichts verändern.
        if gpg(
            "--homedir", heim, "--output", klartext, "--decrypt", datei, kennwort=kennwort
        ).wait():
            raise SicherungFehler("Die Datei lässt sich mit diesem Kennwort nicht entschlüsseln.")
        with open(klartext, "rb") as inhalt:
            frueher = inhalt.read(5) == b"PGDMP"
        if frueher:
            subprocess.run(  # noqa: S603
                ["pg_restore", "--no-owner", "--no-privileges", "-f", sql, klartext],  # noqa: S607
                check=True,
            )
        else:
            sql = klartext
        # Alles in einem Schritt: Bei einem Fehler bleibt der alte Stand vollständig erhalten.
        ergebnis = subprocess.run(  # noqa: S603
            ["psql", "-X", "-q", "--single-transaction", "-v", "ON_ERROR_STOP=1"]  # noqa: S607
            + ["-c", "DROP SCHEMA public CASCADE; CREATE SCHEMA public", "-f", sql, *argumente],
            env=umgebung,
            stdout=subprocess.DEVNULL,
        )
    if ergebnis.returncode:
        raise SicherungFehler("Die Wiederherstellung ist fehlgeschlagen, es gilt der alte Stand.")
