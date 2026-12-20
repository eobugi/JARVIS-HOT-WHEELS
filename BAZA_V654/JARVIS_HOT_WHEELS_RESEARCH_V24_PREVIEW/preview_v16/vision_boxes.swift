// Local OCR with normalized top-left coordinates. No network.
import Foundation
import Vision
struct Line: Codable { let text: String; let confidence: Float; let box: [Double] }
struct Result: Codable { let file: String; let lines: [Line]; let error: String? }
var results: [Result] = []
for arg in CommandLine.arguments.dropFirst() {
    let url = URL(fileURLWithPath: arg)
    do {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.recognitionLanguages = ["en-US"]
        try VNImageRequestHandler(url: url, options: [:]).perform([request])
        let lines = (request.results ?? []).compactMap { obs -> Line? in
            guard let c = obs.topCandidates(1).first else { return nil }
            let b = obs.boundingBox
            return Line(text: c.string, confidence: c.confidence,
                box: [Double(b.minX), Double(1-b.maxY), Double(b.maxX), Double(1-b.minY)])
        }
        results.append(Result(file: url.lastPathComponent, lines: lines, error: nil))
    } catch {
        results.append(Result(file: url.lastPathComponent, lines: [], error: String(describing:error)))
    }
}
FileHandle.standardOutput.write(try JSONEncoder().encode(results))
