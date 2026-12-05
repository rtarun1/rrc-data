#!/usr/bin/env bash
set -Eexuo pipefail
D=/sys/bus/platform/devices/rs_pulse_device
if [[ ! -d "$D" ]]; then
  echo "Pulse device not found: $D" >&2
  echo "The device is created by the host kernel driver; check the driver and Device Tree overlay on the Pi host." >&2
  exit 1
fi
for f in status target_ns width_ns period_ns count; do
  if [[ -r "$D/$f" ]]; then printf '%-12s ' "$f"; cat "$D/$f"; fi
done
