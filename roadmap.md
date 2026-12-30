# Roadmap: Personenregister HagenSicher

Stand: 30.12.2026

HagenSicher ist eine Webanwendung, in der berechtigte Benutzer Personen erfassen und gezielt abfragen. Niemand kann das Register durchblättern, und jede Abfrage wird protokolliert.

## Entscheidungen

Alle neun Punkte sind entschieden (30.12.2026) und im Plan eingearbeitet.

| Nr. | Frage | Empfehlung | Alternativen | Nötig vor | Status |
|---|---|---|---|---|---|
| E1 | Welche Angaben muss eine Abfrage enthalten? | Vorname, Nachname und Geburtsdatum, exakt | Nachname und Geburtsdatum; Ähnlichkeitssuche | Phase 3 | **entschieden:** Ähnlichkeitssuche, nur für Schreibvarianten desselben Namens |
| E2 | Was zeigt ein Treffer? | Treffer, Erfassungsdatum und Orgakennziffer | nur ja/nein; zusätzlich Name des Erfassers | Phase 3 | **entschieden:** wie empfohlen, zusätzlich der Erfassungsgrund |
| E3 | Wessen Einträge findet eine Abfrage? | Einträge aller Organisationen | nur die eigene Orgakennziffer | Phase 3 | **entschieden:** wie empfohlen |
| E4 | Wer darf erfassen, wer abfragen? | jeder Benutzer beides | Rechte je Benutzer einzeln | Phase 1 | **entschieden:** wie empfohlen |
| E5 | Zweiter Faktor bei der Anmeldung? | Pflicht für Administratoren und Auditoren | keiner; Pflicht für alle | Phase 1 | **entschieden:** freiwillig, Pflicht über das Installationsskript einstellbar |
| E6 | Für welche Einträge gilt eine geänderte Speicherfrist? | für alle, gerechnet ab Erfassung | nur für neue Einträge | Phase 4 | **entschieden:** wie empfohlen |
| E7 | Wie lange bleiben Audit-Einträge gespeichert? | eigene Frist, Standard 1 Jahr | wie das Register; unbegrenzt | Phase 4 | **entschieden:** wie empfohlen |
| E8 | Welche Technik? | Django und PostgreSQL | Next.js und PostgreSQL; Laravel und MariaDB | Phase 0 | **entschieden:** wie empfohlen |
| E9 | Wie wird der Erfassungsgrund eingegeben? | Auswahlliste, von Administratoren gepflegt | Freitext; Auswahlliste plus Bemerkung | Phase 2 | **entschieden:** Freitext |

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
| Person | Vorname, Nachname, Geburtsdatum, Erfassungsgrund (Freitext, Pflichtfeld), Erfassungszeitpunkt, erfassender Benutzer, Orgakennziffer zum Zeitpunkt der Erfassung |
| Benutzer | Vorname, Nachname, E-Mail, Passwort (nur als Hash), Orgakennziffer (Pflichtfeld), Rolle, aktiv oder gesperrt, zweiter Faktor (falls eingerichtet) |
| Audit | Zeitpunkt, Benutzer, Orgakennziffer, Art der Aktion, Suchangaben, Anzahl der Treffer und angezeigte Einträge |
| Einstellungen | Speicherfrist des Registers (Standard 1 Jahr), Audit-Frist (Standard 1 Jahr), Pflicht zum zweiten Faktor, höchste Trefferzahl, Abfragelimit, Passwort- und Sitzungsregeln |

## Festgelegte Annahmen

Diese Punkte sind nicht ausdrücklich vorgegeben. Sie gelten, solange nichts anderes entschieden wird.

- **Keine Liste:** Es gibt keine Übersicht und keinen Export der erfassten Personen, für keine Rolle. Das gilt auch für die eingebaute Verwaltungsoberfläche von Django: Personendaten sind dort nicht erreichbar.
- **Grenzen der Ähnlichkeitssuche:** Pflicht sind der Nachname und dazu Vorname oder Geburtsdatum. Gefunden werden nur andere Schreibweisen desselben Namens: Akzente (René/Rene), Umlaute und ß (Müller/Mueller, Groß/Gross), Groß- und Kleinschreibung sowie Bindestrich, Leerzeichen und Apostroph. Bloß ähnlich klingende Namen wie Meier und Mayer gelten als verschieden. Ein angegebenes Geburtsdatum muss genau stimmen. Platzhalter und einzelne Buchstaben sind nicht erlaubt.
- **Begrenzte Trefferliste:** Eine Abfrage zeigt höchstens 10 Treffer, der Wert ist einstellbar. Gibt es mehr, fordert die Anwendung genauere Angaben und zeigt keine Treffer.
- **Kein Hinweis auf Dubletten:** Beim Erfassen meldet die Anwendung nicht, ob eine Person schon vorhanden ist. Sonst wäre das Erfassen eine Abfrage ohne Audit-Eintrag.
- **Erst Audit, dann Ergebnis:** Lässt sich der Audit-Eintrag nicht schreiben, wird kein Ergebnis angezeigt. Auch Abfragen ohne Treffer werden protokolliert.
- **Audit nicht änderbar:** Über die Anwendung kann niemand Audit-Einträge ändern oder einzeln löschen. Nur der Löschlauf entfernt sie nach Ablauf der Frist.
- **Begrenzte Zahl an Abfragen:** Pro Benutzer gilt ein einstellbares Limit gegen massenhaftes Ausprobieren.
- **Korrektur und Löschung:** Benutzer können einen gefundenen Eintrag der eigenen Orgakennziffer berichtigen oder löschen. Beides wird protokolliert.
- **Erfassungsgrund:** Das Textfeld ist auf 500 Zeichen begrenzt. Ein Hinweis am Feld erinnert daran, dass alle Organisationen den Text sehen und keine sensiblen Angaben hineingehören. Der Text ist nicht durchsuchbar.
- **Zweiter Faktor:** Jeder kann freiwillig eine Authenticator-App einrichten. Das Installationsskript fragt, für wen sie Pflicht ist: niemanden (Standard), Administratoren und Auditoren oder alle. Administratoren können das später in der Verwaltung ändern, die Änderung wird protokolliert.
- **Keine Selbstregistrierung:** Neue Konten legt nur ein Administrator an. Die Person setzt ihr Passwort über einen Link per E-Mail.
- **Sprache:** Die Oberfläche ist deutsch und auch auf dem Smartphone nutzbar.

## Phasen

### Phase 0: Grundlage

**Status:** umgesetzt am 30.12.2026

- Projektgerüst mit Django (aktuelle LTS-Version), PostgreSQL und lokale Entwicklungsumgebung mit Containern
- Erste Fassung des Installationsskripts, das die Anwendung einrichtet und startet
- Automatische Tests und Codeprüfung bei jedem Pull Request

**Fertig, wenn** die leere Anwendung mit einem Befehl startet und die Tests automatisch laufen.

### Phase 1: Anmeldung, Benutzer und Rollen

- Anmeldung mit E-Mail und Passwort, Mindestlänge und Abgleich mit bekannten unsicheren Passwörtern
- Passwort zurücksetzen, Sperre nach mehreren Fehlversuchen, automatische Abmeldung
- Benutzerverwaltung mit Vorname, Nachname, Orgakennziffer und Rolle
- Freiwilliger zweiter Faktor per Authenticator-App mit Wiederherstellungscodes, Zurücksetzen durch Administratoren
- Installationsskript legt den ersten Administrator an und stellt die Pflicht zum zweiten Faktor ein
- Audit-Grundlage, die Kontoänderungen und Anmeldungen aufzeichnet

**Fertig, wenn** ein Administrator alle drei Rollen anlegen kann und Tests jede nicht erlaubte Aktion aus der Rechtetabelle abweisen. Die Pflicht zum zweiten Faktor ist in allen drei Stufen getestet.

### Phase 2: Personen erfassen

- Formular für Vorname, Nachname, Geburtsdatum und Erfassungsgrund mit Prüfung der Eingaben
- Speicherung des Namens wie eingegeben und zusätzlich in einer vereinheitlichten Form für die Suche nach Schreibvarianten

**Fertig, wenn** ein Benutzer Personen erfassen kann und danach keine Liste der Einträge erreichbar ist.

### Phase 3: Abfrage und Audit

- Suche nach Schreibvarianten, genaue Übereinstimmungen zuerst, mit Limit pro Benutzer
- Trefferanzeige mit Vorname, Nachname, Geburtsdatum, Erfassungsdatum, Erfassungsgrund und Orgakennziffer
- Abgleich der Suchgenauigkeit mit einer Liste erfundener Namen und typischer Schreibvarianten
- Audit-Eintrag für jede Abfrage, auch ohne Treffer, mit den angezeigten Einträgen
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
