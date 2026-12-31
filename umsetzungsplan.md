# Umsetzungsplan: Personenregister HagenSicher

Stand: 30.12.2026

Dieser Plan zerlegt die [Roadmap](roadmap.md) in einzelne Arbeitspakete. Die Roadmap legt fest, was entsteht und warum. Hier steht, in welcher Reihenfolge und wie es gebaut wird.

## Reihenfolge

| Phase | Ergebnis | Baut auf |
|---|---|---|
| 0 | Leere Anwendung startet mit einem Befehl | – |
| 1a | Installation mit Docker oder direkt auf Debian/Ubuntu | 0 |
| 1b | Anmeldung, Benutzer und Rollen | 0, für Passwort-E-Mails 1a |
| 2 | Personen erfassen | 1b |
| 3 | Abfragen, Audit-Ansicht, Ändern und Löschen | 2 |
| 4 | Einstellungen und Speicherfristen | 3 |
| 5 | Sicherheit und Betrieb | 1a bis 4 |

Der aktuelle Stand steht in der Roadmap und im [Dashboard](https://k42soft.github.io/HagenSicher/).

Nach Phase 3 lässt sich der ganze Ablauf mit erfundenen Daten ausprobieren. Echte Personendaten dürfen erst nach Phase 5 und der datenschutzrechtlichen Klärung hinein.

## Aufbau der Anwendung

Die Seiten entstehen auf dem Server mit Django-Vorlagen und funktionieren ohne JavaScript. Das hält die Anwendung klein und leicht prüfbar.

| Baustein | Aufgabe |
|---|---|
| `konten` | Benutzer, Rollen, Anmeldung, zweiter Faktor |
| `register` | Personen, Änderungsverlauf, Abfrage |
| `audit` | Protokoll schreiben und für Auditoren anzeigen |
| `verwaltung` | Einstellungen, Löschlauf, Datensicherung |

### Seiten

| Seite | Wer | Phase |
|---|---|---|
| Anmelden, Passwort vergessen, Passwort setzen | alle | 1b |
| Eigenes Konto: Passwort ändern, zweiten Faktor einrichten | alle | 1b |
| Benutzer: Liste, anlegen, bearbeiten, sperren | Administrator | 1b |
| Person erfassen | Benutzer | 2 |
| Abfrage mit Trefferliste | Benutzer | 3 |
| Eintrag ändern oder löschen | Benutzer | 3 |
| Audit mit Filtern | Auditor | 3 |
| Einstellungen | Administrator | 4 |

Nach der Anmeldung landet jeder auf der Seite seiner Rolle: Benutzer bei der Abfrage, Auditoren beim Audit, Administratoren bei den Benutzern.

### Technische Grundregeln

- **Rechte:** Jede Seite nennt ausdrücklich die erlaubte Rolle. Ein Test geht alle Seiten durch und schlägt fehl, wenn diese Angabe fehlt.
- **Audit:** Abfrage und Audit-Eintrag liegen in derselben Datenbanktransaktion. Schlägt der Eintrag fehl, gibt es kein Ergebnis.
- **Schutz des Audits:** Die Datenbank selbst lehnt Änderungen an Audit-Einträgen ab. Löschen erlaubt sie nur für Einträge, deren Frist abgelaufen ist.
- **Zugriff auf Treffer:** Ändern und Löschen sind nur über einen Treffer der eigenen, kurz zuvor gestellten Abfrage möglich. Durch Hochzählen der Nummer in der Adresse kommt niemand an Einträge.
- **Protokolldateien:** Suchangaben und Personendaten stehen nie in Adressen oder Server-Protokollen. Abfragen werden deshalb als Formular gesendet.

## Arbeitspakete

### Phase 1a: Installationsskript

| Nr. | Arbeitspaket | Baut auf | Geprüft durch |
|---|---|---|---|
| 1a.1 | Angaben abfragen, prüfen und speichern, auch ohne Rückfragen nutzbar | – | ungültige Eingaben werden abgelehnt |
| 1a.2 | Docker-Weg mit HTTPS in drei Varianten: automatisches Zertifikat, eigenes Zertifikat, vorhandener Proxy | 1a.1 | Installation auf frischem System |
| 1a.3 | Direkter Weg auf Debian/Ubuntu mit Systembenutzer, PostgreSQL und automatischem Start | 1a.1 | Installation auf frischem System, Neustart |
| 1a.4 | Externer Mailserver mit Testnachricht | 1a.1 | Test-Mailserver empfängt die Nachricht |
| 1a.5 | Eigener Mailserver mit Signatur (DKIM), Anzeige der DNS-Einträge und Prüfung von Port 25 | 1a.2, 1a.3 | Nachricht ist signiert, fremde Absender werden abgewiesen |
| 1a.6 | Aktualisieren mit vorheriger Sicherung, Rückkehr bei Fehlern, Deinstallieren | 1a.2, 1a.3 | Daten bleiben erhalten, absichtlicher Fehler |

### Phase 1b: Anmeldung, Benutzer und Rollen

| Nr. | Arbeitspaket | Baut auf | Geprüft durch |
|---|---|---|---|
| 1b.1 | Benutzermodell mit E-Mail als Anmeldename, eindeutiger Orgakennziffer und genau einer Rolle | – | doppelte Kennziffer wird abgelehnt |
| 1b.2 | Audit-Grundlage samt Schutz in der Datenbank | 1b.1 | Ändern und Löschen schlagen fehl |
| 1b.3 | Anmelden, Abmelden, Sperre nach Fehlversuchen, Sitzungsablauf | 1b.1, 1b.2 | Sperre greift, die Meldung verrät nicht, ob ein Konto existiert |
| 1b.4 | Rechteprüfung für jede Seite | 1b.1 | alle Rollen gegen alle Seiten |
| 1b.5 | Benutzerverwaltung, Einladung per E-Mail, Hinweis an die alte Adresse bei Änderung | 1b.3, 1b.4, 1a.4 | eigene Rolle ist nicht änderbar |
| 1b.6 | Passwort zurücksetzen per E-Mail und Notfallbefehl auf dem Server | 1b.3, 1a.4 | Link gilt einmal und läuft ab |
| 1b.7 | Zweiter Faktor, Wiederherstellungscodes, Pflicht in drei Stufen | 1b.3 | alle drei Stufen, Codes gelten einmal |
| 1b.8 | Erster Administrator und Pflicht zum zweiten Faktor im Installationsskript | 1b.5, 1b.7 | Anmeldung direkt nach der Installation |

### Phase 2: Personen erfassen

| Nr. | Arbeitspaket | Baut auf | Geprüft durch |
|---|---|---|---|
| 2.1 | Personenmodell mit Suchform der Namen | 1b.1 | Namensliste aus 2.2 |
| 2.2 | Regeln für Schreibvarianten: Akzente, Umlaute, ß, Groß-/Kleinschreibung, Bindestrich, Apostroph | – | René/Rene und Müller/Mueller gleich, Meier/Mayer verschieden |
| 2.3 | Formular mit Erfassungsgrund, Prüfung des Datums und Hinweis am Freitext | 2.1, 1b.4 | Datum in der Zukunft wird abgelehnt |
| 2.4 | Audit-Eintrag beim Erfassen, kein Hinweis auf vorhandene Einträge | 2.3, 1b.2 | Antwort ist mit und ohne Dublette gleich |

Ä, ö und ü können als „ae, oe, ue“ oder ohne Punkte geschrieben sein. Die Anwendung speichert deshalb beide Suchformen. Müller findet so Mueller und Muller, Mueller und Muller finden sich gegenseitig aber nicht.

### Phase 3: Abfrage und Audit

| Nr. | Arbeitspaket | Baut auf | Geprüft durch |
|---|---|---|---|
| 3.1 | Abfrage mit Pflichtangaben, Abfragegrund, Trefferobergrenze und Limit pro Benutzer | 2.1, 1b.2 | zu viele Treffer zeigen keinen einzigen |
| 3.2 | Audit-Eintrag vor dem Ergebnis, mit Suchangaben und gezeigten Einträgen | 3.1 | bei Audit-Fehler kein Ergebnis |
| 3.3 | Trefferliste mit Erfassungsdatum, Erfassungsgrund und Orgakennziffer | 3.1 | Ansicht auf Smartphone und Rechner |
| 3.4 | Eintrag ändern mit Begründung und sichtbarem Verlauf | 3.3 | alter und neuer Wert erscheinen in der nächsten Abfrage |
| 3.5 | Eintrag löschen mit Begründung | 3.3 | weder Eintrag noch Verlauf bleiben im Register |
| 3.6 | Audit-Ansicht mit Filter nach Zeitraum, Benutzer und Orgakennziffer | 3.2 | nur Auditoren haben Zugriff |

### Phase 4: Einstellungen und Speicherfristen

| Nr. | Arbeitspaket | Baut auf | Geprüft durch |
|---|---|---|---|
| 4.1 | Einstellungen in der Datenbank mit Standardwerten und Seite für Administratoren | 1b.4 | Änderung gilt sofort und steht im Audit |
| 4.2 | Täglicher Löschlauf für Register und Audit in beiden Installationsarten | 4.1 | Einträge kurz vor und nach Ablauf der Frist |
| 4.3 | Warnung mit Anzahl betroffener Einträge vor dem Verkürzen einer Frist | 4.1, 4.2 | Anzahl stimmt mit dem Löschlauf überein |
| 4.4 | Gestaltung mit Kacheln, einstellbaren Farben und Logo | 4.1 | Lesbarkeit bei beliebigen Farben, Ablehnen von SVG mit Skripten |

Bis Phase 4 gelten die Standardwerte aus der Roadmap fest im Programm.

### Phase 5: Sicherheit und Betrieb

| Nr. | Arbeitspaket | Baut auf | Geprüft durch |
|---|---|---|---|
| 5.1 | Verschlüsselte tägliche Datensicherung mit freiwilligem SFTP-Ziel, im Skript und in der Verwaltung einstellbar | 1a.6, 4.1 | Wiederherstellung auf leerem System |
| 5.2 | Sicherheitsprüfung der ganzen Anwendung und Beheben der Funde | 1a bis 4 | keine schweren Mängel offen |
| 5.3 | Überwachung: Löschlauf, Sicherung, E-Mail-Versand und Zertifikat | 5.1, 4.2 | absichtlich ausgelöste Störungen |
| 5.4 | Betriebsanleitung und je eine Kurzanleitung für die drei Rollen | 5.1 | Installation allein nach Anleitung |
| 5.5 | Aktualisierung von GitHub aus der Verwaltung starten (direkte Installation) | 1a.3, 4.1 | gelungene und absichtlich gescheiterte Aktualisierung |

## Arbeitsweise

- Jede Phase wird in Pull Requests umgesetzt, die jeweils für sich lauffähig sind.
- Jedes Paket bringt seine Tests mit. Bei jedem Pull Request laufen Tests, Codeprüfung und eine vollständige Installation.
- Alle Tests verwenden erfundene Personen.
- Ein Paket ist fertig, wenn seine Prüfung aus der Tabelle automatisch läuft und bestanden ist.

## Was der Betreiber beisteuert

| Wann | Was |
|---|---|
| Vor der ersten echten Installation | Server mit Debian/Ubuntu oder Docker, Hostname mit DNS-Eintrag |
| Beim eigenen Mailserver | DNS-Einträge für SPF, DKIM und DMARC, freier ausgehender Port 25 |
| Beim externen Mailserver | Server, Port, Zugangsdaten und Absenderadresse |
| Vor Phase 5 | Auf Wunsch ein SFTP-Ziel für die Datensicherung |
| Vor echten Daten | Datenschutzrechtliche Klärung laut Roadmap |
