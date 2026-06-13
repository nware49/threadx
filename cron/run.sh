#!/usr/bin/env bash
# Self-hosted cron entrypoint for the daily content engine.
#
# Install with `cron/content-engine.crontab`, or add a line yourself:
#   */20 * * * * /abs/path/to/threadx/cron/run.sh
#
# The engine handles Telegram replies on every tick but only generates new
# content once per UTC day at/after POST_HOUR_UTC, so a frequent cron is safe.
set -euo pipefail

# Repo root, regardless of where cron invokes us from.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Load .env if present (scripts also call load_dotenv(), but cron has a bare
# environment, so we export here too for PATH/venv niceties).
if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi

PYTHON="${PYTHON:-python3}"
LOG="${ENGINE_LOG:-$ROOT/state/engine.log}"

{
  echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) engine tick ==="
  "$PYTHON" scripts/engine.py
} >>"$LOG" 2>&1
