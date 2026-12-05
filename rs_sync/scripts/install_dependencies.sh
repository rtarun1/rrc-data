#!/usr/bin/env bash
set -Eexuo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "Run with sudo: sudo $0" >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y \
  device-tree-compiler \
  kmod \
  linuxptp \
  linux-headers-$(uname -r)

# Header package names vary across Ubuntu Raspberry Pi kernel builds. Prefer
# the exact running-kernel headers and fail with an actionable message if absent.
if [[ ! -e "/lib/modules/$(uname -r)/build/Makefile" ]]; then
  apt-get install -y linux-headers-raspi || true
fi
if [[ ! -e "/lib/modules/$(uname -r)/build/Makefile" ]]; then
  apt-get install -y "linux-headers-$(uname -r)" || true
fi
if [[ ! -e "/lib/modules/$(uname -r)/build/Makefile" ]]; then
  echo "No build tree for running kernel $(uname -r). Install matching Raspberry Pi kernel headers before building." >&2
  echo "Expected: /lib/modules/$(uname -r)/build/Makefile" >&2
  exit 2
fi

echo "Dependencies installed. Running kernel headers are available."
