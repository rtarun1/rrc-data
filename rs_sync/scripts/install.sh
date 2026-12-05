#!/usr/bin/env bash
set -Eexuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ ${EUID} -ne 0 ]]; then echo "Run with sudo: sudo $0" >&2; exit 1; fi

KVER="$(uname -r)"
KDIR="/lib/modules/${KVER}/build"
[[ -e "$KDIR/Makefile" ]] || { echo "Missing kernel build tree: $KDIR" >&2; exit 2; }
command -v dtc >/dev/null || { echo "Missing dtc; run scripts/install_dependencies.sh" >&2; exit 2; }

# Build against the running kernel, then install in the standard module tree.
make -C "$KDIR" M="$ROOT/kernel" modules
install -D -m 0644 "$ROOT/kernel/rs_pulse.ko" "/lib/modules/${KVER}/extra/rs_pulse.ko"
depmod -a "$KVER"

dtc -@ -I dts -O dtb -o "$ROOT/kernel/rs_pulse.dtbo" "$ROOT/kernel/rs_pulse-overlay.dts"
install -D -m 0644 "$ROOT/kernel/rs_pulse.dtbo" /boot/firmware/overlays/rs_pulse.dtbo

install -d -m 0755 /etc/rs_sync
install -m 0644 "$ROOT/config/ptp4l.conf" /etc/rs_sync/ptp4l.conf
install -m 0644 "$ROOT/systemd/ptp4l.service" /etc/systemd/system/ptp4l.service
install -m 0644 "$ROOT/systemd/phc2sys.service" /etc/systemd/system/phc2sys.service

for script in rs-sync-start rs-sync-stop rs-pulse-start rs-pulse-stop rs-pulse-status; do
  install -D -m 0755 "$ROOT/scripts/${script}.sh" "/usr/local/sbin/${script}"
done

# Raspberry Pi OS firmware normally applies dtoverlay entries from config.txt.
# Ubuntu's boot chain can differ; install the setting but explicitly verify it
# after reboot rather than claiming it is active now.
CFG=/boot/firmware/config.txt
if [[ -f "$CFG" ]] && ! grep -Eq '^[[:space:]]*dtoverlay=rs_pulse([[:space:]]|$)' "$CFG"; then
  cp -a "$CFG" "${CFG}.rs_sync-backup.$(date +%Y%m%d%H%M%S)"
  printf '\n# Added by rs_sync; verify the live device tree after reboot.\ndtoverlay=rs_pulse\n' >> "$CFG"
fi

systemctl daemon-reload
systemctl disable ptp4l.service phc2sys.service 2>/dev/null || true
printf '\nInstalled rs_sync files. Services are NOT enabled at boot.\n'
printf 'Reboot if the live device tree does not yet contain openai,rs-pulse.\n'
printf 'Check: sudo rs-pulse-status\n'
