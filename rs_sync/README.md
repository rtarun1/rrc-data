# rs_sync

A ROS 2 package and host-side installer for the Raspberry Pi 5 timing setup used by the RRC data system:

- `ptp4l` on `eth0`, intended to make the Pi a PTP grandmaster.
- `phc2sys -s CLOCK_REALTIME -c /dev/ptp0 -w -m`, disciplining the Ethernet PHC from `CLOCK_REALTIME`.
- `rs_pulse`, an out-of-tree kernel module that schedules GPIO17 edges against absolute `CLOCK_REALTIME` deadlines.
- small, documented clock diagnostics which distinguish clock offsets from clock-rate differences.
- a host initialization script for PTP/PHC systemd services, plus a ROS 2 launch file that controls GPIO pulses through sysfs from the container.

## Important facts and limitations

1. **This is best-effort Linux timing, not hard real time.** A kernel hrtimer and a GPIO controller do not guarantee a particular physical edge error. Verify actual GPIO edges with a logic analyser or oscilloscope.
2. **GPIO17 is physical header pin 11.** Check that no other device/overlay owns it before enabling pulses.
3. `rs_pulse` uses the `openai,rs-pulse` Device Tree node to acquire GPIO17 through the kernel GPIO descriptor API. The overlay is `kernel/rs_pulse-overlay.dts`.
4. Raspberry Pi Ubuntu boot chains do not all apply `config.txt` overlays in the same way. The installer places `rs_pulse.dtbo` in `/boot/firmware/overlays/` and adds `dtoverlay=rs_pulse` to `/boot/firmware/config.txt`, but **do not assume this made the live tree change**. Reboot if appropriate, then check that the live tree contains `openai,rs-pulse` and that `/sys/bus/platform/devices/rs_pulse_device/` exists. The package deliberately reports a clear error if the device does not exist.
5. `count=0` means continuous pulses. The pulse start command sets width=1 ms and period=1 s; it starts the first edge about 2 s after arming. It does not restart a finite train, so there is no deliberate 60-second restart gap.
6. The pulse module is left loaded by `rs-pulse-stop`; it only cancels the train and drives the output low. The ROS launch file only controls the pulse train; it never unloads the module.
7. The existing working clock direction is preserved: system time is the source, `/dev/ptp0` is the sink. `systemd-timesyncd` is expected to discipline `CLOCK_REALTIME`; avoid running another competing wall-clock daemon.
8. The installer does not enable the PTP services at boot. `scripts/host-initialize.sh` starts them on the host before the devcontainer starts; it checks that the pulse sysfs device exists but does not load modules or change boot configuration.

## Layout

```text
rs_sync/
├── clock_diagnostics/       # read-only clock probes + one explicit recovery action
├── config/ptp4l.conf        # PTP grandmaster configuration
├── kernel/                  # rs_pulse module source and DT overlay source
├── launch/rs_sync.launch.py # container-side pulse lifecycle wrapper
├── scripts/                 # host setup + sysfs pulse control scripts
├── systemd/                 # ptp4l.service and phc2sys.service
├── Makefile
├── package.xml
└── setup.py
```

## Prerequisites

- Raspberry Pi 5 running the intended Ubuntu Raspberry Pi kernel.
- Kernel headers matching `uname -r` and `/lib/modules/$(uname -r)/build`.
- `linuxptp`, `device-tree-compiler`, compiler/build tools, `kmod`, Python 3.
- ROS 2 and `colcon` if using the launch package.
- Hardware timestamping support on `eth0`; check with `ethtool -T eth0`.
- `/dev/ptp0` exists and is the expected Ethernet PHC.

## Install and build

From the package root on the **Pi host**:

```bash
sudo ./scripts/install_dependencies.sh
make clean
make build
sudo ./scripts/install.sh
```

`install.sh` rebuilds the module against the currently running kernel, installs it under `/lib/modules/$(uname -r)/extra/`, runs `depmod`, installs the DT overlay and systemd units, and installs host command wrappers under `/usr/local/sbin/`. It does not start services or enable them at boot.

After installing the overlay, inspect the live device tree after a reboot if needed:

```bash
sudo grep -a -R 'openai,rs-pulse' /proc/device-tree 2>/dev/null || true
sudo rs-pulse-status
```

If the live node is absent, do not keep trying to start the pulse train: solve the boot/overlay application first. The installer does not claim that editing `config.txt` alone proves the overlay is active.

### ROS 2 build

Place this directory in a ROS 2 workspace's `src/` directory, then:

```bash
cd ~/ros2_ws
colcon build --packages-select rs_sync
source install/setup.bash
```

The kernel module and host services still must be installed on the host. Building a ROS package does not build/install a module into the running kernel automatically.

## Run and stop

### PTP and PHC services

```bash
sudo rs-sync-start
sudo rs-sync-stop

# Individual control
sudo systemctl start ptp4l.service
sudo systemctl start phc2sys.service
sudo systemctl stop phc2sys.service
sudo systemctl stop ptp4l.service

# Inspect
systemctl status ptp4l.service phc2sys.service
journalctl -u ptp4l.service -f
journalctl -u phc2sys.service -f
```

The `ptp4l.service` uses `/etc/rs_sync/ptp4l.conf`, with `eth0` and hardware timestamping. The `phc2sys.service` uses the project's known-working command:

```bash
/usr/sbin/phc2sys -s CLOCK_REALTIME -c /dev/ptp0 -w -m
```

If your current installation uses different options, edit `config/ptp4l.conf` or the unit before starting. Do not start a second copy of a daemon already launched manually.

### GPIO pulse train

On the host, the installed `rs-pulse-*` commands can be used. Inside the container, run the shared scripts directly:

```bash
sudo bash /home/ubuntu/rrc_data/src/rs_sync/scripts/rs-pulse-start.sh
sudo bash /home/ubuntu/rrc_data/src/rs_sync/scripts/rs-pulse-status.sh
sudo bash /home/ubuntu/rrc_data/src/rs_sync/scripts/rs-pulse-stop.sh
```

Start does not load the module: it requires the host-created sysfs device, sets a 1 ms pulse width, 1 s period, `count=0`, and arms a start 2 s in the future. Stop cancels the timer and drives GPIO17 low; the module remains loaded. Load/unload the module only on the host.

The sysfs interface is under `/sys/bus/platform/devices/rs_pulse_device/`: `target_ns`, `width_ns`, `period_ns`, `count`, `arm`, `cancel`, and `status`. `target_ns` is an absolute Unix timestamp in nanoseconds. A finite count can be used for testing; `count=0` means run until cancelled.

### Host initialization before the devcontainer

The devcontainer should not manage host systemd or kernel modules. Configure its `initializeCommand` to run this script on the Pi host before the container starts. For a workspace where `rs_sync` is at `${localWorkspaceFolder}/rs_sync`, use:

```json
"initializeCommand": "bash ${localWorkspaceFolder}/rs_sync/scripts/host-initialize.sh"
```

The script verifies that the host pulse device and both installed service units exist, then starts `ptp4l.service` followed by `phc2sys.service`. It intentionally does not load/unload the kernel module. Because `initializeCommand` is non-interactive, configure narrowly scoped passwordless sudo for the two `systemctl start` operations. The script itself runs unprivileged. Grant the two `systemctl start` rules to the **host account that runs `initializeCommand`** (for example, `anujv`), not merely the container user. Do not grant blanket passwordless sudo.

You can also run it manually on the host:

```bash
sudo bash scripts/host-initialize.sh
```

### GPIO pulse train from the container

The container can use the host-created sysfs device at `/sys/bus/platform/devices/rs_pulse_device`. These scripts do not call `modprobe` or `systemctl`:

```bash
sudo bash /home/ubuntu/rrc_data/src/rs_sync/scripts/rs-pulse-start.sh
sudo bash /home/ubuntu/rrc_data/src/rs_sync/scripts/rs-pulse-status.sh
sudo bash /home/ubuntu/rrc_data/src/rs_sync/scripts/rs-pulse-stop.sh
```

Start configures a 1 ms pulse width, 1 s period, `count=0` (continuous), and a first edge about 2 s after arming. Stop cancels the train and drives GPIO17 low; it does not unload the module. Use the actual path to your shared workspace if it differs.

### ROS 2 launch

After building and sourcing the package in the container, the launch file only controls the pulse train; the host initialization script owns PTP/PHC service startup.

```bash
ros2 launch rs_sync rs_sync.launch.py
# To leave GPIO untouched:
ros2 launch rs_sync rs_sync.launch.py enable_gpio_pulses:=false
```

The launch file calls the installed pulse scripts using `sudo -n`, so configure narrowly scoped noninteractive sudo rules for those exact script paths if launching as a non-root ROS user. It registers pulse cancellation on ROS launch shutdown.

## Clock diagnostics

See [`clock_diagnostics/README.md`](clock_diagnostics/README.md). The tools are deliberately separate:

```bash
python3 clock_diagnostics/clock_snapshot.py
python3 clock_diagnostics/clock_rate_check.py --duration 60 --interval 1
./clock_diagnostics/check_time_services.sh
sudo ./clock_diagnostics/restart_system_timesyncd.sh  # explicit recovery action only
```

Absolute values from `CLOCK_REALTIME`, `CLOCK_MONOTONIC`, and `CLOCK_MONOTONIC_RAW` are not supposed to match: they have different epochs/semantics. Compare elapsed rates over a measured interval. `MONOTONIC` and `MONOTONIC_RAW` cannot be directly set. The recovery script only restarts `systemd-timesyncd`; it does not modify either monotonic clock, and it can affect `CLOCK_REALTIME` and then the PHC because of this project's sync direction.

## Remove

```bash
sudo ./scripts/uninstall.sh
```

This stops services, cancels pulses, attempts to unload the module, removes installed service files/scripts/module/overlay, and reloads systemd. It deliberately does **not** remove packages, delete timestamped backups, or silently edit `/boot/firmware/config.txt`; remove the `dtoverlay=rs_pulse` line manually if it was added by this package.

`make clean` only removes generated build outputs in the source tree. It does not uninstall anything from the host. Use `sudo ./scripts/uninstall.sh` for removal.

## Command matrix

“Root?” means run with `sudo`/as root. Host clock services, kernel modules, and DT overlays are managed on the Pi host. The container can control the already-created pulse device through its visible sysfs interface.

| Command / script / operation | Root / sudo? | Docker or host? | Category |
|---|---:|---|---|
| `./scripts/install_dependencies.sh` | Yes | Host | installation |
| `make deps` | Yes (script calls apt; run `sudo make deps` or invoke script directly) | Host | installation |
| `make build` | No (unless permissions require it) | Host, matching kernel headers | build |
| `make module` | No (unless permissions require it) | Host, matching kernel headers | build |
| `make overlay` | No | Host or build environment with `dtc` | build |
| `make clean` | No | Either | build |
| `sudo ./scripts/install.sh` | Yes | Outside Docker (Pi host) | installation |
| `make install` | Yes (recipe invokes sudo) | Host | installation |
| `sudo ./scripts/uninstall.sh` | Yes | Outside Docker (Pi host) | remove |
| `make uninstall` | Yes (recipe invokes sudo) | Host | remove |
| `make ros` | No | Either | build |
| `sudo rs-sync-start` | Yes | Host | run |
| `sudo rs-sync-stop` | Yes | Host | run |
| `bash scripts/host-initialize.sh` | No (uses narrow `sudo -n` rules for service starts) | Host, before container startup | run |
| `sudo systemctl start ptp4l.service` | Yes | Host | run |
| `sudo systemctl stop ptp4l.service` | Yes | Host | run |
| `sudo systemctl start phc2sys.service` | Yes | Host | run |
| `sudo systemctl stop phc2sys.service` | Yes | Host | run |
| `systemctl status ptp4l.service phc2sys.service` | No for status on typical installs | Host | run |
| `journalctl -u ptp4l.service -f` | Usually no | Host | run |
| `journalctl -u phc2sys.service -f` | Usually no | Host | run |
| `sudo bash scripts/rs-pulse-start.sh` | Yes | Container or host, existing sysfs device required | run |
| `sudo bash scripts/rs-pulse-stop.sh` | Yes | Container or host, existing sysfs device required | run |
| `bash scripts/rs-pulse-status.sh` | No for read-only status | Container or host, existing sysfs device required | run |
| `sudo modprobe rs_pulse` / `sudo modprobe -r rs_pulse` | Yes | Host only | run |
| `ros2 launch rs_sync rs_sync.launch.py` | No; launch needs narrow noninteractive sudo rules for pulse scripts | Container ROS 2 environment | run |
| `python3 clock_diagnostics/clock_snapshot.py` | No | Prefer host | run |
| `python3 clock_diagnostics/clock_rate_check.py --duration 60 --interval 1` | No | Prefer host | run |
| `./clock_diagnostics/check_time_services.sh` | No (some status details may be restricted) | Host | run |
| `sudo ./clock_diagnostics/restart_system_timesyncd.sh` | Yes | Host | run |
| `sudo visudo -f /etc/sudoers.d/rs_sync` | Yes | Host | installation |
| `colcon build --packages-select rs_sync` | No | ROS 2 workspace; host recommended | build |
| `source install/setup.bash` | No | ROS 2 shell | run |
