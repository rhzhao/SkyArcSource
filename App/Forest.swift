import Metal
import simd

// Sixteen terrain cells per 128 m grove. Only the grove origin, height
// offset and range cross the CPU/GPU boundary. Tree sites live in world
// coordinates, so replacing a streaming slot never changes the vegetation.
final class Forest {
    private let shapes: [Mesh]
    private var groups = [[V4](), [V4](), [V4]()]
    #if os(iOS)
    private let near: Float = 225, middle: Float = 520, far: Float = 1200
    #else
    private let near: Float = 310, middle: Float = 660, far: Float = 1440
    #endif

    init(_ device: MTLDevice) {
        shapes = (0..<3).map { Self.tree(device, level: $0) }
    }

    func draw(_ encoder: MTLRenderCommandEncoder, patches: [Patch?],
              camera: TerrainCamera, light: SunRegion?, visibility: Float) {
        // In the outer cascade a whole crown spans roughly one texel.
        if let light, light.projection.w > 2000 { return }
        let limit = min(far, visibility*0.34)
        guard limit > 0 else { return }
        for i in groups.indices { groups[i].removeAll(keepingCapacity: true) }
        for case let patch? in patches {
            guard patch.high >= 10, patch.low < 800 else { continue }
            let center = patch.center + V3(0,12,0)
            let extent = patch.extent + V3(13,20,13)
            let delta = simd_max(abs(center-camera.eye)-extent, .zero)
            guard simd_length_squared(delta) < limit*limit,
                  light?.intersects(center,extent) ?? camera.sees(center,extent) else { continue }
            let half = V3(77,extent.y,77)
            let start = patch.tile.origin
            let base = patch.tile.slot * Tile.stride
            for z in 0..<8 {
                for x in 0..<8 {
                    let p = start + SIMD2<Float>(Float(x*128),Float(z*128))
                    let c = V3(p.x+64,center.y,p.y+64)
                    let d = simd_max(abs(c-camera.eye)-half, .zero)
                    let distance2 = simd_length_squared(d)
                    guard distance2 < limit*limit,
                          light?.intersects(c,half) ?? camera.sees(c,half) else { continue }
                    let level = distance2 > middle*middle ? 2 :
                        (light != nil || distance2 > near*near ? 1 : 0)
                    groups[level].append(V4(p.x,p.y,Float(base+z*132+x*4),limit))
                }
            }
        }
        for i in groups.indices where !groups[i].isEmpty {
            let mesh = shapes[i]
            encoder.setVertexBuffer(mesh.vertices,offset:0,index:0)
            groups[i].withUnsafeBufferPointer { list in
                for first in stride(from:0,to:list.count,by:240) {
                    let count = min(240,list.count-first)
                    encoder.setVertexBytes(list.baseAddress!+first,length:count*16,index:3)
                    encoder.drawIndexedPrimitives(type:.triangle,indexCount:mesh.count,
                        indexType:mesh.indexType,indexBuffer:mesh.indices,indexBufferOffset:0,
                        instanceCount:count * Self.sites(i))
                }
            }
        }
    }

    private static func sites(_ level: Int) -> Int { level == 2 ? 32 : 64 }

    // Two silhouettes with the same topology. The shader selects one per
    // instance. Position.w stores batch stride, color.w encodes occlusion
    // and is negative on bark. All measurements are relative to tree height.
    private static func tree(_ device: MTLDevice, level: Int) -> Mesh {
        var vertices = [Vertex](), indices = [UInt32]()
        func point(_ fir: V3, _ oak: V3, _ shade: Float) -> UInt32 {
            let index = UInt32(vertices.count)
            let firShape = fir*V3(1.13,1,1.13), oakShape = oak*V3(1.07,1,1.07)
            vertices.append(Vertex(pos:V4(firShape,Float(sites(level))),color:V4(oakShape,shade)))
            return index
        }
        func band(_ count: Int, _ bottom: UInt32, _ top: UInt32) {
            for i in 0..<count {
                let a = UInt32(i), b = UInt32((i+1)%count)
                indices += [bottom+a,top+a,bottom+b,bottom+b,top+a,top+b]
            }
        }
        func disk(_ count: Int, _ ring: UInt32, _ tip: UInt32) {
            for i in 0..<count {
                indices += [ring+UInt32(i),tip,ring+UInt32((i+1)%count)]
            }
        }
        func radial(_ i: Int, _ count: Int, _ phase: Float) -> V3 {
            let angle = 2*Float.pi*Float(i)/Float(count)+phase
            return V3(cos(angle),0,sin(angle))
        }
        let up = V3(0,1,0)
        if level < 2 {
            let sides = level == 0 ? 6 : 3
            for row in 0...1 {
                for i in 0..<sides {
                    let r = radial(i,sides,0)
                    let trunk = row == 0 ? r*0.019-up*0.29 : r*0.009+up*0.61
                    _ = point(trunk,trunk+r*0.005,row == 0 ? -0.68 : -0.95)
                }
            }
            band(sides,0,UInt32(sides))
        }
        if level == 0 {
            // Tapered forks meet the off-centre lobes of the oak. The same
            // rings form lower, more horizontal limbs on the conifer.
            for branch in 0..<4 {
                let axis = radial(branch,4,0.12)
                let t = Float(branch)/3
                let start = UInt32(vertices.count)
                for row in 0...1 {
                    let along = Float(row)
                    func limb(_ dx: Float, _ dy: Float, _ y: Float, _ i: Int) -> V3 {
                        let r = radial(i,3,0)
                        let basis = cross(axis,up)*r.x + normalize(up*dx-axis*dy)*r.z
                        let center = up*(y+dy*along) + axis*(dx*along)
                        return center+basis*(0.014-0.008*along)
                    }
                    for i in 0..<3 {
                        let fir = limb(0.153,0.066,0.164+0.124*t,i)
                        let oak = limb(0.169,0.218,0.201+0.173*t,i)
                        _ = point(fir,oak,-0.81)
                    }
                }
                band(3,start,start+3)
            }
        }
        let layers = [6,3,1][level], sides = [12,7,5][level]
        for tier in 0..<layers {
            let phase = Float(tier)*2.4
            let t = Float(tier)/Float(max(1,layers-1))
            let width: Float = level == 2 ? 0.30 : 0.30-0.16*t
            let skirt: Float = level == 2 ? 0.15 : 0.19+0.46*t
            let top: Float = level == 0 ? 0.57+0.43*t : (level == 1 ? 0.78+0.22*t : 1)
            // A fir has overlapping, drooping whorls. The matching oak
            // vertices form a spiral of off-centre, rounded leaf clusters.
            let lateral = level == 0 && tier < 5
            let oakOffset = lateral ? radial(tier,5,0.12)*0.177 : .zero
            let oakRadius: Float = lateral ? 0.226 : (level == 0 ? 0.266 : 0.37-0.074*t)
            let oakY: Float = level == 0 ? 0.41+t*0.235 : 0.39+t*0.19
            let oakTop: Float = level == 0 ? 0.78+0.22*t : (level == 1 ? 0.86+0.14*t : 1)
            let bottom = point(up*(level == 2 ? -0.10 : skirt+0.062),
                               oakOffset+up*(level == 2 ? -0.10 : oakY-0.115),0.52)
            let ring = UInt32(vertices.count)
            for i in 0..<sides {
                let r = radial(i,sides,phase)
                let lobe = sin(Float(i)*2.79+phase)
                let needles: Float = i%2 == 0 ? 1.10 : 0.81
                let firRadius: Float = width*needles*(1+0.17*lobe)
                let fir: V3 = r*firRadius+up*(skirt-0.067*lobe)
                let oak = oakOffset+r*oakRadius*(0.96+0.136*lobe)+up*(oakY+0.081*lobe)
                _ = point(fir,oak,0.71+0.18*t-0.092*lobe)
            }
            disk(sides,ring,bottom)
            if level == 2 {
                disk(sides,ring,point(up,up,1.24))
                continue
            }
            let shoulder = UInt32(vertices.count)
            for i in 0..<sides {
                let r = radial(i,sides,phase+0.22)
                let lobe = cos(phase+Float(i)*1.82)
                let fir = r*width*(0.57+0.09*lobe)+up*(skirt+(top-skirt)*0.36)
                let oak = oakOffset+r*oakRadius*(0.82+0.105*lobe)+up*(oakTop-0.133+0.04*lobe)
                _ = point(fir,oak,0.96+0.13*t+0.103*lobe)
            }
            band(sides,ring,shoulder)
            let tip = point(up*top,oakOffset+up*oakTop,1.22+0.11*t)
            disk(sides,shoulder,tip)
        }
        return Mesh(device,vertices,indices)
    }
}
