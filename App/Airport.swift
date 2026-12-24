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
    private let chalk = V3(0.90,0.91,0.88)
    private let metal = V3(0.38,0.45,0.48)
    private let rubber = V3(0.07,0.08,0.095)
    private let ice = V3(0.85,0.96,1.0)
    private enum Finish: Float { case matte = 1, glazing = 2, light = 3 }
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

    private func face(_ a: V3, _ b: V3, _ c: V3, _ d: V3, _ tint: V3, _ finish: Finish = .matte) {
        let n = UInt32(vertices.count)
        let paint = V4(tint,finish.rawValue)
        for p in [a,b,c,d] {
            vertices.append(Vertex(pos:V4(p,1),color:paint))
        }
        indices.append(contentsOf:[n,n+1,n+2,n,n+2,n+3])
    }

    private func triangle(_ a: V3, _ b: V3, _ c: V3, _ tint: V3) {
        let n = UInt32(vertices.count)
        for p in [a,b,c] { vertices.append(Vertex(pos: V4(p,1), color: V4(tint,1))) }
        indices += [n, n+1, n+2]
    }

    // A short turned profile around a mast or wheel axle. Two rings share
    // vertices around the circumference. A zero end radius closes the cap.
    private func lathe(_ a: V3, _ b: V3, _ r0: Float, _ r1: Float,
                       _ color: V3, _ finish: Finish = .matte, sides: Int = 8) {
        let axis = normalize(b-a)
        let u = normalize(cross(axis, abs(axis.y) > 0.9 ? V3(1,0,0) : V3(0,1,0)))
        let v = cross(axis,u)
        let n = UInt32(vertices.count)
        let tint = V4(color, finish.rawValue)
        let stride: UInt32 = r1 == 0 ? 1 : 2
        for i in 0..<sides {
            let angle = Float(i)*2*Float.pi/Float(sides)
            let radius = u*cos(angle) + v*sin(angle)
            vertices.append(Vertex(pos:V4(a+radius*r0,1),color:tint))
            if r1 > 0 { vertices.append(Vertex(pos:V4(b+radius*r1,1),color:tint)) }
            let k = n + UInt32(i)*stride, m = n + UInt32((i+1)%sides)*stride
            if r1 == 0 { indices += [k,m,n+UInt32(sides)] }
            else { indices += [k,m,m+1,k,m+1,k+1] }
        }
        if r1 == 0 { vertices.append(Vertex(pos:V4(b,1),color:tint)) }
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
                     _ bottom: Float, _ top: Float, _ tint: V3, _ finish: Finish = .matte) {
        let x0 = x-width/2, x1 = x+width/2, z0 = z-depth/2, z1 = z+depth/2
        let a = V3(x0,top,z0), b = V3(x0,top,z1), c = V3(x1,top,z1), d = V3(x1,top,z0)
        let dy = V3(0,top-bottom,0)
        face(a,b,c,d,tint,finish)
        face(a,a-dy,b-dy,b,tint*0.85,finish)
        face(b,b-dy,c-dy,c,tint*0.93,finish)
        face(c,c-dy,d-dy,d,tint*0.90,finish)
        face(d,d-dy,a-dy,a,tint*0.73,finish)
    }

    private func tower(_ x: Float, _ z: Float) {
        paint(x-25,x+17,z-48,z+10,apronShadow)
        box(x,z,25,26,5,12,stone)
        box(x,z,12,12,12,41,chalk)
        box(x-6.12,z,0.4,6,12,40,glass,.glazing)
        box(x,z-6.1,5,0.5,12,40,slate)
        box(x,z,14,14,35,37,clay)
        func point(_ i: Int, _ radius: Float, _ h: Float) -> V3 {
            let a = Float(i)*Float.pi/4 + .pi/8
            return V3(x+cos(a)*radius,h,z+sin(a)*radius)
        }
        func tier(_ r: Float, _ s: Float, _ a: Float, _ b: Float, _ color: V3, _ finish: Finish = .matte) {
            for i in 0..<8 {
                let shade = 0.88 + 0.12*cos(Float(i)*0.785)
                face(point(i,r,a),point(i+1,r,a),point(i+1,s,b),point(i,s,b),color*shade,finish)
            }
        }
        tier(6.5,14,40,45,slate)
        // Cantilevered gallery, stainless railing and inclined window divisions.
        tier(14,16.5,45,45.45,chalk)
        tier(16.5,16.5,45.45,46.5,metal)
        tier(16.5,14,46.5,46.5,chalk)
        tier(16.45,16.45,47.1,47.18,slate)
        tier(16.45,16.45,47.74,47.86,slate)
        tier(14,16,46.5,54,glass,.glazing)
        tier(16,16,54,55,clay)
        tier(16,5,55,58,chalk)
        for i in 0..<8 {
            let a = point(i,14.18,46.5), b = point(i,16.18,54)
            let edge = point(i+1,14.18,46.5)-a
            let topEdge = point(i+1,16.18,54)-b
            for t: Float in [0,0.33,0.66] {
                face(a+edge*t, a+edge*(t+0.025), b+topEdge*(t+0.025), b+topEdge*t, slate)
                let base = point(i,16.45,46.5)
                let post = base+(point(i+1,16.45,46.5)-base)*t
                box(post.x,post.z,0.13,0.13,46.5,47.86,slate)
            }
        }
        box(x,z,11,11,57.5,59,slate)
        box(x,z,0.9,0.9,59,70,chalk)
        box(x,z,1.1,1.1,70,70.8,clay,.light)
        for d: Float in [-1,1] {
            box(x+d*4,z,0.24,0.24,59,65+d,chalk)
            box(x+d*4,z,0.42,0.42,65+d,65.5+d,clay,.light)
            box(x+d*12.55,z,0.3,23,7,10,glass,.glazing)
            box(x,z+d*13.1,22,0.4,7,10,glass,.glazing)
        }
        for i in 0...4 {
            let y = 14+Float(i)*4.5
            box(x,z,12.9,12.9,y,y+0.48,metal)
        }
        box(x,z,26,27,12,12.65,slate)
    }

    private let apronShadow = V3(0.33,0.37,0.385)

    private func hangar(_ z: Float, trim: V3) {
        paint(182,260,z-51,z+50,apronShadow)
        paint(114,187,z-0.33,z+0.33,sun)
        paint(165,166,z-13,z+13,sun)
        box(222,z,70,96,5,25,stone)
        box(222,z,72,98,25,26.65,trim)
        // A continuous barrel vault with four strips of recessed roof glazing.
        func edge(_ x: Float, _ section: Int, _ rise: Float = 0) -> V3 {
            let t = Float(section)/12-1
            return V3(x,26.65+rise+6.5*(1-t*t),z+t*49)
        }
        for j in 0..<24 {
            let a = edge(186,j), b = edge(186,j+1)
            let window = j%6 == 3
            let roof = j%2 == 0 ? chalk : chalk*0.96
            if window {
                face(a,b,edge(193,j+1),edge(193,j),roof)
                face(edge(193,j),edge(193,j+1),edge(250,j+1),edge(250,j),glass,.glazing)
                face(edge(250,j),edge(250,j+1),edge(258,j+1),edge(258,j),roof)
            } else { face(a,b,edge(258,j+1),edge(258,j),roof) }
            if j > 0 {
                let lip = edge(186,j,0.16)
                face(a,lip,edge(258,j,0.16),edge(258,j),metal)
            }
            for x: Float in [186,258] {
                let v = edge(x,j), w = edge(x,j+1)
                triangle(V3(x,26.65,z),v,w,metal)
                let rim: Float = x == 186 ? 185.95 : 258.05
                face(edge(rim,j,0.04),edge(rim,j+1,0.04),edge(rim,j+1,-0.3),edge(rim,j,-0.3),chalk)
            }
        }
        box(186.7,z,1,80,5,23,slate)
        for k in 0..<8 {
            let p = z-35+Float(k)*10
            box(185.96,p,0.85,9.65,5,22.5,stone*1.09)
            box(185.36,p,0.52,9.1,14,17.2,glass,.glazing)
            box(185.34,p,0.54,0.22,14,17.2,slate)
            box(185.29,p,0.55,9.2,7,7.65,trim)
            for side: Float in [-1,1] {
                let end = z+side*48.16
                let x = 191+Float(k)*8.8
                box(x,end,8.1,0.42,16,20,glass,.glazing)
                box(x-4.05,end,0.65,1.0,5,25,metal)
                box(x,end,7.5,0.45,6,6.65,trim)
            }
        }
        box(185.9,z,2.65,84,22.8,23.8,slate)
        for d: Float in [-1,1] {
            box(185.0,z+d*39,1.2,2.8,23.8,24.55,ice,.light)
            box(221,z+d*48.55,4.5,0.9,5,11.4,slate)
        }
    }

    func buildings() {
        tower(145,-1745)
        for (j,z) in ([-1845,-1580,-1430,-980,-830] as [Float]).enumerated() {
            hangar(z,trim: j%2 == 0 ? V3(0.79,0.27,0.12) : V3(0.21,0.4,0.49))
        }
        // Terminal, two strips of glazing and sun canopies.
        paint(155,261,-1309,-1146,apronShadow)
        box(213,-1225,89,147,5,16,chalk)
        box(212,-1225,89,149,16,23,glass,.glazing)
        box(208,-1225,108,156,23,25,stone)
        face(V3(154,23,-1303),V3(154,23,-1147),V3(167.5,23,-1147),V3(167.5,23,-1303),slate)
        box(216,-1225,60,110,25,28,chalk)
        box(167.8,-1225,2,143,5,14,glass,.glazing)
        box(163,-1225,15,152,13,14,slate)
        box(155.4,-1225,0.6,152,13,14,clay)
        for i in 0..<29 {
            let z: Float = -1295+Float(i)*5
            box(166.63,z,0.7,0.36,5,13,metal)
            box(167.4,z,0.74,0.36,16,23,slate)
            if i%4 == 0 {
                box(157,z,1,1,5,23,slate)
                box(158,z,2.2,1.2,21,22,ice,.light)
                lathe(V3(157,15,z),V3(165,23,z),0.35,0.35,metal,sides:5)
            }
        }
        for i in 0..<5 {
            let z = -1268+Float(i)*21
            box(211,z,41,12,28,28.28,slate)
            for x: Float in [196,206,216,226] {
                box(x,z,9.55,11.6,28.28,28.55,V3(0.09,0.17,0.22),.glazing)
            }
        }
        // Smaller service court near the southern runway entrance.
        paint(114,208,-1993,-1930,V3(0.48,0.50,0.51))
        paint(145,207,-1985,-1960,apronShadow)
        box(176,-1972,51,20,5,12,stone)
        box(176,-1972,52,21,12,13,clay)
        box(176,-1972,53,22,13,13.5,chalk)
        box(176,-1972,36,12,13.5,14,metal)
        for k in 0..<6 {
            let x = 155+Float(k)*8.3
            box(x,-1982.14,7.55,0.4,7,10.75,glass,.glazing)
            box(x,-1961.8,7.45,0.45,5,11,slate)
        }
        box(150.15,-1972,1,16,7,10.75,glass,.glazing)
        for k in 0...5 {
            let x = 122+Float(k)*4
            paint(x-0.10,x+0.10,-1985,-1977,chalk)
        }
        for (i,p) in [(124,-1981),(132,-1981),(162,-1941),(145,-1880),
                      (138,-1260),(145,-1255),(152,-840)].enumerated() {
            van(Float(p.0),Float(p.1),i%2 == 0 ? sun : chalk)
        }
        for z: Float in [-1957,-1785,-1647,-1338,-1110,-905,-773] {
            floodlights(124,z)
        }
    }

    private func van(_ x: Float, _ z: Float, _ color: V3) {
        paint(x-1.18,x+1.18,z-2.79,z+2.69,V3(0.25,0.28,0.29))
        box(x,z,2.2,5.2,5.34,5.64,rubber)
        box(x,z,2.27,5.3,5.64,6.45,color)
        box(x,z-1.16,2.12,2.16,6.45,7.32,glass,.glazing)
        box(x,z-1.16,2.32,2.32,7.32,7.49,color)
        box(x,z+1.33,2.21,2.45,6.45,7.10,stone)
        box(x,z-1.1,1.31,0.45,7.49,7.77,sun,.light)
        box(x,z-2.67,1.18,0.1,5.68,6.18,rubber)
        for side: Float in [-1,1] {
            box(x+side*0.86,z-2.69,0.47,0.11,5.84,6.18,ice,.light)
            box(x+side*0.9,z+2.68,0.38,0.11,5.75,6.21,clay,.light)
            box(x+side*1.07,z-1.33,0.09,0.1,6.45,7.32,color)
            for dz: Float in [-1.65,1.65] {
                let hub = V3(x+side*1.22,5.45,z+dz)
                let axis = V3(side,0,0)
                lathe(hub-axis*0.38,hub,0.45,0.45,rubber)
                lathe(hub,hub+axis*0.045,0.45,0.23,rubber)
                lathe(hub+axis*0.045,hub+axis*0.07,0.23,0,metal)
            }
        }
    }

    private func floodlights(_ x: Float, _ z: Float) {
        box(x,z,1.35,1.35,5,6.45,stone)
        lathe(V3(x,6.45,z),V3(x,28,z),0.38,0.17,metal)
        box(x,z,0.8,5.1,27.5,28.2,slate)
        for i in -1...1 {
            let p = z+Float(i)*1.7
            box(x,p,0.85,1.44,28.2,29.42,metal)
            face(V3(x-0.87,29.29,p-0.62),V3(x-0.87,29.29,p+0.62),
                 V3(x-0.44,28.30,p+0.62),V3(x-0.44,28.30,p-0.62),ice,.light)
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

    // Fixtures keep their shape at low camera elevations. The small lit cap
    // is separate from the metal guard, so only the lens emits at dusk.
    private func edgeLamp(_ x: Float, _ z: Float, _ lens: V3) {
        func at(_ h: Float) -> V3 { V3(x,5+h,z) }
        lathe(at(0),at(0.09),0.49,0.19,metal)
        lathe(at(0.09),at(0.42),0.11,0.11,sun,sides:6)
        lathe(at(0.39),at(0.49),0.18,0.27,slate)
        lathe(at(0.49),at(0.68),0.26,0.19,lens,.light)
        lathe(at(0.68),at(0.75),0.19,0,lens,.light)
    }

    private func board(_ x: Float, _ z: Float) {
        // Dual-sided taxiway marker, mounted on two feet above the grass.
        for dx: Float in [-1.5,1.5] {
            box(x+dx,z,0.58,0.56,5,5.17,stone)
            box(x+dx,z,0.19,0.19,5.17,5.5,metal)
        }
        box(x,z,4.6,0.35,5.5,7.55,rubber)
        for facing: Float in [-1,1] {
            func plate(_ x0: Float, _ y0: Float, _ x1: Float, _ y1: Float, _ color: V3, _ d: Float) {
                let depth = z+facing*d
                func point(_ u: Float, _ v: Float) -> V3 { V3(x-facing*u,v,depth) }
                face(point(x0,y0),point(x0,y1),point(x1,y1),point(x1,y0),color)
            }
            let yellow = V3(1,0.74,0.04)
            plate(-2.17,5.61,2.17,7.43,yellow,0.18)
            plate(-2.10,5.68,-0.29,7.36,rubber,0.20)
            let glyph = ["..##..",".#..#.",".#..#.",".####.","#....#","#....#"]
            for (row, text) in glyph.enumerated() {
                for (col, char) in text.enumerated() where char == "#" {
                    let u = -1.83+Float(col)*0.21, v = 6.94-Float(row)*0.21
                    plate(u,v,u+0.21,v+0.21,yellow,0.22)
                }
            }
            plate(0.10,6.42,1.8,6.63,rubber,0.20)
            let sign: Float = x*facing > 0 ? -1 : 1
            for d: Float in [-1,1] {
                func arrow(_ u: Float, _ v: Float) -> V3 {
                    V3(x-facing*(0.97+u*sign),6.525+v*d,z+facing*0.21)
                }
                face(arrow(0.96,0),arrow(0.37,0.59),arrow(0.09,0.59),arrow(0.68,0),rubber)
            }
        }
    }

    private func evergreen(_ x: Float, _ z: Float, _ height: Float, _ seed: Float) {
        let trunk = V3(x,5,z)
        lathe(trunk,trunk+V3(0,height*0.44,0),height*0.024,height*0.012,
              V3(0.23,0.17,0.11),sides:5)
        let pine = V3(0.105,0.259,0.19) * (1+0.16*cos(seed*1.21))
        for tier in 0...2 {
            let k = Float(tier), phase = k*2.07+seed
            let radius = height*(0.29-0.064*k)
            let center = trunk+V3(0,height*(0.14+0.20*k),0)
            let peak = center+V3(0.28*sin(seed),height*0.46,0.25*cos(phase))
            func leaf(_ i: Int) -> V3 {
                let a = phase+Float(i%10)*Float.pi/5
                let r: Float = radius*(i%2 == 0 ? 1 : 0.76)
                let lift: Float = i%2 == 0 ? 0 : 0.08*height
                return center+V3(cos(a)*r,lift,sin(a)*r)
            }
            for i in 0..<10 {
                let shade: Float = 0.75+0.14*k+(i%2 == 0 ? 0.09 : 0)
                triangle(leaf(i),leaf(i+1),peak,pine*shade)
            }
        }
    }

    func fixtures() {
        sock(-67,-1930)
        sock(-67,-467)
        for s: Float in [-1,1] {
            for i in 0...40 {
                let z = Float(i)*50-2200
                edgeLamp(s*42,z,i < 4 || i > 36 ? sun : ice)
            }
            for z: Float in [-2010,-1540,-860,-390] { board(s*53,z) }
            for i in 0..<12 {
                let x = s*(3+Float(i)*3.1)
                for z: Float in [-2198,-202] {
                    lathe(V3(x,5,z),V3(x,5.04,z),0.34,0,V3(0.28,1,0.65),.light)
                }
            }
        }
        for i in 0..<80 {
            let z = -2195+Float(i)*25
            lathe(V3(0,5,z),V3(0,5.025,z),0.31,0.17,metal)
            lathe(V3(0,5.025,z),V3(0,5.045,z),0.17,0,ice,.light)
        }
        for i in 0...47 {
            let z = -2140+Float(i)*40
            if abs(z+1190)<20 || abs(z+2138)<20 || abs(z+262)<20 { continue }
            lathe(V3(81,5,z),V3(81,5.36,z),0.19,0.19,metal,sides:5)
            lathe(V3(81,5.36,z),V3(81,5.68,z),0.23,0,V3(0.14,0.48,1),.light,sides:5)
        }
        paint(-222,-211,-2170,-238,slate)
        paint(-221.53,-221.27,-2170,-238,stone)
        paint(-211.73,-211.47,-2170,-238,stone)
        for i in 0..<120 {
            let t = Float(i)
            let z = -2180+t*16+sin(t*8.43)*7
            let x = -148+cos(t*2.4)*34+sin(t*13.27)*18
            evergreen(x,z,11+5*sin(t*1.4),t)
        }
        for i in 0..<68 {
            let t = Float(i)
            evergreen(273+cos(t*13.3)*6,-2125+t*27+sin(t*1.3)*9,9+3*cos(t*1.4),t)
        }
    }
}
