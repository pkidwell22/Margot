#!/usr/bin/env bash
set -euo pipefail

BACKEND_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT_DIR="$(cd "$BACKEND_DIR/.." && pwd)"
LOG_DIR="$ROOT_DIR/terminal_logs/live"
RUNBOOK_PATH="$ROOT_DIR/terminal_logs/backend_sessions.md"

RETENTION_DAYS="${1:-14}"

if ! [[ "$RETENTION_DAYS" =~ ^[0-9]+$ ]]; then
  printf "Retention days must be a non-negative integer.\n" >&2
  exit 2
fi

mkdir -p "$LOG_DIR"
chmod 700 "$LOG_DIR"
umask 077

if [[ ! -f "$RUNBOOK_PATH" ]]; then
  cat > "$RUNBOOK_PATH" <<'EOF'
# Backend Session Log

Auto-updated by `margot-backend/scripts/run_dev_logged.sh` and
`margot-backend/scripts/cleanup_live_logs.sh`.

EOF
fi

deleted_count=$(python3 - <<PY
from pathlib import Path
from datetime import datetime, timedelta, timezone

log_dir = Path(r"$LOG_DIR")
cutoff = datetime.now(timezone.utc) - timedelta(days=int(r"$RETENTION_DAYS"))

deleted = 0
for path in log_dir.glob("backend-*.log"):
    try:
        mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    except FileNotFoundError:
        continue

    if mtime < cutoff:
        path.unlink(missing_ok=True)
        deleted += 1

print(deleted)
PY
)

timestamp_utc="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"

{
  printf "## %s\n" "$timestamp_utc"
  printf -- "- action: cleanup\n"
  printf -- "- retention_days: %s\n" "$RETENTION_DAYS"
  printf -- "- deleted_logs: %s\n" "$deleted_count"
  printf "\n"
} >> "$RUNBOOK_PATH"

chmod 600 "$RUNBOOK_PATH"

printf "Removed %s log file(s) older than %s day(s).\n" "$deleted_count" "$RETENTION_DAYS"
