#!/usr/bin/env bash
# Start the Whopakit web app on http://127.0.0.1:8000 (get the store first: ./scripts/fetch_store.sh, or python build.py).
cd "$(dirname "$0")" || exit 1
export RELATE_TELEMETRY=0
exec uvicorn app:app --host 127.0.0.1 --port "${PORT:-8000}"
