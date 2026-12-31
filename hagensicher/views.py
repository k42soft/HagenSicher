import logging

from django.db import DatabaseError, connection
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_safe

from hagensicher.farben import stylesheet
from konten.rechte import oeffentlich

logger = logging.getLogger(__name__)


@oeffentlich
@require_safe
def zustand(request):
    """Meldet, ob Anwendung und Datenbank erreichbar sind, ohne Einzelheiten preiszugeben."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        logger.exception("Datenbank nicht erreichbar")
        return JsonResponse({"status": "gestört"}, status=503)
    return JsonResponse({"status": "ok"})


@oeffentlich
@require_safe
def farben(request, primaer, sekundaer, akzent):
    """Farbschema als Stylesheet. Hängt nur von der Adresse ab, darf also gespeichert werden."""
    antwort = HttpResponse(
        stylesheet(f"#{primaer}", f"#{sekundaer}", f"#{akzent}"), content_type="text/css"
    )
    antwort.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    return antwort
