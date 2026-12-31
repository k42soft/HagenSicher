# HagenSicher

Personenregister, in dem berechtigte Benutzer Personen erfassen und gezielt abfragen. Jede Abfrage wird protokolliert. Umfang und Stand stehen in der [Roadmap](roadmap.md), die Arbeitsschritte im [Umsetzungsplan](umsetzungsplan.md).

**[Zum Dashboard mit dem aktuellen Fortschritt](https://k42soft.github.io/HagenSicher/)**

**Stand:** Alle Phasen des Umsetzungsplans sind umgesetzt. Bitte trage echte Personendaten erst ein, wenn die [datenschutzrechtlichen Fragen](roadmap.md) geklärt sind.

## Installieren

Es gibt zwei Wege. Beide starten auf einem frischen Server mit Debian (ab 12) oder Ubuntu (ab 24.04): Block kopieren, im Terminal einfügen, Fragen beantworten. Das Skript installiert alles Nötige selbst und zeigt am Ende einen Link, über den du das Passwort des Administrators festlegst.

### Direkt auf Linux

```sh
S=$(command -v sudo); $S apt-get update && \
$S apt-get install -y git ca-certificates && \
{ [ -d /opt/hagensicher-quelle ] || $S git clone https://github.com/k42soft/HagenSicher.git /opt/hagensicher-quelle; } && \
cd /opt/hagensicher-quelle && $S git pull && \
$S env HS_ART=linux ./install.sh
```

### Mit Docker

Fehlt Docker, installiert das Skript es nach Rückfrage.

```sh
S=$(command -v sudo); $S apt-get update && \
$S apt-get install -y git ca-certificates && \
{ [ -d /opt/hagensicher-quelle ] || $S git clone https://github.com/k42soft/HagenSicher.git /opt/hagensicher-quelle; } && \
cd /opt/hagensicher-quelle && $S git pull && \
$S env HS_ART=docker ./install.sh
```

Auf anderen Linux-Systemen installierst du Docker und Git zuerst selbst und lässt die ersten beiden Zeilen weg.

Schlägt die Installation fehl, nimmt das Skript alle Änderungen zurück und speichert keine Angaben. Füge dann denselben Block einfach noch einmal ein. Schlägt eine Aktualisierung fehl, gilt wieder der vorherige Stand. Beide Blöcke funktionieren als root und als Benutzer mit `sudo`. Bist du als root angemeldet und fehlt `sudo`, lass es auch bei den Befehlen weiter unten weg.

**Im LXC-Container (z. B. Proxmox):** Nimm den Block „Direkt auf Linux“. Zertifikate brauchst du im Container nicht, wenn ein Reverse-Proxy davor steht: Wähle bei HTTPS `proxy`. Ein vorinstalliertes, unbenutztes Postfix richtet das Skript selbst ein. Lass beim Container die Option „Nesting“ eingeschaltet.

### Was das Skript fragt

| Frage | Bedeutung |
|---|---|
| Hostname | Name im Browser, z. B. `register.example.de` |
| HTTPS | `proxy`, wenn ein Reverse-Proxy davor steht (Standard). Ohne Proxy: `auto` für ein kostenloses Zertifikat oder `eigen` |
| IP-Adresse des Reverse-Proxys | Nur er darf die Anwendung ansprechen |
| Port | Port der Anwendung auf der IP des Servers, über 1024, Standard 8000 |
| E-Mail-Versand | `extern` mit deinem Mailserver oder `eigen` |
| Feste Mailserver | Nur bei `eigen`: Mailserver für Empfängerdomains ohne MX-Eintrag, z. B. `example.de=mail.hoster.example`. Den Namen nennt der Anbieter des Postfachs |
| Datensicherung | Täglich verschlüsselt, auf Wunsch mit Kopie auf einen SFTP-Server |
| Zweiter Faktor | Pflicht für `keine`, `admin_auditor` oder `alle` |
| Erster Administrator | E-Mail, Name und Orgakennziffer |

Alle Angaben lassen sich auch vorab setzen, siehe `./install.sh --hilfe`.

### Hinter einem Reverse-Proxy

Die Anwendung lauscht auf der IP-Adresse des Linux- oder Docker-Servers. Der Proxy muss den Hostnamen unverändert weitergeben und `X-Forwarded-Proto` setzen. Beispiel für nginx, wenn der Server die Adresse `192.0.2.10` hat:

```nginx
location / {
    proxy_pass http://192.0.2.10:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

Zwischen Proxy und Server ist die Verbindung nicht verschlüsselt. Beide sollten deshalb im selben, vertrauenswürdigen Netz stehen.

### Aktualisieren, ändern, entfernen

Bei der direkten Installation auf Linux aktualisiert ein Administrator in der Anwendung: **Einstellungen → Anwendung aktualisieren**. Auf dem Server geht es in beiden Fällen so:

```sh
cd /opt/hagensicher-quelle && sudo git pull && sudo ./install.sh
```

| Befehl in `/opt/hagensicher-quelle` | Wirkung |
|---|---|
| `sudo ./install.sh --neu-einrichten` | Angaben ändern, Daten bleiben erhalten |
| `sudo ./install.sh --deinstallieren` | Anwendung entfernen, Daten bleiben erhalten |
| `sudo ./install.sh --deinstallieren --mit-daten` | alles endgültig löschen |

Die Einstellungen mit den Geheimnissen liegen in `/etc/hagensicher/hagensicher.env` (Linux) oder `/opt/hagensicher-quelle/.env` (Docker). Sie gehören in deine Datensicherung, aber nie in ein Repository.

## Anleitungen

- [Betriebsanleitung](anleitungen/betrieb.md): Befehle, Datensicherung und Wiederherstellung, Sicherheit, Fehlersuche
- Kurzanleitungen für [Benutzer](anleitungen/benutzer.md), [Auditoren](anleitungen/auditor.md) und [Administratoren](anleitungen/administrator.md)

## Entwickeln

Nach der Installation mit Docker im eigenen Arbeitsordner mit automatischem Neustart bei Änderungen starten:

```sh
docker compose -f compose.yaml -f compose.dev.yaml up
```

Tests und Codeprüfung laufen mit [uv](https://docs.astral.sh/uv/) und brauchen ein erreichbares PostgreSQL:

```sh
export HS_SECRET_KEY=test HS_DB_PASSWORD=test
docker run -d --name hs-testdb -p 127.0.0.1:5432:5432 \
  -e POSTGRES_USER=hagensicher -e POSTGRES_PASSWORD=test postgres:17-alpine
uv run pytest
uv run ruff check . && uv run ruff format --check .
```
