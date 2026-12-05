#!/usr/bin/env bash
# One explicit action: restart systemd-timesyncd. Does not touch MONOTONIC/RAW.
set -Eeuo pipefail
if [[ ${EUID} -ne 0 ]]; then echo "Run with sudo: sudo $0" >&2; exit 1; fi
if ! systemctl cat systemd-timesyncd.service >/dev/null 2>&1; then
  echo "systemd-timesyncd.service is not installed. No change made." >&2
  exit 2
fi
systemctl restart systemd-timesyncd.service
systemctl --no-pager --full status systemd-timesyncd.service
printf '\nWait for wall-clock synchronization, then inspect: timedatectl status\n'
printf 'This only restarts the REALTIME synchronization service. It cannot and does not set MONOTONIC or MONOTONIC_RAW.\n'
