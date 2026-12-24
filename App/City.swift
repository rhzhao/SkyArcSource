import Metal
import simd

/// Each district has one static mesh. Successively longer index prefixes add
/// roof fittings and vegetation, then street furniture. No per-frame rebuild.
final class BayCity {
    private struct District {
        let mesh: Mesh
        let skyline, neighborhood: Int
        let center, extent: V3
    }
    private var districts = [District]()
    private var lots = [[CityHull]](repeating: [], count: 6*13)

    /// The street grid is also the spatial index. Only test the solid
    /// building envelopes of the current lot, independent of visual LOD.
    func intersects(_ p: V3) -> Bool {
        guard p.y <= 245, p.x >= 630, p.x <= 1610, p.z >= -1760, p.z <= 320 else {
            return false
        }
        if p.x < 640 || p.x >= 1600 { return p.y <= 6.36 }
        if p.y <= 6 { return true }
        let column = min(5, Int((p.x-640)/160))
        let row = min(12, Int((p.z+1760)/160))
        if abs(p.x-Float(column*160+720)) > 70.5 ||
            abs(p.z-Float(row*160-1680)) > 70.5 { return false }
        if p.y <= 6.3 { return true }
        for hull in lots[row*6+column] where hull.contains(p) { return true }
        return false
    }

    init(_ device: MTLDevice) {
        for row in stride(from: 0, to: 13, by: 4) {
            for column in [0, 3] {
                let builder = CityBuilder()
                for j in row..<min(row+4,13) {
                    for i in column..<(column+3) {
                        builder.block(i,j)
                        lots[j*6+i] = builder.solids
                    }
                }
                let mesh = builder.finish(device)
                districts.append(District(mesh: mesh, skyline: builder.ends[0],
                                          neighborhood: builder.ends[1],
                                          center: (builder.low + builder.high)*0.5,
                                          extent: (builder.high - builder.low)*0.5))
            }
        }
    }

    func draw(_ encoder: MTLRenderCommandEncoder, camera: TerrainCamera,
              light: SunRegion?, visibility: Float) {
        let neighborhood = min(2200, visibility*0.36)
        let street = min(910, visibility*0.15)
        for part in districts {
            let c = part.center, e = part.extent
            let delta = max(abs(camera.eye - c) - e, V3.zero)
            let d2 = dot(delta,delta)
            guard d2 < visibility*visibility else { continue }
            if let light {
                guard light.intersects(c,e) else { continue }
            } else {
                guard camera.sees(c,e) else { continue }
            }
            let mesh = part.mesh
            var count = part.skyline
            if d2 < neighborhood*neighborhood { count = part.neighborhood }
            if light == nil && d2 < street*street { count = mesh.count }
            encoder.setVertexBuffer(mesh.vertices,offset:0,index:0)
            encoder.drawIndexedPrimitives(type:.triangle,indexCount:count,indexType:mesh.indexType,
                                          indexBuffer:mesh.indices,indexBufferOffset:0)
        }
    }
}

private struct CityHull {
    let base, size: V3
    let taper: Float
    let sides: Int

    func contains(_ p: V3) -> Bool {
        let d = p - base
        guard d.y >= 0, d.y <= size.y else { return false }
        let scale = 1 + (taper-1)*(d.y/size.y)
        let u = abs(d.x)*2/size.x, v = abs(d.z)*2/size.z
        guard max(u,v) <= scale else { return false }
        if sides == 4 { return true }
        // Match the octagon's diagonal vertices at 1.25 / sqrt(2).
        if sides == 8 { return max(u,v) + 0.131371*min(u,v) <= scale }
        return u*u + v*v <= scale*scale
    }
}

private final class CityBuilder {
    private var vertices = [Vertex]()
    private var indices = [[UInt32]](repeating: [], count: 3)
    private(set) var ends = [Int]()
    private(set) var solids = [CityHull]()
    private(set) var low = V3(repeating: .greatestFiniteMagnitude)
    private(set) var high = V3(repeating: -.greatestFiniteMagnitude)
    private var seed: UInt32 = 1
    private let cement = V3(0.71,0.699,0.648)
    private let chalk = V3(0.89,0.886,0.83)
    private let blue = V3(0.184,0.416,0.534)
    private let steel = V3(0.249,0.29,0.34)
    private let grass = V3(0.352,0.493,0.233)
    private let amber = V3(0.99,0.702,0.294)
    private let brick = V3(0.681,0.319,0.212)

    func finish(_ device: MTLDevice) -> Mesh {
        let core = indices[0].count
        ends = [core,core + indices[1].count]
        return Mesh(device,vertices,indices.flatMap { $0 })
    }

    private func random() -> Float {
        seed = seed &* 1664525 &+ 1013904223
        return Float(seed >> 8) / 16777216
    }

    /// A rectangular, octagonal or elliptical footprint with optional taper.
    /// Omit buried bottom faces.
    private func mass(_ lod: Int, _ x: Float, _ z: Float, _ y: Float,
                      _ width: Float, _ depth: Float, _ height: Float,
                      _ color: V3, _ material: Float = 1,
                      sides: Int = 4, taper: Float = 1) {
        if lod == 0 && y >= 6.3 {
            solids.append(CityHull(base: V3(x,y,z), size: V3(width,height,depth),
                                   taper: taper, sides: sides))
        }
        let start = UInt32(vertices.count)
        let tint = V4(color,material)
        for i in 0..<sides {
            var u: Float, v: Float
            if sides == 4 {
                u = i == 0 || i == 3 ? -1 : 1
                v = i < 2 ? -1 : 1
            } else {
                let a = Float(i)*2*Float.pi/Float(sides)
                u = cos(a)
                v = sin(a)
                if sides == 8 {
                    u = min(1,max(-1,u*1.25))
                    v = min(1,max(-1,v*1.25))
                }
            }
            let dx = width*u*0.5, dz = depth*v*0.5
            vertices.append(Vertex(pos:V4(x+dx,y,z+dz,1),color:tint))
            vertices.append(Vertex(pos:V4(x+dx*taper,y+height,z+dz*taper,1),color:tint))
            let a = start + UInt32(i*2), b = start + UInt32(((i+1)%sides)*2)
            indices[lod] += [a,a+1,b+1,a,b+1,b]
            if i >= 2 { indices[lod] += [start+1,a+1,a-1] }
        }
        let r = max(1,taper)*0.5
        low = min(low,V3(x-width*r,y,z-depth*r))
        high = max(high,V3(x+width*r,y+height,z+depth*r))
    }

    func block(_ i: Int, _ j: Int) {
        solids = []
        seed = UInt32(91*i+193*j+31) &* 747796405
        let x = Float(i*160+720), z = Float(j*160-1680)
        let park = (i*3+j*7)%13 == 4
        mass(0,x,z,-2,160,160,8,V3(0.223,0.234,0.25))
        mass(0,x,z,6,141,141,0.30,park ? grass : cement*(0.87+random()*0.11))
        if i == 0 || i == 5 {
            let side: Float = i == 0 ? -1 : 1
            mass(0,x+side*85,z,-2,10,160,8.36,cement)
            mass(1,x+side*89,z,6.36,1.4,160,0.84,chalk)
            if i == 0 && j%3 != 1 { harbor(z) }
        }
        if park {
            garden(x,z)
        } else if i == 1 && j == 3 {
            pavilion(x,z)
        } else {
            for dx: Float in [-33,33] {
                for dz: Float in [-33,33] {
                    building(x+dx+random()*6-3,z+dz+random()*6-3)
                }
            }
        }
        for s: Float in [-1,1] {
            for k in 0..<6 {
                let t = Float(k*22-55)
                tree(x+s*65,z+t,0.78+0.6*random())
                if k%2 == 0 {
                    mass(2,x+t,z+s*68,6.3,0.25,0.25,7.2,steel)
                    mass(2,x+t,z+s*68,13.5,0.7,2.1,0.36,amber,3)
                }
                if random() > 0.28 {
                    car(x+s*(73+4*Float(k%2)),z+t,alongZ:true)
                    car(x+t,z+s*(73+4*Float(k%2)),alongZ:false)
                }
            }
        }
    }

    private func building(_ x: Float, _ z: Float) {
        let dx = (x-1090)/480, dz = (z+650)/680
        let skyline = max(0,1 - dx*dx - dz*dz)
        let width = 33 + 18*random(), depth = 32 + 19*random()
        let shape = Int(5 * random())
        let roof = cement*(0.7+0.38*random())
        if skyline > 0.1 && random() < 0.46 + 0.43*skyline {
            let podium = 13 + 6*random()
            let hero = abs(x-1073)<8 && abs(z+687)<8
            let top: Float = hero ? 207 : 37 + skyline*(29+102*random())
            let glass = [blue,V3(0.28,0.519,0.555),V3(0.267,0.322,0.419),
                         V3(0.359,0.51,0.649),V3(0.179,0.32,0.414)][shape]
            mass(0,x,z,6.3,54,54,podium-6.3,roof,2)
            mass(1,x,z,podium-1.5,55,55,1.6,chalk)
            let w = width*0.81, d = depth*0.81
            if hero || shape == 0 {
                // Harbour beacon with a faceted crown and tapered lantern.
                mass(0,x,z,podium,w,d,top-podium,glass,2,sides:8,taper:0.61)
                mass(0,x,z,top,w*0.64,d*0.64,4,chalk,sides:8)
                mass(0,x,z,top+4,w*0.59,d*0.59,11,blue,2,sides:8,taper:0.3)
                mass(0,x,z,top+15,2,2,20,steel,taper:0.31)
                mass(1,x,z,top+35,1.4,1.4,1.35,V3(1,0.17,0.07),3)
            } else if shape == 1 || shape == 2 {
                // Curved hotel wings and alternating sky gardens.
                let sides = shape == 1 ? 12 : 4
                let step = (top-podium)/3
                for k in 0..<3 {
                    let y = podium + Float(k)*step, r = 1-Float(k)*0.14
                    mass(0,x,z,y,w*r,d*r,step,glass,2,sides:sides)
                    mass(1,x,z,y+step-1,w*r+1.4,d*r+1.4,1.1,chalk,sides:sides)
                }
                mass(1,x,z,top,w*0.5,d*0.5,4,steel,sides:sides)
            } else {
                mass(0,x,z,podium,w,d,top-podium,glass,2)
                mass(0,x+w*0.28,z,podium,w*0.29,d+3,top-podium+8,roof)
                for side: Float in [-1,1] {
                    mass(1,x-w*0.48,z+side*d*0.5,podium,1.7,1.75,top-podium+2,chalk)
                }
                mass(1,x-w*0.18,z,top,w*0.4,d*0.45,3.3,steel)
            }
        } else {
            let height = 7+floor(7*random()+6*skyline)*3.55
            let top: Float = 6.3 + height
            let walls = [V3(0.786,0.638,0.483),cement,chalk,V3(0.739,0.512,0.413),
                         V3(0.709,0.682,0.63)][shape]
            mass(0,x,z,6.3,width,depth,height,walls,2)
            if shape == 0 || shape == 3 {
                mass(0,x,z,top,width+1.6,depth+1.6,5,brick*(0.83+0.26*random()),taper:0.53)
                mass(1,x+width*0.22,z,top+4,2.1,2.1,2.45,cement)
            } else {
                mass(0,x,z,top-0.25,width+1,depth+1,0.75,roof)
                mass(1,x-width*0.21,z+4,top+0.5,8,9.7,3.2,steel)
                for dz: Float in [-7,0,7] {
                    mass(2,x+width*0.21,z+dz,top+0.5,7,5.3,0.6,blue,2)
                }
                for level in 1..<Int(height/7) {
                    mass(2,x,z-depth*0.5,6.3+7*Float(level),width*0.89,4,0.51,chalk)
                }
            }
            mass(2,x,z-depth*0.5,9.35,12,6,0.6,shape == 0 ? blue : brick)
        }
    }

    private func tree(_ x: Float, _ z: Float, _ scale: Float) {
        let leaf = V3(0.15+random()*0.104,0.28+0.165*random(),0.15)
        mass(1,x,z,6.3,0.61,0.61,3*scale,V3(0.299,0.22,0.164))
        mass(1,x,z,6.3+2.4*scale,5.3*scale,5.3*scale,5.4*scale,leaf,sides:5,taper:0.33)
        mass(2,x,z,6.3+1.6*scale,2*scale,2*scale,0.8*scale,leaf*0.87,sides:5,taper:2.65)
    }

    private func garden(_ x: Float, _ z: Float) {
        mass(0,x,z,6.3,132,6,0.12,cement)
        for sign: Float in [-1,1] {
            mass(0,x,z+sign*39,6.3,6,54,0.12,cement)
            for k in 0..<36 {
                let dx = (k%2 == 0 ? Float(1) : -1)*(9+48*random())
                let dz = sign*(11+48*random())
                tree(x+dx,z+dz,1+0.84*random())
            }
        }
        mass(0,x,z,6.3,30,30,1.1,chalk,sides:16)
        mass(0,x,z,7.4,27,27,0.18,V3(0.25,0.69,0.74),2,sides:16)
        mass(1,x,z,7.58,5,5,9,cement,sides:8,taper:0.44)
        mass(1,x,z,16.58,2,2,1.4,amber,3,sides:8)
    }

    private func pavilion(_ x: Float, _ z: Float) {
        // An elliptical waterfront arena with a floating annular canopy.
        mass(0,x,z,6.3,108,90,19,blue,2,sides:24,taper:1.14)
        mass(0,x,z,25.3,109,90,0.8,steel,sides:24)
        mass(0,x,z,26.1,65,58,5,blue,2,sides:24,taper:0.84)
        solids.append(CityHull(base: V3(x,25.1,z), size: V3(134,9.9,112),
                               taper: 0.53, sides: 24))
        let start = UInt32(vertices.count)
        for k in 0..<48 {
            let angle = Float(k)*Float.pi/24
            let dx = cos(angle), dz = sin(angle)
            let peak: Float = k%2 == 0 ? 0 : 3
            vertices.append(Vertex(pos:V4(x+dx*67,25.1+peak,z+dz*56,1),color:V4(chalk,1)))
            vertices.append(Vertex(pos:V4(x+dx*31,32+peak,z+dz*27,1),color:V4(chalk,1)))
            let a = start+UInt32(k*2), b = start+UInt32((k+1)%48*2)
            indices[0] += [a,a+1,b,b,a+1,b+1]
        }
        for k in 0..<24 {
            let angle = Float(k)*Float.pi/12
            mass(1,x+cos(angle)*61,z+sin(angle)*51,6.3,1.9,1.9,19.6,chalk)
        }
    }

    private func car(_ x: Float, _ z: Float, alongZ: Bool) {
        let paint = [blue,steel,brick,chalk,amber,steel,chalk][Int(random()*7)]
        let w: Float = alongZ ? 1.93 : 4.8
        let d: Float = alongZ ? 4.8 : 1.93
        mass(2,x,z,6.05,w,d,0.92,paint)
        mass(2,x,z,6.97,w*0.79,d*0.79,0.72,steel,taper:0.69)
    }

    private func harbor(_ z: Float) {
        mass(0,583,z,-0.5,94,10,2.9,V3(0.547,0.422,0.305))
        mass(0,538,z,-0.5,7,125,2.9,cement)
        mass(0,622,z,2.4,16,9,3.65,cement)
        for i in 0..<4 {
            let x = Float(551+i*20)
            for sign: Float in [-1,1] {
                let moor = z+sign*25
                mass(1,x,moor,-0.25,2.6,40,2.16,cement)
                mass(1,x,z+sign*44,1.91,0.7,0.7,1,amber,3)
                if random() < 0.23 { continue }
                let length = 18+random()*15
                mass(0,x+8,moor,-0.85,6,length*0.74,3.35,chalk,sides:8,taper:1.32)
                mass(1,x+8,moor,2.5,5.2,length*0.59,2.7,blue,2,taper:0.79)
                mass(1,x+8,moor,5.2,4.9,length*0.53,0.65,chalk)
                mass(2,x+8,moor,5.85,0.3,0.3,11,steel)
            }
        }
    }
}
