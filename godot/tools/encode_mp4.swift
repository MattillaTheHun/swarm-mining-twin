// Encode Godot Movie Maker output (numbered PNGs + WAV) into an MP4 (H.264 or HEVC video, AAC audio)
// in one pass with AVFoundation. No ffmpeg needed on macOS.
//
//   swiftc -O -o render/encode_mp4 tools/encode_mp4.swift
//   render/encode_mp4 <frames_dir> <fps> <out.mp4> [audio.wav|-] [first] [last] [mbps] [h264|hevc]
//
import AVFoundation
import CoreGraphics
import Foundation
import ImageIO

let args = CommandLine.arguments
guard args.count >= 4 else {
    print("usage: encode_mp4 <frames_dir> <fps> <out.mp4> [audio.wav|-] [first] [last] [mbps] [h264|hevc]")
    exit(1)
}
let dir = URL(fileURLWithPath: args[1])
let fps = Int32(args[2]) ?? 30
let outURL = URL(fileURLWithPath: args[3])
let wavPath = args.count > 4 && args[4] != "-" ? args[4] : nil
var frames = try FileManager.default.contentsOfDirectory(atPath: dir.path).filter { $0.hasSuffix(".png") }.sorted()
let first = args.count > 5 ? Int(args[5]) ?? 0 : 0
let last = args.count > 6 ? min(Int(args[6]) ?? frames.count - 1, frames.count - 1) : frames.count - 1
let mbps = args.count > 7 ? Double(args[7]) ?? 4.0 : 4.0
let codec: AVVideoCodecType = (args.count > 8 && args[8] == "hevc") ? .hevc : .h264
frames = Array(frames[first...last])

func loadImage(_ name: String) -> CGImage? {
    guard let src = CGImageSourceCreateWithURL(dir.appendingPathComponent(name) as CFURL, nil) else { return nil }
    return CGImageSourceCreateImageAtIndex(src, 0, nil)
}

guard let firstImg = loadImage(frames[0]) else { print("cannot read first frame"); exit(1) }
let width = firstImg.width / 2 * 2
let height = firstImg.height / 2 * 2
try? FileManager.default.removeItem(at: outURL)
let writer = try AVAssetWriter(outputURL: outURL, fileType: .mp4)

var compression: [String: Any] = [AVVideoAverageBitRateKey: Int(mbps * 1_000_000)]
if codec == .h264 { compression[AVVideoProfileLevelKey] = AVVideoProfileLevelH264HighAutoLevel }
let vIn = AVAssetWriterInput(mediaType: .video, outputSettings: [
    AVVideoCodecKey: codec, AVVideoWidthKey: width, AVVideoHeightKey: height,
    AVVideoCompressionPropertiesKey: compression,
])
vIn.expectsMediaDataInRealTime = false
let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: vIn, sourcePixelBufferAttributes: [
    kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
    kCVPixelBufferWidthKey as String: width, kCVPixelBufferHeightKey as String: height,
])
writer.add(vIn)

// audio: read the WAV as PCM over the same time range, re-encode to AAC
var reader: AVAssetReader?
var aOut: AVAssetReaderTrackOutput?
var aIn: AVAssetWriterInput?
let startTime = CMTime(value: CMTimeValue(first), timescale: fps)
let duration = CMTime(value: CMTimeValue(frames.count), timescale: fps)
if let wav = wavPath {
    let asset = AVURLAsset(url: URL(fileURLWithPath: wav))
    let sem = DispatchSemaphore(value: 0)
    var track: AVAssetTrack?
    Task { track = try? await asset.loadTracks(withMediaType: .audio).first; sem.signal() }
    sem.wait()
    if let t = track {
        let r = try AVAssetReader(asset: asset)
        r.timeRange = CMTimeRange(start: startTime, duration: duration)
        let o = AVAssetReaderTrackOutput(track: t, outputSettings: [AVFormatIDKey: kAudioFormatLinearPCM])
        r.add(o)
        let i = AVAssetWriterInput(mediaType: .audio, outputSettings: [
            AVFormatIDKey: kAudioFormatMPEG4AAC, AVNumberOfChannelsKey: 2, AVSampleRateKey: 48000,
            AVEncoderBitRateKey: 160_000,
        ])
        i.expectsMediaDataInRealTime = false
        writer.add(i)
        reader = r; aOut = o; aIn = i
    }
}

writer.startWriting()
writer.startSession(atSourceTime: .zero)
reader?.startReading()

let group = DispatchGroup()
if let aIn = aIn, let aOut = aOut {
    group.enter()
    aIn.requestMediaDataWhenReady(on: DispatchQueue(label: "audio")) {
        while aIn.isReadyForMoreMediaData {
            guard let sb = aOut.copyNextSampleBuffer() else { aIn.markAsFinished(); group.leave(); return }
            var timing = CMSampleTimingInfo()
            CMSampleBufferGetSampleTimingInfo(sb, at: 0, timingInfoOut: &timing)
            timing.presentationTimeStamp = CMTimeSubtract(timing.presentationTimeStamp, startTime)
            var shifted: CMSampleBuffer?
            CMSampleBufferCreateCopyWithNewTiming(allocator: nil, sampleBuffer: sb, sampleTimingEntryCount: 1,
                                                  sampleTimingArray: &timing, sampleBufferOut: &shifted)
            if let s = shifted { aIn.append(s) }
        }
    }
}

for (i, name) in frames.enumerated() {
    autoreleasepool {
        while !vIn.isReadyForMoreMediaData { usleep(2000) }
        guard let img = loadImage(name), let pool = adaptor.pixelBufferPool else { return }
        var pb: CVPixelBuffer?
        CVPixelBufferPoolCreatePixelBuffer(nil, pool, &pb)
        guard let buf = pb else { return }
        CVPixelBufferLockBaseAddress(buf, [])
        let ctx = CGContext(data: CVPixelBufferGetBaseAddress(buf), width: width, height: height,
                            bitsPerComponent: 8, bytesPerRow: CVPixelBufferGetBytesPerRow(buf),
                            space: CGColorSpaceCreateDeviceRGB(),
                            bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)!
        ctx.draw(img, in: CGRect(x: 0, y: 0, width: width, height: height))
        CVPixelBufferUnlockBaseAddress(buf, [])
        adaptor.append(buf, withPresentationTime: CMTime(value: CMTimeValue(i), timescale: fps))
        if i % 300 == 0 { print("frame \(i)/\(frames.count)") }
    }
}
vIn.markAsFinished()
group.wait()
let done = DispatchSemaphore(value: 0)
writer.finishWriting { done.signal() }
done.wait()
if writer.status != .completed { print("failed: \(String(describing: writer.error))"); exit(1) }
let size = (try? FileManager.default.attributesOfItem(atPath: outURL.path)[.size] as? Int) ?? 0
print("wrote \(outURL.path)  \(width)x\(height)  \(frames.count) frames  \(String(format: "%.1f", Double(size) / 1e6)) MB")
