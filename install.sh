#!/usr/bin/env bash
# Richtet HagenSicher ein und startet es. Kann gefahrlos wiederholt werden:
# Eine vorhandene .env und die Datenbank bleiben erhalten.
set -euo pipefail
cd "$(dirname "$0")"

fehler() { echo "Fehler: $*" >&2; exit 1; }
zufall() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }

command -v docker >/dev/null || fehler "Docker ist nicht installiert."
docker compose version >/dev/null 2>&1 || fehler "Docker Compose (Version 2 oder neuer) fehlt."
docker info >/dev/null 2>&1 || fehler "Docker läuft nicht oder der Zugriff fehlt."

if [ -f .env ]; then
  echo "Vorhandene Einstellungen in .env werden verwendet."
else
  # Ohne .env, aber mit alter Datenbank, würde das neue Passwort nicht passen.
  if docker volume inspect hagensicher_datenbank >/dev/null 2>&1; then
    fehler "Es gibt bereits eine Datenbank, aber die Datei .env fehlt. Bitte die .env wiederherstellen."
  fi
  hostname="${HS_HOSTNAME:-}"
  if [ -z "$hostname" ] && [ -t 0 ]; then
    read -rp "Hostname der Anwendung [localhost]: " hostname
  fi
  hostname="${hostname:-localhost}"
  [[ "$hostname" =~ ^[A-Za-z0-9.-]+$ ]] || fehler "Ungültiger Hostname: $hostname"
  (
    umask 077
    printf 'HS_SECRET_KEY=%s\nHS_DB_PASSWORD=%s\nHS_HOSTNAME=%s\nHS_PORT=%s\nHS_HTTPS=0\n' \
      "$(zufall)" "$(zufall)" "$hostname" "${HS_PORT:-8000}" > .env
  )
  echo "Einstellungen wurden in .env gespeichert. Diese Datei enthält Geheimnisse."
fi

docker compose build
docker compose up -d --wait db
docker compose run --rm web python manage.py migrate --noinput
docker compose up -d --wait

echo "HagenSicher läuft: http://$(docker compose port web 8000)"
