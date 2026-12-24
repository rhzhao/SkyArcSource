#include "../../shim.h"
long metal::taps,metal::refl;
namespace S { inline metal::int2 mki2(int a){return {a,a};} inline metal::int2 mki2(int a,int b){return {a,b};} inline metal::uint2 mku2(unsigned a,unsigned b){return {a,b};} inline metal::uint2 mku2(metal::int2 a){return {(unsigned)a.x,(unsigned)a.y};}
static struct {float sun[4],air,city,land;} ch; static long shades; static char lg[4096]; static int ln; static void log_(char k,float a,float b){lg[ln++]=k;memcpy(lg+ln,&a,4);memcpy(lg+ln+4,&b,4);ln+=8;} }
using namespace S;
namespace A { using namespace S;
struct _mslBufferSizes {
    uint size12;
    uint size15;
    uint size18;
};

struct type_6 {
    metal::float4 inner[3];
};
struct Globals {
    metal::float4x4 vp;
    metal::float4x4 inv;
    metal::float4x4 body;
    metal::float4x4 light;
    metal::float4x4 district;
    metal::float4 eye;
    metal::float4 origin;
    metal::float4 sun;
    metal::float4 controls;
    metal::float4 tail;
    metal::float4 flap;
    metal::float4 power;
    metal::float4 gear;
    metal::float4 size;
    metal::float4 direction;
    type_6 pavement;
    metal::float4 flight;
    metal::float4 panel;
    metal::float4 engine;
    metal::float4 seat;
    metal::float4 page;
    metal::float4 system;
    metal::float4 tanks;
    metal::float4 pulse;
    metal::float4 aero;
    metal::float4 climate;
    metal::float4 optics;
    metal::float4 atmosphere;
    metal::float4 canopy_origin;
    metal::float4 parallel_field;
    metal::float4 leaf_center;
};
struct MeshIn {
    metal::float3 p;
    metal::float3 n;
    metal::float4 c;
    float part;
};
struct Surface {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::packed_float3 local;
    float part;
    metal::float2 occlusion;
};
struct Quad {
    metal::float4 clip;
    metal::float2 uv;
};
struct Bounce {
    float d;
    char _pad1[12];
    metal::packed_float3 rgb;
    float weight;
};
typedef metal::float4 type_15[1];
struct CityHit {
    float d;
    char _pad1[12];
    metal::float3 face;
    metal::float4 color;
};
static const float PI = 3.1415927f;
static const uint PERIOD_PURPLE_SKY = 1u;
static const uint PERIOD_LIT_WATER = 2u;
static const uint PERIOD_COAST_SPRAY = 4u;
static const uint PERIOD_SUNSET_RIDGES = 8u;
static const uint PERIOD_STRONG_WAVES = 16u;
static const metal::float3 MOON = metal::mk3(-0.48f, 0.6f, -0.64f);
static const metal::float3 NIGHT_CLOUD = metal::mk3(0.005f, 0.011f, 0.031f);
static const metal::float3 CITY_UPLIGHT = metal::mk3(0.145f, 0.078f, 0.012f);
static const float TW_HIGH_ALT = 8500.0f;
static const float TW_MID_ALT = 3000.0f;
static const float EARTH_RADIUS = 6371000.0f;
static const float LOW = 1660.0f;
static const float HIGH = 3760.0f;
static const float SNOW_BASE = 1600.0f;
static const float SNOW_BAND = 160.0f;
static const float SNOW_MARGIN = 100.0f;
static const float SNOW_START = 1340.0f;
static const metal::float3 mint = metal::mk3(0.055f, 1.0f, 0.57f);
static const metal::float3 cyan = metal::mk3(0.108f, 0.736f, 1.0f);
static const metal::float3 amber = metal::mk3(1.0f, 0.452f, 0.037f);
#include "stubs.h"
float sat(
    float v_12
);
float sq(
    float v_13
);
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
float fbm(
    metal::float2 p_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
float bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
);
metal::float2 rotate(
    metal::float2 v_11,
    float a_4
);
metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
metal::float3 packet(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
);
metal::float3 swell(
    metal::float2 xz,
    float t_2
);
metal::float3 surface_swell(
    metal::float2 xz_6,
    const Globals& g
);
float swell_fade(
    float dist_12
);
float swell_depth(
    float depth_2,
    const Globals& g
);
metal::float3 ocean(
    metal::float2 p_61,
    float dist_13,
    const Globals& g
);
bool no_direct_sun(
    const Globals& g
);
bool period_has(
    uint bit,
    const Globals& g
);
bool sunset(
    const Globals& g
);
bool at_night(
    const Globals& g
);
bool afterglow(
    const Globals& g
);
float moon_strength(
    const Globals& g
);
float water_light(
    float exposure_1
);
float shore_wash(
    metal::float2 xz_5,
    float depth_1,
    float dist_11,
    float lake_1,
    float grain,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
float wash_phase(
    metal::float2 xz_4,
    float t_5,
    float lake,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
metal::float4 tonemap(
    metal::float3 c_8
);
metal::float3 sunColor(
    const Globals& g
);
metal::float3 horizon(
    const Globals& g
);
float twilight(
    const Globals& g
);
float water_reflection_visibility(
    metal::float3 local_1,
    const Globals& g
);
metal::float3 moon_water(
    metal::float3 r_7,
    float nv,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
);
metal::float3 skyBase(
    metal::float3 rd_7,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
);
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
    const type_15& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const type_15& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
);
float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}

float sq(
    float v_13
) {
    return v_13 * v_13;
}

float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::mk2(3.0f) - (2.0f * v_22)))) + metal::mk2(0.5f)) / metal::mk2(256.0f), metal::level(0.0f));
    return _e20.x;
}

float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::mk3(3.0f) - (2.0f * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::mk2(37.0f, 17.0f) * i_18.z)) + a_10.xy) + metal::mk2(0.5f);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::mk2(256.0f), metal::level(0.0f));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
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
    metal::float2x2 r_8 = metal::float2x2(metal::mk2(1.58f, 1.29f), metal::mk2(-1.29f, 1.58f));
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
            u = (r_8 * _e24) + metal::mk2(1.43f);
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
    float edge = static_cast<float>(mku2(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::mk2(0.5f * edge), metal::mk2(0.0f), metal::mk2(edge - 0.001f));
    metal::int2 m = mki2((int)uv_5.x,(int)uv_5.y);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(mku2(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(mku2(m + mki2(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(mku2(m + mki2(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(mku2(m + mki2(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}

metal::float2 rotate(
    metal::float2 v_11,
    float a_4
) {
    return metal::mk2((metal::cos(a_4) * v_11.x) - (metal::sin(a_4) * v_11.y), (metal::sin(a_4) * v_11.x) + (metal::cos(a_4) * v_11.y));
}

metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0f;
    float _e7 = noise(v_33 + metal::mk2(0.43f, 0.0f), noise_tex, repeat_samp);
    float _e12 = noise(v_33 - metal::mk2(0.43f, 0.0f), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise(v_33 + metal::mk2(0.0f, 0.43f), noise_tex, repeat_samp);
    float _e23 = noise(v_33 - metal::mk2(0.0f, 0.43f), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::mk2(x_5, y_7);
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
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::mk4(1.0f) + (0.44f * s_23));
    return metal::mk3(metal::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - metal::mk4(0.5f)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
}

metal::float3 swell(
    metal::float2 xz,
    float t_2
) {
    float u_3 = metal::dot(xz, metal::mk2(0.009f, -0.018f)) + (0.114f * t_2);
    float v_21 = metal::dot(xz, metal::mk2(0.029f, 0.013f)) - (0.193f * t_2);
    metal::float2 p_67 = xz + metal::mk2((7.2f * metal::sin(u_3)) + (2.3f * metal::cos(v_21)), (4.8f * metal::sin(v_21)) - (5.3f * metal::cos(u_3)));
    metal::float3 _e52 = packet(p_67, t_2, metal::mk4(0.382f, 0.222f, 0.153f, 0.091f), metal::mk4(0.07f, 0.098f, 0.137f, 0.178f), metal::mk4(0.032f, 0.027f, -0.024f, 0.115f), metal::mk4(0.0f, 1.36f, 3.41f, 5.235f));
    metal::float3 _e73 = packet(p_67, t_2, metal::mk4(0.041f, 0.037f, 0.026f, 0.018f), metal::mk4(-0.066f, 0.24f, 0.169f, 0.045f), metal::mk4(0.132f, 0.042f, -0.133f, 0.203f), metal::mk4(4.68f, 1.1f, 2.65f, 3.92f));
    metal::float3 h = _e52 + _e73;
    float a_9 = ((7.2f * h.y) * metal::cos(u_3)) + ((5.3f * h.z) * metal::sin(u_3));
    float b_2 = ((4.8f * h.z) * metal::cos(v_21)) - ((2.3f * h.y) * metal::sin(v_21));
    return metal::mk3(h.x, (h.y + (0.009f * a_9)) + (0.029f * b_2), (h.z - (0.018f * a_9)) + (0.013f * b_2)) * 2.2432432f;
}

metal::float3 surface_swell(
    metal::float2 xz_6,
    const Globals& g
) {
    float _e4 = g.eye.w;
    metal::float3 _e5 = swell(xz_6, _e4);
    bool _e9 = period_has(PERIOD_STRONG_WAVES, g);
    return _e5 * (_e9 ? 1.38f : 1.0f);
}

float swell_fade(
    float dist_12
) {
    return 1.0f - metal::smoothstep(690.0f, 1008.0f, dist_12);
}

float swell_depth(
    float depth_2,
    const Globals& g
) {
    bool _e4 = period_has(PERIOD_STRONG_WAVES, g);
    return metal::mix(_e4 ? 0.26f : 0.15f, 1.0f, metal::smoothstep(-0.8f, 7.0f, depth_2));
}

metal::float3 ocean(
    metal::float2 p_61,
    float dist_13,
    const Globals& g
) {
    if (dist_13 >= 1008.0f) {
        return metal::mk3(0.0f);
    }
    metal::float3 _e6 = surface_swell(p_61, g);
    float _e7 = swell_fade(dist_13);
    return _e6 * _e7;
}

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

float moon_strength(
    const Globals& g
) {
    float _e3 = g.climate.x;
    float _e6 = sat(_e3 * 0.76f);
    return 1.0f - (0.84f * _e6);
}

float water_light(
    float exposure_1
) {
    return metal::mix(0.18f, 1.0f, metal::smoothstep(0.045f, 0.83f, exposure_1));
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
    float d_16 = metal::max(0.0f, depth_1) * metal::mix(1.0f, 1.85f, lake_1);
    float reach_9 = 1.0f - metal::smoothstep(1.5f, 7.6f, d_16);
    float fine_1 = 1.0f - metal::smoothstep(95.0f, 530.0f, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367f);
    float _e37 = g.eye.w;
    float _e40 = noise((xz_5 * 0.38f) + (metal::mk2(0.21f, -0.32f) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21f * (_e40 - 0.5f))) + (0.08f * (grain - 0.5f))) - 0.5f);
    float head = 1.0f - metal::smoothstep(0.03f, 0.15f, lip_1);
    float back_1 = 1.0f - metal::smoothstep(0.09f, 0.36f, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise((xz_5 * 1.96f) + (metal::mk2(0.56f, -0.64f) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33f, 0.68f, ((0.43f * _e40) + (0.32f * grain)) + (0.25f * _e76));
    float churn = ((1.0f - metal::smoothstep(0.2f, 1.75f, d_16)) * (0.09f + (0.4f * streak))) * (0.43f + (0.57f * _e40));
    float _e127 = sat(((churn + (reach_9 * metal::mix(0.25f * streak, (head * (0.18f + (0.88f * streak))) + ((back_1 * streak) * 0.48f), fine_1))) * (1.0f - metal::smoothstep(810.0f, 1960.0f, dist_11))) * metal::mix(1.0f, 0.92f, lake_1));
    return _e127;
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

metal::float4 tonemap(
    metal::float3 c_8
) {
    metal::float3 x_1 = metal::max(metal::mk3(0.0f), c_8 * 1.02f);
    return metal::mk4(metal::clamp((x_1 * ((2.51f * x_1) + metal::mk3(0.03f))) / ((x_1 * ((2.43f * x_1) + metal::mk3(0.59f))) + metal::mk3(0.14f)), metal::mk3(0.0f), metal::mk3(1.0f)), 1.0f);
}

metal::float3 sunColor(
    const Globals& g
) {
    bool _e0 = no_direct_sun(g);
    if (_e0) {
        return metal::mk3(0.0f);
    }
    float _e14 = g.sun.w;
    bool _e20 = sunset(g);
    metal::float3 dry = _e20 ? metal::mk3(1.08f, 0.465f, 0.216f) : metal::mix(metal::mk3(1.0f, 0.592f, 0.303f), metal::mk3(1.05f, 0.959f, 0.833f), _e14);
    float _e25 = g.climate.x;
    float _e33 = g.climate.x;
    float _e36 = sat(_e33 - 1.0f);
    return dry * ((1.0f - (0.105f * _e25)) - (0.16f * _e36));
}

metal::float3 horizon(
    const Globals& g
) {
    bool _e0 = at_night(g);
    if (_e0) {
        return metal::mk3(0.008f, 0.017f, 0.042f);
    }
    bool _e5 = sunset(g);
    if (_e5) {
        float _e17 = g.climate.x;
        float _e20 = sat(_e17 * 0.46f);
        return metal::mix(metal::mk3(0.205f, 0.137f, 0.26f), metal::mk3(0.168f, 0.142f, 0.191f), _e20);
    }
    float _e33 = g.sun.w;
    metal::float3 clear = metal::mix(metal::mk3(0.49f, 0.339f, 0.241f), metal::mk3(0.399f, 0.528f, 0.682f), _e33);
    float _e46 = g.sun.w;
    metal::float3 overcast = metal::mix(metal::mk3(0.287f, 0.237f, 0.216f), metal::mk3(0.336f, 0.407f, 0.462f), _e46);
    float _e51 = g.climate.x;
    float _e54 = sat(_e51 * 0.46f);
    return metal::mix(clear, overcast, _e54);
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

float water_reflection_visibility(
    metal::float3 local_1,
    const Globals& g
) {
    metal::float4 _e3 = g.eye;
    metal::float3 ray_8 = local_1 - _e3.xyz;
    float _e10 = g.origin.y;
    float _e14 = g.eye.y;
    float elevation = metal::max(0.0f, _e10 + _e14);
    float near_sea = 1.0f / (1.0f + (elevation * 0.002f));
    float _e26 = g.climate.x;
    float _e27 = sat(_e26);
    float _e33 = g.climate.x;
    float _e36 = sat(_e33 - 1.0f);
    float ext = 0.000024f + (near_sea * ((0.00027f * _e27) + (0.00059f * _e36)));
    float _e47 = g.atmosphere.x;
    float _e55 = g.atmosphere.x;
    float cap = (_e55 > 0.0f) ? (3.912f / metal::max(_e47, 1.0f)) : 0.0f;
    return metal::exp(-(metal::length(ray_8)) * metal::max(ext, cap));
}

metal::float3 moon_water(
    metal::float3 r_7,
    float nv,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float _e2 = sat(nv);
    float fresnel_2 = metal::pow(1.0f - _e2, 3.0f);
    float _e9 = sat(metal::dot(r_7, MOON));
    float _e19 = moon_strength(g);
    float flash = ((0.033f * metal::pow(_e9, 88.0f)) + (0.52f * metal::pow(_e9, 1470.0f))) * _e19;
    metal::float3 _e25 = skyBase(r_7, g, noise_tex, repeat_samp, twilight_map);
    return (metal::mk3(0.00036f, 0.0011f, 0.0023f) + (_e25 * (0.047f + (0.16f * fresnel_2)))) + (metal::mk3(0.62f, 0.77f, 1.0f) * flash);
}

metal::float3 skyBase(
    metal::float3 rd_7,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float4 _e3 = g.origin;
    metal::float4 _e7 = g.eye;
    metal::float3 _e10 = sky_from(_e3.xyz + _e7.xyz, rd_7, g, noise_tex, repeat_samp, twilight_map);
    return _e10;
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
    const type_15& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const type_15& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    Bounce hit_3 = Bounce {12600.0f, {}, metal::mk3(0.0f), 0.0f};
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
struct sea_fsInput {
    metal::float3 p ;
    metal::float3 n ;
    metal::float4 paint ;
    metal::float3 local ;
    float part ;
    metal::float2 occlusion ;
};
struct sea_fsOutput {
    metal::float4 member_25 ;
};
sea_fsOutput sea_fs(
  sea_fsInput varyings_25 
, metal::float4 clip_16 
, const Globals& g 
, metal::texture2d<float, metal::access::sample> noise_tex 
, metal::sampler repeat_samp 
, metal::texture2d<float, metal::access::sample> height_tex 
, metal::texture2d<float, metal::access::sample> twilight_map 
, metal::depth2d<float, metal::access::sample> shadow_tex 
, metal::sampler shadow_sampler 
, metal::texture2d<float, metal::access::sample> sky_volume 
, metal::depth2d<float, metal::access::sample> district_depth 
, const type_15& vehicleColors 
, metal::raytracing::primitive_acceleration_structure nativeVehicle 
, metal::raytracing::primitive_acceleration_structure nativeScene 
, const type_15& surfaceColors 
, metal::raytracing::primitive_acceleration_structure nativeRelief 
, metal::texture2d<float, metal::access::sample> ridge_mask 
, const type_15& blocks 
, metal::depth2d<float, metal::access::sample> leafDepth 
, metal::texture2d<float, metal::access::sample> reflected 
, const _mslBufferSizes& _buffer_sizes 
) {
    const Surface s_9 = { clip_16, varyings_25.p, varyings_25.n, varyings_25.paint, varyings_25.local, varyings_25.part, varyings_25.occlusion };
    metal::float2 rough = metal::mk2(0.0f);
    metal::float2 shortwave = metal::mk2(0.0f);
    metal::float3 distant = metal::mk3(0.0f);
    metal::float2 catspaw = metal::mk2(0.0f);
    float depth = {};
    float kelp = 0.0f;
    float sand = 0.0f;
    metal::float3 bottom = {};
    float reef = 0.0f;
    float vis_1 = 0.0f;
    metal::float3 body = {};
    metal::float3 whitecap = {};
    float specular = {};
    metal::float3 mirrorTint = metal::mk3(0.71f, 0.84f, 0.91f);
    metal::float3 c_2 = {};
    metal::float3 reflection = metal::mk3(0.0f);
    float blocked = 0.0f;
    float lace = 0.0f;
    float foam = {};
    float coverage = 0.0f;
    metal::float3 value = {};
    metal::float2 xz_9 = metal::mk3(s_9.local).xy;
    metal::float4 _e5 = g.eye;
    metal::float3 v_39 = metal::normalize(_e5.xyz - s_9.p);
    metal::float4 _e12 = g.eye;
    metal::float3 ray_15 = _e12.xyz - s_9.p;
    float dist_17 = metal::length(ray_15);
    float aerial = metal::smoothstep(0.14f, 0.42f, v_39.y) * metal::smoothstep(150.0f, 430.0f, dist_17);
    float steady = 1.0f - (0.55f * metal::smoothstep(1200.0f, 5200.0f, dist_17));
    metal::float4 _e36 = g.eye;
    float _e40 = swell_fade(metal::length(s_9.p.xz - _e36.xz));
    float _e43 = swell_depth(s_9.paint.x, g);
    bool _e48 = period_has(PERIOD_STRONG_WAVES, g);
    float swellAmp = (_e40 * _e43) * (_e48 ? 1.38f : 1.0f);
    float swellSq = swellAmp * swellAmp;
    float _e58 = g.eye.w;
    metal::float2 drift_2 = metal::mk2(-0.737f, 0.166f) * _e58;
    float _e62 = fbm(xz_9 * 0.023f, noise_tex, repeat_samp);
    metal::float2 w_4 = (xz_9 + drift_2) + (metal::mk2(0.31f, 0.51f) * _e62);
    metal::float2 _e70 = rotate(xz_9, 0.78f);
    metal::float2 u_17 = _e70 - (drift_2 * 0.85f);
    if (dist_17 < 760.0f) {
        metal::float2 _e85 = gradient(w_4 / metal::mk2(410.0f), noise_tex, repeat_samp);
        metal::float2 _e91 = gradient(u_17 / metal::mk2(173.0f), noise_tex, repeat_samp);
        rough = (_e85 * 0.19f) + (_e91 * 0.14f);
    }
    if (dist_17 < 154.0f) {
        metal::float2 _e100 = gradient(w_4 / metal::mk2(62.0f), noise_tex, repeat_samp);
        metal::float2 _e109 = gradient((u_17 + (drift_2 * 0.71f)) / metal::mk2(23.0f), noise_tex, repeat_samp);
        shortwave = (_e100 * 0.091f) + (_e109 * 0.054f);
    }
    metal::float2 _e113 = rough;
    metal::float2 _e120 = shortwave;
    metal::float2 slope_5 = (_e113 * (1.0f - metal::smoothstep(145.0f, 760.0f, dist_17))) + (_e120 * (1.0f - metal::smoothstep(16.0f, 154.0f, dist_17)));
    if (dist_17 > 90.0f) {
        metal::float3 _e133 = ocean(xz_9, dist_17, g);
        distant = _e133;
    }
    metal::float3 _e136 = distant;
    metal::float2 _e160 = gradient((xz_9 / metal::mk2(3300.0f)) + (drift_2 * 0.00023f), noise_tex, repeat_samp);
    metal::float2 delta_5 = ((metal::mix(s_9.n.xz, -(_e136.yz), metal::smoothstep(90.0f, 190.0f, dist_17)) * (1.0f - metal::smoothstep(370.0f, 2300.0f, dist_17))) * (1.0f - (0.85f * aerial))) + ((_e160 * metal::smoothstep(150.0f, 1200.0f, dist_17)) * 0.055f);
    metal::float2 _e169 = rotate(xz_9, 0.63f);
    metal::float2 wind_2 = (_e169 * metal::mk2(1.0f, 3.1f)) + drift_2;
    if ((dist_17 > 160.0f) && (dist_17 < 8400.0f)) {
        metal::float2 _e186 = gradient(wind_2 / metal::mk2(2360.0f), noise_tex, repeat_samp);
        metal::float2 _e192 = gradient(wind_2 / metal::mk2(7400.0f), noise_tex, repeat_samp);
        catspaw = (_e186 * 0.044f) + (_e192 * 0.029f);
    }
    float glint_3 = metal::smoothstep(160.0f, 563.0f, dist_17) * (1.0f - metal::smoothstep(2100.0f, 8400.0f, dist_17));
    metal::float2 slopes_1 = (delta_5 + (slope_5 * (0.61f + (0.23f * _e62)))) * (1.0f - (0.83f * metal::smoothstep(55.0f, 690.0f, dist_17)));
    metal::float2 _e220 = rotate(xz_9, 0.42f);
    float _e228 = noise((_e220 * metal::mk2(0.004f, 0.022f)) + (drift_2 * 0.003f), noise_tex, repeat_samp);
    metal::float2 _e229 = catspaw;
    bool _e243 = period_has(PERIOD_STRONG_WAVES, g);
    metal::float2 chop = (slopes_1 + ((glint_3 * _e229) * ((0.37f + (1.47f * _e228)) + (0.45f * _e62)))) * (_e243 ? 1.22f : 1.0f);
    metal::float3 n_37 = metal::normalize(metal::mk3(chop.x, 1.0f, chop.y));
    float _e252 = sat(metal::dot(n_37, v_39));
    metal::float3 r_18 = metal::reflect(-(v_39), n_37);
    metal::float4 _e257 = g.origin;
    metal::float3 _e267 = sky_from(_e257.xyz + s_9.p, metal::mk3(r_18.x, metal::max(0.018f, r_18.y), r_18.z), g, noise_tex, repeat_samp, twilight_map);
    metal::float4 _e270 = g.sun;
    metal::float3 light_10 = _e270.xyz;
    float _e274 = fbm(w_4 * 0.52f, noise_tex, repeat_samp);
    bool _e275 = at_night(g);
    if (_e275) {
        metal::float4 _e280 = g.size;
        metal::float2 uv_32 = metal::clamp((s_9.clip.xy / _e280.xy) + ((chop * 0.065f) * steady), metal::mk2(0.002f), metal::mk2(0.998f));
        float shimmer = (glint_3 * metal::pow(_e228, 4.0f)) * (0.3f + _e62);
        metal::float3 _e298 = moon_water(r_18, _e252, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sea_1 = _e298 + (metal::mk3(0.004f, 0.006f, 0.009f) * shimmer);
        metal::float3 _e306 = fog(sea_1, s_9.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e307 = tonemap(_e306);
        metal::float3 surface_2 = _e307.xyz;
        float _e312 = g.atmosphere.w;
        if (_e312 <= 0.0f) {
            return sea_fsOutput { metal::mk4(surface_2, 1.0f) };
        }
        metal::float4 _e320 = reflected.sample(repeat_samp, uv_32, metal::level(0.0f));
        metal::float3 mirror = _e320.xyz;
        float highlights = metal::smoothstep(0.026f, 0.31f, metal::max(mirror.x, metal::max(mirror.y, mirror.z)));
        float _e333 = g.atmosphere.w;
        float _e347 = water_reflection_visibility(s_9.p, g);
        float f_10 = (_e333 * ((0.088f + (0.22f * metal::pow(1.0f - _e252, 3.0f))) + (0.29f * highlights))) * _e347;
        return sea_fsOutput { metal::mk4(surface_2 + ((mirror * metal::mk3(0.66f, 0.75f, 0.82f)) * f_10), 1.0f) };
    }
    depth = s_9.paint.x;
    bool _e362 = period_has(PERIOD_COAST_SPRAY, g);
    float _e363 = depth;
    if ((_e362 && (_e363 < 26.0f)) && (dist_17 < 1960.0f)) {
        float _e370 = bed(xz_9, height_tex);
        float _e372 = depth;
        depth = metal::mix(-(_e370), _e372, metal::smoothstep(950.0f, 1960.0f, dist_17));
    }
    float _e379 = depth;
    float shallows = 1.0f - metal::smoothstep(2.0f, 17.0f, _e379);
    float _e387 = depth;
    if (_e387 < 17.0f) {
        float _e396 = noise((xz_9 * 0.088f) + metal::mk2(0.5f * _e62), noise_tex, repeat_samp);
        kelp = _e396;
        metal::float2 _e398 = rotate(xz_9, 0.48f);
        float _e408 = noise((_e398 * metal::mk2(0.45f, 1.6f)) + metal::mk2(0.1f * drift_2.y), noise_tex, repeat_samp);
        sand = _e408;
    }
    float _e419 = kelp;
    float _e420 = sand;
    bottom = metal::mix(metal::mk3(0.014f, 0.114f, 0.105f), metal::mk3(0.105f, 0.368f, 0.34f), metal::smoothstep(0.09f, 0.86f, _e419 + (0.24f * _e420)));
    float _e430 = g.optics.x;
    float _e433 = depth;
    float _e440 = depth;
    if ((((_e430 > 0.5f) && (_e433 < 6.0f)) && (dist_17 < 360.0f)) && (_e440 > 0.05f)) {
        float _e445 = depth;
        metal::float3 floor_1 = metal::mk3(xz_9.x, -(_e445), xz_9.y);
        bool _e451 = no_direct_sun(g);
        if (!(_e451)) {
            float _e453 = detail_sun(floor_1, dist_17, g, nativeScene);
            reef = _e453;
        }
        float _e456 = reef;
        metal::float3 _e458 = bottom;
        bottom = _e458 * metal::mix(0.32f, 1.0f, _e456);
        if (metal::all(metal::abs(xz_9 - metal::mk2(3690.0f, 21584.0f)) < metal::mk2(44.0f, 65.0f))) {
            metal::float3 rayIn = metal::refract(-(v_39), n_37, 0.751f);
            metal::float4 _e475 = g.origin;
            float _e479 = depth;
            Bounce _e487 = reefHit(_e475.xyz + s_9.p, rayIn, (_e479 / metal::max(0.42f, -(rayIn.y))) + 0.24f, g, nativeScene, surfaceColors, _buffer_sizes);
            metal::float3 waterTint = metal::exp(metal::mk3(-0.48f, -0.18f, -0.13f) * _e487.d);
            metal::float3 _e495 = bottom;
            bottom = metal::mix(_e495, _e487.rgb * waterTint, _e487.weight * (1.0f - metal::smoothstep(165.0f, 360.0f, dist_17)));
        }
    }
    float _e510 = noise(xz_9 * 0.003f, noise_tex, repeat_samp);
    float shelf_2 = metal::smoothstep(0.29f, 0.83f, _e510 + (0.17f * (_e62 - 0.5f)));
    metal::float3 basin = metal::mix(metal::mk3(0.004f, 0.035f, 0.048f), metal::mk3(0.011f, 0.062f, 0.066f), shelf_2);
    metal::float3 _e526 = bottom;
    metal::float3 absorb = metal::mix(basin, _e526 * metal::mk3(0.87f, 0.77f, 0.63f), shallows);
    float fres = 0.022f + (0.955f * metal::pow(1.0f - _e252, 4.35f));
    float crest_1 = metal::mix(metal::smoothstep(-0.22f, 0.92f, s_9.local[2]), 0.097f + ((0.336f * swellSq) / (swellSq + 0.4f)), aerial);
    bool _e554 = no_direct_sun(g);
    float _e562 = sat(metal::dot(v_39, -(light_10)));
    metal::float3 scattering = (metal::mk3(0.005f, 0.087f, 0.066f) * crest_1) * (0.38f + (_e554 ? 0.0f : _e562));
    if (!(_e554)) {
        float _e572 = flight_sun(s_9.p, g, shadow_tex, shadow_sampler);
        vis_1 = _e572 * (1.0f - (0.97f * s_9.occlusion.x));
        float _e583 = g.optics.x;
        if (_e583 > 0.5f) {
            metal::float4 _e588 = g.origin;
            float _e592 = town_sun(_e588.xyz + s_9.p, dist_17, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e593 = vis_1;
            vis_1 = _e593 * _e592;
        } else {
            float _e596 = district_shadow(s_9.p, g, shadow_sampler, district_depth);
            float _e597 = vis_1;
            vis_1 = _e597 * _e596;
        }
        metal::float4 _e601 = g.origin;
        metal::float3 water_world = _e601.xyz + s_9.p;
        float _e605 = depth;
        if (_e605 < 24.0f) {
            float _e608 = detail_sun(water_world, dist_17, g, nativeScene);
            float _e609 = crown_sun(water_world, dist_17, g, shadow_sampler, leafDepth);
            float _e611 = vis_1;
            vis_1 = _e611 * (_e608 * _e609);
        }
    }
    float _e613 = vis_1;
    float direct_3 = _e613 * s_9.occlusion.y;
    float _e618 = water_light(direct_3);
    bool _e620 = period_has(PERIOD_LIT_WATER, g);
    float exposure_5 = _e554 ? 1.0f : (_e620 ? _e618 : 1.0f);
    float swellTone = metal::mix(_e62, 0.5f, 0.55f * aerial);
    body = ((absorb * (0.54f + (0.48f * swellTone))) + (scattering * 0.74f)) * metal::mix(metal::mk3(0.135f, 0.176f, 0.24f), metal::mk3(1.0f), direct_3);
    whitecap = metal::mk3(0.784f, 0.895f, 0.859f) * metal::mix(0.23f, 1.0f, direct_3);
    specular = fres;
    bool _e661 = period_has(PERIOD_LIT_WATER, g);
    if (_e661) {
        metal::float3 deep = metal::mix(metal::mk3(0.016f, 0.011f, 0.031f), metal::mk3(0.037f, 0.021f, 0.045f), shelf_2);
        float _e679 = kelp;
        float _e682 = sand;
        metal::float3 sandGlow = metal::mix(metal::mk3(0.041f, 0.023f, 0.049f), metal::mk3(0.113f, 0.064f, 0.078f), (_e679 * 0.72f) + (_e682 * 0.28f));
        metal::float3 through_2 = metal::mk3(0.047f, 0.016f, 0.025f) * metal::mix(metal::smoothstep(0.26f, 1.95f, s_9.local[2]), 0.093f * swellSq, aerial);
        body = ((metal::mix(deep, sandGlow, shallows) * (0.76f + (0.43f * swellTone))) + through_2) * metal::mix(0.34f, 1.0f, direct_3);
        whitecap = metal::mix(metal::mk3(0.05f, 0.034f, 0.076f), metal::mk3(0.63f, 0.43f, 0.5f), direct_3);
        specular = 0.104f + (0.855f * metal::pow(1.0f - _e252, 3.6f));
        mirrorTint = metal::mk3(0.92f, 0.83f, 0.89f);
    }
    metal::float3 _e732 = body;
    float _e739 = specular;
    c_2 = metal::mix(_e732, (_e267 * (0.36f + (0.177f * swellTone))) * exposure_5, _e739);
    metal::float4 _e746 = g.size;
    metal::float2 uv_33 = s_9.clip.xy / _e746.xy;
    float _e753 = g.vp[0].x;
    float _e758 = g.vp[2].x;
    float _e765 = g.vp[0].y;
    float _e770 = g.vp[2].y;
    metal::float2 warp_1 = metal::mk2(metal::dot(chop, metal::mk2(_e753, _e758)), metal::dot(chop, metal::mk2(_e765, _e770)));
    metal::float2 lookup = metal::clamp((uv_33 + ((warp_1 * metal::mk2(0.079f, 0.134f)) * steady)) + metal::mk2(0.0f, (s_9.local[2] * 0.009f) * (1.0f - aerial)), metal::mk2(0.002f), metal::mk2(0.998f));
    float _e799 = sat(metal::dot(r_18, light_10));
    float shine = _e554 ? 0.0f : _e799;
    float _e807 = g.atmosphere.w;
    if (_e807 > 0.0f) {
        metal::float4 mirror_1 = reflected.sample(repeat_samp, lookup, metal::level(0.0f));
        metal::float2 smudge = metal::mk2(0.0005f, 0.0018f + (0.0017f * _e62));
        metal::float4 _e824 = reflected.sample(repeat_samp, lookup + smudge, metal::level(0.0f));
        metal::float4 _e829 = reflected.sample(repeat_samp, lookup - smudge, metal::level(0.0f));
        metal::float4 blur_3 = 0.5f * (_e824 + _e829);
        metal::float4 mixed = metal::mix(mirror_1, blur_3, 0.61f * glint_3);
        reflection = mixed.xyz;
        float _e840 = g.atmosphere.w;
        float _e842 = sat(mixed.w);
        blocked = _e840 * _e842;
    }
    float sunpath = (glint_3 * (0.12f + (0.88f * _e228))) * (0.38f + (0.62f * _e62));
    metal::float3 _e854 = sunColor(g);
    float _e856 = blocked;
    float _e863 = vis_1;
    bool _e866 = period_has(PERIOD_LIT_WATER, g);
    metal::float3 _e890 = c_2;
    c_2 = _e890 + ((((_e854 * direct_3) * (1.0f - _e856)) * (_e866 ? metal::smoothstep(0.04f, 0.46f, _e863) : 1.0f)) * (((((metal::pow(shine, 41.0f) * 0.22f) * sunpath) + (metal::pow(shine, 210.0f) * 0.63f)) + (metal::pow(shine, 950.0f) * 4.78f)) + (metal::pow(shine, 5500.0f) * 14.0f)));
    float _e892 = depth;
    float _e898 = g.eye.w;
    float _e902 = kelp;
    float phase_6 = (((_e892 * 0.57f) + (_e898 * 0.315f)) + (_e902 * 0.44f)) + (0.74f * _e62);
    float front_1 = metal::fract(phase_6);
    float _e912 = depth;
    if (_e912 < 4.33f) {
        float _e920 = noise((xz_9 + (drift_2 * 0.46f)) * 0.62f, noise_tex, repeat_samp);
        lace = _e920;
    }
    float _e925 = lace;
    float foamline = 1.0f - metal::smoothstep(0.045f, 0.165f, metal::abs((front_1 - 0.58f) + (0.134f * (_e925 - 0.5f))));
    float sheet = metal::smoothstep(0.12f, 0.49f, front_1) * (1.0f - metal::smoothstep(0.52f, 0.76f, front_1));
    float _e946 = depth;
    float _e956 = lace;
    float surf = (1.0f - metal::smoothstep(0.88f, 4.33f, _e946)) * ((0.065f + (foamline * 0.89f)) + ((sheet * 0.54f) * _e956));
    float _e962 = sand;
    float swash = ((shallows * metal::smoothstep(0.54f, 0.92f, _e962)) * metal::smoothstep(0.21f, 0.62f, _e274)) * 0.22f;
    float breaking_1 = (metal::smoothstep(0.88f, 1.55f, s_9.local[2] + (0.136f * _e62)) * metal::smoothstep(0.54f, 0.85f, _e274)) * 0.62f;
    float _e999 = sat(swash + (((surf + (breaking_1 * (1.0f - metal::smoothstep(56.0f, 206.0f, dist_17)))) * metal::smoothstep(0.26f, 0.66f, _e274)) * 1.23f));
    foam = _e999;
    bool _e1002 = period_has(PERIOD_COAST_SPRAY, g);
    if (_e1002) {
        foam = ((metal::smoothstep(1.28f, 2.25f, s_9.local[2] + (0.17f * _e62)) * metal::smoothstep(0.38f, 0.79f, _e274)) * 0.55f) * (1.0f - metal::smoothstep(150.0f, 620.0f, dist_17));
        float _e1023 = depth;
        if ((_e1023 < 7.6f) && (dist_17 < 1960.0f)) {
            float _e1029 = foam;
            float _e1030 = depth;
            float _e1032 = shore_wash(xz_9, _e1030, dist_17, 0.0f, _e274, g, noise_tex, repeat_samp);
            foam = metal::max(_e1029, _e1032);
        }
    }
    metal::float3 _e1034 = c_2;
    metal::float3 _e1035 = whitecap;
    float _e1036 = foam;
    c_2 = metal::mix(_e1034, _e1035, _e1036);
    float _e1043 = g.optics.x;
    if ((_e1043 > 0.5f) && (dist_17 < 3900.0f)) {
        metal::float2 slopeRT = metal::mix((delta_5 * 0.44f) + (chop * 0.16f), chop, metal::smoothstep(62.0f, 240.0f, dist_17));
        metal::float3 rayRT = metal::reflect(-(v_39), metal::normalize(metal::mk3(slopeRT.x, 1.0f, slopeRT.y)));
        metal::float4 _e1067 = g.origin;
        Bounce _e1079 = scene_ray((_e1067.xyz + s_9.p) + metal::mk3(0.0f, 0.035f, 0.0f), rayRT, dist_17 * 0.001f, dist_17, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        coverage = _e1079.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_17));
        float _e1093 = sat(metal::dot(v_39, metal::normalize(metal::mk3(slopeRT.x, 1.0f, slopeRT.y))));
        float spec_2 = 0.042f + (0.91f * metal::pow(1.0f - _e1093, 3.8f));
        metal::float3 _e1102 = body;
        metal::float3 _e1109 = mirrorTint;
        bool _e1111 = period_has(PERIOD_LIT_WATER, g);
        float _e1114 = specular;
        bool _e1116 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 bounce_1 = metal::mix(_e1102, (_e1079.rgb * exposure_5) * (_e1111 ? _e1109 : metal::mk3(0.77f, 0.88f, 0.94f)), _e1116 ? _e1114 : spec_2);
        metal::float3 _e1119 = c_2;
        metal::float3 _e1120 = whitecap;
        float _e1121 = foam;
        float _e1123 = coverage;
        c_2 = metal::mix(_e1119, metal::mix(bounce_1, _e1120, _e1121), _e1123);
    }
    metal::float3 _e1125 = c_2;
    metal::float3 _e1127 = fog(_e1125, s_9.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e1128 = tonemap(_e1127);
    value = _e1128.xyz;
    float off_1 = metal::length(ray_15.xz);
    bool _e1133 = afterglow(g);
    if (_e1133 && (off_1 > 23500.0f)) {
        metal::float3 rd_13 = -(v_39);
        float _e1141 = g.atmosphere.x;
        float _e1147 = g.climate.x;
        if ((_e1141 <= 0.0f) && (_e1147 == 0.0f)) {
            metal::float4 _e1153 = g.origin;
            metal::float4 _e1157 = g.eye;
            metal::float3 eye_11 = _e1153.xyz + _e1157.xyz;
            float veil_1 = (1.0f - metal::smoothstep(0.0f, 0.046f, metal::abs(rd_13.y))) * metal::exp(-(metal::max(0.0f, eye_11.y)) * 0.00144f);
            metal::float3 _e1175 = twilight_distance(rd_13, eye_11, g, noise_tex, repeat_samp, twilight_map);
            metal::float3 _e1176 = marine_scatter(rd_13, g);
            metal::float3 far_3 = metal::mix(_e1175, _e1176, 0.24f * veil_1);
            metal::float3 _e1180 = value;
            metal::float4 _e1181 = tonemap(far_3);
            value = metal::mix(_e1180, _e1181.xyz, metal::smoothstep(23500.0f, 34500.0f, off_1));
        }
    }
    float _e1199 = g.optics.x;
    float baseReflect = (_e1199 > 0.5f) ? metal::mix(0.062f, 0.19f, metal::smoothstep(0.18f, 0.84f, 1.0f - _e252)) : 0.163f;
    float _e1203 = coverage;
    float _e1207 = water_reflection_visibility(s_9.p, g);
    float _e1212 = g.atmosphere.w;
    float _e1217 = foam;
    float _e1226 = blocked;
    float _e1233 = sat(((baseReflect + (0.72f * fres)) * (1.0f - _e1217)) * (1.0f - ((0.75f * metal::smoothstep(0.967f, 0.999f, shine)) * (1.0f - _e1226))));
    float factor = (((1.0f - _e1203) * _e1207) * _e1212) * _e1233;
    metal::float3 _e1235 = value;
    metal::float3 _e1236 = reflection;
    metal::float3 _e1237 = mirrorTint;
    return sea_fsOutput { metal::mk4(metal::mix(_e1235, (_e1236 * _e1237) * metal::sqrt(exposure_5), factor), 1.0f) };
}
metal::float4 lake(Surface s_22, metal::float3 p_72, float dist_16, float footprint_1, float light_5, float vis_3, const Globals& g, metal::texture2d<float, metal::access::sample> noise_tex, metal::sampler repeat_samp, metal::texture2d<float, metal::access::sample> height_tex, metal::texture2d<float, metal::access::sample> twilight_map, metal::texture2d<float, metal::access::sample> sky_volume, const type_15& vehicleColors, int nativeVehicle, int nativeScene, const type_15& surfaceColors, int nativeRelief, metal::texture2d<float, metal::access::sample> ridge_mask, const _mslBufferSizes& _buffer_sizes) {
bool _e90 = false; float foam_1 = 0.0f; metal::float3 froth_color = metal::mk3(0.62f, 0.75f, 0.76f); metal::float3 surface = metal::mk3(0.0f);
    if (s_22.part == 7.0f) {
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::mk4(0.106f, 0.069f, 0.043f, 0.026f), metal::mk4(0.198f, 0.276f, 0.236f, 0.406f), metal::mk4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mk4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mk2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::mk2(-0.31f, 0.24f) * _e329)) / metal::mk2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::mk2(0.27f, -0.11f) * _e347)) / metal::mk2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mk3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mk3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mk3(0.33f, 0.155f, 0.147f), metal::mk3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mk3(0.172f, 0.157f, 0.118f), metal::mk3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mk3(0.009f, 0.033f, 0.046f), metal::mk3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::mk3(1.0f), metal::mk3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mk3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::mk2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise((p_72.xz - advect) * metal::mk2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::mk2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::mk2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mk3(0.5f, 0.36f, 0.51f);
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
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mk2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mk2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mk2(1.04f, 0.41f));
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
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mk2(3276.0f, -4989.0f) : (east_1 ? metal::mk2(9048.0f, -4722.0f) : (upper_2 ? metal::mk2(5071.0f, -7345.0f) : metal::mk2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mk2(0.9f, 0.436f) : (east_1 ? metal::mk2(0.841f, 0.541f) : (upper_2 ? metal::mk2(0.982f, 0.189f) : metal::mk2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::mk3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::mk2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::mk2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::mk2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mk3(0.037f, 0.144f, 0.165f), metal::mk3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mk3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::mk2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mk3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mk3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022; }
 return metal::mk4(0.0f); }
}
namespace B { using namespace S;
struct _mslBufferSizes {
    uint size12;
    uint size15;
    uint size18;
};

struct type_6 {
    metal::float4 inner[3];
};
struct Globals {
    metal::float4x4 vp;
    metal::float4x4 inv;
    metal::float4x4 body;
    metal::float4x4 light;
    metal::float4x4 district;
    metal::float4 eye;
    metal::float4 origin;
    metal::float4 sun;
    metal::float4 controls;
    metal::float4 tail;
    metal::float4 flap;
    metal::float4 power;
    metal::float4 gear;
    metal::float4 size;
    metal::float4 direction;
    type_6 pavement;
    metal::float4 flight;
    metal::float4 panel;
    metal::float4 engine;
    metal::float4 seat;
    metal::float4 page;
    metal::float4 system;
    metal::float4 tanks;
    metal::float4 pulse;
    metal::float4 aero;
    metal::float4 climate;
    metal::float4 optics;
    metal::float4 atmosphere;
    metal::float4 canopy_origin;
    metal::float4 parallel_field;
    metal::float4 leaf_center;
};
struct MeshIn {
    metal::float3 p;
    metal::float3 n;
    metal::float4 c;
    float part;
};
struct Surface {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::packed_float3 local;
    float part;
    metal::float2 occlusion;
};
struct Quad {
    metal::float4 clip;
    metal::float2 uv;
};
struct Bounce {
    float d;
    char _pad1[12];
    metal::packed_float3 rgb;
    float weight;
};
typedef metal::float4 type_15[1];
struct CityHit {
    float d;
    char _pad1[12];
    metal::float3 face;
    metal::float4 color;
};
static const float PI = 3.1415927f;
static const uint PERIOD_PURPLE_SKY = 1u;
static const uint PERIOD_LIT_WATER = 2u;
static const uint PERIOD_COAST_SPRAY = 4u;
static const uint PERIOD_SUNSET_RIDGES = 8u;
static const uint PERIOD_STRONG_WAVES = 16u;
static const metal::float3 MOON = metal::mk3(-0.48f, 0.6f, -0.64f);
static const metal::float3 NIGHT_CLOUD = metal::mk3(0.005f, 0.011f, 0.031f);
static const metal::float3 CITY_UPLIGHT = metal::mk3(0.145f, 0.078f, 0.012f);
static const float TW_HIGH_ALT = 8500.0f;
static const float TW_MID_ALT = 3000.0f;
static const float EARTH_RADIUS = 6371000.0f;
static const float LOW = 1660.0f;
static const float HIGH = 3760.0f;
static const float SNOW_BASE = 1600.0f;
static const float SNOW_BAND = 160.0f;
static const float SNOW_MARGIN = 100.0f;
static const float SNOW_START = 1340.0f;
static const metal::float3 mint = metal::mk3(0.055f, 1.0f, 0.57f);
static const metal::float3 cyan = metal::mk3(0.108f, 0.736f, 1.0f);
static const metal::float3 amber = metal::mk3(1.0f, 0.452f, 0.037f);
#include "stubs.h"
float sat(
    float v_12
);
float sq(
    float v_13
);
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
float fbm(
    metal::float2 p_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
float bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
);
metal::float2 rotate(
    metal::float2 v_11,
    float a_4
);
metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
metal::float3 packet(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
);
metal::float3 swell(
    metal::float2 xz,
    float t_2
);
metal::float3 surface_swell(
    metal::float2 xz_6,
    const Globals& g
);
float swell_fade(
    float dist_12
);
float swell_depth(
    float depth_2,
    const Globals& g
);
metal::float3 ocean(
    metal::float2 p_61,
    float dist_13,
    const Globals& g
);
bool no_direct_sun(
    const Globals& g
);
bool period_has(
    uint bit,
    const Globals& g
);
bool sunset(
    const Globals& g
);
bool at_night(
    const Globals& g
);
bool afterglow(
    const Globals& g
);
float moon_strength(
    const Globals& g
);
float water_light(
    float exposure_1
);
float shore_wash(
    metal::float2 xz_5,
    float depth_1,
    float dist_11,
    float lake_1,
    float grain,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
float wash_phase(
    metal::float2 xz_4,
    float t_5,
    float lake,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
);
metal::float4 tonemap(
    metal::float3 c_8
);
metal::float3 sunColor(
    const Globals& g
);
metal::float3 horizon(
    const Globals& g
);
float twilight(
    const Globals& g
);
float water_reflection_visibility(
    metal::float3 local_1,
    const Globals& g
);
metal::float3 moon_water(
    metal::float3 r_7,
    float nv,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
);
metal::float3 skyBase(
    metal::float3 rd_7,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
);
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
    const type_15& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const type_15& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
);
float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}

float sq(
    float v_13
) {
    return v_13 * v_13;
}

float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::mk2(3.0f) - (2.0f * v_22)))) + metal::mk2(0.5f)) / metal::mk2(256.0f), metal::level(0.0f));
    return _e20.x;
}

float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::mk3(3.0f) - (2.0f * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::mk2(37.0f, 17.0f) * i_18.z)) + a_10.xy) + metal::mk2(0.5f);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::mk2(256.0f), metal::level(0.0f));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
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
    metal::float2x2 r_8 = metal::float2x2(metal::mk2(1.58f, 1.29f), metal::mk2(-1.29f, 1.58f));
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
            u = (r_8 * _e24) + metal::mk2(1.43f);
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
    float edge = static_cast<float>(mku2(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::mk2(0.5f * edge), metal::mk2(0.0f), metal::mk2(edge - 0.001f));
    metal::int2 m = mki2((int)uv_5.x,(int)uv_5.y);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(mku2(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(mku2(m + mki2(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(mku2(m + mki2(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(mku2(m + mki2(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}

metal::float2 rotate(
    metal::float2 v_11,
    float a_4
) {
    return metal::mk2((metal::cos(a_4) * v_11.x) - (metal::sin(a_4) * v_11.y), (metal::sin(a_4) * v_11.x) + (metal::cos(a_4) * v_11.y));
}

metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0f;
    float _e7 = noise(v_33 + metal::mk2(0.43f, 0.0f), noise_tex, repeat_samp);
    float _e12 = noise(v_33 - metal::mk2(0.43f, 0.0f), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise(v_33 + metal::mk2(0.0f, 0.43f), noise_tex, repeat_samp);
    float _e23 = noise(v_33 - metal::mk2(0.0f, 0.43f), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::mk2(x_5, y_7);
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
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::mk4(1.0f) + (0.44f * s_23));
    return metal::mk3(metal::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - metal::mk4(0.5f)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
}

metal::float3 swell(
    metal::float2 xz,
    float t_2
) {
    float u_3 = metal::dot(xz, metal::mk2(0.009f, -0.018f)) + (0.114f * t_2);
    float v_21 = metal::dot(xz, metal::mk2(0.029f, 0.013f)) - (0.193f * t_2);
    metal::float2 p_67 = xz + metal::mk2((7.2f * metal::sin(u_3)) + (2.3f * metal::cos(v_21)), (4.8f * metal::sin(v_21)) - (5.3f * metal::cos(u_3)));
    metal::float3 _e52 = packet(p_67, t_2, metal::mk4(0.382f, 0.222f, 0.153f, 0.091f), metal::mk4(0.07f, 0.098f, 0.137f, 0.178f), metal::mk4(0.032f, 0.027f, -0.024f, 0.115f), metal::mk4(0.0f, 1.36f, 3.41f, 5.235f));
    metal::float3 _e73 = packet(p_67, t_2, metal::mk4(0.041f, 0.037f, 0.026f, 0.018f), metal::mk4(-0.066f, 0.24f, 0.169f, 0.045f), metal::mk4(0.132f, 0.042f, -0.133f, 0.203f), metal::mk4(4.68f, 1.1f, 2.65f, 3.92f));
    metal::float3 h = _e52 + _e73;
    float a_9 = ((7.2f * h.y) * metal::cos(u_3)) + ((5.3f * h.z) * metal::sin(u_3));
    float b_2 = ((4.8f * h.z) * metal::cos(v_21)) - ((2.3f * h.y) * metal::sin(v_21));
    return metal::mk3(h.x, (h.y + (0.009f * a_9)) + (0.029f * b_2), (h.z - (0.018f * a_9)) + (0.013f * b_2)) * 2.2432432f;
}

metal::float3 surface_swell(
    metal::float2 xz_6,
    const Globals& g
) {
    float _e4 = g.eye.w;
    metal::float3 _e5 = swell(xz_6, _e4);
    bool _e9 = period_has(PERIOD_STRONG_WAVES, g);
    return _e5 * (_e9 ? 1.38f : 1.0f);
}

float swell_fade(
    float dist_12
) {
    return 1.0f - metal::smoothstep(690.0f, 1008.0f, dist_12);
}

float swell_depth(
    float depth_2,
    const Globals& g
) {
    bool _e4 = period_has(PERIOD_STRONG_WAVES, g);
    return metal::mix(_e4 ? 0.26f : 0.15f, 1.0f, metal::smoothstep(-0.8f, 7.0f, depth_2));
}

metal::float3 ocean(
    metal::float2 p_61,
    float dist_13,
    const Globals& g
) {
    if (dist_13 >= 1008.0f) {
        return metal::mk3(0.0f);
    }
    metal::float3 _e6 = surface_swell(p_61, g);
    float _e7 = swell_fade(dist_13);
    return _e6 * _e7;
}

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

float moon_strength(
    const Globals& g
) {
    float _e3 = g.climate.x;
    float _e6 = sat(_e3 * 0.76f);
    return 1.0f - (0.84f * _e6);
}

float water_light(
    float exposure_1
) {
    return metal::mix(0.18f, 1.0f, metal::smoothstep(0.045f, 0.83f, exposure_1));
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
    float d_16 = metal::max(0.0f, depth_1) * metal::mix(1.0f, 1.85f, lake_1);
    float reach_9 = 1.0f - metal::smoothstep(1.5f, 7.6f, d_16);
    float fine_1 = 1.0f - metal::smoothstep(95.0f, 530.0f, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367f);
    float _e37 = g.eye.w;
    float _e40 = noise((xz_5 * 0.38f) + (metal::mk2(0.21f, -0.32f) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21f * (_e40 - 0.5f))) + (0.08f * (grain - 0.5f))) - 0.5f);
    float head = 1.0f - metal::smoothstep(0.03f, 0.15f, lip_1);
    float back_1 = 1.0f - metal::smoothstep(0.09f, 0.36f, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise((xz_5 * 1.96f) + (metal::mk2(0.56f, -0.64f) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33f, 0.68f, ((0.43f * _e40) + (0.32f * grain)) + (0.25f * _e76));
    float churn = ((1.0f - metal::smoothstep(0.2f, 1.75f, d_16)) * (0.09f + (0.4f * streak))) * (0.43f + (0.57f * _e40));
    float _e127 = sat(((churn + (reach_9 * metal::mix(0.25f * streak, (head * (0.18f + (0.88f * streak))) + ((back_1 * streak) * 0.48f), fine_1))) * (1.0f - metal::smoothstep(810.0f, 1960.0f, dist_11))) * metal::mix(1.0f, 0.92f, lake_1));
    return _e127;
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

metal::float4 tonemap(
    metal::float3 c_8
) {
    metal::float3 x_1 = metal::max(metal::mk3(0.0f), c_8 * 1.02f);
    return metal::mk4(metal::clamp((x_1 * ((2.51f * x_1) + metal::mk3(0.03f))) / ((x_1 * ((2.43f * x_1) + metal::mk3(0.59f))) + metal::mk3(0.14f)), metal::mk3(0.0f), metal::mk3(1.0f)), 1.0f);
}

metal::float3 sunColor(
    const Globals& g
) {
    bool _e0 = no_direct_sun(g);
    if (_e0) {
        return metal::mk3(0.0f);
    }
    float _e14 = g.sun.w;
    bool _e20 = sunset(g);
    metal::float3 dry = _e20 ? metal::mk3(1.08f, 0.465f, 0.216f) : metal::mix(metal::mk3(1.0f, 0.592f, 0.303f), metal::mk3(1.05f, 0.959f, 0.833f), _e14);
    float _e25 = g.climate.x;
    float _e33 = g.climate.x;
    float _e36 = sat(_e33 - 1.0f);
    return dry * ((1.0f - (0.105f * _e25)) - (0.16f * _e36));
}

metal::float3 horizon(
    const Globals& g
) {
    bool _e0 = at_night(g);
    if (_e0) {
        return metal::mk3(0.008f, 0.017f, 0.042f);
    }
    bool _e5 = sunset(g);
    if (_e5) {
        float _e17 = g.climate.x;
        float _e20 = sat(_e17 * 0.46f);
        return metal::mix(metal::mk3(0.205f, 0.137f, 0.26f), metal::mk3(0.168f, 0.142f, 0.191f), _e20);
    }
    float _e33 = g.sun.w;
    metal::float3 clear = metal::mix(metal::mk3(0.49f, 0.339f, 0.241f), metal::mk3(0.399f, 0.528f, 0.682f), _e33);
    float _e46 = g.sun.w;
    metal::float3 overcast = metal::mix(metal::mk3(0.287f, 0.237f, 0.216f), metal::mk3(0.336f, 0.407f, 0.462f), _e46);
    float _e51 = g.climate.x;
    float _e54 = sat(_e51 * 0.46f);
    return metal::mix(clear, overcast, _e54);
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

float water_reflection_visibility(
    metal::float3 local_1,
    const Globals& g
) {
    metal::float4 _e3 = g.eye;
    metal::float3 ray_8 = local_1 - _e3.xyz;
    float _e10 = g.origin.y;
    float _e14 = g.eye.y;
    float elevation = metal::max(0.0f, _e10 + _e14);
    float near_sea = 1.0f / (1.0f + (elevation * 0.002f));
    float _e26 = g.climate.x;
    float _e27 = sat(_e26);
    float _e33 = g.climate.x;
    float _e36 = sat(_e33 - 1.0f);
    float ext = 0.000024f + (near_sea * ((0.00027f * _e27) + (0.00059f * _e36)));
    float _e47 = g.atmosphere.x;
    float _e55 = g.atmosphere.x;
    float cap = (_e55 > 0.0f) ? (3.912f / metal::max(_e47, 1.0f)) : 0.0f;
    return metal::exp(-(metal::length(ray_8)) * metal::max(ext, cap));
}

metal::float3 moon_water(
    metal::float3 r_7,
    float nv,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float _e2 = sat(nv);
    float fresnel_2 = metal::pow(1.0f - _e2, 3.0f);
    float _e9 = sat(metal::dot(r_7, MOON));
    float _e19 = moon_strength(g);
    float flash = ((0.033f * metal::pow(_e9, 88.0f)) + (0.52f * metal::pow(_e9, 1470.0f))) * _e19;
    metal::float3 _e25 = skyBase(r_7, g, noise_tex, repeat_samp, twilight_map);
    return (metal::mk3(0.00036f, 0.0011f, 0.0023f) + (_e25 * (0.047f + (0.16f * fresnel_2)))) + (metal::mk3(0.62f, 0.77f, 1.0f) * flash);
}

metal::float3 skyBase(
    metal::float3 rd_7,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float4 _e3 = g.origin;
    metal::float4 _e7 = g.eye;
    metal::float3 _e10 = sky_from(_e3.xyz + _e7.xyz, rd_7, g, noise_tex, repeat_samp, twilight_map);
    return _e10;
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
    const type_15& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const type_15& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    Bounce hit_3 = Bounce {12600.0f, {}, metal::mk3(0.0f), 0.0f};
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
struct sea_fsInput {
    metal::float3 p ;
    metal::float3 n ;
    metal::float4 paint ;
    metal::float3 local ;
    float part ;
    metal::float2 occlusion ;
};
struct sea_fsOutput {
    metal::float4 member_25 ;
};
sea_fsOutput sea_fs(
  sea_fsInput varyings_25 
, metal::float4 clip_16 
, const Globals& g 
, metal::texture2d<float, metal::access::sample> noise_tex 
, metal::sampler repeat_samp 
, metal::texture2d<float, metal::access::sample> height_tex 
, metal::texture2d<float, metal::access::sample> twilight_map 
, metal::depth2d<float, metal::access::sample> shadow_tex 
, metal::sampler shadow_sampler 
, metal::texture2d<float, metal::access::sample> sky_volume 
, metal::depth2d<float, metal::access::sample> district_depth 
, const type_15& vehicleColors 
, metal::raytracing::primitive_acceleration_structure nativeVehicle 
, metal::raytracing::primitive_acceleration_structure nativeScene 
, const type_15& surfaceColors 
, metal::raytracing::primitive_acceleration_structure nativeRelief 
, metal::texture2d<float, metal::access::sample> ridge_mask 
, const type_15& blocks 
, metal::depth2d<float, metal::access::sample> leafDepth 
, metal::texture2d<float, metal::access::sample> reflected 
, const _mslBufferSizes& _buffer_sizes 
) {
    const Surface s_9 = { clip_16, varyings_25.p, varyings_25.n, varyings_25.paint, varyings_25.local, varyings_25.part, varyings_25.occlusion };
    metal::float2 rough = metal::mk2(0.0f);
    metal::float2 shortwave = metal::mk2(0.0f);
    metal::float3 distant = metal::mk3(0.0f);
    metal::float2 catspaw = metal::mk2(0.0f);
    float depth = {};
    float kelp = 0.0f;
    float sand = 0.0f;
    metal::float3 bottom = {};
    float reef = 0.0f;
    float vis_1 = 0.0f;
    metal::float3 body = {};
    metal::float3 whitecap = {};
    float specular = {};
    metal::float3 mirrorTint = metal::mk3(0.71f, 0.84f, 0.91f);
    metal::float3 c_2 = {};
    metal::float3 reflection = metal::mk3(0.0f);
    float blocked = 0.0f;
    float lace = 0.0f;
    float foam = {};
    float coverage = 0.0f;
    metal::float3 value = {};
    metal::float2 xz_9 = metal::mk3(s_9.local).xy;
    metal::float4 _e5 = g.eye;
    metal::float3 v_39 = metal::normalize(_e5.xyz - s_9.p);
    metal::float4 _e12 = g.eye;
    metal::float3 ray_15 = _e12.xyz - s_9.p;
    float dist_17 = metal::length(ray_15);
    float aerial = metal::smoothstep(0.14f, 0.42f, v_39.y) * metal::smoothstep(150.0f, 430.0f, dist_17);
    float steady = 1.0f - (0.55f * metal::smoothstep(1200.0f, 5200.0f, dist_17));
    metal::float4 _e36 = g.eye;
    float _e40 = swell_fade(metal::length(s_9.p.xz - _e36.xz));
    float _e43 = swell_depth(s_9.paint.x, g);
    bool _e48 = period_has(PERIOD_STRONG_WAVES, g);
    float swellAmp = (_e40 * _e43) * (_e48 ? 1.38f : 1.0f);
    float swellSq = swellAmp * swellAmp;
    float _e58 = g.eye.w;
    metal::float2 drift_2 = metal::mk2(-0.737f, 0.166f) * _e58;
    float _e62 = fbm(xz_9 * 0.023f, noise_tex, repeat_samp);
    metal::float2 w_4 = (xz_9 + drift_2) + (metal::mk2(0.31f, 0.51f) * _e62);
    metal::float2 _e70 = rotate(xz_9, 0.78f);
    metal::float2 u_17 = _e70 - (drift_2 * 0.85f);
    if (dist_17 < 760.0f) {
        metal::float2 _e85 = gradient(w_4 / metal::mk2(410.0f), noise_tex, repeat_samp);
        metal::float2 _e91 = gradient(u_17 / metal::mk2(173.0f), noise_tex, repeat_samp);
        rough = (_e85 * 0.19f) + (_e91 * 0.14f);
    }
    if (dist_17 < 154.0f) {
        metal::float2 _e100 = gradient(w_4 / metal::mk2(62.0f), noise_tex, repeat_samp);
        metal::float2 _e109 = gradient((u_17 + (drift_2 * 0.71f)) / metal::mk2(23.0f), noise_tex, repeat_samp);
        shortwave = (_e100 * 0.091f) + (_e109 * 0.054f);
    }
    metal::float2 _e113 = rough;
    metal::float2 _e120 = shortwave;
    metal::float2 slope_5 = (_e113 * (1.0f - metal::smoothstep(145.0f, 760.0f, dist_17))) + (_e120 * (1.0f - metal::smoothstep(16.0f, 154.0f, dist_17)));
    if (dist_17 > 90.0f) {
        metal::float3 _e133 = ocean(xz_9, dist_17, g);
        distant = _e133;
    }
    metal::float3 _e136 = distant;
    metal::float2 _e160 = metal::mk2(0.0f);
    if (metal::smoothstep(150.0f, 1200.0f, dist_17) > 0.0f) {
        _e160 = gradient((xz_9 / metal::mk2(3300.0f)) + (drift_2 * 0.00023f), noise_tex, repeat_samp);
    }
    metal::float2 delta_5 = ((metal::mix(s_9.n.xz, -(_e136.yz), metal::smoothstep(90.0f, 190.0f, dist_17)) * (1.0f - metal::smoothstep(370.0f, 2300.0f, dist_17))) * (1.0f - (0.85f * aerial))) + ((_e160 * metal::smoothstep(150.0f, 1200.0f, dist_17)) * 0.055f);
    metal::float2 _e169 = rotate(xz_9, 0.63f);
    metal::float2 wind_2 = (_e169 * metal::mk2(1.0f, 3.1f)) + drift_2;
    if ((dist_17 > 160.0f) && (dist_17 < 8400.0f)) {
        metal::float2 _e186 = gradient(wind_2 / metal::mk2(2360.0f), noise_tex, repeat_samp);
        metal::float2 _e192 = gradient(wind_2 / metal::mk2(7400.0f), noise_tex, repeat_samp);
        catspaw = (_e186 * 0.044f) + (_e192 * 0.029f);
    }
    float glint_3 = metal::smoothstep(160.0f, 563.0f, dist_17) * (1.0f - metal::smoothstep(2100.0f, 8400.0f, dist_17));
    metal::float2 slopes_1 = (delta_5 + (slope_5 * (0.61f + (0.23f * _e62)))) * (1.0f - (0.83f * metal::smoothstep(55.0f, 690.0f, dist_17)));
    metal::float2 _e220 = rotate(xz_9, 0.42f);
    float _e228 = float(0.0f);
    if (at_night(g) || (glint_3 > 0.0f)) {
        _e228 = noise((_e220 * metal::mk2(0.004f, 0.022f)) + (drift_2 * 0.003f), noise_tex, repeat_samp);
    }
    metal::float2 _e229 = catspaw;
    bool _e243 = period_has(PERIOD_STRONG_WAVES, g);
    metal::float2 chop = (slopes_1 + ((glint_3 * _e229) * ((0.37f + (1.47f * _e228)) + (0.45f * _e62)))) * (_e243 ? 1.22f : 1.0f);
    metal::float3 n_37 = metal::normalize(metal::mk3(chop.x, 1.0f, chop.y));
    float _e252 = sat(metal::dot(n_37, v_39));
    metal::float3 r_18 = metal::reflect(-(v_39), n_37);
    metal::float4 _e257 = g.origin;
    metal::float3 _e267 = sky_from(_e257.xyz + s_9.p, metal::mk3(r_18.x, metal::max(0.018f, r_18.y), r_18.z), g, noise_tex, repeat_samp, twilight_map);
    metal::float4 _e270 = g.sun;
    metal::float3 light_10 = _e270.xyz;
    bool _e275 = at_night(g);
    if (_e275) {
        metal::float4 _e280 = g.size;
        metal::float2 uv_32 = metal::clamp((s_9.clip.xy / _e280.xy) + ((chop * 0.065f) * steady), metal::mk2(0.002f), metal::mk2(0.998f));
        float shimmer = (glint_3 * metal::pow(_e228, 4.0f)) * (0.3f + _e62);
        metal::float3 _e298 = moon_water(r_18, _e252, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sea_1 = _e298 + (metal::mk3(0.004f, 0.006f, 0.009f) * shimmer);
        metal::float3 _e306 = fog(sea_1, s_9.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e307 = tonemap(_e306);
        metal::float3 surface_2 = _e307.xyz;
        float _e312 = g.atmosphere.w;
        if (_e312 <= 0.0f) {
            return sea_fsOutput { metal::mk4(surface_2, 1.0f) };
        }
        metal::float4 _e320 = reflected.sample(repeat_samp, uv_32, metal::level(0.0f));
        metal::float3 mirror = _e320.xyz;
        float highlights = metal::smoothstep(0.026f, 0.31f, metal::max(mirror.x, metal::max(mirror.y, mirror.z)));
        float _e333 = g.atmosphere.w;
        float _e347 = water_reflection_visibility(s_9.p, g);
        float f_10 = (_e333 * ((0.088f + (0.22f * metal::pow(1.0f - _e252, 3.0f))) + (0.29f * highlights))) * _e347;
        return sea_fsOutput { metal::mk4(surface_2 + ((mirror * metal::mk3(0.66f, 0.75f, 0.82f)) * f_10), 1.0f) };
    }
    depth = s_9.paint.x;
    bool _e362 = period_has(PERIOD_COAST_SPRAY, g);
    float _e363 = depth;
    if ((_e362 && (_e363 < 26.0f)) && (dist_17 < 1960.0f)) {
        float _e370 = bed(xz_9, height_tex);
        float _e372 = depth;
        depth = metal::mix(-(_e370), _e372, metal::smoothstep(950.0f, 1960.0f, dist_17));
    }
    float _e379 = depth;
    float shallows = 1.0f - metal::smoothstep(2.0f, 17.0f, _e379);
    float _e387 = depth;
    if (_e387 < 17.0f) {
        float _e396 = noise((xz_9 * 0.088f) + metal::mk2(0.5f * _e62), noise_tex, repeat_samp);
        kelp = _e396;
        metal::float2 _e398 = rotate(xz_9, 0.48f);
        float _e408 = noise((_e398 * metal::mk2(0.45f, 1.6f)) + metal::mk2(0.1f * drift_2.y), noise_tex, repeat_samp);
        sand = _e408;
    }
    float _e274 = 0.0f;
    if ((((period_has(PERIOD_COAST_SPRAY, g) || ((1.0f - metal::smoothstep(0.88f, 4.33f, depth)) > 0.0f)) || ((shallows * metal::smoothstep(0.54f, 0.92f, sand)) > 0.0f)) || ((metal::smoothstep(0.88f, 1.55f, s_9.local[2] + (0.136f * _e62)) > 0.0f) && ((1.0f - metal::smoothstep(56.0f, 206.0f, dist_17)) > 0.0f)))) {
        _e274 = fbm(w_4 * 0.52f, noise_tex, repeat_samp);
    }
    float _e419 = kelp;
    float _e420 = sand;
    bottom = metal::mix(metal::mk3(0.014f, 0.114f, 0.105f), metal::mk3(0.105f, 0.368f, 0.34f), metal::smoothstep(0.09f, 0.86f, _e419 + (0.24f * _e420)));
    float _e430 = g.optics.x;
    float _e433 = depth;
    float _e440 = depth;
    if ((((_e430 > 0.5f) && (_e433 < 6.0f)) && (dist_17 < 360.0f)) && (_e440 > 0.05f)) {
        float _e445 = depth;
        metal::float3 floor_1 = metal::mk3(xz_9.x, -(_e445), xz_9.y);
        bool _e451 = no_direct_sun(g);
        if (!(_e451)) {
            float _e453 = detail_sun(floor_1, dist_17, g, nativeScene);
            reef = _e453;
        }
        float _e456 = reef;
        metal::float3 _e458 = bottom;
        bottom = _e458 * metal::mix(0.32f, 1.0f, _e456);
        if (metal::all(metal::abs(xz_9 - metal::mk2(3690.0f, 21584.0f)) < metal::mk2(44.0f, 65.0f))) {
            metal::float3 rayIn = metal::refract(-(v_39), n_37, 0.751f);
            metal::float4 _e475 = g.origin;
            float _e479 = depth;
            Bounce _e487 = reefHit(_e475.xyz + s_9.p, rayIn, (_e479 / metal::max(0.42f, -(rayIn.y))) + 0.24f, g, nativeScene, surfaceColors, _buffer_sizes);
            metal::float3 waterTint = metal::exp(metal::mk3(-0.48f, -0.18f, -0.13f) * _e487.d);
            metal::float3 _e495 = bottom;
            bottom = metal::mix(_e495, _e487.rgb * waterTint, _e487.weight * (1.0f - metal::smoothstep(165.0f, 360.0f, dist_17)));
        }
    }
    float _e510 = noise(xz_9 * 0.003f, noise_tex, repeat_samp);
    float shelf_2 = metal::smoothstep(0.29f, 0.83f, _e510 + (0.17f * (_e62 - 0.5f)));
    metal::float3 basin = metal::mix(metal::mk3(0.004f, 0.035f, 0.048f), metal::mk3(0.011f, 0.062f, 0.066f), shelf_2);
    metal::float3 _e526 = bottom;
    metal::float3 absorb = metal::mix(basin, _e526 * metal::mk3(0.87f, 0.77f, 0.63f), shallows);
    float fres = 0.022f + (0.955f * metal::pow(1.0f - _e252, 4.35f));
    float crest_1 = metal::mix(metal::smoothstep(-0.22f, 0.92f, s_9.local[2]), 0.097f + ((0.336f * swellSq) / (swellSq + 0.4f)), aerial);
    bool _e554 = no_direct_sun(g);
    float _e562 = sat(metal::dot(v_39, -(light_10)));
    metal::float3 scattering = (metal::mk3(0.005f, 0.087f, 0.066f) * crest_1) * (0.38f + (_e554 ? 0.0f : _e562));
    if (!(_e554)) {
        float _e572 = flight_sun(s_9.p, g, shadow_tex, shadow_sampler);
        vis_1 = _e572 * (1.0f - (0.97f * s_9.occlusion.x));
        float _e583 = g.optics.x;
        if (_e583 > 0.5f) {
            metal::float4 _e588 = g.origin;
            float _e592 = town_sun(_e588.xyz + s_9.p, dist_17, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e593 = vis_1;
            vis_1 = _e593 * _e592;
        } else {
            float _e596 = district_shadow(s_9.p, g, shadow_sampler, district_depth);
            float _e597 = vis_1;
            vis_1 = _e597 * _e596;
        }
        metal::float4 _e601 = g.origin;
        metal::float3 water_world = _e601.xyz + s_9.p;
        float _e605 = depth;
        if (_e605 < 24.0f) {
            float _e608 = detail_sun(water_world, dist_17, g, nativeScene);
            float _e609 = crown_sun(water_world, dist_17, g, shadow_sampler, leafDepth);
            float _e611 = vis_1;
            vis_1 = _e611 * (_e608 * _e609);
        }
    }
    float _e613 = vis_1;
    float direct_3 = _e613 * s_9.occlusion.y;
    float _e618 = water_light(direct_3);
    bool _e620 = period_has(PERIOD_LIT_WATER, g);
    float exposure_5 = _e554 ? 1.0f : (_e620 ? _e618 : 1.0f);
    float swellTone = metal::mix(_e62, 0.5f, 0.55f * aerial);
    body = ((absorb * (0.54f + (0.48f * swellTone))) + (scattering * 0.74f)) * metal::mix(metal::mk3(0.135f, 0.176f, 0.24f), metal::mk3(1.0f), direct_3);
    whitecap = metal::mk3(0.784f, 0.895f, 0.859f) * metal::mix(0.23f, 1.0f, direct_3);
    specular = fres;
    bool _e661 = period_has(PERIOD_LIT_WATER, g);
    if (_e661) {
        metal::float3 deep = metal::mix(metal::mk3(0.016f, 0.011f, 0.031f), metal::mk3(0.037f, 0.021f, 0.045f), shelf_2);
        float _e679 = kelp;
        float _e682 = sand;
        metal::float3 sandGlow = metal::mix(metal::mk3(0.041f, 0.023f, 0.049f), metal::mk3(0.113f, 0.064f, 0.078f), (_e679 * 0.72f) + (_e682 * 0.28f));
        metal::float3 through_2 = metal::mk3(0.047f, 0.016f, 0.025f) * metal::mix(metal::smoothstep(0.26f, 1.95f, s_9.local[2]), 0.093f * swellSq, aerial);
        body = ((metal::mix(deep, sandGlow, shallows) * (0.76f + (0.43f * swellTone))) + through_2) * metal::mix(0.34f, 1.0f, direct_3);
        whitecap = metal::mix(metal::mk3(0.05f, 0.034f, 0.076f), metal::mk3(0.63f, 0.43f, 0.5f), direct_3);
        specular = 0.104f + (0.855f * metal::pow(1.0f - _e252, 3.6f));
        mirrorTint = metal::mk3(0.92f, 0.83f, 0.89f);
    }
    metal::float3 _e732 = body;
    float _e739 = specular;
    c_2 = metal::mix(_e732, (_e267 * (0.36f + (0.177f * swellTone))) * exposure_5, _e739);
    metal::float4 _e746 = g.size;
    metal::float2 uv_33 = s_9.clip.xy / _e746.xy;
    float _e753 = g.vp[0].x;
    float _e758 = g.vp[2].x;
    float _e765 = g.vp[0].y;
    float _e770 = g.vp[2].y;
    metal::float2 warp_1 = metal::mk2(metal::dot(chop, metal::mk2(_e753, _e758)), metal::dot(chop, metal::mk2(_e765, _e770)));
    metal::float2 lookup = metal::clamp((uv_33 + ((warp_1 * metal::mk2(0.079f, 0.134f)) * steady)) + metal::mk2(0.0f, (s_9.local[2] * 0.009f) * (1.0f - aerial)), metal::mk2(0.002f), metal::mk2(0.998f));
    float _e799 = sat(metal::dot(r_18, light_10));
    float shine = _e554 ? 0.0f : _e799;
    float _e807 = g.atmosphere.w;
    if (_e807 > 0.0f) {
        metal::float4 mirror_1 = reflected.sample(repeat_samp, lookup, metal::level(0.0f));
        metal::float4 mixed = mirror_1;
        if (glint_3 > 0.0f) {
            metal::float2 smudge = metal::mk2(0.0005f, 0.0018f + (0.0017f * _e62));
            metal::float4 _e824 = reflected.sample(repeat_samp, lookup + smudge, metal::level(0.0f));
            metal::float4 _e829 = reflected.sample(repeat_samp, lookup - smudge, metal::level(0.0f));
            metal::float4 blur_3 = 0.5f * (_e824 + _e829);
            mixed = metal::mix(mirror_1, blur_3, 0.61f * glint_3);
        }
        reflection = mixed.xyz;
        float _e840 = g.atmosphere.w;
        float _e842 = sat(mixed.w);
        blocked = _e840 * _e842;
    }
    float sunpath = (glint_3 * (0.12f + (0.88f * _e228))) * (0.38f + (0.62f * _e62));
    metal::float3 _e854 = sunColor(g);
    float _e856 = blocked;
    float _e863 = vis_1;
    bool _e866 = period_has(PERIOD_LIT_WATER, g);
    if (shine > 0.0f) {
        metal::float3 _e890 = c_2;
        c_2 = _e890 + ((((_e854 * direct_3) * (1.0f - _e856)) * (_e866 ? metal::smoothstep(0.04f, 0.46f, _e863) : 1.0f)) * (((((metal::pow(shine, 41.0f) * 0.22f) * sunpath) + (metal::pow(shine, 210.0f) * 0.63f)) + (metal::pow(shine, 950.0f) * 4.78f)) + (metal::pow(shine, 5500.0f) * 14.0f)));
    }
    float _e892 = depth;
    float _e898 = g.eye.w;
    float _e902 = kelp;
    float phase_6 = (((_e892 * 0.57f) + (_e898 * 0.315f)) + (_e902 * 0.44f)) + (0.74f * _e62);
    float front_1 = metal::fract(phase_6);
    float _e912 = depth;
    if (_e912 < 4.33f) {
        float _e920 = noise((xz_9 + (drift_2 * 0.46f)) * 0.62f, noise_tex, repeat_samp);
        lace = _e920;
    }
    float _e925 = lace;
    float foamline = 1.0f - metal::smoothstep(0.045f, 0.165f, metal::abs((front_1 - 0.58f) + (0.134f * (_e925 - 0.5f))));
    float sheet = metal::smoothstep(0.12f, 0.49f, front_1) * (1.0f - metal::smoothstep(0.52f, 0.76f, front_1));
    float _e946 = depth;
    float _e956 = lace;
    float surf = (1.0f - metal::smoothstep(0.88f, 4.33f, _e946)) * ((0.065f + (foamline * 0.89f)) + ((sheet * 0.54f) * _e956));
    float _e962 = sand;
    float swash = ((shallows * metal::smoothstep(0.54f, 0.92f, _e962)) * metal::smoothstep(0.21f, 0.62f, _e274)) * 0.22f;
    float breaking_1 = (metal::smoothstep(0.88f, 1.55f, s_9.local[2] + (0.136f * _e62)) * metal::smoothstep(0.54f, 0.85f, _e274)) * 0.62f;
    float _e999 = sat(swash + (((surf + (breaking_1 * (1.0f - metal::smoothstep(56.0f, 206.0f, dist_17)))) * metal::smoothstep(0.26f, 0.66f, _e274)) * 1.23f));
    foam = _e999;
    bool _e1002 = period_has(PERIOD_COAST_SPRAY, g);
    if (_e1002) {
        foam = ((metal::smoothstep(1.28f, 2.25f, s_9.local[2] + (0.17f * _e62)) * metal::smoothstep(0.38f, 0.79f, _e274)) * 0.55f) * (1.0f - metal::smoothstep(150.0f, 620.0f, dist_17));
        float _e1023 = depth;
        if ((_e1023 < 7.6f) && (dist_17 < 1960.0f)) {
            float _e1029 = foam;
            float _e1030 = depth;
            float _e1032 = shore_wash(xz_9, _e1030, dist_17, 0.0f, _e274, g, noise_tex, repeat_samp);
            foam = metal::max(_e1029, _e1032);
        }
    }
    metal::float3 _e1034 = c_2;
    metal::float3 _e1035 = whitecap;
    float _e1036 = foam;
    c_2 = metal::mix(_e1034, _e1035, _e1036);
    float _e1043 = g.optics.x;
    if ((_e1043 > 0.5f) && (dist_17 < 3900.0f)) {
        metal::float2 slopeRT = metal::mix((delta_5 * 0.44f) + (chop * 0.16f), chop, metal::smoothstep(62.0f, 240.0f, dist_17));
        metal::float3 rayRT = metal::reflect(-(v_39), metal::normalize(metal::mk3(slopeRT.x, 1.0f, slopeRT.y)));
        metal::float4 _e1067 = g.origin;
        Bounce _e1079 = scene_ray((_e1067.xyz + s_9.p) + metal::mk3(0.0f, 0.035f, 0.0f), rayRT, dist_17 * 0.001f, dist_17, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        coverage = _e1079.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_17));
        if (coverage > 0.0f) {
            float _e1093 = sat(metal::dot(v_39, metal::normalize(metal::mk3(slopeRT.x, 1.0f, slopeRT.y))));
            float spec_2 = 0.042f + (0.91f * metal::pow(1.0f - _e1093, 3.8f));
            metal::float3 _e1102 = body;
            metal::float3 _e1109 = mirrorTint;
            bool _e1111 = period_has(PERIOD_LIT_WATER, g);
            float _e1114 = specular;
            bool _e1116 = period_has(PERIOD_LIT_WATER, g);
            metal::float3 bounce_1 = metal::mix(_e1102, (_e1079.rgb * exposure_5) * (_e1111 ? _e1109 : metal::mk3(0.77f, 0.88f, 0.94f)), _e1116 ? _e1114 : spec_2);
            metal::float3 _e1119 = c_2;
            metal::float3 _e1120 = whitecap;
            float _e1121 = foam;
            float _e1123 = coverage;
            c_2 = metal::mix(_e1119, metal::mix(bounce_1, _e1120, _e1121), _e1123);
        }
    }
    metal::float3 _e1125 = c_2;
    metal::float3 _e1127 = fog(_e1125, s_9.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e1128 = tonemap(_e1127);
    value = _e1128.xyz;
    float off_1 = metal::length(ray_15.xz);
    bool _e1133 = afterglow(g);
    if (_e1133 && (off_1 > 23500.0f)) {
        metal::float3 rd_13 = -(v_39);
        float _e1141 = g.atmosphere.x;
        float _e1147 = g.climate.x;
        if ((_e1141 <= 0.0f) && (_e1147 == 0.0f)) {
            metal::float4 _e1153 = g.origin;
            metal::float4 _e1157 = g.eye;
            metal::float3 eye_11 = _e1153.xyz + _e1157.xyz;
            float veil_1 = (1.0f - metal::smoothstep(0.0f, 0.046f, metal::abs(rd_13.y))) * metal::exp(-(metal::max(0.0f, eye_11.y)) * 0.00144f);
            metal::float3 _e1175 = twilight_distance(rd_13, eye_11, g, noise_tex, repeat_samp, twilight_map);
            metal::float3 _e1176 = marine_scatter(rd_13, g);
            metal::float3 far_3 = metal::mix(_e1175, _e1176, 0.24f * veil_1);
            metal::float3 _e1180 = value;
            metal::float4 _e1181 = tonemap(far_3);
            value = metal::mix(_e1180, _e1181.xyz, metal::smoothstep(23500.0f, 34500.0f, off_1));
        }
    }
    float _e1199 = g.optics.x;
    float baseReflect = (_e1199 > 0.5f) ? metal::mix(0.062f, 0.19f, metal::smoothstep(0.18f, 0.84f, 1.0f - _e252)) : 0.163f;
    float _e1203 = coverage;
    float _e1207 = water_reflection_visibility(s_9.p, g);
    float _e1212 = g.atmosphere.w;
    float _e1217 = foam;
    float _e1226 = blocked;
    float _e1233 = sat(((baseReflect + (0.72f * fres)) * (1.0f - _e1217)) * (1.0f - ((0.75f * metal::smoothstep(0.967f, 0.999f, shine)) * (1.0f - _e1226))));
    float factor = (((1.0f - _e1203) * _e1207) * _e1212) * _e1233;
    metal::float3 _e1235 = value;
    metal::float3 _e1236 = reflection;
    metal::float3 _e1237 = mirrorTint;
    return sea_fsOutput { metal::mk4(metal::mix(_e1235, (_e1236 * _e1237) * metal::sqrt(exposure_5), factor), 1.0f) };
}
metal::float4 lake(Surface s_22, metal::float3 p_72, float dist_16, float footprint_1, float light_5, float vis_3, const Globals& g, metal::texture2d<float, metal::access::sample> noise_tex, metal::sampler repeat_samp, metal::texture2d<float, metal::access::sample> height_tex, metal::texture2d<float, metal::access::sample> twilight_map, metal::texture2d<float, metal::access::sample> sky_volume, const type_15& vehicleColors, int nativeVehicle, int nativeScene, const type_15& surfaceColors, int nativeRelief, metal::texture2d<float, metal::access::sample> ridge_mask, const _mslBufferSizes& _buffer_sizes) {
bool _e90 = false; float foam_1 = 0.0f; metal::float3 froth_color = metal::mk3(0.62f, 0.75f, 0.76f); metal::float3 surface = metal::mk3(0.0f);
    if (s_22.part == 7.0f) {
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::mk4(0.106f, 0.069f, 0.043f, 0.026f), metal::mk4(0.198f, 0.276f, 0.236f, 0.406f), metal::mk4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mk4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mk2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = _e315;
        if (_e266 > 0.0f) {
            _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        }
        float stream = metal::mix(_e315, _e320, weight_1);
        metal::float2 _e335 = metal::mk2(0.0f);
        metal::float2 _e353 = metal::mk2(0.0f);
        if ((1.0f - metal::smoothstep(95.0f, 675.0f, dist_16)) > 0.0f) {
            float _e329 = g.eye.w;
            _e335 = gradient((p_72.xz + (metal::mk2(-0.31f, 0.24f) * _e329)) / metal::mk2(298.0f), noise_tex, repeat_samp);
            metal::float2 _e340 = rotate(p_72.xz, 1.6f);
            float _e347 = g.eye.w;
            _e353 = gradient((_e340 + (metal::mk2(0.27f, -0.11f) * _e347)) / metal::mk2(95.0f), noise_tex, repeat_samp);
        }
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mk3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mk3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mk3(0.33f, 0.155f, 0.147f), metal::mk3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mk3(0.172f, 0.157f, 0.118f), metal::mk3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mk3(0.009f, 0.033f, 0.046f), metal::mk3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::mk3(1.0f), metal::mk3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mk3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::mk2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = float(0.0f);
        float _e531 = float(0.0f);
        if (rapid > 0.0f) {
            _e524 = noise((p_72.xz - advect) * metal::mk2(0.31f, 0.135f), noise_tex, repeat_samp);
            _e531 = noise((p_72.xz - next) * metal::mk2(0.31f, 0.135f), noise_tex, repeat_samp);
        }
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = float(0.0f);
        if (rapid > 0.0f) {
            _e547 = noise((p_72.xz * 0.54f) + metal::mk2(_e263.x), noise_tex, repeat_samp);
        }
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mk3(0.5f, 0.36f, 0.51f);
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
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mk2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mk2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mk2(1.04f, 0.41f));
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
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mk2(3276.0f, -4989.0f) : (east_1 ? metal::mk2(9048.0f, -4722.0f) : (upper_2 ? metal::mk2(5071.0f, -7345.0f) : metal::mk2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mk2(0.9f, 0.436f) : (east_1 ? metal::mk2(0.841f, 0.541f) : (upper_2 ? metal::mk2(0.982f, 0.189f) : metal::mk2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::mk3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::mk2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::mk2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::mk2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mk3(0.037f, 0.144f, 0.165f), metal::mk3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mk3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::mk2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mk3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mk3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022; }
 return metal::mk4(0.0f); }
}

template<class T> static T cp(){T t;memset(&t,0,sizeof t);return t;}
static float R(float a,float b){return a+(b-a)*float(rand())/float(RAND_MAX);}
template<class V> static V pick(std::initializer_list<V> l){return l.begin()[rand()%l.size()];}
int main(int c,char**v){ long N=atol(v[1]); srand(228); int mode=atoi(v[2]);
 const char*bn[]={"<=150","150-206","206-760","760-3900","3900-8400",">=8400"};
 long n[6]={},ta[6]={},tb[6]={},ra[6]={},rb[6]={},bad=0,logbad=0,cover=0,sa=0,sb=0,foamy=0; double worst=0;
 for(long i=0;i<N;i++){ A::Globals g=cp<A::Globals>(); g.optics.x=pick({1.f,1.f,1.f,0.f}); g.atmosphere.w=pick({1.f,.6f,0.f}); g.size={2000,1400,0,0}; g.eye={0,R(5,900),0,R(0,500)}; g.origin={R(-9000,9000),0,R(-9000,9000),0};
  float e=R(.05,.9),az=R(0,6.283); g.sun={cosf(e)*cosf(az),sinf(e),cosf(e)*sinf(az),pick({0.24f,1.f})}; g.vp[0]={.7f,.1f,0,0};g.vp[2]={.2f,.8f,0,0}; g.canopy_origin.z=pick({0.f,1.f});
  float d=pick({R(6,150),R(150,206),R(206,760),R(760,3900),R(3900,8400),R(8400,40000),150.f,160.f,206.f,8400.f}); g.eye.y=std::min(g.eye.y,d*.8f); if(mode==1||mode==2){d=R(280,3900);g.eye.y=std::min(R(248,312),d*.95f);g.optics.x=1;g.atmosphere.w=1;} float a=R(0,6.283),h=sqrtf(d*d-g.eye.y*g.eye.y);
  A::sea_fsInput q=cp<A::sea_fsInput>(); q.p={h*cosf(a),R(-1,1),h*sinf(a)}; q.n={R(-.3,.3),1,R(-.3,.3)}; q.paint.x=pick({R(-1,5),R(0,17),R(17,300),0.88f,4.33f,17.f}); if(mode==1)q.paint.x=R(17,80); if(mode==2)q.paint.x=R(0,17); q.local={q.p.x+g.origin.x,q.p.z+g.origin.z,R(-2,3)}; q.occlusion={pick({0.f,R(0,1)}),R(.4,1)};
  for(float&x:ch.sun)x=pick({0.f,1.f,R(0,1)}); ch.air=pick({2e4f,R(1,600)}); ch.city=pick({2e4f,2e4f,R(.2,1100)}); ch.land=pick({2e4f,2e4f,R(6,9000)});
  metal::texture2d<float,0> t,m; m.kind=mode==3?2:mode==4?3:1; metal::depth2d<float,0> z; metal::sampler s; A::type_15 ta15={},tb15={}; A::_mslBufferSizes bs={};
  metal::float4 clip={R(0,2000),R(0,1400),.5f,1};
  auto run=[&](auto f,auto gg,auto in,auto bz,long&T,long&Q,char*L,int&LN,long&S){metal::taps=metal::refl=shades=0;ln=0;auto o=f(in,clip,gg,t,s,t,t,z,s,t,z,ta15,0,0,ta15,0,t,ta15,z,m,bz);T=metal::taps;Q=metal::refl;S=shades;LN=ln;memcpy(L,lg,ln);return o.member_25;};
  B::Globals gb; memcpy(&gb,&g,sizeof g); B::sea_fsInput qb; memcpy(&qb,&q,sizeof q); B::_mslBufferSizes bb={};
  long T1,T2,Q1,Q2,S1,S2; static char L1[4096],L2[4096]; int l1,l2;
  auto x=run(A::sea_fs,g,q,bs,T1,Q1,L1,l1,S1); auto y=run(B::sea_fs,gb,qb,bb,T2,Q2,L2,l2,S2);
  if(!(x.x==x.x)){if(mode==4&&y.x==y.x)bad++;continue;} int k=d<=150?0:d<206?1:d<760?2:d<3900?3:d<8400?4:5; n[k]++;ta[k]+=T1;tb[k]+=T2;ra[k]+=Q1;rb[k]+=Q2;sa+=S1;sb+=S2; cover+=S1>0;
  if(memcmp(&x,&y,16)){bad++; for(int j=0;j<3;j++)worst=std::max(worst,(double)fabsf(x[j]-y[j]));} if(l1!=l2||memcmp(L1,L2,l1))logbad++;
 }
 long lb=0,ln_=0,lt[2][2]={},lc[2]={}; double lw=0;
 for(long i=0;i<N;i++){ A::Globals g=cp<A::Globals>(); g.eye={0,R(5,900),0,R(0,500)}; g.sun={.5f,.5f,.7071f,pick({.24f,1.f})}; A::Surface s=cp<A::Surface>(); float d=pick({R(5,95),R(95,675),R(675,5000),675.f,95.f}); float a=R(0,6.283); s.p={d*.8f*cosf(a),g.eye.y-.6f*d,d*.8f*sinf(a)}; s.n={0,1,0}; s.part=7;
  bool still=rand()&1; s.paint={still?0.f:R(0,1.1),pick({0.f,R(0,3)}),R(-3,3),pick({0.f,R(0,2)})}; metal::float3 p={s.p.x+R(-9000,9000),s.p.y,s.p.z+R(-9000,9000)}; if(mode==3){if(rand()&1)p.x=-0.0f;if(rand()&1)p.z=-0.0f;} float fp=R(.01,6),li=R(.4,1),vi=pick({0.f,1.f,R(0,1)});
  metal::texture2d<float,0> t; metal::sampler sm; A::type_15 b15={}; A::_mslBufferSizes bs={}; B::Globals gb;memcpy(&gb,&g,sizeof g);B::Surface sb_;memcpy(&sb_,&s,sizeof s);B::_mslBufferSizes bb={};
  metal::taps=0; auto x=A::lake(s,p,d,fp,li,vi,g,t,sm,t,t,t,b15,0,0,b15,0,t,bs); long T1=metal::taps; metal::taps=0; auto y=B::lake(sb_,p,d,fp,li,vi,gb,t,sm,t,t,t,b15,0,0,b15,0,t,bb); long T2=metal::taps;
  if(!(x.x==x.x)) continue; ln_++; if(memcmp(&x,&y,16)){lb++;for(int j=0;j<3;j++)lw=std::max(lw,(double)fabsf(x[j]-y[j]));} if(s.paint.w<=.5f){int k=d>=675;lc[k]++;lt[k][0]+=T1;lt[k][1]+=T2;} }
 printf("{\"sea\":{\"mismatch\":%ld,\"max_abs\":%.3g,\"query_log_mismatch\":%ld,\"building_shades\":[%ld,%ld],\"bands\":{",bad,worst,logbad,sa,sb);
 for(int k=0;k<6;k++)printf("%s\"%s\":{\"n\":%ld,\"noise_taps\":[%.2f,%.2f],\"mirror_taps\":[%.2f,%.2f]}",k?",":"",bn[k],n[k],ta[k]/(double)n[k],tb[k]/(double)n[k],ra[k]/(double)n[k],rb[k]/(double)n[k]);
 printf("}},\"lake\":{\"n\":%ld,\"mismatch\":%ld,\"max_abs\":%.3g,\"near_taps\":[%.2f,%.2f],\"far_taps\":[%.2f,%.2f]}}\n",ln_,lb,lw,lt[0][0]/(double)lc[0],lt[0][1]/(double)lc[0],lt[1][0]/(double)lc[1],lt[1][1]/(double)lc[1]);}
