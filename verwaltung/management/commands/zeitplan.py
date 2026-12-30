import logging
import time

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

logger = logging.getLogger(__name__)
STUNDE = 3


class Command(BaseCommand):
    help = "Führt die täglichen Aufgaben aus. Nur für Docker, sonst übernimmt das systemd."

    def handle(self, *args, **optionen):
        while True:
            jetzt = timezone.localtime()
            ziel = jetzt.replace(hour=STUNDE, minute=0, second=0, microsecond=0)
            if ziel <= jetzt:
                ziel += timezone.timedelta(days=1)
            # In kurzen Schritten warten, damit eine verstellte Uhr nicht stört.
            while timezone.localtime() < ziel:
                time.sleep(60)
            close_old_connections()
            try:
                call_command("taeglich")
            except Exception:
                logger.exception("Die täglichen Aufgaben sind fehlgeschlagen")
