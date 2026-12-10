#!/usr/bin/env bash
set -eu
python -m pets.migrate
python -m pets.moderation_worker &
worker=$!
gunicorn --bind 0.0.0.0:80 --workers 2 --threads 4 --timeout 60 'pets:create_app()' &
api=$!
trap 'kill "$api" "$worker" 2>/dev/null || true; wait || true' EXIT
trap 'exit 0' TERM INT
wait -n "$api" "$worker"
