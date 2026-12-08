#!/usr/bin/env bash
# Start the Same Plant web app on http://127.0.0.1:8000 (build the store first: python build.py).
cd "$(dirname "$0")" || exit 1
export RELATE_TELEMETRY=0
exec uvicorn app:app --host 127.0.0.1 --port "${PORT:-8000}"
