from pathlib import Path
src=Path('.build/v06')
p=Path('App/Terrain.swift')
s=(src/p.name).read_text()
s=s.replace('struct TerrainCamera {','''// Match the light-space projection in Scene.msl. Snap the lateral origin to
// texel centres so small camera movements don't crawl over stationary scenery.
struct SunRegion {
    let right, up: V3
    let projection: V4
    init(eye: V4, sun: V4, radius: Float, size: Int) {
        let d = V3(sun.x,sun.y,sun.z), e = V3(eye.x,eye.y,eye.z)
        let r = normalize(V3(sun.z,0,-sun.x)), v = cross(d,r)
        let step = radius*2/Float(size)
        func snap(_ x: Float) -> Float { (x/step).rounded()*step }
        right = r
        up = v
        projection = V4(snap(dot(r,e)),snap(dot(v,e)),dot(d,e),radius)
    }
    func intersects(_ center: V3, _ extent: V3) -> Bool {
        let x = abs(dot(right,center)-projection.x) - dot(abs(right),extent)
        let y = abs(dot(up,center)-projection.y) - dot(abs(up),extent)
        return max(x,y) <= projection.w+20 // include tree crowns on tile edges
    }
}

struct TerrainCamera {''')
s=s.replace('        let d = patch.center-eye, e = patch.extent','''        let d = patch.center-eye, e = patch.extent
        func outside(_ n: V3) -> Bool { dot(n,d)+dot(abs(n),e) < -1 }
        if outside(forward) || outside(left) || outside(right) || outside(top) || outside(bottom) { return nil }
        return lod(patch,limit:8192)
    }

    func lod(_ patch:Patch, limit:Float) -> Int? {
        let d = patch.center-eye, e = patch.extent''').replace('''        if distance > 8192*8192 { return nil }
        func outside(_ n: V3) -> Bool { dot(n,d)+dot(abs(n),e) < -1 }
        if outside(forward) || outside(left) || outside(right) || outside(top) || outside(bottom) { return nil }''','''        if distance > limit*limit { return nil }''')
s=s.replace('camera: TerrainCamera) {','camera: TerrainCamera, light: SunRegion? = nil) {')
s=s.replace('            guard let level = camera.level(p) else { continue }','''            // A caster behind the viewer can still shade the visible ground.
            // Keep identical LOD for shared receivers, even in the outer map.
            let level: Int
            if let light {
                guard p.high>1, light.intersects(p.center,p.extent),
                      let index = camera.lod(p,limit:10100) else { continue }
                level = index
            } else {
                guard let index = camera.level(p) else { continue }
                level = index
            }''')
p.write_text(s)
p=Path('App/Engine.swift')
s=(src/p.name).read_text()
s=s[:s.index('private struct Uniforms')]+s[s.index('private func axes'):]
s=s.replace('''    private let sunPipeline: MTLRenderPipelineState
    private let shadow: MTLTexture
    private let queue: MTLCommandQueue''','''    let lighting: Lighting
    let targets: SceneTargets
    let queue: MTLCommandQueue''')
s=s.replace('    init(device: MTLDevice, game: Session) throws {','''    init(device: MTLDevice, game: Session, shaderURL: URL? = nil, profile: RenderProfile? = nil) throws {''')
s=s.replace('guard let url = Bundle.main','guard let url = shaderURL ?? Bundle.main')
s=s.replace('        let desc = MTLRenderPipelineDescriptor()', '''        let quality = profile ?? RenderProfile(device,economy:ProcessInfo.processInfo.arguments.contains("--economy"))
        targets = SceneTargets(device,quality)
        lighting = try Lighting(device,library:library,queue:queue,profile:quality)
        let desc = MTLRenderPipelineDescriptor()
        desc.rasterSampleCount = quality.samples''')
s=s[:s.index('        let sunPass =')]+s[s.index('        let test ='):]
s=s[:s.index('    // A tight directional')]+'''    private func mesh(_ encoder:MTLRenderCommandEncoder, _ mesh:Mesh, _ mode:Float,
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
            u.optics.z = 1
            encoder.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
            terrain.draw(encoder,camera:camera,light:region)
            u.optics.z = 6
            encoder.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
            terrain.drawTrees(encoder)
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
        let state = game.frame(CACurrentMediaTime())
        guard encode(state,to:drawable.texture,buffer:buffer) else {
            if game.problem == nil { DispatchQueue.main.async { self.game.problem = "无法创建场景渲染缓冲" } }
            return
        }
        buffer.present(drawable)
        buffer.commit()
    }

    // Offscreen tests supply deterministic snapshots to this same frame encoder.
    func encode(_ state:Snapshot, to output:MTLTexture, buffer:MTLCommandBuffer, features:UInt32 = 7) -> Bool {
        guard let pass = targets.pass(for:output), let sky = targets.sky else { return false }
'''+s[s.index('        let inspecting = game.inspecting'):]
s=s.replace('drawable.texture.width','output.width').replace('drawable.texture.height','output.height')
s=s[:s.index('        terrain.prepare(eye:')]+'''        let camera = TerrainCamera(eye:eye,right:right,up:up,forward:forward,aspect:aspect,tangent:tangent)
        u.graphics = V4(0,Float(lighting.profile.steps),Float(output.width),Float(features))
        terrain.prepare(eye:eye,buffer:buffer)
        if features & 1 != 0 && u.light.y>0 && u.weather.x<0.98 {
            guard shadows(buffer,camera,&u) else { return false }
        }
        guard lighting.clouds(buffer,&u,sky:sky),
              let enc = buffer.makeRenderCommandEncoder(descriptor:pass) else { return false }
        lighting.bind(enc,sky:sky)
        bindGeometry(enc)
'''+s[s.index('        enc.setRenderPipelineState(pipeline)'):]
s=s[:s.index('        func drawMesh(')]+'''        func drawMesh(_ m: Mesh, _ mode: Float) {
            mesh(enc,m,mode,&u,fragment:true)
        }
'''+s[s.index('        if !inside {'):]
s=s.replace('''        terrain.draw(enc,camera:TerrainCamera(eye:eye,right:right,up:up,forward:forward,
                                               aspect:aspect,tangent:u.optics.y))''','''        terrain.draw(enc,camera:camera)''')
s=s[:s.rindex('        buffer.present(drawable)')]+'''        return true
    }
}
'''
p.write_text(s)
