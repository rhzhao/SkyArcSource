import Metal
import simd

typealias V3 = SIMD3<Float>
typealias V4 = SIMD4<Float>

struct Vertex: Hashable {
    let pos: V4
    let color: V4
}

struct Mesh {
    let vertices, indices: MTLBuffer
    let count: Int

    let indexType: MTLIndexType

    init(_ device: MTLDevice, _ v: [Vertex], _ i: [UInt32]) {
        // Weld exact duplicates only. Distinct paint, finish and hard-edge
        // normals remain separate even when their positions coincide.
        var unique = [Vertex]()
        unique.reserveCapacity(v.count/2)
        var seen = [Vertex:UInt32](minimumCapacity:v.count/2)
        let ids = i.map { index -> UInt32 in
            let vertex = v[Int(index)]
            if let known = seen[vertex] { return known }
            let k = UInt32(unique.count)
            seen[vertex] = k
            unique.append(vertex)
            return k
        }
        vertices = device.makeBuffer(bytes:unique,length:MemoryLayout<Vertex>.stride * unique.count)!
        if unique.count <= 65535 {
            indexType = .uint16
            indices = device.makeBuffer(bytes:ids.map { UInt16($0) },length:ids.count*2)!
        } else {
            indexType = .uint32
            indices = device.makeBuffer(bytes:ids,length:ids.count*4)!
        }
        count = ids.count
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
    private let white = V3(0.88,0.91,0.93), pearl = V3(0.67,0.735,0.79)
    private let alloy = V3(0.50,0.565,0.62), slate = V3(0.225,0.265,0.31)
    private let navy = V3(0.035,0.081,0.14), graphite = V3(0.042,0.048,0.057)
    private let vermilion = V3(0.875,0.19,0.049), amber = V3(1,0.51,0.08)

    // pos.w carries two 12-bit octahedral coordinates. Zero/one are reserved
    // for derivative normals on planar parts. All meshes keep a 32-byte stride.
    private func normalCode(_ v: V3) -> Float {
        let l = abs(v.x)+abs(v.y)+abs(v.z)
        if l < 1e-9 { return 0 }
        var n = v/l
        if n.z < 0 {
            n = V3((1-abs(n.y))*(n.x < 0 ? -1 : 1),(1-abs(n.x))*(n.y < 0 ? -1 : 1),0)
        }
        let a = ((n.x+1)*2047).rounded(), b = ((n.y+1)*2047).rounded()
        return a+b*4096+2
    }
    private func face(_ a:V3,_ b:V3,_ c:V3,_ d:V3,_ paint:V4,
                      _ na:Float=0,_ nb:Float=0,_ nc:Float=0,_ nd:Float=0) {
        let k = UInt32(vertices.count)
        vertices.append(Vertex(pos:V4(a,na),color:paint))
        vertices.append(Vertex(pos:V4(b,nb),color:paint))
        vertices.append(Vertex(pos:V4(c,nc),color:paint))
        vertices.append(Vertex(pos:V4(d,nd),color:paint))
        indices += [k,k+1,k+2,k,k+2,k+3]
    }
    // Cross-section lofts. Split at ridges to keep their normals independent.
    private func loft(_ rows:[[V3]], closed:Bool=true, _ paint:(Int,Int)->V4) {
        let m = rows.count, n = rows[0].count
        var normals = [Float](repeating:0,count:m*n)
        for i in 0..<m {
            for j in 0..<n {
                let left = j == 0 ? (closed ? n-1 : 0) : j-1
                let right = j == n-1 ? (closed ? 0 : n-1) : j+1
                let du = rows[min(i+1,m-1)][j]-rows[max(i-1,0)][j]
                let dv = rows[i][right]-rows[i][left]
                normals[i*n+j] = normalCode(cross(du,dv))
            }
        }
        for i in 1..<m {
            for j in 0..<(closed ? n : n-1) {
                let h = (j+1)%n, p = (i-1)*n, q = i*n
                face(rows[i-1][j],rows[i][j],rows[i][h],rows[i-1][h],paint(i-1,j),
                     normals[p+j],normals[q+j],normals[q+h],normals[p+h])
            }
        }
    }
    private func hoop(_ p:V3,_ u:V3,_ v:V3,_ count:Int=32) -> [V3] {
        (0..<count).map { j in
            let a = 2 * Float.pi * Float(j)/Float(count)
            return p + u*cos(a) + v*sin(a)
        }
    }
    private func cap(_ row:[V3],_ p:V3,_ color:V4) {
        let k = UInt32(vertices.count)
        for v in [p]+row { vertices.append(Vertex(pos:V4(v,0),color:color)) }
        for i in row.indices { indices += [k,k+1+UInt32(i),k+1+UInt32((i+1)%row.count)] }
    }
    private func tube(_ p:V3,_ q:V3,_ r:Float,_ paint:V4,_ sides:Int=12) {
        let axis = normalize(q-p)
        let u = normalize(cross(axis,abs(axis.z)<0.9 ? V3(0,0,1) : V3(1,0,0)))*r
        let v = cross(axis,u)
        let a = hoop(p,u,v,sides), b = hoop(q,u,v,sides)
        loft([a,b]) { _,_ in paint }
        cap(a,p,paint); cap(b,q,paint)
    }

    // Nonuniform controls (z, half width, crown, keel). Interpolate each
    // section before tessellation, retaining a single shared normal at a seam.
    private func sections(_ keys:[V4], _ steps:Int) -> [V4] {
        var result = [keys[0]]
        for i in 1..<keys.count {
            let a = keys[i-1], b = keys[i]
            let m = (b-keys[max(0,i-2)])*0.5, n = (keys[min(keys.count-1,i+1)]-a)*0.5
            for s in 1...steps {
                let t = Float(s)/Float(steps)
                let x = a + (b-a)*(t*t*(3-2*t))
                result.append(x + m*(t*(1-t)*(1-t)) - n*(t*t*(1-t)))
            }
        }
        return result
    }

    func spine() {
        let keys:[V4] = [
            V4(10.4,0.026,0.014,-0.04), V4(9.6,0.243,0.22,-0.22),
            V4(8.3,0.52,0.453,-0.39), V4(6.1,0.85,0.72,-0.58),
            V4(3.9,1.15,0.92,-0.69), V4(0.8,1.56,1.01,-0.75),
            V4(-1.7,1.43,0.90,-0.65), V4(-4.9,1.22,0.55,-0.51),
            V4(-6.65,0.46,0.23,-0.31), V4(-7.0,0.10,0.04,-0.10)]
        let hull = sections(keys,4).map { s in
            hoop(V3(0,(s.z+s.w)*0.5,s.x),V3(s.y,0,0),V3(0,(s.z-s.w)*0.5,0),48)
        }
        loft(hull) { i,j in
            if i<8 { return V4(pearl,1) }
            if i>=20 && (j==11 || j==12) { return V4(navy,1) }
            if i>=20 && (j==10 || j==13) { return V4(vermilion,1) }
            if j==0 || j==23 { return V4(navy,1) }
            if j==1 || j==22 { return V4(vermilion,1) }
            return V4(j<24 ? white : pearl,1)
        }
        cap(hull[0],V3(0,0,10.41),V4(alloy,2))
        cap(hull.last!,V3(0,0,-7),V4(slate,2))

        let arches = sections([V4(6.35,0.18,0.712,0.44),V4(5.7,0.51,1.125,0.50),
            V4(4.76,0.73,1.575,0.575),V4(3.5,0.81,1.81,0.61),
            V4(2.35,0.768,1.695,0.638),V4(1.22,0.598,1.316,0.691),
            V4(0.46,0.242,0.99,0.76)],6)
        let glass = arches.map { s in
            hoop(V3(0,s.w,s.x),V3(s.y,0,0),V3(0,s.z-s.w,0),56)
        }
        loft(glass) { i,j in
            if j<2 || j>=26 || i==17 || i==32 { return V4(navy,2) }
            if j==2 || j==25 { return V4(alloy,2) }
            return V4(0.035,0.12,0.165,3)
        }
        // Brushed canopy gasket and fasteners.
        for side: Float in [-1,1] {
            for i in 6...30 {
                let p = glass[i][side>0 ? 2 : 26], q = glass[i+1][side>0 ? 2 : 26]
                tube(p,q,0.021,V4(graphite,2),6)
                if i%3==0 { tube(p,p+V3(side*0.025,0,0),0.023,V4(alloy,2),8) }
            }
        }
    }

    func wing(_ side:Float,isTail:Bool) {
        let root = isTail ? V3(1.10,0.03,-3.75) : V3(1.04,0.14,4.30)
        let end = isTail ? V3(4.71,-0.04,-6.12) : V3(7.98,-0.18,-1.67)
        let back = isTail ? V3(1.37,-0.08,-6.91) : V3(1.33,0.02,-4.52)
        let tip = isTail ? V3(4.21,-0.13,-7.67) : V3(7.38,-0.25,-3.49)
        func point(_ t:Float,_ c:Float,_ top:Bool) -> V3 {
            let a = root+(end-root)*t, b = back+(tip-back)*t
            var p = a+(b-a)*c
            let thickness:Float = (isTail ? 0.105 : 0.23)*(1-0.74*t)
            let camber = sqrt(max(0,c))*(1-c)*2.56
            p.y += (top ? 1 : -0.65)*(0.015 + thickness*camber)
            p.x *= side
            return p
        }
        let widths:[Float] = [0,0.15,0.24,0.355,0.36,0.445,0.568,0.573,0.65,0.69,0.735,
                              0.745,0.82,0.858,0.887,0.94,0.966,0.983,1]
        let chords:[Float] = [0,0.003,0.012,0.03,0.051,0.055,0.105,0.19,0.29,0.4,
                              0.51,0.56,0.564,0.67,0.762,0.772,0.842,0.91,0.971,0.982,1]
        func color(_ i:Int,_ j:Int) -> V4 {
            if j==14 || j==18 || (j>14 && (i==3 || i==6)) { return V4(slate,2) }
            if j<4 { return V4(alloy,2) }
            if j==4 || i==17 { return V4(navy,1) }
            if i==10 || i==13 || i==16 { return V4(vermilion,1) }
            if i==11 || i==12 || i==15 { return V4(navy,1) }
            if j>14 { return V4(pearl,1) }
            return V4(i<2 ? pearl : white,1)
        }
        for top in [true,false] {
            let skin = widths.map { t in chords.map { c in point(t,c,top) } }
            loft(skin,closed:false,color)
        }
        for c:Float in [0,1] {
            for (a,b) in zip(widths,widths.dropFirst()) {
                face(point(a,c,true),point(b,c,true),point(b,c,false),point(a,c,false),V4(slate,2))
            }
        }
        for (a,b) in zip(chords,chords.dropFirst()) {
            face(point(1,a,true),point(1,b,true),point(1,b,false),point(1,a,false),V4(slate,2))
        }
        if !isTail {
            let lamp = side<0 ? V4(1,0.05,0.01,4) : V4(0.04,1,0.52,4)
            tube(point(1,0.04,true),point(1,0.23,true),0.054,lamp)
            // Inlaid double chevrons follow the local wing curvature.
            for c:Float in [0.29,0.378] {
                func inlay(_ t:Float,_ z:Float) -> V3 { point(t,z,true)+V3(0,0.007,0) }
                for t:Float in [0.383,0.544] {
                    face(inlay(t,c+0.115),inlay(0.466,c),inlay(0.466,c+0.064),
                         inlay(t,c+0.158),V4(c<0.3 ? navy : vermilion,1))
                }
            }
        }
    }

    func fairing(_ side:Float) {
        let rails = sections([V4(3.58,1.14,0.44,0.24),V4(2.1,1.31,0.87,0.52),
            V4(0.32,1.28,1.0,0.77),V4(-2.4,1.12,1.01,0.87),
            V4(-4.44,1.04,0.95,0.84),V4(-5.34,1,0.87,0.76)],4)
        func ring(_ v:V4) -> [V3] {
            hoop(V3(v.y*side,0,v.x),V3(side*v.z,0,0),V3(0,v.w,0),48)
        }
        let rows = rails.map(ring)
        loft(rows) { i,j in
            if i==18 { return V4(navy,1) }
            if i>=19 { return V4(alloy,2) }
            if j==6 || j==7 { return V4(navy,1) }
            if j==8 { return V4(vermilion,1) }
            return V4(j>24 || i>=16 ? pearl : white,1)
        }
        cap(rows[0],V3(1.14*side,0,3.58),V4(graphite,2))
        let rims:[V4] = [rails.last!,V4(-5.48,1,0.89,0.78),V4(-5.58,1,0.84,0.73),
            V4(-6.81,1,0.75,0.62),V4(-7.09,1,0.77,0.63),V4(-7.13,1,0.735,0.60),
            V4(-7.13,1,0.665,0.54),V4(-7.05,1,0.644,0.524),V4(-6.74,1,0.565,0.46),
            V4(-6.53,1,0.512,0.41),V4(-6.50,1,0.47,0.38)]
        let rings = rims.map(ring)
        let colors = [alloy,slate,slate,navy,alloy,pearl,slate,graphite,navy,vermilion]
        for i in colors.indices {
            loft([rings[i],rings[i+1]]) { _,j in
                if i==2 || i==7 { return V4(colors[i]*(j%3==0 ? 0.55 : 1.1),2) }
                return V4(colors[i],i==9 ? 5 : 2)
            }
        }
        for j in stride(from:0,to:48,by:3) {
            let d = normalize(rings[2][j]-V3(side,0,-5.58))*0.025
            face(rings[2][j]+d,rings[3][j]+d,rings[3][j+2]+d,rings[2][j+2]+d,V4(slate*1.45,2))
        }
        cap(rings.last!,V3(side,0,-6.5),V4(graphite,5))
    }

    func fin(_ side:Float) {
        let heights:[Float] = [0,0.10,0.18,0.22,0.34,0.45,0.54,0.69,0.74,0.762,0.87,0.95,0.976,1]
        let chords:[Float] = [0,0.025,0.058,0.132,0.26,0.42,0.6,0.738,0.75,0.86,0.97,1]
        func point(_ t:Float,_ c:Float,_ sign:Float) -> V3 {
            let width = (0.125-0.076*t)*sqrt(max(0,4*c*(1-c)))+0.013
            let z = -0.50-3.97*t
            return V3((1.52+1.62*t+width*sign)*side,0.24+3.10*t,z+(-5.91-0.4*t-z)*c)
        }
        for s:Float in [-1,1] {
            let skin = heights.map { h in chords.map { c in point(h,c,s) } }
            loft(skin,closed:false) { i,j in
                if j==7 || j==10 { return V4(graphite,2) }
                if j<2 { return V4(alloy,2) }
                if i==2 || i==8 || i==11 { return V4(vermilion,1) }
                if i==9 || i==10 || i==3 { return V4(white,1) }
                return V4(navy,1)
            }
            for h:Float in [0.426,0.54] {
                func stripe(_ t:Float,_ c:Float) -> V3 {
                    point(t,c,s)+V3(s*side*0.016,0,0)
                }
                face(stripe(h,0.21),stripe(h+0.09,0.46),stripe(h+0.16,0.46),
                     stripe(h+0.046,0.21),V4(white,1))
                face(stripe(h+0.09,0.46),stripe(h,0.68),stripe(h+0.046,0.68),
                     stripe(h+0.16,0.46),V4(white,1))
            }
        }
        for (a,b) in zip(chords,chords.dropFirst()) {
            face(point(1,a,1),point(1,b,1),point(1,b,-1),point(1,a,-1),V4(slate,2))
        }
        for c:Float in [0,1] {
            face(point(0,c,1),point(1,c,1),point(1,c,-1),point(0,c,-1),V4(alloy,2))
        }
    }

    func strut(mount:V3,x:Float,radius:Float) {
        let axle = V3(x,radius-2,mount.z), width = radius*0.38
        let axis = V3(1,0,0)
        func rim(_ t:Float,_ r:Float)->[V3] {
            hoop(axle+axis*(width*t),V3(0,radius*r,0),V3(0,0,radius*r))
        }
        let tread = [rim(-1,0.56),rim(-1,0.8),rim(-0.92,0.928),rim(-0.69,0.996),
                     rim(-0.35,1),rim(-0.29,0.978),rim(-0.23,1),rim(0.23,1),
                     rim(0.29,0.978),rim(0.35,1),rim(0.69,0.996),rim(0.92,0.928),rim(1,0.8),rim(1,0.56)]
        loft(tread) { i,_ in V4(graphite*(i==4 || i==7 ? 0.56 : 1),6) }
        for d:Float in [-1,1] {
            loft([rim(d,0.56),rim(1.04*d,0.51),rim(0.87*d,0.42)]) { _,_ in V4(alloy,2) }
            cap(rim(0.87*d,0.42),axle+axis*width*0.87*d,V4(slate,2))
            for p in hoop(axle+axis*width*d*0.86,V3(0,radius*0.32,0),V3(0,0,radius*0.32),8) {
                tube(p,p+axis*0.019*d,0.017,V4(pearl,2),6)
            }
        }
        tube(axle-axis*width*1.17,axle+axis*width*1.17,radius*0.184,V4(pearl,2))
        let joint = axle+axis*(x>0 ? -width*1.24 : width*1.24)
        let collar = joint+(mount-joint)*0.43
        tube(mount,collar,0.114,V4(white,1))
        tube(collar,joint,0.081,V4(white,1))
        tube(collar,collar+(mount-joint)*0.09,0.127,V4(slate,2))
        tube(mount+V3(0,0,0.56),collar,0.05,V4(alloy,2))
        tube(mount+V3(0,0,-0.42),collar,0.04,V4(pearl,1))
        tube(joint,collar+axis*0.09,0.023,V4(graphite,6),8)
    }
}
