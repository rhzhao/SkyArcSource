import Foundation
import Metal

let source = try String(contentsOfFile:".build/pbr6-base.msl",encoding:.utf8)
var pbr = try String(contentsOfFile:".build/pbr6.msl",encoding:.utf8).components(separatedBy:"// BEGIN_BODY")
let start = source.range(of:"            if (in.mode==4) {")!.lowerBound
let end = source.range(of:"        }\n        float fog =")!.lowerBound
var s = String(source[..<start]).replacingOccurrences(of:"fragment half4 paint",with:pbr[0]+"\nfragment half4 paint")
s += pbr[1]
s += String(source[end...])
s += """
kernel void pbrTest(device float4 *results [[buffer(0)]], uint id [[thread_position_in_grid]]) {
    float nv=float(id%257)/256.;
    float nl=float((id/257)%257)/256.;
    float3 n = float3(0,1,0), v = float3(0,nv,sqrt(1.-nv*nv)), l = float3(0,nl,-sqrt(1.-nl*nl));
    float3 rgb = surfaceBRDF(float3(.88,.91,.93),.09,.385,.82,n,v,l,float3(.94),
                             float3(.29,.38,.55),float3(.11,.27,.58),.00038);
    results[id]=float4(rgb,1.);
}
"""
guard let device = MTLCreateSystemDefaultDevice() else {print("Missing Metal device"); exit(2)}
let lib = try device.makeLibrary(source:s,options:nil)
let pipeline = MTLRenderPipelineDescriptor()
pipeline.colorAttachments[0].pixelFormat = .bgra8Unorm
pipeline.depthAttachmentPixelFormat = .depth32Float
pipeline.vertexFunction = lib.makeFunction(name:"scene")
pipeline.fragmentFunction = lib.makeFunction(name:"paint")
_ = try device.makeRenderPipelineState(descriptor:pipeline)
let count = 257*257
let buffer = device.makeBuffer(length:16*count,options:.storageModeShared)!
let cmd = device.makeCommandQueue()!.makeCommandBuffer()!
let enc = cmd.makeComputeCommandEncoder()!
enc.setComputePipelineState(try device.makeComputePipelineState(function:lib.makeFunction(name:"pbrTest")!))
enc.setBuffer(buffer,offset:0,index:0)
enc.dispatchThreads(MTLSize(width:count,height:1,depth:1),threadsPerThreadgroup:MTLSize(width:64,height:1,depth:1))
enc.endEncoding()
cmd.commit()
cmd.waitUntilCompleted()
precondition(cmd.status == .completed)
let results = buffer.contents().bindMemory(to:SIMD4<Float>.self,capacity:count)
for i in 0..<count {
    for j in 0..<3 { precondition((0...1.001).contains(results[i][j])) }
}
print("PASS \(count) PBR response samples, including grazing angles")
print(results[256], results[257*128+256], results[count-1])
