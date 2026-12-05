
#!/usr/bin/env python3
import ctypes
import subprocess
import time

import rclpy
from rclpy.node import Node
from rclpy.clock import ClockType

PHC_DEVICE = "/dev/ptp0"

# Linux clock IDs
CLOCK_REALTIME = 0
CLOCK_MONOTONIC = 1

libc = ctypes.CDLL("libc.so.6", use_errno=True)


class Timespec(ctypes.Structure):
    _fields_ = [
        ("tv_sec", ctypes.c_long),
        ("tv_nsec", ctypes.c_long),
    ]


def read_clock(clock_id):
    ts = Timespec()
    if libc.clock_gettime(clock_id, ctypes.byref(ts)) != 0:
        errno = ctypes.get_errno()
        raise OSError(errno, "clock_gettime failed")
    return ts.tv_sec * 1_000_000_000 + ts.tv_nsec


def read_phc():
    # Read PHC using the Linux PTP character-device ioctl interface.
    # PTPCLOCK_GETTIME is ioctl command 0x80103D0B.
    ts = Timespec()
    import fcntl
    with open(PHC_DEVICE, "rb", buffering=0) as dev:
        fcntl.ioctl(dev, 0x80103D0B, ts, True)
    return ts.tv_sec * 1_000_000_000 + ts.tv_nsec


def main():
    rclpy.init()
    node = Node("clock_sampler")

    print(
        "clock,monotonic_before_ns,value_ns,monotonic_after_ns,"
        "read_duration_ns"
    )

    try:
        while True:
            for name, reader in (
                ("PHC", read_phc),
                ("CLOCK_REALTIME", lambda: read_clock(CLOCK_REALTIME)),
                ("ROS_CLOCK", lambda: node.get_clock().now().nanoseconds),
            ):
                before = read_clock(CLOCK_MONOTONIC)
                try:
                    value = reader()
                except Exception as exc:
                    value = f"ERROR: {exc}"
                after = read_clock(CLOCK_MONOTONIC)

                print(
                    f"{name},{before},{value},{after},"
                    f"{after - before}",
                    flush=True,
                )

            time.sleep(0.1)

    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
