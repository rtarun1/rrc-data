#!/usr/bin/env python3
"""
Broadcasts 30 Hz GigE Vision Scheduled Action Commands (GVCP 0x0100)
from a PTP-synced Raspberry Pi to a FLIR Blackfly S.
Zero external dependencies.
"""

import socket
import struct
import time

# --- Network & Action Keys ---
BROADCAST_IP = "192.168.1.120"  # Change to your sensor subnet broadcast IP (or camera's direct IP)
GVCP_PORT = 3956

DEVICE_KEY = 0x00000000
GROUP_KEY = 0x00000001
GROUP_MASK = 20

# --- Timing Configuration ---
FPS = 30
PERIOD_NS = 1_000_000_000 // FPS          # 33,333,333 ns (33.33 ms)
PHASE_OFFSET_NS = PERIOD_NS // 2          # 16.67 ms -> lands on 50ms, 150ms, 250ms...
LEAD_TIME_NS = 200_000_000                # Keep queue filled 200 ms (6 frames) ahead

# IMPORTANT: PTP runs on TAI (+37s ahead of UTC), while Linux CLOCK_REALTIME is UTC.
# Set to 37 if your camera's GevTimestampValue is in TAI, or 0 if it matches CLOCK_REALTIME.
TAI_OFFSET_SEC = 37


def build_scheduled_action_packet(req_id: int, action_time_ns: int) -> bytes:
    """Build a 28-byte GVCP Scheduled ACTION_CMD packet."""
    # Header (8 bytes):
    #   0x42 = GVCP key
    #   0x80 = Flags (bit 7 = Action Time present; bit 0 = 0 so no ACK storm on broadcast)
    #   0x0100 = GVCP_ACTION_CMD
    #   0x0014 = Payload length (20 bytes)
    #   req_id = 1..65535 (must not be 0)
    header = struct.pack(">BBHHH", 0x42, 0x80, 0x0100, 20, req_id)
    payload = struct.pack(">IIIQ", DEVICE_KEY, GROUP_KEY, GROUP_MASK, action_time_ns)
    return header + payload


def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    tai_offset_ns = TAI_OFFSET_SEC * 1_000_000_000

    # Start cleanly on the next whole second + phase offset
    now_ptp_ns = time.time_ns() + tai_offset_ns
    next_sec_ns = ((now_ptp_ns // 1_000_000_000) + 1) * 1_000_000_000
    next_trigger_ns = next_sec_ns + PHASE_OFFSET_NS

    req_id = 1
    print(f"Broadcasting 30 Hz Scheduled Actions to {BROADCAST_IP}:{GVCP_PORT} (TAI offset: {TAI_OFFSET_SEC}s)")

    try:
        while True:
            now_ptp_ns = time.time_ns() + tai_offset_ns

            # Top up the camera's queue up to LEAD_TIME_NS in the future
            while next_trigger_ns <= now_ptp_ns + LEAD_TIME_NS:
                pkt = build_scheduled_action_packet(req_id, next_trigger_ns)
                sock.sendto(pkt, (BROADCAST_IP, GVCP_PORT))

                req_id = (req_id % 65535) + 1
                next_trigger_ns += PERIOD_NS

            # Sleep ~10 ms before checking again (plenty of margin for a 200 ms buffer)
            time.sleep(0.01)

    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()