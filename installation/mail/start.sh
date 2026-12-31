#!/usr/bin/env bash
set -euo pipefail
domain=${HS_MAIL_ABSENDER##*@}
einrichten.sh "$HS_HOSTNAME" "$domain" /etc/dkim container "${HS_MAIL_ZIELE-}"
postconf -F '*/*/chroot = n'
postconf -e "maillog_file = /dev/stdout"
mkdir -p /run/opendkim && chown opendkim:opendkim /run/opendkim
opendkim -x /etc/opendkim.conf
# Nach einem harten Abbruch kann eine alte Sperrdatei übrig sein.
rm -f /var/spool/postfix/pid/master.pid
exec postfix start-fg
