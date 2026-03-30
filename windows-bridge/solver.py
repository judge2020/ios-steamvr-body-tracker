"""Coordinate transform and quaternion solver for Vision keypoints -> VMT trackers."""

import math
from collections import namedtuple

import numpy as np
from scipy.spatial.transform import Rotation

from config import (
    CONFIDENCE_BODY,
    DEFAULT_HEIGHT_M,
    SMOOTH_ALPHA,
    JOINT_MAP,
    BONE_PAIRS,
)

TrackerPose = namedtuple("TrackerPose", ["index", "x", "y", "z", "qx", "qy", "qz", "qw"])

# Previous frame positions for EMA smoothing, keyed by VMT index
_prev_positions = {}


def _filter_keypoints(body_dict, min_confidence=CONFIDENCE_BODY):
    """Keep only keypoints above the confidence threshold."""
    return {
        name: kp for name, kp in body_dict.items()
        if kp.get("c", 0) >= min_confidence
    }


def _estimate_scale(filtered, height_m):
    """Estimate meters-per-unit from visible skeleton height.

    Uses the vertical distance from nose to the lower of the two ankles
    in normalized Vision coordinates (0-1, Y-up). Falls back to a simple
    ratio of configured height if key joints are missing.
    """
    top_joint = filtered.get("nose_joint") or filtered.get("neck_joint")
    left_ankle = filtered.get("left_ankle_joint")
    right_ankle = filtered.get("right_ankle_joint")

    if top_joint and (left_ankle or right_ankle):
        bottom_y = min(
            (j["y"] for j in [left_ankle, right_ankle] if j is not None)
        )
        skeleton_height_norm = top_joint["y"] - bottom_y
        if skeleton_height_norm > 0.05:  # sanity check
            return height_m / skeleton_height_norm

    # Fallback: assume the full frame roughly captures the full height
    return height_m


def transform_keypoints(body_dict, height_m=DEFAULT_HEIGHT_M):
    """Transform Vision normalized keypoints to Unity left-handed meter coords.

    Vision coords: origin bottom-left, Y-up, x/y in [0,1].
    Unity (VMT) coords: left-handed, Y-up, meters, centered at play space origin.

    Transform: X = (x - 0.5) * scale, Y = y * scale, Z = 0.0
    """
    filtered = _filter_keypoints(body_dict)
    if not filtered:
        return {}

    scale = _estimate_scale(filtered, height_m)

    result = {}
    for name, kp in filtered.items():
        result[name] = (
            (kp["x"] - 0.5) * scale,   # X: center horizontally
            kp["y"] * scale,             # Y: scale to meters (already Y-up)
            0.0,                         # Z: no depth in 2D mode
        )
    return result


def compute_tracker_position(transformed, joint_names, method):
    """Compute tracker position from one or two transformed joints.

    Returns (x, y, z) or None if required joints are missing.
    """
    available = [transformed[j] for j in joint_names if j in transformed]
    if not available:
        return None

    if method == "midpoint" and len(available) >= 2:
        return tuple(sum(coords) / len(available) for coords in zip(*available))
    elif method == "direct" and len(available) >= 1:
        return available[0]
    elif method == "midpoint" and len(available) == 1:
        # Only one of two joints visible; use it as-is
        return available[0]

    return None


def compute_tracker_orientation(transformed, parent_joint, child_joint):
    """Compute quaternion from bone direction vector in 2D.

    Derives rotation around Z axis from the parent->child direction.
    Returns (qx, qy, qz, qw). Identity quaternion if joints missing.
    """
    if parent_joint not in transformed or child_joint not in transformed:
        return (0.0, 0.0, 0.0, 1.0)

    px, py, _ = transformed[parent_joint]
    cx, cy, _ = transformed[child_joint]

    dx = cx - px
    dy = cy - py

    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return (0.0, 0.0, 0.0, 1.0)

    # Angle of bone direction relative to Y-down (default tracker orientation)
    # atan2 gives angle from +X axis; we want angle from -Y axis (bone points down)
    angle = math.atan2(dx, -dy)

    rot = Rotation.from_euler("z", angle)
    qx, qy, qz, qw = rot.as_quat()  # scipy: [x, y, z, w] scalar-last
    return (float(qx), float(qy), float(qz), float(qw))


def _smooth_position(index, pos):
    """Apply exponential moving average smoothing to reduce jitter."""
    if index in _prev_positions:
        prev = _prev_positions[index]
        smoothed = tuple(
            SMOOTH_ALPHA * new + (1.0 - SMOOTH_ALPHA) * old
            for new, old in zip(pos, prev)
        )
    else:
        smoothed = pos
    _prev_positions[index] = smoothed
    return smoothed


def solve_frame(frame, height_m=DEFAULT_HEIGHT_M):
    """Process a pose frame dict and return a list of TrackerPose for VMT.

    Args:
        frame: parsed JSON pose frame with "body" dict of keypoints
        height_m: user's real height in meters for scaling

    Returns:
        list of TrackerPose namedtuples ready to send as OSC
    """
    body = frame.get("body", {})
    if not body:
        return []

    transformed = transform_keypoints(body, height_m)
    if not transformed:
        return []

    trackers = []
    for role, tdef in JOINT_MAP.items():
        pos = compute_tracker_position(transformed, tdef.joints, tdef.method)
        if pos is None:
            continue

        pos = _smooth_position(tdef.vmt_index, pos)

        bone = BONE_PAIRS.get(tdef.vmt_index)
        if bone:
            qx, qy, qz, qw = compute_tracker_orientation(
                transformed, bone.parent, bone.child
            )
        else:
            qx, qy, qz, qw = 0.0, 0.0, 0.0, 1.0

        trackers.append(TrackerPose(
            index=tdef.vmt_index,
            x=pos[0], y=pos[1], z=pos[2],
            qx=qx, qy=qy, qz=qz, qw=qw,
        ))

    return trackers
