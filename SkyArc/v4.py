from pathlib import Path
p=Path("SkyArc.xcodeproj/project.pbxproj")
s=p.read_text()
for i,file in enumerate(['Environment','Atlas','Terrain'],12):
    ref='C'+str(i).zfill(23)
    build='E'+str(i).zfill(23)
    s=s.replace('C00000000000000000000005); path = App;',ref+',C00000000000000000000005); path = App;')
    s=s.replace('E00000000000000000000006); runOnly',build+',E00000000000000000000006); runOnly')
    s=s.replace(' objects = {',' objects = {\n  '+ref+' = {isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = '+file+'.swift; sourceTree = "<group>"; };\n  '+build+' = {isa = PBXBuildFile; fileRef = '+ref+'; };')
p.write_text(s)
p=Path('App/Terrain.swift')
s=p.read_text().replace('    let target: Tile','    let sourceCenter: Tile?\n    let target: Tile').replace('        target = to','        sourceCenter = from\n        target = to').replace('if center?.distance(result.target) == 1 && next.distance(result.target)<=1','if center == result.sourceCenter && next.distance(result.target)<=1')
p.write_text(s)
p=Path('App/Engine.swift')
s=p.read_text().replace('    @Published var cockpit', '''    @Published var conditions = Conditions()
    @Published var showAtlas = false
    @Published private(set) var region = 0
    @Published var cockpit''').replace('        cockpit = args.contains("--cockpit")','''        func arg(_ flag: String) -> String? {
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
        cockpit = args.contains("--cockpit")''').replace('        if args.contains("--fly")','        if !showAtlas && args.contains("--fly")').replace('    func toggle() {','''    func map() {
        if phase == .flying { toggle() }
        showAtlas.toggle()
    }

    func travel(_ destination: Int) {
        guard phase == .ready else { return }
        region = destination
        select(.explore)
        showAtlas = false
    }

    func toggle() {''').replace('        flightBegin(flight,mode.code)','''        flightBegin(flight,mode.code)
        if mode == .explore { flightSetRegion(flight,Int32(region)) }
        conditions.anchor = 0''').replace('    var gate, optics: V4','    var gate, optics, light, weather: V4').replace('    private let valley, aircraft,','    private let terrain: Terrain\n    private let aircraft,').replace('        valley = Mesh.valley(device)','        terrain = Terrain(device)').replace('        guard let enc = buffer.makeRenderCommandEncoder(descriptor:pass) else { return }','').replace('gate:V4(state.gear,p.speed,0,0),optics:V4(aspect,0.56,0,state.seconds))','''gate:V4(state.gear,p.speed,0,0),optics:V4(aspect,0.56,0,state.seconds),
                         light:game.conditions.light(state.seconds),
                         weather:V4(game.conditions.weather.value(at:state.seconds),Float(drawable.texture.height)))
        terrain.prepare(eye:eye,buffer:buffer)
        guard let enc = buffer.makeRenderCommandEncoder(descriptor:pass) else { return }
        enc.setVertexBuffer(terrain.heights,offset:0,index:2)
        var placeholder = V4.zero
        enc.setVertexBytes(&placeholder,length:16,index:3)
        enc.setVertexBuffer(aircraft.vertices,offset:0,index:0)''')
a=s.index('        let rows = Mesh.visibleRows')
b=s.index('        let limit = game.mode',a)
s=s[:a]+'''        uniforms(1)
        terrain.draw(enc,camera:TerrainCamera(eye:eye,right:right,up:up,forward:forward,
                                               aspect:aspect,tangent:u.optics.y))
'''+s[b:]
p.write_text(s)
p=Path('App/Platform.swift')
s=p.read_text().replace('        switch event.keyCode {','''        if session?.showAtlas == true {
            if [5,53].contains(event.keyCode) { session?.map() }
            return
        }
        switch event.keyCode {
        case 5: session?.map()
        case 17: if let g = session { g.conditions.nextTime(g.hud.seconds) }
        case 16: session?.conditions.nextWeather()
        case 11: if let g = session { g.conditions.toggleCycle(g.hud.seconds) }''').replace('    var phase: Phase','    var phase: Phase\n    var conditions: Conditions\n    var region: Int')
p.write_text(s)
