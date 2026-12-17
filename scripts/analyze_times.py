#!/usr/bin/env python3

import argparse
import bisect

import numpy as np
import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


LIDAR_TOPIC = "/livox/lidar"

CAMERAS = {
    "RS D455": "/camera/camera/color/image_raw",
    # "Blackfly": "/blackfly/image_raw",
}

# Optional per-camera timestamp offset in nanoseconds (defaults to 0).
# Shift RealSense (UTC) into PTP TAI (+37 s) to match Livox and Blackfly.
# Set to 0 (or remove) once your PTP network uses --utc_offset=0.
CAMERA_OFFSETS_NS = {
    # "RS D455": -1.25 * 1_000_000,
}

# Ignore the first N LiDAR scans (20 scans = 2 seconds at 10 Hz).
SKIP_LIDAR_SCANS = 20


def header_timestamp_ns(msg):
    """Return the ROS header timestamp in nanoseconds."""
    stamp = msg.header.stamp
    return stamp.sec * 1_000_000_000 + stamp.nanosec


def nearest_timestamp(timestamps, target_ts):
    """Return the nearest timestamp and its signed delta (nearest - target)."""
    i = bisect.bisect_left(timestamps, target_ts)

    candidates = []
    if i > 0:
        candidates.append(timestamps[i - 1])
    if i < len(timestamps):
        candidates.append(timestamps[i])

    nearest_ts = min(
        candidates,
        key=lambda ts: abs(ts - target_ts),
    )

    return nearest_ts, nearest_ts - target_ts


def main():
    parser = argparse.ArgumentParser(
        description="Analyze LiDAR-to-camera timestamp synchronization."
    )
    parser.add_argument("bag_path", help="Path to the rosbag")
    parser.add_argument(
        "duration",
        nargs="?",
        type=float,
        default=None,
        help="Optional duration (seconds) to analyze after the skipped initial LiDAR scans",
    )
    args = parser.parse_args()

    if args.duration is not None and args.duration <= 0:
        parser.error("duration must be positive.")

    if not CAMERAS:
        raise RuntimeError("CAMERAS dict is empty.")

    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(
            uri=args.bag_path,
            storage_id="mcap",
        ),
        rosbag2_py.ConverterOptions(
            input_serialization_format="cdr",
            output_serialization_format="cdr",
        ),
    )

    topic_types = {
        topic.name: topic.type
        for topic in reader.get_all_topics_and_types()
    }

    required_topics = [LIDAR_TOPIC, *CAMERAS.values()]
    for topic in required_topics:
        if topic not in topic_types:
            raise RuntimeError(
                f"Topic {topic!r} not found in bag. "
                f"Available topics: {list(topic_types)}"
            )

    lidar_type = get_message(topic_types[LIDAR_TOPIC])
    cam_types = {
        name: get_message(topic_types[topic])
        for name, topic in CAMERAS.items()
    }
    topic_to_cam = {topic: name for name, topic in CAMERAS.items()}

    lidar_timestamps = []
    cam_timestamps = {name: [] for name in CAMERAS}

    # Read messages and collect header timestamps.
    while reader.has_next():
        topic, serialized_data, _bag_timestamp = reader.read_next()

        if topic == LIDAR_TOPIC:
            msg = deserialize_message(serialized_data, lidar_type)
            ts = header_timestamp_ns(msg)
            if ts != 0:
                lidar_timestamps.append(ts)

        elif topic in topic_to_cam:
            name = topic_to_cam[topic]
            msg = deserialize_message(serialized_data, cam_types[name])
            ts = header_timestamp_ns(msg)
            if ts != 0:
                cam_timestamps[name].append(ts + CAMERA_OFFSETS_NS.get(name, 0))

    if len(lidar_timestamps) <= SKIP_LIDAR_SCANS:
        raise RuntimeError(
            f"Only {len(lidar_timestamps)} LiDAR scans found; "
            f"need more than {SKIP_LIDAR_SCANS} to skip."
        )

    for name, timestamps in cam_timestamps.items():
        if not timestamps:
            raise RuntimeError(f"No valid {name} header timestamps found.")

    # Sort timestamps and drop the first N LiDAR scans.
    lidar_timestamps.sort()
    for timestamps in cam_timestamps.values():
        timestamps.sort()

    eval_lidar_timestamps = lidar_timestamps[SKIP_LIDAR_SCANS:]

    # Apply optional duration window starting from the first evaluated LiDAR scan.
    if args.duration is not None:
        end_ts = eval_lidar_timestamps[0] + int(args.duration * 1_000_000_000)
        eval_lidar_timestamps = [
            ts for ts in eval_lidar_timestamps if ts <= end_ts
        ]

    cam_errors_ns = {name: [] for name in CAMERAS}
    matches = []

    # For every remaining LiDAR cloud, independently find the nearest frame
    # from each camera.
    for lidar_ts in eval_lidar_timestamps:
        row = {}
        for name in CAMERAS:
            cam_ts, error_ns = nearest_timestamp(cam_timestamps[name], lidar_ts)
            cam_errors_ns[name].append(error_ns)
            row[name] = (cam_ts, error_ns)
        matches.append((lidar_ts, row))

    name_width = max(len(name) for name in CAMERAS)

    window_info = f", limited to {args.duration:g} s" if args.duration is not None else ""
    print(f"LiDAR point clouds: {len(lidar_timestamps)} (skipped first {SKIP_LIDAR_SCANS}{window_info})")
    for name in CAMERAS:
        print(f"{name + ' frames:':<{name_width + 9}} {len(cam_timestamps[name])}")
    print(f"Matched scans:      {len(matches)}")

    print()
    print("Absolute timestamp error relative to LiDAR:")
    for name in CAMERAS:
        abs_errors_ms = np.abs(np.asarray(cam_errors_ns[name], dtype=np.int64)) / 1e6
        print(
            f"  {name:<{name_width}}  Mean: {np.mean(abs_errors_ms):.3f} ms"
            f"  Min: {np.min(abs_errors_ms):.3f} ms"
            f"  Max: {np.max(abs_errors_ms):.3f} ms"
        )

    print()
    print("Signed delta = camera timestamp - LiDAR timestamp")
    header_cols = ["LiDAR timestamp (ns)"]
    for name in CAMERAS:
        header_cols.append(f"{name} timestamp (ns)")
        header_cols.append(f"{name} delta (ms)")
    print(" | ".join(header_cols))

    for lidar_ts, row in matches[:100]:
        cols = [str(lidar_ts)]
        for name in CAMERAS:
            cam_ts, error_ns = row[name]
            cols.append(str(cam_ts))
            cols.append(f"{error_ns / 1e6:+.3f}")
        print(" | ".join(cols))


if __name__ == "__main__":
    main()