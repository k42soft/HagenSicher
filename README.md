# HagenSicher

Personenregister, in dem berechtigte Benutzer Personen erfassen und gezielt abfragen. Jede Abfrage wird protokolliert. Umfang und Stand stehen in der [Roadmap](roadmap.md), die Arbeitsschritte im [Umsetzungsplan](umsetzungsplan.md).

**[Zum Dashboard mit dem aktuellen Fortschritt](https://k42soft.github.io/HagenSicher/)**

**Stand:** Phase 0. Anmeldung und Register gibt es noch nicht. Bitte keine echten Personendaten verwenden.

## Installieren und starten

Voraussetzung ist Docker mit Docker Compose.

```sh
./install.sh
```

Das Skript erzeugt die Geheimnisse, richtet die Datenbank ein und startet die Anwendung unter <http://127.0.0.1:8000>. Ein erneuter Aufruf aktualisiert die Anwendung und behält Einstellungen und Daten.

Die Datei `.env` enthält Geheimnisse. Sie gehört in die Datensicherung, aber nie ins Repository.

## Entwickeln

Nach der Installation mit automatischem Neustart bei Änderungen starten:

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
