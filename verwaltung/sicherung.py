"""Verschlüsselte Datensicherung mit freiwilliger Kopie auf einen SFTP-Server."""

import os
import re
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from audit.models import Eintrag, protokollieren
from verwaltung.models import Zustand

AUFBEWAHRUNG_TAGE = 14
MUSTER = re.compile(r"hagensicher-(\d{8}-\d{6})\.dump\.gpg")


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


def lokal_sichern():
    vorbereiten()
    ziel = ordner() / f"hagensicher-{timezone.localtime():%Y%m%d-%H%M%S}.dump.gpg"
    halb = ziel.with_suffix(".teil")
    argumente, umgebung = datenbank_zugang()
    try:
        with tempfile.TemporaryDirectory() as heim:
            dump = subprocess.Popen(  # noqa: S603
                ["pg_dump", "-Fc", *argumente],  # noqa: S607
                env=umgebung,
                stdout=subprocess.PIPE,
            )
            verschluesselung = gpg(
                "--homedir",
                heim,
                "--symmetric",
                "--cipher-algo",
                "AES256",
                "--output",
                halb,
                stdin=dump.stdout,
            )
            dump.stdout.close()
            codes = verschluesselung.wait(), dump.wait()
        if any(codes):
            raise SicherungFehler("Die Datenbank ließ sich nicht sichern.")
        halb.rename(ziel)
    finally:
        halb.unlink(missing_ok=True)
    return ziel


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


def uebertragen(einstellungen, datei):
    sftp(einstellungen, f"put {datei} {datei.name}.teil", f"rename {datei.name}.teil {datei.name}")
    namen = MUSTER.finditer(sftp(einstellungen, "ls -1"))
    alte = [m[0] for m in namen if zu_alt(m[0])]
    if alte:
        sftp(einstellungen, *(f"rm {name}" for name in alte))


def sichern(einstellungen):
    try:
        datei = lokal_sichern()
        for alt in ordner().iterdir():
            if zu_alt(alt.name):
                alt.unlink()
        text = f"{datei.name}, {datei.stat().st_size // 1024 + 1} KB auf dem Server"
        if einstellungen.sftp_host:
            uebertragen(einstellungen, datei)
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
        subprocess.run(  # noqa: S603
            ["pg_restore", "--no-owner", "--no-privileges", "-f", sql, klartext],  # noqa: S607
            check=True,
        )
        # Alles in einem Schritt: Bei einem Fehler bleibt der alte Stand vollständig erhalten.
        ergebnis = subprocess.run(  # noqa: S603
            ["psql", "-X", "-q", "--single-transaction", "-v", "ON_ERROR_STOP=1"]  # noqa: S607
            + ["-c", "DROP SCHEMA public CASCADE; CREATE SCHEMA public", "-f", sql, *argumente],
            env=umgebung,
            stdout=subprocess.DEVNULL,
        )
    if ergebnis.returncode:
        raise SicherungFehler("Die Wiederherstellung ist fehlgeschlagen, es gilt der alte Stand.")
