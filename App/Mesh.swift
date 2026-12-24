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

    static func valley(_ device: MTLDevice) -> Mesh {
        var v = [Vertex](), i = [UInt32]()
        let width: UInt32 = 280, depth: UInt32 = 380
        for row in 0...depth {
            for col in 0...width {
                let x = Float(col)*60-8400, z = Float(row)*60-8400
                v.append(Vertex(pos: V4(x,groundHeight(x,z),z,1), color: .zero))
                if col < width && row < depth {
                    let a = row*(width+1)+col, b = a+width+1
                    i += [a,b,a+1,b,b+1,a+1]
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
        var v = [Vertex]()
        let white = V3(0.90,0.94,0.98), steel = V3(0.48,0.58,0.67)
        let dark = V3(0.10,0.16,0.23), orange = V3(1.0,0.30,0.07)
        func tri(_ a: V3, _ b: V3, _ c: V3, _ tint: V3) {
            for p in [a,b,c] { v.append(Vertex(pos:V4(p,1),color:V4(tint,1))) }
        }
        func quad(_ a: V3, _ b: V3, _ c: V3, _ d: V3, _ tint: V3) {
            tri(a,b,c,tint)
            tri(a,c,d,tint)
        }
        // Mirrored panels, canted fins and a faceted blue canopy.
        for s: Float in [-1,1] {
            func p(_ x: Float, _ y: Float, _ z: Float) -> V3 { V3(x*s,y,z) }
            let nose = p(0,0,10), root = p(1.8,0,3.7), tip = p(7.8,-0.16,-2.1)
            let aft = p(7.1,-0.18,-3.55), back = p(1.85,-0.05,-4.25)
            quad(root,tip,aft,back,white)
            tri(root,back,p(1.25,0.62,-1),steel)
            quad(p(6.3,-0.09,-0.62),tip,aft,p(5.82,-0.125,-3.66),orange)
            quad(p(2.2,0,-3.45),p(5.68,-0.11,-3),p(5.55,-0.12,-3.64),p(2.2,0,-4.19),steel)
            quad(p(1.55,0,-3.2),p(4.58,0,-6.5),p(3.88,0,-7.65),p(1.15,0,-6.5),steel)
            tri(p(1.55,0.01,-3.2),p(3.88,0.01,-7.65),p(1.15,0.01,-6.5),white)
            let a=p(1.43,0.45,-1.1), b=p(2.74,3.23,-4.9)
            let c=p(2.66,3.16,-6.17), d=p(1.44,0.45,-6.04)
            // Adjacent strips share edges, never depth-fight with an underlying fin.
            let levels: [Float] = [0,0.56,0.63,0.78,1]
            for (j,tint) in [dark,white,dark,orange].enumerated() {
                let lo = levels[j], hi = levels[j+1]
                quad(mix(a,b,t:lo),mix(a,b,t:hi),mix(d,c,t:hi),mix(d,c,t:lo),tint)
            }
            let spine=p(0,1.03,3.3), end=p(0,0.37,-6.8)
            tri(nose,root,spine,white)
            quad(root,spine,end,back,steel)
            tri(root,back,p(1.7,-0.45,-6.7),dark)
            let ridge=p(1.1,0.78,-2.9), cap=p(1.65,0.38,-6.8)
            tri(root,spine,ridge,white)
            tri(spine,ridge,end,white)
            quad(root,ridge,cap,back,steel)
            tri(ridge,cap,end,steel)
            let lower = p(0,-0.6,-6.8)
            quad(cap,end,lower,p(1.65,-0.6,-6.8),dark)
            quad(p(0.23,0.12,-6.84),p(1.4,0.12,-6.84),p(1.4,-0.32,-6.84),p(0.23,-0.32,-6.84),V3(1,0.49,0.15))
            quad(nose,root,p(1.65,-0.6,-6.8),lower,dark)
            let top=p(0,1.65,3.2), edge=p(0.72,0.85,2.7)
            tri(p(0,0.73,6.2),top,edge,V3(0.28,0.68,0.81))
            tri(top,edge,p(0,0.96,0.45),dark)
        }
        return Mesh(device,v,Array(0..<UInt32(v.count)))
    }
}

private func mix(_ a: V3, _ b: V3, t: Float) -> V3 { a+(b-a)*t }
