"""Configuration constants and joint-to-VMT-index mapping."""

from collections import namedtuple

# Network
LISTEN_PORT = 9000
VMT_HOST = "127.0.0.1"
VMT_PORT = 39570

# Confidence thresholds
CONFIDENCE_BODY = 0.3
CONFIDENCE_HAND = 0.5

# Scaling
DEFAULT_HEIGHT_M = 1.75

# Smoothing (EMA alpha: 1.0 = no smoothing, lower = more smoothing)
SMOOTH_ALPHA = 0.5

TrackerDef = namedtuple("TrackerDef", ["vmt_index", "joints", "method"])
BonePair = namedtuple("BonePair", ["parent", "child"])

# Maps tracker role name -> (VMT index, Vision joint names, computation method)
# method: "direct" = use single joint, "midpoint" = average of two joints
JOINT_MAP = {
    "waist":       TrackerDef(0, ["left_hip_joint", "right_hip_joint"], "midpoint"),
    "leftFoot":    TrackerDef(1, ["left_ankle_joint"], "direct"),
    "rightFoot":   TrackerDef(2, ["right_ankle_joint"], "direct"),
    "leftKnee":    TrackerDef(3, ["left_knee_joint"], "direct"),
    "rightKnee":   TrackerDef(4, ["right_knee_joint"], "direct"),
    # Extended set
    "chest":       TrackerDef(5, ["left_shoulder_joint", "right_shoulder_joint"], "midpoint"),
    "leftElbow":   TrackerDef(6, ["left_elbow_joint"], "direct"),
    "rightElbow":  TrackerDef(7, ["right_elbow_joint"], "direct"),
    "leftWrist":   TrackerDef(8, ["left_wrist_joint"], "direct"),
    "rightWrist":  TrackerDef(9, ["right_wrist_joint"], "direct"),
}

# Maps VMT index -> (parent joint, child joint) for orientation computation
# Orientation is derived from parent->child bone direction vector
BONE_PAIRS = {
    0: BonePair("root_joint", "neck_joint"),                          # waist: spine direction
    1: BonePair("left_knee_joint", "left_ankle_joint"),               # left foot: shin direction
    2: BonePair("right_knee_joint", "right_ankle_joint"),             # right foot: shin direction
    3: BonePair("left_hip_joint", "left_knee_joint"),                 # left knee: thigh direction
    4: BonePair("right_hip_joint", "right_knee_joint"),               # right knee: thigh direction
    5: BonePair("root_joint", "neck_joint"),                          # chest: spine direction
    6: BonePair("left_shoulder_joint", "left_elbow_joint"),           # left elbow: upper arm
    7: BonePair("right_shoulder_joint", "right_elbow_joint"),         # right elbow: upper arm
    8: BonePair("left_elbow_joint", "left_wrist_joint"),              # left wrist: forearm
    9: BonePair("right_elbow_joint", "right_wrist_joint"),            # right wrist: forearm
}

# All VMT indices in use (for disabling on shutdown)
ALL_VMT_INDICES = sorted(set(td.vmt_index for td in JOINT_MAP.values()))
