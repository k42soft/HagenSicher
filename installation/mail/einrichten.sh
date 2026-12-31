#!/usr/bin/env bash
# Richtet Postfix und OpenDKIM als reinen Versandserver ein.
# Wird im Mail-Container und bei der direkten Installation verwendet.
#   einrichten.sh HOSTNAME DOMAIN SCHLUESSELORDNER container|lokal [ZIELE]
# ZIELE: feste Mailserver je Empfängerdomain, z. B. example.de=mail.hoster.example,example.org=192.0.2.5
set -euo pipefail
hostname=$1 domain=$2 ordner=$3 umgebung=$4 ziele=${5-}

if [ "$umgebung" = container ]; then
  # Der Container veröffentlicht keinen Port. Zugriff hat nur das interne Docker-Netz.
  netze="127.0.0.0/8 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16"
  schnittstellen=all
else
  netze="127.0.0.0/8 [::1]/128"
  schnittstellen=loopback-only
fi

mkdir -p "$ordner"
if [ ! -s "$ordner/$domain.private" ]; then
  opendkim-genkey -b 2048 -s hagensicher -d "$domain" -D "$ordner"
  mv "$ordner/hagensicher.private" "$ordner/$domain.private"
  mv "$ordner/hagensicher.txt" "$ordner/$domain.txt"
fi
chown -R opendkim:opendkim "$ordner"
chmod 700 "$ordner"
chmod 600 "$ordner/$domain.private"

for netz in $netze; do echo "$netz" | tr -d '[]'; done > /etc/opendkim.hagensicher.netze
cat > /etc/opendkim.conf <<KONFIG
# Von HagenSicher verwaltet
Syslog yes
UserID opendkim
Mode s
Domain $domain
Selector hagensicher
KeyFile $ordner/$domain.private
Canonicalization relaxed/simple
OversignHeaders From
InternalHosts /etc/opendkim.hagensicher.netze
Socket inet:8891@127.0.0.1
PidFile /run/opendkim/opendkim.pid
KONFIG

[ -f /etc/postfix/main.cf ] || touch /etc/postfix/main.cf
postconf -e \
  "myhostname = $hostname" "myorigin = $domain" "mydestination =" "relayhost =" \
  "local_transport = error:Kein lokaler Empfang" \
  "inet_interfaces = $schnittstellen" "mynetworks = $netze" \
  "smtpd_relay_restrictions = permit_mynetworks, reject" \
  "smtpd_recipient_restrictions = permit_mynetworks, reject" \
  "smtp_tls_security_level = may" "smtp_tls_CApath = /etc/ssl/certs" \
  "smtpd_banner = \$myhostname ESMTP" "disable_vrfy_command = yes" \
  "milter_default_action = tempfail" \
  "smtpd_milters = inet:127.0.0.1:8891" "non_smtpd_milters = inet:127.0.0.1:8891" \
  "compatibility_level = 3.6"

liste=/etc/postfix/hagensicher-ziele
if [ -n "$ziele" ]; then
  # Eckige Klammern: Der Server gilt direkt, ohne Suche nach einem MX-Eintrag.
  tr ',' '\n' <<< "$ziele" | sed -E 's/^([^=]+)=([^:]+)(:([0-9]+))?$/\L\1\E smtp:[\2]:\4/; s/:$/:25/' > "$liste"
  postconf -e "transport_maps = texthash:$liste"
elif [ "$(postconf -h transport_maps)" = "texthash:$liste" ]; then
  postconf -X transport_maps
  rm -f "$liste"
fi
