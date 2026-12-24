#include <string>
std::string order;
// CPU only. The translated A (= F5) and pinned M3 kernels share these ray and shading doubles.
// CPU unit fixture only. Resources, sky, lighting and intersections are test doubles.
// verify.py inserts the actual extracted A and hand-written functions before main.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>
namespace metal {
using float2 = float __attribute__((ext_vector_type(2)));
using float3 = float __attribute__((ext_vector_type(3)));
using float4 = float __attribute__((ext_vector_type(4)));
float2 make2(float a) { return float2(a); }
float2 make2(float a,float b) { return {a,b}; }
float3 make3(float a) { return float3(a); }
float3 make3(float a,float b,float c) { return {a,b,c}; }
float4 make4(float a) { return float4(a); }
float4 make4(float a,float b,float c,float d) { return {a,b,c,d}; }
using std::abs; using std::cos; using std::sin; using std::pow; using std::rint;
using std::min; using std::max; using std::clamp;
float2 abs(float2 v) { return {abs(v.x),abs(v.y)}; }
float4 sin(float4 a) { return {sin(a.x),sin(a.y),sin(a.z),sin(a.w)}; }
float4 cos(float4 a) { return {cos(a.x),cos(a.y),cos(a.z),cos(a.w)}; }
float4 sqrt(float4 a) { return {sqrtf(a.x),sqrtf(a.y),sqrtf(a.z),sqrtf(a.w)}; }
float3 exp(float3 a) { return {expf(a.x),expf(a.y),expf(a.z)}; }
float dot(float2 a,float2 b) { return a.x*b.x+a.y*b.y; }
float dot(float3 a,float3 b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
float dot(float4 a,float4 b) { return a.x*b.x+a.y*b.y+a.z*b.z+a.w*b.w; }
template<class T> float length(T a) { return sqrtf(dot(a,a)); }
float3 normalize(float3 a) { return a/length(a); }
float3 reflect(float3 i,float3 n) { return i-2.f*dot(i,n)*n; }
float rsqrt(float a) { return 1.f/sqrtf(a); }
float fract(float a) { return a-floorf(a); }
float smoothstep(float a,float b,float v) { float k=clamp((v-a)/(b-a),0.f,1.f); return k*k*(3.f-2.f*k); }
template<class T,class U> T mix(T a,T b,U k) { return a+(b-a)*k; }
enum class access {sample};
template<class T,access A> struct texture2d { int id; };
struct sampler {};
namespace raytracing { struct primitive_acceleration_structure { int id; }; }
}
using metal::float2; using metal::float3; using metal::float4;
using Tex = metal::texture2d<float,metal::access::sample>;
using AS = metal::raytracing::primitive_acceleration_structure;
using Samp = metal::sampler;
struct _mslBufferSizes {};

namespace metal {
float3 make3(float x,float2 yz){ return {x,yz.x,yz.y}; }
float3 make3(float2 xy,float z){ return {xy.x,xy.y,z}; }
float4 make4(float3 xyz,float w){ return {xyz.x,xyz.y,xyz.z,w}; }
float3 abs(float3 a){ return {abs(a.x),abs(a.y),abs(a.z)}; }
float3 min(float3 a,float3 b){ return {min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)}; }
float3 max(float3 a,float3 b){ return {max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)}; }
template<class V,class W> V select(V a,V b,W mask){ return mask ? b : a; }
using std::exp;
struct float3x3 {
    float3 x,y,z;
    float3x3(float3 a,float3 b,float3 c):x(a),y(b),z(c){}
    float3 operator*(float3 v)const{return x*v.x+y*v.y+z*v.z;}
};
float3x3 transpose(float3x3 m){
    return {float3{m.x.x,m.y.x,m.z.x},float3{m.x.y,m.y.y,m.z.y},float3{m.x.z,m.y.z,m.z.z}};
}
}
using uint=unsigned;
using type_15=float4[32];
struct Globals {
    float4 eye,flap,seat,power,origin,sun,tail,optics,canopy_origin,atmosphere;
    float4 body[3];
};
struct Bounce {float d;char pad[12];float3 rgb;float weight;};
struct CityHit {float d;char pad[12];float3 face;float4 color;};
#define LOOP_IS_BOUNDED
float3 sunColor(const Globals& g){return g.sun.xyz*.92f;}
float3 horizon(const Globals& g){return g.sun.xyz*.07f+.15f;}

struct Trace {
    std::vector<uint32_t> queries;
    int kind=0,id=-1,lastMat=-1;
    int paints=0,materials=0,buildings=0,terrains=0;
    int rays=0,cityHits=0,shortSpan=0,shortLimit=0,expanded=0,refused=0;
    float cityBound=-1,reliefBound=-1;
    float firstZ=0,red=0,d=0;
    float3 firstO={},firstR={};
    void put(float x) { uint32_t u; memcpy(&u,&x,4); queries.push_back(u); }
    void put(float3 v){ put(v.x);put(v.y);put(v.z); }
    void query(float tag,float3 o,float3 r,float bound,float bias,float2 result){
        put(tag);put(o);put(r);put(bound);put(bias);put(result.x);put(result.y);
    }
} logbook;
float airD[3],cityD,terrainD;
int cityPrim;
bool geometry=false;
// Synthetic local parts, after the original inverse body and tail rotations.
// The fixture's wide vehicleBox remains the broad phase.
float slab(float3 o,float3 r,int part){
    const float3 centers[]={{0,0,0},{-1.8f,.65f,1.7f},{1.8f,.65f,1.7f}};
    const float3 extent[]={{.72f,.68f,3.f},{1.25f,.42f,1.1f},{1.25f,.42f,1.1f}};
    o.x-=part*64.f;
    o-=centers[part];
    float near=-INFINITY,far=INFINITY;
    for(int i=0;i<3;i++){
        float e=extent[part][i];
        if(r[i]==0){if(std::abs(o[i])>e)return -1;continue;}
        float a=(-e-o[i])/r[i],b=(e-o[i])/r[i];
        near=std::max(near,std::min(a,b));
        far=std::min(far,std::max(a,b));
    }
    return near<=far?near:-1;
}
float2 airHit(float3 o,float3 r,float bound,float bias,AS){
    int part=int(std::rint(o.x/64.f));
    if (part<0 || part>=3) std::abort();
    if(!logbook.rays++){logbook.firstZ=o.z;logbook.firstO=o;logbook.firstR=r;}
    logbook.shortSpan+=bound>.035f && bound<.036f;
    float d=geometry?slab(o,r,part):airD[part];
    float2 hit=d>=bias && d<=std::max(bound,bias+.001f) ? float2{d,float(part)} : float2{bound,-1};
    order+='V';logbook.query(1,o,r,bound,bias,hit);
    return hit;
}
float2 oracle(float,float);
bool inTerrain(float,float,float);
float2 reflectedHit(float3 o,float3 r,float bound,float bias,AS){
    // The unchanged shared resolver supplies distance and the tie-broken ID.
    float2 hit=oracle(bound,bias);
    logbook.cityBound=bound;
    logbook.shortLimit+=bound<.111f;
    logbook.cityHits+=hit.y>=0;
    logbook.refused+=hit.y>=0 && hit.x>=bound;
    logbook.query(2,o,r,bound,bias,hit);return hit;
}
float2 reliefHit(float3 o,float3 r,float bound,float bias,AS){
    float2 hit=inTerrain(terrainD,bias,bound) ? float2{terrainD,11} : float2{bound,-1};
    order+='T';logbook.reliefBound=bound;
    logbook.expanded+=hit.y>=0 && hit.x>bound;
    logbook.query(3,o,r,bound,bias,hit);return hit;
}
float2 nativeAny(float3,float3,float,float,AS){std::abort();}
float2 nativeHit(float3,float3,float,float,AS){std::abort();}
float4 material(float id,const type_15& table,const _mslBufferSizes&){
    order+='M'; ++logbook.materials;logbook.lastMat=int(id);return table[uint(id)];
}
float4 vehiclePaint(float id,const type_15& table,const _mslBufferSizes&){
    ++logbook.paints;logbook.kind=1;logbook.id=int(id);return table[18+uint(id)];
}
float3 building_light(float3,float3,CityHit b,float fp,float dist,const Globals&,Tex,Samp,Tex){
    ++logbook.buildings;logbook.kind=2;logbook.id=logbook.lastMat;
    return b.color.xyz+b.face*.03f+fp*.013f+dist*.0001f;
}
Bounce terrainReturn(float3,float3,float d,bool water,const Globals&,Tex,Samp,Tex,Tex){
    ++logbook.terrains;logbook.kind=3;logbook.id=11;
    return {d,{},float3{.2f,.3f,water?.1f:.2f},1.f-metal::smoothstep(8200.f,12600.f,d)};
}
metal::float2 rotate(
    metal::float2 v_11,
    float a_4
) {
    return metal::make2((metal::cos(a_4) * v_11.x) - (metal::sin(a_4) * v_11.y), (metal::sin(a_4) * v_11.x) + (metal::cos(a_4) * v_11.y));
}
float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
metal::float4 vehicleBox(
    uint i_9,
    type_15 const& vehicleColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e3 = vehicleColors[i_9];
    return _e3;
}
CityHit surface_hit(
    float d_2,
    metal::float3 ray_2,
    metal::float4 tint_2
) {
    metal::float3 n_5 = {};
    uint packed = static_cast<uint>(tint_2.w);
    metal::float2 q_13 = (metal::make2(static_cast<float>(packed & 255u), static_cast<float>((packed >> 8u) & 255u)) * 0.007843138f) - metal::make2(1.0f);
    n_5 = metal::make3(q_13, (1.0f - metal::abs(q_13.x)) - metal::abs(q_13.y));
    float _e29 = n_5.z;
    if (_e29 < 0.0f) {
        metal::float2 xy = (metal::make2(1.0f) - metal::abs(q_13.yx)) * metal::select(metal::make2(-1.0f), metal::make2(1.0f), q_13 >= metal::make2(0.0f));
        float _e47 = n_5.z;
        n_5 = metal::make3(xy, _e47);
    }
    metal::float3 _e49 = n_5;
    n_5 = metal::normalize(_e49);
    metal::float3 _e51 = n_5;
    metal::float3 _e52 = n_5;
    metal::float3 _e54 = n_5;
    return CityHit {d_2, {}, (metal::dot(_e54, ray_2) > 0.0f) ? -(_e52) : _e51, metal::make4(tint_2.xyz, static_cast<float>(packed >> 16u) - 2.0f)};
}
Bounce air_intersection(
    uint id_1,
    metal::float3 o,
    metal::float3 r,
    metal::float3 sun_1,
    Bounce best_1,
    bool depthOnly,
    const Globals& g,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 color_3 = {};
    float _e9 = g.flap.w;
    if ((_e9 > 0.5f) && (id_1 > 0u)) {
        return best_1;
    }
    float center_4 = -(metal::dot(o, r)) / metal::max(metal::dot(r, r), 0.00001f);
    float start_1 = metal::max(0.0f, center_4 - 15.0f);
    float span_2 = metal::min(center_4 + 15.0f, best_1.d) - start_1;
    if (span_2 <= 0.035f) {
        return best_1;
    }
    uint group_1 = (id_1 >= 8u) ? (id_1 - 5u) : id_1;
    metal::float4 _e39 = vehicleBox(2u * group_1, vehicleColors, _buffer_sizes);
    if (_e39.w < 0.5f) {
        return best_1;
    }
    metal::float3 safe = metal::select(r, metal::make3(0.0000001f), metal::abs(r) < metal::make3(0.0000001f));
    metal::float3 a_13 = (_e39.xyz - o) / safe;
    metal::float4 _e57 = vehicleBox((2u * group_1) + 1u, vehicleColors, _buffer_sizes);
    metal::float3 b_6 = (_e57.xyz - o) / safe;
    metal::float3 lo = metal::min(a_13, b_6);
    metal::float3 hi_1 = metal::max(a_13, b_6);
    if (metal::max(start_1, metal::max(metal::max(lo.x, lo.y), lo.z)) > metal::min(start_1 + span_2, metal::min(metal::min(hi_1.x, hi_1.y), hi_1.z))) {
        return best_1;
    }
    metal::float2 _e87 = airHit((o + (r * start_1)) + metal::make3(static_cast<float>(group_1) * 64.0f, 0.0f, 0.0f), r, span_2, 0.035f, nativeVehicle);
    if (_e87.y < 0.0f) {
        return best_1;
    }
    float d_9 = start_1 + _e87.x;
    if (depthOnly) {
        return Bounce {d_9, {}, metal::make3(0.0f), 1.0f};
    }
    metal::float4 _e98 = vehiclePaint(_e87.y, vehicleColors, _buffer_sizes);
    CityHit _e99 = surface_hit(d_9, r, _e98);
    metal::float3 n_29 = _e99.face;
    metal::float3 paint_1 = _e98.xyz;
    float _e104 = sat(-(metal::dot(r, n_29)));
    float edge_2 = metal::pow(1.0f - _e104, 4.0f);
    float _e111 = sat(metal::dot(metal::reflect(r, n_29), sun_1));
    float gloss = metal::pow(_e111, 76.0f);
    metal::float3 _e118 = sunColor(g);
    float _e120 = sat(metal::dot(n_29, sun_1));
    metal::float3 _e124 = horizon(g);
    metal::float3 _e131 = sunColor(g);
    color_3 = ((paint_1 * (metal::make3(0.19f, 0.245f, 0.31f) + (_e118 * _e120))) + (_e124 * (0.046f + (0.27f * edge_2)))) + (_e131 * gloss);
    float _e142 = sat(-(_e99.face.y));
    metal::float3 _e149 = color_3;
    color_3 = _e149 + (((paint_1 * metal::make3(0.047f, 0.098f, 0.135f)) * _e142) + metal::make3(0.009f, 0.023f, 0.032f));
    if (id_1 == 0u) {
        metal::float3 p_68 = o + (r * d_9);

        float radial = metal::max(metal::abs(metal::abs(p_68.x) - 0.925), metal::abs(p_68.y) * 2.78);


        if ((p_68.z > 6.29) && (p_68.z < 6.81) && (radial < 0.66)) {
            float _e222 = g.power.z;
            metal::float3 _e226 = color_3;
            color_3 = _e226 + (metal::make3(1.0f, 0.237f, 0.046f) * (2.15f * _e222));
        }
    }
    metal::float3 _e228 = color_3;
    return Bounce {d_9, {}, _e228, 1.0f};
}
Bounce flying(
    metal::float3 p_16,
    metal::float3 r_1,
    Bounce hit_1,
    const Globals& g,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    const _mslBufferSizes& _buffer_sizes
) {
    Bounce best_2 = {};
    uint id_2 = 0u;
    metal::float3 a_6 = {};
    metal::float3 b_1 = {};
    metal::float3 l = {};
    best_2 = hit_1;
    metal::float4 _e6 = g.origin;
    metal::float3 diff = p_16 - _e6.xyz;
    float _e13 = best_2.d;
    metal::float3 near = diff + (r_1 * metal::clamp(-(metal::dot(diff, r_1)), 0.0f, _e13));

    if (metal::dot(near, near) >= (128.0)) {
        Bounce _e28 = best_2;
        return _e28;
    }
    metal::float4 _e32 = g.body[0];
    metal::float4 _e37 = g.body[1];
    metal::float4 _e42 = g.body[2];
    metal::float3x3 inv_2 = metal::transpose(metal::float3x3(_e32.xyz, _e37.xyz, _e42.xyz));
    bool loop_init_3 = true;
    while(true) {
        if (!loop_init_3) {
            uint _e112 = id_2;
            id_2 = _e112 + 1u;
        }
        loop_init_3 = false;
        uint _e48 = id_2;
        if (_e48 < 3u) {
        } else {
            break;
        }
        {
            a_6 = inv_2 * diff;
            b_1 = inv_2 * r_1;
            metal::float4 _e57 = g.sun;
            l = inv_2 * _e57.xyz;
            uint _e61 = id_2;
            uint _e64 = id_2;
            if ((_e61 == 1u) || (_e64 == 2u)) {
                uint _e70 = id_2;
                float _e74 = g.tail[_e70 - 1u];
                float angle_1 = -(_e74);
                float _e77 = a_6.x;
                metal::float3 _e78 = a_6;
                metal::float4 _e82 = g.tail;
                metal::float2 _e85 = rotate(_e78.yz - _e82.zw, angle_1);
                metal::float4 _e88 = g.tail;
                a_6 = metal::make3(_e77, _e85 + _e88.zw);
                float _e93 = b_1.x;
                metal::float3 _e94 = b_1;
                metal::float2 _e96 = rotate(_e94.yz, angle_1);
                b_1 = metal::make3(_e93, _e96);
                float _e99 = l.x;
                metal::float3 _e100 = l;
                metal::float2 _e102 = rotate(_e100.yz, angle_1);
                l = metal::make3(_e99, _e102);
            }
            uint _e104 = id_2;
            metal::float3 _e105 = a_6;
            metal::float3 _e106 = b_1;
            metal::float3 _e107 = l;
            Bounce _e108 = best_2;
            Bounce _e110 = air_intersection(_e104, _e105, _e106, _e107, _e108, false, g, vehicleColors, nativeVehicle, _buffer_sizes);
            best_2 = _e110;
        }
        LOOP_IS_BOUNDED
    }
    Bounce _e114 = best_2;
    return _e114;
}
CityHit city_query(
    metal::float3 p_17,
    metal::float3 ray_3,
    float limit_2,
    bool shadow,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    CityHit miss = CityHit {limit_2, {}, metal::make3(0.0f), metal::make4(0.0f)};
    float _e12 = g.optics.x;
    if (_e12 < 0.5f) {
        return miss;
    }
    if (shadow) {
        metal::float2 _e16 = nativeAny(p_17, ray_3, limit_2, 0.58f, nativeScene);
        if (_e16.y < 0.0f) {
            return miss;
        }
        if (_e16.x <= (0.84f * limit_2)) {
            return CityHit {_e16.x, {}, metal::make3(0.0f), metal::make4(0.0f)};
        }
        metal::float2 _e31 = nativeHit(p_17, ray_3, limit_2, 0.58f, nativeScene);
        return CityHit {_e31.x, {}, metal::make3(0.0f), metal::make4(0.0f)};
    }
    metal::float2 _e39 = reflectedHit(p_17, ray_3, limit_2, 0.11f, nativeScene);
    if (_e39.y < 0.0f) {
        return miss;
    }
    metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);
    if (_e44.w < 0.5f) {
        return miss;
    }
    CityHit _e49 = surface_hit(_e39.x, ray_3, _e44);
    return _e49;
}
CityHit city_ray(
    metal::float3 p_18,
    metal::float3 ray_4,
    float limit_3,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    CityHit _e4 = city_query(p_18, ray_4, limit_3, false, g, nativeScene, surfaceColors, _buffer_sizes);
    return _e4;
}
Bounce scene_ray(
    metal::float3 p_20,
    metal::float3 r_3,
    float fp_1,
    float dist_3,
    bool water_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    Bounce hit_3 = Bounce {12600.0f, {}, metal::make3(0.0f), 0.0f};
    float _e14 = g.optics.x;
    if (_e14 < 0.5f) {
        Bounce _e17 = hit_3;
        return _e17;
    }
    float _e21 = g.canopy_origin.z;
    if (_e21 < 0.5f) {
        Bounce _e24 = hit_3;
        Bounce _e25 = flying(p_20, r_3, _e24, g, vehicleColors, nativeVehicle, _buffer_sizes);
        hit_3 = _e25;
    }
    float reach_5 = metal::mix(500.0f, 1100.0f, 1.0f - metal::smoothstep(650.0f, 2450.0f, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0f)) {
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        CityHit _e43 = city_ray(p_20, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e43.d < limit_6) {
            metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
            hit_3 = Bounce {_e43.d, {}, _e47, 1.0f - metal::smoothstep(0.8f * reach_5, reach_5, _e43.d)};
        }
    }
    float _e65 = hit_3.d;
    if (((r_3.y <= 0.78f) && (!(water_1) || (r_3.y > 0.0f))) && (_e65 > 6.0f)) {
        float _e70 = hit_3.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0f, nativeRelief);
        if ((_e72.y >= 0.0f) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26f)))) {
            Bounce _e89 = terrainReturn(p_20, r_3, _e72.x, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            hit_3 = _e89;
        }
    }
    float _e95 = g.atmosphere.x;
    float _e102 = g.atmosphere.x;
    float extinction_1 = (_e102 > 0.0f) ? (3.912f / metal::max(1.0f, _e95)) : 0.000035f;
    float _e108 = hit_3.d;
    float _e112 = hit_3.weight;
    hit_3.weight = _e112 * metal::exp(-(_e108) * extinction_1);
    Bounce _e114 = hit_3;
    return _e114;
}
// No renderer entry. Synthetic opacity, one optional tied/nearer city and one relief distance.
#include <cassert>
int opaquePolicy,cityPolicy,terrainPolicy;
bool focus=false,inject=false;
int farCut=0,farReplay=0,wrongWin=0;
int changedDistance=0,rejectedMaterial=0,replacedAndRejected=0,smallId=0,cut=0,replayed=0;
float opaque;
bool inside(float t,float lo,float hi,int policy){
    return (policy&1?t>lo:t>=lo) && (policy&2?t<hi:t<=hi);
}
bool inTerrain(float t,float bias,float bound){
    return inside(t,bias,std::max(bound,bias+.001f),terrainPolicy);
}
float2 oracle(float bound,float bias){
    float upper=std::max(bound,bias+.001f);
    order+='C';
    if(!inside(opaque,bias,upper,opaquePolicy))return {bound,-1};
    order+='R';
    if(inside(cityD,std::max(bias,opaque-.002f),std::min(upper,opaque+.002f),cityPolicy) &&
       (cityD<opaque || (cityD==opaque && cityPrim<2)))return {cityD,float(cityPrim)};
    return {opaque,2};
}
float step4(float x,float to){for(int j=0;j<4;++j)x=nextafterf(x,to);return x;}
bool proposed,skipped;
bool preempt(float3 p,float3 r,float reach,bool water,Bounce& h,const Globals& g,Tex n,Samp s,Tex t,Tex ridge){
    assert(water);
    if(!(std::abs(p.z)<7750 && r.y>0 && r.y<=.78f))return false;
    float limit=std::min(reach,h.d);
    order+='P';
    if(!inside(opaque,.11f,std::max(limit,.11f+.001f),opaquePolicy) ||
       !(opaque>6.002f && opaque<step4(limit,0)))return false;
    float lo=std::max(.11f,opaque-.002f);
    proposed=true;order+='t';
    // No tail, no scalar test against the final city distance. All ambiguous,
    // absent and rejected probes fall through to the original full query.
    if(!inTerrain(terrainD,6,opaque) || !(terrainD>step4(6.f+.001f,INFINITY) &&
       terrainD<step4(lo,0) && (p.y+(terrainD*r.y))>step4(p.y+.26f,INFINITY)))return false;
    h=terrainReturn(p,r,terrainD,true,g,n,s,t,ridge);
    return skipped=true;
}
Bounce inland_only(
    metal::float3 p_20,
    metal::float3 r_3,
    float fp_1,
    float dist_3,
    bool water_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    Bounce hit_3 = Bounce {12600.0f, {}, metal::make3(0.0f), 0.0f};
    float _e14 = g.optics.x;
    if (_e14 < 0.5f) {
        Bounce _e17 = hit_3;
        return _e17;
    }
    float _e21 = g.canopy_origin.z;
    if (_e21 < 0.5f) {
        Bounce _e24 = hit_3;
        Bounce _e25 = flying(p_20, r_3, _e24, g, vehicleColors, nativeVehicle, _buffer_sizes);
        hit_3 = _e25;
    }
    float reach_5 = metal::mix(500.0f, 1100.0f, 1.0f - metal::smoothstep(650.0f, 2450.0f, dist_3));

    if(!preempt(p_20,r_3,reach_5,water_1,hit_3,g,noise_tex,repeat_samp,height_tex,ridge_mask)){
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0f)) {
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        CityHit _e43 = city_ray(p_20, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e43.d < limit_6) {
            metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
            hit_3 = Bounce {_e43.d, {}, _e47, 1.0f - metal::smoothstep(0.8f * reach_5, reach_5, _e43.d)};
        }
    }
    float _e65 = hit_3.d;
    if (((r_3.y <= 0.78f) && (!(water_1) || (r_3.y > 0.0f))) && (_e65 > 6.0f)) {
        float _e70 = hit_3.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0f, nativeRelief);
        if ((_e72.y >= 0.0f) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26f)))) {
            Bounce _e89 = terrainReturn(p_20, r_3, _e72.x, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            hit_3 = _e89;
        }
    }
    }
    float _e95 = g.atmosphere.x;
    float _e102 = g.atmosphere.x;
    float extinction_1 = (_e102 > 0.0f) ? (3.912f / metal::max(1.0f, _e95)) : 0.000035f;
    float _e108 = hit_3.d;
    float _e112 = hit_3.weight;
    hit_3.weight = _e112 * metal::exp(-(_e108) * extinction_1);
    Bounce _e114 = hit_3;
    return _e114;
}
enum Route {Lake,Paving,Sea,Glass};
Route route;
struct Stats {int calls=0,early=0,down=0,glassEligible=0,noCity=0,skip=0,fallback=0,wins[4]={};};
Stats stats[4];
int mixedAir=0,mixedCity=0,mixedTerrain=0,mixedSkip=0;
int raw6=0,wrongClosed=0,wrongOpen=0,edgeCount=0,skyCalls=0;
type_15 vehicle={},surface={};
float3 sky_from(float3,float3 r,const Globals&,Tex,Samp,Tex){
    assert(r.y>=.018f);++skyCalls;return r;
}
Bounce observe(float3 p,float3 r,float fp,float dist,bool water,const Globals& g,Tex n,Samp s,Tex ht,Tex tw,
               const type_15& v,AS va,AS ci,const type_15& mat,AS te,Tex ri,const _mslBufferSizes& bs){
    auto& st=stats[route];st.calls++;
    assert(water==(route!=Glass));
    if(route==Sea)assert(p.y==.035f);
    else if(route==Glass)assert(p.x==0 && p.y==(r.y>0?.11f:-.11f));
    else assert(p.y==.04f && r.y>0 && g.origin.w<=.5f);
    if(water)assert(fp==dist*.001f);
    proposed=skipped=false;
    auto run=[&](auto f){
        order.clear();logbook=Trace{};
        auto b=f(p,r,fp,dist,water,g,n,s,ht,tw,v,va,ci,mat,te,ri,bs);
        logbook.d=b.d;
        logbook.put(b.d);logbook.put(b.rgb);logbook.put(b.weight);
        return b;
    };
    auto result=run(scene_ray);
    Trace ref=logbook; const auto originalOrder=order;
    // Only the inland wrappers may request the CPU cut. Sea and glass are controls.
    bool inland=route==Lake || route==Paving;
    // Fault only the distance seen by the speculative probe. No hardware error model.
    float saved=opaque;
    if(inject)opaque=step4(step4(saved,INFINITY),INFINITY);
    run(inland?inland_only:scene_ray);
    opaque=saved;
    if(inject){
        assert(inland && ref.kind==2 && ref.id==1 && ref.d==cityD && cityD<terrainD);
        assert(originalOrder=="CRMT" && order=="Pt" && skipped && logbook.kind==3 && logbook.d==terrainD);
        ++wrongWin;
        return result;
    }
    assert(ref.kind==logbook.kind && ref.id==logbook.id);
    assert(std::equal(ref.queries.end()-5,ref.queries.end(),logbook.queries.end()-5));
    assert(ref.rays==logbook.rays && ref.paints==logbook.paints);
    assert(std::equal(ref.queries.begin(),ref.queries.begin()+11*ref.rays,logbook.queries.begin()));
    if(focus){
        float lo=opaque-.002f;
        bool allow=cityD!=lo || !(cityPolicy&1);
        int id=allow?1:2;
        float d=allow?cityD:opaque;
        bool reject=surface[id].w<.5f;
        bool strict=terrainD<step4(lo,0);
        assert(originalOrder=="CRMT" && order==(strict?"Pt":"PtCRMT"));
        assert(ref.cityBound==1100 && ref.lastMat==id && ref.materials==1);
        assert(ref.reliefBound==(reject?12600.f:d));
        assert(ref.kind==3 && ref.id==11 && ref.d==terrainD && proposed && skipped==strict);
        auto val=[&](size_t i){float x;memcpy(&x,&ref.queries.at(i),4);return x;};
        assert(ref.queries.size()==27 && val(9)==d && val(10)==id && val(19)==6.f);
        if(strict){
            ++cut; changedDistance+=d<opaque; rejectedMaterial+=reject;
            replacedAndRejected+=d<opaque && reject;smallId+=id==1 && d==opaque;
        }else ++replayed;
        if(opaque>1000){
            farCut+=strict;farReplay+=!strict;
            assert(r.x>.47f && r.y>.35f && r.y<.37f);
        }
        std::printf("CASE,%.9g,%.9g,%.9g,%.9g,%d,%d,%d,%s,%.9g,%.0f,%.9g,%.9g,%d,%.9g,%.9g,%s,%s,%d,%d,%08x,%08x,%08x,%08x,%08x\n",
             opaque,r.x,r.y,r.z,opaquePolicy,cityPolicy,terrainPolicy,route==Lake?"lake":"paving",cityD,surface[1].w,
             terrainD,ref.cityBound,id,d,ref.reliefBound,originalOrder.c_str(),order.c_str(),ref.kind,ref.id,
             ref.queries[22],ref.queries[23],ref.queries[24],ref.queries[25],ref.queries[26]);
    }
    if(geometry){
        assert(ref.rays==3 && ref.paints>0 && ref.cityBound<100.f);
        mixedAir+=ref.kind==1;mixedCity+=ref.kind==2;mixedTerrain+=ref.kind==3;mixedSkip+=skipped;
    }
    if(!skipped)assert(ref.queries==logbook.queries && ref.materials==logbook.materials);
    else assert(inland && ref.kind==3 && ref.materials==1 && logbook.materials==0);
    if(!inland)assert(!proposed && !skipped);
    if(water && std::abs(p.z)>=7750){assert(ref.cityBound<0);st.noCity++;}
    if(r.y<=0){
        ++st.down;
        if(route==Sea){
            assert(ref.reliefBound<0);
            if(std::abs(p.z)<7750)assert(ref.cityBound>0);
        }
        if(route==Glass && r.y<0 && ref.cityHits && ref.reliefBound>6 && opaque>6.002f &&
           inTerrain(terrainD,6,opaque) && terrainD<opaque-.002f)++st.glassEligible;
    }
    st.skip+=skipped;st.fallback+=proposed&&!skipped;st.wins[ref.kind]++;
    return result;
}
metal::float3 water_radiance(
    metal::float3 p_21,
    metal::float3 r_4,
    float dist_4,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e9 = sky_from(p_21, metal::make3(r_4.x, metal::max(0.018f, r_4.y), r_4.z), g, noise_tex, repeat_samp, twilight_map);
    float _e13 = g.optics.x;
    float _e19 = g.origin.w;
    if ((((_e13 < 0.5f) || (_e19 > 0.5f)) || (dist_4 >= 3900.0f)) || (r_4.y <= 0.0f)) {
        return _e9;
    }
    Bounce _e38 = observe(p_21 + metal::make3(0.0f, 0.04f, 0.0f), r_4, dist_4 * 0.001f, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_4)));
}
metal::float3 city_reflection(
    metal::float3 p_30,
    metal::float3 n_8,
    metal::float3 ray_6,
    float fp_2,
    metal::float3 background,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e7 = g.origin;
    metal::float4 _e12 = g.eye;
    float dist_15 = metal::length((p_30 - _e7.xyz) - _e12.xyz);
    float _e19 = g.optics.x;
    float _e25 = g.origin.w;
    if (((_e19 < 0.5f) || (_e25 > 0.5f)) || (dist_15 >= 3200.0f)) {
        return background;
    }
    metal::float3 o_3 = p_30 + (((metal::dot(n_8, ray_6) > 0.0f) ? n_8 : -(n_8)) * 0.11f);
    Bounce _e41 = observe(o_3, ray_6, fp_2, dist_15, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(background, _e41.rgb, _e41.weight * (1.0f - metal::smoothstep(2350.0f, 3200.0f, dist_15)));
}

// Real call expressions with precomputed upstream inputs. No sea/color approximation
// is passed off as the full sea shader.
void caller(Route which,Globals g,float3 p,float3 ray,float dist){
    route=which;
    Tex noise_tex{},height_tex{},twilight_map{},ridge_mask{};
    AS nativeVehicle{},nativeScene{},nativeRelief{};
    Samp repeat_samp{};_mslBufferSizes _buffer_sizes{};
    const auto& vehicleColors=vehicle;const auto& surfaceColors=surface;
    auto& st=stats[which];
    int before=st.calls,sky=skyCalls;
    bool expect=false;
    if(which==Sea){
        float dist_17=dist;
        float2 delta_5={},chop={};
        float3 v_39={-ray.x,ray.y,-ray.z};
        struct {float3 p;} s_9={p-g.origin.xyz};
        expect=g.optics.x>.5f && dist<3900;
        float _e1043 = g.optics.x;
    if ((_e1043 > 0.5f) && (dist_17 < 3900.0f)) {
        metal::float2 slopeRT = metal::mix((delta_5 * 0.44f) + (chop * 0.16f), chop, metal::smoothstep(62.0f, 240.0f, dist_17));
        metal::float3 rayRT = metal::reflect(-(v_39), metal::normalize(metal::make3(slopeRT.x, 1.0f, slopeRT.y)));
        metal::float4 _e1067 = g.origin;
        Bounce _e1079 = observe((_e1067.xyz + s_9.p) + metal::make3(0.0f, 0.035f, 0.0f), rayRT, dist_17 * 0.001f, dist_17, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
}
    }else if(which==Glass){
        float3 normal={0,1,0};
        g.eye.xyz=p-float3{dist,0,0};
        expect=g.optics.x>=.5f && g.origin.w<=.5f && dist<3200;
        city_reflection(p,normal,ray,.3f,float3(0),g,noise_tex,repeat_samp,height_tex,twilight_map,
                        vehicle, nativeVehicle,nativeScene,surface,nativeRelief,ridge_mask,_buffer_sizes);
    }else if(which==Paving){
        float3 p_42=p,ripple={0,1,0};
        // Oblique pavement rays exact at a 3:4:5 ratio.
        g.eye.xyz=p+float3{0,ray.y>0?.6f*dist:-.6f*dist,-.8f*dist};
        if(focus && ray.x!=0)g.eye.xyz=p+float3{-ray.x,ray.y,-ray.z}*dist;
        expect=g.optics.x>=.5f && g.origin.w<=.5f && dist<3900 && ray.y>0;
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }else{
        float3 p_72=p,mirror_ray=ray; float dist_16=dist;
        expect=g.optics.x>=.5f && g.origin.w<=.5f && dist<3900 && ray.y>0;
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
    assert(skyCalls-sky==(which==Lake || which==Paving));
    assert(st.calls-before==int(expect));st.early+=!expect;
    if(inject)--st.calls; // account the intentionally wrong trajectory separately
}

int main(){
    Globals g={};g.optics.x=1;g.canopy_origin.z=1;g.atmosphere.x=4000;
    surface[1]={.12f,.24f,.36f,131073};surface[2]={.2f,.4f,.6f,131074};cityPrim=1;
    const float3 ray={0,.6f,.8f};
    float3 p={0,0,0};
    // Test endpoint policies independently. 0 is closed, 1 open low,
    // 2 open high, 3 both open. No claim about the actual Metal intersector.
    for(opaquePolicy=0;opaquePolicy<4;opaquePolicy++)for(cityPolicy=0;cityPolicy<4;cityPolicy++)for(terrainPolicy=0;terrainPolicy<4;terrainPolicy++){
        g.optics.x=1;g.origin.w=0;
        opaque=6.00225f;cityD=6.0003f;terrainD=6.00075f;
        caller(Lake,g,p,ray,300);
        assert(logbook.kind==3 && !skipped && proposed && cityD<terrainD);
        raw6++;
        opaque=8.001f;cityD=8;terrainD=8;
        caller(Lake,g,p,ray,300);
        assert(!skipped && proposed);
        wrongClosed+=logbook.kind!=3;
        wrongOpen+=logbook.kind!=2;
        for(float first:{6.00225f,8.f,1100.f}){
            opaque=first;
            for(float second:{first,first-.002f,first-.001f}){
                cityD=second;
                for(float edge:{6.f,6.001f,first-.002f,first-.001f,first,second,std::max(6.001f,second)}){
                    for(float t:{nextafterf(edge,0),edge,nextafterf(edge,INFINITY)}){
                        terrainD=t;
                        for(float w:{0.f,131073.f}){
                            surface[1].w=w;
                            for(Route k:{Lake,Paving,Sea,Glass}){
                                caller(k,g,p,ray,300);edgeCount++;
                                if(k==Lake || k==Paving)assert(!skipped);
                            }
                        }
                    }
                }
            }
        }
        for(float first:{12.f,1088.f}){
            focus=true;opaque=first;
            float3 direction=first>1000?float3{.48f,.36f,.8f}:ray;
            float lo=opaque-.002f,step=step4(lo,0);
            for(float d:{lo,nextafterf(lo,INFINITY),opaque})for(float w:{0.f,131073.f})
            for(float t:{step,nextafterf(step,0),8.f})for(Route k:{Lake,Paving}){
                cityD=d;surface[1].w=w;terrainD=t;
                caller(k,g,p,direction,300);
            }
            if(first>1000){
                inject=true;
                cityD=nextafterf(lo,INFINITY);terrainD=nextafterf(cityD,INFINITY);
                for(Route k:{Lake,Paving})caller(k,g,p,direction,300);
                inject=false;
            }
            focus=false;
        }
        surface[1].w=131073;
        opaque=cityD=12;
        for(float z:{-7750.f,-7749.f,0.f,7749.f,7750.f}){
            p.z=z;
            for(float y:{-.6f,0.f,.6f,.78f,.8f})for(float d:{300.f,3200.f,3900.f})
            for(float op:{.49f,.5f,1.f})for(float ow:{0.f,1.f})for(float t:{-1.f,8.f,13.f}){
                g.optics.x=op;g.origin.w=ow;terrainD=t;
                float3 r={0,y,sqrtf(1-y*y)};
                for(Route k:{Lake,Paving,Sea,Glass})caller(k,g,p,r,d);
            }
        }
        p.z=0;
        g.optics.x=1;g.origin.w=0;
        // Strict shore rejection need not reveal a farther mountain.
        opaque=cityD=12;terrainD=8;
        for(float y:{nextafterf(.26f/8,0),.26f/8,nextafterf(.26f/8,INFINITY)}){
            caller(Lake,g,p,float3{0,y,sqrtf(1-y*y)},300);
            assert(!skipped && proposed);
        }
        geometry=true;g.canopy_origin.z=0;
        g.origin.xyz=p+float3{0,.04f,0}+ray*30.f;
        g.body[0]={.8f,0,-.6f,0};g.body[1]={0,1,0,0};g.body[2]={.6f,0,.8f,0};
        g.tail={.17f,-.12f,.5f,.7f};
        for(int j=0;j<3;j++){
            vehicle[2*j]={-14,-14,-14,1};vehicle[2*j+1]={14,14,14,1};
            vehicle[18+j]={.2f,.3f,.5f,float(65535+j)};
        }
        for(float c:{12.f,35.f})for(float t:{8.f,40.f}){
            opaque=cityD=c;terrainD=t;
            caller(Lake,g,p,ray,300);
        }
        geometry=false;g.canopy_origin.z=1;g.origin=float4(0);
    }
    assert(mixedAir && mixedCity && mixedTerrain && mixedSkip);
    std::printf("oblique inland flight prefix and bound mixed air/city/terrain=%d/%d/%d skips=%d\n",mixedAir,mixedCity,mixedTerrain,mixedSkip);
    assert(wrongClosed==32 && wrongOpen==32 && raw6==64);
    assert(cut==3072 && replayed==1536 && changedDistance && rejectedMaterial && replacedAndRejected && smallId);
    assert(farCut==1536 && farReplay==768 && wrongWin==128);
    std::printf("far 1088m cut=%d replay=%d step4=%.9g synthetic +8ulp probe wrong winner=%d/128 (excluded from equality counts)\n",
        farCut,farReplay,1088.f-step4(1088.f,0),wrongWin);
    std::printf("directed cut=%d replay=%d cutWithDistanceChange=%d cutWithRejection=%d both=%d lowIdTie=%d\n",
        cut,replayed,changedDistance,rejectedMaterial,replacedAndRejected,smallId);
    std::printf("opaque/query/terrain endpoint models=64 boundaryCalls=%d original6mMismatch=%d scalarLEWrong=%d scalarLTWrong=%d\n",edgeCount,raw6,wrongClosed,wrongOpen);
    const char* names[]={"lake","paving","sea","glass"};
    for(int j=0;j<4;j++){
        auto& st=stats[j];
        assert(st.calls && st.early && st.wins[2] && st.wins[3]);
        if(j<2)assert(st.skip && st.fallback && !st.down);
        if(j==Sea)assert(st.down && st.noCity);
        if(j==Glass)assert(st.glassEligible && !st.noCity);
        std::printf("%s calls=%d early=%d downOrFlat=%d waterZExcluded=%d glassWouldPreempt=%d skip=%d probeThenOriginal=%d sky/air/city/terrain=%d/%d/%d/%d winner/BounceDelta=0\n",
            names[j],st.calls,st.early,st.down,st.noCity,st.glassEligible,st.skip,st.fallback,
            st.wins[0],st.wins[1],st.wins[2],st.wins[3]);
    }
}
