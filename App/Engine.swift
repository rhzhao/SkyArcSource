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
    @Published var inspecting = false
    @Published var orbit = V3(2.32,0.24,23)
    @Published var cleanView = false

    func inspect() {
        guard !showAtlas && (phase == .ready || phase == .paused) else { return }
        inspecting.toggle()
        cleanView = false
    }
    @Published var hud = Snapshot()
    @Published var fps = 0
    @Published var problem: String?
    @Published private(set) var best = UserDefaults.standard.float(forKey:"bay.best.v1")
    // Normalized stick value -1...1 corresponds to the UI's 0...100%.
    @Published private(set) var throttle: Float = 0
    var thrustPercent: Int { Int(((1+throttle)*50).rounded()) }
    func setPower(_ x: Float) {
        guard phase == .flying, x.isFinite else { return }
        let value = max(-1,min(1,x))
        if throttle != value { throttle = value }
    }
    func gear(_ command: Int) {
        guard phase == .flying else { return }
        flightSetGear(flight,Int32(command))
        hud = flightUpdate(flight,Stick(),0)
    }

    func press(_ code: UInt16) {
        guard phase == .flying else { return }
        switch code {
        case 32: gear(GearUp)
        case 38: gear(GearDown)
        case 0: gear(GearAuto)
        case 24: setPower(1)
        case 27: setPower(-1)
        case 13,1,123...126:
            if keys.insert(code).inserted && (code == 13 || code == 1) {
                setPower(throttle + (code == 13 ? 0.04 : -0.04))
            }
        default: break
        }
    }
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
        inspecting = args.contains("--studio") && !showAtlas
        if inspecting {
            cleanView = args.contains("--clean")
            if let a = arg("--angle").flatMap(Float.init), a.isFinite { orbit.x = a }
            if let a = arg("--elevation").flatMap(Float.init), a.isFinite { orbit.y = min(1.5,max(-0.6,a)) }
            if let a = arg("--distance").flatMap(Float.init), a.isFinite { orbit.z = min(52,max(12,a)) }
        }
        if !inspecting && !showAtlas && args.contains("--fly") { toggle() }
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
        guard !inspecting else { return }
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
        if inspecting { inspect(); return }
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

    func frame(_ now: Double, city: BayCity? = nil) -> Snapshot {
        guard phase == .flying else { return hud }
        let elapsed = now - (last ?? now)
        last = now
        func held(_ code: UInt16) -> Float { keys.contains(code) ? 1 : 0 }
        let powerChange = held(13)-held(1)
        if powerChange != 0 {
            setPower(throttle + powerChange*Float(min(1.0/15,max(0,elapsed)))*0.84)
        }
        let input = Stick(roll: stick.x + held(124)-held(123),
                          pitch: stick.y + held(125)-held(126),
                          throttle: throttle)
        var state = flightUpdate(flight,input,elapsed)
        if let city, state.stage == Airborne && state.pose.y < 245 {
            let p = state.pose, end = V3(p.x,p.y,p.z)
            if city.intersects(end) { state = flightCityContact(flight) }
        }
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

private func axes(_ heading: Float, _ pitch: Float, _ bank: Float) -> (V4,V4,V4) {
    let x = V3(cos(heading),0,-sin(heading))
    let z = V3(sin(heading)*cos(pitch),sin(pitch),cos(heading)*cos(pitch))
    let y = cross(z,x)
    return (V4(x*cos(bank)-y*sin(bank),0),V4(y*cos(bank)+x*sin(bank),0),V4(z,0))
}

final class Renderer: NSObject, MTKViewDelegate {
    private let pipeline: MTLRenderPipelineState
    private let depth: MTLDepthStencilState
    let lighting: Lighting
    let targets: SceneTargets
    let queue: MTLCommandQueue
    private let terrain: Terrain
    private let city: BayCity
    private let aircraft, ring, wheels, airport: Mesh
    private let game: Session

    init(device: MTLDevice, game: Session, shaderURL: URL? = nil, profile: RenderProfile? = nil) throws {
        self.game = game
        guard let url = shaderURL ?? Bundle.main.url(forResource:"Scene",withExtension:"msl"),
              let queue = device.makeCommandQueue() else { throw CocoaError(.fileReadUnknown) }
        self.queue = queue
        let library = try device.makeLibrary(source:String(contentsOf:url, encoding:.utf8),options:nil)
        let quality = profile ?? RenderProfile(device,economy:ProcessInfo.processInfo.arguments.contains("--economy"))
        targets = SceneTargets(device,quality)
        lighting = try Lighting(device,library:library,queue:queue,profile:quality)
        let desc = MTLRenderPipelineDescriptor()
        desc.rasterSampleCount = quality.samples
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
        city = BayCity(device)
        airport = Mesh.airport(device)
        wheels = Mesh.wheels(device)
        aircraft = Mesh.aircraft(device)
        ring = Mesh.ring(device)
        super.init()
    }

    private func mesh(_ encoder:MTLRenderCommandEncoder, _ mesh:Mesh, _ mode:Float,
                      _ u:inout Uniforms, fragment:Bool = false) {
        u.optics.z = mode
        encoder.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
        if fragment { encoder.setFragmentBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1) }
        encoder.setVertexBuffer(mesh.vertices,offset:0,index:0)
        encoder.drawIndexedPrimitives(type:.triangle,indexCount:mesh.count,indexType:mesh.indexType,
                                      indexBuffer:mesh.indices,indexBufferOffset:0)
    }

    private func bindGeometry(_ encoder:MTLRenderCommandEncoder) {
        encoder.setVertexBuffer(terrain.heights,offset:0,index:2)
        var placeholder = V4.zero
        encoder.setVertexBytes(&placeholder,length:16,index:3)
        encoder.setVertexBuffer(aircraft.vertices,offset:0,index:0)
    }

    private func shadows(_ buffer:MTLCommandBuffer, _ camera:TerrainCamera, _ u:inout Uniforms) -> Bool {
        let near = SunRegion(eye:u.eye,sun:u.light,radius:1088,size:lighting.close.width)
        let far = SunRegion(eye:u.eye,sun:u.light,radius:8400,size:lighting.distant.width)
        u.closeSun = near.projection
        u.distantSun = far.projection
        guard let local = lighting.beginShadow(buffer,map:lighting.local,depth:depth) else { return false }
        mesh(local,aircraft,3,&u)
        if u.gate.x>0.01 { mesh(local,wheels,5,&u) }
        local.endEncoding()
        func landscape(_ region:SunRegion,_ map:MTLTexture,_ layer:Float) -> Bool {
            guard let encoder = lighting.beginShadow(buffer,map:map,depth:depth) else { return false }
            u.graphics.x = layer
            bindGeometry(encoder)
            if region.intersects(V3(0,40,-1200),V3(325,46,1160)) { mesh(encoder,airport,4,&u) }
            u.optics.z = 7
            encoder.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
            city.draw(encoder,camera:camera,light:region,visibility:camera.visibility)
            u.optics.z = 1
            encoder.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
            terrain.draw(encoder,camera:camera,light:region)
            u.optics.z = 6
            encoder.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
            terrain.drawTrees(encoder,camera:camera,light:region)
            encoder.endEncoding()
            return true
        }
        guard landscape(near,lighting.close,1), landscape(far,lighting.distant,2) else { return false }
        u.graphics.x = 0
        return true
    }

    func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}

    func draw(in view: MTKView) {
        guard let drawable = view.currentDrawable, let buffer = queue.makeCommandBuffer() else { return }
        let state = game.frame(CACurrentMediaTime(),city:city)
        guard encode(state,to:drawable.texture,buffer:buffer) else {
            if game.problem == nil { DispatchQueue.main.async { self.game.problem = "无法创建场景渲染缓冲" } }
            return
        }
        buffer.present(drawable)
        buffer.commit()
    }

    // Offscreen tests supply deterministic snapshots to this same frame encoder.
    // Low bits enable shadows, volumes, relief. Tests can mask the visible
    // city (8), forest (16) or fine mountain surface (32) for A/B comparisons.
    func encode(_ state:Snapshot, to output:MTLTexture, buffer:MTLCommandBuffer, features:UInt32 = 7) -> Bool {
        guard let pass = targets.pass(for:output), let sky = targets.sky else { return false }
        let inspecting = game.inspecting
        let p = state.pose, inside = game.cockpit && !inspecting
        let pos = V4(p.x,p.y,p.z,1)
        let (wing,roof,nose) = axes(p.heading,p.pitch,p.bank)
        let intro = game.phase == .ready && !inside && game.mode == .runway
        let aspect = Float(output.width)/Float(output.height)
        let pitch = inside ? p.pitch : p.pitch*0.82 - 0.155
        var (right,up,forward) = intro ? axes(0.42,-0.22,0) :
            axes(p.heading,pitch,p.bank*(inside ? 1 : 0.31))
        let (_,cameraUp,behind) = axes(p.heading,p.pitch*0.60,0)
        var eye = inside ? pos+roof*1.78+nose*3 : pos-behind*27+cameraUp*10
        if intro {
            let offset = axes(0.80,0,0).2
            eye = pos - offset*21.2 + V4(0,7.3,0,0)
        }
        eye.y = max(eye.y, groundHeight(eye.x,eye.z)+1.5)
        if abs(eye.x) < 320 && eye.z > -2350 && eye.z < -55 { eye.y = max(eye.y,6.5) }
        var tangent:Float = 0.56
        if inspecting {
            let orbit = game.orbit
            tangent = max(0.285,0.465/aspect)
            let axis = axes(p.heading+orbit.x,-orbit.y,0).2
            let center = pos + V4(0,0.46,0,0) + nose*0.66
            eye = center-axis*orbit.z
            eye.y = max(eye.y,groundHeight(eye.x,eye.z)+0.85)
            if abs(eye.x)<320 && eye.z > -2350 && eye.z < -55 { eye.y = max(eye.y,5.55) }
            let actual = asin((center.y-eye.y)/simd_length(center-eye))
            (right,up,forward) = axes(p.heading+orbit.x,actual,0)
        }
        var u = Uniforms(eye:eye,right:right,up:up,forward:forward,
                         position:pos,wing:wing,roof:roof,nose:nose,
                         gate:V4(state.gear,p.speed,0,0),optics:V4(aspect,tangent,0,state.seconds),
                         light:game.conditions.light(state.seconds),
                         weather:V4(game.conditions.weather.value(at:state.seconds),Float(output.height)))
        let limit = TerrainCamera.cutoff(rain:u.weather.y,mist:u.weather.z)
        let camera = TerrainCamera(eye:eye,right:right,up:up,forward:forward,aspect:aspect,tangent:tangent,
                                   visibility:limit,economy:lighting.profile.steps <= 16)
        u.range = V4(limit,camera.fineLimit,0,0)
        u.graphics = V4(0,Float(lighting.profile.steps),Float(output.width),Float(features))
        terrain.prepare(eye:eye,buffer:buffer)
        if features & 1 != 0 && u.light.y>0 && u.weather.x<0.98 {
            guard shadows(buffer,camera,&u) else { return false }
        }
        guard lighting.clouds(buffer,&u,sky:sky),
              let enc = buffer.makeRenderCommandEncoder(descriptor:pass) else { return false }
        lighting.bind(enc,sky:sky)
        bindGeometry(enc)
        enc.setRenderPipelineState(pipeline)
        enc.setDepthStencilState(depth)
        func uniforms(_ mode: Float) {
            u.optics.z = mode
            enc.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
            enc.setFragmentBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
        }
        func drawMesh(_ m: Mesh, _ mode: Float) {
            mesh(enc,m,mode,&u,fragment:true)
        }
        if !inside {
            drawMesh(aircraft,3)
            if state.gear > 0.01 { drawMesh(wheels,5) }
        }
        let field = V3(0,40,-1200), fieldSize = V3(325,46,1160)
        if camera.sees(field,fieldSize) && simd_length_squared(simd_max(abs(camera.eye-field)-fieldSize,.zero)) < limit*limit {
            drawMesh(airport,4)
        }
        uniforms(7)
        if features & 8 == 0 { city.draw(enc,camera:camera,light:nil,visibility:camera.visibility) }
        uniforms(1)
        terrain.draw(enc,camera:camera,fine:features & 32 == 0)
        uniforms(6)
        if features & 16 == 0 { terrain.drawTrees(enc,camera:camera) }
        let gateLimit = game.mode == .race ? min(state.passed+3,Int32(RouteLength)) : state.passed
        for i in state.passed..<gateLimit {
            let g = routeGate(i)
            u.gate = V4(g.x,g.y,g.z,g.radius)
            drawMesh(ring,2)
        }
        uniforms(0)
        enc.drawPrimitives(type:.triangle,vertexStart:0,vertexCount:3)
        enc.endEncoding()
        return true
    }
}
