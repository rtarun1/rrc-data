#!/usr/bin/env bash
set -Eexuo pipefail
D=/sys/bus/platform/devices/rs_pulse_device
if [[ ${EUID} -ne 0 ]]; then echo "Run as root (for example: sudo bash scripts/rs-pulse-start.sh)" >&2; exit 1; fi
# Module loading is a host initialization responsibility. In the container, the
# host-created device is already visible through the shared sysfs mount.
if [[ ! -d "$D" ]]; then
  echo "Device $D not found. The host driver/Device Tree overlay is not active." >&2
  echo "On the Pi host, check: lsmod | grep rs_pulse; sudo dmesg | tail -n 80" >&2
  exit 2
fi
for f in width_ns period_ns count target_ns arm; do
  [[ -w "$D/$f" ]] || { echo "Required sysfs attribute is not writable: $D/$f" >&2; exit 3; }
done
# Safe defaults: 1 ms high, 1 s period, count=0 means continuous.
printf '%s\n' 1000000 > "$D/width_ns"
printf '%s\n' 1000000000 > "$D/period_ns"
printf '%s\n' 0 > "$D/count"
TARGET=$(python3 -c 'import time; print(time.time_ns() + 2_000_000_000)')
printf '%s\n' "$TARGET" > "$D/target_ns"
printf '%s\n' 1 > "$D/arm"
echo "Continuous pulse train armed: GPIO17 / physical pin 11; target=${TARGET} ns"
