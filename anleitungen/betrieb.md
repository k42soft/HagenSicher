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

**Gelöschte Einträge:** Sie stecken bis zu 14 Tage lang noch in den Sicherungen und tauchen nach einer Wiederherstellung wieder auf. Lösche sie dann erneut. Abgelaufene Einträge entfernt die Anwendung dabei selbst.

Probiere die Wiederherstellung einmal auf einem zweiten Server aus, bevor du sie brauchst.

## Sicherheit

- **Port der Anwendung:** Gib bei der Installation die IP-Adresse des Reverse-Proxys an oder sperre den Port in der Firewall für alle anderen. Docker umgeht dabei die Regeln von `ufw`. Nutze deshalb `HS_PROXY_IP` oder die Firewall deines Netzes.
- **Reverse-Proxy:** Er muss `X-Forwarded-Proto` selbst setzen und Werte von außen verwerfen. Begrenze dort auch die Zahl der Anfragen je Adresse an `/anmelden/` und `/passwort-vergessen/`. Die Anwendung sperrt nur einzelne Konten nach Fehlversuchen.
- **Zugang zum Server:** Wer dort Administratorrechte hat, kann alle Daten und auch das Audit verändern. Halte diesen Kreis klein.
- **Aktualisierungen:** Installiere die des Betriebssystems regelmäßig und HagenSicher wie in der [README](../README.md#aktualisieren-ändern-entfernen) beschrieben. Der Stand vor der letzten Aktualisierung liegt **unverschlüsselt** auf dem Server und ist nur für root lesbar.

## Wenn etwas nicht geht

| Anzeige | Ursache und Lösung |
|---|---|
| „Zugriff nur über den Reverse-Proxy“ | Die Adresse des Proxys stimmt nicht. `sudo ./install.sh --neu-einrichten` |
| Fehler 400 | Der Proxy gibt den Hostnamen nicht unverändert weiter. |
| Fehler 403 beim Anmelden | Der Proxy setzt `X-Forwarded-Proto: https` nicht. |
| Fehler 502 am Proxy | Die Anwendung läuft nicht oder Port und IP stimmen nicht. Protokolle ansehen. |
| E-Mails kommen nicht an | Testnachricht senden. Beim eigenen Mailserver die DNS-Einträge und den ausgehenden Port 25 prüfen. |
