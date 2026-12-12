"""Empfänger für die Meldungen des Objektspeichers. Nur Standardbibliothek.

POST  beliebiger Pfad   Meldung annehmen und merken
GET   /ereignisse       alle gemerkten Meldungen als JSON
GET   /                 Lebenszeichen
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from typing import Any

PORT = 9010
_meldungen: list[Any] = []
_sperre = Lock()


class Empfaenger(BaseHTTPRequestHandler):
    def _antwort(self, status: int, inhalt: bytes = b"") -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(inhalt)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(inhalt)

    def do_POST(self) -> None:
        laenge = int(self.headers.get("Content-Length", "0"))
        roh = self.rfile.read(laenge)
        try:
            meldung = json.loads(roh)
        except json.JSONDecodeError:
            self._antwort(400)
            return
        with _sperre:
            _meldungen.append(meldung)
        self._antwort(200)

    def do_GET(self) -> None:
        if self.path == "/ereignisse":
            with _sperre:
                inhalt = json.dumps(_meldungen).encode()
            self._antwort(200, inhalt)
        else:
            self._antwort(200, b"{}")

    do_HEAD = do_GET

    def log_message(self, format: str, *args: Any) -> None:
        """Kein Protokoll je Anfrage."""


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Empfaenger).serve_forever()
