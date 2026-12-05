#!/usr/bin/env bash
# Run on the Raspberry Pi HOST, before the devcontainer starts.
set -Eeuxo pipefail

for unit in ptp4l.service phc2sys.service; do
  if ! systemctl cat "$unit" >/dev/null 2>&1; then
    echo "Required unit $unit is not installed. Install rs_sync on the Pi host first." >&2
    exit 2
  fi
done

# This script is deliberately non-root. The only privileged operations are the
# two fixed systemctl starts below, authorized via narrow sudoers rules.
D=/sys/bus/platform/devices/rs_pulse_device
if [[ ! -d "$D" ]]; then
  echo "Pulse device $D is absent on the host. Check the overlay and driver, then reboot if needed." >&2
  exit 3
fi

sudo systemctl start ptp4l.service
sudo systemctl start phc2sys.service

systemctl is-active --quiet ptp4l.service || { echo "ptp4l.service failed to become active" >&2; systemctl --no-pager --full status ptp4l.service || true; exit 4; }
systemctl is-active --quiet phc2sys.service || { echo "phc2sys.service failed to become active" >&2; systemctl --no-pager --full status phc2sys.service || true; exit 5; }
echo "rs_sync host initialization complete: ptp4l and phc2sys are active; pulse device is present."
