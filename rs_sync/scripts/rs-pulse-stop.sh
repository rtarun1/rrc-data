#!/usr/bin/env bash
set -Eexuo pipefail
if [[ ${EUID} -ne 0 ]]; then echo "Run with sudo: sudo rs-pulse-stop" >&2; exit 1; fi
D=/sys/bus/platform/devices/rs_pulse_device
if [[ -d "$D" && -w "$D/cancel" ]]; then
  printf '%s\n' 1 > "$D/cancel"
  echo "Pulse train cancelled; output forced low. Module remains loaded."
else
  echo "Pulse device not present; nothing to cancel." >&2
fi
