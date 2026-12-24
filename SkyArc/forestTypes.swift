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
    func sees(_ center:V3,_ extent:V3) -> Bool { true }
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

