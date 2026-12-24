// Arc07 X1-R2. Hardware raster diagnostic only. No F lighting or RT.
#include <metal_stdlib>
using namespace metal;
constant uint kTriangles = 43871u;
constant uint kVertices = 87967u;

struct Camera {
    float4 origin, eye, rightAxis, upAxis, forwardAxis, scales;
};
struct Packed {
    packed_float3 xyz;
    char4 normalMaterial;
    float u;
    short2 vw;
};
static_assert(sizeof(Packed) == 24, "packed F facade stride");
struct Facade {
    float3 xyz [[attribute(0)]];
    int4 normalMaterial [[attribute(1)]];
    float u [[attribute(2)]];
    int2 vw [[attribute(3)]];
};
struct Vertex {
    float4 clip [[position]];
    float4 paint [[user(loc2), center_perspective]];
};
inline float4 project_vertex(float3 xyz, constant Camera& c) {
    float3 p = (xyz - c.origin.xyz) - c.eye.xyz;
    return float4(dot(p, c.rightAxis.xyz)*c.scales.x, dot(p, c.upAxis.xyz)*c.scales.y,
                  c.scales.z, dot(p, c.forwardAxis.xyz));
}
inline float4 read_paint(Packed v) {
    return float4(v.u, float2(v.vw)/1024.f, float(v.normalMaterial.w));
}
// Hardware fetch from the same 24-byte F layout, including the signed material byte.
vertex Vertex city_vs(Facade v [[stage_in]], constant Camera& c [[buffer(1)]]) {
    return Vertex{project_vertex(v.xyz,c), float4(v.u,float2(v.vw)/1024.f,float(v.normalMaterial.w))};
}
struct DirectIn {
    float4 paint [[user(loc2), center_perspective]];
};
struct RetainedIn {
    float4 paint [[user(loc2), center_perspective]];
    float3 bc [[barycentric_coord, center_no_perspective]];
};
struct BaryIn {
    float3 bc [[barycentric_coord, center_no_perspective]];
};
struct Diagnostic {
    uint4 record [[color(0)]];
    uint4 detail [[color(1)]];
};
// Branch convention in fixture.py. 100 is the non-exact wall grid, -1 is the
// district fallback near metal 33. Only 0,33,40,43,44 are admitted input tags.
inline int branch_id(float raw) {
    float rounded = rint(raw);
    if ((raw>=38.f && raw<=45.f) || rounded==64.f) {
        float k = rounded==64.f ? 39.f : raw;
        return (k>=38.f && k<=45.f && k==rint(k)) ? int(k) : 100;
    }
    return raw==33.f ? 33 : (raw==0.f ? 0 : -1);
}
inline uint4 fields(float raw, float z) {
    return uint4(as_type<uint>(raw),uint(rint(raw)),as_type<uint>(branch_id(raw)),as_type<uint>(z));
}
inline Diagnostic material_out(uint key,float4 paint,float z) {
    return Diagnostic{uint4(key,as_type<uint3>(paint.xyz)),fields(paint.w,z)};
}
inline uint source_key(uint prim, uint4 draw, device const uint* keys) {
    if (prim>=draw.y || draw.x>=kTriangles || prim>=kTriangles-draw.x) return 0xffffffffu;
    uint key = keys[draw.x+prim];
    return (key>>24)==draw.z ? key : 0xffffffffu;
}
// DIRECT. No barycentric input or software material interpolation.
fragment Diagnostic direct_fs(DirectIn v [[stage_in]], float4 pos [[position]],
        uint prim [[primitive_id]], device const uint* keys [[buffer(2)]],
        constant uint4& draw [[buffer(3)]]) {
    return material_out(source_key(prim,draw,keys), v.paint, pos.z);
}
// KEEP. Extra 16-byte attachment carries raw and routing for the preservation control.
fragment Diagnostic retain_fs(RetainedIn v [[stage_in]], float4 pos [[position]],
        uint prim [[primitive_id]], device const uint* keys [[buffer(2)]],
        constant uint4& draw [[buffer(3)]]) {
    return Diagnostic{uint4(source_key(prim,draw,keys),as_type<uint3>(v.bc)),fields(v.paint.w,pos.z)};
}
// RECORD. The actual visibility-buffer arm has precisely one uint4 color target.
// Neither the retained material field nor the forward result is bound at resolve.
fragment uint4 record_fs(BaryIn v [[stage_in]], uint prim [[primitive_id]],
        device const uint* keys [[buffer(2)]], constant uint4& draw [[buffer(3)]]) {
    return uint4(source_key(prim,draw,keys),as_type<uint3>(v.bc));
}

struct Screen {
    float4 clip [[position]];
};
vertex Screen screen_vs(uint vid [[vertex_id]]) {
    return Screen{float4(vid==1u ? 3.f : -1.f,vid==2u ? 3.f : -1.f,0.f,1.f)};
}
inline Diagnostic fault() {
    return Diagnostic{uint4(0xffffffffu),uint4(0xffffffffu)};
}
fragment Diagnostic resolve_fs(float4 pos [[position]],
        texture2d<uint,access::read> visibility [[texture(0)]],
        device const Packed* verts [[buffer(0)]], constant Camera& c [[buffer(1)]],
        device const uint* keys [[buffer(2)]], constant uint& two [[buffer(3)]],
        device const uint* indices [[buffer(4)]]) {
    uint4 data=visibility.read(uint2(pos.xy)+uint2(704u,640u));
    if (data.x==0u) return Diagnostic{uint4(0u),uint4(0u)};
    // Binary search is only for this sparse diagnostic. Addresses stay in the
    // original page/first-index domain. They are never treated as dense IDs.
    uint lo=0u, hi=kTriangles;
    while (lo<hi) {
        uint mid=lo+(hi-lo)/2u;
        if (keys[mid]<data.x) lo=mid+1u;
        else hi=mid;
    }
    if (lo>=kTriangles || keys[lo]!=data.x) return fault();
    uint t=3u*lo;
    uint3 iv=uint3(indices[t],indices[t+1u],indices[t+2u]);
    if (any(iv>=uint3(kVertices))) return fault();
    Packed a=verts[iv.x], b=verts[iv.y], d=verts[iv.z];
    float3 w=float3(project_vertex(float3(a.xyz),c).w,
                    project_vertex(float3(b.xyz),c).w,
                    project_vertex(float3(d.xyz),c).w);
    if (any(w<float3(c.scales.z))) return fault();
    float3 bc=as_type<float3>(data.yzw);
    if (two!=0u) bc.z=(1.f-bc.x)-bc.y;
    float3 q=bc/w;
    float denom=(q.x+q.y)+q.z;
    if (denom<=0.f) return fault();
    float4 paint=((q.x*read_paint(a)+q.y*read_paint(b))+q.z*read_paint(d))/denom;
    // Diagnostic estimate only. The visibility pass D32 texture is preserved.
    float z=dot(bc,float3(c.scales.z)/w);
    return material_out(data.x,paint,z);
}
