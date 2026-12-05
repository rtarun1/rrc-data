#!/usr/bin/env python3
"""Print a single, bracketed snapshot of Linux clock readings; read-only."""
import time

CLOCKS = [
    ("CLOCK_REALTIME", time.CLOCK_REALTIME),
    ("CLOCK_MONOTONIC", time.CLOCK_MONOTONIC),
    ("CLOCK_MONOTONIC_RAW", getattr(time, "CLOCK_MONOTONIC_RAW", None)),
]

# Bracket each read with monotonic reads to show the approximate sampling window.
for name, clock_id in CLOCKS:
    if clock_id is None:
        print(f"{name}: unavailable")
        continue
    before = time.monotonic_ns()
    value = time.clock_gettime_ns(clock_id)
    after = time.monotonic_ns()
    print(f"{name}: {value} ns; sampled within [{before}, {after}] monotonic ns; "
          f"window={after-before} ns")

if getattr(time, "CLOCK_MONOTONIC_RAW", None) is not None:
    real = time.clock_gettime_ns(time.CLOCK_REALTIME)
    mono = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    raw = time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)
    print(f"REALTIME - MONOTONIC: {real-mono} ns (normal: wall-clock epoch offset)")
    print(f"MONOTONIC - RAW: {mono-raw} ns (boot-relative offset; changes as rates differ)")
