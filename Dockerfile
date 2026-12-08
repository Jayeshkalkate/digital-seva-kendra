FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev gettext tesseract-ocr tesseract-ocr-mar poppler-utils \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --upgrade pip setuptools wheel && pip install -r requirements.txt

COPY . .
RUN DEBUG=True SECRET_KEY=build-only-secret python manage.py compilemessages -l hi -l mr
RUN mkdir -p /app/logs /app/media

EXPOSE 10000
CMD ["sh", "-c", "if [ \"$AUTO_REPAIR_MIGRATIONS\" = \"True\" ]; then python manage.py repair_migration_history --apply --if-needed; fi && python manage.py migrate --noinput && python manage.py collectstatic --noinput && exec gunicorn config.wsgi:application --workers 2 --timeout 90 --bind 0.0.0.0:${PORT:-10000}"]
