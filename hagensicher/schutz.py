from ipaddress import ip_address

from django.conf import settings
from django.http import HttpResponseForbidden


class NurVomProxy:
    """Weist Anfragen ab, die nicht vom eingestellten Reverse-Proxy kommen."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.PROXY_NETZE:
            absender = ip_address(request.META["REMOTE_ADDR"])
            # Der Rechner selbst bleibt erlaubt, damit die Zustandsprüfung funktioniert.
            if not absender.is_loopback and not any(absender in n for n in settings.PROXY_NETZE):
                return HttpResponseForbidden("Zugriff nur über den Reverse-Proxy.")
        return self.get_response(request)


class InhaltsRichtlinie:
    """Erlaubt dem Browser nur eigene Inhalte."""

    WERT = (
        "default-src 'none'; script-src 'self'; connect-src 'self'; "
        "style-src 'self'; img-src 'self' data:; "
        "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        antwort = self.get_response(request)
        antwort.headers.setdefault("Content-Security-Policy", self.WERT)
        return antwort
