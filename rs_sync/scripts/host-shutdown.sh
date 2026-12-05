#!/usr/bin/env bash
# Run on the Raspberry Pi HOST to stop the pulse train and host PTP services.
# Safe to run repeatedly. This does not unload the rs_pulse kernel module.
set -Eeuo pipefail

D=/sys/bus/platform/devices/rs_pulse_device
errors=0

# Cancel the pulse train first; the driver forces the GPIO output low.
if [[ -d "$D" ]]; then
  if [[ -e "$D/cancel" ]]; then
    printf '1\n' | sudo tee "$D/cancel" >/dev/null || {
      echo "Failed to cancel pulse train via $D/cancel" >&2
      errors=1
    }
    echo "Pulse train cancellation requested."
  else
    echo "Pulse device exists, but $D/cancel is missing." >&2
    errors=1
  fi
else
  echo "Pulse device $D is absent; skipping pulse cancellation." >&2
  errors=1
fi

# Stop the dependent service first, then the PTP master.
for unit in phc2sys.service ptp4l.service; do
  if systemctl cat "$unit" >/dev/null 2>&1; then
    if sudo systemctl stop "$unit"; then
      echo "Stopped $unit."
    else
      echo "Failed to stop $unit." >&2
      errors=1
    fi
  else
    echo "Unit $unit is not installed; skipping it." >&2
    errors=1
  fi
done

if [[ -d "$D/status" ]]; then
  echo "Final pulse status:"
  cat "$D/status" || errors=1
fi

if (( errors != 0 )); then
  echo "rs_sync host shutdown completed with errors; inspect the messages above." >&2
  exit 1
fi

echo "rs_sync host shutdown complete: pulse train cancelled; phc2sys and ptp4l stopped."
