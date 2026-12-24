#include "shim.h"
#include <random>
#include <vector>
using metal::operator*;
namespace metal{float3 ddx,ddy;}Tally tally;float g_salt;
struct Lane{metal::float4 inner[2];};struct type_15{int x;};struct _mslBufferSizes{int x;};
struct Globals{metal::float4 controls,eye,flap,optics,origin,power,sun;Lane pavement;};
struct Surface {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::packed_float3 local;
    float part;
    metal::float2 occlusion;
};
struct F1Surface {
    metal::float4 color;
    bool complete;
};

struct Acc{unsigned long long h=1469598103934665603ull;float s=0;int n=0;};unsigned long long trace;
inline void put(Acc&a,float v){unsigned b;memcpy(&b,&v,4);a.h=(a.h^b)*1099511628211ull;a.h^=a.h>>29;a.s+=v*(.37f+.11f*(a.n%7));a.n++;}
inline void put(Acc&a,int v){put(a,(float)v);}inline void put(Acc&a,unsigned v){put(a,(float)v);}inline void put(Acc&a,bool v){put(a,v?1.f:0.f);}
inline void put(Acc&a,const metal::float2&v){for(int i=0;i<2;i++)put(a,(float)v[i]);}
inline void put(Acc&a,const metal::float3&v){for(int i=0;i<3;i++)put(a,(float)v[i]);}
inline void put(Acc&a,const metal::float4&v){for(int i=0;i<4;i++)put(a,(float)v[i]);}
template<class T,metal::access A>void put(Acc&a,const metal::texture2d<T,A>&t){put(a,(int)t.id);}
template<class T,metal::access A>void put(Acc&a,const metal::depth2d<T,A>&t){put(a,(int)t.id+50);}
inline void put(Acc&a,const metal::sampler&){put(a,7);}inline void put(Acc&a,const Globals&){put(a,9);}
inline void put(Acc&a,const type_15&t){put(a,t.x);}inline void put(Acc&a,const _mslBufferSizes&t){put(a,t.x);}
inline void put(Acc&a,const Surface&s){put(a,s.p);put(a,s.n);put(a,s.paint);put(a,s.local);put(a,s.part);put(a,s.occlusion);}
#ifdef SMOOTH
inline float unit(const Acc&a,int i){return .5f+.5f*sinf(a.s+i);}
#else
inline float unit(const Acc&a,int i){return ((a.h>>(i*12+8))&4095)/4096.f;}
#endif
template<class R>struct Out;
template<>struct Out<bool>{static bool of(const Acc&a){return unit(a,0)>.5f;}};
template<>struct Out<float>{static float of(const Acc&a){return unit(a,0);}};
template<>struct Out<metal::float2>{static metal::float2 of(const Acc&a){return metal::mk_float2(unit(a,0),unit(a,1));}};
template<>struct Out<metal::float3>{static metal::float3 of(const Acc&a){return metal::mk_float3(unit(a,0),unit(a,1),unit(a,2));}};
template<>struct Out<metal::float4>{static metal::float4 of(const Acc&a){return metal::mk_float4(unit(a,0),unit(a,1),unit(a,2),unit(a,3));}};
template<class R,class...A>R call(int id,const A&...v){Acc a;put(a,id);(put(a,v),...);trace=(trace^a.h)*1099511628211ull;return Out<R>::of(a);}
struct Res{metal::float4 c;unsigned long long t;};
static metal::texture2d<float> T0,T1,T2,T3,T4;static metal::depth2d<float> D0,D1,D2;static metal::sampler S0;static type_15 X0,X1,X2;static _mslBufferSizes BS;
constant uint PERIOD_PURPLE_SKY = 1u;
constant uint PERIOD_LIT_WATER = 2u;
constant uint PERIOD_COAST_SPRAY = 4u;
constant uint PERIOD_SUNSET_RIDGES = 8u;
constant uint PERIOD_STRONG_WAVES = 16u;
template<class...A>float bed(A...a){return call<float>(100,a...);}
template<class...A>float building_eclipse(A...a){return call<float>(101,a...);}
template<class...A>metal::float3 city_floor(A...a){return call<metal::float3>(102,a...);}
template<class...A>metal::float3 city_reflection(A...a){return call<metal::float3>(103,a...);}
template<class...A>metal::float3 crags(A...a){return call<metal::float3>(104,a...);}
template<class...A>float crown_sun(A...a){return call<float>(105,a...);}
template<class...A>float detail_sun(A...a){return call<float>(106,a...);}
template<class...A>float district_shadow(A...a){return call<float>(107,a...);}
template<class...A>metal::float3 facade_glass(A...a){return call<metal::float3>(108,a...);}
template<class...A>float fbm(A...a){return call<float>(109,a...);}
template<class...A>float flight_sun(A...a){return call<float>(110,a...);}
template<class...A>metal::float3 fog(A...a){return call<metal::float3>(111,a...);}
template<class...A>float gear_contact(A...a){return call<float>(112,a...);}
template<class...A>metal::float2 gradient(A...a){return call<metal::float2>(113,a...);}
template<class...A>metal::float3 ground_radiance(A...a){return call<metal::float3>(114,a...);}
template<class...A>metal::float4 hills(A...a){return call<metal::float4>(115,a...);}
template<class...A>metal::float3 horizon(A...a){return call<metal::float3>(116,a...);}
template<class...A>metal::float3 land_radiance(A...a){return call<metal::float3>(117,a...);}
template<class...A>metal::float3 neighbourhood(A...a){return call<metal::float3>(118,a...);}
template<class...A>metal::float3 night_scene(A...a){return call<metal::float3>(119,a...);}
template<class...A>float noise(A...a){return call<float>(120,a...);}
template<class...A>float noise3_(A...a){return call<float>(121,a...);}
template<class...A>metal::float3 packet(A...a){return call<metal::float3>(122,a...);}
template<class...A>metal::float3 park_turf(A...a){return call<metal::float3>(123,a...);}
template<class...A>bool period_has(A...a){return call<bool>(124,a...);}
template<class...A>metal::float3 resort_sand(A...a){return call<metal::float3>(125,a...);}
template<class...A>metal::float3 rock_face(A...a){return call<metal::float3>(126,a...);}
template<class...A>metal::float2 rotate(A...a){return call<metal::float2>(127,a...);}
template<class...A>metal::float3 runway(A...a){return call<metal::float3>(128,a...);}
template<class...A>float shore_wash(A...a){return call<float>(129,a...);}
template<class...A>metal::float3 sky_from(A...a){return call<metal::float3>(130,a...);}
template<class...A>float slab_finish(A...a){return call<float>(131,a...);}
template<class...A>metal::float4 snowpack(A...a){return call<metal::float4>(132,a...);}
template<class...A>metal::float3 street_contact(A...a){return call<metal::float3>(133,a...);}
template<class...A>metal::float3 sunColor(A...a){return call<metal::float3>(134,a...);}
template<class...A>float sun_visibility(A...a){return call<float>(135,a...);}
template<class...A>bool sunset(A...a){return call<bool>(136,a...);}
template<class...A>metal::float3 surface_swell(A...a){return call<metal::float3>(137,a...);}
template<class...A>metal::float4 tonemap(A...a){return call<metal::float4>(138,a...);}
template<class...A>float town_sun(A...a){return call<float>(139,a...);}
template<class...A>float twilight(A...a){return call<float>(140,a...);}
template<class...A>float water_light(A...a){return call<float>(141,a...);}
template<class...A>metal::float3 water_radiance(A...a){return call<metal::float3>(142,a...);}
template<class...A>metal::float3 window_sky(A...a){return call<metal::float3>(143,a...);}
float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}

float curb_line(
    float distance,
    float half_width,
    float pixel
) {
    float radius_2 = metal::max(0.012f, pixel * 0.5f);
    float _e14 = sat(half_width / radius_2);
    return (1.0f - metal::smoothstep(half_width - radius_2, half_width + radius_2, metal::abs(distance))) * _e14;
}

bool architectural_surface(
    float part
) {
    return (((((part == 1.0f) || (part == 3.0f)) || (part == 3.5f)) || (part == 8.0f)) || (part == 9.0f)) || (part == 85.0f);
}

bool at_night(
    constant Globals& g
) {
    return false;
}

bool no_direct_sun(
    constant Globals& g
) {
    return false;
}

metal::float3 district_normal(
    metal::float3 raw,
    metal::float3 p_36,
    bool relative,
    constant Globals& g
) {
    metal::float3 _e3 = metal::dfdy(p_36);
    metal::float3 _e4 = metal::dfdx(p_36);
    metal::float3 f_6 = metal::cross(_e3, _e4);
    if (metal::all(metal::abs(raw - metal::mk_float3(0.6f, -0.8f, 0.0f)) < metal::mk_float3(0.0001f))) {
        metal::float3 normal_2 = f_6 * metal::rsqrt(metal::max(0.000000000000000001f, metal::dot(f_6, f_6)));
        metal::float4 _e24 = g.eye;
        metal::float4 _e28 = g.origin;
        return (metal::dot(normal_2, relative ? -(p_36) : ((_e24.xyz + _e28.xyz) - p_36)) >= 0.0f) ? normal_2 : -(normal_2);
    }
    return metal::normalize(raw);
}

metal::float4 kovik_pane(
    float k_3
) {
    metal::float2 pitch = metal::mk_float2(2.39f, 3.36f);
    metal::float2 halfPane = metal::mk_float2(0.285f, 0.295f);
    if (k_3 == 54.0f) {
        pitch = metal::mk_float2(2.08f, 3.32f);
        halfPane = metal::mk_float2(0.282f, 0.325f);
    }
    if (k_3 == 55.0f) {
        pitch = metal::mk_float2(2.66f, 3.32f);
        halfPane = metal::mk_float2(0.226f, 0.283f);
    }
    if (k_3 == 57.0f) {
        pitch.x = 3.64f;
        halfPane = metal::mk_float2(0.385f, 0.31f);
    }
    if (k_3 == 58.0f) {
        pitch = metal::mk_float2(3.24f, 4.48f);
        halfPane = metal::mk_float2(0.377f, 0.35f);
    }
    if (k_3 == 59.0f) {
        pitch = metal::mk_float2(1.62f, 4.06f);
        halfPane = metal::mk_float2(0.455f, 0.363f);
    }
    metal::float2 _e48 = pitch;
    metal::float2 _e49 = halfPane;
    return metal::mk_float4(_e48, _e49);
}
namespace REF{
metal::float3 district_road(
    float tag,
    metal::float3 a_7,
    metal::float3 p_39,
    float fp_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 tile = {};
    metal::float3 color_4 = {};
    float center_2 = {};
    float stripe = {};
    float _e7 = noise(p_39.xz * 0.43f, noise_tex, repeat_samp);
    float grain_1 = metal::mix(_e7, 0.5f, metal::smoothstep(0.6f, 2.0f, fp_4));
    float _e16 = noise(p_39.xz * 0.017f, noise_tex, repeat_samp);
    float near_1 = 1.0f - metal::smoothstep(0.4f, 1.8f, fp_4);
    metal::float2 st = a_7.xy;
    if (tag == 27.0f) {
        bool flagstone = a_7.z > 8.0f;
        bool promenade = a_7.z > 4.0f;
        bool brick = a_7.z < 2.6f;
        metal::float2 spacing = promenade ? (flagstone ? metal::mk_float2(0.51f, 0.88f) : metal::mk_float2(0.65f, 1.1f)) : (brick ? metal::mk_float2(1.72f, 2.31f) : metal::mk_float2(0.88f, 1.37f));
        tile = st * spacing;
        float _e53 = tile.y;
        float _e60 = tile.x;
        tile.x = _e60 + (0.5f * metal::fract(metal::floor(_e53) * 0.5f));
        metal::float2 _e62 = tile;
        metal::float2 seam = metal::abs(metal::fract(_e62) - metal::mk_float2(0.5f));
        float _e72 = curb_line(metal::min(seam.x, seam.y), 0.027f, fp_4);
        float grout = 0.31f * _e72;
        float _e84 = curb_line((metal::abs(st.y) - (a_7.z * 0.5f)) - 0.13f, 0.13f, fp_4);
        if (metal::abs(a_7.z - 8.5f) < 0.01f) {
            float _e96 = curb_line(metal::abs(st.y) - 3.55f, 0.25f, fp_4);
            float _e102 = curb_line(metal::abs(st.y) - 3.05f, 0.07f, fp_4);
            float _e112 = curb_line(metal::fract(st.x / 11.0f) - 0.5f, 0.011f, fp_4 / 11.0f);
            metal::float3 stone_1 = metal::mix(metal::mk_float3(0.441f, 0.453f, 0.435f), metal::mk_float3(0.139f, 0.158f, 0.173f), _e96);
            return metal::mix(stone_1, metal::mk_float3(0.58f, 0.341f, 0.175f), _e102) * (((0.91f + (0.16f * grain_1)) + (0.09f * _e16)) - (near_1 * (grout + (0.23f * _e112))));
        }
        metal::float3 paving_1 = promenade ? (flagstone ? metal::mk_float3(0.506f, 0.437f, 0.326f) : metal::mk_float3(0.425f, 0.43f, 0.414f)) : (brick ? metal::mk_float3(0.36f, 0.235f, 0.172f) : metal::mk_float3(0.446f, 0.423f, 0.361f));
        float _e168 = curb_line((metal::abs(st.y) - (a_7.z * 0.5f)) + 0.52f, 0.126f, fp_4);
        metal::float3 c_26 = paving_1 * (((0.87f + (0.18f * grain_1)) + (0.12f * _e16)) + (near_1 * ((0.16f * _e84) - grout)));
        return metal::mix(c_26, metal::mk_float3(0.733f, 0.528f, 0.222f), (_e168 * near_1) * (promenade ? 0.79f : 0.19f));
    }
    float half_road = metal::max(1.0f, a_7.z * 0.5f) - 0.57f;
    bool minor = tag == 26.0f;
    bool avenue = a_7.z > 14.5f;
    float lane = avenue ? (half_road * 0.5f) : half_road;
    float lateral = metal::abs(st.y);
    float wheel = metal::abs(metal::fract(lateral / lane) - 0.5f) * lane;
    float _e221 = curb_line(wheel - metal::min(0.764f, 0.241f * lane), 0.26f, fp_4);
    float slope_2 = 1.0f - (0.168f * metal::smoothstep(half_road - 0.47f, half_road + 0.4f, lateral));
    bool quay = avenue && (a_7.z < 19.4f);
    bool narrow = a_7.z < 12.3f;
    bool bus = (a_7.z > 13.2f) && !(avenue);
    color_4 = minor ? metal::mk_float3(0.173f, 0.175f, 0.171f) : metal::mk_float3(0.122f, 0.138f, 0.152f);
    if (quay) {
        color_4 = metal::mk_float3(0.132f, 0.142f, 0.145f);
    }
    if (narrow && !(minor)) {
        color_4 = metal::mk_float3(0.152f, 0.144f, 0.126f);
    }
    if (minor) {
        metal::float2 cobble = metal::fract(st * metal::mk_float2(1.87f, 2.45f));
        float _e276 = curb_line(metal::min(cobble.x, cobble.y), 0.057f, fp_4 * 2.0f);
        metal::float3 _e280 = color_4;
        color_4 = _e280 * (1.0f - ((near_1 * 0.29f) * _e276));
    }
    float _e286 = curb_line((lateral - half_road) + 0.21f, 0.18f, fp_4);
    float _e296 = curb_line(metal::fract(st.x / 27.0f) - 0.5f, 0.021f, fp_4 / 27.0f);
    metal::float3 _e304 = color_4;
    color_4 = _e304 * (1.0f - (_e286 * (0.12f + (0.45f * _e296))));
    if (bus || quay) {
        float bike = 1.0f - metal::smoothstep(1.35f, 1.6f, half_road - lateral);
        metal::float3 _e313 = color_4;
        color_4 = metal::mix(_e313, quay ? metal::mk_float3(0.085f, 0.239f, 0.174f) : metal::mk_float3(0.327f, 0.096f, 0.069f), 0.66f * bike);
    }
    float repair = 1.0f - metal::smoothstep(0.91f, 1.01f, metal::abs(metal::fract((st.x * 0.028f) + (0.009f * grain_1)) - 0.5f) * 2.0f);
    metal::float3 _e351 = color_4;
    color_4 = _e351 * (1.0f - (((0.115f * near_1) * repair) * metal::step(0.69f, _e16)));
    float _e361 = noise((st * metal::mk_float2(0.041f, 0.76f)) + metal::mk_float2(0.26f * _e16), noise_tex, repeat_samp);
    float _e370 = noise(metal::floor(st * metal::mk_float2(0.054f, 0.34f)) + metal::mk_float2(0.047f), noise_tex, repeat_samp);
    metal::float3 _e393 = color_4;
    color_4 = _e393 * (slope_2 * ((((0.73f + (0.31f * _e16)) + (0.18f * grain_1)) - (0.18f * _e221)) + (near_1 * ((0.16f * (_e361 - 0.5f)) + (0.19f * (_e370 - 0.5f))))));
    metal::float3 _e403 = color_4;
    color_4 = _e403 * (0.83f + (0.17f * metal::smoothstep(0.0f, 1.35f, half_road - lateral)));
    if (!(minor)) {
        float _e413 = curb_line(lateral - ((tag == 24.0f) ? 0.187f : 0.0f), 0.095f, fp_4);
        center_2 = _e413;
        float _e417 = curb_line(lateral - half_road, 0.113f, fp_4);
        stripe = _e417;
        if (avenue) {
            float _e421 = curb_line(lateral - lane, 0.096f, fp_4);
            float _e431 = curb_line(metal::fract(st.x / 8.4f) - 0.5f, 0.226f, fp_4 / 8.4f);
            float _e433 = stripe;
            stripe = _e433 + (_e421 * _e431);
        }
        if (tag == 28.0f) {
            center_2 = 0.0f;
            if (avenue) {
                metal::float3 _e438 = color_4;
                color_4 = metal::mix(_e438, metal::mk_float3(0.31f, 0.145f, 0.088f), 0.38f);
            }
            float _e454 = curb_line(metal::fract(st.y / 1.188f) - 0.5f, 0.245f, fp_4 / 1.188f);
            float _e457 = curb_line(lateral, half_road - 0.22f, fp_4);
            stripe = _e454 * _e457;
        }
        if (narrow) {
            float _e468 = curb_line(metal::fract(st.x / 6.0f) - 0.5f, 0.23f, fp_4 / 6.0f);
            float _e469 = center_2;
            center_2 = _e469 * _e468;
        }
        if (quay || bus) {
            float _e476 = curb_line((lateral - half_road) + 1.5f, 0.086f, fp_4);
            float _e477 = stripe;
            stripe = _e477 + _e476;
        }
        float fresh = 0.72f + (0.16f * grain_1);
        metal::float3 _e483 = color_4;
        float _e488 = stripe;
        float _e490 = sat(_e488 * fresh);
        color_4 = metal::mix(_e483, metal::mk_float3(0.94f, 0.94f, 0.86f), _e490);
        metal::float3 _e492 = color_4;
        float _e497 = center_2;
        color_4 = metal::mix(_e492, metal::mk_float3(0.98f, 0.66f, 0.14f), _e497 * fresh);
    }
    metal::float3 _e500 = color_4;
    return _e500;
}

metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_19 = {};
    metal::float2 uv_3 = {};
    metal::float2 w = metal::mk_float2(0.355f, 0.313f);
    metal::float3 glass = {};
    float k_6 = metal::rint(a_8.w);
    c_19 = a_8.xyz;
    if (k_6 == 50.0f) {
        metal::float3 _e12 = park_turf(p_42.xz, noise_tex, repeat_samp);
        return _e12;
    }
    if ((k_6 == 66.0f) || (k_6 == 65.0f)) {
        metal::float2 _e20 = rotate(p_42.xz, 0.13f);
        metal::float2 uv_17 = _e20 * 0.24f;
        metal::float2 gap_1 = metal::abs(metal::fract(uv_17) - metal::mk_float2(0.5f));
        float _e34 = curb_line(metal::min(gap_1.x, gap_1.y), 0.009f, fp_6 * 0.24f);
        metal::float3 _e35 = c_19;
        float _e37 = noise(metal::floor(uv_17), noise_tex, repeat_samp);
        float _e45 = noise(p_42.xz * 1.35f, noise_tex, repeat_samp);
        return _e35 * (((0.93f + (0.09f * _e37)) + (0.05f * _e45)) - ((0.23f * _e34) * (1.0f - metal::smoothstep(0.15f, 1.6f, fp_6))));
    }
    if (k_6 == 67.0f) {
        metal::float2 _e63 = rotate(p_42.xz, 0.06f);
        uv_3 = _e63 * metal::mk_float2(1.14f, 2.6f);
        float _e71 = uv_3.y;
        float _e77 = uv_3.x;
        uv_3.x = _e77 + (0.5f * metal::fmod(metal::floor(_e71), 2.0f));
        metal::float2 _e79 = uv_3;
        metal::float2 gap_2 = metal::abs(metal::fract(_e79 + metal::mk_float2(0.5f)) - metal::mk_float2(0.5f));
        metal::float3 _e88 = c_19;
        metal::float2 _e89 = uv_3;
        float _e91 = noise(metal::floor(_e89), noise_tex, repeat_samp);
        float _e100 = curb_line(metal::min(gap_2.x, gap_2.y), 0.042f, fp_6);
        return _e88 * ((0.83f + (0.27f * _e91)) - ((0.28f * _e100) * (1.0f - metal::smoothstep(0.1f, 0.65f, fp_6))));
    }
    if (k_6 == 48.0f) {
        float _e116 = noise(p_42.xz * 13.0f, noise_tex, repeat_samp);
        float grain_2 = metal::mix(_e116, 0.5f, metal::smoothstep(0.026f, 0.15f, fp_6));
        metal::float3 _e122 = c_19;
        float _e126 = noise(p_42.xz * 0.36f, noise_tex, repeat_samp);
        return _e122 * ((0.79f + (0.24f * _e126)) + (0.19f * grain_2));
    }
    if (k_6 == 46.0f) {
        metal::float2 _e139 = rotate(p_42.xz, 0.25f);
        metal::float2 uv_18 = _e139 * metal::mk_float2(0.74f, 1.57f);
        metal::float2 joint_1 = metal::abs(metal::fract(uv_18) - metal::mk_float2(0.5f));
        float _e152 = noise(p_42.xz * 1.46f, noise_tex, repeat_samp);
        float _e157 = curb_line(metal::min(joint_1.x, joint_1.y), 0.036f, fp_6);
        float _e161 = noise(metal::floor(uv_18) * 0.28f, noise_tex, repeat_samp);
        metal::float3 _e162 = c_19;
        return _e162 * (((0.84f + (0.28f * _e161)) + (0.19f * (_e152 - 0.5f))) - ((0.28f * _e157) * (1.0f - metal::smoothstep(0.25f, 1.0f, fp_6))));
    }
    if ((k_6 >= 24.0f) && (k_6 <= 28.0f)) {
        metal::float3 _e187 = c_19;
        metal::float3 _e188 = district_road(k_6, _e187, p_42, fp_6, noise_tex, repeat_samp);
        return _e188;
    }
    if (k_6 == 31.0f) {
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::mk_float2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::mk_float2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::mk_float3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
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
        metal::float3 river = _e285 ? metal::mk_float3(0.031f, 0.017f, 0.039f) : metal::mk_float3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
    float near_2 = 1.0f - metal::smoothstep(0.35f, 1.8f, fp_6);
    if (((k_6 >= 1.0f) && (k_6 <= 5.0f)) && (metal::abs(n_12.y) < 0.58f)) {
        metal::float2 tangent = metal::normalize(metal::mk_float2(n_12.z, -(n_12.x)) + metal::mk_float2(0.00001f));
        float u_7 = metal::dot(p_42.xz, tangent);
        metal::float2 pitch_2 = (k_6 == 3.0f) ? metal::mk_float2(4.25f, 3.19f) : metal::mk_float2(2.45f, 3.63f);
        float _e366 = curb_line(metal::fract((p_42.y / 14.3f) + 0.028f) - 0.5f, 0.058f, fp_6 / 14.3f);
        float _e379 = curb_line(metal::fract(u_7 / (pitch_2.x * 2.0f)) - 0.5f, 0.071f, fp_6 / (pitch_2.x * 2.0f));
        metal::float2 cells_1 = metal::mk_float2(u_7, p_42.y) / pitch_2;
        metal::float2 panes = metal::abs(metal::fract(cells_1) - metal::mk_float2(0.5f));
        if (k_6 == 2.0f) {
            w = metal::mk_float2(0.332f, 0.31f);
        }
        if (k_6 == 3.0f) {
            w = metal::mk_float2(0.211f, 0.246f);
        }
        if (k_6 == 4.0f) {
            w = metal::mk_float2(0.286f, 0.32f);
        }
        if (k_6 == 5.0f) {
            w = metal::mk_float2(0.401f, 0.362f);
        }
        metal::float3 masonry = (k_6 == 3.0f) ? metal::mk_float3(0.36f, 0.179f, 0.111f) : metal::mk_float3(0.35f, 0.338f, 0.3f);
        metal::float3 _e423 = c_19;
        c_19 = metal::mix(_e423, masonry, (k_6 == 5.0f) ? 0.31f : 0.59f);
        metal::float2 aa_1 = metal::clamp(metal::mk_float2(0.55f * fp_6) / pitch_2, metal::mk_float2(0.005f), metal::mk_float2(0.45f));
        metal::float2 _e439 = w;
        metal::float2 _e441 = w;
        metal::float2 band_2 = metal::mk_float2(1.0f) - metal::smoothstep(_e439 - aa_1, _e441 + aa_1, panes);
        float fade_1 = metal::smoothstep(0.75f, 3.8f, fp_6);
        float _e454 = w.x;
        float _e456 = w.y;
        float mask_1 = metal::mix(band_2.x * band_2.y, (_e454 * _e456) * 4.0f, fade_1);
        metal::float4 _e463 = g.origin;
        metal::float4 _e468 = g.eye;
        metal::float3 dir_2 = metal::reflect(metal::normalize((p_42 - _e463.xyz) - _e468.xyz), n_12);
        metal::float4 _e475 = g.sun;
        float _e478 = sat(metal::dot(n_12, _e475.xyz));
        bool _e481 = no_direct_sun(g);
        float exposure_3 = _e481 ? 0.0f : (_e478 * light_1);
        metal::float3 _e483 = window_sky(p_42, dir_2, exposure_3, g, noise_tex, repeat_samp, twilight_map);
        float _e485 = noise(metal::floor(cells_1), noise_tex, repeat_samp);
        float room = metal::mix(_e485, 0.5f, fade_1);
        float _e496 = noise(metal::floor(cells_1 * metal::mk_float2(0.25f, 0.5f)) + metal::mk_float2(k_6, 12.0f), noise_tex, repeat_samp);
        float _e502 = noise(metal::mk_float2(metal::floor(cells_1.y), k_6 * 7.14f), noise_tex, repeat_samp);
        float lamps = metal::smoothstep(0.589f, 0.78f, ((0.68f * room) + (0.23f * _e496)) + (0.21f * _e502));
        float _e517 = g.sun.w;
        float lit_5 = (1.0f - _e517) * metal::mix(lamps, 0.166f, fade_1);
        metal::float3 shade_3 = metal::mix(metal::mk_float3(1.0f, 0.436f, 0.153f), metal::mk_float3(0.7f, 0.844f, 1.0f), metal::smoothstep(0.39f, 0.87f, _e496 + (0.11f * _e502)));
        float horizonFade = metal::smoothstep(17.0f, 102.0f, p_42.y);
        metal::float4 _e544 = g.origin;
        metal::float4 _e549 = g.eye;
        metal::float3 view = metal::normalize((p_42 - _e544.xyz) - _e549.xyz);
        float _e555 = sat(metal::abs(metal::dot(n_12, view)));
        float grazing = metal::pow(1.0f - _e555, 3.0f);
        metal::float3 coating = metal::mix(metal::mk_float3(0.025f, 0.082f, 0.113f), metal::mk_float3(0.052f, 0.068f, 0.072f), 0.26f + (0.46f * _e502));
        metal::float3 _e573 = c_19;
        glass = (((coating + (_e573 * 0.083f)) * (0.48f + (0.77f * exposure_3))) + (_e483 * (((0.101f + (0.113f * room)) + (0.24f * grazing)) + (0.058f * horizonFade)))) + ((shade_3 * lit_5) * 1.41f);
        if ((a_8.w - k_6) > 0.3125f) {
            metal::float3 _e603 = c_19;
            glass = (((coating + (_e603 * 0.083f)) * (0.52f + (0.53f * exposure_3))) + (_e483 * 0.072f)) + ((shade_3 * lit_5) * 1.41f);
        } else {
            float _e622 = g.optics.x;
            if (((_e622 > 0.5f) && (mask_1 > 0.025f)) && (k_6 != 3.0f)) {
                metal::float3 _e632 = facade_glass(p_42, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                metal::float3 _e633 = glass;
                glass = metal::mix(_e633, _e632, ((k_6 == 1.0f) || (k_6 == 5.0f)) ? 0.69f : 0.42f) + ((shade_3 * lit_5) * 0.54f);
            }
        }
        float _e649 = w.y;
        float _e654 = curb_line(panes.y - _e649, 0.025f, fp_6 / pitch_2.y);
        float _e659 = curb_line(panes.x, 0.012f, fp_6 / pitch_2.x);
        metal::float3 frame = (k_6 == 4.0f) ? metal::mk_float3(0.424f, 0.399f, 0.342f) : metal::mk_float3(0.203f, 0.217f, 0.231f);
        metal::float4 _e673 = g.origin;
        metal::float4 _e678 = g.eye;
        float d_11 = metal::length((p_42 - _e673.xyz) - _e678.xyz);
        metal::float3 _e682 = c_19;
        metal::float3 _e686 = land_radiance(_e682, p_42, n_12, d_11, light_1, 3.5f, metal::mk_float3(0.0f), g, height_tex);
        metal::float3 _e690 = land_radiance(frame, p_42, n_12, d_11, light_1, 3.5f, metal::mk_float3(0.0f), g, height_tex);
        metal::float3 _e691 = glass;
        metal::float3 surface_1 = metal::mix(_e686, _e691, mask_1 * (1.0f - (0.26f * _e659))) * (1.0f - (0.22f * _e654));
        metal::float3 frontage = metal::mix(surface_1, _e690, _e379 * ((k_6 == 3.0f) ? 0.19f : 0.44f)) * (1.0f - (0.27f * _e366));
        float _e727 = noise(metal::floor(cells_1) + metal::mk_float2(0.91f), noise_tex, repeat_samp);
        float lobby = (((1.0f - metal::smoothstep(25.0f, 38.0f, p_42.y)) * mask_1) * near_2) * _e727;
        float _e746 = g.sun.w;
        return (frontage * (0.88f + (0.12f * metal::smoothstep(23.0f, 85.0f, p_42.y)))) + ((metal::mk_float3(0.355f, 0.195f, 0.068f) * lobby) * (1.0f - _e746));
    } else {
        if (((((k_6 == 6.0f) || (k_6 == 12.0f)) || (k_6 == 11.0f)) || (k_6 == 7.0f)) || (k_6 == 19.0f)) {
            float _e768 = noise(p_42.xz * 0.43f, noise_tex, repeat_samp);
            metal::float2 scale = (k_6 == 12.0f) ? metal::mk_float2(2.82f, 3.21f) : metal::mk_float2(0.72f, 1.35f);
            metal::float2 gap_3 = metal::abs(metal::fract(p_42.xz * scale) - metal::mk_float2(0.5f));
            float _e795 = curb_line(metal::min(gap_3.x, gap_3.y), 0.038f, fp_6);
            metal::float3 _e798 = c_19;
            c_19 = _e798 * ((0.86f + (0.19f * _e768)) - ((0.25f * near_2) * _e795));
            if ((k_6 == 6.0f) && (n_12.y > 0.85f)) {
                metal::float2 panels = metal::abs(metal::fract((p_42.xz + metal::mk_float2(p_42.y, 0.0f)) / metal::mk_float2(3.77f, 7.55f)) - metal::mk_float2(0.5f));
                float _e826 = curb_line(metal::min(panels.x, panels.y), 0.052f, fp_6 * 0.23f);
                float _e840 = noise(metal::floor((p_42.xz + metal::mk_float2(p_42.y, 0.0f)) / metal::mk_float2(3.77f, 7.55f)) + metal::mk_float2(0.13f), noise_tex, repeat_samp);
                float _e846 = noise(p_42.xz * 0.23f, noise_tex, repeat_samp);
                float _e852 = noise(p_42.xz * 0.064f, noise_tex, repeat_samp);
                float stain = metal::smoothstep(0.54f, 0.86f, (_e846 * 0.54f) + (_e852 * 0.46f));
                float _e860 = noise(p_42.xz * 0.069f, noise_tex, repeat_samp);
                metal::float3 _e879 = c_19;
                c_19 = _e879 * (((((0.67f + (0.26f * _e860)) + (0.17f * _e768)) - (0.29f * _e826)) + (0.28f * (_e840 - 0.5f))) - (0.27f * stain));
                metal::float3 _e881 = c_19;
                metal::float3 _e882 = c_19;
                float _e895 = noise(metal::mk_float2(metal::floor(p_42.y * 0.51f), 0.2f), noise_tex, repeat_samp);
                c_19 = metal::mix(_e881, _e882.zyx * metal::mk_float3(1.26f, 1.09f, 0.81f), 0.53f * _e895);
            }
            if (k_6 == 19.0f) {
                metal::float2 uv_19 = metal::abs(metal::fract(p_42.xz / metal::mk_float2(2.96f, 12.8f)) - metal::mk_float2(0.5f));
                float _e917 = curb_line(uv_19.x, 0.028f, fp_6 / 3.0f);
                metal::float3 _e924 = c_19;
                c_19 = _e924 + ((metal::mk_float3(0.63f) * _e917) * metal::smoothstep(0.15f, 0.21f, uv_19.y));
            }
            if (k_6 == 11.0f) {
                metal::float3 _e932 = c_19;
                c_19 = _e932 + metal::mk_float3(0.021f, 0.052f, 0.085f);
            }
        } else {
            if (k_6 == 23.0f) {
                metal::float3 _e936 = c_19;
                float _e952 = curb_line(metal::fract((p_42.x + p_42.z) * 0.54f) - 0.5f, 0.063f, fp_6 * 0.54f);
                c_19 = metal::mix(_e936, metal::mk_float3(0.039f, 0.091f, 0.137f), 0.61f * (1.0f - _e952));
            } else {
                if (((k_6 == 13.0f) || (k_6 == 20.0f)) || (k_6 == 21.0f)) {
                    metal::float3 _e966 = c_19;
                    float _e977 = g.sun.w;
                    c_19 = ((k_6 != 13.0f) ? metal::mk_float3(1.0f, 0.22f, 0.07f) : _e966) * (1.0f + (2.7f * (1.0f - _e977)));
                } else {
                    if (((k_6 == 14.0f) || (k_6 == 18.0f)) || (k_6 == 22.0f)) {
                        if ((k_6 == 14.0f) && (n_12.y > 0.8f)) {
                            metal::float2 louver = metal::abs(metal::fract(p_42.xz * 0.237f) - metal::mk_float2(0.5f));
                            float _e1010 = noise(p_42.xz * 0.128f, noise_tex, repeat_samp);
                            float _e1021 = curb_line(metal::length(louver) - 0.24f, 0.097f, fp_6 * 0.237f);
                            metal::float3 _e1025 = c_19;
                            c_19 = _e1025 * ((0.76f + (0.21f * _e1010)) - (0.43f * _e1021));
                        } else {
                            float _e1038 = curb_line(metal::fract(p_42.y * 2.7f) - 0.5f, 0.11f, fp_6 * 2.7f);
                            metal::float3 _e1042 = c_19;
                            c_19 = _e1042 * (1.0f - ((0.19f * near_2) * _e1038));
                        }
                    } else {
                        if (((k_6 == 30.0f) || (k_6 == 9.0f)) || (k_6 == 16.0f)) {
                            float _e1060 = noise((p_42.xz * 0.44f) + metal::mk_float2(p_42.y * 0.24f), noise_tex, repeat_samp);
                            float _e1069 = noise((p_42.xz * 0.96f) - metal::mk_float2(p_42.y * 0.31f), noise_tex, repeat_samp);
                            float _e1073 = noise(p_42.xz * 0.061f, noise_tex, repeat_samp);
                            metal::float3 _e1082 = c_19;
                            c_19 = _e1082 * ((0.53f + (0.63f * _e1060)) + ((0.28f * _e1069) * near_2));
                            if (k_6 == 30.0f) {
                                metal::float3 _e1095 = c_19;
                                c_19 = _e1095 * metal::mix(metal::mk_float3(0.61f, 0.72f, 0.79f), metal::mk_float3(1.25f, 1.0f, 0.72f), _e1073);
                                float _e1100 = sat(n_12.y + 0.18f);
                                metal::float3 _e1105 = c_19;
                                c_19 = _e1105 * (0.64f + (0.36f * _e1100));
                            }
                        } else {
                            if (k_6 == 29.0f) {
                                metal::float3 _e1109 = c_19;
                                c_19 = metal::mix(_e1109, metal::mk_float3(0.015f, 0.046f, 0.069f), metal::smoothstep(0.06f, 0.49f, metal::abs(n_12.y)) * (1.0f - metal::smoothstep(0.74f, 0.99f, metal::abs(n_12.y))));
                            } else {
                                float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y))));
                            }
                        }
                    }
                }
            }
        }
    }
    metal::float3 _e1156 = c_19;
    return _e1156;
}

metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::mk_float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz : metal::mk_float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::mk_float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::mk_float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::mk_float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::mk_float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::mk_float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::mk_float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::mk_float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::mk_float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::mk_float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::mk_float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::mk_float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::mk_float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

metal::float3 kovik_surface(
    float k_5,
    metal::float3 albedo_2,
    metal::float3 p_45,
    metal::float3 n_15,
    float d_3,
    float fp_9,
    float sun_3,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float2 tangent_1 = metal::normalize(metal::mk_float2(n_15.z, -(n_15.x)) + metal::mk_float2(0.00001f));
    float u_9 = metal::dot(p_45.xz, tangent_1);
    if (k_5 == 60.0f) {
        float rib_1 = metal::abs(metal::fract(u_9 * 2.9f) - 0.5f);
        float seam_2 = metal::abs(metal::fract(p_45.y * 4.6f) - 0.5f);
        float detail_1 = 1.0f - metal::smoothstep(0.07f, 0.38f, fp_9);
        float _e45 = noise(metal::floor(metal::mk_float2(u_9 * 2.9f, p_45.y * 4.6f)), noise_tex, repeat_samp);
        float tile_3 = metal::mix(1.0f, ((0.88f + (0.23f * _e45)) - (0.16f * (1.0f - metal::smoothstep(0.02f, 0.13f, seam_2)))) + (0.1f * metal::smoothstep(0.3f, 0.5f, rib_1)), detail_1);
        metal::float3 _e67 = land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
        return _e67;
    }
    if (k_5 == 59.0f) {
        metal::float2 uv_21 = metal::mk_float2(u_9 / 1.62f, (p_45.y - 42.69f) / 4.06f);
        metal::float2 cell_4 = metal::abs(metal::fract(uv_21) - metal::mk_float2(0.5f));
        float _e89 = curb_line(0.5f - cell_4.x, 0.029f, fp_9 * 0.58f);
        float apron_1 = metal::smoothstep(0.36f - metal::min(0.15f, fp_9 * 0.21f), 0.41f + metal::min(0.15f, fp_9 * 0.21f), cell_4.y);
        metal::float3 _e105 = facade_glass(p_45, n_15, albedo_2, sun_3, fp_9, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e109 = noise(metal::floor(uv_21) * 0.47f, noise_tex, repeat_samp);
        metal::float3 glass_3 = _e105 * (0.93f + (0.15f * _e109));
        float band_3 = metal::mix(metal::max(_e89, apron_1), 0.25f, metal::smoothstep(0.32f, 2.1f, fp_9));
        return metal::mix(glass_3, (glass_3 * 0.46f) + (albedo_2 * 0.12f), band_3);
    }
    metal::float4 _e127 = kovik_pane(k_5);
    metal::float2 pitch_3 = _e127.xy;
    metal::float2 halfPane_1 = _e127.zw;
    metal::float2 uv_22 = metal::mk_float2(u_9, p_45.y - 22.25f) / pitch_3;
    metal::float2 f_8 = metal::abs(metal::fract(uv_22) - metal::mk_float2(0.5f));
    metal::float2 aa_3 = metal::clamp(metal::mk_float2(0.47f * fp_9) / pitch_3, metal::mk_float2(0.002f), metal::mk_float2(0.39f));
    metal::float2 cover_2 = metal::mk_float2(1.0f) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);
    metal::float2 surround = metal::mk_float2(1.0f) - metal::smoothstep((halfPane_1 + metal::mk_float2(0.038f)) - aa_3, (halfPane_1 + metal::mk_float2(0.038f)) + aa_3, f_8);
    float avg = (4.0f * halfPane_1.x) * halfPane_1.y;
    float blur_1 = metal::smoothstep(0.49f, 2.44f, fp_9);
    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
    float casing = metal::mix(surround.x * surround.y, avg + 0.074f, blur_1);
    metal::float3 frames = (k_5 >= 57.0f) ? metal::mk_float3(0.075f, 0.084f, 0.085f) : metal::mk_float3(0.64f, 0.605f, 0.518f);
    metal::float2 bars = metal::mk_float2(1.0f) - metal::smoothstep(metal::mk_float2(0.009f) - aa_3, metal::mk_float2(0.017f) + aa_3, f_8);
    float wood_1 = metal::max(bars.x, bars.y) * (1.0f - metal::smoothstep(0.07f, 0.48f, fp_9));
    float lintel = 1.0f - metal::smoothstep(0.01f, 0.043f + metal::min(0.2f, fp_9 * 0.25f), metal::abs(metal::fract(uv_22.y) - 0.168f));
    float _e234 = noise(metal::mk_float2(u_9, p_45.y) * 0.28f, noise_tex, repeat_samp);
    metal::float3 finish_2 = (albedo_2 * (0.92f + (0.16f * _e234))) * (1.0f - ((0.24f * lintel) * (1.0f - blur_1)));
    metal::float3 _e250 = land_radiance(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
    float _e257 = noise(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021f), noise_tex, repeat_samp);
    float cell_5 = metal::mix(_e257, 0.5f, blur_1);
    metal::float4 _e262 = g.sun;
    float _e265 = sat(metal::dot(n_15, _e262.xyz));
    bool _e268 = no_direct_sun(g);
    float facing = _e268 ? 0.0f : (_e265 * sun_3);
    metal::float3 aperture = (metal::mk_float3(0.02f, 0.044f, 0.066f) * (0.56f + cell_5)) * (1.0f + (facing * 0.35f));
    metal::float3 sash = frames * (0.135f + (0.68f * facing));
    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);
}

inline F1Surface f1_forward(
    Surface s_22,
    metal::float3 p_72, metal::float3 n_27, float dist_16, float footprint_1,
    float light_5, float vis_3, metal::float3 c_23,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 finish = {};
    if ((s_22.paint.w >= 47.0f) && (s_22.paint.w <= 53.0f)) {
        if (s_22.paint.w == 51.0f) {
            float d_17 = metal::length(p_72.xz - metal::mk_float2(2462.0f, -3302.0f));
            float _e2222 = g.eye.w;
            float _e2229 = noise(p_72.xz * 0.77f, noise_tex, repeat_samp);
            float ripple_2 = metal::sin(((d_17 * 3.1f) - (_e2222 * 3.8f)) + (_e2229 * 5.0f));
            metal::float3 _e2234 = c_23;
            metal::float3 _e2249 = fog((_e2234 * (0.86f + (0.18f * ripple_2))) + (metal::mk_float3(0.11f) * metal::pow(metal::max(0.0f, ripple_2), 9.0f)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2250 = tonemap(_e2249);
            return F1Surface { _e2250, true };
        }
        if (s_22.paint.w == 52.0f) {
            float _e2260 = g.eye.w;
            float _e2267 = noise3_((p_72 * 0.93f) - metal::mk_float3(0.0f, 4.1f * _e2260, 0.0f), noise_tex, repeat_samp);
            metal::float3 _e2268 = c_23;
            metal::float3 _e2275 = fog(_e2268 * (0.55f + (1.1f * _e2267)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2276 = tonemap(_e2275);
            return F1Surface { _e2276, true };
        }
        if ((s_22.paint.w == 47.0f) || (s_22.paint.w == 53.0f)) {
            metal::float3 _e2286 = c_23;
            float _e2294 = g.sun.w;
            metal::float3 _e2299 = fog(_e2286 * metal::mix(4.2f, 0.79f, metal::smoothstep(0.24f, 0.79f, _e2294)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2300 = tonemap(_e2299);
            return F1Surface { _e2300, true };
        }
        if (s_22.paint.w == 49.0f) {
            metal::float4 _e2308 = g.eye;
            metal::float3 _e2312 = n_27;
            metal::float3 ray_12 = metal::reflect(metal::normalize(s_22.p - _e2308.xyz), _e2312);
            metal::float3 _e2314 = sky_from(p_72, ray_12, g, noise_tex, repeat_samp, twilight_map);
            metal::float3 soft = (_e2314 * 0.092f) + metal::mk_float3(0.008f, 0.012f, 0.018f);
            metal::float3 _e2322 = c_23;
            float _e2324 = n_27.y;
            float _e2325 = sat(_e2324);
            metal::float3 _e2333 = fog(soft + (_e2322 * (0.34f + (0.12f * _e2325))), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2334 = tonemap(_e2333);
            return F1Surface { _e2334, true };
        }
    }
    float material_1 = metal::rint(s_22.paint.w);
    if (material_1 >= 32.0f) {
        if (((s_22.paint.w == 33.0f) || (s_22.paint.w == 34.0f)) || (s_22.paint.w == 35.0f)) {
            bool metal_ = s_22.paint.w == 33.0f;
            metal::float4 _e2427 = g.eye;
            metal::float3 view_1 = metal::normalize(s_22.p - _e2427.xyz);
            metal::float3 _e2431 = n_27;
            metal::float3 ray_13 = metal::reflect(view_1, _e2431);
            metal::float3 _e2433 = n_27;
            float _e2436 = sat(metal::abs(metal::dot(view_1, _e2433)));
            metal::float4 _e2439 = g.sun;
            float _e2442 = sat(metal::dot(ray_13, _e2439.xyz));
            metal::float3 _e2445 = n_27;
            metal::float4 _e2448 = g.sun;
            float _e2451 = sat(metal::dot(_e2445, _e2448.xyz));
            float glint_1 = metal::pow(_e2442, 68.0f) * _e2451;
            float rim_6 = 0.046f + (0.34f * metal::pow(1.0f - _e2436, 4.0f));
            metal::float3 _e2461 = c_23;
            metal::float3 _e2462 = n_27;
            float _e2463 = vis_3;
            metal::float3 _e2466 = c_23;
            metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);
            finish = _e2467;
            if (metal_) {
                float _e2480 = sat(ray_13.y + 0.28f);
                float _e2486 = g.sun.w;
                metal::float3 _e2488 = finish;
                finish = _e2488 + ((metal::mix(metal::mk_float3(0.076f, 0.066f, 0.054f), metal::mk_float3(0.38f, 0.46f, 0.52f), _e2480) * rim_6) * _e2486);
                metal::float3 _e2490 = sunColor(g);
                float _e2493 = vis_3;
                metal::float3 _e2497 = finish;
                finish = _e2497 + ((((_e2490 * glint_1) * light_5) * _e2493) * 0.44f);
            } else {
                if (s_22.paint.w == 35.0f) {
                    float _e2511 = noise((p_72.xz * 2.4f) + metal::mk_float2(p_72.y * 1.8f), noise_tex, repeat_samp);
                    metal::float3 _e2516 = finish;
                    finish = _e2516 * (0.71f + (0.48f * _e2511));
                } else {
                    metal::float3 _e2519 = finish;
                    finish = _e2519 * 0.78f;
                }
            }
            metal::float3 _e2521 = finish;
            metal::float3 _e2523 = fog(_e2521, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2524 = tonemap(_e2523);
            return F1Surface { _e2524, true };
        }
        if (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f)) {
            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
            metal::float3 _e2390 = n_27;
            float _e2391 = vis_3;
            metal::float3 _e2394 = c_23;
            metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
            metal::float3 _e2404 = fog(_e2395 * (1.0f - (0.18f * s_22.occlusion.y)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2405 = tonemap(_e2404);
            return F1Surface { _e2405, true };
        }
        if ((material_1 >= 54.0f) && (material_1 <= 60.0f)) {
            metal::float3 _e2343 = c_23;
            metal::float3 _e2344 = n_27;
            float _e2345 = vis_3;
            metal::float3 _e2347 = kovik_surface(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2349 = fog(_e2347, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2350 = tonemap(_e2349);
            return F1Surface { _e2350, true };
        }
        if (((material_1 == 32.0f) || (material_1 == 37.0f)) || (material_1 == 63.0f)) {
            metal::float3 _e2359 = n_27;
            metal::float3 _e2360 = c_23;
            float _e2361 = vis_3;
            metal::float3 _e2365 = facade_glass(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0f, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2367 = fog(_e2365, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2368 = tonemap(_e2367);
            return F1Surface { _e2368, true };
        }
    }
    metal::float3 _e2526 = n_27;
    float _e2527 = vis_3;
    metal::float3 _e2529 = district_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    c_23 = _e2529;
    if ((((s_22.paint.w >= 24.0f) && (s_22.paint.w <= 28.0f)) || (s_22.paint.w == 46.0f)) || (s_22.paint.w == 48.0f)) {
        metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
        metal::float3 _e2551 = c_23;
        c_23 = _e2551 * _e2549.x;
    }
    float _e2559 = n_27.y;
    if ((((material_1 >= 1.0f) && (material_1 <= 5.0f)) && (metal::abs(_e2559) < 0.58f)) || (s_22.paint.w == 31.0f)) {
        metal::float3 _e2569 = c_23;
        metal::float3 _e2571 = fog(_e2569, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e2572 = tonemap(_e2571);
        return F1Surface { _e2572, true };
    }
    return F1Surface { metal::mk_float4(c_23, 0.0f), false };
}

inline metal::float4 f1_landscape(
    Surface s_22,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_27 = {};
    float vis_3 = 0.0f;
    float jet_1 = 1.0f;
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::mk_float3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
    float exposed = 1.0f;
    metal::float3 reflectedSky = metal::mk_float3(0.0f);
    float contact_1 = 1.0f;
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_72 = (s_22.part == 3.5f) ? (s_22.local + (_e5.xyz + _e9.xyz)) : s_22.local;
    metal::float3 _e22 = district_normal(s_22.n, s_22.local, s_22.part == 3.5f, g);
    n_27 = _e22;
    metal::float4 _e27 = g.eye;
    float dist_16 = metal::length(s_22.p - _e27.xyz);
    metal::float3 _e44 = n_27;
    if ((((s_22.part == 3.5f) && (s_22.paint.w >= 53.9f)) && (s_22.paint.w < 60.1f)) && (metal::dot(_e44, s_22.local) > 0.0f)) {
        metal::float3 _e50 = n_27;
        n_27 = -(_e50);
    }
    metal::float3 _e54 = metal::fwidth(s_22.local);
    float footprint_1 = metal::max(0.01f, metal::length(_e54));
    bool base_5 = s_22.part < 0.5f;
    bool _e60 = at_night(g);
    if (_e60) {
        metal::float3 _e61 = n_27;
        metal::float3 _e62 = night_scene(s_22, p_72, _e61, footprint_1, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        metal::float3 _e64 = fog(_e62, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e65 = tonemap(_e64);
        return _e65;
    }
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_72.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0f) < 710.0f) && (metal::abs(runway_q.y) < 2210.0f);
    if ((base_5 && (dist_16 >= 5180.0f)) && !(airport_2)) {
        metal::float4 _e89 = hills(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
        return _e89;
    }
    bool _e90 = no_direct_sun(g);
    float _e99 = n_27.y;
    float _e108 = g.flap.w;
    float _e115 = g.controls.w;
    float _e122 = g.power.w;
    bool landing_1 = (((airport_2 && (base_5 || ((s_22.part == 1.0f) && (_e99 > 0.9f)))) && (_e108 < 0.5f)) && (_e115 > 0.9f)) && (_e122 < 12.0f);
    if (!(_e90)) {
        float _e128 = flight_sun(s_22.p, g, shadow_tex, shadow_sampler);
        if (landing_1) {
            jet_1 = _e128;
        }
        float _e131 = crown_sun(p_72, dist_16, g, shadow_sampler, leafDepth);
        vis_3 = (landing_1 ? 1.0f : _e128) * _e131;
        if ((((((base_5 || (s_22.part == 1.0f)) || (s_22.part == 7.0f)) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) || (s_22.part == 90.0f)) || (s_22.part == 3.0f)) {
            float _e157 = detail_sun(p_72, dist_16, g, nativeScene);
            float _e158 = vis_3;
            vis_3 = _e158 * _e157;
        }
        float _e163 = g.optics.x;
        if (_e163 < 0.5f) {
            float _e167 = district_shadow(s_22.p, g, shadow_sampler, district_depth);
            float _e168 = vis_3;
            vis_3 = _e168 * _e167;
        } else {
            float _e173 = g.origin.w;
            if (_e173 < 0.5f) {
                float _e176 = town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                float _e177 = vis_3;
                vis_3 = _e177 * _e176;
            }
        }
        if (((s_22.part == 7.0f) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) {
            float _e196 = vis_3;
            vis_3 = _e196 * (1.0f - (0.97f * s_22.occlusion.x));
        }
        bool _e199 = architectural_surface(s_22.part);
        float _e200 = vis_3;
        metal::float3 _e204 = n_27;
        metal::float4 _e207 = g.sun;
        if ((_e199 && (_e200 > 0.04f)) && (metal::dot(_e204, _e207.xyz) > 0.0f)) {
            float _e213 = building_eclipse(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);
            float _e218 = vis_3;
            vis_3 = _e218 * (1.0f - (0.97f * _e213));
        }
    }
    c_23 = s_22.paint.xyz;
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    if (s_22.part == 7.0f) {
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::mk_float4(0.106f, 0.069f, 0.043f, 0.026f), metal::mk_float4(0.198f, 0.276f, 0.236f, 0.406f), metal::mk_float4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mk_float4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mk_float2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::mk_float2(-0.31f, 0.24f) * _e329)) / metal::mk_float2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::mk_float2(0.27f, -0.11f) * _e347)) / metal::mk_float2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mk_float3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mk_float3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mk_float3(0.33f, 0.155f, 0.147f), metal::mk_float3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mk_float3(0.172f, 0.157f, 0.118f), metal::mk_float3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mk_float3(0.009f, 0.033f, 0.046f), metal::mk_float3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::mk_float3(1.0f), metal::mk_float3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mk_float3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::mk_float2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise((p_72.xz - advect) * metal::mk_float2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::mk_float2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::mk_float2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mk_float3(0.5f, 0.36f, 0.51f);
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
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mk_float2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mk_float2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mk_float2(1.04f, 0.41f));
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
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mk_float2(3276.0f, -4989.0f) : (east_1 ? metal::mk_float2(9048.0f, -4722.0f) : (upper_2 ? metal::mk_float2(5071.0f, -7345.0f) : metal::mk_float2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mk_float2(0.9f, 0.436f) : (east_1 ? metal::mk_float2(0.841f, 0.541f) : (upper_2 ? metal::mk_float2(0.982f, 0.189f) : metal::mk_float2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::mk_float3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::mk_float2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::mk_float2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::mk_float2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mk_float3(0.037f, 0.144f, 0.165f), metal::mk_float3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mk_float3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::mk_float2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mk_float3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mk_float3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    } else {
        if (s_22.part < 0.5f) {
            metal::float4 _e1030 = g.pavement.inner[0];
            if (metal::all(metal::abs(runway_q) < _e1030.zw)) {
                float _e1039 = noise(p_72.xz * 0.84f, noise_tex, repeat_samp);
                metal::float3 _e1040 = runway(metal::mk_float3(0.0f), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
                c_23 = _e1040;
                if (dist_16 < 380.0f) {
                    float _e1046 = noise(p_72.xz * 3.31f, noise_tex, repeat_samp);
                    metal::float3 _e1051 = c_23;
                    c_23 = _e1051 * (0.92f + (_e1046 * 0.16f));
                }
                float _e1059 = vis_3;
                vis_3 = _e1059 * (1.0f - (0.97f * s_22.paint.w));
                metal::float3 _e1061 = c_23;
                metal::float3 _e1062 = n_27;
                float _e1063 = vis_3;
                float _e1068 = jet_1;
                float _e1070 = gear_contact(s_22.p, g);
                metal::float3 _e1071 = ground_radiance(_e1061, p_72, _e1062, dist_16, light_5 * _e1063, s_22.part, s_22.paint.xyz, _e1068, _e1070, g, height_tex);
                metal::float3 _e1073 = fog(_e1071, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1074 = tonemap(_e1073);
                return _e1074;
            }
            float _e1088 = fbm((p_72.xz + metal::mk_float2(p_72.y * 0.21f, p_72.y * 0.14f)) * 0.026f, noise_tex, repeat_samp);
            float _e1092 = n_27.y;
            float rock_3 = metal::smoothstep(0.196f, 0.517f, (1.0f - _e1092) + (0.16f * _e1088));
            float _e1102 = fbm(p_72.xz * 0.0031f, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::mk_float3(0.067f, 0.133f, 0.047f), metal::mk_float3(0.36f, 0.32f, 0.137f), _e1102 * _e1102);
            c_23 = metal::mix(fields, metal::mk_float3(0.013f, 0.066f, 0.042f), metal::smoothstep(0.46f, 0.66f, (_e1088 * 0.41f) + (_e1102 * 0.59f)));
            metal::float3 _e1126 = c_23;
            c_23 = metal::mix(_e1126, metal::mk_float3(0.148f, 0.136f, 0.115f) * (0.53f + (_e1088 * 0.97f)), rock_3);
            metal::float3 _e1146 = c_23;
            c_23 = metal::mix(metal::mk_float3(0.61f, 0.467f, 0.261f) * (0.79f + (0.26f * _e1088)), _e1146, metal::smoothstep(0.55f, 5.8f, p_72.y + (2.0f * _e1102)));
            float _e1173 = fbm(metal::mk_float2((p_72.x * 0.031f) + (p_72.z * 0.026f), (p_72.y * 0.064f) + (metal::sin(p_72.z * 0.004f) * 0.66f)), noise_tex, repeat_samp);
            float _e1186 = fbm(metal::mk_float2((p_72.z + (p_72.x * 0.67f)) * 0.018f, (p_72.y * 0.009f) + _e1102), noise_tex, repeat_samp);
            float _e1204 = fbm(metal::mk_float2((p_72.x - p_72.z) * 0.02f, ((p_72.y + (p_72.x * 0.037f)) + (p_72.z * 0.17f)) * 0.151f), noise_tex, repeat_samp);
            metal::float3 _e1212 = c_23;
            c_23 = _e1212 * ((0.4f + (_e1088 * 0.45f)) + (_e1173 * 0.27f));
            metal::float3 _e1223 = c_23;
            c_23 = _e1223 * metal::mix(1.0f, (0.49f + (_e1186 * 0.52f)) + (_e1204 * 0.44f), rock_3);
            float _e1228 = n_27.y;
            float grove = ((1.0f - metal::smoothstep(0.31f, 0.58f, 1.0f - _e1228)) * metal::smoothstep(15.0f, 100.0f, p_72.y)) * (1.0f - metal::smoothstep(760.0f, 1190.0f, p_72.y));
            metal::float3 _e1246 = c_23;
            float _e1254 = noise(p_72.xz * 0.25f, noise_tex, repeat_samp);
            c_23 = metal::mix(_e1246, metal::mk_float3(0.013f, 0.067f, 0.034f) * (0.48f + (_e1254 * 0.91f)), grove * metal::smoothstep(0.32f, 0.65f, _e1102));
            float _e1283 = fbm(metal::mk_float2((((p_72.x * 0.75f) - p_72.z) * 0.0065f) + (_e1102 * 0.82f), (p_72.y + (p_72.z * 0.26f)) * 0.019f), noise_tex, repeat_samp);
            float _e1289 = noise((p_72.xz * 0.134f) + metal::mk_float2(_e1102), noise_tex, repeat_samp);
            float _e1293 = noise(p_72.xz * 0.284f, noise_tex, repeat_samp);
            float canopy = _e1289 + (0.39f * _e1293);
            float local_7 = metal::mix(1.0f, 0.32f + (0.99f * canopy), grove);
            metal::float3 _e1313 = c_23;
            c_23 = _e1313 * ((local_7 * (0.75f + (0.43f * _e1283))) * (0.88f + (0.22f * _e1186)));
            metal::float3 _e1315 = crags(p_72, footprint_1, noise_tex, repeat_samp);
            metal::float3 outcrop = _e1315 * ((0.61f + (0.57f * _e1283)) + (0.35f * _e1088));
            metal::float3 _e1324 = c_23;
            c_23 = metal::mix(_e1324, outcrop, (0.84f * rock_3) * (1.0f - metal::smoothstep(890.0f, 1270.0f, (p_72.y - (400.0f * rock_3)) + ((_e1088 - 0.5f) * 262.0f))));
            metal::float3 _e1351 = c_23;
            c_23 = _e1351 * (1.0f - ((0.19f * metal::smoothstep(0.42f, 0.76f, _e1173)) * rock_3));
            if (p_72.y > SNOW_START) {
                metal::float3 _e1356 = n_27;
                metal::float4 _e1357 = snowpack(p_72, _e1356, _e1088, noise_tex, repeat_samp);
                metal::float3 _e1358 = c_23;
                c_23 = metal::mix(_e1358, _e1357.xyz, _e1357.w);
                exposed = 1.0f - _e1357.w;
            }
            float _e1365 = exposed;
            if ((rock_3 * _e1365) > 0.001f) {
                metal::float3 _e1369 = n_27;
                metal::float3 _e1370 = n_27;
                metal::float3 _e1371 = rock_face(p_72, _e1370, footprint_1, noise_tex, repeat_samp);
                float _e1372 = exposed;
                n_27 = metal::normalize(metal::mix(_e1369, _e1371, rock_3 * _e1372));
            }
            float _e1382 = vis_3;
            vis_3 = _e1382 * (1.0f - (0.97f * s_22.paint.w));
            metal::float3 _e1390 = c_23;
            c_23 = _e1390 * (1.0f - (0.2f * s_22.paint.w));
            float _e1395 = noise(p_72.xz * 0.72f, noise_tex, repeat_samp);
            float _e1399 = noise(p_72.xz * 0.121f, noise_tex, repeat_samp);
            float wetline = (p_72.y + (0.54f * _e1395)) + (0.71f * _e1399);
            if ((p_72.y > 690.0f) && (p_72.y < 1292.0f)) {
                bool west = (((p_72.x + 6800.0f) * (p_72.x + 6800.0f)) + ((p_72.z - 4340.0f) * (p_72.z - 4340.0f))) < 8317440.0f;
                bool east_2 = (((p_72.x - 8920.0f) * (p_72.x - 8920.0f)) + ((p_72.z + 7930.0f) * (p_72.z + 7930.0f))) < 7182400.0f;
                if (west || east_2) {
                    float h_10 = p_72.y - (west ? 738.0f : 1264.0f);
                    float rim_4 = (metal::smoothstep(-1.0f, 0.3f, h_10) * (1.0f - metal::smoothstep(0.75f, 6.8f, h_10 + (_e1399 * 2.0f)))) * 0.88f;
                    metal::float3 gravel = metal::mix(metal::mk_float3(0.14f, 0.127f, 0.095f), metal::mk_float3(0.32f, 0.285f, 0.216f), _e1395);
                    metal::float3 _e1477 = c_23;
                    c_23 = metal::mix(_e1477, gravel * (0.55f + (0.45f * metal::smoothstep(0.2f, 2.1f, h_10))), rim_4);
                }
            }
            float tide = (1.0f - metal::smoothstep(1.0f, 2.48f, wetline)) * metal::smoothstep(-2.5f, 0.0f, p_72.y);
            metal::float3 _e1501 = c_23;
            c_23 = _e1501 * (1.0f - (tide * 0.47f));
            if ((p_72.y < 5.9f) && (dist_16 < 740.0f)) {
                float beach = 1.0f - metal::smoothstep(1.9f, 5.9f, p_72.y);
                metal::float2 _e1517 = rotate(p_72.xz, 0.61f);
                metal::float2 dunes = _e1517 * metal::mk_float2(0.57f, 2.29f);
                float _e1528 = noise(dunes * 0.077f, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07f * _e1399)) + (_e1528 * 6.42f));
                float _e1536 = noise(p_72.xz * 7.25f, noise_tex, repeat_samp);
                float close = 1.0f - metal::smoothstep(0.08f, 0.41f, footprint_1);
                float grain_4 = ((0.28f * (_e1536 - 0.5f)) - (0.33f * metal::smoothstep(0.83f, 0.97f, _e1536))) * close;
                float line_1 = 0.16f * metal::smoothstep(0.66f, 0.81f, _e1395);
                metal::float3 _e1576 = c_23;
                c_23 = _e1576 * (1.0f + ((beach * ((((0.064f * dune) + grain_4) + (0.14f * (_e1399 - 0.5f))) - line_1)) * (1.0f - metal::smoothstep(430.0f, 740.0f, dist_16))));
                metal::float3 _e1584 = c_23;
                c_23 = _e1584 + ((metal::mk_float3(0.004f, 0.012f, 0.02f) * beach) * tide);
            }
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68f, 0.95f, _e1589) * metal::smoothstep(2.0f, 8.0f, p_72.y)) * (1.0f - metal::smoothstep(670.0f, 1010.0f, p_72.y));
            metal::float2 _e1605 = rotate(p_72.xz, 0.417f);
            float _e1612 = noise((_e1605 * metal::mk_float2(0.064f, 0.48f)) + metal::mk_float2(_e1283), noise_tex, repeat_samp);
            float _e1619 = noise((_e1605 * 0.109f) + metal::mk_float2(_e1399 * 0.24f), noise_tex, repeat_samp);
            float _e1624 = noise(_e1605 * metal::mk_float2(0.61f, 1.31f), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43f, 0.8f, ((0.41f * _e1102) + (0.35f * _e1619)) + (0.24f * _e1399));
            metal::float3 turf = metal::mix(metal::mk_float3(0.041f, 0.088f, 0.034f), metal::mk_float3(0.252f, 0.2f, 0.091f), fieldWear);
            metal::float3 _e1645 = c_23;
            c_23 = metal::mix(_e1645, turf, (0.42f * flats) * (1.0f - (0.72f * grove)));
            metal::float3 _e1683 = c_23;
            c_23 = _e1683 * (1.0f + (flats * (((0.34f * (_e1619 - 0.5f)) + ((0.23f * (_e1612 - 0.5f)) * (1.0f - metal::smoothstep(0.6f, 2.2f, footprint_1)))) + ((0.24f * (_e1624 - 0.5f)) * (1.0f - metal::smoothstep(0.18f, 0.8f, footprint_1))))));
            metal::float3 _e1685 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
            metal::float3 _e1686 = c_23;
            metal::float3 _e1687 = n_27;
            metal::float3 _e1688 = neighbourhood(_e1686, p_72, footprint_1, _e1687, noise_tex, repeat_samp);
            c_23 = _e1688;
            float _e1692 = n_27.y;
            float lotMask = metal::smoothstep(0.87f, 0.98f, _e1692) * metal::smoothstep(1.3f, 3.5f, p_72.y);
            metal::float3 _e1699 = c_23;
            c_23 = metal::mix(_e1699, metal::mk_float3(0.029f, 0.086f, 0.024f) * (0.66f + (0.72f * _e1619)), (_e1685.z * lotMask) * 0.93f);
            if (_e1685.y > 0.0f) {
                metal::float2 slab_2 = p_72.xz / metal::mk_float2(3.6f);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::mk_float2(0.5f)) * 3.6f;
                float cut_2 = (1.0f - metal::smoothstep(0.009f, 0.024f + (footprint_1 * 0.45f), metal::min(joint_6.x, joint_6.y))) * (1.0f - metal::smoothstep(0.05f, 0.47f, footprint_1));
                float _e1753 = noise(metal::floor(slab_2 + metal::mk_float2(0.5f)), noise_tex, repeat_samp);
                metal::float3 cement = metal::mk_float3(0.272f, 0.264f, 0.244f) * (((0.73f + (0.18f * _e1753)) + (0.32f * _e1624)) - (0.29f * cut_2));
                metal::float3 _e1765 = c_23;
                c_23 = metal::mix(_e1765, cement, _e1685.y * lotMask);
            }
            metal::float3 _e1769 = c_23;
            metal::float3 _e1770 = city_floor(_e1769, p_72, footprint_1, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
            c_23 = _e1770 * _e1685.x;
            metal::float3 _e1773 = c_23;
            metal::float3 _e1774 = n_27;
            metal::float3 _e1775 = resort_sand(_e1773, p_72, _e1774, noise_tex, repeat_samp);
            c_23 = _e1775;
            metal::float3 _e1776 = c_23;
            metal::float4 _e1781 = g.pavement.inner[0];
            float _e1787 = noise(p_72.xz * 0.84f, noise_tex, repeat_samp);
            metal::float3 _e1788 = runway(_e1776, p_72.xz - _e1781.xy, _e1787, dist_16, footprint_1, g, noise_tex, repeat_samp);
            c_23 = _e1788;
            if (dist_16 < 380.0f) {
                float _e1794 = noise(p_72.xz * 3.31f, noise_tex, repeat_samp);
                metal::float3 _e1799 = c_23;
                c_23 = _e1799 * (0.92f + (_e1794 * 0.16f));
            }
            if ((dist_16 > 2170.0f) && !(airport_2)) {
                metal::float3 _e1805 = c_23;
                metal::float3 _e1806 = n_27;
                float _e1807 = vis_3;
                metal::float3 _e1812 = land_radiance(_e1805, p_72, _e1806, dist_16, light_5 * _e1807, s_22.part, s_22.paint.xyz, g, height_tex);
                metal::float3 _e1814 = fog(_e1812, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1815 = tonemap(_e1814);
                metal::float4 _e1816 = hills(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
                return metal::mix(_e1815, _e1816, metal::smoothstep(3290.0f, 5180.0f, dist_16));
            }
        } else {
            if (s_22.part >= 90.0f) {
                metal::float4 _e1827 = g.eye;
                metal::float3 _e1831 = n_27;
                metal::float3 _e1833 = sky_from(p_72, metal::reflect(metal::normalize(s_22.p - _e1827.xyz), _e1831), g, noise_tex, repeat_samp, twilight_map);
                if (s_22.paint.w == 4.0f) {
                    metal::float3 _e1838 = c_23;
                    metal::float3 _e1842 = fog(_e1838 * 2.5f, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                    metal::float4 _e1843 = tonemap(_e1842);
                    return _e1843;
                }
                if (s_22.paint.w == 3.0f) {
                    metal::float3 _e1848 = c_23;
                    c_23 = (0.42f * _e1848) + (0.61f * _e1833);
                }
                if (s_22.paint.w == 2.0f) {
                    metal::float3 _e1858 = c_23;
                    c_23 = metal::mix(_e1858, _e1833, 0.29f);
                }
                metal::float4 _e1864 = g.eye;
                metal::float3 _e1868 = n_27;
                metal::float3 glint = metal::reflect(metal::normalize(s_22.p - _e1864.xyz), _e1868);
                metal::float4 _e1873 = g.eye;
                metal::float3 _e1877 = n_27;
                float facing_1 = 1.0f - metal::abs(metal::dot(metal::normalize(s_22.p - _e1873.xyz), _e1877));
                metal::float4 _e1884 = g.sun;
                float _e1887 = sat(metal::dot(glint, _e1884.xyz));
                float _e1892 = vis_3;
                float coat_1 = (metal::pow(_e1887, 93.0f) * 0.79f) * _e1892;
                metal::float3 _e1894 = c_23;
                metal::float3 _e1902 = sunColor(g);
                c_23 = metal::mix(_e1894, _e1833, 0.037f + (((0.137f * facing_1) * facing_1) * facing_1)) + (coat_1 * _e1902);
                float _e1908 = noise(p_72.xz * 3.7f, noise_tex, repeat_samp);
                metal::float3 _e1913 = c_23;
                c_23 = _e1913 * (0.965f + (0.062f * _e1908));
            } else {
                if (s_22.part == 88.0f) {
                    metal::float4 _e1921 = g.eye;
                    metal::float3 v_34 = metal::normalize(s_22.p - _e1921.xyz);
                    metal::float3 _e1925 = n_27;
                    metal::float3 _e1927 = sky_from(p_72, metal::reflect(v_34, _e1925), g, noise_tex, repeat_samp, twilight_map);
                    float _e1929 = c_23.z;
                    float _e1931 = c_23.x;
                    if (_e1929 > (_e1931 + 0.06f)) {
                        metal::float3 _e1935 = n_27;
                        float _e1940 = sat(1.0f - metal::abs(metal::dot(v_34, _e1935)));
                        float tint_5 = 0.24f + (0.53f * metal::pow(_e1940, 4.0f));
                        float band_4 = 1.0f - metal::smoothstep(0.06f, 0.23f, metal::abs(metal::fract((p_72.x + p_72.z) * 0.72f) - 0.5f));
                        metal::float3 _e1961 = c_23;
                        c_23 = metal::mix(_e1961, _e1927, tint_5) * (0.77f + (0.24f * band_4));
                    } else {
                        metal::float3 _e1970 = c_23;
                        c_23 = _e1970 + (0.071f * _e1927);
                    }
                } else {
                    if (s_22.part == 87.0f) {
                        metal::float4 _e1978 = g.eye;
                        metal::float3 _e1982 = n_27;
                        float _e1985 = sat(metal::abs(metal::dot(metal::normalize(s_22.p - _e1978.xyz), _e1982)));
                        float rim_5 = metal::pow(1.0f - _e1985, 3.0f);
                        metal::float3 _e1992 = horizon(g);
                        metal::float3 _e1994 = c_23;
                        c_23 = _e1994 + ((0.13f * rim_5) * _e1992);
                    } else {
                        if (s_22.part == 86.0f) {
                            float shelf_1 = s_22.paint.w;
                            float _e2007 = noise3_((p_72 * 0.416f) + metal::mk_float3(shelf_1 * 5.0f), noise_tex, repeat_samp);
                            float _e2015 = noise3_((p_72 * metal::mk_float3(0.95f, 3.0f, 1.4f)) + metal::mk_float3(_e2007), noise_tex, repeat_samp);
                            float _e2018 = noise3_(p_72 * 5.1f, noise_tex, repeat_samp);
                            float _e2022 = n_27.y;
                            float _e2023 = sat(_e2022);
                            float moss = metal::smoothstep(0.63f, 0.98f, _e2015 + (0.25f * _e2023)) * metal::smoothstep(0.67f, 1.7f, p_72.y);
                            metal::float3 _e2034 = surface_swell(p_72.xz, g);
                            float _e2043 = noise(p_72.xz * 0.71f, noise_tex, repeat_samp);
                            float waterline = ((_e2034.x * 0.36f) + 0.63f) + (0.32f * _e2043);
                            float damp = 1.0f - metal::smoothstep(waterline - 0.19f, waterline + 0.55f, p_72.y);
                            metal::float3 lichen = metal::mk_float3(0.203f, 0.227f, 0.06f) * (0.56f + (0.51f * _e2018));
                            float mica = ((0.66f + (0.38f * _e2007)) + (0.35f * (_e2015 - 0.5f))) + (0.17f * _e2018);
                            metal::float3 _e2076 = c_23;
                            c_23 = metal::mix(_e2076 * mica, lichen, moss * 0.49f);
                            metal::float4 _e2084 = g.eye;
                            metal::float3 _e2088 = n_27;
                            metal::float4 _e2092 = g.sun;
                            float _e2095 = sat(metal::dot(metal::reflect(metal::normalize(s_22.p - _e2084.xyz), _e2088), _e2092.xyz));
                            float spec = metal::pow(_e2095, 57.0f);
                            metal::float3 _e2098 = c_23;
                            metal::float3 _e2099 = c_23;
                            metal::float3 _e2107 = sunColor(g);
                            float _e2111 = vis_3;
                            c_23 = metal::mix(_e2098, ((_e2099 * 0.54f) + metal::mk_float3(0.01f, 0.026f, 0.026f)) + (((_e2107 * 0.37f) * spec) * _e2111), damp);
                        } else {
                            if (s_22.part == 85.0f) {
                                metal::float2 line_2 = metal::mk_float2(metal::dot(p_72.xz, metal::mk_float2(0.487f, 0.81f)), p_72.y);
                                float wood_2 = 1.0f - metal::smoothstep(0.005f, 0.028f + footprint_1, metal::abs(metal::fract(line_2.y * 6.0f) - 0.5f));
                                float _e2145 = noise(metal::mk_float2(line_2.x * 1.45f, line_2.y * 22.0f), noise_tex, repeat_samp);
                                float _e2149 = noise(p_72.xz * 0.33f, noise_tex, repeat_samp);
                                metal::float3 _e2166 = c_23;
                                c_23 = _e2166 * (((0.76f + (0.26f * _e2149)) + (0.22f * _e2145)) - ((0.23f * wood_2) * (1.0f - metal::smoothstep(0.021f, 0.22f, footprint_1))));
                                float _e2169 = n_27.y;
                                if ((_e2169 > 0.87f) && (p_72.x < -7800.0f)) {
                                    metal::float2 boards = metal::mk_float2(p_72.x, p_72.z) * metal::mk_float2(0.415f, 4.7f);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::mk_float2(0.5f));
                                    float _e2192 = curb_line(gaps.y, 0.063f, footprint_1 * 4.7f);
                                    float _e2194 = noise(metal::floor(boards), noise_tex, repeat_samp);
                                    metal::float3 _e2202 = c_23;
                                    c_23 = _e2202 * ((0.819f + (0.3f * _e2194)) - (0.23f * _e2192));
                                }
                            } else {
                                if (s_22.part == 3.5f) {
                                    const F1Surface valueF1 = f1_forward(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, _buffer_sizes);
                                    if (valueF1.complete) { return valueF1.color; }
                                    c_23 = valueF1.color.xyz;
                                } else {
                                    float _e2577 = n_27.y;
                                    if ((s_22.part < 1.5f) && (_e2577 < 0.7f)) {
                                        float k_10 = s_22.paint.w;
                                        float _e2585 = n_27.z;
                                        float _e2587 = n_27.x;
                                        metal::float2 uv_26 = metal::mk_float2(metal::dot(p_72.xz, metal::normalize(metal::mk_float2(_e2585, -(_e2587)) + metal::mk_float2(0.00001f))) * (0.254f + (0.09f * k_10)), p_72.y * 0.292f);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::mk_float2(0.5f));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127f, 0.003f, 0.35f);
                                        metal::float2 mask_5 = metal::mk_float2(1.0f) - metal::smoothstep(metal::mk_float2(0.416f, 0.32f) - metal::mk_float2(radius_4), metal::mk_float2(0.416f, 0.32f) + metal::mk_float2(radius_4), brick_1);
                                        float blur_2 = metal::smoothstep(0.92f, 4.3f, footprint_1);
                                        float glazing_1 = (k_10 > 0.69f) ? 0.39f : 0.73f;
                                        float window_1 = metal::mix(mask_5.x * mask_5.y, glazing_1, blur_2);
                                        metal::float4 _e2643 = g.eye;
                                        metal::float3 view_2 = metal::normalize(s_22.p - _e2643.xyz);
                                        metal::float3 _e2647 = n_27;
                                        metal::float3 paneRay = metal::reflect(view_2, _e2647);
                                        if (window_1 > 0.0f) {
                                            metal::float3 _e2654 = n_27;
                                            float _e2655 = vis_3;
                                            metal::float3 _e2657 = n_27;
                                            metal::float4 _e2660 = g.sun;
                                            float _e2663 = sat(metal::dot(_e2657, _e2660.xyz));
                                            metal::float3 _e2665 = window_sky(p_72, paneRay, (light_5 * _e2655) * _e2663, g, noise_tex, repeat_samp, twilight_map);
                                            metal::float3 _e2666 = city_reflection(p_72, _e2654, paneRay, footprint_1, _e2665, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                            reflectedSky = _e2666;
                                        }
                                        metal::float3 _e2671 = reflectedSky;
                                        float _e2679 = noise(metal::floor(uv_26), noise_tex, repeat_samp);
                                        metal::float3 paneColor = (metal::mk_float3(0.022f, 0.052f, 0.079f) + (_e2671 * (0.086f + (0.11f * k_10)))) + metal::mk_float3(0.082f * metal::mix(_e2679, 0.5f, blur_2));
                                        float stripe_1 = 1.0f - metal::smoothstep(0.19f, 0.22f, metal::abs(metal::fract((p_72.y * 0.028f) + k_10) - 0.5f));
                                        metal::float3 _e2699 = c_23;
                                        c_23 = (metal::mix(_e2699, paneColor, window_1) * (0.8f + (0.2f * metal::smoothstep(8.0f, 62.0f, p_72.y)))) * (1.0f - (0.153f * stripe_1));
                                        if (k_10 < 0.21f) {
                                            metal::float3 _e2721 = c_23;
                                            c_23 = _e2721 * metal::mk_float3(1.38f, 0.88f, 0.71f);
                                        }
                                    } else {
                                        if (s_22.part == 1.0f) {
                                            float _e2727 = slab_finish(p_72.xz, footprint_1, noise_tex, repeat_samp);
                                            metal::float3 _e2728 = c_23;
                                            c_23 = _e2728 * _e2727;
                                            if (((p_72.z < 8300.0f) && (p_72.z > 4200.0f)) && (metal::abs(p_72.x - 1010.0f) < 506.0f)) {
                                                float _e2747 = noise(p_72.xz * 0.49f, noise_tex, repeat_samp);
                                                float _e2752 = noise(metal::floor(p_72.xz * 0.25f), noise_tex, repeat_samp);
                                                float stains = metal::smoothstep(0.57f, 0.84f, (_e2747 * 0.61f) + (_e2752 * 0.39f));
                                                float tire_1 = metal::length((p_72.xz - metal::mk_float2(1316.0f, 6436.0f)) * metal::mk_float2(0.92f, 1.0f));
                                                float _e2777 = curb_line(metal::abs(tire_1 - 26.0f) - 0.98f, 0.171f, footprint_1);
                                                float turn = _e2777 * (1.0f - metal::smoothstep(0.19f, 1.06f, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0f, 27.0f, metal::length((p_72.xz - metal::mk_float2(1314.5f, 6425.0f)) * metal::mk_float2(0.77f, 1.45f)));
                                                metal::float3 _e2812 = c_23;
                                                c_23 = _e2812 * ((((0.938f + (0.118f * _e2752)) - (0.235f * stains)) - (0.175f * turn)) * (0.76f + (0.24f * apron_ao)));
                                            }
                                        } else {
                                            if (s_22.part == 8.0f) {
                                                metal::float2 plane = metal::mk_float2(p_72.x + p_72.z, p_72.y);
                                                metal::float2 pane = metal::fract(plane * metal::mk_float2(0.374f, 0.323f));
                                                float edge_12 = metal::min(metal::abs(pane.x - 0.5f), metal::abs(pane.y - 0.5f));
                                                float trim = (1.0f - metal::smoothstep(0.012f, 0.043f, edge_12)) * (1.0f - metal::smoothstep(0.43f, 1.7f, footprint_1));
                                                metal::float3 _e2847 = n_27;
                                                metal::float3 _e2848 = c_23;
                                                float _e2849 = vis_3;
                                                metal::float3 _e2852 = facade_glass(p_72, _e2847, _e2848, light_5 * _e2849, footprint_1, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                                metal::float4 _e2856 = g.eye;
                                                metal::float3 ray_14 = metal::normalize(s_22.p - _e2856.xyz);
                                                metal::float3 _e2860 = n_27;
                                                float _e2863 = sat(metal::abs(metal::dot(ray_14, _e2860)));
                                                float oblique = 1.0f - _e2863;
                                                metal::float2 parallax = plane - (metal::mk_float2(ray_14.x + ray_14.z, ray_14.y) * 1.46f);
                                                metal::float2 room_1 = metal::floor(parallax * metal::mk_float2(0.078f, 0.233f));
                                                float _e2884 = noise(room_1 + metal::mk_float2(1.7f), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27f, 0.76f, _e2884);
                                                float shade_6 = metal::fract(parallax.y * 0.233f);
                                                metal::float3 inside = metal::mix(metal::mk_float3(0.022f, 0.044f, 0.058f), metal::mk_float3(0.198f, 0.161f, 0.12f), blinds) * (0.51f + (0.47f * shade_6));
                                                float _e2910 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82f, 0.965f, shade_6) * (0.16f + (0.84f * (1.0f - _e2910)));
                                                c_23 = metal::mix(inside + (metal::mk_float3(0.63f, 0.415f, 0.179f) * lamps_1), _e2852, 0.64f + (0.36f * oblique));
                                                metal::float3 _e2929 = c_23;
                                                c_23 = metal::mix(_e2929, metal::mk_float3(0.174f, 0.219f, 0.241f), trim);
                                                metal::float3 _e2935 = c_23;
                                                metal::float3 _e2937 = fog(_e2935, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e2938 = tonemap(_e2937);
                                                return _e2938;
                                            } else {
                                                if (s_22.part == 9.0f) {
                                                    float corrugation = metal::cos((p_72.x + p_72.z) * 15.6f) * (1.0f - metal::smoothstep(0.125f, 0.46f, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_72.y * 0.338f) - 0.5f);
                                                    float _e2970 = noise(metal::mk_float2((p_72.x + p_72.z) * 0.45f, p_72.y * 0.04f), noise_tex, repeat_samp);
                                                    float _e2977 = noise(p_72.xz * 0.39f, noise_tex, repeat_samp);
                                                    float runoff = metal::smoothstep(0.62f, 0.91f, _e2970) * (0.19f + (0.18f * _e2977));
                                                    metal::float3 _e3006 = c_23;
                                                    c_23 = _e3006 * (((1.0f - runoff) * (0.95f + (0.076f * corrugation))) * (1.0f - ((0.205f * (1.0f - metal::smoothstep(0.012f, 0.037f, reveal))) * (1.0f - metal::smoothstep(0.32f, 2.0f, footprint_1)))));
                                                } else {
                                                    if (s_22.part == 4.0f) {
                                                        float _e3014 = g.sun.w;
                                                        metal::float3 _e3025 = fog((1.71f + (0.99f * (1.0f - _e3014))) * s_22.paint.xyz, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                        metal::float4 _e3026 = tonemap(_e3025);
                                                        return _e3026;
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (landing_1) {
        float _e3030 = gear_contact(s_22.p, g);
        contact_1 = _e3030;
    }
    metal::float3 _e3031 = c_23;
    metal::float3 _e3032 = n_27;
    float _e3033 = vis_3;
    float _e3038 = jet_1;
    float _e3039 = contact_1;
    metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);
    metal::float3 lit_9 = _e3040 * (1.0f - (0.18f * (base_5 ? 0.0f : s_22.occlusion.y)));
    metal::float3 _e3051 = fog(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap(_e3051);
    return _e3052;
}

static Res go(const Surface&s,const Globals&g){trace=0;metal::float4 c=f1_landscape(s,g,T0,S0,T1,T2,D0,S0,T3,D1,X0,1,2,X1,3,T4,X2,D2,BS);return {c,trace};}
}
namespace CUT{
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::mk_float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz : metal::mk_float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::mk_float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::mk_float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::mk_float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::mk_float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::mk_float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::mk_float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::mk_float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::mk_float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::mk_float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::mk_float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::mk_float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::mk_float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

metal::float3 kovik_surface(
    float k_5,
    metal::float3 albedo_2,
    metal::float3 p_45,
    metal::float3 n_15,
    float d_3,
    float fp_9,
    float sun_3,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float2 tangent_1 = metal::normalize(metal::mk_float2(n_15.z, -(n_15.x)) + metal::mk_float2(0.00001f));
    float u_9 = metal::dot(p_45.xz, tangent_1);
    if (k_5 == 60.0f) {
        float rib_1 = metal::abs(metal::fract(u_9 * 2.9f) - 0.5f);
        float seam_2 = metal::abs(metal::fract(p_45.y * 4.6f) - 0.5f);
        float detail_1 = 1.0f - metal::smoothstep(0.07f, 0.38f, fp_9);
        float _e45 = noise(metal::floor(metal::mk_float2(u_9 * 2.9f, p_45.y * 4.6f)), noise_tex, repeat_samp);
        float tile_3 = metal::mix(1.0f, ((0.88f + (0.23f * _e45)) - (0.16f * (1.0f - metal::smoothstep(0.02f, 0.13f, seam_2)))) + (0.1f * metal::smoothstep(0.3f, 0.5f, rib_1)), detail_1);
        metal::float3 _e67 = land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
        return _e67;
    }
    if (k_5 == 59.0f) {
        metal::float2 uv_21 = metal::mk_float2(u_9 / 1.62f, (p_45.y - 42.69f) / 4.06f);
        metal::float2 cell_4 = metal::abs(metal::fract(uv_21) - metal::mk_float2(0.5f));
        float _e89 = curb_line(0.5f - cell_4.x, 0.029f, fp_9 * 0.58f);
        float apron_1 = metal::smoothstep(0.36f - metal::min(0.15f, fp_9 * 0.21f), 0.41f + metal::min(0.15f, fp_9 * 0.21f), cell_4.y);
        metal::float3 _e105 = facade_glass(p_45, n_15, albedo_2, sun_3, fp_9, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e109 = noise(metal::floor(uv_21) * 0.47f, noise_tex, repeat_samp);
        metal::float3 glass_3 = _e105 * (0.93f + (0.15f * _e109));
        float band_3 = metal::mix(metal::max(_e89, apron_1), 0.25f, metal::smoothstep(0.32f, 2.1f, fp_9));
        return metal::mix(glass_3, (glass_3 * 0.46f) + (albedo_2 * 0.12f), band_3);
    }
    metal::float4 _e127 = kovik_pane(k_5);
    metal::float2 pitch_3 = _e127.xy;
    metal::float2 halfPane_1 = _e127.zw;
    metal::float2 uv_22 = metal::mk_float2(u_9, p_45.y - 22.25f) / pitch_3;
    metal::float2 f_8 = metal::abs(metal::fract(uv_22) - metal::mk_float2(0.5f));
    metal::float2 aa_3 = metal::clamp(metal::mk_float2(0.47f * fp_9) / pitch_3, metal::mk_float2(0.002f), metal::mk_float2(0.39f));
    metal::float2 cover_2 = metal::mk_float2(1.0f) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);
    metal::float2 surround = metal::mk_float2(1.0f) - metal::smoothstep((halfPane_1 + metal::mk_float2(0.038f)) - aa_3, (halfPane_1 + metal::mk_float2(0.038f)) + aa_3, f_8);
    float avg = (4.0f * halfPane_1.x) * halfPane_1.y;
    float blur_1 = metal::smoothstep(0.49f, 2.44f, fp_9);
    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
    float casing = metal::mix(surround.x * surround.y, avg + 0.074f, blur_1);
    metal::float3 frames = (k_5 >= 57.0f) ? metal::mk_float3(0.075f, 0.084f, 0.085f) : metal::mk_float3(0.64f, 0.605f, 0.518f);
    metal::float2 bars = metal::mk_float2(1.0f) - metal::smoothstep(metal::mk_float2(0.009f) - aa_3, metal::mk_float2(0.017f) + aa_3, f_8);
    float wood_1 = metal::max(bars.x, bars.y) * (1.0f - metal::smoothstep(0.07f, 0.48f, fp_9));
    float lintel = 1.0f - metal::smoothstep(0.01f, 0.043f + metal::min(0.2f, fp_9 * 0.25f), metal::abs(metal::fract(uv_22.y) - 0.168f));
    float _e234 = noise(metal::mk_float2(u_9, p_45.y) * 0.28f, noise_tex, repeat_samp);
    metal::float3 finish_2 = (albedo_2 * (0.92f + (0.16f * _e234))) * (1.0f - ((0.24f * lintel) * (1.0f - blur_1)));
    metal::float3 _e250 = land_radiance(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
    float _e257 = noise(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021f), noise_tex, repeat_samp);
    float cell_5 = metal::mix(_e257, 0.5f, blur_1);
    metal::float4 _e262 = g.sun;
    float _e265 = sat(metal::dot(n_15, _e262.xyz));
    bool _e268 = no_direct_sun(g);
    float facing = _e268 ? 0.0f : (_e265 * sun_3);
    metal::float3 aperture = (metal::mk_float3(0.02f, 0.044f, 0.066f) * (0.56f + cell_5)) * (1.0f + (facing * 0.35f));
    metal::float3 sash = frames * (0.135f + (0.68f * facing));
    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);
}

// Arc07-Q2 A r1 CUT, private main-facade chain
metal::float3 qa_road(
    float tag,
    metal::float3 a_7,
    metal::float3 p_39,
    float fp_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 tile = {};
    metal::float3 color_4 = {};
    float center_2 = {};
    float stripe = {};
    float _e7 = noise(p_39.xz * 0.43f, noise_tex, repeat_samp);
    float grain_1 = metal::mix(_e7, 0.5f, metal::smoothstep(0.6f, 2.0f, fp_4));
    float _e16 = noise(p_39.xz * 0.017f, noise_tex, repeat_samp);
    float near_1 = 1.0f - metal::smoothstep(0.4f, 1.8f, fp_4);
    metal::float2 st = a_7.xy;
    float half_road = metal::max(1.0f, a_7.z * 0.5f) - 0.57f;
    bool minor = tag == 26.0f;
    bool avenue = a_7.z > 14.5f;
    float lane = avenue ? (half_road * 0.5f) : half_road;
    float lateral = metal::abs(st.y);
    float wheel = metal::abs(metal::fract(lateral / lane) - 0.5f) * lane;
    float _e221 = curb_line(wheel - metal::min(0.764f, 0.241f * lane), 0.26f, fp_4);
    float slope_2 = 1.0f - (0.168f * metal::smoothstep(half_road - 0.47f, half_road + 0.4f, lateral));
    bool quay = avenue && (a_7.z < 19.4f);
    bool narrow = a_7.z < 12.3f;
    bool bus = (a_7.z > 13.2f) && !(avenue);
    color_4 = minor ? metal::mk_float3(0.173f, 0.175f, 0.171f) : metal::mk_float3(0.122f, 0.138f, 0.152f);
    if (quay) {
        color_4 = metal::mk_float3(0.132f, 0.142f, 0.145f);
    }
    if (narrow && !(minor)) {
        color_4 = metal::mk_float3(0.152f, 0.144f, 0.126f);
    }
    if (minor) {
        metal::float2 cobble = metal::fract(st * metal::mk_float2(1.87f, 2.45f));
        float _e276 = curb_line(metal::min(cobble.x, cobble.y), 0.057f, fp_4 * 2.0f);
        metal::float3 _e280 = color_4;
        color_4 = _e280 * (1.0f - ((near_1 * 0.29f) * _e276));
    }
    float _e286 = curb_line((lateral - half_road) + 0.21f, 0.18f, fp_4);
    float _e296 = curb_line(metal::fract(st.x / 27.0f) - 0.5f, 0.021f, fp_4 / 27.0f);
    metal::float3 _e304 = color_4;
    color_4 = _e304 * (1.0f - (_e286 * (0.12f + (0.45f * _e296))));
    if (bus || quay) {
        float bike = 1.0f - metal::smoothstep(1.35f, 1.6f, half_road - lateral);
        metal::float3 _e313 = color_4;
        color_4 = metal::mix(_e313, quay ? metal::mk_float3(0.085f, 0.239f, 0.174f) : metal::mk_float3(0.327f, 0.096f, 0.069f), 0.66f * bike);
    }
    float repair = 1.0f - metal::smoothstep(0.91f, 1.01f, metal::abs(metal::fract((st.x * 0.028f) + (0.009f * grain_1)) - 0.5f) * 2.0f);
    metal::float3 _e351 = color_4;
    color_4 = _e351 * (1.0f - (((0.115f * near_1) * repair) * metal::step(0.69f, _e16)));
    float _e361 = noise((st * metal::mk_float2(0.041f, 0.76f)) + metal::mk_float2(0.26f * _e16), noise_tex, repeat_samp);
    float _e370 = noise(metal::floor(st * metal::mk_float2(0.054f, 0.34f)) + metal::mk_float2(0.047f), noise_tex, repeat_samp);
    metal::float3 _e393 = color_4;
    color_4 = _e393 * (slope_2 * ((((0.73f + (0.31f * _e16)) + (0.18f * grain_1)) - (0.18f * _e221)) + (near_1 * ((0.16f * (_e361 - 0.5f)) + (0.19f * (_e370 - 0.5f))))));
    metal::float3 _e403 = color_4;
    color_4 = _e403 * (0.83f + (0.17f * metal::smoothstep(0.0f, 1.35f, half_road - lateral)));
    if (!(minor)) {
        float _e413 = curb_line(lateral - ((tag == 24.0f) ? 0.187f : 0.0f), 0.095f, fp_4);
        center_2 = _e413;
        float _e417 = curb_line(lateral - half_road, 0.113f, fp_4);
        stripe = _e417;
        if (avenue) {
            float _e421 = curb_line(lateral - lane, 0.096f, fp_4);
            float _e431 = curb_line(metal::fract(st.x / 8.4f) - 0.5f, 0.226f, fp_4 / 8.4f);
            float _e433 = stripe;
            stripe = _e433 + (_e421 * _e431);
        }
        if (narrow) {
            float _e468 = curb_line(metal::fract(st.x / 6.0f) - 0.5f, 0.23f, fp_4 / 6.0f);
            float _e469 = center_2;
            center_2 = _e469 * _e468;
        }
        if (quay || bus) {
            float _e476 = curb_line((lateral - half_road) + 1.5f, 0.086f, fp_4);
            float _e477 = stripe;
            stripe = _e477 + _e476;
        }
        float fresh = 0.72f + (0.16f * grain_1);
        metal::float3 _e483 = color_4;
        float _e488 = stripe;
        float _e490 = sat(_e488 * fresh);
        color_4 = metal::mix(_e483, metal::mk_float3(0.94f, 0.94f, 0.86f), _e490);
        metal::float3 _e492 = color_4;
        float _e497 = center_2;
        color_4 = metal::mix(_e492, metal::mk_float3(0.98f, 0.66f, 0.14f), _e497 * fresh);
    }
    metal::float3 _e500 = color_4;
    return _e500;
}

metal::float3 qa_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_19 = {};
    metal::float2 uv_3 = {};
    float k_6 = metal::rint(a_8.w);
    c_19 = a_8.xyz;
    if (k_6 == 50.0f) {
        metal::float3 _e12 = park_turf(p_42.xz, noise_tex, repeat_samp);
        return _e12;
    }
    if ((k_6 == 66.0f) || (k_6 == 65.0f)) {
        metal::float2 _e20 = rotate(p_42.xz, 0.13f);
        metal::float2 uv_17 = _e20 * 0.24f;
        metal::float2 gap_1 = metal::abs(metal::fract(uv_17) - metal::mk_float2(0.5f));
        float _e34 = curb_line(metal::min(gap_1.x, gap_1.y), 0.009f, fp_6 * 0.24f);
        metal::float3 _e35 = c_19;
        float _e37 = noise(metal::floor(uv_17), noise_tex, repeat_samp);
        float _e45 = noise(p_42.xz * 1.35f, noise_tex, repeat_samp);
        return _e35 * (((0.93f + (0.09f * _e37)) + (0.05f * _e45)) - ((0.23f * _e34) * (1.0f - metal::smoothstep(0.15f, 1.6f, fp_6))));
    }
    if (k_6 == 67.0f) {
        metal::float2 _e63 = rotate(p_42.xz, 0.06f);
        uv_3 = _e63 * metal::mk_float2(1.14f, 2.6f);
        float _e71 = uv_3.y;
        float _e77 = uv_3.x;
        uv_3.x = _e77 + (0.5f * metal::fmod(metal::floor(_e71), 2.0f));
        metal::float2 _e79 = uv_3;
        metal::float2 gap_2 = metal::abs(metal::fract(_e79 + metal::mk_float2(0.5f)) - metal::mk_float2(0.5f));
        metal::float3 _e88 = c_19;
        metal::float2 _e89 = uv_3;
        float _e91 = noise(metal::floor(_e89), noise_tex, repeat_samp);
        float _e100 = curb_line(metal::min(gap_2.x, gap_2.y), 0.042f, fp_6);
        return _e88 * ((0.83f + (0.27f * _e91)) - ((0.28f * _e100) * (1.0f - metal::smoothstep(0.1f, 0.65f, fp_6))));
    }
    if (k_6 == 48.0f) {
        float _e116 = noise(p_42.xz * 13.0f, noise_tex, repeat_samp);
        float grain_2 = metal::mix(_e116, 0.5f, metal::smoothstep(0.026f, 0.15f, fp_6));
        metal::float3 _e122 = c_19;
        float _e126 = noise(p_42.xz * 0.36f, noise_tex, repeat_samp);
        return _e122 * ((0.79f + (0.24f * _e126)) + (0.19f * grain_2));
    }
    if (k_6 == 46.0f) {
        metal::float2 _e139 = rotate(p_42.xz, 0.25f);
        metal::float2 uv_18 = _e139 * metal::mk_float2(0.74f, 1.57f);
        metal::float2 joint_1 = metal::abs(metal::fract(uv_18) - metal::mk_float2(0.5f));
        float _e152 = noise(p_42.xz * 1.46f, noise_tex, repeat_samp);
        float _e157 = curb_line(metal::min(joint_1.x, joint_1.y), 0.036f, fp_6);
        float _e161 = noise(metal::floor(uv_18) * 0.28f, noise_tex, repeat_samp);
        metal::float3 _e162 = c_19;
        return _e162 * (((0.84f + (0.28f * _e161)) + (0.19f * (_e152 - 0.5f))) - ((0.28f * _e157) * (1.0f - metal::smoothstep(0.25f, 1.0f, fp_6))));
    }
    if ((k_6 >= 24.0f) && (k_6 <= 28.0f)) {
        metal::float3 _e187 = c_19;
        metal::float3 _e188 = qa_road(k_6, _e187, p_42, fp_6, noise_tex, repeat_samp);
        return _e188;
    }
    float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
    float _e1141 = noise(p_42.xz * 0.23f, noise_tex, repeat_samp);
    metal::float3 _e1154 = c_19;
    c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y))));
    metal::float3 _e1156 = c_19;
    return _e1156;
}

inline F1Surface qa_forward(
    Surface s_22,
    metal::float3 p_72, metal::float3 n_27, float dist_16, float footprint_1,
    float light_5, float vis_3, metal::float3 c_23,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 finish = {};
    if (s_22.paint.w == 47.0f) {
        metal::float3 _e2286 = c_23;
        float _e2294 = g.sun.w;
        metal::float3 _e2299 = fog(_e2286 * metal::mix(4.2f, 0.79f, metal::smoothstep(0.24f, 0.79f, _e2294)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e2300 = tonemap(_e2299);
        return F1Surface { _e2300, true };
    }
    float material_1 = metal::rint(s_22.paint.w);
    if (material_1 >= 32.0f) {
        if (s_22.paint.w == 33.0f) {
            metal::float4 _e2427 = g.eye;
            metal::float3 view_1 = metal::normalize(s_22.p - _e2427.xyz);
            metal::float3 _e2431 = n_27;
            metal::float3 ray_13 = metal::reflect(view_1, _e2431);
            metal::float3 _e2433 = n_27;
            float _e2436 = sat(metal::abs(metal::dot(view_1, _e2433)));
            metal::float4 _e2439 = g.sun;
            float _e2442 = sat(metal::dot(ray_13, _e2439.xyz));
            metal::float3 _e2445 = n_27;
            metal::float4 _e2448 = g.sun;
            float _e2451 = sat(metal::dot(_e2445, _e2448.xyz));
            float glint_1 = metal::pow(_e2442, 68.0f) * _e2451;
            float rim_6 = 0.046f + (0.34f * metal::pow(1.0f - _e2436, 4.0f));
            metal::float3 _e2461 = c_23;
            metal::float3 _e2462 = n_27;
            float _e2463 = vis_3;
            metal::float3 _e2466 = c_23;
            metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);
            finish = _e2467;
            float _e2480 = sat(ray_13.y + 0.28f);
            float _e2486 = g.sun.w;
            metal::float3 _e2488 = finish;
            finish = _e2488 + ((metal::mix(metal::mk_float3(0.076f, 0.066f, 0.054f), metal::mk_float3(0.38f, 0.46f, 0.52f), _e2480) * rim_6) * _e2486);
            metal::float3 _e2490 = sunColor(g);
            float _e2493 = vis_3;
            metal::float3 _e2497 = finish;
            finish = _e2497 + ((((_e2490 * glint_1) * light_5) * _e2493) * 0.44f);
            metal::float3 _e2521 = finish;
            metal::float3 _e2523 = fog(_e2521, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2524 = tonemap(_e2523);
            return F1Surface { _e2524, true };
        }
        if ((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) {
            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = wall_finish(s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
            metal::float3 _e2390 = n_27;
            float _e2391 = vis_3;
            metal::float3 _e2394 = c_23;
            metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
            metal::float3 _e2404 = fog(_e2395 * (1.0f - (0.18f * s_22.occlusion.y)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2405 = tonemap(_e2404);
            return F1Surface { _e2405, true };
        }
        if ((material_1 >= 54.0f) && (material_1 <= 60.0f)) {
            metal::float3 _e2343 = c_23;
            metal::float3 _e2344 = n_27;
            float _e2345 = vis_3;
            metal::float3 _e2347 = kovik_surface(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2349 = fog(_e2347, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2350 = tonemap(_e2349);
            return F1Surface { _e2350, true };
        }
        if (((material_1 == 32.0f) || (material_1 == 37.0f)) || (material_1 == 63.0f)) {
            metal::float3 _e2359 = n_27;
            metal::float3 _e2360 = c_23;
            float _e2361 = vis_3;
            metal::float3 _e2365 = facade_glass(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0f, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2367 = fog(_e2365, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2368 = tonemap(_e2367);
            return F1Surface { _e2368, true };
        }
    }
    metal::float3 _e2526 = n_27;
    float _e2527 = vis_3;
    metal::float3 _e2529 = qa_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    c_23 = _e2529;
    if ((((s_22.paint.w >= 24.0f) && (s_22.paint.w <= 28.0f)) || (s_22.paint.w == 46.0f)) || (s_22.paint.w == 48.0f)) {
        metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
        metal::float3 _e2551 = c_23;
        c_23 = _e2551 * _e2549.x;
    }
    return F1Surface { metal::mk_float4(c_23, 0.0f), false };
}

inline metal::float4 qa_landscape(
    Surface s_22,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_27 = {};
    float vis_3 = 0.0f;
    float jet_1 = 1.0f;
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::mk_float3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
    float exposed = 1.0f;
    metal::float3 reflectedSky = metal::mk_float3(0.0f);
    float contact_1 = 1.0f;
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_72 = (s_22.part == 3.5f) ? (s_22.local + (_e5.xyz + _e9.xyz)) : s_22.local;
    metal::float3 _e22 = district_normal(s_22.n, s_22.local, s_22.part == 3.5f, g);
    n_27 = _e22;
    metal::float4 _e27 = g.eye;
    float dist_16 = metal::length(s_22.p - _e27.xyz);
    metal::float3 _e44 = n_27;
    if ((((s_22.part == 3.5f) && (s_22.paint.w >= 53.9f)) && (s_22.paint.w < 60.1f)) && (metal::dot(_e44, s_22.local) > 0.0f)) {
        metal::float3 _e50 = n_27;
        n_27 = -(_e50);
    }
    metal::float3 _e54 = metal::fwidth(s_22.local);
    float footprint_1 = metal::max(0.01f, metal::length(_e54));
    bool base_5 = s_22.part < 0.5f;
    bool _e60 = at_night(g);
    if (_e60) {
        metal::float3 _e61 = n_27;
        metal::float3 _e62 = night_scene(s_22, p_72, _e61, footprint_1, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        metal::float3 _e64 = fog(_e62, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e65 = tonemap(_e64);
        return _e65;
    }
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_72.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0f) < 710.0f) && (metal::abs(runway_q.y) < 2210.0f);
    if ((base_5 && (dist_16 >= 5180.0f)) && !(airport_2)) {
        metal::float4 _e89 = hills(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
        return _e89;
    }
    bool _e90 = no_direct_sun(g);
    float _e99 = n_27.y;
    float _e108 = g.flap.w;
    float _e115 = g.controls.w;
    float _e122 = g.power.w;
    bool landing_1 = (((airport_2 && (base_5 || ((s_22.part == 1.0f) && (_e99 > 0.9f)))) && (_e108 < 0.5f)) && (_e115 > 0.9f)) && (_e122 < 12.0f);
    if (!(_e90)) {
        float _e128 = flight_sun(s_22.p, g, shadow_tex, shadow_sampler);
        if (landing_1) {
            jet_1 = _e128;
        }
        float _e131 = crown_sun(p_72, dist_16, g, shadow_sampler, leafDepth);
        vis_3 = (landing_1 ? 1.0f : _e128) * _e131;
        if ((((((base_5 || (s_22.part == 1.0f)) || (s_22.part == 7.0f)) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) || (s_22.part == 90.0f)) || (s_22.part == 3.0f)) {
            float _e157 = detail_sun(p_72, dist_16, g, nativeScene);
            float _e158 = vis_3;
            vis_3 = _e158 * _e157;
        }
        float _e163 = g.optics.x;
        if (_e163 < 0.5f) {
            float _e167 = district_shadow(s_22.p, g, shadow_sampler, district_depth);
            float _e168 = vis_3;
            vis_3 = _e168 * _e167;
        } else {
            float _e173 = g.origin.w;
            if (_e173 < 0.5f) {
                float _e176 = town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                float _e177 = vis_3;
                vis_3 = _e177 * _e176;
            }
        }
        if (((s_22.part == 7.0f) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) {
            float _e196 = vis_3;
            vis_3 = _e196 * (1.0f - (0.97f * s_22.occlusion.x));
        }
        bool _e199 = architectural_surface(s_22.part);
        float _e200 = vis_3;
        metal::float3 _e204 = n_27;
        metal::float4 _e207 = g.sun;
        if ((_e199 && (_e200 > 0.04f)) && (metal::dot(_e204, _e207.xyz) > 0.0f)) {
            float _e213 = building_eclipse(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);
            float _e218 = vis_3;
            vis_3 = _e218 * (1.0f - (0.97f * _e213));
        }
    }
    c_23 = s_22.paint.xyz;
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    if (s_22.part == 7.0f) {
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::mk_float4(0.106f, 0.069f, 0.043f, 0.026f), metal::mk_float4(0.198f, 0.276f, 0.236f, 0.406f), metal::mk_float4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mk_float4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mk_float2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::mk_float2(-0.31f, 0.24f) * _e329)) / metal::mk_float2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::mk_float2(0.27f, -0.11f) * _e347)) / metal::mk_float2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mk_float3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mk_float3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mk_float3(0.33f, 0.155f, 0.147f), metal::mk_float3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mk_float3(0.172f, 0.157f, 0.118f), metal::mk_float3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mk_float3(0.009f, 0.033f, 0.046f), metal::mk_float3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::mk_float3(1.0f), metal::mk_float3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mk_float3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::mk_float2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise((p_72.xz - advect) * metal::mk_float2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::mk_float2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::mk_float2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mk_float3(0.5f, 0.36f, 0.51f);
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
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mk_float2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mk_float2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mk_float2(1.04f, 0.41f));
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
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mk_float2(3276.0f, -4989.0f) : (east_1 ? metal::mk_float2(9048.0f, -4722.0f) : (upper_2 ? metal::mk_float2(5071.0f, -7345.0f) : metal::mk_float2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mk_float2(0.9f, 0.436f) : (east_1 ? metal::mk_float2(0.841f, 0.541f) : (upper_2 ? metal::mk_float2(0.982f, 0.189f) : metal::mk_float2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::mk_float3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::mk_float2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::mk_float2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::mk_float2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mk_float3(0.037f, 0.144f, 0.165f), metal::mk_float3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mk_float3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::mk_float2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mk_float3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mk_float3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    } else {
        if (s_22.part < 0.5f) {
            metal::float4 _e1030 = g.pavement.inner[0];
            if (metal::all(metal::abs(runway_q) < _e1030.zw)) {
                float _e1039 = noise(p_72.xz * 0.84f, noise_tex, repeat_samp);
                metal::float3 _e1040 = runway(metal::mk_float3(0.0f), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
                c_23 = _e1040;
                if (dist_16 < 380.0f) {
                    float _e1046 = noise(p_72.xz * 3.31f, noise_tex, repeat_samp);
                    metal::float3 _e1051 = c_23;
                    c_23 = _e1051 * (0.92f + (_e1046 * 0.16f));
                }
                float _e1059 = vis_3;
                vis_3 = _e1059 * (1.0f - (0.97f * s_22.paint.w));
                metal::float3 _e1061 = c_23;
                metal::float3 _e1062 = n_27;
                float _e1063 = vis_3;
                float _e1068 = jet_1;
                float _e1070 = gear_contact(s_22.p, g);
                metal::float3 _e1071 = ground_radiance(_e1061, p_72, _e1062, dist_16, light_5 * _e1063, s_22.part, s_22.paint.xyz, _e1068, _e1070, g, height_tex);
                metal::float3 _e1073 = fog(_e1071, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1074 = tonemap(_e1073);
                return _e1074;
            }
            float _e1088 = fbm((p_72.xz + metal::mk_float2(p_72.y * 0.21f, p_72.y * 0.14f)) * 0.026f, noise_tex, repeat_samp);
            float _e1092 = n_27.y;
            float rock_3 = metal::smoothstep(0.196f, 0.517f, (1.0f - _e1092) + (0.16f * _e1088));
            float _e1102 = fbm(p_72.xz * 0.0031f, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::mk_float3(0.067f, 0.133f, 0.047f), metal::mk_float3(0.36f, 0.32f, 0.137f), _e1102 * _e1102);
            c_23 = metal::mix(fields, metal::mk_float3(0.013f, 0.066f, 0.042f), metal::smoothstep(0.46f, 0.66f, (_e1088 * 0.41f) + (_e1102 * 0.59f)));
            metal::float3 _e1126 = c_23;
            c_23 = metal::mix(_e1126, metal::mk_float3(0.148f, 0.136f, 0.115f) * (0.53f + (_e1088 * 0.97f)), rock_3);
            metal::float3 _e1146 = c_23;
            c_23 = metal::mix(metal::mk_float3(0.61f, 0.467f, 0.261f) * (0.79f + (0.26f * _e1088)), _e1146, metal::smoothstep(0.55f, 5.8f, p_72.y + (2.0f * _e1102)));
            float _e1173 = fbm(metal::mk_float2((p_72.x * 0.031f) + (p_72.z * 0.026f), (p_72.y * 0.064f) + (metal::sin(p_72.z * 0.004f) * 0.66f)), noise_tex, repeat_samp);
            float _e1186 = fbm(metal::mk_float2((p_72.z + (p_72.x * 0.67f)) * 0.018f, (p_72.y * 0.009f) + _e1102), noise_tex, repeat_samp);
            float _e1204 = fbm(metal::mk_float2((p_72.x - p_72.z) * 0.02f, ((p_72.y + (p_72.x * 0.037f)) + (p_72.z * 0.17f)) * 0.151f), noise_tex, repeat_samp);
            metal::float3 _e1212 = c_23;
            c_23 = _e1212 * ((0.4f + (_e1088 * 0.45f)) + (_e1173 * 0.27f));
            metal::float3 _e1223 = c_23;
            c_23 = _e1223 * metal::mix(1.0f, (0.49f + (_e1186 * 0.52f)) + (_e1204 * 0.44f), rock_3);
            float _e1228 = n_27.y;
            float grove = ((1.0f - metal::smoothstep(0.31f, 0.58f, 1.0f - _e1228)) * metal::smoothstep(15.0f, 100.0f, p_72.y)) * (1.0f - metal::smoothstep(760.0f, 1190.0f, p_72.y));
            metal::float3 _e1246 = c_23;
            float _e1254 = noise(p_72.xz * 0.25f, noise_tex, repeat_samp);
            c_23 = metal::mix(_e1246, metal::mk_float3(0.013f, 0.067f, 0.034f) * (0.48f + (_e1254 * 0.91f)), grove * metal::smoothstep(0.32f, 0.65f, _e1102));
            float _e1283 = fbm(metal::mk_float2((((p_72.x * 0.75f) - p_72.z) * 0.0065f) + (_e1102 * 0.82f), (p_72.y + (p_72.z * 0.26f)) * 0.019f), noise_tex, repeat_samp);
            float _e1289 = noise((p_72.xz * 0.134f) + metal::mk_float2(_e1102), noise_tex, repeat_samp);
            float _e1293 = noise(p_72.xz * 0.284f, noise_tex, repeat_samp);
            float canopy = _e1289 + (0.39f * _e1293);
            float local_7 = metal::mix(1.0f, 0.32f + (0.99f * canopy), grove);
            metal::float3 _e1313 = c_23;
            c_23 = _e1313 * ((local_7 * (0.75f + (0.43f * _e1283))) * (0.88f + (0.22f * _e1186)));
            metal::float3 _e1315 = crags(p_72, footprint_1, noise_tex, repeat_samp);
            metal::float3 outcrop = _e1315 * ((0.61f + (0.57f * _e1283)) + (0.35f * _e1088));
            metal::float3 _e1324 = c_23;
            c_23 = metal::mix(_e1324, outcrop, (0.84f * rock_3) * (1.0f - metal::smoothstep(890.0f, 1270.0f, (p_72.y - (400.0f * rock_3)) + ((_e1088 - 0.5f) * 262.0f))));
            metal::float3 _e1351 = c_23;
            c_23 = _e1351 * (1.0f - ((0.19f * metal::smoothstep(0.42f, 0.76f, _e1173)) * rock_3));
            if (p_72.y > SNOW_START) {
                metal::float3 _e1356 = n_27;
                metal::float4 _e1357 = snowpack(p_72, _e1356, _e1088, noise_tex, repeat_samp);
                metal::float3 _e1358 = c_23;
                c_23 = metal::mix(_e1358, _e1357.xyz, _e1357.w);
                exposed = 1.0f - _e1357.w;
            }
            float _e1365 = exposed;
            if ((rock_3 * _e1365) > 0.001f) {
                metal::float3 _e1369 = n_27;
                metal::float3 _e1370 = n_27;
                metal::float3 _e1371 = rock_face(p_72, _e1370, footprint_1, noise_tex, repeat_samp);
                float _e1372 = exposed;
                n_27 = metal::normalize(metal::mix(_e1369, _e1371, rock_3 * _e1372));
            }
            float _e1382 = vis_3;
            vis_3 = _e1382 * (1.0f - (0.97f * s_22.paint.w));
            metal::float3 _e1390 = c_23;
            c_23 = _e1390 * (1.0f - (0.2f * s_22.paint.w));
            float _e1395 = noise(p_72.xz * 0.72f, noise_tex, repeat_samp);
            float _e1399 = noise(p_72.xz * 0.121f, noise_tex, repeat_samp);
            float wetline = (p_72.y + (0.54f * _e1395)) + (0.71f * _e1399);
            if ((p_72.y > 690.0f) && (p_72.y < 1292.0f)) {
                bool west = (((p_72.x + 6800.0f) * (p_72.x + 6800.0f)) + ((p_72.z - 4340.0f) * (p_72.z - 4340.0f))) < 8317440.0f;
                bool east_2 = (((p_72.x - 8920.0f) * (p_72.x - 8920.0f)) + ((p_72.z + 7930.0f) * (p_72.z + 7930.0f))) < 7182400.0f;
                if (west || east_2) {
                    float h_10 = p_72.y - (west ? 738.0f : 1264.0f);
                    float rim_4 = (metal::smoothstep(-1.0f, 0.3f, h_10) * (1.0f - metal::smoothstep(0.75f, 6.8f, h_10 + (_e1399 * 2.0f)))) * 0.88f;
                    metal::float3 gravel = metal::mix(metal::mk_float3(0.14f, 0.127f, 0.095f), metal::mk_float3(0.32f, 0.285f, 0.216f), _e1395);
                    metal::float3 _e1477 = c_23;
                    c_23 = metal::mix(_e1477, gravel * (0.55f + (0.45f * metal::smoothstep(0.2f, 2.1f, h_10))), rim_4);
                }
            }
            float tide = (1.0f - metal::smoothstep(1.0f, 2.48f, wetline)) * metal::smoothstep(-2.5f, 0.0f, p_72.y);
            metal::float3 _e1501 = c_23;
            c_23 = _e1501 * (1.0f - (tide * 0.47f));
            if ((p_72.y < 5.9f) && (dist_16 < 740.0f)) {
                float beach = 1.0f - metal::smoothstep(1.9f, 5.9f, p_72.y);
                metal::float2 _e1517 = rotate(p_72.xz, 0.61f);
                metal::float2 dunes = _e1517 * metal::mk_float2(0.57f, 2.29f);
                float _e1528 = noise(dunes * 0.077f, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07f * _e1399)) + (_e1528 * 6.42f));
                float _e1536 = noise(p_72.xz * 7.25f, noise_tex, repeat_samp);
                float close = 1.0f - metal::smoothstep(0.08f, 0.41f, footprint_1);
                float grain_4 = ((0.28f * (_e1536 - 0.5f)) - (0.33f * metal::smoothstep(0.83f, 0.97f, _e1536))) * close;
                float line_1 = 0.16f * metal::smoothstep(0.66f, 0.81f, _e1395);
                metal::float3 _e1576 = c_23;
                c_23 = _e1576 * (1.0f + ((beach * ((((0.064f * dune) + grain_4) + (0.14f * (_e1399 - 0.5f))) - line_1)) * (1.0f - metal::smoothstep(430.0f, 740.0f, dist_16))));
                metal::float3 _e1584 = c_23;
                c_23 = _e1584 + ((metal::mk_float3(0.004f, 0.012f, 0.02f) * beach) * tide);
            }
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68f, 0.95f, _e1589) * metal::smoothstep(2.0f, 8.0f, p_72.y)) * (1.0f - metal::smoothstep(670.0f, 1010.0f, p_72.y));
            metal::float2 _e1605 = rotate(p_72.xz, 0.417f);
            float _e1612 = noise((_e1605 * metal::mk_float2(0.064f, 0.48f)) + metal::mk_float2(_e1283), noise_tex, repeat_samp);
            float _e1619 = noise((_e1605 * 0.109f) + metal::mk_float2(_e1399 * 0.24f), noise_tex, repeat_samp);
            float _e1624 = noise(_e1605 * metal::mk_float2(0.61f, 1.31f), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43f, 0.8f, ((0.41f * _e1102) + (0.35f * _e1619)) + (0.24f * _e1399));
            metal::float3 turf = metal::mix(metal::mk_float3(0.041f, 0.088f, 0.034f), metal::mk_float3(0.252f, 0.2f, 0.091f), fieldWear);
            metal::float3 _e1645 = c_23;
            c_23 = metal::mix(_e1645, turf, (0.42f * flats) * (1.0f - (0.72f * grove)));
            metal::float3 _e1683 = c_23;
            c_23 = _e1683 * (1.0f + (flats * (((0.34f * (_e1619 - 0.5f)) + ((0.23f * (_e1612 - 0.5f)) * (1.0f - metal::smoothstep(0.6f, 2.2f, footprint_1)))) + ((0.24f * (_e1624 - 0.5f)) * (1.0f - metal::smoothstep(0.18f, 0.8f, footprint_1))))));
            metal::float3 _e1685 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
            metal::float3 _e1686 = c_23;
            metal::float3 _e1687 = n_27;
            metal::float3 _e1688 = neighbourhood(_e1686, p_72, footprint_1, _e1687, noise_tex, repeat_samp);
            c_23 = _e1688;
            float _e1692 = n_27.y;
            float lotMask = metal::smoothstep(0.87f, 0.98f, _e1692) * metal::smoothstep(1.3f, 3.5f, p_72.y);
            metal::float3 _e1699 = c_23;
            c_23 = metal::mix(_e1699, metal::mk_float3(0.029f, 0.086f, 0.024f) * (0.66f + (0.72f * _e1619)), (_e1685.z * lotMask) * 0.93f);
            if (_e1685.y > 0.0f) {
                metal::float2 slab_2 = p_72.xz / metal::mk_float2(3.6f);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::mk_float2(0.5f)) * 3.6f;
                float cut_2 = (1.0f - metal::smoothstep(0.009f, 0.024f + (footprint_1 * 0.45f), metal::min(joint_6.x, joint_6.y))) * (1.0f - metal::smoothstep(0.05f, 0.47f, footprint_1));
                float _e1753 = noise(metal::floor(slab_2 + metal::mk_float2(0.5f)), noise_tex, repeat_samp);
                metal::float3 cement = metal::mk_float3(0.272f, 0.264f, 0.244f) * (((0.73f + (0.18f * _e1753)) + (0.32f * _e1624)) - (0.29f * cut_2));
                metal::float3 _e1765 = c_23;
                c_23 = metal::mix(_e1765, cement, _e1685.y * lotMask);
            }
            metal::float3 _e1769 = c_23;
            metal::float3 _e1770 = city_floor(_e1769, p_72, footprint_1, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
            c_23 = _e1770 * _e1685.x;
            metal::float3 _e1773 = c_23;
            metal::float3 _e1774 = n_27;
            metal::float3 _e1775 = resort_sand(_e1773, p_72, _e1774, noise_tex, repeat_samp);
            c_23 = _e1775;
            metal::float3 _e1776 = c_23;
            metal::float4 _e1781 = g.pavement.inner[0];
            float _e1787 = noise(p_72.xz * 0.84f, noise_tex, repeat_samp);
            metal::float3 _e1788 = runway(_e1776, p_72.xz - _e1781.xy, _e1787, dist_16, footprint_1, g, noise_tex, repeat_samp);
            c_23 = _e1788;
            if (dist_16 < 380.0f) {
                float _e1794 = noise(p_72.xz * 3.31f, noise_tex, repeat_samp);
                metal::float3 _e1799 = c_23;
                c_23 = _e1799 * (0.92f + (_e1794 * 0.16f));
            }
            if ((dist_16 > 2170.0f) && !(airport_2)) {
                metal::float3 _e1805 = c_23;
                metal::float3 _e1806 = n_27;
                float _e1807 = vis_3;
                metal::float3 _e1812 = land_radiance(_e1805, p_72, _e1806, dist_16, light_5 * _e1807, s_22.part, s_22.paint.xyz, g, height_tex);
                metal::float3 _e1814 = fog(_e1812, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1815 = tonemap(_e1814);
                metal::float4 _e1816 = hills(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
                return metal::mix(_e1815, _e1816, metal::smoothstep(3290.0f, 5180.0f, dist_16));
            }
        } else {
            if (s_22.part >= 90.0f) {
                metal::float4 _e1827 = g.eye;
                metal::float3 _e1831 = n_27;
                metal::float3 _e1833 = sky_from(p_72, metal::reflect(metal::normalize(s_22.p - _e1827.xyz), _e1831), g, noise_tex, repeat_samp, twilight_map);
                if (s_22.paint.w == 4.0f) {
                    metal::float3 _e1838 = c_23;
                    metal::float3 _e1842 = fog(_e1838 * 2.5f, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                    metal::float4 _e1843 = tonemap(_e1842);
                    return _e1843;
                }
                if (s_22.paint.w == 3.0f) {
                    metal::float3 _e1848 = c_23;
                    c_23 = (0.42f * _e1848) + (0.61f * _e1833);
                }
                if (s_22.paint.w == 2.0f) {
                    metal::float3 _e1858 = c_23;
                    c_23 = metal::mix(_e1858, _e1833, 0.29f);
                }
                metal::float4 _e1864 = g.eye;
                metal::float3 _e1868 = n_27;
                metal::float3 glint = metal::reflect(metal::normalize(s_22.p - _e1864.xyz), _e1868);
                metal::float4 _e1873 = g.eye;
                metal::float3 _e1877 = n_27;
                float facing_1 = 1.0f - metal::abs(metal::dot(metal::normalize(s_22.p - _e1873.xyz), _e1877));
                metal::float4 _e1884 = g.sun;
                float _e1887 = sat(metal::dot(glint, _e1884.xyz));
                float _e1892 = vis_3;
                float coat_1 = (metal::pow(_e1887, 93.0f) * 0.79f) * _e1892;
                metal::float3 _e1894 = c_23;
                metal::float3 _e1902 = sunColor(g);
                c_23 = metal::mix(_e1894, _e1833, 0.037f + (((0.137f * facing_1) * facing_1) * facing_1)) + (coat_1 * _e1902);
                float _e1908 = noise(p_72.xz * 3.7f, noise_tex, repeat_samp);
                metal::float3 _e1913 = c_23;
                c_23 = _e1913 * (0.965f + (0.062f * _e1908));
            } else {
                if (s_22.part == 88.0f) {
                    metal::float4 _e1921 = g.eye;
                    metal::float3 v_34 = metal::normalize(s_22.p - _e1921.xyz);
                    metal::float3 _e1925 = n_27;
                    metal::float3 _e1927 = sky_from(p_72, metal::reflect(v_34, _e1925), g, noise_tex, repeat_samp, twilight_map);
                    float _e1929 = c_23.z;
                    float _e1931 = c_23.x;
                    if (_e1929 > (_e1931 + 0.06f)) {
                        metal::float3 _e1935 = n_27;
                        float _e1940 = sat(1.0f - metal::abs(metal::dot(v_34, _e1935)));
                        float tint_5 = 0.24f + (0.53f * metal::pow(_e1940, 4.0f));
                        float band_4 = 1.0f - metal::smoothstep(0.06f, 0.23f, metal::abs(metal::fract((p_72.x + p_72.z) * 0.72f) - 0.5f));
                        metal::float3 _e1961 = c_23;
                        c_23 = metal::mix(_e1961, _e1927, tint_5) * (0.77f + (0.24f * band_4));
                    } else {
                        metal::float3 _e1970 = c_23;
                        c_23 = _e1970 + (0.071f * _e1927);
                    }
                } else {
                    if (s_22.part == 87.0f) {
                        metal::float4 _e1978 = g.eye;
                        metal::float3 _e1982 = n_27;
                        float _e1985 = sat(metal::abs(metal::dot(metal::normalize(s_22.p - _e1978.xyz), _e1982)));
                        float rim_5 = metal::pow(1.0f - _e1985, 3.0f);
                        metal::float3 _e1992 = horizon(g);
                        metal::float3 _e1994 = c_23;
                        c_23 = _e1994 + ((0.13f * rim_5) * _e1992);
                    } else {
                        if (s_22.part == 86.0f) {
                            float shelf_1 = s_22.paint.w;
                            float _e2007 = noise3_((p_72 * 0.416f) + metal::mk_float3(shelf_1 * 5.0f), noise_tex, repeat_samp);
                            float _e2015 = noise3_((p_72 * metal::mk_float3(0.95f, 3.0f, 1.4f)) + metal::mk_float3(_e2007), noise_tex, repeat_samp);
                            float _e2018 = noise3_(p_72 * 5.1f, noise_tex, repeat_samp);
                            float _e2022 = n_27.y;
                            float _e2023 = sat(_e2022);
                            float moss = metal::smoothstep(0.63f, 0.98f, _e2015 + (0.25f * _e2023)) * metal::smoothstep(0.67f, 1.7f, p_72.y);
                            metal::float3 _e2034 = surface_swell(p_72.xz, g);
                            float _e2043 = noise(p_72.xz * 0.71f, noise_tex, repeat_samp);
                            float waterline = ((_e2034.x * 0.36f) + 0.63f) + (0.32f * _e2043);
                            float damp = 1.0f - metal::smoothstep(waterline - 0.19f, waterline + 0.55f, p_72.y);
                            metal::float3 lichen = metal::mk_float3(0.203f, 0.227f, 0.06f) * (0.56f + (0.51f * _e2018));
                            float mica = ((0.66f + (0.38f * _e2007)) + (0.35f * (_e2015 - 0.5f))) + (0.17f * _e2018);
                            metal::float3 _e2076 = c_23;
                            c_23 = metal::mix(_e2076 * mica, lichen, moss * 0.49f);
                            metal::float4 _e2084 = g.eye;
                            metal::float3 _e2088 = n_27;
                            metal::float4 _e2092 = g.sun;
                            float _e2095 = sat(metal::dot(metal::reflect(metal::normalize(s_22.p - _e2084.xyz), _e2088), _e2092.xyz));
                            float spec = metal::pow(_e2095, 57.0f);
                            metal::float3 _e2098 = c_23;
                            metal::float3 _e2099 = c_23;
                            metal::float3 _e2107 = sunColor(g);
                            float _e2111 = vis_3;
                            c_23 = metal::mix(_e2098, ((_e2099 * 0.54f) + metal::mk_float3(0.01f, 0.026f, 0.026f)) + (((_e2107 * 0.37f) * spec) * _e2111), damp);
                        } else {
                            if (s_22.part == 85.0f) {
                                metal::float2 line_2 = metal::mk_float2(metal::dot(p_72.xz, metal::mk_float2(0.487f, 0.81f)), p_72.y);
                                float wood_2 = 1.0f - metal::smoothstep(0.005f, 0.028f + footprint_1, metal::abs(metal::fract(line_2.y * 6.0f) - 0.5f));
                                float _e2145 = noise(metal::mk_float2(line_2.x * 1.45f, line_2.y * 22.0f), noise_tex, repeat_samp);
                                float _e2149 = noise(p_72.xz * 0.33f, noise_tex, repeat_samp);
                                metal::float3 _e2166 = c_23;
                                c_23 = _e2166 * (((0.76f + (0.26f * _e2149)) + (0.22f * _e2145)) - ((0.23f * wood_2) * (1.0f - metal::smoothstep(0.021f, 0.22f, footprint_1))));
                                float _e2169 = n_27.y;
                                if ((_e2169 > 0.87f) && (p_72.x < -7800.0f)) {
                                    metal::float2 boards = metal::mk_float2(p_72.x, p_72.z) * metal::mk_float2(0.415f, 4.7f);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::mk_float2(0.5f));
                                    float _e2192 = curb_line(gaps.y, 0.063f, footprint_1 * 4.7f);
                                    float _e2194 = noise(metal::floor(boards), noise_tex, repeat_samp);
                                    metal::float3 _e2202 = c_23;
                                    c_23 = _e2202 * ((0.819f + (0.3f * _e2194)) - (0.23f * _e2192));
                                }
                            } else {
                                if (s_22.part == 3.5f) {
                                    const F1Surface valueF1 = qa_forward(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, _buffer_sizes);
                                    if (valueF1.complete) { return valueF1.color; }
                                    c_23 = valueF1.color.xyz;
                                } else {
                                    float _e2577 = n_27.y;
                                    if ((s_22.part < 1.5f) && (_e2577 < 0.7f)) {
                                        float k_10 = s_22.paint.w;
                                        float _e2585 = n_27.z;
                                        float _e2587 = n_27.x;
                                        metal::float2 uv_26 = metal::mk_float2(metal::dot(p_72.xz, metal::normalize(metal::mk_float2(_e2585, -(_e2587)) + metal::mk_float2(0.00001f))) * (0.254f + (0.09f * k_10)), p_72.y * 0.292f);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::mk_float2(0.5f));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127f, 0.003f, 0.35f);
                                        metal::float2 mask_5 = metal::mk_float2(1.0f) - metal::smoothstep(metal::mk_float2(0.416f, 0.32f) - metal::mk_float2(radius_4), metal::mk_float2(0.416f, 0.32f) + metal::mk_float2(radius_4), brick_1);
                                        float blur_2 = metal::smoothstep(0.92f, 4.3f, footprint_1);
                                        float glazing_1 = (k_10 > 0.69f) ? 0.39f : 0.73f;
                                        float window_1 = metal::mix(mask_5.x * mask_5.y, glazing_1, blur_2);
                                        metal::float4 _e2643 = g.eye;
                                        metal::float3 view_2 = metal::normalize(s_22.p - _e2643.xyz);
                                        metal::float3 _e2647 = n_27;
                                        metal::float3 paneRay = metal::reflect(view_2, _e2647);
                                        if (window_1 > 0.0f) {
                                            metal::float3 _e2654 = n_27;
                                            float _e2655 = vis_3;
                                            metal::float3 _e2657 = n_27;
                                            metal::float4 _e2660 = g.sun;
                                            float _e2663 = sat(metal::dot(_e2657, _e2660.xyz));
                                            metal::float3 _e2665 = window_sky(p_72, paneRay, (light_5 * _e2655) * _e2663, g, noise_tex, repeat_samp, twilight_map);
                                            metal::float3 _e2666 = city_reflection(p_72, _e2654, paneRay, footprint_1, _e2665, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                            reflectedSky = _e2666;
                                        }
                                        metal::float3 _e2671 = reflectedSky;
                                        float _e2679 = noise(metal::floor(uv_26), noise_tex, repeat_samp);
                                        metal::float3 paneColor = (metal::mk_float3(0.022f, 0.052f, 0.079f) + (_e2671 * (0.086f + (0.11f * k_10)))) + metal::mk_float3(0.082f * metal::mix(_e2679, 0.5f, blur_2));
                                        float stripe_1 = 1.0f - metal::smoothstep(0.19f, 0.22f, metal::abs(metal::fract((p_72.y * 0.028f) + k_10) - 0.5f));
                                        metal::float3 _e2699 = c_23;
                                        c_23 = (metal::mix(_e2699, paneColor, window_1) * (0.8f + (0.2f * metal::smoothstep(8.0f, 62.0f, p_72.y)))) * (1.0f - (0.153f * stripe_1));
                                        if (k_10 < 0.21f) {
                                            metal::float3 _e2721 = c_23;
                                            c_23 = _e2721 * metal::mk_float3(1.38f, 0.88f, 0.71f);
                                        }
                                    } else {
                                        if (s_22.part == 1.0f) {
                                            float _e2727 = slab_finish(p_72.xz, footprint_1, noise_tex, repeat_samp);
                                            metal::float3 _e2728 = c_23;
                                            c_23 = _e2728 * _e2727;
                                            if (((p_72.z < 8300.0f) && (p_72.z > 4200.0f)) && (metal::abs(p_72.x - 1010.0f) < 506.0f)) {
                                                float _e2747 = noise(p_72.xz * 0.49f, noise_tex, repeat_samp);
                                                float _e2752 = noise(metal::floor(p_72.xz * 0.25f), noise_tex, repeat_samp);
                                                float stains = metal::smoothstep(0.57f, 0.84f, (_e2747 * 0.61f) + (_e2752 * 0.39f));
                                                float tire_1 = metal::length((p_72.xz - metal::mk_float2(1316.0f, 6436.0f)) * metal::mk_float2(0.92f, 1.0f));
                                                float _e2777 = curb_line(metal::abs(tire_1 - 26.0f) - 0.98f, 0.171f, footprint_1);
                                                float turn = _e2777 * (1.0f - metal::smoothstep(0.19f, 1.06f, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0f, 27.0f, metal::length((p_72.xz - metal::mk_float2(1314.5f, 6425.0f)) * metal::mk_float2(0.77f, 1.45f)));
                                                metal::float3 _e2812 = c_23;
                                                c_23 = _e2812 * ((((0.938f + (0.118f * _e2752)) - (0.235f * stains)) - (0.175f * turn)) * (0.76f + (0.24f * apron_ao)));
                                            }
                                        } else {
                                            if (s_22.part == 8.0f) {
                                                metal::float2 plane = metal::mk_float2(p_72.x + p_72.z, p_72.y);
                                                metal::float2 pane = metal::fract(plane * metal::mk_float2(0.374f, 0.323f));
                                                float edge_12 = metal::min(metal::abs(pane.x - 0.5f), metal::abs(pane.y - 0.5f));
                                                float trim = (1.0f - metal::smoothstep(0.012f, 0.043f, edge_12)) * (1.0f - metal::smoothstep(0.43f, 1.7f, footprint_1));
                                                metal::float3 _e2847 = n_27;
                                                metal::float3 _e2848 = c_23;
                                                float _e2849 = vis_3;
                                                metal::float3 _e2852 = facade_glass(p_72, _e2847, _e2848, light_5 * _e2849, footprint_1, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                                metal::float4 _e2856 = g.eye;
                                                metal::float3 ray_14 = metal::normalize(s_22.p - _e2856.xyz);
                                                metal::float3 _e2860 = n_27;
                                                float _e2863 = sat(metal::abs(metal::dot(ray_14, _e2860)));
                                                float oblique = 1.0f - _e2863;
                                                metal::float2 parallax = plane - (metal::mk_float2(ray_14.x + ray_14.z, ray_14.y) * 1.46f);
                                                metal::float2 room_1 = metal::floor(parallax * metal::mk_float2(0.078f, 0.233f));
                                                float _e2884 = noise(room_1 + metal::mk_float2(1.7f), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27f, 0.76f, _e2884);
                                                float shade_6 = metal::fract(parallax.y * 0.233f);
                                                metal::float3 inside = metal::mix(metal::mk_float3(0.022f, 0.044f, 0.058f), metal::mk_float3(0.198f, 0.161f, 0.12f), blinds) * (0.51f + (0.47f * shade_6));
                                                float _e2910 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82f, 0.965f, shade_6) * (0.16f + (0.84f * (1.0f - _e2910)));
                                                c_23 = metal::mix(inside + (metal::mk_float3(0.63f, 0.415f, 0.179f) * lamps_1), _e2852, 0.64f + (0.36f * oblique));
                                                metal::float3 _e2929 = c_23;
                                                c_23 = metal::mix(_e2929, metal::mk_float3(0.174f, 0.219f, 0.241f), trim);
                                                metal::float3 _e2935 = c_23;
                                                metal::float3 _e2937 = fog(_e2935, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e2938 = tonemap(_e2937);
                                                return _e2938;
                                            } else {
                                                if (s_22.part == 9.0f) {
                                                    float corrugation = metal::cos((p_72.x + p_72.z) * 15.6f) * (1.0f - metal::smoothstep(0.125f, 0.46f, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_72.y * 0.338f) - 0.5f);
                                                    float _e2970 = noise(metal::mk_float2((p_72.x + p_72.z) * 0.45f, p_72.y * 0.04f), noise_tex, repeat_samp);
                                                    float _e2977 = noise(p_72.xz * 0.39f, noise_tex, repeat_samp);
                                                    float runoff = metal::smoothstep(0.62f, 0.91f, _e2970) * (0.19f + (0.18f * _e2977));
                                                    metal::float3 _e3006 = c_23;
                                                    c_23 = _e3006 * (((1.0f - runoff) * (0.95f + (0.076f * corrugation))) * (1.0f - ((0.205f * (1.0f - metal::smoothstep(0.012f, 0.037f, reveal))) * (1.0f - metal::smoothstep(0.32f, 2.0f, footprint_1)))));
                                                } else {
                                                    if (s_22.part == 4.0f) {
                                                        float _e3014 = g.sun.w;
                                                        metal::float3 _e3025 = fog((1.71f + (0.99f * (1.0f - _e3014))) * s_22.paint.xyz, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                        metal::float4 _e3026 = tonemap(_e3025);
                                                        return _e3026;
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (landing_1) {
        float _e3030 = gear_contact(s_22.p, g);
        contact_1 = _e3030;
    }
    metal::float3 _e3031 = c_23;
    metal::float3 _e3032 = n_27;
    float _e3033 = vis_3;
    float _e3038 = jet_1;
    float _e3039 = contact_1;
    metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);
    metal::float3 lit_9 = _e3040 * (1.0f - (0.18f * (base_5 ? 0.0f : s_22.occlusion.y)));
    metal::float3 _e3051 = fog(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap(_e3051);
    return _e3052;
}


static Res go(const Surface&s,const Globals&g){trace=0;metal::float4 c=qa_landscape(s,g,T0,S0,T1,T2,D0,S0,T3,D1,X0,1,2,X1,3,T4,X2,D2,BS);return {c,trace};}
}
namespace COPY{

metal::float3 z_road(
    float tag,
    metal::float3 a_7,
    metal::float3 p_39,
    float fp_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 tile = {};
    metal::float3 color_4 = {};
    float center_2 = {};
    float stripe = {};
    float _e7 = noise(p_39.xz * 0.43f, noise_tex, repeat_samp);
    float grain_1 = metal::mix(_e7, 0.5f, metal::smoothstep(0.6f, 2.0f, fp_4));
    float _e16 = noise(p_39.xz * 0.017f, noise_tex, repeat_samp);
    float near_1 = 1.0f - metal::smoothstep(0.4f, 1.8f, fp_4);
    metal::float2 st = a_7.xy;
    if (tag == 27.0f) {
        bool flagstone = a_7.z > 8.0f;
        bool promenade = a_7.z > 4.0f;
        bool brick = a_7.z < 2.6f;
        metal::float2 spacing = promenade ? (flagstone ? metal::mk_float2(0.51f, 0.88f) : metal::mk_float2(0.65f, 1.1f)) : (brick ? metal::mk_float2(1.72f, 2.31f) : metal::mk_float2(0.88f, 1.37f));
        tile = st * spacing;
        float _e53 = tile.y;
        float _e60 = tile.x;
        tile.x = _e60 + (0.5f * metal::fract(metal::floor(_e53) * 0.5f));
        metal::float2 _e62 = tile;
        metal::float2 seam = metal::abs(metal::fract(_e62) - metal::mk_float2(0.5f));
        float _e72 = curb_line(metal::min(seam.x, seam.y), 0.027f, fp_4);
        float grout = 0.31f * _e72;
        float _e84 = curb_line((metal::abs(st.y) - (a_7.z * 0.5f)) - 0.13f, 0.13f, fp_4);
        if (metal::abs(a_7.z - 8.5f) < 0.01f) {
            float _e96 = curb_line(metal::abs(st.y) - 3.55f, 0.25f, fp_4);
            float _e102 = curb_line(metal::abs(st.y) - 3.05f, 0.07f, fp_4);
            float _e112 = curb_line(metal::fract(st.x / 11.0f) - 0.5f, 0.011f, fp_4 / 11.0f);
            metal::float3 stone_1 = metal::mix(metal::mk_float3(0.441f, 0.453f, 0.435f), metal::mk_float3(0.139f, 0.158f, 0.173f), _e96);
            return metal::mix(stone_1, metal::mk_float3(0.58f, 0.341f, 0.175f), _e102) * (((0.91f + (0.16f * grain_1)) + (0.09f * _e16)) - (near_1 * (grout + (0.23f * _e112))));
        }
        metal::float3 paving_1 = promenade ? (flagstone ? metal::mk_float3(0.506f, 0.437f, 0.326f) : metal::mk_float3(0.425f, 0.43f, 0.414f)) : (brick ? metal::mk_float3(0.36f, 0.235f, 0.172f) : metal::mk_float3(0.446f, 0.423f, 0.361f));
        float _e168 = curb_line((metal::abs(st.y) - (a_7.z * 0.5f)) + 0.52f, 0.126f, fp_4);
        metal::float3 c_26 = paving_1 * (((0.87f + (0.18f * grain_1)) + (0.12f * _e16)) + (near_1 * ((0.16f * _e84) - grout)));
        return metal::mix(c_26, metal::mk_float3(0.733f, 0.528f, 0.222f), (_e168 * near_1) * (promenade ? 0.79f : 0.19f));
    }
    float half_road = metal::max(1.0f, a_7.z * 0.5f) - 0.57f;
    bool minor = tag == 26.0f;
    bool avenue = a_7.z > 14.5f;
    float lane = avenue ? (half_road * 0.5f) : half_road;
    float lateral = metal::abs(st.y);
    float wheel = metal::abs(metal::fract(lateral / lane) - 0.5f) * lane;
    float _e221 = curb_line(wheel - metal::min(0.764f, 0.241f * lane), 0.26f, fp_4);
    float slope_2 = 1.0f - (0.168f * metal::smoothstep(half_road - 0.47f, half_road + 0.4f, lateral));
    bool quay = avenue && (a_7.z < 19.4f);
    bool narrow = a_7.z < 12.3f;
    bool bus = (a_7.z > 13.2f) && !(avenue);
    color_4 = minor ? metal::mk_float3(0.173f, 0.175f, 0.171f) : metal::mk_float3(0.122f, 0.138f, 0.152f);
    if (quay) {
        color_4 = metal::mk_float3(0.132f, 0.142f, 0.145f);
    }
    if (narrow && !(minor)) {
        color_4 = metal::mk_float3(0.152f, 0.144f, 0.126f);
    }
    if (minor) {
        metal::float2 cobble = metal::fract(st * metal::mk_float2(1.87f, 2.45f));
        float _e276 = curb_line(metal::min(cobble.x, cobble.y), 0.057f, fp_4 * 2.0f);
        metal::float3 _e280 = color_4;
        color_4 = _e280 * (1.0f - ((near_1 * 0.29f) * _e276));
    }
    float _e286 = curb_line((lateral - half_road) + 0.21f, 0.18f, fp_4);
    float _e296 = curb_line(metal::fract(st.x / 27.0f) - 0.5f, 0.021f, fp_4 / 27.0f);
    metal::float3 _e304 = color_4;
    color_4 = _e304 * (1.0f - (_e286 * (0.12f + (0.45f * _e296))));
    if (bus || quay) {
        float bike = 1.0f - metal::smoothstep(1.35f, 1.6f, half_road - lateral);
        metal::float3 _e313 = color_4;
        color_4 = metal::mix(_e313, quay ? metal::mk_float3(0.085f, 0.239f, 0.174f) : metal::mk_float3(0.327f, 0.096f, 0.069f), 0.66f * bike);
    }
    float repair = 1.0f - metal::smoothstep(0.91f, 1.01f, metal::abs(metal::fract((st.x * 0.028f) + (0.009f * grain_1)) - 0.5f) * 2.0f);
    metal::float3 _e351 = color_4;
    color_4 = _e351 * (1.0f - (((0.115f * near_1) * repair) * metal::step(0.69f, _e16)));
    float _e361 = noise((st * metal::mk_float2(0.041f, 0.76f)) + metal::mk_float2(0.26f * _e16), noise_tex, repeat_samp);
    float _e370 = noise(metal::floor(st * metal::mk_float2(0.054f, 0.34f)) + metal::mk_float2(0.047f), noise_tex, repeat_samp);
    metal::float3 _e393 = color_4;
    color_4 = _e393 * (slope_2 * ((((0.73f + (0.31f * _e16)) + (0.18f * grain_1)) - (0.18f * _e221)) + (near_1 * ((0.16f * (_e361 - 0.5f)) + (0.19f * (_e370 - 0.5f))))));
    metal::float3 _e403 = color_4;
    color_4 = _e403 * (0.83f + (0.17f * metal::smoothstep(0.0f, 1.35f, half_road - lateral)));
    if (!(minor)) {
        float _e413 = curb_line(lateral - ((tag == 24.0f) ? 0.187f : 0.0f), 0.095f, fp_4);
        center_2 = _e413;
        float _e417 = curb_line(lateral - half_road, 0.113f, fp_4);
        stripe = _e417;
        if (avenue) {
            float _e421 = curb_line(lateral - lane, 0.096f, fp_4);
            float _e431 = curb_line(metal::fract(st.x / 8.4f) - 0.5f, 0.226f, fp_4 / 8.4f);
            float _e433 = stripe;
            stripe = _e433 + (_e421 * _e431);
        }
        if (tag == 28.0f) {
            center_2 = 0.0f;
            if (avenue) {
                metal::float3 _e438 = color_4;
                color_4 = metal::mix(_e438, metal::mk_float3(0.31f, 0.145f, 0.088f), 0.38f);
            }
            float _e454 = curb_line(metal::fract(st.y / 1.188f) - 0.5f, 0.245f, fp_4 / 1.188f);
            float _e457 = curb_line(lateral, half_road - 0.22f, fp_4);
            stripe = _e454 * _e457;
        }
        if (narrow) {
            float _e468 = curb_line(metal::fract(st.x / 6.0f) - 0.5f, 0.23f, fp_4 / 6.0f);
            float _e469 = center_2;
            center_2 = _e469 * _e468;
        }
        if (quay || bus) {
            float _e476 = curb_line((lateral - half_road) + 1.5f, 0.086f, fp_4);
            float _e477 = stripe;
            stripe = _e477 + _e476;
        }
        float fresh = 0.72f + (0.16f * grain_1);
        metal::float3 _e483 = color_4;
        float _e488 = stripe;
        float _e490 = sat(_e488 * fresh);
        color_4 = metal::mix(_e483, metal::mk_float3(0.94f, 0.94f, 0.86f), _e490);
        metal::float3 _e492 = color_4;
        float _e497 = center_2;
        color_4 = metal::mix(_e492, metal::mk_float3(0.98f, 0.66f, 0.14f), _e497 * fresh);
    }
    metal::float3 _e500 = color_4;
    return _e500;
}

metal::float3 z_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_19 = {};
    metal::float2 uv_3 = {};
    metal::float2 w = metal::mk_float2(0.355f, 0.313f);
    metal::float3 glass = {};
    float k_6 = metal::rint(a_8.w);
    c_19 = a_8.xyz;
    if (k_6 == 50.0f) {
        metal::float3 _e12 = park_turf(p_42.xz, noise_tex, repeat_samp);
        return _e12;
    }
    if ((k_6 == 66.0f) || (k_6 == 65.0f)) {
        metal::float2 _e20 = rotate(p_42.xz, 0.13f);
        metal::float2 uv_17 = _e20 * 0.24f;
        metal::float2 gap_1 = metal::abs(metal::fract(uv_17) - metal::mk_float2(0.5f));
        float _e34 = curb_line(metal::min(gap_1.x, gap_1.y), 0.009f, fp_6 * 0.24f);
        metal::float3 _e35 = c_19;
        float _e37 = noise(metal::floor(uv_17), noise_tex, repeat_samp);
        float _e45 = noise(p_42.xz * 1.35f, noise_tex, repeat_samp);
        return _e35 * (((0.93f + (0.09f * _e37)) + (0.05f * _e45)) - ((0.23f * _e34) * (1.0f - metal::smoothstep(0.15f, 1.6f, fp_6))));
    }
    if (k_6 == 67.0f) {
        metal::float2 _e63 = rotate(p_42.xz, 0.06f);
        uv_3 = _e63 * metal::mk_float2(1.14f, 2.6f);
        float _e71 = uv_3.y;
        float _e77 = uv_3.x;
        uv_3.x = _e77 + (0.5f * metal::fmod(metal::floor(_e71), 2.0f));
        metal::float2 _e79 = uv_3;
        metal::float2 gap_2 = metal::abs(metal::fract(_e79 + metal::mk_float2(0.5f)) - metal::mk_float2(0.5f));
        metal::float3 _e88 = c_19;
        metal::float2 _e89 = uv_3;
        float _e91 = noise(metal::floor(_e89), noise_tex, repeat_samp);
        float _e100 = curb_line(metal::min(gap_2.x, gap_2.y), 0.042f, fp_6);
        return _e88 * ((0.83f + (0.27f * _e91)) - ((0.28f * _e100) * (1.0f - metal::smoothstep(0.1f, 0.65f, fp_6))));
    }
    if (k_6 == 48.0f) {
        float _e116 = noise(p_42.xz * 13.0f, noise_tex, repeat_samp);
        float grain_2 = metal::mix(_e116, 0.5f, metal::smoothstep(0.026f, 0.15f, fp_6));
        metal::float3 _e122 = c_19;
        float _e126 = noise(p_42.xz * 0.36f, noise_tex, repeat_samp);
        return _e122 * ((0.79f + (0.24f * _e126)) + (0.19f * grain_2));
    }
    if (k_6 == 46.0f) {
        metal::float2 _e139 = rotate(p_42.xz, 0.25f);
        metal::float2 uv_18 = _e139 * metal::mk_float2(0.74f, 1.57f);
        metal::float2 joint_1 = metal::abs(metal::fract(uv_18) - metal::mk_float2(0.5f));
        float _e152 = noise(p_42.xz * 1.46f, noise_tex, repeat_samp);
        float _e157 = curb_line(metal::min(joint_1.x, joint_1.y), 0.036f, fp_6);
        float _e161 = noise(metal::floor(uv_18) * 0.28f, noise_tex, repeat_samp);
        metal::float3 _e162 = c_19;
        return _e162 * (((0.84f + (0.28f * _e161)) + (0.19f * (_e152 - 0.5f))) - ((0.28f * _e157) * (1.0f - metal::smoothstep(0.25f, 1.0f, fp_6))));
    }
    if ((k_6 >= 24.0f) && (k_6 <= 28.0f)) {
        metal::float3 _e187 = c_19;
        metal::float3 _e188 = z_road(k_6, _e187, p_42, fp_6, noise_tex, repeat_samp);
        return _e188;
    }
    if (k_6 == 31.0f) {
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092f) + metal::mk_float2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::mk_float2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::mk_float3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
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
        metal::float3 river = _e285 ? metal::mk_float3(0.031f, 0.017f, 0.039f) : metal::mk_float3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
    float near_2 = 1.0f - metal::smoothstep(0.35f, 1.8f, fp_6);
    if (((k_6 >= 1.0f) && (k_6 <= 5.0f)) && (metal::abs(n_12.y) < 0.58f)) {
        metal::float2 tangent = metal::normalize(metal::mk_float2(n_12.z, -(n_12.x)) + metal::mk_float2(0.00001f));
        float u_7 = metal::dot(p_42.xz, tangent);
        metal::float2 pitch_2 = (k_6 == 3.0f) ? metal::mk_float2(4.25f, 3.19f) : metal::mk_float2(2.45f, 3.63f);
        float _e366 = curb_line(metal::fract((p_42.y / 14.3f) + 0.028f) - 0.5f, 0.058f, fp_6 / 14.3f);
        float _e379 = curb_line(metal::fract(u_7 / (pitch_2.x * 2.0f)) - 0.5f, 0.071f, fp_6 / (pitch_2.x * 2.0f));
        metal::float2 cells_1 = metal::mk_float2(u_7, p_42.y) / pitch_2;
        metal::float2 panes = metal::abs(metal::fract(cells_1) - metal::mk_float2(0.5f));
        if (k_6 == 2.0f) {
            w = metal::mk_float2(0.332f, 0.31f);
        }
        if (k_6 == 3.0f) {
            w = metal::mk_float2(0.211f, 0.246f);
        }
        if (k_6 == 4.0f) {
            w = metal::mk_float2(0.286f, 0.32f);
        }
        if (k_6 == 5.0f) {
            w = metal::mk_float2(0.401f, 0.362f);
        }
        metal::float3 masonry = (k_6 == 3.0f) ? metal::mk_float3(0.36f, 0.179f, 0.111f) : metal::mk_float3(0.35f, 0.338f, 0.3f);
        metal::float3 _e423 = c_19;
        c_19 = metal::mix(_e423, masonry, (k_6 == 5.0f) ? 0.31f : 0.59f);
        metal::float2 aa_1 = metal::clamp(metal::mk_float2(0.55f * fp_6) / pitch_2, metal::mk_float2(0.005f), metal::mk_float2(0.45f));
        metal::float2 _e439 = w;
        metal::float2 _e441 = w;
        metal::float2 band_2 = metal::mk_float2(1.0f) - metal::smoothstep(_e439 - aa_1, _e441 + aa_1, panes);
        float fade_1 = metal::smoothstep(0.75f, 3.8f, fp_6);
        float _e454 = w.x;
        float _e456 = w.y;
        float mask_1 = metal::mix(band_2.x * band_2.y, (_e454 * _e456) * 4.0f, fade_1);
        metal::float4 _e463 = g.origin;
        metal::float4 _e468 = g.eye;
        metal::float3 dir_2 = metal::reflect(metal::normalize((p_42 - _e463.xyz) - _e468.xyz), n_12);
        metal::float4 _e475 = g.sun;
        float _e478 = sat(metal::dot(n_12, _e475.xyz));
        bool _e481 = no_direct_sun(g);
        float exposure_3 = _e481 ? 0.0f : (_e478 * light_1);
        metal::float3 _e483 = window_sky(p_42, dir_2, exposure_3, g, noise_tex, repeat_samp, twilight_map);
        float _e485 = noise(metal::floor(cells_1), noise_tex, repeat_samp);
        float room = metal::mix(_e485, 0.5f, fade_1);
        float _e496 = noise(metal::floor(cells_1 * metal::mk_float2(0.25f, 0.5f)) + metal::mk_float2(k_6, 12.0f), noise_tex, repeat_samp);
        float _e502 = noise(metal::mk_float2(metal::floor(cells_1.y), k_6 * 7.14f), noise_tex, repeat_samp);
        float lamps = metal::smoothstep(0.589f, 0.78f, ((0.68f * room) + (0.23f * _e496)) + (0.21f * _e502));
        float _e517 = g.sun.w;
        float lit_5 = (1.0f - _e517) * metal::mix(lamps, 0.166f, fade_1);
        metal::float3 shade_3 = metal::mix(metal::mk_float3(1.0f, 0.436f, 0.153f), metal::mk_float3(0.7f, 0.844f, 1.0f), metal::smoothstep(0.39f, 0.87f, _e496 + (0.11f * _e502)));
        float horizonFade = metal::smoothstep(17.0f, 102.0f, p_42.y);
        metal::float4 _e544 = g.origin;
        metal::float4 _e549 = g.eye;
        metal::float3 view = metal::normalize((p_42 - _e544.xyz) - _e549.xyz);
        float _e555 = sat(metal::abs(metal::dot(n_12, view)));
        float grazing = metal::pow(1.0f - _e555, 3.0f);
        metal::float3 coating = metal::mix(metal::mk_float3(0.025f, 0.082f, 0.113f), metal::mk_float3(0.052f, 0.068f, 0.072f), 0.26f + (0.46f * _e502));
        metal::float3 _e573 = c_19;
        glass = (((coating + (_e573 * 0.083f)) * (0.48f + (0.77f * exposure_3))) + (_e483 * (((0.101f + (0.113f * room)) + (0.24f * grazing)) + (0.058f * horizonFade)))) + ((shade_3 * lit_5) * 1.41f);
        if ((a_8.w - k_6) > 0.3125f) {
            metal::float3 _e603 = c_19;
            glass = (((coating + (_e603 * 0.083f)) * (0.52f + (0.53f * exposure_3))) + (_e483 * 0.072f)) + ((shade_3 * lit_5) * 1.41f);
        } else {
            float _e622 = g.optics.x;
            if (((_e622 > 0.5f) && (mask_1 > 0.025f)) && (k_6 != 3.0f)) {
                metal::float3 _e632 = facade_glass(p_42, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                metal::float3 _e633 = glass;
                glass = metal::mix(_e633, _e632, ((k_6 == 1.0f) || (k_6 == 5.0f)) ? 0.69f : 0.42f) + ((shade_3 * lit_5) * 0.54f);
            }
        }
        float _e649 = w.y;
        float _e654 = curb_line(panes.y - _e649, 0.025f, fp_6 / pitch_2.y);
        float _e659 = curb_line(panes.x, 0.012f, fp_6 / pitch_2.x);
        metal::float3 frame = (k_6 == 4.0f) ? metal::mk_float3(0.424f, 0.399f, 0.342f) : metal::mk_float3(0.203f, 0.217f, 0.231f);
        metal::float4 _e673 = g.origin;
        metal::float4 _e678 = g.eye;
        float d_11 = metal::length((p_42 - _e673.xyz) - _e678.xyz);
        metal::float3 _e682 = c_19;
        metal::float3 _e686 = land_radiance(_e682, p_42, n_12, d_11, light_1, 3.5f, metal::mk_float3(0.0f), g, height_tex);
        metal::float3 _e690 = land_radiance(frame, p_42, n_12, d_11, light_1, 3.5f, metal::mk_float3(0.0f), g, height_tex);
        metal::float3 _e691 = glass;
        metal::float3 surface_1 = metal::mix(_e686, _e691, mask_1 * (1.0f - (0.26f * _e659))) * (1.0f - (0.22f * _e654));
        metal::float3 frontage = metal::mix(surface_1, _e690, _e379 * ((k_6 == 3.0f) ? 0.19f : 0.44f)) * (1.0f - (0.27f * _e366));
        float _e727 = noise(metal::floor(cells_1) + metal::mk_float2(0.91f), noise_tex, repeat_samp);
        float lobby = (((1.0f - metal::smoothstep(25.0f, 38.0f, p_42.y)) * mask_1) * near_2) * _e727;
        float _e746 = g.sun.w;
        return (frontage * (0.88f + (0.12f * metal::smoothstep(23.0f, 85.0f, p_42.y)))) + ((metal::mk_float3(0.355f, 0.195f, 0.068f) * lobby) * (1.0f - _e746));
    } else {
        if (((((k_6 == 6.0f) || (k_6 == 12.0f)) || (k_6 == 11.0f)) || (k_6 == 7.0f)) || (k_6 == 19.0f)) {
            float _e768 = noise(p_42.xz * 0.43f, noise_tex, repeat_samp);
            metal::float2 scale = (k_6 == 12.0f) ? metal::mk_float2(2.82f, 3.21f) : metal::mk_float2(0.72f, 1.35f);
            metal::float2 gap_3 = metal::abs(metal::fract(p_42.xz * scale) - metal::mk_float2(0.5f));
            float _e795 = curb_line(metal::min(gap_3.x, gap_3.y), 0.038f, fp_6);
            metal::float3 _e798 = c_19;
            c_19 = _e798 * ((0.86f + (0.19f * _e768)) - ((0.25f * near_2) * _e795));
            if ((k_6 == 6.0f) && (n_12.y > 0.85f)) {
                metal::float2 panels = metal::abs(metal::fract((p_42.xz + metal::mk_float2(p_42.y, 0.0f)) / metal::mk_float2(3.77f, 7.55f)) - metal::mk_float2(0.5f));
                float _e826 = curb_line(metal::min(panels.x, panels.y), 0.052f, fp_6 * 0.23f);
                float _e840 = noise(metal::floor((p_42.xz + metal::mk_float2(p_42.y, 0.0f)) / metal::mk_float2(3.77f, 7.55f)) + metal::mk_float2(0.13f), noise_tex, repeat_samp);
                float _e846 = noise(p_42.xz * 0.23f, noise_tex, repeat_samp);
                float _e852 = noise(p_42.xz * 0.064f, noise_tex, repeat_samp);
                float stain = metal::smoothstep(0.54f, 0.86f, (_e846 * 0.54f) + (_e852 * 0.46f));
                float _e860 = noise(p_42.xz * 0.069f, noise_tex, repeat_samp);
                metal::float3 _e879 = c_19;
                c_19 = _e879 * (((((0.67f + (0.26f * _e860)) + (0.17f * _e768)) - (0.29f * _e826)) + (0.28f * (_e840 - 0.5f))) - (0.27f * stain));
                metal::float3 _e881 = c_19;
                metal::float3 _e882 = c_19;
                float _e895 = noise(metal::mk_float2(metal::floor(p_42.y * 0.51f), 0.2f), noise_tex, repeat_samp);
                c_19 = metal::mix(_e881, _e882.zyx * metal::mk_float3(1.26f, 1.09f, 0.81f), 0.53f * _e895);
            }
            if (k_6 == 19.0f) {
                metal::float2 uv_19 = metal::abs(metal::fract(p_42.xz / metal::mk_float2(2.96f, 12.8f)) - metal::mk_float2(0.5f));
                float _e917 = curb_line(uv_19.x, 0.028f, fp_6 / 3.0f);
                metal::float3 _e924 = c_19;
                c_19 = _e924 + ((metal::mk_float3(0.63f) * _e917) * metal::smoothstep(0.15f, 0.21f, uv_19.y));
            }
            if (k_6 == 11.0f) {
                metal::float3 _e932 = c_19;
                c_19 = _e932 + metal::mk_float3(0.021f, 0.052f, 0.085f);
            }
        } else {
            if (k_6 == 23.0f) {
                metal::float3 _e936 = c_19;
                float _e952 = curb_line(metal::fract((p_42.x + p_42.z) * 0.54f) - 0.5f, 0.063f, fp_6 * 0.54f);
                c_19 = metal::mix(_e936, metal::mk_float3(0.039f, 0.091f, 0.137f), 0.61f * (1.0f - _e952));
            } else {
                if (((k_6 == 13.0f) || (k_6 == 20.0f)) || (k_6 == 21.0f)) {
                    metal::float3 _e966 = c_19;
                    float _e977 = g.sun.w;
                    c_19 = ((k_6 != 13.0f) ? metal::mk_float3(1.0f, 0.22f, 0.07f) : _e966) * (1.0f + (2.7f * (1.0f - _e977)));
                } else {
                    if (((k_6 == 14.0f) || (k_6 == 18.0f)) || (k_6 == 22.0f)) {
                        if ((k_6 == 14.0f) && (n_12.y > 0.8f)) {
                            metal::float2 louver = metal::abs(metal::fract(p_42.xz * 0.237f) - metal::mk_float2(0.5f));
                            float _e1010 = noise(p_42.xz * 0.128f, noise_tex, repeat_samp);
                            float _e1021 = curb_line(metal::length(louver) - 0.24f, 0.097f, fp_6 * 0.237f);
                            metal::float3 _e1025 = c_19;
                            c_19 = _e1025 * ((0.76f + (0.21f * _e1010)) - (0.43f * _e1021));
                        } else {
                            float _e1038 = curb_line(metal::fract(p_42.y * 2.7f) - 0.5f, 0.11f, fp_6 * 2.7f);
                            metal::float3 _e1042 = c_19;
                            c_19 = _e1042 * (1.0f - ((0.19f * near_2) * _e1038));
                        }
                    } else {
                        if (((k_6 == 30.0f) || (k_6 == 9.0f)) || (k_6 == 16.0f)) {
                            float _e1060 = noise((p_42.xz * 0.44f) + metal::mk_float2(p_42.y * 0.24f), noise_tex, repeat_samp);
                            float _e1069 = noise((p_42.xz * 0.96f) - metal::mk_float2(p_42.y * 0.31f), noise_tex, repeat_samp);
                            float _e1073 = noise(p_42.xz * 0.061f, noise_tex, repeat_samp);
                            metal::float3 _e1082 = c_19;
                            c_19 = _e1082 * ((0.53f + (0.63f * _e1060)) + ((0.28f * _e1069) * near_2));
                            if (k_6 == 30.0f) {
                                metal::float3 _e1095 = c_19;
                                c_19 = _e1095 * metal::mix(metal::mk_float3(0.61f, 0.72f, 0.79f), metal::mk_float3(1.25f, 1.0f, 0.72f), _e1073);
                                float _e1100 = sat(n_12.y + 0.18f);
                                metal::float3 _e1105 = c_19;
                                c_19 = _e1105 * (0.64f + (0.36f * _e1100));
                            }
                        } else {
                            if (k_6 == 29.0f) {
                                metal::float3 _e1109 = c_19;
                                c_19 = metal::mix(_e1109, metal::mk_float3(0.015f, 0.046f, 0.069f), metal::smoothstep(0.06f, 0.49f, metal::abs(n_12.y)) * (1.0f - metal::smoothstep(0.74f, 0.99f, metal::abs(n_12.y))));
                            } else {
                                float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y))));
                            }
                        }
                    }
                }
            }
        }
    }
    metal::float3 _e1156 = c_19;
    return _e1156;
}

metal::float3 z_wall(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::mk_float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz : metal::mk_float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::mk_float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::mk_float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::mk_float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::mk_float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::mk_float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::mk_float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::mk_float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::mk_float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::mk_float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::mk_float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::mk_float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::mk_float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

metal::float3 z_kovik(
    float k_5,
    metal::float3 albedo_2,
    metal::float3 p_45,
    metal::float3 n_15,
    float d_3,
    float fp_9,
    float sun_3,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float2 tangent_1 = metal::normalize(metal::mk_float2(n_15.z, -(n_15.x)) + metal::mk_float2(0.00001f));
    float u_9 = metal::dot(p_45.xz, tangent_1);
    if (k_5 == 60.0f) {
        float rib_1 = metal::abs(metal::fract(u_9 * 2.9f) - 0.5f);
        float seam_2 = metal::abs(metal::fract(p_45.y * 4.6f) - 0.5f);
        float detail_1 = 1.0f - metal::smoothstep(0.07f, 0.38f, fp_9);
        float _e45 = noise(metal::floor(metal::mk_float2(u_9 * 2.9f, p_45.y * 4.6f)), noise_tex, repeat_samp);
        float tile_3 = metal::mix(1.0f, ((0.88f + (0.23f * _e45)) - (0.16f * (1.0f - metal::smoothstep(0.02f, 0.13f, seam_2)))) + (0.1f * metal::smoothstep(0.3f, 0.5f, rib_1)), detail_1);
        metal::float3 _e67 = land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
        return _e67;
    }
    if (k_5 == 59.0f) {
        metal::float2 uv_21 = metal::mk_float2(u_9 / 1.62f, (p_45.y - 42.69f) / 4.06f);
        metal::float2 cell_4 = metal::abs(metal::fract(uv_21) - metal::mk_float2(0.5f));
        float _e89 = curb_line(0.5f - cell_4.x, 0.029f, fp_9 * 0.58f);
        float apron_1 = metal::smoothstep(0.36f - metal::min(0.15f, fp_9 * 0.21f), 0.41f + metal::min(0.15f, fp_9 * 0.21f), cell_4.y);
        metal::float3 _e105 = facade_glass(p_45, n_15, albedo_2, sun_3, fp_9, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e109 = noise(metal::floor(uv_21) * 0.47f, noise_tex, repeat_samp);
        metal::float3 glass_3 = _e105 * (0.93f + (0.15f * _e109));
        float band_3 = metal::mix(metal::max(_e89, apron_1), 0.25f, metal::smoothstep(0.32f, 2.1f, fp_9));
        return metal::mix(glass_3, (glass_3 * 0.46f) + (albedo_2 * 0.12f), band_3);
    }
    metal::float4 _e127 = kovik_pane(k_5);
    metal::float2 pitch_3 = _e127.xy;
    metal::float2 halfPane_1 = _e127.zw;
    metal::float2 uv_22 = metal::mk_float2(u_9, p_45.y - 22.25f) / pitch_3;
    metal::float2 f_8 = metal::abs(metal::fract(uv_22) - metal::mk_float2(0.5f));
    metal::float2 aa_3 = metal::clamp(metal::mk_float2(0.47f * fp_9) / pitch_3, metal::mk_float2(0.002f), metal::mk_float2(0.39f));
    metal::float2 cover_2 = metal::mk_float2(1.0f) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);
    metal::float2 surround = metal::mk_float2(1.0f) - metal::smoothstep((halfPane_1 + metal::mk_float2(0.038f)) - aa_3, (halfPane_1 + metal::mk_float2(0.038f)) + aa_3, f_8);
    float avg = (4.0f * halfPane_1.x) * halfPane_1.y;
    float blur_1 = metal::smoothstep(0.49f, 2.44f, fp_9);
    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
    float casing = metal::mix(surround.x * surround.y, avg + 0.074f, blur_1);
    metal::float3 frames = (k_5 >= 57.0f) ? metal::mk_float3(0.075f, 0.084f, 0.085f) : metal::mk_float3(0.64f, 0.605f, 0.518f);
    metal::float2 bars = metal::mk_float2(1.0f) - metal::smoothstep(metal::mk_float2(0.009f) - aa_3, metal::mk_float2(0.017f) + aa_3, f_8);
    float wood_1 = metal::max(bars.x, bars.y) * (1.0f - metal::smoothstep(0.07f, 0.48f, fp_9));
    float lintel = 1.0f - metal::smoothstep(0.01f, 0.043f + metal::min(0.2f, fp_9 * 0.25f), metal::abs(metal::fract(uv_22.y) - 0.168f));
    float _e234 = noise(metal::mk_float2(u_9, p_45.y) * 0.28f, noise_tex, repeat_samp);
    metal::float3 finish_2 = (albedo_2 * (0.92f + (0.16f * _e234))) * (1.0f - ((0.24f * lintel) * (1.0f - blur_1)));
    metal::float3 _e250 = land_radiance(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
    float _e257 = noise(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021f), noise_tex, repeat_samp);
    float cell_5 = metal::mix(_e257, 0.5f, blur_1);
    metal::float4 _e262 = g.sun;
    float _e265 = sat(metal::dot(n_15, _e262.xyz));
    bool _e268 = no_direct_sun(g);
    float facing = _e268 ? 0.0f : (_e265 * sun_3);
    metal::float3 aperture = (metal::mk_float3(0.02f, 0.044f, 0.066f) * (0.56f + cell_5)) * (1.0f + (facing * 0.35f));
    metal::float3 sash = frames * (0.135f + (0.68f * facing));
    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);
}

inline F1Surface z_forward(
    Surface s_22,
    metal::float3 p_72, metal::float3 n_27, float dist_16, float footprint_1,
    float light_5, float vis_3, metal::float3 c_23,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 finish = {};
    if ((s_22.paint.w >= 47.0f) && (s_22.paint.w <= 53.0f)) {
        if (s_22.paint.w == 51.0f) {
            float d_17 = metal::length(p_72.xz - metal::mk_float2(2462.0f, -3302.0f));
            float _e2222 = g.eye.w;
            float _e2229 = noise(p_72.xz * 0.77f, noise_tex, repeat_samp);
            float ripple_2 = metal::sin(((d_17 * 3.1f) - (_e2222 * 3.8f)) + (_e2229 * 5.0f));
            metal::float3 _e2234 = c_23;
            metal::float3 _e2249 = fog((_e2234 * (0.86f + (0.18f * ripple_2))) + (metal::mk_float3(0.11f) * metal::pow(metal::max(0.0f, ripple_2), 9.0f)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2250 = tonemap(_e2249);
            return F1Surface { _e2250, true };
        }
        if (s_22.paint.w == 52.0f) {
            float _e2260 = g.eye.w;
            float _e2267 = noise3_((p_72 * 0.93f) - metal::mk_float3(0.0f, 4.1f * _e2260, 0.0f), noise_tex, repeat_samp);
            metal::float3 _e2268 = c_23;
            metal::float3 _e2275 = fog(_e2268 * (0.55f + (1.1f * _e2267)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2276 = tonemap(_e2275);
            return F1Surface { _e2276, true };
        }
        if ((s_22.paint.w == 47.0f) || (s_22.paint.w == 53.0f)) {
            metal::float3 _e2286 = c_23;
            float _e2294 = g.sun.w;
            metal::float3 _e2299 = fog(_e2286 * metal::mix(4.2f, 0.79f, metal::smoothstep(0.24f, 0.79f, _e2294)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2300 = tonemap(_e2299);
            return F1Surface { _e2300, true };
        }
        if (s_22.paint.w == 49.0f) {
            metal::float4 _e2308 = g.eye;
            metal::float3 _e2312 = n_27;
            metal::float3 ray_12 = metal::reflect(metal::normalize(s_22.p - _e2308.xyz), _e2312);
            metal::float3 _e2314 = sky_from(p_72, ray_12, g, noise_tex, repeat_samp, twilight_map);
            metal::float3 soft = (_e2314 * 0.092f) + metal::mk_float3(0.008f, 0.012f, 0.018f);
            metal::float3 _e2322 = c_23;
            float _e2324 = n_27.y;
            float _e2325 = sat(_e2324);
            metal::float3 _e2333 = fog(soft + (_e2322 * (0.34f + (0.12f * _e2325))), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2334 = tonemap(_e2333);
            return F1Surface { _e2334, true };
        }
    }
    float material_1 = metal::rint(s_22.paint.w);
    if (material_1 >= 32.0f) {
        if (((s_22.paint.w == 33.0f) || (s_22.paint.w == 34.0f)) || (s_22.paint.w == 35.0f)) {
            bool metal_ = s_22.paint.w == 33.0f;
            metal::float4 _e2427 = g.eye;
            metal::float3 view_1 = metal::normalize(s_22.p - _e2427.xyz);
            metal::float3 _e2431 = n_27;
            metal::float3 ray_13 = metal::reflect(view_1, _e2431);
            metal::float3 _e2433 = n_27;
            float _e2436 = sat(metal::abs(metal::dot(view_1, _e2433)));
            metal::float4 _e2439 = g.sun;
            float _e2442 = sat(metal::dot(ray_13, _e2439.xyz));
            metal::float3 _e2445 = n_27;
            metal::float4 _e2448 = g.sun;
            float _e2451 = sat(metal::dot(_e2445, _e2448.xyz));
            float glint_1 = metal::pow(_e2442, 68.0f) * _e2451;
            float rim_6 = 0.046f + (0.34f * metal::pow(1.0f - _e2436, 4.0f));
            metal::float3 _e2461 = c_23;
            metal::float3 _e2462 = n_27;
            float _e2463 = vis_3;
            metal::float3 _e2466 = c_23;
            metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);
            finish = _e2467;
            if (metal_) {
                float _e2480 = sat(ray_13.y + 0.28f);
                float _e2486 = g.sun.w;
                metal::float3 _e2488 = finish;
                finish = _e2488 + ((metal::mix(metal::mk_float3(0.076f, 0.066f, 0.054f), metal::mk_float3(0.38f, 0.46f, 0.52f), _e2480) * rim_6) * _e2486);
                metal::float3 _e2490 = sunColor(g);
                float _e2493 = vis_3;
                metal::float3 _e2497 = finish;
                finish = _e2497 + ((((_e2490 * glint_1) * light_5) * _e2493) * 0.44f);
            } else {
                if (s_22.paint.w == 35.0f) {
                    float _e2511 = noise((p_72.xz * 2.4f) + metal::mk_float2(p_72.y * 1.8f), noise_tex, repeat_samp);
                    metal::float3 _e2516 = finish;
                    finish = _e2516 * (0.71f + (0.48f * _e2511));
                } else {
                    metal::float3 _e2519 = finish;
                    finish = _e2519 * 0.78f;
                }
            }
            metal::float3 _e2521 = finish;
            metal::float3 _e2523 = fog(_e2521, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2524 = tonemap(_e2523);
            return F1Surface { _e2524, true };
        }
        if (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f)) {
            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = z_wall((material_1 == 64.0f) ? 39.0f : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
            metal::float3 _e2390 = n_27;
            float _e2391 = vis_3;
            metal::float3 _e2394 = c_23;
            metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
            metal::float3 _e2404 = fog(_e2395 * (1.0f - (0.18f * s_22.occlusion.y)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2405 = tonemap(_e2404);
            return F1Surface { _e2405, true };
        }
        if ((material_1 >= 54.0f) && (material_1 <= 60.0f)) {
            metal::float3 _e2343 = c_23;
            metal::float3 _e2344 = n_27;
            float _e2345 = vis_3;
            metal::float3 _e2347 = z_kovik(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2349 = fog(_e2347, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2350 = tonemap(_e2349);
            return F1Surface { _e2350, true };
        }
        if (((material_1 == 32.0f) || (material_1 == 37.0f)) || (material_1 == 63.0f)) {
            metal::float3 _e2359 = n_27;
            metal::float3 _e2360 = c_23;
            float _e2361 = vis_3;
            metal::float3 _e2365 = facade_glass(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0f, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2367 = fog(_e2365, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2368 = tonemap(_e2367);
            return F1Surface { _e2368, true };
        }
    }
    metal::float3 _e2526 = n_27;
    float _e2527 = vis_3;
    metal::float3 _e2529 = z_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    c_23 = _e2529;
    if ((((s_22.paint.w >= 24.0f) && (s_22.paint.w <= 28.0f)) || (s_22.paint.w == 46.0f)) || (s_22.paint.w == 48.0f)) {
        metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
        metal::float3 _e2551 = c_23;
        c_23 = _e2551 * _e2549.x;
    }
    float _e2559 = n_27.y;
    if ((((material_1 >= 1.0f) && (material_1 <= 5.0f)) && (metal::abs(_e2559) < 0.58f)) || (s_22.paint.w == 31.0f)) {
        metal::float3 _e2569 = c_23;
        metal::float3 _e2571 = fog(_e2569, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e2572 = tonemap(_e2571);
        return F1Surface { _e2572, true };
    }
    return F1Surface { metal::mk_float4(c_23, 0.0f), false };
}

inline metal::float4 z_landscape(
    Surface s_22,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_27 = {};
    float vis_3 = 0.0f;
    float jet_1 = 1.0f;
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::mk_float3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
    float exposed = 1.0f;
    metal::float3 reflectedSky = metal::mk_float3(0.0f);
    float contact_1 = 1.0f;
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_72 = (s_22.part == 3.5f) ? (s_22.local + (_e5.xyz + _e9.xyz)) : s_22.local;
    metal::float3 _e22 = district_normal(s_22.n, s_22.local, s_22.part == 3.5f, g);
    n_27 = _e22;
    metal::float4 _e27 = g.eye;
    float dist_16 = metal::length(s_22.p - _e27.xyz);
    metal::float3 _e44 = n_27;
    if ((((s_22.part == 3.5f) && (s_22.paint.w >= 53.9f)) && (s_22.paint.w < 60.1f)) && (metal::dot(_e44, s_22.local) > 0.0f)) {
        metal::float3 _e50 = n_27;
        n_27 = -(_e50);
    }
    metal::float3 _e54 = metal::fwidth(s_22.local);
    float footprint_1 = metal::max(0.01f, metal::length(_e54));
    bool base_5 = s_22.part < 0.5f;
    bool _e60 = at_night(g);
    if (_e60) {
        metal::float3 _e61 = n_27;
        metal::float3 _e62 = night_scene(s_22, p_72, _e61, footprint_1, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        metal::float3 _e64 = fog(_e62, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e65 = tonemap(_e64);
        return _e65;
    }
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_72.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0f) < 710.0f) && (metal::abs(runway_q.y) < 2210.0f);
    if ((base_5 && (dist_16 >= 5180.0f)) && !(airport_2)) {
        metal::float4 _e89 = hills(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
        return _e89;
    }
    bool _e90 = no_direct_sun(g);
    float _e99 = n_27.y;
    float _e108 = g.flap.w;
    float _e115 = g.controls.w;
    float _e122 = g.power.w;
    bool landing_1 = (((airport_2 && (base_5 || ((s_22.part == 1.0f) && (_e99 > 0.9f)))) && (_e108 < 0.5f)) && (_e115 > 0.9f)) && (_e122 < 12.0f);
    if (!(_e90)) {
        float _e128 = flight_sun(s_22.p, g, shadow_tex, shadow_sampler);
        if (landing_1) {
            jet_1 = _e128;
        }
        float _e131 = crown_sun(p_72, dist_16, g, shadow_sampler, leafDepth);
        vis_3 = (landing_1 ? 1.0f : _e128) * _e131;
        if ((((((base_5 || (s_22.part == 1.0f)) || (s_22.part == 7.0f)) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) || (s_22.part == 90.0f)) || (s_22.part == 3.0f)) {
            float _e157 = detail_sun(p_72, dist_16, g, nativeScene);
            float _e158 = vis_3;
            vis_3 = _e158 * _e157;
        }
        float _e163 = g.optics.x;
        if (_e163 < 0.5f) {
            float _e167 = district_shadow(s_22.p, g, shadow_sampler, district_depth);
            float _e168 = vis_3;
            vis_3 = _e168 * _e167;
        } else {
            float _e173 = g.origin.w;
            if (_e173 < 0.5f) {
                float _e176 = town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                float _e177 = vis_3;
                vis_3 = _e177 * _e176;
            }
        }
        if (((s_22.part == 7.0f) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) {
            float _e196 = vis_3;
            vis_3 = _e196 * (1.0f - (0.97f * s_22.occlusion.x));
        }
        bool _e199 = architectural_surface(s_22.part);
        float _e200 = vis_3;
        metal::float3 _e204 = n_27;
        metal::float4 _e207 = g.sun;
        if ((_e199 && (_e200 > 0.04f)) && (metal::dot(_e204, _e207.xyz) > 0.0f)) {
            float _e213 = building_eclipse(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);
            float _e218 = vis_3;
            vis_3 = _e218 * (1.0f - (0.97f * _e213));
        }
    }
    c_23 = s_22.paint.xyz;
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    if (s_22.part == 7.0f) {
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::mk_float4(0.106f, 0.069f, 0.043f, 0.026f), metal::mk_float4(0.198f, 0.276f, 0.236f, 0.406f), metal::mk_float4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mk_float4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mk_float2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::mk_float2(-0.31f, 0.24f) * _e329)) / metal::mk_float2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::mk_float2(0.27f, -0.11f) * _e347)) / metal::mk_float2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mk_float3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mk_float3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mk_float3(0.33f, 0.155f, 0.147f), metal::mk_float3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mk_float3(0.172f, 0.157f, 0.118f), metal::mk_float3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mk_float3(0.009f, 0.033f, 0.046f), metal::mk_float3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::mk_float3(1.0f), metal::mk_float3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mk_float3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::mk_float2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise((p_72.xz - advect) * metal::mk_float2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::mk_float2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::mk_float2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mk_float3(0.5f, 0.36f, 0.51f);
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
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mk_float2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mk_float2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mk_float2(1.04f, 0.41f));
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
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mk_float2(3276.0f, -4989.0f) : (east_1 ? metal::mk_float2(9048.0f, -4722.0f) : (upper_2 ? metal::mk_float2(5071.0f, -7345.0f) : metal::mk_float2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mk_float2(0.9f, 0.436f) : (east_1 ? metal::mk_float2(0.841f, 0.541f) : (upper_2 ? metal::mk_float2(0.982f, 0.189f) : metal::mk_float2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::mk_float3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::mk_float2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::mk_float2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::mk_float2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mk_float3(0.037f, 0.144f, 0.165f), metal::mk_float3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mk_float3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::mk_float2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mk_float3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mk_float3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    } else {
        if (s_22.part < 0.5f) {
            metal::float4 _e1030 = g.pavement.inner[0];
            if (metal::all(metal::abs(runway_q) < _e1030.zw)) {
                float _e1039 = noise(p_72.xz * 0.84f, noise_tex, repeat_samp);
                metal::float3 _e1040 = runway(metal::mk_float3(0.0f), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
                c_23 = _e1040;
                if (dist_16 < 380.0f) {
                    float _e1046 = noise(p_72.xz * 3.31f, noise_tex, repeat_samp);
                    metal::float3 _e1051 = c_23;
                    c_23 = _e1051 * (0.92f + (_e1046 * 0.16f));
                }
                float _e1059 = vis_3;
                vis_3 = _e1059 * (1.0f - (0.97f * s_22.paint.w));
                metal::float3 _e1061 = c_23;
                metal::float3 _e1062 = n_27;
                float _e1063 = vis_3;
                float _e1068 = jet_1;
                float _e1070 = gear_contact(s_22.p, g);
                metal::float3 _e1071 = ground_radiance(_e1061, p_72, _e1062, dist_16, light_5 * _e1063, s_22.part, s_22.paint.xyz, _e1068, _e1070, g, height_tex);
                metal::float3 _e1073 = fog(_e1071, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1074 = tonemap(_e1073);
                return _e1074;
            }
            float _e1088 = fbm((p_72.xz + metal::mk_float2(p_72.y * 0.21f, p_72.y * 0.14f)) * 0.026f, noise_tex, repeat_samp);
            float _e1092 = n_27.y;
            float rock_3 = metal::smoothstep(0.196f, 0.517f, (1.0f - _e1092) + (0.16f * _e1088));
            float _e1102 = fbm(p_72.xz * 0.0031f, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::mk_float3(0.067f, 0.133f, 0.047f), metal::mk_float3(0.36f, 0.32f, 0.137f), _e1102 * _e1102);
            c_23 = metal::mix(fields, metal::mk_float3(0.013f, 0.066f, 0.042f), metal::smoothstep(0.46f, 0.66f, (_e1088 * 0.41f) + (_e1102 * 0.59f)));
            metal::float3 _e1126 = c_23;
            c_23 = metal::mix(_e1126, metal::mk_float3(0.148f, 0.136f, 0.115f) * (0.53f + (_e1088 * 0.97f)), rock_3);
            metal::float3 _e1146 = c_23;
            c_23 = metal::mix(metal::mk_float3(0.61f, 0.467f, 0.261f) * (0.79f + (0.26f * _e1088)), _e1146, metal::smoothstep(0.55f, 5.8f, p_72.y + (2.0f * _e1102)));
            float _e1173 = fbm(metal::mk_float2((p_72.x * 0.031f) + (p_72.z * 0.026f), (p_72.y * 0.064f) + (metal::sin(p_72.z * 0.004f) * 0.66f)), noise_tex, repeat_samp);
            float _e1186 = fbm(metal::mk_float2((p_72.z + (p_72.x * 0.67f)) * 0.018f, (p_72.y * 0.009f) + _e1102), noise_tex, repeat_samp);
            float _e1204 = fbm(metal::mk_float2((p_72.x - p_72.z) * 0.02f, ((p_72.y + (p_72.x * 0.037f)) + (p_72.z * 0.17f)) * 0.151f), noise_tex, repeat_samp);
            metal::float3 _e1212 = c_23;
            c_23 = _e1212 * ((0.4f + (_e1088 * 0.45f)) + (_e1173 * 0.27f));
            metal::float3 _e1223 = c_23;
            c_23 = _e1223 * metal::mix(1.0f, (0.49f + (_e1186 * 0.52f)) + (_e1204 * 0.44f), rock_3);
            float _e1228 = n_27.y;
            float grove = ((1.0f - metal::smoothstep(0.31f, 0.58f, 1.0f - _e1228)) * metal::smoothstep(15.0f, 100.0f, p_72.y)) * (1.0f - metal::smoothstep(760.0f, 1190.0f, p_72.y));
            metal::float3 _e1246 = c_23;
            float _e1254 = noise(p_72.xz * 0.25f, noise_tex, repeat_samp);
            c_23 = metal::mix(_e1246, metal::mk_float3(0.013f, 0.067f, 0.034f) * (0.48f + (_e1254 * 0.91f)), grove * metal::smoothstep(0.32f, 0.65f, _e1102));
            float _e1283 = fbm(metal::mk_float2((((p_72.x * 0.75f) - p_72.z) * 0.0065f) + (_e1102 * 0.82f), (p_72.y + (p_72.z * 0.26f)) * 0.019f), noise_tex, repeat_samp);
            float _e1289 = noise((p_72.xz * 0.134f) + metal::mk_float2(_e1102), noise_tex, repeat_samp);
            float _e1293 = noise(p_72.xz * 0.284f, noise_tex, repeat_samp);
            float canopy = _e1289 + (0.39f * _e1293);
            float local_7 = metal::mix(1.0f, 0.32f + (0.99f * canopy), grove);
            metal::float3 _e1313 = c_23;
            c_23 = _e1313 * ((local_7 * (0.75f + (0.43f * _e1283))) * (0.88f + (0.22f * _e1186)));
            metal::float3 _e1315 = crags(p_72, footprint_1, noise_tex, repeat_samp);
            metal::float3 outcrop = _e1315 * ((0.61f + (0.57f * _e1283)) + (0.35f * _e1088));
            metal::float3 _e1324 = c_23;
            c_23 = metal::mix(_e1324, outcrop, (0.84f * rock_3) * (1.0f - metal::smoothstep(890.0f, 1270.0f, (p_72.y - (400.0f * rock_3)) + ((_e1088 - 0.5f) * 262.0f))));
            metal::float3 _e1351 = c_23;
            c_23 = _e1351 * (1.0f - ((0.19f * metal::smoothstep(0.42f, 0.76f, _e1173)) * rock_3));
            if (p_72.y > SNOW_START) {
                metal::float3 _e1356 = n_27;
                metal::float4 _e1357 = snowpack(p_72, _e1356, _e1088, noise_tex, repeat_samp);
                metal::float3 _e1358 = c_23;
                c_23 = metal::mix(_e1358, _e1357.xyz, _e1357.w);
                exposed = 1.0f - _e1357.w;
            }
            float _e1365 = exposed;
            if ((rock_3 * _e1365) > 0.001f) {
                metal::float3 _e1369 = n_27;
                metal::float3 _e1370 = n_27;
                metal::float3 _e1371 = rock_face(p_72, _e1370, footprint_1, noise_tex, repeat_samp);
                float _e1372 = exposed;
                n_27 = metal::normalize(metal::mix(_e1369, _e1371, rock_3 * _e1372));
            }
            float _e1382 = vis_3;
            vis_3 = _e1382 * (1.0f - (0.97f * s_22.paint.w));
            metal::float3 _e1390 = c_23;
            c_23 = _e1390 * (1.0f - (0.2f * s_22.paint.w));
            float _e1395 = noise(p_72.xz * 0.72f, noise_tex, repeat_samp);
            float _e1399 = noise(p_72.xz * 0.121f, noise_tex, repeat_samp);
            float wetline = (p_72.y + (0.54f * _e1395)) + (0.71f * _e1399);
            if ((p_72.y > 690.0f) && (p_72.y < 1292.0f)) {
                bool west = (((p_72.x + 6800.0f) * (p_72.x + 6800.0f)) + ((p_72.z - 4340.0f) * (p_72.z - 4340.0f))) < 8317440.0f;
                bool east_2 = (((p_72.x - 8920.0f) * (p_72.x - 8920.0f)) + ((p_72.z + 7930.0f) * (p_72.z + 7930.0f))) < 7182400.0f;
                if (west || east_2) {
                    float h_10 = p_72.y - (west ? 738.0f : 1264.0f);
                    float rim_4 = (metal::smoothstep(-1.0f, 0.3f, h_10) * (1.0f - metal::smoothstep(0.75f, 6.8f, h_10 + (_e1399 * 2.0f)))) * 0.88f;
                    metal::float3 gravel = metal::mix(metal::mk_float3(0.14f, 0.127f, 0.095f), metal::mk_float3(0.32f, 0.285f, 0.216f), _e1395);
                    metal::float3 _e1477 = c_23;
                    c_23 = metal::mix(_e1477, gravel * (0.55f + (0.45f * metal::smoothstep(0.2f, 2.1f, h_10))), rim_4);
                }
            }
            float tide = (1.0f - metal::smoothstep(1.0f, 2.48f, wetline)) * metal::smoothstep(-2.5f, 0.0f, p_72.y);
            metal::float3 _e1501 = c_23;
            c_23 = _e1501 * (1.0f - (tide * 0.47f));
            if ((p_72.y < 5.9f) && (dist_16 < 740.0f)) {
                float beach = 1.0f - metal::smoothstep(1.9f, 5.9f, p_72.y);
                metal::float2 _e1517 = rotate(p_72.xz, 0.61f);
                metal::float2 dunes = _e1517 * metal::mk_float2(0.57f, 2.29f);
                float _e1528 = noise(dunes * 0.077f, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07f * _e1399)) + (_e1528 * 6.42f));
                float _e1536 = noise(p_72.xz * 7.25f, noise_tex, repeat_samp);
                float close = 1.0f - metal::smoothstep(0.08f, 0.41f, footprint_1);
                float grain_4 = ((0.28f * (_e1536 - 0.5f)) - (0.33f * metal::smoothstep(0.83f, 0.97f, _e1536))) * close;
                float line_1 = 0.16f * metal::smoothstep(0.66f, 0.81f, _e1395);
                metal::float3 _e1576 = c_23;
                c_23 = _e1576 * (1.0f + ((beach * ((((0.064f * dune) + grain_4) + (0.14f * (_e1399 - 0.5f))) - line_1)) * (1.0f - metal::smoothstep(430.0f, 740.0f, dist_16))));
                metal::float3 _e1584 = c_23;
                c_23 = _e1584 + ((metal::mk_float3(0.004f, 0.012f, 0.02f) * beach) * tide);
            }
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68f, 0.95f, _e1589) * metal::smoothstep(2.0f, 8.0f, p_72.y)) * (1.0f - metal::smoothstep(670.0f, 1010.0f, p_72.y));
            metal::float2 _e1605 = rotate(p_72.xz, 0.417f);
            float _e1612 = noise((_e1605 * metal::mk_float2(0.064f, 0.48f)) + metal::mk_float2(_e1283), noise_tex, repeat_samp);
            float _e1619 = noise((_e1605 * 0.109f) + metal::mk_float2(_e1399 * 0.24f), noise_tex, repeat_samp);
            float _e1624 = noise(_e1605 * metal::mk_float2(0.61f, 1.31f), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43f, 0.8f, ((0.41f * _e1102) + (0.35f * _e1619)) + (0.24f * _e1399));
            metal::float3 turf = metal::mix(metal::mk_float3(0.041f, 0.088f, 0.034f), metal::mk_float3(0.252f, 0.2f, 0.091f), fieldWear);
            metal::float3 _e1645 = c_23;
            c_23 = metal::mix(_e1645, turf, (0.42f * flats) * (1.0f - (0.72f * grove)));
            metal::float3 _e1683 = c_23;
            c_23 = _e1683 * (1.0f + (flats * (((0.34f * (_e1619 - 0.5f)) + ((0.23f * (_e1612 - 0.5f)) * (1.0f - metal::smoothstep(0.6f, 2.2f, footprint_1)))) + ((0.24f * (_e1624 - 0.5f)) * (1.0f - metal::smoothstep(0.18f, 0.8f, footprint_1))))));
            metal::float3 _e1685 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
            metal::float3 _e1686 = c_23;
            metal::float3 _e1687 = n_27;
            metal::float3 _e1688 = neighbourhood(_e1686, p_72, footprint_1, _e1687, noise_tex, repeat_samp);
            c_23 = _e1688;
            float _e1692 = n_27.y;
            float lotMask = metal::smoothstep(0.87f, 0.98f, _e1692) * metal::smoothstep(1.3f, 3.5f, p_72.y);
            metal::float3 _e1699 = c_23;
            c_23 = metal::mix(_e1699, metal::mk_float3(0.029f, 0.086f, 0.024f) * (0.66f + (0.72f * _e1619)), (_e1685.z * lotMask) * 0.93f);
            if (_e1685.y > 0.0f) {
                metal::float2 slab_2 = p_72.xz / metal::mk_float2(3.6f);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::mk_float2(0.5f)) * 3.6f;
                float cut_2 = (1.0f - metal::smoothstep(0.009f, 0.024f + (footprint_1 * 0.45f), metal::min(joint_6.x, joint_6.y))) * (1.0f - metal::smoothstep(0.05f, 0.47f, footprint_1));
                float _e1753 = noise(metal::floor(slab_2 + metal::mk_float2(0.5f)), noise_tex, repeat_samp);
                metal::float3 cement = metal::mk_float3(0.272f, 0.264f, 0.244f) * (((0.73f + (0.18f * _e1753)) + (0.32f * _e1624)) - (0.29f * cut_2));
                metal::float3 _e1765 = c_23;
                c_23 = metal::mix(_e1765, cement, _e1685.y * lotMask);
            }
            metal::float3 _e1769 = c_23;
            metal::float3 _e1770 = city_floor(_e1769, p_72, footprint_1, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
            c_23 = _e1770 * _e1685.x;
            metal::float3 _e1773 = c_23;
            metal::float3 _e1774 = n_27;
            metal::float3 _e1775 = resort_sand(_e1773, p_72, _e1774, noise_tex, repeat_samp);
            c_23 = _e1775;
            metal::float3 _e1776 = c_23;
            metal::float4 _e1781 = g.pavement.inner[0];
            float _e1787 = noise(p_72.xz * 0.84f, noise_tex, repeat_samp);
            metal::float3 _e1788 = runway(_e1776, p_72.xz - _e1781.xy, _e1787, dist_16, footprint_1, g, noise_tex, repeat_samp);
            c_23 = _e1788;
            if (dist_16 < 380.0f) {
                float _e1794 = noise(p_72.xz * 3.31f, noise_tex, repeat_samp);
                metal::float3 _e1799 = c_23;
                c_23 = _e1799 * (0.92f + (_e1794 * 0.16f));
            }
            if ((dist_16 > 2170.0f) && !(airport_2)) {
                metal::float3 _e1805 = c_23;
                metal::float3 _e1806 = n_27;
                float _e1807 = vis_3;
                metal::float3 _e1812 = land_radiance(_e1805, p_72, _e1806, dist_16, light_5 * _e1807, s_22.part, s_22.paint.xyz, g, height_tex);
                metal::float3 _e1814 = fog(_e1812, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1815 = tonemap(_e1814);
                metal::float4 _e1816 = hills(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
                return metal::mix(_e1815, _e1816, metal::smoothstep(3290.0f, 5180.0f, dist_16));
            }
        } else {
            if (s_22.part >= 90.0f) {
                metal::float4 _e1827 = g.eye;
                metal::float3 _e1831 = n_27;
                metal::float3 _e1833 = sky_from(p_72, metal::reflect(metal::normalize(s_22.p - _e1827.xyz), _e1831), g, noise_tex, repeat_samp, twilight_map);
                if (s_22.paint.w == 4.0f) {
                    metal::float3 _e1838 = c_23;
                    metal::float3 _e1842 = fog(_e1838 * 2.5f, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                    metal::float4 _e1843 = tonemap(_e1842);
                    return _e1843;
                }
                if (s_22.paint.w == 3.0f) {
                    metal::float3 _e1848 = c_23;
                    c_23 = (0.42f * _e1848) + (0.61f * _e1833);
                }
                if (s_22.paint.w == 2.0f) {
                    metal::float3 _e1858 = c_23;
                    c_23 = metal::mix(_e1858, _e1833, 0.29f);
                }
                metal::float4 _e1864 = g.eye;
                metal::float3 _e1868 = n_27;
                metal::float3 glint = metal::reflect(metal::normalize(s_22.p - _e1864.xyz), _e1868);
                metal::float4 _e1873 = g.eye;
                metal::float3 _e1877 = n_27;
                float facing_1 = 1.0f - metal::abs(metal::dot(metal::normalize(s_22.p - _e1873.xyz), _e1877));
                metal::float4 _e1884 = g.sun;
                float _e1887 = sat(metal::dot(glint, _e1884.xyz));
                float _e1892 = vis_3;
                float coat_1 = (metal::pow(_e1887, 93.0f) * 0.79f) * _e1892;
                metal::float3 _e1894 = c_23;
                metal::float3 _e1902 = sunColor(g);
                c_23 = metal::mix(_e1894, _e1833, 0.037f + (((0.137f * facing_1) * facing_1) * facing_1)) + (coat_1 * _e1902);
                float _e1908 = noise(p_72.xz * 3.7f, noise_tex, repeat_samp);
                metal::float3 _e1913 = c_23;
                c_23 = _e1913 * (0.965f + (0.062f * _e1908));
            } else {
                if (s_22.part == 88.0f) {
                    metal::float4 _e1921 = g.eye;
                    metal::float3 v_34 = metal::normalize(s_22.p - _e1921.xyz);
                    metal::float3 _e1925 = n_27;
                    metal::float3 _e1927 = sky_from(p_72, metal::reflect(v_34, _e1925), g, noise_tex, repeat_samp, twilight_map);
                    float _e1929 = c_23.z;
                    float _e1931 = c_23.x;
                    if (_e1929 > (_e1931 + 0.06f)) {
                        metal::float3 _e1935 = n_27;
                        float _e1940 = sat(1.0f - metal::abs(metal::dot(v_34, _e1935)));
                        float tint_5 = 0.24f + (0.53f * metal::pow(_e1940, 4.0f));
                        float band_4 = 1.0f - metal::smoothstep(0.06f, 0.23f, metal::abs(metal::fract((p_72.x + p_72.z) * 0.72f) - 0.5f));
                        metal::float3 _e1961 = c_23;
                        c_23 = metal::mix(_e1961, _e1927, tint_5) * (0.77f + (0.24f * band_4));
                    } else {
                        metal::float3 _e1970 = c_23;
                        c_23 = _e1970 + (0.071f * _e1927);
                    }
                } else {
                    if (s_22.part == 87.0f) {
                        metal::float4 _e1978 = g.eye;
                        metal::float3 _e1982 = n_27;
                        float _e1985 = sat(metal::abs(metal::dot(metal::normalize(s_22.p - _e1978.xyz), _e1982)));
                        float rim_5 = metal::pow(1.0f - _e1985, 3.0f);
                        metal::float3 _e1992 = horizon(g);
                        metal::float3 _e1994 = c_23;
                        c_23 = _e1994 + ((0.13f * rim_5) * _e1992);
                    } else {
                        if (s_22.part == 86.0f) {
                            float shelf_1 = s_22.paint.w;
                            float _e2007 = noise3_((p_72 * 0.416f) + metal::mk_float3(shelf_1 * 5.0f), noise_tex, repeat_samp);
                            float _e2015 = noise3_((p_72 * metal::mk_float3(0.95f, 3.0f, 1.4f)) + metal::mk_float3(_e2007), noise_tex, repeat_samp);
                            float _e2018 = noise3_(p_72 * 5.1f, noise_tex, repeat_samp);
                            float _e2022 = n_27.y;
                            float _e2023 = sat(_e2022);
                            float moss = metal::smoothstep(0.63f, 0.98f, _e2015 + (0.25f * _e2023)) * metal::smoothstep(0.67f, 1.7f, p_72.y);
                            metal::float3 _e2034 = surface_swell(p_72.xz, g);
                            float _e2043 = noise(p_72.xz * 0.71f, noise_tex, repeat_samp);
                            float waterline = ((_e2034.x * 0.36f) + 0.63f) + (0.32f * _e2043);
                            float damp = 1.0f - metal::smoothstep(waterline - 0.19f, waterline + 0.55f, p_72.y);
                            metal::float3 lichen = metal::mk_float3(0.203f, 0.227f, 0.06f) * (0.56f + (0.51f * _e2018));
                            float mica = ((0.66f + (0.38f * _e2007)) + (0.35f * (_e2015 - 0.5f))) + (0.17f * _e2018);
                            metal::float3 _e2076 = c_23;
                            c_23 = metal::mix(_e2076 * mica, lichen, moss * 0.49f);
                            metal::float4 _e2084 = g.eye;
                            metal::float3 _e2088 = n_27;
                            metal::float4 _e2092 = g.sun;
                            float _e2095 = sat(metal::dot(metal::reflect(metal::normalize(s_22.p - _e2084.xyz), _e2088), _e2092.xyz));
                            float spec = metal::pow(_e2095, 57.0f);
                            metal::float3 _e2098 = c_23;
                            metal::float3 _e2099 = c_23;
                            metal::float3 _e2107 = sunColor(g);
                            float _e2111 = vis_3;
                            c_23 = metal::mix(_e2098, ((_e2099 * 0.54f) + metal::mk_float3(0.01f, 0.026f, 0.026f)) + (((_e2107 * 0.37f) * spec) * _e2111), damp);
                        } else {
                            if (s_22.part == 85.0f) {
                                metal::float2 line_2 = metal::mk_float2(metal::dot(p_72.xz, metal::mk_float2(0.487f, 0.81f)), p_72.y);
                                float wood_2 = 1.0f - metal::smoothstep(0.005f, 0.028f + footprint_1, metal::abs(metal::fract(line_2.y * 6.0f) - 0.5f));
                                float _e2145 = noise(metal::mk_float2(line_2.x * 1.45f, line_2.y * 22.0f), noise_tex, repeat_samp);
                                float _e2149 = noise(p_72.xz * 0.33f, noise_tex, repeat_samp);
                                metal::float3 _e2166 = c_23;
                                c_23 = _e2166 * (((0.76f + (0.26f * _e2149)) + (0.22f * _e2145)) - ((0.23f * wood_2) * (1.0f - metal::smoothstep(0.021f, 0.22f, footprint_1))));
                                float _e2169 = n_27.y;
                                if ((_e2169 > 0.87f) && (p_72.x < -7800.0f)) {
                                    metal::float2 boards = metal::mk_float2(p_72.x, p_72.z) * metal::mk_float2(0.415f, 4.7f);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::mk_float2(0.5f));
                                    float _e2192 = curb_line(gaps.y, 0.063f, footprint_1 * 4.7f);
                                    float _e2194 = noise(metal::floor(boards), noise_tex, repeat_samp);
                                    metal::float3 _e2202 = c_23;
                                    c_23 = _e2202 * ((0.819f + (0.3f * _e2194)) - (0.23f * _e2192));
                                }
                            } else {
                                if (s_22.part == 3.5f) {
                                    const F1Surface valueF1 = z_forward(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, _buffer_sizes);
                                    if (valueF1.complete) { return valueF1.color; }
                                    c_23 = valueF1.color.xyz;
                                } else {
                                    float _e2577 = n_27.y;
                                    if ((s_22.part < 1.5f) && (_e2577 < 0.7f)) {
                                        float k_10 = s_22.paint.w;
                                        float _e2585 = n_27.z;
                                        float _e2587 = n_27.x;
                                        metal::float2 uv_26 = metal::mk_float2(metal::dot(p_72.xz, metal::normalize(metal::mk_float2(_e2585, -(_e2587)) + metal::mk_float2(0.00001f))) * (0.254f + (0.09f * k_10)), p_72.y * 0.292f);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::mk_float2(0.5f));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127f, 0.003f, 0.35f);
                                        metal::float2 mask_5 = metal::mk_float2(1.0f) - metal::smoothstep(metal::mk_float2(0.416f, 0.32f) - metal::mk_float2(radius_4), metal::mk_float2(0.416f, 0.32f) + metal::mk_float2(radius_4), brick_1);
                                        float blur_2 = metal::smoothstep(0.92f, 4.3f, footprint_1);
                                        float glazing_1 = (k_10 > 0.69f) ? 0.39f : 0.73f;
                                        float window_1 = metal::mix(mask_5.x * mask_5.y, glazing_1, blur_2);
                                        metal::float4 _e2643 = g.eye;
                                        metal::float3 view_2 = metal::normalize(s_22.p - _e2643.xyz);
                                        metal::float3 _e2647 = n_27;
                                        metal::float3 paneRay = metal::reflect(view_2, _e2647);
                                        if (window_1 > 0.0f) {
                                            metal::float3 _e2654 = n_27;
                                            float _e2655 = vis_3;
                                            metal::float3 _e2657 = n_27;
                                            metal::float4 _e2660 = g.sun;
                                            float _e2663 = sat(metal::dot(_e2657, _e2660.xyz));
                                            metal::float3 _e2665 = window_sky(p_72, paneRay, (light_5 * _e2655) * _e2663, g, noise_tex, repeat_samp, twilight_map);
                                            metal::float3 _e2666 = city_reflection(p_72, _e2654, paneRay, footprint_1, _e2665, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                            reflectedSky = _e2666;
                                        }
                                        metal::float3 _e2671 = reflectedSky;
                                        float _e2679 = noise(metal::floor(uv_26), noise_tex, repeat_samp);
                                        metal::float3 paneColor = (metal::mk_float3(0.022f, 0.052f, 0.079f) + (_e2671 * (0.086f + (0.11f * k_10)))) + metal::mk_float3(0.082f * metal::mix(_e2679, 0.5f, blur_2));
                                        float stripe_1 = 1.0f - metal::smoothstep(0.19f, 0.22f, metal::abs(metal::fract((p_72.y * 0.028f) + k_10) - 0.5f));
                                        metal::float3 _e2699 = c_23;
                                        c_23 = (metal::mix(_e2699, paneColor, window_1) * (0.8f + (0.2f * metal::smoothstep(8.0f, 62.0f, p_72.y)))) * (1.0f - (0.153f * stripe_1));
                                        if (k_10 < 0.21f) {
                                            metal::float3 _e2721 = c_23;
                                            c_23 = _e2721 * metal::mk_float3(1.38f, 0.88f, 0.71f);
                                        }
                                    } else {
                                        if (s_22.part == 1.0f) {
                                            float _e2727 = slab_finish(p_72.xz, footprint_1, noise_tex, repeat_samp);
                                            metal::float3 _e2728 = c_23;
                                            c_23 = _e2728 * _e2727;
                                            if (((p_72.z < 8300.0f) && (p_72.z > 4200.0f)) && (metal::abs(p_72.x - 1010.0f) < 506.0f)) {
                                                float _e2747 = noise(p_72.xz * 0.49f, noise_tex, repeat_samp);
                                                float _e2752 = noise(metal::floor(p_72.xz * 0.25f), noise_tex, repeat_samp);
                                                float stains = metal::smoothstep(0.57f, 0.84f, (_e2747 * 0.61f) + (_e2752 * 0.39f));
                                                float tire_1 = metal::length((p_72.xz - metal::mk_float2(1316.0f, 6436.0f)) * metal::mk_float2(0.92f, 1.0f));
                                                float _e2777 = curb_line(metal::abs(tire_1 - 26.0f) - 0.98f, 0.171f, footprint_1);
                                                float turn = _e2777 * (1.0f - metal::smoothstep(0.19f, 1.06f, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0f, 27.0f, metal::length((p_72.xz - metal::mk_float2(1314.5f, 6425.0f)) * metal::mk_float2(0.77f, 1.45f)));
                                                metal::float3 _e2812 = c_23;
                                                c_23 = _e2812 * ((((0.938f + (0.118f * _e2752)) - (0.235f * stains)) - (0.175f * turn)) * (0.76f + (0.24f * apron_ao)));
                                            }
                                        } else {
                                            if (s_22.part == 8.0f) {
                                                metal::float2 plane = metal::mk_float2(p_72.x + p_72.z, p_72.y);
                                                metal::float2 pane = metal::fract(plane * metal::mk_float2(0.374f, 0.323f));
                                                float edge_12 = metal::min(metal::abs(pane.x - 0.5f), metal::abs(pane.y - 0.5f));
                                                float trim = (1.0f - metal::smoothstep(0.012f, 0.043f, edge_12)) * (1.0f - metal::smoothstep(0.43f, 1.7f, footprint_1));
                                                metal::float3 _e2847 = n_27;
                                                metal::float3 _e2848 = c_23;
                                                float _e2849 = vis_3;
                                                metal::float3 _e2852 = facade_glass(p_72, _e2847, _e2848, light_5 * _e2849, footprint_1, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                                metal::float4 _e2856 = g.eye;
                                                metal::float3 ray_14 = metal::normalize(s_22.p - _e2856.xyz);
                                                metal::float3 _e2860 = n_27;
                                                float _e2863 = sat(metal::abs(metal::dot(ray_14, _e2860)));
                                                float oblique = 1.0f - _e2863;
                                                metal::float2 parallax = plane - (metal::mk_float2(ray_14.x + ray_14.z, ray_14.y) * 1.46f);
                                                metal::float2 room_1 = metal::floor(parallax * metal::mk_float2(0.078f, 0.233f));
                                                float _e2884 = noise(room_1 + metal::mk_float2(1.7f), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27f, 0.76f, _e2884);
                                                float shade_6 = metal::fract(parallax.y * 0.233f);
                                                metal::float3 inside = metal::mix(metal::mk_float3(0.022f, 0.044f, 0.058f), metal::mk_float3(0.198f, 0.161f, 0.12f), blinds) * (0.51f + (0.47f * shade_6));
                                                float _e2910 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82f, 0.965f, shade_6) * (0.16f + (0.84f * (1.0f - _e2910)));
                                                c_23 = metal::mix(inside + (metal::mk_float3(0.63f, 0.415f, 0.179f) * lamps_1), _e2852, 0.64f + (0.36f * oblique));
                                                metal::float3 _e2929 = c_23;
                                                c_23 = metal::mix(_e2929, metal::mk_float3(0.174f, 0.219f, 0.241f), trim);
                                                metal::float3 _e2935 = c_23;
                                                metal::float3 _e2937 = fog(_e2935, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e2938 = tonemap(_e2937);
                                                return _e2938;
                                            } else {
                                                if (s_22.part == 9.0f) {
                                                    float corrugation = metal::cos((p_72.x + p_72.z) * 15.6f) * (1.0f - metal::smoothstep(0.125f, 0.46f, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_72.y * 0.338f) - 0.5f);
                                                    float _e2970 = noise(metal::mk_float2((p_72.x + p_72.z) * 0.45f, p_72.y * 0.04f), noise_tex, repeat_samp);
                                                    float _e2977 = noise(p_72.xz * 0.39f, noise_tex, repeat_samp);
                                                    float runoff = metal::smoothstep(0.62f, 0.91f, _e2970) * (0.19f + (0.18f * _e2977));
                                                    metal::float3 _e3006 = c_23;
                                                    c_23 = _e3006 * (((1.0f - runoff) * (0.95f + (0.076f * corrugation))) * (1.0f - ((0.205f * (1.0f - metal::smoothstep(0.012f, 0.037f, reveal))) * (1.0f - metal::smoothstep(0.32f, 2.0f, footprint_1)))));
                                                } else {
                                                    if (s_22.part == 4.0f) {
                                                        float _e3014 = g.sun.w;
                                                        metal::float3 _e3025 = fog((1.71f + (0.99f * (1.0f - _e3014))) * s_22.paint.xyz, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                        metal::float4 _e3026 = tonemap(_e3025);
                                                        return _e3026;
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (landing_1) {
        float _e3030 = gear_contact(s_22.p, g);
        contact_1 = _e3030;
    }
    metal::float3 _e3031 = c_23;
    metal::float3 _e3032 = n_27;
    float _e3033 = vis_3;
    float _e3038 = jet_1;
    float _e3039 = contact_1;
    metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);
    metal::float3 lit_9 = _e3040 * (1.0f - (0.18f * (base_5 ? 0.0f : s_22.occlusion.y)));
    metal::float3 _e3051 = fog(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap(_e3051);
    return _e3052;
}


static Res go(const Surface&s,const Globals&g){trace=0;metal::float4 c=z_landscape(s,g,T0,S0,T1,T2,D0,S0,T3,D1,X0,1,2,X1,3,T4,X2,D2,BS);return {c,trace};}
}
namespace drop_47{
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::mk_float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz : metal::mk_float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::mk_float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::mk_float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::mk_float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::mk_float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::mk_float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::mk_float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::mk_float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::mk_float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::mk_float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::mk_float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::mk_float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::mk_float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

metal::float3 kovik_surface(
    float k_5,
    metal::float3 albedo_2,
    metal::float3 p_45,
    metal::float3 n_15,
    float d_3,
    float fp_9,
    float sun_3,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float2 tangent_1 = metal::normalize(metal::mk_float2(n_15.z, -(n_15.x)) + metal::mk_float2(0.00001f));
    float u_9 = metal::dot(p_45.xz, tangent_1);
    if (k_5 == 60.0f) {
        float rib_1 = metal::abs(metal::fract(u_9 * 2.9f) - 0.5f);
        float seam_2 = metal::abs(metal::fract(p_45.y * 4.6f) - 0.5f);
        float detail_1 = 1.0f - metal::smoothstep(0.07f, 0.38f, fp_9);
        float _e45 = noise(metal::floor(metal::mk_float2(u_9 * 2.9f, p_45.y * 4.6f)), noise_tex, repeat_samp);
        float tile_3 = metal::mix(1.0f, ((0.88f + (0.23f * _e45)) - (0.16f * (1.0f - metal::smoothstep(0.02f, 0.13f, seam_2)))) + (0.1f * metal::smoothstep(0.3f, 0.5f, rib_1)), detail_1);
        metal::float3 _e67 = land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
        return _e67;
    }
    if (k_5 == 59.0f) {
        metal::float2 uv_21 = metal::mk_float2(u_9 / 1.62f, (p_45.y - 42.69f) / 4.06f);
        metal::float2 cell_4 = metal::abs(metal::fract(uv_21) - metal::mk_float2(0.5f));
        float _e89 = curb_line(0.5f - cell_4.x, 0.029f, fp_9 * 0.58f);
        float apron_1 = metal::smoothstep(0.36f - metal::min(0.15f, fp_9 * 0.21f), 0.41f + metal::min(0.15f, fp_9 * 0.21f), cell_4.y);
        metal::float3 _e105 = facade_glass(p_45, n_15, albedo_2, sun_3, fp_9, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e109 = noise(metal::floor(uv_21) * 0.47f, noise_tex, repeat_samp);
        metal::float3 glass_3 = _e105 * (0.93f + (0.15f * _e109));
        float band_3 = metal::mix(metal::max(_e89, apron_1), 0.25f, metal::smoothstep(0.32f, 2.1f, fp_9));
        return metal::mix(glass_3, (glass_3 * 0.46f) + (albedo_2 * 0.12f), band_3);
    }
    metal::float4 _e127 = kovik_pane(k_5);
    metal::float2 pitch_3 = _e127.xy;
    metal::float2 halfPane_1 = _e127.zw;
    metal::float2 uv_22 = metal::mk_float2(u_9, p_45.y - 22.25f) / pitch_3;
    metal::float2 f_8 = metal::abs(metal::fract(uv_22) - metal::mk_float2(0.5f));
    metal::float2 aa_3 = metal::clamp(metal::mk_float2(0.47f * fp_9) / pitch_3, metal::mk_float2(0.002f), metal::mk_float2(0.39f));
    metal::float2 cover_2 = metal::mk_float2(1.0f) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);
    metal::float2 surround = metal::mk_float2(1.0f) - metal::smoothstep((halfPane_1 + metal::mk_float2(0.038f)) - aa_3, (halfPane_1 + metal::mk_float2(0.038f)) + aa_3, f_8);
    float avg = (4.0f * halfPane_1.x) * halfPane_1.y;
    float blur_1 = metal::smoothstep(0.49f, 2.44f, fp_9);
    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
    float casing = metal::mix(surround.x * surround.y, avg + 0.074f, blur_1);
    metal::float3 frames = (k_5 >= 57.0f) ? metal::mk_float3(0.075f, 0.084f, 0.085f) : metal::mk_float3(0.64f, 0.605f, 0.518f);
    metal::float2 bars = metal::mk_float2(1.0f) - metal::smoothstep(metal::mk_float2(0.009f) - aa_3, metal::mk_float2(0.017f) + aa_3, f_8);
    float wood_1 = metal::max(bars.x, bars.y) * (1.0f - metal::smoothstep(0.07f, 0.48f, fp_9));
    float lintel = 1.0f - metal::smoothstep(0.01f, 0.043f + metal::min(0.2f, fp_9 * 0.25f), metal::abs(metal::fract(uv_22.y) - 0.168f));
    float _e234 = noise(metal::mk_float2(u_9, p_45.y) * 0.28f, noise_tex, repeat_samp);
    metal::float3 finish_2 = (albedo_2 * (0.92f + (0.16f * _e234))) * (1.0f - ((0.24f * lintel) * (1.0f - blur_1)));
    metal::float3 _e250 = land_radiance(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
    float _e257 = noise(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021f), noise_tex, repeat_samp);
    float cell_5 = metal::mix(_e257, 0.5f, blur_1);
    metal::float4 _e262 = g.sun;
    float _e265 = sat(metal::dot(n_15, _e262.xyz));
    bool _e268 = no_direct_sun(g);
    float facing = _e268 ? 0.0f : (_e265 * sun_3);
    metal::float3 aperture = (metal::mk_float3(0.02f, 0.044f, 0.066f) * (0.56f + cell_5)) * (1.0f + (facing * 0.35f));
    metal::float3 sash = frames * (0.135f + (0.68f * facing));
    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);
}

// Arc07-Q2 A r1 CUT, private main-facade chain
metal::float3 qa_road(
    float tag,
    metal::float3 a_7,
    metal::float3 p_39,
    float fp_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 tile = {};
    metal::float3 color_4 = {};
    float center_2 = {};
    float stripe = {};
    float _e7 = noise(p_39.xz * 0.43f, noise_tex, repeat_samp);
    float grain_1 = metal::mix(_e7, 0.5f, metal::smoothstep(0.6f, 2.0f, fp_4));
    float _e16 = noise(p_39.xz * 0.017f, noise_tex, repeat_samp);
    float near_1 = 1.0f - metal::smoothstep(0.4f, 1.8f, fp_4);
    metal::float2 st = a_7.xy;
    float half_road = metal::max(1.0f, a_7.z * 0.5f) - 0.57f;
    bool minor = tag == 26.0f;
    bool avenue = a_7.z > 14.5f;
    float lane = avenue ? (half_road * 0.5f) : half_road;
    float lateral = metal::abs(st.y);
    float wheel = metal::abs(metal::fract(lateral / lane) - 0.5f) * lane;
    float _e221 = curb_line(wheel - metal::min(0.764f, 0.241f * lane), 0.26f, fp_4);
    float slope_2 = 1.0f - (0.168f * metal::smoothstep(half_road - 0.47f, half_road + 0.4f, lateral));
    bool quay = avenue && (a_7.z < 19.4f);
    bool narrow = a_7.z < 12.3f;
    bool bus = (a_7.z > 13.2f) && !(avenue);
    color_4 = minor ? metal::mk_float3(0.173f, 0.175f, 0.171f) : metal::mk_float3(0.122f, 0.138f, 0.152f);
    if (quay) {
        color_4 = metal::mk_float3(0.132f, 0.142f, 0.145f);
    }
    if (narrow && !(minor)) {
        color_4 = metal::mk_float3(0.152f, 0.144f, 0.126f);
    }
    if (minor) {
        metal::float2 cobble = metal::fract(st * metal::mk_float2(1.87f, 2.45f));
        float _e276 = curb_line(metal::min(cobble.x, cobble.y), 0.057f, fp_4 * 2.0f);
        metal::float3 _e280 = color_4;
        color_4 = _e280 * (1.0f - ((near_1 * 0.29f) * _e276));
    }
    float _e286 = curb_line((lateral - half_road) + 0.21f, 0.18f, fp_4);
    float _e296 = curb_line(metal::fract(st.x / 27.0f) - 0.5f, 0.021f, fp_4 / 27.0f);
    metal::float3 _e304 = color_4;
    color_4 = _e304 * (1.0f - (_e286 * (0.12f + (0.45f * _e296))));
    if (bus || quay) {
        float bike = 1.0f - metal::smoothstep(1.35f, 1.6f, half_road - lateral);
        metal::float3 _e313 = color_4;
        color_4 = metal::mix(_e313, quay ? metal::mk_float3(0.085f, 0.239f, 0.174f) : metal::mk_float3(0.327f, 0.096f, 0.069f), 0.66f * bike);
    }
    float repair = 1.0f - metal::smoothstep(0.91f, 1.01f, metal::abs(metal::fract((st.x * 0.028f) + (0.009f * grain_1)) - 0.5f) * 2.0f);
    metal::float3 _e351 = color_4;
    color_4 = _e351 * (1.0f - (((0.115f * near_1) * repair) * metal::step(0.69f, _e16)));
    float _e361 = noise((st * metal::mk_float2(0.041f, 0.76f)) + metal::mk_float2(0.26f * _e16), noise_tex, repeat_samp);
    float _e370 = noise(metal::floor(st * metal::mk_float2(0.054f, 0.34f)) + metal::mk_float2(0.047f), noise_tex, repeat_samp);
    metal::float3 _e393 = color_4;
    color_4 = _e393 * (slope_2 * ((((0.73f + (0.31f * _e16)) + (0.18f * grain_1)) - (0.18f * _e221)) + (near_1 * ((0.16f * (_e361 - 0.5f)) + (0.19f * (_e370 - 0.5f))))));
    metal::float3 _e403 = color_4;
    color_4 = _e403 * (0.83f + (0.17f * metal::smoothstep(0.0f, 1.35f, half_road - lateral)));
    if (!(minor)) {
        float _e413 = curb_line(lateral - ((tag == 24.0f) ? 0.187f : 0.0f), 0.095f, fp_4);
        center_2 = _e413;
        float _e417 = curb_line(lateral - half_road, 0.113f, fp_4);
        stripe = _e417;
        if (avenue) {
            float _e421 = curb_line(lateral - lane, 0.096f, fp_4);
            float _e431 = curb_line(metal::fract(st.x / 8.4f) - 0.5f, 0.226f, fp_4 / 8.4f);
            float _e433 = stripe;
            stripe = _e433 + (_e421 * _e431);
        }
        if (narrow) {
            float _e468 = curb_line(metal::fract(st.x / 6.0f) - 0.5f, 0.23f, fp_4 / 6.0f);
            float _e469 = center_2;
            center_2 = _e469 * _e468;
        }
        if (quay || bus) {
            float _e476 = curb_line((lateral - half_road) + 1.5f, 0.086f, fp_4);
            float _e477 = stripe;
            stripe = _e477 + _e476;
        }
        float fresh = 0.72f + (0.16f * grain_1);
        metal::float3 _e483 = color_4;
        float _e488 = stripe;
        float _e490 = sat(_e488 * fresh);
        color_4 = metal::mix(_e483, metal::mk_float3(0.94f, 0.94f, 0.86f), _e490);
        metal::float3 _e492 = color_4;
        float _e497 = center_2;
        color_4 = metal::mix(_e492, metal::mk_float3(0.98f, 0.66f, 0.14f), _e497 * fresh);
    }
    metal::float3 _e500 = color_4;
    return _e500;
}

metal::float3 qa_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_19 = {};
    metal::float2 uv_3 = {};
    float k_6 = metal::rint(a_8.w);
    c_19 = a_8.xyz;
    if (k_6 == 50.0f) {
        metal::float3 _e12 = park_turf(p_42.xz, noise_tex, repeat_samp);
        return _e12;
    }
    if ((k_6 == 66.0f) || (k_6 == 65.0f)) {
        metal::float2 _e20 = rotate(p_42.xz, 0.13f);
        metal::float2 uv_17 = _e20 * 0.24f;
        metal::float2 gap_1 = metal::abs(metal::fract(uv_17) - metal::mk_float2(0.5f));
        float _e34 = curb_line(metal::min(gap_1.x, gap_1.y), 0.009f, fp_6 * 0.24f);
        metal::float3 _e35 = c_19;
        float _e37 = noise(metal::floor(uv_17), noise_tex, repeat_samp);
        float _e45 = noise(p_42.xz * 1.35f, noise_tex, repeat_samp);
        return _e35 * (((0.93f + (0.09f * _e37)) + (0.05f * _e45)) - ((0.23f * _e34) * (1.0f - metal::smoothstep(0.15f, 1.6f, fp_6))));
    }
    if (k_6 == 67.0f) {
        metal::float2 _e63 = rotate(p_42.xz, 0.06f);
        uv_3 = _e63 * metal::mk_float2(1.14f, 2.6f);
        float _e71 = uv_3.y;
        float _e77 = uv_3.x;
        uv_3.x = _e77 + (0.5f * metal::fmod(metal::floor(_e71), 2.0f));
        metal::float2 _e79 = uv_3;
        metal::float2 gap_2 = metal::abs(metal::fract(_e79 + metal::mk_float2(0.5f)) - metal::mk_float2(0.5f));
        metal::float3 _e88 = c_19;
        metal::float2 _e89 = uv_3;
        float _e91 = noise(metal::floor(_e89), noise_tex, repeat_samp);
        float _e100 = curb_line(metal::min(gap_2.x, gap_2.y), 0.042f, fp_6);
        return _e88 * ((0.83f + (0.27f * _e91)) - ((0.28f * _e100) * (1.0f - metal::smoothstep(0.1f, 0.65f, fp_6))));
    }
    if (k_6 == 48.0f) {
        float _e116 = noise(p_42.xz * 13.0f, noise_tex, repeat_samp);
        float grain_2 = metal::mix(_e116, 0.5f, metal::smoothstep(0.026f, 0.15f, fp_6));
        metal::float3 _e122 = c_19;
        float _e126 = noise(p_42.xz * 0.36f, noise_tex, repeat_samp);
        return _e122 * ((0.79f + (0.24f * _e126)) + (0.19f * grain_2));
    }
    if (k_6 == 46.0f) {
        metal::float2 _e139 = rotate(p_42.xz, 0.25f);
        metal::float2 uv_18 = _e139 * metal::mk_float2(0.74f, 1.57f);
        metal::float2 joint_1 = metal::abs(metal::fract(uv_18) - metal::mk_float2(0.5f));
        float _e152 = noise(p_42.xz * 1.46f, noise_tex, repeat_samp);
        float _e157 = curb_line(metal::min(joint_1.x, joint_1.y), 0.036f, fp_6);
        float _e161 = noise(metal::floor(uv_18) * 0.28f, noise_tex, repeat_samp);
        metal::float3 _e162 = c_19;
        return _e162 * (((0.84f + (0.28f * _e161)) + (0.19f * (_e152 - 0.5f))) - ((0.28f * _e157) * (1.0f - metal::smoothstep(0.25f, 1.0f, fp_6))));
    }
    if ((k_6 >= 24.0f) && (k_6 <= 28.0f)) {
        metal::float3 _e187 = c_19;
        metal::float3 _e188 = qa_road(k_6, _e187, p_42, fp_6, noise_tex, repeat_samp);
        return _e188;
    }
    float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
    float _e1141 = noise(p_42.xz * 0.23f, noise_tex, repeat_samp);
    metal::float3 _e1154 = c_19;
    c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y))));
    metal::float3 _e1156 = c_19;
    return _e1156;
}

inline F1Surface qa_forward(
    Surface s_22,
    metal::float3 p_72, metal::float3 n_27, float dist_16, float footprint_1,
    float light_5, float vis_3, metal::float3 c_23,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 finish = {};
    if (s_22.paint.w == 147.0f) {
        metal::float3 _e2286 = c_23;
        float _e2294 = g.sun.w;
        metal::float3 _e2299 = fog(_e2286 * metal::mix(4.2f, 0.79f, metal::smoothstep(0.24f, 0.79f, _e2294)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e2300 = tonemap(_e2299);
        return F1Surface { _e2300, true };
    }
    float material_1 = metal::rint(s_22.paint.w);
    if (material_1 >= 32.0f) {
        if (s_22.paint.w == 33.0f) {
            metal::float4 _e2427 = g.eye;
            metal::float3 view_1 = metal::normalize(s_22.p - _e2427.xyz);
            metal::float3 _e2431 = n_27;
            metal::float3 ray_13 = metal::reflect(view_1, _e2431);
            metal::float3 _e2433 = n_27;
            float _e2436 = sat(metal::abs(metal::dot(view_1, _e2433)));
            metal::float4 _e2439 = g.sun;
            float _e2442 = sat(metal::dot(ray_13, _e2439.xyz));
            metal::float3 _e2445 = n_27;
            metal::float4 _e2448 = g.sun;
            float _e2451 = sat(metal::dot(_e2445, _e2448.xyz));
            float glint_1 = metal::pow(_e2442, 68.0f) * _e2451;
            float rim_6 = 0.046f + (0.34f * metal::pow(1.0f - _e2436, 4.0f));
            metal::float3 _e2461 = c_23;
            metal::float3 _e2462 = n_27;
            float _e2463 = vis_3;
            metal::float3 _e2466 = c_23;
            metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);
            finish = _e2467;
            float _e2480 = sat(ray_13.y + 0.28f);
            float _e2486 = g.sun.w;
            metal::float3 _e2488 = finish;
            finish = _e2488 + ((metal::mix(metal::mk_float3(0.076f, 0.066f, 0.054f), metal::mk_float3(0.38f, 0.46f, 0.52f), _e2480) * rim_6) * _e2486);
            metal::float3 _e2490 = sunColor(g);
            float _e2493 = vis_3;
            metal::float3 _e2497 = finish;
            finish = _e2497 + ((((_e2490 * glint_1) * light_5) * _e2493) * 0.44f);
            metal::float3 _e2521 = finish;
            metal::float3 _e2523 = fog(_e2521, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2524 = tonemap(_e2523);
            return F1Surface { _e2524, true };
        }
        if ((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) {
            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = wall_finish(s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
            metal::float3 _e2390 = n_27;
            float _e2391 = vis_3;
            metal::float3 _e2394 = c_23;
            metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
            metal::float3 _e2404 = fog(_e2395 * (1.0f - (0.18f * s_22.occlusion.y)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2405 = tonemap(_e2404);
            return F1Surface { _e2405, true };
        }
        if ((material_1 >= 54.0f) && (material_1 <= 60.0f)) {
            metal::float3 _e2343 = c_23;
            metal::float3 _e2344 = n_27;
            float _e2345 = vis_3;
            metal::float3 _e2347 = kovik_surface(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2349 = fog(_e2347, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2350 = tonemap(_e2349);
            return F1Surface { _e2350, true };
        }
        if (((material_1 == 32.0f) || (material_1 == 37.0f)) || (material_1 == 63.0f)) {
            metal::float3 _e2359 = n_27;
            metal::float3 _e2360 = c_23;
            float _e2361 = vis_3;
            metal::float3 _e2365 = facade_glass(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0f, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2367 = fog(_e2365, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2368 = tonemap(_e2367);
            return F1Surface { _e2368, true };
        }
    }
    metal::float3 _e2526 = n_27;
    float _e2527 = vis_3;
    metal::float3 _e2529 = qa_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    c_23 = _e2529;
    if ((((s_22.paint.w >= 24.0f) && (s_22.paint.w <= 28.0f)) || (s_22.paint.w == 46.0f)) || (s_22.paint.w == 48.0f)) {
        metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
        metal::float3 _e2551 = c_23;
        c_23 = _e2551 * _e2549.x;
    }
    return F1Surface { metal::mk_float4(c_23, 0.0f), false };
}

inline metal::float4 qa_landscape(
    Surface s_22,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    device type_15 const& vehicleColors,
    int nativeVehicle,
    int nativeScene,
    device type_15 const& surfaceColors,
    int nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_27 = {};
    float vis_3 = 0.0f;
    float jet_1 = 1.0f;
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::mk_float3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
    float exposed = 1.0f;
    metal::float3 reflectedSky = metal::mk_float3(0.0f);
    float contact_1 = 1.0f;
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_72 = (s_22.part == 3.5f) ? (s_22.local + (_e5.xyz + _e9.xyz)) : s_22.local;
    metal::float3 _e22 = district_normal(s_22.n, s_22.local, s_22.part == 3.5f, g);
    n_27 = _e22;
    metal::float4 _e27 = g.eye;
    float dist_16 = metal::length(s_22.p - _e27.xyz);
    metal::float3 _e44 = n_27;
    if ((((s_22.part == 3.5f) && (s_22.paint.w >= 53.9f)) && (s_22.paint.w < 60.1f)) && (metal::dot(_e44, s_22.local) > 0.0f)) {
        metal::float3 _e50 = n_27;
        n_27 = -(_e50);
    }
    metal::float3 _e54 = metal::fwidth(s_22.local);
    float footprint_1 = metal::max(0.01f, metal::length(_e54));
    bool base_5 = s_22.part < 0.5f;
    bool _e60 = at_night(g);
    if (_e60) {
        metal::float3 _e61 = n_27;
        metal::float3 _e62 = night_scene(s_22, p_72, _e61, footprint_1, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        metal::float3 _e64 = fog(_e62, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e65 = tonemap(_e64);
        return _e65;
    }
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_72.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0f) < 710.0f) && (metal::abs(runway_q.y) < 2210.0f);
    if ((base_5 && (dist_16 >= 5180.0f)) && !(airport_2)) {
        metal::float4 _e89 = hills(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
        return _e89;
    }
    bool _e90 = no_direct_sun(g);
    float _e99 = n_27.y;
    float _e108 = g.flap.w;
    float _e115 = g.controls.w;
    float _e122 = g.power.w;
    bool landing_1 = (((airport_2 && (base_5 || ((s_22.part == 1.0f) && (_e99 > 0.9f)))) && (_e108 < 0.5f)) && (_e115 > 0.9f)) && (_e122 < 12.0f);
    if (!(_e90)) {
        float _e128 = flight_sun(s_22.p, g, shadow_tex, shadow_sampler);
        if (landing_1) {
            jet_1 = _e128;
        }
        float _e131 = crown_sun(p_72, dist_16, g, shadow_sampler, leafDepth);
        vis_3 = (landing_1 ? 1.0f : _e128) * _e131;
        if ((((((base_5 || (s_22.part == 1.0f)) || (s_22.part == 7.0f)) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) || (s_22.part == 90.0f)) || (s_22.part == 3.0f)) {
            float _e157 = detail_sun(p_72, dist_16, g, nativeScene);
            float _e158 = vis_3;
            vis_3 = _e158 * _e157;
        }
        float _e163 = g.optics.x;
        if (_e163 < 0.5f) {
            float _e167 = district_shadow(s_22.p, g, shadow_sampler, district_depth);
            float _e168 = vis_3;
            vis_3 = _e168 * _e167;
        } else {
            float _e173 = g.origin.w;
            if (_e173 < 0.5f) {
                float _e176 = town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                float _e177 = vis_3;
                vis_3 = _e177 * _e176;
            }
        }
        if (((s_22.part == 7.0f) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) {
            float _e196 = vis_3;
            vis_3 = _e196 * (1.0f - (0.97f * s_22.occlusion.x));
        }
        bool _e199 = architectural_surface(s_22.part);
        float _e200 = vis_3;
        metal::float3 _e204 = n_27;
        metal::float4 _e207 = g.sun;
        if ((_e199 && (_e200 > 0.04f)) && (metal::dot(_e204, _e207.xyz) > 0.0f)) {
            float _e213 = building_eclipse(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);
            float _e218 = vis_3;
            vis_3 = _e218 * (1.0f - (0.97f * _e213));
        }
    }
    c_23 = s_22.paint.xyz;
    float _e226 = fbm(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    if (s_22.part == 7.0f) {
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::mk_float4(0.106f, 0.069f, 0.043f, 0.026f), metal::mk_float4(0.198f, 0.276f, 0.236f, 0.406f), metal::mk_float4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mk_float4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mk_float2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::mk_float2(-0.31f, 0.24f) * _e329)) / metal::mk_float2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::mk_float2(0.27f, -0.11f) * _e347)) / metal::mk_float2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mk_float3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mk_float3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mk_float3(0.33f, 0.155f, 0.147f), metal::mk_float3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mk_float3(0.172f, 0.157f, 0.118f), metal::mk_float3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mk_float3(0.009f, 0.033f, 0.046f), metal::mk_float3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::mk_float3(1.0f), metal::mk_float3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mk_float3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::mk_float2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise((p_72.xz - advect) * metal::mk_float2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::mk_float2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::mk_float2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mk_float3(0.5f, 0.36f, 0.51f);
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
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mk_float2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mk_float2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mk_float2(1.04f, 0.41f));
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
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mk_float2(3276.0f, -4989.0f) : (east_1 ? metal::mk_float2(9048.0f, -4722.0f) : (upper_2 ? metal::mk_float2(5071.0f, -7345.0f) : metal::mk_float2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mk_float2(0.9f, 0.436f) : (east_1 ? metal::mk_float2(0.841f, 0.541f) : (upper_2 ? metal::mk_float2(0.982f, 0.189f) : metal::mk_float2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::mk_float3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::mk_float2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::mk_float2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::mk_float2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mk_float3(0.037f, 0.144f, 0.165f), metal::mk_float3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mk_float3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::mk_float2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mk_float3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mk_float3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    } else {
        if (s_22.part < 0.5f) {
            metal::float4 _e1030 = g.pavement.inner[0];
            if (metal::all(metal::abs(runway_q) < _e1030.zw)) {
                float _e1039 = noise(p_72.xz * 0.84f, noise_tex, repeat_samp);
                metal::float3 _e1040 = runway(metal::mk_float3(0.0f), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
                c_23 = _e1040;
                if (dist_16 < 380.0f) {
                    float _e1046 = noise(p_72.xz * 3.31f, noise_tex, repeat_samp);
                    metal::float3 _e1051 = c_23;
                    c_23 = _e1051 * (0.92f + (_e1046 * 0.16f));
                }
                float _e1059 = vis_3;
                vis_3 = _e1059 * (1.0f - (0.97f * s_22.paint.w));
                metal::float3 _e1061 = c_23;
                metal::float3 _e1062 = n_27;
                float _e1063 = vis_3;
                float _e1068 = jet_1;
                float _e1070 = gear_contact(s_22.p, g);
                metal::float3 _e1071 = ground_radiance(_e1061, p_72, _e1062, dist_16, light_5 * _e1063, s_22.part, s_22.paint.xyz, _e1068, _e1070, g, height_tex);
                metal::float3 _e1073 = fog(_e1071, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1074 = tonemap(_e1073);
                return _e1074;
            }
            float _e1088 = fbm((p_72.xz + metal::mk_float2(p_72.y * 0.21f, p_72.y * 0.14f)) * 0.026f, noise_tex, repeat_samp);
            float _e1092 = n_27.y;
            float rock_3 = metal::smoothstep(0.196f, 0.517f, (1.0f - _e1092) + (0.16f * _e1088));
            float _e1102 = fbm(p_72.xz * 0.0031f, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::mk_float3(0.067f, 0.133f, 0.047f), metal::mk_float3(0.36f, 0.32f, 0.137f), _e1102 * _e1102);
            c_23 = metal::mix(fields, metal::mk_float3(0.013f, 0.066f, 0.042f), metal::smoothstep(0.46f, 0.66f, (_e1088 * 0.41f) + (_e1102 * 0.59f)));
            metal::float3 _e1126 = c_23;
            c_23 = metal::mix(_e1126, metal::mk_float3(0.148f, 0.136f, 0.115f) * (0.53f + (_e1088 * 0.97f)), rock_3);
            metal::float3 _e1146 = c_23;
            c_23 = metal::mix(metal::mk_float3(0.61f, 0.467f, 0.261f) * (0.79f + (0.26f * _e1088)), _e1146, metal::smoothstep(0.55f, 5.8f, p_72.y + (2.0f * _e1102)));
            float _e1173 = fbm(metal::mk_float2((p_72.x * 0.031f) + (p_72.z * 0.026f), (p_72.y * 0.064f) + (metal::sin(p_72.z * 0.004f) * 0.66f)), noise_tex, repeat_samp);
            float _e1186 = fbm(metal::mk_float2((p_72.z + (p_72.x * 0.67f)) * 0.018f, (p_72.y * 0.009f) + _e1102), noise_tex, repeat_samp);
            float _e1204 = fbm(metal::mk_float2((p_72.x - p_72.z) * 0.02f, ((p_72.y + (p_72.x * 0.037f)) + (p_72.z * 0.17f)) * 0.151f), noise_tex, repeat_samp);
            metal::float3 _e1212 = c_23;
            c_23 = _e1212 * ((0.4f + (_e1088 * 0.45f)) + (_e1173 * 0.27f));
            metal::float3 _e1223 = c_23;
            c_23 = _e1223 * metal::mix(1.0f, (0.49f + (_e1186 * 0.52f)) + (_e1204 * 0.44f), rock_3);
            float _e1228 = n_27.y;
            float grove = ((1.0f - metal::smoothstep(0.31f, 0.58f, 1.0f - _e1228)) * metal::smoothstep(15.0f, 100.0f, p_72.y)) * (1.0f - metal::smoothstep(760.0f, 1190.0f, p_72.y));
            metal::float3 _e1246 = c_23;
            float _e1254 = noise(p_72.xz * 0.25f, noise_tex, repeat_samp);
            c_23 = metal::mix(_e1246, metal::mk_float3(0.013f, 0.067f, 0.034f) * (0.48f + (_e1254 * 0.91f)), grove * metal::smoothstep(0.32f, 0.65f, _e1102));
            float _e1283 = fbm(metal::mk_float2((((p_72.x * 0.75f) - p_72.z) * 0.0065f) + (_e1102 * 0.82f), (p_72.y + (p_72.z * 0.26f)) * 0.019f), noise_tex, repeat_samp);
            float _e1289 = noise((p_72.xz * 0.134f) + metal::mk_float2(_e1102), noise_tex, repeat_samp);
            float _e1293 = noise(p_72.xz * 0.284f, noise_tex, repeat_samp);
            float canopy = _e1289 + (0.39f * _e1293);
            float local_7 = metal::mix(1.0f, 0.32f + (0.99f * canopy), grove);
            metal::float3 _e1313 = c_23;
            c_23 = _e1313 * ((local_7 * (0.75f + (0.43f * _e1283))) * (0.88f + (0.22f * _e1186)));
            metal::float3 _e1315 = crags(p_72, footprint_1, noise_tex, repeat_samp);
            metal::float3 outcrop = _e1315 * ((0.61f + (0.57f * _e1283)) + (0.35f * _e1088));
            metal::float3 _e1324 = c_23;
            c_23 = metal::mix(_e1324, outcrop, (0.84f * rock_3) * (1.0f - metal::smoothstep(890.0f, 1270.0f, (p_72.y - (400.0f * rock_3)) + ((_e1088 - 0.5f) * 262.0f))));
            metal::float3 _e1351 = c_23;
            c_23 = _e1351 * (1.0f - ((0.19f * metal::smoothstep(0.42f, 0.76f, _e1173)) * rock_3));
            if (p_72.y > SNOW_START) {
                metal::float3 _e1356 = n_27;
                metal::float4 _e1357 = snowpack(p_72, _e1356, _e1088, noise_tex, repeat_samp);
                metal::float3 _e1358 = c_23;
                c_23 = metal::mix(_e1358, _e1357.xyz, _e1357.w);
                exposed = 1.0f - _e1357.w;
            }
            float _e1365 = exposed;
            if ((rock_3 * _e1365) > 0.001f) {
                metal::float3 _e1369 = n_27;
                metal::float3 _e1370 = n_27;
                metal::float3 _e1371 = rock_face(p_72, _e1370, footprint_1, noise_tex, repeat_samp);
                float _e1372 = exposed;
                n_27 = metal::normalize(metal::mix(_e1369, _e1371, rock_3 * _e1372));
            }
            float _e1382 = vis_3;
            vis_3 = _e1382 * (1.0f - (0.97f * s_22.paint.w));
            metal::float3 _e1390 = c_23;
            c_23 = _e1390 * (1.0f - (0.2f * s_22.paint.w));
            float _e1395 = noise(p_72.xz * 0.72f, noise_tex, repeat_samp);
            float _e1399 = noise(p_72.xz * 0.121f, noise_tex, repeat_samp);
            float wetline = (p_72.y + (0.54f * _e1395)) + (0.71f * _e1399);
            if ((p_72.y > 690.0f) && (p_72.y < 1292.0f)) {
                bool west = (((p_72.x + 6800.0f) * (p_72.x + 6800.0f)) + ((p_72.z - 4340.0f) * (p_72.z - 4340.0f))) < 8317440.0f;
                bool east_2 = (((p_72.x - 8920.0f) * (p_72.x - 8920.0f)) + ((p_72.z + 7930.0f) * (p_72.z + 7930.0f))) < 7182400.0f;
                if (west || east_2) {
                    float h_10 = p_72.y - (west ? 738.0f : 1264.0f);
                    float rim_4 = (metal::smoothstep(-1.0f, 0.3f, h_10) * (1.0f - metal::smoothstep(0.75f, 6.8f, h_10 + (_e1399 * 2.0f)))) * 0.88f;
                    metal::float3 gravel = metal::mix(metal::mk_float3(0.14f, 0.127f, 0.095f), metal::mk_float3(0.32f, 0.285f, 0.216f), _e1395);
                    metal::float3 _e1477 = c_23;
                    c_23 = metal::mix(_e1477, gravel * (0.55f + (0.45f * metal::smoothstep(0.2f, 2.1f, h_10))), rim_4);
                }
            }
            float tide = (1.0f - metal::smoothstep(1.0f, 2.48f, wetline)) * metal::smoothstep(-2.5f, 0.0f, p_72.y);
            metal::float3 _e1501 = c_23;
            c_23 = _e1501 * (1.0f - (tide * 0.47f));
            if ((p_72.y < 5.9f) && (dist_16 < 740.0f)) {
                float beach = 1.0f - metal::smoothstep(1.9f, 5.9f, p_72.y);
                metal::float2 _e1517 = rotate(p_72.xz, 0.61f);
                metal::float2 dunes = _e1517 * metal::mk_float2(0.57f, 2.29f);
                float _e1528 = noise(dunes * 0.077f, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07f * _e1399)) + (_e1528 * 6.42f));
                float _e1536 = noise(p_72.xz * 7.25f, noise_tex, repeat_samp);
                float close = 1.0f - metal::smoothstep(0.08f, 0.41f, footprint_1);
                float grain_4 = ((0.28f * (_e1536 - 0.5f)) - (0.33f * metal::smoothstep(0.83f, 0.97f, _e1536))) * close;
                float line_1 = 0.16f * metal::smoothstep(0.66f, 0.81f, _e1395);
                metal::float3 _e1576 = c_23;
                c_23 = _e1576 * (1.0f + ((beach * ((((0.064f * dune) + grain_4) + (0.14f * (_e1399 - 0.5f))) - line_1)) * (1.0f - metal::smoothstep(430.0f, 740.0f, dist_16))));
                metal::float3 _e1584 = c_23;
                c_23 = _e1584 + ((metal::mk_float3(0.004f, 0.012f, 0.02f) * beach) * tide);
            }
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68f, 0.95f, _e1589) * metal::smoothstep(2.0f, 8.0f, p_72.y)) * (1.0f - metal::smoothstep(670.0f, 1010.0f, p_72.y));
            metal::float2 _e1605 = rotate(p_72.xz, 0.417f);
            float _e1612 = noise((_e1605 * metal::mk_float2(0.064f, 0.48f)) + metal::mk_float2(_e1283), noise_tex, repeat_samp);
            float _e1619 = noise((_e1605 * 0.109f) + metal::mk_float2(_e1399 * 0.24f), noise_tex, repeat_samp);
            float _e1624 = noise(_e1605 * metal::mk_float2(0.61f, 1.31f), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43f, 0.8f, ((0.41f * _e1102) + (0.35f * _e1619)) + (0.24f * _e1399));
            metal::float3 turf = metal::mix(metal::mk_float3(0.041f, 0.088f, 0.034f), metal::mk_float3(0.252f, 0.2f, 0.091f), fieldWear);
            metal::float3 _e1645 = c_23;
            c_23 = metal::mix(_e1645, turf, (0.42f * flats) * (1.0f - (0.72f * grove)));
            metal::float3 _e1683 = c_23;
            c_23 = _e1683 * (1.0f + (flats * (((0.34f * (_e1619 - 0.5f)) + ((0.23f * (_e1612 - 0.5f)) * (1.0f - metal::smoothstep(0.6f, 2.2f, footprint_1)))) + ((0.24f * (_e1624 - 0.5f)) * (1.0f - metal::smoothstep(0.18f, 0.8f, footprint_1))))));
            metal::float3 _e1685 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
            metal::float3 _e1686 = c_23;
            metal::float3 _e1687 = n_27;
            metal::float3 _e1688 = neighbourhood(_e1686, p_72, footprint_1, _e1687, noise_tex, repeat_samp);
            c_23 = _e1688;
            float _e1692 = n_27.y;
            float lotMask = metal::smoothstep(0.87f, 0.98f, _e1692) * metal::smoothstep(1.3f, 3.5f, p_72.y);
            metal::float3 _e1699 = c_23;
            c_23 = metal::mix(_e1699, metal::mk_float3(0.029f, 0.086f, 0.024f) * (0.66f + (0.72f * _e1619)), (_e1685.z * lotMask) * 0.93f);
            if (_e1685.y > 0.0f) {
                metal::float2 slab_2 = p_72.xz / metal::mk_float2(3.6f);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::mk_float2(0.5f)) * 3.6f;
                float cut_2 = (1.0f - metal::smoothstep(0.009f, 0.024f + (footprint_1 * 0.45f), metal::min(joint_6.x, joint_6.y))) * (1.0f - metal::smoothstep(0.05f, 0.47f, footprint_1));
                float _e1753 = noise(metal::floor(slab_2 + metal::mk_float2(0.5f)), noise_tex, repeat_samp);
                metal::float3 cement = metal::mk_float3(0.272f, 0.264f, 0.244f) * (((0.73f + (0.18f * _e1753)) + (0.32f * _e1624)) - (0.29f * cut_2));
                metal::float3 _e1765 = c_23;
                c_23 = metal::mix(_e1765, cement, _e1685.y * lotMask);
            }
            metal::float3 _e1769 = c_23;
            metal::float3 _e1770 = city_floor(_e1769, p_72, footprint_1, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
            c_23 = _e1770 * _e1685.x;
            metal::float3 _e1773 = c_23;
            metal::float3 _e1774 = n_27;
            metal::float3 _e1775 = resort_sand(_e1773, p_72, _e1774, noise_tex, repeat_samp);
            c_23 = _e1775;
            metal::float3 _e1776 = c_23;
            metal::float4 _e1781 = g.pavement.inner[0];
            float _e1787 = noise(p_72.xz * 0.84f, noise_tex, repeat_samp);
            metal::float3 _e1788 = runway(_e1776, p_72.xz - _e1781.xy, _e1787, dist_16, footprint_1, g, noise_tex, repeat_samp);
            c_23 = _e1788;
            if (dist_16 < 380.0f) {
                float _e1794 = noise(p_72.xz * 3.31f, noise_tex, repeat_samp);
                metal::float3 _e1799 = c_23;
                c_23 = _e1799 * (0.92f + (_e1794 * 0.16f));
            }
            if ((dist_16 > 2170.0f) && !(airport_2)) {
                metal::float3 _e1805 = c_23;
                metal::float3 _e1806 = n_27;
                float _e1807 = vis_3;
                metal::float3 _e1812 = land_radiance(_e1805, p_72, _e1806, dist_16, light_5 * _e1807, s_22.part, s_22.paint.xyz, g, height_tex);
                metal::float3 _e1814 = fog(_e1812, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1815 = tonemap(_e1814);
                metal::float4 _e1816 = hills(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
                return metal::mix(_e1815, _e1816, metal::smoothstep(3290.0f, 5180.0f, dist_16));
            }
        } else {
            if (s_22.part >= 90.0f) {
                metal::float4 _e1827 = g.eye;
                metal::float3 _e1831 = n_27;
                metal::float3 _e1833 = sky_from(p_72, metal::reflect(metal::normalize(s_22.p - _e1827.xyz), _e1831), g, noise_tex, repeat_samp, twilight_map);
                if (s_22.paint.w == 4.0f) {
                    metal::float3 _e1838 = c_23;
                    metal::float3 _e1842 = fog(_e1838 * 2.5f, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                    metal::float4 _e1843 = tonemap(_e1842);
                    return _e1843;
                }
                if (s_22.paint.w == 3.0f) {
                    metal::float3 _e1848 = c_23;
                    c_23 = (0.42f * _e1848) + (0.61f * _e1833);
                }
                if (s_22.paint.w == 2.0f) {
                    metal::float3 _e1858 = c_23;
                    c_23 = metal::mix(_e1858, _e1833, 0.29f);
                }
                metal::float4 _e1864 = g.eye;
                metal::float3 _e1868 = n_27;
                metal::float3 glint = metal::reflect(metal::normalize(s_22.p - _e1864.xyz), _e1868);
                metal::float4 _e1873 = g.eye;
                metal::float3 _e1877 = n_27;
                float facing_1 = 1.0f - metal::abs(metal::dot(metal::normalize(s_22.p - _e1873.xyz), _e1877));
                metal::float4 _e1884 = g.sun;
                float _e1887 = sat(metal::dot(glint, _e1884.xyz));
                float _e1892 = vis_3;
                float coat_1 = (metal::pow(_e1887, 93.0f) * 0.79f) * _e1892;
                metal::float3 _e1894 = c_23;
                metal::float3 _e1902 = sunColor(g);
                c_23 = metal::mix(_e1894, _e1833, 0.037f + (((0.137f * facing_1) * facing_1) * facing_1)) + (coat_1 * _e1902);
                float _e1908 = noise(p_72.xz * 3.7f, noise_tex, repeat_samp);
                metal::float3 _e1913 = c_23;
                c_23 = _e1913 * (0.965f + (0.062f * _e1908));
            } else {
                if (s_22.part == 88.0f) {
                    metal::float4 _e1921 = g.eye;
                    metal::float3 v_34 = metal::normalize(s_22.p - _e1921.xyz);
                    metal::float3 _e1925 = n_27;
                    metal::float3 _e1927 = sky_from(p_72, metal::reflect(v_34, _e1925), g, noise_tex, repeat_samp, twilight_map);
                    float _e1929 = c_23.z;
                    float _e1931 = c_23.x;
                    if (_e1929 > (_e1931 + 0.06f)) {
                        metal::float3 _e1935 = n_27;
                        float _e1940 = sat(1.0f - metal::abs(metal::dot(v_34, _e1935)));
                        float tint_5 = 0.24f + (0.53f * metal::pow(_e1940, 4.0f));
                        float band_4 = 1.0f - metal::smoothstep(0.06f, 0.23f, metal::abs(metal::fract((p_72.x + p_72.z) * 0.72f) - 0.5f));
                        metal::float3 _e1961 = c_23;
                        c_23 = metal::mix(_e1961, _e1927, tint_5) * (0.77f + (0.24f * band_4));
                    } else {
                        metal::float3 _e1970 = c_23;
                        c_23 = _e1970 + (0.071f * _e1927);
                    }
                } else {
                    if (s_22.part == 87.0f) {
                        metal::float4 _e1978 = g.eye;
                        metal::float3 _e1982 = n_27;
                        float _e1985 = sat(metal::abs(metal::dot(metal::normalize(s_22.p - _e1978.xyz), _e1982)));
                        float rim_5 = metal::pow(1.0f - _e1985, 3.0f);
                        metal::float3 _e1992 = horizon(g);
                        metal::float3 _e1994 = c_23;
                        c_23 = _e1994 + ((0.13f * rim_5) * _e1992);
                    } else {
                        if (s_22.part == 86.0f) {
                            float shelf_1 = s_22.paint.w;
                            float _e2007 = noise3_((p_72 * 0.416f) + metal::mk_float3(shelf_1 * 5.0f), noise_tex, repeat_samp);
                            float _e2015 = noise3_((p_72 * metal::mk_float3(0.95f, 3.0f, 1.4f)) + metal::mk_float3(_e2007), noise_tex, repeat_samp);
                            float _e2018 = noise3_(p_72 * 5.1f, noise_tex, repeat_samp);
                            float _e2022 = n_27.y;
                            float _e2023 = sat(_e2022);
                            float moss = metal::smoothstep(0.63f, 0.98f, _e2015 + (0.25f * _e2023)) * metal::smoothstep(0.67f, 1.7f, p_72.y);
                            metal::float3 _e2034 = surface_swell(p_72.xz, g);
                            float _e2043 = noise(p_72.xz * 0.71f, noise_tex, repeat_samp);
                            float waterline = ((_e2034.x * 0.36f) + 0.63f) + (0.32f * _e2043);
                            float damp = 1.0f - metal::smoothstep(waterline - 0.19f, waterline + 0.55f, p_72.y);
                            metal::float3 lichen = metal::mk_float3(0.203f, 0.227f, 0.06f) * (0.56f + (0.51f * _e2018));
                            float mica = ((0.66f + (0.38f * _e2007)) + (0.35f * (_e2015 - 0.5f))) + (0.17f * _e2018);
                            metal::float3 _e2076 = c_23;
                            c_23 = metal::mix(_e2076 * mica, lichen, moss * 0.49f);
                            metal::float4 _e2084 = g.eye;
                            metal::float3 _e2088 = n_27;
                            metal::float4 _e2092 = g.sun;
                            float _e2095 = sat(metal::dot(metal::reflect(metal::normalize(s_22.p - _e2084.xyz), _e2088), _e2092.xyz));
                            float spec = metal::pow(_e2095, 57.0f);
                            metal::float3 _e2098 = c_23;
                            metal::float3 _e2099 = c_23;
                            metal::float3 _e2107 = sunColor(g);
                            float _e2111 = vis_3;
                            c_23 = metal::mix(_e2098, ((_e2099 * 0.54f) + metal::mk_float3(0.01f, 0.026f, 0.026f)) + (((_e2107 * 0.37f) * spec) * _e2111), damp);
                        } else {
                            if (s_22.part == 85.0f) {
                                metal::float2 line_2 = metal::mk_float2(metal::dot(p_72.xz, metal::mk_float2(0.487f, 0.81f)), p_72.y);
                                float wood_2 = 1.0f - metal::smoothstep(0.005f, 0.028f + footprint_1, metal::abs(metal::fract(line_2.y * 6.0f) - 0.5f));
                                float _e2145 = noise(metal::mk_float2(line_2.x * 1.45f, line_2.y * 22.0f), noise_tex, repeat_samp);
                                float _e2149 = noise(p_72.xz * 0.33f, noise_tex, repeat_samp);
                                metal::float3 _e2166 = c_23;
                                c_23 = _e2166 * (((0.76f + (0.26f * _e2149)) + (0.22f * _e2145)) - ((0.23f * wood_2) * (1.0f - metal::smoothstep(0.021f, 0.22f, footprint_1))));
                                float _e2169 = n_27.y;
                                if ((_e2169 > 0.87f) && (p_72.x < -7800.0f)) {
                                    metal::float2 boards = metal::mk_float2(p_72.x, p_72.z) * metal::mk_float2(0.415f, 4.7f);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::mk_float2(0.5f));
                                    float _e2192 = curb_line(gaps.y, 0.063f, footprint_1 * 4.7f);
                                    float _e2194 = noise(metal::floor(boards), noise_tex, repeat_samp);
                                    metal::float3 _e2202 = c_23;
                                    c_23 = _e2202 * ((0.819f + (0.3f * _e2194)) - (0.23f * _e2192));
                                }
                            } else {
                                if (s_22.part == 3.5f) {
                                    const F1Surface valueF1 = qa_forward(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, _buffer_sizes);
                                    if (valueF1.complete) { return valueF1.color; }
                                    c_23 = valueF1.color.xyz;
                                } else {
                                    float _e2577 = n_27.y;
                                    if ((s_22.part < 1.5f) && (_e2577 < 0.7f)) {
                                        float k_10 = s_22.paint.w;
                                        float _e2585 = n_27.z;
                                        float _e2587 = n_27.x;
                                        metal::float2 uv_26 = metal::mk_float2(metal::dot(p_72.xz, metal::normalize(metal::mk_float2(_e2585, -(_e2587)) + metal::mk_float2(0.00001f))) * (0.254f + (0.09f * k_10)), p_72.y * 0.292f);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::mk_float2(0.5f));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127f, 0.003f, 0.35f);
                                        metal::float2 mask_5 = metal::mk_float2(1.0f) - metal::smoothstep(metal::mk_float2(0.416f, 0.32f) - metal::mk_float2(radius_4), metal::mk_float2(0.416f, 0.32f) + metal::mk_float2(radius_4), brick_1);
                                        float blur_2 = metal::smoothstep(0.92f, 4.3f, footprint_1);
                                        float glazing_1 = (k_10 > 0.69f) ? 0.39f : 0.73f;
                                        float window_1 = metal::mix(mask_5.x * mask_5.y, glazing_1, blur_2);
                                        metal::float4 _e2643 = g.eye;
                                        metal::float3 view_2 = metal::normalize(s_22.p - _e2643.xyz);
                                        metal::float3 _e2647 = n_27;
                                        metal::float3 paneRay = metal::reflect(view_2, _e2647);
                                        if (window_1 > 0.0f) {
                                            metal::float3 _e2654 = n_27;
                                            float _e2655 = vis_3;
                                            metal::float3 _e2657 = n_27;
                                            metal::float4 _e2660 = g.sun;
                                            float _e2663 = sat(metal::dot(_e2657, _e2660.xyz));
                                            metal::float3 _e2665 = window_sky(p_72, paneRay, (light_5 * _e2655) * _e2663, g, noise_tex, repeat_samp, twilight_map);
                                            metal::float3 _e2666 = city_reflection(p_72, _e2654, paneRay, footprint_1, _e2665, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                            reflectedSky = _e2666;
                                        }
                                        metal::float3 _e2671 = reflectedSky;
                                        float _e2679 = noise(metal::floor(uv_26), noise_tex, repeat_samp);
                                        metal::float3 paneColor = (metal::mk_float3(0.022f, 0.052f, 0.079f) + (_e2671 * (0.086f + (0.11f * k_10)))) + metal::mk_float3(0.082f * metal::mix(_e2679, 0.5f, blur_2));
                                        float stripe_1 = 1.0f - metal::smoothstep(0.19f, 0.22f, metal::abs(metal::fract((p_72.y * 0.028f) + k_10) - 0.5f));
                                        metal::float3 _e2699 = c_23;
                                        c_23 = (metal::mix(_e2699, paneColor, window_1) * (0.8f + (0.2f * metal::smoothstep(8.0f, 62.0f, p_72.y)))) * (1.0f - (0.153f * stripe_1));
                                        if (k_10 < 0.21f) {
                                            metal::float3 _e2721 = c_23;
                                            c_23 = _e2721 * metal::mk_float3(1.38f, 0.88f, 0.71f);
                                        }
                                    } else {
                                        if (s_22.part == 1.0f) {
                                            float _e2727 = slab_finish(p_72.xz, footprint_1, noise_tex, repeat_samp);
                                            metal::float3 _e2728 = c_23;
                                            c_23 = _e2728 * _e2727;
                                            if (((p_72.z < 8300.0f) && (p_72.z > 4200.0f)) && (metal::abs(p_72.x - 1010.0f) < 506.0f)) {
                                                float _e2747 = noise(p_72.xz * 0.49f, noise_tex, repeat_samp);
                                                float _e2752 = noise(metal::floor(p_72.xz * 0.25f), noise_tex, repeat_samp);
                                                float stains = metal::smoothstep(0.57f, 0.84f, (_e2747 * 0.61f) + (_e2752 * 0.39f));
                                                float tire_1 = metal::length((p_72.xz - metal::mk_float2(1316.0f, 6436.0f)) * metal::mk_float2(0.92f, 1.0f));
                                                float _e2777 = curb_line(metal::abs(tire_1 - 26.0f) - 0.98f, 0.171f, footprint_1);
                                                float turn = _e2777 * (1.0f - metal::smoothstep(0.19f, 1.06f, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0f, 27.0f, metal::length((p_72.xz - metal::mk_float2(1314.5f, 6425.0f)) * metal::mk_float2(0.77f, 1.45f)));
                                                metal::float3 _e2812 = c_23;
                                                c_23 = _e2812 * ((((0.938f + (0.118f * _e2752)) - (0.235f * stains)) - (0.175f * turn)) * (0.76f + (0.24f * apron_ao)));
                                            }
                                        } else {
                                            if (s_22.part == 8.0f) {
                                                metal::float2 plane = metal::mk_float2(p_72.x + p_72.z, p_72.y);
                                                metal::float2 pane = metal::fract(plane * metal::mk_float2(0.374f, 0.323f));
                                                float edge_12 = metal::min(metal::abs(pane.x - 0.5f), metal::abs(pane.y - 0.5f));
                                                float trim = (1.0f - metal::smoothstep(0.012f, 0.043f, edge_12)) * (1.0f - metal::smoothstep(0.43f, 1.7f, footprint_1));
                                                metal::float3 _e2847 = n_27;
                                                metal::float3 _e2848 = c_23;
                                                float _e2849 = vis_3;
                                                metal::float3 _e2852 = facade_glass(p_72, _e2847, _e2848, light_5 * _e2849, footprint_1, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                                metal::float4 _e2856 = g.eye;
                                                metal::float3 ray_14 = metal::normalize(s_22.p - _e2856.xyz);
                                                metal::float3 _e2860 = n_27;
                                                float _e2863 = sat(metal::abs(metal::dot(ray_14, _e2860)));
                                                float oblique = 1.0f - _e2863;
                                                metal::float2 parallax = plane - (metal::mk_float2(ray_14.x + ray_14.z, ray_14.y) * 1.46f);
                                                metal::float2 room_1 = metal::floor(parallax * metal::mk_float2(0.078f, 0.233f));
                                                float _e2884 = noise(room_1 + metal::mk_float2(1.7f), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27f, 0.76f, _e2884);
                                                float shade_6 = metal::fract(parallax.y * 0.233f);
                                                metal::float3 inside = metal::mix(metal::mk_float3(0.022f, 0.044f, 0.058f), metal::mk_float3(0.198f, 0.161f, 0.12f), blinds) * (0.51f + (0.47f * shade_6));
                                                float _e2910 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82f, 0.965f, shade_6) * (0.16f + (0.84f * (1.0f - _e2910)));
                                                c_23 = metal::mix(inside + (metal::mk_float3(0.63f, 0.415f, 0.179f) * lamps_1), _e2852, 0.64f + (0.36f * oblique));
                                                metal::float3 _e2929 = c_23;
                                                c_23 = metal::mix(_e2929, metal::mk_float3(0.174f, 0.219f, 0.241f), trim);
                                                metal::float3 _e2935 = c_23;
                                                metal::float3 _e2937 = fog(_e2935, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e2938 = tonemap(_e2937);
                                                return _e2938;
                                            } else {
                                                if (s_22.part == 9.0f) {
                                                    float corrugation = metal::cos((p_72.x + p_72.z) * 15.6f) * (1.0f - metal::smoothstep(0.125f, 0.46f, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_72.y * 0.338f) - 0.5f);
                                                    float _e2970 = noise(metal::mk_float2((p_72.x + p_72.z) * 0.45f, p_72.y * 0.04f), noise_tex, repeat_samp);
                                                    float _e2977 = noise(p_72.xz * 0.39f, noise_tex, repeat_samp);
                                                    float runoff = metal::smoothstep(0.62f, 0.91f, _e2970) * (0.19f + (0.18f * _e2977));
                                                    metal::float3 _e3006 = c_23;
                                                    c_23 = _e3006 * (((1.0f - runoff) * (0.95f + (0.076f * corrugation))) * (1.0f - ((0.205f * (1.0f - metal::smoothstep(0.012f, 0.037f, reveal))) * (1.0f - metal::smoothstep(0.32f, 2.0f, footprint_1)))));
                                                } else {
                                                    if (s_22.part == 4.0f) {
                                                        float _e3014 = g.sun.w;
                                                        metal::float3 _e3025 = fog((1.71f + (0.99f * (1.0f - _e3014))) * s_22.paint.xyz, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                        metal::float4 _e3026 = tonemap(_e3025);
                                                        return _e3026;
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (landing_1) {
        float _e3030 = gear_contact(s_22.p, g);
        contact_1 = _e3030;
    }
    metal::float3 _e3031 = c_23;
    metal::float3 _e3032 = n_27;
    float _e3033 = vis_3;
    float _e3038 = jet_1;
    float _e3039 = contact_1;
    metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);
    metal::float3 lit_9 = _e3040 * (1.0f - (0.18f * (base_5 ? 0.0f : s_22.occlusion.y)));
    metal::float3 _e3051 = fog(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap(_e3051);
    return _e3052;
}


static Res go(const Surface&s,const Globals&g){trace=0;metal::float4 c=qa_landscape(s,g,T0,S0,T1,T2,D0,S0,T3,D1,X0,1,2,X1,3,T4,X2,D2,BS);return {c,trace};}
}

typedef Res(*Fn)(const Surface&,const Globals&);struct Arm{const char*n;Fn f;long bad,trace_bad,all_bad;};
static bool same(const Res&a,const Res&b){return !memcmp(&a.c,&b.c,16);}
struct In{Surface s;Globals g;metal::float3 x,y;};
int main(){T0.id=1;T1.id=2;T2.id=3;T3.id=4;T4.id=5;D0.id=1;D1.id=2;D2.id=3;X0.x=11;X1.x=12;X2.x=13;BS.x=14;
 const int set[]={0,24,25,26,32,33,37,38,39,40,41,42,43,44,45,46,47,48,50,57,59,60,61,62,63,65,66,67};bool in[256]={};for(int k:set)in[k]=1;
 std::vector<Arm> arms={{"CUT",CUT::go,0,0,0},{"COPY",COPY::go,0,0,0},{"drop_47",drop_47::go,0,0,0}};std::mt19937 r(231);auto U=[&](float a,float b){return a+(b-a)*(r()/4294967296.f);};
 std::vector<In> cs;for(int i=0;i<240;i++){In q={};float up=(i%5==0)?1.f:(i%5==1)?-.3f:U(-1,1),a=U(0,6.2831f),h=sqrtf(fmaxf(0.f,1-up*up));
  q.g.eye=metal::mk_float4(U(-200,5000),U(2,400),U(-7000,800),7.5f);q.g.origin=metal::mk_float4(U(-3,3),0.f,U(-3,3),(float)(i/2%2));
  q.g.sun=metal::mk_float4(.45f,.72f,-.52f,U(.3f,1));q.g.optics.x=(float)(i%2);
  q.s.local=metal::mk_float3(U(-900,900),U(-60,200),U(-900,900));q.s.p=q.s.local+q.g.eye.xyz;
  q.s.n=(i%11==0)?metal::mk_float3(.6f,-.8f,0.f):metal::mk_float3(h*cosf(a),up,h*sinf(a));q.s.part=3.5f;q.s.occlusion=metal::mk_float2(U(0,1),U(0,1));
  float wd[]={2.f,2.5f,4.5f,6.f,8.5f,11.f,12.f,13.5f,14.f,15.f,19.f,20.f,24.f};metal::float3 c=i%2?metal::mk_float3(U(-90,90),U(-12,12),wd[(i/2)%13]):metal::mk_float3(U(0,1),U(0,1),U(0,1));
  q.s.paint=metal::mk_float4(c,0.f);float f[]={.005f,.02f,.06f,.2f,.5f,.9f,2.f,5.f};float z=f[i%8];q.x=metal::mk_float3(z,U(-z,z),U(-z,z));q.y=metal::mk_float3(U(-z,z),z,U(-z,z));cs.push_back(q);}
 float gap=0;long n=0;
 auto at=[&](float w,bool inside,bool count){long d=0;for(In&q:cs){metal::ddx=q.x;metal::ddy=q.y;Surface s=q.s;s.paint.w=w;Res a=REF::go(s,q.g);if(inside)n++;
   for(size_t i=0;i<arms.size();i++){Res b=arms[i].f(s,q.g);bool e=same(a,b);if(inside){arms[i].bad+=!e;arms[i].trace_bad+=a.t!=b.t;if(i==0)for(int j=0;j<4;j++)gap=fmaxf(gap,fabsf(a.c[j]-b.c[j]));}
    if(count)arms[i].all_bad+=!e;if(i==0)d+=!e;}}return d;};
 for(int k:set){std::vector<float>ws={(float)k};float a=k,b=k;for(int i=0;i<6;i++){a=nextafterf(a,1e9f);b=nextafterf(b,-1e9f);ws.push_back(a);ws.push_back(b);}
  for(int i=0;i<24;i++)ws.push_back(k+U(-.499f,.499f));for(float e:{k-.5f,k+.5f,k+.3125f,k+.1f,k+.11f}){float m=rintf(e);if(m>=0&&m<128&&in[(int)m])ws.push_back(e);}
  for(float w:ws)at(w,true,false);}
 printf("{\"in_set_cases\":%ld,\"max_gap\":%.9g,\"outside_changed_keys\":[",n,gap);bool first=true;int quiet=0;
 for(int k=-128;k<128;k++){bool i=k>=0&&in[k];long d=at(k,false,true);if(i)continue;if(d){printf("%s%d",first?"":",",k);first=false;}else quiet++;}
 printf("],\"outside_same_keys\":%d,\"nonfinite_changed\":[%ld,%ld,%ld],\"arms\":{",quiet,at(NAN,false,true),at(INFINITY,false,true),at(-INFINITY,false,true));
 for(size_t i=0;i<arms.size();i++)printf("%s\"%s\":{\"color\":%ld,\"calls\":%ld,\"every_i8\":%ld}",i?",":"",arms[i].n,arms[i].bad,arms[i].trace_bad,arms[i].all_bad);printf("}}\n");}
