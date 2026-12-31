#!/usr/bin/env bash
# Installiert, aktualisiert oder entfernt HagenSicher. Hilfe: ./install.sh --hilfe
# shellcheck disable=SC2034
set -euo pipefail
export LC_ALL=C.UTF-8
cd "$(dirname "$(readlink -f "$0")")"

readonly LINUX_KONFIG=/etc/hagensicher/hagensicher.env
readonly ZIEL=/opt/hagensicher
readonly CADDY_KONFIG=/etc/caddy/hagensicher.caddy
# Die Marken zeigen, dass Webserver und Mailserver von diesem Skript stammen.
readonly CADDY_MARKE=/etc/hagensicher/eigener-webserver
readonly MAIL_MARKE=/etc/hagensicher/eigener-mailserver
readonly MAIL_ZIELE=/etc/postfix/hagensicher-ziele
readonly POSTFIX_ALT=/etc/postfix/main.cf.vor-hagensicher
readonly VARIABLEN=(HS_ART HS_HOSTNAME HS_PORT HS_BIND HS_ZERTIFIKAT HS_PROXY_IP HS_TLS_CERT HS_TLS_KEY HS_HTTPS
  HS_MAIL HS_MAIL_HOST HS_MAIL_PORT HS_MAIL_USER HS_MAIL_PASSWORD HS_MAIL_TLS HS_MAIL_ABSENDER HS_MAIL_ZIELE
  HS_SECRET_KEY HS_DB_HOST HS_DB_PORT HS_DB_PASSWORD HS_SICHERUNG_KENNWORT)

hilfe() {
  cat <<'HILFE'
Aufruf:
  ./install.sh                      installieren oder aktualisieren
  ./install.sh --neu-einrichten     alle Angaben erneut abfragen, Daten bleiben erhalten
  ./install.sh --deinstallieren     Anwendung entfernen, Daten bleiben erhalten
  ./install.sh --deinstallieren --mit-daten   auch alle Daten endgültig löschen
  ./install.sh --mail-pruefen       DNS-Einträge für den eigenen Mailserver zeigen, prüfen und Fehler beim Versand nennen
  --ja                              Rückfragen mit Ja beantworten

Ohne Rückfragen installieren: Angaben als Umgebungsvariablen setzen.
  HS_ART            docker | linux (Debian oder Ubuntu, als root)
  HS_HOSTNAME       z. B. register.example.de
  HS_ZERTIFIKAT     proxy (vorhandener Reverse-Proxy) | auto (Let's Encrypt) | eigen | ohne (nur localhost)
  HS_PROXY_IP       Adresse des Reverse-Proxys, mehrere mit Komma, auch Netze wie 10.0.0.0/24
  HS_TLS_CERT, HS_TLS_KEY   Dateien bei HS_ZERTIFIKAT=eigen
  HS_PORT           Port der Anwendung über 1024, Standard 8000
  HS_MAIL           extern | eigen
  HS_MAIL_ABSENDER  z. B. register@example.de
  HS_MAIL_HOST, HS_MAIL_PORT, HS_MAIL_USER, HS_MAIL_PASSWORD
  HS_MAIL_TLS       starttls | tls | ohne
  HS_MAIL_ZIELE     bei HS_MAIL=eigen: fester Mailserver für einzelne Empfängerdomains ohne MX-Eintrag,
                    z. B. example.de=mail.hoster.example,example.org=192.0.2.5
  HS_ADMIN_EMAIL, HS_ADMIN_VORNAME, HS_ADMIN_NACHNAME, HS_ADMIN_KENNZIFFER   erster Administrator
  HS_FAKTOR_PFLICHT keine | admin_auditor | alle (zweiter Faktor bei der Anmeldung)
  HS_SICHERUNG      ja | nein (tägliche Datensicherung)
  HS_SFTP           zusätzliche Kopie, z. B. sicherung@server.example.de:22/ordner (freiwillig)
  HS_TESTMAIL_AN    Empfänger einer Testnachricht (freiwillig)
HILFE
}

# ---------------------------------------------------------------- Hilfsmittel

meldung() { printf '\n==> %s\n' "$*"; }
warnung() { printf 'Achtung: %s\n' "$*" >&2; }
fehler() { printf 'Fehler: %s\n' "$*" >&2; exit 1; }
zufall() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }
interaktiv() { [ -t 0 ]; }

PROTOKOLL=$(mktemp)
# Ordner mit dem Stand vor der Installation. Solange er gesetzt ist, wird bei einem Fehler alles zurückgenommen.
VORHER=''

beenden() {
  local code=$?
  trap - EXIT
  trap '' INT TERM
  if [ -n "$VORHER" ]; then
    set +e
    meldung "Fehlgeschlagen. Alle Änderungen werden zurückgenommen"
    "${HS_ART}_zuruecknehmen"
    rm -rf "$VORHER"
  fi
  rm -f "$PROTOKOLL"
  exit "$code"
}
trap beenden EXIT
trap 'exit 130' INT TERM

abgeschlossen() { rm -rf "$VORHER"; VORHER=''; }

# Führt einen Befehl ohne Ausgabe aus und zeigt sie nur bei einem Fehler.
leise() {
  if ! "$@" >"$PROTOKOLL" 2>&1 </dev/null; then
    tail -n 25 "$PROTOKOLL" >&2
    fehler "Der Befehl ist fehlgeschlagen: $1 ${2:-}"
  fi
}

bestaetigen() {
  [ "$JA" = 1 ] && return 0
  interaktiv || return 1
  local antwort
  read -rp "$1 [j/N] " antwort
  [[ "$antwort" =~ ^[jJyY] ]]
}

# grep ohne -q, weil ein früher Abbruch mit pipefail als Fehler gelten würde.
paket_da() { dpkg -s "$1" 2>/dev/null | grep '^Status: install ok' >/dev/null; }

# Auch Programme, die nur auf einer bestimmten Adresse lauschen, belegen den Port.
port_belegt() { [ -n "$(port_nutzer "$1")" ] || (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
port_nutzer() { ss -Htlnp "sport = :$1" 2>/dev/null || true; }

# Liest einen Wert aus einer Konfigurationsdatei, ohne sie auszuführen.
wert_aus() {
  local zeile
  zeile=$(grep -m1 "^$2=" "$1" || true)
  zeile=${zeile#*=}
  if [[ "$zeile" == \'*\' ]]; then zeile=${zeile:1:-1}; fi
  printf '%s' "$zeile"
}

# ------------------------------------------------------------------- Angaben

pruefe() {
  local name=$1 wert=$2
  # Zeilenumbrüche und einfache Anführungszeichen lassen sich nicht sicher speichern.
  if [[ "$wert" == *$'\n'* || ( "$name" != HS_ADMIN_* && "$wert" == *\'* ) ]]; then
    echo "Einfache Anführungszeichen und Zeilenumbrüche sind nicht erlaubt."; return 1
  fi
  case $name in
    HS_ART) [[ "$wert" =~ ^(docker|linux)$ ]] || { echo "Bitte docker oder linux angeben."; return 1; } ;;
    HS_ZERTIFIKAT) [[ "$wert" =~ ^(auto|eigen|proxy|ohne)$ ]] || { echo "Bitte auto, eigen, proxy oder ohne angeben."; return 1; } ;;
    HS_MAIL) [[ "$wert" =~ ^(extern|eigen)$ ]] || { echo "Bitte extern oder eigen angeben."; return 1; } ;;
    HS_MAIL_TLS) [[ "$wert" =~ ^(starttls|tls|ohne)$ ]] || { echo "Bitte starttls, tls oder ohne angeben."; return 1; } ;;
    HS_HOSTNAME) [[ "$wert" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]] || { echo "Das ist kein gültiger Hostname."; return 1; } ;;
    HS_MAIL_HOST) [[ "$wert" =~ ^[A-Za-z0-9.:-]+$ ]] || { echo "Das ist kein gültiger Servername."; return 1; } ;;
    HS_PORT) [[ "$wert" =~ ^[0-9]{1,5}$ ]] && ((10#$wert >= KLEINSTER_PORT && 10#$wert <= 65535)) || { echo "Bitte einen Port zwischen $KLEINSTER_PORT und 65535 angeben, z. B. 8000."; return 1; } ;;
    HS_MAIL_PORT) [[ "$wert" =~ ^[0-9]{1,5}$ ]] && ((10#$wert >= 1 && 10#$wert <= 65535)) || { echo "Bitte einen Port zwischen 1 und 65535 angeben."; return 1; } ;;
    HS_SICHERUNG) [[ "$wert" =~ ^(ja|nein)$ ]] || { echo "Bitte ja oder nein angeben."; return 1; } ;;
    HS_SFTP) [[ "$wert" =~ ^[A-Za-z0-9_][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9.-]*(:[0-9]{1,5})?(/[A-Za-z0-9._/-]*)?$ ]] || { echo "Bitte in der Form benutzer@server:port/ordner angeben."; return 1; } ;;
    HS_FAKTOR_PFLICHT) [[ "$wert" =~ ^(keine|admin_auditor|alle)$ ]] || { echo "Bitte keine, admin_auditor oder alle angeben."; return 1; } ;;
    HS_MAIL_ABSENDER|HS_TESTMAIL_AN|HS_ADMIN_EMAIL) [[ "$wert" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$ ]] || { echo "Das ist keine gültige E-Mail-Adresse."; return 1; } ;;
    HS_MAIL_USER|HS_MAIL_PASSWORD) [[ "$wert" != *[!\ -~]* ]] || { echo "Umlaute und andere Sonderzeichen außerhalb von ASCII sind hier nicht möglich."; return 1; } ;;
    HS_PROXY_IP) [[ "$wert" =~ ^[0-9A-Fa-f.:/]+(,[0-9A-Fa-f.:/]+)*$ ]] || { echo "Bitte IP-Adressen ohne Leerzeichen angeben, mehrere mit Komma getrennt."; return 1; } ;;
    HS_MAIL_ZIELE)
      local paar='[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?=[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:[0-9]{1,5})?'
      [[ "$wert" =~ ^$paar(,$paar)*$ ]] || { echo "Bitte in der Form example.de=mail.hoster.example angeben, mehrere mit Komma und ohne Leerzeichen."; return 1; } ;;
    HS_TLS_CERT|HS_TLS_KEY) [[ "$wert" == /* && -r "$wert" && -f "$wert" ]] || { echo "Bitte den vollständigen Pfad einer lesbaren Datei angeben."; return 1; } ;;
  esac
}

# frage NAME "Text" [Standard]
# Reihenfolge: Umgebungsvariable, gespeicherter Wert, Eingabe, Standard.
frage() {
  local name=$1 text=$2 standard=${3-} pflicht=1 wert problem
  [ $# -ge 3 ] && [ -z "$standard" ] && pflicht=0
  if [ -n "${VORGABE[$name]+x}" ]; then
    wert=${VORGABE[$name]}
    if [ -n "$wert" ] || [ $pflicht = 1 ]; then problem=$(pruefe "$name" "$wert") || fehler "$name: $problem"; fi
    printf -v "$name" '%s' "$wert"
    return
  fi
  if [ -n "${GESPEICHERT[$name]+x}" ] && [ "$NEU" = 0 ]; then
    printf -v "$name" '%s' "${GESPEICHERT[$name]}"
    return
  fi
  [ -n "${GESPEICHERT[$name]-}" ] && standard=${GESPEICHERT[$name]}
  if ! interaktiv; then
    [ -n "$standard" ] || [ $pflicht = 0 ] || fehler "Die Angabe $name fehlt. Hilfe: ./install.sh --hilfe"
    [ -z "$standard" ] || problem=$(pruefe "$name" "$standard") || fehler "$name: $problem"
    printf -v "$name" '%s' "$standard"
    return
  fi
  while true; do
    if [[ "$name" == *PASSWORD ]]; then
      read -rsp "$text${standard:+ [unverändert]}: " wert; echo
    else
      read -rp "$text${standard:+ [$standard]}: " wert
    fi
    wert=${wert:-$standard}
    if [ -z "$wert" ] && [ $pflicht = 0 ]; then break; fi
    if [ -n "$wert" ] && problem=$(pruefe "$name" "$wert"); then break; fi
    echo "  ${problem:-Diese Angabe ist nötig.}"
  done
  printf -v "$name" '%s' "$wert"
}

hostname_erfassen() {
  while true; do
    frage HS_HOSTNAME "Hostname, unter dem die Anwendung im Browser erreichbar ist, z. B. register.example.de"
    [ "$HS_HOSTNAME" = localhost ] && interaktiv && [ -z "${VORGABE[HS_HOSTNAME]-}" ] \
      && { [ "$NEU" = 1 ] || [ -z "${GESPEICHERT[HS_HOSTNAME]-}" ]; } || return 0
    echo "Mit localhost ist die Anwendung nur auf diesem Rechner selbst erreichbar, auch nicht über einen Reverse-Proxy."
    ! bestaetigen "Wirklich nur zum Ausprobieren auf diesem Rechner?" || return 0
    unset 'GESPEICHERT[HS_HOSTNAME]'
  done
}

# Eine Installation, die nicht läuft, hat womöglich falsche Angaben. Sie sollen nicht still weitergelten.
vorhandene_pruefen() {
  [ -n "$VORHANDEN" ] && [ "$NEU" = 0 ] && interaktiv || return 0
  local HS_PORT=${GESPEICHERT[HS_PORT]:-8000}
  if [ "$VORHANDEN" = linux ]; then
    ! linux_erreichbar 3 || return 0
  else
    [ -z "$(docker compose ps -q --status running web 2>/dev/null)" ] || return 0
  fi
  echo "Die vorhandene Installation läuft nicht. Bitte prüfe deshalb alle Angaben noch einmal, Daten bleiben erhalten."
  NEU=1
  unset 'GESPEICHERT[HS_ZERTIFIKAT]' 'GESPEICHERT[HS_PORT]'
  [ "${GESPEICHERT[HS_HOSTNAME]-}" != localhost ] || unset 'GESPEICHERT[HS_HOSTNAME]' 'GESPEICHERT[HS_MAIL_ABSENDER]'
}

angaben_erfassen() {
  if interaktiv && { [ "$NEU" = 1 ] || [ ${#GESPEICHERT[@]} = 0 ]; }; then
    echo "HagenSicher einrichten. Mit der Eingabetaste übernimmst du den Vorschlag in Klammern."
  fi
  frage HS_ART "Installationsart: docker oder linux (direkt auf Debian/Ubuntu)" docker
  if [ -n "$VORHANDEN" ] && [ "$HS_ART" != "$VORHANDEN" ]; then
    fehler "HagenSicher ist hier schon mit der Art $VORHANDEN installiert. Ein Wechsel ist nicht möglich."
  fi
  hostname_erfassen
  if [ "$HS_HOSTNAME" = localhost ]; then
    # Auf localhost sind nur diese beiden Varianten sinnvoll.
    [ "${GESPEICHERT[HS_ZERTIFIKAT]-}" = auto ] && unset 'GESPEICHERT[HS_ZERTIFIKAT]'
    frage HS_ZERTIFIKAT "HTTPS: ohne (nur zum Ausprobieren) oder eigen (eigenes Zertifikat)" ohne
    [[ "$HS_ZERTIFIKAT" =~ ^(ohne|eigen)$ ]] || fehler "Für $HS_ZERTIFIKAT ist ein echter Hostname nötig."
  else
    [ "${GESPEICHERT[HS_ZERTIFIKAT]-}" = ohne ] && unset 'GESPEICHERT[HS_ZERTIFIKAT]'
    frage HS_ZERTIFIKAT "HTTPS: proxy (dein Reverse-Proxy, z. B. nginx, übernimmt es), auto (Zertifikat von Let's Encrypt hier) oder eigen (eigenes Zertifikat hier)" proxy
    [ "$HS_ZERTIFIKAT" != ohne ] || fehler "Ohne HTTPS ist nur localhost erlaubt."
  fi
  HS_BIND=127.0.0.1 HS_PROXY_IP=''
  if [ "$HS_ZERTIFIKAT" = proxy ]; then
    # Der Proxy läuft meist auf einem anderen Rechner und braucht Zugriff über die IP des Servers.
    HS_BIND=0.0.0.0
    frage HS_PROXY_IP "IP-Adresse des Reverse-Proxys, nur er erhält dann Zugriff (leer = keine Einschränkung)" ''
  fi
  HS_TLS_CERT='' HS_TLS_KEY=''
  if [ "$HS_ZERTIFIKAT" = eigen ]; then
    frage HS_TLS_CERT "Zertifikat mit Zwischenzertifikaten (PEM, vollständiger Pfad)"
    frage HS_TLS_KEY "Privater Schlüssel (PEM, vollständiger Pfad)"
  fi
  if [ "$HS_ZERTIFIKAT" = ohne ]; then HS_HTTPS=0; else HS_HTTPS=1; fi
  # Unter Linux läuft der Dienst ohne root-Rechte und darf Ports unter 1024 nicht öffnen.
  KLEINSTER_PORT=1
  [ "$HS_ART" = docker ] || KLEINSTER_PORT=1024
  frage HS_PORT "Port der Anwendung (bitte über 1024)" 8000
  local problem
  problem=$(pruefe HS_PORT "$HS_PORT") || fehler "HS_PORT: $problem"
  if [[ "$HS_ZERTIFIKAT" =~ ^(auto|eigen)$ && "$HS_PORT" =~ ^0*(80|443)$ ]]; then
    fehler "Die Ports 80 und 443 braucht hier der Webserver für HTTPS. Bitte einen anderen Port wählen, z. B. 8000."
  fi

  frage HS_MAIL "E-Mail-Versand: extern (vorhandener Mailserver) oder eigen (wird hier eingerichtet)" eigen
  if [ "$HS_HOSTNAME" = localhost ]; then
    frage HS_MAIL_ABSENDER "Absenderadresse" register@example.com
  else
    frage HS_MAIL_ABSENDER "Absenderadresse" "register@$HS_HOSTNAME"
  fi
  HS_MAIL_ZIELE=''
  if [ "$HS_MAIL" = extern ]; then
    # Werte eines vorherigen eigenen Mailservers taugen nicht als Vorschlag.
    if [ "${GESPEICHERT[HS_MAIL]-}" != extern ]; then
      unset 'GESPEICHERT[HS_MAIL_HOST]' 'GESPEICHERT[HS_MAIL_PORT]' 'GESPEICHERT[HS_MAIL_USER]' \
        'GESPEICHERT[HS_MAIL_PASSWORD]' 'GESPEICHERT[HS_MAIL_TLS]'
    fi
    frage HS_MAIL_HOST "Mailserver"
    frage HS_MAIL_TLS "Verschlüsselung: starttls, tls oder ohne" starttls
    local standardport=587
    [ "$HS_MAIL_TLS" = tls ] && standardport=465
    [ "$HS_MAIL_TLS" = ohne ] && standardport=25
    frage HS_MAIL_PORT "Port" $standardport
    frage HS_MAIL_USER "Benutzername (leer, wenn keine Anmeldung nötig ist)" ''
    HS_MAIL_PASSWORD=''
    if [ -n "$HS_MAIL_USER" ]; then frage HS_MAIL_PASSWORD "Passwort"; fi
  else
    HS_MAIL_PORT=25 HS_MAIL_USER='' HS_MAIL_PASSWORD='' HS_MAIL_TLS=ohne
    if [ "$HS_ART" = docker ]; then HS_MAIL_HOST=mail; else HS_MAIL_HOST=127.0.0.1; fi
    local ziele=''
    # Eine von Hand angelegte Liste gilt weiter.
    if [ "$HS_ART" = linux ] && [ -r "$MAIL_ZIELE" ]; then
      ziele=$(sed -nE 's/^([A-Za-z0-9.-]+)[[:space:]]+smtp:\[?([A-Za-z0-9.-]+)\]?(:[0-9]+)?[[:space:]]*$/\1=\2\3/p' "$MAIL_ZIELE" | paste -sd, -)
      [ -z "$ziele" ] || [ -n "${GESPEICHERT[HS_MAIL_ZIELE]+x}" ] || GESPEICHERT[HS_MAIL_ZIELE]=$ziele
    fi
    if interaktiv && { [ "$NEU" = 1 ] || [ -z "${GESPEICHERT[HS_MAIL_ZIELE]+x}" ]; } && [ -z "${VORGABE[HS_MAIL_ZIELE]+x}" ]; then
      echo "Hat die Domain eines Empfängers keinen MX-Eintrag, kommen E-Mails dort nur mit einem fest angegebenen Mailserver an."
    fi
    frage HS_MAIL_ZIELE "Feste Mailserver, z. B. example.de=mail.hoster.example (leer = keine)" ''
  fi

  HS_SECRET_KEY=${GESPEICHERT[HS_SECRET_KEY]:-$(zufall)}
  HS_DB_PASSWORD=${GESPEICHERT[HS_DB_PASSWORD]:-$(zufall)}
  HS_SICHERUNG_KENNWORT=${GESPEICHERT[HS_SICHERUNG_KENNWORT]:-$(zufall)}
  HS_DB_HOST=127.0.0.1 HS_DB_PORT=5432
  [ "$HS_ART" = docker ] && HS_DB_HOST=db
  return 0
}

konfig_schreiben() {
  local datei=$1 name
  (
    umask 077
    {
      echo "# Von install.sh verwaltet. Enthält Geheimnisse."
      for name in "${VARIABLEN[@]}"; do printf "%s='%s'\n" "$name" "${!name}"; done
      if [ "$HS_ART" = docker ]; then
        local profile=()
        [[ "$HS_ZERTIFIKAT" =~ ^(auto|eigen)$ ]] && profile+=(caddy)
        [ "$HS_MAIL" = eigen ] && profile+=(mail)
        (IFS=,; echo "COMPOSE_PROFILES=${profile[*]-}")
      fi
    } > "$datei.neu"
  )
  mv "$datei.neu" "$datei"
}

# ------------------------------------------------------- Gemeinsame Prüfungen

system_erkennen() {
  [ -r /etc/os-release ] || return 1
  local kennung version
  kennung=$(. /etc/os-release; echo "$ID")
  version=$(. /etc/os-release; echo "${VERSION_ID%%.*}")
  case $kennung in
    debian) [ "$version" -ge 12 ] ;;
    ubuntu) [ "$version" -ge 24 ] ;;
    *) false ;;
  esac
}

ports_pruefen() {
  local port
  # Bei einer Aktualisierung belegt die laufende Anwendung ihre Ports selbst.
  if [ "${GESPEICHERT[HS_PORT]-}" != "$HS_PORT" ] && port_belegt "$HS_PORT"; then
    fehler "Port $HS_PORT ist schon belegt. Einen anderen wählst du mit HS_PORT."
  fi
  if [[ "$HS_ZERTIFIKAT" =~ ^(auto|eigen)$ && ! "${GESPEICHERT[HS_ZERTIFIKAT]-}" =~ ^(auto|eigen)$ ]]; then
    for port in 80 443; do
      ! port_belegt $port || fehler "Port $port ist schon belegt ($(port_nutzer $port | grep . || echo "Programm unbekannt")). Läuft hier ein Webserver, wähle HS_ZERTIFIKAT=proxy."
    done
  fi
}

hostname_pruefen() {
  if [ "$HS_ZERTIFIKAT" = auto ] && ! getent hosts "$HS_HOSTNAME" >/dev/null; then
    warnung "$HS_HOSTNAME ist im DNS nicht zu finden. Ohne DNS-Eintrag gibt es kein Zertifikat."
  fi
}

# Zeigt und prüft die DNS-Einträge für den eigenen Mailserver und nennt Nachrichten, die nicht zugestellt wurden.
mail_pruefen() {
  if [ "$HS_MAIL" != eigen ]; then leise "$@" mail_hinweise; return; fi
  local ergebnis
  local ausfuehren=(bash) skript=installation/mail/pruefen.sh protokoll
  if [ "$HS_ART" = docker ]; then ausfuehren=(docker compose exec -T mail bash) skript=/usr/local/bin/pruefen.sh; fi
  meldung "Eigener Mailserver (jederzeit mit ./install.sh --mail-pruefen)"
  ergebnis=$("${ausfuehren[@]}" "$skript" "$HS_HOSTNAME" "${HS_MAIL_ABSENDER##*@}" /etc/dkim </dev/null) \
    || warnung "Die Prüfung ließ sich nicht ausführen."
  printf '%s\n' "$ergebnis"
  # Ohne die wartenden Nachrichten, weil darin Adressen von Empfängern stehen.
  "$@" mail_hinweise <<< "${ergebnis%%Wartende Nachrichten*}" >/dev/null 2>&1 \
    || warnung "Die DNS-Einträge ließen sich nicht in die Verwaltung übernehmen."
  if [ "$HS_ART" = docker ]; then
    protokoll=$(docker compose logs --no-log-prefix --tail 2000 mail 2>/dev/null || true)
  else
    protokoll=$(journalctl -t postfix/smtp -n 2000 --no-pager -o cat 2>/dev/null || true)
  fi
  protokoll=$(grep 'status=bounced' <<< "$protokoll" | sed -E 's/.*(to=<[^>]*>).*status=bounced/  \1/' | tail -n 5 || true)
  [ -z "$protokoll" ] || printf 'Zuletzt endgültig abgelehnt:\n%s\n' "$protokoll"
}
testmail() {
  local HS_TESTMAIL_AN=''
  frage HS_TESTMAIL_AN "Testnachricht senden an (leer = keine)" ''
  [ -n "$HS_TESTMAIL_AN" ] || return 0
  if "$@" sendtestemail "$HS_TESTMAIL_AN" >"$PROTOKOLL" 2>&1 </dev/null; then
    echo "Der Mailserver hat die Testnachricht angenommen. Bitte prüfe, ob sie bei $HS_TESTMAIL_AN ankommt."
  else
    tail -n 3 "$PROTOKOLL" >&2
    warnung "Die Testnachricht ließ sich nicht senden. Die Angaben änderst du mit ./install.sh --neu-einrichten"
  fi
}

# verwaltung_einrichten BEFEHL...: Pflicht zum zweiten Faktor und erster Administrator
verwaltung_einrichten() {
  local HS_SICHERUNG='' HS_SFTP=''
  leise "$@" sicherung --nur-vorbereiten
  if [ "$ERSTLAUF" = 1 ] || [ "$NEU" = 1 ] || [ -n "${VORGABE[HS_SICHERUNG]+x}" ]; then
    frage HS_SICHERUNG "Tägliche verschlüsselte Datensicherung: ja oder nein (später in der Verwaltung änderbar)" ja
    if [ "$HS_SICHERUNG" = ja ]; then
      frage HS_SFTP "Zusätzliche Kopie auf einen SFTP-Server, als benutzer@server:port/ordner (leer = keine)" ''
    fi
    leise "$@" sicherung_einstellen "$HS_SICHERUNG" "$HS_SFTP"
  fi
  local HS_FAKTOR_PFLICHT='' HS_ADMIN_EMAIL='' HS_ADMIN_VORNAME='' HS_ADMIN_NACHNAME='' HS_ADMIN_KENNZIFFER=''
  # Später ändern Administratoren die Pflicht in der Anwendung, deshalb nur auf Wunsch überschreiben.
  if [ "$ERSTLAUF" = 1 ] || [ "$NEU" = 1 ] || [ -n "${VORGABE[HS_FAKTOR_PFLICHT]+x}" ]; then
    frage HS_FAKTOR_PFLICHT "Zweiter Faktor ist Pflicht für: keine, admin_auditor oder alle" keine
    leise "$@" faktor_pflicht "$HS_FAKTOR_PFLICHT"
  fi
  "$@" admin_vorhanden >/dev/null 2>&1 </dev/null && return 0
  if ! interaktiv && [ -z "${VORGABE[HS_ADMIN_EMAIL]-}" ]; then
    warnung "Es gibt noch keinen Administrator. Lege ihn mit den Angaben HS_ADMIN_... und einem erneuten Aufruf an."
    return 0
  fi
  meldung "Ersten Administrator anlegen"
  frage HS_ADMIN_EMAIL "E-Mail"
  frage HS_ADMIN_VORNAME "Vorname"
  frage HS_ADMIN_NACHNAME "Nachname"
  frage HS_ADMIN_KENNZIFFER "Orgakennziffer"
  if ! ADMIN_LINK=$("$@" admin_anlegen --email="$HS_ADMIN_EMAIL" --vorname="$HS_ADMIN_VORNAME" \
    --nachname="$HS_ADMIN_NACHNAME" --orgakennziffer="$HS_ADMIN_KENNZIFFER" 2>"$PROTOKOLL" </dev/null); then
    tail -n 2 "$PROTOKOLL" >&2
    warnung "Der Administrator ließ sich nicht anlegen. Bitte das Skript erneut aufrufen."
  fi
}

abschluss() {
  local adresse
  case $HS_ZERTIFIKAT in
    ohne) adresse="http://localhost:$HS_PORT" ;;
    *) adresse="https://$HS_HOSTNAME" ;;
  esac
  meldung "HagenSicher läuft: $adresse"
  if [ "$HS_ZERTIFIKAT" = proxy ]; then
    local ip
    ip=$(hostname -I 2>/dev/null | awk '{print $1}')
    cat <<PROXY
Richte deinen Reverse-Proxy so ein:
  Ziel:       http://${ip:-IP-DIESES-SERVERS}:$HS_PORT
  Host:       unverändert weitergeben ($HS_HOSTNAME)
  Kopfzeile:  X-Forwarded-Proto: https
PROXY
    [ -n "$HS_PROXY_IP" ] || warnung "Port $HS_PORT ist für alle Rechner im Netz offen und nicht verschlüsselt. Beschränke ihn mit HS_PROXY_IP oder einer Firewall auf den Proxy."
  fi
  if [ -n "$ADMIN_LINK" ] || [ -z "${GESPEICHERT[HS_SICHERUNG_KENNWORT]-}" ]; then
    printf '\nKennwort der Datensicherung (bitte außerhalb dieses Servers aufbewahren, ohne es ist keine Sicherung lesbar):\n\n  %s\n' "$HS_SICHERUNG_KENNWORT"
  fi
  if [ -n "$ADMIN_LINK" ]; then
    printf '\nÖffne diesen Link und lege das Passwort des Administrators fest.\nEr gilt 24 Stunden und nur einmal:\n\n  %s\n' "$ADMIN_LINK"
  fi
}

# -------------------------------------------------------------------- Docker

docker_bereitstellen() {
  if command -v docker >/dev/null && docker compose version >/dev/null 2>&1; then
    docker info >/dev/null 2>&1 || fehler "Docker läuft nicht oder der Zugriff fehlt. Bitte mit sudo aufrufen und bei Bedarf Docker starten: sudo systemctl start docker"
    return
  fi
  system_erkennen || fehler "Docker mit Docker Compose fehlt. Bitte zuerst installieren: https://docs.docker.com/engine/install/"
  [ "$(id -u)" = 0 ] || fehler "Docker mit Docker Compose fehlt. Zum Installieren bitte sudo ./install.sh aufrufen."
  bestaetigen "Docker fehlt. Jetzt aus der offiziellen Paketquelle von Docker installieren?" \
    || fehler "Ohne Docker geht es nicht weiter. Mit --ja wird es ohne Rückfrage installiert."
  meldung "Docker installieren"
  local kennung name
  kennung=$(. /etc/os-release; echo "$ID")
  name=$(. /etc/os-release; echo "$VERSION_CODENAME")
  export DEBIAN_FRONTEND=noninteractive
  leise apt-get update
  leise apt-get install -y ca-certificates curl
  install -m 0755 -d /etc/apt/keyrings
  leise curl -fsSL "https://download.docker.com/linux/$kennung/gpg" -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/$kennung $name stable" \
    > /etc/apt/sources.list.d/docker.list
  leise apt-get update
  leise apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  if [ -d /run/systemd/system ]; then leise systemctl enable --now docker; fi
  local versuch
  for versuch in $(seq 20); do docker info >/dev/null 2>&1 && return 0; sleep 1; done
  fehler "Docker wurde installiert, läuft aber nicht. Hinweise zeigt: journalctl -u docker"
}

docker_manage() { docker compose exec -T web python manage.py "$@"; }

docker_installieren() {
  docker_bereitstellen
  if [ ! -f .env ] && docker volume inspect hagensicher_datenbank >/dev/null 2>&1; then
    # Ein neues Passwort würde nicht zur vorhandenen Datenbank passen.
    fehler "Es gibt bereits eine Datenbank, aber die Datei .env fehlt. Bitte die .env wiederherstellen."
  fi
  ports_pruefen
  hostname_pruefen

  if [ -n "$(docker compose ps -q --status running db 2>/dev/null)" ]; then
    meldung "Datenbank vor der Aktualisierung sichern"
    mkdir -p sicherungen && chmod 700 sicherungen
    (umask 077; docker compose exec -T db pg_dump -U hagensicher -Fc hagensicher > sicherungen/neu.dump) \
      || fehler "Die Sicherung ist fehlgeschlagen. Es wurde nichts verändert."
    # Nach gelungener Aktualisierung verschwindet sie, damit gelöschte Personen nicht darin überdauern.
    mv sicherungen/neu.dump sicherungen/vor-aktualisierung.dump
  fi

  VORHER=$(mktemp -d)
  if [ -f .env ]; then
    cp -p .env "$VORHER/.env"
    docker tag hagensicher-web hagensicher-web:vorher >/dev/null 2>&1 || true
  fi
  meldung "Anwendung bauen"
  konfig_schreiben .env
  docker compose build || fehler "Das Bauen ist fehlgeschlagen."

  meldung "Datenbank einrichten"
  leise docker compose up -d --wait db
  leise docker compose run --rm -T --no-deps web python manage.py migrate --noinput
  meldung "Dienste starten"
  # Nicht mehr gewählte Dienste (Webserver, Mailserver) anhalten.
  local dienst
  for dienst in caddy mail; do
    grep -Eq "^COMPOSE_PROFILES=.*$dienst" .env || docker compose --profile "$dienst" rm -sf "$dienst" >/dev/null 2>&1
  done
  if ! docker compose up -d --wait; then
    docker compose logs --tail 25 >&2
    fehler "Mindestens ein Dienst startet nicht."
  fi

  mail_pruefen docker_manage
  verwaltung_einrichten docker_manage
  abgeschlossen
  docker rmi hagensicher-web:vorher >/dev/null 2>&1 || true
  rm -f sicherungen/vor-aktualisierung.dump
  testmail docker_manage
  abschluss
}

docker_zuruecknehmen() {
  if [ ! -f "$VORHER/.env" ]; then
    # Ohne vorherige .env gab es keine Datenbank, das ist am Anfang geprüft.
    docker compose --profile caddy --profile mail down -v --remove-orphans >/dev/null 2>&1
    rm -f .env .env.neu
    echo "Die Installation ist vollständig zurückgenommen, es sind keine Angaben gespeichert."
    return
  fi
  docker compose --profile caddy --profile mail down >/dev/null 2>&1
  cp -p "$VORHER/.env" .env
  docker tag hagensicher-web:vorher hagensicher-web >/dev/null 2>&1 && docker rmi hagensicher-web:vorher >/dev/null 2>&1
  if docker compose up -d --wait >/dev/null 2>&1; then
    echo "Es läuft wieder die vorherige Fassung mit den vorherigen Angaben."
  else
    echo "Die vorherigen Angaben gelten wieder. Auch damit startet die Anwendung nicht, wie schon vor diesem Aufruf."
  fi
}

docker_deinstallieren() {
  leise docker compose --profile caddy --profile mail down --remove-orphans
  if [ "$MIT_DATEN" = 1 ]; then
    leise docker compose --profile caddy --profile mail down -v
    rm -rf .env sicherungen
  fi
}

# --------------------------------------------------------- Direkt auf Linux

# Vorlagen für LXC-Container bringen oft ein Postfix mit, das nur lokale Nachrichten annimmt.
postfix_unbenutzt() {
  [ -s /etc/postfix/main.cf ] || return 0
  [[ "$(postconf -h inet_interfaces 2>/dev/null)" =~ ^(loopback-only|localhost|127\.0\.0\.1)$ ]] || return 1
  # -n zeigt nur ausdrücklich gesetzte Werte, keine Vorgaben.
  ! postconf -n 2>/dev/null | grep -E '^(relayhost|transport_maps|virtual_(mailbox|alias)_(domains|maps)) = .' >/dev/null
}

mailserver_pruefen() {
  [ "$HS_MAIL" = eigen ] && [ ! -f "$MAIL_MARKE" ] || return 0
  if paket_da postfix; then
    if postfix_unbenutzt; then
      echo "Postfix ist schon vorhanden, aber noch nicht eingerichtet. HagenSicher richtet es für den Versand ein."
      return 0
    fi
    echo "Auf diesem System ist schon ein Mailserver (Postfix) eingerichtet."
    if interaktiv && bestaetigen "Soll HagenSicher ihn übernehmen? Er verschickt dann nur noch Nachrichten von HagenSicher. Die alten Einstellungen bleiben als $POSTFIX_ALT erhalten."; then
      return 0
    fi
    fehler "Der vorhandene Mailserver bleibt unverändert. Um ihn mitzubenutzen, wähle beim E-Mail-Versand extern, Mailserver 127.0.0.1 und Verschlüsselung ohne."
  fi
  if port_belegt 25; then
    port_nutzer 25 >&2
    fehler "Port 25 ist schon durch ein anderes Programm belegt (siehe oben). Beende es oder wähle beim E-Mail-Versand extern."
  fi
}

linux_pakete() {
  local pakete=(python3 python3-venv postgresql postgresql-client gnupg openssh-client ca-certificates)
  [[ "$HS_ZERTIFIKAT" =~ ^(auto|eigen)$ ]] && pakete+=(caddy)
  [ "$HS_MAIL" = eigen ] && pakete+=(postfix opendkim opendkim-tools bind9-dnsutils)
  local fehlend=() paket
  for paket in "${pakete[@]}"; do
    paket_da "$paket" || fehlend+=("$paket")
  done
  [ ${#fehlend[@]} -gt 0 ] || return 0
  echo "Diese Pakete werden installiert: ${fehlend[*]}"
  if interaktiv; then bestaetigen "Fortfahren?" || fehler "Abgebrochen, es wurde nichts verändert."; fi
  meldung "Pakete installieren"
  export DEBIAN_FRONTEND=noninteractive
  install -d -m 0755 /etc/hagensicher
  if [[ " ${fehlend[*]} " == *" caddy "* ]]; then touch "$CADDY_MARKE"; fi
  if [[ " ${fehlend[*]} " == *" postfix "* ]]; then
    touch "$MAIL_MARKE"
    echo "postfix postfix/main_mailer_type select No configuration" | debconf-set-selections
  fi
  leise apt-get update
  leise apt-get install -y --no-install-recommends "${fehlend[@]}"
}

pg() { runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -qtA "$@"; }

linux_datenbank() {
  meldung "Datenbank einrichten"
  leise systemctl enable --now postgresql
  local i
  for i in $(seq 30); do pg -c 'SELECT 1' >/dev/null 2>&1 && break; sleep 1; done
  HS_DB_PORT=$(pg -c 'SHOW port') || fehler "PostgreSQL antwortet nicht."
  [ "$(pg -c "SELECT 1 FROM pg_roles WHERE rolname='hagensicher'")" = 1 ] || pg -c 'CREATE ROLE hagensicher LOGIN'
  # Über die Standardeingabe, damit das Passwort nicht in der Prozessliste steht.
  pg <<<"ALTER ROLE hagensicher PASSWORD '$HS_DB_PASSWORD'"
  [ "$(pg -c "SELECT 1 FROM pg_database WHERE datname='hagensicher'")" = 1 ] \
    || { DB_NEU=1; pg -c "CREATE DATABASE hagensicher OWNER hagensicher TEMPLATE template0 ENCODING 'UTF8' LOCALE 'C.UTF-8'"; }
}

linux_caddy() {
  if [[ ! "$HS_ZERTIFIKAT" =~ ^(auto|eigen)$ ]]; then
    linux_caddy_entfernen
    return 0
  fi
  meldung "Webserver einrichten"
  if [ "$HS_ZERTIFIKAT" = eigen ]; then
    install -d -m 0750 -o root -g caddy /etc/caddy/hagensicher
    install -m 0640 -o root -g caddy "$HS_TLS_CERT" /etc/caddy/hagensicher/zertifikat.pem
    install -m 0640 -o root -g caddy "$HS_TLS_KEY" /etc/caddy/hagensicher/schluessel.pem
  fi
  sed -e "s|{\$HS_HOSTNAME}|$HS_HOSTNAME|" -e "s|{\$HS_ZIEL}|127.0.0.1:$HS_PORT|" \
    -e 's|/zertifikat/|/etc/caddy/hagensicher/|g' "installation/caddy/$HS_ZERTIFIKAT.Caddyfile" > "$CADDY_KONFIG"
  grep -qxF "import $CADDY_KONFIG" /etc/caddy/Caddyfile || printf '\nimport %s\n' "$CADDY_KONFIG" >> /etc/caddy/Caddyfile
  leise caddy validate --adapter caddyfile --config /etc/caddy/Caddyfile
  # Lief Caddy vorher nicht, gehört er zu HagenSicher und wird später wieder abgeschaltet.
  if ! systemctl is-active -q caddy; then touch "$CADDY_MARKE"; fi
  leise systemctl enable caddy
  if ! systemctl restart caddy; then
    journalctl -u caddy -n 5 --no-pager >&2 || true
    printf 'Programme auf Port 80 und 443:\n%s\n%s\n' "$(port_nutzer 80)" "$(port_nutzer 443)" >&2
    fehler "Der Webserver startet nicht."
  fi
}

linux_caddy_entfernen() {
  [ -f "$CADDY_KONFIG" ] || return 0
  sed -i "\|^import $CADDY_KONFIG\$|d" /etc/caddy/Caddyfile
  rm -rf "$CADDY_KONFIG" /etc/caddy/hagensicher
  if [ -f "$CADDY_MARKE" ]; then
    systemctl disable --now caddy >/dev/null 2>&1 || true
    return 0
  fi
  systemctl restart caddy || warnung "Caddy startet nicht neu. Bitte /etc/caddy/Caddyfile prüfen."
}

linux_mailserver() {
  if [ "$HS_MAIL" = extern ]; then
    if [ -f "$MAIL_MARKE" ]; then systemctl disable --now postfix opendkim >/dev/null 2>&1 || true; fi
    return 0
  fi
  meldung "Mailserver einrichten"
  if [ ! -f "$MAIL_MARKE" ]; then
    if [ -s /etc/postfix/main.cf ] && [ ! -e "$POSTFIX_ALT" ]; then cp -p /etc/postfix/main.cf "$POSTFIX_ALT"; fi
    # Leer beginnen: Ein nur lokal eingerichtetes Postfix lehnt sonst jeden Versand nach außen ab.
    : > /etc/postfix/main.cf
    touch "$MAIL_MARKE"
  fi
  leise bash installation/mail/einrichten.sh "$HS_HOSTNAME" "${HS_MAIL_ABSENDER##*@}" /etc/dkim lokal "$HS_MAIL_ZIELE"
  leise systemctl enable opendkim postfix
  leise systemctl restart opendkim postfix
  # Wartende Nachrichten gleich mit den neuen Einstellungen zustellen.
  postqueue -f >/dev/null 2>&1 || true
}

BISHER='' NEUE_FASSUNG='' DB_NEU=0
readonly GEMERKT=(etc/hagensicher etc/dkim etc/postfix/main.cf "${POSTFIX_ALT#/}" "${MAIL_ZIELE#/}" etc/opendkim.conf etc/opendkim.hagensicher.netze
  etc/caddy/Caddyfile etc/caddy/hagensicher "${CADDY_KONFIG#/}" usr/local/bin/hagensicher etc/systemd/system/hagensicher.service
  etc/systemd/system/hagensicher.service.d etc/systemd/system/hagensicher-taeglich.service
  etc/systemd/system/hagensicher-taeglich.timer usr/local/sbin/hagensicher-aktualisieren
  etc/systemd/system/hagensicher-aktualisieren.service etc/systemd/system/hagensicher-aktualisieren.path)

linux_stand_merken() {
  local pfad dienst
  BISHER=$(readlink -f "$ZIEL/aktuell" 2>/dev/null || true)
  [ -d "$BISHER" ] || BISHER=''
  VORHER=$(mktemp -d)
  for pfad in "${GEMERKT[@]}" var/lib/hagensicher var/backups/hagensicher; do
    [ ! -e "/$pfad" ] || echo "$pfad" >> "$VORHER/liste"
  done
  touch "$VORHER/liste"
  # Auf einem frischen System kann die Liste leer sein.
  { grep -v '^var/' "$VORHER/liste" || true; } | tar -C / -cpf "$VORHER/dateien.tar" -T -
  for dienst in postfix opendkim caddy; do
    ! systemctl is-active -q "$dienst" || echo "$dienst" >> "$VORHER/dienste"
  done
}

linux_zuruecknehmen() {
  local pfad dienst
  # Nur der Auslöser: Der Updater selbst kann diese Installation gerade ausführen.
  systemctl stop hagensicher hagensicher-taeglich.timer hagensicher-aktualisieren.path >/dev/null 2>&1
  if [ "$DB_NEU" = 1 ]; then pg -c 'DROP DATABASE IF EXISTS hagensicher' && pg -c 'DROP ROLE IF EXISTS hagensicher'; fi
  # Der Eintrag im Caddyfile muss auch dann weg, wenn Caddy erst jetzt installiert wurde.
  [ ! -f /etc/caddy/Caddyfile ] || sed -i "\|^import $CADDY_KONFIG\$|d" /etc/caddy/Caddyfile
  # Dateien aus neu installierten Paketen dürfen nicht fehlen, sonst scheitert der nächste Versuch.
  if ! grep -qxF etc/postfix/main.cf "$VORHER/liste" && [ -e /etc/postfix/main.cf ]; then
    if [ -e "$POSTFIX_ALT" ]; then mv "$POSTFIX_ALT" /etc/postfix/main.cf; else : > /etc/postfix/main.cf; fi
  fi
  if ! grep -qxF etc/opendkim.conf "$VORHER/liste" && [ -e /etc/opendkim.conf ]; then : > /etc/opendkim.conf; fi
  for pfad in "${GEMERKT[@]}" var/lib/hagensicher var/backups/hagensicher; do
    [[ "$pfad" =~ ^etc/(caddy/Caddyfile|opendkim.conf|postfix/main.cf)$ ]] || grep -qxF "$pfad" "$VORHER/liste" || rm -rf "/${pfad:?}"
  done
  tar -C / -xpf "$VORHER/dateien.tar"
  [ -z "$NEUE_FASSUNG" ] || rm -rf "$NEUE_FASSUNG"
  systemctl daemon-reload
  for dienst in opendkim postfix caddy; do
    if grep -qx "$dienst" "$VORHER/dienste" 2>/dev/null; then
      systemctl enable "$dienst" >/dev/null 2>&1
      systemctl restart "$dienst" >/dev/null 2>&1
    else
      systemctl disable --now "$dienst" >/dev/null 2>&1
    fi
  done
  if [ -z "$BISHER" ]; then
    systemctl disable hagensicher hagensicher-taeglich.timer >/dev/null 2>&1
    rm -f /etc/systemd/system/*.wants/hagensicher{.service,-taeglich.timer,-aktualisieren.path}
    rm -rf "$ZIEL"
    if [ ! -e "$LINUX_KONFIG" ]; then
      userdel hagensicher 2>/dev/null
      echo "Die Installation ist vollständig zurückgenommen, es sind keine Angaben gespeichert. Installierte Systempakete bleiben erhalten."
    fi
    return
  fi
  ln -sfn "$BISHER" "$ZIEL/aktuell"
  systemctl enable --now hagensicher-taeglich.timer >/dev/null 2>&1
  # Die vorherige Fassung kannte den Updater vielleicht noch nicht.
  if [ -e /etc/systemd/system/hagensicher-aktualisieren.path ]; then
    systemctl enable --now hagensicher-aktualisieren.path >/dev/null 2>&1
  else
    rm -f /etc/systemd/system/*.wants/hagensicher-aktualisieren.path
  fi
  systemctl enable hagensicher >/dev/null 2>&1
  systemctl restart hagensicher >/dev/null 2>&1
  local HS_PORT
  HS_PORT=$(wert_aus "$LINUX_KONFIG" HS_PORT)
  if linux_erreichbar; then
    echo "Es läuft wieder die vorherige Fassung mit den vorherigen Angaben."
  else
    echo "Die vorherigen Angaben gelten wieder. Auch damit startet die Anwendung nicht, wie schon vor diesem Aufruf."
  fi
}

linux_installieren() {
  [ "$(id -u)" = 0 ] || fehler "Die direkte Installation braucht root-Rechte: sudo ./install.sh"
  system_erkennen || fehler "Die direkte Installation unterstützt Debian ab 12 und Ubuntu ab 24.04. Auf anderen Systemen bitte Docker verwenden."
  [ -d /run/systemd/system ] || fehler "Die direkte Installation braucht systemd."
  ports_pruefen
  hostname_pruefen
  mailserver_pruefen
  linux_stand_merken
  linux_pakete

  id hagensicher >/dev/null 2>&1 \
    || leise useradd --system --user-group --home-dir "$ZIEL" --no-create-home --shell /usr/sbin/nologin hagensicher
  install -d -m 0755 "$ZIEL" "$ZIEL/versionen" /etc/hagensicher
  install -d -m 0700 -o hagensicher -g hagensicher /var/lib/hagensicher /var/lib/hagensicher/sicherungen

  meldung "Anwendung vorbereiten"
  local neu bisher=$BISHER version
  version=$(date +%Y%m%d-%H%M%S)
  neu="$ZIEL/versionen/$version" NEUE_FASSUNG="$ZIEL/versionen/$version"
  mkdir "$neu"
  cp -R manage.py pyproject.toml uv.lock hagensicher konten audit register verwaltung "$neu/"
  # Daran erkennen Verwaltung und Updater die installierte Fassung.
  git log -1 --format='%H %ct' > "$neu/FASSUNG" 2>/dev/null || true
  [ -x "$ZIEL/werkzeug/bin/uv" ] || { leise python3 -m venv "$ZIEL/werkzeug"; leise "$ZIEL/werkzeug/bin/pip" install uv; }
  # Python kommt vom System, damit es dessen Sicherheitsaktualisierungen erhält.
  leise env -C "$neu" UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy \
    "$ZIEL/werkzeug/bin/uv" sync --locked --no-dev --no-cache --compile-bytecode --python /usr/bin/python3
  leise env -C "$neu" HS_SECRET_KEY=nur-beim-bauen HS_DB_PASSWORD=nur-beim-bauen \
    .venv/bin/python manage.py collectstatic --noinput

  linux_datenbank
  if [ -n "$bisher" ]; then
    meldung "Datenbank vor der Aktualisierung sichern"
    install -d -m 0700 /var/backups/hagensicher
    (umask 077; runuser -u postgres -- pg_dump -Fc hagensicher > /var/backups/hagensicher/neu.dump) \
      || fehler "Die Sicherung ist fehlgeschlagen. Die bisherige Fassung läuft weiter."
    mv /var/backups/hagensicher/neu.dump /var/backups/hagensicher/vor-aktualisierung.dump
  fi

  konfig_schreiben "$LINUX_KONFIG"
  install -m 0755 installation/hagensicher-befehl /usr/local/bin/hagensicher
  install -m 0755 installation/hagensicher-aktualisieren /usr/local/sbin/hagensicher-aktualisieren
  pwd > /etc/hagensicher/quelle
  HS_ORDNER="$neu" leise hagensicher migrate --noinput
  linux_mailserver

  meldung "Anwendung starten"
  install -m 0644 installation/hagensicher{,-taeglich,-aktualisieren}.service installation/hagensicher-taeglich.timer \
    installation/hagensicher-aktualisieren.path /etc/systemd/system/
  ln -sfn "$neu" "$ZIEL/aktuell"
  linux_abschottung
  leise systemctl daemon-reload
  leise systemctl enable hagensicher
  leise systemctl enable --now hagensicher-taeglich.timer hagensicher-aktualisieren.path
  systemctl restart hagensicher || true
  if ! linux_erreichbar; then
    journalctl -u hagensicher -n 25 --no-pager >&2 || true
    fehler "Die Anwendung startet nicht (Adresse $HS_BIND, Port $HS_PORT)."
  fi
  linux_caddy

  # Die vorige Fassung bleibt für den Notfall liegen, ältere werden entfernt.
  find "$ZIEL/versionen" -mindepth 1 -maxdepth 1 -type d ! -path "$neu" ! -path "${bisher:-$neu}" -exec rm -rf {} +

  mail_pruefen hagensicher
  verwaltung_einrichten hagensicher
  abgeschlossen
  rm -f /var/backups/hagensicher/vor-aktualisierung.dump
  testmail hagensicher
  abschluss
}

# Manche Container verbieten die eigenen Dateisystem-Sichten, mit denen systemd Dienste abschottet.
linux_abschottung() {
  local zusatz=/etc/systemd/system/hagensicher.service.d/container.conf
  if systemd-run --quiet --wait --collect -p ProtectSystem=strict -p ProtectHome=yes -p PrivateTmp=yes \
    -p PrivateDevices=yes -p ProtectKernelTunables=yes -p ProtectKernelModules=yes -p ProtectControlGroups=yes \
    true >/dev/null 2>&1; then
    rm -f "$zusatz"
    return 0
  fi
  install -d -m 0755 "${zusatz%/*}"
  cat > "$zusatz" <<'DIENST'
# Von install.sh angelegt: Dieser Container erlaubt die Abschottung nicht.
[Service]
ReadWritePaths=
ProtectSystem=no
ProtectHome=no
PrivateTmp=no
PrivateDevices=no
ProtectKernelTunables=no
ProtectKernelModules=no
ProtectControlGroups=no
DIENST
  warnung "Dieser Container erlaubt keine Abschottung von Diensten. HagenSicher läuft trotzdem. Sicherer ist es, beim Container die Option Nesting einzuschalten (Proxmox: Optionen, Features) und ./install.sh erneut aufzurufen."
}

linux_erreichbar() {
  local i
  for i in $(seq "${1:-20}"); do
    "$ZIEL/aktuell/.venv/bin/python" -c "import urllib.request; urllib.request.urlopen('http://localhost:$HS_PORT/zustand/', timeout=3)" \
      >/dev/null 2>&1 && return 0
    sleep 1
  done
  return 1
}

linux_deinstallieren() {
  [ "$(id -u)" = 0 ] || fehler "Bitte mit sudo aufrufen."
  systemctl disable --now hagensicher hagensicher-taeglich.timer hagensicher-aktualisieren.path >/dev/null 2>&1 || true
  rm -f /etc/systemd/system/hagensicher{,-taeglich,-aktualisieren}.service /etc/systemd/system/hagensicher-taeglich.timer \
    /etc/systemd/system/hagensicher-aktualisieren.path /usr/local/bin/hagensicher /usr/local/sbin/hagensicher-aktualisieren
  rm -rf /var/lib/hagensicher-aktualisierung
  rm -rf /etc/systemd/system/hagensicher.service.d
  systemctl daemon-reload
  linux_caddy_entfernen
  if [ -f "$MAIL_MARKE" ]; then systemctl disable --now postfix opendkim >/dev/null 2>&1 || true; fi
  rm -rf "$ZIEL"
  if [ "$MIT_DATEN" = 1 ]; then
    pg -c 'DROP DATABASE IF EXISTS hagensicher'
    pg -c 'DROP ROLE IF EXISTS hagensicher'
    if [ -f "$MAIL_MARKE" ]; then
      rm -rf /etc/dkim "$MAIL_ZIELE"
      if [ -e "$POSTFIX_ALT" ]; then
        mv "$POSTFIX_ALT" /etc/postfix/main.cf
        systemctl enable --now postfix >/dev/null 2>&1 || true
      fi
    fi
    rm -rf /etc/hagensicher /var/backups/hagensicher /var/lib/hagensicher
    userdel hagensicher 2>/dev/null || true
  fi
  echo "Installierte Systempakete wie PostgreSQL bleiben erhalten."
}

# -------------------------------------------------------------------- Ablauf

ADMIN_LINK=''
NEU=0 JA=0 MIT_DATEN=0 AKTION=installieren
for argument in "$@"; do
  case $argument in
    --hilfe|-h|--help) hilfe; exit 0 ;;
    --neu-einrichten) NEU=1 ;;
    --deinstallieren) AKTION=deinstallieren ;;
    --mail-pruefen) AKTION=mail ;;
    --mit-daten) MIT_DATEN=1 ;;
    --ja) JA=1 ;;
    *) hilfe >&2; fehler "Unbekannte Angabe: $argument" ;;
  esac
done
if [ "$MIT_DATEN" = 1 ] && [ "$AKTION" != deinstallieren ]; then fehler "--mit-daten geht nur zusammen mit --deinstallieren."; fi

# Vorgaben aus der Umgebung merken, bevor die Variablen eigene Werte bekommen.
declare -A VORGABE=() GESPEICHERT=()
for name in "${VARIABLEN[@]}" HS_TESTMAIL_AN HS_FAKTOR_PFLICHT HS_SICHERUNG HS_SFTP \
  HS_ADMIN_EMAIL HS_ADMIN_VORNAME HS_ADMIN_NACHNAME HS_ADMIN_KENNZIFFER; do
  if [ -n "${!name+x}" ]; then VORGABE[$name]=${!name}; unset "$name"; fi
done

VORHANDEN='' KONFIG=''
if [ -e "$LINUX_KONFIG" ]; then VORHANDEN=linux KONFIG=$LINUX_KONFIG; elif [ -f .env ]; then VORHANDEN=docker KONFIG=.env; fi
if [ -n "$KONFIG" ]; then
  [ -r "$KONFIG" ] || fehler "$KONFIG ist nicht lesbar. Bitte mit sudo aufrufen."
  for name in "${VARIABLEN[@]}"; do
    if grep -q "^$name=" "$KONFIG"; then GESPEICHERT[$name]=$(wert_aus "$KONFIG" "$name"); fi
  done
elif [ -d /etc/hagensicher ] && [ "$(id -u)" != 0 ]; then
  fehler "Hier gibt es eine direkte Installation. Bitte mit sudo aufrufen."
fi

if [ "$AKTION" = deinstallieren ]; then
  [ -n "$VORHANDEN" ] || fehler "Hier ist HagenSicher nicht installiert."
  if [ "$MIT_DATEN" = 1 ]; then
    text="HagenSicher und ALLE erfassten Daten endgültig löschen?"
  else
    text="HagenSicher entfernen? Daten und Einstellungen bleiben erhalten."
  fi
  bestaetigen "$text" || fehler "Abgebrochen, es wurde nichts verändert."
  "${VORHANDEN}_deinstallieren"
  meldung "HagenSicher wurde entfernt."
  exit 0
fi

if [ "$AKTION" = mail ]; then
  [ "${GESPEICHERT[HS_MAIL]-}" = eigen ] || fehler "Hier ist kein eigener Mailserver eingerichtet."
  HS_ART=$VORHANDEN HS_MAIL=eigen HS_HOSTNAME=${GESPEICHERT[HS_HOSTNAME]} HS_MAIL_ABSENDER=${GESPEICHERT[HS_MAIL_ABSENDER]}
  if [ "$HS_ART" = docker ]; then mail_pruefen docker_manage; else mail_pruefen hagensicher; fi
  exit 0
fi

ERSTLAUF=0
[ -n "$VORHANDEN" ] || ERSTLAUF=1
vorhandene_pruefen
angaben_erfassen
"${HS_ART}_installieren"
