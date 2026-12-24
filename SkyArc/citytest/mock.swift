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
}
struct TerrainCamera {
 let eye:V3
 func sees(_ c:V3,_ e:V3) -> Bool { true }
}
struct SunRegion {
 func intersects(_ c:V3,_ e:V3) -> Bool { true }
}
