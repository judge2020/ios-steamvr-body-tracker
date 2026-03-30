# iOS → SteamVR Full-Body Tracker — Project Context

## What this project is

A system that uses an iPhone as a real-time pose estimation compute node and exposes the resulting skeleton as virtual SteamVR trackers on a Windows PC. No video leaves the phone. The iPhone runs on-device ML inference via the Neural Engine and streams only structured keypoint data (~5 KB/frame) over UDP to a Windows bridge process, which translates that data into OSC messages consumed by VirtualMotionTracker (VMT), a pre-built C++ OpenVR driver that registers virtual Vive-compatible trackers in SteamVR.

The end state: games and apps (VRChat, VSeeFace, any SteamVR title with FBT support) see what appears to be physical Vive trackers strapped to the user's body, driven entirely by iPhone camera data.

---

## Why this architecture (key decisions)

- **Phone does inference, PC does nothing heavy.** AlphaPose and similar server-side models were considered and rejected for this path. Running inference on the PC requires streaming video (~10 Mbps) and a CUDA GPU. Running on the iPhone Neural Engine costs ~5ms per frame, uses negligible battery, and streams only keypoint JSON (~5 KB/frame at 30 fps).
- **No custom OpenVR C++ driver needed.** VirtualMotionTracker (VMT) already exists as a pre-built OpenVR driver that accepts OSC over UDP on port 39570. Writing a custom driver from scratch (C++, OpenVR SDK, MSVC toolchain) is unnecessary.
- **Apple Vision framework, not a third-party model.** `VNDetectHumanBodyPoseRequest` and `VNDetectHumanHandPoseRequest` are built into iOS 14+, use the Neural Engine automatically, require zero model bundling, and deliver 17 body + 21 hand keypoints per hand at 30 fps. iOS 17+ adds `VNDetectHumanBodyPose3DRequest` for metric 3D output (useful if targeting LiDAR-equipped devices). MediaPipe BlazePose is the alternative if more keypoints or a fused full-body skeleton are needed.
- **UDP, not TCP or WebSocket.** Pose frames are stateless. A dropped frame is fine — the next arrives in 33ms. UDP gives ~1ms LAN latency with no head-of-line blocking.
- **MessagePack preferred over JSON** for serialization (smaller, faster to parse), but JSON is acceptable for a first pass.

---

## Full stack

```
iPhone (Swift)
  AVCaptureSession
  → VNImageRequestHandler (CVPixelBuffer)
  → VNDetectHumanBodyPoseRequest   (17 body keypoints)
  → VNDetectHumanHandPoseRequest   (21 keypoints × 2 hands)
  → serialize to MessagePack/JSON
  → UDP socket → Windows PC LAN IP : 9000

Windows bridge (Python)
  UDP recv on port 9000
  → parse keypoint frame
  → coordinate transform (see below)
  → solve joint orientations (quaternions from bone vectors)
  → emit OSC /VMT/Room/Unity per joint → localhost : 39570

VirtualMotionTracker (VMT) — pre-built, user installs
  driver_vmt.dll (C++ OpenVR driver, up to 58 virtual tracker slots)
  listens OSC on port 39570
  → registers virtual Vive trackers in SteamVR

SteamVR
  sees virtual trackers as real hardware
  tracker roles assigned in VMT Manager UI
  consumed by VRChat FBT, VSeeFace, any OpenVR app
```

---

## Coordinate system transform (critical detail)

iOS Vision keypoints are in **normalized image space**: `x, y ∈ [0, 1]`, origin top-left, Y axis pointing **down**, no depth (2D).

SteamVR / VMT expects poses in **room-scale metric space**: meters, right-handed, Y axis pointing **up**, origin at floor center (set during VMT room setup).

Required transforms in the bridge:

1. **Flip Y**: `y_world = 1.0 - y_vision`
2. **Scale to meters**: Use an estimated body height (e.g. 1.75m) to derive a pixel-to-meter scale factor from the visible skeleton height in frame. `VNDetectHumanBodyPose3DRequest` on iOS 17+ returns metric positions directly and should be preferred on supported hardware.
3. **Depth (Z)**: 2D Vision gives no depth. Options:
   - Fake it: assign Z=0 for all joints (acceptable for hips/feet FBT, poor for arms)
   - Use iOS 17 3D request (requires A17/M-series or LiDAR device for best results)
   - Infer depth heuristically from limb foreshortening (complex, low priority)
4. **Orientation (quaternions)**: SteamVR trackers want rotation, not just position. Derive bone direction vectors (e.g. `knee → ankle` for the shin bone), then construct a quaternion from that vector pointing along the bone's local down axis. Use `scipy.spatial.transform.Rotation` or equivalent.
5. **Coordinate handedness**: VMT `/VMT/Room/Unity` uses Unity convention (left-handed, Y-up). OpenVR is right-handed Y-up. VMT handles the Unity→OpenVR conversion internally — send Unity-convention coordinates.

---

## VMT OSC protocol

VMT listens on UDP port 39570. The primary message for updating a tracker pose:

```
/VMT/Room/Unity  i i f f f f f f f f
                 │ │ │ ├─────────┤ ├───────────────┤
                 │ │ │ pos x,y,z   quat x,y,z,w
                 │ │ timeoffset (0.0)
                 │ enable: 0=disable 1=tracker 2=left controller 3=right controller
                 index (0–57)
```

Example for hip tracker at index 0:
```
/VMT/Room/Unity  0  1  0.0  0.0  0.9  0.0  0.0  0.0  0.0  1.0
```

Send one message per joint per frame. For a minimal FBT setup (5 trackers) that's 5 OSC messages per frame at 30 fps — trivial bandwidth.

---

## Minimum viable joint set for SteamVR FBT

| VMT index | SteamVR role | Vision joint(s) |
|-----------|--------------|-----------------|
| 0 | `TrackerRole_Waist` | midpoint of `leftHip` + `rightHip` |
| 1 | `TrackerRole_LeftFoot` | `leftAnkle` |
| 2 | `TrackerRole_RightFoot` | `rightAnkle` |
| 3 | `TrackerRole_LeftKnee` | `leftKnee` |
| 4 | `TrackerRole_RightKnee` | `rightKnee` |

Extended set (better quality):

| VMT index | Role | Joint |
|-----------|------|-------|
| 5 | `TrackerRole_Chest` | midpoint `leftShoulder` + `rightShoulder` |
| 6 | `TrackerRole_LeftElbow` | `leftElbow` |
| 7 | `TrackerRole_RightElbow` | `rightElbow` |
| 8 | `TrackerRole_LeftWrist` | `leftWrist` (or hand pose) |
| 9 | `TrackerRole_RightWrist` | `rightWrist` (or hand pose) |

Tracker roles are assigned once in the VMT Manager GUI (vmt_manager.exe), not in code.

---

## iOS Vision keypoint names (VNHumanBodyPoseObservation)

```swift
// Body — VNHumanBodyPoseObservation.JointName
.nose, .leftEye, .rightEye, .leftEar, .rightEar
.leftShoulder, .rightShoulder, .neck, .leftElbow, .rightElbow
.leftWrist, .rightWrist, .leftHip, .rightHip, .root (pelvis)
.leftKnee, .rightKnee, .leftAnkle, .rightAnkle

// Hand — VNHumanHandPoseObservation.JointName
// 21 joints per hand: wrist + 4 fingers × 4 joints + 1 thumb × 4 joints + thumbTip
```

Each `VNRecognizedPoint` exposes `.x`, `.y` (normalized, 0–1), and `.confidence` (0–1). Filter out points below a confidence threshold (suggested: 0.3 for body, 0.5 for hands).

---

## iOS Swift shape (key code patterns)

```swift
// In AVCaptureVideoDataOutputSampleBufferDelegate
func captureOutput(_ output: AVCaptureOutput,
                   didOutput sampleBuffer: CMSampleBuffer,
                   from connection: AVCaptureConnection) {
    guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
    
    let handler = VNImageRequestHandler(cvPixelBuffer: pixelBuffer, orientation: .up)
    
    let bodyReq = VNDetectHumanBodyPoseRequest()
    let handReq = VNDetectHumanHandPoseRequest()
    handReq.maximumHandCount = 2
    
    try? handler.perform([bodyReq, handReq])
    
    // Extract and serialize
    let frame = PoseFrame(
        timestamp: Date().timeIntervalSince1970,
        body: extractBody(bodyReq.results?.first),
        hands: extractHands(handReq.results)
    )
    udpSender.send(encode(frame))  // MessagePack or JSON
}
```

UDP sending: use `NWConnection` (Network framework) with `.udp` parameters. Target the Windows PC's LAN IP on port 9000. No connection handshake needed.

---

## Windows bridge shape (Python)

```python
import socket, struct
import msgpack  # or json
from pythonosc import udp_client  # python-osc library

LISTEN_PORT = 9000
VMT_PORT = 39570
osc = udp_client.SimpleUDPClient("127.0.0.1", VMT_PORT)

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", LISTEN_PORT))

while True:
    data, _ = sock.recvfrom(65535)
    frame = msgpack.unpackb(data, raw=False)
    
    trackers = solve_trackers(frame)  # coord transform + quat solve
    
    for idx, t in enumerate(trackers):
        osc.send_message("/VMT/Room/Unity",
            [idx, 1, 0.0,
             t.x, t.y, t.z,
             t.qx, t.qy, t.qz, t.qw])
```

Dependencies: `python-osc`, `msgpack`, `numpy`, `scipy` (for rotation math).

---

## Latency budget (LAN)

| Stage | Time |
|-------|------|
| Camera exposure | ~8ms |
| Neural Engine inference | ~5ms |
| Serialize + UDP send | ~1ms |
| Network (LAN/hotspot) | ~1ms |
| VMT → SteamVR | ~1ms |
| **Total** | **~16ms** |

One frame of latency, competitive with hardware trackers.

---

## Third-party components to install

| Component | Where | Notes |
|-----------|-------|-------|
| VirtualMotionTracker | https://github.com/gpsnmeajp/VirtualMotionTracker | Install via vmt_manager.exe; adds entry to openvrpaths.vrpath |
| python-osc | `pip install python-osc` | OSC client for bridge |
| msgpack | `pip install msgpack` | Fast serialization |
| scipy | `pip install scipy` | `Rotation` class for quaternion math |
| SteamVR | Steam store | Must be running for VMT to register devices |

VMT installation registers `driver_vmt.dll` as an external OpenVR driver. SteamVR must be restarted after installation. Room matrix must be set in vmt_manager.exe before tracker positions are meaningful in play space.

---

## What to build (suggested file structure)

```
ios-app/
  PoseStreamer/
    CaptureManager.swift      — AVCaptureSession setup
    PoseExtractor.swift       — Vision requests, keypoint extraction
    UDPSender.swift           — NWConnection UDP to PC
    PoseFrame.swift           — Codable structs for serialization
    ContentView.swift         — Preview + connection UI

windows-bridge/
  bridge.py                   — Main loop: recv UDP, solve, emit OSC
  solver.py                   — Coordinate transform + quaternion solver
  config.py                   — Ports, IP, joint→VMT index mapping
  requirements.txt
```

---

## Known gotchas

- **VMT room matrix**: Must click "Set Room Matrix" in vmt_manager.exe with HMD active before tracker world positions make sense. Without it, trackers appear at origin.
- **iOS orientation**: `AVCaptureSession` frames arrive in landscape-right by default. Pass the correct `CGImagePropertyOrientation` to `VNImageRequestHandler` or keypoints will be rotated.
- **Confidence filtering**: Low-confidence keypoints (occluded limbs, partial frame) should either be dropped or held at last-known value rather than passed through. Jittery low-confidence data is worse than stale data for SteamVR's prediction engine.
- **Frame pacing**: Don't send faster than SteamVR's display rate. 30 fps is fine. Don't queue frames on the bridge side — process latest, drop the rest.
- **NAT / firewall**: On LAN, direct UDP to the PC's local IP works. Windows Defender Firewall will block inbound UDP on first run — allow it for the bridge Python process. Same for VMT / vrserver.exe.
- **VMT index 0 is special**: Some builds of VMT treat index 0 as a potential HMD override. Use indices 0–4 for body trackers and verify in SteamVR that they register as `TrackedDeviceClass_GenericTracker`, not HMD.
- **Coordinate handedness**: VMT `/VMT/Room/Unity` expects Unity left-handed coordinates (X right, Y up, Z forward). Do not apply an additional handedness flip on top — VMT handles Unity→OpenVR internally.
