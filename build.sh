#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py createcachetable
if [ "${DEMO_LOGIN_ENABLED:-false}" = "true" ]; then
  python manage.py seed_demo --email "${DEMO_LOGIN_EMAIL:-demo@unregret.local}"
fi
