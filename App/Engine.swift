import SwiftUI
import MetalKit

enum Phase { case ready, flying, paused, finished }

enum FlightMode: String, CaseIterable {
    case runway, landing, explore, race

    var code: Int32 {
        switch self {
        case .runway: return Int32(ModeRunway)
        case .landing: return Int32(ModeLanding)
        case .explore: return Int32(ModeExplore)
        case .race: return Int32(ModeRace)
        }
    }

    var title: String {
        switch self {
        case .runway: return "跑道起飞"
        case .landing: return "降落练习"
        case .explore: return "自由飞行"
        case .race: return "穿环计时"
        }
    }

    var icon: String {
        switch self {
        case .runway: return "airplane.departure"
        case .landing: return "airplane.arrival"
        case .explore: return "wind"
        case .race: return "timer"
        }
    }

    var note: String {
        switch self {
        case .runway: return "自动滑跑离地，爬升后自由探索海湾。"
        case .landing: return "微调方向修正落点，挑战距中线 5 米以内。"
        case .explore: return "从空中出发，沿海湾自由飞行。"
        case .race: return "依次穿过 8 道光环，挑战零重试。"
        }
    }
}

extension Snapshot {
    var grounded: Bool { stage == Rolling || stage == Braking || stage == Parked }
}

final class Session: ObservableObject {
    @Published private(set) var mode = FlightMode.runway
    @Published private(set) var muted = UserDefaults.standard.bool(forKey:"audioOff")
    @Published var phase: Phase = .ready
    @Published var conditions = Conditions()
    @Published var showAtlas = false
    @Published private(set) var region = 0
    @Published var cockpit = false
    @Published var hud = Snapshot()
    @Published var fps = 0
    @Published var problem: String?
    @Published private(set) var best = UserDefaults.standard.float(forKey:"bay.best.v1")
    @Published var throttle: Float = 0
    var stick = SIMD2<Float>.zero
    var keys = Set<UInt16>()
    private let audio = FlightAudio()
    private(set) var retryAt: Float = -10
    private let flight = flightCreate()!
    private var last: Double?
    private var hudTime = 0.0, sample = 0.0
    private var frames = 0

    init() {
        // Optional launch arguments for reproducible simulator smoke tests.
        let args = ProcessInfo.processInfo.arguments
        if let i = args.firstIndex(of:"--mode"), i+1 < args.count,
           let choice = FlightMode(rawValue:args[i+1]) { mode = choice }
        func arg(_ flag: String) -> String? {
            guard let i = args.firstIndex(of:flag), i+1 < args.count else { return nil }
            return args[i+1]
        }
        if let w = arg("--weather").flatMap(SkyWeather.init(rawValue:)) { conditions.weather = w }
        if let hour = arg("--hour").flatMap(Float.init), (0..<24).contains(hour) { conditions.hour = hour }
        conditions.cycling = !args.contains("--fixed")
        if let r = arg("--region").flatMap(Int.init), (0..<Int(RegionCount)).contains(r) {
            mode = .explore
            region = r
        }
        showAtlas = args.contains("--atlas")
        cockpit = args.contains("--cockpit")
        if args.contains("--silent") { muted = true }
        prepare()
        if !showAtlas && args.contains("--fly") { toggle() }
    }
    deinit { flightDestroy(flight) }

    func clear() {
        keys.removeAll()
        stick = .zero
        last = nil
        frames = 0
        sample = 0
        fps = 0
    }

    func mute() {
        muted.toggle()
        UserDefaults.standard.set(muted,forKey:"audioOff")
        syncSound()
    }

    private func syncSound() {
        if phase == .flying && !muted { audio.start() } else { audio.stop() }
    }

    func select(_ choice: FlightMode) {
        if phase == .ready {
            mode = choice
            prepare()
        }
    }

    func map() {
        if phase == .flying { toggle() }
        showAtlas.toggle()
    }

    func travel(_ destination: Int) {
        guard phase == .ready else { return }
        region = destination
        select(.explore)
        showAtlas = false
    }

    func toggle() {
        if phase == .finished { reset() }
        if phase == .flying { hud = flightUpdate(flight,Stick(),0) }
        phase = phase == .flying ? .paused : .flying
        clear()
        syncSound()
    }

    func reset() {
        prepare()
        syncSound()
    }

    private func prepare() {
        flightBegin(flight,mode.code)
        if mode == .explore { flightSetRegion(flight,Int32(region)) }
        conditions.anchor = 0
        retryAt = -10
        hud = flightUpdate(flight,Stick(),0)
        throttle = 0
        phase = .ready
        clear()
    }

    func frame(_ now: Double) -> Snapshot {
        guard phase == .flying else { return hud }
        let elapsed = now - (last ?? now)
        last = now
        func held(_ code: UInt16) -> Float { keys.contains(code) ? 1 : 0 }
        let input = Stick(roll: stick.x + held(124)-held(123),
                          pitch: stick.y + held(126)-held(125),
                          throttle: throttle + held(13)-held(1))
        let state = flightUpdate(flight,input,elapsed)
        if state.retries != hud.retries { retryAt = state.seconds }
        if !muted {
            audio.update(speed:state.pose.speed,throttle:input.throttle,grounded:state.grounded)
        }
        frames += 1
        if now - sample >= 1 {
            if sample != 0 { fps = Int((Double(frames)/(now-sample)).rounded()) }
            frames = 0
            sample = now
        }
        if now-hudTime >= 1.0/20 || state.finished != 0 || state.retries != hud.retries {
            hudTime = now
            hud = state
        }
        if state.finished != 0 {
            if mode == .race && (best == 0 || state.seconds < best) {
                best = state.seconds
                UserDefaults.standard.set(best,forKey:"bay.best.v1")
            }
            phase = .finished
            clear()
            syncSound()
        }
        return state
    }
}

private struct Uniforms {
    var eye, right, up, forward: V4
    var position, wing, roof, nose: V4
    var gate, optics, light, weather: V4
}

private func axes(_ heading: Float, _ pitch: Float, _ bank: Float) -> (V4,V4,V4) {
    let x = V3(cos(heading),0,-sin(heading))
    let z = V3(sin(heading)*cos(pitch),sin(pitch),cos(heading)*cos(pitch))
    let y = cross(z,x)
    return (V4(x*cos(bank)-y*sin(bank),0),V4(y*cos(bank)+x*sin(bank),0),V4(z,0))
}

final class Renderer: NSObject, MTKViewDelegate {
    private let pipeline: MTLRenderPipelineState
    private let depth: MTLDepthStencilState
    private let queue: MTLCommandQueue
    private let terrain: Terrain
    private let aircraft, ring, wheels, airport: Mesh
    private let game: Session

    init(device: MTLDevice, game: Session) throws {
        self.game = game
        guard let url = Bundle.main.url(forResource:"Scene",withExtension:"msl"),
              let queue = device.makeCommandQueue() else { throw CocoaError(.fileReadUnknown) }
        self.queue = queue
        let library = try device.makeLibrary(source:String(contentsOf:url, encoding:.utf8),options:nil)
        let desc = MTLRenderPipelineDescriptor()
        desc.vertexFunction = library.makeFunction(name:"scene")
        desc.fragmentFunction = library.makeFunction(name:"paint")
        desc.colorAttachments[0].pixelFormat = .bgra8Unorm
        desc.depthAttachmentPixelFormat = .depth32Float
        pipeline = try device.makeRenderPipelineState(descriptor:desc)
        let test = MTLDepthStencilDescriptor()
        test.depthCompareFunction = .greaterEqual
        test.isDepthWriteEnabled = true
        depth = device.makeDepthStencilState(descriptor:test)!
        terrain = Terrain(device)
        airport = Mesh.airport(device)
        wheels = Mesh.wheels(device)
        aircraft = Mesh.aircraft(device)
        ring = Mesh.ring(device)
        super.init()
    }

    func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}

    func draw(in view: MTKView) {
        guard let pass = view.currentRenderPassDescriptor, let drawable = view.currentDrawable,
              let buffer = queue.makeCommandBuffer() else { return }
        // Sky fills any uncovered pixel. Depth has no consumers after this pass.
        pass.colorAttachments[0].loadAction = .dontCare
        pass.depthAttachment.storeAction = .dontCare

        let state = game.frame(CACurrentMediaTime())
        let p = state.pose, inside = game.cockpit
        let pos = V4(p.x,p.y,p.z,1)
        let (wing,roof,nose) = axes(p.heading,p.pitch,p.bank)
        let intro = game.phase == .ready && !inside && game.mode == .runway
        let aspect = Float(drawable.texture.width)/Float(drawable.texture.height)
        let pitch = inside ? p.pitch : p.pitch*0.82 - 0.155
        let (right,up,forward) = intro ? axes(0.42,-0.22,0) :
            axes(p.heading,pitch,p.bank*(inside ? 1 : 0.31))
        let (_,cameraUp,behind) = axes(p.heading,p.pitch*0.60,0)
        var eye = inside ? pos+roof*1.78+nose*3 : pos-behind*27+cameraUp*10
        if intro {
            let offset = axes(0.80,0,0).2
            eye = pos - offset*21.2 + V4(0,7.3,0,0)
        }
        eye.y = max(eye.y, groundHeight(eye.x,eye.z)+1.5)
        if abs(eye.x) < 320 && eye.z > -2350 && eye.z < -55 { eye.y = max(eye.y,6.5) }
        var u = Uniforms(eye:eye,right:right,up:up,forward:forward,
                         position:pos,wing:wing,roof:roof,nose:nose,
                         gate:V4(state.gear,p.speed,0,0),optics:V4(aspect,0.56,0,state.seconds),
                         light:game.conditions.light(state.seconds),
                         weather:V4(game.conditions.weather.value(at:state.seconds),Float(drawable.texture.height)))
        terrain.prepare(eye:eye,buffer:buffer)
        guard let enc = buffer.makeRenderCommandEncoder(descriptor:pass) else { return }
        enc.setVertexBuffer(terrain.heights,offset:0,index:2)
        var placeholder = V4.zero
        enc.setVertexBytes(&placeholder,length:16,index:3)
        enc.setVertexBuffer(aircraft.vertices,offset:0,index:0)
        enc.setRenderPipelineState(pipeline)
        enc.setDepthStencilState(depth)
        func uniforms(_ mode: Float) {
            u.optics.z = mode
            enc.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
            enc.setFragmentBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
        }
        func drawMesh(_ mesh: Mesh, _ mode: Float, start: Int = 0, count: Int? = nil) {
            uniforms(mode)
            enc.setVertexBuffer(mesh.vertices,offset:0,index:0)
            enc.drawIndexedPrimitives(type:.triangle,indexCount:count ?? mesh.count,indexType:.uint32,
                                      indexBuffer:mesh.indices,indexBufferOffset:start*MemoryLayout<UInt32>.stride)
        }
        if !inside {
            drawMesh(aircraft,3)
            if state.gear > 0.01 { drawMesh(wheels,5) }
        }
        let spread = (abs(right.z)*aspect+abs(up.z))*u.optics.y
        if !(forward.z > spread && eye.z > -55) && !(forward.z < -spread && eye.z < -2350) {
            drawMesh(airport,4)
        }
        uniforms(1)
        terrain.draw(enc,camera:TerrainCamera(eye:eye,right:right,up:up,forward:forward,
                                               aspect:aspect,tangent:u.optics.y))
        let limit = game.mode == .race ? min(state.passed+3,Int32(RouteLength)) : state.passed
        for i in state.passed..<limit {
            let g = routeGate(i)
            u.gate = V4(g.x,g.y,g.z,g.radius)
            drawMesh(ring,2)
        }
        uniforms(0)
        enc.drawPrimitives(type:.triangle,vertexStart:0,vertexCount:3)
        enc.endEncoding()
        buffer.present(drawable)
        buffer.commit()
    }
}
