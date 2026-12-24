// Actual 218 FBM, sun, noise and bed expressions. Only the resource calls are doubles.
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
}
using metal::float2; using metal::float3; using metal::float4;

namespace metal {
using int2 = int __attribute__((ext_vector_type(2)));
using uint2 = unsigned __attribute__((ext_vector_type(2)));
int2 makei(int x){return {x,x};}
int2 makei(int x,int y){return {x,y};}
uint2 makeu(unsigned x,unsigned y){return {x,y};}
uint2 makeu(int2 i){return __builtin_convertvector(i,uint2);}
int2 trunc2(float2 p){return __builtin_convertvector(p,int2);}
float2 clamp(float2 x,float2 a,float2 b){return {clamp(x.x,a.x,b.x),clamp(x.y,a.y,b.y)};}
float2 floor(float2 v){return {floorf(v.x),floorf(v.y)};}
float3 floor(float3 v){return {floorf(v.x),floorf(v.y),floorf(v.z)};}
float2 fract(float2 v){return v-floor(v);}
float3 fract(float3 v){return v-floor(v);}
struct float2x2{
    float2 a,b;
    float2x2(float2 x,float2 y):a(x),b(y){}
    float2 operator*(float2 x)const{return a*x.x+b*x.y;}
};
float level(float x){return x;}
}
struct Globals {float4 eye,origin,sun,optics,canopy_origin,climate;};
struct Surface {float3 p,n;float4 paint;};
enum { PERIOD_PURPLE_SKY=1, PERIOD_STRONG_WAVES=16, PERIOD_LIT_WATER=2, PERIOD_COAST_SPRAY=4 };
constexpr float HIGH=3760.f;

unsigned width;
std::vector<uint32_t> trace,addresses;
unsigned firstRead;
void put(float x){
    if(!std::isfinite(x))std::abort();
    uint32_t v; memcpy(&v,&x,4);trace.push_back(v);
}
namespace metal{
template<class T,access A> struct texture2d {
    unsigned get_width(int)const{return width;}
    unsigned get_height(int)const{return width;}
    float4 read(uint2 xy,int lod)const{
        if(xy.x>=width || xy.y>=width || lod)std::abort();
        if(addresses.empty())firstRead=trace.size()/3;
        addresses.push_back(xy.x);addresses.push_back(xy.y);
        float v=float((xy.x*7127u+xy.y*1657u)%11033u)*.247f-72.f;
        return {v,0,0,1};
    }
    float4 sample(sampler,float2 uv,float lod)const{
        put(uv.x);put(uv.y);put(lod);
        return {fract(uv.x*23.3f-uv.y*5.4f),fract(uv.x*.3f+uv.y*11.7f),0,1};
    }
};
}
using Tex = metal::texture2d<float,metal::access::sample>;
using Samp = metal::sampler;
namespace k_hardware {
bool no_direct_sun(
    const Globals& g
) {
    float _e3 = g.sun.w;
    return _e3 <= 0.0f;
}
bool period_has(
    uint bit,
    const Globals& g
) {
    float _e4 = g.canopy_origin.w;
    return (static_cast<uint>(_e4) & bit) != 0u;
}
bool sunset(
    const Globals& g
) {
    bool _e1 = period_has(PERIOD_PURPLE_SKY, g);
    return _e1;
}
bool afterglow(
    const Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}
metal::float2 marine_drift(
    const Globals& g
) {
    metal::float4 _e2 = g.optics;
    return _e2.zw;
}
metal::float3 wind_coord(
    metal::float3 p_8,
    const Globals& g
) {
    bool _e1 = afterglow(g);
    if (_e1) {
        return (p_8 * metal::make3(0.00037f, 0.00064f, 0.00037f)) + metal::make3(0.0f, 42.0f, 3.81f);
    }
    float shear = (p_8.y - 2560.0f) * 0.00034f;
    metal::float2 _e17 = marine_drift(g);
    float _e28 = g.eye.w;
    metal::float3 drift = (metal::make3(9.6f + (shear * 5.0f), 0.25f, -3.2f) * _e28) - (metal::make3(_e17.x, 0.0f, _e17.y) * 1.54f);
    return ((p_8 + drift) * metal::make3(0.00037f, 0.00064f, 0.00037f)) + metal::make3(0.0f, 42.0f, 3.81f);
}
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
float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::make3(3.0f) - (2.0f * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::make2(37.0f, 17.0f) * i_18.z)) + a_10.xy) + metal::make2(0.5f);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::make2(256.0f), metal::level(0.0f));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
}
float mass(
    metal::float3 q_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e1 = noise3_(q_4, noise_tex, repeat_samp);
    float _e6 = noise3_(q_4 * 2.16f, noise_tex, repeat_samp);
    float _e12 = noise3_(q_4 * 4.48f, noise_tex, repeat_samp);
    return ((0.59f * _e1) + (0.26f * _e6)) + (0.125f * _e12);
}
float sun_visibility(
    metal::float3 p_12,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    bool _e1 = no_direct_sun(g);
    if (_e1) {
        return 0.0f;
    }
    if (p_12.y >= HIGH) {
        return 1.0f;
    }
    metal::float4 _e9 = g.sun;
    float _e18 = g.sun.y;
    metal::float3 _e23 = wind_coord(p_12 + (_e9.xyz * metal::max(0.0f, (2600.0f - p_12.y) / _e18)), g);
    float _e26 = mass(_e23, noise_tex, repeat_samp);
    float _e30 = g.climate.x;
    float _e38 = g.climate.x;
    return 1.0f - (metal::smoothstep(0.463f, 0.695f, _e26 + (_e30 * 0.052f)) * (0.43f + (0.058f * _e38)));
}
float fbm(
    metal::float2 p_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 u = {};
    float s_19 = 0.0f;
    float k_1 = 0.53f;
    int i_6 = 0;
    metal::float2x2 r_8 = metal::float2x2(metal::make2(1.58f, 1.29f), metal::make2(-1.29f, 1.58f));
    u = p_4;
    bool loop_init = true;
    while(true) {
        if (!loop_init) {
            int _e33 = i_6;
            i_6 = _e33 + 1;
        }
        loop_init = false;
        int _e15 = i_6;
        if (_e15 < 5) {
        } else {
            break;
        }
        {
            float _e18 = k_1;
            metal::float2 _e19 = u;
            float _e20 = noise(_e19, noise_tex, repeat_samp);
            float _e22 = s_19;
            s_19 = _e22 + (_e18 * _e20);
            metal::float2 _e24 = u;
            u = (r_8 * _e24) + metal::make2(1.43f);
            float _e30 = k_1;
            k_1 = _e30 * 0.5f;
        }
#define LOOP_IS_BOUNDED { volatile bool unpredictable_break_from_loop = false; if (unpredictable_break_from_loop) break; }
        LOOP_IS_BOUNDED
    }
    float _e35 = s_19;
    return _e35;
}
float bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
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
namespace a {
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace s {
inline float f5_bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = f5_bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace h {
inline float f5_bed(
    metal::float2 xz,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv = metal::clamp((xz * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv);
    metal::float2 d = metal::fract(uv);
    // Same four integer texels and triangle diagonal as bed. No filtering or gather.
    metal::uint2 i00 = metal::makeu(m);
    metal::uint2 i10 = metal::makeu(m + metal::makei(1, 0));
    metal::uint2 i01 = metal::makeu(m + metal::makei(0, 1));
    metal::uint2 i11 = metal::makeu(m + metal::makei(1));
    float a = height_tex.read(i00, 0).x;
    float b = height_tex.read(i10, 0).x;
    float c = height_tex.read(i01, 0).x;
    float e = height_tex.read(i11, 0).x;
    return ((d.x + d.y) > 1.0f) ? ((e + ((c - e) * (1.0f - d.x))) + ((b - e) * (1.0f - d.y))) : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = f5_bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace p {
inline float f5_bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
        float _e442 = f5_bed(p_72.xz, height_tex);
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);

        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
}
namespace k_daylight {
bool no_direct_sun(
    const Globals& g
) {
    return false;
}
bool period_has(
    uint bit,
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
bool afterglow(
    const Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}
metal::float2 marine_drift(
    const Globals& g
) {
    metal::float4 _e2 = g.optics;
    return _e2.zw;
}
metal::float3 wind_coord(
    metal::float3 p_8,
    const Globals& g
) {
    bool _e1 = afterglow(g);
    if (_e1) {
        return (p_8 * metal::make3(0.00037f, 0.00064f, 0.00037f)) + metal::make3(0.0f, 42.0f, 3.81f);
    }
    float shear = (p_8.y - 2560.0f) * 0.00034f;
    metal::float2 _e17 = marine_drift(g);
    float _e28 = g.eye.w;
    metal::float3 drift = (metal::make3(9.6f + (shear * 5.0f), 0.25f, -3.2f) * _e28) - (metal::make3(_e17.x, 0.0f, _e17.y) * 1.54f);
    return ((p_8 + drift) * metal::make3(0.00037f, 0.00064f, 0.00037f)) + metal::make3(0.0f, 42.0f, 3.81f);
}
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
float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::make3(3.0f) - (2.0f * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::make2(37.0f, 17.0f) * i_18.z)) + a_10.xy) + metal::make2(0.5f);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::make2(256.0f), metal::level(0.0f));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
}
float mass(
    metal::float3 q_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e1 = noise3_(q_4, noise_tex, repeat_samp);
    float _e6 = noise3_(q_4 * 2.16f, noise_tex, repeat_samp);
    float _e12 = noise3_(q_4 * 4.48f, noise_tex, repeat_samp);
    return ((0.59f * _e1) + (0.26f * _e6)) + (0.125f * _e12);
}
float sun_visibility(
    metal::float3 p_12,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    bool _e1 = no_direct_sun(g);
    if (_e1) {
        return 0.0f;
    }
    if (p_12.y >= HIGH) {
        return 1.0f;
    }
    metal::float4 _e9 = g.sun;
    float _e18 = g.sun.y;
    metal::float3 _e23 = wind_coord(p_12 + (_e9.xyz * metal::max(0.0f, (2600.0f - p_12.y) / _e18)), g);
    float _e26 = mass(_e23, noise_tex, repeat_samp);
    float _e30 = g.climate.x;
    float _e38 = g.climate.x;
    return 1.0f - (metal::smoothstep(0.463f, 0.695f, _e26 + (_e30 * 0.052f)) * (0.43f + (0.058f * _e38)));
}
float fbm(
    metal::float2 p_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 u = {};
    float s_19 = 0.0f;
    float k_1 = 0.53f;
    int i_6 = 0;
    metal::float2x2 r_8 = metal::float2x2(metal::make2(1.58f, 1.29f), metal::make2(-1.29f, 1.58f));
    u = p_4;
    bool loop_init = true;
    while(true) {
        if (!loop_init) {
            int _e33 = i_6;
            i_6 = _e33 + 1;
        }
        loop_init = false;
        int _e15 = i_6;
        if (_e15 < 5) {
        } else {
            break;
        }
        {
            float _e18 = k_1;
            metal::float2 _e19 = u;
            float _e20 = noise(_e19, noise_tex, repeat_samp);
            float _e22 = s_19;
            s_19 = _e22 + (_e18 * _e20);
            metal::float2 _e24 = u;
            u = (r_8 * _e24) + metal::make2(1.43f);
            float _e30 = k_1;
            k_1 = _e30 * 0.5f;
        }
#define LOOP_IS_BOUNDED { volatile bool unpredictable_break_from_loop = false; if (unpredictable_break_from_loop) break; }
        LOOP_IS_BOUNDED
    }
    float _e35 = s_19;
    return _e35;
}
float bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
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
namespace a {
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace s {
inline float f5_bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = f5_bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace h {
inline float f5_bed(
    metal::float2 xz,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv = metal::clamp((xz * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv);
    metal::float2 d = metal::fract(uv);
    // Same four integer texels and triangle diagonal as bed. No filtering or gather.
    metal::uint2 i00 = metal::makeu(m);
    metal::uint2 i10 = metal::makeu(m + metal::makei(1, 0));
    metal::uint2 i01 = metal::makeu(m + metal::makei(0, 1));
    metal::uint2 i11 = metal::makeu(m + metal::makei(1));
    float a = height_tex.read(i00, 0).x;
    float b = height_tex.read(i10, 0).x;
    float c = height_tex.read(i01, 0).x;
    float e = height_tex.read(i11, 0).x;
    return ((d.x + d.y) > 1.0f) ? ((e + ((c - e) * (1.0f - d.x))) + ((b - e) * (1.0f - d.y))) : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = f5_bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace p {
inline float f5_bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
        float _e442 = f5_bed(p_72.xz, height_tex);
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);

        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
}
namespace k_clear_dusk {
bool no_direct_sun(
    const Globals& g
) {
    return false;
}
bool period_has(
    uint bit,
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
bool afterglow(
    const Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}
metal::float2 marine_drift(
    const Globals& g
) {
    metal::float4 _e2 = g.optics;
    return _e2.zw;
}
metal::float3 wind_coord(
    metal::float3 p_8,
    const Globals& g
) {
    bool _e1 = afterglow(g);
    if (_e1) {
        return (p_8 * metal::make3(0.00037f, 0.00064f, 0.00037f)) + metal::make3(0.0f, 42.0f, 3.81f);
    }
    float shear = (p_8.y - 2560.0f) * 0.00034f;
    metal::float2 _e17 = marine_drift(g);
    float _e28 = g.eye.w;
    metal::float3 drift = (metal::make3(9.6f + (shear * 5.0f), 0.25f, -3.2f) * _e28) - (metal::make3(_e17.x, 0.0f, _e17.y) * 1.54f);
    return ((p_8 + drift) * metal::make3(0.00037f, 0.00064f, 0.00037f)) + metal::make3(0.0f, 42.0f, 3.81f);
}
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
float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::make3(3.0f) - (2.0f * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::make2(37.0f, 17.0f) * i_18.z)) + a_10.xy) + metal::make2(0.5f);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::make2(256.0f), metal::level(0.0f));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
}
float mass(
    metal::float3 q_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e1 = noise3_(q_4, noise_tex, repeat_samp);
    float _e6 = noise3_(q_4 * 2.16f, noise_tex, repeat_samp);
    float _e12 = noise3_(q_4 * 4.48f, noise_tex, repeat_samp);
    return ((0.59f * _e1) + (0.26f * _e6)) + (0.125f * _e12);
}
float sun_visibility(
    metal::float3 p_12,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    bool _e1 = no_direct_sun(g);
    if (_e1) {
        return 0.0f;
    }
    if (p_12.y >= HIGH) {
        return 1.0f;
    }
    metal::float4 _e9 = g.sun;
    float _e18 = g.sun.y;
    metal::float3 _e23 = wind_coord(p_12 + (_e9.xyz * metal::max(0.0f, (2600.0f - p_12.y) / _e18)), g);
    float _e26 = mass(_e23, noise_tex, repeat_samp);
    float _e30 = 0.0f;
    float _e38 = 0.0f;
    return 1.0f - (metal::smoothstep(0.463f, 0.695f, _e26 + (_e30 * 0.052f)) * (0.43f + (0.058f * _e38)));
}
float fbm(
    metal::float2 p_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 u = {};
    float s_19 = 0.0f;
    float k_1 = 0.53f;
    int i_6 = 0;
    metal::float2x2 r_8 = metal::float2x2(metal::make2(1.58f, 1.29f), metal::make2(-1.29f, 1.58f));
    u = p_4;
    bool loop_init = true;
    while(true) {
        if (!loop_init) {
            int _e33 = i_6;
            i_6 = _e33 + 1;
        }
        loop_init = false;
        int _e15 = i_6;
        if (_e15 < 5) {
        } else {
            break;
        }
        {
            float _e18 = k_1;
            metal::float2 _e19 = u;
            float _e20 = noise(_e19, noise_tex, repeat_samp);
            float _e22 = s_19;
            s_19 = _e22 + (_e18 * _e20);
            metal::float2 _e24 = u;
            u = (r_8 * _e24) + metal::make2(1.43f);
            float _e30 = k_1;
            k_1 = _e30 * 0.5f;
        }
#define LOOP_IS_BOUNDED { volatile bool unpredictable_break_from_loop = false; if (unpredictable_break_from_loop) break; }
        LOOP_IS_BOUNDED
    }
    float _e35 = s_19;
    return _e35;
}
float bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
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
namespace a {
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace s {
inline float f5_bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = f5_bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace h {
inline float f5_bed(
    metal::float2 xz,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv = metal::clamp((xz * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv);
    metal::float2 d = metal::fract(uv);
    // Same four integer texels and triangle diagonal as bed. No filtering or gather.
    metal::uint2 i00 = metal::makeu(m);
    metal::uint2 i10 = metal::makeu(m + metal::makei(1, 0));
    metal::uint2 i01 = metal::makeu(m + metal::makei(0, 1));
    metal::uint2 i11 = metal::makeu(m + metal::makei(1));
    float a = height_tex.read(i00, 0).x;
    float b = height_tex.read(i10, 0).x;
    float c = height_tex.read(i01, 0).x;
    float e = height_tex.read(i11, 0).x;
    return ((d.x + d.y) > 1.0f) ? ((e + ((c - e) * (1.0f - d.x))) + ((b - e) * (1.0f - d.y))) : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = f5_bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace p {
inline float f5_bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
        float _e442 = f5_bed(p_72.xz, height_tex);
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);

        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
}
namespace k_nocturnal {
bool no_direct_sun(
    const Globals& g
) {
    float _e3 = g.sun.w;
    return _e3 <= 0.0f;
}
bool period_has(
    uint bit,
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
bool afterglow(
    const Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}
metal::float2 marine_drift(
    const Globals& g
) {
    metal::float4 _e2 = g.optics;
    return _e2.zw;
}
metal::float3 wind_coord(
    metal::float3 p_8,
    const Globals& g
) {
    bool _e1 = afterglow(g);
    if (_e1) {
        return (p_8 * metal::make3(0.00037f, 0.00064f, 0.00037f)) + metal::make3(0.0f, 42.0f, 3.81f);
    }
    float shear = (p_8.y - 2560.0f) * 0.00034f;
    metal::float2 _e17 = marine_drift(g);
    float _e28 = g.eye.w;
    metal::float3 drift = (metal::make3(9.6f + (shear * 5.0f), 0.25f, -3.2f) * _e28) - (metal::make3(_e17.x, 0.0f, _e17.y) * 1.54f);
    return ((p_8 + drift) * metal::make3(0.00037f, 0.00064f, 0.00037f)) + metal::make3(0.0f, 42.0f, 3.81f);
}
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
float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::make3(3.0f) - (2.0f * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::make2(37.0f, 17.0f) * i_18.z)) + a_10.xy) + metal::make2(0.5f);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::make2(256.0f), metal::level(0.0f));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
}
float mass(
    metal::float3 q_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e1 = noise3_(q_4, noise_tex, repeat_samp);
    float _e6 = noise3_(q_4 * 2.16f, noise_tex, repeat_samp);
    float _e12 = noise3_(q_4 * 4.48f, noise_tex, repeat_samp);
    return ((0.59f * _e1) + (0.26f * _e6)) + (0.125f * _e12);
}
float sun_visibility(
    metal::float3 p_12,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    bool _e1 = no_direct_sun(g);
    if (_e1) {
        return 0.0f;
    }
    if (p_12.y >= HIGH) {
        return 1.0f;
    }
    metal::float4 _e9 = g.sun;
    float _e18 = g.sun.y;
    metal::float3 _e23 = wind_coord(p_12 + (_e9.xyz * metal::max(0.0f, (2600.0f - p_12.y) / _e18)), g);
    float _e26 = mass(_e23, noise_tex, repeat_samp);
    float _e30 = g.climate.x;
    float _e38 = g.climate.x;
    return 1.0f - (metal::smoothstep(0.463f, 0.695f, _e26 + (_e30 * 0.052f)) * (0.43f + (0.058f * _e38)));
}
float fbm(
    metal::float2 p_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 u = {};
    float s_19 = 0.0f;
    float k_1 = 0.53f;
    int i_6 = 0;
    metal::float2x2 r_8 = metal::float2x2(metal::make2(1.58f, 1.29f), metal::make2(-1.29f, 1.58f));
    u = p_4;
    bool loop_init = true;
    while(true) {
        if (!loop_init) {
            int _e33 = i_6;
            i_6 = _e33 + 1;
        }
        loop_init = false;
        int _e15 = i_6;
        if (_e15 < 5) {
        } else {
            break;
        }
        {
            float _e18 = k_1;
            metal::float2 _e19 = u;
            float _e20 = noise(_e19, noise_tex, repeat_samp);
            float _e22 = s_19;
            s_19 = _e22 + (_e18 * _e20);
            metal::float2 _e24 = u;
            u = (r_8 * _e24) + metal::make2(1.43f);
            float _e30 = k_1;
            k_1 = _e30 * 0.5f;
        }
#define LOOP_IS_BOUNDED { volatile bool unpredictable_break_from_loop = false; if (unpredictable_break_from_loop) break; }
        LOOP_IS_BOUNDED
    }
    float _e35 = s_19;
    return _e35;
}
float bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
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
namespace a {
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace s {
inline float f5_bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = f5_bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace h {
inline float f5_bed(
    metal::float2 xz,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv = metal::clamp((xz * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv);
    metal::float2 d = metal::fract(uv);
    // Same four integer texels and triangle diagonal as bed. No filtering or gather.
    metal::uint2 i00 = metal::makeu(m);
    metal::uint2 i10 = metal::makeu(m + metal::makei(1, 0));
    metal::uint2 i01 = metal::makeu(m + metal::makei(0, 1));
    metal::uint2 i11 = metal::makeu(m + metal::makei(1));
    float a = height_tex.read(i00, 0).x;
    float b = height_tex.read(i10, 0).x;
    float c = height_tex.read(i01, 0).x;
    float e = height_tex.read(i11, 0).x;
    return ((d.x + d.y) > 1.0f) ? ((e + ((c - e) * (1.0f - d.x))) + ((b - e) * (1.0f - d.y))) : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = f5_bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace p {
inline float f5_bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
        float _e442 = f5_bed(p_72.xz, height_tex);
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);

        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
}
namespace k_night {
bool no_direct_sun(
    const Globals& g
) {
    float _e3 = g.sun.w;
    return _e3 <= 0.0f;
}
bool period_has(
    uint bit,
    const Globals& g
) {
    float _e4 = g.canopy_origin.w;
    return (static_cast<uint>(_e4) & bit) != 0u;
}
bool sunset(
    const Globals& g
) {
    bool _e1 = period_has(PERIOD_PURPLE_SKY, g);
    return _e1;
}
bool afterglow(
    const Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}
metal::float2 marine_drift(
    const Globals& g
) {
    metal::float4 _e2 = g.optics;
    return _e2.zw;
}
metal::float3 wind_coord(
    metal::float3 p_8,
    const Globals& g
) {
    bool _e1 = afterglow(g);
    if (_e1) {
        return (p_8 * metal::make3(0.00037f, 0.00064f, 0.00037f)) + metal::make3(0.0f, 42.0f, 3.81f);
    }
    float shear = (p_8.y - 2560.0f) * 0.00034f;
    metal::float2 _e17 = marine_drift(g);
    float _e28 = g.eye.w;
    metal::float3 drift = (metal::make3(9.6f + (shear * 5.0f), 0.25f, -3.2f) * _e28) - (metal::make3(_e17.x, 0.0f, _e17.y) * 1.54f);
    return ((p_8 + drift) * metal::make3(0.00037f, 0.00064f, 0.00037f)) + metal::make3(0.0f, 42.0f, 3.81f);
}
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
float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::make3(3.0f) - (2.0f * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::make2(37.0f, 17.0f) * i_18.z)) + a_10.xy) + metal::make2(0.5f);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::make2(256.0f), metal::level(0.0f));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
}
float mass(
    metal::float3 q_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e1 = noise3_(q_4, noise_tex, repeat_samp);
    float _e6 = noise3_(q_4 * 2.16f, noise_tex, repeat_samp);
    float _e12 = noise3_(q_4 * 4.48f, noise_tex, repeat_samp);
    return ((0.59f * _e1) + (0.26f * _e6)) + (0.125f * _e12);
}
float sun_visibility(
    metal::float3 p_12,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    bool _e1 = no_direct_sun(g);
    if (_e1) {
        return 0.0f;
    }
    if (p_12.y >= HIGH) {
        return 1.0f;
    }
    metal::float4 _e9 = g.sun;
    float _e18 = g.sun.y;
    metal::float3 _e23 = wind_coord(p_12 + (_e9.xyz * metal::max(0.0f, (2600.0f - p_12.y) / _e18)), g);
    float _e26 = mass(_e23, noise_tex, repeat_samp);
    float _e30 = g.climate.x;
    float _e38 = g.climate.x;
    return 1.0f - (metal::smoothstep(0.463f, 0.695f, _e26 + (_e30 * 0.052f)) * (0.43f + (0.058f * _e38)));
}
float fbm(
    metal::float2 p_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 u = {};
    float s_19 = 0.0f;
    float k_1 = 0.53f;
    int i_6 = 0;
    metal::float2x2 r_8 = metal::float2x2(metal::make2(1.58f, 1.29f), metal::make2(-1.29f, 1.58f));
    u = p_4;
    bool loop_init = true;
    while(true) {
        if (!loop_init) {
            int _e33 = i_6;
            i_6 = _e33 + 1;
        }
        loop_init = false;
        int _e15 = i_6;
        if (_e15 < 5) {
        } else {
            break;
        }
        {
            float _e18 = k_1;
            metal::float2 _e19 = u;
            float _e20 = noise(_e19, noise_tex, repeat_samp);
            float _e22 = s_19;
            s_19 = _e22 + (_e18 * _e20);
            metal::float2 _e24 = u;
            u = (r_8 * _e24) + metal::make2(1.43f);
            float _e30 = k_1;
            k_1 = _e30 * 0.5f;
        }
#define LOOP_IS_BOUNDED { volatile bool unpredictable_break_from_loop = false; if (unpredictable_break_from_loop) break; }
        LOOP_IS_BOUNDED
    }
    float _e35 = s_19;
    return _e35;
}
float bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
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
namespace a {
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace s {
inline float f5_bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = f5_bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace h {
inline float f5_bed(
    metal::float2 xz,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv = metal::clamp((xz * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv);
    metal::float2 d = metal::fract(uv);
    // Same four integer texels and triangle diagonal as bed. No filtering or gather.
    metal::uint2 i00 = metal::makeu(m);
    metal::uint2 i10 = metal::makeu(m + metal::makei(1, 0));
    metal::uint2 i01 = metal::makeu(m + metal::makei(0, 1));
    metal::uint2 i11 = metal::makeu(m + metal::makei(1));
    float a = height_tex.read(i00, 0).x;
    float b = height_tex.read(i10, 0).x;
    float c = height_tex.read(i01, 0).x;
    float e = height_tex.read(i11, 0).x;
    return ((d.x + d.y) > 1.0f) ? ((e + ((c - e) * (1.0f - d.x))) + ((b - e) * (1.0f - d.y))) : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = f5_bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
namespace p {
inline float f5_bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::makeu(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::make2(0.5f * edge), metal::make2(0.0f), metal::make2(edge - 0.001f));
    metal::int2 m = metal::trunc2(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::makeu(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::makeu(m + metal::makei(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::makeu(m + metal::makei(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::makeu(m + metal::makei(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}
void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
        float _e442 = f5_bed(p_72.xz, height_tex);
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
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);

        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);
}
}
}

using PathFn=void(*)(Surface,float3,float,float,const Globals&,Tex,Samp,Tex);
using Predicate=bool(*)(const Globals&);
int exerciseSchedule(const char* lib,std::initializer_list<PathFn> paths,Predicate sunset,Predicate afterglow){
    std::mt19937 rng(219);
    auto unit=[&](){return (rng()>>8)*(1.f/16777216.f);};
    constexpr unsigned widths[]={1024,1025,1537,4097,8193};
    constexpr float edge[]={-32000,-24576,-24575.998f,0,24575.998f,24576,32000};
    int bad[4]={},lower=0,upper=0,diag=0,guard=0,cloud=0,dusk=0,purple=0,sunsetN=0,afterN=0,moved=0;
    for(int i=0;i<8192;i++){
        width=widths[i%5];
        float3 p={unit()*58000.f-29000.f,unit()*4500.f,unit()*58000.f-29000.f};
        if(i%4==0){p.x=edge[i%7];p.z=edge[(i/7)%7];}
        if(i%8==1){p.x=p.z=24576.f/float(width-1);}
        if(i%9==0)p.y=738.f;
        if(i%9==1)p.y=nextafterf(HIGH,-INFINITY);
        if(i%9==2)p.y=HIGH;
        Globals g={};
        g.eye.w=unit()*9120.f;
        int period=(i/7)%4;
        g.sun={.42f,period==1?.162f:.23f,-.76f,period==0?1.f:period==1?.24f:0.f};
        g.canopy_origin.w=period==2?23.f:0.f;
        g.optics.z=unit();g.optics.w=-unit();g.climate.x=unit();
        dusk+=g.sun.w==.24f;purple+=(unsigned(g.canopy_origin.w)&1u)!=0;
        sunsetN+=sunset(g);afterN+=afterglow(g);
        Surface s={{unit()*250,-1-unit()*130,unit()*360},{.1f,i%2?1.f:-1.f,.05f},{unit(),unit(),unit()*6.f,unit()}};
        float d=metal::length(s.p),fp=.3f+unit()*5.f;
        std::vector<uint32_t> ref,addr;
        unsigned pos=0;int variant=0;
        for(auto call:paths){
            trace.clear();addresses.clear();
            call(s,p,d,fp,g,Tex{},Samp{},Tex{});
            if(addresses.size()!=8 || (trace.size()!=51 && trace.size()!=60))std::abort();
            if(!variant){
                ref=trace;addr=addresses;pos=firstRead;
                guard+=pos==15;cloud+=pos==18;
                float e=float(width-1);
                auto delta=metal::fract(metal::clamp(p.xz*(e/49152.f)+float2(.5f*e),float2(0.f),float2(e-.001f)));
                lower+=delta.x+delta.y<1.f;upper+=delta.x+delta.y>1.f;diag+=delta.x+delta.y==1.f;
            }else{
                if(ref!=trace || addr!=addresses || firstRead+(variant==3?10:0)!=pos){
                    if(!bad[variant]++)std::printf("mismatch sample=%d variant=%d at=%ld/%zu pos=%u/%u\n",i,variant,
                       long(std::mismatch(ref.begin(),ref.end(),trace.begin(),trace.end()).first-ref.begin()),ref.size(),pos,firstRead);
                }
                moved+=variant==3 && firstRead+10==pos;
            }
            ++variant;
        }
    }
    std::printf("%s N=8192 host split/address/prefetch mismatch=%d/%d/%d lower/diagonal/upper=%d/%d/%d beforeRead15/18=%d/%d moved10=%d sunW.24=%d purpleFlag=%d sunset=%d afterglow=%d\n",
        lib,bad[1],bad[2],bad[3],lower,diag,upper,guard,cloud,moved,dusk,purple,sunsetN,afterN);
    return bad[1] || bad[2] || bad[3] || !lower || !upper || !diag || !guard || !dusk || !purple ||
        guard+cloud!=8192 || moved!=8192 || (!std::strcmp(lib,"hardware") && (!sunsetN || !afterN));
}
int main(){
    int rc=0;
    rc |= exerciseSchedule("hardware", {k_hardware::a::test, k_hardware::s::test, k_hardware::h::test, k_hardware::p::test}, k_hardware::sunset, k_hardware::afterglow);
rc |= exerciseSchedule("daylight", {k_daylight::a::test, k_daylight::s::test, k_daylight::h::test, k_daylight::p::test}, k_daylight::sunset, k_daylight::afterglow);
rc |= exerciseSchedule("clear_dusk", {k_clear_dusk::a::test, k_clear_dusk::s::test, k_clear_dusk::h::test, k_clear_dusk::p::test}, k_clear_dusk::sunset, k_clear_dusk::afterglow);
rc |= exerciseSchedule("nocturnal", {k_nocturnal::a::test, k_nocturnal::s::test, k_nocturnal::h::test, k_nocturnal::p::test}, k_nocturnal::sunset, k_nocturnal::afterglow);
rc |= exerciseSchedule("night", {k_night::a::test, k_night::s::test, k_night::h::test, k_night::p::test}, k_night::sunset, k_night::afterglow);

    return rc;
}
