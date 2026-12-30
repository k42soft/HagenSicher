FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PROJECT_ENVIRONMENT=/opt/venv
# Die Version von postgresql-client muss mindestens der Datenbank in compose.yaml entsprechen.
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client gnupg openssh-client \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv \
    && useradd --system --no-create-home --uid 900 app \
    && install -d -m 0700 -o app -g app /var/lib/hagensicher /var/lib/hagensicher/sicherungen

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache
ENV PATH="/opt/venv/bin:$PATH"

COPY manage.py ./
COPY hagensicher ./hagensicher
COPY konten ./konten
COPY audit ./audit
COPY register ./register
COPY verwaltung ./verwaltung
# Die Werte gelten nur für diesen Schritt und landen nicht im fertigen Image.
RUN HS_SECRET_KEY=nur-beim-bauen HS_DB_PASSWORD=nur-beim-bauen python manage.py collectstatic --noinput

USER app
EXPOSE 8000
CMD ["gunicorn", "hagensicher.wsgi", "--bind", "0.0.0.0:8000", "--workers", "3", "--worker-tmp-dir", "/dev/shm", "--no-control-socket"]
