from pathlib import Path
p=Path("SkyArc.xcodeproj/project.pbxproj")
s=p.read_text()
for i,file in enumerate(['Cockpit','Airport','FlightAudio'],9):
    ref='C'+str(i).zfill(23)
    build='E'+str(i).zfill(23)
    s=s.replace('C00000000000000000000005); path = App;',ref+',C00000000000000000000005); path = App;')
    s=s.replace('E00000000000000000000006); runOnly',build+',E00000000000000000000006); runOnly')
    s=s.replace(' objects = {',' objects = {\n  '+ref+' = {isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = '+file+'.swift; sourceTree = "<group>"; };\n  '+build+' = {isa = PBXBuildFile; fileRef = '+ref+'; };')
p.write_text(s)
p=Path('App/Engine.swift')
s=p.read_text().replace('final class Session:', '''enum FlightMode: String, CaseIterable {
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
        case .landing: return "轻推摇杆修正落点，挑战距中线 5 米以内。"
        case .explore: return "从空中出发，沿海湾自由飞行。"
        case .race: return "依次穿过 8 道光环，挑战零重试。"
        }
    }
}

extension Snapshot {
    var grounded: Bool { stage == Rolling || stage == Braking || stage == Parked }
}

final class Session:''').replace('    @Published var phase:', '''    @Published private(set) var mode = FlightMode.runway
    @Published private(set) var muted = UserDefaults.standard.bool(forKey:"audioOff")
    @Published var phase:''').replace('    private let flight =', '''    private let audio = FlightAudio()
    private(set) var retryAt: Float = -10
    private let flight =''').replace('    init() { hud = flightUpdate(flight,Stick(),0) }', '''    init() {
        // Optional launch arguments for reproducible simulator smoke tests.
        let args = ProcessInfo.processInfo.arguments
        if let i = args.firstIndex(of:"--mode"), i+1 < args.count,
           let choice = FlightMode(rawValue:args[i+1]) { mode = choice }
        cockpit = args.contains("--cockpit")
        if args.contains("--silent") { muted = true }
        prepare()
        if args.contains("--fly") { toggle() }
    }''').replace('    func toggle() {','''    func mute() {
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

    func toggle() {''').replace('        phase = phase == .flying ? .paused : .flying\n        clear()', '''        if phase == .flying { hud = flightUpdate(flight,Stick(),0) }
        phase = phase == .flying ? .paused : .flying
        clear()
        syncSound()''').replace('        flightReset(flight)','''        prepare()
        syncSound()
    }

    private func prepare() {
        flightBegin(flight,mode.code)
        retryAt = -10''').replace('        frames += 1','''        if state.retries != hud.retries { retryAt = state.seconds }
        if !muted {
            audio.update(speed:state.pose.speed,throttle:input.throttle,grounded:state.grounded)
        }
        frames += 1''').replace('if best == 0 || state.seconds < best {','if mode == .race && (best == 0 || state.seconds < best) {').replace('            phase = .finished\n            clear()', '            phase = .finished\n            clear()\n            syncSound()')
s=s.replace('private let valley, aircraft, ring: Mesh','private let valley, aircraft, ring, wheels, airport: Mesh').replace('        aircraft = Mesh.aircraft(device)','''        airport = Mesh.airport(device)
        wheels = Mesh.wheels(device)
        aircraft = Mesh.aircraft(device)''').replace('test.depthCompareFunction = .lessEqual','test.depthCompareFunction = .greaterEqual')
a=s.index('        let (right,up,forward) =')
b=s.index('        var u = Uniforms',a)
s=s[:a]+'''        let intro = game.phase == .ready && !inside && game.mode == .runway
        let aspect = Float(drawable.texture.width)/Float(drawable.texture.height)
        let pitch = inside ? p.pitch - 0.026 : p.pitch*0.82 - 0.155
        let (right,up,forward) = intro ? axes(0.42,-0.22,0) :
            axes(p.heading,pitch,p.bank*(inside ? 1 : 0.31))
        let cameraUp = axes(p.heading,p.pitch*0.60,0).1
        let behind = axes(p.heading,p.pitch*0.60,0).2
        var eye = inside ? pos+roof*1.78+nose*3 : pos-behind*27+cameraUp*10
        if intro {
            let offset = axes(0.80,0,0).2
            eye = pos - offset*21.2 + V4(0,7.3,0,0)
        }
        eye.y = max(eye.y, groundHeight(eye.x,eye.z)+1.5)
        if abs(eye.x) < 320 && eye.z > -2350 && eye.z < -55 { eye.y = max(eye.y,6.5) }
''' + s[b:]
s=s.replace('gate:.zero,optics:V4(aspect,0.56,0,state.seconds)', 'gate:V4(state.gear,p.speed,0,0),optics:V4(aspect,inside ? 0.50 : 0.56,0,state.seconds)')
s=s.replace('        if !inside { drawMesh(aircraft,3) }\n        drawMesh(valley,1)\n        for i in state.passed..<min(state.passed+3,Int32(RouteLength)) {','''        if !inside {
            drawMesh(aircraft,3)
            if state.gear > 0.01 { drawMesh(wheels,5) }
        }
        if game.mode != .race || p.z < 1300 { drawMesh(airport,4) }
        drawMesh(valley,1)
        let limit = game.mode == .race ? min(state.passed+3,Int32(RouteLength)) : state.passed
        for i in state.passed..<limit {''')
p.write_text(s)
p=Path('App/Platform.swift')
s=p.read_text().replace('        case 8: session?.cockpit.toggle()', '''        case 8: session?.cockpit.toggle()
        case 46: session?.mute()
        case 18...21: session?.select(FlightMode.allCases[Int(event.keyCode)-18])''').replace('    var inside: Bool','    var inside: Bool\n    var mode: FlightMode\n    var phase: Phase').replace('        view.depthStencilPixelFormat = .depth32Float','        view.depthStencilPixelFormat = .depth32Float\n        view.clearDepth = 0')
p.write_text(s)
p=Path('App/Scene.msl')
s=p.read_text().replace('o.position = float4(p,1,1);','o.position = float4(p,0,1);').replace('    if (o.mode == 3) p =','    if (o.mode == 5) p.y *= u.gate.x;\n    if (o.mode == 3 || o.mode == 5) p =').replace('z-0.5,z);','0.24,z);').replace('    } else if (in.mode == 2) {','''    } else if (in.mode == 4) {
        float3 fog = mix(seaMist,haze,pow(saturate(dot(normalize(ray),sun)),2.));
        rgb = in.color*(.72+.36*saturate(n.y));
        if (abs(p.y-5.) < .24) {
            float grain = hash21(floor(p.xz*8.))-.5;
            rgb += grain*.032*(1.-smoothstep(15.,70.,dist));
            float2 delta = p.xz-u.position.xz+float2(1.,1.4);
            float2 groundUV = float2(dot(delta,u.wing.xz),dot(delta,u.nose.xz));
            float wing = length(groundUV/float2(9.,3.9));
            float body = length(groundUV/float2(3.5,10.));
            float occlusion = (1.-smoothstep(.36,1.12,min(wing,body)))*
                              (1.-smoothstep(7.,38.,u.position.y));
            rgb *= 1.-occlusion*.48;
        }
        rgb = mix(rgb,fog,1.-exp(-.000285*dist));
    } else if (in.mode == 2) {''').replace('rgb=float3(1,.69,.26);','rgb=float3(1,.5+.24*saturate(u.gate.y/190.),.21);')
p.write_text(s)
