#!/usr/bin/env bash
set -euo pipefail

BACKEND_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT_DIR="$(cd "$BACKEND_DIR/.." && pwd)"
LOG_DIR="$ROOT_DIR/terminal_logs/live"
RUNBOOK_PATH="$ROOT_DIR/terminal_logs/backend_sessions.md"

ACTION="${1:-start}"

if [[ "$ACTION" != "start" && "$ACTION" != "restart" ]]; then
  printf "Usage: %s [start|restart]\n" "$(basename "$0")" >&2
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
  chmod 600 "$RUNBOOK_PATH"
fi

timestamp_utc="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
stamp_file="$(date -u +"%Y%m%d-%H%M%S")"
log_file="$LOG_DIR/backend-$stamp_file.log"
latest_link="$LOG_DIR/backend-latest.log"

{
  printf "## %s\n" "$timestamp_utc"
  printf -- "- action: %s\n" "$ACTION"
  printf -- "- cwd: margot-backend\n"
  printf -- "- command: ./venv/bin/python run_dev.py\n"
  printf -- "- log_file: terminal_logs/live/%s\n" "$(basename "$log_file")"
} >> "$RUNBOOK_PATH"

chmod 600 "$RUNBOOK_PATH"
ln -sfn "$(basename "$log_file")" "$latest_link"

printf "[backend] %s\n" "$ACTION"
printf "[backend] live log: %s\n" "$log_file"
printf "[backend] follow with: tail -f %s\n" "$latest_link"

set +e
(
  cd "$BACKEND_DIR" || exit 1
  ./venv/bin/python run_dev.py 2>&1
) | tee -a "$log_file"
backend_exit_code=${PIPESTATUS[0]}
set -e

ended_at_utc="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"

{
  printf -- "- ended_at: %s\n" "$ended_at_utc"
  printf -- "- exit_code: %s\n" "$backend_exit_code"
  printf "\n"
} >> "$RUNBOOK_PATH"

exit "$backend_exit_code"
