import Foundation
import Network

/// Sends UDP datagrams to the bridge PC using Apple's Network framework.
class UDPSender: ObservableObject {
    @Published var isConnected = false
    @Published var status = "Disconnected"

    private var connection: NWConnection?
    private let queue = DispatchQueue(label: "udp.sender", qos: .userInteractive)

    func connect(host: String, port: UInt16) {
        disconnect()

        let nwHost = NWEndpoint.Host(host)
        guard let nwPort = NWEndpoint.Port(rawValue: port) else {
            DispatchQueue.main.async { self.status = "Invalid port" }
            return
        }

        let conn = NWConnection(host: nwHost, port: nwPort, using: .udp)

        conn.stateUpdateHandler = { [weak self] state in
            DispatchQueue.main.async {
                guard let self = self else { return }
                switch state {
                case .ready:
                    self.isConnected = true
                    self.status = "Connected to \(host):\(port)"
                case .failed(let error):
                    self.isConnected = false
                    self.status = "Failed: \(error.localizedDescription)"
                case .cancelled:
                    self.isConnected = false
                    self.status = "Disconnected"
                default:
                    break
                }
            }
        }

        conn.start(queue: queue)
        connection = conn
    }

    func disconnect() {
        connection?.cancel()
        connection = nil
        DispatchQueue.main.async {
            self.isConnected = false
            self.status = "Disconnected"
        }
    }

    func send(data: Data) {
        guard let conn = connection else { return }
        conn.send(content: data, completion: .contentProcessed { error in
            if let error = error {
                print("UDP send error: \(error)")
            }
        })
    }
}
