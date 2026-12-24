// CPU only. The translated A, M3 and F5 kernels share these ray and shading doubles.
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
    float4 flap,seat,power,origin,sun,tail,optics,canopy_origin,atmosphere;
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
    void put(float x) { uint32_t u; memcpy(&u,&x,4); queries.push_back(u); }
    void put(float3 v){ put(v.x);put(v.y);put(v.z); }
    void query(float tag,float3 o,float3 r,float bound,float bias,float2 result){
        put(tag);put(o);put(r);put(bound);put(bias);put(result.x);put(result.y);
    }
} logbook;
float airD[3],cityD,terrainD;
int cityPrim;
float2 airHit(float3 o,float3 r,float bound,float bias,AS){
    int part=int(std::rint(o.x/64.f));
    if (part<0 || part>=3) std::abort();
    float d=airD[part];
    float2 hit=d>=bias && d<=std::max(bound,bias+.001f) ? float2{d,float(part)} : float2{bound,-1};
    logbook.query(1,o,r,bound,bias,hit);
    return hit;
}
float2 reflectedHit(float3 o,float3 r,float bound,float bias,AS){
    // The unchanged shared resolver supplies distance and the tie-broken ID.
    float2 hit=cityD>=bias && cityD<=std::max(bound,bias+.001f) ? float2{cityD,float(cityPrim)} : float2{bound,-1};
    logbook.query(2,o,r,bound,bias,hit);return hit;
}
float2 reliefHit(float3 o,float3 r,float bound,float bias,AS){
    float2 hit=terrainD>=bias && terrainD<=std::max(bound,bias+.001f) ? float2{terrainD,11} : float2{bound,-1};
    logbook.query(3,o,r,bound,bias,hit);return hit;
}
float2 nativeAny(float3,float3,float,float,AS){std::abort();}
float2 nativeHit(float3,float3,float,float,AS){std::abort();}
float4 material(float id,const type_15& table,const _mslBufferSizes&){
    ++logbook.materials;logbook.lastMat=int(id);return table[uint(id)];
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
// ==== M3 R2 shared reflected-scene hit record · begin ==== (defer_air, experimental, blocked by F5 O2)
// Resolve first, shade only the final winner. Same order, bounds, biases and
// validity read as scene_ray: aircraft parts 0..2 -> reflectedHit (+-0.002f m,
// equal distance lowest ID) -> material(id).w >= 0.5f && d < limit -> reliefHit
// (r.y <= 0.78f, water r.y > 0, d > 6, water 0.26f m shore gate, |z| < 7750).
// Local to one call, one snapshot of nativeVehicle / nativeScene / nativeRelief /
// surfaceColors / vehicleColors. Never stored across draws or frames.
// kind: 0 sky, 1..3 aircraft part 0..2, 4 city, 5 terrain, 6 optics off.
// id: the hardware wrapper's float primitive ID of the winner, -1 otherwise.
struct M3SceneHit {
    float d;
    float id;
    uint kind;
};

M3SceneHit m3_air_test(
    uint id_1,
    metal::float3 o,
    metal::float3 r,
    M3SceneHit best_1,
    const Globals& g,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    const _mslBufferSizes& _buffer_sizes
) {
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
    // Same as A: a valid hardware answer replaces the previous part, ties included.
    return M3SceneHit {d_9, _e87.y, id_1 + 1u};
}

M3SceneHit m3_flying(
    metal::float3 p_16,
    metal::float3 r_1,
    M3SceneHit hit_1,
    const Globals& g,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    const _mslBufferSizes& _buffer_sizes
) {
    M3SceneHit best_2 = {};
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
        M3SceneHit _e28 = best_2;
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
            M3SceneHit _e108 = best_2;
            M3SceneHit _e110 = m3_air_test(_e104, _e105, _e106, _e108, g, vehicleColors, nativeVehicle, _buffer_sizes);
            best_2 = _e110;
        }
        LOOP_IS_BOUNDED
    }
    M3SceneHit _e114 = best_2;
    return _e114;
}
struct M3AirFrame {
    metal::float3 o;
    metal::float3 r;
    metal::float3 l;
};

M3AirFrame m3_air_frame(metal::float3 diff, metal::float3 r_1, uint id_2, const Globals& g) {
    metal::float3 a_6 = {};
    metal::float3 b_1 = {};
    metal::float3 l = {};
    metal::float4 _e32 = g.body[0];
    metal::float4 _e37 = g.body[1];
    metal::float4 _e42 = g.body[2];
    metal::float3x3 inv_2 = metal::transpose(metal::float3x3(_e32.xyz, _e37.xyz, _e42.xyz));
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
    return M3AirFrame {a_6, b_1, l};
}

Bounce m3_air_shade(
    uint id_1,
    metal::float3 o,
    metal::float3 r,
    metal::float3 sun_1,
    float d_9,
    float primId,
    const Globals& g,
    type_15 const& vehicleColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 color_3 = {};
    metal::float4 _e98 = vehiclePaint(primId, vehicleColors, _buffer_sizes);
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

M3SceneHit m3_scene_hit(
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
    M3SceneHit h = M3SceneHit {12600.0f, -1.0f, 0u};
    float _e14 = g.optics.x;
    if (_e14 < 0.5f) {
        h.kind = 6u;
        return h;
    }
    float _e21 = g.canopy_origin.z;
    if (_e21 < 0.5f) {
        h = m3_flying(p_20, r_3, h, g, vehicleColors, nativeVehicle, _buffer_sizes);
    }
    float reach_5 = metal::mix(500.0f, 1100.0f, 1.0f - metal::smoothstep(650.0f, 2450.0f, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0f)) {
        float _e41 = h.d;
        float limit_6 = metal::min(reach_5, _e41);
        // city_ray -> city_query(shadow = false); surface_hit only moves d.
        metal::float2 _e39 = reflectedHit(p_20, r_3, limit_6, 0.11f, nativeScene);
        if (!(_e39.y < 0.0f)) {
            metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);
            if (!(_e44.w < 0.5f) && (_e39.x < limit_6)) {
                h = M3SceneHit {_e39.x, _e39.y, 4u};
            }
        }
    }
    float _e65 = h.d;
    if (((r_3.y <= 0.78f) && (!(water_1) || (r_3.y > 0.0f))) && (_e65 > 6.0f)) {
        float _e70 = h.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0f, nativeRelief);
        if ((_e72.y >= 0.0f) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26f)))) {
            // reliefHit may expand a very short bound to 6.001f m, as in A.
            h = M3SceneHit {_e72.x, _e72.y, 5u};
        }
    }
    return h;
}

Bounce m3_scene_shade(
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
    const _mslBufferSizes& _buffer_sizes,
    M3SceneHit h
) {
    Bounce hit_3 = Bounce {12600.0f, {}, metal::make3(0.0f), 0.0f};
    if (h.kind == 6u) {
        return hit_3;
    }
    if (h.kind == 5u) {
        Bounce _e89 = terrainReturn(p_20, r_3, h.d, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
        hit_3 = _e89;
    } else if (h.kind == 4u) {
        float reach_5 = metal::mix(500.0f, 1100.0f, 1.0f - metal::smoothstep(650.0f, 2450.0f, dist_3));
        metal::float4 _e44 = material(h.id, surfaceColors, _buffer_sizes);
        CityHit _e43 = surface_hit(h.d, r_3, _e44);
        metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
        hit_3 = Bounce {_e43.d, {}, _e47, 1.0f - metal::smoothstep(0.8f * reach_5, reach_5, _e43.d)};
    } else if (h.kind >= 1u) {
        metal::float4 _e6 = g.origin;
        M3AirFrame part = m3_air_frame(p_20 - _e6.xyz, r_3, h.kind - 1u, g);
        hit_3 = m3_air_shade(h.kind - 1u, part.o, part.r, part.l, h.d, h.id, g, vehicleColors, _buffer_sizes);
    }
    float _e95 = g.atmosphere.x;
    float _e102 = g.atmosphere.x;
    float extinction_1 = (_e102 > 0.0f) ? (3.912f / metal::max(1.0f, _e95)) : 0.000035f;
    float _e108 = hit_3.d;
    float _e112 = hit_3.weight;
    hit_3.weight = _e112 * metal::exp(-(_e108) * extinction_1);
    return hit_3;
}

Bounce m3_scene_ray(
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
    M3SceneHit h = m3_scene_hit(p_20, r_3, fp_1, dist_3, water_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return m3_scene_shade(p_20, r_3, fp_1, dist_3, water_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes, h);
}
// ==== M3 R2 shared reflected-scene hit record · end ====

// JF5-01A. Ray-local state. Keep each local ray and part index for shading.
struct F5Air {
    float d;
    float primitive;
    uint part;
    metal::float3 origin;
    metal::float3 direction;
    metal::float3 sun;
};

__attribute__((always_inline)) Bounce f5_air_part(
    uint id_1,
    metal::float3 o,
    metal::float3 r,
    metal::float3 sun_1,
    Bounce best_1,
    const Globals& g,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    const _mslBufferSizes& _buffer_sizes,
    F5Air& payload
) {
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
    payload = F5Air {d_9, _e87.y, id_1, o, r, sun_1};
    return Bounce {d_9, {}, metal::make3(0.0f), 1.0f};
}

__attribute__((always_inline)) Bounce f5_flying(
    metal::float3 p_16,
    metal::float3 r_1,
    Bounce hit_1,
    const Globals& g,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    const _mslBufferSizes& _buffer_sizes,
    F5Air& payload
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
            Bounce _e110 = f5_air_part(_e104, _e105, _e106, _e107, _e108, g, vehicleColors, nativeVehicle, _buffer_sizes, payload);
            best_2 = _e110;
        }
        LOOP_IS_BOUNDED
    }
    Bounce _e114 = best_2;
    return _e114;
}

__attribute__((always_inline)) Bounce f5_air_shade(
    F5Air air,
    const Globals& g,
    type_15 const& vehicleColors,
    const _mslBufferSizes& _buffer_sizes
) {
    uint id_1 = air.part;
    float d_9 = air.d;
    metal::float3 o = air.origin;
    metal::float3 r = air.direction;
    metal::float3 sun_1 = air.sun;
    metal::float3 color_3 = {};
    metal::float4 _e98 = vehiclePaint(air.primitive, vehicleColors, _buffer_sizes);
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

Bounce f5_water_scene(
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
    if (g.optics.x < 0.5f) {
        return hit_3;
    }
    F5Air air = F5Air {12600.0f, -1.0f, 0u, metal::make3(0.0f), metal::make3(0.0f), metal::make3(0.0f)};
    if (g.canopy_origin.z < 0.5f) {
        f5_flying(p_20, r_3, hit_3, g, vehicleColors, nativeVehicle, _buffer_sizes, air);
    }
    float best = air.d;
    float cityID = -1.0f;
    float terrainID = -1.0f;
    float reach = metal::mix(500.0f, 1100.0f, 1.0f - metal::smoothstep(650.0f, 2450.0f, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0f)) {
        float limit = metal::min(reach, best);
        metal::float2 city = reflectedHit(p_20, r_3, limit, 0.11f, nativeScene);
        if (!(city.y < 0.0f)) {
            // Reject rock/coral before tightening the terrain query. This is a
            // validity lane in the same buffer, not a promise of a narrow GPU fetch.
            float admission = surfaceColors[static_cast<uint>(city.y)].w;
            if (!(admission < 0.5f) && (city.x < limit)) {
                best = city.x;
                cityID = city.y;
            }
        }
    }
    if (((r_3.y <= 0.78f) && (!(water_1) || (r_3.y > 0.0f))) && (best > 6.0f)) {
        metal::float2 land = reliefHit(p_20, r_3, best, 6.0f, nativeRelief);
        if ((land.y >= 0.0f) && (!(water_1) || ((p_20.y + (land.x * r_3.y)) > (p_20.y + 0.26f)))) {
            best = land.x;
            terrainID = land.y;
        }
    }
    if (terrainID >= 0.0f) {
        hit_3 = terrainReturn(p_20, r_3, best, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
    } else if (cityID >= 0.0f) {
        CityHit building = surface_hit(best, r_3, material(cityID, surfaceColors, _buffer_sizes));
        metal::float3 rgb = building_light(p_20, r_3, building, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
        hit_3 = Bounce {best, {}, rgb, 1.0f - metal::smoothstep(0.8f * reach, reach, best)};
    } else if (!(air.primitive < 0.0f)) {
        hit_3 = f5_air_shade(air, g, vehicleColors, _buffer_sizes);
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

int main(){
    std::mt19937 rng(219);
    auto unit=[&](){return (rng()>>8)*(1.f/16777216.f);};
    auto edge=[](float v,int i){return i%3==0?v:nextafterf(v,i%3==1?INFINITY:-INFINITY);};
    constexpr float city[]={-1,.11f,5.99f,6,6.0005f,8,9,10,12,500,1100,2000};
    constexpr float land[]={-1,6,6.0005f,8,9,10,12,500,1100,12600};
    constexpr float slope[]={0,.26f/8,.26f/6,.27f,.78f,.8f};
    type_15 vehicle={},surface={};
    for(int part=0;part<3;++part){
        vehicle[part*2]={-14,-14,-14,1};vehicle[part*2+1]={14,14,14,1};
        vehicle[18+part]={.2f,.3f,.5f,float(65535+part)};
    }
    int winners[4]={}, equal=0,invalid=0,shore=0;
    long wrong=0,changedRay=0,changedID=0,m3bad=0;
    long f5bad=0,m3rays=0,m3id=0,m3result=0;
    long paints[3]={}, mats[3]={}, lights[3]={};
    constexpr int N=32768;
    for(int i=0;i<N;++i){
        Globals g={};g.body[0].x=1;g.body[1].y=1;g.body[2].z=1;
        g.tail={unit()*.15f,-unit()*.17f,.5f,.7f};
        g.seat.z=i&1?-6.f:1.f;g.power.z=.9f;g.flap.w=i%13==0;
        g.optics.x=i%19!=0;g.canopy_origin.z=i%5==0;
        g.atmosphere.x=i%7==0?4500.f:0.f;
        g.sun={-.41f,.14f,-.9f,.24f};
        float y=edge(slope[(i/3)%6],i);
        float3 r={0,y,sqrtf(std::max(0.f,1.f-y*y))};
        float3 p={2,i%3==0?738.f:0.f,i%4==0?edge(7750.f,i):45.f};
        g.origin.xyz=p+r*10.f;
        if(i%17==0) g.origin.x+=20.f;
        for(int a=0;a<3;++a) airD[a]=rng()%2 ? 8.f+float(rng()%6) : -1.f;
        cityPrim=1+int(rng()%6);
        cityD=edge(city[rng()%12],rng()%3);
        terrainD=edge(land[rng()%10],rng()%3);
        float w=i%6==0 ? -1.f : i%6==1 ? 0.f : 131073.f;
        if(i%23==0){ // exact city/terrain tie or a shoreline adjacent float
            g.canopy_origin.z=1;g.optics.x=1;p.z=0;cityD=terrainD=8;w=131073.f;
            r.y=edge(.26f/8,i);r.z=sqrtf(1-r.y*r.y);++shore;
        }
        if(i%29==0){g.canopy_origin.z=1;g.optics.x=1;p.z=0;cityD=6;terrainD=8;r.y=.5f;w=-1;++invalid;}
        if(i%31==0){g.canopy_origin.z=1;g.optics.x=1;p.z=0;cityD=terrainD=9;w=131073.f;r.y=.5f;++equal;}
        surface[cityPrim]={.11f,.21f,.31f,w};
        float dist=i%2 ? 300.f : 2600.f;
        auto run=[&](auto kernel,int index){
            logbook=Trace{};
            auto result=kernel(p,r,dist*.001f,dist,true,g,Tex{},Samp{},Tex{},Tex{},vehicle,AS{},AS{},surface,AS{},Tex{},_mslBufferSizes{});
            logbook.put(result.d);logbook.put(result.rgb);logbook.put(result.weight);
            if(logbook.kind==0) logbook.id=-1;
            paints[index]+=logbook.paints;mats[index]+=logbook.materials;lights[index]+=logbook.buildings;
            return logbook;
        };
        Trace a=run(scene_ray,0), b=run(f5_water_scene,1), m=run(m3_scene_ray,2);
        auto same=[&](const Trace& x){return a.queries==x.queries && a.kind==x.kind && a.id==x.id;};
        if(!same(b)||!same(m)||b.paints!=(b.kind==1)||b.materials!=(b.kind==2)||
           b.buildings!=(b.kind==2)||b.terrains!=(b.kind==3)){
            f5bad+=!same(b);
            m3bad+=!same(m);
            m3id+=a.kind!=m.kind || a.id!=m.id;
            m3rays+=a.queries.size()!=m.queries.size() ||
                    !std::equal(a.queries.begin(),a.queries.end()-5,m.queries.begin());
            m3result+=!std::equal(a.queries.end()-5,a.queries.end(),m.queries.end()-5);
            changedID+=a.kind!=b.kind || a.id!=b.id;
            bool rayMismatch=a.queries.size()!=b.queries.size();
            for(size_t k=0;k<std::min(a.queries.size(),b.queries.size());++k) {
                if(a.queries[k]!=b.queries[k] || (k<m.queries.size() && a.queries[k]!=m.queries[k])){
                    if(wrong<5) std::printf("mismatch i=%d index=%zu/%zu A=%08x F5=%08x M3=%08x kind=%d/%d/%d\n",i,k,a.queries.size(),a.queries[k],b.queries[k],k<m.queries.size()?m.queries[k]:0,a.kind,b.kind,m.kind);
                    if(k+5<a.queries.size() && a.queries[k]!=b.queries[k])rayMismatch=true;
                }
            }
            changedRay+=rayMismatch;++wrong;
        }
        ++winners[b.kind];
    }
    if(wrong){
        std::printf("N=%d F5 mismatch=%ld query=%ld kind/id=%ld M3 mismatch=%ld query=%ld kind/id=%ld Bounce=%ld\n",
                    N,f5bad,changedRay,changedID,m3bad,m3rays,m3id,m3result);
        return (!f5bad && wrong==m3bad)?5:1;
    }
    for(int w:winners) if(!w)return 2;
    std::printf("A/F5/M3: %d identical query traces, winning kind/ID and Bounce bits. sky/air/city/terrain=%d/%d/%d/%d; tie/invalid/shore fixtures=%d/%d/%d (may overlap). vehiclePaint=%ld/%ld/%ld material=%ld/%ld/%ld building_light=%ld/%ld/%ld (admission lane excluded)\n",
        N,winners[0],winners[1],winners[2],winners[3],equal,invalid,shore,paints[0],paints[1],paints[2],mats[0],mats[1],mats[2],lights[0],lights[1],lights[2]);
}
