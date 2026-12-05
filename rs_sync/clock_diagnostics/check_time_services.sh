#!/usr/bin/env bash
# Read-only inspection: no services or clocks are changed.
set -Exeuo pipefail
for unit in systemd-timesyncd.service chrony.service ptp4l.service phc2sys.service; do
  echo "===== $unit ====="
  systemctl --no-pager --full status "$unit" 2>&1 || true
  echo
 done

echo '===== timedatectl ====='
timedatectl status || true

echo '\n===== adjtimex summary ====='
if command -v adjtimex >/dev/null 2>&1; then adjtimex --print || true; else echo 'adjtimex command not installed'; fi

echo '\n===== PTP devices ====='
ls -l /dev/ptp* 2>/dev/null || echo 'No /dev/ptp* device found'
