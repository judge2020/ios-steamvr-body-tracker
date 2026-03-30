import Vision

/// Extracts keypoints from Vision pose observations into our serializable format.
class PoseExtractor {

    /// Extract body keypoints that meet the confidence threshold.
    /// Vision's VNRecognizedPoint.location uses bottom-left origin, Y-up, [0,1].
    func extractBodyKeypoints(
        from observation: VNHumanBodyPoseObservation,
        confidenceThreshold: Float = 0.3
    ) -> [String: Keypoint] {
        guard let points = try? observation.recognizedPoints(.all) else {
            return [:]
        }

        var result: [String: Keypoint] = [:]

        for (jointName, point) in points {
            guard point.confidence >= confidenceThreshold else { continue }

            let key = jointName.rawValue.rawValue
            result[key] = Keypoint(
                x: Float(point.location.x),
                y: Float(point.location.y),
                c: Float(point.confidence)
            )
        }

        return result
    }

    /// Extract hand keypoints grouped by chirality ("left" / "right").
    func extractHandKeypoints(
        from observations: [VNHumanHandPoseObservation],
        confidenceThreshold: Float = 0.5
    ) -> [String: HandPose]? {
        guard !observations.isEmpty else { return nil }

        var hands: [String: HandPose] = [:]

        for observation in observations {
            let chirality: String
            switch observation.chirality {
            case .left:  chirality = "left"
            case .right: chirality = "right"
            default:     continue
            }

            guard let points = try? observation.recognizedPoints(.all) else { continue }

            var hand: HandPose = [:]
            for (jointName, point) in points {
                guard point.confidence >= confidenceThreshold else { continue }
                let key = jointName.rawValue.rawValue
                hand[key] = Keypoint(
                    x: Float(point.location.x),
                    y: Float(point.location.y),
                    c: Float(point.confidence)
                )
            }

            if !hand.isEmpty {
                hands[chirality] = hand
            }
        }

        return hands.isEmpty ? nil : hands
    }
}
