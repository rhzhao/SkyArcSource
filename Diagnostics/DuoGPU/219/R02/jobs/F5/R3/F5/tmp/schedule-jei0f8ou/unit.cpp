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
struct Surface {float part;};
enum { PERIOD_PURPLE_SKY=1, PERIOD_STRONG_WAVES=16, PERIOD_LIT_WATER=2, PERIOD_COAST_SPRAY=4 };
constexpr float HIGH=3760.f;
float2 marine_drift(const Globals& g){return {g.eye.w,-g.eye.w};}
unsigned width;
std::vector<uint32_t> trace;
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
        trace.push_back(xy.x);trace.push_back(xy.y);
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
inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float s = fbm(p.xz * 0.00073f, noise_tex, repeat_samp);
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    return noSun ? 1.0f : ((0.9f + (0.1f * s)) * vis);
}
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float light_5;
    if (7.0f == s_22.part) {
        light_5 = f5_lake_light(p_72, _e90, g, noise_tex, repeat_samp);
    } else {
        float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
        light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    }
    
return light_5;
}
}
namespace b {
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
inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    // Derive each coordinate from the previous one. Keep all five octaves.
    metal::float2x2 r = metal::float2x2(metal::make2(1.58f, 1.29f), metal::make2(-1.29f, 1.58f));
    metal::float2 u0 = p.xz * 0.00073f;
    metal::float2 u1 = (r * u0) + metal::make2(1.43f);
    metal::float2 u2 = (r * u1) + metal::make2(1.43f);
    metal::float2 u3 = (r * u2) + metal::make2(1.43f);
    metal::float2 u4 = (r * u3) + metal::make2(1.43f);
    float n0 = noise(u0, noise_tex, repeat_samp);
    float n1 = noise(u1, noise_tex, repeat_samp);
    float n2 = noise(u2, noise_tex, repeat_samp);
    float n3 = noise(u3, noise_tex, repeat_samp);
    float n4 = noise(u4, noise_tex, repeat_samp);
    // Original visibility owns both guards, wind_coord and the three noise3_ calls.
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    float k = 0.53f;
    float s = 0.0f + (k * n0);
    k = k * 0.5f;
    s = s + (k * n1);
    k = k * 0.5f;
    s = s + (k * n2);
    k = k * 0.5f;
    s = s + (k * n3);
    k = k * 0.5f;
    s = s + (k * n4);
    return noSun ? 1.0f : ((0.9f + (0.1f * s)) * vis);
}
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float light_5;
    if (7.0f == s_22.part) {
        light_5 = f5_lake_light(p_72, _e90, g, noise_tex, repeat_samp);
    } else {
        float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
        light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    }
    
return light_5;
}
}
namespace a {
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
return light_5;
}
}
float height(int n,float2 p){return n==0?bed(p,Tex{}):n==1?s::f5_bed(p,Tex{}):b::f5_bed(p,Tex{});}
float light(int n,Surface s,float3 p,const Globals& g){
    return n==0?a::test(s,p,g,Tex{},Samp{}):n==1?s::test(s,p,g,Tex{},Samp{}):b::test(s,p,g,Tex{},Samp{});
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
inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float s = fbm(p.xz * 0.00073f, noise_tex, repeat_samp);
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    return noSun ? 1.0f : ((0.9f + (0.1f * s)) * vis);
}
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float light_5;
    if (7.0f == s_22.part) {
        light_5 = f5_lake_light(p_72, _e90, g, noise_tex, repeat_samp);
    } else {
        float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
        light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    }
    
return light_5;
}
}
namespace b {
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
inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    // Derive each coordinate from the previous one. Keep all five octaves.
    metal::float2x2 r = metal::float2x2(metal::make2(1.58f, 1.29f), metal::make2(-1.29f, 1.58f));
    metal::float2 u0 = p.xz * 0.00073f;
    metal::float2 u1 = (r * u0) + metal::make2(1.43f);
    metal::float2 u2 = (r * u1) + metal::make2(1.43f);
    metal::float2 u3 = (r * u2) + metal::make2(1.43f);
    metal::float2 u4 = (r * u3) + metal::make2(1.43f);
    float n0 = noise(u0, noise_tex, repeat_samp);
    float n1 = noise(u1, noise_tex, repeat_samp);
    float n2 = noise(u2, noise_tex, repeat_samp);
    float n3 = noise(u3, noise_tex, repeat_samp);
    float n4 = noise(u4, noise_tex, repeat_samp);
    // Original visibility owns both guards, wind_coord and the three noise3_ calls.
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    float k = 0.53f;
    float s = 0.0f + (k * n0);
    k = k * 0.5f;
    s = s + (k * n1);
    k = k * 0.5f;
    s = s + (k * n2);
    k = k * 0.5f;
    s = s + (k * n3);
    k = k * 0.5f;
    s = s + (k * n4);
    return noSun ? 1.0f : ((0.9f + (0.1f * s)) * vis);
}
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float light_5;
    if (7.0f == s_22.part) {
        light_5 = f5_lake_light(p_72, _e90, g, noise_tex, repeat_samp);
    } else {
        float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
        light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    }
    
return light_5;
}
}
namespace a {
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
return light_5;
}
}
float height(int n,float2 p){return n==0?bed(p,Tex{}):n==1?s::f5_bed(p,Tex{}):b::f5_bed(p,Tex{});}
float light(int n,Surface s,float3 p,const Globals& g){
    return n==0?a::test(s,p,g,Tex{},Samp{}):n==1?s::test(s,p,g,Tex{},Samp{}):b::test(s,p,g,Tex{},Samp{});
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
inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float s = fbm(p.xz * 0.00073f, noise_tex, repeat_samp);
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    return noSun ? 1.0f : ((0.9f + (0.1f * s)) * vis);
}
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float light_5;
    if (7.0f == s_22.part) {
        light_5 = f5_lake_light(p_72, _e90, g, noise_tex, repeat_samp);
    } else {
        float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
        light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    }
    
return light_5;
}
}
namespace b {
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
inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    // Derive each coordinate from the previous one. Keep all five octaves.
    metal::float2x2 r = metal::float2x2(metal::make2(1.58f, 1.29f), metal::make2(-1.29f, 1.58f));
    metal::float2 u0 = p.xz * 0.00073f;
    metal::float2 u1 = (r * u0) + metal::make2(1.43f);
    metal::float2 u2 = (r * u1) + metal::make2(1.43f);
    metal::float2 u3 = (r * u2) + metal::make2(1.43f);
    metal::float2 u4 = (r * u3) + metal::make2(1.43f);
    float n0 = noise(u0, noise_tex, repeat_samp);
    float n1 = noise(u1, noise_tex, repeat_samp);
    float n2 = noise(u2, noise_tex, repeat_samp);
    float n3 = noise(u3, noise_tex, repeat_samp);
    float n4 = noise(u4, noise_tex, repeat_samp);
    // Original visibility owns both guards, wind_coord and the three noise3_ calls.
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    float k = 0.53f;
    float s = 0.0f + (k * n0);
    k = k * 0.5f;
    s = s + (k * n1);
    k = k * 0.5f;
    s = s + (k * n2);
    k = k * 0.5f;
    s = s + (k * n3);
    k = k * 0.5f;
    s = s + (k * n4);
    return noSun ? 1.0f : ((0.9f + (0.1f * s)) * vis);
}
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float light_5;
    if (7.0f == s_22.part) {
        light_5 = f5_lake_light(p_72, _e90, g, noise_tex, repeat_samp);
    } else {
        float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
        light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    }
    
return light_5;
}
}
namespace a {
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
return light_5;
}
}
float height(int n,float2 p){return n==0?bed(p,Tex{}):n==1?s::f5_bed(p,Tex{}):b::f5_bed(p,Tex{});}
float light(int n,Surface s,float3 p,const Globals& g){
    return n==0?a::test(s,p,g,Tex{},Samp{}):n==1?s::test(s,p,g,Tex{},Samp{}):b::test(s,p,g,Tex{},Samp{});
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
inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float s = fbm(p.xz * 0.00073f, noise_tex, repeat_samp);
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    return noSun ? 1.0f : ((0.9f + (0.1f * s)) * vis);
}
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float light_5;
    if (7.0f == s_22.part) {
        light_5 = f5_lake_light(p_72, _e90, g, noise_tex, repeat_samp);
    } else {
        float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
        light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    }
    
return light_5;
}
}
namespace b {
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
inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    // Derive each coordinate from the previous one. Keep all five octaves.
    metal::float2x2 r = metal::float2x2(metal::make2(1.58f, 1.29f), metal::make2(-1.29f, 1.58f));
    metal::float2 u0 = p.xz * 0.00073f;
    metal::float2 u1 = (r * u0) + metal::make2(1.43f);
    metal::float2 u2 = (r * u1) + metal::make2(1.43f);
    metal::float2 u3 = (r * u2) + metal::make2(1.43f);
    metal::float2 u4 = (r * u3) + metal::make2(1.43f);
    float n0 = noise(u0, noise_tex, repeat_samp);
    float n1 = noise(u1, noise_tex, repeat_samp);
    float n2 = noise(u2, noise_tex, repeat_samp);
    float n3 = noise(u3, noise_tex, repeat_samp);
    float n4 = noise(u4, noise_tex, repeat_samp);
    // Original visibility owns both guards, wind_coord and the three noise3_ calls.
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    float k = 0.53f;
    float s = 0.0f + (k * n0);
    k = k * 0.5f;
    s = s + (k * n1);
    k = k * 0.5f;
    s = s + (k * n2);
    k = k * 0.5f;
    s = s + (k * n3);
    k = k * 0.5f;
    s = s + (k * n4);
    return noSun ? 1.0f : ((0.9f + (0.1f * s)) * vis);
}
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float light_5;
    if (7.0f == s_22.part) {
        light_5 = f5_lake_light(p_72, _e90, g, noise_tex, repeat_samp);
    } else {
        float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
        light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    }
    
return light_5;
}
}
namespace a {
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
return light_5;
}
}
float height(int n,float2 p){return n==0?bed(p,Tex{}):n==1?s::f5_bed(p,Tex{}):b::f5_bed(p,Tex{});}
float light(int n,Surface s,float3 p,const Globals& g){
    return n==0?a::test(s,p,g,Tex{},Samp{}):n==1?s::test(s,p,g,Tex{},Samp{}):b::test(s,p,g,Tex{},Samp{});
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
inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float s = fbm(p.xz * 0.00073f, noise_tex, repeat_samp);
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    return noSun ? 1.0f : ((0.9f + (0.1f * s)) * vis);
}
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float light_5;
    if (7.0f == s_22.part) {
        light_5 = f5_lake_light(p_72, _e90, g, noise_tex, repeat_samp);
    } else {
        float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
        light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    }
    
return light_5;
}
}
namespace b {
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
inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    // Derive each coordinate from the previous one. Keep all five octaves.
    metal::float2x2 r = metal::float2x2(metal::make2(1.58f, 1.29f), metal::make2(-1.29f, 1.58f));
    metal::float2 u0 = p.xz * 0.00073f;
    metal::float2 u1 = (r * u0) + metal::make2(1.43f);
    metal::float2 u2 = (r * u1) + metal::make2(1.43f);
    metal::float2 u3 = (r * u2) + metal::make2(1.43f);
    metal::float2 u4 = (r * u3) + metal::make2(1.43f);
    float n0 = noise(u0, noise_tex, repeat_samp);
    float n1 = noise(u1, noise_tex, repeat_samp);
    float n2 = noise(u2, noise_tex, repeat_samp);
    float n3 = noise(u3, noise_tex, repeat_samp);
    float n4 = noise(u4, noise_tex, repeat_samp);
    // Original visibility owns both guards, wind_coord and the three noise3_ calls.
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    float k = 0.53f;
    float s = 0.0f + (k * n0);
    k = k * 0.5f;
    s = s + (k * n1);
    k = k * 0.5f;
    s = s + (k * n2);
    k = k * 0.5f;
    s = s + (k * n3);
    k = k * 0.5f;
    s = s + (k * n4);
    return noSun ? 1.0f : ((0.9f + (0.1f * s)) * vis);
}
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float light_5;
    if (7.0f == s_22.part) {
        light_5 = f5_lake_light(p_72, _e90, g, noise_tex, repeat_samp);
    } else {
        float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
        light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    }
    
return light_5;
}
}
namespace a {
float test(Surface s_22,float3 p_72,const Globals& g,Tex noise_tex,Samp repeat_samp){
bool _e90 = no_direct_sun(g);
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    
return light_5;
}
}
float height(int n,float2 p){return n==0?bed(p,Tex{}):n==1?s::f5_bed(p,Tex{}):b::f5_bed(p,Tex{});}
float light(int n,Surface s,float3 p,const Globals& g){
    return n==0?a::test(s,p,g,Tex{},Samp{}):n==1?s::test(s,p,g,Tex{},Samp{}):b::test(s,p,g,Tex{},Samp{});
}
}

template<class H,class L>
int exerciseSchedule(const char* lib,H height,L light){
    std::mt19937 rng(219);
    auto unit=[&](){return (rng()>>8)*(1.f/16777216.f);};
    constexpr unsigned widths[]={1024,1025,1537,4097,8193};
    constexpr float edge[]={-32000,-24576,-24575.998f,0,24575.998f,24576,32000};
    int splitBad=0,onBad=0,uvBad=0,valueBad=0,hbad=0,lbad=0,lake=0,cloud=0,guard=0,lower=0,upper=0,diag=0;
    for(int i=0;i<8192;i++){
        width=widths[i%5];
        float3 p={unit()*58000.f-29000.f,unit()*4500.f,unit()*58000.f-29000.f};
        if(i%4==0){p.x=edge[i%7];p.z=edge[(i/7)%7];}
        if(i%8==1){p.x=p.z=24576.f/float(width-1);}
        if(i%9==0)p.y=738.f;
        if(i%9==1)p.y=nextafterf(HIGH,-INFINITY);
        if(i%9==2)p.y=HIGH;
        Globals g={};g.eye.w=unit()*9120.f;g.sun={.42f,i%4==0?.001f:.23f,-.76f,i%3==0?0.f:1.f};
        g.climate.x=unit();
        Surface s={i%5==0?3.5f:7.f};
        lake+=s.part==7.f;
        std::vector<uint32_t> refH,refL;
        for(int variant=0;variant<3;++variant){
            trace.clear();
            put(height(variant,p.xz));
            if(trace.size()!=9)std::abort();
            if(!variant){
                refH=trace;
                float e=float(width-1);
                auto d=metal::fract(metal::clamp(p.xz*(e/49152.f)+float2(.5f*e),float2(0.f),float2(e-.001f)));
                lower+=d.x+d.y<1.f;upper+=d.x+d.y>1.f;diag+=d.x+d.y==1.f;
            }else if(refH!=trace)++hbad;
            trace.clear();
            put(light(variant,s,p,g));
            if(trace.size()!=16 && trace.size()!=25)std::abort();
            if(!variant){
                refL=trace;cloud+=trace.size()==25;guard+=trace.size()==16;
            }else if(refL!=trace){
                splitBad+=variant==1;onBad+=variant==2;
                uvBad+=trace.size()!=refL.size() || !std::equal(trace.begin(),trace.end()-1,refL.begin());
                valueBad+=trace.back()!=refL.back();
                if(lbad++==0){
                    auto j=std::mismatch(trace.begin(),trace.end(),refL.begin(),refL.end()).first-trace.begin();
                    std::printf("first light divergence i=%d variant=%d at=%ld/%zu A=%08x B=%08x\n",i,variant,long(j),refL.size(),j<refL.size()?refL[j]:0,j<trace.size()?trace[j]:0);
                }
            }
        }
    }
    std::printf("%s N=8192 A/split/on bed mismatch=%d lower/diagonal/upper=%d/%d/%d light mismatch=%d lake=%d original_other=%d 5/8-sample paths=%d/%d\n",
                lib,hbad,lower,diag,upper,lbad,lake,8192-lake,guard,cloud);
    std::printf("light splitBad=%d onBad=%d UV/LOD=%d output=%d\n",splitBad,onBad,uvBad,valueBad);
    return hbad || lbad || !lower || !upper || !diag || !guard;
}
int main(){
    int rc=0;
    rc |= exerciseSchedule("hardware",k_hardware::height,k_hardware::light);
rc |= exerciseSchedule("daylight",k_daylight::height,k_daylight::light);
rc |= exerciseSchedule("clear_dusk",k_clear_dusk::height,k_clear_dusk::light);
rc |= exerciseSchedule("nocturnal",k_nocturnal::height,k_nocturnal::light);
rc |= exerciseSchedule("night",k_night::height,k_night::light);

    return rc;
}
