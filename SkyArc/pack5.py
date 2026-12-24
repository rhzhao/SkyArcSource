from pathlib import Path
p=Path('App/Mesh.swift')
s=p.read_text().replace('struct Vertex {','struct Vertex: Hashable {')
a=s.index('    init(_ device: MTLDevice')
b=s.index('    static func ring',a)
s=s[:a]+'''    let indexType: MTLIndexType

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

'''+s[b:]
p.write_text(s)
p=Path('App/Engine.swift')
s=p.read_text().replace('indexType:.uint32','indexType:mesh.indexType').replace('func drawMesh(_ mesh: Mesh, _ mode: Float, start: Int = 0, count: Int? = nil)', 'func drawMesh(_ mesh: Mesh, _ mode: Float)').replace('indexCount:count ?? mesh.count','indexCount:mesh.count').replace('indexBufferOffset:start*MemoryLayout<UInt32>.stride','indexBufferOffset:0')
p.write_text(s)
p=Path('Checks/Streaming.swift')
s=p.read_text().replace('let ids = mesh.indices.contents().bindMemory(to:UInt32.self,capacity:mesh.count)','let ids = mesh.indices.contents()').replace('let j = Int(ids[index])','''let j = mesh.indexType == .uint16
                        ? Int(ids.load(fromByteOffset:index*2,as:UInt16.self))
                        : Int(ids.load(fromByteOffset:index*4,as:UInt32.self))''')
p.write_text(s)
p=Path('App/Scene.msl')
s=p.read_text().replace('                rgb *= 1.-.30*root;', '''                rgb *= 1.-.30*root;
                // Roll off intense glints so painted panel detail survives.
                float3 hot = max(rgb-.805,0.);
                rgb = min(rgb,.805)+.195*hot/(hot+.195);''')
p.write_text(s)
