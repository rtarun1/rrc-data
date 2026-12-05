# `rs_sync`: Project History, Design Rationale, Current State, and Further Reading

**Document purpose:** preserve the engineering reasoning behind this project, not just the commands needed to operate it. It explains the target, the alternatives considered, what observations motivated the current approach, what the current software actually does, what remains unproven, and where to read more.

**Status date:** 4 December 2026  
**Target platform:** Raspberry Pi 5, Ubuntu for Raspberry Pi, Linux kernel in the `6.8.0-1068-raspi` family (confirm the actual running version with `uname -r`)  
**Package:** `rs_sync`

> **Important status label:** this is a design and implementation record, not a claim that the entire system has been validated on the physical target. The source/package was statically checked, but the kernel module was not compiled against the target Pi's headers in the packaging environment, and GPIO timing has not yet been measured with an oscilloscope or logic analyser. Treat the pulse timing as experimental until those tests are done.

## 1. What we set out to do

The broad goal is to make a physical digital edge on the Raspberry Pi 5 correspond to a defined point on the time scale used by the PTP setup. In the longer-running robotics/data-collection context, that edge can serve as a timing reference for another controller or data acquisition system. A downstream microcontroller can capture the reference and generate a faster or more regular signal locally if needed.

The constraints that shaped the work were:

- **The edge must be tied to a clock, not merely generated at an approximate rate.** A pulse that repeats every second but starts at an arbitrary phase is not equivalent to a pulse aligned to an absolute timestamp or PTP-time grid.
- **The time reference must be inspectable and controllable.** Linux exposes multiple clock domains, including `CLOCK_REALTIME`, monotonic clocks, and a PTP Hardware Clock (PHC) through `/dev/ptpN` when the network driver provides one.
- **The physical output must be available on a GPIO.** The selected pin in the package is GPIO17, physical header pin 11. It must not conflict with another peripheral or overlay.
- **Avoid commandeering UART or I²C pins.** The GPIO choice should leave those interfaces available.
- **Avoid deliberate gaps in a pulse train.** A continuously requested train should be managed by one persistent kernel timer, rather than a shell loop that repeatedly launches a process and introduces gaps.
- **Measure the physical result.** Low software-reported clock offset is not proof of low GPIO-edge jitter. The final timing claim must be established at the electrical output under representative system load.

A phase-accuracy target on the order of ±100 µs was discussed for the application. That is a target to test, not a performance guarantee provided by Linux or by this implementation.

## 2. The key distinction: synchronizing clocks versus generating edges

There are two different engineering problems here.

1. **Clock synchronization:** make two clocks agree in phase and/or rate, for example by using `phc2sys` to discipline a PHC from the system clock, or vice versa.
2. **Edge generation:** make a voltage transition happen at a requested instant on a physical pin.

Success at the first does not imply success at the second. Even if two clocks differ by only hundreds of nanoseconds according to a clock-comparison utility, a userspace thread or a kernel timer can still be delayed by interrupts, scheduling, locking, GPIO-controller latency, or other activity. The actual edge is the quantity that matters to a connected device.

The design therefore separates the timebase from the pulse mechanism and treats electrical measurement as a required validation step.

## 3. How we got here

### 3.1 Establishing the PTP/PHC setup

The Raspberry Pi's Ethernet interface is `eth0`. Linux exposes its PTP Hardware Clock as `/dev/ptp0`; the driver/device observed on this machine was `macb` / `gem-ptp-timer`. This is the Ethernet controller's PHC, not a generic alias for every clock in the system.

The working clock-service arrangement developed during the investigation was:

- `ptp4l` runs on `eth0`, configured for hardware timestamping and intended to make the Pi the PTP master/grandmaster.
- `systemd-timesyncd` disciplines Linux `CLOCK_REALTIME` from the system's configured time source.
- `phc2sys -s CLOCK_REALTIME -c /dev/ptp0 -w -m` uses `CLOCK_REALTIME` as its **source** and `/dev/ptp0` as its **sink**, thereby adjusting the Ethernet PHC to follow the system clock.

The source/sink direction is important. In `phc2sys`, `-s` means source and `-c` means sink. The command above is not the common client configuration that copies a network-synchronized PHC into the system clock; it is the reverse direction. This was retained because it matched the working setup being explored.

During a roughly two-hour observation, the reported `phc2sys` offsets settled into the few-hundred-nanosecond range, with a reported mean around 218 ns in the sampled final portion. Frequency correction was around -69 ppm in that run. These figures show that the servo was actively tracking the two clocks under that test; they do **not** establish absolute accuracy to UTC, correctness of the overall PTP timescale, or GPIO edge accuracy.

### 3.2 Exploring which Linux clocks can be used

We distinguished the main Linux clock IDs:

| Clock | Meaning | Relevant caveat |
|---|---|---|
| `CLOCK_REALTIME` | Wall-clock time, conventionally Unix time | Can be stepped and rate-adjusted by time services. Absolute timers based on it need care if the clock jumps. |
| `CLOCK_MONOTONIC` | Monotonic time since an unspecified origin | Does not jump backwards when wall time changes, but its rate can be disciplined. It is not Unix epoch time. |
| `CLOCK_MONOTONIC_RAW` | Raw hardware-based timekeeping clock | Not disciplined by NTP-style adjustments; useful for observing raw rate differences, not for directly scheduling Unix timestamps. |
| `/dev/ptp0` | A PHC exposed by the Ethernet driver | It is a device clock, not automatically the same as any Linux `clockid_t`; access depends on driver and kernel support. |

A clock's absolute reading and its elapsed rate are different questions. `CLOCK_REALTIME`, `CLOCK_MONOTONIC`, and `CLOCK_MONOTONIC_RAW` have different epochs/semantics, so their raw absolute values should not be expected to match. Comparing the elapsed time over a common interval is useful for estimating relative rate error.

Early diagnostics showed that the monotonic clocks and PHC could have appreciable relative frequency differences before the servo settled. For example, one 60-second comparison showed `CLOCK_MONOTONIC` and `CLOCK_REALTIME` advancing about 136.8 ppm less than `CLOCK_MONOTONIC_RAW`; another 30-second observation found the PHC roughly 91 ppm slower than `CLOCK_MONOTONIC`. These are observations from particular runs, not stable hardware specifications. They motivated keeping clock-rate diagnostics in the package.

We also established that `CLOCK_MONOTONIC` and `CLOCK_MONOTONIC_RAW` are not clocks to “set” directly as if they were wall time. Their semantics differ, and the supported correction path is through the relevant timekeeping/servo mechanisms, not an arbitrary direct set operation.

### 3.3 Investigating a hardware-timed output

The ideal solution would be a hardware output-compare/PPS channel driven directly by a clock whose relation to PTP time is known. That can eliminate most CPU scheduling jitter from the edge-generation path.

We investigated whether the Pi 5's Ethernet PHC offered a directly usable periodic output channel. The observed PHC capability report did not expose a usable hardware periodic-output channel/pin for this purpose. That removed the obvious “program the PHC to toggle a pin” path from the practical options available through the current driver interface.

The Pi 5 also has an RP1 I/O controller between the main Broadcom SoC and many external GPIO functions. We considered whether to reach deeper into the RP1/SoC hardware for a hardware-generated edge. That approach was judged too invasive and insufficiently supported for the current iteration: direct register-level access would depend on undocumented or platform-specific details and could conflict with the kernel's ownership of the GPIO controller. The project therefore moved back to the normal Linux GPIO framework instead of attempting to bypass it.

This is a practical engineering decision, not proof that no possible RP1 or SoC hardware-timing route exists. It means we chose not to build the current package around an unsupported direct-register technique.

### 3.4 Considering userspace pulse generation

A userspace program can request absolute deadlines using a clock and a high-resolution sleep, then toggle a GPIO through the normal GPIO interface. This is useful as a prototype and was considered as a route to a 1-PPS reference. It also has a clear limitation: userspace must be scheduled, wake up, execute, and issue the GPIO operation. Real-time scheduling policies and memory locking can reduce some sources of latency but do not turn ordinary Linux userspace into a hard real-time GPIO engine.

The project requirement evolved toward a continuously managed pulse train without deliberate gaps and with timing logic close to the kernel. A kernel module using a high-resolution timer was selected as the next experiment. This keeps the timer alive between edges and avoids a userspace loop being responsible for every transition.

### 3.5 Why a kernel module, and why not direct RP1 access

The current module uses the kernel's standard GPIO descriptor API and hrtimer API. It does **not** poke RP1 registers directly and does not claim to be a hardware output-compare unit. It asks the kernel to set the GPIO when the hrtimer callback runs.

That is a compromise:

- better control over timer scheduling than a shell loop or a repeatedly launched userspace process;
- one persistent timer for a pulse train;
- absolute-time scheduling logic, with missed periods skipped arithmetically rather than replayed in a burst;
- still subject to interrupt latency, callback latency, GPIO-controller behaviour, and system load;
- no guarantee of a fixed maximum physical-edge error without measurement and possibly a different hardware design.

## 4. What we tried and what each attempt taught us

This list records the major approaches, not every command typed during debugging.

### A. Inspect the PHC and Linux clock capabilities

**Attempt:** inspect `/dev/ptp0`, the Ethernet driver's PTP support, `ptp4l`/`phc2sys` capabilities, and Linux clock IDs.

**Lesson:** a PHC can be synchronized and read without exposing a physical periodic-output function. Clock synchronization and GPIO output are separate capabilities. The clock chosen for scheduling must also be chosen deliberately; a timestamp expressed in Unix nanoseconds cannot simply be interpreted as an arbitrary monotonic-clock timestamp.

### B. Use the existing `ptp4l` and `phc2sys` services

**Attempt:** keep PTP service on `eth0`, and discipline `/dev/ptp0` from `CLOCK_REALTIME` using `phc2sys`.

**Lesson:** the source/sink direction is encoded in `-s` and `-c`, and changing it changes which clock is corrected. `-w` waits for the PTP daemon to reach a relevant state and obtains the required offset information; it is not a general promise that all clocks in the machine become interchangeable. The measured low offset was encouraging but needed to be kept distinct from edge jitter.

### C. Explore Linux clock choices for scheduling

**Attempt:** compare `CLOCK_REALTIME`, `CLOCK_MONOTONIC`, `CLOCK_MONOTONIC_RAW`, and the PHC.

**Lesson:** a clock that is convenient for elapsed intervals may not be the right clock for an absolute timestamp tied to Unix/PTP time. `CLOCK_REALTIME` provides the Unix-time-like epoch needed by the current interface, but can jump. The module therefore has to be understood as a best-effort scheduler against that wall-clock domain, not as a timer immune to wall-clock corrections.

### D. Consider a userspace GPIO timer

**Attempt:** use an absolute deadline and a GPIO toggle from userspace, with real-time scheduling/locking as potential mitigations.

**Lesson:** this is easy to prototype and useful for comparison, but its worst-case latency is affected by scheduling and process execution. It is not a substitute for a hardware-timed output if strict, bounded edge placement is mandatory.

### E. Investigate direct Pi 5/RP1 access

**Attempt:** consider bypassing the normal GPIO framework and manipulating the RP1 or main SoC hardware more directly.

**Lesson:** direct access creates platform-specific maintenance and ownership risks. We chose the standard kernel GPIO API for the current iteration. No claim is made that direct access is physically impossible; it was rejected as the maintainable path for this package.

### F. Prototype the `rs_pulse` kernel module and overlay

**Attempt:** register a platform driver with a Device Tree node, acquire GPIO17 using the GPIO descriptor API, and use an hrtimer to schedule rising/falling edges.

**Lesson:** a driver needs a real platform device to bind to. Having a `.ko` file is not enough if the Device Tree node/overlay was not applied. On this Ubuntu Pi installation, the `dtoverlay` utility reported no matching platform / no overlays loaded at one point, and inspection of the live device tree did not clearly show the expected node. Later, manually inserting the module succeeded and the log reported `rs_pulse_device: ready`. Those observations were contradictory enough that overlay application must be rechecked on the actual booted system rather than inferred from the presence of the `.dtbo` or an old log line.

### G. Inspect pulse-train behaviour and avoid a restart gap

**Attempt:** define a finite pulse count and a period, then reconsider how continuous operation should work.

**Lesson:** restarting a finite train from a shell loop can introduce a gap. The package uses `count=0` to mean continuous operation; a single arm operation starts a train, and cancellation stops it. The timer advances from absolute scheduled deadlines. If execution misses one or more slots, the code skips those slots rather than trying to emit a burst of late pulses.

### H. Package the setup for repeatable operation

**Attempt:** assemble a package with service files, scripts, a ROS 2 launch file, dependency installation, diagnostics, uninstall support, and documentation.

**Lesson:** the kernel module, Device Tree overlay, PTP services, ROS launch environment, and Linux clock diagnostics have different privilege and deployment boundaries. In particular, installing a kernel module or changing `/boot/firmware/config.txt` must be done on the Pi host. Building a ROS package in a container does not install a module into the host kernel, and a container's clocks/GPIO view may not reflect the host's actual state.

## 5. What the current package contains

The `rs_sync` directory is the current packaged implementation.

| Path | Role |
|---|---|
| `kernel/rs_pulse.c` | Out-of-tree platform driver; hrtimer-driven GPIO pulse train. |
| `kernel/rs_pulse-overlay.dts` | Device Tree overlay source that describes the `rs_pulse_device` and maps it to GPIO17. |
| `kernel/Makefile`, `kernel/Kbuild` | Build integration for the module. |
| `config/ptp4l.conf` | PTP configuration intended for `eth0` as master-only. |
| `systemd/ptp4l.service` | Service unit for `ptp4l`. |
| `systemd/phc2sys.service` | Service unit for `phc2sys` with `CLOCK_REALTIME` as source and `/dev/ptp0` as sink. |
| `scripts/install_dependencies.sh` | Installs required build/runtime packages and checks for matching kernel headers. |
| `scripts/install.sh`, `scripts/uninstall.sh` | Host-side installation and removal. |
| `scripts/rs-pulse-*.sh` | Start, stop, and inspect the GPIO pulse train. |
| `scripts/rs-sync-*.sh` | Start/stop clock services. |
| `scripts/rs-sync-launch-*.sh` | Validated host helpers called by the ROS launch file. |
| `launch/rs_sync.launch.py` | ROS 2 launch orchestration with per-step enable arguments. |
| `clock_diagnostics/` | Clock snapshots, rate comparisons, service checks, and one explicit time-service recovery helper. |
| `README.md` | Operational instructions and command matrix. |

## 6. How the current implementation works

### 6.1 Clock-service layer

The intended chain is:

```text
systemd-timesyncd
       |
       v
CLOCK_REALTIME  --phc2sys-->  /dev/ptp0 (Ethernet PHC)
                                  |
                                  v
                              ptp4l on eth0
                         advertises PTP as master
```

The arrows above show the package's configured correction direction from `CLOCK_REALTIME` into the PHC. `ptp4l` uses the interface's PHC for hardware timestamping in hardware-timestamping mode. Exact PTP time-scale and UTC-offset handling is important: the LinuxPTP documentation explains that in hardware timestamping mode, the PHC is associated with PTP time scale while the system clock commonly follows UTC, and `phc2sys` manages the offset between them. Do not assume the two clock readings must be numerically identical.

The service unit is a reproducible starting point, not proof that the Pi is currently acting as a correct grandmaster. Verify the live port state, clock status, time scale, and network topology before relying on it in an experiment. Do not run duplicate manual and systemd instances of `ptp4l` or `phc2sys` at the same time.

### 6.2 Device Tree and GPIO ownership

The module's platform driver binds to a Device Tree node with compatible string `openai,rs-pulse`. The overlay declares `pulse-gpios` using GPIO17. The driver asks the kernel GPIO subsystem for a descriptor named `pulse`, initially configured low. It rejects a GPIO controller that may sleep, because the timer callback must not invoke a sleeping GPIO operation.

This means the overlay must actually be present in the live device tree, and the platform device must exist, before the module can bind. The overlay source, compiled `.dtbo`, boot configuration line, and live Device Tree are four different things:

1. `kernel/rs_pulse-overlay.dts` is source text.
2. `rs_pulse.dtbo` is the compiled overlay blob.
3. `dtoverlay=rs_pulse` is a boot configuration request.
4. `/proc/device-tree` and `/sys/bus/platform/devices/rs_pulse_device/` indicate what the running system actually instantiated.

Only the last item confirms the running system's device state. Bootloader and OS integration can differ, so inspect rather than assume.

### 6.3 Pulse timing logic

The module exposes sysfs attributes under:

```text
/sys/bus/platform/devices/rs_pulse_device/
```

| Attribute | Purpose |
|---|---|
| `target_ns` | Absolute target time in Unix nanoseconds for the first rising edge. |
| `width_ns` | Requested high duration. |
| `period_ns` | Interval between scheduled rising edges. |
| `count` | Number of pulses; `0` means continuous operation. |
| `arm` | Arm the configured train. |
| `cancel` | Cancel the train and drive the output low. |
| `status` | Read the current state. |

The module schedules against `CLOCK_REALTIME` using an absolute high-resolution timer. The first rising edge is targeted at `target_ns`; later rising edges follow the grid `target_ns + n * period_ns`. The falling edge is requested after the configured width from the actual rising callback. Because the callback itself may run late, pulse width and edge phase are requested values, not guaranteed electrical measurements.

When a period is missed, the implementation advances to a future slot arithmetically. It does not emit every missed edge back-to-back. This is deliberate: a late burst would be misleading and could be harmful to downstream hardware.

The start script chooses a 1 ms width, a 1 s period, `count=0`, and a first target approximately two seconds in the future. The stop script cancels the timer and drives GPIO17 low; it does not need to unload the module. Keeping module loading separate from pulse start/stop makes repeated starts easier to manage and avoids a module unload/reload cycle every time.

### 6.4 ROS 2 integration

The launch file can independently enable or disable:

- `enable_ptp4l`
- `enable_phc2sys`
- `enable_kernel_module`
- `enable_gpio_pulses`

The launch logic enforces dependencies: pulse generation requires the module, and PHC synchronization requires `ptp4l`. Host operations are performed through small wrapper scripts using noninteractive `sudo -n`. This requires narrow, reviewed sudoers rules; it should not be replaced with blanket passwordless root access. The launch file is an orchestrator, not a substitute for validating each underlying host component.

### 6.5 Clock diagnostics and recovery

The diagnostics have intentionally different jobs:

- `clock_snapshot.py` samples clock readings once. It is a snapshot, not a synchronization test.
- `clock_rate_check.py` compares elapsed time over an interval to estimate relative rate differences in ppm. Run it more than once and under realistic load before drawing conclusions.
- `check_time_services.sh` reports relevant time-service and PHC status.
- `restart_system_timesyncd.sh` is an explicit recovery action that restarts `systemd-timesyncd`; it is not a general-purpose clock repair command.

Restarting the wall-clock service can change `CLOCK_REALTIME`, which can then affect the PHC because of the configured `phc2sys` direction. It cannot directly set `CLOCK_MONOTONIC` or `CLOCK_MONOTONIC_RAW`.

## 7. What is currently known, and what is not

### Known from the investigation

- The Pi exposed `/dev/ptp0` through the Ethernet PHC driver.
- `ptp4l` and `phc2sys` ran, and a long sample showed their reported offset settling to hundreds of nanoseconds.
- The `rs_pulse` module could at least be manually inserted in one test, and the kernel log reported the platform device as ready.
- The boot overlay path was not consistently confirmed: the overlay utility/live-tree checks and the successful manual module insertion did not give a sufficiently consistent picture to conclude that the overlay was applied correctly on every boot.
- A PHC hardware periodic-output facility usable for the desired pin was not identified in the capability inspection performed.
- The package includes static checks for shell syntax, Python syntax, XML, and archive integrity.

### Not yet established

- That the module compiles cleanly against the exact target kernel headers on the Pi.
- That the boot overlay is loaded on the current system and recreates the platform device after reboot.
- That GPIO17 is free of conflicts and is electrically connected as expected.
- The distribution of rising-edge phase error, pulse width error, and jitter on the physical pin.
- Worst-case behaviour under CPU load, ROS 2, Livox traffic, storage I/O, network traffic, and clock adjustments.
- That the Pi is a correct and stable PTP grandmaster for every intended network topology.
- That the application-level ±100 µs target is met.

These are test items, not minor formalities. The package should be treated as an experimental implementation until they are closed.

## 8. Recommended validation plan

1. **Record the environment.** Save `uname -a`, `/etc/os-release`, `ptp4l -v`, `phc2sys -v`, `ethtool -T eth0`, `ls -l /dev/ptp*`, and the exact kernel header package/version.
2. **Build on the target kernel.** Confirm `/lib/modules/$(uname -r)/build` exists and compile the module on the Pi host (or in a deliberately configured build environment with matching headers and architecture).
3. **Validate the live Device Tree.** After reboot, verify the `openai,rs-pulse` compatible node and `/sys/bus/platform/devices/rs_pulse_device/`. Do not infer this from the file being present under `/boot/firmware/overlays/`.
4. **Validate clock topology.** Confirm only one intended instance of each daemon is running. Inspect the `ptp4l` port state, PHC device, service logs, and the intended source/sink direction in `phc2sys`.
5. **Test a finite pulse train first.** Use a small finite count and a conservative period; verify idle-low, rising edge, falling edge, cancellation, re-arming, and unload behaviour.
6. **Measure electrically.** Connect GPIO17 to a logic analyser or oscilloscope with a common ground. Record the edge timestamps against an independent reference if the target is phase accuracy, not just pulse frequency. Use appropriate voltage levels and do not connect incompatible I/O levels.
7. **Measure under realistic load.** Repeat with the actual ROS 2/Livox/data-recording workload. Capture distributions and extremes, not only a mean.
8. **Test wall-clock adjustments.** Carefully test what happens when `CLOCK_REALTIME` is stepped or slewed, because the current timer domain is `CLOCK_REALTIME`. Do this outside critical data collection.
9. **Only then decide whether the kernel approach is adequate.** If measured worst-case error violates the requirement, move to an MCU timer driven by a captured reference, a supported hardware output-compare/PPS source, or a different timing device. Do not try to fix a hardware limitation by interpreting low average offset as a worst-case guarantee.

## 9. Further reading and source references

The links below are primary or near-primary documentation relevant to the decisions above. They explain APIs and expected behaviour; they do not certify the particular package or its timing performance.

### LinuxPTP: PTP daemon and clock synchronization

1. **LinuxPTP `phc2sys` documentation** — source/sink semantics, `-w`, `-s`, `-c`, servo behaviour, and PTP-versus-UTC time-scale notes. This is the most directly relevant reference for interpreting the configured command.  
   https://www.linuxptp.org/documentation/phc2sys/
2. **LinuxPTP `ptp4l` documentation** — PTP port roles, timestamping modes, configuration parameters, and the daemon's interaction with the PHC.  
   https://www.linuxptp.org/documentation/ptp4l/
3. **LinuxPTP project source and manuals** — upstream project and man pages; useful when a distribution's installed version differs from the online manual.  
   https://github.com/richardcochran/linuxptp
4. **Debian `phc2sys(8)` manual** — another readable rendering of the LinuxPTP manual. Check the version because options and defaults can vary by release.  
   https://manpages.debian.org/testing/linuxptp/phc2sys.8.en.html

### Linux clock APIs and PTP hardware clocks

5. **`clock_gettime(2)` / Linux manual page** — semantics of `CLOCK_REALTIME`, `CLOCK_MONOTONIC`, `CLOCK_MONOTONIC_RAW`, and related clock IDs.  
   https://www.man7.org/linux/man-pages/man3/clock_gettime.3.html
6. **Linux kernel PTP clock infrastructure documentation** — how PHC drivers register clocks and how userspace accesses the PTP clock API.  
   https://docs.kernel.org/driver-api/ptp.html
7. **Linux kernel high-resolution timers documentation** — timer interfaces and the distinction between high-resolution timer expiry and a guaranteed physical output edge.  
   https://docs.kernel.org/timers/hrtimers.html
8. **Linux kernel GPIO consumer documentation** — descriptor-based GPIO access, which is the API used by the module rather than direct controller-register access.  
   https://docs.kernel.org/driver-api/gpio/consumer.html
9. **Linux kernel GPIO driver documentation** — GPIO controller and subsystem model, helpful for understanding why controller capabilities and whether operations can sleep matter.  
   https://docs.kernel.org/driver-api/gpio/driver.html
10. **Linux kernel Device Tree overlay notes** — general background on Device Tree overlays and their use. The exact boot-time overlay mechanism is platform/boot-chain dependent.  
    https://docs.kernel.org/devicetree/overlay-notes.html

### Raspberry Pi boot configuration and hardware

11. **Raspberry Pi `config.txt` documentation** — what `config.txt` does, when changes take effect, and the overlay configuration syntax. The Ubuntu Raspberry Pi boot chain can differ from Raspberry Pi OS, so verify the live Device Tree on the target.  
    https://www.raspberrypi.com/documentation/computers/config_txt.html
12. **Raspberry Pi 5 documentation** — platform-level reference for Pi 5 hardware and its I/O architecture. It is background reading, not a substitute for a supported kernel driver API.  
    https://www.raspberrypi.com/documentation/computers/raspberry-pi.html

### Practical test tools

13. **`ethtool(8)` documentation** — inspect Ethernet timestamping capabilities (`ethtool -T eth0`) and distinguish hardware timestamp support from other PTP features.  
    https://man7.org/linux/man-pages/man8/ethtool.8.html
14. **Linux kernel timekeeping documentation** — broader context for kernel timekeeping and clock sources.  
    https://docs.kernel.org/timers/timekeeping.html

### How to use these sources

- Use LinuxPTP documentation to verify daemon options and clock direction.
- Use the kernel PTP documentation to understand `/dev/ptp0` and the PHC interface.
- Use the clock API manual to understand what the selected timer clock means.
- Use hrtimer and GPIO documentation to understand the implementation's limits and API constraints.
- Use Raspberry Pi boot documentation to understand why a `config.txt` line alone is not proof that an overlay is active.
- Use an oscilloscope or logic analyser for the final timing claim. No documentation page can substitute for measuring the physical pin on the actual system.

## 10. Terminology quick reference

- **PTP:** Precision Time Protocol, commonly IEEE 1588.
- **Grandmaster/master:** the clock that distributes time to other PTP participants in the domain. Whether a device is actually selected as grandmaster depends on protocol state and configuration.
- **PHC:** PTP Hardware Clock, commonly exposed as `/dev/ptp0` by a capable NIC/driver.
- **`ptp4l`:** LinuxPTP daemon that implements PTP protocol operation on network interfaces.
- **`phc2sys`:** LinuxPTP utility that synchronizes one clock to another; `-s` is source and `-c` is sink.
- **Hrtimer:** Linux high-resolution timer facility. A callback expiry is not the same thing as a hardware output-compare event.
- **GPIO descriptor API:** kernel's standard API for consumers to request and operate GPIO lines.
- **Device Tree overlay:** a description intended to add/change devices in the live hardware description. A compiled overlay file existing on disk does not prove it was applied.
- **Phase error:** the time difference between the actual edge and its intended timestamp.
- **Jitter:** variation in edge timing from event to event; report a distribution and extremes, not only the average.
- **ppm / ppb:** parts per million / parts per billion, units commonly used for relative frequency error.

---

*This file describes the reasoning and current state as understood on 4 December 2026. Update it when hardware measurements, kernel-build results, or changes to the clock topology establish new facts.*
