FROM ubuntu:24.04
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       postfix opendkim opendkim-tools bind9-dnsutils ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY einrichten.sh pruefen.sh start.sh /usr/local/bin/
VOLUME ["/var/spool/postfix", "/etc/dkim"]
HEALTHCHECK --interval=5s --timeout=5s --retries=12 \
    CMD ["bash", "-c", "exec 3<>/dev/tcp/127.0.0.1/25 && read -t 3 -u 3 zeile && [[ $zeile == 220* ]]"]
CMD ["start.sh"]
