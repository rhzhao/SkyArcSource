// Appended to unmodified F/daylight.metal. Offline research only.
// Phase 1 uses F's original VS and draw order. MRT writes to BGRA8_sRGB and RGBA32Uint.
// Ineligible opaque draws write zero to the ID slot, including on an equal-depth win.
struct X1MRT {
    metal::float4 color [[color(0)]];
    metal::uint4 visibility [[color(1)]];
};
struct X1Draw {
    uint page;          // 0 forces F, only 14,15,16,18 have eligible bit tables.
    uint firstTriangle; // absolute page index offset / 3 (not bytes)
    uint triangleCount;
    uint words;
};
inline uint x1_slot(uint page) {
    return page==14u ? 0u : (page==15u ? 1u : (page==16u ? 2u : (page==18u ? 3u : 4u)));
}

// @@OTHER_MRT@@

// No material classification from interpolated paint. The CPU bit table binds all
// three packed tags and the source index stream to one immutable frame generation.
struct X1Input {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
    metal::float3 bary [[barycentric_coord, center_no_perspective]];
};
fragment X1MRT x1_capture(
  X1Input v [[stage_in]]
, metal::float4 pos [[position]]
, uint primitive [[primitive_id]]
, constant X1Draw& draw [[buffer(21)]]
, device const uint* flags [[buffer(22)]]
@@RESOURCES@@
) {
    uint t=draw.firstTriangle+primitive;
    bool allowed=x1_slot(draw.page)<4u && primitive<draw.triangleCount &&
                 t<0x00ffffffu && (t>>5)<draw.words;
    if (allowed && (flags[t>>5] & (1u<<(t&31u)))!=0u) {
        uint key=(draw.page<<24)|(t+1u);
        return X1MRT{ metal::float4(0.0f), metal::uint4(key,as_type<metal::uint3>(v.bary)) };
    }
    const Surface s={pos,v.p,v.n,v.paint,v.local,3.5,v.occlusion};
    return X1MRT{f1_landscape(s, @@ARGS@@),metal::uint4(0u)};
}

struct X1Vertex {
    metal::packed_float3 p;
    metal::char4 normalMaterial;
    float u;
    metal::short2 vw;
};
static_assert(sizeof(X1Vertex)==24,"F packed facade stride required");
// The four pages are pinned UInt32 pages. Bind buffers through an argument
// encoder and declare residency of every referenced resource on the resolve encoder.
struct X1Sources {
    metal::array<device const X1Vertex*,4> vertices [[id(0)]];
    metal::array<device const uint*,4> indices [[id(4)]];
};
struct X1Limits {
    metal::uint4 vertexCount;
    metal::uint4 triangleCount;
};
inline Surface x1_vertex(X1Vertex v, constant Globals& g, metal::sampler repeat_samp,
    metal::texture2d<float,metal::access::sample> ridge_mask,
    device type_15 const& blocks, constant _mslBufferSizes& sizes) {
    Survey packed={metal::float3(v.p),metal::int4(metal::int3(v.normalMaterial.xyz),127),
                   v.u,{},metal::int2(v.vw),float(v.normalMaterial.w)};
    return place(unpack_survey(packed),g,repeat_samp,ridge_mask,blocks,sizes);
}
inline int x1_edge(metal::int2 a,metal::int2 b,metal::int2 p) {
    metal::int2 v=b-a;
    metal::int2 w=p-a;
    return v.x*w.y-v.y*w.x;
}
// Expensive arithmetic control, not a speed recommendation. Exact integer edge
// ratio rounded to nearest-even binary32, with |input| < 2^30 and area != 0.
inline float x1_ratio(int edge,int area) {
    uint sign=((edge<0)!=(area<0)) ? 0x80000000u : 0u;
    if (edge==0) return as_type<float>(sign);
    uint n=metal::abs(edge);
    uint d=metal::abs(area);
    int e=int(metal::clz(d))-int(metal::clz(n));
    n <<= uint(metal::max(-e,0));
    d <<= uint(metal::max(e,0));
    if (n<d) { n<<=1; e-=1; }
    uint r=n-d;
    uint sig=1u;
    for (uint j=0u;j<23u;++j) {
        r<<=1;
        uint bit=uint(r>=d);
        sig=(sig<<1)|bit;
        r-=bit*d;
    }
    uint twice=r<<1;
    sig+=uint(twice>d || (twice==d && (sig&1u)!=0u));
    return as_type<float>(sign|((uint(e+126)<<23)+sig));
}
inline metal::float3 x1_helper(metal::int2 a,metal::int2 b,metal::int2 c,
                               metal::int2 p,int area,metal::float3 w) {
    return metal::float3(x1_ratio(x1_edge(b,c,p),area),
                         x1_ratio(x1_edge(c,a,p),area),
                         x1_ratio(x1_edge(a,b,p),area))/w;
}
inline float x1_sum(metal::float3 q) { return (q.x+q.y)+q.z; }
template<class T>
inline T x1_interp(metal::float3 q,T a,T b,T c) {
    return ((q.x*a+q.y*b)+q.z*c)/x1_sum(q);
}
inline metal::float2 x1_grid(metal::float4 clip) {
    metal::float2 ndc=clip.xy/clip.w;
    metal::float2 screen=(metal::float2(1.0f)+ndc*metal::float2(1.0f,-1.0f))*metal::float2(768.f,540.5f);
    return metal::rint((screen-metal::float2(704.f,640.f))*256.f);
}
inline metal::float4 x1_fault(device metal::atomic_uint* status,uint code) {
    // Diagnostic output only. An errored texture must never be presented.
    metal::atomic_fetch_or_explicit(status,code,metal::memory_order_relaxed);
    return metal::float4(1.0f,0.0f,1.0f,1.0f);
}

// @@HELPERS@@

struct X1Screen { metal::float4 clip [[position]]; };
vertex X1Screen x1_screen(uint i [[vertex_id]]) {
    return X1Screen{metal::float4(i==1u?3.f:-1.f,i==2u?3.f:-1.f,0.f,1.f)};
}
// Phase 2, depth off for the screen triangle, scene color and depth loaded.
// Maintain 1536x1081 viewport and 128x96 scissor. Never resolve the whole display.
fragment metal::float4 x1_resolve(
  metal::float4 pos [[position]]
, metal::texture2d<uint,metal::access::read> visibility [[texture(13)]]
, constant X1Sources& src [[buffer(21)]]
, constant X1Limits& limits [[buffer(22)]]
, device metal::atomic_uint* status [[buffer(23)]]
@@RESOURCES@@
) {
    metal::uint2 pix=metal::uint2(pos.xy);
    metal::uint4 data=visibility.read(pix);
    if (data.x==0u) { metal::discard_fragment(); return metal::float4(0.f); }
    uint page=data.x>>24;
    uint slot=x1_slot(page);
    uint t=(data.x&0x00ffffffu)-1u;
    if (slot>=4u || t>=limits.triangleCount[slot]) return x1_fault(status,1u);
    uint first=t*3u;
    device const uint* idx=src.indices[slot];
    metal::uint3 iv=metal::uint3(idx[first],idx[first+1u],idx[first+2u]);
    if (metal::any(iv>=metal::uint3(limits.vertexCount[slot]))) return x1_fault(status,2u);
    device const X1Vertex* vertices=src.vertices[slot];
    Surface a=x1_vertex(vertices[iv.x],g,repeat_samp,ridge_mask,blocks,_buffer_sizes);
    Surface b=x1_vertex(vertices[iv.y],g,repeat_samp,ridge_mask,blocks,_buffer_sizes);
    Surface c=x1_vertex(vertices[iv.z],g,repeat_samp,ridge_mask,blocks,_buffer_sizes);
    metal::float3 w=metal::float3(a.clip.w,b.clip.w,c.clip.w);
    if (metal::any(w<metal::float3(0.55f))) return x1_fault(status,4u);
    metal::float3 bary=as_type<metal::float3>(data.yzw);
    metal::float3 q=bary/w;
    if (x1_sum(q)<=0.f) return x1_fault(status,8u);
    metal::float2 fa=x1_grid(a.clip),fb=x1_grid(b.clip),fc=x1_grid(c.clip);
    if (metal::any(metal::max(metal::abs(fa),metal::max(metal::abs(fb),metal::abs(fc)))>metal::float2(60000.f)))
        return x1_fault(status,16u);
    metal::int2 ia=metal::int2(fa),ib=metal::int2(fb),ic=metal::int2(fc);
    metal::int2 p=(metal::int2(pix)-metal::int2(704,640))*256+128;
    // Bound every signed edge product, including helper samples.
    if (metal::any(metal::abs(ia-ib)>metal::int2(16000)) ||
        metal::any(metal::abs(ib-ic)>metal::int2(16000)) ||
        metal::any(metal::abs(ic-ia)>metal::int2(16000)) ||
        metal::any(metal::abs(p-ia)>metal::int2(16000)) ||
        metal::any(metal::abs(p-ib)>metal::int2(16000)) ||
        metal::any(metal::abs(p-ic)>metal::int2(16000))) return x1_fault(status,32u);
    int area=x1_edge(ia,ib,ic);
    if (area==0) return x1_fault(status,64u);
    int sx=(pix.x&1u)==0u?1:-1;
    int sy=(pix.y&1u)==0u?1:-1;
    metal::float3 qx=x1_helper(ia,ib,ic,p+metal::int2(256*sx,0),area,w);
    metal::float3 qy=x1_helper(ia,ib,ic,p+metal::int2(0,256*sy),area,w);
    if (x1_sum(qx)<=0.f || x1_sum(qy)<=0.f) return x1_fault(status,128u);
    metal::float3 la=a.local,lb=b.local,lc=c.local;
    metal::float3 local=x1_interp(q,la,lb,lc);
    metal::float3 dx=(x1_interp(qx,la,lb,lc)-local)*float(sx);
    metal::float3 dy=(x1_interp(qy,la,lb,lc)-local)*float(sy);
    // F1's frozen facade call graph does not consume clip.zw. Keep diagnostic values.
    metal::float4 clip=metal::float4(pos.xy,metal::dot(q,metal::float3(a.clip.z,b.clip.z,c.clip.z)),x1_sum(q));
    Surface s={clip,x1_interp(q,a.p,b.p,c.p),x1_interp(q,a.n,b.n,c.n),x1_interp(q,a.paint,b.paint,c.paint),
               local,3.5,x1_interp(q,a.occlusion,b.occlusion,c.occlusion)};
    return x1_landscape(s,dx,dy,@@ARGS@@);
}
// Diagnostic-only fixed-cost lower bound, no vertex fetches, derivatives or lighting.
fragment metal::float4 x1_record_only(metal::float4 pos [[position]],
    metal::texture2d<uint,metal::access::read> visibility [[texture(13)]]) {
    metal::uint4 data=visibility.read(metal::uint2(pos.xy));
    if (data.x==0u) { metal::discard_fragment(); return metal::float4(0.f); }
    return metal::float4(as_type<metal::float3>(data.yzw),1.f);
}
