"""Einstellungen. Alles, was je Installation verschieden ist, kommt aus Umgebungsvariablen."""

import os
from ipaddress import ip_network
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

INSTALLED_APPS = [
    "konten",
    "audit",
    "register",
    "verwaltung",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
]

MIDDLEWARE = [
    "hagensicher.schutz.NurVomProxy",
    "hagensicher.schutz.InhaltsRichtlinie",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Sperrt jede Seite, die keine erlaubten Rollen nennt.
    "konten.rechte.RechteMiddleware",
]

AUTH_USER_MODEL = "konten.Benutzer"
LOGIN_URL = "anmelden"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "konten.passwoerter.Mindestlaenge"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ["vorname", "nachname", "email"]},
    },
]
PASSWORD_RESET_TIMEOUT = 24 * 60 * 60
# Die Dauer setzt die Anmeldung je Sitzung, jede Anfrage verlängert sie.
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_AGE = 30 * 60

ROOT_URLCONF = "hagensicher.urls"
WSGI_APPLICATION = "hagensicher.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "hagensicher" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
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
    SECURE_HSTS_SECONDS = 365 * 24 * 60 * 60
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    CSRF_TRUSTED_ORIGINS = [f"https://{HOSTNAME}"]

# Nur diese Adressen dürfen die Anwendung direkt ansprechen. Leer heißt: keine Einschränkung.
PROXY_NETZE = [ip_network(n) for n in os.environ.get("HS_PROXY_IP", "").split(",") if n]

# HS_MAIL_TLS: starttls (meist Port 587), tls (meist Port 465) oder ohne
EMAIL_HOST = os.environ.get("HS_MAIL_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("HS_MAIL_PORT") or 25)
EMAIL_HOST_USER = os.environ.get("HS_MAIL_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("HS_MAIL_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("HS_MAIL_TLS") == "starttls"
EMAIL_USE_SSL = os.environ.get("HS_MAIL_TLS") == "tls"
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = os.environ.get("HS_MAIL_ABSENDER") or "hagensicher@localhost"

# Bei der direkten Installation aktualisiert ein eigener Dienst mit root-Rechten die Anwendung.
UPDATER = os.environ.get("HS_ART") == "linux"
UPDATER_AUFTRAG = "/var/lib/hagensicher/aktualisierung"
UPDATER_STAND = "/var/lib/hagensicher-aktualisierung/stand"

# Das Kennwort steht nur in der Konfiguration auf dem Server, nie in der Verwaltung.
SICHERUNG_ORDNER = os.environ.get("HS_SICHERUNG_ORDNER") or "/var/lib/hagensicher/sicherungen"
SICHERUNG_KENNWORT = os.environ.get("HS_SICHERUNG_KENNWORT", "")

# Grundlage aller Links in E-Mails
BASIS_URL = (
    f"https://{HOSTNAME}" if HTTPS else f"http://{HOSTNAME}:{os.environ.get('HS_PORT') or 8000}"
)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
