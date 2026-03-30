import Foundation

/// A single keypoint with normalized position and confidence.
struct Keypoint: Codable {
    let x: Float
    let y: Float
    let c: Float
}

/// All keypoints for one hand.
typealias HandPose = [String: Keypoint]

/// A complete pose frame ready for UDP serialization.
struct PoseFrame: Codable {
    let t: Double              // Unix timestamp
    let body: [String: Keypoint]
    let hands: [String: HandPose]?

    func toJSON() -> Data? {
        try? JSONEncoder().encode(self)
    }
}
