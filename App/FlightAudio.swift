import AVFoundation
import os

/// Game controls never wait for the audio device to open. Muting uses stop(),
/// so paused or muted sessions do not keep generating silent buffers.
final class FlightAudio {
    private let mixer = JetMixer()
    private let queue = DispatchQueue(label: "SkyArc.FlightAudio", qos: .userInitiated)
    // Engine lifetime and pause cancellation are confined to queue.
    private var engine: AVAudioEngine?
    private var generation = 0

    init() {}

    func start() {
        queue.async { [self] in
            generation &+= 1
            do {
                #if os(iOS)
                // Honor the silent switch and mix with music from other apps.
                try AVAudioSession.sharedInstance().setCategory(.ambient)
                #endif
                if engine == nil {
                    let graph = AVAudioEngine()
                    guard let format = AVAudioFormat(standardFormatWithSampleRate: 48_000,
                                                     channels: 1) else { return }
                    let source = AVAudioSourceNode(format: format) { [mixer] _, _, frames, buffers in
                        guard let data = buffers.pointee.mBuffers.mData else { return noErr }
                        mixer.render(data.assumingMemoryBound(to: Float.self), count: Int(frames))
                        return noErr
                    }
                    graph.attach(source)
                    graph.connect(source, to: graph.mainMixerNode, format: format)
                    engine = graph
                }
                if let engine, !engine.isRunning { try engine.start() }
                mixer.controls.withLock { $0.gain = 1 }
            } catch {
                // Audio output may be unavailable. Gameplay can continue and
                // a later unmute/resume will attempt a fresh connection.
                engine?.stop()
                engine = nil
                mixer.controls.withLock { $0.gain = 0 }
                print("SkyArc audio unavailable: \(error.localizedDescription)")
            }
        }
    }

    func update(speed: Float, throttle: Float, grounded: Bool) {
        let velocity = speed.isFinite ? min(1, max(0, speed / 234)) : 0
        let lever = throttle.isFinite ? min(1, max(0, (throttle + 1) * 0.5)) : 0
        mixer.controls.withLock {
            $0.speed = velocity
            $0.power = 0.72 * lever + 0.28 * velocity
            $0.roll = grounded ? min(1, velocity * 3) : 0
        }
    }

    func stop() {
        queue.async { [self] in
            generation &+= 1
            let request = generation
            mixer.controls.withLock { $0.gain = 0 }
            // Allow the fade and buffered samples to finish before pausing.
            queue.asyncAfter(deadline: .now() + .milliseconds(95)) { [self] in
                guard generation == request else { return }
                engine?.pause()
            }
        }
    }
}

private struct SoundControls: Sendable {
    var speed: Float = 0
    var power: Float = 0
    var roll: Float = 0
    var gain: Float = 0
}

private final class JetMixer {
    let controls = OSAllocatedUnfairLock(initialState: SoundControls())
    // Everything except controls is owned by the source node's render callback.
    private var target = SoundControls()
    private var synth = JetSynth()

    func render(_ output: UnsafeMutablePointer<Float>, count: Int) {
        // Only try once per block. On contention, keep the previous targets.
        if let next = controls.withLockIfAvailable({ $0 }) { target = next }
        synth.fill(output, count: count, target: target)
    }
}

/// Procedural mono source at 48 kHz. The main mixer handles device conversion.
private struct JetSynth {
    private var state = SoundControls()
    private var seed: UInt32 = 0x5f23b1
    private var bass: Float = 0, body: Float = 0, air: Float = 0, gust: Float = 0
    private var rumble: Float = 0, road: Float = 0, wheel: Float = 0
    private var fan: Float = 0, whine: Float = 0

    @inline(__always)
    private mutating func noise() -> Float {
        seed ^= seed << 13
        seed ^= seed >> 17
        seed ^= seed << 5
        return Float(Int32(bitPattern: seed)) * (1 / 2_147_483_648)
    }

    mutating func fill(_ output: UnsafeMutablePointer<Float>, count: Int, target: SoundControls) {
        let cycle = Float.pi * 2
        for n in 0..<count {
            // Different response times for turbine spool, air, tires and gain.
            state.power += (target.power - state.power) * 0.00008
            state.speed += (target.speed - state.speed) * 0.00026
            state.roll += (target.roll - state.roll) * 0.00065
            state.gain += (target.gain - state.gain) * 0.0035

            let p = state.power, v = state.speed
            let flow = noise()
            bass += (flow - bass) * 0.008
            body += (flow - body) * (0.055 + 0.08 * p)
            air += (flow - air) * 0.47
            gust += (flow - gust) * 0.00044
            let roar = (body - bass) * (0.065 + 0.31 * p)
            let wind = (air - body) * (0.004 + 0.14 * v * v) * (1 + gust * 4)

            // A low rotating buzz and a quieter high overtone drift independently.
            fan += (60 + 95 * p + 14 * gust) * (cycle / 48_000)
            whine += (490 + 955 * p + 42 * gust + 9 * body) * (cycle / 48_000)
            if fan >= cycle { fan -= cycle }
            if whine >= cycle { whine -= cycle }
            let motor = sinf(fan) * (0.009 + 0.015 * p) + sinf(whine) * (0.003 + 0.006 * p)

            // Low road vibration with periodic, softened pavement joints.
            wheel += v * (11 / 48_000)
            if wheel >= 1 { wheel -= 1 }
            road += (noise() - road) * 0.027
            rumble += (road - rumble) * 0.005
            let joints = max(0, 1 - wheel * 10)
            let tires = (road - rumble) * state.roll * (0.58 + 0.72 * joints * joints)
            let sample = (roar + wind + motor + tires) * 0.77
            output[n] = min(0.65, max(-0.65, sample)) * state.gain
        }
    }
}
