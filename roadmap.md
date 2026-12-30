# Roadmap: Personenregister HagenSicher

Stand: 30.12.2026

HagenSicher ist eine Webanwendung, in der berechtigte Benutzer Personen erfassen und gezielt abfragen. Niemand kann das Register durchblättern, und jede Abfrage wird protokolliert.

## Offene Entscheidungen

Der Plan rechnet überall mit der Empfehlung. Weicht eine Entscheidung davon ab, wird er angepasst.

| Nr. | Frage | Empfehlung | Alternativen | Nötig vor | Status |
|---|---|---|---|---|---|
| E1 | Welche Angaben muss eine Abfrage enthalten? | Vorname, Nachname und Geburtsdatum, exakt | Nachname und Geburtsdatum; Ähnlichkeitssuche | Phase 3 | offen |
| E2 | Was zeigt ein Treffer? | Treffer, Erfassungsdatum und Orgakennziffer | nur ja/nein; zusätzlich Name des Erfassers | Phase 3 | offen |
| E3 | Wessen Einträge findet eine Abfrage? | Einträge aller Organisationen | nur die eigene Orgakennziffer | Phase 3 | offen |
| E4 | Wer darf erfassen, wer abfragen? | jeder Benutzer beides | Rechte je Benutzer einzeln | Phase 1 | offen |
| E5 | Zweiter Faktor bei der Anmeldung? | Pflicht für Administratoren und Auditoren | keiner; Pflicht für alle | Phase 1 | offen |
| E6 | Für welche Einträge gilt eine geänderte Speicherfrist? | für alle, gerechnet ab Erfassung | nur für neue Einträge | Phase 4 | offen |
| E7 | Wie lange bleiben Audit-Einträge gespeichert? | eigene Frist, Standard 1 Jahr | wie das Register; unbegrenzt | Phase 4 | offen |
| E8 | Welche Technik? | Django und PostgreSQL | Next.js und PostgreSQL; Laravel und MariaDB | Phase 0 | offen |

Wo die Anwendung betrieben wird, muss erst vor Phase 5 feststehen. Sie wird als Container ausgeliefert und läuft damit auf einem eigenen Server oder bei einem Cloud-Anbieter.

## Rollen und Rechte

Jedes Konto hat genau eine Rolle. So kann niemand Abfragen stellen und zugleich das Audit oder die Benutzer verwalten.

| Aktion | Benutzer | Auditor | Administrator |
|---|---|---|---|
| Personen erfassen | ja | nein | nein |
| Register abfragen | ja | nein | nein |
| Audit der Abfragen einsehen | nein | ja | nein |
| Benutzer anlegen und verwalten | nein | nein | ja |
| Einstellungen ändern | nein | nein | ja |

Die Rechte werden bei jeder Anfrage auf dem Server geprüft, nicht nur durch ausgeblendete Menüpunkte.

Ein Administrator kann seine eigene Rolle nicht ändern. Er könnte sich aber ein zweites Konto als Benutzer anlegen. Verhindern lässt sich das technisch nicht vollständig, deshalb erscheinen alle Kontoänderungen im Audit und sind für Auditoren sichtbar.

## Daten

| Bereich | Inhalt |
|---|---|
| Person | Vorname, Nachname, Geburtsdatum, Erfassungszeitpunkt, erfassender Benutzer, Orgakennziffer zum Zeitpunkt der Erfassung |
| Benutzer | Vorname, Nachname, E-Mail, Passwort (nur als Hash), Orgakennziffer (Pflichtfeld), Rolle, aktiv oder gesperrt |
| Audit | Zeitpunkt, Benutzer, Orgakennziffer, Art der Aktion, Suchangaben, Anzahl der Treffer |
| Einstellungen | Speicherfrist des Registers (Standard 1 Jahr), Audit-Frist, Passwort- und Sitzungsregeln |

## Festgelegte Annahmen

Diese Punkte sind nicht ausdrücklich vorgegeben. Sie gelten, solange nichts anderes entschieden wird.

- **Keine Liste:** Es gibt keine Übersicht und keinen Export der erfassten Personen, für keine Rolle.
- **Kein Hinweis auf Dubletten:** Beim Erfassen meldet die Anwendung nicht, ob eine Person schon vorhanden ist. Sonst wäre das Erfassen eine Abfrage ohne Audit-Eintrag.
- **Erst Audit, dann Ergebnis:** Lässt sich der Audit-Eintrag nicht schreiben, wird kein Ergebnis angezeigt. Auch Abfragen ohne Treffer werden protokolliert.
- **Audit nicht änderbar:** Über die Anwendung kann niemand Audit-Einträge ändern oder einzeln löschen. Nur der Löschlauf entfernt sie nach Ablauf der Frist.
- **Begrenzte Zahl an Abfragen:** Pro Benutzer gilt ein einstellbares Limit gegen massenhaftes Ausprobieren.
- **Korrektur und Löschung:** Benutzer können einen gefundenen Eintrag der eigenen Orgakennziffer berichtigen oder löschen. Beides wird protokolliert.
- **Keine Selbstregistrierung:** Neue Konten legt nur ein Administrator an. Die Person setzt ihr Passwort über einen Link per E-Mail.
- **Sprache:** Die Oberfläche ist deutsch und auch auf dem Smartphone nutzbar.

## Phasen

### Phase 0: Grundlage

- Projektgerüst, Datenbank und lokale Entwicklungsumgebung mit Containern
- Automatische Tests und Codeprüfung bei jedem Pull Request

**Fertig, wenn** die leere Anwendung mit einem Befehl startet und die Tests automatisch laufen.

### Phase 1: Anmeldung, Benutzer und Rollen

- Anmeldung mit E-Mail und Passwort, zweiter Faktor gemäß E5
- Passwort zurücksetzen, Sperre nach mehreren Fehlversuchen, automatische Abmeldung
- Benutzerverwaltung mit Vorname, Nachname, Orgakennziffer und Rolle
- Einrichtung des ersten Administrators über die Kommandozeile
- Audit-Grundlage, die Kontoänderungen und Anmeldungen aufzeichnet

**Fertig, wenn** ein Administrator alle drei Rollen anlegen kann und Tests jede nicht erlaubte Aktion aus der Rechtetabelle abweisen.

### Phase 2: Personen erfassen

- Formular für Vorname, Nachname und Geburtsdatum mit Prüfung der Eingaben
- Einheitliche Speicherung von Schreibweisen (Leerzeichen, Groß- und Kleinschreibung, Umlaute), damit die Abfrage zuverlässig trifft

**Fertig, wenn** ein Benutzer Personen erfassen kann und danach keine Liste der Einträge erreichbar ist.

### Phase 3: Abfrage und Audit

- Abfrage gemäß E1 bis E3 mit Limit pro Benutzer
- Audit-Eintrag für jede Abfrage, auch ohne Treffer
- Ansicht für Auditoren mit Filter nach Zeitraum, Benutzer und Orgakennziffer
- Berichtigen und Löschen gefundener Einträge

**Fertig, wenn** Tests belegen, dass kein Ergebnis ohne Audit-Eintrag ausgegeben wird und Auditoren und Administratoren nicht abfragen können.

### Phase 4: Einstellungen und Speicherfristen

- Verwaltungsseite für alle Einstellungen, jede Änderung wird protokolliert
- Täglicher Löschlauf für abgelaufene Einträge in Register und Audit
- Warnung mit Anzahl der betroffenen Einträge, bevor eine Frist verkürzt wird

**Fertig, wenn** abgelaufene Einträge nachweislich gelöscht werden und eine neue Frist ohne Neustart gilt.

### Phase 5: Sicherheit und Betrieb

- Sicherheitsprüfung der gesamten Anwendung
- Verschlüsselte Übertragung und verschlüsselte Datensicherung mit getesteter Wiederherstellung
- Löschfristen auch für Datensicherungen
- Überwachung, Betriebsanleitung und kurze Anleitungen je Rolle

**Fertig, wenn** eine Wiederherstellung erfolgreich geprobt wurde und keine schweren Sicherheitsmängel offen sind.

## Datenschutz

Das Register enthält personenbezogene Daten. Vor dem Einsatz mit echten Daten muss der Betreiber Folgendes klären, am besten mit seinem Datenschutzbeauftragten:

- Zweck und Rechtsgrundlage der Erfassung
- Information der erfassten Personen und Umgang mit Auskunfts- und Löschanträgen
- Ob eine Datenschutz-Folgenabschätzung nötig ist
- Angemessene Speicherfristen für Register und Audit

Dieses Repository ist öffentlich. Echte Personendaten und Zugangsdaten gehören nicht hinein, Tests verwenden nur erfundene Personen.

## Nicht im ersten Umfang

- Import und Export von Personendaten
- Schnittstellen zu anderen Systemen
- Anmeldung über externe Dienste (Single Sign-on)
- Eigene App für Smartphones
