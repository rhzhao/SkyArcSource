import Foundation
import AVFoundation
import Accelerate

// Feed raw frames directly from the offscreen Metal path. No screen capture.
let path = CommandLine.arguments[1]
let width = Int(CommandLine.arguments[2])!
let height = width*9/16
let target = URL(fileURLWithPath:path)
precondition(!FileManager.default.fileExists(atPath:path))
let movie = try AVAssetWriter(outputURL:target,fileType:.mp4)
let track = AVAssetWriterInput(mediaType:.video,outputSettings:[
    AVVideoCodecKey:AVVideoCodecType.h264,AVVideoWidthKey:width,AVVideoHeightKey:height,
    AVVideoCompressionPropertiesKey:[AVVideoAverageBitRateKey:17_500_000, AVVideoMaxKeyFrameIntervalKey:30]
])
track.expectsMediaDataInRealTime = false
let link = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput:track,sourcePixelBufferAttributes:[
    kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA,
    kCVPixelBufferWidthKey as String:width,kCVPixelBufferHeightKey as String:height,
    kCVPixelBufferIOSurfacePropertiesKey as String:[:] as [String:String]
])
movie.add(track)
guard movie.startWriting() else{fatalError(String(describing:movie.error))}
movie.startSession(atSourceTime:.zero)
let count=width*height*4
let input=FileHandle.standardInput
var order:[UInt8]=[2,1,0,3]
for i in 0..<900 {
    autoreleasepool {
        var bytes=input.readData(ofLength:count)
        while bytes.count<count {
            let more=input.readData(ofLength:count-bytes.count)
            precondition(!more.isEmpty,"unexpected EOF at frame \(i)")
            bytes.append(more)
        }
        var p:CVPixelBuffer?
        precondition(CVPixelBufferPoolCreatePixelBuffer(nil,link.pixelBufferPool!,&p)==kCVReturnSuccess)
        let pix=p!
        CVPixelBufferLockBaseAddress(pix,[])
        var dest=vImage_Buffer(data:CVPixelBufferGetBaseAddress(pix),height:vImagePixelCount(height),width:vImagePixelCount(width),rowBytes:CVPixelBufferGetBytesPerRow(pix))
        bytes.withUnsafeMutableBytes{ buf in
            var src=vImage_Buffer(data:buf.baseAddress,height:vImagePixelCount(height),width:vImagePixelCount(width),rowBytes:width*4)
            precondition(vImagePermuteChannels_ARGB8888(&src,&dest,&order,0)==kvImageNoError)
        }
        CVPixelBufferUnlockBaseAddress(pix,[])
        while !track.isReadyForMoreMediaData {
            if movie.status == .failed {fatalError(String(describing:movie.error))}
            Thread.sleep(forTimeInterval:0.001)
        }
        if !link.append(pix,withPresentationTime:CMTime(value:Int64(i),timescale:30)){fatalError(String(describing:movie.error))}
    }
}
track.markAsFinished()
let done=DispatchSemaphore(value:0)
movie.finishWriting{done.signal()}
done.wait()
precondition(movie.status == .completed, String(describing:movie.error))
let asset = AVURLAsset(url: target)
let it = try AVAssetReader(asset:asset)
let video = asset.tracks(withMediaType:.video)[0]
let output = AVAssetReaderTrackOutput(track:video,outputSettings:[kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA])
it.add(output)
precondition(it.startReading())
var frames=0
while let sample=output.copyNextSampleBuffer(){
    let t=CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(sample))
    precondition(abs(t-Double(frames)/30)<0.0001)
    frames+=1
}
precondition(frames==900 && it.status == .completed)
print("Verified decode and timestamps",frames,video.naturalSize,asset.duration.seconds)
