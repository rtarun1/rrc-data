#!/usr/bin/env bash
set -Eexuo pipefail
if [[ ${EUID} -ne 0 ]]; then echo "Run with sudo: sudo rs-sync-start" >&2; exit 1; fi
# Keep PTP and PHC synchronization independently controllable.
systemctl start ptp4l.service
systemctl start phc2sys.service
systemctl --no-pager --full status ptp4l.service phc2sys.service
