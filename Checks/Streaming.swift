import Foundation
import simd
import Metal

// Read the GPU cache back in a test process only. No synchronization or
// downloading occurs in the game loop.
@main
struct StreamingTest {
    // Keep the numerical sweep test out of the shipping shader library.
    static let sweep = """
    kernel void checkCoat(device float4 *results [[buffer(0)]], uint id [[thread_position_in_grid]]) {
        if (id>=257u*257u) return;
        float nv=float(id%257)/256., nl=float(id/257)/256.;
        float3 n = float3(0,1,0);
        float3 v = float3(0,nv,sqrt(max(0.,1.-nv*nv)));
        float3 l = float3(0,nl,-sqrt(max(0.,1.-nl*nl)));
        float3 rgb = surfaceBRDF(float3(.88,.91,.93),.09,.385,.82,n,v,l,float3(.94),
                                 float3(.29,.38,.55),float3(.11,.27,.58),.00038);
        results[id] = float4(rgb,1.);
    }
    """

    static func checkCoat(_ device:MTLDevice,_ library:MTLLibrary,_ queue:MTLCommandQueue) throws {
        let count = 257*257
        let samples = device.makeBuffer(length:16*count,options:.storageModeShared)!
        let cmd = queue.makeCommandBuffer()!
        let enc = cmd.makeComputeCommandEncoder()!
        enc.setComputePipelineState(try device.makeComputePipelineState(function:library.makeFunction(name:"checkCoat")!))
        enc.setBuffer(samples,offset:0,index:0)
        enc.dispatchThreadgroups(MTLSize(width:(count+63)/64,height:1,depth:1),
                                 threadsPerThreadgroup:MTLSize(width:64,height:1,depth:1))
        enc.endEncoding()
        cmd.commit()
        cmd.waitUntilCompleted()
        precondition(cmd.status == .completed)
        let results = samples.contents().bindMemory(to:V4.self,capacity:count)
        for i in 0..<count {
            for j in 0..<3 { precondition((0...1.001).contains(results[i][j])) }
        }
        precondition(results[count-1].x>results[256].x)
        print("PASS: PBR sweep",count,"samples")
    }

    static func main() throws {
        guard let device = MTLCreateSystemDefaultDevice(), let queue = device.makeCommandQueue()
        else { print("No Metal device"); exit(2) }
        let source = try String(contentsOfFile:"App/Scene.msl",encoding:.utf8)
        let library = try device.makeLibrary(source:source+"\n"+sweep,options:nil)
        try checkCoat(device,library,queue)
        let descriptor = MTLRenderPipelineDescriptor()
        descriptor.vertexFunction = library.makeFunction(name:"scene")
        descriptor.fragmentFunction = library.makeFunction(name:"paint")
        descriptor.colorAttachments[0].pixelFormat = .bgra8Unorm
        descriptor.depthAttachmentPixelFormat = .depth32Float
        _ = try device.makeRenderPipelineState(descriptor:descriptor)
        let sun = MTLRenderPipelineDescriptor()
        sun.vertexFunction = library.makeFunction(name:"silhouette")
        sun.depthAttachmentPixelFormat = .depth16Unorm
        _ = try device.makeRenderPipelineState(descriptor:sun)
        precondition(MemoryLayout<Vertex>.stride == 32)
        func validate(_ mesh:Mesh,_ label:String) {
            let count = mesh.vertices.length/MemoryLayout<Vertex>.stride
            let verts = mesh.vertices.contents().bindMemory(to:Vertex.self,capacity:count)
            let ids = mesh.indices.contents()
            var degenerate = 0
            for i in stride(from:0,to:mesh.count,by:3) {
                func point(_ index:Int) -> V3 {
                    let j = mesh.indexType == .uint16
                        ? Int(ids.load(fromByteOffset:index*2,as:UInt16.self))
                        : Int(ids.load(fromByteOffset:index*4,as:UInt32.self))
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
        let city = BayCity(device)
        precondition(city.intersects(V3(1071.833,241,-684.824)))
        precondition(!city.intersects(V3(1071.833,244,-684.824)))
        precondition(!city.intersects(V3(1120,40,-640)))
        precondition(city.intersects(V3(1120,5.99,-640)))
        for i in 0..<480 {
            let p = regionPose(4), t = Float(i)*7
            precondition(!city.intersects(V3(p.x+sin(p.heading)*t,p.y,p.z+cos(p.heading)*t)))
        }
        print("PASS: city tower, street, platform and starting route")
        let terrain = Terrain(device)
        let read = device.makeBuffer(length:terrain.heights.length,options:.storageModeShared)!
        let data = read.contents().bindMemory(to:UInt16.self,capacity:read.length/2)
        func frame(_ t: Tile, readback: Bool) {
            let cmd = queue.makeCommandBuffer()!
            terrain.prepare(eye:V4(t.origin.x+5,750,t.origin.y+50,1),buffer:cmd)
            if readback {
                let b = cmd.makeBlitCommandEncoder()!
                b.copy(from:terrain.heights,sourceOffset:0,to:read,destinationOffset:0,size:read.length)
                b.endEncoding()
            }
            cmd.commit()
            cmd.waitUntilCompleted()
            precondition(cmd.status == .completed)
        }
        var ridgeChecks = 0
        func correct(_ t: Tile) -> Bool {
            for tile in t.incoming(from:nil) {
                for i in [0,13,27,32] {
                    let xz = tile.origin + SIMD2(Float(i*32),Float((32-i)*32))
                    let expected = UInt16(groundHeight(xz.x,xz.y)*16+0.5)
                    if data[tile.slot*Tile.stride+(32-i)*33+i] != expected { return false }
                }
            }
            for tile in t.incoming(from:nil,radius:Tile.nearRadius) {
                var mountain = false
                for i in stride(from:0,to:1089,by:7) where data[tile.slot*Tile.stride+i] > 760*16 {
                    mountain = true
                    break
                }
                if !mountain { continue }
                for j in [0,5,69,118,128] {
                    let i = 128-j
                    let xz = tile.origin + SIMD2(Float(i*8),Float(j*8))
                    let expected = UInt16(groundHeight(xz.x,xz.y)*16+0.5)
                    if data[tile.nearBase+j*129+i] != expected { return false }
                    ridgeChecks += 1
                }
            }
            return true
        }
        let actual = terrain.heights.allocatedSize
        var checked = 0
        func verify(_ t:Tile) {
            for _ in 0..<80 {
                let success = autoreleasepool {
                    frame(t,readback:true)
                    return correct(t)
                }
                if success { checked+=1; return }
                Thread.sleep(forTimeInterval:0.002)
            }
            fatalError("stale tile at \(t)")
        }
        for j in -13...16 { verify(Tile(0,j)) }
        for i in -10...10 { verify(Tile(i,8)) }
        for i in -9...9 { verify(Tile(i,i)) }
        for i in -7...7 {
            frame(Tile(i,i+1),readback:false)
            verify(Tile(-i,3-i)) // Jump before async staging completes.
        }
        precondition(ridgeChecks>900)
        print("PASS: 8 m ridge grid readback",ridgeChecks,"comparisons")
        print("PASS: Metal shaders, GPU readback at \(checked) positions, cache payload \(terrain.heights.length), Metal allocation \(actual) bytes.")
    }
}
