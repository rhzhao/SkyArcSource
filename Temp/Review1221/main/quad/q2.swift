import Metal
import Foundation
// A folded mesh: many small faces sharing vertices along folds. Normal comes from screen derivatives.
let src = """
#include <metal_stdlib>
using namespace metal;
struct V{float4 p [[position]]; float3 w;};
vertex V vs(uint i [[vertex_id]], const device packed_float3* v [[buffer(0)]]){
  float3 q=v[i]; V o; o.w=q; float a=0.3f; o.p=float4(q.x*0.9f+0.05f*q.z,q.y*0.9f+a*q.z*0.2f,0.5f-0.1f*q.z,1); return o;}
struct F{float4 n [[color(0)]]; uint id [[color(1)]];};
constant bool W [[function_constant(0)]];
fragment F fs(V i [[stage_in]], uint t [[primitive_id]], constant uint& flag [[buffer(0)]], device atomic_uint* c [[buffer(1), function_constant(W)]]){
  float3 n=normalize(cross(dfdy(i.w),dfdx(i.w)));
  if(W){ if(flag==1u) atomic_fetch_add_explicit(c,1u,memory_order_relaxed);}
  F o; o.n=float4(n,1); o.id=t+1u; return o;}
"""
let d=MTLCreateSystemDefaultDevice()!; print(d.name)
let lib=try! d.makeLibrary(source:src,options:nil)
func pipe(_ w:Bool)->MTLRenderPipelineState{
 var b=w; let k=MTLFunctionConstantValues(); k.setConstantValue(&b,type:.bool,index:0)
 let p=MTLRenderPipelineDescriptor(); p.vertexFunction=lib.makeFunction(name:"vs"); p.fragmentFunction=try! lib.makeFunction(name:"fs",constantValues:k)
 p.colorAttachments[0].pixelFormat = .rgba32Float; p.colorAttachments[1].pixelFormat = .r32Uint
 return try! d.makeRenderPipelineState(descriptor:p)}
let N=Int(CommandLine.arguments.count>1 ? CommandLine.arguments[1] : "60")!
var vs=[Float](); var idx=[UInt32]()
for y in 0...N{for x in 0...N{ let fx=Float(x)/Float(N)*2-1, fy=Float(y)/Float(N)*2-1
  vs += [fx,fy, (x%2==0 ? 0 : 1.5/Float(N)) + (y%2==0 ? 0 : 0.7/Float(N))]}}
for y in 0..<N{for x in 0..<N{ let a=UInt32(y*(N+1)+x),b=a+1,c=a+UInt32(N+1),e=c+1; idx += [a,b,c, c,b,e]}}
let vb=d.makeBuffer(bytes:vs,length:vs.count*4)!, ib=d.makeBuffer(bytes:idx,length:idx.count*4)!, cb0=d.makeBuffer(length:16)!
let S=512; let q=d.makeCommandQueue()!
func run(_ p:MTLRenderPipelineState,_ cut:Int=0)->([Float],[UInt32]){
 func tex(_ f:MTLPixelFormat)->MTLTexture{let t=MTLTextureDescriptor.texture2DDescriptor(pixelFormat:f,width:S,height:S,mipmapped:false); t.usage=[.renderTarget]; t.storageMode = .shared; return d.makeTexture(descriptor:t)!}
 let a=tex(.rgba32Float), b=tex(.r32Uint); let r=MTLRenderPassDescriptor()
 r.colorAttachments[0].texture=a; r.colorAttachments[0].loadAction = .clear; r.colorAttachments[0].storeAction = .store
 r.colorAttachments[1].texture=b; r.colorAttachments[1].loadAction = .clear; r.colorAttachments[1].storeAction = .store
 let c=q.makeCommandBuffer()!, e=c.makeRenderCommandEncoder(descriptor:r)!; e.setRenderPipelineState(p); e.setVertexBuffer(vb,offset:0,index:0)
 var f:UInt32=0; e.setFragmentBytes(&f,length:4,index:0); e.setFragmentBuffer(cb0,offset:0,index:1)
 let h=cut*3; if h>0{e.drawIndexedPrimitives(type:.triangle,indexCount:h,indexType:.uint32,indexBuffer:ib,indexBufferOffset:0)}; e.drawIndexedPrimitives(type:.triangle,indexCount:idx.count-h,indexType:.uint32,indexBuffer:ib,indexBufferOffset:h*4); e.endEncoding(); c.commit(); c.waitUntilCompleted()
 if let x=c.error{print(x)}
 var o=[Float](repeating:0,count:S*S*4), u=[UInt32](repeating:0,count:S*S)
 a.getBytes(&o,bytesPerRow:S*16,from:MTLRegionMake2D(0,0,S,S),mipmapLevel:0); b.getBytes(&u,bytesPerRow:S*4,from:MTLRegionMake2D(0,0,S,S),mipmapLevel:0); return (o,u)}
func truth(_ t:Int)->SIMD3<Float>{ let g={(k:Int)->SIMD3<Float> in let j=Int(idx[t*3+k])*3; return SIMD3(vs[j],vs[j+1],vs[j+2])}
 let a=g(0),b=g(1),c=g(2),u=b-a,v=c-a; var n=SIMD3(u.y*v.z-u.z*v.y,u.z*v.x-u.x*v.z,u.x*v.y-u.y*v.x); n/=(n*n).sum().squareRoot(); return n}
let A=run(pipe(false)), A2=run(pipe(false)), P=run(pipe(true))
func bad(_ r:([Float],[UInt32]))->(Int,Int,Set<Int>){var n=0,c=0;var s=Set<Int>();for i in 0..<S*S where r.1[i]>0{c+=1;let t=truth(Int(r.1[i])-1);let m=SIMD3(r.0[i*4],r.0[i*4+1],r.0[i*4+2]);let k=abs((t*m).sum()); if k<0.999{n+=1;s.insert(i)}};return(n,c,s)}
let a=bad(A),a2=bad(A2),p=bad(P)
print("N=\(N) covered \(a.1)  wrong normals: plain \(a.0) (repeat \(a2.0))  with never-run write \(p.0); ids equal \(A.1==P.1); counter \(cb0.contents().load(as:UInt32.self))")
var diff=0; for i in 0..<S*S{ for k in 0..<3 where abs(A.0[i*4+k]-P.0[i*4+k])>1e-3{diff+=1;break}}
print("pixels whose normal changes: \(diff)")

func cmp(_ a:([Float],[UInt32]),_ b:([Float],[UInt32]))->Int{var d=0;for i in 0..<S*S{for k in 0..<3 where abs(a.0[i*4+k]-b.0[i*4+k])>1e-3{d+=1;break}};return d}
let T=idx.count/3
for cut in [T/2, T/2+101]{ print("one extra draw break at \(cut): plain changes \(cmp(A,run(pipe(false),cut))) px; with write \(cmp(P,run(pipe(true),cut))) px") }
