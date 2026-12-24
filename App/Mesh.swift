import Metal
import simd

typealias V3 = SIMD3<Float>
typealias V4 = SIMD4<Float>

struct Vertex {
    let pos: V4
    let color: V4
}

struct Mesh {
    let vertices, indices: MTLBuffer
    let count: Int

    init(_ device: MTLDevice, _ v: [Vertex], _ i: [UInt32]) {
        vertices = device.makeBuffer(bytes: v, length: MemoryLayout<Vertex>.stride * v.count)!
        indices = device.makeBuffer(bytes: i, length: MemoryLayout<UInt32>.stride * i.count)!
        count = i.count
    }

    // Valley indices are contiguous in rows along z. Skip the entire back half
    // of the grid only if every frustum corner ray has the same z sign.
    static let gridWidth = 280, gridDepth = 380
    static let gridSpacing: Float = 60, minZ: Float = -8400

    static func visibleRows(eye: Float, forward: Float, spread: Float) -> Range<Int> {
        let row = (eye-minZ)/gridSpacing
        let first = forward > spread ? max(0,min(gridDepth,Int(floor(row))-1)) : 0
        let last = forward < -spread ? max(0,min(gridDepth,Int(ceil(row))+1)) : gridDepth
        return first..<last
    }

    static func valley(_ device: MTLDevice) -> Mesh {
        var v = [Vertex](), i = [UInt32]()
        let width = UInt32(gridWidth), depth = UInt32(gridDepth)
        v.reserveCapacity((gridWidth+1)*(gridDepth+1))
        i.reserveCapacity(gridDepth*gridWidth*6)
        for row in 0...depth {
            for col in 0...width {
                let x = Float(col)*gridSpacing-8400, z = Float(row)*gridSpacing+minZ
                v.append(Vertex(pos: V4(x,groundHeight(x,z),z,1), color: .zero))
                if col < width && row < depth {
                    let a = row*(width+1)+col, b = a+width+1
                    i.append(a); i.append(b); i.append(a+1)
                    i.append(b); i.append(b+1); i.append(a+1)
                }
            }
        }
        return Mesh(device,v,i)
    }

    static func ring(_ device: MTLDevice) -> Mesh {
        var v = [Vertex]()
        func point(_ n: Int, _ r: Float, _ z: Float) -> V4 {
            let a = Float(n) * .pi / 48
            return V4(cos(a)*r,sin(a)*r,z,1)
        }
        for n in 0..<96 {
            let c = n%12 < 2 ? V4(1,1,0.91,1) : V4(1,0.32,0.045,1)
            for (r,s,z,t,color) in [(Float(1),Float(1.065),Float(0),Float(0),c),
                                     (1,1,0,0.06,V4(0.59,0.14,0.055,1)),
                                     (1.065,1.065,0,0.06,V4(1,0.64,0.11,1))] {
                let a = point(n,r,z), b = point(n+1,r,z)
                let d = point(n,s,t), e = point(n+1,s,t)
                for p in [a,b,d,b,e,d] { v.append(Vertex(pos:p,color:color)) }
            }
        }
        return Mesh(device,v,Array(0..<UInt32(v.count)))
    }

    static func aircraft(_ device: MTLDevice) -> Mesh {
        let body = Airframe()
        body.spine()
        for side: Float in [-1, 1] {
            body.wing(side, isTail: false)
            body.wing(side, isTail: true)
            body.fairing(side)
            body.fin(side)
        }
        return Mesh(device, body.vertices, body.indices)
    }

    static func wheels(_ device: MTLDevice) -> Mesh {
        let gear = Airframe()
        gear.strut(mount: V3(0, -0.28, 4.65), x: 0, radius: 0.30)
        for side: Float in [-1, 1] {
            gear.strut(mount: V3(1.40 * side, -0.25, -2.35), x: 1.87 * side, radius: 0.40)
        }
        return Mesh(device, gear.vertices, gear.indices)
    }
}

// Everything in this builder runs once at load time. Local +Z is the nose.
// Panel borders are edges in the mesh, so markings also work at shallow angles.
private final class Airframe {
    var vertices = [Vertex]()
    var indices = [UInt32]()
    private let white = V3(0.88, 0.93, 0.97), pearl = V3(0.73, 0.81, 0.89)
    private let alloy = V3(0.46, 0.56, 0.66), slate = V3(0.25, 0.34, 0.44)
    private let navy = V3(0.07, 0.14, 0.23), graphite = V3(0.055, 0.075, 0.11)
    private let vermilion = V3(1, 0.29, 0.055), amber = V3(1, 0.61, 0.14)

    private func quad(_ a: V3, _ b: V3, _ c: V3, _ d: V3, _ tint: V3) {
        let k = UInt32(vertices.count)
        let color = V4(tint, 1)
        for p in [a, b, c, d] {
            vertices.append(Vertex(pos: V4(p, 1), color: color))
        }
        indices += [k, k+1, k+2, k, k+2, k+3]
    }

    // Join two rings, optionally changing the paint on each segment.
    private func band(_ a: [V3], _ b: [V3], _ tint: (Int) -> V3) {
        for i in a.indices {
            let j = (i + 1) % a.count
            quad(a[i], b[i], b[j], a[j], tint(i))
        }
    }

    private func disk(_ ring: [V3], _ center: V3, _ tint: V3) {
        let k = UInt32(vertices.count)
        for p in [center] + ring { vertices.append(Vertex(pos: V4(p, 1), color: V4(tint, 1))) }
        for i in ring.indices {
            indices += [k, k + 1 + UInt32(i), k + 1 + UInt32((i + 1) % ring.count)]
        }
    }

    private func ellipse(_ center: V3, _ u: V3, _ v: V3, sides: Int = 16) -> [V3] {
        (0..<sides).map { i in
            let theta = 2 * Float.pi * Float(i) / Float(sides)
            return center + u * cos(theta) + v * sin(theta)
        }
    }

    func spine() {
        // Longitudinal sections describe a flattened keel with a narrow dorsal ridge.
        let body: [(z: Float, width: Float, roof: Float, keel: Float)] = [
            (10.4, 0.04, 0.02, -0.06), (8.6, 0.41, 0.40, -0.33),
            (6.1, 0.85, 0.72, -0.58), (3.9, 1.15, 0.92, -0.69),
            (0.8, 1.56, 1.01, -0.75), (-1.7, 1.43, 0.90, -0.65),
            (-4.9, 1.22, 0.55, -0.51), (-6.65, 0.46, 0.23, -0.31),
            (-7.0, 0.22, 0.09, -0.15)
        ]
        var last = [V3]()
        for (i, section) in body.enumerated() {
            let (z, w, h, low) = section
            let ring = [
                V3(-w*0.19, h, z), V3(w*0.19, h, z), V3(w*0.66, h*0.81, z),
                V3(w, h*0.18, z), V3(w*0.82, low*0.74, z), V3(w*0.35, low, z),
                V3(-w*0.35, low, z), V3(-w*0.82, low*0.74, z), V3(-w, h*0.18, z),
                V3(-w*0.66, h*0.81, z)
            ]
            if i == 0 || i == body.count - 1 {
                disk(ring, V3(0, (low+h)/2, z), navy)
            }
            if i > 0 {
                band(last,ring) { j in
                    if i == 1 { return alloy }
                    if j == 0 && i >= 5 { return i == 6 ? vermilion : navy }
                    return [white, white, pearl, slate, alloy, slate, alloy, slate, pearl, white][j]
                }
            }
            last = ring
        }

        // Teardrop canopy. The last three arches taper into the spine.
        let glass: [(Float, Float, Float, Float)] = [
            (6.12, 0.29, 0.54, 0.76), (5.04, 0.67, 0.59, 1.39),
            (3.50, 0.80, 0.64, 1.78), (3.38, 0.80, 0.64, 1.78),
            (2.25, 0.73, 0.71, 1.63), (1.12, 0.54, 0.75, 1.28),
            (0.64, 0.27, 0.76, 1.01)
        ]
        let blues = [navy, V3(0.08,0.34,0.48), V3(0.29,0.65,0.78), V3(0.51,0.83,0.92),
                     V3(0.23,0.56,0.72), V3(0.06,0.24,0.38), navy, navy]
        for (i, section) in glass.enumerated() {
            let (z, w, floor, top) = section
            let mid = floor + (top-floor)*0.52
            let shoulder = floor + (top-floor)*0.88
            let ring = [
                V3(-w, floor, z), V3(-w*0.93, mid, z), V3(-w*0.61, shoulder, z),
                V3(-w*0.21, top, z), V3(w*0.21, top, z), V3(w*0.61, shoulder, z),
                V3(w*0.93, mid, z), V3(w, floor, z)
            ]
            if i > 0 {
                band(last,ring) { j in
                    if i == 3 || i == 6 { return navy }
                    return blues[j] * (i > 3 ? 0.70 : 1)
                }
            }
            if i == 0 || i == glass.count-1 { disk(ring, V3(0, mid, z), navy) }
            last = ring
        }
    }

    func wing(_ side: Float, isTail: Bool) {
        // Sweep, taper and camber are sampled on the same grid as the livery.
        func point(_ span: Float, _ chord: Float, _ upper: Bool) -> V3 {
            let root = isTail ? V3(1.10, 0.03, -3.75) : V3(1.04, 0.14, 4.30)
            let end = isTail ? V3(4.71, -0.04, -6.12) : V3(7.98, -0.18, -1.67)
            let back = isTail ? V3(1.37, -0.08, -6.91) : V3(1.33, 0.02, -4.52)
            let tip = isTail ? V3(4.21, -0.13, -7.67) : V3(7.38, -0.25, -3.49)
            let a = root + (end-root)*span, b = back + (tip-back)*span
            var p = a + (b-a)*chord
            let thickness: Float = (isTail ? 0.10 : 0.20)*(1-0.74*span)
            p.y += (upper ? 1 : -0.65) * (0.027 + thickness*sin(.pi * chord))
            p.x *= side
            return p
        }
        let widths: [Float] = isTail ? [0, 0.55, 0.60, 0.90, 1] :
            [0, 0.30, 0.37, 0.40, 0.67, 0.71, 0.76, 0.80, 0.95, 1]
        let chords: [Float] = [0, 0.072, 0.32, 0.76, 0.785, 0.97, 1]
        let paint = isTail ? [pearl, navy, white, vermilion] :
            [pearl, white, alloy, white, vermilion, white, navy, vermilion, navy]
        for i in 0..<(widths.count-1) {
            let a = widths[i], b = widths[i+1]
            for j in 0..<(chords.count-1) {
                let c = chords[j], d = chords[j+1]
                var tint = paint[i]
                if b < 0.80 {
                    if j == 0 { tint = alloy }
                    if j == 3 || j == 5 { tint = slate }
                    if j == 4 { tint = pearl }
                }
                for top in [true, false] {
                    quad(point(a,c,top), point(b,c,top), point(b,d,top), point(a,d,top),
                         top ? tint : tint*0.74)
                }
                if b == 1 {
                    let light = side < 0 ? V3(1, 0.04, 0.02) : V3(0.08, 1, 0.65)
                    quad(point(b,c,true), point(b,c,false), point(b,d,false), point(b,d,true),
                         j == 1 && !isTail ? light : navy)
                }
            }
            for chord: Float in [0,1] {
                quad(point(a,chord,true), point(b,chord,true),
                     point(b,chord,false), point(a,chord,false), slate)
            }
        }
    }

    func fairing(_ side: Float) {
        // Sculpted shoulders transition to two recessed, concentric amber outlets.
        let sections: [(z: Float, x: Float, y: Float, w: Float, h: Float)] = [
            (3.58, 1.14, 0.08, 0.44, 0.24), (2.1, 1.31, 0.02, 0.87, 0.52),
            (0.32, 1.28, -0.01, 1.00, 0.77), (-2.4, 1.12, 0, 1.01, 0.87),
            (-4.44, 1.04, 0, 0.95, 0.84), (-5.34, 1.00, 0, 0.87, 0.76),
            (-5.50, 1.00, 0, 0.88, 0.77), (-5.61, 1.00, 0, 0.83, 0.73),
            (-6.82, 1.00, 0, 0.75, 0.62), (-7.12, 1.00, 0, 0.77, 0.63),
            (-7.12, 1.00, 0, 0.65, 0.52), (-6.94, 1.00, 0, 0.61, 0.48),
            (-6.86, 1.00, 0, 0.51, 0.40), (-6.83, 1.00, 0, 0.38, 0.30),
            (-6.81, 1.00, 0, 0.24, 0.19)
        ]
        let colors = [pearl, white, pearl, pearl, alloy, navy, alloy,
                      slate, graphite, alloy, graphite, vermilion, amber, vermilion]
        var last = [V3]()
        for (i, section) in sections.enumerated() {
            let (z, x, y, w, h) = section
            let center = V3(side*x,y,z)
            let ring = ellipse(center,V3(side*w,0,0),V3(0,h,0))
            if i > 0 {
                band(last,ring) { j in
                    if i == 8 && j.isMultiple(of:2) { return navy }
                    if i <= 5 && j == 2 { return slate }
                    if i <= 5 && j >= 8 { return alloy }
                    return colors[i-1]
                }
            }
            if i == 0 || i == sections.count-1 { disk(ring,center,graphite) }
            last = ring
        }
    }

    func fin(_ side: Float) {
        let cuts: [Float] = [0, 0.25, 0.49, 0.56, 0.72, 0.77, 0.96, 1]
        let colors = [slate, navy, white, navy, white, vermilion, pearl]
        func edge(_ h: Float, _ rear: Bool, _ outer: Bool) -> V3 {
            let half = 0.095 - 0.064*h
            let x = 1.52 + 1.62*h + (outer ? half : -half)
            let z: Float = rear ? -5.91 - 0.40*h : -0.50 - 3.97*h
            return V3(x*side, 0.24 + 3.10*h, z)
        }
        for i in colors.indices {
            let a = cuts[i], b = cuts[i+1]
            for outer in [true, false] {
                quad(edge(a,false,outer),edge(b,false,outer),edge(b,true,outer),edge(a,true,outer),colors[i])
            }
            for rear in [true, false] {
                quad(edge(a,rear,true),edge(b,rear,true),edge(b,rear,false),edge(a,rear,false),alloy)
            }
        }
        quad(edge(1,false,true),edge(1,true,true),edge(1,true,false),edge(1,false,false),white)
    }

    func strut(mount: V3, x: Float, radius: Float) {
        let axle = V3(x, radius-2, mount.z)
        let width = radius*0.40
        let offset = V3(width,0,0)
        let inner = axle-offset, outer = axle+offset
        let a = ellipse(inner,V3(0,radius,0),V3(0,0,radius))
        let b = ellipse(outer,V3(0,radius,0),V3(0,0,radius))
        band(a,b) { _ in graphite }
        for (center, ring) in [(inner,a),(outer,b)] {
            let hub = ellipse(center,V3(0,radius*0.55,0),V3(0,0,radius*0.55))
            band(ring,hub) { _ in navy }
            disk(hub,center,alloy)
        }
        func rod(_ p: V3, _ q: V3, _ r: Float, _ tint: V3) {
            let axis = normalize(q-p)
            let u = normalize(cross(axis,V3(0,0,1)))*r
            let v = cross(axis,u)
            band(ellipse(p,u,v,sides:8),ellipse(q,u,v,sides:8)) { _ in tint }
        }
        let joint = axle + V3(x > 0 ? -width : width, 0, 0)
        let collar = joint + (mount-joint)*0.43
        rod(mount,collar,0.112,slate)
        rod(collar,joint,0.078,pearl)
        rod(mount + V3(0,0,0.56),collar,0.055,alloy)
    }
}
