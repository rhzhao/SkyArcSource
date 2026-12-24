import Foundation
import Metal
let source = try String(contentsOfFile:".build/forestBase.msl",encoding:.utf8)
let parts = try String(contentsOfFile:".build/forest7.msl",encoding:.utf8).components(separatedBy:"// FRAGMENT")
let start = source.range(of:"        // One jittered candidate")!.lowerBound
let stop = source.range(of:"    } else if (o.mode == 1) {")!.lowerBound
let shader = (String(source[..<start])+parts[0]+String(source[stop...])).replacingOccurrences(of:"fragment half4 paint",with:parts[1]+"\nfragment half4 paint").replacingOccurrences(of:"rgb = in.color*tint*(.57+.51*direct*lit+.15*overcast);",with:"rgb = forestColor(p,n,in.color,in.material,lit,dist,u);")
guard let device = MTLCreateSystemDefaultDevice() else {print("Missing Metal device");exit(2)}
let lib = try device.makeLibrary(source:shader+"\nfragment half4 showTrees(Raster in [[stage_in]]) { return half4(half(in.color.r),half(in.color.g),half(in.color.b),1); }",options:nil)
let pipeline = MTLRenderPipelineDescriptor()
pipeline.colorAttachments[0].pixelFormat = .bgra8Unorm
pipeline.depthAttachmentPixelFormat = .depth32Float
pipeline.vertexFunction = lib.makeFunction(name:"scene")
pipeline.fragmentFunction = lib.makeFunction(name:"paint")
_ = try device.makeRenderPipelineState(descriptor:pipeline)
print("Forest shader compilation passed")
pipeline.fragmentFunction = lib.makeFunction(name:"showTrees")
pipeline.depthAttachmentPixelFormat = .invalid
let mask = try device.makeRenderPipelineState(descriptor:pipeline)
let queue = device.makeCommandQueue()!
let forest = Forest(device)
let res=512
let desc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.bgra8Unorm,width:res,height:res,mipmapped:false)
desc.usage = .renderTarget
desc.storageMode = .shared
let tex = device.makeTexture(descriptor:desc)!
let pass=MTLRenderPassDescriptor()
pass.colorAttachments[0].texture=tex
pass.colorAttachments[0].clearColor=MTLClearColorMake(0,0,0,0)
pass.colorAttachments[0].loadAction = .clear
pass.colorAttachments[0].storeAction = .store
let heightMap = device.makeBuffer(length:Tile.capacity*Tile.bytes,options:.storageModeShared)!
let heights = heightMap.contents().bindMemory(to:UInt16.self,capacity:Tile.capacity*Tile.stride)
func coverage(_ x:Float, _ y:Float, _ z:Float, h: Float? = nil, fog:Float=8192) -> Int {
    let eye = V4(x,y,z,0), forward=V4(0,-1,0,0), up=V4(0,0,1,0), right=V4(1,0,0,0)
    let camera=TerrainCamera(eye:eye,right:right,up:up,forward:forward,aspect:1,tangent:0.7)
    let middle = Tile(eye:eye)
    var patches=[Patch?]()
    for i in -2...2 {
        for j in -2...2 {
            let tile=Tile(middle.x+i,middle.z+j)
            let out = heights+Tile.stride*tile.slot
            if let h {
                out.update(repeating:UInt16(h*16),count:Tile.stride)
                patches.append(Patch(tile:tile,low:h-1,high:h+1))
            } else { patches.append(tile.sample(into:out)) }
        }
    }
    var u = [V4](repeating:.zero,count:15)
    u[0]=eye;u[1]=right;u[2]=up;u[3]=forward;u[9]=V4(1,0.7,6,0)
    let cmd = queue.makeCommandBuffer()!
    let enc = cmd.makeRenderCommandEncoder(descriptor:pass)!
    enc.setRenderPipelineState(mask)
    enc.setVertexBytes(&u,length:15*16,index:1)
    enc.setVertexBuffer(heightMap,offset:0,index:2)
    forest.draw(enc,patches:patches,camera:camera,light:nil,visibility:fog)
    enc.endEncoding()
    cmd.commit()
    cmd.waitUntilCompleted()
    precondition(cmd.status == .completed)
    var pixels=[UInt32](repeating:0,count:res*res)
    tex.getBytes(&pixels,bytesPerRow:res*4,from:MTLRegionMake2D(0,0,res,res),mipmapLevel:0)
    let n=pixels.filter{$0 != 0}.count
    print("forest",eye,"pixels",n,Float(n)/Float(res*res))
    return n
}
let n=coverage(-6500,550,8050)
precondition(n>5000)
precondition(coverage(1100,290,-700,h:100)==0)
precondition(coverage(-6500,890,8050,h:820)==0)
precondition(coverage(-6500,1000,8050,h:100,fog:2300)==0)
precondition(coverage(-6500,1000,8050,h:100)>0)
precondition(coverage(-6500,600,8050,h:100)>0)
precondition(coverage(-6500,550,8050)==n)
print("PASS: valley coverage, city exclusion, alpine and fog limits, far and mid LOD, deterministic slot reuse")
