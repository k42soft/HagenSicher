# Roadmap: Personenregister HagenSicher

Stand: 30.12.2026

HagenSicher ist eine Webanwendung, in der berechtigte Benutzer Personen erfassen und gezielt abfragen. Niemand kann das Register durchblättern, und jede Abfrage wird protokolliert.

Die einzelnen Arbeitsschritte stehen im [Umsetzungsplan](umsetzungsplan.md).

## Fortschritt

<!-- fortschritt:anfang -->
Stand 31.12.2026: 34 von 34 Arbeitspaketen sind fertig.

| Phase | Fertig | Stand |
|---|---|---|
| 0: Grundlage | 2 von 2 | fertig |
| 1a: Installationsskript | 6 von 6 | fertig |
| 1b: Anmeldung, Benutzer und Rollen | 8 von 8 | fertig |
| 2: Personen erfassen | 4 von 4 | fertig |
| 3: Abfrage und Audit | 6 von 6 | fertig |
| 4: Einstellungen und Speicherfristen | 4 von 4 | fertig |
| 5: Sicherheit und Betrieb | 4 von 4 | fertig |
<!-- fortschritt:ende -->

Der Stand jedes Arbeitspakets steht im [Dashboard](https://k42soft.github.io/HagenSicher/).

## Entscheidungen

Alle achtzehn Punkte sind entschieden (zuletzt am 31.12.2026) und im Plan eingearbeitet.

| Nr. | Frage | Empfehlung | Alternativen | Nötig vor | Status |
|---|---|---|---|---|---|
| E1 | Welche Angaben muss eine Abfrage enthalten? | Vorname, Nachname und Geburtsdatum, exakt | Nachname und Geburtsdatum; Ähnlichkeitssuche | Phase 3 | **entschieden:** Ähnlichkeitssuche, nur für Schreibvarianten desselben Namens |
| E2 | Was zeigt ein Treffer? | Treffer, Erfassungsdatum und Orgakennziffer | nur ja/nein; zusätzlich Name des Erfassers | Phase 3 | **entschieden:** wie empfohlen, zusätzlich der Erfassungsgrund |
| E3 | Wessen Einträge findet eine Abfrage? | Einträge aller Benutzer | nur die eigenen | Phase 3 | **entschieden:** wie empfohlen |
| E4 | Wer darf erfassen, wer abfragen? | jeder Benutzer beides | Rechte je Benutzer einzeln | Phase 1b | **entschieden:** wie empfohlen |
| E5 | Zweiter Faktor bei der Anmeldung? | Pflicht für Administratoren und Auditoren | keiner; Pflicht für alle | Phase 1b | **entschieden:** freiwillig, Pflicht über das Installationsskript einstellbar |
| E6 | Für welche Einträge gilt eine geänderte Speicherfrist? | für alle, gerechnet ab Erfassung | nur für neue Einträge | Phase 4 | **entschieden:** wie empfohlen |
| E7 | Wie lange bleiben Audit-Einträge gespeichert? | eigene Frist, Standard 1 Jahr | wie das Register; unbegrenzt | Phase 4 | **entschieden:** wie empfohlen |
| E8 | Welche Technik? | Django und PostgreSQL | Next.js und PostgreSQL; Laravel und MariaDB | Phase 0 | **entschieden:** wie empfohlen |
| E9 | Wie wird der Erfassungsgrund eingegeben? | Auswahlliste, von Administratoren gepflegt | Freitext; Auswahlliste plus Bemerkung | Phase 2 | **entschieden:** Freitext |
| E10 | Welche Systeme unterstützt die direkte Installation? | Debian und Ubuntu | zusätzlich Red Hat, Rocky und Alma | Phase 1a | **entschieden:** wie empfohlen |
| E11 | Dürfen Administratoren Passwörter ohne E-Mail zurücksetzen? | nein, nur per E-Mail | ja, mit einmaligem Link | Phase 1b | **entschieden:** wie empfohlen |
| E12 | Richtet das Skript eine Datensicherung ein? | täglich lokal, dazu freiwillig ein externes Ziel | nur lokal; keine | Phase 5 | **entschieden:** bei der Installation freiwillig, später in der Verwaltung änderbar |
| E13 | Wie wird die Orgakennziffer gepflegt? | Liste der Organisationen | freies Textfeld | Phase 1b | **entschieden:** freies Textfeld, je Person eindeutig |
| E14 | Braucht jede Abfrage einen Grund? | ja, Pflichtfeld | freiwillig; nein | Phase 3 | **entschieden:** wie empfohlen |
| E15 | Wer darf Einträge berichtigen oder löschen? | Benutzer derselben Orgakennziffer | nur der Erfasser; niemand | Phase 3 | **entschieden:** alle Benutzer, Änderungen sind bei der Abfrage sichtbar |
| E16 | Dürfen Benutzer Einträge vor Ablauf der Frist löschen? | ja, sofort und vollständig, mit Begründung | als gelöscht sichtbar; nur ändern | Phase 3 | **entschieden:** wie empfohlen |
| E17 | Was passiert mit den Konten ausgeschiedener Benutzer? | löschen, wenn kein Audit-Eintrag mehr übrig ist | nur sperren; von Hand löschen | Phase 5 | **entschieden:** löschen direkt nach dem Löschen ihres letzten Eintrags im Register |
| E18 | Wie lange dürfen Datensicherungen gelöschte Einträge enthalten? | einstellbar | 14 Tage; 7 Tage | Phase 5 | **entschieden:** nur so lange wie der Eintrag selbst, danach nicht wiederherstellbar |

## Installation

Ein einziges Skript, `install.sh`, richtet alles ein. Es fragt die nötigen Angaben ab und lässt sich auch ohne Rückfragen mit vorbereiteten Werten ausführen.

| Schritt | Möglichkeiten |
|---|---|
| Art der Installation | mit Docker oder direkt auf Debian oder Ubuntu |
| Abhängigkeiten | Das Skript prüft das System und installiert Fehlendes nach Rückfrage: Docker oder Python, PostgreSQL und Webserver |
| Erreichbarkeit | hinter einem vorhandenen Reverse-Proxy über die IP des Servers (Standard), sonst mit automatischem Zertifikat (Let's Encrypt) oder eigenem Zertifikat |
| E-Mail | externer Mailserver oder ein eigener, den das Skript mit einrichtet |
| Anmeldung | erster Administrator, Pflicht zum zweiten Faktor |
| Datensicherung | freiwillig: täglich verschlüsselt auf dem Server, 14 Tage aufbewahrt, dazu auf Wunsch eine Kopie auf ein SFTP-Ziel |

**Eigener Mailserver:** Er verschickt nur E-Mails der Anwendung, empfängt nichts und nimmt keine Aufträge von außen an. Das Skript zeigt die nötigen DNS-Einträge (SPF, DKIM, DMARC) an, die der Betreiber selbst setzen muss. Viele Anbieter sperren den ausgehenden Port 25, und ohne passenden Reverse-DNS-Eintrag landen E-Mails oft im Spam. Das Skript prüft beides und warnt.

**Externer Mailserver:** Das Skript fragt Server, Port, Zugangsdaten und Absender ab.

In beiden Fällen verschickt es eine Testnachricht. Der Mailserver lässt sich später durch erneuten Aufruf wechseln.

**Erneuter Aufruf:** Er aktualisiert die Anwendung und behält Einstellungen und Daten. Vor jeder Aktualisierung wird die Datenbank gesichert. Aktualisierungen startet immer der Betreiber.

## Rollen und Rechte

Jedes Konto hat genau eine Rolle. So kann niemand Abfragen stellen und zugleich das Audit oder die Benutzer verwalten.

| Aktion | Benutzer | Auditor | Administrator |
|---|---|---|---|
| Personen erfassen | ja | nein | nein |
| Einträge ändern und löschen | ja | nein | nein |
| Register abfragen | ja | nein | nein |
| Audit der Abfragen einsehen | nein | ja | nein |
| Benutzer anlegen und verwalten | nein | nein | ja |
| Einstellungen ändern | nein | nein | ja |

Die Rechte werden bei jeder Anfrage auf dem Server geprüft, nicht nur durch ausgeblendete Menüpunkte.

Ein Administrator kann seine eigene Rolle nicht ändern. Er könnte sich aber ein zweites Konto als Benutzer anlegen. Verhindern lässt sich das technisch nicht vollständig, deshalb erscheinen alle Kontoänderungen im Audit und sind für Auditoren sichtbar.

## Daten

| Bereich | Inhalt |
|---|---|
| Person | Vorname, Nachname, Geburtsdatum, Erfassungsgrund (Freitext, Pflichtfeld), Erfassungszeitpunkt, erfassender Benutzer, Orgakennziffer des Erfassers |
| Änderung | Eintrag, Zeitpunkt, Benutzer, Orgakennziffer, geändertes Feld, alter und neuer Wert, Begründung |
| Benutzer | Vorname, Nachname, E-Mail, Passwort (nur als Hash), Orgakennziffer (Pflichtfeld, eindeutig), Rolle, aktiv oder gesperrt, zweiter Faktor (falls eingerichtet) |
| Audit | Zeitpunkt, Benutzer, Orgakennziffer, Art der Aktion, Suchangaben, Abfragegrund (Freitext, Pflichtfeld), Anzahl der Treffer und angezeigte Einträge |
| Einstellungen | Speicherfrist des Registers (Standard 1 Jahr), Audit-Frist (Standard 1 Jahr), Datensicherung und SFTP-Ziel, Pflicht zum zweiten Faktor, höchste Trefferzahl, Abfragelimit, Passwort- und Sitzungsregeln |

## Festgelegte Annahmen

Diese Punkte sind nicht ausdrücklich vorgegeben. Sie gelten, solange nichts anderes entschieden wird.

- **Keine Liste:** Es gibt keine Übersicht und keinen Export der erfassten Personen, für keine Rolle. Das gilt auch für die eingebaute Verwaltungsoberfläche von Django: Personendaten sind dort nicht erreichbar.
- **Grenzen der Ähnlichkeitssuche:** Pflicht sind der Nachname und dazu Vorname oder Geburtsdatum. Gefunden werden nur andere Schreibweisen desselben Namens: Akzente (René/Rene), Umlaute und ß (Müller/Mueller, Groß/Gross), Groß- und Kleinschreibung sowie Bindestrich, Leerzeichen und Apostroph. Bloß ähnlich klingende Namen wie Meier und Mayer gelten als verschieden. Ein angegebenes Geburtsdatum muss genau stimmen. Platzhalter sind nicht erlaubt.
- **Begrenzte Trefferliste:** Eine Abfrage zeigt höchstens 10 Treffer, der Wert ist einstellbar. Gibt es mehr, fordert die Anwendung genauere Angaben und zeigt keine Treffer.
- **Kein Hinweis auf Dubletten:** Beim Erfassen meldet die Anwendung nicht, ob eine Person schon vorhanden ist. Sonst wäre das Erfassen eine Abfrage ohne Audit-Eintrag.
- **Erst Audit, dann Ergebnis:** Lässt sich der Audit-Eintrag nicht schreiben, wird kein Ergebnis angezeigt. Auch Abfragen ohne Treffer werden protokolliert.
- **Audit nicht änderbar:** Über die Anwendung kann niemand Audit-Einträge ändern oder einzeln löschen. Nur der Löschlauf entfernt sie nach Ablauf der Frist.
- **Begrenzte Zahl an Abfragen:** Pro Benutzer gilt ein einstellbares Limit gegen massenhaftes Ausprobieren.
- **Änderungen:** Alle mit der Rolle Benutzer dürfen gefundene Einträge ändern, Auditoren und Administratoren nicht. Jede Änderung braucht eine Begründung.
- **Änderungsverlauf:** Ein Treffer zeigt alle Änderungen mit Zeitpunkt, Orgakennziffer, altem und neuem Wert und Begründung. Die Suche findet nur die aktuellen Werte. Der Verlauf wird zusammen mit dem Eintrag gelöscht. Eine Änderung verlängert die Speicherfrist nicht.
- **Löschen:** Alle mit der Rolle Benutzer dürfen gefundene Einträge mit Begründung sofort löschen, samt Änderungsverlauf. Das Audit hält fest, wer wann welche Eintragsnummer warum gelöscht hat, aber nicht den Namen der erfassten Person. In Datensicherungen verschwindet der Eintrag erst mit deren Ablauf.
- **Datensicherung in der Verwaltung:** Administratoren können Sicherung und SFTP-Ziel dort einschalten und ändern. Die Sicherungen sind verschlüsselt, und der Schlüssel ist nur auf dem Server zugänglich. So kommt ein Administrator nicht über ein eigenes Ziel an die Personendaten. Jede Änderung wird protokolliert.
- **Keine Verlängerung:** Läuft die Frist eines Eintrags ab, wird er gelöscht. Wer ihn weiter braucht, erfasst die Person neu.
- **Erfassungsgrund:** Das Textfeld ist auf 500 Zeichen begrenzt. Ein Hinweis am Feld erinnert daran, dass alle Benutzer den Text sehen und keine sensiblen Angaben hineingehören. Der Text ist nicht durchsuchbar.
- **Zweiter Faktor:** Jeder kann freiwillig eine Authenticator-App einrichten. Das Installationsskript fragt, für wen sie Pflicht ist: niemanden (Standard), Administratoren und Auditoren oder alle. Administratoren können das später in der Verwaltung ändern, die Änderung wird protokolliert.
- **Orgakennziffer:** Sie gehört zu genau einer Person und kennzeichnet, wer erfasst, geändert oder abgefragt hat. Administratoren tragen sie als Text ein. Die Anwendung lehnt eine bereits vergebene Kennziffer ab und vergibt sie auch nach dem Löschen eines Kontos nicht neu.
- **Passwort zurücksetzen:** Nur per E-Mail. Für Notfälle gibt es einen Befehl direkt auf dem Server. Ändert ein Administrator die E-Mail-Adresse eines Kontos, wird die alte Adresse benachrichtigt und die Änderung protokolliert, damit niemand unbemerkt ein Konto übernimmt.
- **Keine Selbstregistrierung:** Neue Konten legt nur ein Administrator an. Die Person setzt ihr Passwort über einen Link per E-Mail.
- **Gestaltung:** Startseite und Einstellungen bestehen aus Kacheln. Primär-, Sekundär- und Akzentfarbe sowie das Logo der Organisation (SVG oder PNG) stellen Administratoren in der Verwaltung ein, jede Änderung wird protokolliert. Schriften und Schaltflächen bleiben bei jeder Farbwahl lesbar.
- **Sprache:** Die Oberfläche ist deutsch und auch auf dem Smartphone nutzbar.

## Phasen

### Phase 0: Grundlage

- Projektgerüst mit Django (aktuelle LTS-Version), PostgreSQL und lokale Entwicklungsumgebung mit Containern
- Erste Fassung des Installationsskripts, das die Anwendung einrichtet und startet
- Automatische Tests und Codeprüfung bei jedem Pull Request

**Fertig, wenn** die leere Anwendung mit einem Befehl startet und die Tests automatisch laufen.

### Phase 1a: Installationsskript

- Auswahl zwischen Docker und direkter Installation mit Prüfung und Einrichtung aller Abhängigkeiten
- Direkte Installation mit eigenem Systembenutzer, automatischem Start und PostgreSQL
- Webserver mit HTTPS in allen drei Varianten
- Eigener oder externer Mailserver mit Testnachricht
- Verständliche Fehlermeldungen, Abbruch ohne halbfertigen Zustand und ein Weg zur Deinstallation

**Fertig, wenn** beide Installationsarten auf einem frischen System automatisch getestet werden, jeweils mit eigenem und externem Mailserver.

### Phase 1b: Anmeldung, Benutzer und Rollen

- Anmeldung mit E-Mail und Passwort, Mindestlänge und Abgleich mit bekannten unsicheren Passwörtern
- Passwort per E-Mail zurücksetzen (E11), Sperre nach mehreren Fehlversuchen, automatische Abmeldung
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

- Suche nach Schreibvarianten, genaue Übereinstimmungen zuerst, mit Abfragegrund als Pflichtfeld und Limit pro Benutzer
- Trefferanzeige mit Vorname, Nachname, Geburtsdatum, Erfassungsdatum, Erfassungsgrund, Orgakennziffer und Änderungsverlauf
- Abgleich der Suchgenauigkeit mit einer Liste erfundener Namen und typischer Schreibvarianten
- Audit-Eintrag für jede Abfrage, auch ohne Treffer, mit den angezeigten Einträgen
- Ansicht für Auditoren mit Filter nach Zeitraum, Benutzer und Orgakennziffer
- Ändern gefundener Einträge mit Begründung und sichtbarem Verlauf, sofortiges Löschen mit Begründung

**Fertig, wenn** Tests belegen, dass kein Ergebnis ohne Audit-Eintrag ausgegeben wird und Auditoren und Administratoren nicht abfragen können.

### Phase 4: Einstellungen und Speicherfristen

- Verwaltungsseite für alle Einstellungen, jede Änderung wird protokolliert
- Täglicher Löschlauf für abgelaufene Einträge in Register und Audit
- Warnung mit Anzahl der betroffenen Einträge, bevor eine Frist verkürzt wird

**Fertig, wenn** abgelaufene Einträge nachweislich gelöscht werden und eine neue Frist ohne Neustart gilt.

### Phase 5: Sicherheit und Betrieb

- Sicherheitsprüfung der gesamten Anwendung
- Verschlüsselte Datensicherung, einstellbar im Skript und in der Verwaltung, mit getesteter Wiederherstellung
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

- Import und Export von Personendaten, Export des Audits
- Schnittstellen zu anderen Systemen
- Anmeldung über externe Dienste (Single Sign-on)
- Eigene App für Smartphones
