import SwiftUI
import AVFoundation

struct ContentView: View {
    @StateObject private var captureManager = CaptureManager()
    @StateObject private var udpSender = UDPSender()

    @AppStorage("targetIP") private var targetIP = "192.168.1.100"
    @AppStorage("targetPort") private var targetPort = "9000"
    @State private var isStreaming = false

    var body: some View {
        ZStack {
            // Camera preview
            CameraPreview(session: captureManager.session)
                .ignoresSafeArea()

            // Overlay controls
            VStack {
                VStack(spacing: 12) {
                    HStack(spacing: 8) {
                        TextField("IP Address", text: $targetIP)
                            .textFieldStyle(.roundedBorder)
                            .keyboardType(.numbersAndPunctuation)
                            .autocorrectionDisabled()

                        TextField("Port", text: $targetPort)
                            .textFieldStyle(.roundedBorder)
                            .keyboardType(.numberPad)
                            .frame(width: 80)
                    }

                    Button(action: toggleStreaming) {
                        Text(isStreaming ? "Disconnect" : "Connect")
                            .fontWeight(.semibold)
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 8)
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(isStreaming ? .red : .green)
                    .disabled(targetIP.isEmpty)

                    HStack {
                        // Status
                        Text(udpSender.status)
                            .font(.caption)
                            .foregroundColor(.white)

                        Spacer()

                        if isStreaming {
                            // Body detection indicator
                            Circle()
                                .fill(captureManager.bodyDetected ? Color.green : Color.red)
                                .frame(width: 10, height: 10)

                            Text("\(captureManager.fps, specifier: "%.0f") fps")
                                .font(.caption.monospacedDigit())
                                .foregroundColor(.white)
                        }
                    }
                }
                .padding()
                .background(.ultraThinMaterial)
                .clipShape(RoundedRectangle(cornerRadius: 16))
                .padding()

                Spacer()
            }
        }
        .onAppear {
            captureManager.setupSession()
        }
    }

    private func toggleStreaming() {
        if isStreaming {
            captureManager.stopRunning()
            udpSender.disconnect()
            captureManager.udpSender = nil
        } else {
            guard let port = UInt16(targetPort) else { return }
            udpSender.connect(host: targetIP, port: port)
            captureManager.udpSender = udpSender
            captureManager.startRunning()
        }
        isStreaming.toggle()
    }
}

/// UIViewRepresentable wrapper around AVCaptureVideoPreviewLayer for SwiftUI.
struct CameraPreview: UIViewRepresentable {
    let session: AVCaptureSession

    func makeUIView(context: Context) -> PreviewView {
        let view = PreviewView()
        view.previewLayer.session = session
        view.previewLayer.videoGravity = .resizeAspectFill
        return view
    }

    func updateUIView(_ uiView: PreviewView, context: Context) {}

    class PreviewView: UIView {
        override class var layerClass: AnyClass { AVCaptureVideoPreviewLayer.self }
        var previewLayer: AVCaptureVideoPreviewLayer { layer as! AVCaptureVideoPreviewLayer }
    }
}
