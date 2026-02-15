# Reminder Worker Service Templates

This directory contains service templates to keep the reminder worker running continuously.

## launchd (macOS)

1. Copy and adapt:
   - `cp deploy/notifications/margot-reminder-worker.launchd.plist ~/Library/LaunchAgents/com.margot.reminder-worker.plist`
2. Update these values in the copied plist:
   - `WorkingDirectory`
   - `ProgramArguments[0]` (python path)
   - `StandardOutPath` and `StandardErrorPath`
3. Load service:
   - `launchctl unload ~/Library/LaunchAgents/com.margot.reminder-worker.plist 2>/dev/null || true`
   - `launchctl load ~/Library/LaunchAgents/com.margot.reminder-worker.plist`
4. Verify:
   - `launchctl list | grep com.margot.reminder-worker`

## systemd (Linux)

1. Copy template to host:
   - `sudo cp deploy/notifications/margot-reminder-worker.service /etc/systemd/system/margot-reminder-worker.service`
2. Update in service file:
   - `User`
   - `WorkingDirectory`
   - `ExecStart`
3. Enable and start:
   - `sudo systemctl daemon-reload`
   - `sudo systemctl enable --now margot-reminder-worker`
4. Verify:
   - `systemctl status margot-reminder-worker --no-pager`

## Expected Runtime Settings

Ensure your environment file includes:

- `WORKER_MODE=dedicated`
- `NOTIFICATION_ORCHESTRATOR_ENABLED=true`
- `APNS_ENABLED=true`

The worker process should run in the same backend repo working directory so `.env` is discovered.
