#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
if command -v npx >/dev/null 2>&1; then
  npx --yes tailwindcss@3.4.17 -c tailwind.config.js -i static/css/src/tailwind.css -o static/css/tailwind.css --minify
fi
python manage.py collectstatic --no-input
python manage.py migrate
python manage.py createcachetable
python manage.py ensure_superuser
