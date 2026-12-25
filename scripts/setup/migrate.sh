#!/bin/sh
set -eu
for svc in "$@"; do
 docker compose run --rm --no-deps --user "$(id -u):$(id -g)" -v "$PWD/services/$svc:/app/src" -w /app/src "$svc" python manage.py makemigrations core --noinput
done
