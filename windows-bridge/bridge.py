"""Main bridge: receives UDP pose frames from iPhone, emits OSC to VMT."""

import argparse
import json
import socket
import sys

from pythonosc import udp_client

from config import LISTEN_PORT, VMT_HOST, VMT_PORT, ALL_VMT_INDICES, DEFAULT_HEIGHT_M
from solver import solve_frame


def parse_args():
    parser = argparse.ArgumentParser(
        description="iPhone pose → VMT bridge. Receives UDP keypoints, emits OSC."
    )
    parser.add_argument(
        "--port", type=int, default=LISTEN_PORT,
        help=f"UDP port to listen on (default: {LISTEN_PORT})"
    )
    parser.add_argument(
        "--height", type=float, default=DEFAULT_HEIGHT_M,
        help=f"User height in meters for scaling (default: {DEFAULT_HEIGHT_M})"
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="Print frame info to console"
    )
    return parser.parse_args()


def disable_all_trackers(osc):
    """Send enable=0 for all tracker indices so VMT clears stale ghosts."""
    for idx in ALL_VMT_INDICES:
        osc.send_message("/VMT/Room/Unity", [idx, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0])


def main():
    args = parse_args()

    # OSC client to VMT
    osc = udp_client.SimpleUDPClient(VMT_HOST, VMT_PORT)

    # UDP receive socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", args.port))

    print(f"Bridge listening on UDP port {args.port}")
    print(f"Sending OSC to {VMT_HOST}:{VMT_PORT}")
    print(f"User height: {args.height}m")
    print()
    print("NOTE: If on Windows, ensure the firewall allows inbound UDP on port "
          f"{args.port} for this Python process.")
    print("Press Ctrl+C to stop.\n")

    frame_count = 0

    try:
        while True:
            data, addr = sock.recvfrom(65535)

            try:
                frame = json.loads(data)
            except json.JSONDecodeError as e:
                if args.verbose:
                    print(f"[WARN] Bad JSON from {addr}: {e}")
                continue

            trackers = solve_frame(frame, height_m=args.height)

            for t in trackers:
                osc.send_message("/VMT/Room/Unity", [
                    t.index, 1, 0.0,
                    t.x, t.y, t.z,
                    t.qx, t.qy, t.qz, t.qw,
                ])

            frame_count += 1
            if args.verbose and frame_count % 30 == 0:
                positions = ", ".join(
                    f"[{t.index}]({t.x:.2f},{t.y:.2f},{t.z:.2f})"
                    for t in trackers
                )
                print(f"Frame {frame_count}: {len(trackers)} trackers — {positions}")

    except KeyboardInterrupt:
        print("\nShutting down — disabling all VMT trackers...")
        disable_all_trackers(osc)
        print("Done.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
