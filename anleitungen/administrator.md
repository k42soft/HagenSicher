# Kurzanleitung für Administratoren

Du verwaltest Benutzer und Einstellungen. Personen abfragen oder das Audit lesen kannst du nicht.

## Benutzer

| Aufgabe | Weg |
|---|---|
| Anlegen | **Benutzer → Benutzer anlegen**. Die Person bekommt eine Einladung per E-Mail. |
| Einladung abgelaufen | Konto öffnen, **Einladung erneut senden** |
| Passwort vergessen | Die Person fordert selbst einen Link an, oder du wählst **Link für neues Passwort senden** |
| Gerät für den zweiten Faktor verloren | Konto öffnen, **Zweiten Faktor entfernen**. Prüfe vorher auf einem anderen Weg, wer dich darum bittet. |
| Zugang vorübergehend sperren | Konto öffnen, **Konto sperren**. Offene Sitzungen enden sofort. |
| Jemand scheidet aus | Konto öffnen, **Benutzer ist ausgeschieden**. Das Konto ist sofort gesperrt und wird endgültig gelöscht, sobald kein Eintrag im Register mehr von ihm stammt. |

Die Orgakennziffer gehört fest zu einer Person und wird nie neu vergeben.

Lege mindestens zwei Administratoren an, damit immer jemand Zugang hat.

## Einstellungen

Änderungen gelten sofort und stehen im Audit. Verkürzt du eine Speicherfrist, zeigt die Anwendung vorher, wie viele Einträge dadurch gelöscht werden.

Oben unter **Betrieb** steht, ob Löschlauf, Datensicherung, E-Mail-Versand und Zertifikat in Ordnung sind. Bei einer Störung bekommen alle Administratoren nachts eine E-Mail. Ist der E-Mail-Versand selbst gestört, siehst du das nur auf dieser Seite. Schau deshalb ab und zu nach.

Verschickt HagenSicher E-Mails über den eigenen Mailserver, stehen dort auch die nötigen **DNS-Einträge** mit Knöpfen zum Kopieren.

## Aktualisierung

Unter **Einstellungen → Anwendung aktualisieren** siehst du die installierte Fassung. **Jetzt aktualisieren** holt die neueste Fassung von GitHub und installiert sie. Das dauert meist wenige Minuten, zwischendurch ist die Anwendung kurz nicht erreichbar. Daten und Einstellungen bleiben erhalten. Schlägt etwas fehl, gilt wieder die vorherige Fassung und die Seite nennt den Grund.

Bei der Installation mit Docker zeigt die Seite stattdessen den Befehl für den Server.

## Datensicherung

1. Setze unter **Einstellungen** den Haken bei **Tägliche Datensicherung**.
2. Für eine Kopie auf einem anderen Server trage SFTP-Server, Port, Benutzer und Ordner ein.
3. Hinterlege den angezeigten Schlüssel auf dem SFTP-Server in der Datei `authorized_keys` dieses Benutzers.
4. Sieh am nächsten Tag unter **Betrieb** nach, ob die Sicherung gelaufen ist.

Das Kennwort der Sicherungen zeigt die Anwendung nicht an. Es steht nur auf dem Server, siehe [Betriebsanleitung](betrieb.md#datensicherung).
