from pathlib import Path
p=Path('Checks/Streaming.swift')
s=p.read_text().replace('        let terrain = Terrain(device)','''        let sun = MTLRenderPipelineDescriptor()
        sun.vertexFunction = library.makeFunction(name:"silhouette")
        sun.depthAttachmentPixelFormat = .depth16Unorm
        _ = try device.makeRenderPipelineState(descriptor:sun)
        precondition(MemoryLayout<Vertex>.stride == 32)
        func validate(_ mesh:Mesh,_ label:String) {
            let count = mesh.vertices.length/MemoryLayout<Vertex>.stride
            let verts = mesh.vertices.contents().bindMemory(to:Vertex.self,capacity:count)
            let ids = mesh.indices.contents().bindMemory(to:UInt32.self,capacity:mesh.count)
            var degenerate = 0
            for i in stride(from:0,to:mesh.count,by:3) {
                func point(_ index:Int) -> V3 {
                    let j = Int(ids[index])
                    precondition(j<count)
                    let v = verts[j], q = v.pos
                    precondition(q.x.isFinite && q.y.isFinite && q.z.isFinite && q.w.isFinite)
                    precondition(q.w>=0 && q.w<16777216 && v.color.w>=1 && v.color.w<=6)
                    return V3(q.x,q.y,q.z)
                }
                let a = point(i), b = point(i+1), c = point(i+2)
                if simd_length_squared(cross(b-a,c-a)) < 1e-16 { degenerate += 1 }
            }
            print(label, count,"vertices",mesh.count/3,"triangles",degenerate,"degenerate",
                  mesh.vertices.length+mesh.indices.length,"bytes")
            precondition(degenerate==0)
        }
        validate(.aircraft(device),"Airframe")
        validate(.wheels(device),"Gear")
        validate(.airport(device),"Airport")
        let terrain = Terrain(device)''').replace('import Foundation','import Foundation\nimport simd')
p.write_text(s)
