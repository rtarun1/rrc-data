#!/usr/bin/env bash
set -Eexuo pipefail
if [[ ${EUID} -ne 0 ]]; then echo "Run with sudo: sudo $0" >&2; exit 1; fi

# Stop in dependency order. Missing units are okay during partial installs.
systemctl stop phc2sys.service 2>/dev/null || true
systemctl stop ptp4l.service 2>/dev/null || true
systemctl disable phc2sys.service ptp4l.service 2>/dev/null || true

if [[ -x /usr/local/sbin/rs-pulse-stop ]]; then /usr/local/sbin/rs-pulse-stop || true; fi
if lsmod | grep -q '^rs_pulse '; then modprobe -r rs_pulse || echo "Module remains busy; inspect users before removing it." >&2; fi

rm -f /etc/systemd/system/ptp4l.service /etc/systemd/system/phc2sys.service
rm -rf /etc/rs_sync
rm -f /usr/local/sbin/rs-sync-start /usr/local/sbin/rs-sync-stop \
      /usr/local/sbin/rs-pulse-start /usr/local/sbin/rs-pulse-stop \
      /usr/local/sbin/rs-pulse-status
rm -f "/lib/modules/$(uname -r)/extra/rs_pulse.ko"
rm -f /boot/firmware/overlays/rs_pulse.dtbo
# Do not automatically edit config.txt or delete its timestamped backup. Remove
# the dtoverlay=rs_pulse line manually if it was added by this package.
depmod -a || true
systemctl daemon-reload
systemctl reset-failed ptp4l.service phc2sys.service 2>/dev/null || true
echo "Removed rs_sync installed services/scripts/module. Review config.txt for dtoverlay=rs_pulse."
