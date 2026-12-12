FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN useradd -m app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=app:app . .

USER app

EXPOSE 8001

CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py provision_admin --if-env-set && gunicorn config.wsgi:application --bind 0.0.0.0:8001 --workers 3 --access-logfile - --error-logfile -"]
