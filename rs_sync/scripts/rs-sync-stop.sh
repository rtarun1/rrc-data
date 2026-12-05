#!/usr/bin/env bash
set -Eexuo pipefail
if [[ ${EUID} -ne 0 ]]; then echo "Run with sudo: sudo rs-sync-stop" >&2; exit 1; fi
systemctl stop phc2sys.service
systemctl stop ptp4l.service
