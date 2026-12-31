#!/usr/bin/env bash
# Prüft eine Installationsart von Anfang bis Ende auf einem frischen System.
# Achtung: verändert das System und löscht am Ende alle Daten von HagenSicher.
#   sudo tests/installation/pruefen.sh docker|linux
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../.."
art=$1
name=register.example.com
arbeit=$(mktemp -d)
falle=''
aufraeumen() { [ -z "$falle" ] || kill "$falle" 2>/dev/null || true; rm -rf "$arbeit"; }
trap aufraeumen EXIT

schritt() { printf '\n######## %s\n' "$*"; }
pruefe() { local text=$1; shift; if "$@"; then echo "ok: $text"; else echo "FEHLGESCHLAGEN: $text"; exit 1; fi; }
installiere() { env "$@" ./install.sh --ja </dev/null; }
https_ok() { curl --noproxy '*' -fsS --cacert "$arbeit/zert.pem" --resolve "$name:443:127.0.0.1" "https://$name/anmelden/" | grep HagenSicher >/dev/null; }

# anmelden LINK: setzt das Passwort und meldet sich an, die letzte Seite steht in $arbeit/seite
anmelden() {
  local neu=Leuchtturm-Kaffee-7
  seite() { curl --noproxy '*' -fsSL --cacert "$arbeit/zert.pem" --resolve "$name:443:127.0.0.1" \
    -b "$arbeit/kekse" -c "$arbeit/kekse" -e "https://$name/" -o "$arbeit/seite" -w '%{url_effective}' "$@"; }
  marke() { sed -n 's/.*csrfmiddlewaretoken" value="\([^"]*\)".*/\1/p' "$arbeit/seite" | head -n1; }
  local ziel
  ziel=$(seite "$1")
  seite --data-urlencode "csrfmiddlewaretoken=$(marke)" -d "neu=$neu" -d "wiederholung=$neu" "$ziel" >/dev/null
  seite --data-urlencode "csrfmiddlewaretoken=$(marke)" -d email=chef@example.com -d "passwort=$neu" "https://$name/anmelden/" >/dev/null
}

if [ "$art" = linux ]; then
  konfig=/etc/hagensicher/hagensicher.env mailhost=127.0.0.1
  sql() { runuser -u postgres -- psql -qtA hagensicher -c "$1"; }
  im_mail() { "$@"; }
  befehl() { hagensicher "$@"; }
else
  konfig=.env mailhost=$(docker network inspect bridge -f '{{(index .IPAM.Config 0).Gateway}}')
  sql() { docker compose exec -T db psql -U hagensicher -qtA hagensicher -c "$1"; }
  im_mail() { docker compose exec -T mail "$@"; }
  befehl() { docker compose exec -T web python manage.py "$@"; }
fi

openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=$name" -addext "subjectAltName=DNS:$name" \
  -keyout "$arbeit/schluessel.pem" -out "$arbeit/zert.pem" 2>/dev/null
# Sonderzeichen müssen unverändert bei der Anwendung ankommen.
passwort='a$b#c "d\e$HOME %&'
python3 tests/installation/mailfalle.py 2525 "$arbeit/post" nutzer "$passwort" &
falle=$!

schritt "Ungültige Angaben werden abgelehnt"
for falsch in HS_HOSTNAME='a;b' HS_PORT=99999 HS_ZERTIFIKAT=auto HS_MAIL_ABSENDER=kein-at HS_MAIL_PASSWORD="a'b" HS_MAIL_PASSWORD=grün; do
  if installiere HS_ART="$art" HS_HOSTNAME=localhost HS_MAIL=extern HS_MAIL_HOST=x HS_MAIL_USER=x HS_MAIL_PASSWORD=x "$falsch" 2>"$arbeit/fehler"; then exit 1; fi
  pruefe "$falsch: $(tail -n1 "$arbeit/fehler")" test ! -e "$konfig"
done

# Bringt die Anwendung absichtlich zum Absturz, damit die Installation scheitert.
kaputt() { cp hagensicher/wsgi.py "$arbeit/wsgi.py"; echo 'raise RuntimeError("absichtlicher Fehler")' >> hagensicher/wsgi.py; }
heil() { cp "$arbeit/wsgi.py" hagensicher/wsgi.py; }

schritt "Gescheiterte Erstinstallation hinterlässt nichts"
kaputt
if installiere HS_ART="$art" HS_HOSTNAME=$name HS_PORT=8011 HS_ZERTIFIKAT=proxy HS_MAIL=eigen 2>&1 | tee "$arbeit/ausgabe"; then exit 1; fi
heil
pruefe "Gescheitert erst beim Start" grep -q "startet nicht" "$arbeit/ausgabe"
pruefe "Keine Angaben gespeichert" test ! -e "$konfig"
if [ "$art" = linux ]; then
  pruefe "Keine Dateien übrig" test -z "$(ls -d /etc/hagensicher /opt/hagensicher /var/lib/hagensicher /etc/dkim /etc/systemd/system/hagensicher* /usr/local/bin/hagensicher 2>/dev/null)"
  pruefe "Keine Datenbank übrig" test -z "$(runuser -u postgres -- psql -qtA -c "SELECT datname FROM pg_database WHERE datname = 'hagensicher'")"
else
  pruefe "Keine Container und Daten übrig" test -z "$(docker ps -aq -f name=hagensicher-)$(docker volume ls -q -f name=hagensicher_)"
fi

schritt "Erste Installation mit eigenem Zertifikat und externem Mailserver"
installiere HS_ART="$art" HS_HOSTNAME=$name HS_ZERTIFIKAT=eigen \
  HS_TLS_CERT="$arbeit/zert.pem" HS_TLS_KEY="$arbeit/schluessel.pem" \
  HS_MAIL=extern HS_MAIL_ABSENDER=register@example.com HS_MAIL_HOST="$mailhost" HS_MAIL_PORT=2525 \
  HS_MAIL_TLS=ohne HS_MAIL_USER=nutzer HS_MAIL_PASSWORD="$passwort" HS_TESTMAIL_AN=ziel@example.com \
  HS_FAKTOR_PFLICHT=admin_auditor HS_SICHERUNG=ja HS_ADMIN_EMAIL=chef@example.com HS_ADMIN_VORNAME="Zoë Maria" \
  HS_ADMIN_NACHNAME="O'Neill" HS_ADMIN_KENNZIFFER=A-1 | tee "$arbeit/ausgabe"
pruefe "HTTPS antwortet" https_ok
pruefe "Testnachricht ist angekommen" grep -q '^To: ziel@example.com' "$arbeit/post"
pruefe "Konfiguration ist nur für den Besitzer lesbar" test "$(stat -c %a "$konfig")" = 600
anmelden "$(grep -o "https://$name/passwort-setzen/[^ ]*" "$arbeit/ausgabe")"
pruefe "Administrator muss den zweiten Faktor einrichten" grep -q 'Zweiten Faktor einrichten' "$arbeit/seite"
sql "CREATE TABLE pruefmarke (wert int); INSERT INTO pruefmarke VALUES (42); ALTER TABLE pruefmarke OWNER TO hagensicher"

schritt "Tägliche Aufgaben und Wiederherstellung"
if [ "$art" = linux ]; then
  pruefe "Zeitplan ist aktiv" systemctl is-active --quiet hagensicher-taeglich.timer
else
  pruefe "Zeitplan läuft" test "$(docker compose ps -q --status running zeitplan | wc -l)" = 1
fi
befehl taeglich
pruefe "Löschlauf und Sicherung sind gelaufen" test "$(sql "SELECT count(*) FROM verwaltung_zustand WHERE in_ordnung AND bereich IN ('loeschlauf','sicherung')")" = 2
befehl sicherung_einstellen ja niemand@127.0.0.1:1
if befehl taeglich >/dev/null 2>&1; then exit 1; fi
pruefe "Störung geht per E-Mail an den Administrator" grep -q '^To: chef@example.com' "$arbeit/post"
sql "UPDATE verwaltung_einstellungen SET sftp_host = '', sftp_benutzer = ''"
datei=$(befehl sicherung | tr -d '\r' | tail -n1)
sql "UPDATE pruefmarke SET wert = 7; CREATE TABLE spaeter (a int)"
if befehl wiederherstellen --ja --anderes-kennwort "$datei" <<<falsch >/dev/null 2>&1; then exit 1; fi
pruefe "Falsches Kennwort verändert nichts" test "$(sql 'SELECT wert FROM pruefmarke')" = 7
befehl wiederherstellen --ja "$datei"
pruefe "Stand der Sicherung ist wiederhergestellt" test "$(sql 'SELECT wert FROM pruefmarke')" = 42
pruefe "Spätere Tabellen sind entfernt" test -z "$(sql "SELECT to_regclass('spaeter')")"
pruefe "Anwendung läuft nach der Wiederherstellung" https_ok

schritt "Erneuter Aufruf ohne Angaben ändert nichts"
sha256sum "$konfig" > "$arbeit/summe"
installiere
pruefe "Konfiguration unverändert" sha256sum --check --quiet "$arbeit/summe"
pruefe "Daten erhalten" test "$(sql 'SELECT wert FROM pruefmarke')" = 42
if [ "$art" = linux ]; then sicherung=/var/backups/hagensicher; else sicherung=sicherungen; fi
pruefe "Unverschlüsselte Sicherung ist wieder entfernt" test -d "$sicherung" -a ! -e "$sicherung/vor-aktualisierung.dump"

schritt "Gelöschter Eintrag verschwindet aus den Sicherungen"
befehl shell -c "
from konten.models import Benutzer
b = Benutzer(email='anna@example.com', vorname='A', nachname='B', orgakennziffer='B-1', rolle='benutzer')
b.set_password('Leuchtturm-Kaffee-7')
b.save()" >/dev/null
rm -f "$arbeit/kekse"
senden() { seite --data-urlencode "csrfmiddlewaretoken=$(marke)" "$@" >/dev/null; }
seite "https://$name/anmelden/" >/dev/null
senden -d email=anna@example.com -d passwort=Leuchtturm-Kaffee-7 "https://$name/anmelden/"
for nachname in Verschwindet Bleibt; do
  seite "https://$name/erfassen/" >/dev/null
  senden -d vorname=Test -d "nachname=$nachname" -d geburtsdatum=1990-01-01 -d grund=x "https://$name/erfassen/"
done
datei=$(befehl sicherung | tr -d '\r' | tail -n1)
inhalt() { befehl shell -c "
import subprocess, tempfile
from verwaltung.sicherung import gpg
with tempfile.TemporaryDirectory() as h:
    print(gpg('--homedir', h, '--decrypt', '$datei', stdout=subprocess.PIPE).communicate()[0].decode())" | sed -n '/^COPY public.register_person /,/^\\\.$/p'; }
pruefe "Eintrag steht in der Sicherung" grep -q Verschwindet <<<"$(inhalt)"
seite "https://$name/abfrage/" >/dev/null
senden -d vorname=Test -d nachname=Verschwindet -d grund=x "https://$name/abfrage/"
nummer=$(sed -n 's|.*/eintrag/\([0-9]*\)/loeschen/.*|\1|p' "$arbeit/seite" | head -n1)
seite "https://$name/eintrag/$nummer/loeschen/" >/dev/null
senden -d begruendung=x "https://$name/eintrag/$nummer/loeschen/"
for _ in $(seq 20); do [ "$(sql 'SELECT count(*) FROM verwaltung_geloeschtenummer')" = 0 ] && break; sleep 1; done
pruefe "Eintrag ist aus der Sicherung verschwunden" test -z "$(inhalt | grep Verschwindet)"
pruefe "Andere Einträge sind noch darin" grep -q Bleibt <<<"$(inhalt)"
befehl wiederherstellen --ja "$datei"
pruefe "Geänderte Sicherung lässt sich einspielen" test "$(sql 'SELECT nachname FROM register_person')" = Bleibt

schritt "Wechsel zum eigenen Mailserver"
if [ "$art" = linux ]; then
  # Wie in den Vorlagen für LXC-Container: Postfix ist da und lauscht nur lokal.
  echo "postfix postfix/main_mailer_type select Local only" | debconf-set-selections
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends postfix >/dev/null 2>&1
  postconf -e 'inet_interfaces = loopback-only' 'relayhost = mail.example.net'
  systemctl restart postfix
  if installiere HS_MAIL=eigen 2>"$arbeit/fehler"; then exit 1; fi
  pruefe "Eingerichteter Mailserver bleibt unverändert" test "$(postconf -h relayhost)" = mail.example.net
  postconf -e 'relayhost ='
fi
installiere HS_MAIL=eigen HS_TESTMAIL_AN=ziel@example.com | tee "$arbeit/ausgabe"
pruefe "DKIM-Eintrag wird angezeigt" grep -q 'v=DKIM1.*p=MII' "$arbeit/ausgabe"
pruefe "Testnachricht angenommen" grep -q 'angenommen' "$arbeit/ausgabe"
# Zustellung anhalten, damit die signierte Nachricht in der Warteschlange liegen bleibt.
im_mail postconf -e "defer_transports = smtp"
im_mail postfix reload
befehl sendtestemail ziel@example.com
sleep 2
nummer=$(im_mail postqueue -j | python3 -c 'import json,sys; print(json.loads(sys.stdin.readline())["queue_id"])')
im_mail postcat -qh "$nummer" > "$arbeit/kopf"
pruefe "Nachricht ist signiert" grep -q '^DKIM-Signature:.*d=example.com' "$arbeit/kopf"
im_mail postsuper -d ALL
im_mail postconf -X defer_transports
installiere HS_MAIL_ZIELE=Ohne-MX.example=127.0.0.1:2526
cat > "$arbeit/empfang.py" <<'PY'
import socket
leitung, _ = socket.create_server(("127.0.0.1", 2526)).accept()
datei = leitung.makefile("rwb", 0)
datei.write(b"220 test\r\n")
kopf = False
while zeile := datei.readline():
    if kopf:
        print(zeile.decode().strip(), flush=True)
        if zeile == b".\r\n":
            kopf = False
            datei.write(b"250 ok\r\n")
    elif zeile.upper().startswith(b"DATA"):
        kopf = True
        datei.write(b"354 weiter\r\n")
    else:
        datei.write(b"250 ok\r\n")
PY
if [ "$art" = linux ]; then
  timeout 30 python3 "$arbeit/empfang.py" > "$arbeit/post" &
  sleep 1
  befehl sendtestemail chef@ohne-mx.example
  sleep 5
  pruefe "Domain ohne MX-Eintrag erreicht den festen Mailserver" grep -q '^To: chef@ohne-mx.example' "$arbeit/post"
  installiere HS_PORT=8000
fi
pruefe "Fester Mailserver bleibt gespeichert" grep -qx 'ohne-mx.example smtp:\[127.0.0.1\]:2526' <(im_mail cat /etc/postfix/hagensicher-ziele)
./install.sh --mail-pruefen > "$arbeit/ausgabe"
pruefe "Fehlender DKIM-Eintrag wird erkannt" grep -q 'FEHLT.*DKIM' "$arbeit/ausgabe"
pruefe "Wartende Nachrichten werden angezeigt" grep -q 'Wartende Nachrichten' "$arbeit/ausgabe"
pruefe "DNS-Einträge stehen in der Verwaltung" test "$(sql "SELECT mail_dns->'eintraege'->0->>0 FROM verwaltung_einstellungen")" = hagensicher._domainkey.example.com
installiere HS_MAIL_ZIELE=
pruefe "Fester Mailserver lässt sich entfernen" test -z "$(im_mail postconf -h transport_maps)"
if [ "$art" = linux ]; then
  pruefe "Alte Einstellungen von Postfix sind gesichert" test -s /etc/postfix/main.cf.vor-hagensicher
  pruefe "Postfix darf nach außen senden" test "$(postconf -h default_transport)" = smtp
  pruefe "Datenbank speichert Umlaute richtig" test "$(sql 'SHOW server_encoding')" = UTF8
  pruefe "Mailserver lauscht nur lokal" test -z "$(ss -ltnH 'sport = :25' | awk '$4 !~ /^(127\.0\.0\.1|\[::1\]):25$/')"
else
  pruefe "Mailserver hat keinen offenen Port" test -z "$(docker compose port mail 25 2>/dev/null | grep -v ':0$' || true)"
fi

schritt "Betrieb hinter einem vorhandenen Reverse-Proxy"
ip=$(hostname -I | awk '{print $1}')
ueber_ip() { curl --noproxy '*' -s -o "$arbeit/seite" -w '%{http_code}' -H "Host: $name" -H 'X-Forwarded-Proto: https' "http://$ip:8000/anmelden/"; }
# Bei Docker erscheint eine Anfrage vom selben Rechner mit der Adresse des Docker-Netzes.
installiere HS_ZERTIFIKAT=proxy HS_PROXY_IP="$ip,172.16.0.0/12"
pruefe "Proxy erreicht die Anwendung über die IP $ip" test "$(ueber_ip)" = 200
pruefe "Cookies nur über HTTPS" test -n "$(curl --noproxy '*' -si -H "Host: $name" -H 'X-Forwarded-Proto: https' "http://$ip:8000/anmelden/" | grep -i '^set-cookie:.*secure')"
if [ "$art" = linux ]; then
  if installiere HS_PORT=80 2>"$arbeit/fehler"; then exit 1; fi
  pruefe "Port 80 wird mit Hinweis abgelehnt" grep -q "zwischen 1024 und 65535" "$arbeit/fehler"
  pruefe "Danach läuft die Anwendung unverändert" test "$(ueber_ip)" = 200
fi
installiere HS_PROXY_IP=192.0.2.1
pruefe "Andere Rechner werden abgewiesen" test "$(ueber_ip)" = 403
installiere HS_ZERTIFIKAT=eigen HS_TLS_CERT="$arbeit/zert.pem" HS_TLS_KEY="$arbeit/schluessel.pem"
pruefe "Wieder mit eigenem Zertifikat" https_ok

schritt "Gescheiterte Aktualisierung stellt den vorherigen Stand wieder her"
sha256sum "$konfig" > "$arbeit/summe"
kaputt
if installiere HS_PORT=8011 HS_ZERTIFIKAT=proxy HS_MAIL=extern HS_MAIL_HOST=x 2>&1 | tee "$arbeit/ausgabe"; then exit 1; fi
heil
pruefe "Gescheitert erst beim Start" grep -q "startet nicht" "$arbeit/ausgabe"
pruefe "Vorherige Angaben gelten wieder" sha256sum --check --quiet "$arbeit/summe"
pruefe "Bisherige Fassung läuft wieder" https_ok
pruefe "Daten erhalten" test "$(sql 'SELECT wert FROM pruefmarke')" = 42

if [ "$art" = linux ]; then
  schritt "Aktualisierung aus der Verwaltung"
  # Ein eigener Ursprung ersetzt GitHub. Der Updater braucht einen Ordner, der root gehört.
  ursprung=$arbeit/ursprung quelle=$arbeit/quelle
  cp -R . "$ursprung"
  chown -R root:root "$ursprung"
  gitu() { git -C "$ursprung" -c user.name=Test -c user.email=test@example.com "$@"; }
  gitu checkout -q -B main
  gitu add -A
  gitu commit -q --allow-empty -m "Stand der Prüfung"
  git clone -q "$ursprung" "$quelle"
  (cd "$quelle" && installiere)
  stand=/var/lib/hagensicher-aktualisierung/stand
  fassung() { cut -d' ' -f1 /opt/hagensicher/aktuell/FASSUNG; }
  # Legt den Auftrag mit den Rechten der Anwendung ab und wartet auf das Ergebnis.
  auftrag() {
    rm -f "$stand"
    runuser -u hagensicher -- touch "/var/lib/hagensicher/aktualisierung.$1"
    for _ in $(seq 300); do
      if [ -e "$stand" ] && ! grep -q '^zustand=laeuft' "$stand"; then break; fi
      sleep 1
    done
    cat "$stand"
  }
  alt=$(fassung)
  auftrag pruefen
  pruefe "Aktuelle Fassung wird erkannt" grep -q '^zustand=aktuell' "$stand"
  gitu commit -q --allow-empty -m "Neue Fassung"
  neu=$(gitu rev-parse HEAD)
  auftrag pruefen
  pruefe "Neue Fassung wird gefunden" grep -q '^zustand=neu' "$stand"
  pruefe "Suchen allein ändert nichts" test "$(fassung)" = "$alt"
  auftrag starten
  pruefe "Aktualisierung gelingt" grep -q '^zustand=fertig' "$stand"
  pruefe "Neue Fassung ist installiert" test "$(fassung)" = "$neu"
  pruefe "Anwendung läuft" https_ok
  pruefe "Konfiguration unverändert" sha256sum --check --quiet "$arbeit/summe"
  pruefe "Kein Auftrag übrig" test -z "$(ls /var/lib/hagensicher/aktualisierung.* 2>/dev/null)"
  echo 'raise RuntimeError("absichtlicher Fehler")' >> "$ursprung/hagensicher/wsgi.py"
  gitu commit -q -a -m "Kaputte Fassung"
  auftrag starten
  pruefe "Kaputte Fassung wird gemeldet" grep -q '^text=.*startet nicht' "$stand"
  pruefe "Vorherige Fassung gilt weiter" test "$(fassung)" = "$neu"
  pruefe "Quelle passt zur laufenden Fassung" test "$(git -C "$quelle" rev-parse HEAD)" = "$neu"
  pruefe "Anwendung läuft weiter" https_ok
  pruefe "Updater wartet auf den nächsten Auftrag" systemctl is-active --quiet hagensicher-aktualisieren.path
  pruefe "Daten erhalten" test "$(sql 'SELECT wert FROM pruefmarke')" = 42
fi

schritt "Deinstallieren ohne Daten und neu installieren"
./install.sh --deinstallieren --ja </dev/null
if https_ok 2>/dev/null; then echo "Anwendung läuft noch"; exit 1; fi
installiere
pruefe "HTTPS antwortet wieder" https_ok
pruefe "Daten erhalten" test "$(sql 'SELECT wert FROM pruefmarke')" = 42

schritt "Wiederherstellung auf einem leeren System"
datei=$(befehl sicherung | tr -d '\r' | tail -n1)
kennwort=$(sed -n "s/^HS_SICHERUNG_KENNWORT='\?\([^']*\)'\?$/\1/p" "$konfig")
if [ "$art" = linux ]; then cp "$datei" "$arbeit/alt.gpg"; else docker compose cp "web:$datei" "$arbeit/alt.gpg"; fi
./install.sh --deinstallieren --mit-daten --ja </dev/null
installiere HS_ART="$art" HS_HOSTNAME=localhost HS_MAIL=extern HS_MAIL_HOST="$mailhost" HS_MAIL_TLS=ohne HS_MAIL_ABSENDER=a@example.com
ziel=/var/lib/hagensicher/sicherungen/alt.gpg
if [ "$art" = linux ]; then
  install -o hagensicher -m 600 "$arbeit/alt.gpg" $ziel
else
  docker compose cp "$arbeit/alt.gpg" web:$ziel
  docker compose exec -T -u root web chown app $ziel
fi
befehl wiederherstellen --ja --anderes-kennwort $ziel <<<"$kennwort"
pruefe "Daten vom alten Server sind da" test "$(sql 'SELECT wert FROM pruefmarke')" = 42

schritt "Deinstallieren mit Daten"
./install.sh --deinstallieren --mit-daten --ja </dev/null
pruefe "Konfiguration entfernt" test ! -e "$konfig"
if [ "$art" = docker ]; then pruefe "Datenbank entfernt" test -z "$(docker volume ls -q -f name=hagensicher_)"; fi

printf '\nAlle Prüfungen für %s bestanden.\n' "$art"
