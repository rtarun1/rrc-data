#!/usr/bin/env python3
"""Measure CLOCK_REALTIME, CLOCK_MONOTONIC and CLOCK_MONOTONIC_RAW rates.

This script only observes clocks. It does not set or adjust any clock.
Example: ./clock_rate_check.py --duration 60 --interval 1
"""
from __future__ import annotations
import argparse
import statistics
import time

CLOCKS = {
    "realtime": time.CLOCK_REALTIME,
    "monotonic": time.CLOCK_MONOTONIC,
    "raw": getattr(time, "CLOCK_MONOTONIC_RAW", None),
}


def sample() -> dict[str, int]:
    result = {}
    for name, clock_id in CLOCKS.items():
        if clock_id is not None:
            result[name] = time.clock_gettime_ns(clock_id)
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--duration", type=float, default=30.0, help="measurement duration in seconds")
    ap.add_argument("--interval", type=float, default=1.0, help="sample interval in seconds")
    args = ap.parse_args()
    if args.duration <= 0 or args.interval <= 0:
        ap.error("duration and interval must be positive")
    if CLOCKS["raw"] is None:
        ap.error("Python/platform does not expose CLOCK_MONOTONIC_RAW")

    first = sample()
    print("Start values (ns):")
    for name, value in first.items():
        print(f"  CLOCK_{name.upper():<12} {value}")
    print("\nSampling... do not use these results as a precision time reference.")
    samples = [first]
    end = time.monotonic() + args.duration
    while time.monotonic() < end:
        time.sleep(min(args.interval, max(0.0, end - time.monotonic())))
        samples.append(sample())
    last = samples[-1]
    elapsed = {name: last[name] - first[name] for name in first}
    print("\nElapsed clock time (s):")
    for name, delta in elapsed.items():
        print(f"  {name:>9}: {delta / 1e9:.9f}")
    print("\nEndpoint rate differences (ppm; positive means first clock advanced faster):")
    pairs = [("monotonic", "raw"), ("realtime", "monotonic"), ("realtime", "raw")]
    for a, b in pairs:
        ppm = ((elapsed[a] / elapsed[b]) - 1.0) * 1e6
        print(f"  {a:>9} vs {b:<9}: {ppm:+.3f} ppm")
    print("\nEndpoint offsets (ns; these are not expected to be zero):")
    for a, b in [("realtime", "monotonic"), ("monotonic", "raw")]:
        print(f"  {a} - {b}: {last[a] - last[b]} (start {first[a] - first[b]})")
    if len(samples) > 2:
        interval_ppm = []
        for s0, s1 in zip(samples, samples[1:]):
            da = s1["monotonic"] - s0["monotonic"]
            db = s1["raw"] - s0["raw"]
            if db:
                interval_ppm.append((da / db - 1.0) * 1e6)
        if interval_ppm:
            print(f"\nMONOTONIC vs RAW interval-rate variation: min={min(interval_ppm):+.3f} ppm, "
                  f"median={statistics.median(interval_ppm):+.3f} ppm, max={max(interval_ppm):+.3f} ppm")
    print("\nInterpretation:")
    print("  * REALTIME is wall-clock time and may jump when explicitly stepped.")
    print("  * MONOTONIC cannot go backwards, but its rate can be disciplined.")
    print("  * MONOTONIC_RAW tracks the raw hardware timekeeping rate and is not NTP-disciplined.")
    print("  * Their absolute readings are different by design. Compare elapsed rates, not raw values.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
