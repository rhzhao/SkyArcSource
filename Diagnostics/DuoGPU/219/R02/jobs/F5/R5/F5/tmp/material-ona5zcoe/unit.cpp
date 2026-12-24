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
float noise(float2 p, Tex tex, Samp) {
    record(1.f); record(p); record(float(tex.id));
    return metal::fract(sinf(p.x+1.53f*p.y)*157.7f);
}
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

namespace test_hardware {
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
bool dispatch(const Globals& g) { return at_night(g); }
namespace a {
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
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::make2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::make2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::make3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(a_8.y));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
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
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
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
        float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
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
        float _e772 = foam_1;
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
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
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
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
namespace s {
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
inline metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::make2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::make2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::make3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(wallY));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
inline metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, paint.y);
        metal::float2 current = (metal::make2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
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
        metal::float3 incoming_1 = metal::normalize(localPosition - _e415.xyz);
        metal::float3 water_n = metal::normalize(((normalIn.y >= 0.0f) ? normalIn : -(normalIn)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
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
        float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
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
        float exposure_4 = noSun ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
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
        float _e772 = foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        return f5_river(a_8.y, p_42, light_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);

        return f5_lake(s_22.p, s_22.n, s_22.paint, p_72, dist_16, footprint_1, light_5, vis_3, _e90, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
namespace b {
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
inline metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
    float broad = noise((p_42.xz * 0.092f) + metal::make2(g.eye.w * 0.094f, -(g.eye.w) * 0.15f), noise_tex, repeat_samp);
    float fine = noise((rotate(p_42.xz, 0.63f) * 0.413f) - metal::make2(g.eye.w * 0.28f, 0.0f), noise_tex, repeat_samp);
    metal::float3 ripple = metal::normalize(metal::make3((broad - 0.5f) * 0.285f, 1.0f, (fine - 0.5f) * 0.153f));
    metal::float3 offset = (p_42 - g.origin.xyz) - g.eye.xyz;
    metal::float3 view = metal::normalize(offset);
    // Finish the two noise samples and incidence before entering scene_ray.
    float tintGain = (0.72f + (0.43f * broad)) + (0.19f * fine);
    float fresnel = 0.041f + (0.122f * metal::pow(1.0f - sat(metal::dot(-(view), ripple)), 3.0f));
    float wall = metal::smoothstep(0.76f, 1.0f, metal::abs(wallY));
    metal::float3 reflected = water_radiance(p_42, metal::reflect(view, ripple), metal::length(offset), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 river = litWater ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
    float sunGain = water_light(light_1);
    float exposure = no_direct_sun(g) ? 1.0f : (litWater ? sunGain : 1.0f);
    metal::float3 body = (river * tintGain) * metal::mix(0.23f, 1.0f, light_1);
    return (body + ((reflected * (fresnel + (litWater ? 0.107f : 0.0f))) * exposure)) * (1.0f - (0.46f * wall));
}
inline metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    // The caller computes footprint before the material branch, including mirror views.
    metal::float3 p = p_72;
    float dist = dist_16;
    metal::float3 wave = packet(p.xz, g.eye.w, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));

    // Two bounded time phases, also used below for the breaking wave texture.
    float flow = sat(paint.x);
    float rapid = flow * metal::smoothstep(0.06f, 0.42f, paint.y);
    metal::float2 current = (metal::make2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4f + (5.8f * rapid))) * flow;
    float phase = metal::fract(g.eye.w * 0.24f);
    metal::float2 advect = (current * (phase - 0.5f)) * 4.16667f;
    metal::float2 alternate = (current * (metal::fract(phase + 0.5f) - 0.5f)) * 4.16667f;
    float weight = metal::abs((phase * 2.0f) - 1.0f);
    float nearFlow = noise((p.xz - advect) * 0.115f, noise_tex, repeat_samp);
    float farFlow = noise((p.xz - alternate) * 0.115f, noise_tex, repeat_samp);
    float stream = metal::mix(nearFlow, farFlow, weight);
    metal::float2 longSlope = gradient((p.xz + (metal::make2(-0.31f, 0.24f) * g.eye.w)) / metal::make2(298.0f), noise_tex, repeat_samp);
    metal::float2 shortSlope = gradient((rotate(p.xz, 1.6f) + (metal::make2(0.27f, -0.11f) * g.eye.w)) / metal::make2(95.0f), noise_tex, repeat_samp);
    metal::float2 micro = (longSlope * 0.14f) + (shortSlope * 0.052f);
    metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, flow)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist));
    bool strong = period_has(PERIOD_STRONG_WAVES, g);
    float wind = strong ? metal::mix(1.62f, 1.0f, flow) : 1.0f;
    float jitter = strong ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist)))) : 1.0f;
    metal::float3 slopes = ((metal::make3(-(wave.y), 0.0f, -(wave.z)) * metal::mix(0.42f, 0.85f, flow)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
    metal::float3 incoming = metal::normalize(localPosition - g.eye.xyz);
    metal::float3 facing = (normalIn.y >= 0.0f) ? normalIn : -(normalIn);
    metal::float3 normal = metal::normalize(facing + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
    metal::float3 mirror_ray = metal::reflect(incoming, normal); capturedNormal = normal; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));

    // Bed return and absorption. Only the bottom inherits the sediment tint.
    float depth = metal::max(0.0f, p.y - bed(p.xz, height_tex));
    float nv = sat(metal::dot(-(incoming), normal));
    float optical = depth * (1.0f + metal::rsqrt(0.44f + ((0.56f * nv) * nv)));
    float sediment = metal::smoothstep(0.02f, 0.45f, flow);
    metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
    metal::float3 bottom = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
    metal::float3 scatter = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
    metal::float3 fill = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), twilight(g));
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 floorColor = metal::mix(scatter, bottom, transmission) * (litWater ? metal::make3(0.7f, 0.34f, 0.62f) : fill);

    float crestNoise = noise((p.xz * 0.087f) + (0.08f * metal::make2(wave.y, wave.z)), noise_tex, repeat_samp);
    float braid = metal::mix(crestNoise, stream, flow);
    float start = noise((p.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
    float end = noise((p.xz - alternate) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
    float riffles = (rapid * metal::mix(start, end, weight)) * metal::smoothstep(0.38f, 0.74f, braid);
    float flecks = noise((p.xz * 0.54f) + metal::make2(wave.x), noise_tex, repeat_samp);
    float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * flecks));
    float shallowFoam = ((1.0f - metal::smoothstep(0.16f, 0.91f, depth)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((wave.x * 4.0f) + g.eye.w)));
    float rapidFoam = (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth))));
    float foam = metal::max(shallowFoam, rapidFoam);
    float fresnel = (0.046f + (0.83f * metal::pow(1.0f - nv, 4.0f))) * (1.0f - (0.58f * rapid));
    bool coast = period_has(PERIOD_COAST_SPRAY, g);
    if (((coast && (flow < 0.95f)) && (depth < 4.2f)) && (dist < 1960.0f)) {
        float wash = shore_wash(p.xz, depth, dist, 1.0f, braid, g, noise_tex, repeat_samp);
        foam = metal::max(foam, wash * (1.0f - flow));
    }

    // Resolve scalar weights before tracing. Preserve the Apple 218 shadow curve.
    float direct = light_5 * vis_3;
    float clipped = sat(direct);
    float sunGain = water_light(direct);
    float exposure = noSun ? 1.0f : (litWater ? sunGain : metal::mix(0.65f, 1.0f, clipped));
    float shade = metal::mix(litWater ? 0.24f : 0.46f, 1.0f, clipped);
    float reflectionGain = metal::mix(1.0f, exposure, 0.14f + (0.6f * rapid));
    metal::float3 baseColor = (floorColor * (0.95f + (0.1f * braid))) * shade;
    metal::float2 foot = metal::abs(p.xz - metal::make2(-7936.0f, 4912.0f));
    float pier = metal::min(metal::max(foot.x - 18.0f, foot.y - 4.0f), metal::max(foot.x - 2.5f, metal::abs(p.z - 4948.0f) - 32.0f));
    float pitch = metal::clamp(metal::rint(((p.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
    metal::float2 mooring = p.xz - metal::make2(-7936.0f + (4.8f * (pitch - 2.5f)), 4905.2f);
    float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
    float hullAO = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * wave.x)));
    float contact = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * wave.x)))) * hullAO;
    float alignment = sat(metal::dot(mirror_ray, g.sun.xyz));
    float rim = (metal::pow(alignment, 465.0f) * 0.93f) * (litWater ? metal::smoothstep(0.04f, 0.45f, vis_3) : 1.0f);

    metal::float3 reflected = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    metal::float3 lake = metal::mix(baseColor, reflected * reflectionGain, fresnel) * contact;
    metal::float3 glint = ((rim * sunColor(g)) * light_5) * vis_3;
    metal::float3 frothColor = litWater ? metal::make3(0.5f, 0.36f, 0.51f) : metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = metal::mix(lake + glint, frothColor * shade, foam);

    // Rapids and falls: four local coordinate frames, three layers of spray.
    // Keep the original clock load at each fall sample. Sharing g.eye.w here
    // changed the lace coordinate by one ULP with FP contraction.
    if (paint.w > 0.5f) {
        float plunge = metal::smoothstep(0.52f, 2.5f, paint.y) * metal::smoothstep(0.14f, 0.7f, flow);
        bool east = p.x > 7300.0f;
        bool upper = p.z < -5700.0f;
        metal::float2 pivot = (p.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east ? metal::make2(9048.0f, -4722.0f) : (upper ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
        metal::float2 lateral = (p.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east ? metal::make2(0.841f, 0.541f) : (upper ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
        float turbulence = noise3_((p * 0.04f) + metal::make3(0.0f, g.eye.w * 0.45f, 0.0f), noise_tex, repeat_samp);
        float crossflow = metal::dot(p.xz - pivot, lateral) + (1.6f * turbulence);
        float burst = sat(paint.w - 1.0f);
        float seam = noise(metal::make2(crossflow * 0.081f, (p.y * 0.009f) + (g.eye.w * 0.23f)), noise_tex, repeat_samp);
        float rope = noise(metal::make2((crossflow * 0.32f) + seam, (p.y + (31.0f * g.eye.w)) * 0.042f), noise_tex, repeat_samp);
        float lace = noise(metal::make2((crossflow * 0.77f) + (0.33f * seam), (p.y + (47.0f * g.eye.w)) * 0.078f), noise_tex, repeat_samp);
        float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * seam) + (0.38f * rope)) + (0.2f * lace));
        metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
        float wash = metal::smoothstep(0.034f, 0.29f, paint.y) * flow;
        float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (lace - 0.5f)));
        surface = metal::mix(surface, metal::make3(0.52f, 0.68f, 0.73f) * shade, (wash * breaking) * 0.57f);
        float froth = metal::smoothstep(0.17f, 0.81f, (burst * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, burst);
        float sprayNoise = noise((p.xz * 0.16f) + metal::make2(g.eye.w * 0.83f), noise_tex, repeat_samp);
        float spray = metal::smoothstep(0.22f, 0.76f, sprayNoise + (0.44f * (stream - 0.5f)));
        surface = metal::mix(surface, metal::make3(0.57f, 0.73f, 0.77f) * shade, froth * (0.51f + (0.49f * spray)));
        surface = metal::mix(surface, aerated * metal::mix(0.38f, 1.0f, light_5 * vis_3), plunge);
    }
    if (sunset(g) && (paint.w > 0.5f)) {
        surface = surface * metal::make3(1.03f, 0.67f, 0.84f);
    }
    return tonemap(fog(surface, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume));
}
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        return f5_river(a_8.y, p_42, light_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);

        return f5_lake(s_22.p, s_22.n, s_22.paint, p_72, dist_16, footprint_1, light_5, vis_3, _e90, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
}
namespace test_daylight {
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
bool dispatch(const Globals& g) { return at_night(g); }
namespace a {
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
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::make2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::make2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::make3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(a_8.y));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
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
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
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
        float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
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
        float _e772 = foam_1;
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
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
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
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
namespace s {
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
inline metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::make2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::make2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::make3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(wallY));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
inline metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, paint.y);
        metal::float2 current = (metal::make2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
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
        metal::float3 incoming_1 = metal::normalize(localPosition - _e415.xyz);
        metal::float3 water_n = metal::normalize(((normalIn.y >= 0.0f) ? normalIn : -(normalIn)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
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
        float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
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
        float exposure_4 = noSun ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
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
        float _e772 = foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        return f5_river(a_8.y, p_42, light_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);

        return f5_lake(s_22.p, s_22.n, s_22.paint, p_72, dist_16, footprint_1, light_5, vis_3, _e90, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
namespace b {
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
inline metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
    float broad = noise((p_42.xz * 0.092f) + metal::make2(g.eye.w * 0.094f, -(g.eye.w) * 0.15f), noise_tex, repeat_samp);
    float fine = noise((rotate(p_42.xz, 0.63f) * 0.413f) - metal::make2(g.eye.w * 0.28f, 0.0f), noise_tex, repeat_samp);
    metal::float3 ripple = metal::normalize(metal::make3((broad - 0.5f) * 0.285f, 1.0f, (fine - 0.5f) * 0.153f));
    metal::float3 offset = (p_42 - g.origin.xyz) - g.eye.xyz;
    metal::float3 view = metal::normalize(offset);
    // Finish the two noise samples and incidence before entering scene_ray.
    float tintGain = (0.72f + (0.43f * broad)) + (0.19f * fine);
    float fresnel = 0.041f + (0.122f * metal::pow(1.0f - sat(metal::dot(-(view), ripple)), 3.0f));
    float wall = metal::smoothstep(0.76f, 1.0f, metal::abs(wallY));
    metal::float3 reflected = water_radiance(p_42, metal::reflect(view, ripple), metal::length(offset), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 river = litWater ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
    float sunGain = water_light(light_1);
    float exposure = no_direct_sun(g) ? 1.0f : (litWater ? sunGain : 1.0f);
    metal::float3 body = (river * tintGain) * metal::mix(0.23f, 1.0f, light_1);
    return (body + ((reflected * (fresnel + (litWater ? 0.107f : 0.0f))) * exposure)) * (1.0f - (0.46f * wall));
}
inline metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    // The caller computes footprint before the material branch, including mirror views.
    metal::float3 p = p_72;
    float dist = dist_16;
    metal::float3 wave = packet(p.xz, g.eye.w, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));

    // Two bounded time phases, also used below for the breaking wave texture.
    float flow = sat(paint.x);
    float rapid = flow * metal::smoothstep(0.06f, 0.42f, paint.y);
    metal::float2 current = (metal::make2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4f + (5.8f * rapid))) * flow;
    float phase = metal::fract(g.eye.w * 0.24f);
    metal::float2 advect = (current * (phase - 0.5f)) * 4.16667f;
    metal::float2 alternate = (current * (metal::fract(phase + 0.5f) - 0.5f)) * 4.16667f;
    float weight = metal::abs((phase * 2.0f) - 1.0f);
    float nearFlow = noise((p.xz - advect) * 0.115f, noise_tex, repeat_samp);
    float farFlow = noise((p.xz - alternate) * 0.115f, noise_tex, repeat_samp);
    float stream = metal::mix(nearFlow, farFlow, weight);
    metal::float2 longSlope = gradient((p.xz + (metal::make2(-0.31f, 0.24f) * g.eye.w)) / metal::make2(298.0f), noise_tex, repeat_samp);
    metal::float2 shortSlope = gradient((rotate(p.xz, 1.6f) + (metal::make2(0.27f, -0.11f) * g.eye.w)) / metal::make2(95.0f), noise_tex, repeat_samp);
    metal::float2 micro = (longSlope * 0.14f) + (shortSlope * 0.052f);
    metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, flow)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist));
    bool strong = period_has(PERIOD_STRONG_WAVES, g);
    float wind = strong ? metal::mix(1.62f, 1.0f, flow) : 1.0f;
    float jitter = strong ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist)))) : 1.0f;
    metal::float3 slopes = ((metal::make3(-(wave.y), 0.0f, -(wave.z)) * metal::mix(0.42f, 0.85f, flow)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
    metal::float3 incoming = metal::normalize(localPosition - g.eye.xyz);
    metal::float3 facing = (normalIn.y >= 0.0f) ? normalIn : -(normalIn);
    metal::float3 normal = metal::normalize(facing + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
    metal::float3 mirror_ray = metal::reflect(incoming, normal); capturedNormal = normal; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));

    // Bed return and absorption. Only the bottom inherits the sediment tint.
    float depth = metal::max(0.0f, p.y - bed(p.xz, height_tex));
    float nv = sat(metal::dot(-(incoming), normal));
    float optical = depth * (1.0f + metal::rsqrt(0.44f + ((0.56f * nv) * nv)));
    float sediment = metal::smoothstep(0.02f, 0.45f, flow);
    metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
    metal::float3 bottom = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
    metal::float3 scatter = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
    metal::float3 fill = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), twilight(g));
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 floorColor = metal::mix(scatter, bottom, transmission) * (litWater ? metal::make3(0.7f, 0.34f, 0.62f) : fill);

    float crestNoise = noise((p.xz * 0.087f) + (0.08f * metal::make2(wave.y, wave.z)), noise_tex, repeat_samp);
    float braid = metal::mix(crestNoise, stream, flow);
    float start = noise((p.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
    float end = noise((p.xz - alternate) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
    float riffles = (rapid * metal::mix(start, end, weight)) * metal::smoothstep(0.38f, 0.74f, braid);
    float flecks = noise((p.xz * 0.54f) + metal::make2(wave.x), noise_tex, repeat_samp);
    float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * flecks));
    float shallowFoam = ((1.0f - metal::smoothstep(0.16f, 0.91f, depth)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((wave.x * 4.0f) + g.eye.w)));
    float rapidFoam = (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth))));
    float foam = metal::max(shallowFoam, rapidFoam);
    float fresnel = (0.046f + (0.83f * metal::pow(1.0f - nv, 4.0f))) * (1.0f - (0.58f * rapid));
    bool coast = period_has(PERIOD_COAST_SPRAY, g);
    if (((coast && (flow < 0.95f)) && (depth < 4.2f)) && (dist < 1960.0f)) {
        float wash = shore_wash(p.xz, depth, dist, 1.0f, braid, g, noise_tex, repeat_samp);
        foam = metal::max(foam, wash * (1.0f - flow));
    }

    // Resolve scalar weights before tracing. Preserve the Apple 218 shadow curve.
    float direct = light_5 * vis_3;
    float clipped = sat(direct);
    float sunGain = water_light(direct);
    float exposure = noSun ? 1.0f : (litWater ? sunGain : metal::mix(0.65f, 1.0f, clipped));
    float shade = metal::mix(litWater ? 0.24f : 0.46f, 1.0f, clipped);
    float reflectionGain = metal::mix(1.0f, exposure, 0.14f + (0.6f * rapid));
    metal::float3 baseColor = (floorColor * (0.95f + (0.1f * braid))) * shade;
    metal::float2 foot = metal::abs(p.xz - metal::make2(-7936.0f, 4912.0f));
    float pier = metal::min(metal::max(foot.x - 18.0f, foot.y - 4.0f), metal::max(foot.x - 2.5f, metal::abs(p.z - 4948.0f) - 32.0f));
    float pitch = metal::clamp(metal::rint(((p.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
    metal::float2 mooring = p.xz - metal::make2(-7936.0f + (4.8f * (pitch - 2.5f)), 4905.2f);
    float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
    float hullAO = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * wave.x)));
    float contact = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * wave.x)))) * hullAO;
    float alignment = sat(metal::dot(mirror_ray, g.sun.xyz));
    float rim = (metal::pow(alignment, 465.0f) * 0.93f) * (litWater ? metal::smoothstep(0.04f, 0.45f, vis_3) : 1.0f);

    metal::float3 reflected = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    metal::float3 lake = metal::mix(baseColor, reflected * reflectionGain, fresnel) * contact;
    metal::float3 glint = ((rim * sunColor(g)) * light_5) * vis_3;
    metal::float3 frothColor = litWater ? metal::make3(0.5f, 0.36f, 0.51f) : metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = metal::mix(lake + glint, frothColor * shade, foam);

    // Rapids and falls: four local coordinate frames, three layers of spray.
    // Keep the original clock load at each fall sample. Sharing g.eye.w here
    // changed the lace coordinate by one ULP with FP contraction.
    if (paint.w > 0.5f) {
        float plunge = metal::smoothstep(0.52f, 2.5f, paint.y) * metal::smoothstep(0.14f, 0.7f, flow);
        bool east = p.x > 7300.0f;
        bool upper = p.z < -5700.0f;
        metal::float2 pivot = (p.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east ? metal::make2(9048.0f, -4722.0f) : (upper ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
        metal::float2 lateral = (p.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east ? metal::make2(0.841f, 0.541f) : (upper ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
        float turbulence = noise3_((p * 0.04f) + metal::make3(0.0f, g.eye.w * 0.45f, 0.0f), noise_tex, repeat_samp);
        float crossflow = metal::dot(p.xz - pivot, lateral) + (1.6f * turbulence);
        float burst = sat(paint.w - 1.0f);
        float seam = noise(metal::make2(crossflow * 0.081f, (p.y * 0.009f) + (g.eye.w * 0.23f)), noise_tex, repeat_samp);
        float rope = noise(metal::make2((crossflow * 0.32f) + seam, (p.y + (31.0f * g.eye.w)) * 0.042f), noise_tex, repeat_samp);
        float lace = noise(metal::make2((crossflow * 0.77f) + (0.33f * seam), (p.y + (47.0f * g.eye.w)) * 0.078f), noise_tex, repeat_samp);
        float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * seam) + (0.38f * rope)) + (0.2f * lace));
        metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
        float wash = metal::smoothstep(0.034f, 0.29f, paint.y) * flow;
        float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (lace - 0.5f)));
        surface = metal::mix(surface, metal::make3(0.52f, 0.68f, 0.73f) * shade, (wash * breaking) * 0.57f);
        float froth = metal::smoothstep(0.17f, 0.81f, (burst * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, burst);
        float sprayNoise = noise((p.xz * 0.16f) + metal::make2(g.eye.w * 0.83f), noise_tex, repeat_samp);
        float spray = metal::smoothstep(0.22f, 0.76f, sprayNoise + (0.44f * (stream - 0.5f)));
        surface = metal::mix(surface, metal::make3(0.57f, 0.73f, 0.77f) * shade, froth * (0.51f + (0.49f * spray)));
        surface = metal::mix(surface, aerated * metal::mix(0.38f, 1.0f, light_5 * vis_3), plunge);
    }
    if (sunset(g) && (paint.w > 0.5f)) {
        surface = surface * metal::make3(1.03f, 0.67f, 0.84f);
    }
    return tonemap(fog(surface, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume));
}
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        return f5_river(a_8.y, p_42, light_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);

        return f5_lake(s_22.p, s_22.n, s_22.paint, p_72, dist_16, footprint_1, light_5, vis_3, _e90, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
}
namespace test_clear_dusk {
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
bool dispatch(const Globals& g) { return at_night(g); }
namespace a {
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
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::make2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::make2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::make3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(a_8.y));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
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
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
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
        float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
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
        float _e772 = foam_1;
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
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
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
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
namespace s {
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
inline metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::make2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::make2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::make3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(wallY));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
inline metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, paint.y);
        metal::float2 current = (metal::make2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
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
        metal::float3 incoming_1 = metal::normalize(localPosition - _e415.xyz);
        metal::float3 water_n = metal::normalize(((normalIn.y >= 0.0f) ? normalIn : -(normalIn)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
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
        float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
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
        float exposure_4 = noSun ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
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
        float _e772 = foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        return f5_river(a_8.y, p_42, light_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);

        return f5_lake(s_22.p, s_22.n, s_22.paint, p_72, dist_16, footprint_1, light_5, vis_3, _e90, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
namespace b {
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
inline metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
    float broad = noise((p_42.xz * 0.092f) + metal::make2(g.eye.w * 0.094f, -(g.eye.w) * 0.15f), noise_tex, repeat_samp);
    float fine = noise((rotate(p_42.xz, 0.63f) * 0.413f) - metal::make2(g.eye.w * 0.28f, 0.0f), noise_tex, repeat_samp);
    metal::float3 ripple = metal::normalize(metal::make3((broad - 0.5f) * 0.285f, 1.0f, (fine - 0.5f) * 0.153f));
    metal::float3 offset = (p_42 - g.origin.xyz) - g.eye.xyz;
    metal::float3 view = metal::normalize(offset);
    // Finish the two noise samples and incidence before entering scene_ray.
    float tintGain = (0.72f + (0.43f * broad)) + (0.19f * fine);
    float fresnel = 0.041f + (0.122f * metal::pow(1.0f - sat(metal::dot(-(view), ripple)), 3.0f));
    float wall = metal::smoothstep(0.76f, 1.0f, metal::abs(wallY));
    metal::float3 reflected = water_radiance(p_42, metal::reflect(view, ripple), metal::length(offset), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 river = litWater ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
    float sunGain = water_light(light_1);
    float exposure = no_direct_sun(g) ? 1.0f : (litWater ? sunGain : 1.0f);
    metal::float3 body = (river * tintGain) * metal::mix(0.23f, 1.0f, light_1);
    return (body + ((reflected * (fresnel + (litWater ? 0.107f : 0.0f))) * exposure)) * (1.0f - (0.46f * wall));
}
inline metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    // The caller computes footprint before the material branch, including mirror views.
    metal::float3 p = p_72;
    float dist = dist_16;
    metal::float3 wave = packet(p.xz, g.eye.w, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));

    // Two bounded time phases, also used below for the breaking wave texture.
    float flow = sat(paint.x);
    float rapid = flow * metal::smoothstep(0.06f, 0.42f, paint.y);
    metal::float2 current = (metal::make2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4f + (5.8f * rapid))) * flow;
    float phase = metal::fract(g.eye.w * 0.24f);
    metal::float2 advect = (current * (phase - 0.5f)) * 4.16667f;
    metal::float2 alternate = (current * (metal::fract(phase + 0.5f) - 0.5f)) * 4.16667f;
    float weight = metal::abs((phase * 2.0f) - 1.0f);
    float nearFlow = noise((p.xz - advect) * 0.115f, noise_tex, repeat_samp);
    float farFlow = noise((p.xz - alternate) * 0.115f, noise_tex, repeat_samp);
    float stream = metal::mix(nearFlow, farFlow, weight);
    metal::float2 longSlope = gradient((p.xz + (metal::make2(-0.31f, 0.24f) * g.eye.w)) / metal::make2(298.0f), noise_tex, repeat_samp);
    metal::float2 shortSlope = gradient((rotate(p.xz, 1.6f) + (metal::make2(0.27f, -0.11f) * g.eye.w)) / metal::make2(95.0f), noise_tex, repeat_samp);
    metal::float2 micro = (longSlope * 0.14f) + (shortSlope * 0.052f);
    metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, flow)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist));
    bool strong = period_has(PERIOD_STRONG_WAVES, g);
    float wind = strong ? metal::mix(1.62f, 1.0f, flow) : 1.0f;
    float jitter = strong ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist)))) : 1.0f;
    metal::float3 slopes = ((metal::make3(-(wave.y), 0.0f, -(wave.z)) * metal::mix(0.42f, 0.85f, flow)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
    metal::float3 incoming = metal::normalize(localPosition - g.eye.xyz);
    metal::float3 facing = (normalIn.y >= 0.0f) ? normalIn : -(normalIn);
    metal::float3 normal = metal::normalize(facing + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
    metal::float3 mirror_ray = metal::reflect(incoming, normal); capturedNormal = normal; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));

    // Bed return and absorption. Only the bottom inherits the sediment tint.
    float depth = metal::max(0.0f, p.y - bed(p.xz, height_tex));
    float nv = sat(metal::dot(-(incoming), normal));
    float optical = depth * (1.0f + metal::rsqrt(0.44f + ((0.56f * nv) * nv)));
    float sediment = metal::smoothstep(0.02f, 0.45f, flow);
    metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
    metal::float3 bottom = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
    metal::float3 scatter = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
    metal::float3 fill = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), twilight(g));
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 floorColor = metal::mix(scatter, bottom, transmission) * (litWater ? metal::make3(0.7f, 0.34f, 0.62f) : fill);

    float crestNoise = noise((p.xz * 0.087f) + (0.08f * metal::make2(wave.y, wave.z)), noise_tex, repeat_samp);
    float braid = metal::mix(crestNoise, stream, flow);
    float start = noise((p.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
    float end = noise((p.xz - alternate) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
    float riffles = (rapid * metal::mix(start, end, weight)) * metal::smoothstep(0.38f, 0.74f, braid);
    float flecks = noise((p.xz * 0.54f) + metal::make2(wave.x), noise_tex, repeat_samp);
    float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * flecks));
    float shallowFoam = ((1.0f - metal::smoothstep(0.16f, 0.91f, depth)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((wave.x * 4.0f) + g.eye.w)));
    float rapidFoam = (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth))));
    float foam = metal::max(shallowFoam, rapidFoam);
    float fresnel = (0.046f + (0.83f * metal::pow(1.0f - nv, 4.0f))) * (1.0f - (0.58f * rapid));
    bool coast = period_has(PERIOD_COAST_SPRAY, g);
    if (((coast && (flow < 0.95f)) && (depth < 4.2f)) && (dist < 1960.0f)) {
        float wash = shore_wash(p.xz, depth, dist, 1.0f, braid, g, noise_tex, repeat_samp);
        foam = metal::max(foam, wash * (1.0f - flow));
    }

    // Resolve scalar weights before tracing. Preserve the Apple 218 shadow curve.
    float direct = light_5 * vis_3;
    float clipped = sat(direct);
    float sunGain = water_light(direct);
    float exposure = noSun ? 1.0f : (litWater ? sunGain : metal::mix(0.65f, 1.0f, clipped));
    float shade = metal::mix(litWater ? 0.24f : 0.46f, 1.0f, clipped);
    float reflectionGain = metal::mix(1.0f, exposure, 0.14f + (0.6f * rapid));
    metal::float3 baseColor = (floorColor * (0.95f + (0.1f * braid))) * shade;
    metal::float2 foot = metal::abs(p.xz - metal::make2(-7936.0f, 4912.0f));
    float pier = metal::min(metal::max(foot.x - 18.0f, foot.y - 4.0f), metal::max(foot.x - 2.5f, metal::abs(p.z - 4948.0f) - 32.0f));
    float pitch = metal::clamp(metal::rint(((p.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
    metal::float2 mooring = p.xz - metal::make2(-7936.0f + (4.8f * (pitch - 2.5f)), 4905.2f);
    float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
    float hullAO = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * wave.x)));
    float contact = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * wave.x)))) * hullAO;
    float alignment = sat(metal::dot(mirror_ray, g.sun.xyz));
    float rim = (metal::pow(alignment, 465.0f) * 0.93f) * (litWater ? metal::smoothstep(0.04f, 0.45f, vis_3) : 1.0f);

    metal::float3 reflected = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    metal::float3 lake = metal::mix(baseColor, reflected * reflectionGain, fresnel) * contact;
    metal::float3 glint = ((rim * sunColor(g)) * light_5) * vis_3;
    metal::float3 frothColor = litWater ? metal::make3(0.5f, 0.36f, 0.51f) : metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = metal::mix(lake + glint, frothColor * shade, foam);

    // Rapids and falls: four local coordinate frames, three layers of spray.
    // Keep the original clock load at each fall sample. Sharing g.eye.w here
    // changed the lace coordinate by one ULP with FP contraction.
    if (paint.w > 0.5f) {
        float plunge = metal::smoothstep(0.52f, 2.5f, paint.y) * metal::smoothstep(0.14f, 0.7f, flow);
        bool east = p.x > 7300.0f;
        bool upper = p.z < -5700.0f;
        metal::float2 pivot = (p.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east ? metal::make2(9048.0f, -4722.0f) : (upper ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
        metal::float2 lateral = (p.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east ? metal::make2(0.841f, 0.541f) : (upper ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
        float turbulence = noise3_((p * 0.04f) + metal::make3(0.0f, g.eye.w * 0.45f, 0.0f), noise_tex, repeat_samp);
        float crossflow = metal::dot(p.xz - pivot, lateral) + (1.6f * turbulence);
        float burst = sat(paint.w - 1.0f);
        float seam = noise(metal::make2(crossflow * 0.081f, (p.y * 0.009f) + (g.eye.w * 0.23f)), noise_tex, repeat_samp);
        float rope = noise(metal::make2((crossflow * 0.32f) + seam, (p.y + (31.0f * g.eye.w)) * 0.042f), noise_tex, repeat_samp);
        float lace = noise(metal::make2((crossflow * 0.77f) + (0.33f * seam), (p.y + (47.0f * g.eye.w)) * 0.078f), noise_tex, repeat_samp);
        float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * seam) + (0.38f * rope)) + (0.2f * lace));
        metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
        float wash = metal::smoothstep(0.034f, 0.29f, paint.y) * flow;
        float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (lace - 0.5f)));
        surface = metal::mix(surface, metal::make3(0.52f, 0.68f, 0.73f) * shade, (wash * breaking) * 0.57f);
        float froth = metal::smoothstep(0.17f, 0.81f, (burst * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, burst);
        float sprayNoise = noise((p.xz * 0.16f) + metal::make2(g.eye.w * 0.83f), noise_tex, repeat_samp);
        float spray = metal::smoothstep(0.22f, 0.76f, sprayNoise + (0.44f * (stream - 0.5f)));
        surface = metal::mix(surface, metal::make3(0.57f, 0.73f, 0.77f) * shade, froth * (0.51f + (0.49f * spray)));
        surface = metal::mix(surface, aerated * metal::mix(0.38f, 1.0f, light_5 * vis_3), plunge);
    }
    if (sunset(g) && (paint.w > 0.5f)) {
        surface = surface * metal::make3(1.03f, 0.67f, 0.84f);
    }
    return tonemap(fog(surface, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume));
}
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        return f5_river(a_8.y, p_42, light_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);

        return f5_lake(s_22.p, s_22.n, s_22.paint, p_72, dist_16, footprint_1, light_5, vis_3, _e90, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
}
namespace test_nocturnal {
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
bool dispatch(const Globals& g) { return at_night(g); }
namespace a {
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
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::make2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::make2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::make3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(a_8.y));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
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
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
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
        float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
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
        float _e772 = foam_1;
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
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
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
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
namespace s {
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
inline metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::make2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::make2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::make3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(wallY));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
inline metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, paint.y);
        metal::float2 current = (metal::make2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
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
        metal::float3 incoming_1 = metal::normalize(localPosition - _e415.xyz);
        metal::float3 water_n = metal::normalize(((normalIn.y >= 0.0f) ? normalIn : -(normalIn)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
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
        float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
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
        float exposure_4 = noSun ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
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
        float _e772 = foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        return f5_river(a_8.y, p_42, light_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);

        return f5_lake(s_22.p, s_22.n, s_22.paint, p_72, dist_16, footprint_1, light_5, vis_3, _e90, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
namespace b {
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
inline metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
    float broad = noise((p_42.xz * 0.092f) + metal::make2(g.eye.w * 0.094f, -(g.eye.w) * 0.15f), noise_tex, repeat_samp);
    float fine = noise((rotate(p_42.xz, 0.63f) * 0.413f) - metal::make2(g.eye.w * 0.28f, 0.0f), noise_tex, repeat_samp);
    metal::float3 ripple = metal::normalize(metal::make3((broad - 0.5f) * 0.285f, 1.0f, (fine - 0.5f) * 0.153f));
    metal::float3 offset = (p_42 - g.origin.xyz) - g.eye.xyz;
    metal::float3 view = metal::normalize(offset);
    // Finish the two noise samples and incidence before entering scene_ray.
    float tintGain = (0.72f + (0.43f * broad)) + (0.19f * fine);
    float fresnel = 0.041f + (0.122f * metal::pow(1.0f - sat(metal::dot(-(view), ripple)), 3.0f));
    float wall = metal::smoothstep(0.76f, 1.0f, metal::abs(wallY));
    metal::float3 reflected = water_radiance(p_42, metal::reflect(view, ripple), metal::length(offset), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 river = litWater ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
    float sunGain = water_light(light_1);
    float exposure = no_direct_sun(g) ? 1.0f : (litWater ? sunGain : 1.0f);
    metal::float3 body = (river * tintGain) * metal::mix(0.23f, 1.0f, light_1);
    return (body + ((reflected * (fresnel + (litWater ? 0.107f : 0.0f))) * exposure)) * (1.0f - (0.46f * wall));
}
inline metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    // The caller computes footprint before the material branch, including mirror views.
    metal::float3 p = p_72;
    float dist = dist_16;
    metal::float3 wave = packet(p.xz, g.eye.w, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));

    // Two bounded time phases, also used below for the breaking wave texture.
    float flow = sat(paint.x);
    float rapid = flow * metal::smoothstep(0.06f, 0.42f, paint.y);
    metal::float2 current = (metal::make2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4f + (5.8f * rapid))) * flow;
    float phase = metal::fract(g.eye.w * 0.24f);
    metal::float2 advect = (current * (phase - 0.5f)) * 4.16667f;
    metal::float2 alternate = (current * (metal::fract(phase + 0.5f) - 0.5f)) * 4.16667f;
    float weight = metal::abs((phase * 2.0f) - 1.0f);
    float nearFlow = noise((p.xz - advect) * 0.115f, noise_tex, repeat_samp);
    float farFlow = noise((p.xz - alternate) * 0.115f, noise_tex, repeat_samp);
    float stream = metal::mix(nearFlow, farFlow, weight);
    metal::float2 longSlope = gradient((p.xz + (metal::make2(-0.31f, 0.24f) * g.eye.w)) / metal::make2(298.0f), noise_tex, repeat_samp);
    metal::float2 shortSlope = gradient((rotate(p.xz, 1.6f) + (metal::make2(0.27f, -0.11f) * g.eye.w)) / metal::make2(95.0f), noise_tex, repeat_samp);
    metal::float2 micro = (longSlope * 0.14f) + (shortSlope * 0.052f);
    metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, flow)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist));
    bool strong = period_has(PERIOD_STRONG_WAVES, g);
    float wind = strong ? metal::mix(1.62f, 1.0f, flow) : 1.0f;
    float jitter = strong ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist)))) : 1.0f;
    metal::float3 slopes = ((metal::make3(-(wave.y), 0.0f, -(wave.z)) * metal::mix(0.42f, 0.85f, flow)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
    metal::float3 incoming = metal::normalize(localPosition - g.eye.xyz);
    metal::float3 facing = (normalIn.y >= 0.0f) ? normalIn : -(normalIn);
    metal::float3 normal = metal::normalize(facing + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
    metal::float3 mirror_ray = metal::reflect(incoming, normal); capturedNormal = normal; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));

    // Bed return and absorption. Only the bottom inherits the sediment tint.
    float depth = metal::max(0.0f, p.y - bed(p.xz, height_tex));
    float nv = sat(metal::dot(-(incoming), normal));
    float optical = depth * (1.0f + metal::rsqrt(0.44f + ((0.56f * nv) * nv)));
    float sediment = metal::smoothstep(0.02f, 0.45f, flow);
    metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
    metal::float3 bottom = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
    metal::float3 scatter = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
    metal::float3 fill = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), twilight(g));
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 floorColor = metal::mix(scatter, bottom, transmission) * (litWater ? metal::make3(0.7f, 0.34f, 0.62f) : fill);

    float crestNoise = noise((p.xz * 0.087f) + (0.08f * metal::make2(wave.y, wave.z)), noise_tex, repeat_samp);
    float braid = metal::mix(crestNoise, stream, flow);
    float start = noise((p.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
    float end = noise((p.xz - alternate) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
    float riffles = (rapid * metal::mix(start, end, weight)) * metal::smoothstep(0.38f, 0.74f, braid);
    float flecks = noise((p.xz * 0.54f) + metal::make2(wave.x), noise_tex, repeat_samp);
    float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * flecks));
    float shallowFoam = ((1.0f - metal::smoothstep(0.16f, 0.91f, depth)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((wave.x * 4.0f) + g.eye.w)));
    float rapidFoam = (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth))));
    float foam = metal::max(shallowFoam, rapidFoam);
    float fresnel = (0.046f + (0.83f * metal::pow(1.0f - nv, 4.0f))) * (1.0f - (0.58f * rapid));
    bool coast = period_has(PERIOD_COAST_SPRAY, g);
    if (((coast && (flow < 0.95f)) && (depth < 4.2f)) && (dist < 1960.0f)) {
        float wash = shore_wash(p.xz, depth, dist, 1.0f, braid, g, noise_tex, repeat_samp);
        foam = metal::max(foam, wash * (1.0f - flow));
    }

    // Resolve scalar weights before tracing. Preserve the Apple 218 shadow curve.
    float direct = light_5 * vis_3;
    float clipped = sat(direct);
    float sunGain = water_light(direct);
    float exposure = noSun ? 1.0f : (litWater ? sunGain : metal::mix(0.65f, 1.0f, clipped));
    float shade = metal::mix(litWater ? 0.24f : 0.46f, 1.0f, clipped);
    float reflectionGain = metal::mix(1.0f, exposure, 0.14f + (0.6f * rapid));
    metal::float3 baseColor = (floorColor * (0.95f + (0.1f * braid))) * shade;
    metal::float2 foot = metal::abs(p.xz - metal::make2(-7936.0f, 4912.0f));
    float pier = metal::min(metal::max(foot.x - 18.0f, foot.y - 4.0f), metal::max(foot.x - 2.5f, metal::abs(p.z - 4948.0f) - 32.0f));
    float pitch = metal::clamp(metal::rint(((p.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
    metal::float2 mooring = p.xz - metal::make2(-7936.0f + (4.8f * (pitch - 2.5f)), 4905.2f);
    float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
    float hullAO = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * wave.x)));
    float contact = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * wave.x)))) * hullAO;
    float alignment = sat(metal::dot(mirror_ray, g.sun.xyz));
    float rim = (metal::pow(alignment, 465.0f) * 0.93f) * (litWater ? metal::smoothstep(0.04f, 0.45f, vis_3) : 1.0f);

    metal::float3 reflected = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    metal::float3 lake = metal::mix(baseColor, reflected * reflectionGain, fresnel) * contact;
    metal::float3 glint = ((rim * sunColor(g)) * light_5) * vis_3;
    metal::float3 frothColor = litWater ? metal::make3(0.5f, 0.36f, 0.51f) : metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = metal::mix(lake + glint, frothColor * shade, foam);

    // Rapids and falls: four local coordinate frames, three layers of spray.
    // Keep the original clock load at each fall sample. Sharing g.eye.w here
    // changed the lace coordinate by one ULP with FP contraction.
    if (paint.w > 0.5f) {
        float plunge = metal::smoothstep(0.52f, 2.5f, paint.y) * metal::smoothstep(0.14f, 0.7f, flow);
        bool east = p.x > 7300.0f;
        bool upper = p.z < -5700.0f;
        metal::float2 pivot = (p.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east ? metal::make2(9048.0f, -4722.0f) : (upper ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
        metal::float2 lateral = (p.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east ? metal::make2(0.841f, 0.541f) : (upper ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
        float turbulence = noise3_((p * 0.04f) + metal::make3(0.0f, g.eye.w * 0.45f, 0.0f), noise_tex, repeat_samp);
        float crossflow = metal::dot(p.xz - pivot, lateral) + (1.6f * turbulence);
        float burst = sat(paint.w - 1.0f);
        float seam = noise(metal::make2(crossflow * 0.081f, (p.y * 0.009f) + (g.eye.w * 0.23f)), noise_tex, repeat_samp);
        float rope = noise(metal::make2((crossflow * 0.32f) + seam, (p.y + (31.0f * g.eye.w)) * 0.042f), noise_tex, repeat_samp);
        float lace = noise(metal::make2((crossflow * 0.77f) + (0.33f * seam), (p.y + (47.0f * g.eye.w)) * 0.078f), noise_tex, repeat_samp);
        float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * seam) + (0.38f * rope)) + (0.2f * lace));
        metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
        float wash = metal::smoothstep(0.034f, 0.29f, paint.y) * flow;
        float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (lace - 0.5f)));
        surface = metal::mix(surface, metal::make3(0.52f, 0.68f, 0.73f) * shade, (wash * breaking) * 0.57f);
        float froth = metal::smoothstep(0.17f, 0.81f, (burst * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, burst);
        float sprayNoise = noise((p.xz * 0.16f) + metal::make2(g.eye.w * 0.83f), noise_tex, repeat_samp);
        float spray = metal::smoothstep(0.22f, 0.76f, sprayNoise + (0.44f * (stream - 0.5f)));
        surface = metal::mix(surface, metal::make3(0.57f, 0.73f, 0.77f) * shade, froth * (0.51f + (0.49f * spray)));
        surface = metal::mix(surface, aerated * metal::mix(0.38f, 1.0f, light_5 * vis_3), plunge);
    }
    if (sunset(g) && (paint.w > 0.5f)) {
        surface = surface * metal::make3(1.03f, 0.67f, 0.84f);
    }
    return tonemap(fog(surface, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume));
}
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        return f5_river(a_8.y, p_42, light_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);

        return f5_lake(s_22.p, s_22.n, s_22.paint, p_72, dist_16, footprint_1, light_5, vis_3, _e90, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
}
namespace test_night {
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
bool dispatch(const Globals& g) { return at_night(); }
namespace a {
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
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::make2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::make2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::make3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(a_8.y));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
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
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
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
        float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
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
        float _e772 = foam_1;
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
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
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
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
namespace s {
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
inline metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::make2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::make2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::make3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(wallY));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
inline metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    float foam_1 = {};
    metal::float3 froth_color = metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, paint.y);
        metal::float2 current = (metal::make2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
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
        metal::float3 incoming_1 = metal::normalize(localPosition - _e415.xyz);
        metal::float3 water_n = metal::normalize(((normalIn.y >= 0.0f) ? normalIn : -(normalIn)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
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
        float _e524 = noise((p_72.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::make2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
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
        float exposure_4 = noSun ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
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
        float _e772 = foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east_1 ? metal::make2(9048.0f, -4722.0f) : (upper_2 ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east_1 ? metal::make2(0.841f, 0.541f) : (upper_2 ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::make3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::make2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::make2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::make2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::make3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::make2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::make3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::make3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    }
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        return f5_river(a_8.y, p_42, light_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);

        return f5_lake(s_22.p, s_22.n, s_22.paint, p_72, dist_16, footprint_1, light_5, vis_3, _e90, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
namespace b {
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
inline metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
    float broad = noise((p_42.xz * 0.092f) + metal::make2(g.eye.w * 0.094f, -(g.eye.w) * 0.15f), noise_tex, repeat_samp);
    float fine = noise((rotate(p_42.xz, 0.63f) * 0.413f) - metal::make2(g.eye.w * 0.28f, 0.0f), noise_tex, repeat_samp);
    metal::float3 ripple = metal::normalize(metal::make3((broad - 0.5f) * 0.285f, 1.0f, (fine - 0.5f) * 0.153f));
    metal::float3 offset = (p_42 - g.origin.xyz) - g.eye.xyz;
    metal::float3 view = metal::normalize(offset);
    // Finish the two noise samples and incidence before entering scene_ray.
    float tintGain = (0.72f + (0.43f * broad)) + (0.19f * fine);
    float fresnel = 0.041f + (0.122f * metal::pow(1.0f - sat(metal::dot(-(view), ripple)), 3.0f));
    float wall = metal::smoothstep(0.76f, 1.0f, metal::abs(wallY));
    metal::float3 reflected = water_radiance(p_42, metal::reflect(view, ripple), metal::length(offset), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 river = litWater ? metal::make3(0.031f, 0.017f, 0.039f) : metal::make3(0.014f, 0.077f, 0.071f);
    float sunGain = water_light(light_1);
    float exposure = no_direct_sun(g) ? 1.0f : (litWater ? sunGain : 1.0f);
    metal::float3 body = (river * tintGain) * metal::mix(0.23f, 1.0f, light_1);
    return (body + ((reflected * (fresnel + (litWater ? 0.107f : 0.0f))) * exposure)) * (1.0f - (0.46f * wall));
}
inline metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    // The caller computes footprint before the material branch, including mirror views.
    metal::float3 p = p_72;
    float dist = dist_16;
    metal::float3 wave = packet(p.xz, g.eye.w, metal::make4(0.106f, 0.069f, 0.043f, 0.026f), metal::make4(0.198f, 0.276f, 0.236f, 0.406f), metal::make4(-0.144f, -0.118f, -0.279f, 0.082f), metal::make4(3.24f, 1.36f, 4.91f, 0.77f));

    // Two bounded time phases, also used below for the breaking wave texture.
    float flow = sat(paint.x);
    float rapid = flow * metal::smoothstep(0.06f, 0.42f, paint.y);
    metal::float2 current = (metal::make2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4f + (5.8f * rapid))) * flow;
    float phase = metal::fract(g.eye.w * 0.24f);
    metal::float2 advect = (current * (phase - 0.5f)) * 4.16667f;
    metal::float2 alternate = (current * (metal::fract(phase + 0.5f) - 0.5f)) * 4.16667f;
    float weight = metal::abs((phase * 2.0f) - 1.0f);
    float nearFlow = noise((p.xz - advect) * 0.115f, noise_tex, repeat_samp);
    float farFlow = noise((p.xz - alternate) * 0.115f, noise_tex, repeat_samp);
    float stream = metal::mix(nearFlow, farFlow, weight);
    metal::float2 longSlope = gradient((p.xz + (metal::make2(-0.31f, 0.24f) * g.eye.w)) / metal::make2(298.0f), noise_tex, repeat_samp);
    metal::float2 shortSlope = gradient((rotate(p.xz, 1.6f) + (metal::make2(0.27f, -0.11f) * g.eye.w)) / metal::make2(95.0f), noise_tex, repeat_samp);
    metal::float2 micro = (longSlope * 0.14f) + (shortSlope * 0.052f);
    metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, flow)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist));
    bool strong = period_has(PERIOD_STRONG_WAVES, g);
    float wind = strong ? metal::mix(1.62f, 1.0f, flow) : 1.0f;
    float jitter = strong ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist)))) : 1.0f;
    metal::float3 slopes = ((metal::make3(-(wave.y), 0.0f, -(wave.z)) * metal::mix(0.42f, 0.85f, flow)) * jitter) + metal::make3(ripples.x, 0.0f, ripples.y);
    metal::float3 incoming = metal::normalize(localPosition - g.eye.xyz);
    metal::float3 facing = (normalIn.y >= 0.0f) ? normalIn : -(normalIn);
    metal::float3 normal = metal::normalize(facing + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
    metal::float3 mirror_ray = metal::reflect(incoming, normal); capturedNormal = normal; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));

    // Bed return and absorption. Only the bottom inherits the sediment tint.
    float depth = metal::max(0.0f, p.y - bed(p.xz, height_tex));
    float nv = sat(metal::dot(-(incoming), normal));
    float optical = depth * (1.0f + metal::rsqrt(0.44f + ((0.56f * nv) * nv)));
    float sediment = metal::smoothstep(0.02f, 0.45f, flow);
    metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::make3(0.33f, 0.155f, 0.147f), metal::make3(0.64f, 0.39f, 0.44f), sediment));
    metal::float3 bottom = metal::mix(metal::make3(0.172f, 0.157f, 0.118f), metal::make3(0.113f, 0.112f, 0.085f), sediment);
    metal::float3 scatter = metal::mix(metal::make3(0.009f, 0.033f, 0.046f), metal::make3(0.015f, 0.039f, 0.038f), sediment);
    metal::float3 fill = metal::mix(metal::make3(1.0f), metal::make3(0.61f, 0.48f, 0.63f), twilight(g));
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 floorColor = metal::mix(scatter, bottom, transmission) * (litWater ? metal::make3(0.7f, 0.34f, 0.62f) : fill);

    float crestNoise = noise((p.xz * 0.087f) + (0.08f * metal::make2(wave.y, wave.z)), noise_tex, repeat_samp);
    float braid = metal::mix(crestNoise, stream, flow);
    float start = noise((p.xz - advect) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
    float end = noise((p.xz - alternate) * metal::make2(0.31f, 0.135f), noise_tex, repeat_samp);
    float riffles = (rapid * metal::mix(start, end, weight)) * metal::smoothstep(0.38f, 0.74f, braid);
    float flecks = noise((p.xz * 0.54f) + metal::make2(wave.x), noise_tex, repeat_samp);
    float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * flecks));
    float shallowFoam = ((1.0f - metal::smoothstep(0.16f, 0.91f, depth)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((wave.x * 4.0f) + g.eye.w)));
    float rapidFoam = (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth))));
    float foam = metal::max(shallowFoam, rapidFoam);
    float fresnel = (0.046f + (0.83f * metal::pow(1.0f - nv, 4.0f))) * (1.0f - (0.58f * rapid));
    bool coast = period_has(PERIOD_COAST_SPRAY, g);
    if (((coast && (flow < 0.95f)) && (depth < 4.2f)) && (dist < 1960.0f)) {
        float wash = shore_wash(p.xz, depth, dist, 1.0f, braid, g, noise_tex, repeat_samp);
        foam = metal::max(foam, wash * (1.0f - flow));
    }

    // Resolve scalar weights before tracing. Preserve the Apple 218 shadow curve.
    float direct = light_5 * vis_3;
    float clipped = sat(direct);
    float sunGain = water_light(direct);
    float exposure = noSun ? 1.0f : (litWater ? sunGain : metal::mix(0.65f, 1.0f, clipped));
    float shade = metal::mix(litWater ? 0.24f : 0.46f, 1.0f, clipped);
    float reflectionGain = metal::mix(1.0f, exposure, 0.14f + (0.6f * rapid));
    metal::float3 baseColor = (floorColor * (0.95f + (0.1f * braid))) * shade;
    metal::float2 foot = metal::abs(p.xz - metal::make2(-7936.0f, 4912.0f));
    float pier = metal::min(metal::max(foot.x - 18.0f, foot.y - 4.0f), metal::max(foot.x - 2.5f, metal::abs(p.z - 4948.0f) - 32.0f));
    float pitch = metal::clamp(metal::rint(((p.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
    metal::float2 mooring = p.xz - metal::make2(-7936.0f + (4.8f * (pitch - 2.5f)), 4905.2f);
    float hull = metal::length(mooring * metal::make2(1.04f, 0.41f));
    float hullAO = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * wave.x)));
    float contact = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * wave.x)))) * hullAO;
    float alignment = sat(metal::dot(mirror_ray, g.sun.xyz));
    float rim = (metal::pow(alignment, 465.0f) * 0.93f) * (litWater ? metal::smoothstep(0.04f, 0.45f, vis_3) : 1.0f);

    metal::float3 reflected = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    metal::float3 lake = metal::mix(baseColor, reflected * reflectionGain, fresnel) * contact;
    metal::float3 glint = ((rim * sunColor(g)) * light_5) * vis_3;
    metal::float3 frothColor = litWater ? metal::make3(0.5f, 0.36f, 0.51f) : metal::make3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = metal::mix(lake + glint, frothColor * shade, foam);

    // Rapids and falls: four local coordinate frames, three layers of spray.
    // Keep the original clock load at each fall sample. Sharing g.eye.w here
    // changed the lace coordinate by one ULP with FP contraction.
    if (paint.w > 0.5f) {
        float plunge = metal::smoothstep(0.52f, 2.5f, paint.y) * metal::smoothstep(0.14f, 0.7f, flow);
        bool east = p.x > 7300.0f;
        bool upper = p.z < -5700.0f;
        metal::float2 pivot = (p.x < 3500.0f) ? metal::make2(3276.0f, -4989.0f) : (east ? metal::make2(9048.0f, -4722.0f) : (upper ? metal::make2(5071.0f, -7345.0f) : metal::make2(5637.0f, -4207.0f)));
        metal::float2 lateral = (p.x < 3500.0f) ? metal::make2(0.9f, 0.436f) : (east ? metal::make2(0.841f, 0.541f) : (upper ? metal::make2(0.982f, 0.189f) : metal::make2(0.985f, 0.173f)));
        float turbulence = noise3_((p * 0.04f) + metal::make3(0.0f, g.eye.w * 0.45f, 0.0f), noise_tex, repeat_samp);
        float crossflow = metal::dot(p.xz - pivot, lateral) + (1.6f * turbulence);
        float burst = sat(paint.w - 1.0f);
        float seam = noise(metal::make2(crossflow * 0.081f, (p.y * 0.009f) + (g.eye.w * 0.23f)), noise_tex, repeat_samp);
        float rope = noise(metal::make2((crossflow * 0.32f) + seam, (p.y + (31.0f * g.eye.w)) * 0.042f), noise_tex, repeat_samp);
        float lace = noise(metal::make2((crossflow * 0.77f) + (0.33f * seam), (p.y + (47.0f * g.eye.w)) * 0.078f), noise_tex, repeat_samp);
        float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * seam) + (0.38f * rope)) + (0.2f * lace));
        metal::float3 aerated = metal::mix(metal::make3(0.037f, 0.144f, 0.165f), metal::make3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
        float wash = metal::smoothstep(0.034f, 0.29f, paint.y) * flow;
        float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (lace - 0.5f)));
        surface = metal::mix(surface, metal::make3(0.52f, 0.68f, 0.73f) * shade, (wash * breaking) * 0.57f);
        float froth = metal::smoothstep(0.17f, 0.81f, (burst * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, burst);
        float sprayNoise = noise((p.xz * 0.16f) + metal::make2(g.eye.w * 0.83f), noise_tex, repeat_samp);
        float spray = metal::smoothstep(0.22f, 0.76f, sprayNoise + (0.44f * (stream - 0.5f)));
        surface = metal::mix(surface, metal::make3(0.57f, 0.73f, 0.77f) * shade, froth * (0.51f + (0.49f * spray)));
        surface = metal::mix(surface, aerated * metal::mix(0.38f, 1.0f, light_5 * vis_3), plunge);
    }
    if (sunset(g) && (paint.w > 0.5f)) {
        surface = surface * metal::make3(1.03f, 0.67f, 0.84f);
    }
    return tonemap(fog(surface, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume));
}
metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    type_15 const& blocks,
    const _mslBufferSizes& _buffer_sizes
) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::make2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::make3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray(p_59 + metal::make3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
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
        return f5_river(a_8.y, p_42, light_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }
metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
    bool _e90 = no_direct_sun(g);

        return f5_lake(s_22.p, s_22.n, s_22.paint, p_72, dist_16, footprint_1, light_5, vis_3, _e90, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }

void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
}
}


uint32_t ordered(uint32_t bits) {
    return (bits>>31) ? 0x80000000u-(bits&0x7fffffffu) : 0x80000000u+bits;
}
struct Stats {
    unsigned long diffs=0;
    uint32_t maxULP=0;
    void compare(const std::vector<uint32_t>& a,const std::vector<uint32_t>& b) {
        if (a.size()!=b.size()) { std::fprintf(stderr,"event count changed\n"); std::exit(1); }
        for(size_t i=0;i<a.size();i++) {
            if((a[i]&0x7f800000u)==0x7f800000u || (b[i]&0x7f800000u)==0x7f800000u) std::exit(3);
            auto x=ordered(a[i]),y=ordered(b[i]);
            maxULP=std::max(maxULP,x>y ? x-y : y-x);
            if(a[i]!=b[i] && diffs==0) {
                for (int j=0;j<int(a.size());j++) {
                    float x,y; memcpy(&x,&a[j],4); memcpy(&y,&b[j],4);
                    if(x!=y) std::printf("word=%d A=%g B=%g %08x %08x\n",j,x,y,a[j],b[j]);
                }
            }
            diffs+=a[i]!=b[i];
        }
    }
};
template<class A,class B,class C,class Dispatch>
int exercise(const char* lib,int slot,A original,B split,C hand,Dispatch nightDispatch) {
    std::mt19937 rng(218);
    auto unit=[&](){ return (rng()>>8)*(1.f/16777216.f); };
    auto edge=[](float k,int i){ return i%3==0 ? k : nextafterf(k,i%3==1 ? INFINITY : -INFINITY); };
    constexpr float distances[]={95,300,530,675,810,1200,1800,1960,2200,2350,3900};
    constexpr float depths[]={-1.f,0,.16f,.91f,1,4.2f,7};
    constexpr float xs[]={-7936,3276,3500,5071,5637,7300,9048};
    const float3 sunDirs[]={{.63f,.92f,.42f},{-.46f,.162f,-1.f},{-.285f,-.038128457f,-1.f},{-.46f,.162f,-1.f}};
    constexpr float power[]={1,.24f,0,0};
    constexpr int count=8192;
    Stats control,candidate;
    faceMask=0; sceneCalls=cityCalls=misses=washCalls=0;
    int peaks[4]={},dry=0,negative=0,high=0,night=0;
    for(int i=0;i<count;++i) {
        int period=slot==0 ? (i/7)%4 : slot==1 ? 0 : slot==2 ? 1 : 3;
        float d=edge(distances[(i/3)%11],i);
        float t=i%5==0 ? edge(.5f/.24f,i) : unit()*4096;
        float x=edge(xs[(i/3)%7],i);
        float z=x<0 ? 4905.2f+unit()*12.f : edge(-5700.f,i/7);
        float3 p={x,i%4==0 ? 738.f : unit()*970.f-12.f,z};
        float flow=i%4==0 ? edge(.95f,i) : unit();
        float falls=i%5==0 ? edge(.5f,i) : unit()*2.f;
        Surface s={{unit()*d*.3f,-.65f*d,unit()*d*.6f},{.1f,(i&1)?-1.f:1.f,.07f},{flow,unit()*3,unit()*6,falls}};
        float rt=(i%8==0 ? 0.f : 1.f), mirrored=(i%9==0 ? 1.f : 0.f);
        Globals g={{unit()*120-60,unit()*40+1,unit()*96-48,t},{x-2,p.y+120,z-20,mirrored},
                   {0,0,0,power[period]},{rt,0,0,0},{0,0,0,period==2 ? 23.f : 0.f},{unit(),0,0,0}};
        g.sun.xyz=metal::normalize(sunDirs[period]);
        bedHeight=p.y-edge(depths[(i/3)%7],i);
        dry+=bedHeight>p.y; high+=p.y==738.f;
        cityDistance=i%2==0 ? edge(850.f,i) : unit()*850;
        faceY=edge((i/33)%2==0 ? -.5f : .5f,i/11);
        tintW=i%5==0 ? -1.f : i%7==0 ? 1.f : 0.f;
        hitWeight=unit();
        float fp=unit()*6,light=unit()*1.25f,vis=unit()*1.1f;
        float3 ray={.3f,edge(0.f,i),.8f};
        float4 riverPaint=s.paint;
        riverPaint.y=(i%3 ? -1.f : 1.f)*edge(.9f,i);
        negative+=riverPaint.y<0;
        if(nightDispatch(g)!=(period==3)) return 4;
        night+=nightDispatch(g);
        auto run=[&](auto path) {
            events.clear();
            path(s,p,d,fp,light,vis,g,riverPaint,ray);
        };
        if(i%5==0) {
            run(original);
            s.p=g.eye.xyz+metal::reflect(g.sun.xyz,capturedNormal)*d;
        }
        run(original);
        peaks[period]+=alignment>=.99f;
        auto reference=events;
        run(split);
        control.compare(reference,events);
        run(hand);
        candidate.compare(reference,events);
    }
    std::printf("%s N=%d nightDispatch=%d (nonreachable helpers also stress-tested) peaks[day,dusk,twilight,night]=%d/%d/%d/%d dry=%d y738=%d wallNeg=%d faceMask=%d washCalls=%d A/split changed=%lu maxULP=%u A/on changed=%lu maxULP=%u\n",
        lib,count,night,peaks[0],peaks[1],peaks[2],peaks[3],dry,high,negative,faceMask,washCalls,
        control.diffs,control.maxULP,candidate.diffs,candidate.maxULP);
    if(!sceneCalls || !misses || cityCalls==misses || faceMask!=63 || !dry || !high || !negative ||
       (!slot && (!peaks[0] || !peaks[1] || !peaks[2] || !washCalls))) return 2;
    return control.diffs || candidate.diffs;
}
int main() {
    int rc=0;
    rc |= exercise("hardware",0,test_hardware::a::run,test_hardware::s::run,test_hardware::b::run,test_hardware::dispatch);
rc |= exercise("daylight",1,test_daylight::a::run,test_daylight::s::run,test_daylight::b::run,test_daylight::dispatch);
rc |= exercise("clear_dusk",2,test_clear_dusk::a::run,test_clear_dusk::s::run,test_clear_dusk::b::run,test_clear_dusk::dispatch);
rc |= exercise("nocturnal",3,test_nocturnal::a::run,test_nocturnal::s::run,test_nocturnal::b::run,test_nocturnal::dispatch);
rc |= exercise("night",4,test_night::a::run,test_night::s::run,test_night::b::run,test_night::dispatch);

    return rc;
}
