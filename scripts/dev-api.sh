#!/bin/sh
set -eu

vip_project_root=$(CDPATH= cd "$(dirname "$0")/.." && pwd)
cd "$vip_project_root/apps/api"

exec uv run --locked --python 3.12 --env-file "$vip_project_root/.env" \
    sh -c 'exec uvicorn app.main:app --reload --no-access-log --port "${VIP_DEV_API_PORT:-8000}" "$@"' sh "$@"
