import subprocess
import sys

from django.conf import settings


def test_roadmap_zeigt_den_aktuellen_stand():
    ergebnis = subprocess.run(  # noqa: S603
        [sys.executable, "werkzeuge/fortschritt.py", "--pruefen"], cwd=settings.BASE_DIR
    )
    assert ergebnis.returncode == 0
