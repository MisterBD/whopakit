#!/usr/bin/env bash
# Start the PUBLIC Same Plant agent API (routes under /api/agent/ only) on 127.0.0.1:${PORT:-8001}.
# Clean environment: only HOME, PATH, LANG, RELATE_TELEMETRY and the OpenRouter key settings get through.
# Optional: RELATE_BIN, OPENROUTER_MODEL, ALLOWED_ORIGINS (see docs/AGENT-API.md).
cd "$(dirname "$0")" || exit 1
exec env -i \
  HOME="$HOME" PATH="$PATH" LANG="${LANG:-C.UTF-8}" RELATE_TELEMETRY=0 \
  OPENROUTER_API_KEY="${OPENROUTER_API_KEY:-}" OPENROUTER_API_KEY_FILE="${OPENROUTER_API_KEY_FILE:-}" \
  OPENROUTER_MODEL="${OPENROUTER_MODEL:-}" RELATE_BIN="${RELATE_BIN:-relate}" ALLOWED_ORIGINS="${ALLOWED_ORIGINS:-}" \
  uvicorn public_agent:app --host 127.0.0.1 --port "${PORT:-8001}" --no-server-header
