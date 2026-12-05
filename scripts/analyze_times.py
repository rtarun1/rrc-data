
#!/usr/bin/env python3

import sys
import bisect

import numpy as np
import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


LIDAR_TOPIC = "/livox/lidar"
RGB_TOPIC = "/camera/camera/color/image_raw"


def header_timestamp_ns(msg):
    """Return the ROS header timestamp in nanoseconds."""
    stamp = msg.header.stamp
    return stamp.sec * 1_000_000_000 + stamp.nanosec


def main():
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} /path/to/rosbag")
        sys.exit(1)

    bag_path = sys.argv[1]

    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(
            uri=bag_path,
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

    for topic in (LIDAR_TOPIC, RGB_TOPIC):
        if topic not in topic_types:
            raise RuntimeError(
                f"Topic {topic!r} not found in bag. "
                f"Available topics: {list(topic_types)}"
            )

    lidar_type = get_message(topic_types[LIDAR_TOPIC])
    rgb_type = get_message(topic_types[RGB_TOPIC])

    lidar_timestamps = []
    rgb_timestamps = []

    # Read every message and collect header timestamps.
    while reader.has_next():
        topic, serialized_data, _bag_timestamp = reader.read_next()

        if topic == LIDAR_TOPIC:
            msg = deserialize_message(serialized_data, lidar_type)
            ts = header_timestamp_ns(msg)
            if ts != 0:
                lidar_timestamps.append(ts)

        elif topic == RGB_TOPIC:
            msg = deserialize_message(serialized_data, rgb_type)
            ts = header_timestamp_ns(msg)
            if ts != 0:
                rgb_timestamps.append(ts)

    if not lidar_timestamps:
        raise RuntimeError("No valid LiDAR header timestamps found.")
    if not rgb_timestamps:
        raise RuntimeError("No valid RGB header timestamps found.")

    # Sort RGB timestamps so nearest-neighbour search is efficient.
    rgb_timestamps.sort()

    # For every point cloud, find the closest RGB frame.
    matched_rgb_timestamps = []
    signed_errors_ns = []

    for lidar_ts in lidar_timestamps:
        i = bisect.bisect_left(rgb_timestamps, lidar_ts)

        candidates = []
        if i > 0:
            candidates.append(rgb_timestamps[i - 1])
        if i < len(rgb_timestamps):
            candidates.append(rgb_timestamps[i])

        nearest_rgb_ts = min(
            candidates,
            key=lambda rgb_ts: abs(rgb_ts - lidar_ts),
        )

        matched_rgb_timestamps.append(nearest_rgb_ts)
        signed_errors_ns.append(nearest_rgb_ts - lidar_ts)

    # Absolute errors ensure negative deltas aren't treated as smaller.
    abs_errors_ms = np.abs(
        np.asarray(signed_errors_ns, dtype=np.int64)
    ) / 1e6

    print(f"LiDAR point clouds: {len(lidar_timestamps)}")
    print(f"RGB frames:         {len(rgb_timestamps)}")
    print(f"Matched pairs:      {len(abs_errors_ms)}")
    print()
    print("Absolute timestamp error:")
    print(f"  Mean: {np.mean(abs_errors_ms):.3f} ms")
    print(f"  Min:  {np.min(abs_errors_ms):.3f} ms")
    print(f"  Max:  {np.max(abs_errors_ms):.3f} ms")

    print()
    print("First 10 matches (signed delta = RGB - LiDAR):")
    print("LiDAR timestamp (ns) | RGB timestamp (ns) | Signed delta (ms)")

    for lidar_ts, rgb_ts, error_ns in list(
        zip(lidar_timestamps, matched_rgb_timestamps, signed_errors_ns)
    )[:100]:
        print(
            f"{lidar_ts} | {rgb_ts} | {error_ns / 1e6:+.3f}"
        )


if __name__ == "__main__":
    main()
