#!/bin/sh
set -e
if [ -n "$DB_HOST" ]; then
  python manage.py migrate --noinput
fi
exec gunicorn config.wsgi:application -c /app/shared/boot.py --bind 0.0.0.0:8000 --threads 10 --workers 1 --timeout 60
