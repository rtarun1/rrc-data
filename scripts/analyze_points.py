#!/usr/bin/env python3

import sys
import numpy as np
import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


LIDAR_TOPIC = "/livox/lidar"
BIN_WIDTH_DEG = 10

# PointField datatype -> NumPy dtype
PF_TO_NP = {
    1: np.int8,
    2: np.uint8,
    3: np.int16,
    4: np.uint16,
    5: np.int32,
    6: np.uint32,
    7: np.float32,
    8: np.float64,
}


def header_timestamp_ns(msg):
    stamp = msg.header.stamp
    return stamp.sec * 1_000_000_000 + stamp.nanosec


def build_pointcloud_dtype(msg):
    """Build a zero-copy NumPy structured dtype matching the PointCloud2 layout."""
    names = []
    formats = []
    offsets = []
    for f in msg.fields:
        if f.datatype in PF_TO_NP and f.count == 1:
            names.append(f.name)
            formats.append(PF_TO_NP[f.datatype])
            offsets.append(f.offset)
    return np.dtype({
        "names": names,
        "formats": formats,
        "offsets": offsets,
        "itemsize": msg.point_step,
    })


def detect_time_field(field_names):
    """Find the per-point timestamp field used by the LiDAR driver."""
    for candidate in ("timestamp", "offset_time", "t", "time"):
        if candidate in field_names:
            return candidate
    raise RuntimeError(
        f"No per-point time field found in PointCloud2. Available fields: {field_names}"
    )


def main():
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} /path/to/rosbag")
        sys.exit(1)

    bag_path = sys.argv[1]

    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(uri=bag_path, storage_id="mcap"),
        rosbag2_py.ConverterOptions(
            input_serialization_format="cdr",
            output_serialization_format="cdr",
        ),
    )

    topic_types = {
        t.name: t.type for t in reader.get_all_topics_and_types()
    }
    if LIDAR_TOPIC not in topic_types:
        raise RuntimeError(
            f"Topic {LIDAR_TOPIC!r} not found. Available: {list(topic_types)}"
        )

    lidar_type = get_message(topic_types[LIDAR_TOPIC])

    # 36 bins covering [-180, +180) in 10-degree steps
    num_bins = 360 // BIN_WIDTH_DEG
    bin_offsets_ns = [[] for _ in range(num_bins)]

    pc_dtype = None
    time_field = None
    scan_count = 0

    while reader.has_next():
        topic, serialized_data, _ = reader.read_next()
        if topic != LIDAR_TOPIC:
            continue

        msg = deserialize_message(serialized_data, lidar_type)
        scan_start_ns = header_timestamp_ns(msg)
        if scan_start_ns == 0 or not msg.data:
            continue

        if pc_dtype is None:
            pc_dtype = build_pointcloud_dtype(msg)
            time_field = detect_time_field(pc_dtype.names)

        pts = np.frombuffer(msg.data, dtype=pc_dtype)
        if pts.size == 0:
            continue

        x = pts["x"]
        y = pts["y"]
        z = pts["z"]

        # Filter out invalid/zero-padded returns
        valid = (x != 0.0) | (y != 0.0) | (z != 0.0)
        if not np.any(valid):
            continue

        x = x[valid]
        y = y[valid]
        raw_t = pts[time_field][valid]

        # Convert per-point time to relative offset in ns from scan_start_ns
        if time_field == "timestamp":
            # livox_ros_driver2 stores absolute ns in float64
            rel_ns = raw_t.astype(np.int64) - scan_start_ns
        elif time_field in ("offset_time", "t"):
            # Already relative ns
            rel_ns = raw_t.astype(np.int64)
        else:
            # Generic float seconds relative to scan start
            rel_ns = (raw_t * 1e9).astype(np.int64)

        # Azimuth in [-180, 180) degrees (0 deg = +X forward)
        az_deg = np.degrees(np.arctan2(y, x))
        bin_idx = np.floor((az_deg + 180.0) / BIN_WIDTH_DEG).astype(np.int32)
        bin_idx = np.clip(bin_idx, 0, num_bins - 1)

        for b in range(num_bins):
            in_bin = rel_ns[bin_idx == b]
            if in_bin.size > 0:
                bin_offsets_ns[b].append(in_bin)

        scan_count += 1

    print(f"Analyzed {scan_count} scans on {LIDAR_TOPIC} (time field: '{time_field}')")
    print("Azimuth 0 deg = +X forward, +90 deg = +Y left, -90 deg = -Y right\n")

    print(
        f"{'Angle Bin (deg)':<16} | {'Points':>10} | "
        f"{'Mean (ms)':>10} | {'Min (ms)':>10} | {'Max (ms)':>10} | {'Std (ms)':>10}"
    )
    print("-" * 79)

    for b in range(num_bins):
        lo = -180 + b * BIN_WIDTH_DEG
        hi = lo + BIN_WIDTH_DEG
        label = f"[{lo:+4d}, {hi:+4d})"

        if not bin_offsets_ns[b]:
            print(f"{label:<16} | {0:>10} | {'N/A':>10} | {'N/A':>10} | {'N/A':>10} | {'N/A':>10}")
            continue

        all_ns = np.concatenate(bin_offsets_ns[b])
        all_ms = all_ns / 1e6

        print(
            f"{label:<16} | {all_ns.size:>10d} | "
            f"{np.mean(all_ms):>10.3f} | {np.min(all_ms):>10.3f} | "
            f"{np.max(all_ms):>10.3f} | {np.std(all_ms):>10.3f}"
        )


if __name__ == "__main__":
    main()