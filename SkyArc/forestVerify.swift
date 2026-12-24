import Foundation
import Metal
let source = try String(contentsOfFile:".build/forestBase.msl",encoding:.utf8)
let parts = try String(contentsOfFile:".build/forest7.msl",encoding:.utf8).components(separatedBy:"// FRAGMENT")
let start = source.range(of:"        // One jittered candidate")!.lowerBound
let stop = source.range(of:"    } else if (o.mode == 1) {")!.lowerBound
let shader = (String(source[..<start])+parts[0]+String(source[stop...])).replacingOccurrences(of:"fragment half4 paint",with:parts[1]+"\nfragment half4 paint").replacingOccurrences(of:"rgb = in.color*tint*(.57+.51*direct*lit+.15*overcast);",with:"rgb = forestColor(p,n,in.color,in.material,lit,dist,u);")
guard let device = MTLCreateSystemDefaultDevice() else {print("Missing Metal device");exit(2)}
let lib = try device.makeLibrary(source:shader,options:nil)
let pipeline = MTLRenderPipelineDescriptor()
pipeline.colorAttachments[0].pixelFormat = .bgra8Unorm
pipeline.depthAttachmentPixelFormat = .depth32Float
pipeline.vertexFunction = lib.makeFunction(name:"scene")
pipeline.fragmentFunction = lib.makeFunction(name:"paint")
_ = try device.makeRenderPipelineState(descriptor:pipeline)
print("Forest shader compilation passed")
