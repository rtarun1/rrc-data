#!/usr/bin/env python3

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


LIDAR_TOPIC = "/livox/lidar"

CAMERAS = {
    "RS D455": "/camera/camera/color/image_raw",
    # "Blackfly": "/blackfly/image_raw",
}

# Optional per-camera timestamp offset in nanoseconds (defaults to 0).
CAMERA_OFFSETS_NS = {
    # "RS D455": 37 * 1_000_000_000,
}

# Ignore the first N LiDAR scans (20 scans = 2 seconds at 10 Hz).
SKIP_LIDAR_SCANS = 20

# Oscilloscope pulse width in seconds (2 ms).
PULSE_WIDTH_S = 0.002


def header_timestamp_ns(msg):
    """Return the ROS header timestamp in nanoseconds."""
    stamp = msg.header.stamp
    return stamp.sec * 1_000_000_000 + stamp.nanosec


def build_pulse_trace(rel_times_s, duration_s, y_offset=0.0, pulse_height=1.0, pulse_width_s=PULSE_WIDTH_S):
    """Build (x, y) coordinates for an oscilloscope-style square pulse train."""
    xs = [0.0]
    ys = [y_offset]

    for t in rel_times_s:
        t_end = min(t + pulse_width_s, duration_s)
        xs.extend([t, t, t_end, t_end])
        ys.extend([y_offset, y_offset + pulse_height, y_offset + pulse_height, y_offset])

    xs.append(duration_s)
    ys.append(y_offset)
    return xs, ys


def main():
    parser = argparse.ArgumentParser(
        description="Plot an oscilloscope-style timeline of LiDAR and camera timestamps."
    )
    parser.add_argument("bag_path", help="Path to the rosbag directory")
    parser.add_argument(
        "duration",
        nargs="?",
        type=float,
        default=2.0,
        help="Duration in seconds to plot after skipping initial LiDAR scans (default: 2.0)",
    )
    args = parser.parse_args()

    if args.duration <= 0:
        parser.error("duration must be positive.")

    if not CAMERAS:
        raise RuntimeError("CAMERAS dict is empty.")

    bag_path = Path(args.bag_path).resolve()

    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(
            uri=str(bag_path),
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

    lidar_timestamps.sort()
    for timestamps in cam_timestamps.values():
        timestamps.sort()

    t0_ns = lidar_timestamps[SKIP_LIDAR_SCANS]
    t_end_ns = t0_ns + int(args.duration * 1_000_000_000)

    # Filter all streams independently into [t0_ns, t_end_ns]
    channels = [
        (
            "LiDAR",
            [(ts - t0_ns) / 1e9 for ts in lidar_timestamps if t0_ns <= ts <= t_end_ns],
        )
    ]
    for name in CAMERAS:
        rel_times = [
            (ts - t0_ns) / 1e9
            for ts in cam_timestamps[name]
            if t0_ns <= ts <= t_end_ns
        ]
        channels.append((name, rel_times))

    num_channels = len(channels)
    pulse_height = 1.0
    channel_spacing = 1.6

    fig, ax = plt.subplots(
        figsize=(14, max(4.0, 1.5 * num_channels)),
        dpi=200,
    )

    colors = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    y_ticks = []
    y_labels = []

    for idx, (label, rel_times) in enumerate(channels):
        # Stack CH1 (LiDAR) at the top, cameras below it
        y_offset = (num_channels - 1 - idx) * channel_spacing
        xs, ys = build_pulse_trace(rel_times, args.duration, y_offset=y_offset, pulse_height=pulse_height)
        color = colors[idx % len(colors)]

        ax.plot(xs, ys, color=color, linewidth=1.2)
        ax.fill_between(xs, ys, y_offset, color=color, alpha=0.25)

        y_ticks.append(y_offset + pulse_height * 0.5)
        y_labels.append(f"{label}\n({len(rel_times)} pulses)")

    ax.set_xlim(0.0, args.duration)
    ax.set_ylim(-0.4, (num_channels - 1) * channel_spacing + pulse_height + 0.4)
    ax.set_yticks(y_ticks)
    ax.set_yticklabels(y_labels)
    ax.set_xlabel("Time relative to scan #20 (s)")
    ax.set_title(
        f"Sensor Trigger Timeline (t0 = {t0_ns / 1e9:.6f} s, window = {args.duration:g} s, pulse = {PULSE_WIDTH_S * 1000:g} ms)",
        fontsize=11,
    )

    ax.minorticks_on()
    ax.tick_params(axis="y", which="minor", left=False)
    ax.grid(True, which="major", axis="x", linestyle="-", alpha=0.45)
    ax.grid(True, which="minor", axis="x", linestyle=":", alpha=0.25)

    fig.tight_layout()

    out_path = bag_path.parent / "sync_timeline.png"
    fig.savefig(out_path)
    plt.close(fig)
    print(f"Saved plot to {out_path}")


if __name__ == "__main__":
    main()