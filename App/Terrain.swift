import Metal
import simd
import os

// One 1024 m tile has 32 intervals. Edge samples are shared by all four
// topologies, including at a boundary between the finest and coarsest LOD.
struct Tile: Equatable, Sendable {
    static let radius = 9, side = radius*2+1, capacity = side*side
    static let span: Float = 1024, stride = 1090 // 33² halfs, padded to 4 bytes
    static let bytes = stride * 2
    let x, z: Int
    init(_ x: Int, _ z: Int) { self.x=x; self.z=z }
    init(eye: V4) { self.init(Int(floor(eye.x/Self.span)),Int(floor(eye.z/Self.span))) }
    var origin: SIMD2<Float> { SIMD2(Float(x),Float(z))*Self.span }
    var slot: Int {
        let n = Self.side
        return ((z % n + n) % n)*n + ((x % n + n) % n)
    }
    func distance(_ b: Tile) -> Int { max(abs(x-b.x),abs(z-b.z)) }
    func incoming(from old: Tile?) -> [Tile] {
        var list = [Tile]()
        for j in -Self.radius...Self.radius {
            for i in -Self.radius...Self.radius {
                let tile = Tile(x+i,z+j)
                if let old, old.distance(tile) <= Self.radius { continue }
                list.append(tile)
            }
        }
        return list
    }

    func sample(into p: UnsafeMutablePointer<UInt16>) -> Patch {
        var lo: Float = 3000, hi: Float = 0
        let o = origin
        for j in 0...32 {
            let z = o.y + Float(j*32)
            for i in 0...32 {
                let h = groundHeight(o.x+Float(i*32),z)
                // 1/16 m fixed point preserves exact seams. Decoded by Metal.
                p[j*33+i] = UInt16(clamping:Int(h*16+0.5))
                lo = min(lo,h)
                hi = max(hi,h)
            }
        }
        p[1089] = 0
        return Patch(tile:self, low:lo-1, high:hi+1)
    }

    static func indices(level: Int) -> [UInt16] {
        let d = 1 << level
        var indices = [UInt16]()
        func triangle(_ a: Int,_ b: Int,_ c: Int) {
            indices.append(UInt16(a))
            indices.append(UInt16(b))
            indices.append(UInt16(c))
        }
        for j in Swift.stride(from:0,to:32,by:d) {
            for i in Swift.stride(from:0,to:32,by:d) {
                let a = j*33+i, b = a+33*d, c = b+d, e = a+d
                if d == 1 || (i>0 && j>0 && i+d<32 && j+d<32) {
                    triangle(a,b,e)
                    triangle(e,b,c)
                    continue
                }
                // Boundary cells are triangle fans. Only edges on the tile
                // perimeter retain unit spacing. Interior edges span d samples.
                let middle = a + d*17
                func edge(_ start: Int,_ step: Int,_ fine: Bool) {
                    if fine {
                        for k in 0..<d { triangle(middle,start+k*step,start+(k+1)*step) }
                    } else { triangle(middle,start,start+d*step) }
                }
                edge(a,33,i==0)
                edge(b,1,j+d==32)
                edge(c,-33,i+d==32)
                edge(e,-1,j==0)
            }
        }
        return indices
    }
}

struct Patch: Sendable {
    let tile: Tile
    let low, high: Float
    var center: V3 { V3(tile.origin.x+512,(low+high)*0.5,tile.origin.y+512) }
    var extent: V3 { V3(512,(high-low)*0.5,512) }
}

// Match the light-space projection in Scene.msl. Snap the lateral origin to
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

struct TerrainCamera {
    let eye, forward, left, right, top, bottom: V3
    init(eye: V4, right: V4, up: V4, forward: V4, aspect: Float, tangent: Float) {
        self.eye = V3(eye.x,eye.y,eye.z)
        let f = V3(forward.x,forward.y,forward.z)
        let r = V3(right.x,right.y,right.z)
        let u = V3(up.x,up.y,up.z)
        self.forward = f
        self.left = f*(tangent*aspect)+r
        self.right = f*(tangent*aspect)-r
        top = f*tangent-u
        bottom = f*tangent+u
    }
    func level(_ patch: Patch) -> Int? {
        let d = patch.center-eye, e = patch.extent
        func outside(_ n: V3) -> Bool { dot(n,d)+dot(abs(n),e) < -1 }
        if outside(forward) || outside(left) || outside(right) || outside(top) || outside(bottom) { return nil }
        return lod(patch,limit:8192)
    }

    func lod(_ patch:Patch, limit:Float) -> Int? {
        let d = patch.center-eye, e = patch.extent
        let closest = simd_max(abs(d)-e,.zero)
        let distance = simd_length_squared(closest)
        if distance > limit*limit { return nil }
        if distance < 1500*1500 { return 0 }
        if distance < 3200*3200 { return 1 }
        if distance < 5200*5200 { return 2 }
        return 3
    }
}

// A transfer owns the new strip until the GPU has consumed it. Metal orders
// blits after the last draw that referenced an evicted slot on the same queue.
private struct Strip {
    let sourceCenter: Tile?
    let target: Tile
    let patches: [Patch]
    let staging: MTLBuffer
    init(device: MTLDevice, from: Tile?, to: Tile) {
        let tiles = to.incoming(from:from)
        let source = device.makeBuffer(length:tiles.count*Tile.bytes,options:.storageModeShared)!
        let data = source.contents().bindMemory(to:UInt16.self,capacity:tiles.count*Tile.stride)
        var metadata = [Patch]()
        metadata.reserveCapacity(tiles.count)
        for (i,t) in tiles.enumerated() {
            metadata.append(t.sample(into:data.advanced(by:i*Tile.stride)))
        }
        patches = metadata
        sourceCenter = from
        target = to
        staging = source
    }
}

final class Terrain {
    private let device: MTLDevice
    let heights: MTLBuffer
    private let worker = DispatchQueue(label:"SkyArc.Tiles",qos:.userInitiated)
    private let inbox = OSAllocatedUnfairLock<Strip?>(initialState:nil)
    private var pending = false
    private var center: Tile?
    private var patches = [Patch?](repeating:nil,count:Tile.capacity)
    private var groups = Array(repeating:[V4](),count:4)
    private let crowns: MTLBuffer
    private let crownIndexCount: Int
    private var groves = [V4]()
    private let layouts: [(MTLBuffer,Int)]

    init(_ device: MTLDevice) {
        self.device = device
        // Reuse one two-tier crown topology for all visible patches.
        // Placement is evaluated on the GPU against the existing height cache.
        var ids = [UInt16]()
        for cell in 0..<1024 {
            for layer in [0,6] {
                let k = UInt16(cell*12+layer)
                for j in 0..<5 {
                    ids += [k+5, k+UInt16(j), k+UInt16((j+1)%5)]
                }
            }
        }
        crownIndexCount = ids.count
        crowns = device.makeBuffer(bytes:ids,length:ids.count*2)!
        groves.reserveCapacity(32)
        heights = device.makeBuffer(length:Tile.capacity*Tile.bytes,options:.storageModePrivate)!
        heights.label = "19 × 19 terrain height cache"
        layouts = (0...3).map {
            let list = Tile.indices(level:$0)
            return (device.makeBuffer(bytes:list,length:list.count*2)!,list.count)
        }
        for i in groups.indices { groups[i].reserveCapacity(128) }
    }

    func prepare(eye: V4, buffer: MTLCommandBuffer) {
        let next = Tile(eye:eye)
        func apply(_ strip: Strip) {
            guard let blit = buffer.makeBlitCommandEncoder() else { return }
            for (i,p) in strip.patches.enumerated() {
                patches[p.tile.slot] = p
                blit.copy(from:strip.staging,sourceOffset:i*Tile.bytes,to:heights,
                          destinationOffset:p.tile.slot*Tile.bytes,size:Tile.bytes)
            }
            blit.endEncoding()
            center = strip.target
        }
        if pending, let result = inbox.withLock({ value in
            let strip = value
            value = nil
            return strip
        }) {
            pending = false
            // Spawn changes or respawns may invalidate an outstanding request.
            if center == result.sourceCenter && next.distance(result.target)<=1 {
                apply(result)
            }
        }
        guard next != center else { return }
        if let old = center, old.distance(next) == 1 {
            guard !pending else { return }
            pending = true
            worker.async { [device,inbox] in
                let strip = Strip(device:device,from:old,to:next)
                inbox.withLock { $0 = strip }
            }
        } else {
            // Only a cold start or a discontinuous change of location can
            // outrun the one-tile prefetch margin. Fill before showing it.
            apply(Strip(device:device,from:center,to:next))
        }
    }

    func draw(_ encoder: MTLRenderCommandEncoder, camera: TerrainCamera, light: SunRegion? = nil) {
        for i in groups.indices { groups[i].removeAll(keepingCapacity:true) }
        groves.removeAll(keepingCapacity:true)
        for case let p? in patches {
            // A caster behind the viewer can still shade the visible ground.
            // Keep identical LOD for shared receivers, even in the outer map.
            let level: Int
            if let light {
                guard p.high>1, light.intersects(p.center,p.extent),
                      let index = camera.lod(p,limit:10100) else { continue }
                level = index
            } else {
                guard let index = camera.level(p) else { continue }
                level = index
            }
            let o = p.tile.origin
            let batch = V4(o.x,o.y,Float(p.tile.slot*Tile.stride),0)
            groups[level].append(batch)
            if level==0 && p.high>12 && p.low<990 { groves.append(batch) }
        }
        for i in groups.indices {
            let (index,count) = layouts[i]
            groups[i].withUnsafeBufferPointer { instances in
                // Keep the transient Metal parameter block below 4 KiB.
                for start in stride(from:0,to:instances.count,by:240) {
                    let n = min(240,instances.count-start)
                    encoder.setVertexBytes(instances.baseAddress!+start,length:n*16,index:3)
                    encoder.drawIndexedPrimitives(type:.triangle,indexCount:count,indexType:.uint16,
                                                  indexBuffer:index,indexBufferOffset:0,instanceCount:n)
                }
            }
        }
    }

    func drawTrees(_ encoder:MTLRenderCommandEncoder) {
        guard !groves.isEmpty else { return }
        groves.withUnsafeBufferPointer { list in
            encoder.setVertexBytes(list.baseAddress!,length:list.count*16,index:3)
            encoder.drawIndexedPrimitives(type:.triangle,indexCount:crownIndexCount,indexType:.uint16,
                indexBuffer:crowns,indexBufferOffset:0,instanceCount:list.count)
        }
    }
}
