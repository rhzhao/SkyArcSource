import Metal
import simd
import os

// One 1024 m tile has 32 intervals. Edge samples are shared by all five
// topologies, including at a boundary between the finest and coarsest LOD.
struct Tile: Equatable, Sendable {
    static let radius = 9, side = radius*2+1, capacity = side*side
    static let span: Float = 1024, stride = 1090 // 33² halfs, padded to 4 bytes
    static let bytes = stride * 2
    // A separate 5 × 5 sliding window holds 8 m samples on mountain tiles.
    static let nearRadius = 2, nearSide = 5, nearStride = 16642
    static let payload = capacity*bytes + nearSide*nearSide*nearStride*2
    let x, z: Int
    init(_ x: Int, _ z: Int) { self.x=x; self.z=z }
    init(eye: V4) { self.init(Int(floor(eye.x/Self.span)),Int(floor(eye.z/Self.span))) }
    var origin: SIMD2<Float> { SIMD2(Float(x),Float(z))*Self.span }
    var slot: Int {
        let n = Self.side
        return ((z % n + n) % n)*n + ((x % n + n) % n)
    }
    var nearBase: Int {
        let n = Self.nearSide
        let i = ((z % n + n) % n)*n + ((x % n + n) % n)
        return Self.capacity*Self.stride + i*Self.nearStride
    }
    func distance(_ b: Tile) -> Int { max(abs(x-b.x),abs(z-b.z)) }
    func incoming(from old: Tile?, radius:Int = Tile.radius) -> [Tile] {
        var list = [Tile]()
        for j in -radius...radius {
            for i in -radius...radius {
                let tile = Tile(x+i,z+j)
                if let old, old.distance(tile) <= radius { continue }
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

    func sampleNear(into p: UnsafeMutablePointer<UInt16>) {
        let o = origin
        for j in 0...128 {
            let z = o.y + Float(j*8)
            for i in 0...128 {
                let h = groundHeight(o.x+Float(i*8),z)
                p[j*129+i] = UInt16(clamping:Int(h*16+0.5))
            }
        }
        p[16641] = 0
    }

    // Stitch the 126² interior to a perimeter spaced at exactly 32 m. Rotate
    // one strip four ways. Diagonals from the corners meet without T-junctions.
    private static func ridgeIndices() -> [UInt16] {
        var result = [UInt16]()
        result.reserveCapacity(99000)
        func tri(_ i:Int,_ j:Int,_ k:Int) {
            result.append(UInt16(i)); result.append(UInt16(j)); result.append(UInt16(k))
        }
        for j in 1..<127 {
            for i in 1..<127 {
                let a = j*129+i
                tri(a,a+129,a+1)
                tri(a+1,a+129,a+130)
            }
        }
        for (start,along,inward) in [(0,1,129),(128,129,-1),(16640,-1,-129),(16512,-129,1)] {
            for i in Swift.stride(from:0,to:128,by:4) {
                let a = start+i*along, b = a+4*along
                let mid = a+inward+2*along
                tri(a,mid,b)
                for k in max(1,i)..<min(i+4,127) {
                    let inner = start+k*along+inward
                    tri(k<i+2 ? a : b,inner,inner+along)
                }
            }
        }
        return result
    }

    static func indices(level: Int) -> [UInt16] {
        if level==4 { return ridgeIndices() }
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
    let visibility, fineLimit: Float
    static func cutoff(rain: Float, mist: Float) -> Float {
        max(2300,8192/(1+0.88*rain+2.56*mist))
    }
    init(eye: V4, right: V4, up: V4, forward: V4, aspect: Float, tangent: Float,
         visibility: Float = 8192, economy: Bool = false) {
        self.visibility = visibility
        fineLimit = min(economy ? 680 : 990, visibility*0.22)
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
    func sees(_ center:V3, _ extent:V3) -> Bool {
        let d = center-eye
        func outside(_ n: V3) -> Bool { dot(n,d)+dot(abs(n),extent) < -1 }
        return !outside(forward) && !outside(left) && !outside(right) && !outside(top) && !outside(bottom)
    }

    func level(_ patch: Patch) -> Int? {
        guard sees(patch.center,patch.extent) else { return nil }
        return lod(patch,limit:visibility)
    }

    func lod(_ patch:Patch, limit:Float) -> Int? {
        let d = patch.center-eye, e = patch.extent
        let closest = simd_max(abs(d)-e,.zero)
        let distance = simd_length_squared(closest)
        if distance > limit*limit { return nil }
        if patch.high > 760 && distance < fineLimit*fineLimit { return 4 }
        let scale = min(1,0.5+visibility/16384)
        let scaled = distance/(scale*scale)
        if scaled < 1500*1500 { return 0 }
        if scaled < 3200*3200 { return 1 }
        if scaled < 5200*5200 { return 2 }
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
    let ridges: [Tile]
    init(device: MTLDevice, from: Tile?, to: Tile, previous: [Patch?]) {
        let tiles = to.incoming(from:from)
        let near = to.incoming(from:from,radius:Tile.nearRadius)
        let total = tiles.count*Tile.stride + near.count*Tile.nearStride
        let source = device.makeBuffer(length:total*2,options:.storageModeShared)!
        let data = source.contents().bindMemory(to:UInt16.self,capacity:total)
        var metadata = [Patch]()
        metadata.reserveCapacity(tiles.count)
        var known = previous
        for (i,t) in tiles.enumerated() {
            let patch = t.sample(into:data.advanced(by:i*Tile.stride))
            known[t.slot] = patch
            metadata.append(patch)
        }
        ridges = near.filter { (known[$0.slot]?.high ?? 0)>760 }
        for (i,t) in ridges.enumerated() {
            t.sampleNear(into:data.advanced(by:tiles.count*Tile.stride+i*Tile.nearStride))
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
    private var groups = Array(repeating:[V4](),count:5)
    private let forest: Forest
    private let layouts: [(MTLBuffer,Int)]

    init(_ device: MTLDevice) {
        self.device = device
        forest = Forest(device)
        heights = device.makeBuffer(length:Tile.payload,options:.storageModePrivate)!
        heights.label = "19 × 19 ground + 5 × 5 near mountain cache"
        layouts = (0...4).map {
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
            for (i,t) in strip.ridges.enumerated() {
                let start = strip.patches.count*Tile.bytes+i*Tile.nearStride*2
                blit.copy(from:strip.staging,sourceOffset:start,to:heights,
                          destinationOffset:t.nearBase*2,size:Tile.nearStride*2)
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
            worker.async { [device,inbox,patches] in
                let strip = Strip(device:device,from:old,to:next,previous:patches)
                inbox.withLock { $0 = strip }
            }
        } else {
            // Only a cold start or a discontinuous change of location can
            // outrun the one-tile prefetch margin. Fill before showing it.
            apply(Strip(device:device,from:center,to:next,previous:patches))
        }
    }

    func draw(_ encoder: MTLRenderCommandEncoder, camera: TerrainCamera, light: SunRegion? = nil, fine: Bool = true) {
        for i in groups.indices { groups[i].removeAll(keepingCapacity:true) }
        for case let p? in patches {
            // A caster behind the viewer can still shade the visible ground.
            // Keep identical LOD for shared receivers, even in the outer map.
            var level: Int
            if let light {
                guard p.high>1, light.intersects(p.center,p.extent),
                      let index = camera.lod(p,limit:camera.visibility+1908) else { continue }
                level = index
            } else {
                guard let index = camera.level(p) else { continue }
                level = index
            }
            // The spare ring covers the time while the next strip is in flight.
            if level==4 && (!fine || (center?.distance(p.tile) ?? Int.max)>Tile.nearRadius) { level = 0 }
            let o = p.tile.origin
            let batch = V4(o.x,o.y,Float(p.tile.slot*Tile.stride),level==4 ? Float(p.tile.nearBase) : 0)
            groups[level].append(batch)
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

    func drawTrees(_ encoder:MTLRenderCommandEncoder,camera:TerrainCamera,light:SunRegion? = nil) {
        forest.draw(encoder,patches:patches,camera:camera,light:light,visibility:camera.visibility)
    }
}
