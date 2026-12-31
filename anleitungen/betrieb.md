# Betriebsanleitung

Für die Person, die den Server betreut. Die Installation steht in der [README](../README.md#installieren).

## Befehle

Bei der direkten Installation beginnt jeder Befehl mit `sudo hagensicher`. Bei Docker wechselst du nach `/opt/hagensicher-quelle` und beginnst mit `sudo docker compose exec web python manage.py`.

| Befehl | Wirkung |
|---|---|
| `sendtestemail ich@example.de` | Testnachricht senden |
| `passwort_link ich@example.de` | Link für ein neues Passwort anzeigen, falls E-Mails nicht ankommen |
| `faktor_pflicht alle` | Pflicht zum zweiten Faktor setzen: `keine`, `admin_auditor` oder `alle` |
| `sicherung` | sofort sichern |
| `taeglich` | alle nächtlichen Aufgaben sofort ausführen |

Protokolle: `sudo journalctl -u hagensicher -u hagensicher-taeglich` oder `sudo docker compose logs web zeitplan`.

## Was nachts passiert

Um 3 Uhr löscht die Anwendung abgelaufene Einträge, sichert die Daten und prüft das Zertifikat. Bei einer Störung schreibt sie allen Administratoren eine E-Mail.

## Aktualisierung aus der Verwaltung

Nur bei der direkten Installation. Die Anwendung selbst hat keine root-Rechte. Sie legt einen Auftrag ab, den `hagensicher-aktualisieren.path` bemerkt. Der Dienst `hagensicher-aktualisieren` holt dann als root den Zweig `main` in den Ordner, aus dem du installiert hast, und ruft dort `install.sh` auf. Welche Quelle er nutzt, kann die Anwendung nicht beeinflussen. Wer in das GitHub-Repository schreiben darf, bestimmt damit aber, was auf dem Server läuft.

Protokoll: `sudo journalctl -u hagensicher-aktualisieren`. Eigene Änderungen im Quellordner überschreibt der Dienst nicht, sondern bricht ab.

Abschalten: `sudo systemctl disable --now hagensicher-aktualisieren.path`. Die nächste Installation schaltet ihn wieder ein.

## Datensicherung

Die Sicherungen liegen verschlüsselt in `/var/lib/hagensicher/sicherungen`, bei Docker im Volume `hagensicher_sicherungen`. Nach 14 Tagen werden sie gelöscht, auch auf dem SFTP-Server.

**Das Kennwort** steht als `HS_SICHERUNG_KENNWORT` in `/etc/hagensicher/hagensicher.env` oder in `/opt/hagensicher-quelle/.env`. Bewahre es getrennt vom Server auf. Ohne das Kennwort ist keine Sicherung lesbar.

Beim ersten Kontakt merkt sich die Anwendung den Schlüssel des SFTP-Servers. Bekommt er später einen neuen, schlägt die Übertragung fehl. Ist der Wechsel gewollt, lösche die Datei `/var/lib/hagensicher/sicherungen/ssh/known_hosts`.

### Wiederherstellen

**Alle jetzigen Daten werden ersetzt, auch das Audit.** Scheitert der Vorgang, bleibt der alte Stand erhalten.

Auf demselben Server, direkte Installation:

```sh
sudo hagensicher wiederherstellen /var/lib/hagensicher/sicherungen/DATEI
```

Auf demselben Server, Docker:

```sh
sudo docker compose exec web python manage.py wiederherstellen /var/lib/hagensicher/sicherungen/DATEI
```

Auf einem neuen Server installierst du zuerst HagenSicher. Dann kopierst du die Sicherung hinein und gibst das Kennwort des **alten** Servers ein. Direkte Installation:

```sh
sudo install -o hagensicher -m 600 DATEI /var/lib/hagensicher/sicherungen/alt.gpg
sudo hagensicher wiederherstellen --anderes-kennwort /var/lib/hagensicher/sicherungen/alt.gpg
sudo rm /var/lib/hagensicher/sicherungen/alt.gpg
```

Docker:

```sh
sudo docker compose cp DATEI web:/var/lib/hagensicher/sicherungen/alt.gpg
sudo docker compose exec -u root web chown app /var/lib/hagensicher/sicherungen/alt.gpg
sudo docker compose exec web python manage.py wiederherstellen --anderes-kennwort /var/lib/hagensicher/sicherungen/alt.gpg
sudo docker compose exec web rm /var/lib/hagensicher/sicherungen/alt.gpg
```

### Gelöschte Einträge

Wird ein Eintrag im Register gelöscht, entfernt ihn die Anwendung gleich danach auch aus allen Sicherungen auf dem Server und dem SFTP-Server. **Er lässt sich dann nicht wiederherstellen.** Ist der SFTP-Server gerade nicht erreichbar, holt die Anwendung das nach, spätestens in der nächsten Nacht, und meldet bis dahin eine Störung.

Nicht erfasst sind:

- Kopien der Sicherungen, die du selbst an andere Orte gelegt hast
- Sicherungen auf einem früheren SFTP-Ziel oder von einem früheren Server. Lösche sie von Hand, sobald du sie nicht mehr brauchst.
- Suchbegriffe im Audit. Sie gehören zur protokollierten Abfrage und verschwinden mit der Speicherfrist des Audits.
- Namen gelöschter Konten. Sie stehen noch bis zu 14 Tage in den Sicherungen.

Probiere die Wiederherstellung einmal auf einem zweiten Server aus, bevor du sie brauchst.

## Sicherheit

- **Port der Anwendung:** Gib bei der Installation die IP-Adresse des Reverse-Proxys an oder sperre den Port in der Firewall für alle anderen. Docker umgeht dabei die Regeln von `ufw`. Nutze deshalb `HS_PROXY_IP` oder die Firewall deines Netzes.
- **Reverse-Proxy:** Er muss `X-Forwarded-Proto` selbst setzen und Werte von außen verwerfen. Begrenze dort auch die Zahl der Anfragen je Adresse an `/anmelden/` und `/passwort-vergessen/`. Die Anwendung sperrt nur einzelne Konten nach Fehlversuchen.
- **Zugang zum Server:** Wer dort Administratorrechte hat, kann alle Daten und auch das Audit verändern. Halte diesen Kreis klein.
- **Aktualisierungen:** Installiere die des Betriebssystems regelmäßig und HagenSicher wie in der [README](../README.md#aktualisieren-ändern-entfernen) beschrieben. Währenddessen liegt eine unverschlüsselte Kopie der Datenbank auf dem Server, nur für root lesbar. Nach Erfolg wird sie gelöscht. Schlägt die Aktualisierung fehl, bleibt sie in `/var/backups/hagensicher` oder `/opt/hagensicher-quelle/sicherungen` liegen.

## Wenn etwas nicht geht

| Anzeige | Ursache und Lösung |
|---|---|
| „Bitte einen Port zwischen 1024 und 65535“ | Der Dienst läuft ohne root-Rechte und darf kleinere Ports wie 80 nicht öffnen. Nimm z. B. 8000 und trage ihn im Proxy ein. |
| „Zugriff nur über den Reverse-Proxy“ | Die Adresse des Proxys stimmt nicht. `sudo ./install.sh --neu-einrichten` |
| Fehler 400 | Der Proxy gibt den Hostnamen nicht unverändert weiter. |
| Fehler 403 beim Anmelden | Der Proxy setzt `X-Forwarded-Proto: https` nicht. |
| Die Anwendung startet nicht oder nutzt die falsche Adresse | `sudo ./install.sh --neu-einrichten` und bei HTTPS `proxy` wählen. Dann lauscht sie auf der IP des Servers statt auf 127.0.0.1. |
| Fehler 502 am Proxy | Die Anwendung läuft nicht oder Port und IP stimmen nicht. Protokolle ansehen. |
| E-Mails kommen nicht an | `sudo ./install.sh --mail-pruefen` zeigt beim eigenen Mailserver die nötigen DNS-Einträge, welche Voraussetzungen fehlen (Port 25, Reverse-DNS, SPF, DKIM, DMARC) und warum Nachrichten warten oder abgelehnt wurden. |
| „sender is unauthenticated“ | SPF- und DKIM-Eintrag fehlen im DNS der Absenderdomain. `sudo ./install.sh --mail-pruefen` zeigt beide. |
| „refused to talk to me“, z. B. von T-Online | Der Empfänger lehnt die IP des Servers ab. Nötig sind meist eine feste IP und ein Reverse-DNS-Eintrag auf den Hostnamen. T-Online erwartet laut Erfahrungsberichten außerdem eine Webseite mit Kontaktangaben unter dem Hostnamen und schaltet auf Anfrage an tosa@rx.t-online.de frei. |
| `connection refused` in den Protokollen von Postfix | Liefert `dig +short MX DOMAIN` nichts, fehlt der Domain des Empfängers der MX-Eintrag. Trage den Mailserver des Anbieters fest ein: `sudo env HS_MAIL_ZIELE=example.de=mail.hoster.example ./install.sh`. Wartende Nachrichten gehen danach von selbst hinaus. Mit `HS_MAIL_ZIELE=` entfernst du die Liste wieder. |
