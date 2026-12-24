import Foundation
import Metal

// Read the GPU cache back in a test process only. No synchronization or
// downloading occurs in the game loop.
@main
struct StreamingTest {
    static func main() throws {
        guard let device = MTLCreateSystemDefaultDevice(), let queue = device.makeCommandQueue()
        else { print("No Metal device"); exit(2) }
        let source = try String(contentsOfFile:"App/Scene.msl",encoding:.utf8)
        let library = try device.makeLibrary(source:source,options:nil)
        let descriptor = MTLRenderPipelineDescriptor()
        descriptor.vertexFunction = library.makeFunction(name:"scene")
        descriptor.fragmentFunction = library.makeFunction(name:"paint")
        descriptor.colorAttachments[0].pixelFormat = .bgra8Unorm
        descriptor.depthAttachmentPixelFormat = .depth32Float
        _ = try device.makeRenderPipelineState(descriptor:descriptor)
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
        func correct(_ t: Tile) -> Bool {
            for tile in t.incoming(from:nil) {
                for i in [0,13,27,32] {
                    let xz = tile.origin + SIMD2(Float(i*32),Float((32-i)*32))
                    let expected = UInt16(groundHeight(xz.x,xz.y)*16+0.5)
                    if data[tile.slot*Tile.stride+(32-i)*33+i] != expected { return false }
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
        print("PASS: Metal shaders, GPU readback at \(checked) positions, cache payload \(terrain.heights.length), Metal allocation \(actual) bytes.")
    }
}
