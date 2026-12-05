# Clock diagnostics (read-only by default)

These tools are intentionally small and each performs one action. Run them on the Raspberry Pi host, not inside a normal Docker container: container clock namespaces and permissions can make observations misleading, and time-setting/service operations affect the host.

## Important clock semantics

- `CLOCK_REALTIME` is Unix wall-clock time. It can be stepped and its rate can be disciplined. In this setup `systemd-timesyncd` disciplines it, then `phc2sys -s CLOCK_REALTIME -c /dev/ptp0 -w -m` disciplines the Ethernet PHC from it.
- `CLOCK_MONOTONIC` is boot-relative and must not go backwards. Its rate can be adjusted by kernel time discipline.
- `CLOCK_MONOTONIC_RAW` is boot-relative and exposes the raw timekeeping rate without NTP frequency discipline.
- The absolute readings of these clocks are **not supposed to be equal**. Their origins differ. A constant `REALTIME - MONOTONIC` is normal; a changing `MONOTONIC - RAW` can reflect frequency discipline. Do not try to “align” MONOTONIC or MONOTONIC_RAW by calling `date`, `timedatectl set-time`, or `clock_settime`.

## Commands

### 1. Snapshot only

```bash
python3 clock_snapshot.py
```

Prints each clock once and reports the offsets. No changes are made.

### 2. Measure rate differences only

```bash
python3 clock_rate_check.py --duration 60 --interval 1
```

Measures elapsed time on each clock and reports endpoint rate differences in ppm. Use longer runs (e.g. 60–300 seconds) for a more stable estimate. The script is observational; it does not fix anything.

### 3. Inspect services only

```bash
./check_time_services.sh
```

Shows `systemd-timesyncd`, `chrony`, `ptp4l`, and `phc2sys` status, `timedatectl`, optional `adjtimex` output, and PTP device nodes. It does not start, stop, or restart services.

### 4. One explicit recovery action: restart systemd-timesyncd

```bash
sudo ./restart_system_timesyncd.sh
```

This restarts only `systemd-timesyncd`, then displays its status. Use it only if the diagnostic evidence suggests the REALTIME sync service itself is stuck. It may affect `CLOCK_REALTIME`; because `phc2sys` follows REALTIME in this project, it can subsequently affect `/dev/ptp0`. It does not modify MONOTONIC or MONOTONIC_RAW. It is not a universal fix and should not be run reflexively while collecting timing data.

## What to do with a suspected mismatch

1. Run the snapshot and rate test; save the output.
2. Run `check_time_services.sh` and check whether the expected time service is active and `timedatectl` reports synchronized.
3. If only `MONOTONIC - RAW` rate differs, that is not by itself a fault; quantify it over a longer interval and inspect `adjtimex`/time-service state.
4. If REALTIME is unsynchronized, investigate its configured time source. Restarting `systemd-timesyncd` is a deliberate, separate recovery step—not part of the read-only diagnostics.
5. Do not run two competing wall-clock daemons (e.g. chrony and systemd-timesyncd) simultaneously.

These tools do not certify nanosecond GPIO edge accuracy. Use an oscilloscope or logic analyser for the physical pulse output.
