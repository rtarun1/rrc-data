SHELL := /bin/bash
.DEFAULT_GOAL := help
PACKAGE := rs_sync
KDIR ?= /lib/modules/$(shell uname -r)/build
PREFIX ?= /usr/local
SYSCONFDIR ?= /etc
BOOT_OVERLAYS ?= /boot/firmware/overlays

.PHONY: help deps build install uninstall clean module overlay ros
help:
	@echo 'Targets: deps, build, install, uninstall, clean'
	@echo '  deps       install build/runtime dependencies (requires sudo)'
	@echo '  build      build kernel module and Device Tree overlay'
	@echo '  install    install module, overlay, scripts and systemd units (requires sudo)'
	@echo '  uninstall  stop services, remove installed files (requires sudo)'
	@echo '  clean      remove all generated build products and Python caches'

deps:
	./scripts/install_dependencies.sh

build: module overlay

module:
	$(MAKE) -C $(KDIR) M=$(CURDIR)/kernel modules

overlay:
	dtc -@ -I dts -O dtb -o kernel/rs_pulse.dtbo kernel/rs_pulse-overlay.dts

install: build
	sudo ./scripts/install.sh

uninstall:
	sudo ./scripts/uninstall.sh

ros:
	python3 -m compileall -q .

clean:
	@if [ -d "$(KDIR)" ]; then $(MAKE) -C "$(KDIR)" M="$(CURDIR)/kernel" clean; fi
	rm -f kernel/*.ko kernel/*.o kernel/*.mod kernel/*.mod.c kernel/*.mod.o kernel/Module.symvers kernel/modules.order kernel/.*.cmd kernel/*.dtbo
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find . -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete
	rm -rf build install log *.egg-info kernel/.tmp_versions
