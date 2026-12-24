import Metal
import simd

extension Mesh {
    /// One static, indexed batch for all airfield scenery, including ground paint.
    static func airport(_ device: MTLDevice) -> Mesh {
        let site = BayAirfield()
        site.shore()
        site.paving()
        site.buildings()
        site.fixtures()
        return site.finish(device)
    }
}

private final class BayAirfield {
    private var vertices = [Vertex]()
    private var indices = [UInt32]()
    private let chalk = V3(0.94,0.94,0.87)
    private let sun = V3(0.96,0.69,0.17)
    private let clay = V3(0.93,0.26,0.09)
    private let slate = V3(0.18,0.25,0.31)
    private let glass = V3(0.13,0.42,0.53)
    private let stone = V3(0.65,0.68,0.65)
    private let turf = V3(0.39,0.51,0.34)

    private struct Patch {
        let x0, x1, z0, z1: Float
        let tint: V3
        init(_ l: Float, _ r: Float, _ a: Float, _ b: Float, _ color: V3) {
            x0 = l; x1 = r; z0 = a; z1 = b; tint = color
        }
    }
    private var patches = [Patch]()

    private func face(_ a: V3, _ b: V3, _ c: V3, _ d: V3, _ tint: V3) {
        let n = UInt32(vertices.count)
        let paint = V4(tint,1)
        for p in [a,b,c,d] {
            vertices.append(Vertex(pos:V4(p,1),color:paint))
        }
        indices.append(contentsOf:[n,n+1,n+2,n,n+2,n+3])
    }

    /// Cut older ground patches at paint boundaries. All final surfaces are
    /// disjoint at exactly y=5, including the centre dashes seen at grazing angles.
    private func paint(_ x0: Float, _ x1: Float, _ z0: Float, _ z1: Float, _ tint: V3) {
        for k in patches.indices.reversed() {
            let old = patches[k]
            let l = max(x0,old.x0), r = min(x1,old.x1)
            let a = max(z0,old.z0), b = min(z1,old.z1)
            if l >= r || a >= b { continue }
            patches.swapAt(k,patches.count-1)
            patches.removeLast()
            if a > old.z0 { patches.append(Patch(old.x0,old.x1,old.z0,a,old.tint)) }
            if b < old.z1 { patches.append(Patch(old.x0,old.x1,b,old.z1,old.tint)) }
            if l > old.x0 { patches.append(Patch(old.x0,l,a,b,old.tint)) }
            if r < old.x1 { patches.append(Patch(r,old.x1,a,b,old.tint)) }
        }
        patches.append(Patch(x0,x1,z0,z1,tint))
    }

    func finish(_ device: MTLDevice) -> Mesh {
        for p in patches {
            face(V3(p.x0,5,p.z0),V3(p.x0,5,p.z1),V3(p.x1,5,p.z1),V3(p.x1,5,p.z0),p.tint)
        }
        return Mesh(device,vertices,indices)
    }

    // 80 m chamfers on the plateau. Sand and two bands of stone meet the sea.
    func shore() {
        let border = [V3(-212,5,-2320),V3(-292,5,-2240),V3(-292,5,-165),V3(-212,5,-85),
                      V3(212,5,-85),V3(292,5,-165),V3(292,5,-2240),V3(212,5,-2320)]
        func outer(_ p: V3, _ extra: Float, _ y: Float) -> V3 {
            let x = p.x + (p.x > 0 ? extra : -extra)
            let z = p.z + (p.z > -1200 ? extra : -extra)
            return V3(x,y,z)
        }
        for j in border.indices {
            let a = border[j], b = border[(j+1)%8]
            let c = outer(a,6,3), d = outer(b,6,3)
            let e = outer(a,10,1.6), f = outer(b,10,1.6)
            face(a,b,d,c,V3(0.45,0.48,0.41))
            face(c,d,f,e,V3(0.32,0.38,0.37))
            face(e,f,outer(b,28,-0.4),outer(a,28,-0.4),V3(0.84,0.73,0.52))
        }
        face(border[0],border[1],border[6],border[7],turf)
        face(border[2],border[3],border[4],border[5],turf)
        paint(-292,292,-2240,-165,turf)
    }

    func paving() {
        // Parallel taxiway on the east side and three connections to the apron.
        let apron = V3(0.49,0.51,0.50)
        let taxi = V3(0.35,0.38,0.40)
        for j in 0..<40 {
            let z = Float(j)*50-2200
            let shade: Float = j%2 == 0 ? 0.94 : 1
            paint(-268,280,z,z+50,turf*shade)
        }
        paint(106,262,-1930,-752,apron)
        paint(82,114,-2160,-240,taxi)
        for x: Float in [83,98,113] {
            paint(x-0.38,x+0.38,-2144,-256,sun)
        }
        for z: Float in [-2138,-1190,-262] {
            paint(39,97,z-16,z+16,taxi)
            paint(40,98,z-0.46,z+0.46,sun)
            for x: Float in [61,64] { paint(x,x+1,z-15,z+15,sun) }
        }
        let pavement = V3(0.255,0.282,0.315)
        paint(-46,46,-2200,-200,V3(0.39,0.41,0.415))
        paint(-40,40,-2200,-200,pavement)
        for s: Float in [-1,1] {
            func strip(_ x: Float, _ w: Float, _ z: Float, _ length: Float, _ c: V3) {
                paint(s*x-w/2,s*x+w/2,z,z+length,c)
            }
            strip(38,1.1,-2200,2000,chalk)
            strip(24,22,-2200,2000,pavement*1.035)
            strip(7.1,4.5,-2200,2000,pavement*0.952)
            for j in 0..<12 {
                let z = -2130+Float(j)*155
                strip(6.4,1.3,z,83,pavement*0.91)
                strip(8.7,0.8,z+32,80,pavement*0.89)
            }
            // Broad piano-key thresholds, aiming rectangles and mid-field bars.
            for end: Float in [-2200,-200] {
                let direction: Float = end == -2200 ? 1 : -1
                func mark(_ x: Float, _ w: Float, _ offset: Float, _ length: Float) {
                    let z = end+direction*offset
                    strip(x,w,min(z,z+direction*length),length,chalk)
                }
                for j in 0..<6 { mark(4+Float(j)*5.6,3.6,12,38) }
                mark(18,7,285,44)
                for j in 1...4 {
                    for k in 0..<(j < 3 ? 3 : 1) {
                        mark(15+Float(k)*4.4,2.45,Float(j)*190,24)
                    }
                }
            }
        }
        for j in 0..<36 {
            let z = -2090+Float(j)*50
            paint(-0.95,0.95,z,z+30,chalk)
        }
        // Block numerals read 36 / 18 when approaching from opposite directions.
        func digit(_ rows: [String], _ x: Float, _ z: Float, _ side: Float) {
            for (j,row) in rows.enumerated() {
                for (i,char) in row.enumerated() where char == "#" {
                    let px = side*(x + Float(i)*3.6), pz = z+side*(4-Float(j))*6
                    paint(px-1.8,px+1.8,pz-3,pz+3,chalk)
                }
            }
        }
        digit(["###","..#","###","..#","###"],-11,-2128,1)
        digit(["###","#..","###","#.#","###"],4,-2128,1)
        digit([".#.","##.",".#.",".#.","###"],-11,-272,-1)
        digit(["###","#.#","###","#.#","###"],4,-272,-1)
    }

    /// Axis-aligned solid. No underside is needed for ground structures.
    private func box(_ x: Float, _ z: Float, _ width: Float, _ depth: Float,
                     _ bottom: Float, _ top: Float, _ tint: V3) {
        let x0 = x-width/2, x1 = x+width/2, z0 = z-depth/2, z1 = z+depth/2
        let a = V3(x0,top,z0), b = V3(x0,top,z1), c = V3(x1,top,z1), d = V3(x1,top,z0)
        let dy = V3(0,top-bottom,0)
        face(a,b,c,d,tint)
        face(a,a-dy,b-dy,b,tint*0.85)
        face(b,b-dy,c-dy,c,tint*0.93)
        face(c,c-dy,d-dy,d,tint*0.90)
        face(d,d-dy,a-dy,a,tint*0.73)
    }

    private func tower(_ x: Float, _ z: Float) {
        paint(x-25,x+17,z-48,z+10,apronShadow)
        box(x,z,25,26,5,12,stone)
        box(x,z,12,12,12,41,chalk)
        box(x-6.12,z,0.4,6,12,40,glass)
        box(x,z-6.1,5,0.5,12,40,slate)
        box(x,z,14,14,35,37,clay)
        func point(_ i: Int, _ radius: Float, _ h: Float) -> V3 {
            let a = Float(i)*Float.pi/4 + .pi/8
            return V3(x+cos(a)*radius,h,z+sin(a)*radius)
        }
        func tier(_ r: Float, _ s: Float, _ a: Float, _ b: Float, _ color: V3) {
            for i in 0..<8 {
                let shade = 0.88 + 0.12*cos(Float(i)*0.785)
                face(point(i,r,a),point(i+1,r,a),point(i+1,s,b),point(i,s,b),color*shade)
            }
        }
        tier(6.5,14,40,45,slate)
        tier(14,14,45,46.5,chalk)
        tier(14,16,46.5,54,glass)
        tier(16,16,54,55,clay)
        tier(16,5,55,58,chalk)
        for i in 0..<8 {
            let a = point(i,14.18,46.5), b = point(i,16.18,54)
            let edge = point(i+1,14.18,46.5)-a
            face(a,a+edge*0.055,b+edge*0.055,b,slate)
        }
        box(x,z,11,11,57.5,59,slate)
        box(x,z,0.9,0.9,59,70,chalk)
        box(x,z,1.4,1.4,70,72,clay)
    }

    private let apronShadow = V3(0.33,0.37,0.385)

    func buildings() {
        tower(145,-1745)
        for (j,z) in ([-1845,-1580,-1430,-980,-830] as [Float]).enumerated() {
            let trim = j%2 == 0 ? clay : glass
            paint(172,256,z-68,z+45,apronShadow)
            paint(114,187,z-0.48,z+0.48,sun)
            paint(165,166,z-13,z+13,sun)
            box(222,z,70,96,5,25,stone)
            box(222,z,72,98,25,27,trim)
            box(222,z,73,99,27,29,chalk)
            box(186.7,z,1,80,5,23,slate)
            for k in 0..<6 {
                let p = z-32.5+Float(k)*13
                box(185.9,p,0.8,12.3,5,21,stone)
                box(185.3,p,0.6,11.8,15,18,glass)
            }
            for k in 0..<4 {
                let p = z-33+Float(k)*22
                box(222,p,56,5,29,30,glass)
            }
        }
        // Terminal, two strips of glazing and sun canopies.
        paint(145,260,-1330,-1150,apronShadow)
        box(213,-1225,89,147,5,16,chalk)
        box(212,-1225,89,149,16,23,glass)
        box(208,-1225,108,156,23,25,stone)
        face(V3(154,23,-1303),V3(154,23,-1147),V3(167.5,23,-1147),V3(167.5,23,-1303),slate)
        box(216,-1225,60,110,25,28,chalk)
        for i in 0..<8 {
            let z: Float = -1295+Float(i)*20
            box(157,z,1.3,1.3,5,23,slate)
            box(168,z,1.6,1.6,13,23,stone)
        }
    }

    private func sock(_ x: Float, _ z: Float) {
        box(x,z,1.2,1.2,5,6,stone)
        box(x,z,0.4,0.4,6,18,chalk)
        func rim(_ section: Int, _ i: Int) -> V3 {
            let a = Float(i)*Float.pi/4
            let d = Float(section)
            let r: Float = 1.3-0.13*d
            return V3(x-1.85*d,17+cos(a)*r-0.08*d*d,z+sin(a)*r)
        }
        for j in 0..<5 {
            for i in 0..<8 {
                let color = j%2 == 0 ? clay : chalk
                face(rim(j,i),rim(j,i+1),rim(j+1,i+1),rim(j+1,i),color)
            }
        }
    }

    func fixtures() {
        sock(-67,-1930)
        sock(-67,-467)
        for s: Float in [-1,1] {
            for i in 0...40 {
                let z = Float(i)*50-2200
                let bulb = i < 4 || i > 36 ? sun : V3(0.88,0.99,1)
                box(s*42,z,1.45,1.45,5,5.45,slate)
                box(s*42,z,1.20,1.20,5.45,5.94,bulb)
            }
            for z: Float in [-2010,-1540,-860,-390] {
                box(s*53,z,5.6,1,5,7.7,slate)
                box(s*53,z,3.6,1.2,6.1,6.75,sun)
            }
        }
        // Service road and bands of coastal evergreens on the west shore.
        paint(-222,-211,-2170,-238,slate)
        for i in 0..<86 {
            let z = -2180+Float(i)*22
            let x = -161+cos(Float(i)*2.4)*34
            let h = 8+4*sin(Float(i)*1.4)
            let shade: Float = i%2 == 0 ? 0.94 : 1.06
            let pine = V3(0.13,0.32,0.255)*shade
            let tip = V3(x,h+5,z)
            let r = h*0.37
            let a = V3(x-r,5,z), b = V3(x,5,z-r), c = V3(x+r,5,z), d = V3(x,5,z+r)
            face(tip,a,b,c,pine*0.84)
            face(tip,c,d,a,pine)
        }
    }
}
