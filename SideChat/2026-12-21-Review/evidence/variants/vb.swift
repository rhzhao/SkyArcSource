import Metal
import Foundation
// Variants of quad-merge.swift trying to break the claim.
let msl = """
#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal; using namespace metal::raytracing;
struct V{float4 p [[position]]; float3 w; float3 fn [[flat]];};
vertex V vs(uint i [[vertex_id]], uint inst [[instance_id]], const device packed_float3* v [[buffer(0)]], const device packed_float3* nn [[buffer(1)]]){
  float3 q=v[i]; V o; o.w=q; o.fn=nn[i]; o.p=float4(q.x*0.9f+0.05f*q.z,q.y*0.9f+0.06f*q.z,0.5f-0.1f*q.z,1); return o;}
struct F{
#if ATT==0
 float4 n [[color(0)]];
#else
 float4 n [[color(0)]]; uint id [[color(1)]];
#endif
#if SIDE==8
 uint m [[sample_mask]];
#endif
#if SIDE==13
 float d [[depth(any)]];
#endif
};
#if SIDE==6 || SIDE==7
[[early_fragment_tests]]
#endif
fragment F fs(V i [[stage_in]], constant uint& flag [[buffer(0)]], device atomic_uint* c [[buffer(1)]], device uint* u [[buffer(2)]],
 texture2d<float,access::write> tw [[texture(0)]], primitive_acceleration_structure as [[buffer(3)]]
#if ATT==1
 ,uint t [[primitive_id]]
#endif
#if SIDE==10
 ,float3 b [[barycentric_coord]]
#endif
#if SIDE==14
 ,float4 prev [[color(0)]]
#endif
){
  float3 a=dfdx(i.w), bb=dfdy(i.w);
  float3 n=normalize(cross(bb,a));
#if FLATN==1
  n=i.fn;
#endif
#if SIDE==1 || SIDE==7
  if(flag==1u) atomic_fetch_add_explicit(c,1u,memory_order_relaxed);
#elif SIDE==2
  if(flag==1u) u[0]=7u;
#elif SIDE==3
  if(flag==1u) tw.write(float4(1),uint2(0));
#elif SIDE==4
  if(flag==1u) n.x+=float(atomic_load_explicit(c,memory_order_relaxed)+u[1]);
#elif SIDE==5
  if(flag==1u) discard_fragment();
#elif SIDE==9
  if(flag==1u) n.x+=simd_sum(n.y);
#elif SIDE==10
  n.x+=1e-9f*b.x;
#elif SIDE==11
  if(flag==1u){ intersector<triangle_data> q; auto h=q.intersect(ray(i.w,n,0,1),as); n.x+=h.distance; }
#elif SIDE==12
  atomic_fetch_add_explicit(c,1u,memory_order_relaxed);
#elif SIDE==14
  if(flag==1u) n+=prev.xyz;
#elif SIDE==15
  { intersector<triangle_data> q; q.accept_any_intersection(true); auto h=q.intersect(ray(i.w+float3(0,0,.01),n,0.001,1),as); if(h.type!=intersection_type::none) n*=1.0000001f; }
#elif SIDE==16
  n.x+=1e-9f*quad_sum(n.y);
#endif
  F o; o.n=float4(n,1);
#if ENC==1
  o.n=float4(n*.5f+.5f,1);
#endif
#if ATT==1
  o.id=t+1u;
#endif
#if SIDE==8
  o.m=1u;
#endif
#if SIDE==13
  o.d=i.p.z;
#endif
  return o;}
struct I{uint id [[color(0)]];};
fragment I ids(V i [[stage_in]], uint t [[primitive_id]]){ I o; o.id=t+1u; return o;}
"""
let d=MTLCreateSystemDefaultDevice()!; let q=d.makeCommandQueue()!
let S=512
struct Mesh{var vs:[Float]; var nn:[Float]; var idx:[UInt32]}
func fold(_ N:Int,_ amp:Float=1)->Mesh{
 var vs=[Float](),idx=[UInt32]()
 for y in 0...N{for x in 0...N{ let fx=Float(x)/Float(N)*2-1, fy=Float(y)/Float(N)*2-1
  vs += [fx,fy, amp*((x%2==0 ? 0 : 1.5/Float(N)) + (y%2==0 ? 0 : 0.7/Float(N)))]}}
 for y in 0..<N{for x in 0..<N{ let a=UInt32(y*(N+1)+x),b=a+1,c=a+UInt32(N+1),e=c+1; idx += [a,b,c, c,b,e]}}
 return Mesh(vs:vs,nn:[Float](repeating:0,count:vs.count),idx:idx)}
func faceN(_ m:Mesh,_ t:Int)->SIMD3<Float>{ let g={(k:Int)->SIMD3<Float> in let j=Int(m.idx[t*3+k])*3; return SIMD3(m.vs[j],m.vs[j+1],m.vs[j+2])}
 let a=g(0),u=g(1)-a,v=g(2)-a; var n=SIMD3(u.y*v.z-u.z*v.y,u.z*v.x-u.x*v.z,u.x*v.y-u.y*v.x); n/=(n*n).sum().squareRoot(); return n}
func explode(_ m:Mesh)->Mesh{ var o=Mesh(vs:[],nn:[],idx:[]); for t in 0..<m.idx.count/3{ let n=faceN(m,t); for k in 0..<3{ let j=Int(m.idx[t*3+k])*3; o.vs+=[m.vs[j],m.vs[j+1],m.vs[j+2]]; o.nn+=[n.x,n.y,n.z]; o.idx.append(UInt32(o.idx.count)) } }; return o}
struct RNG:RandomNumberGenerator{var s:UInt64; mutating func next()->UInt64{ s &+= 0x9e3779b97f4a7c15; var z=s; z=(z^(z>>30)) &* 0xbf58476d1ce4e5b9; z=(z^(z>>27)) &* 0x94d049bb133111eb; return z^(z>>31)}}
func shuffle(_ m:Mesh)->Mesh{ var g=RNG(s:7); var o=m; let p=Array(0..<m.idx.count/3).shuffled(using:&g); o.idx=p.flatMap{ [m.idx[$0*3],m.idx[$0*3+1],m.idx[$0*3+2]] }; return o}
func rot(_ m:Mesh,_ r:Int)->Mesh{ var o=m; for t in 0..<m.idx.count/3{ for k in 0..<3{ o.idx[t*3+k]=m.idx[t*3+(k+r)%3] } }; return o}
func rev(_ m:Mesh)->Mesh{ var o=m; let T=m.idx.count/3; for t in 0..<T{ for k in 0..<3{ o.idx[t*3+k]=m.idx[(T-1-t)*3+k] } }; return o}
func stack(_ m:Mesh)->Mesh{ // two coincident layers + one behind: depth ties
 var o=m; o.idx=m.idx+shuffle(m).idx; return o}
var libs=[String:MTLLibrary](), pipes=[String:MTLRenderPipelineState]()
func lib(_ side:Int,_ att:Int,_ flat:Int,_ enc:Int)->MTLLibrary{ let k="\(side)/\(att)/\(flat)/\(enc)"; if let l=libs[k]{return l}
 let o=MTLCompileOptions(); o.preprocessorMacros=["SIDE":NSNumber(value:side),"ATT":NSNumber(value:att),"FLATN":NSNumber(value:flat),"ENC":NSNumber(value:enc)]
 let l=try! d.makeLibrary(source:msl,options:o); libs[k]=l; return l}
let bufZero=d.makeBuffer(length:64)!, bufU=d.makeBuffer(length:64)!
let twd=MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba8Unorm,width:4,height:4,mipmapped:false); 
twd.usage=[.shaderWrite]; let tw=d.makeTexture(descriptor:twd)!
func tex(_ f:MTLPixelFormat,_ priv:Bool=false)->MTLTexture{let t=MTLTextureDescriptor.texture2DDescriptor(pixelFormat:f,width:S,height:S,mipmapped:false); t.usage=[.renderTarget]; t.storageMode = priv ? .private : .shared; return d.makeTexture(descriptor:t)!}
struct Opt{var side=0; var att=0; var flat=0; var enc=0; var depth=false; var cuts:[Int]=[]; var id=false}
class GMesh{ let m:Mesh; let vb,nb,ib:MTLBuffer; let accel:MTLAccelerationStructure
 init(_ m:Mesh){ self.m=m; vb=d.makeBuffer(bytes:m.vs,length:m.vs.count*4)!; nb=d.makeBuffer(bytes:m.nn,length:max(4,m.nn.count*4))!; ib=d.makeBuffer(bytes:m.idx,length:m.idx.count*4)!
  let g=MTLAccelerationStructureTriangleGeometryDescriptor(); g.vertexBuffer=vb; g.vertexStride=12; g.indexBuffer=ib; g.indexType = .uint32; g.triangleCount=m.idx.count/3; g.opaque=true
  let ad=MTLPrimitiveAccelerationStructureDescriptor(); ad.geometryDescriptors=[g]; let z=d.accelerationStructureSizes(descriptor:ad)
  accel=d.makeAccelerationStructure(size:z.accelerationStructureSize)!; let sc=d.makeBuffer(length:z.buildScratchBufferSize,options:.storageModePrivate)!
  let c=q.makeCommandBuffer()!, e=c.makeAccelerationStructureCommandEncoder()!; e.build(accelerationStructure:accel,descriptor:ad,scratchBuffer:sc,scratchBufferOffset:0); e.endEncoding(); c.commit(); c.waitUntilCompleted() }
}
func run(_ g:GMesh,_ o:Opt)->[Float]{ // returns 4 floats/pixel; for id: id in x
 let l=lib(o.side,o.att,o.flat,o.enc); let key="\(o.side)/\(o.att)/\(o.flat)/\(o.enc)/\(o.depth)/\(o.id)"
 let cf:MTLPixelFormat = o.id ? .r32Uint : (o.enc==1 ? .bgra8Unorm_srgb : .rgba32Float)
 var p=pipes[key]
 if p==nil { let pd=MTLRenderPipelineDescriptor(); pd.vertexFunction=l.makeFunction(name:"vs"); pd.fragmentFunction=l.makeFunction(name:o.id ? "ids":"fs"); pd.colorAttachments[0].pixelFormat=cf
  if o.att==1 && !o.id { pd.colorAttachments[1].pixelFormat = .r32Uint }; if o.depth { pd.depthAttachmentPixelFormat = .depth32Float }
  p=try! d.makeRenderPipelineState(descriptor:pd); pipes[key]=p }
 let a=tex(cf), b=tex(.r32Uint), z=tex(.depth32Float,true); let r=MTLRenderPassDescriptor()
 r.colorAttachments[0].texture=a; r.colorAttachments[0].loadAction = .clear; r.colorAttachments[0].storeAction = .store
 if o.att==1 && !o.id { r.colorAttachments[1].texture=b; r.colorAttachments[1].loadAction = .clear; r.colorAttachments[1].storeAction = .store }
 if o.depth { r.depthAttachment.texture=z; r.depthAttachment.loadAction = .clear; r.depthAttachment.clearDepth=0; r.depthAttachment.storeAction = .dontCare }
 let c=q.makeCommandBuffer()!, e=c.makeRenderCommandEncoder(descriptor:r)!; e.setRenderPipelineState(p!)
 if o.depth { let dd=MTLDepthStencilDescriptor(); dd.depthCompareFunction = .greater; dd.isDepthWriteEnabled=true; e.setDepthStencilState(d.makeDepthStencilState(descriptor:dd)!) }
 e.setVertexBuffer(g.vb,offset:0,index:0); e.setVertexBuffer(g.nb,offset:0,index:1)
 var f:UInt32=0; e.setFragmentBytes(&f,length:4,index:0); e.setFragmentBuffer(bufZero,offset:0,index:1); e.setFragmentBuffer(bufU,offset:0,index:2); e.setFragmentTexture(tw,index:0); e.setFragmentAccelerationStructure(g.accel,bufferIndex:3)
 var s=0; for h in o.cuts.map({$0*3})+[g.m.idx.count]{ if h>s { e.drawIndexedPrimitives(type:.triangle,indexCount:h-s,indexType:.uint32,indexBuffer:g.ib,indexBufferOffset:s*4) }; s=h }
 e.endEncoding(); c.commit(); c.waitUntilCompleted(); if let x=c.error{print("ERR",x)}
 var out=[Float](repeating:0,count:S*S*4); let R=MTLRegionMake2D(0,0,S,S)
 if o.id { var u=[UInt32](repeating:0,count:S*S); a.getBytes(&u,bytesPerRow:S*4,from:R,mipmapLevel:0); for i in 0..<S*S{ out[i*4]=Float(u[i]) } }
 else if o.enc==1 { var u=[UInt8](repeating:0,count:S*S*4); a.getBytes(&u,bytesPerRow:S*4,from:R,mipmapLevel:0); for i in 0..<S*S*4{ out[i]=Float(u[i])/255 } }
 else { a.getBytes(&out,bytesPerRow:S*16,from:R,mipmapLevel:0) }
 return out }
func wrong(_ g:GMesh,_ im:[Float],_ id:[Float])->(Int,Int){ var n=0,c=0; var cache=[Int:SIMD3<Float>](); for i in 0..<S*S where id[i*4]>0{ c+=1; let t=Int(id[i*4])-1; let k=cache[t] ?? faceN(g.m,t); cache[t]=k
  let v=SIMD3(im[i*4],im[i*4+1],im[i*4+2]); if abs((v*k).sum())<0.999 {n+=1} }; return (n,c)}
func diff(_ a:[Float],_ b:[Float],_ e:Float=1e-3)->[Int]{ var r=[Int](); for i in 0..<S*S{ for k in 0..<3 where abs(a[i*4+k]-b[i*4+k])>e{ r.append(i); break } }; return r}
print(d.name)
func rep(_ label:String,_ m:Mesh,_ o0:Opt=Opt(),_ cut:Int=101){
 let g=GMesh(m), T=m.idx.count/3
 var oi=o0; oi.id=true; oi.side=0; let id=run(g,oi)
 var o=o0; let a=run(g,o); o.cuts=[T/2+cut]; let c=run(g,o)
 var p=o0; p.side=1; let w=run(g,p); p.cuts=[T/2+cut]; let wc=run(g,p)
 let e:Float = o0.enc==1 ? 0.5/255 : 1e-3
 let ws = o0.enc==0 ? "wrong plain \(wrong(g,a,id).0) write \(wrong(g,w,id).0) /\(wrong(g,a,id).1)" : "bgra8 srgb"
 print("  \(label): \(ws); plain vs write \(diff(a,w,e).count); cut plain \(diff(a,c,e).count) cut write \(diff(w,wc,e).count)") }
for N in [20,60,150]{ let f=fold(N)
 print("N=\(N) tris \(f.idx.count/3)")
 rep("shared row order      ",f)
 rep("one attachment + depth",f,Opt(depth:true))
 rep("two attachments       ",f,Opt(att:1))
 rep("bgra8 srgb + depth    ",f,Opt(enc:1,depth:true))
 rep("vertex order rotated 1",rot(f,1)); rep("vertex order rotated 2",rot(f,2))
 rep("triangles reversed    ",rev(f)); rep("triangles shuffled    ",shuffle(f))
 rep("independent vertices  ",explode(f)); rep("independent + shuffled",shuffle(explode(f)))
 rep("coplanar              ",fold(N,0))
}
// true per-face normal carried flat: does the write change anything else, incl. depth ties?
for N in [20,60,150]{ let e=explode(fold(N))
 rep("FLAT normal N=\(N)      ",e,Opt(flat:1,depth:true))
 var two=e; let sh=shuffle(e); two.idx=e.idx+sh.idx
 // second copy has different flat colours, same positions -> depth ties decided by order
 let g1=two; let off=UInt32(e.vs.count/3); var tw2=Mesh(vs:e.vs+e.vs,nn:e.nn+e.nn.map{-$0},idx:e.idx+sh.idx.map{$0+off}); _=g1; _=tw2.idx.count
 let g=GMesh(tw2); let T=tw2.idx.count/3
 let a=run(g,Opt(flat:1,depth:true)), w=run(g,Opt(side:1,flat:1,depth:true)), c=run(g,Opt(flat:1,depth:true,cuts:[T/3+5]))
 print("  FLAT ties N=\(N): plain vs write \(diff(a,w).count), cut \(diff(a,c).count)"); tw2.idx=[] }
