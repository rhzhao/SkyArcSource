from pathlib import Path
def edit(file,a,b):
    p=Path('App/'+file+'.swift')
    s=p.read_text()
    assert a in s,a
    p.write_text(s.replace(a,b))
def engine(a,b):edit('Engine',a,b)
engine('    @Published var cockpit = false','''    @Published var cockpit = false
    @Published var inspecting = false
    @Published var orbit = V3(2.32,0.24,23)
    @Published var cleanView = false

    func inspect() {
        guard !showAtlas && (phase == .ready || phase == .paused) else { return }
        inspecting.toggle()
        cleanView = false
    }''')
engine('        prepare()\n        if !showAtlas','''        prepare()
        inspecting = args.contains("--studio") && !showAtlas
        if inspecting {
            cleanView = args.contains("--clean")
            if let a = arg("--angle").flatMap(Float.init), a.isFinite { orbit.x = a }
            if let a = arg("--elevation").flatMap(Float.init), a.isFinite { orbit.y = min(1.5,max(-0.6,a)) }
            if let a = arg("--distance").flatMap(Float.init), a.isFinite { orbit.z = min(52,max(12,a)) }
        }
        if !inspecting && !showAtlas''')
engine('        if phase == .flying { toggle() }','''        guard !inspecting else { return }
        if phase == .flying { toggle() }''')
engine('        if phase == .finished { reset() }','''        if inspecting { inspect(); return }
        if phase == .finished { reset() }''')
engine('    private let depth: MTLDepthStencilState','''    private let depth: MTLDepthStencilState
    private let sunPipeline: MTLRenderPipelineState
    private let shadow: MTLTexture''')
engine('        let test = MTLDepthStencilDescriptor()', '''        let sunPass = MTLRenderPipelineDescriptor()
        sunPass.vertexFunction = library.makeFunction(name:"silhouette")
        sunPass.depthAttachmentPixelFormat = .depth16Unorm
        sunPipeline = try device.makeRenderPipelineState(descriptor:sunPass)
        #if os(iOS)
        let resolution = 512
        #else
        let resolution = 1024
        #endif
        let target = MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.depth16Unorm,
            width:resolution,height:resolution,mipmapped:false)
        target.usage = [.renderTarget,.shaderRead]
        target.storageMode = .private
        guard let map = device.makeTexture(descriptor:target) else { throw CocoaError(.featureUnsupported) }
        shadow = map
        let test = MTLDepthStencilDescriptor()''')
engine('    func mtkView(','''    // A tight directional depth map provides self-shadow and a projected
    // silhouette on the airfield. No world-sized texture or CPU readback.
    private func cast(_ u:inout Uniforms, buffer:MTLCommandBuffer) {
        let pass = MTLRenderPassDescriptor()
        pass.depthAttachment.texture = shadow
        pass.depthAttachment.clearDepth = 0
        pass.depthAttachment.loadAction = .clear
        pass.depthAttachment.storeAction = .store
        guard let encoder = buffer.makeRenderCommandEncoder(descriptor:pass) else { return }
        encoder.setRenderPipelineState(sunPipeline)
        encoder.setDepthStencilState(depth)
        func project(_ mesh:Mesh,_ mode:Float) {
            u.optics.z = mode
            encoder.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
            encoder.setVertexBuffer(mesh.vertices,offset:0,index:0)
            encoder.drawIndexedPrimitives(type:.triangle,indexCount:mesh.count,indexType:.uint32,
                                          indexBuffer:mesh.indices,indexBufferOffset:0)
        }
        project(aircraft,3)
        if u.gate.x>0.01 { project(wheels,5) }
        encoder.endEncoding()
    }

    func mtkView(''')
engine('        let p = state.pose, inside = game.cockpit','''        let inspecting = game.inspecting
        let p = state.pose, inside = game.cockpit && !inspecting''')
engine('        let (right,up,forward) = intro ? axes(0.42,-0.22,0) :','''        var (right,up,forward) = intro ? axes(0.42,-0.22,0) :''')
engine('        var u = Uniforms(','''        var tangent:Float = 0.56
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
        var u = Uniforms(''')
engine('optics:V4(aspect,0.56,0,state.seconds)','optics:V4(aspect,tangent,0,state.seconds)')
engine('        guard let enc = buffer.makeRenderCommandEncoder(descriptor:pass) else { return }','''        if u.light.y>0 && u.weather.x<0.98 && (!inside || pos.y<65) { cast(&u,buffer:buffer) }
        guard let enc = buffer.makeRenderCommandEncoder(descriptor:pass) else { return }
        enc.setFragmentTexture(shadow,index:0)''')
edit('Platform','        if session?.showAtlas == true {','''        if let g = session, g.inspecting {
            switch event.keyCode {
            case 9,53,49: g.inspect()
            case 123,124: g.orbit.x += event.keyCode == 123 ? -0.2 : 0.2
            case 125,126: g.orbit.y = min(1.5,max(-0.6,g.orbit.y+(event.keyCode == 125 ? -0.1 : 0.1)))
            case 24,27: g.orbit.z = min(52,max(12,g.orbit.z+(event.keyCode == 24 ? -2 : 2)))
            case 4: g.cleanView.toggle()
            case 17: g.conditions.nextTime(g.hud.seconds)
            case 16: g.conditions.nextWeather()
            default: break
            }
            return
        }
        if session?.showAtlas == true {''')
edit('Platform','        case 5: session?.map()', '''        case 9: session?.inspect()
        case 5: session?.map()''')
edit('Platform','    var region: Int','''    var region: Int
    var inspecting: Bool
    var orbit: V3''')
def ui(a,b):edit('SkyArc',a,b)
ui('conditions:game.conditions,region:game.region)','conditions:game.conditions,region:game.region,inspecting:game.inspecting,orbit:game.orbit)')
ui('if game.cockpit {','if game.cockpit && !game.inspecting {')
ui('} else if !game.showAtlas {','''} else if game.inspecting {
                    ModelView(game:game,small:compact)
                } else if !game.showAtlas {''')
ui('                        if game.phase == .flying {','''                        if game.phase == .ready || game.phase == .paused {
                            action("rotate.3d","赏机",game.inspect)
                        }
                        if game.phase == .flying {''')
ui('.opacity(game.showAtlas ? 0 : 1)\n                    .allowsHitTesting(!game.showAtlas)\n                    .accessibilityHidden(game.showAtlas)','.opacity(game.showAtlas || game.inspecting ? 0 : 1)\n                    .allowsHitTesting(!game.showAtlas && !game.inspecting)\n                    .accessibilityHidden(game.showAtlas || game.inspecting)')
ui('BAY FIELD   /   04','BAY FIELD   /   05')
ui('B  昼夜循环','B  昼夜循环    V  赏机')
