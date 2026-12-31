#!/usr/bin/env bash
# Zeigt die nötigen DNS-Einträge, prüft, ob andere Mailserver E-Mails von hier annehmen, und nennt wartende Nachrichten.
#   pruefen.sh HOSTNAME DOMAIN SCHLUESSELORDNER
set -u
hostname=$1 domain=$2 ordner=$3
maengel=0

gut() { echo "  ok      $*"; }
mangel() { echo "  FEHLT   $*"; maengel=$((maengel + 1)); }
hinweis() { echo "  prüfen  $*"; }
frage_dns() { dig +short +time=3 +tries=2 "$@" 2>/dev/null | grep -v '^;' || true; }
# Lange TXT-Einträge kommen in mehreren Teilen in Anführungszeichen.
txt() { frage_dns TXT "$1" | sed 's/" "//g; s/^"//; s/"$//'; }

# Gmail nennt in der Begrüßung die Adresse, unter der dieser Rechner im Internet auftritt.
# shellcheck disable=SC2016
antwort=$(timeout 15 bash -c '
  exec 3<>/dev/tcp/gmail-smtp-in.l.google.com/25 || exit 1
  read -r zeile <&3; printf "EHLO %s\r\n" "$1" >&3
  while read -r zeile <&3; do echo "$zeile"; [[ "$zeile" == 250-* ]] || break; done
  printf "QUIT\r\n" >&3' _ "$hostname" 2>/dev/null || true)
ip=$(grep -oE '\[[0-9a-fA-F.:]+\]' <<< "$antwort" | head -n1 | tr -d '[]' || true)

adresse=$(frage_dns A "$hostname" | tail -n1)
# Hinter einem Dienst wie Cloudflare führt der Hostname nicht zu diesem Server.
umgeleitet=0
if [ -n "$ip" ] && [ -n "$adresse" ] && [[ "$ip" != *:* ]] && ! frage_dns A "$hostname" | grep -qxF "$ip"; then umgeleitet=1; fi
erlaubt=a:$hostname
if [ -n "$ip" ]; then if [[ "$ip" == *:* ]]; then erlaubt=ip6:$ip; else erlaubt=ip4:$ip; fi; fi
schluessel=$(grep -o '"[^"]*"' "$ordner/$domain.txt" 2>/dev/null | tr -d '"\n')

cat <<DNS
Ohne diese Einträge landen E-Mails im Spam oder werden abgewiesen. Bitte beim DNS-Anbieter
von $domain als TXT-Einträge anlegen:

  Name: $domain
  Wert: v=spf1 $erlaubt ~all
        (Gibt es dort schon einen SPF-Eintrag, darin nur $erlaubt ergänzen.)

  Name: hagensicher._domainkey.$domain
  Wert: $schluessel

  Name: _dmarc.$domain
  Wert: v=DMARC1; p=none
        (Einen vorhandenen DMARC-Eintrag unverändert lassen.)

DNS
[ -n "$ip" ] || printf '%s\n\n' "Läuft $hostname über einen Dienst wie Cloudflare, nimm statt $erlaubt die öffentliche IP dieses Servers: ip4:IP"
echo "Ergebnis der Prüfung:"
if [ -z "$antwort" ]; then
  mangel "Ausgehender Port 25: Es kommt keine Verbindung zustande. Bitte beim Internetanbieter freischalten lassen."
else
  gut "Ausgehender Port 25 ist offen."
fi

if [ -z "$ip" ]; then
  hinweis "Reverse-DNS: Die öffentliche IP dieses Servers ließ sich nicht ermitteln."
else
  name=$(frage_dns -x "$ip" | head -n1)
  name=${name%.}
  art=A; [[ "$ip" != *:* ]] || art=AAAA
  soll=$hostname
  if [ $umgeleitet = 1 ]; then
    soll=mail.$domain
    hinweis "$hostname führt nicht zu $ip, z. B. wegen Cloudflare. Nimm für Reverse-DNS einen eigenen Namen wie $soll mit A-Eintrag auf $ip, bei Cloudflare als „DNS only“."
  fi
  if [ -z "$name" ]; then
    mangel "Reverse-DNS: $ip hat keinen Namen. Bitte beim Internetanbieter oder Hoster $soll eintragen lassen."
  elif ! frage_dns "$art" "$name" | grep -qxiF "$ip"; then
    mangel "Reverse-DNS: $ip heißt $name, dieser Name führt aber nicht zu $ip zurück."
  elif [[ "${name,,}" != "${hostname,,}" && "${name,,}" != *".${domain,,}" ]]; then
    mangel "Reverse-DNS: $ip heißt $name statt $soll. Bitte beim Internetanbieter oder Hoster ändern lassen. An Anschlüssen mit wechselnder IP geht das meist nicht."
  else
    gut "Reverse-DNS: $ip heißt $name."
  fi
fi

dig +time=3 +tries=2 NS . >/dev/null 2>&1 || hinweis "DNS: Es kommt keine Antwort, die folgenden Ergebnisse sind deshalb nicht verlässlich."

spf=$(txt "$domain" | grep -i '^v=spf1' || true)
if [ -z "$spf" ]; then
  mangel "SPF: Der TXT-Eintrag bei $domain fehlt."
elif [ "$(wc -l <<< "$spf")" -gt 1 ]; then
  mangel "SPF: Bei $domain gibt es mehrere SPF-Einträge, erlaubt ist nur einer."
elif [ -n "$ip" ] && grep -qiF "ip4:$ip" <<< "$spf"; then
  gut "SPF erlaubt $ip."
elif ! grep -qiE "(^| )[+]?a:${hostname//./\\.}( |$)" <<< "$spf"; then
  hinweis "SPF: Im Eintrag von $domain steht $erlaubt nicht. Er lautet: $spf"
elif [ $umgeleitet = 1 ]; then
  mangel "SPF: a:$hostname passt nicht, weil E-Mails von $ip kommen. Bitte im SPF-Eintrag ip4:$ip ergänzen."
else
  gut "SPF erlaubt $hostname."
fi

schluessel=$(grep -o 'p=[^; ]*' <<< "$schluessel")
if [ -n "$schluessel" ] && txt "hagensicher._domainkey.$domain" | tr -d ' ' | grep -qF "$schluessel"; then
  gut "DKIM-Eintrag stimmt."
else
  mangel "DKIM: Der TXT-Eintrag bei hagensicher._domainkey.$domain fehlt oder passt nicht."
fi

if txt "_dmarc.$domain" | grep -qi '^v=DMARC1'; then
  gut "DMARC-Eintrag ist da."
else
  mangel "DMARC: Der TXT-Eintrag bei _dmarc.$domain fehlt."
fi

[ "$maengel" = 0 ] || echo "Solange etwas fehlt, lehnen manche Anbieter E-Mails ab oder legen sie in den Spam-Ordner."
echo
echo "Wartende Nachrichten mit dem Grund in Klammern:"
postqueue -p 2>/dev/null | sed 's/^/  /'
