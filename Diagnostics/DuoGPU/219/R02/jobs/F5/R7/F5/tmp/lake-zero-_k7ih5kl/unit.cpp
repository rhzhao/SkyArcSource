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
struct sampler {};
using std::floor;
float2 floor(float2 v){return {floorf(v.x),floorf(v.y)};}
float2 fract(float2 v){return v-floor(v);}
float level(float x){return x;}
template<class T,access A> struct texture2d {int id;float4 sample(sampler,float2,float)const;};
namespace raytracing { struct primitive_acceleration_structure { int id; }; }
}
using metal::float2; using metal::float3; using metal::float4;
using Tex = metal::texture2d<float,metal::access::sample>;
using AS = metal::raytracing::primitive_acceleration_structure;
using Samp = metal::sampler;
struct _mslBufferSizes {};
struct type_15 { int id; };
struct Surface { float3 p,n; float4 paint; };
using uint = unsigned;
struct Globals { float4 eye,origin,sun,optics,canopy_origin,climate; };
struct Bounce { float3 rgb; float weight; };
struct CityHit { float d; float3 face; float4 color; };
enum { PERIOD_PURPLE_SKY=1, PERIOD_STRONG_WAVES=16, PERIOD_LIT_WATER=2, PERIOD_COAST_SPRAY=4 };
float faceY, tintW;
float3 capturedNormal;
float alignment;
float2 marine_drift(const Globals& g) { return {g.eye.w,-g.eye.w}; }

std::vector<uint32_t> events;
int washCalls=0, faceMask=0;
float bedHeight, cityDistance, hitWeight;
int sceneCalls, cityCalls, misses;
void record(float x) { uint32_t bits; memcpy(&bits,&x,4); events.push_back(bits); }
void record(float2 x) { record(x.x); record(x.y); }
void record(float3 x) { record(x.x); record(x.y); record(x.z); }
float noise3_(float3 p, Tex tex, Samp) {
    record(2.f); record(p); record(float(tex.id));
    return metal::fract(cosf(p.x+1.53f*p.y+p.z)*43.1f);
}
float bed(float2 p, Tex tex) { record(3.f); record(p); record(float(tex.id)); return bedHeight; }
float3 sky_from(float3 p,float3 r,const Globals&,Tex,Samp,Tex) {
    record(4.f); record(p); record(r); return r*.2f+.43f;
}
Bounce scene_ray(float3 p,float3 r,float fp,float dist,bool water,const Globals&,Tex,Samp,Tex,Tex,
                 const type_15& v,AS a,AS b,const type_15& c,AS d,Tex,const _mslBufferSizes&) {
    record(5.f); record(p); record(r); record(fp); record(dist); record(float(water));
    record(float(v.id)); record(float(a.id)); record(float(b.id)); record(float(c.id)); record(float(d.id));
    ++sceneCalls;
    return {r*.23f+.41f,hitWeight};
}
float3 moon_water(float3 r,float nv,const Globals&,Tex,Samp,Tex) {
    record(6.f); record(r); record(nv); return r*.1f+nv*.43f;
}
CityHit city_ray(float3 p,float3 r,float limit,const Globals&,AS a,const type_15& b,const _mslBufferSizes&) {
    record(7.f); record(p); record(r); record(limit); record(float(a.id)); record(float(b.id));
    ++cityCalls; misses+=cityDistance>=limit;
    record(faceY); record(tintW);
    return {cityDistance,{.8f,faceY,-.1f},{0.f,0.f,0.f,tintW}};
}
float3 street_lux(float3 p,float3 n,const type_15& table,const _mslBufferSizes&) {
    record(8.f); record(p); record(n); record(float(table.id)); return n*.23f+.31f;
}
float3 room_light(float3 p,float3 n,float fp,bool a,bool b,bool c,Tex,Samp) {
    if(tintW==0.f) faceMask |= n.y<-.5f?1:n.y==-.5f?2:n.y<0.f?4:n.y<.5f?8:n.y==.5f?16:32;
    record(9.f); record(p); record(n); record(fp); record(float(a)); record(float(b)); record(float(c));
    return n*.16f+.24f;
}
float3 fog(float3 c,float3 p,const Globals&,Tex,Samp,Tex,Tex) {
    record(10.f); record(c); record(p); return c*.87f;
}
float4 tonemap(float3 c) { return {c.x,c.y,c.z,1.f}; }

// CPU only. One target group per translation unit. No Metal code path or switch.
#include <cassert>
constexpr bool lakeMode=true;
uint bits(float v){uint u;memcpy(&u,&v,4);return u;}
// Texture format and explicit LOD are properties checked by zero.py.
// This experiment is restricted to the bounded, finite fixture inputs.
bool canSkip(float x){return x==0.f;}
struct Sample {int target;uint u,v,level,value;
    bool operator==(const Sample& b)const{
        return target==b.target && u==b.u && v==b.v && level==b.level && value==b.value;
    }
};
struct Capture{
    float rapid=0,riff=0,white=0,product=0,initial=0,foam=0,burst=0,froth=0,spray=0,weight=0;
    bool falls=false;
    float2 pivot={};
    float3 normal={},ray={},surface={};
    float4 out={};
    std::vector<Sample> reads;
    std::vector<uint> other;
}obs;
int target;
template<class T,metal::access A> float4 metal::texture2d<T,A>::sample(sampler,float2 uv,float lod)const{
    assert(id==1 && lod==0 && std::isfinite(uv.x) && std::isfinite(uv.y));
    // Deterministic finite UNORM surrogate. Coordinates use the original noise() expression.
    uint j=(bits(uv.x)*2654435761u+bits(uv.y)*97u)>>24;
    float v=float(j)/255.f;
    obs.reads.push_back({target,bits(uv.x),bits(uv.y),bits(lod),bits(v)});
    return {v,0,0,1};
}
namespace test_hardware {
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::make2(3.0f) - (2.0f * v_22)))) + metal::make2(0.5f)) / metal::make2(256.0f), metal::level(0.0f));
    return _e20.x;
}
metal::float3 packet(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81f * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_23 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::make4(1.0f) + (0.44f * s_23));
    return metal::make3(metal::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - metal::make4(0.5f)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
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
metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0f;
    float _e7 = noise(v_33 + metal::make2(0.43f, 0.0f), noise_tex, repeat_samp);
    float _e12 = noise(v_33 - metal::make2(0.43f, 0.0f), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise(v_33 + metal::make2(0.0f, 0.43f), noise_tex, repeat_samp);
    float _e23 = noise(v_33 - metal::make2(0.0f, 0.43f), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::make2(x_5, y_7);
}
float water_light(
    float exposure_1
) {
    return metal::mix(0.18f, 1.0f, metal::smoothstep(0.045f, 0.83f, exposure_1));
}
float wash_phase(
    metal::float2 xz_4,
    float t_5,
    float lake,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e9 = noise(xz_4 * 0.038f, noise_tex, repeat_samp);
    float _e15 = noise(xz_4 * 0.115f, noise_tex, repeat_samp);
    return ((t_5 * metal::mix(0.294f, 0.412f, lake)) + (_e9 * 0.81f)) + (_e15 * 0.24f);
}
float shore_wash(
    metal::float2 xz_5,
    float depth_1,
    float dist_11,
    float lake_1,
    float grain,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    ++washCalls; ++washCalls; ++washCalls; ++washCalls; ++washCalls; float d_16 = metal::max(0.0f, depth_1) * metal::mix(1.0f, 1.85f, lake_1);
    float reach_9 = 1.0f - metal::smoothstep(1.5f, 7.6f, d_16);
    float fine_1 = 1.0f - metal::smoothstep(95.0f, 530.0f, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367f);
    float _e37 = g.eye.w;
    float _e40 = noise((xz_5 * 0.38f) + (metal::make2(0.21f, -0.32f) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21f * (_e40 - 0.5f))) + (0.08f * (grain - 0.5f))) - 0.5f);
    float head = 1.0f - metal::smoothstep(0.03f, 0.15f, lip_1);
    float back_1 = 1.0f - metal::smoothstep(0.09f, 0.36f, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise((xz_5 * 1.96f) + (metal::make2(0.56f, -0.64f) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33f, 0.68f, ((0.43f * _e40) + (0.32f * grain)) + (0.25f * _e76));
    float churn = ((1.0f - metal::smoothstep(0.2f, 1.75f, d_16)) * (0.09f + (0.4f * streak))) * (0.43f + (0.57f * _e40));
    float _e127 = sat(((churn + (reach_9 * metal::mix(0.25f * streak, (head * (0.18f + (0.88f * streak))) + ((back_1 * streak) * 0.48f), fine_1))) * (1.0f - metal::smoothstep(810.0f, 1960.0f, dist_11))) * metal::mix(1.0f, 0.92f, lake_1));
    return _e127;
}
bool period_has(
    uint bit,
    const Globals& g
) {
    float _e4 = g.canopy_origin.w;
    return (static_cast<uint>(_e4) & bit) != 0u;
}
bool no_direct_sun(
    const Globals& g
) {
    float _e3 = g.sun.w;
    return _e3 <= 0.0f;
}
bool sunset(
    const Globals& g
) {
    bool _e1 = period_has(PERIOD_PURPLE_SKY, g);
    return _e1;
}
bool at_night(
    const Globals& g
) {
    float _e3 = g.sun.w;
    bool _e6 = sunset(g);
    return (_e3 == 0.0f) && !(_e6);
}
bool afterglow(
    const Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}
float twilight(
    const Globals& g
) {
    float _e4 = g.climate.x;
    float _e5 = sat(_e4);
    float _e13 = g.sun.w;
    float _e19 = g.sun.w;
    bool _e23 = afterglow(g);
    return (((_e13 > 0.0f) && (_e19 < 0.5f)) || _e23) ? (1.0f - (0.78f * _e5)) : 0.0f;
}
metal::float3 sunColor(
    const Globals& g
) {
    bool _e0 = no_direct_sun(g);
    if (_e0) {
        return metal::make3(0.0f);
    }
    float _e14 = g.sun.w;
    bool _e20 = sunset(g);
    metal::float3 dry = _e20 ? metal::make3(1.08f, 0.465f, 0.216f) : metal::mix(metal::make3(1.0f, 0.592f, 0.303f), metal::make3(1.05f, 0.959f, 0.833f), _e14);
    float _e25 = g.climate.x;
    float _e33 = g.climate.x;
    float _e36 = sat(_e33 - 1.0f);
    return dry * ((1.0f - (0.105f * _e25)) - (0.16f * _e36));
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
    Bounce _e38 = scene_ray(p_21 + metal::make3(0.0f, 0.04f, 0.0f), r_4, dist_4 * 0.001f, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_4)));
}
namespace A {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); target=0;
        target=531; float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
namespace split {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524=0.f; if(true){ _e524=noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        target=531; float _e531=0.f; if(true){ _e531=noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547=0.f; if(true){ _e547=noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); } target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
namespace on {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524=0.f; if(!canSkip(rapid)){ _e524=noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        target=531; float _e531=0.f; if(!canSkip(rapid)){ _e531=noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547=0.f; if(!canSkip(rapid)){ _e547=noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); } target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
}
namespace test_daylight {
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::make2(3.0f) - (2.0f * v_22)))) + metal::make2(0.5f)) / metal::make2(256.0f), metal::level(0.0f));
    return _e20.x;
}
metal::float3 packet(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81f * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_23 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::make4(1.0f) + (0.44f * s_23));
    return metal::make3(metal::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - metal::make4(0.5f)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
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
metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0f;
    float _e7 = noise(v_33 + metal::make2(0.43f, 0.0f), noise_tex, repeat_samp);
    float _e12 = noise(v_33 - metal::make2(0.43f, 0.0f), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise(v_33 + metal::make2(0.0f, 0.43f), noise_tex, repeat_samp);
    float _e23 = noise(v_33 - metal::make2(0.0f, 0.43f), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::make2(x_5, y_7);
}
float water_light(
    float exposure_1
) {
    return metal::mix(0.18f, 1.0f, metal::smoothstep(0.045f, 0.83f, exposure_1));
}
float wash_phase(
    metal::float2 xz_4,
    float t_5,
    float lake,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e9 = noise(xz_4 * 0.038f, noise_tex, repeat_samp);
    float _e15 = noise(xz_4 * 0.115f, noise_tex, repeat_samp);
    return ((t_5 * metal::mix(0.294f, 0.412f, lake)) + (_e9 * 0.81f)) + (_e15 * 0.24f);
}
float shore_wash(
    metal::float2 xz_5,
    float depth_1,
    float dist_11,
    float lake_1,
    float grain,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    ++washCalls; ++washCalls; ++washCalls; ++washCalls; float d_16 = metal::max(0.0f, depth_1) * metal::mix(1.0f, 1.85f, lake_1);
    float reach_9 = 1.0f - metal::smoothstep(1.5f, 7.6f, d_16);
    float fine_1 = 1.0f - metal::smoothstep(95.0f, 530.0f, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367f);
    float _e37 = g.eye.w;
    float _e40 = noise((xz_5 * 0.38f) + (metal::make2(0.21f, -0.32f) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21f * (_e40 - 0.5f))) + (0.08f * (grain - 0.5f))) - 0.5f);
    float head = 1.0f - metal::smoothstep(0.03f, 0.15f, lip_1);
    float back_1 = 1.0f - metal::smoothstep(0.09f, 0.36f, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise((xz_5 * 1.96f) + (metal::make2(0.56f, -0.64f) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33f, 0.68f, ((0.43f * _e40) + (0.32f * grain)) + (0.25f * _e76));
    float churn = ((1.0f - metal::smoothstep(0.2f, 1.75f, d_16)) * (0.09f + (0.4f * streak))) * (0.43f + (0.57f * _e40));
    float _e127 = sat(((churn + (reach_9 * metal::mix(0.25f * streak, (head * (0.18f + (0.88f * streak))) + ((back_1 * streak) * 0.48f), fine_1))) * (1.0f - metal::smoothstep(810.0f, 1960.0f, dist_11))) * metal::mix(1.0f, 0.92f, lake_1));
    return _e127;
}
bool period_has(
    uint bit,
    const Globals& g
) {
    return false;
}
bool no_direct_sun(
    const Globals& g
) {
    return false;
}
bool sunset(
    const Globals& g
) {
    bool _e1 = period_has(PERIOD_PURPLE_SKY, g);
    return _e1;
}
bool at_night(
    const Globals& g
) {
    return false;
}
bool afterglow(
    const Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}
float twilight(
    const Globals& g
) {
    float _e4 = g.climate.x;
    float _e5 = sat(_e4);
    float _e13 = g.sun.w;
    float _e19 = g.sun.w;
    bool _e23 = afterglow(g);
    return (((_e13 > 0.0f) && (_e19 < 0.5f)) || _e23) ? (1.0f - (0.78f * _e5)) : 0.0f;
}
metal::float3 sunColor(
    const Globals& g
) {
    bool _e0 = no_direct_sun(g);
    if (_e0) {
        return metal::make3(0.0f);
    }
    float _e14 = g.sun.w;
    bool _e20 = sunset(g);
    metal::float3 dry = _e20 ? metal::make3(1.08f, 0.465f, 0.216f) : metal::mix(metal::make3(1.0f, 0.592f, 0.303f), metal::make3(1.05f, 0.959f, 0.833f), _e14);
    float _e25 = g.climate.x;
    float _e33 = g.climate.x;
    float _e36 = sat(_e33 - 1.0f);
    return dry * ((1.0f - (0.105f * _e25)) - (0.16f * _e36));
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
    Bounce _e38 = scene_ray(p_21 + metal::make3(0.0f, 0.04f, 0.0f), r_4, dist_4 * 0.001f, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_4)));
}
namespace A {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); target=0;
        target=531; float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
namespace split {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524=0.f; if(true){ _e524=noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        target=531; float _e531=0.f; if(true){ _e531=noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547=0.f; if(true){ _e547=noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); } target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
namespace on {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524=0.f; if(!canSkip(rapid)){ _e524=noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        target=531; float _e531=0.f; if(!canSkip(rapid)){ _e531=noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547=0.f; if(!canSkip(rapid)){ _e547=noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); } target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
}
namespace test_clear_dusk {
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::make2(3.0f) - (2.0f * v_22)))) + metal::make2(0.5f)) / metal::make2(256.0f), metal::level(0.0f));
    return _e20.x;
}
metal::float3 packet(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81f * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_23 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::make4(1.0f) + (0.44f * s_23));
    return metal::make3(metal::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - metal::make4(0.5f)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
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
metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0f;
    float _e7 = noise(v_33 + metal::make2(0.43f, 0.0f), noise_tex, repeat_samp);
    float _e12 = noise(v_33 - metal::make2(0.43f, 0.0f), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise(v_33 + metal::make2(0.0f, 0.43f), noise_tex, repeat_samp);
    float _e23 = noise(v_33 - metal::make2(0.0f, 0.43f), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::make2(x_5, y_7);
}
float water_light(
    float exposure_1
) {
    return metal::mix(0.18f, 1.0f, metal::smoothstep(0.045f, 0.83f, exposure_1));
}
float wash_phase(
    metal::float2 xz_4,
    float t_5,
    float lake,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e9 = noise(xz_4 * 0.038f, noise_tex, repeat_samp);
    float _e15 = noise(xz_4 * 0.115f, noise_tex, repeat_samp);
    return ((t_5 * metal::mix(0.294f, 0.412f, lake)) + (_e9 * 0.81f)) + (_e15 * 0.24f);
}
float shore_wash(
    metal::float2 xz_5,
    float depth_1,
    float dist_11,
    float lake_1,
    float grain,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    ++washCalls; ++washCalls; ++washCalls; float d_16 = metal::max(0.0f, depth_1) * metal::mix(1.0f, 1.85f, lake_1);
    float reach_9 = 1.0f - metal::smoothstep(1.5f, 7.6f, d_16);
    float fine_1 = 1.0f - metal::smoothstep(95.0f, 530.0f, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367f);
    float _e37 = g.eye.w;
    float _e40 = noise((xz_5 * 0.38f) + (metal::make2(0.21f, -0.32f) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21f * (_e40 - 0.5f))) + (0.08f * (grain - 0.5f))) - 0.5f);
    float head = 1.0f - metal::smoothstep(0.03f, 0.15f, lip_1);
    float back_1 = 1.0f - metal::smoothstep(0.09f, 0.36f, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise((xz_5 * 1.96f) + (metal::make2(0.56f, -0.64f) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33f, 0.68f, ((0.43f * _e40) + (0.32f * grain)) + (0.25f * _e76));
    float churn = ((1.0f - metal::smoothstep(0.2f, 1.75f, d_16)) * (0.09f + (0.4f * streak))) * (0.43f + (0.57f * _e40));
    float _e127 = sat(((churn + (reach_9 * metal::mix(0.25f * streak, (head * (0.18f + (0.88f * streak))) + ((back_1 * streak) * 0.48f), fine_1))) * (1.0f - metal::smoothstep(810.0f, 1960.0f, dist_11))) * metal::mix(1.0f, 0.92f, lake_1));
    return _e127;
}
bool period_has(
    uint bit,
    const Globals& g
) {
    return false;
}
bool no_direct_sun(
    const Globals& g
) {
    return false;
}
bool sunset(
    const Globals& g
) {
    bool _e1 = period_has(PERIOD_PURPLE_SKY, g);
    return _e1;
}
bool at_night(
    const Globals& g
) {
    return false;
}
bool afterglow(
    const Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}
float twilight(
    const Globals& g
) {
    float _e4 = 0.0f;
    float _e5 = sat(_e4);
    float _e13 = 0.24f;
    float _e19 = 0.24f;
    bool _e23 = afterglow(g);
    return (((_e13 > 0.0f) && (_e19 < 0.5f)) || _e23) ? (1.0f - (0.78f * _e5)) : 0.0f;
}
metal::float3 sunColor(
    const Globals& g
) {
    bool _e0 = no_direct_sun(g);
    if (_e0) {
        return metal::make3(0.0f);
    }
    float _e14 = 0.24f;
    bool _e20 = sunset(g);
    metal::float3 dry = _e20 ? metal::make3(1.08f, 0.465f, 0.216f) : metal::mix(metal::make3(1.0f, 0.592f, 0.303f), metal::make3(1.05f, 0.959f, 0.833f), _e14);
    float _e25 = 0.0f;
    float _e33 = 0.0f;
    float _e36 = sat(_e33 - 1.0f);
    return dry * ((1.0f - (0.105f * _e25)) - (0.16f * _e36));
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
    Bounce _e38 = scene_ray(p_21 + metal::make3(0.0f, 0.04f, 0.0f), r_4, dist_4 * 0.001f, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_4)));
}
namespace A {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); target=0;
        target=531; float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
namespace split {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524=0.f; if(true){ _e524=noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        target=531; float _e531=0.f; if(true){ _e531=noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547=0.f; if(true){ _e547=noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); } target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
namespace on {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524=0.f; if(!canSkip(rapid)){ _e524=noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        target=531; float _e531=0.f; if(!canSkip(rapid)){ _e531=noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547=0.f; if(!canSkip(rapid)){ _e547=noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); } target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
}
namespace test_nocturnal {
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::make2(3.0f) - (2.0f * v_22)))) + metal::make2(0.5f)) / metal::make2(256.0f), metal::level(0.0f));
    return _e20.x;
}
metal::float3 packet(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81f * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_23 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::make4(1.0f) + (0.44f * s_23));
    return metal::make3(metal::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - metal::make4(0.5f)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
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
metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0f;
    float _e7 = noise(v_33 + metal::make2(0.43f, 0.0f), noise_tex, repeat_samp);
    float _e12 = noise(v_33 - metal::make2(0.43f, 0.0f), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise(v_33 + metal::make2(0.0f, 0.43f), noise_tex, repeat_samp);
    float _e23 = noise(v_33 - metal::make2(0.0f, 0.43f), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::make2(x_5, y_7);
}
float water_light(
    float exposure_1
) {
    return metal::mix(0.18f, 1.0f, metal::smoothstep(0.045f, 0.83f, exposure_1));
}
float wash_phase(
    metal::float2 xz_4,
    float t_5,
    float lake,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e9 = noise(xz_4 * 0.038f, noise_tex, repeat_samp);
    float _e15 = noise(xz_4 * 0.115f, noise_tex, repeat_samp);
    return ((t_5 * metal::mix(0.294f, 0.412f, lake)) + (_e9 * 0.81f)) + (_e15 * 0.24f);
}
float shore_wash(
    metal::float2 xz_5,
    float depth_1,
    float dist_11,
    float lake_1,
    float grain,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    ++washCalls; ++washCalls; float d_16 = metal::max(0.0f, depth_1) * metal::mix(1.0f, 1.85f, lake_1);
    float reach_9 = 1.0f - metal::smoothstep(1.5f, 7.6f, d_16);
    float fine_1 = 1.0f - metal::smoothstep(95.0f, 530.0f, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367f);
    float _e37 = g.eye.w;
    float _e40 = noise((xz_5 * 0.38f) + (metal::make2(0.21f, -0.32f) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21f * (_e40 - 0.5f))) + (0.08f * (grain - 0.5f))) - 0.5f);
    float head = 1.0f - metal::smoothstep(0.03f, 0.15f, lip_1);
    float back_1 = 1.0f - metal::smoothstep(0.09f, 0.36f, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise((xz_5 * 1.96f) + (metal::make2(0.56f, -0.64f) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33f, 0.68f, ((0.43f * _e40) + (0.32f * grain)) + (0.25f * _e76));
    float churn = ((1.0f - metal::smoothstep(0.2f, 1.75f, d_16)) * (0.09f + (0.4f * streak))) * (0.43f + (0.57f * _e40));
    float _e127 = sat(((churn + (reach_9 * metal::mix(0.25f * streak, (head * (0.18f + (0.88f * streak))) + ((back_1 * streak) * 0.48f), fine_1))) * (1.0f - metal::smoothstep(810.0f, 1960.0f, dist_11))) * metal::mix(1.0f, 0.92f, lake_1));
    return _e127;
}
bool period_has(
    uint bit,
    const Globals& g
) {
    return false;
}
bool no_direct_sun(
    const Globals& g
) {
    float _e3 = g.sun.w;
    return _e3 <= 0.0f;
}
bool sunset(
    const Globals& g
) {
    bool _e1 = period_has(PERIOD_PURPLE_SKY, g);
    return _e1;
}
bool at_night(
    const Globals& g
) {
    return true;
}
bool afterglow(
    const Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}
float twilight(
    const Globals& g
) {
    float _e4 = g.climate.x;
    float _e5 = sat(_e4);
    float _e13 = g.sun.w;
    float _e19 = g.sun.w;
    bool _e23 = afterglow(g);
    return (((_e13 > 0.0f) && (_e19 < 0.5f)) || _e23) ? (1.0f - (0.78f * _e5)) : 0.0f;
}
metal::float3 sunColor(
    const Globals& g
) {
    bool _e0 = no_direct_sun(g);
    if (_e0) {
        return metal::make3(0.0f);
    }
    float _e14 = g.sun.w;
    bool _e20 = sunset(g);
    metal::float3 dry = _e20 ? metal::make3(1.08f, 0.465f, 0.216f) : metal::mix(metal::make3(1.0f, 0.592f, 0.303f), metal::make3(1.05f, 0.959f, 0.833f), _e14);
    float _e25 = g.climate.x;
    float _e33 = g.climate.x;
    float _e36 = sat(_e33 - 1.0f);
    return dry * ((1.0f - (0.105f * _e25)) - (0.16f * _e36));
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
    Bounce _e38 = scene_ray(p_21 + metal::make3(0.0f, 0.04f, 0.0f), r_4, dist_4 * 0.001f, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_4)));
}
namespace A {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); target=0;
        target=531; float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
namespace split {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524=0.f; if(true){ _e524=noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        target=531; float _e531=0.f; if(true){ _e531=noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547=0.f; if(true){ _e547=noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); } target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
namespace on {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524=0.f; if(!canSkip(rapid)){ _e524=noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        target=531; float _e531=0.f; if(!canSkip(rapid)){ _e531=noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547=0.f; if(!canSkip(rapid)){ _e547=noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); } target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
}
namespace test_night {
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::make2(3.0f) - (2.0f * v_22)))) + metal::make2(0.5f)) / metal::make2(256.0f), metal::level(0.0f));
    return _e20.x;
}
metal::float3 packet(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81f * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_23 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::make4(1.0f) + (0.44f * s_23));
    return metal::make3(metal::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - metal::make4(0.5f)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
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
metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0f;
    float _e7 = noise(v_33 + metal::make2(0.43f, 0.0f), noise_tex, repeat_samp);
    float _e12 = noise(v_33 - metal::make2(0.43f, 0.0f), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise(v_33 + metal::make2(0.0f, 0.43f), noise_tex, repeat_samp);
    float _e23 = noise(v_33 - metal::make2(0.0f, 0.43f), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::make2(x_5, y_7);
}
float water_light(
    float exposure_1
) {
    return metal::mix(0.18f, 1.0f, metal::smoothstep(0.045f, 0.83f, exposure_1));
}
float wash_phase(
    metal::float2 xz_4,
    float t_5,
    float lake,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e9 = noise(xz_4 * 0.038f, noise_tex, repeat_samp);
    float _e15 = noise(xz_4 * 0.115f, noise_tex, repeat_samp);
    return ((t_5 * metal::mix(0.294f, 0.412f, lake)) + (_e9 * 0.81f)) + (_e15 * 0.24f);
}
float shore_wash(
    metal::float2 xz_5,
    float depth_1,
    float dist_11,
    float lake_1,
    float grain,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    ++washCalls; float d_16 = metal::max(0.0f, depth_1) * metal::mix(1.0f, 1.85f, lake_1);
    float reach_9 = 1.0f - metal::smoothstep(1.5f, 7.6f, d_16);
    float fine_1 = 1.0f - metal::smoothstep(95.0f, 530.0f, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367f);
    float _e37 = g.eye.w;
    float _e40 = noise((xz_5 * 0.38f) + (metal::make2(0.21f, -0.32f) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21f * (_e40 - 0.5f))) + (0.08f * (grain - 0.5f))) - 0.5f);
    float head = 1.0f - metal::smoothstep(0.03f, 0.15f, lip_1);
    float back_1 = 1.0f - metal::smoothstep(0.09f, 0.36f, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise((xz_5 * 1.96f) + (metal::make2(0.56f, -0.64f) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33f, 0.68f, ((0.43f * _e40) + (0.32f * grain)) + (0.25f * _e76));
    float churn = ((1.0f - metal::smoothstep(0.2f, 1.75f, d_16)) * (0.09f + (0.4f * streak))) * (0.43f + (0.57f * _e40));
    float _e127 = sat(((churn + (reach_9 * metal::mix(0.25f * streak, (head * (0.18f + (0.88f * streak))) + ((back_1 * streak) * 0.48f), fine_1))) * (1.0f - metal::smoothstep(810.0f, 1960.0f, dist_11))) * metal::mix(1.0f, 0.92f, lake_1));
    return _e127;
}
bool period_has(
    uint bit,
    const Globals& g
) {
    float _e4 = g.canopy_origin.w;
    return (static_cast<uint>(_e4) & bit) != 0u;
}
bool no_direct_sun(
    const Globals& g
) {
    float _e3 = g.sun.w;
    return _e3 <= 0.0f;
}
bool sunset(
    const Globals& g
) {
    bool _e1 = period_has(PERIOD_PURPLE_SKY, g);
    return _e1;
}
bool at_night(
) {
    return true;
}
bool afterglow(
    const Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}
float twilight(
    const Globals& g
) {
    float _e4 = g.climate.x;
    float _e5 = sat(_e4);
    float _e13 = g.sun.w;
    float _e19 = g.sun.w;
    bool _e23 = afterglow(g);
    return (((_e13 > 0.0f) && (_e19 < 0.5f)) || _e23) ? (1.0f - (0.78f * _e5)) : 0.0f;
}
metal::float3 sunColor(
    const Globals& g
) {
    bool _e0 = no_direct_sun(g);
    if (_e0) {
        return metal::make3(0.0f);
    }
    float _e14 = g.sun.w;
    bool _e20 = sunset(g);
    metal::float3 dry = _e20 ? metal::make3(1.08f, 0.465f, 0.216f) : metal::mix(metal::make3(1.0f, 0.592f, 0.303f), metal::make3(1.05f, 0.959f, 0.833f), _e14);
    float _e25 = g.climate.x;
    float _e33 = g.climate.x;
    float _e36 = sat(_e33 - 1.0f);
    return dry * ((1.0f - (0.105f * _e25)) - (0.16f * _e36));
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
    Bounce _e38 = scene_ray(p_21 + metal::make3(0.0f, 0.04f, 0.0f), r_4, dist_4 * 0.001f, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_4)));
}
namespace A {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); target=0;
        target=531; float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
namespace split {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524=0.f; if(true){ _e524=noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        target=531; float _e531=0.f; if(true){ _e531=noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547=0.f; if(true){ _e547=noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); } target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
namespace on {
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};

        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y); obs.rapid=rapid;
        metal::float2 current = (metal::make2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::make2(-0.31f, 0.24f) * _e329)) / metal::make2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::make2(0.27f, -0.11f) * _e347)) / metal::make2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::make3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n); capturedNormal = water_n; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::make3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::make2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        target=524; float _e524=0.f; if(!canSkip(rapid)){ _e524=noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        target=531; float _e531=0.f; if(!canSkip(rapid)){ _e531=noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp); } target=0;
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        target=547; float _e547=0.f; if(!canSkip(rapid)){ _e547=noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp); } target=0;
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547)); obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4))))); obs.initial=foam_1;
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::make3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::make2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::make2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1; obs.foam=foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853); obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f))); obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface; obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
}
}

bool diff(float a,float b){assert(std::isfinite(a)&&std::isfinite(b));return bits(a)!=bits(b);}
bool diff(float3 a,float3 b){return diff(a.x,b.x)||diff(a.y,b.y)||diff(a.z,b.z);}
struct Delta{
    int texture=0,dead=0,active=0,gate=0,riff=0,term=0,foam=0,normal=0,ray=0,surface=0,other=0,out=0,any=0;
    void add(const Capture& a,const Capture& b,bool skip){
        auto inputs=a.reads;
        if(skip)inputs.erase(std::remove_if(inputs.begin(),inputs.end(),[](Sample x){return x.target!=0;}),inputs.end());
        bool u=inputs!=b.reads;
        bool temp=diff(a.white,b.white)||diff(a.spray,b.spray);
        bool g=diff(a.rapid,b.rapid)||diff(a.froth,b.froth)||diff(a.burst,b.burst);
        bool r=diff(a.riff,b.riff);
        bool t=diff(a.product,b.product)||diff(a.weight,b.weight);
        bool f=diff(a.initial,b.initial)||diff(a.foam,b.foam);
        bool n=diff(a.normal,b.normal),q=diff(a.ray,b.ray),s=diff(a.surface,b.surface);
        bool o=diff(a.out.xyz,b.out.xyz)||diff(a.out.w,b.out.w),e=a.other!=b.other;
        texture+=u;dead+=skip&&temp;active+=!skip&&temp;gate+=g;riff+=r;term+=t;foam+=f;
        normal+=n;ray+=q;surface+=s;other+=e;out+=o;
        any+=u||(!skip&&temp)||g||r||t||f||n||q||s||e||o;
    }
    void print(const char* mode)const{
        std::printf(" %s liveAny=%d retainedSamples=%d deadWhiteOrSpray=%d activeWhiteOrSpray=%d gate=%d riffles=%d weighted=%d foam=%d normal=%d ray=%d surface=%d otherEvents=%d output=%d\n",
          mode,any,texture,dead,active,gate,riff,term,foam,normal,ray,surface,other,out);
    }
};
template <typename Fn>void run(const char* lib,int slot,Fn a,Fn split,Fn on){
    std::mt19937 rng(219);
    auto unit=[&](){return (rng()>>8)*(1.f/16777216.f);};
    float x[]={-0.f,0.f,-.1f,.29f,.999f,1.f,.85f,.41f};
    float y[]={0,.06f,nextafterf(.06f,0),nextafterf(.06f,1),.42f,1.5f,3.f,.8f};
    float w[]={.5f,nextafterf(.5f,1),1.f,1.01f,nextafterf(1.01f,2),1.16f,1.8f,.3f};
    float2 pivots[]={{3276,-4989},{9048,-4722},{5071,-7345},{5637,-4207}};
    Delta control,experiment;
    int skips=0,reads[3]={},rp=0,rn=0,tiny=0,inside=0,mask=0,threshold=0,nonzeroGate=0;
    washCalls=0;
    for(int i=0;i<8192;i++){
        int k=(i/512)%4,period=slot==0?(i/256)%4:slot==1?0:slot==2?1:3;
        float2 xz=pivots[k]+float2{unit()*10,unit()*8};
        if(i>=4096)xz={unit()*49000-24500,unit()*49000-24500};
        float3 p={xz.x,i%2==0?738.f:unit()*400,xz.y};
        float d=i%3?300:1960;
        float4 paint={x[i%8],y[(i/8)%8],unit()*6,w[(i/64)%8]};
        threshold+=paint.y==.06f;
        Surface surface={{3,-.5f*d,2},{0,1,0},paint};
        Globals g={};g.eye={10,30,8,unit()*10000};g.optics.x=1;
        g.sun={.5f,.22f,-.8f,period==0?1.f:period==1?.24f:0.f};
        g.canopy_origin.w=period==2?23.f:0;
        bedHeight=p.y-(i%2?.15f:6.f);hitWeight=unit();
        auto execute=[&](Fn call,int index){
            obs=Capture{};events.clear();target=0;
            obs.out=call(surface,p,d,.4f,.8f,.75f,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},
                     type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
            obs.other=events;
            for(auto z:obs.reads)reads[index]+=z.target!=0;
            return obs;
        };
        Capture ref=execute(a,0),base=execute(split,1),trial=execute(on,2);
        assert(ref.falls==(paint.w>.5f));
        if(ref.falls && i<4096){
            assert(ref.pivot.x==pivots[k].x && ref.pivot.y==pivots[k].y);
            mask|=1<<k;
        }
        if(ref.falls && ref.burst<=.01f)assert(ref.froth==0);
        rp+=bits(ref.rapid)==0;rn+=bits(ref.rapid)==0x80000000u;
        float gate=lakeMode?ref.rapid:ref.froth;
        inside+=ref.falls;nonzeroGate+=gate!=0;
        tiny+=gate!=0 && std::abs(gate)<1e-5f;
        bool skip=(lakeMode||ref.falls)&&canSkip(gate);
        skips+=skip;
        if(skip && !experiment.dead && (diff(ref.white,trial.white)||diff(ref.spray,trial.spray))){
            std::printf("first unused change i=%d gate=%08x original=%08x placeholder=%08x weighted=%08x/%08x\n",
               i,bits(gate),bits(lakeMode?ref.white:ref.spray),bits(lakeMode?trial.white:trial.spray),
               bits(lakeMode?ref.product:ref.weight),bits(lakeMode?trial.product:trial.weight));
        }
        if(!experiment.out && (diff(ref.out.xyz,trial.out.xyz)||diff(ref.out.w,trial.out.w))){
            for(int j=0;j<4;++j)if(diff(ref.out[j],trial.out[j])){
                std::printf("first output change i=%d lane=%d gate=%08x skip=%d A=%08x split=%08x on=%08x\n",
                            i,j,bits(gate),int(skip),bits(ref.out[j]),bits(base.out[j]),bits(trial.out[j]));
                break;
            }
        }
        control.add(ref,base,false);experiment.add(ref,trial,skip);
    }
    #ifndef __FAST_MATH__
    assert(rp && rn);
#endif
    assert(skips && nonzeroGate && threshold && mask==15 && (slot!=0||washCalls));
    assert(reads[0]==(lakeMode?8192*3:inside) && reads[1]==reads[0]);
    std::printf("%s N=8192 rapid(+0/-0)=%d/%d y=.06=%d falls=%d pivots=%d washCallsAll=%d tinyNonzero=%d skip=%d targetReads=%d/%d/%d\n",
        lib,rp,rn,threshold,inside,mask,washCalls,tiny,skips,reads[0],reads[1],reads[2]);
    control.print("split");experiment.print("on");
    #ifndef __FAST_MATH__
    assert(reads[2]==reads[0]-(lakeMode?3:1)*skips && !control.any && !control.dead && experiment.dead);
#else
    std::printf(" fast-math stress only: splitDelta=%d readCountDelta=%d signedZeroNotGuaranteed=1\n",
                control.any,reads[2]-reads[0]+(lakeMode?3:1)*skips);
#endif
    if(experiment.any || experiment.dead)
        std::printf(" HOLD %s: original intermediate or live bit pattern changed\n",lib);
}
int main(){
#ifndef __FAST_MATH__
    assert(canSkip(+0.f)&&canSkip(-0.f)&&!canSkip(nextafterf(0,1))&&!canSkip(-1.e-9f));
    assert(!canSkip(NAN)&&!canSkip(INFINITY));
    volatile float z=0.f,bad=-1.f,inf=INFINITY;
    assert(bits(z*bad)!=bits(z*0.f) && std::isnan(z*inf));
    std::printf("IEEE CPU only: +/-0, adjacent nonzero and NaN gate. Negative and infinite operands are counterexamples.\n");
#else
    std::printf("CPU fast-math finite samples only. No IEEE signed-zero or nonfinite assertions. Not Metal.\n");
#endif
    run("hardware",0,test_hardware::A::landscape,test_hardware::split::landscape,test_hardware::on::landscape);
run("daylight",1,test_daylight::A::landscape,test_daylight::split::landscape,test_daylight::on::landscape);
run("clear_dusk",2,test_clear_dusk::A::landscape,test_clear_dusk::split::landscape,test_clear_dusk::on::landscape);
run("nocturnal",3,test_nocturnal::A::landscape,test_nocturnal::split::landscape,test_nocturnal::on::landscape);
run("night",4,test_night::A::landscape,test_night::split::landscape,test_night::on::landscape);

}
