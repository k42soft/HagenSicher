"""Einstellungen. Alles, was je Installation verschieden ist, kommt aus Umgebungsvariablen."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def pflicht(name):
    wert = os.environ.get(name)
    if not wert:
        raise ImproperlyConfigured(f"Die Umgebungsvariable {name} fehlt.")
    return wert


def schalter(name):
    return os.environ.get(name, "0") == "1"


DEBUG = schalter("HS_DEBUG")
SECRET_KEY = pflicht("HS_SECRET_KEY")

# localhost bleibt immer erlaubt, damit die Zustandsprüfung im Container funktioniert.
HOSTNAME = os.environ.get("HS_HOSTNAME", "localhost")
ALLOWED_HOSTS = list({HOSTNAME, "localhost", "127.0.0.1"})

# contrib.auth fehlt absichtlich: Das eigene Benutzermodell aus Phase 1b muss
# vor der ersten Migration der Benutzertabellen feststehen.
INSTALLED_APPS = [
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "hagensicher.urls"
WSGI_APPLICATION = "hagensicher.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "hagensicher" / "templates"],
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ.get("HS_DB_HOST", "localhost"),
        "PORT": os.environ.get("HS_DB_PORT", "5432"),
        "NAME": os.environ.get("HS_DB_NAME", "hagensicher"),
        "USER": os.environ.get("HS_DB_USER", "hagensicher"),
        "PASSWORD": pflicht("HS_DB_PASSWORD"),
        "OPTIONS": {"connect_timeout": 5},
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "de"
TIME_ZONE = "Europe/Berlin"
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "hagensicher" / "static"]
if not DEBUG:
    STORAGES = {
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }

# HS_HTTPS=1 setzen, sobald die Anwendung hinter einem Proxy mit TLS läuft.
# Der Proxy muss X-Forwarded-Proto selbst setzen und Werte von außen verwerfen.
HTTPS = schalter("HS_HTTPS")
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SECURE = HTTPS
if HTTPS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    CSRF_TRUSTED_ORIGINS = [f"https://{HOSTNAME}"]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
