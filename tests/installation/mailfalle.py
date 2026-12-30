"""Kleiner Test-Mailserver: verlangt Anmeldung und schreibt jede Nachricht in eine Datei.

Aufruf: mailfalle.py PORT DATEI BENUTZER PASSWORT
"""

import base64
import socketserver
import sys

PORT, DATEI, BENUTZER, PASSWORT = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
ERWARTET = base64.b64encode(f"\0{BENUTZER}\0{PASSWORT}".encode()).decode()


class Verbindung(socketserver.StreamRequestHandler):
    def sende(self, text):
        self.wfile.write(text.encode("ascii") + b"\r\n")

    def handle(self):
        angemeldet = False
        self.sende("220 falle")
        while zeile := self.rfile.readline().decode().strip():
            befehl = zeile.upper()
            if befehl.startswith("EHLO"):
                self.sende("250-falle")
                self.sende("250 AUTH PLAIN")
            elif befehl.startswith("AUTH PLAIN"):
                angemeldet = zeile.split()[-1] == ERWARTET
                self.sende("235 ok" if angemeldet else "535 falsch")
            elif befehl.startswith("QUIT"):
                self.sende("221 ende")
                return
            elif not angemeldet:
                self.sende("530 Anmeldung fehlt")
            elif befehl == "DATA":
                self.sende("354 los")
                with open(DATEI, "ab") as datei:
                    while (daten := self.rfile.readline()) not in (b".\r\n", b""):
                        datei.write(daten)
                self.sende("250 ok")
            else:
                self.sende("250 ok")


socketserver.ThreadingTCPServer.allow_reuse_address = True
with socketserver.ThreadingTCPServer(("0.0.0.0", PORT), Verbindung) as server:  # noqa: S104
    server.serve_forever()
