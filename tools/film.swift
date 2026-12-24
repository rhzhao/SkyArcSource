// Encode WebGL frames captured in Chrome. For the coast use node tests/strand.mjs --film and pass --strand.
// Run from the project root on macOS. No interpolation or external assets.
import AVFoundation
import Foundation
import CoreImage

enum CaptureError: Error { case invalid(Int), encoder(String) }
let folder = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
let coast = CommandLine.arguments.contains("--bayside")
let strand = CommandLine.arguments.contains("--strand")
let breakers = CommandLine.arguments.contains("--breakers")
let count = strand || breakers ? 450 : (coast ? 720 : 300)
let prefix = breakers ? ".build/film/235-" : strand ? ".build/film/215-" : (coast ? ".build/bayside/177-" : ".build/movie/146-")
let out = folder.appendingPathComponent(prefix + (breakers ? "breakers.mp4" : strand ? "headland.mp4" : (coast ? "bayside.mp4" : "mist.mp4")))
let width = 1440
let height = 864
let size = CGRect(x: 0, y: 0, width: width, height: height)
let writer = try AVAssetWriter(outputURL: out, fileType: .mp4)
let config: [String: Any] = [
    AVVideoCodecKey: AVVideoCodecType.h264,
    AVVideoWidthKey: width, AVVideoHeightKey: height,
    AVVideoCompressionPropertiesKey: [
        AVVideoAverageBitRateKey: 15_000_000,
        AVVideoMaxKeyFrameIntervalKey: 30,
        AVVideoAllowFrameReorderingKey: false
    ]
]
let input = AVAssetWriterInput(mediaType: .video, outputSettings: config)
input.expectsMediaDataInRealTime = false
let poolConfig: [String: Any] = [
    kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
    kCVPixelBufferWidthKey as String: width, kCVPixelBufferHeightKey as String: height,
    kCVPixelBufferIOSurfacePropertiesKey as String: [:] as [String:Any]
]
let source = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: poolConfig)
writer.add(input)
writer.shouldOptimizeForNetworkUse = true
guard writer.startWriting() else { throw writer.error ?? CaptureError.encoder("start") }
writer.startSession(atSourceTime: .zero)
let context = CIContext(options: [.cacheIntermediates: false])
let space = CGColorSpace(name: CGColorSpace.sRGB)!
for i in 0..<count {
    try autoreleasepool {
        let url = folder.appendingPathComponent(String(format: prefix + "%03d.jpg",i))
        guard let image = CIImage(contentsOf: url), image.extent == size,
              let pool = source.pixelBufferPool else { throw CaptureError.invalid(i) }
        let deadline = Date().addingTimeInterval(15)
        while !input.isReadyForMoreMediaData {
            guard writer.status == .writing, Date() < deadline else { throw writer.error ?? CaptureError.encoder("wait") }
            Thread.sleep(forTimeInterval: 0.005)
        }
        var result: CVPixelBuffer?
        guard CVPixelBufferPoolCreatePixelBuffer(nil, pool, &result) == kCVReturnSuccess,
              let pixels = result else { throw CaptureError.invalid(i) }
        context.render(image, to: pixels, bounds: size, colorSpace: space)
        guard source.append(pixels, withPresentationTime: CMTime(value: Int64(i), timescale: 30))
        else { throw writer.error ?? CaptureError.encoder("append") }
    }
}
input.markAsFinished()
let finished = DispatchSemaphore(value: 0)
writer.finishWriting { finished.signal() }
guard finished.wait(timeout: .now()+30) == .success, writer.status == .completed else {
    throw writer.error ?? CaptureError.encoder("end")
}
print("H.264, \(count) frames, 1440 x 864, 30 fps")
