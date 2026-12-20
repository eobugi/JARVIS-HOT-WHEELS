// EBAY52: native local text recognition, no network or writes.
import Foundation
import Vision
import ImageIO
struct Line: Codable { let text: String; let confidence: Float }
struct Result: Codable { let file: String; let lines: [Line]; let error: String? }
var result: [Result] = []
for argument in CommandLine.arguments.dropFirst() {
    let url = URL(fileURLWithPath: argument)
    do {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.recognitionLanguages = ["en-US"]
        let handler = VNImageRequestHandler(url: url, options: [:])
        try handler.perform([request])
        let lines = (request.results ?? []).compactMap { observation -> Line? in
            guard let candidate = observation.topCandidates(1).first else { return nil }
            return Line(text: candidate.string, confidence: candidate.confidence)
        }
        result.append(Result(file: url.lastPathComponent, lines: lines, error: nil))
    } catch {
        result.append(Result(file: url.lastPathComponent, lines: [], error: "Vision could not read image"))
    }
}
let encoder = JSONEncoder()
let data = try encoder.encode(result)
FileHandle.standardOutput.write(data)
