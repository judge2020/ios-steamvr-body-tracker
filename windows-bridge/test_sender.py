"""Synthetic pose sender for testing the bridge without an iPhone.

Sends fake body keypoints over UDP at 30fps with optional animation.
"""

import argparse
import json
import math
import socket
import time

# Standing pose: normalized Vision coordinates (origin bottom-left, Y-up, [0,1])
STANDING_POSE = {
    "nose_joint":             {"x": 0.50, "y": 0.90, "c": 0.95},
    "neck_joint":             {"x": 0.50, "y": 0.82, "c": 0.95},
    "left_shoulder_joint":    {"x": 0.43, "y": 0.78, "c": 0.90},
    "right_shoulder_joint":   {"x": 0.57, "y": 0.78, "c": 0.90},
    "left_elbow_joint":       {"x": 0.40, "y": 0.65, "c": 0.85},
    "right_elbow_joint":      {"x": 0.60, "y": 0.65, "c": 0.85},
    "left_wrist_joint":       {"x": 0.38, "y": 0.52, "c": 0.80},
    "right_wrist_joint":      {"x": 0.62, "y": 0.52, "c": 0.80},
    "root_joint":             {"x": 0.50, "y": 0.50, "c": 0.95},
    "left_hip_joint":         {"x": 0.46, "y": 0.48, "c": 0.90},
    "right_hip_joint":        {"x": 0.54, "y": 0.48, "c": 0.90},
    "left_knee_joint":        {"x": 0.46, "y": 0.28, "c": 0.88},
    "right_knee_joint":       {"x": 0.54, "y": 0.28, "c": 0.88},
    "left_ankle_joint":       {"x": 0.46, "y": 0.08, "c": 0.85},
    "right_ankle_joint":      {"x": 0.54, "y": 0.08, "c": 0.85},
    "left_eye_joint":         {"x": 0.48, "y": 0.92, "c": 0.90},
    "right_eye_joint":        {"x": 0.52, "y": 0.92, "c": 0.90},
    "left_ear_joint":         {"x": 0.45, "y": 0.91, "c": 0.80},
    "right_ear_joint":        {"x": 0.55, "y": 0.91, "c": 0.80},
}


def animate_squat(base_pose, t):
    """Apply a squatting animation by lowering hips, knees, and head cyclically."""
    pose = {}
    squat_amount = 0.08 * (1 + math.sin(t * 2.0)) / 2  # 0 to 0.08 normalized units

    for name, kp in base_pose.items():
        y_offset = 0.0
        # Lower everything above the ankles
        if name not in ("left_ankle_joint", "right_ankle_joint"):
            y_offset = -squat_amount
        # Knees go forward (X shift) during squat
        x_offset = 0.0
        if "knee" in name:
            x_offset = 0.02 * (1 + math.sin(t * 2.0)) / 2

        pose[name] = {
            "x": kp["x"] + x_offset,
            "y": kp["y"] + y_offset,
            "c": kp["c"],
        }

    return pose


def main():
    parser = argparse.ArgumentParser(description="Send synthetic pose frames for bridge testing")
    parser.add_argument("--host", default="127.0.0.1", help="Bridge host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=9000, help="Bridge port (default: 9000)")
    parser.add_argument("--fps", type=int, default=30, help="Frames per second (default: 30)")
    parser.add_argument("--animate", action="store_true", help="Enable squatting animation")
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    interval = 1.0 / args.fps
    frame_num = 0

    print(f"Sending synthetic poses to {args.host}:{args.port} at {args.fps}fps")
    print(f"Animation: {'ON (squatting)' if args.animate else 'OFF (standing still)'}")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            t = time.time()

            if args.animate:
                body = animate_squat(STANDING_POSE, t)
            else:
                body = STANDING_POSE

            frame = {
                "t": t,
                "body": body,
            }

            data = json.dumps(frame).encode("utf-8")
            sock.sendto(data, (args.host, args.port))

            frame_num += 1
            if frame_num % args.fps == 0:
                print(f"Sent {frame_num} frames ({frame_num // args.fps}s)")

            # Sleep for remainder of frame interval
            elapsed = time.time() - t
            if elapsed < interval:
                time.sleep(interval - elapsed)

    except KeyboardInterrupt:
        print(f"\nStopped after {frame_num} frames.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
