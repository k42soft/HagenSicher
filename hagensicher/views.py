import logging

from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_safe

logger = logging.getLogger(__name__)


@require_safe
def startseite(request):
    return render(request, "startseite.html")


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
