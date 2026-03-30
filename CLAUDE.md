# PoseStreamer — iPhone Full-Body Tracker for SteamVR

## Project Overview

iPhone runs on-device pose estimation (Apple Vision), streams keypoint JSON over UDP to a Windows Python bridge, which emits OSC to VirtualMotionTracker (VMT) → SteamVR sees virtual Vive trackers.

## Architecture

```
iPhone (Swift/Vision) → UDP:9000 → Windows bridge (Python) → OSC:39570 → VMT → SteamVR
```

- `ios-app/PoseStreamer/` — Swift source files for the iOS app
- `windows-bridge/` — Python bridge that translates keypoints to OSC

## iOS App Setup (Xcode on Mac)

1. Open Xcode, create a new project:
   - Template: **App** (iOS)
   - Product Name: **PoseStreamer**
   - Interface: **SwiftUI**
   - Language: **Swift**
   - Deployment Target: **iOS 14.0**
   - Devices: **iPhone**
2. Delete the auto-generated `ContentView.swift` from the project
3. Drag all files from `ios-app/PoseStreamer/` into the Xcode project navigator
   - Ensure "Copy items if needed" is checked
   - Add to target: PoseStreamer
4. In the target's **Info** tab, verify `NSCameraUsageDescription` is present (from Info.plist)
5. Build and run on a **physical iPhone** (Vision pose detection does not work in Simulator)

## Testing the Bridge

```bash
cd windows-bridge
pip install -r requirements.txt

# Terminal 1: start bridge
python bridge.py --verbose

# Terminal 2: send synthetic poses
python test_sender.py --animate
```

Verify: bridge prints tracker positions every second. With `--animate`, positions should oscillate (simulated squatting).

## End-to-End Testing

1. **Windows**: Start SteamVR, ensure VMT is installed and room matrix is set in `vmt_manager.exe`
2. **Windows**: Run `python bridge.py --verbose`
3. **iPhone**: Open PoseStreamer, enter PC's LAN IP, tap Connect
4. **SteamVR**: 5 trackers should appear. Assign roles in VMT Manager:
   - Index 0 → Waist
   - Index 1 → Left Foot
   - Index 2 → Right Foot
   - Index 3 → Left Knee
   - Index 4 → Right Knee
5. Test in VRChat or SteamVR Home

## Critical Technical Details

- **Vision coordinates**: `VNRecognizedPoint.location` uses bottom-left origin, Y-up, [0,1]. The bridge does NOT flip Y.
- **VMT OSC format**: `/VMT/Room/Unity [index, enable, timeoffset, x, y, z, qx, qy, qz, qw]`
- **VMT port**: 39570 (not 39539, which is VMC protocol)
- **iOS orientation**: `.right` (CGImagePropertyOrientation) is correct for front camera in portrait mode
- **Serialization**: JSON for now. Schema: `{"t": timestamp, "body": {"joint_name": {"x", "y", "c"}}, "hands": ...}`

## Known Gotchas

- **Windows Firewall**: Must allow inbound UDP on port 9000 for the Python process
- **VMT room matrix**: Must click "Set Room Matrix" in vmt_manager.exe with HMD active before tracker positions make sense
- **VMT index 0**: Some VMT builds treat index 0 as HMD override. If trackers don't appear correctly, shift all indices +1 in `config.py`
- **Screen lock**: App disables idle timer but if backgrounded, AVCaptureSession stops
- **Thread safety**: All `@Published` property updates dispatch to main queue
- **Frame rate**: Camera locked to 30fps. Don't send faster than SteamVR's refresh rate.
