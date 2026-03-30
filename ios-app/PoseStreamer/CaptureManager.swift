import AVFoundation
import Vision
import UIKit

/// Manages the camera capture session and runs Vision pose detection on each frame.
class CaptureManager: NSObject, ObservableObject {
    let session = AVCaptureSession()

    @Published var fps: Double = 0
    @Published var bodyDetected = false

    var udpSender: UDPSender?

    private let videoOutput = AVCaptureVideoDataOutput()
    private let processingQueue = DispatchQueue(label: "pose.processing", qos: .userInteractive)
    private let poseExtractor = PoseExtractor()

    // FPS tracking
    private var frameTimestamps: [CFAbsoluteTime] = []

    func setupSession() {
        AVCaptureDevice.requestAccess(for: .video) { [weak self] granted in
            guard granted, let self = self else { return }
            self.configureSession()
        }
    }

    private func configureSession() {
        session.beginConfiguration()
        session.sessionPreset = .medium  // 640x480, sufficient for pose estimation

        // Front camera (selfie-style tracking)
        guard let camera = AVCaptureDevice.default(
            .builtInWideAngleCamera, for: .video, position: .front
        ) else {
            print("No front camera available")
            session.commitConfiguration()
            return
        }

        // Lock to 30fps
        do {
            try camera.lockForConfiguration()
            camera.activeVideoMinFrameDuration = CMTime(value: 1, timescale: 30)
            camera.activeVideoMaxFrameDuration = CMTime(value: 1, timescale: 30)
            camera.unlockForConfiguration()
        } catch {
            print("Could not lock camera config: \(error)")
        }

        guard let input = try? AVCaptureDeviceInput(device: camera) else {
            print("Could not create camera input")
            session.commitConfiguration()
            return
        }

        if session.canAddInput(input) {
            session.addInput(input)
        }

        videoOutput.alwaysDiscardsLateVideoFrames = true
        videoOutput.setSampleBufferDelegate(self, queue: processingQueue)

        if session.canAddOutput(videoOutput) {
            session.addOutput(videoOutput)
        }

        session.commitConfiguration()

        // Prevent screen lock during streaming
        DispatchQueue.main.async {
            UIApplication.shared.isIdleTimerDisabled = true
        }
    }

    func startRunning() {
        processingQueue.async { [weak self] in
            self?.session.startRunning()
        }
    }

    func stopRunning() {
        processingQueue.async { [weak self] in
            self?.session.stopRunning()
        }
        DispatchQueue.main.async {
            UIApplication.shared.isIdleTimerDisabled = false
        }
    }
}

// MARK: - AVCaptureVideoDataOutputSampleBufferDelegate
extension CaptureManager: AVCaptureVideoDataOutputSampleBufferDelegate {

    func captureOutput(
        _ output: AVCaptureOutput,
        didOutput sampleBuffer: CMSampleBuffer,
        from connection: AVCaptureConnection
    ) {
        guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }

        // .right is correct for front camera in portrait orientation
        let handler = VNImageRequestHandler(cvPixelBuffer: pixelBuffer, orientation: .right)

        let bodyRequest = VNDetectHumanBodyPoseRequest()
        let handRequest = VNDetectHumanHandPoseRequest()
        handRequest.maximumHandCount = 2

        do {
            try handler.perform([bodyRequest, handRequest])
        } catch {
            return
        }

        let bodyKeypoints = bodyRequest.results?.first.map {
            poseExtractor.extractBodyKeypoints(from: $0)
        } ?? [:]

        let handKeypoints = handRequest.results.map {
            poseExtractor.extractHandKeypoints(from: $0)
        } ?? nil

        let hasBody = !bodyKeypoints.isEmpty

        // Build and send frame
        if hasBody {
            let frame = PoseFrame(
                t: Date().timeIntervalSince1970,
                body: bodyKeypoints,
                hands: handKeypoints
            )

            if let data = frame.toJSON() {
                udpSender?.send(data: data)
            }
        }

        // Update FPS and body status on main queue
        let now = CFAbsoluteTimeGetCurrent()
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            self.bodyDetected = hasBody
            self.frameTimestamps.append(now)
            // Keep only timestamps from the last second
            self.frameTimestamps = self.frameTimestamps.filter { now - $0 < 1.0 }
            self.fps = Double(self.frameTimestamps.count)
        }
    }
}
