#include "../cpu/shim.h"
namespace metal{inline void discard_fragment(){} inline float asin(float x){return ::asinf(x);} template<class T,int n=N_<T>::n> inline float distance(T a,T b){return length(a-b);} template<class T,int n=N_<T>::n> inline T refract(T i,T m,float e){return i;} inline float2 dfdx(float2 v){return v;} inline float2 fwidth(float2 v){return v;} inline float fwidth(float v){return v;} inline float mkuint(float v){return v;} }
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
struct type_17 {
    metal::float2 inner[6];
};
struct type_18 {
    metal::float2 inner[9];
};
struct LeafDepth {
    metal::float4 position;
    metal::float2 uv;
};
struct MistPixel {
    metal::float4 color;
    float z;
};
struct Eddy {
    metal::float4 pos;
    metal::float2 uv;
    metal::float2 gain;
};
struct TrailIn {
    metal::float4 anchor;
    metal::float4 track;
    metal::float4 flow;
};
struct Survey {
    metal::float3 p;
    metal::int4 type_normal;
    float u;
    char _pad3[4];
    metal::int2 vw;
    float info;
};
struct type_20 {
    uint inner[10];
};
struct Particle {
    metal::float4 pos;
    metal::float2 uv;
    char _pad2[8];
    metal::float4 tint;
    metal::float2 brush;
};
struct Flame {
    metal::float4 clip;
    metal::float3 q;
    metal::packed_float3 eye;
    float side;
};
struct Crest {
    metal::float4 pos;
    metal::float3 st;
    metal::float2 amp;
};
struct type_22 {
    metal::uint4 inner[4];
};
struct type_23 {
    metal::uint4 inner[3];
};
struct Facade {
    metal::float3 p;
    metal::int4 normal_material;
    float u;
    char _pad3[4];
    metal::int2 vw;
};
const float PI = 3.1415927f;
const uint PERIOD_PURPLE_SKY = 1u;
const uint PERIOD_LIT_WATER = 2u;
const uint PERIOD_COAST_SPRAY = 4u;
const uint PERIOD_SUNSET_RIDGES = 8u;
const uint PERIOD_STRONG_WAVES = 16u;
const metal::float3 MOON = metal::mkfloat3(-0.48f, 0.6f, -0.64f);
const metal::float3 NIGHT_CLOUD = metal::mkfloat3(0.005f, 0.011f, 0.031f);
const metal::float3 CITY_UPLIGHT = metal::mkfloat3(0.145f, 0.078f, 0.012f);
const float TW_HIGH_ALT = 8500.0f;
const float TW_MID_ALT = 3000.0f;
const float EARTH_RADIUS = 6371000.0f;
const float LOW = 1660.0f;
const float HIGH = 3760.0f;
const float SNOW_BASE = 1600.0f;
const float SNOW_BAND = 160.0f;
const float SNOW_MARGIN = 100.0f;
const float SNOW_START = 1340.0f;
const metal::float3 mint = metal::mkfloat3(0.055f, 1.0f, 0.57f);
const metal::float3 cyan = metal::mkfloat3(0.108f, 0.736f, 1.0f);
const metal::float3 amber = metal::mkfloat3(1.0f, 0.452f, 0.037f);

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
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::mkfloat4(1.0f) + (0.44f * s_23));
    return metal::mkfloat3(metal::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - metal::mkfloat4(0.5f)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
}

metal::float3 swell(
    metal::float2 xz,
    float t_2
) {
    float u_3 = metal::dot(xz, metal::mkfloat2(0.009f, -0.018f)) + (0.114f * t_2);
    float v_21 = metal::dot(xz, metal::mkfloat2(0.029f, 0.013f)) - (0.193f * t_2);
    metal::float2 p_67 = xz + metal::mkfloat2((7.2f * metal::sin(u_3)) + (2.3f * metal::cos(v_21)), (4.8f * metal::sin(v_21)) - (5.3f * metal::cos(u_3)));
    metal::float3 _e52 = packet(p_67, t_2, metal::mkfloat4(0.382f, 0.222f, 0.153f, 0.091f), metal::mkfloat4(0.07f, 0.098f, 0.137f, 0.178f), metal::mkfloat4(0.032f, 0.027f, -0.024f, 0.115f), metal::mkfloat4(0.0f, 1.36f, 3.41f, 5.235f));
    metal::float3 _e73 = packet(p_67, t_2, metal::mkfloat4(0.041f, 0.037f, 0.026f, 0.018f), metal::mkfloat4(-0.066f, 0.24f, 0.169f, 0.045f), metal::mkfloat4(0.132f, 0.042f, -0.133f, 0.203f), metal::mkfloat4(4.68f, 1.1f, 2.65f, 3.92f));
    metal::float3 h = _e52 + _e73;
    float a_9 = ((7.2f * h.y) * metal::cos(u_3)) + ((5.3f * h.z) * metal::sin(u_3));
    float b_2 = ((4.8f * h.z) * metal::cos(v_21)) - ((2.3f * h.y) * metal::sin(v_21));
    return metal::mkfloat3(h.x, (h.y + (0.009f * a_9)) + (0.029f * b_2), (h.z - (0.018f * a_9)) + (0.013f * b_2)) * 2.2432432f;
}

metal::float2 rotate(
    metal::float2 v_11,
    float a_4
) {
    return metal::mkfloat2((metal::cos(a_4) * v_11.x) - (metal::sin(a_4) * v_11.y), (metal::sin(a_4) * v_11.x) + (metal::cos(a_4) * v_11.y));
}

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
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::mkfloat2(3.0f) - (2.0f * v_22)))) + metal::mkfloat2(0.5f)) / metal::mkfloat2(256.0f), metal::level(0.0f));
    return _e20.x;
}

float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::mkfloat3(3.0f) - (2.0f * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::mkfloat2(37.0f, 17.0f) * i_18.z)) + a_10.xy) + metal::mkfloat2(0.5f);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::mkfloat2(256.0f), metal::level(0.0f));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
}

float hash(
    float n
) {
    return metal::fract(metal::sin((n * 87.229f) + 0.387f) * 18436.67f);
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
    metal::float2x2 r_8 = metal::mkfloat2x2(metal::mkfloat2(1.58f, 1.29f), metal::mkfloat2(-1.29f, 1.58f));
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
            u = (r_8 * _e24) + metal::mkfloat2(1.43f);
            float _e30 = k_1;
            k_1 = _e30 * 0.5f;
        }
#define LOOP_IS_BOUNDED {}
        LOOP_IS_BOUNDED
    }
    float _e35 = s_19;
    return _e35;
}

float bed(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::mkuint2(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::mkfloat2(0.5f * edge), metal::mkfloat2(0.0f), metal::mkfloat2(edge - 0.001f));
    metal::int2 m = metal::cv<metal::int2>(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::mkuint2(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::mkuint2(m + metal::mkint2(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::mkuint2(m + metal::mkint2(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::mkuint2(m + metal::mkint2(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}

bool no_direct_sun(
    const Globals& g
) {
    return false;
}

float district_shadow(
    metal::float3 p_5,
    const Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> district_depth
) {
    bool _e1 = no_direct_sun(g);
    if (_e1) {
        return 1.0f;
    }
    float _e6 = g.optics.x;
    if (_e6 > 0.5f) {
        return 1.0f;
    }
    metal::float4x4 _e12 = g.district;
    metal::float4 v_24 = _e12 * metal::mkfloat4(p_5, 1.0f);
    metal::float2 uv_6 = (v_24.xy * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f);
    float edge_1 = metal::max(metal::abs(uv_6.x - 0.5f), metal::abs(uv_6.y - 0.5f));
    if (((edge_1 > 0.498f) || (v_24.z <= 0.0f)) || (v_24.z >= 1.0f)) {
        return 1.0f;
    }
    float visibility_1 = district_depth.sample_compare(shadow_sampler, uv_6, v_24.z - 0.00049f);
    return metal::mix(0.26f + (0.74f * visibility_1), 1.0f, metal::smoothstep(0.424f, 0.495f, edge_1));
}

metal::float4 tonemap(
    metal::float3 c_8
) {
    metal::float3 x_1 = metal::max(metal::mkfloat3(0.0f), c_8 * 1.02f);
    return metal::mkfloat4(metal::clamp((x_1 * ((2.51f * x_1) + metal::mkfloat3(0.03f))) / ((x_1 * ((2.43f * x_1) + metal::mkfloat3(0.59f))) + metal::mkfloat3(0.14f)), metal::mkfloat3(0.0f), metal::mkfloat3(1.0f)), 1.0f);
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

metal::float3 late_fill(
    const Globals& g
) {
    float _e9 = g.atmosphere.y;
    float _e13 = g.climate.x;
    float _e14 = sat(_e13);
    return metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.81f, 0.66f, 1.08f), _e9 * (1.0f - (0.4f * _e14)));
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

float city_halo(
    metal::float2 p_6
) {
    metal::float2 core = (p_6 - metal::mkfloat2(2250.0f, -2970.0f)) * metal::mkfloat2(0.0003f, 0.00023f);
    metal::float2 port = (p_6 - metal::mkfloat2(1010.0f, 6200.0f)) * metal::mkfloat2(0.00049f, 0.00034f);
    return metal::exp2(-(metal::dot(core, core))) + (0.46f * metal::exp2(-(metal::dot(port, port))));
}

metal::float3 sunColor(
    const Globals& g
) {
    bool _e0 = no_direct_sun(g);
    if (_e0) {
        return metal::mkfloat3(0.0f);
    }
    float _e14 = g.sun.w;
    bool _e20 = sunset(g);
    metal::float3 dry = _e20 ? metal::mkfloat3(1.08f, 0.465f, 0.216f) : metal::mix(metal::mkfloat3(1.0f, 0.592f, 0.303f), metal::mkfloat3(1.05f, 0.959f, 0.833f), _e14);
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
        return metal::mkfloat3(0.008f, 0.017f, 0.042f);
    }
    bool _e5 = sunset(g);
    if (_e5) {
        float _e17 = g.climate.x;
        float _e20 = sat(_e17 * 0.46f);
        return metal::mix(metal::mkfloat3(0.205f, 0.137f, 0.26f), metal::mkfloat3(0.168f, 0.142f, 0.191f), _e20);
    }
    float _e33 = g.sun.w;
    metal::float3 clear = metal::mix(metal::mkfloat3(0.49f, 0.339f, 0.241f), metal::mkfloat3(0.399f, 0.528f, 0.682f), _e33);
    float _e46 = g.sun.w;
    metal::float3 overcast = metal::mix(metal::mkfloat3(0.287f, 0.237f, 0.216f), metal::mkfloat3(0.336f, 0.407f, 0.462f), _e46);
    float _e51 = g.climate.x;
    float _e54 = sat(_e51 * 0.46f);
    return metal::mix(clear, overcast, _e54);
}

metal::float2 marine_drift(
    const Globals& g
) {
    metal::float4 _e2 = g.optics;
    return _e2.zw;
}

metal::float3 marine_scatter(
    metal::float3 rd,
    const Globals& g
) {
    metal::float4 _e3 = g.sun;
    float _e6 = sat(metal::dot(rd, _e3.xyz));
    float _e7 = sq(_e6);
    float _e8 = sq(_e7);
    bool _e9 = sunset(g);
    if (_e9) {
        float _e27 = g.climate.x;
        float _e30 = sat(_e27 * 0.5f);
        return metal::mkfloat3(0.081f, 0.11f, 0.176f) + (((metal::mkfloat3(0.235f, 0.101f, 0.044f) * _e8) * (0.32f + (0.68f * _e8))) * (1.0f - (0.8f * _e30)));
    }
    metal::float3 _e37 = horizon(g);
    metal::float3 _e43 = sunColor(g);
    return (_e37 * metal::mkfloat3(0.8f, 0.853f, 0.914f)) + ((_e43 * _e8) * (0.043f + (0.13f * _e8)));
}

metal::float3 twilight_sky(
    metal::float3 rd_1,
    const Globals& g
) {
    metal::float3 c_9 = {};
    float y_1 = metal::max(rd_1.y, 0.0f);
    metal::float4 _e7 = g.sun;
    float az = metal::dot(rd_1.xz, metal::normalize(_e7.xz));
    float _e11 = sat(az);
    float _e13 = sat(-(az));
    float _e17 = g.sun.y;
    float dep = metal::max(-(_e17), 0.0f);
    float _e24 = g.climate.x;
    float _e27 = sat(_e24 * 0.5f);
    float _e33 = g.origin.y;
    float _e37 = g.eye.y;
    float haze = _e27 * (1.0f - metal::smoothstep(2300.0f, 4200.0f, _e33 + _e37));
    metal::float3 zenith = metal::mix(metal::mkfloat3(0.065f, 0.095f, 0.183f), metal::mkfloat3(0.036f, 0.061f, 0.156f), metal::smoothstep(0.3f, 0.96f, y_1));
    c_9 = metal::mix(metal::mkfloat3(0.18f, 0.17f, 0.222f), zenith, 1.0f - metal::exp(-(y_1) * 4.3f));
    metal::float3 _e79 = c_9;
    c_9 = _e79 + ((((metal::mkfloat3(0.95f, 0.195f, 0.008f) * metal::exp(-(y_1) * 36.0f)) * _e11) * _e11) * _e11);
    float _e89 = sq((y_1 - 0.046f) * 18.0f);
    metal::float3 _e95 = c_9;
    c_9 = _e95 + (((metal::mkfloat3(0.44f, 0.148f, 0.01f) * metal::exp(-(_e89))) * _e11) * _e11);
    float _e105 = sq((y_1 - 0.145f) * 8.5f);
    metal::float3 _e115 = c_9;
    c_9 = _e115 + (((metal::mkfloat3(0.15f, 0.058f, 0.074f) * metal::exp(-(_e105))) * _e11) * (0.4f + (0.6f * _e11)));
    float _e125 = sq((y_1 - 0.29f) * 5.0f);
    metal::float3 _e134 = c_9;
    c_9 = _e134 + ((metal::mkfloat3(0.039f, 0.027f, 0.05f) * metal::exp(-(_e125))) * (0.35f + (0.65f * _e11)));
    float top = 0.016f + (0.95f * dep);
    float reach_1 = metal::smoothstep(0.05f, 0.85f, _e13);
    float shadow_1 = 1.0f - metal::smoothstep(top - 0.028f, top + 0.025f, y_1);
    metal::float3 _e150 = c_9;
    c_9 = metal::mix(_e150, metal::mkfloat3(0.055f, 0.134f, 0.215f), (shadow_1 * reach_1) * 0.94f);
    float _e168 = sq(((y_1 - top) - 0.062f) / 0.048f);
    metal::float3 _e173 = c_9;
    c_9 = _e173 + ((metal::mkfloat3(0.125f, 0.047f, 0.062f) * metal::exp(-(_e168))) * reach_1);
    metal::float3 _e175 = c_9;
    return metal::mix(_e175, metal::mkfloat3(0.148f, 0.122f, 0.19f), haze * 0.85f);
}

float tw_sun_reach(
    metal::float3 p_7,
    const Globals& g
) {
    float _e4 = g.sun.y;
    metal::float4 _e9 = g.sun;
    float dep_1 = -(_e4) - (metal::dot(p_7.xz, metal::normalize(_e9.xz)) / EARTH_RADIUS);
    return metal::smoothstep(-0.0046f, 0.0046f, metal::sqrt((2.0f * metal::max(p_7.y, 0.0f)) / EARTH_RADIUS) - dep_1);
}

float tw_footprint(
    float t_3,
    metal::float3 rd_2,
    const Globals& g
) {
    float _e7 = g.size.y;
    return ((t_3 * 1.1f) / metal::max(_e7, 240.0f)) / metal::max(metal::abs(rd_2.y), 0.06f);
}

metal::float3 tw_sheet(
    metal::float3 c_10,
    metal::float3 eye,
    metal::float3 rd_3,
    float limit,
    bool high,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float alt = high ? TW_HIGH_ALT : TW_MID_ALT;
    float t_6 = (alt - eye.y) / (((rd_3.y >= 0.0f) ? 1.0f : -1.0f) * metal::max(metal::abs(rd_3.y), 0.00001f));
    metal::float2 far_1 = high ? metal::mkfloat2(42000.0f, 88000.0f) : metal::mkfloat2(24000.0f, 52000.0f);
    if (((t_6 <= 0.0f) || (t_6 >= limit)) || (t_6 >= far_1.y)) {
        return c_10;
    }
    metal::float2 w_2 = eye.xz + (rd_3.xz * t_6);
    float _e40 = tw_footprint(t_6, rd_3, g);
    metal::float2 uv_7 = (w_2 / metal::mkfloat2(245760.0f)) + metal::mkfloat2(0.5f);
    if (metal::any(metal::abs(uv_7 - metal::mkfloat2(0.5f)) > metal::mkfloat2(0.499f))) {
        return c_10;
    }
    metal::float4 _e58 = twilight_map.sample(repeat_samp, uv_7, metal::level(0.0f));
    metal::float2 cover = _e58.xy;
    float amount = high ? cover.x : cover.y;
    if (amount < 0.002f) {
        return c_10;
    }
    metal::float2 _e66 = rotate(w_2, -0.47f);
    float _e71 = noise(_e66 * metal::mkfloat2(0.003f, 0.009f), noise_tex, repeat_samp);
    float _e74 = noise(w_2 * 0.0137f, noise_tex, repeat_samp);
    float dens = amount * metal::mix((0.52f + (0.65f * _e71)) + (0.3f * _e74), 1.0f, metal::smoothstep(48.0f, 260.0f, _e40));
    float alpha_2 = (dens * metal::smoothstep(0.0f, 60.0f, t_6)) * (1.0f - metal::smoothstep(far_1.x, far_1.y, t_6));
    if (alpha_2 < 0.002f) {
        return c_10;
    }
    float _e103 = tw_sun_reach(metal::mkfloat3(w_2.x, alt, w_2.y), g);
    float _e107 = g.climate.x;
    float _e110 = sat(_e107 * 0.5f);
    float lit_2 = _e103 * (1.0f - (0.62f * _e110));
    metal::float4 _e118 = g.sun;
    float _e121 = sat(metal::dot(rd_3, _e118.xyz));
    float thin = 1.0f - metal::smoothstep(0.12f, 0.68f, dens);
    metal::float3 shade_1 = high ? metal::mkfloat3(0.118f, 0.09f, 0.156f) : metal::mkfloat3(0.074f, 0.06f, 0.132f);
    float _e144 = sq(_e121);
    float _e145 = sq(_e144);
    metal::float3 warm = metal::mix(metal::mkfloat3(0.64f, 0.24f, 0.27f), metal::mkfloat3(0.9f, 0.47f, 0.23f), _e145);
    metal::float3 light_3 = (shade_1 * (0.86f + (0.14f * thin))) + (((warm * lit_2) * (0.3f + (0.42f * thin))) * (0.55f + (((0.95f * _e121) * _e121) * _e121)));
    metal::float3 _e166 = marine_scatter(rd_3, g);
    return metal::mix(c_10, metal::mix(light_3, _e166, 0.75f * (1.0f - metal::exp(-(t_6) / 46000.0f))), alpha_2);
}

metal::float3 twilight_clouds(
    metal::float3 c_11,
    metal::float3 eye_1,
    metal::float3 rd_4,
    float limit_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    if (eye_1.y < 5750.0f) {
        metal::float3 _e8 = tw_sheet(c_11, eye_1, rd_4, limit_1, true, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 _e10 = tw_sheet(_e8, eye_1, rd_4, limit_1, false, g, noise_tex, repeat_samp, twilight_map);
        return _e10;
    }
    metal::float3 _e12 = tw_sheet(c_11, eye_1, rd_4, limit_1, false, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 _e14 = tw_sheet(_e12, eye_1, rd_4, limit_1, true, g, noise_tex, repeat_samp, twilight_map);
    return _e14;
}

metal::float3 twilight_veil(
    metal::float3 c_12,
    metal::float3 ray,
    float d,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    bool _e3 = afterglow(g);
    if (!(_e3)) {
        return c_12;
    }
    metal::float4 _e7 = g.origin;
    metal::float4 _e11 = g.eye;
    metal::float3 _e18 = twilight_clouds(c_12, _e7.xyz + _e11.xyz, ray / metal::mkfloat3(metal::max(0.001f, d)), d, g, noise_tex, repeat_samp, twilight_map);
    return _e18;
}

metal::float3 twilight_distance(
    metal::float3 rd_5,
    metal::float3 eye_2,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float dep_2 = metal::sqrt((2.0f * metal::max(eye_2.y, 0.0f)) / EARTH_RADIUS);
    float sea = metal::smoothstep(metal::max(0.0f, dep_2 - 0.005f), dep_2 + 0.005f, -(rd_5.y));
    metal::float3 _e19 = twilight_sky(rd_5, g);
    metal::float3 _e20 = marine_scatter(rd_5, g);
    metal::float3 haze_1 = metal::mix(_e19, _e20 * 0.82f, sea);
    metal::float3 _e25 = twilight_clouds(haze_1, eye_2, rd_5, 1000000000.0f, g, noise_tex, repeat_samp, twilight_map);
    return _e25;
}

metal::float3 sky_from(
    metal::float3 world,
    metal::float3 rd_6,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 c_13 = {};
    bool _e2 = at_night(g);
    if (_e2) {
        float y_2 = metal::max(0.0f, rd_6.y);
        float air = metal::exp(-5.2f * y_2);
        metal::float3 _e13 = horizon(g);
        return metal::mix(metal::mkfloat3(0.002f, 0.0055f, 0.019f), _e13, air);
    }
    metal::float4 _e17 = g.sun;
    float _e20 = sat(metal::dot(rd_6, _e17.xyz));
    float y_3 = metal::max(rd_6.y, 0.0f);
    float _e35 = g.sun.w;
    metal::float3 clear_1 = metal::mix(metal::mkfloat3(0.024f, 0.096f, 0.202f), metal::mkfloat3(0.015f, 0.094f, 0.295f), _e35);
    float _e40 = g.climate.x;
    float _e43 = sat(_e40 * 0.5f);
    float _e49 = g.origin.y;
    float _e53 = g.eye.y;
    float above = metal::smoothstep(2300.0f, 4200.0f, _e49 + _e53);
    bool _e56 = afterglow(g);
    if (_e56) {
        if ((world.y > 0.0f) && (rd_6.y < 0.0f)) {
            metal::float3 _e64 = twilight_distance(rd_6, world, g, noise_tex, repeat_samp, twilight_map);
            return _e64;
        }
        metal::float3 _e65 = twilight_sky(rd_6, g);
        metal::float3 _e67 = twilight_clouds(_e65, world, rd_6, 1000000000.0f, g, noise_tex, repeat_samp, twilight_map);
        return _e67;
    }
    bool _e68 = sunset(g);
    if (_e68) {
        float haze_2 = _e43 * (1.0f - above);
        metal::float3 violet = metal::mix(metal::mkfloat3(0.063f, 0.052f, 0.18f), metal::mkfloat3(0.042f, 0.032f, 0.121f), metal::smoothstep(0.31f, 0.94f, y_3));
        metal::float3 _e84 = horizon(g);
        metal::float3 belt = metal::mix(_e84, violet, 1.0f - metal::exp(-(y_3) * 5.7f));
        float _e100 = sq((y_3 - 0.115f) * 7.4f);
        metal::float3 rose = metal::mkfloat3(0.075f, 0.019f, 0.027f) * metal::exp(-(_e100));
        metal::float3 glow = (metal::mkfloat3(0.55f, 0.187f, 0.036f) * metal::pow(_e20, 6.0f)) * metal::exp(-(y_3) * 3.2f);
        metal::float3 _e116 = sunColor(g);
        metal::float3 disc = _e116 * (((0.295f * metal::pow(_e20, 23.0f)) + (0.65f * metal::pow(_e20, 162.0f))) + (1.22f * metal::pow(_e20, 920.0f)));
        return metal::mix(((belt + rose) + glow) + disc, metal::mkfloat3(0.155f, 0.127f, 0.196f) + (0.24f * disc), haze_2 * 0.88f);
    }
    metal::float3 zenith_1 = metal::mix(clear_1, metal::mkfloat3(0.136f, 0.206f, 0.303f), _e43 * (1.0f - above));
    metal::float3 _e153 = horizon(g);
    c_13 = metal::mix(_e153, zenith_1, 1.0f - metal::exp(-(y_3) * metal::mix(6.2f, 3.6f, _e43)));
    metal::float3 _e164 = sunColor(g);
    metal::float3 _e185 = c_13;
    c_13 = _e185 + (_e164 * ((((0.166f * metal::pow(_e20, 4.0f)) + (0.454f * metal::pow(_e20, 23.0f))) + (0.81f * metal::pow(_e20, 162.0f))) + (1.02f * metal::pow(_e20, 920.0f))));
    metal::float3 _e187 = c_13;
    return _e187;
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

metal::float3 plunge_mist(
    metal::float3 c_14,
    metal::float3 eye_3,
    metal::float3 rd_8,
    float d_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    type_6 pools = type_6 {metal::mkfloat4(9010.0f, 907.0f, -4660.0f, 92.0f), metal::mkfloat4(5058.0f, 863.0f, -7276.0f, 65.0f), metal::mkfloat4(5625.0f, 502.0f, -4142.0f, 72.0f)};
    metal::float4 pivot = pools.inner[(eye_3.x > 7300.0f) ? 0 : ((eye_3.z < -5710.0f) ? 1 : 2)];
    metal::float3 q_12 = eye_3 - pivot.xyz;
    if (metal::dot(q_12, q_12) > 1260000.0f) {
        return c_14;
    }
    metal::float3 inv = metal::mkfloat3(1.0f) / metal::mkfloat3(98.0f, 55.0f, pivot.w * 1.27f);
    metal::float3 axis = rd_8 * inv;
    metal::float3 origin = q_12 * inv;
    float norm = metal::dot(axis, axis);
    float mid = -(metal::dot(origin, axis)) / norm;
    metal::float3 closest = origin + (mid * axis);
    float delta = 1.0f - metal::dot(closest, closest);
    if (delta <= 0.0f) {
        return c_14;
    }
    float radius = metal::sqrt(delta / norm);
    float enter = metal::max(0.0f, mid - radius);
    float leave = metal::min(d_1, mid + radius);
    if (enter >= leave) {
        return c_14;
    }
    float _e83 = g.eye.w;
    metal::float3 uv_8 = ((q_12 + ((rd_8 * (enter + leave)) * 0.5f)) * 0.049f) + (metal::mkfloat3(0.47f, -0.58f, 0.17f) * _e83);
    float _e86 = noise3_(uv_8, noise_tex, repeat_samp);
    float _e91 = noise3_(uv_8 * 2.4f, noise_tex, repeat_samp);
    float plume = (_e86 * 0.67f) + (_e91 * 0.33f);
    float scatter = (1.0f - metal::exp((-0.017f * (leave - enter)) * delta)) * (0.26f + (0.74f * plume));
    float _e114 = g.sun.w;
    return metal::mix(c_14, metal::mkfloat3(0.52f, 0.64f, 0.7f) * (0.49f + (0.51f * _e114)), scatter);
}

metal::float2 interval(
    float y,
    float dy,
    float max_dist
) {
    float inv_1 = ((dy >= 0.0f) ? 1.0f : -1.0f) / metal::max(0.00001f, metal::abs(dy));
    float a_12 = (LOW - y) * inv_1;
    float b_4 = (HIGH - y) * inv_1;
    return metal::mkfloat2(metal::max(0.0f, metal::min(a_12, b_4)), metal::min(metal::max(a_12, b_4), max_dist));
}

metal::float3 wind_coord(
    metal::float3 p_8,
    const Globals& g
) {
    bool _e1 = afterglow(g);
    if (_e1) {
        return (p_8 * metal::mkfloat3(0.00037f, 0.00064f, 0.00037f)) + metal::mkfloat3(0.0f, 42.0f, 3.81f);
    }
    float shear = (p_8.y - 2560.0f) * 0.00034f;
    metal::float2 _e17 = marine_drift(g);
    float _e28 = g.eye.w;
    metal::float3 drift = (metal::mkfloat3(9.6f + (shear * 5.0f), 0.25f, -3.2f) * _e28) - (metal::mkfloat3(_e17.x, 0.0f, _e17.y) * 1.54f);
    return ((p_8 + drift) * metal::mkfloat3(0.00037f, 0.00064f, 0.00037f)) + metal::mkfloat3(0.0f, 42.0f, 3.81f);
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

float cloud_density(
    metal::float3 pos,
    float ds,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float curl = 0.5f;
    float grit = 0.5f;
    bool _e2 = afterglow(g);
    float _e6 = g.climate.x;
    if (_e2 && (_e6 == 0.0f)) {
        return 0.0f;
    }
    metal::float3 _e11 = wind_coord(pos, g);
    float h_1 = (pos.y - LOW) / 2100.0f;
    float _e17 = mass(_e11, noise_tex, repeat_samp);
    bool _e20 = at_night(g);
    float _e28 = sq((pos.y - 2660.0f) / 958.0f);
    float _e35 = g.climate.x;
    float bulk = ((_e17 - (_e20 ? 0.536f : 0.576f)) - (0.285f * _e28)) + (0.052f * _e35);
    if (bulk < -0.174f) {
        return 0.0f;
    }
    float _e47 = g.eye.w;
    bool _e52 = afterglow(g);
    float _e58 = noise3_((_e11 * 10.1f) + metal::mkfloat3(0.0f, _e52 ? 0.0f : (-(_e47) * 0.009f), 0.0f), noise_tex, repeat_samp);
    if (ds < 360.0f) {
        float _e69 = noise3_((_e11 * 23.0f) + metal::mkfloat3(_e58), noise_tex, repeat_samp);
        curl = metal::mix(_e69, 0.5f, metal::smoothstep(96.0f, 360.0f, ds));
    }
    if (ds < 172.0f) {
        float _e79 = curl;
        float _e82 = noise3_((_e11 * 53.0f) - metal::mkfloat3(_e79), noise_tex, repeat_samp);
        grit = metal::mix(_e82, 0.5f, metal::smoothstep(48.0f, 172.0f, ds));
    }
    float _e90 = curl;
    float _e94 = grit;
    float details = ((0.085f * _e58) + (0.051f * _e90)) + (0.027f * _e94);
    float padding = metal::smoothstep(0.27f, 0.68f, h_1) * (1.0f - metal::smoothstep(0.74f, 0.98f, h_1));
    float _e118 = curl;
    float d_7 = ((bulk + details) - (((1.0f - padding) * 0.031f) * (1.0f - _e58))) + ((0.021f * padding) * (_e118 - 0.5f));
    float _e125 = sat(d_7 * 7.8f);
    return (_e125 * metal::smoothstep(0.0f, 0.21f, h_1)) * (1.0f - metal::smoothstep(0.69f, 1.0f, h_1));
}

metal::float3 density_color(
    metal::float3 pl,
    float den,
    float sun,
    float ds_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float nearMass = {};
    float far = {};
    float _e9 = sat((pl.y - 1770.0f) * 0.00056f);
    float _e13 = g.climate.x;
    float _e16 = sat(0.5f * _e13);
    bool _e17 = at_night(g);
    if (_e17) {
        float _e19 = city_halo(pl.xz);
        float lower = (1.0f - metal::smoothstep(0.14f, 0.78f, _e9)) * (0.54f + (0.46f * den));
        return (NIGHT_CLOUD * (0.75f + (0.54f * _e9))) + ((CITY_UPLIGHT * _e19) * lower);
    }
    metal::float4 _e42 = g.sun;
    metal::float3 _e47 = wind_coord(pl + (_e42.xyz * 107.0f), g);
    metal::float4 _e50 = g.sun;
    metal::float3 _e55 = wind_coord(pl + (_e50.xyz * 415.0f), g);
    float _e56 = noise3_(_e47, noise_tex, repeat_samp);
    float _e61 = noise3_(_e47 * 2.16f, noise_tex, repeat_samp);
    nearMass = ((0.59f * _e56) + (0.26f * _e61)) + 0.0625f;
    if (ds_1 < 205.0f) {
        float _e72 = noise3_(_e47 * 4.48f, noise_tex, repeat_samp);
        float _e83 = nearMass;
        nearMass = _e83 + ((0.125f * (_e72 - 0.5f)) * (1.0f - metal::smoothstep(85.0f, 205.0f, ds_1)));
    }
    float _e85 = nearMass;
    float _e96 = sq((pl.y - 2660.0f) / 958.0f);
    float _e102 = sat((((_e85 - 0.483f) + (0.102f * _e16)) - (0.285f * _e96)) * 7.4f);
    float _e103 = noise3_(_e55, noise_tex, repeat_samp);
    far = (0.59f * _e103) + 0.1925f;
    float _e112 = g.origin.w;
    if ((_e112 < 0.5f) && (ds_1 < 520.0f)) {
        float _e125 = noise3_(_e55 * 2.16f, noise_tex, repeat_samp);
        float _e130 = noise3_(_e55 * 4.48f, noise_tex, repeat_samp);
        float _e137 = far;
        far = _e137 + ((1.0f - metal::smoothstep(180.0f, 520.0f, ds_1)) * (((0.26f * _e125) + (0.125f * _e130)) - 0.1925f));
    }
    float _e139 = far;
    float _e147 = sat(((_e139 - 0.466f) + (0.102f * _e16)) * 5.0f);
    float direct_2 = metal::exp((-1.84f * _e102) - (1.06f * _e147));
    float _e159 = sat(0.49f + ((den - _e102) * 0.67f));
    metal::float3 skylight = metal::mix(metal::mkfloat3(0.067f, 0.094f, 0.145f), metal::mkfloat3(0.37f, 0.469f, 0.575f), _e9) * (1.0f - (0.19f * _e16));
    float forward = (0.56f + (metal::pow(sun, 7.0f) * 0.93f)) + (metal::pow(sun, 32.0f) * 1.76f);
    float multiple = metal::exp((-0.46f * _e102) - (0.26f * _e147));
    float silver = (metal::pow(sun, 28.0f) * _e159) * (1.0f - metal::smoothstep(0.19f, 0.91f, den));
    float under = 1.0f - metal::smoothstep(0.05f, 0.53f, _e9);
    metal::float3 scattered = (skylight * (0.81f + (0.19f * multiple))) + (metal::mkfloat3(0.026f, 0.037f, 0.049f) * under);
    bool _e216 = sunset(g);
    if (_e216) {
        metal::float3 base_2 = metal::mix(metal::mkfloat3(0.058f, 0.038f, 0.098f), metal::mkfloat3(0.209f, 0.141f, 0.261f), _e9);
        metal::float3 shade_2 = (base_2 * (0.65f + (0.35f * multiple))) + (metal::mkfloat3(0.038f, 0.012f, 0.03f) * under);
        float _e245 = sq(sun);
        float _e246 = sq(_e245);
        metal::float3 rim = metal::mix(metal::mkfloat3(0.66f, 0.221f, 0.243f), metal::mkfloat3(1.19f, 0.515f, 0.223f), _e246);
        float _e249 = tw_sun_reach(pl, g);
        bool _e250 = afterglow(g);
        float reach_2 = _e250 ? _e249 : 1.0f;
        float lit_3 = ((((direct_2 * (0.36f + (0.6f * _e159))) * forward) + (0.092f * _e159)) + (0.36f * silver)) * reach_2;
        return metal::mix(shade_2 + (rim * lit_3), (scattered * metal::mkfloat3(0.83f, 0.75f, 0.9f)) + ((rim * lit_3) * 0.35f), _e16);
    }
    float _e286 = g.sun.w;
    metal::float3 warm_1 = metal::mix(metal::mkfloat3(1.26f, 0.71f, 0.4f), metal::mkfloat3(1.0f), _e286);
    metal::float3 _e288 = sunColor(g);
    return scattered + ((_e288 * warm_1) * ((((0.169f * multiple) + ((direct_2 * (0.56f + (0.63f * _e159))) * forward)) + (0.142f * _e159)) + (0.48f * silver)));
}

metal::float4 volume(
    metal::float3 p_9,
    metal::float3 rd_9,
    metal::float2 span,
    float seed,
    float n_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float trans = 1.0f;
    metal::float3 inscatter = metal::mkfloat3(0.0f);
    float a_5 = {};
    int i_7 = 1;
    bool _e8 = afterglow(g);
    float _e12 = g.climate.x;
    if ((span.y <= span.x) || (_e8 && (_e12 == 0.0f))) {
        return metal::mkfloat4(0.0f, 0.0f, 0.0f, 1.0f);
    }
    metal::float4 _e24 = g.sun;
    float _e27 = sat(metal::dot(rd_9, _e24.xyz));
    metal::float3 _e28 = skyBase(rd_9, g, noise_tex, repeat_samp, twilight_map);
    a_5 = span.x;
    float budget = 1.0f - (0.21f * metal::smoothstep(1800.0f, 6200.0f, span.y - span.x));
    int count_1 = static_cast<int>(metal::ceil(n_1 * budget));
    bool loop_init_1 = true;
    while(true) {
        if (!loop_init_1) {
            int _e119 = i_7;
            i_7 = _e119 + 1;
        }
        loop_init_1 = false;
        int _e51 = i_7;
        if (_e51 <= count_1) {
        } else {
            break;
        }
        {
            int _e53 = i_7;
            float t0_ = metal::min(static_cast<float>(_e53) / n_1, budget);
            float _e67 = sq(metal::max(0.0f, t0_ - 0.38f) / (budget - 0.38f));
            float u_5 = metal::min(1.0f, t0_ + ((1.0f - budget) * _e67));
            float b_5 = metal::mix(span.x, span.y, u_5 * (0.18f + (u_5 * 0.82f)));
            float _e79 = a_5;
            float t_7 = metal::mix(_e79, b_5, seed);
            metal::float3 pl_1 = p_9 + (rd_9 * t_7);
            float _e83 = a_5;
            float _e85 = cloud_density(pl_1, b_5 - _e83, g, noise_tex, repeat_samp);
            if (_e85 > 0.0005f) {
                float _e88 = a_5;
                metal::float3 _e90 = density_color(pl_1, _e85, _e27, b_5 - _e88, g, noise_tex, repeat_samp);
                float _e92 = a_5;
                float alpha_3 = 1.0f - metal::exp((-(_e85) * (b_5 - _e92)) * 0.00425f);
                float _e106 = trans;
                metal::float3 _e109 = inscatter;
                inscatter = _e109 + ((metal::mix(_e90, _e28, metal::smoothstep(3700.0f, 23800.0f, t_7) * 0.91f) * _e106) * alpha_3);
                float _e113 = trans;
                trans = _e113 * (1.0f - alpha_3);
                float _e115 = trans;
                if (_e115 < 0.009f) {
                    break;
                }
            }
            a_5 = b_5;
        }
        LOOP_IS_BOUNDED
    }
    metal::float3 _e121 = inscatter;
    float _e122 = trans;
    return metal::mkfloat4(_e121, _e122);
}

metal::float4 sky_lookup(
    metal::float2 uv_1,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    metal::float2 pad = metal::mkfloat2(0.51f) / metal::cv<metal::float2>(metal::mkuint2(sky_volume.get_width(), sky_volume.get_height()));
    metal::float4 _e14 = sky_volume.sample(repeat_samp, metal::clamp(uv_1, pad, metal::mkfloat2(1.0f) - pad), metal::level(0.0f));
    return _e14;
}

metal::float3 aerial_clouds(
    metal::float3 c_15,
    metal::float3 p_10,
    metal::float3 ray_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    metal::float4 fogbank = metal::mkfloat4(0.0f, 0.0f, 0.0f, 1.0f);
    metal::float4 _e5 = g.origin;
    metal::float4 _e9 = g.eye;
    metal::float3 eye_5 = _e5.xyz + _e9.xyz;
    float _e15 = g.origin.y;
    float y_4 = _e15 + p_10.y;
    float _e21 = g.origin.w;
    if (((_e21 > 0.5f) || (metal::max(eye_5.y, y_4) < LOW)) || (metal::min(eye_5.y, y_4) > HIGH)) {
        return c_15;
    }
    metal::float3 rd_11 = metal::normalize(ray_1);
    metal::float2 _e38 = interval(eye_5.y, rd_11.y, 35600.0f);
    float limit_5 = metal::length(ray_1);
    if (limit_5 <= _e38.x) {
        return c_15;
    }
    if (limit_5 < _e38.y) {
        metal::float4 _e54 = volume(eye_5, rd_11, metal::mkfloat2(_e38.x, limit_5), 0.5f, 12.0f, g, noise_tex, repeat_samp, twilight_map);
        fogbank = _e54;
    } else {
        metal::float4x4 _e57 = g.vp;
        metal::float4 clip_1 = _e57 * metal::mkfloat4(p_10, 1.0f);
        metal::float4 _e72 = sky_lookup(((clip_1.xy / metal::mkfloat2(clip_1.w)) * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f), repeat_samp, sky_volume);
        fogbank = _e72;
    }
    float _e74 = fogbank.w;
    metal::float4 _e76 = fogbank;
    return (c_15 * _e74) + _e76.xyz;
}

metal::float3 fog(
    metal::float3 c_16,
    metal::float3 p_11,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    float extinction = {};
    metal::float3 shaded = {};
    metal::float4 _e4 = g.eye;
    metal::float3 ray_7 = p_11 - _e4.xyz;
    float d_8 = metal::max(0.01f, metal::length(ray_7));
    metal::float3 rd_12 = ray_7 / metal::mkfloat3(d_8);
    float _e16 = g.origin.y;
    float _e20 = g.eye.y;
    float h0_ = metal::max(0.0f, _e16 + _e20);
    float _e27 = g.origin.y;
    float h1_ = metal::max(0.0f, _e27 + p_11.y);
    float h_2 = (h0_ + h1_) * 0.5f;
    float _e37 = g.climate.x;
    float _e38 = sat(_e37);
    float _e42 = g.climate.x;
    float _e45 = sat(_e42 - 1.0f);
    float falloff = 1.0f / ((435.0f - (_e38 * 260.0f)) + (_e45 * 170.0f));
    float slope_1 = metal::abs(h1_ - h0_) * falloff;
    float path = metal::exp(-(metal::min(h0_, h1_)) * falloff) * ((slope_1 < 0.002f) ? (1.0f - (0.5f * slope_1)) : ((1.0f - metal::exp(-(slope_1))) / metal::max(slope_1, 0.002f)));
    extinction = (0.000051f + (_e38 * 0.00033f)) + (_e45 * 0.00047f);
    if ((_e38 > 0.01f) && (metal::min(h0_, h1_) < 1080.0f)) {
        metal::float4 _e93 = g.origin;
        metal::float4 _e97 = g.eye;
        metal::float2 _e104 = marine_drift(g);
        metal::float2 uv_9 = (_e93.xz + ((_e97.xz + p_11.xz) * 0.5f)) - _e104;
        float _e108 = noise(uv_9 * 0.00092f, noise_tex, repeat_samp);
        float _e115 = noise(uv_9 * 0.0024f, noise_tex, repeat_samp);
        float bank = (0.71f + (0.39f * _e108)) + (0.2f * _e115);
        float _e121 = extinction;
        extinction = _e121 * metal::mix(1.0f, bank, _e38);
    }
    float clear_2 = ((0.000032f + (0.000012f * _e38)) + (0.000043f * _e45)) * metal::exp(-(h_2) * 0.00015f);
    float reach_3 = 1.0f - ((0.26f * (1.0f - _e38)) * metal::smoothstep(1500.0f, 9200.0f, d_8));
    float v_25 = g.atmosphere.x;
    float ratio = (v_25 > 0.0f) ? (d_8 / metal::max(v_25, 1.0f)) : 0.0f;
    float _e156 = extinction;
    float attenuation = metal::max((d_8 * (clear_2 + (path * _e156))) * reach_3, 3.912f * ratio);
    metal::float3 _e164 = marine_scatter(rd_12, g);
    float transmittance = metal::exp(-(attenuation)) * (1.0f - metal::smoothstep(0.96f, 1.32f, ratio));
    if (transmittance < 0.002f) {
        metal::float3 _e175 = twilight_veil(_e164, ray_7, d_8, g, noise_tex, repeat_samp, twilight_map);
        return _e175;
    }
    metal::float4 _e178 = g.origin;
    metal::float4 _e182 = g.eye;
    metal::float3 eye_6 = _e178.xyz + _e182.xyz;
    shaded = c_16;
    if ((((eye_6.x > 3800.0f) && (eye_6.x < 10300.0f)) && (eye_6.z < -2700.0f)) && (eye_6.z > -8500.0f)) {
        metal::float3 _e201 = plunge_mist(c_16, eye_6, rd_12, d_8, g, noise_tex, repeat_samp);
        shaded = _e201;
    }
    metal::float3 _e202 = shaded;
    metal::float3 _e204 = aerial_clouds(metal::mix(_e164, _e202, transmittance), p_11, ray_7, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float3 _e205 = twilight_veil(_e204, ray_7, d_8, g, noise_tex, repeat_samp, twilight_map);
    return _e205;
}

float field(
    metal::float3 pos_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e2 = cloud_density(pos_1, 0.0f, g, noise_tex, repeat_samp);
    return _e2;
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

metal::float3 ray_direction(
    metal::float2 uv_2,
    const Globals& g
) {
    metal::float4x4 _e3 = g.inv;
    metal::float4 h_3 = _e3 * metal::mkfloat4(uv_2, 0.5f, 1.0f);
    metal::float4 _e14 = g.eye;
    return metal::normalize((h_3.xyz / metal::mkfloat3(h_3.w)) - _e14.xyz);
}

float snow_coverage(
    metal::float2 xz_2,
    float height_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if (height_1 <= SNOW_START) {
        return 0.0f;
    }
    if (height_1 >= 1860.0f) {
        return 1.0f;
    }
    float _e11 = noise(xz_2 / metal::mkfloat2(815.0f), noise_tex, repeat_samp);
    float _e19 = noise((xz_2 / metal::mkfloat2(173.0f)) + metal::mkfloat2(17.0f, -9.0f), noise_tex, repeat_samp);
    float _e27 = noise((xz_2 / metal::mkfloat2(39.0f)) + metal::mkfloat2(-4.0f, 56.0f), noise_tex, repeat_samp);
    float offset_2 = SNOW_MARGIN * metal::clamp(3.1f * ((((0.58f * _e11) + (0.28f * _e19)) + (0.14f * _e27)) - 0.5f), -1.0f, 1.0f);
    return metal::smoothstep(-160.0f, SNOW_BAND, (height_1 - SNOW_BASE) - offset_2);
}

metal::float3 slope_albedo(
    metal::float2 xz_3,
    float height_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 inland = metal::mix(metal::mkfloat3(0.49f, 0.355f, 0.196f), metal::mkfloat3(0.086f, 0.158f, 0.077f), metal::smoothstep(1.0f, 19.0f, height_2));
    metal::float3 high_1 = metal::mix(inland, metal::mkfloat3(0.185f, 0.168f, 0.156f), metal::smoothstep(720.0f, 1090.0f, height_2));
    float _e26 = snow_coverage(xz_3, height_2, noise_tex, repeat_samp);
    return metal::mix(high_1, metal::mkfloat3(0.76f, 0.803f, 0.84f), _e26);
}

metal::float3 terrain_irradiance(
    metal::float3 p_13,
    metal::float3 n_2,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float2 dir = metal::mkfloat2(0.93412f, 0.35696f);
    metal::float3 bounce = metal::mkfloat3(0.0f);
    int i_8 = 0;
    float slope = {};
    float hit = {};
    float reachHit = {};
    metal::float4 _e4 = g.origin;
    metal::float4 _e9 = g.eye;
    float range = metal::length((p_13 - _e4.xyz) - _e9.xyz);
    float _e16 = g.optics.y;
    bool mobile = _e16 > 0.5f;
    float reach_4 = mobile ? 3080.0f : 4850.0f;
    bool _e22 = at_night(g);
    float _e26 = g.optics.x;
    float _e33 = g.origin.w;
    if (((_e22 || (_e26 < 0.5f)) || (_e33 > 0.5f)) || (range >= reach_4)) {
        return metal::mkfloat3(0.0f);
    }
    bool loop_init_2 = true;
    while(true) {
        if (!loop_init_2) {
            int _e160 = i_8;
            i_8 = _e160 + 1;
        }
        loop_init_2 = false;
        int _e50 = i_8;
        if (_e50 < 4) {
        } else {
            break;
        }
        {
            metal::float2 _e54 = dir;
            float _e58 = bed(p_13.xz + (_e54 * 44.0f), height_tex);
            metal::float2 _e60 = dir;
            float _e64 = bed(p_13.xz + (_e60 * 137.0f), height_tex);
            slope = ((_e58 - p_13.y) - 1.2f) / 44.0f;
            hit = _e58;
            reachHit = 44.0f;
            float mid_1 = ((_e64 - p_13.y) - 1.2f) / 137.0f;
            float _e81 = slope;
            if (mid_1 > _e81) {
                slope = mid_1;
                hit = _e64;
                reachHit = 137.0f;
            }
            if (!(mobile)) {
                metal::float2 _e86 = dir;
                float _e90 = bed(p_13.xz + (_e86 * 384.0f), height_tex);
                float far_2 = ((_e90 - p_13.y) - 1.2f) / 384.0f;
                float _e97 = slope;
                if (far_2 > _e97) {
                    slope = far_2;
                    hit = _e90;
                    reachHit = 384.0f;
                }
            }
            metal::float2 _e101 = dir;
            float _e104 = slope;
            float rise = metal::dot(n_2.xz, _e101) + (n_2.y * _e104);
            float _e107 = slope;
            float _e108 = slope;
            float _e114 = sat(rise * metal::rsqrt(1.0f + (_e107 * _e108)));
            float occluded = _e114 * _e114;
            float _e119 = g.sun.y;
            metal::float4 _e122 = g.sun;
            metal::float2 _e124 = dir;
            float _e129 = sat(_e119 - (0.86f * metal::dot(_e122.xz, _e124)));
            metal::float2 _e131 = dir;
            float _e132 = reachHit;
            float _e135 = hit;
            metal::float3 _e136 = slope_albedo(p_13.xz + (_e131 * _e132), _e135, noise_tex, repeat_samp);
            metal::float3 _e137 = sunColor(g);
            metal::float3 returned = _e136 * (metal::mkfloat3(0.09f) + ((_e129 * _e137) * 0.66f));
            metal::float3 _e151 = bounce;
            bounce = _e151 + (occluded * (returned - metal::mkfloat3(0.144f, 0.194f, 0.232f)));
            float _e154 = dir.y;
            float _e157 = dir.x;
            dir = metal::mkfloat2(-(_e154), _e157);
        }
        LOOP_IS_BOUNDED
    }
    metal::float3 _e162 = bounce;
    return (_e162 * 0.25f) * (1.0f - metal::smoothstep(reach_4 * 0.58f, reach_4, range));
}

bool architectural_surface(
    float part
) {
    return (((((part == 1.0f) || (part == 3.0f)) || (part == 3.5f)) || (part == 8.0f)) || (part == 9.0f)) || (part == 85.0f);
}

metal::float3 ground_radiance(
    metal::float3 albedo,
    metal::float3 p_14,
    metal::float3 n_3,
    float dist,
    float sunlit,
    float part_1,
    metal::float3 transfer,
    float jet,
    float contact,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float3 ambient = {};
    metal::float3 lit = {};
    bool _e9 = no_direct_sun(g);
    float visibility_2 = _e9 ? 0.0f : sunlit;
    float _e13 = sat(n_3.y);
    float day = g.sun.w;
    float _e21 = g.climate.x;
    float _e24 = sat(_e21 - 1.0f);
    metal::float3 sky_1 = metal::mix(metal::mkfloat3(0.149f, 0.157f, 0.196f), metal::mkfloat3(0.157f, 0.207f, 0.271f), day);
    ambient = (sky_1 * (0.53f + (0.47f * _e13))) + metal::mkfloat3(0.038f, 0.042f, 0.043f);
    if (part_1 == 0.0f) {
        metal::float3 _e47 = ambient;
        ambient = _e47 + transfer;
    } else {
        float _e52 = g.optics.x;
        float _e58 = g.origin.w;
        if ((((_e52 > 0.5f) && (_e58 < 0.5f)) && (dist < 1550.0f)) && (n_3.y < 0.9f)) {
            float _e70 = bed(p_14.xz, height_tex);
            float dh = metal::max(p_14.y - _e70, 0.0f);
            float blend = 1.0f - metal::smoothstep(740.0f, 1550.0f, dist);
            float foot_1 = (1.0f - metal::smoothstep(0.0f, 5.0f, dh)) * blend;
            metal::float3 _e90 = ambient;
            ambient = _e90 * (1.0f - (0.32f * foot_1));
            metal::float3 pigment = metal::mix(metal::mkfloat3(0.028f, 0.152f, 0.162f), metal::mkfloat3(0.234f, 0.188f, 0.146f), metal::smoothstep(-0.8f, 2.0f, _e70));
            metal::float3 _e106 = sunColor(g);
            float _e107 = sat(visibility_2);
            metal::float4 _e110 = g.sun;
            float _e113 = sat(metal::dot(n_3, _e110.xyz));
            metal::float3 fill = metal::mix(sky_1 * 0.66f, _e106, _e107 * (0.26f + (0.74f * _e113)));
            metal::float3 _e132 = ambient;
            ambient = _e132 + ((pigment * fill) * (((0.29f * blend) * (1.0f - _e13)) / (1.0f + (dh * 0.026f))));
        }
    }
    metal::float4 _e136 = g.sun;
    float _e139 = sat(metal::dot(n_3, _e136.xyz));
    float incidence = _e9 ? 0.0f : _e139;
    bool _e142 = architectural_surface(part_1);
    if (_e142) {
        float _e148 = g.climate.x;
        float _e153 = sat(1.0f - (_e148 * 0.39f));
        float side_3 = (1.0f - _e13) * _e153;
        metal::float3 _e170 = ambient;
        ambient = _e170 * metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.84f, 0.94f, 1.06f), side_3 * (1.0f - metal::smoothstep(0.0f, 0.42f, (incidence * visibility_2) * jet)));
    }
    float _e177 = g.sun.y;
    float _e184 = g.climate.x;
    float _e185 = sat(_e184);
    float lowSun = (1.0f - metal::smoothstep(0.13f, 0.59f, _e177)) * (1.0f - _e185);
    float _e189 = twilight(g);
    float beam = incidence * visibility_2;
    metal::float3 _e191 = sunColor(g);
    metal::float3 diffuse = _e191 * (((1.38f + (0.87f * lowSun)) + (0.59f * _e189)) * beam);
    metal::float3 _e201 = late_fill(g);
    metal::float3 _e202 = ambient;
    ambient = _e202 * _e201;
    float _e211 = g.controls.w;
    float _e219 = g.power.w;
    float penumbra = ((1.0f - jet) * metal::smoothstep(0.9f, 0.995f, _e211)) * (1.0f - metal::smoothstep(4.0f, 12.0f, _e219));
    float skyVis = visibility_2 * (jet + penumbra);
    float dusk_loss = _e9 ? 0.1f : (0.51f - (0.42f * metal::smoothstep(0.0f, 0.37f, incidence * skyVis)));
    metal::float3 _e239 = ambient;
    ambient = _e239 * (1.0f - (_e189 * dusk_loss));
    float _e241 = sat(skyVis);
    metal::float3 _e253 = ambient;
    ambient = _e253 * (1.0f - ((0.26f * (1.0f - _e241)) * (0.46f + (0.54f * _e13))));
    metal::float3 _e255 = ambient;
    metal::float3 fill_1 = _e255 + (sky_1 * (((0.18f * _e189) * penumbra) * visibility_2));
    lit = albedo * ((metal::max(fill_1, metal::mkfloat3(0.036f)) * contact) + (diffuse * jet));
    if (((_e24 > 0.0f) && (_e13 > 0.58f)) && (dist < 850.0f)) {
        metal::float4 _e280 = g.origin;
        metal::float4 _e284 = g.eye;
        metal::float3 v_26 = metal::normalize((_e280.xyz + _e284.xyz) - p_14);
        float _e290 = sat(metal::dot(v_26, n_3));
        float sheen = 0.045f + (0.215f * metal::pow(1.0f - _e290, 4.0f));
        float water_2 = (_e24 * metal::smoothstep(0.58f, 0.97f, _e13)) * (1.0f - metal::smoothstep(180.0f, 850.0f, dist));
        metal::float3 _e309 = lit;
        metal::float3 _e310 = lit;
        metal::float3 _e313 = horizon(g);
        lit = metal::mix(_e309, (0.8f * _e310) + ((_e313 * sheen) * 0.56f), water_2);
    }
    metal::float3 _e319 = lit;
    return _e319;
}

metal::float3 land_radiance(
    metal::float3 albedo_1,
    metal::float3 p_15,
    metal::float3 n_4,
    float dist_1,
    float sunlit_1,
    float part_2,
    metal::float3 transfer_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float3 _e9 = ground_radiance(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0f, 1.0f, g, height_tex);
    return _e9;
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

metal::float4 vehicleBox(
    uint i_9,
    const metal::float4* vehicleColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e3 = vehicleColors[i_9];
    return _e3;
}

metal::float2 airHit(
    metal::float3 rayStart,
    metal::float3 rayVector,
    float rayBound,
    float rayBias,
    metal::raytracing::primitive_acceleration_structure nativeVehicle
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart;
    r.direction = rayVector;
    r.min_distance = rayBias;
    r.max_distance = metal::max(rayBound, rayBias + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeVehicle);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

metal::float4 vehiclePaint(
    float index_1,
    const metal::float4* vehicleColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e6 = vehicleColors[18u + static_cast<uint>(index_1)];
    return _e6;
}

CityHit surface_hit(
    float d_2,
    metal::float3 ray_2,
    metal::float4 tint_2
) {
    metal::float3 n_5 = {};
    uint packed = static_cast<uint>(tint_2.w);
    metal::float2 q_13 = (metal::mkfloat2(static_cast<float>(packed & 255u), static_cast<float>((packed >> 8u) & 255u)) * 0.007843138f) - metal::mkfloat2(1.0f);
    n_5 = metal::mkfloat3(q_13, (1.0f - metal::abs(q_13.x)) - metal::abs(q_13.y));
    float _e29 = n_5.z;
    if (_e29 < 0.0f) {
        metal::float2 xy = (metal::mkfloat2(1.0f) - metal::abs(q_13.yx)) * metal::select(metal::mkfloat2(-1.0f), metal::mkfloat2(1.0f), q_13 >= metal::mkfloat2(0.0f));
        float _e47 = n_5.z;
        n_5 = metal::mkfloat3(xy, _e47);
    }
    metal::float3 _e49 = n_5;
    n_5 = metal::normalize(_e49);
    metal::float3 _e51 = n_5;
    metal::float3 _e52 = n_5;
    metal::float3 _e54 = n_5;
    return CityHit {d_2, {}, (metal::dot(_e54, ray_2) > 0.0f) ? -(_e52) : _e51, metal::mkfloat4(tint_2.xyz, static_cast<float>(packed >> 16u) - 2.0f)};
}

Bounce air_intersection(
    uint id_1,
    metal::float3 o,
    metal::float3 r,
    metal::float3 sun_1,
    Bounce best_1,
    bool depthOnly,
    const Globals& g,
    const metal::float4* vehicleColors,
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
    metal::float3 safe = metal::select(r, metal::mkfloat3(0.0000001f), metal::abs(r) < metal::mkfloat3(0.0000001f));
    metal::float3 a_13 = (_e39.xyz - o) / safe;
    metal::float4 _e57 = vehicleBox((2u * group_1) + 1u, vehicleColors, _buffer_sizes);
    metal::float3 b_6 = (_e57.xyz - o) / safe;
    metal::float3 lo = metal::min(a_13, b_6);
    metal::float3 hi_1 = metal::max(a_13, b_6);
    if (metal::max(start_1, metal::max(metal::max(lo.x, lo.y), lo.z)) > metal::min(start_1 + span_2, metal::min(metal::min(hi_1.x, hi_1.y), hi_1.z))) {
        return best_1;
    }
    metal::float2 _e87 = airHit((o + (r * start_1)) + metal::mkfloat3(static_cast<float>(group_1) * 64.0f, 0.0f, 0.0f), r, span_2, 0.035f, nativeVehicle);
    if (_e87.y < 0.0f) {
        return best_1;
    }
    float d_9 = start_1 + _e87.x;
    if (depthOnly) {
        return Bounce {d_9, {}, metal::mkfloat3(0.0f), 1.0f};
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
    color_3 = ((paint_1 * (metal::mkfloat3(0.19f, 0.245f, 0.31f) + (_e118 * _e120))) + (_e124 * (0.046f + (0.27f * edge_2)))) + (_e131 * gloss);
    float _e142 = sat(-(_e99.face.y));
    metal::float3 _e149 = color_3;
    color_3 = _e149 + (((paint_1 * metal::mkfloat3(0.047f, 0.098f, 0.135f)) * _e142) + metal::mkfloat3(0.009f, 0.023f, 0.032f));
    if (id_1 == 0u) {
        metal::float3 p_68 = o + (r * d_9);

        float radial = metal::max(metal::abs(metal::abs(p_68.x) - 0.925), metal::abs(p_68.y) * 2.78);


        if ((p_68.z > 6.29) && (p_68.z < 6.81) && (radial < 0.66)) {
            float _e222 = g.power.z;
            metal::float3 _e226 = color_3;
            color_3 = _e226 + (metal::mkfloat3(1.0f, 0.237f, 0.046f) * (2.15f * _e222));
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
    const metal::float4* vehicleColors,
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
    metal::float3x3 inv_2 = metal::transpose(metal::mkfloat3x3(_e32.xyz, _e37.xyz, _e42.xyz));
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
                a_6 = metal::mkfloat3(_e77, _e85 + _e88.zw);
                float _e93 = b_1.x;
                metal::float3 _e94 = b_1;
                metal::float2 _e96 = rotate(_e94.yz, angle_1);
                b_1 = metal::mkfloat3(_e93, _e96);
                float _e99 = l.x;
                metal::float3 _e100 = l;
                metal::float2 _e102 = rotate(_e100.yz, angle_1);
                l = metal::mkfloat3(_e99, _e102);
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

metal::float2 nativeAny(
    metal::float3 rayStart_1,
    metal::float3 rayVector_1,
    float rayBound_1,
    float rayBias_1,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_1;
    r.direction = rayVector_1;
    r.min_distance = rayBias_1;
    r.max_distance = metal::max(rayBound_1, rayBias_1 + 0.001f);
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(true);
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_1, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

metal::float2 nativeHit(
    metal::float3 rayStart_2,
    metal::float3 rayVector_2,
    float rayBound_2,
    float rayBias_2,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_2;
    r.direction = rayVector_2;
    r.min_distance = rayBias_2;
    r.max_distance = metal::max(rayBound_2, rayBias_2 + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_2, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

__attribute__((noinline)) metal::float2 reflectedHit(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    // A closest opaque hit may choose either face of a coplanar pair.
    // Keep hardware traversal, but order its triangle candidates by distance
    // then by the immutable index into this snapshot's surface table.
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_3;
    r.direction = rayVector_3;
    r.min_distance = rayBias_3;
    r.max_distance = metal::max(rayBound_3, rayBias_3 + 0.001f);
    intersector<triangle_data> opaque;
    auto hit = opaque.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_3, -1.0f);
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);
    float closest = hit.distance;
    uint index = hit.primitive_id;
    // Committing a hit could prune equal-distance candidates.
    while (query.next()) {
        float distance = query.get_candidate_triangle_distance();
        uint candidate = query.get_candidate_primitive_id();
        if (distance < closest || (distance == closest && candidate < index)) {
            closest = distance;
            index = candidate;
        }
    }
    return metal::mkfloat2(closest, float(index));
}

metal::float4 material(
    float index_2,
    const metal::float4* surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e4 = surfaceColors[static_cast<uint>(index_2)];
    return _e4;
}

CityHit city_query(
    metal::float3 p_17,
    metal::float3 ray_3,
    float limit_2,
    bool shadow,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    CityHit miss = CityHit {limit_2, {}, metal::mkfloat3(0.0f), metal::mkfloat4(0.0f)};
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
            return CityHit {_e16.x, {}, metal::mkfloat3(0.0f), metal::mkfloat4(0.0f)};
        }
        metal::float2 _e31 = nativeHit(p_17, ray_3, limit_2, 0.58f, nativeScene);
        return CityHit {_e31.x, {}, metal::mkfloat3(0.0f), metal::mkfloat4(0.0f)};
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
    const metal::float4* surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    CityHit _e4 = city_query(p_18, ray_4, limit_3, false, g, nativeScene, surfaceColors, _buffer_sizes);
    return _e4;
}

metal::float3 building_light(
    metal::float3 o_1,
    metal::float3 ray_5,
    CityHit hit_2,
    float fp,
    float dist_2,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 result = {};
    metal::float3 q_14 = o_1 + (ray_5 * hit_2.d);
    metal::float4 _e11 = g.sun;
    float _e14 = sat(metal::dot(hit_2.face, _e11.xyz));
    bool _e16 = sunset(g);
    float sun_4 = _e16 ? 0.0f : _e14;
    metal::float3 _e26 = sunColor(g);
    metal::float3 wall_1 = hit_2.color.xyz * (metal::mkfloat3(0.135f, 0.167f, 0.215f) + ((0.95f * sun_4) * _e26));
    if (hit_2.color.w < 0.0f) {
        return wall_1;
    }
    result = wall_1;
    if (metal::abs(hit_2.face.y) < 0.5f) {
        metal::float2 uv_10 = metal::mkfloat2(metal::dot(q_14.xz, metal::mkfloat2(hit_2.face.z, -(hit_2.face.x))), q_14.y) / metal::mkfloat2(3.4f, 3.65f);
        metal::float2 window = metal::abs(metal::fract(uv_10) - metal::mkfloat2(0.5f));
        metal::float2 band_1 = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.245f, 0.232f), metal::mkfloat2(0.351f, 0.37f), window);
        if ((hit_2.color.w >= 1.0f) && (hit_2.color.w <= 5.0f)) {
            metal::float3 finish_1 = (hit_2.color.w == 3.0f) ? metal::mkfloat3(0.293f, 0.124f, 0.073f) : metal::mkfloat3(0.35f, 0.323f, 0.275f);
            metal::float3 _e97 = sunColor(g);
            result = metal::mix(wall_1, finish_1 * (metal::mkfloat3(0.15f, 0.167f, 0.215f) + ((0.95f * sun_4) * _e97)), 0.64f);
        }
        float filtered = metal::mix(band_1.x * band_1.y, 0.35f, metal::smoothstep(0.48f, 2.7f, fp * (1.0f + (hit_2.d / metal::max(12.0f, dist_2)))));
        metal::float3 _e124 = sky_from(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 glazing = metal::mkfloat3(0.022f, 0.048f, 0.072f) + (_e124 * 0.19f);
        metal::float3 _e128 = result;
        result = metal::mix(_e128, glazing, filtered * ((hit_2.color.w > 0.0f) ? 0.91f : 0.51f));
    } else {
        result = metal::mix(wall_1, metal::mkfloat3(0.21f, 0.236f, 0.247f) * (0.29f + (0.69f * sun_4)), 0.51f);
    }
    float _e154 = g.climate.x;
    float haze_3 = metal::exp(-(hit_2.d) * (0.00075f + (0.0006f * _e154)));
    metal::float3 _e161 = horizon(g);
    metal::float3 _e162 = result;
    return metal::mix(_e161, _e162, haze_3);
}

metal::float2 reliefHit(
    metal::float3 rayStart_4,
    metal::float3 rayVector_4,
    float rayBound_4,
    float rayBias_4,
    metal::raytracing::primitive_acceleration_structure nativeRelief
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_4;
    r.direction = rayVector_4;
    r.min_distance = rayBias_4;
    r.max_distance = metal::max(rayBound_4, rayBias_4 + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeRelief);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_4, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

Bounce terrainReturn(
    metal::float3 p_19,
    metal::float3 r_2,
    float hi,
    bool water,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    float sun_2 = {};
    metal::float3 shade = {};
    metal::float3 h_4 = p_19 + (hi * r_2);
    float _e7 = bed(h_4.xz, height_tex);
    metal::float2 step = metal::mkfloat2(16.0f, 0.0f);
    float _e13 = bed(h_4.xz + step, height_tex);
    float _e16 = bed(h_4.xz - step, height_tex);
    float dx = _e13 - _e16;
    float _e21 = bed(h_4.xz + step.yx, height_tex);
    float _e25 = bed(h_4.xz - step.yx, height_tex);
    float dz = _e21 - _e25;
    metal::float3 n_30 = metal::normalize(metal::mkfloat3(-(dx), 32.0f, -(dz)));
    float rock_1 = metal::smoothstep(0.1f, 0.58f, 1.0f - n_30.y);
    float _e41 = noise(h_4.xz * 0.0059f, noise_tex, repeat_samp);
    float _e45 = noise(h_4.xz * 0.023f, noise_tex, repeat_samp);
    float variation_1 = _e41 + (0.46f * _e45);
    float _e50 = snow_coverage(h_4.xz, _e7, noise_tex, repeat_samp);
    metal::float3 _e54 = slope_albedo(h_4.xz, metal::min(970.0f, _e7), noise_tex, repeat_samp);
    metal::float3 albedo_3 = metal::mix(metal::mix(_e54, metal::mkfloat3(0.173f, 0.162f, 0.161f), rock_1), metal::mkfloat3(0.73f, 0.81f, 0.87f), _e50);
    metal::float4 _e67 = g.sun;
    float _e70 = sat(metal::dot(n_30, _e67.xyz));
    bool _e72 = no_direct_sun(g);
    sun_2 = _e72 ? 0.0f : _e70;
    bool _e76 = period_has(PERIOD_SUNSET_RIDGES, g);
    float _e78 = sun_2;
    if ((water && _e76) && (_e78 > 0.0f)) {
        metal::float2 dim_1 = metal::cv<metal::float2>(metal::mkuint2(ridge_mask.get_width(), ridge_mask.get_height()));
        metal::float2 uv_11 = ((metal::clamp((h_4.xz / metal::mkfloat2(49152.0f)) + metal::mkfloat2(0.5f), metal::mkfloat2(0.0f), metal::mkfloat2(1.0f)) * (dim_1 - metal::mkfloat2(1.0f))) + metal::mkfloat2(0.5f)) / dim_1;
        metal::float4 _e108 = ridge_mask.sample(repeat_samp, uv_11, metal::level(0.0f));
        float _e114 = sun_2;
        sun_2 = _e114 * (1.0f - (0.97f * _e108.x));
    }
    metal::float3 _e120 = sunColor(g);
    float _e121 = sun_2;
    shade = (albedo_3 * (metal::mkfloat3(0.145f, 0.194f, 0.25f) + (_e120 * _e121))) * (0.73f + (0.39f * variation_1));
    if (_e7 < 0.2f) {
        metal::float3 _e137 = horizon(g);
        float _e140 = sat(-(r_2.y));
        shade = metal::mix(metal::mkfloat3(0.015f, 0.079f, 0.109f), _e137, 0.29f * metal::pow(1.0f - _e140, 3.0f));
    }
    float urban = 1.0f - metal::smoothstep(0.71f, 1.22f, metal::length((h_4.xz - metal::mkfloat2(2160.0f, -2430.0f)) / metal::mkfloat2(1730.0f, 3370.0f)));
    if (((_e7 > 0.2f) && (_e7 < 90.0f)) && (urban > 0.0f)) {
        float _e174 = noise(h_4.xz * 0.013f, noise_tex, repeat_samp);
        float _e178 = noise(h_4.xz * 0.09f, noise_tex, repeat_samp);
        float block = _e174 + (0.38f * _e178);
        metal::float3 paving = metal::mix(metal::mkfloat3(0.071f, 0.117f, 0.104f), metal::mkfloat3(0.262f, 0.269f, 0.271f), metal::smoothstep(0.24f, 0.66f, block));
        metal::float3 _e194 = shade;
        float _e195 = sun_2;
        shade = metal::mix(_e194, paving * (0.31f + (0.61f * _e195)), urban);
    }
    float _e206 = g.climate.x;
    float haze_4 = metal::exp(-(hi) * (0.000092f + (0.00024f * _e206)));
    metal::float3 _e213 = horizon(g);
    metal::float3 _e214 = shade;
    return Bounce {hi, {}, metal::mix(_e213, _e214, haze_4), 1.0f - metal::smoothstep(8200.0f, 12600.0f, hi)};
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
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    Bounce hit_3 = Bounce {12600.0f, {}, metal::mkfloat3(0.0f), 0.0f};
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

metal::float3 water_radiance(
    metal::float3 p_21,
    metal::float3 r_4,
    float dist_4,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e9 = sky_from(p_21, metal::mkfloat3(r_4.x, metal::max(0.018f, r_4.y), r_4.z), g, noise_tex, repeat_samp, twilight_map);
    float _e13 = g.optics.x;
    float _e19 = g.origin.w;
    if ((((_e13 < 0.5f) || (_e19 > 0.5f)) || (dist_4 >= 3900.0f)) || (r_4.y <= 0.0f)) {
        return _e9;
    }
    Bounce _e38 = scene_ray(p_21 + metal::mkfloat3(0.0f, 0.04f, 0.0f), r_4, dist_4 * 0.001f, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_4)));
}

float periodShade(
    metal::float3 p_22,
    float standard,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    bool _e2 = sunset(g);
    if (_e2) {
        return 0.0f;
    }
    bool _e5 = period_has(PERIOD_SUNSET_RIDGES, g);
    if (!(_e5)) {
        return standard;
    }
    metal::float2 dim_2 = metal::cv<metal::float2>(metal::mkuint2(ridge_mask.get_width(), ridge_mask.get_height()));
    metal::float2 uv_12 = ((metal::clamp((p_22.xz / metal::mkfloat2(49152.0f)) + metal::mkfloat2(0.5f), metal::mkfloat2(0.0f), metal::mkfloat2(1.0f)) * (dim_2 - metal::mkfloat2(1.0f))) + metal::mkfloat2(0.5f)) / dim_2;
    metal::float4 _e33 = ridge_mask.sample(repeat_samp, uv_12, metal::level(0.0f));
    return _e33.x;
}

float grove_occlusion(
    metal::float4 c_17,
    metal::float3 p_23,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    bool _e2 = no_direct_sun(g);
    bool _e3 = at_night(g);
    if (_e2 && !(_e3)) {
        return 0.0f;
    }
    float _e12 = g.sun.w;
    float _e16 = periodShade(p_23, (_e12 > 0.5f) ? c_17.x : c_17.y, g, repeat_samp, ridge_mask);
    float _e22 = g.sun.w;
    metal::float2 layers = metal::mkfloat2(_e16, (_e22 > 0.5f) ? c_17.z : c_17.w);
    metal::float4 _e29 = g.origin;
    metal::float4 _e34 = g.eye;
    float dist_14 = metal::length((p_23 - _e29.xyz) - _e34.xyz);
    float reach_6 = metal::smoothstep(360.0f, 620.0f, dist_14) * (1.0f - metal::smoothstep(2880.0f, 4540.0f, dist_14));
    return layers.x + (((1.0f - layers.x) * layers.y) * reach_6);
}

float crown_angle(
    metal::float3 root
) {
    return 6.2831855f * metal::fract(metal::dot(root.xz, metal::mkfloat2(0.12371f, 0.39453f)));
}

float flight_sun(
    metal::float3 local_2,
    const Globals& g,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler
) {
    float blocked_1 = 0.0f;
    uint i_10 = 0u;
    float _e4 = g.canopy_origin.z;
    bool _e7 = no_direct_sun(g);
    if ((_e4 > 0.5f) || _e7) {
        return 1.0f;
    }
    metal::float4 _e12 = g.sun;
    metal::float3 sun_5 = _e12.xyz;
    float depth_3 = -(metal::dot(local_2, sun_5));
    metal::float3 radial_1 = local_2 + (depth_3 * sun_5);
    float _e28 = sq(12.0f + (depth_3 * 0.00465f));
    if (((depth_3 < -12.0f) || (depth_3 > 2200.0f)) || (metal::dot(radial_1, radial_1) > _e28)) {
        return 1.0f;
    }
    metal::float4x4 _e34 = g.light;
    metal::float4 v_27 = _e34 * metal::mkfloat4(local_2, 1.0f);
    metal::float2 uv_13 = (v_27.xy * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f);
    float _e52 = g.controls.w;
    float _e59 = g.power.w;
    float _e67 = g.flap.w;
    float landing = (_e67 < 0.5f) ? (metal::smoothstep(0.9f, 0.995f, _e52) * (1.0f - metal::smoothstep(4.0f, 12.0f, _e59))) : 0.0f;
    float spread = landing * (1.0f - metal::smoothstep(35.0f, 65.0f, depth_3));
    metal::float2 texel = metal::mkfloat2(1.0f) / metal::cv<metal::float2>(metal::mkuint2(shadow_tex.get_width(), shadow_tex.get_height()));
    float baseRadius = metal::clamp((depth_3 * 0.00465f) / 24.0f, 0.00093f, 0.135f);
    metal::float2 foot_2 = texel * metal::mix(0.73f, 1.42f, metal::smoothstep(1.0f, 9.0f, depth_3));
    metal::float2 discRadius = metal::mkfloat2(metal::clamp((depth_3 * 0.00465f) / 24.0f, 0.0f, 0.135f));
    metal::float2 radius_1 = metal::mix(metal::mkfloat2(baseRadius), metal::max(foot_2, discRadius), spread);
    float z = v_27.z - metal::mix(0.000037f, (texel.y < 0.001f) ? 0.000008f : 0.000037f, spread);
    float _e123 = g.optics.x;
    if (_e123 < 0.0f) {
        if (metal::any(metal::abs(uv_13 - metal::mkfloat2(0.5f)) >= metal::mkfloat2(0.499f))) {
            return 1.0f;
        }
        float _e137 = shadow_tex.sample_compare(shadow_sampler, uv_13, z);
        return metal::mix(_e137, 1.0f, metal::smoothstep(300.0f, 640.0f, depth_3));
    }
    uint count_2 = ((depth_3 > 65.0f) || (spread > 0.0f)) ? 9u : 5u;
    bool loop_init_4 = true;
    while(true) {
        if (!loop_init_4) {
            uint _e202 = i_10;
            i_10 = _e202 + 1u;
        }
        loop_init_4 = false;
        uint _e153 = i_10;
        if (_e153 < count_2) {
        } else {
            break;
        }
        {
            type_18 disc_1 = type_18 {metal::mkfloat2(0.0f), metal::mkfloat2(0.66f, 0.22f), metal::mkfloat2(-0.66f, -0.22f), metal::mkfloat2(-0.22f, 0.66f), metal::mkfloat2(0.22f, -0.66f), metal::mkfloat2(0.44f, 0.77f), metal::mkfloat2(-0.44f, -0.77f), metal::mkfloat2(-0.77f, 0.44f), metal::mkfloat2(0.77f, -0.44f)};
            uint _e182 = i_10;
            metal::float2 tap = uv_13 + (disc_1.inner[_e182] * radius_1);
            if (metal::all(metal::abs(tap - metal::mkfloat2(0.5f)) < metal::mkfloat2(0.499f))) {
                float _e196 = shadow_tex.sample_compare(shadow_sampler, tap, z);
                float _e199 = blocked_1;
                blocked_1 = _e199 + (1.0f - _e196);
            }
        }
        LOOP_IS_BOUNDED
    }
    float _e204 = blocked_1;
    return 1.0f - ((_e204 / static_cast<float>(count_2)) * (1.0f - metal::smoothstep(640.0f, 2200.0f, depth_3)));
}

float town_sun(
    metal::float3 p_24,
    float dist_5,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    bool _e2 = no_direct_sun(g);
    if (_e2) {
        return 1.0f;
    }
    if ((dist_5 > 3250.0f) || metal::any(metal::abs(p_24.xz) >= metal::mkfloat2(24576.0f))) {
        return 1.0f;
    }
    metal::uint2 cell_1 = metal::cv<metal::uint2>((p_24.xz + metal::mkfloat2(24576.0f)) / metal::mkfloat2(64.0f));
    float _e30 = blocks[cell_1.x + (768u * cell_1.y)].z;
    uint limits = static_cast<uint>(_e30);
    float _e39 = g.sun.w;
    uint packed_1 = (_e39 > 0.5f) ? (limits & 4095u) : (limits >> 12u);
    if (p_24.y >= (static_cast<float>(packed_1) - 8.0f)) {
        return 1.0f;
    }
    metal::float4 _e57 = g.sun;
    CityHit _e60 = city_query(p_24 + metal::mkfloat3(0.0f, 0.12f, 0.0f), _e57.xyz, 1150.0f, true, g, nativeScene, surfaceColors, _buffer_sizes);
    return 1.0f - ((0.94f * (1.0f - metal::smoothstep(0.84f * 1150.0f, 1150.0f, _e60.d))) * (1.0f - metal::smoothstep(2250.0f, 3250.0f, dist_5)));
}

metal::float4 leaf_space(
    metal::float3 p_25,
    const Globals& g
) {
    metal::float4 _e3 = g.sun;
    metal::float3 sun_6 = _e3.xyz;
    metal::float3 right_1 = metal::normalize(metal::cross(sun_6, metal::mkfloat3(0.0f, 1.0f, 0.0f)));
    metal::float3 up = metal::cross(right_1, sun_6);
    metal::float3 q_15 = metal::mkfloat3(metal::dot(right_1, p_25), metal::dot(up, p_25), metal::dot(sun_6, p_25));
    metal::float4 _e18 = g.leaf_center;
    metal::float3 delta_1 = q_15 - _e18.xyz;
    return metal::mkfloat4(delta_1.xy / metal::mkfloat2(768.0f), 0.5f - (delta_1.z / 4096.0f), 1.0f);
}

float canopy_visibility(
    metal::float3 p_26,
    float dist_6,
    metal::float3 owner,
    const Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> leafDepth
) {
    float _e6 = g.optics.x;
    float _e19 = g.origin.w;
    bool _e23 = no_direct_sun(g);
    if (((((_e6 < 0.0f) || (dist_6 >= 620.0f)) || (p_26.y > 1450.0f)) || (_e19 > 0.5f)) || _e23) {
        return 1.0f;
    }
    metal::float4 _e26 = leaf_space(p_26, g);
    metal::float2 uv_14 = (_e26.xy * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f);
    bool tree = owner.x < 100000.0f;
    float bias = tree ? metal::clamp(metal::abs(p_26.y - owner.y) * 0.64f, 1.25f, 9.0f) : 0.35f;
    float light_4 = leafDepth.sample_compare(shadow_sampler, uv_14, _e26.z - (bias / 4096.0f));
    return 1.0f - (((tree ? 0.53f : 0.82f) * (1.0f - light_4)) * (1.0f - metal::smoothstep(360.0f, 620.0f, dist_6)));
}

metal::float3 lamp_irradiance(
    metal::float3 p_27,
    metal::float3 n_6,
    bool wall,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    float pool = 0.0f;
    uint j = 0u;
    if ((!(wall) && (p_27.y > 100.0f)) || metal::any(metal::abs(p_27.xz) >= metal::mkfloat2(24576.0f))) {
        return metal::mkfloat3(0.0f);
    }
    metal::uint2 tile_1 = metal::cv<metal::uint2>((p_27.xz + metal::mkfloat2(24576.0f)) / metal::mkfloat2(64.0f));
    metal::float4 h_5 = blocks[tile_1.x + (768u * tile_1.y)];
    uint first = static_cast<uint>(h_5.x) + (3u * static_cast<uint>(h_5.y));
    uint count_3 = static_cast<uint>(metal::rint(metal::fract(h_5.y) * 256.0f));
    bool loop_init_5 = true;
    while(true) {
        if (!loop_init_5) {
            uint _e138 = j;
            j = _e138 + 1u;
        }
        loop_init_5 = false;
        uint _e50 = j;
        if (_e50 < count_3) {
        } else {
            break;
        }
        {
            uint _e53 = j;
            metal::float4 lamp_1 = blocks[first + _e53];
            metal::float3 delta_2 = lamp_1.xyz - p_27;
            if (wall) {
                float r2_ = metal::dot(delta_2.xz, delta_2.xz);
                if (r2_ >= 1156.0f) {
                    continue;
                }
                float _e71 = sat(metal::dot(n_6.xz, delta_2.xz) * metal::rsqrt(metal::max(0.01f, r2_)));
                float pole = lamp_1.y - lamp_1.w;
                float reach_7 = 4.0f * (pole + metal::min(12.0f, metal::sqrt(1156.0f - r2_)));
                float _e87 = sat((p_27.y - lamp_1.w) / reach_7);
                float fade = (1.0f - _e87) * (1.0f - metal::smoothstep(0.28f, 1.0f, _e87));
                float _e110 = pool;
                pool = _e110 + ((((_e71 * (1.0f - metal::smoothstep(225.0f, 1156.0f, r2_))) * fade) * 26.0f) / ((36.0f + r2_) + (pole * pole)));
                continue;
            }
            float d2_ = metal::dot(delta_2, delta_2);
            float _e118 = sat(metal::dot(n_6, delta_2) * metal::rsqrt(metal::max(0.01f, d2_)));
            float _e135 = pool;
            pool = _e135 + ((((_e118 * (1.0f - metal::smoothstep(225.0f, 1156.0f, d2_))) * metal::smoothstep(-12.0f, 1.0f, delta_2.y)) * 26.0f) / (36.0f + d2_));
        }
        LOOP_IS_BOUNDED
    }
    float _e140 = pool;
    return metal::min(_e140, 0.6f) * metal::mkfloat3(1.0f, 0.5f, 0.18f);
}

metal::float3 street_lux(
    metal::float3 p_28,
    metal::float3 n_7,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e3 = lamp_irradiance(p_28, n_7, false, blocks, _buffer_sizes);
    return _e3;
}

metal::float3 street_contact(
    metal::float3 p_29,
    float dist_7,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    float visibility = 1.0f;
    float paved = 0.0f;
    float planted = 0.0f;
    uint j_1 = 0u;
    if (((dist_7 > 2400.0f) || (p_29.y > 126.0f)) || metal::any(metal::abs(p_29.xz) >= metal::mkfloat2(24576.0f))) {
        return metal::mkfloat3(1.0f, 0.0f, 0.0f);
    }
    metal::uint2 tile_2 = metal::cv<metal::uint2>((p_29.xz + metal::mkfloat2(24576.0f)) / metal::mkfloat2(64.0f));
    metal::float4 h_6 = blocks[tile_2.x + (768u * tile_2.y)];
    bool loop_init_6 = true;
    while(true) {
        if (!loop_init_6) {
            uint _e183 = j_1;
            j_1 = _e183 + 1u;
        }
        loop_init_6 = false;
        uint _e43 = j_1;
        if (_e43 < static_cast<uint>(h_6.y)) {
        } else {
            break;
        }
        {
            uint _e50 = j_1;
            uint index_3 = static_cast<uint>(h_6.x) + (3u * _e50);
            metal::float4 b_7 = blocks[index_3];
            float _e61 = blocks[index_3 + 2u].w;
            if (_e61 < 0.0f) {
                continue;
            }
            metal::float4 halfSize = blocks[index_3 + 1u];
            metal::float2 u_6 = metal::mkfloat2(b_7.w, halfSize.w);
            metal::float2 q_16 = p_29.xz - b_7.xz;
            metal::float2 along = metal::mkfloat2(metal::dot(q_16, u_6), metal::dot(q_16, metal::mkfloat2(-(u_6.y), u_6.x)));
            metal::float2 gap = metal::max(metal::abs(along) - halfSize.xz, metal::mkfloat2(0.0f));
            float above_1 = (p_29.y - b_7.y) - halfSize.y;
            float below = (b_7.y - halfSize.y) - p_29.y;
            float weight = (1.0f - metal::smoothstep(0.0f, 1.2f, above_1)) * (1.0f - metal::smoothstep(1.0f, 4.0f, below));
            float edge_3 = metal::max(gap.x, gap.y);
            float key = metal::fract(metal::dot(b_7.xz, metal::mkfloat2(0.1721f, 0.2941f)));
            float apron = ((halfSize.y > 6.0f) || (metal::min(halfSize.x, halfSize.z) > 10.0f)) ? (3.85f + (key * 0.78f)) : (1.22f + (key * 0.94f));
            float path_1 = (1.0f - metal::smoothstep(apron - 0.25f, apron + 0.31f, edge_3)) * weight;
            float _e144 = paved;
            paved = metal::max(_e144, path_1);
            float width_1 = 2.46f + (key * 0.97f);
            float garden = (1.0f - metal::smoothstep(width_1 - 0.38f, width_1, edge_3)) * weight;
            float _e156 = planted;
            planted = metal::max(_e156, garden * (0.52f + (0.48f * key)));
            float reach_8 = metal::clamp(halfSize.y * 0.49f, 1.65f, 4.99f);
            float _e169 = visibility;
            float _e174 = sat(metal::length(gap) / reach_8);
            float _e177 = sq(1.0f - _e174);
            visibility = metal::min(_e169, 1.0f - ((0.61f * weight) * _e177));
        }
        LOOP_IS_BOUNDED
    }
    float _e185 = visibility;
    float _e186 = paved;
    float _e187 = planted;
    return metal::mix(metal::mkfloat3(_e185, _e186, _e187), metal::mkfloat3(1.0f, 0.0f, 0.0f), metal::smoothstep(1480.0f, 2400.0f, dist_7));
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
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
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
    Bounce _e41 = scene_ray(o_3, ray_6, fp_2, dist_15, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(background, _e41.rgb, _e41.weight * (1.0f - metal::smoothstep(2350.0f, 3200.0f, dist_15)));
}

float fuselage_sun(
    metal::float3 p_31,
    metal::float3 n_9,
    float nl,
    const Globals& g,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler
) {
    bool _e3 = no_direct_sun(g);
    if (_e3) {
        return 1.0f;
    }
    float pitch_1 = 24.0f / static_cast<float>(metal::mkuint2(shadow_tex.get_width(), shadow_tex.get_height()).x);
    metal::float4x4 _e13 = g.light;
    metal::float4 v_28 = _e13 * metal::mkfloat4(p_31 + ((n_9 * pitch_1) * (1.14f - (0.55f * nl))), 1.0f);
    metal::float2 uv_15 = metal::mkfloat2(0.5f) + (v_28.xy * metal::mkfloat2(0.5f, -0.5f));
    float bias_1 = (0.061f + ((pitch_1 * 0.68f) / metal::max(0.099f, nl))) / 2249.99f;
    float lit_4 = shadow_tex.sample_compare(shadow_sampler, uv_15, v_28.z - bias_1);
    return metal::smoothstep(0.08f, 0.92f, lit_4);
}

metal::float2 reliefAny(
    metal::float3 rayStart_5,
    metal::float3 rayVector_5,
    float rayBound_5,
    float rayBias_5,
    metal::raytracing::primitive_acceleration_structure nativeRelief
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_5;
    r.direction = rayVector_5;
    r.min_distance = rayBias_5;
    r.max_distance = metal::max(rayBound_5, rayBias_5 + 0.001f);
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(true);
    auto hit = tracer.intersect(r, nativeRelief);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_5, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

float ridge_eclipse(
    metal::float3 p_32,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    bool _e1 = no_direct_sun(g);
    float _e5 = g.optics.x;
    bool _e8 = sunset(g);
    if (_e1 || ((_e5 < 0.0f) && !(_e8))) {
        return 0.0f;
    }
    bool _e13 = sunset(g);
    if (!(_e13)) {
        metal::int2 cell_2 = metal::cv<metal::int2>(metal::floor((p_32.xz + metal::mkfloat2(2048.0f, 7168.0f)) / metal::mkfloat2(64.0f)));
        if (metal::all(cell_2 >= metal::mkint2(0)) && metal::all(cell_2 < metal::mkint2(128))) {
            float _e38 = g.canopy_origin.x;
            metal::float4 h_7 = blocks[(static_cast<uint>(_e38) - 16384u) + static_cast<uint>(cell_2.x + (128 * cell_2.y))];
            float _e57 = g.sun.w;
            if (p_32.y >= ((_e57 > 0.5f) ? h_7.x : h_7.y)) {
                return 0.0f;
            }
        }
    }
    metal::float2 dim_3 = metal::cv<metal::float2>(metal::mkuint2(ridge_mask.get_width(), ridge_mask.get_height()));
    metal::float2 uv_16 = ((metal::clamp((p_32.xz / metal::mkfloat2(49152.0f)) + metal::mkfloat2(0.5f), metal::mkfloat2(0.0f), metal::mkfloat2(1.0f)) * (dim_3 - metal::mkfloat2(1.0f))) + metal::mkfloat2(0.5f)) / dim_3;
    metal::float4 _e89 = ridge_mask.sample(repeat_samp, uv_16, metal::level(0.0f));
    metal::float3 occlusion = _e89.xyz;
    float _e96 = g.sun.w;
    bool _e101 = sunset(g);
    return _e101 ? occlusion.x : ((_e96 > 0.5f) ? occlusion.y : occlusion.z);
}

float building_eclipse(
    metal::float3 p_33,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    float _e1 = ridge_eclipse(p_33, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    float _e7 = g.optics.x;
    if ((_e1 <= 0.0f) || (_e7 < 0.5f)) {
        return _e1;
    }
    float _e14 = bed(p_33.xz, height_tex);
    float rise_1 = p_33.y - metal::max(0.0f, _e14);
    if (rise_1 <= 1.5f) {
        return _e1;
    }
    metal::float4 _e26 = g.sun;
    metal::float2 _e30 = reliefAny(p_33 + metal::mkfloat3(0.0f, 1.55f, 0.0f), _e26.xyz, 12741.0f, 16.0f, nativeRelief);
    float shadow_2 = (_e30.y >= 0.0f) ? 1.0f : 0.0f;
    return metal::mix(_e1, shadow_2, metal::smoothstep(1.5f, 7.5f, rise_1));
}

Bounce reefHit(
    metal::float3 o_2,
    metal::float3 r_5,
    float limit_4,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    float _e6 = g.optics.x;
    if (_e6 > 0.5f) {
        metal::float2 _e10 = nativeHit(o_2, r_5, limit_4, 0.035f, nativeScene);
        metal::float4 _e15 = material(_e10.y, surfaceColors, _buffer_sizes);
        if ((_e10.y >= 0.0f) && (_e15.w < 0.0f)) {
            metal::float4 _e22 = material(_e10.y, surfaceColors, _buffer_sizes);
            return Bounce {_e10.x, {}, _e22.xyz, 1.0f};
        }
    }
    return Bounce {limit_4, {}, metal::mkfloat3(0.0f), 0.0f};
}

float crown_sun(
    metal::float3 p_34,
    float dist_8,
    const Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> leafDepth
) {
    float _e4 = canopy_visibility(p_34, dist_8, metal::mkfloat3(1000000.0f), g, shadow_sampler, leafDepth);
    return _e4;
}

float detail_sun(
    metal::float3 p_35,
    float dist_9,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {
    bool _e2 = no_direct_sun(g);
    if (_e2) {
        return 1.0f;
    }
    float _e7 = g.optics.x;
    float _e16 = g.origin.w;
    if (((_e7 < 0.5f) || (dist_9 > 1650.0f)) || (_e16 > 0.5f)) {
        return 1.0f;
    }
    metal::float4 _e25 = g.pavement.inner[0];
    bool field_1 = metal::all(metal::abs(p_35.xz - _e25.xy) < metal::mkfloat2(850.0f, 2580.0f));
    bool inland_1 = (((p_35.x > 3500.0f) && (p_35.x < 10200.0f)) && (p_35.z < -500.0f)) && (p_35.z > -8600.0f);
    if (!(field_1) && !(inland_1)) {
        if ((p_35.y > 12.0f) || (p_35.y < -9.0f)) {
            return 1.0f;
        }
        metal::float2 q_17 = p_35.xz;
        if (!(((((metal::all(metal::abs(q_17 - metal::mkfloat2(3770.0f, 21620.0f)) < metal::mkfloat2(320.0f, 425.0f)) || metal::all(metal::abs(q_17 - metal::mkfloat2(1685.0f, 11210.0f)) < metal::mkfloat2(480.0f, 250.0f))) || metal::all(metal::abs(q_17 - metal::mkfloat2(3050.0f, 9196.0f)) < metal::mkfloat2(480.0f, 270.0f))) || metal::all(metal::abs(q_17 - metal::mkfloat2(-2165.0f, -4003.0f)) < metal::mkfloat2(520.0f, 300.0f))) || metal::all(metal::abs(q_17 - metal::mkfloat2(2175.0f, -8190.0f)) < metal::mkfloat2(490.0f, 490.0f))))) {
            return 1.0f;
        }
    }
    metal::float4 _e119 = g.sun;
    metal::float3 sun_7 = _e119.xyz;
    metal::float2 _e130 = nativeAny(p_35 + (sun_7 * 0.017f), sun_7, field_1 ? 495.0f : 190.0f, field_1 ? 0.58f : 0.07f, nativeScene);
    return 1.0f - ((0.97f * ((_e130.y >= 0.0f) ? 1.0f : 0.0f)) * (1.0f - metal::smoothstep(1180.0f, 1650.0f, dist_9)));
}

metal::float3 district_normal(
    metal::float3 raw,
    metal::float3 p_36,
    bool relative,
    const Globals& g
) {
    metal::float3 _e3 = metal::dfdy(p_36);
    metal::float3 _e4 = metal::dfdx(p_36);
    metal::float3 f_6 = metal::cross(_e3, _e4);
    if (metal::all(metal::abs(raw - metal::mkfloat3(0.6f, -0.8f, 0.0f)) < metal::mkfloat3(0.0001f))) {
        metal::float3 normal_2 = f_6 * metal::rsqrt(metal::max(0.000000000000000001f, metal::dot(f_6, f_6)));
        metal::float4 _e24 = g.eye;
        metal::float4 _e28 = g.origin;
        return (metal::dot(normal_2, relative ? -(p_36) : ((_e24.xyz + _e28.xyz) - p_36)) >= 0.0f) ? normal_2 : -(normal_2);
    }
    return metal::normalize(raw);
}

metal::float3 park_turf(
    metal::float2 p_37,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e5 = noise(p_37 * 0.012f, noise_tex, repeat_samp);
    float _e10 = noise((p_37 * 0.029f) + metal::mkfloat2(_e5 * 1.7f), noise_tex, repeat_samp);
    float _e13 = noise(p_37 * 0.13f, noise_tex, repeat_samp);
    float _e18 = noise(p_37 * 0.69f, noise_tex, repeat_samp);
    float _e24 = noise(p_37 * 2.7f, noise_tex, repeat_samp);
    float lawn = ((_e13 * 0.54f) + (_e18 * 0.31f)) + (0.15f * _e24);
    metal::float3 leaf_1 = metal::mix(metal::mkfloat3(0.031f, 0.071f, 0.021f), metal::mkfloat3(0.148f, 0.183f, 0.055f), metal::smoothstep(0.23f, 0.81f, _e10));
    return leaf_1 * (0.66f + (0.68f * lawn));
}

metal::float3 neighbourhood(
    metal::float3 c_18,
    metal::float3 p_38,
    float fp_3,
    metal::float3 n_10,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if ((((p_38.x < 530.0f) || (p_38.x > 4100.0f)) || (p_38.z < -5440.0f)) || (p_38.z > 6770.0f)) {
        return c_18;
    }
    metal::float2 edge_4 = metal::abs((p_38.xz - metal::mkfloat2(2170.0f, -2410.0f)) / metal::mkfloat2(1560.0f, 2660.0f));
    float city = ((1.0f - metal::smoothstep(0.76f, 1.08f, metal::length(edge_4))) * metal::smoothstep(7.0f, 17.0f, p_38.y)) * (1.0f - metal::smoothstep(42.0f, 78.0f, p_38.y));
    float _e53 = noise(p_38.xz * 0.011f, noise_tex, repeat_samp);
    float _e56 = noise((p_38.xz * 0.053f) + metal::mkfloat2(_e53), noise_tex, repeat_samp);
    metal::float2 _e59 = rotate(p_38.xz, 0.73f);
    float _e64 = noise(_e59 * metal::mkfloat2(0.11f, 0.29f), noise_tex, repeat_samp);
    metal::float3 verge = metal::mix(metal::mkfloat3(0.032f, 0.071f, 0.026f), metal::mkfloat3(0.25f, 0.227f, 0.104f), metal::smoothstep(0.26f, 0.83f, (0.67f * _e56) + (0.33f * _e64)));
    metal::float2 park = (p_38.xz - metal::mkfloat2(2390.0f, -3220.0f)) / metal::mkfloat2(205.0f, 145.0f);
    float turfBlend = 1.0f - metal::smoothstep(0.99f, 1.19f, metal::length(park));
    metal::float3 ground = metal::mix(c_18, verge, city * 0.61f);
    if (turfBlend > 0.0f) {
        metal::float3 _e103 = park_turf(p_38.xz, noise_tex, repeat_samp);
        return metal::mix(ground, _e103, turfBlend);
    }
    return ground;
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
        metal::float2 spacing = promenade ? (flagstone ? metal::mkfloat2(0.51f, 0.88f) : metal::mkfloat2(0.65f, 1.1f)) : (brick ? metal::mkfloat2(1.72f, 2.31f) : metal::mkfloat2(0.88f, 1.37f));
        tile = st * spacing;
        float _e53 = tile.y;
        float _e60 = tile.x;
        tile.x = _e60 + (0.5f * metal::fract(metal::floor(_e53) * 0.5f));
        metal::float2 _e62 = tile;
        metal::float2 seam = metal::abs(metal::fract(_e62) - metal::mkfloat2(0.5f));
        float _e72 = curb_line(metal::min(seam.x, seam.y), 0.027f, fp_4);
        float grout = 0.31f * _e72;
        float _e84 = curb_line((metal::abs(st.y) - (a_7.z * 0.5f)) - 0.13f, 0.13f, fp_4);
        if (metal::abs(a_7.z - 8.5f) < 0.01f) {
            float _e96 = curb_line(metal::abs(st.y) - 3.55f, 0.25f, fp_4);
            float _e102 = curb_line(metal::abs(st.y) - 3.05f, 0.07f, fp_4);
            float _e112 = curb_line(metal::fract(st.x / 11.0f) - 0.5f, 0.011f, fp_4 / 11.0f);
            metal::float3 stone_1 = metal::mix(metal::mkfloat3(0.441f, 0.453f, 0.435f), metal::mkfloat3(0.139f, 0.158f, 0.173f), _e96);
            return metal::mix(stone_1, metal::mkfloat3(0.58f, 0.341f, 0.175f), _e102) * (((0.91f + (0.16f * grain_1)) + (0.09f * _e16)) - (near_1 * (grout + (0.23f * _e112))));
        }
        metal::float3 paving_1 = promenade ? (flagstone ? metal::mkfloat3(0.506f, 0.437f, 0.326f) : metal::mkfloat3(0.425f, 0.43f, 0.414f)) : (brick ? metal::mkfloat3(0.36f, 0.235f, 0.172f) : metal::mkfloat3(0.446f, 0.423f, 0.361f));
        float _e168 = curb_line((metal::abs(st.y) - (a_7.z * 0.5f)) + 0.52f, 0.126f, fp_4);
        metal::float3 c_26 = paving_1 * (((0.87f + (0.18f * grain_1)) + (0.12f * _e16)) + (near_1 * ((0.16f * _e84) - grout)));
        return metal::mix(c_26, metal::mkfloat3(0.733f, 0.528f, 0.222f), (_e168 * near_1) * (promenade ? 0.79f : 0.19f));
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
    color_4 = minor ? metal::mkfloat3(0.173f, 0.175f, 0.171f) : metal::mkfloat3(0.122f, 0.138f, 0.152f);
    if (quay) {
        color_4 = metal::mkfloat3(0.132f, 0.142f, 0.145f);
    }
    if (narrow && !(minor)) {
        color_4 = metal::mkfloat3(0.152f, 0.144f, 0.126f);
    }
    if (minor) {
        metal::float2 cobble = metal::fract(st * metal::mkfloat2(1.87f, 2.45f));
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
        color_4 = metal::mix(_e313, quay ? metal::mkfloat3(0.085f, 0.239f, 0.174f) : metal::mkfloat3(0.327f, 0.096f, 0.069f), 0.66f * bike);
    }
    float repair = 1.0f - metal::smoothstep(0.91f, 1.01f, metal::abs(metal::fract((st.x * 0.028f) + (0.009f * grain_1)) - 0.5f) * 2.0f);
    metal::float3 _e351 = color_4;
    color_4 = _e351 * (1.0f - (((0.115f * near_1) * repair) * metal::step(0.69f, _e16)));
    float _e361 = noise((st * metal::mkfloat2(0.041f, 0.76f)) + metal::mkfloat2(0.26f * _e16), noise_tex, repeat_samp);
    float _e370 = noise(metal::floor(st * metal::mkfloat2(0.054f, 0.34f)) + metal::mkfloat2(0.047f), noise_tex, repeat_samp);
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
                color_4 = metal::mix(_e438, metal::mkfloat3(0.31f, 0.145f, 0.088f), 0.38f);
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
        color_4 = metal::mix(_e483, metal::mkfloat3(0.94f, 0.94f, 0.86f), _e490);
        metal::float3 _e492 = color_4;
        float _e497 = center_2;
        color_4 = metal::mix(_e492, metal::mkfloat3(0.98f, 0.66f, 0.14f), _e497 * fresh);
    }
    metal::float3 _e500 = color_4;
    return _e500;
}

metal::float3 window_sky(
    metal::float3 p_40,
    metal::float3 dir_1,
    float exposure,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float4 _e5 = g.sun;
    float _e8 = sat(metal::dot(dir_1, _e5.xyz));
    float disc_2 = ((0.454f * metal::pow(_e8, 23.0f)) + (0.81f * metal::pow(_e8, 162.0f))) + (1.02f * metal::pow(_e8, 920.0f));
    metal::float3 _e25 = sky_from(p_40, dir_1, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 _e26 = sunColor(g);
    float _e28 = sat(exposure);
    return metal::max(metal::mkfloat3(0.0f), _e25 - ((_e26 * disc_2) * (1.0f - _e28)));
}

float water_light(
    float exposure_1
) {
    return metal::mix(0.18f, 1.0f, metal::smoothstep(0.045f, 0.83f, exposure_1));
}

metal::float3 facade_glass(
    metal::float3 p_41,
    metal::float3 n_11,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 environment = {};
    float ridge = -2.0f;
    int i_11 = 0;
    metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
    bool _e18 = no_direct_sun(g);
    metal::float4 _e21 = g.sun;
    float _e24 = sat(metal::dot(n_11, _e21.xyz));
    float exposure_2 = _e18 ? 0.0f : (light * _e24);
    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);
    environment = _e28;
    float _e33 = g.optics.x;
    bool _e40 = afterglow(g);
    if (((_e33 > 0.5f) && (ray_9.y > 0.025f)) && !(_e40)) {
        metal::float3 _e52 = wind_coord(p_41 + (ray_9 * metal::max(1.0f, (2450.0f - p_41.y) / ray_9.y)), g);
        float _e53 = mass(_e52, noise_tex, repeat_samp);
        metal::float3 _e54 = environment;
        float _e62 = g.sun.w;
        float _e73 = g.climate.x;
        environment = metal::mix(_e54, metal::mkfloat3(0.69f, 0.74f, 0.79f) * (0.44f + (0.56f * _e62)), 0.64f * metal::smoothstep(0.43f, 0.68f, _e53 + (0.035f * _e73)));
    }
    float blend_1 = metal::smoothstep(-0.04f, 0.06f, ray_9.y);
    float _e88 = g.optics.x;
    float _e94 = g.optics.x;
    float _e100 = g.origin.w;
    if ((_e88 >= 0.0f) && ((_e94 < 0.5f) || (_e100 > 0.5f))) {
        bool loop_init_7 = true;
        while(true) {
            if (!loop_init_7) {
                int _e135 = i_11;
                i_11 = _e135 + 1;
            }
            loop_init_7 = false;
            int _e109 = i_11;
            if (_e109 < 3) {
            } else {
                break;
            }
            {
                int _e116 = i_11;
                float d_10 = metal::mkfloat3(420.0f, 2250.0f, 6380.0f)[_e116];
                float _e118 = ridge;
                float _e127 = bed(p_41.xz + (metal::normalize(ray_9.xz + metal::mkfloat2(0.00001f)) * d_10), height_tex);
                ridge = metal::max(_e118, (metal::max(_e127, 0.0f) - p_41.y) / d_10);
            }
            LOOP_IS_BOUNDED
        }
        float slope_3 = ray_9.y / metal::max(metal::length(ray_9.xz), 0.001f);
        metal::float3 _e147 = environment;
        float _e148 = ridge;
        float _e151 = ridge;
        environment = metal::mix(metal::mkfloat3(0.073f, 0.112f, 0.12f), _e147, metal::smoothstep(_e148 - 0.017f, _e151 + 0.017f, slope_3));
    } else {
        if (ray_9.y < 0.0f) {
            metal::float3 _e163 = environment;
            environment = metal::mix(metal::mkfloat3(0.042f, 0.097f, 0.105f), _e163, blend_1);
        }
    }
    metal::float3 _e165 = environment;
    metal::float3 _e166 = city_reflection(p_41, n_11, ray_9, fp_5, _e165, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    float _e169 = sat(metal::abs(metal::dot(eyeRay, n_11)));
    float fresnel = 0.055f + (0.945f * metal::pow(1.0f - _e169, 5.0f));
    metal::float4 _e180 = g.sun;
    float _e183 = sat(metal::dot(ray_9, _e180.xyz));
    float gloss_1 = _e18 ? 0.0f : metal::pow(_e183, 1650.0f / (1.0f + (metal::min(fp_5, 3.0f) * 2.0f)));
    float _e198 = g.sun.w;
    metal::float3 back = (tint_3 * (0.28f + (0.23f * _e198))) + metal::mkfloat3(0.009f, 0.016f, 0.021f);
    float clear_3 = 1.0f - metal::smoothstep(0.049f, 0.084f, tint_3.x);
    float _e226 = g.optics.x;
    float faceWeight = (_e226 > 0.5f) ? (0.25f + (0.39f * clear_3)) : (0.15f + (0.18f * clear_3));
    float _e235 = twilight(g);
    metal::float3 _e250 = sunColor(g);
    metal::float4 _e257 = g.sun;
    metal::float3 glass_2 = metal::mix(back * (0.5f + (0.71f * exposure_2)), _e166 * (1.0f - (_e235 * (0.43f - (0.52f * metal::smoothstep(0.0f, 0.46f, exposure_2))))), metal::mix(faceWeight, 0.965f, fresnel)) + (((((_e250 * gloss_1) * light) * metal::smoothstep(0.0f, 0.07f, metal::dot(n_11, _e257.xyz))) * (0.69f + (1.6f * fresnel))) * blend_1);
    if (framed) {
        float _e276 = g.sun.w;
        float _e279 = sq(1.0f - _e276);
        float occupied = metal::smoothstep(0.103f, 0.131f, tint_3.x) * _e279;
        return glass_2 + ((metal::mkfloat3(0.63f, 0.34f, 0.14f) * occupied) * (1.0f - fresnel));
    }
    metal::float2 cells = metal::mkfloat2((metal::abs(n_11.x) > metal::abs(n_11.z)) ? p_41.z : p_41.x, p_41.y) / metal::mkfloat2(2.55f, 3.35f);
    metal::float2 joint = metal::abs(metal::fract(cells) - metal::mkfloat2(0.5f));
    float _e313 = curb_line(joint.x, 0.009f, fp_5 / 2.55f);
    float _e318 = curb_line(joint.y, 0.009f, fp_5 / 3.35f);
    float mullion = metal::max(_e313, _e318);
    return metal::mix(glass_2, metal::mkfloat3(0.024f, 0.036f, 0.051f), (0.67f * mullion) * (1.0f - metal::smoothstep(0.15f, 0.56f, fp_5)));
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
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_19 = {};
    metal::float2 uv_3 = {};
    metal::float2 w = metal::mkfloat2(0.355f, 0.313f);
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
        metal::float2 gap_1 = metal::abs(metal::fract(uv_17) - metal::mkfloat2(0.5f));
        float _e34 = curb_line(metal::min(gap_1.x, gap_1.y), 0.009f, fp_6 * 0.24f);
        metal::float3 _e35 = c_19;
        float _e37 = noise(metal::floor(uv_17), noise_tex, repeat_samp);
        float _e45 = noise(p_42.xz * 1.35f, noise_tex, repeat_samp);
        return _e35 * (((0.93f + (0.09f * _e37)) + (0.05f * _e45)) - ((0.23f * _e34) * (1.0f - metal::smoothstep(0.15f, 1.6f, fp_6))));
    }
    if (k_6 == 67.0f) {
        metal::float2 _e63 = rotate(p_42.xz, 0.06f);
        uv_3 = _e63 * metal::mkfloat2(1.14f, 2.6f);
        float _e71 = uv_3.y;
        float _e77 = uv_3.x;
        uv_3.x = _e77 + (0.5f * metal::fmod(metal::floor(_e71), 2.0f));
        metal::float2 _e79 = uv_3;
        metal::float2 gap_2 = metal::abs(metal::fract(_e79 + metal::mkfloat2(0.5f)) - metal::mkfloat2(0.5f));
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
        metal::float2 uv_18 = _e139 * metal::mkfloat2(0.74f, 1.57f);
        metal::float2 joint_1 = metal::abs(metal::fract(uv_18) - metal::mkfloat2(0.5f));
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
        float _e209 = noise((p_42.xz * 0.092f) + metal::mkfloat2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413f) - metal::mkfloat2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::mkfloat3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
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
        metal::float3 river = _e285 ? metal::mkfloat3(0.031f, 0.017f, 0.039f) : metal::mkfloat3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
    float near_2 = 1.0f - metal::smoothstep(0.35f, 1.8f, fp_6);
    if (((k_6 >= 1.0f) && (k_6 <= 5.0f)) && (metal::abs(n_12.y) < 0.58f)) {
        metal::float2 tangent = metal::normalize(metal::mkfloat2(n_12.z, -(n_12.x)) + metal::mkfloat2(0.00001f));
        float u_7 = metal::dot(p_42.xz, tangent);
        metal::float2 pitch_2 = (k_6 == 3.0f) ? metal::mkfloat2(4.25f, 3.19f) : metal::mkfloat2(2.45f, 3.63f);
        float _e366 = curb_line(metal::fract((p_42.y / 14.3f) + 0.028f) - 0.5f, 0.058f, fp_6 / 14.3f);
        float _e379 = curb_line(metal::fract(u_7 / (pitch_2.x * 2.0f)) - 0.5f, 0.071f, fp_6 / (pitch_2.x * 2.0f));
        metal::float2 cells_1 = metal::mkfloat2(u_7, p_42.y) / pitch_2;
        metal::float2 panes = metal::abs(metal::fract(cells_1) - metal::mkfloat2(0.5f));
        if (k_6 == 2.0f) {
            w = metal::mkfloat2(0.332f, 0.31f);
        }
        if (k_6 == 3.0f) {
            w = metal::mkfloat2(0.211f, 0.246f);
        }
        if (k_6 == 4.0f) {
            w = metal::mkfloat2(0.286f, 0.32f);
        }
        if (k_6 == 5.0f) {
            w = metal::mkfloat2(0.401f, 0.362f);
        }
        metal::float3 masonry = (k_6 == 3.0f) ? metal::mkfloat3(0.36f, 0.179f, 0.111f) : metal::mkfloat3(0.35f, 0.338f, 0.3f);
        metal::float3 _e423 = c_19;
        c_19 = metal::mix(_e423, masonry, (k_6 == 5.0f) ? 0.31f : 0.59f);
        metal::float2 aa_1 = metal::clamp(metal::mkfloat2(0.55f * fp_6) / pitch_2, metal::mkfloat2(0.005f), metal::mkfloat2(0.45f));
        metal::float2 _e439 = w;
        metal::float2 _e441 = w;
        metal::float2 band_2 = metal::mkfloat2(1.0f) - metal::smoothstep(_e439 - aa_1, _e441 + aa_1, panes);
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
        float _e496 = noise(metal::floor(cells_1 * metal::mkfloat2(0.25f, 0.5f)) + metal::mkfloat2(k_6, 12.0f), noise_tex, repeat_samp);
        float _e502 = noise(metal::mkfloat2(metal::floor(cells_1.y), k_6 * 7.14f), noise_tex, repeat_samp);
        float lamps = metal::smoothstep(0.589f, 0.78f, ((0.68f * room) + (0.23f * _e496)) + (0.21f * _e502));
        float _e517 = g.sun.w;
        float lit_5 = (1.0f - _e517) * metal::mix(lamps, 0.166f, fade_1);
        metal::float3 shade_3 = metal::mix(metal::mkfloat3(1.0f, 0.436f, 0.153f), metal::mkfloat3(0.7f, 0.844f, 1.0f), metal::smoothstep(0.39f, 0.87f, _e496 + (0.11f * _e502)));
        float horizonFade = metal::smoothstep(17.0f, 102.0f, p_42.y);
        metal::float4 _e544 = g.origin;
        metal::float4 _e549 = g.eye;
        metal::float3 view = metal::normalize((p_42 - _e544.xyz) - _e549.xyz);
        float _e555 = sat(metal::abs(metal::dot(n_12, view)));
        float grazing = metal::pow(1.0f - _e555, 3.0f);
        metal::float3 coating = metal::mix(metal::mkfloat3(0.025f, 0.082f, 0.113f), metal::mkfloat3(0.052f, 0.068f, 0.072f), 0.26f + (0.46f * _e502));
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
        metal::float3 frame = (k_6 == 4.0f) ? metal::mkfloat3(0.424f, 0.399f, 0.342f) : metal::mkfloat3(0.203f, 0.217f, 0.231f);
        metal::float4 _e673 = g.origin;
        metal::float4 _e678 = g.eye;
        float d_11 = metal::length((p_42 - _e673.xyz) - _e678.xyz);
        metal::float3 _e682 = c_19;
        metal::float3 _e686 = land_radiance(_e682, p_42, n_12, d_11, light_1, 3.5f, metal::mkfloat3(0.0f), g, height_tex);
        metal::float3 _e690 = land_radiance(frame, p_42, n_12, d_11, light_1, 3.5f, metal::mkfloat3(0.0f), g, height_tex);
        metal::float3 _e691 = glass;
        metal::float3 surface_1 = metal::mix(_e686, _e691, mask_1 * (1.0f - (0.26f * _e659))) * (1.0f - (0.22f * _e654));
        metal::float3 frontage = metal::mix(surface_1, _e690, _e379 * ((k_6 == 3.0f) ? 0.19f : 0.44f)) * (1.0f - (0.27f * _e366));
        float _e727 = noise(metal::floor(cells_1) + metal::mkfloat2(0.91f), noise_tex, repeat_samp);
        float lobby = (((1.0f - metal::smoothstep(25.0f, 38.0f, p_42.y)) * mask_1) * near_2) * _e727;
        float _e746 = g.sun.w;
        return (frontage * (0.88f + (0.12f * metal::smoothstep(23.0f, 85.0f, p_42.y)))) + ((metal::mkfloat3(0.355f, 0.195f, 0.068f) * lobby) * (1.0f - _e746));
    } else {
        if (((((k_6 == 6.0f) || (k_6 == 12.0f)) || (k_6 == 11.0f)) || (k_6 == 7.0f)) || (k_6 == 19.0f)) {
            float _e768 = noise(p_42.xz * 0.43f, noise_tex, repeat_samp);
            metal::float2 scale = (k_6 == 12.0f) ? metal::mkfloat2(2.82f, 3.21f) : metal::mkfloat2(0.72f, 1.35f);
            metal::float2 gap_3 = metal::abs(metal::fract(p_42.xz * scale) - metal::mkfloat2(0.5f));
            float _e795 = curb_line(metal::min(gap_3.x, gap_3.y), 0.038f, fp_6);
            metal::float3 _e798 = c_19;
            c_19 = _e798 * ((0.86f + (0.19f * _e768)) - ((0.25f * near_2) * _e795));
            if ((k_6 == 6.0f) && (n_12.y > 0.85f)) {
                metal::float2 panels = metal::abs(metal::fract((p_42.xz + metal::mkfloat2(p_42.y, 0.0f)) / metal::mkfloat2(3.77f, 7.55f)) - metal::mkfloat2(0.5f));
                float _e826 = curb_line(metal::min(panels.x, panels.y), 0.052f, fp_6 * 0.23f);
                float _e840 = noise(metal::floor((p_42.xz + metal::mkfloat2(p_42.y, 0.0f)) / metal::mkfloat2(3.77f, 7.55f)) + metal::mkfloat2(0.13f), noise_tex, repeat_samp);
                float _e846 = noise(p_42.xz * 0.23f, noise_tex, repeat_samp);
                float _e852 = noise(p_42.xz * 0.064f, noise_tex, repeat_samp);
                float stain = metal::smoothstep(0.54f, 0.86f, (_e846 * 0.54f) + (_e852 * 0.46f));
                float _e860 = noise(p_42.xz * 0.069f, noise_tex, repeat_samp);
                metal::float3 _e879 = c_19;
                c_19 = _e879 * (((((0.67f + (0.26f * _e860)) + (0.17f * _e768)) - (0.29f * _e826)) + (0.28f * (_e840 - 0.5f))) - (0.27f * stain));
                metal::float3 _e881 = c_19;
                metal::float3 _e882 = c_19;
                float _e895 = noise(metal::mkfloat2(metal::floor(p_42.y * 0.51f), 0.2f), noise_tex, repeat_samp);
                c_19 = metal::mix(_e881, _e882.zyx * metal::mkfloat3(1.26f, 1.09f, 0.81f), 0.53f * _e895);
            }
            if (k_6 == 19.0f) {
                metal::float2 uv_19 = metal::abs(metal::fract(p_42.xz / metal::mkfloat2(2.96f, 12.8f)) - metal::mkfloat2(0.5f));
                float _e917 = curb_line(uv_19.x, 0.028f, fp_6 / 3.0f);
                metal::float3 _e924 = c_19;
                c_19 = _e924 + ((metal::mkfloat3(0.63f) * _e917) * metal::smoothstep(0.15f, 0.21f, uv_19.y));
            }
            if (k_6 == 11.0f) {
                metal::float3 _e932 = c_19;
                c_19 = _e932 + metal::mkfloat3(0.021f, 0.052f, 0.085f);
            }
        } else {
            if (k_6 == 23.0f) {
                metal::float3 _e936 = c_19;
                float _e952 = curb_line(metal::fract((p_42.x + p_42.z) * 0.54f) - 0.5f, 0.063f, fp_6 * 0.54f);
                c_19 = metal::mix(_e936, metal::mkfloat3(0.039f, 0.091f, 0.137f), 0.61f * (1.0f - _e952));
            } else {
                if (((k_6 == 13.0f) || (k_6 == 20.0f)) || (k_6 == 21.0f)) {
                    metal::float3 _e966 = c_19;
                    float _e977 = g.sun.w;
                    c_19 = ((k_6 != 13.0f) ? metal::mkfloat3(1.0f, 0.22f, 0.07f) : _e966) * (1.0f + (2.7f * (1.0f - _e977)));
                } else {
                    if (((k_6 == 14.0f) || (k_6 == 18.0f)) || (k_6 == 22.0f)) {
                        if ((k_6 == 14.0f) && (n_12.y > 0.8f)) {
                            metal::float2 louver = metal::abs(metal::fract(p_42.xz * 0.237f) - metal::mkfloat2(0.5f));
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
                            float _e1060 = noise((p_42.xz * 0.44f) + metal::mkfloat2(p_42.y * 0.24f), noise_tex, repeat_samp);
                            float _e1069 = noise((p_42.xz * 0.96f) - metal::mkfloat2(p_42.y * 0.31f), noise_tex, repeat_samp);
                            float _e1073 = noise(p_42.xz * 0.061f, noise_tex, repeat_samp);
                            metal::float3 _e1082 = c_19;
                            c_19 = _e1082 * ((0.53f + (0.63f * _e1060)) + ((0.28f * _e1069) * near_2));
                            if (k_6 == 30.0f) {
                                metal::float3 _e1095 = c_19;
                                c_19 = _e1095 * metal::mix(metal::mkfloat3(0.61f, 0.72f, 0.79f), metal::mkfloat3(1.25f, 1.0f, 0.72f), _e1073);
                                float _e1100 = sat(n_12.y + 0.18f);
                                metal::float3 _e1105 = c_19;
                                c_19 = _e1105 * (0.64f + (0.36f * _e1100));
                            }
                        } else {
                            if (k_6 == 29.0f) {
                                metal::float3 _e1109 = c_19;
                                c_19 = metal::mix(_e1109, metal::mkfloat3(0.015f, 0.046f, 0.069f), metal::smoothstep(0.06f, 0.49f, metal::abs(n_12.y)) * (1.0f - metal::smoothstep(0.74f, 0.99f, metal::abs(n_12.y))));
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
    metal::float2 span_1 = metal::mkfloat2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz : metal::mkfloat2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::mkfloat2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::mkfloat2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::mkfloat2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::mkfloat2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::mkfloat3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::mkfloat2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::mkfloat2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::mkfloat2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::mkfloat2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::mkfloat2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::mkfloat2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::mkfloat2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

metal::float4 kovik_pane(
    float k_3
) {
    metal::float2 pitch = metal::mkfloat2(2.39f, 3.36f);
    metal::float2 halfPane = metal::mkfloat2(0.285f, 0.295f);
    if (k_3 == 54.0f) {
        pitch = metal::mkfloat2(2.08f, 3.32f);
        halfPane = metal::mkfloat2(0.282f, 0.325f);
    }
    if (k_3 == 55.0f) {
        pitch = metal::mkfloat2(2.66f, 3.32f);
        halfPane = metal::mkfloat2(0.226f, 0.283f);
    }
    if (k_3 == 57.0f) {
        pitch.x = 3.64f;
        halfPane = metal::mkfloat2(0.385f, 0.31f);
    }
    if (k_3 == 58.0f) {
        pitch = metal::mkfloat2(3.24f, 4.48f);
        halfPane = metal::mkfloat2(0.377f, 0.35f);
    }
    if (k_3 == 59.0f) {
        pitch = metal::mkfloat2(1.62f, 4.06f);
        halfPane = metal::mkfloat2(0.455f, 0.363f);
    }
    metal::float2 _e48 = pitch;
    metal::float2 _e49 = halfPane;
    return metal::mkfloat4(_e48, _e49);
}

metal::float3 kovik_rooms(
    float k_4,
    metal::float3 p_44,
    metal::float3 n_14,
    float fp_8,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float4 _e4 = kovik_pane(k_4);
    float u_8 = metal::dot(p_44.xz, metal::normalize(metal::mkfloat2(n_14.z, -(n_14.x)) + metal::mkfloat2(0.00001f)));
    metal::float2 uv_20 = metal::mkfloat2(u_8, p_44.y - ((k_4 == 59.0f) ? 42.69f : 22.25f)) / _e4.xy;
    metal::float2 aa_2 = metal::clamp(metal::mkfloat2(0.47f * fp_8) / _e4.xy, metal::mkfloat2(0.008f), metal::mkfloat2(0.405f));
    metal::float2 f_7 = metal::abs(metal::fract(uv_20) - metal::mkfloat2(0.5f));
    metal::float2 cover_1 = metal::mkfloat2(1.0f) - metal::smoothstep(_e4.zw - aa_2, _e4.zw + aa_2, f_7);
    float mean = (4.0f * _e4.z) * _e4.w;
    float blur = metal::smoothstep(0.64f, 3.2f, fp_8);
    metal::float2 seed_2 = metal::floor(p_44.xz * 0.014f);
    float _e70 = noise(metal::floor(uv_20 * metal::mkfloat2((k_4 == 59.0f) ? 0.22f : 0.5f, 1.0f)) + seed_2, noise_tex, repeat_samp);
    float _e76 = noise(metal::floor(uv_20) + metal::mkfloat2(311.0f, 151.0f), noise_tex, repeat_samp);
    float level = metal::smoothstep(0.46f, 0.69f, (0.71f * _e70) + (0.29f * _e76));
    metal::float3 shade_4 = metal::mix(metal::mkfloat3(1.0f, 0.512f, 0.213f), metal::mkfloat3(0.52f, 0.72f, 1.0f), metal::smoothstep(0.48f, 0.86f, _e76) * ((k_4 >= 57.0f) ? 0.94f : 0.26f));
    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);
    return (metal::mix(shade_4 * level, metal::mkfloat3(0.34f, 0.227f, 0.163f), blur) * mask_2) * metal::mix(1.04f, 0.21f, blur);
}

metal::float3 kovik_surface(
    float k_5,
    metal::float3 albedo_2,
    metal::float3 p_45,
    metal::float3 n_15,
    float d_3,
    float fp_9,
    float sun_3,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float2 tangent_1 = metal::normalize(metal::mkfloat2(n_15.z, -(n_15.x)) + metal::mkfloat2(0.00001f));
    float u_9 = metal::dot(p_45.xz, tangent_1);
    if (k_5 == 60.0f) {
        float rib_1 = metal::abs(metal::fract(u_9 * 2.9f) - 0.5f);
        float seam_2 = metal::abs(metal::fract(p_45.y * 4.6f) - 0.5f);
        float detail_1 = 1.0f - metal::smoothstep(0.07f, 0.38f, fp_9);
        float _e45 = noise(metal::floor(metal::mkfloat2(u_9 * 2.9f, p_45.y * 4.6f)), noise_tex, repeat_samp);
        float tile_3 = metal::mix(1.0f, ((0.88f + (0.23f * _e45)) - (0.16f * (1.0f - metal::smoothstep(0.02f, 0.13f, seam_2)))) + (0.1f * metal::smoothstep(0.3f, 0.5f, rib_1)), detail_1);
        metal::float3 _e67 = land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
        return _e67;
    }
    if (k_5 == 59.0f) {
        metal::float2 uv_21 = metal::mkfloat2(u_9 / 1.62f, (p_45.y - 42.69f) / 4.06f);
        metal::float2 cell_4 = metal::abs(metal::fract(uv_21) - metal::mkfloat2(0.5f));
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
    metal::float2 uv_22 = metal::mkfloat2(u_9, p_45.y - 22.25f) / pitch_3;
    metal::float2 f_8 = metal::abs(metal::fract(uv_22) - metal::mkfloat2(0.5f));
    metal::float2 aa_3 = metal::clamp(metal::mkfloat2(0.47f * fp_9) / pitch_3, metal::mkfloat2(0.002f), metal::mkfloat2(0.39f));
    metal::float2 cover_2 = metal::mkfloat2(1.0f) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);
    metal::float2 surround = metal::mkfloat2(1.0f) - metal::smoothstep((halfPane_1 + metal::mkfloat2(0.038f)) - aa_3, (halfPane_1 + metal::mkfloat2(0.038f)) + aa_3, f_8);
    float avg = (4.0f * halfPane_1.x) * halfPane_1.y;
    float blur_1 = metal::smoothstep(0.49f, 2.44f, fp_9);
    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
    float casing = metal::mix(surround.x * surround.y, avg + 0.074f, blur_1);
    metal::float3 frames = (k_5 >= 57.0f) ? metal::mkfloat3(0.075f, 0.084f, 0.085f) : metal::mkfloat3(0.64f, 0.605f, 0.518f);
    metal::float2 bars = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.009f) - aa_3, metal::mkfloat2(0.017f) + aa_3, f_8);
    float wood_1 = metal::max(bars.x, bars.y) * (1.0f - metal::smoothstep(0.07f, 0.48f, fp_9));
    float lintel = 1.0f - metal::smoothstep(0.01f, 0.043f + metal::min(0.2f, fp_9 * 0.25f), metal::abs(metal::fract(uv_22.y) - 0.168f));
    float _e234 = noise(metal::mkfloat2(u_9, p_45.y) * 0.28f, noise_tex, repeat_samp);
    metal::float3 finish_2 = (albedo_2 * (0.92f + (0.16f * _e234))) * (1.0f - ((0.24f * lintel) * (1.0f - blur_1)));
    metal::float3 _e250 = land_radiance(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
    float _e257 = noise(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021f), noise_tex, repeat_samp);
    float cell_5 = metal::mix(_e257, 0.5f, blur_1);
    metal::float4 _e262 = g.sun;
    float _e265 = sat(metal::dot(n_15, _e262.xyz));
    bool _e268 = no_direct_sun(g);
    float facing = _e268 ? 0.0f : (_e265 * sun_3);
    metal::float3 aperture = (metal::mkfloat3(0.02f, 0.044f, 0.066f) * (0.56f + cell_5)) * (1.0f + (facing * 0.35f));
    metal::float3 sash = frames * (0.135f + (0.68f * facing));
    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);
}

float condensate(
    metal::float3 p_46,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float d_4 = 0.0f;
    metal::float4 pulse = g.pulse;
    float z_1 = p_46.z;
    float x_2 = metal::abs(p_46.x);
    float t_8 = g.eye.w;
    float _e15 = sat((x_2 - 1.15f) / 6.54f);
    float lip = -4.6f + (_e15 * 6.92f);
    float chord = (z_1 - lip) / (7.87f - (6.41f * _e15));
    if (((pulse.x + pulse.y) <= 0.005f) && ((((x_2 <= 0.72f) || (x_2 > 8.3f)) || (chord < -0.13f)) || (chord > 1.31f))) {
        return 0.0f;
    }
    float _e47 = g.aero.x;
    float _e48 = sat(_e47);
    float _e54 = g.engine.w;
    float top_1 = (_e54 >= 0.0f) ? 1.0f : -1.0f;
    float base_3 = (p_46.y - (0.39f - (0.59f * _e15))) * top_1;
    bool wingHere = ((((((_e48 > 0.006f) && (x_2 > 1.03f)) && (x_2 < 8.21f)) && (chord > -0.35f)) && (chord < (0.632f + (0.57f * _e48)))) && (base_3 > (-0.59f - (0.81f * _e48)))) && (base_3 < (0.89f + (2.12f * _e48)));
    float _e100 = g.aero.y;
    float yy = p_46.y + ((z_1 - 1.0f) * metal::clamp(_e100, -0.28f, 0.28f));
    float _e109 = g.aero.z;
    float slip = metal::clamp(_e109, -0.14f, 0.14f);
    float r_9 = metal::length(metal::mkfloat2(p_46.x - (z_1 * slip), yy * 1.18f));
    float plume_1 = (z_1 - 4.5f) - (3.0f * pulse.z);
    bool shock = (pulse.x + pulse.y) > 0.005f;
    bool wake = (((shock && (pulse.y > 0.0f)) && (plume_1 > -2.01f)) && (plume_1 < 6.01f)) && (metal::abs(((r_9 - 5.14f) - (0.38f * plume_1)) - (0.83f * pulse.z)) < 3.47f);
    float advance = ((1.55f * pulse.z) - (0.68f * pulse.x)) + (0.38f * metal::sin((t_8 * 9.0f) + pulse.w));
    float pad_1 = (0.64f * (0.48f + pulse.z)) + (0.555f * (1.58f + (2.48f * pulse.z)));
    float dz_1 = (z_1 + 2.94f) - advance;
    bool cone = (((((shock && (pulse.x > 0.0f)) && (z_1 < 11.61f)) && (r_9 > 0.67f)) && (r_9 < 10.4f)) && (dz_1 > (((0.94f * r_9) - pad_1) - 0.22f))) && (dz_1 < (((1.32f * r_9) + pad_1) + 2.42f));
    if ((!(wingHere) && !(wake)) && !(cone)) {
        return 0.0f;
    }
    metal::float3 a_14 = metal::mkfloat3(p_46.xy, z_1 - (t_8 * 10.0f));
    float _e228 = noise3_((a_14 * 0.53f) + metal::mkfloat3(pulse.w), noise_tex, repeat_samp);
    float _e233 = noise3_((a_14 * 1.39f) + metal::mkfloat3(_e228), noise_tex, repeat_samp);
    float _e238 = noise3_((a_14 * 3.81f) + metal::mkfloat3(_e233), noise_tex, repeat_samp);
    float vapor = (((_e228 - 0.5f) * 0.61f) + ((_e233 - 0.5f) * 0.32f)) + ((_e238 - 0.5f) * 0.18f);
    if (wake || cone) {
        float theta_1 = metal::atan2(yy, p_46.x + 0.00001f);
        float lobe = (0.41f * metal::cos(((theta_1 * 3.0f) + pulse.w) + (t_8 * 3.0f))) + (0.23f * metal::sin((theta_1 * 7.0f) - (t_8 * 3.2f)));
        if (cone) {
            float sweep = metal::abs(metal::cos(theta_1));
            float _e283 = sq(sweep);
            float front = ((-2.94f + advance) + (r_9 * (1.32f - (0.38f * _e283)))) + (lobe * (0.48f + pulse.z));
            float delta_3 = (z_1 - front) + (vapor * (1.58f + (2.48f * pulse.z)));
            float rim_1 = 1.0f - metal::smoothstep(5.6f, 8.36f, (r_9 + (vapor * 2.5f)) + lobe);
            float hole = metal::smoothstep(0.68f, 1.68f, r_9);
            float inner = metal::smoothstep(-0.21f, 0.38f, delta_3) * (1.0f - metal::smoothstep(0.54f, 2.96f + vapor, delta_3));
            float cut = metal::smoothstep(-0.26f, 0.085f, (vapor + 0.132f) - (pulse.z * (0.4f + (0.19f * metal::sin((6.0f * theta_1) + z_1)))));
            float cap_1 = 1.0f - metal::smoothstep(7.4f, 11.6f, z_1);
            float _e357 = d_4;
            d_4 = _e357 + ((((((pulse.x * hole) * rim_1) * inner) * cut) * cap_1) * (0.48f + (vapor * 0.93f)));
        }
        if (wake) {
            float shell = metal::abs(((((r_9 - 5.14f) - (0.38f * plume_1)) - (0.83f * pulse.z)) - (1.6f * vapor)) - lobe);
            float _e396 = d_4;
            d_4 = _e396 + (((((pulse.y * metal::smoothstep(-2.0f, 1.0f, plume_1)) * (1.0f - metal::smoothstep(1.0f, 6.0f, plume_1))) * (1.0f - metal::smoothstep(0.14f, 1.93f, shell))) * metal::smoothstep(-0.035f, 0.29f, vapor)) * 0.35f);
        }
    }
    if (wingHere) {
        float side_4 = (p_46.x > 0.0f) ? 1.0f : -1.0f;
        float phase_1 = ((side_4 * 1.73f) + (z_1 * 1.29f)) - (t_8 * 5.7f);
        float _e415 = g.aero.z;
        float _e421 = g.controls.y;
        float skew = side_4 * metal::clamp((_e415 * 1.4f) + (_e421 * 0.17f), -0.26f, 0.26f);
        float q_19 = (chord + (0.035f * metal::sin(phase_1))) + (vapor * 0.17f);
        float span_3 = metal::smoothstep(1.04f, 1.97f, x_2) * (1.0f - metal::smoothstep(5.33f, 7.73f, x_2 + (vapor * 0.84f)));
        float fan = metal::smoothstep(-0.067f, 0.125f, q_19) * (1.0f - metal::smoothstep(0.22f + (0.19f * _e48), 0.5f + (0.57f * _e48), q_19));
        float rise_2 = metal::smoothstep(-0.03f, 0.35f, q_19);
        float dx_1 = x_2 - (((2.12f + (1.55f * rise_2)) + (0.38f * q_19)) + skew);
        float arch = metal::exp((-0.43f * dx_1) * dx_1);
        float thickness = 0.14f + ((0.33f + (0.57f * arch)) * _e48);
        float lift = (0.146f + (0.09f * _e48)) + ((rise_2 * _e48) * (0.29f + (0.84f * arch)));
        float center_5 = (lift + (vapor * (0.21f + (0.69f * rise_2)))) + ((0.092f * metal::sin(phase_1)) * rise_2);
        float falloff_1 = 1.0f - metal::smoothstep(0.057f, thickness, metal::abs(base_3 - center_5));
        float fringe = metal::smoothstep(-0.15f, 0.17f, (((vapor + 0.19f) - (0.42f * q_19)) + (0.17f * arch)) - (0.095f * _e15));
        float striae = 0.5f + (0.5f * metal::cos((((base_3 - lift) * 6.0f) + (_e15 * 8.0f)) + (vapor * 5.0f)));
        float ridge_2 = (1.0f - metal::smoothstep(0.045f, 0.36f, metal::abs((base_3 - 0.22f) - (0.19f * rise_2)))) * (1.0f - metal::smoothstep(0.07f, 0.31f, metal::abs(q_19 - 0.1f)));
        float _e580 = d_4;
        d_4 = _e580 + (((_e48 * span_3) * (1.0f + skew)) * (((fan * falloff_1) * (((0.12f + (1.51f * fringe)) + vapor) + (0.15f * striae))) + (0.53f * ridge_2)));
    }
    float _e583 = d_4;
    return metal::max(0.0f, _e583);
}

MistPixel mist_volume(
    metal::float3 rd_10,
    float stop,
    metal::float2 px,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 p_47 = {};
    float remain = 1.0f;
    metal::float3 col_1 = metal::mkfloat3(0.0f);
    int i_12 = 0;
    metal::float4x4 _e5 = g.body;
    metal::float4x4 basis = metal::transpose(_e5);
    metal::float4 _e9 = g.eye;
    metal::float3 eye_7 = (basis * metal::mkfloat4(_e9.xyz, 0.0f)).xyz;
    metal::float3 v_29 = (basis * metal::mkfloat4(rd_10, 0.0f)).xyz;
    metal::float3 inv_3 = metal::mkfloat3(1.0f) / metal::select(metal::mkfloat3(0.00001f), v_29, metal::abs(v_29) > metal::mkfloat3(0.00001f));
    float _e32 = g.pulse.x;
    float _e36 = g.pulse.y;
    bool wing_only = (_e32 + _e36) <= 0.005f;
    metal::float3 lower_1 = wing_only ? metal::mkfloat3(-8.51f, -2.79f, -5.65f) : metal::mkfloat3(-10.0f, -8.5f, -6.3f);
    metal::float3 upper = wing_only ? metal::mkfloat3(8.51f, 3.17f, 5.86f) : metal::mkfloat3(10.0f, 8.5f, 15.0f);
    metal::float3 a_15 = (lower_1 - eye_7) * inv_3;
    metal::float3 b_8 = (upper - eye_7) * inv_3;
    metal::float3 lo_1 = metal::min(a_15, b_8);
    metal::float3 hi_2 = metal::max(a_15, b_8);
    float start_2 = metal::max(metal::max(lo_1.x, lo_1.y), metal::max(lo_1.z, 0.0f));
    float end_1 = metal::min(metal::min(hi_2.x, hi_2.y), metal::min(hi_2.z, stop));
    if (start_2 >= end_1) {
        return MistPixel {metal::mkfloat4(0.0f), 0.0f};
    }
    int steps = wing_only ? static_cast<int>(metal::clamp(metal::ceil((end_1 - start_2) * 2.6f), 9.0f, 38.0f)) : 42;
    float dt = (end_1 - start_2) / static_cast<float>(steps);
    metal::float4 _e105 = noise_tex.sample(repeat_samp, (metal::floor(px) + metal::mkfloat2(0.5f)) / metal::mkfloat2(256.0f), metal::level(0.0f));
    float offset_4 = 0.18f + (0.64f * _e105.x);
    p_47 = eye_7 + (v_29 * (start_2 + (dt * offset_4)));
    metal::float4 _e123 = g.sun;
    metal::float3 to_sun = (basis * metal::mkfloat4(_e123.xyz, 0.0f)).xyz;
    bool _e129 = at_night(g);
    bool _e130 = no_direct_sun(g);
    bool dim_4 = _e130 && !(_e129);
    metal::float4 _e135 = g.sun;
    float _e138 = sat(metal::dot(rd_10, _e135.xyz));
    float glare = dim_4 ? 0.0f : metal::pow(_e138, 5.0f);
    float _e146 = g.climate.x;
    float moist = 1.0f + (0.127f * _e146);
    metal::float3 _e151 = sunColor(g);
    metal::float3 _e152 = horizon(g);
    metal::float3 sun_8 = dim_4 ? (_e152 * 2.0f) : _e151;
    bool loop_init_8 = true;
    while(true) {
        if (!loop_init_8) {
            int _e257 = i_12;
            i_12 = _e257 + 1;
        }
        loop_init_8 = false;
        int _e158 = i_12;
        if (_e158 < steps) {
        } else {
            break;
        }
        {
            metal::float3 _e160 = p_47;
            float _e161 = condensate(_e160, g, noise_tex, repeat_samp);
            if (_e161 > 0.003f) {
                float extinction_2 = 1.0f - metal::exp(((-(_e161) * dt) * 1.15f) * moist);
                if (!(_e129)) {
                    metal::float3 _e173 = p_47;
                    float face = dim_4 ? 0.0f : metal::dot(metal::normalize(metal::mkfloat3(_e173.xy, 0.34f)), to_sun);
                    float silhouette = metal::smoothstep(0.04f, 0.31f, _e161) * (1.0f - metal::smoothstep(0.32f, 0.79f, _e161));
                    float _e191 = sat(_e161);
                    float _e195 = p_47.y;
                    float _e200 = sat(1.2f - (_e195 * 0.53f));
                    float selfShade = wing_only ? ((0.105f * _e191) * _e200) : 0.0f;
                    float _e204 = p_47.y;
                    float _e221 = sat(((((0.36f + (_e204 * 0.043f)) + (0.42f * glare)) + (0.197f * (1.0f - _e161))) + (0.162f * face)) - selfShade);
                    float _e238 = sat(face);
                    metal::float3 c_27 = metal::mix(metal::mkfloat3(0.261f, 0.343f, 0.46f), metal::mkfloat3(1.37f, 1.45f, 1.52f) * sun_8, _e221) + (((sun_8 * (0.24f + (0.37f * glare))) * silhouette) * _e238);
                    float _e241 = remain;
                    metal::float3 _e244 = col_1;
                    col_1 = _e244 + ((c_27 * _e241) * extinction_2);
                }
                float _e248 = remain;
                remain = _e248 * (1.0f - extinction_2);
            }
            metal::float3 _e251 = p_47;
            p_47 = _e251 + (dt * v_29);
            float _e253 = remain;
            if (_e253 < 0.025f) {
                break;
            }
        }
        LOOP_IS_BOUNDED
    }
    metal::float4x4 _e261 = g.vp;
    metal::float4 _e264 = g.eye;
    metal::float4 clip_2 = _e261 * metal::mkfloat4(_e264.xyz + (rd_10 * end_1), 1.0f);
    metal::float3 _e271 = col_1;
    float _e273 = remain;
    float _e280 = remain;
    bool _e286 = at_night(g);
    float _e288 = remain;
    float _e295 = sat(clip_2.z / clip_2.w);
    return MistPixel {metal::mkfloat4(_e286 ? (NIGHT_CLOUD * (0.85f + (0.45f * _e280))) : (_e271 / metal::mkfloat3(metal::max(0.00001f, 1.0f - _e273))), 1.0f - _e288), _e295};
}

MistPixel shock_pixel(
    Quad input_4,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> shock_layer
) {
    metal::float3 _e2 = ray_direction(input_4.uv, g);
    metal::float4x4 _e5 = g.body;
    metal::float4x4 basis_1 = metal::transpose(_e5);
    metal::float4 _e9 = g.eye;
    metal::float3 eye_8 = (basis_1 * metal::mkfloat4(_e9.xyz, 0.0f)).xyz;
    metal::float3 v_30 = (basis_1 * metal::mkfloat4(_e2, 0.0f)).xyz;
    metal::float3 inv_4 = metal::mkfloat3(1.0f) / metal::select(metal::mkfloat3(0.00001f), v_30, metal::abs(v_30) > metal::mkfloat3(0.00001f));
    metal::float3 a_16 = (metal::mkfloat3(-10.0f, -8.5f, -6.3f) - eye_8) * inv_4;
    metal::float3 b_9 = (metal::mkfloat3(10.0f, 8.5f, 15.0f) - eye_8) * inv_4;
    metal::float3 lo_2 = metal::min(a_16, b_9);
    metal::float3 hi_3 = metal::max(a_16, b_9);
    float start_3 = metal::max(metal::max(lo_2.x, lo_2.y), metal::max(lo_2.z, 0.0f));
    float end_2 = metal::min(metal::min(hi_3.x, hi_3.y), metal::min(hi_3.z, 10000.0f));
    if (start_3 >= end_2) {
        metal::discard_fragment();
    }
    metal::float3 ext_a = (metal::mkfloat3(-10.0f, -8.5f, -10.6f) - eye_8) * inv_4;
    metal::float3 extra = metal::max(ext_a, b_9);
    float depth_stop = metal::min(metal::min(extra.x, extra.y), metal::min(extra.z, 10000.0f));
    metal::float2 pad_2 = metal::mkfloat2(0.51f) / metal::cv<metal::float2>(metal::mkuint2(shock_layer.get_width(), shock_layer.get_height()));
    metal::float4 _e82 = g.size;
    metal::float2 uv_23 = metal::clamp(input_4.clip.xy / _e82.xy, pad_2, metal::mkfloat2(1.0f) - pad_2);
    metal::float4 c_28 = shock_layer.sample(repeat_samp, uv_23, metal::level(0.0f));
    if (c_28.w < 0.002f) {
        metal::discard_fragment();
    }
    metal::float4x4 _e98 = g.vp;
    metal::float4 _e101 = g.eye;
    metal::float4 clip_3 = _e98 * metal::mkfloat4(_e101.xyz + (_e2 * depth_stop), 1.0f);
    float _e117 = sat(clip_3.z / clip_3.w);
    return MistPixel {metal::mkfloat4(c_28.xyz / metal::mkfloat3(c_28.w), c_28.w), _e117};
}

metal::float2 corner(
    uint i_13
) {
    float x_3 = (((i_13 == 1u) || (i_13 == 4u)) || (i_13 == 5u)) ? 1.0f : -1.0f;
    float y_6 = (((i_13 == 2u) || (i_13 == 3u)) || (i_13 == 5u)) ? 1.0f : -1.0f;
    return metal::mkfloat2(x_3, y_6);
}

metal::float3 arcSocket(
    float side_1
) {
    return metal::mkfloat3(side_1 * 0.925f, 0.0f, 6.32f);
}

metal::float3 arcJetTurn(
    metal::float3 q_5,
    float side_2,
    float bend,
    const Globals& g
) {
    float _e6 = g.controls.x;
    float _e12 = g.controls.y;
    float tilt = ((0.267f * _e6) + ((0.077f * _e12) * side_2)) * bend;
    float _e21 = g.controls.z;
    float steer = (0.032f * _e21) * bend;
    metal::float2 _e26 = rotate(q_5.yz, tilt);
    metal::float2 _e30 = rotate(metal::mkfloat2(q_5.x, _e26.y), steer);
    return metal::mkfloat3(_e30.x, _e26.x, _e30.y);
}

Surface articulate(
    MeshIn v_14,
    const Globals& g
) {
    metal::float3 p_48 = {};
    metal::float3 n_16 = {};
    p_48 = v_14.p;
    n_16 = v_14.n;
    float _e50 = p_48.x;
    float w_3 = metal::abs(_e50);
    float _e53 = p_48.x;
    float sign_x = metal::sign(_e53);
    if (v_14.part >= 20.0f) {
        metal::float4x4 _e60 = g.body;
        metal::float3 _e61 = p_48;
        metal::float3 pos_3 = (_e60 * metal::mkfloat4(_e61, 1.0f)).xyz;
        metal::float4x4 _e68 = g.vp;
        metal::float4x4 _e74 = g.body;
        metal::float3 _e75 = n_16;
        metal::float3 _e81 = p_48;
        return Surface {_e68 * metal::mkfloat4(pos_3, 1.0f), pos_3, (_e74 * metal::mkfloat4(_e75, 0.0f)).xyz, v_14.c, _e81, v_14.part, metal::mkfloat2(0.0f)};
    } else {
        if (v_14.part == 15.0f) {
            metal::float4 _e91 = g.tail;
            metal::float2 hinge = _e91.zw;
            float _e96 = g.tail.x;
            float _e100 = g.tail.y;
            float _e102 = p_48.x;
            float angle_2 = (_e102 > 0.0f) ? _e100 : _e96;
            float _e107 = p_48.x;
            metal::float3 _e108 = p_48;
            metal::float2 _e111 = rotate(_e108.yz - hinge, angle_2);
            p_48 = metal::mkfloat3(_e107, _e111 + hinge);
            float _e115 = n_16.x;
            metal::float3 _e116 = n_16;
            metal::float2 _e118 = rotate(_e116.yz, angle_2);
            n_16 = metal::mkfloat3(_e115, _e118);
        } else {
            if ((v_14.part >= 3.0f) && (v_14.part < 9.0f)) {
                uint i_19 = static_cast<uint>((v_14.part - 3.0f) / 2.0f);
                float side_5 = (i_19 == 0u) ? 0.0f : ((i_19 == 1u) ? -1.0f : 1.0f);
                metal::float3 pivot_1 = metal::mkfloat3(side_5 * 1.7f, -0.27f, (i_19 == 0u) ? -5.13f : 1.02f);
                float _e156 = g.controls.w;
                float fold_1 = 1.0f - metal::smoothstep(0.015f, 0.985f, _e156);
                float _e163 = g.gear[i_19];
                float stroke = (_e163 + ((0.213f * fold_1) * fold_1)) - ((i_19 == 0u) ? 0.1f : 0.0f);
                float len = (i_19 == 0u) ? 1.43f : 1.33f;
                metal::float3 _e179 = p_48;
                p_48 = _e179 - pivot_1;
                if (((static_cast<uint>(v_14.part) - 3u) % 2u) == 1u) {
                    float _e192 = g.gear.w;
                    float a_17 = -(_e192) / ((i_19 == 0u) ? 0.3f : 0.4f);
                    metal::float3 _e200 = p_48;
                    metal::float2 _e205 = rotate(_e200.yz + metal::mkfloat2(len, 0.0f), a_17);
                    float _e207 = p_48.x;
                    p_48 = metal::mkfloat3(_e207, (_e205.x - len) + stroke, _e205.y);
                    float _e214 = n_16.x;
                    metal::float3 _e215 = n_16;
                    metal::float2 _e217 = rotate(_e215.yz, a_17);
                    n_16 = metal::mkfloat3(_e214, _e217);
                } else {
                    float _e223 = p_48.y;
                    p_48.y = _e223 * (1.0f - (stroke / len));
                }
                if (i_19 == 0u) {
                    float _e228 = p_48.x;
                    metal::float3 _e229 = p_48;
                    metal::float2 _e233 = rotate(_e229.yz, 1.74f * fold_1);
                    p_48 = metal::mkfloat3(_e228, _e233);
                    float _e236 = n_16.x;
                    metal::float3 _e237 = n_16;
                    metal::float2 _e241 = rotate(_e237.yz, 1.74f * fold_1);
                    n_16 = metal::mkfloat3(_e236, _e241);
                } else {
                    metal::float3 _e243 = p_48;
                    metal::float2 _e249 = rotate(_e243.xy, (-(side_5) * 1.89f) * fold_1);
                    float _e251 = p_48.z;
                    p_48 = metal::mkfloat3(_e249, _e251);
                    metal::float3 _e253 = n_16;
                    metal::float2 _e259 = rotate(_e253.xy, (-(side_5) * 1.89f) * fold_1);
                    float _e261 = n_16.z;
                    n_16 = metal::mkfloat3(_e259, _e261);
                }
                metal::float3 _e263 = p_48;
                p_48 = _e263 + pivot_1;
                float _e272 = p_48.y;
                p_48.y = _e272 + (((i_19 == 0u) ? 0.204f : 0.087f) * fold_1);
            } else {
                if (v_14.part == 9.0f) {
                    metal::float3 _e277 = arcSocket(sign_x);
                    float _e281 = p_48.z;
                    float bend_1 = metal::smoothstep(6.32f, 6.71f, _e281);
                    float _e286 = g.power.z;
                    float _e292 = g.power.y;
                    float flex = ((0.13f * _e286) - (0.031f * _e292)) * bend_1;
                    metal::float3 _e297 = p_48;
                    p_48 = _e297 - _e277;
                    metal::float3 _e299 = p_48;

                    float _e319 = p_48.z;
                    metal::float3 _e321 = arcJetTurn(metal::mkfloat3(_e299.xy * (metal::mkfloat2(1.0, 1.0 + flex)), _e319), sign_x, bend_1, g);
                    p_48 = _e321 + _e277;
                    metal::float3 _e323 = n_16;
                    metal::float3 _e324 = arcJetTurn(_e323, sign_x, bend_1, g);
                    n_16 = _e324;
                } else {
                    if ((v_14.part == 10.0f) || (v_14.part == 13.0f)) {
                        metal::float2 pin = metal::mkfloat2(1.01f, 0.531f);
                        float _e340 = g.climate.w;
                        float a_18 = -1.013f * metal::smoothstep(0.02f, 0.99f, _e340);
                        if (v_14.part == 10.0f) {
                            float _e348 = p_48.x;
                            metal::float3 _e349 = p_48;
                            metal::float2 _e352 = rotate(_e349.yz - pin, a_18);
                            p_48 = metal::mkfloat3(_e348, _e352 + pin);
                            float _e356 = n_16.x;
                            metal::float3 _e357 = n_16;
                            metal::float2 _e359 = rotate(_e357.yz, a_18);
                            n_16 = metal::mkfloat3(_e356, _e359);
                        } else {
                            metal::float2 upper_1 = metal::mkfloat2(0.91f, 1.727f);
                            metal::float2 lower_2 = metal::mkfloat2(0.961f, 0.908f);
                            metal::float2 _e368 = rotate(upper_1 - pin, a_18);
                            metal::float2 top_2 = _e368 + pin;
                            metal::float2 axis_1 = upper_1 - lower_2;
                            metal::float3 _e371 = p_48;
                            float _e377 = sat(metal::dot(_e371.yz - lower_2, axis_1) / metal::dot(axis_1, axis_1));
                            float twist = metal::atan2(top_2.y - lower_2.y, top_2.x - lower_2.x) - metal::atan2(axis_1.y, axis_1.x);
                            metal::float3 _e389 = p_48;
                            metal::float2 _e393 = rotate(_e389.yz - metal::mix(lower_2, upper_1, _e377), twist);
                            float _e395 = p_48.x;
                            p_48 = metal::mkfloat3(_e395, metal::mix(lower_2, top_2, _e377) + _e393);
                            float _e400 = n_16.x;
                            metal::float3 _e401 = n_16;
                            metal::float2 _e403 = rotate(_e401.yz, twist);
                            n_16 = metal::mkfloat3(_e400, _e403);
                        }
                    } else {
                        if ((v_14.part == 11.0f) || (v_14.part == 12.0f)) {
                            bool nose_1 = v_14.part == 12.0f;
                            metal::float2 pin_1 = metal::mkfloat2(sign_x * (nose_1 ? 0.399f : 0.655f), nose_1 ? -0.59f : -0.675f);
                            float _e432 = g.controls.w;
                            float a_19 = (sign_x * (nose_1 ? 1.24f : -0.834f)) * metal::smoothstep(0.002f, 0.32f, _e432);
                            metal::float3 _e435 = p_48;
                            metal::float2 _e438 = rotate(_e435.xy - pin_1, a_19);
                            float _e441 = p_48.z;
                            p_48 = metal::mkfloat3(_e438 + pin_1, _e441);
                            metal::float3 _e443 = n_16;
                            metal::float2 _e445 = rotate(_e443.xy, a_19);
                            float _e447 = n_16.z;
                            n_16 = metal::mkfloat3(_e445, _e447);
                        } else {
                            float _e450 = p_48.y;
                            float _e457 = p_48.z;
                            if (((_e450 > 0.8f) && (w_3 > 1.68f)) && (_e457 > 4.58f)) {
                                float _e462 = p_48.y;
                                float hinge_1 = 4.59f + (0.317f * _e462);
                                float _e470 = g.controls.z;
                                float _e476 = p_48.y;
                                float a_20 = (0.283f * _e470) * metal::smoothstep(0.8f, 1.14f, _e476);
                                float _e480 = p_48.z;
                                if (_e480 > hinge_1) {
                                    float _e483 = p_48.y;
                                    float hinge_x = sign_x * (1.415f + (0.521f * _e483));
                                    float _e490 = p_48.x;
                                    float _e493 = p_48.z;
                                    metal::float2 _e496 = rotate(metal::mkfloat2(_e490 - hinge_x, _e493 - hinge_1), a_20);
                                    float _e500 = p_48.y;
                                    p_48 = metal::mkfloat3(_e496.x + hinge_x, _e500, _e496.y + hinge_1);
                                    metal::float3 _e504 = n_16;
                                    metal::float2 _e506 = rotate(_e504.xz, a_20);
                                    float _e509 = n_16.y;
                                    n_16 = metal::mkfloat3(_e506.x, _e509, _e506.y);
                                }
                            } else {
                                float _e515 = p_48.y;
                                if ((w_3 > 2.23f) && (metal::abs(_e515) < 0.4f)) {
                                    float edge_5 = 4.52f - ((w_3 - 1.33f) * 0.17f);
                                    float hinge_2 = edge_5 - ((1.0f - (0.112f * (w_3 - 1.3f))) * 1.97f);
                                    float _e536 = p_48.z;
                                    float _e539 = p_48.z;
                                    if ((_e536 > hinge_2) && (_e539 <= (edge_5 + 0.15f))) {
                                        float _e549 = g.controls.w;
                                        float droop = metal::smoothstep(0.25f, 1.0f, _e549) * (1.0f - metal::smoothstep(4.8f, 6.6f, w_3));
                                        float _e560 = g.flap.x;
                                        float _e564 = g.flap.y;
                                        float _e566 = p_48.x;
                                        float command = (_e566 > 0.0f) ? _e564 : _e560;
                                        float _e578 = sat(metal::abs(command) / 0.4363323f);
                                        float a_21 = metal::smoothstep(2.23f, 2.86f, w_3) * metal::clamp(command + ((0.113f * droop) * (1.0f - _e578)), -0.4363323f, 0.4363323f);
                                        metal::float2 pivot_2 = metal::mkfloat2(-0.051f * (w_3 - 4.5f), hinge_2);
                                        float _e593 = p_48.x;
                                        metal::float3 _e594 = p_48;
                                        metal::float2 _e597 = rotate(_e594.yz - pivot_2, a_21);
                                        p_48 = metal::mkfloat3(_e593, _e597 + pivot_2);
                                        float _e601 = n_16.x;
                                        metal::float3 _e602 = n_16;
                                        metal::float2 _e604 = rotate(_e602.yz, a_21);
                                        n_16 = metal::mkfloat3(_e601, _e604);
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    metal::float4x4 _e608 = g.body;
    metal::float3 _e609 = p_48;
    metal::float3 l_2 = (_e608 * metal::mkfloat4(_e609, 1.0f)).xyz;
    metal::float4x4 _e616 = g.vp;
    metal::float4x4 _e622 = g.body;
    metal::float3 _e623 = n_16;
    metal::float3 _e629 = p_48;
    return Surface {_e616 * metal::mkfloat4(l_2, 1.0f), l_2, (_e622 * metal::mkfloat4(_e623, 0.0f)).xyz, v_14.c, ((v_14.part == 15.0f) || (v_14.part == 9.0f)) ? v_14.p : _e629, (v_14.part == 15.0f) ? 0.0f : v_14.part, metal::mkfloat2(0.0f)};
}

float band(
    float x,
    float w_1,
    float aa
) {
    return 1.0f - metal::smoothstep(w_1, w_1 + aa, metal::abs(metal::fract(x + 0.5f) - 0.5f));
}

metal::float3 brdf(
    metal::float3 n_17,
    metal::float3 v_15,
    metal::float3 l_1,
    float rough_1,
    metal::float3 f0_
) {
    metal::float3 h_8 = metal::normalize(v_15 + l_1);
    float _e8 = sat(metal::dot(n_17, h_8));
    float nv_1 = metal::max(0.001f, metal::dot(n_17, v_15));
    float nl_1 = metal::max(0.001f, metal::dot(n_17, l_1));
    float _e16 = sq(rough_1 * rough_1);
    float _e19 = sq(rough_1 + 1.0f);
    float k_7 = _e19 * 0.125f;
    float _e29 = sq(((_e8 * _e8) * (_e16 - 1.0f)) + 1.0f);
    float d_12 = _e16 / (PI * _e29);
    float _e36 = sat(metal::dot(v_15, h_8));
    metal::float3 f_9 = f0_ + ((metal::mkfloat3(1.0f) - f0_) * metal::pow(1.0f - _e36, 5.0f));
    return (f_9 * d_12) / metal::mkfloat3((4.0f * metal::mix(nv_1, 1.0f, k_7)) * metal::mix(nl_1, 1.0f, k_7));
}

bool occupied_room(
    metal::float2 cell,
    metal::float2 group
) {
    uint seed_1 = {};
    metal::uint2 id_4 = metal::cv<metal::uint2>(metal::cv<metal::int2>(cell));
    metal::uint2 block_1 = metal::cv<metal::uint2>(metal::cv<metal::int2>(group));
    seed_1 = (((id_4.x * 2654435769u) ^ (id_4.y * 2246822507u)) ^ (block_1.x * 3266489909u)) ^ (block_1.y * 668265263u);
    uint _e22 = seed_1;
    uint _e23 = seed_1;
    seed_1 = (_e22 ^ (_e23 >> 16u)) * 2146121005u;
    uint _e29 = seed_1;
    uint _e30 = seed_1;
    seed_1 = (_e29 ^ (_e30 >> 15u)) * 2221713035u;
    uint _e36 = seed_1;
    uint _e37 = seed_1;
    return (_e36 ^ (_e37 >> 16u)) < 1717986918u;
}

metal::float3 room_light(
    metal::float3 p_49,
    metal::float3 n_18,
    float fp_10,
    bool glass_1,
    bool terminal,
    bool ordinary,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float u_10 = metal::dot(p_49.xz, metal::normalize(metal::mkfloat2(n_18.z, -(n_18.x)) + metal::mkfloat2(0.0001f)));
    metal::float2 uv_24 = metal::mkfloat2(u_10, p_49.y) / metal::mkfloat2(3.04f, 3.48f);
    metal::float2 group_2 = metal::floor(uv_24 * metal::mkfloat2(0.333f, 1.0f)) + metal::floor(p_49.xz * 0.012f);
    bool _e33 = occupied_room(metal::floor(uv_24), group_2);
    if (ordinary && !(_e33)) {
        return metal::mkfloat3(0.0f);
    }
    float _e41 = noise(group_2 + metal::mkfloat2(1.71f), noise_tex, repeat_samp);
    float _e47 = noise(metal::floor(uv_24) + metal::mkfloat2(81.0f, 41.0f), noise_tex, repeat_samp);
    float lit_6 = metal::smoothstep(0.51f, 0.76f, (0.61f * _e47) + (0.39f * _e41));
    metal::float3 shade_5 = metal::mix(metal::mkfloat3(1.0f, 0.438f, 0.129f), metal::mkfloat3(0.55f, 0.745f, 1.0f), metal::smoothstep(0.62f, 0.86f, _e41));
    metal::float2 frames_1 = metal::abs(metal::fract(uv_24) - metal::mkfloat2(0.5f));
    metal::float2 aperture_1 = terminal ? metal::mkfloat2(0.32f, 0.246f) : (glass_1 ? metal::mkfloat2(0.431f, 0.362f) : metal::mkfloat2(0.244f, 0.25f));
    float aa_4 = metal::clamp(0.16f * fp_10, 0.01f, 0.45f);
    metal::float2 edge_6 = metal::mkfloat2(1.0f) - metal::smoothstep(aperture_1 - metal::mkfloat2(aa_4), aperture_1 + metal::mkfloat2(aa_4), frames_1);
    float mask_4 = metal::mix(edge_6.x * edge_6.y, (4.0f * aperture_1.x) * aperture_1.y, metal::smoothstep(0.82f, 3.9f, fp_10));
    float power = terminal ? (0.116f + (0.4f * _e47)) : (lit_6 * metal::mix(1.88f, 0.63f, metal::smoothstep(0.71f, 3.4f, fp_10)));
    float _e125 = sat(fp_10 * 0.19f);
    return ((shade_5 * power) * mask_4) * (1.0f - (0.56f * _e125));
}

metal::float3 night_air_reflection(
    metal::float3 p_50,
    metal::float3 n_19,
    metal::float3 r_6,
    float rough_2,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 light_2 = metal::mkfloat3(0.0f);
    float t_4 = {};
    metal::float3 _e4 = skyBase(r_6, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 sky_2 = (_e4 * 0.036f) * metal::smoothstep(-0.15f, 0.18f, r_6.y);
    float _e15 = g.optics.x;
    float _e21 = g.origin.w;
    if ((((_e15 < 0.5f) || (_e21 > 0.5f)) || (p_50.y > 1350.0f)) || ((p_50.y > 420.0f) && (r_6.y >= 0.0f))) {
        return sky_2;
    }
    metal::float3 o_4 = p_50 + (0.08f * n_19);
    CityHit _e41 = city_ray(o_4, r_6, 1100.0f, g, nativeScene, surfaceColors, _buffer_sizes);
    if (_e41.d < 1100.0f) {
        metal::float3 q_20 = o_4 + (r_6 * _e41.d);
        metal::float3 _e52 = street_lux(q_20, _e41.face, blocks, _buffer_sizes);
        light_2 = _e52 * _e41.color.xyz;
        if ((metal::abs(_e41.face.y) < 0.5f) && (_e41.color.w >= 0.0f)) {
            bool ordinary_1 = (_e41.color.w == 49.0f) || (metal::fract(_e41.color.w) > 0.125f);
            float fp_17 = metal::clamp(_e41.d * (0.002f + (0.009f * rough_2)), 0.15f, 4.0f);
            metal::float3 _e91 = room_light(q_20, _e41.face, fp_17, _e41.color.w >= 32.0f, false, ordinary_1, noise_tex, repeat_samp);
            metal::float3 _e92 = light_2;
            light_2 = _e92 + _e91;
        }
    } else {
        if (r_6.y < -0.02f) {
            t_4 = -(o_4.y) / r_6.y;
            float _e102 = t_4;
            if (_e102 > 1450.0f) {
                return sky_2;
            }
            float _e106 = t_4;
            float _e110 = bed(o_4.xz + (_e106 * r_6.xz), height_tex);
            t_4 = (_e110 - o_4.y) / r_6.y;
            float _e115 = t_4;
            float _e118 = t_4;
            if ((_e115 < 0.0f) || (_e118 > 1100.0f)) {
                return sky_2;
            }
            float _e122 = t_4;
            metal::float3 _e129 = street_lux(o_4 + (_e122 * r_6), metal::mkfloat3(0.0f, 1.0f, 0.0f), blocks, _buffer_sizes);
            light_2 = 0.49f * _e129;
        } else {
            return sky_2;
        }
    }
    metal::float3 _e132 = light_2;
    return metal::min(_e132, metal::mkfloat3(1.8f)) * (1.0f - (0.85f * rough_2));
}

MeshIn unpack_survey(
    Survey vertex_
) {
    int tag_1 = vertex_.type_normal.w;
    metal::int3 n_31 = vertex_.type_normal.xyz;
    metal::float3 normal_3 = metal::all(n_31 == metal::mkint3(0)) ? metal::mkfloat3(0.6f, -0.8f, 0.0f) : (metal::cv<metal::float3>(n_31) / metal::mkfloat3(127.0f));
    return MeshIn {vertex_.p, normal_3, metal::mkfloat4(vertex_.u, metal::cv<metal::float2>(vertex_.vw) / metal::mkfloat2(1024.0f), vertex_.info), (tag_1 == 127) ? 3.5f : static_cast<float>(tag_1)};
}

metal::float3 crags(
    metal::float3 p_51,
    float foot,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 t_9 = metal::mkfloat2((0.77f * p_51.x) - (0.64f * p_51.z), ((0.81f * p_51.y) + (0.17f * p_51.x)) + (0.072f * p_51.z));
    float _e29 = noise((p_51.xz * 0.011f) + metal::mkfloat2(p_51.y * 0.004f), noise_tex, repeat_samp);
    float warp = _e29 - 0.5f;
    metal::float2 q_21 = t_9 + metal::mkfloat2(warp * 14.0f, 5.0f * warp);
    float _e43 = noise3_(p_51 * metal::mkfloat3(0.017f, 0.016f, 0.013f), noise_tex, repeat_samp);
    float _e48 = noise(q_21 * metal::mkfloat2(0.053f, 0.014f), noise_tex, repeat_samp);
    float joint_3 = (0.54f * _e48) + (0.46f * _e43);
    float gully = metal::abs(joint_3 - 0.44f);
    float _e68 = noise(metal::mkfloat2((q_21.x * 0.021f) + (joint_3 * 0.58f), (q_21.y * 0.087f) + warp), noise_tex, repeat_samp);
    float fold_2 = metal::abs(_e68 - 0.49f);
    float _e76 = noise3_((p_51 * 0.098f) + metal::mkfloat3(warp), noise_tex, repeat_samp);
    float _e82 = noise3_(p_51 * metal::mkfloat3(0.67f, 0.88f, 0.59f), noise_tex, repeat_samp);
    float cut_1 = metal::smoothstep(0.014f, 0.108f, gully);
    float stone_2 = ((0.72f + (0.34f * cut_1)) + (0.63f * (_e76 - 0.5f))) + (0.5f * (fold_2 - 0.21f));
    float _e110 = noise(metal::mkfloat2(0.096f * q_21.x, (0.37f * q_21.y) + (1.18f * _e76)), noise_tex, repeat_samp);
    float fine = 1.0f + ((1.0f - metal::smoothstep(0.7f, 6.0f, foot)) * ((0.59f * (_e110 - 0.5f)) + (0.34f * (_e82 - 0.5f))));
    float _e139 = noise3_(p_51 * 0.0037f, noise_tex, repeat_samp);
    float bedrock = (((p_51.y + (0.26f * p_51.x)) - (0.11f * p_51.z)) + (75.0f * _e139)) + (13.0f * _e43);
    float _e155 = noise(metal::mkfloat2(0.049f * bedrock, (0.007f * q_21.x) + (_e43 * 0.25f)), noise_tex, repeat_samp);
    float _e164 = noise(metal::mkfloat2((q_21.x * 0.043f) + warp, 0.005f * p_51.y), noise_tex, repeat_samp);
    float splits = metal::abs(_e164 - 0.49f);
    metal::float3 patina_1 = metal::mix(metal::mkfloat3(0.087f, 0.105f, 0.126f), metal::mkfloat3(0.231f, 0.204f, 0.18f), metal::smoothstep(0.14f, 0.86f, ((0.37f * _e155) + (0.41f * joint_3)) + (0.22f * _e43)));
    float ledge = 1.0f - metal::smoothstep(0.03f, 0.12f, metal::abs(_e155 - 0.48f));
    return ((patina_1 * stone_2) * fine) * ((0.72f + (0.33f * metal::smoothstep(0.012f, 0.095f, splits))) + (0.1f * ledge));
}

metal::float4 snowpack(
    metal::float3 p_52,
    metal::float3 n_20,
    float variation,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e7 = noise3_((p_52 * 0.036f) + metal::mkfloat3(variation), noise_tex, repeat_samp);
    float _e16 = noise((p_52.xz * 0.015f) + metal::mkfloat2(p_52.y * 0.026f), noise_tex, repeat_samp);
    float _e22 = noise3_(p_52 * metal::mkfloat3(0.17f, 0.09f, 0.18f), noise_tex, repeat_samp);
    metal::float3 ice = metal::mix(metal::mkfloat3(0.407f, 0.524f, 0.642f), metal::mkfloat3(0.855f, 0.88f, 0.91f), metal::smoothstep(0.21f, 0.77f, (_e7 * 0.63f) + (_e16 * 0.37f)));
    float relief = 1.0f - ((0.34f * (1.0f - metal::smoothstep(0.1f, 0.62f, n_20.y))) * (0.46f + (0.54f * _e7)));
    float _e63 = snow_coverage(p_52.xz, p_52.y, noise_tex, repeat_samp);
    return metal::mkfloat4((ice * relief) * (0.94f + (0.14f * _e22)), _e63);
}

metal::float3 resort_sand(
    metal::float3 base,
    metal::float3 p_53,
    metal::float3 n_21,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if (((((p_53.x < -805.0f) || (p_53.x > 429.0f)) || (p_53.z < -2410.0f)) || (p_53.z > -1210.0f)) || (p_53.y > 6.8f)) {
        return base;
    }
    float _e25 = noise(p_53.xz * 0.043f, noise_tex, repeat_samp);
    float _e29 = noise(p_53.xz * 0.121f, noise_tex, repeat_samp);
    float shelf = ((1.0f - metal::smoothstep(3.0f, 5.85f, (p_53.y + (1.33f * (_e25 - 0.5f))) + (0.64f * (_e29 - 0.5f)))) * metal::smoothstep(0.924f, 0.991f, n_21.y)) * metal::smoothstep(-0.42f, 0.36f, p_53.y);
    metal::float3 sand_1 = (metal::mkfloat3(0.74f, 0.56f, 0.33f) * ((0.77f + (0.23f * _e25)) + (0.18f * _e29))) * (0.52f + (0.48f * metal::smoothstep(0.26f, 1.95f, p_53.y)));
    return metal::mix(base, sand_1, shelf);
}

metal::float3 ridge_color(
    metal::float3 p_54,
    metal::float3 n_22,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 stone = {};
    float _e13 = noise((p_54.xz + metal::mkfloat2(p_54.y * 0.16f, p_54.y * 0.1f)) * 0.015f, noise_tex, repeat_samp);
    float _e17 = noise(p_54.xz * 0.0024f, noise_tex, repeat_samp);
    float rock_2 = metal::smoothstep(0.166f, 0.51f, (1.0f - n_22.y) + (0.163f * _e13));
    metal::float3 grass = metal::mix(metal::mkfloat3(0.082f, 0.123f, 0.051f), metal::mkfloat3(0.011f, 0.056f, 0.033f), metal::smoothstep(0.39f, 0.66f, (0.4f * _e13) + (0.6f * _e17)));
    metal::float4 _e46 = g.origin;
    metal::float4 _e51 = g.eye;
    float scale_1 = metal::length((p_54 - _e46.xyz) - _e51.xyz) * 0.0013f;
    float _e65 = noise((p_54.xz * 0.049f) + metal::mkfloat2(_e17, 0.08f * p_54.y), noise_tex, repeat_samp);
    float trees = metal::mix(0.87f + (0.29f * _e17), 0.49f + (0.92f * _e65), metal::smoothstep(0.09f, 0.38f, _e13) * (1.0f - metal::smoothstep(700.0f, 1120.0f, p_54.y)));
    metal::float3 _e86 = crags(p_54, scale_1, noise_tex, repeat_samp);
    metal::float3 ridge_3 = metal::mix(grass * trees, _e86 * ((0.65f + (0.48f * _e13)) + (0.31f * _e17)), rock_2);
    stone = ridge_3;
    if (p_54.y > SNOW_START) {
        metal::float4 _e100 = snowpack(p_54, n_22, _e13, noise_tex, repeat_samp);
        stone = metal::mix(ridge_3, _e100.xyz, _e100.w);
    }
    metal::float3 _e108 = stone;
    metal::float3 _e117 = resort_sand(metal::mix(metal::mkfloat3(0.5f, 0.376f, 0.198f), _e108, metal::smoothstep(0.55f, 5.8f, p_54.y + (2.0f * _e17))), p_54, n_22, noise_tex, repeat_samp);
    return _e117;
}

metal::float3 rock_face(
    metal::float3 p_55,
    metal::float3 n_23,
    float fp_11,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float alpine = metal::smoothstep(540.0f, 1600.0f, p_55.y) * metal::smoothstep(0.018f, 0.31f, 1.0f - n_23.y);
    if ((alpine < 0.01f) || (fp_11 > 15.0f)) {
        return n_23;
    }
    metal::float3 joint_4 = metal::mkfloat3(0.684f, 0.323f, -0.655f);
    metal::float3 fault = metal::mkfloat3(-0.269f, 0.522f, -0.796f);
    metal::float2 v_31 = metal::mkfloat2(metal::dot(joint_4, p_55), metal::dot(fault, p_55));
    float _e32 = noise3_(p_55 * 0.009f, noise_tex, repeat_samp);
    float bend_2 = _e32 - 0.5f;
    float _e43 = noise((v_31 * metal::mkfloat2(0.048f, 0.019f)) + metal::mkfloat2(bend_2 * 1.8f), noise_tex, repeat_samp);
    metal::float2 _e45 = rotate(v_31, 0.81f);
    float _e54 = noise((_e45 * metal::mkfloat2(0.021f, 0.064f)) - metal::mkfloat2(bend_2 * 1.4f), noise_tex, repeat_samp);
    metal::float2 edge_7 = metal::mkfloat2(_e43, _e54) - metal::mkfloat2(0.5f);
    metal::float3 chisel = (joint_4 * edge_7.x) + (fault * edge_7.y);
    return metal::normalize(n_23 + ((chisel - (n_23 * metal::dot(n_23, chisel))) * ((0.33f * alpine) * (1.0f - metal::smoothstep(2.0f, 15.0f, fp_11)))));
}

metal::float3 night_rock(
    metal::float3 p_56,
    metal::float3 n_24,
    metal::float3 eye_4,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 _e3 = ridge_color(p_56, n_24, g, noise_tex, repeat_samp);
    float _e6 = snow_coverage(p_56.xz, p_56.y, noise_tex, repeat_samp);
    metal::float3 base_4 = (_e3 * metal::mkfloat3(0.011f, 0.021f, 0.043f)) * (0.7f + (0.3f * n_24.y));
    if (_e6 <= 0.0f) {
        return base_4;
    }
    float _e22 = sat(metal::dot(n_24, MOON));
    float _e23 = moon_strength(g);
    float amount_1 = (_e22 * _e23) * _e6;
    float _e28 = noise3_(p_56 * 0.021f, noise_tex, repeat_samp);
    float _e33 = sat(metal::dot(metal::reflect(-(eye_4), n_24), MOON));
    float ice_1 = metal::pow(_e33, 49.0f) * metal::smoothstep(0.29f, 0.77f, _e28);
    metal::float3 ambient_1 = (_e3 * metal::mkfloat3(0.012f, 0.028f, 0.064f)) * (0.7f + (0.3f * n_24.y));
    metal::float3 lit_7 = base_4 + ((metal::mkfloat3(0.57f, 0.74f, 1.0f) * amount_1) * ((_e3 * (0.048f + (0.073f * _e28))) + metal::mkfloat3(0.23f * ice_1)));
    return metal::mix(lit_7, ambient_1, 0.5f * _e6);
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
    return (metal::mkfloat3(0.00036f, 0.0011f, 0.0023f) + (_e25 * (0.047f + (0.16f * fresnel_2)))) + (metal::mkfloat3(0.62f, 0.77f, 1.0f) * flash);
}

float slab_finish(
    metal::float2 p_57,
    float fp_12,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 slab = metal::abs(metal::fract(p_57 * 0.25f) - metal::mkfloat2(0.5f));
    float joint_5 = 1.0f - metal::smoothstep(0.003f, 0.014f + (fp_12 * 0.095f), metal::min(slab.x, slab.y));
    float _e22 = noise(p_57 * 1.32f, noise_tex, repeat_samp);
    return (0.728f + (0.15f * _e22)) - ((0.17f * joint_5) * (1.0f - metal::smoothstep(0.4f, 2.0f, fp_12)));
}

metal::float3 city_floor(
    metal::float3 base_1,
    metal::float3 p_58,
    float fp_13,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    if (((((p_58.x < 512.0f) || (p_58.x > 4550.0f)) || (p_58.z < -5600.0f)) || (p_58.z > -510.0f)) || (p_58.y < 1.0f)) {
        return base_1;
    }
    metal::float2 grid = (p_58.xz + metal::mkfloat2(2048.0f, 7168.0f)) / metal::mkfloat2(64.0f);
    metal::uint2 cell_6 = metal::cv<metal::uint2>(grid);
    metal::uint2 sub = metal::cv<metal::uint2>(metal::fract(grid) * 6.0f);
    uint bit_1 = sub.x + (6u * sub.y);
    float _e44 = g.canopy_origin.x;
    metal::float4 _e55 = blocks[((static_cast<uint>(_e44) - 16384u) + cell_6.x) + (128u * cell_6.y)];
    metal::float2 flags = _e55.zw;
    if ((static_cast<uint>((bit_1 >= 18u) ? flags.y : flags.x) & (1u << (bit_1 % 18u))) == 0u) {
        return base_1;
    }
    float _e75 = slab_finish(p_58.xz, fp_13, noise_tex, repeat_samp);
    return metal::mkfloat3(0.29f, 0.28f, 0.26f) * _e75;
}

float digit(
    metal::float2 q_6,
    uint n_25
) {
    if (metal::any(metal::abs(q_6) > metal::mkfloat2(0.47f, 0.74f))) {
        return 0.0f;
    }
    uint flags_1 = type_20 {63u, 6u, 91u, 79u, 102u, 109u, 125u, 7u, 127u, 111u}.inner[n_25 < 9u ? n_25 : 9u];
    metal::float2 u_11 = metal::abs(q_6);
    uint horizontal_1 = (u_11.y < 0.28f) ? 64u : ((q_6.y > 0.0f) ? 1u : 8u);
    uint vertical = (q_6.x > 0.0f) ? ((q_6.y > 0.0f) ? 2u : 4u) : ((q_6.y > 0.0f) ? 32u : 16u);
    float h_9 = metal::length(metal::mkfloat2(metal::max(0.0f, u_11.x - 0.21f), metal::min(u_11.y, metal::abs(u_11.y - 0.565f))));
    float v_32 = metal::length(metal::mkfloat2(metal::abs(u_11.x - 0.314f), metal::max(0.0f, metal::abs(u_11.y - 0.28f) - 0.166f)));
    return 1.0f - metal::smoothstep(0.056f, 0.101f, metal::min(((horizontal_1 & flags_1) != 0u) ? h_9 : 1.0f, ((vertical & flags_1) != 0u) ? v_32 : 1.0f));
}

metal::float3 runway(
    metal::float3 c_20,
    metal::float2 q_7,
    float grit_1,
    float dist_10,
    float fp_14,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 asphalt = {};
    metal::float3 color_5 = {};
    float ident = 0.0f;
    metal::float4 cs = g.parallel_field;
    metal::float4 field_2 = g.pavement.inner[0];
    metal::float4 taxi = g.pavement.inner[1];
    metal::float4 crossway = g.pavement.inner[2];
    metal::float2 p_69 = metal::mkfloat2(metal::min(metal::abs(q_7.x), metal::abs(q_7.x + cs.x)), metal::abs(q_7.y));
    if ((p_69.x > 550.0f) || (p_69.y > 2180.0f)) {
        return c_20;
    }
    bool inner_1 = metal::abs(q_7.x + (0.5f * cs.x)) < (0.5f * cs.x);
    float dz_2 = metal::min(metal::min(metal::min(metal::abs(p_69.y - crossway.x), metal::abs(p_69.y - crossway.y)), p_69.y), metal::min(metal::abs(p_69.y - cs.y), metal::abs(p_69.y - cs.z)));
    float dx_2 = metal::abs(p_69.x - taxi.x);
    bool link = ((inner_1 || (metal::abs(p_69.y - crossway.x) < cs.w)) || (metal::abs(p_69.y - crossway.y) < cs.w)) || ((q_7.x < -(cs.x)) && (metal::abs(p_69.y - cs.z) < cs.w));
    float side_6 = metal::min(dx_2, metal::max((p_69.x - field_2.z) + taxi.y, 0.0f));
    float fillet = metal::length(metal::max(metal::mkfloat2(0.0f), cs.ww - metal::mkfloat2(side_6, dz_2)));
    float diagonal = metal::abs((p_69.y - 920.0f) - (1.75f * (p_69.x - field_2.z))) * 0.49614f;
    bool endCap = metal::length(metal::max(metal::mkfloat2(0.0f), metal::mkfloat2(p_69.x - taxi.x, p_69.y - cs.y))) < taxi.y;
    bool taxiway = ((p_69.x <= (cs.x * 0.5f)) && (p_69.y <= (cs.y + taxi.y))) && ((((dx_2 < taxi.y) && endCap) || (((p_69.x <= taxi.x) || link) && (fillet > (cs.w - taxi.y)))) || ((p_69.x < taxi.x) && (diagonal < taxi.y)));
    if (!(taxiway) && ((p_69.x >= field_2.z) || (p_69.y >= field_2.w))) {
        if (((p_69.y < cs.y) && (p_69.x > field_2.z)) && (p_69.x < taxi.x)) {
            float _e204 = noise(q_7 * 0.028f, noise_tex, repeat_samp);
            return metal::mkfloat3(0.089f, 0.108f, 0.046f) * (((0.8f + (0.042f * metal::sin(q_7.x * 0.32f))) + (0.16f * _e204)) + (0.1f * grit_1));
        }
        float u_12 = q_7.x + 150.0f;
        float rim_2 = (u_12 > 0.0f) ? (573.0f - metal::clamp((p_69.y - 1335.0f) * 1.2f, 0.0f, 208.0f)) : (572.0f - metal::clamp((p_69.y - 1220.0f) * 0.82f, 0.0f, 185.0f));
        float bank_1 = metal::min(metal::min(rim_2 - metal::abs(u_12), 1792.0f - p_69.y), ((2050.0f - metal::abs(u_12)) - p_69.y) * 0.7071f);
        metal::float2 cell_7 = metal::mkfloat2(7.0f, 9.0f);
        metal::float2 uv_25 = q_7 / cell_7;
        metal::float2 seam_3 = metal::abs(metal::fract(uv_25 + metal::mkfloat2(0.5f)) - metal::mkfloat2(0.5f)) * cell_7;
        float _e269 = curb_line(metal::min(seam_3.x, seam_3.y), 0.044f, fp_14);
        float _e271 = noise(metal::floor(uv_25), noise_tex, repeat_samp);
        float _e281 = noise(q_7 * 0.037f, noise_tex, repeat_samp);
        float weather = ((0.775f + (0.14f * _e271)) + (0.19f * grit_1)) + (0.095f * _e281);
        metal::float3 slab_1 = metal::mkfloat3(0.341f, 0.328f, 0.302f) * (weather - (0.19f * _e269));
        metal::float3 asphalt_1 = metal::mkfloat3(0.104f, 0.117f, 0.127f) * weather;
        float _e307 = noise(metal::floor(q_7 * metal::mkfloat2(0.37f, 0.46f)), noise_tex, repeat_samp);
        metal::float3 edge_8 = metal::mkfloat3(0.159f, 0.154f, 0.142f) * ((0.56f + (0.58f * _e307)) + (0.21f * grit_1));
        if (bank_1 < 2.0f) {
            float _e319 = curb_line(bank_1, 0.86f, fp_14);
            return metal::mix(edge_8, slab_1, _e319);
        }
        float service = metal::abs(bank_1 - 18.0f);
        float parallelRoad = metal::abs(metal::abs(u_12) - 337.0f);
        float lane_1 = metal::min(service, (p_69.y < 1460.0f) ? parallelRoad : 1000.0f);
        float grid_1 = metal::abs(metal::fract(((q_7.y + 29.0f) / 145.0f) + 0.5f) - 0.5f) * 145.0f;
        float linkRoad = ((metal::abs(u_12) > 337.0f) && (p_69.y < 1450.0f)) ? grid_1 : 100.0f;
        float road = metal::min(lane_1, linkRoad);
        float _e360 = curb_line(road - 5.45f, 0.22f, fp_14);
        float _e362 = curb_line(road, 0.23f, fp_14);
        float dash = _e362 * ((metal::fract((q_7.x + q_7.y) / 10.0f) < 0.54f) ? 1.0f : 0.0f);
        metal::float3 servicePaint = metal::mix(asphalt_1, metal::mkfloat3(0.78f, 0.756f, 0.655f), metal::max(_e360, dash));
        float _e382 = curb_line(dz_2, 0.36f, fp_14);
        float gate = _e382 * ((link && (p_69.x < 193.0f)) ? 1.0f : 0.0f);
        metal::float3 pad_3 = metal::mix(slab_1, metal::mkfloat3(0.88f, 0.49f, 0.06f), gate);
        metal::float3 strip = metal::mix(pad_3, slab_1 * 0.64f, metal::smoothstep(310.0f, 319.0f, metal::abs(u_12)));
        float endZone = ((p_69.y > 1620.0f) && (p_69.x < 47.0f)) ? 1.0f : 0.0f;
        float _e427 = curb_line(metal::abs(metal::fract((p_69.y - (0.52f * p_69.x)) / 29.0f) - 0.5f) * 29.0f, 0.75f, fp_14);
        metal::float3 blast = metal::mix(asphalt_1, metal::mkfloat3(0.87f, 0.55f, 0.07f), _e427);
        return metal::mix(servicePaint, metal::mix(strip, blast, endZone), metal::smoothstep(6.0f, 6.9f, road));
    }
    float near_3 = 1.0f - metal::smoothstep(0.18f, 1.35f, fp_14);
    metal::float2 slabs = metal::mkfloat2(q_7.x / 5.4f, (q_7.y + 7.0f) / 9.0f);
    metal::float2 stitch = metal::abs(metal::fract(slabs + metal::mkfloat2(0.5f)) - metal::mkfloat2(0.5f)) * metal::mkfloat2(5.4f, 9.0f);
    float aa_5 = metal::max(0.012f, fp_14 * 0.48f);
    float gap_5 = 1.0f - metal::smoothstep(0.015f, 0.027f + aa_5, metal::min(stitch.x, stitch.y));
    float _e482 = noise(metal::floor(slabs) + metal::mkfloat2(42.0f, 136.0f), noise_tex, repeat_samp);
    float _e485 = noise(q_7 * 21.0f, noise_tex, repeat_samp);
    float grain_3 = metal::mix(0.5f, _e485, 1.0f - metal::smoothstep(0.024f, 0.092f, fp_14));
    float _e499 = noise(q_7 * 0.177f, noise_tex, repeat_samp);
    float aggregate = (0.926f + (0.085f * _e482)) + (0.036f * _e499);
    asphalt = (metal::mkfloat3(0.154f, 0.16f, 0.166f) * aggregate) * (1.0f - ((gap_5 * 0.317f) * near_3));
    metal::float3 _e522 = asphalt;
    asphalt = _e522 * ((0.76f + (0.29f * grit_1)) + (0.19f * grain_3));
    float _e529 = noise(q_7 * 0.455f, noise_tex, repeat_samp);
    float _e535 = noise(metal::mkfloat2((q_7.x * 0.54f) + _e529, q_7.y * 0.014f), noise_tex, repeat_samp);
    metal::float3 _e544 = asphalt;
    asphalt = _e544 * (1.0f - ((0.17f * near_3) * metal::smoothstep(0.696f, 0.82f, _e535)));
    color_5 = c_20;
    if ((p_69.x < field_2.z) && (p_69.y < field_2.w)) {
        metal::float3 _e554 = asphalt;
        color_5 = _e554;
        if ((p_69.x > 41.0f) || (p_69.y > 1580.0f)) {
            metal::float3 _e563 = color_5;
            color_5 = _e563 * 1.28f;
        }
        bool lane_2 = (metal::fract((q_7.y + 5.0f) / 47.0f) < 0.57f) && (p_69.y < 1474.0f);
        bool bars_1 = (((p_69.y > 1550.0f) && (p_69.y < 1599.0f)) && (p_69.x < 37.0f)) && (metal::fract(p_69.x * 0.19f) > 0.29f);
        bool mark = ((p_69.y > 1230.0f) && (p_69.y < 1283.0f)) && (metal::abs(p_69.x - 18.0f) < 4.0f);
        bool shortmark = (metal::abs(p_69.x - 22.0f) < 4.0f) && (metal::abs(p_69.y - 1410.0f) < 9.0f);
        float _e625 = sq(p_69.x - 3.7f);
        float wheels = metal::exp(-0.17f * _e625) * (1.0f - metal::smoothstep(0.0f, 600.0f, metal::abs(p_69.y - 970.0f)));
        float _e644 = noise(q_7 * 0.02f, noise_tex, repeat_samp);
        float track = metal::abs((p_69.x - 3.61f) + (_e644 * 0.59f));
        float rubber = 1.0f - metal::smoothstep(0.18f, 0.5f + aa_5, track);
        float line = 1.0f - metal::smoothstep(0.018f, 0.034f + aa_5, metal::abs(track - 0.43f));
        float _e671 = noise(metal::mkfloat2(p_69.x * 14.0f, q_7.y * 0.15f), noise_tex, repeat_samp);
        metal::float3 _e689 = color_5;
        color_5 = _e689 * ((1.0f - (0.3f * wheels)) - ((((0.095f + (0.22f * wheels)) * (rubber + (0.74f * line))) * (0.42f + _e671)) * near_3));
        float centerlight = metal::length(metal::mkfloat2(p_69.x - 0.98f, metal::abs(metal::fract(q_7.y / 15.0f) - 0.5f) * 15.0f));
        metal::float3 _e705 = color_5;
        color_5 = metal::mix(_e705, metal::mkfloat3(0.88f, 0.805f, 0.533f), near_3 * (1.0f - metal::smoothstep(0.062f, 0.13f + aa_5, centerlight)));
        float lead = metal::abs(metal::length(metal::mkfloat2(47.0f - p_69.x, 47.0f - dz_2)) - 47.0f);
        float fastLead = metal::abs((p_69.y - 920.0f) - (1.75f * (p_69.x - field_2.z))) * 0.49614f;
        if (p_69.x > 2.0f) {
            metal::float3 _e743 = color_5;
            float _e749 = curb_line(fastLead, 0.28f, fp_14);
            color_5 = metal::mix(_e743, metal::mkfloat3(0.91f, 0.56f, 0.063f), _e749);
        }
        if (((dz_2 < 47.0f) && (p_69.x > 1.0f)) && (p_69.y < cs.y)) {
            metal::float3 _e761 = color_5;
            float _e767 = curb_line(lead, 0.28f, fp_14);
            color_5 = metal::mix(_e761, metal::mkfloat3(0.91f, 0.56f, 0.063f), _e767);
        }
        bool threshold = (metal::abs(p_69.y - 1601.0f) < 1.55f) && (p_69.x < 38.0f);
        float rx = ((q_7.x > (-0.5f * cs.x)) ? q_7.x : (q_7.x + cs.x)) * metal::sign(q_7.y);
        bool left = (q_7.x > (-0.5f * cs.x)) != (q_7.y > 0.0f);
        float dy_1 = 1510.0f - p_69.y;
        if ((metal::abs(dy_1) < 32.0f) && (p_69.x < 22.0f)) {
            uint tens = (q_7.y > 0.0f) ? 3u : 1u;
            uint ones = (q_7.y > 0.0f) ? 6u : 8u;
            float _e832 = digit(metal::mkfloat2((rx + 8.0f) / 18.0f, dy_1 / 22.0f), tens);
            float _e840 = digit(metal::mkfloat2((rx - 8.0f) / 18.0f, dy_1 / 22.0f), ones);
            ident = metal::max(_e832, _e840);
            metal::float2 letter = metal::mkfloat2(rx, dy_1 - 23.0f);
            bool l_3 = ((metal::abs(letter.x + 4.0f) < 1.4f) && (metal::abs(letter.y) < 7.0f)) || ((metal::abs(letter.y + 6.0f) < 1.35f) && (metal::abs(letter.x) < 5.0f));
            bool r_10 = ((((metal::abs(letter.x + 4.0f) < 1.4f) && (metal::abs(letter.y) < 7.0f)) || ((metal::abs(letter.x) < 5.0f) && ((metal::abs(letter.y) < 1.1f) || (metal::abs(letter.y - 6.0f) < 1.1f)))) || (((metal::abs(letter.x - 4.0f) < 1.35f) && (letter.y > 0.0f)) && (letter.y < 6.0f))) || (((letter.y < 0.0f) && (letter.y > -7.0f)) && (metal::abs(letter.x + (0.7f * letter.y)) < 1.6f));
            if (left ? l_3 : r_10) {
                ident = 1.0f;
            }
        }
        float bars_aa = ((((fp_14 > 3.2f) && (p_69.y > 1550.0f)) && (p_69.y < 1599.0f)) && (p_69.x < 37.0f)) ? 0.67f : (bars_1 ? 1.0f : 0.0f);
        float _e953 = curb_line(p_69.x - 38.0f, 0.71f, fp_14);
        float _e957 = curb_line(p_69.x, 0.84f, fp_14);
        float edge_9 = metal::max(_e953, lane_2 ? _e957 : 0.0f);
        metal::float3 _e960 = color_5;
        float _e965 = ident;
        color_5 = metal::mix(_e960, metal::mkfloat3(0.94f, 0.912f, 0.842f), 0.94f * metal::max(metal::max(edge_9, _e965), metal::max(bars_aa, ((threshold || mark) || shortmark) ? 1.0f : 0.0f)));
    } else {
        color_5 = (metal::mkfloat3(0.345f, 0.323f, 0.289f) * aggregate) * (((0.79f + (0.26f * grit_1)) + (0.14f * grain_3)) - ((0.21f * gap_5) * near_3));
        float curve = ((((dx_2 <= cs.w) && (dz_2 <= cs.w)) && ((p_69.x < taxi.x) || link)) && (p_69.y < cs.y)) ? metal::abs(metal::length(cs.ww - metal::mkfloat2(dx_2, dz_2)) - cs.w) : 100.0f;
        float through = ((p_69.x <= taxi.x) || link) ? dz_2 : 100.0f;
        float fast = (p_69.x <= taxi.x) ? diagonal : 100.0f;
        float center_6 = metal::min(metal::min(through, fast), metal::min(curve, dx_2));
        bool stop_1 = ((metal::abs(p_69.x - 73.0f) < 2.2f) && (dz_2 < 14.0f)) && (metal::fract(p_69.x * 0.61f) > 0.51f);
        float _e1048 = curb_line(center_6, 0.35f, fp_14);
        metal::float3 _e1056 = color_5;
        color_5 = _e1056 * (0.8f + (0.2f * metal::smoothstep(0.4f, 5.0f, center_6)));
        metal::float3 _e1058 = color_5;
        float _e1066 = curb_line(dx_2 - 15.0f, 0.19f, fp_14);
        color_5 = metal::mix(_e1058, metal::mkfloat3(0.89f, 0.754f, 0.51f), (_e1066 * metal::smoothstep(29.0f, 36.0f, dz_2)) * metal::smoothstep(18.0f, 23.0f, fast));
        metal::float3 _e1076 = color_5;
        color_5 = metal::mix(_e1076, metal::mkfloat3(0.98f, 0.566f, 0.026f), metal::max(_e1048, stop_1 ? 1.0f : 0.0f));
    }
    metal::float3 _e1086 = color_5;
    return _e1086;
}

float gear_contact(
    metal::float3 local_3,
    const Globals& g
) {
    float tire = 0.0f;
    uint i_14 = 0u;
    float _e4 = g.canopy_origin.z;
    float _e10 = g.flap.w;
    float _e17 = g.controls.w;
    float _e24 = g.power.w;
    if ((((((_e4 > 0.5f) || (_e10 > 0.5f)) || (_e17 < 0.9f)) || (_e24 >= 9.0f)) || (local_3.y >= 0.0f)) || (metal::dot(local_3, local_3) > 196.0f)) {
        return 1.0f;
    }
    metal::float4 _e40 = g.body[0];
    metal::float4 _e45 = g.body[1];
    metal::float4 _e50 = g.body[2];
    metal::float3 body_1 = metal::transpose(metal::mkfloat3x3(_e40.xyz, _e45.xyz, _e50.xyz)) * local_3;
    metal::float2 d_13 = body_1.xz / metal::mkfloat2(2.65f, 7.5f);
    float _e61 = sat(metal::dot(d_13, d_13));
    float _e64 = sq(1.0f - _e61);
    float belly = (0.24f * _e64) * (1.0f - metal::smoothstep(1.8f, 5.8f, -(body_1.y)));
    bool loop_init_9 = true;
    while(true) {
        if (!loop_init_9) {
            uint _e150 = i_14;
            i_14 = _e150 + 1u;
        }
        loop_init_9 = false;
        uint _e79 = i_14;
        if (_e79 < 3u) {
        } else {
            break;
        }
        {
            uint _e82 = i_14;
            bool nose_2 = _e82 == 0u;
            uint _e87 = i_14;
            uint _e98 = i_14;
            float _e100 = g.gear[_e98];
            metal::float3 hub = metal::mkfloat3(nose_2 ? 0.0f : ((_e87 == 1u) ? -2.17f : 2.17f), (nose_2 ? -1.8f : -1.6f) + _e100, nose_2 ? -5.13f : 1.02f);
            metal::float4x4 _e108 = g.body;
            metal::float3 dz_3 = local_3 - (_e108 * metal::mkfloat4(hub, 0.0f)).xyz;
            float gap_6 = -(dz_3.y) - (nose_2 ? 0.3f : 0.4f);
            metal::float2 offset_5 = body_1.xz - hub.xz;
            float falloff_2 = (1.0f - metal::smoothstep(0.015f, 0.46f, gap_6)) * (1.0f - metal::smoothstep(-0.12f, 0.0f, dz_3.y));
            metal::float2 q_22 = offset_5 / metal::mkfloat2(0.56f, 0.76f);
            float _e139 = tire;
            float _e141 = sat(metal::dot(q_22, q_22));
            float _e144 = sq(1.0f - _e141);
            tire = metal::max(_e139, (0.68f * _e144) * falloff_2);
        }
        LOOP_IS_BOUNDED
    }
    float _e157 = g.controls.w;
    float _e161 = tire;
    return 1.0f - (metal::smoothstep(0.9f, 0.995f, _e157) * (belly + ((1.0f - belly) * _e161)));
}

metal::float3 field_light(
    metal::float2 q_8,
    float fp_15,
    const Globals& g
) {
    metal::float3 c_21 = {};
    float z_2 = metal::abs(q_8.y);
    float _e10 = g.parallel_field.x;
    float x_4 = metal::min(metal::abs(q_8.x), metal::abs(q_8.x + _e10));
    float pitch_4 = metal::abs(metal::fract((q_8.y / 30.0f) + 0.5f) - 0.5f) * 30.0f;
    float r_11 = metal::clamp(fp_15 * 0.52f, 0.6f, 4.1f);
    float _e34 = g.pavement.inner[0].z;
    float _e42 = g.pavement.inner[1].x;
    float _e48 = g.pavement.inner[1].y;
    metal::float3 d_14 = metal::mkfloat3(x_4, (x_4 - _e34) + 2.0f, ((x_4 - _e42) + _e48) - 0.5f);
    metal::float3 dots = metal::exp2(-(((d_14 * d_14) + metal::mkfloat3(pitch_4 * pitch_4))) / metal::mkfloat3(r_11 * r_11)) * metal::min(1.24f, 0.84f / r_11);
    float _e70 = sq((z_2 - 1601.0f) / r_11);
    float end_3 = metal::exp2(-(_e70)) * ((x_4 < 46.0f) ? 0.64f : 0.0f);
    float runway_1 = (dots.x * 0.56f) + dots.y;
    c_21 = metal::mix(metal::mkfloat3(0.87f, 0.91f, 1.0f), metal::mkfloat3(1.0f, 0.44f, 0.085f), metal::smoothstep(1100.0f, 1510.0f, z_2)) * runway_1;
    metal::float3 _e110 = c_21;
    c_21 = _e110 + ((metal::mkfloat3(0.022f, 0.235f, 1.0f) * dots.z) + (metal::mkfloat3(0.047f, 1.0f, 0.55f) * end_3));
    float apron_2 = metal::smoothstep(162.0f, 238.0f, x_4) * (1.0f - metal::smoothstep(380.0f, 540.0f, x_4));
    metal::float3 _e121 = c_21;
    return (_e121 + (metal::mkfloat3(0.007f, 0.004f, 0.0018f) * apron_2)) * (1.0f - metal::smoothstep(1620.0f, 1650.0f, z_2));
}

metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0f;
    float _e7 = noise(v_33 + metal::mkfloat2(0.43f, 0.0f), noise_tex, repeat_samp);
    float _e12 = noise(v_33 - metal::mkfloat2(0.43f, 0.0f), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise(v_33 + metal::mkfloat2(0.0f, 0.43f), noise_tex, repeat_samp);
    float _e23 = noise(v_33 - metal::mkfloat2(0.0f, 0.43f), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::mkfloat2(x_5, y_7);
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
    const metal::float4* surfaceColors,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_22 = {};
    metal::float3 lit_1 = {};
    metal::float3 sky = {};
    float k_8 = metal::rint(s_20.paint.w);
    float _e8 = sat(n_26.y);
    metal::float4 _e13 = g.pavement.inner[0];
    metal::float2 q_23 = p_59.xz - _e13.xy;
    bool airport = (metal::abs(q_23.x + 150.0f) < 584.0f) && (metal::abs(q_23.y) < 1792.0f);
    metal::float3 ambient_2 = metal::mkfloat3(0.022f, 0.046f, 0.104f) * (0.54f + (0.46f * _e8));
    float _e37 = city_halo(p_59.xz);
    metal::float3 warm_2 = metal::mkfloat3(0.137f, 0.057f, 0.014f) * _e37;
    c_22 = s_20.paint.xyz;
    if (s_20.part < 0.5f) {
        if (p_59.y > SNOW_START) {
            metal::float4 _e54 = g.eye;
            metal::float3 _e59 = night_rock(p_59, n_26, metal::normalize(_e54.xyz - s_20.p), g, noise_tex, repeat_samp);
            return _e59;
        }
        metal::float3 _e60 = ridge_color(p_59, n_26, g, noise_tex, repeat_samp);
        if (airport && (p_59.y > 20.0f)) {
            metal::float3 _e67 = runway(_e60, q_23, 0.5f, 0.0f, fp_16, g, noise_tex, repeat_samp);
            float _e72 = gear_contact(s_20.p, g);
            metal::float3 _e74 = field_light(q_23, fp_16, g);
            return (((_e67 * ambient_2) * 0.6f) * _e72) + _e74;
        }
        metal::float3 _e76 = city_floor(_e60, p_59, fp_16, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
        return _e76 * (ambient_2 + (warm_2 * 0.25f));
    }
    if ((s_20.part == 3.5f) && (k_8 == 51.0f)) {
        float _e97 = g.eye.w;
        float _e102 = noise((p_59.xz * 0.53f) + metal::mkfloat2(_e97 * 0.28f), noise_tex, repeat_samp);
        return metal::mkfloat3(0.004f, 0.103f, 0.139f) * (0.88f + (0.44f * _e102));
    }
    if ((s_20.part == 3.5f) && (k_8 == 52.0f)) {
        float _e125 = g.eye.w;
        float _e130 = noise((p_59.xz + metal::mkfloat2(p_59.y)) - metal::mkfloat2(_e125 * 3.0f), noise_tex, repeat_samp);
        return metal::mkfloat3(0.132f, 0.44f, 0.53f) * (0.75f + (0.58f * _e130));
    }
    if ((s_20.part == 4.0f) && (k_8 == 2.0f)) {
        float _e148 = g.pavement.inner[0].w;
        float end_4 = metal::abs(q_23.y) - _e148;
        float _e153 = g.eye.w;
        float chase = metal::fract((_e153 * 1.7f) + (end_4 / 420.0f));
        float flash_1 = (end_4 > 450.0f) ? (1.0f - metal::smoothstep(0.045f, 0.16f, metal::abs(chase - 0.5f))) : 0.0f;
        metal::float4 _e176 = g.eye;
        float incoming = metal::smoothstep(0.0f, 0.4f, metal::normalize(_e176.xyz - s_20.p).z * metal::sign(q_23.y));
        metal::float3 _e186 = c_22;
        return _e186 * (0.038f + (incoming * (0.96f + (3.5f * flash_1))));
    }
    if (((s_20.part == 4.0f) || ((s_20.part == 3.5f) && (k_8 == 47.0f))) || ((s_20.part >= 90.0f) && (k_8 == 4.0f))) {
        metal::float3 _e215 = c_22;
        return (airport ? 1.12f : 4.6f) * _e215;
    }
    if ((s_20.part == 7.0f) || ((s_20.part == 3.5f) && (k_8 == 31.0f))) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06f)) / metal::mkfloat2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::mkfloat3(ripple_1.x, 0.0f, ripple_1.y));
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
        CityHit _e308 = city_ray(p_59 + metal::mkfloat3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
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
    if (s_20.part == 3.5f) {
        if ((k_8 >= 24.0f) && (k_8 <= 28.0f)) {
            float _e370 = c_22.z;
            float _e378 = c_22.z;
            bool avenue_1 = ((k_8 == 24.0f) || ((k_8 == 27.0f) && (_e370 >= 4.5f))) || ((k_8 == 28.0f) && (_e378 > 14.5f));
            float _e386 = c_22.z;
            bool riverwalk = (k_8 == 27.0f) && (metal::abs(_e386 - 8.5f) < 0.01f);
            float pitch_5 = riverwalk ? 62.0f : (avenue_1 ? 31.0f : 93.0f);
            float dx_3 = metal::abs(metal::fract((s_20.paint.x / pitch_5) + (riverwalk ? 0.0f : 0.5f)) - 0.5f) * pitch_5;
            float dy_2 = riverwalk ? (s_20.paint.y + 3.39f) : (metal::abs(s_20.paint.y) - (s_20.paint.z * 0.43f));
            float pool_1 = metal::exp2(-0.023f * ((dx_3 * dx_3) + (dy_2 * dy_2)));
            metal::float3 _e429 = c_22;
            metal::float3 _e430 = district_road(k_8, _e429, p_59, fp_16, noise_tex, repeat_samp);
            metal::float3 _e434 = street_lux(p_59, n_26, blocks, _buffer_sizes);
            float _e448 = c_22.z;
            return (((_e430 * ambient_2) * 0.3f) + (_e434 * 0.63f)) + ((metal::mkfloat3(0.94f, 0.387f, 0.104f) * (0.003f + (0.046f * pool_1))) * (0.68f + (metal::min(_e448, 18.0f) * 0.021f)));
        }
        if (airport && ((k_8 == 48.0f) || (k_8 == 46.0f))) {
            float _e466 = noise(p_59.xz * 0.058f, noise_tex, repeat_samp);
            metal::float3 _e467 = c_22;
            return ((_e467 * ambient_2) * 0.54f) + ((metal::mkfloat3(0.019f, 0.009f, 0.003f) * _e466) * _e466);
        }
    }
    if (((s_20.part == 3.5f) && (k_8 >= 61.0f)) && (k_8 <= 65.0f)) {
        if (k_8 == 63.0f) {
            metal::float3 _e493 = c_22;
            return metal::mkfloat3(0.36f, 0.208f, 0.102f) + (0.08f * _e493);
        }
        if (k_8 == 64.0f) {
            float edge_10 = metal::abs(p_59.x - 1917.0f);
            float _e505 = sq(edge_10 - 24.0f);
            float aisle = metal::exp2(-0.004f * _e505) * (1.0f - metal::smoothstep(-2040.0f, -2010.0f, p_59.z));
            metal::float3 _e516 = c_22;
            return _e516 * ((metal::mkfloat3(0.021f, 0.037f, 0.071f) * (0.5f + (0.7f * _e8))) + (metal::mkfloat3(0.14f, 0.078f, 0.032f) * aisle));
        }
        if ((k_8 == 62.0f) || (k_8 == 65.0f)) {
            metal::float2 q0_ = p_59.xz - metal::mkfloat2(1625.0f, -3720.0f);
            float row_1 = metal::clamp(metal::rint(((q0_.y * 29.0f) - (4.4f * q0_.x)) / 1364.8f), 0.0f, 3.0f);
            float col_2 = metal::clamp(metal::rint((q0_.x + (7.0f * row_1)) / 29.0f), 0.0f, 1.0f);
            metal::float2 local_5 = q0_ - metal::mkfloat2((29.0f * col_2) - (7.0f * row_1), (46.0f * row_1) + (4.4f * col_2));
            metal::float2 d_15 = metal::abs(metal::mkfloat2(metal::dot(local_5, metal::mkfloat2(0.988f, 0.1544f)), metal::dot(local_5, metal::mkfloat2(-0.1544f, 0.988f))));
            float _e591 = sq(d_15.x - 6.0f);
            float _e597 = sq(d_15.y - 9.0f);
            float spill = metal::exp2((-0.008f * _e591) - (0.007f * _e597));
            float edge_11 = 1.0f - metal::smoothstep(16.0f, 28.0f, metal::max(d_15.x, d_15.y));
            metal::float3 lux = (metal::mkfloat3(0.36f, 0.391f, 0.416f) * (0.1f + (0.9f * spill))) * edge_11;
            metal::float3 _e620 = c_22;
            metal::float3 _e626 = lamp_irradiance(p_59, n_26, false, blocks, _buffer_sizes);
            metal::float3 _e627 = c_22;
            return (_e620 * (lux + (ambient_2 * 0.12f))) + (_e626 * _e627);
        }
        float theta_2 = metal::atan2(p_59.x - 1484.0f, p_59.z + 2975.0f);
        float _e646 = sq(metal::sin(theta_2 * 12.0f));
        float graze = ((0.12f + (0.16f * (1.0f - _e8))) + (0.19f * _e646)) * (1.0f - (0.83f * metal::smoothstep(52.0f, 83.0f, p_59.y)));
        metal::float3 _e659 = c_22;
        return (_e659 * graze) * metal::mkfloat3(1.0f, 0.812f, 0.6f);
    }
    bool glass_4 = (s_20.part == 3.5f) && ((((k_8 == 32.0f) || (k_8 == 37.0f)) || (k_8 == 49.0f)) || (k_8 == 59.0f));
    bool block_2 = (s_20.part == 3.5f) && (((k_8 >= 1.0f) && (k_8 <= 5.0f)) || ((k_8 >= 54.0f) && (k_8 <= 58.0f)));
    bool terminal_1 = (s_20.part == 8.0f) && airport;
    lit_1 = ambient_2 + ((warm_2 * (0.5f + (0.42f * (1.0f - _e8)))) * (1.0f - metal::smoothstep(45.0f, 209.0f, p_59.y)));
    if (airport) {
        bool east = q_23.x > 0.0f;
        float row_2 = east ? ((p_59.z > 6200.0f) ? 7040.0f : 4910.0f) : 5517.0f;
        float last = (east && (p_59.z > 6200.0f)) ? 5.0f : 4.0f;
        float dz_4 = p_59.z - (row_2 + (64.0f * metal::clamp(metal::rint((p_59.z - row_2) / 64.0f), 0.0f, last)));
        float dx_4 = p_59.x - (east ? 1357.0f : 602.0f);
        float pool_2 = metal::exp2(((-0.0016f * dx_4) * dx_4) - ((0.0031f * dz_4) * dz_4)) * (1.0f - metal::smoothstep(2.0f, 10.0f, p_59.y - 24.0f));
        sky = ambient_2 * 0.64f;
        if ((s_20.part == 1.0f) && (n_26.y > 0.9f)) {
            float _e779 = gear_contact(s_20.p, g);
            metal::float3 _e780 = sky;
            sky = _e780 * _e779;
        }
        metal::float3 _e782 = sky;
        lit_1 = (_e782 + metal::mkfloat3(0.017f, 0.012f, 0.007f)) + (metal::mkfloat3(0.127f, 0.076f, 0.033f) * pool_2);
    }
    if (!(airport) && ((s_20.part == 3.5f) || (s_20.part == 1.0f))) {
        bool wall_3 = (metal::abs(n_26.y) < 0.7f) && !(glass_4);
        bool masonry_1 = wall_3 && ((block_2 || (s_20.part == 1.0f)) || ((k_8 >= 38.0f) && (k_8 <= 41.0f)));
        metal::float3 _e824 = lamp_irradiance(p_59, n_26, masonry_1, blocks, _buffer_sizes);
        lit_1 = metal::mkfloat3(0.0004f, 0.00066f, 0.0011f) + (_e824 * (wall_3 ? 1.78f : 1.0f));
    }
    if ((metal::abs(n_26.y) < 0.67f) && (((glass_4 || block_2) || terminal_1) || (s_20.part == 1.0f))) {
        if (((s_20.part == 3.5f) && (k_8 >= 54.0f)) && (k_8 <= 59.0f)) {
            metal::float3 _e850 = kovik_rooms(k_8, p_59, n_26, fp_16, noise_tex, repeat_samp);
            metal::float3 _e851 = c_22;
            metal::float3 _e852 = lit_1;
            return _e850 + (_e851 * ((0.64f * _e852) + (0.14f * ambient_2)));
        }
        bool ordinary_2 = (s_20.part == 1.0f) || ((s_20.part == 3.5f) && ((k_8 == 49.0f) || ((s_20.paint.w - k_8) > 0.125f)));
        metal::float3 _e877 = room_light(p_59, n_26, fp_16, glass_4 || terminal_1, terminal_1, ordinary_2, noise_tex, repeat_samp);
        metal::float3 _e882 = c_22;
        metal::float3 _e883 = lit_1;
        return (_e877 * (airport ? 0.39f : 1.0f)) + ((_e882 * _e883) * 0.64f);
    }
    metal::float3 _e888 = c_22;
    metal::float3 _e889 = lit_1;
    return (_e888 * _e889) * (1.0f - (0.32f * s_20.occlusion.y));
}

metal::float4 hills(
    Surface s_21,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 rock = {};
    float direct_1 = 0.0f;
    float cloud = 1.0f;
    metal::float3 n_32 = metal::normalize(s_21.n);
    metal::float3 p_70 = s_21.local;
    metal::float4 _e8 = g.pavement.inner[0];
    metal::float2 q_25 = metal::mkfloat3(p_70).xz - _e8.xy;
    bool airport_1 = ((metal::abs(q_25.x + 150.0f) < 710.0f) && (metal::abs(q_25.y) < 2210.0f)) && (s_21.local[1] > 20.0f);
    metal::float3 _e28 = metal::fwidth(s_21.local);
    float footprint = metal::max(0.01f, metal::length(_e28));
    bool _e31 = at_night(g);
    if (_e31) {
        if (airport_1 || metal::all(metal::abs(metal::mkfloat3(p_70).xz - metal::mkfloat2(2496.0f, -3072.0f)) < metal::mkfloat2(2048.0f, 2560.0f))) {
            metal::float3 _e44 = night_scene(s_21, p_70, n_32, footprint, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
            metal::float3 _e46 = fog(_e44, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e47 = tonemap(_e46);
            return _e47;
        }
        metal::float4 _e50 = g.eye;
        metal::float3 _e55 = night_rock(p_70, n_32, metal::normalize(_e50.xyz - s_21.p), g, noise_tex, repeat_samp);
        metal::float3 _e57 = fog(_e55, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e58 = tonemap(_e57);
        return _e58;
    }
    metal::float3 _e59 = ridge_color(p_70, n_32, g, noise_tex, repeat_samp);
    metal::float3 _e60 = city_floor(_e59, p_70, footprint, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
    rock = _e60;
    if (airport_1) {
        metal::float3 _e62 = rock;
        metal::float4 _e67 = g.eye;
        metal::float3 _e71 = runway(_e62, q_25, 0.5f, metal::length(s_21.p - _e67.xyz), footprint, g, noise_tex, repeat_samp);
        rock = _e71;
    }
    bool _e72 = no_direct_sun(g);
    if (!(_e72)) {
        metal::float4 _e80 = g.sun;
        float _e83 = sat(metal::dot(n_32, _e80.xyz));
        direct_1 = _e83 * (1.0f - (0.97f * s_21.paint.w));
        metal::float4 _e96 = g.sun;
        float _e106 = g.sun.y;
        float _e113 = noise((metal::mkfloat3(p_70).xz + ((_e96.xz * (2600.0f - s_21.local[1])) / metal::mkfloat2(metal::max(0.02f, _e106)))) * 0.0005f, noise_tex, repeat_samp);
        cloud = 1.0f - (0.52f * metal::smoothstep(0.42f, 0.72f, _e113));
    }
    float _e119 = twilight(g);
    metal::float3 _e120 = rock;
    metal::float3 _e128 = sunColor(g);
    float _e129 = direct_1;
    float _e135 = cloud;
    metal::float3 _e138 = late_fill(g);
    float _e150 = direct_1;
    metal::float3 lit_8 = (_e120 * (1.0f - (s_21.paint.w * 0.2f))) * ((_e128 * ((_e129 * (1.19f + (0.64f * _e119))) * _e135)) + (((_e138 * metal::mkfloat3(0.184f, 0.225f, 0.266f)) * (0.67f + (0.33f * n_32.y))) * (1.0f - (_e119 * (_e72 ? 0.24f : (0.51f - (0.31f * _e150)))))));
    metal::float3 _e164 = fog(lit_8, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e165 = tonemap(_e164);
    return _e165;
}

float water_shadow(
    metal::float3 p_60,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    float _e1 = ridge_eclipse(p_60, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    return _e1;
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
    float d_16 = metal::max(0.0f, depth_1) * metal::mix(1.0f, 1.85f, lake_1);
    float reach_9 = 1.0f - metal::smoothstep(1.5f, 7.6f, d_16);
    float fine_1 = 1.0f - metal::smoothstep(95.0f, 530.0f, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367f);
    float _e37 = g.eye.w;
    float _e40 = noise((xz_5 * 0.38f) + (metal::mkfloat2(0.21f, -0.32f) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21f * (_e40 - 0.5f))) + (0.08f * (grain - 0.5f))) - 0.5f);
    float head = 1.0f - metal::smoothstep(0.03f, 0.15f, lip_1);
    float back_1 = 1.0f - metal::smoothstep(0.09f, 0.36f, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise((xz_5 * 1.96f) + (metal::mkfloat2(0.56f, -0.64f) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33f, 0.68f, ((0.43f * _e40) + (0.32f * grain)) + (0.25f * _e76));
    float churn = ((1.0f - metal::smoothstep(0.2f, 1.75f, d_16)) * (0.09f + (0.4f * streak))) * (0.43f + (0.57f * _e40));
    float _e127 = sat(((churn + (reach_9 * metal::mix(0.25f * streak, (head * (0.18f + (0.88f * streak))) + ((back_1 * streak) * 0.48f), fine_1))) * (1.0f - metal::smoothstep(810.0f, 1960.0f, dist_11))) * metal::mix(1.0f, 0.92f, lake_1));
    return _e127;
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

Surface place(
    MeshIn v_16,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 world_1 = {};
    metal::float3 normal_1 = {};
    metal::float4 farm = metal::mkfloat4(-855.0f, 8490.0f, -448.0f, -475.0f);
    float ridge_1 = 0.0f;
    world_1 = v_16.p;
    normal_1 = v_16.n;
    if ((v_16.part == 4.0f) && (v_16.c.w == 2.0f)) {
        metal::float4 _e18 = g.pavement.inner[0];
        metal::float2 q_26 = v_16.p.xz - _e18.xy;
        float _e24 = g.parallel_field.x;
        float _e31 = g.parallel_field.x;
        float axis_2 = (q_26.x > (-0.5f * _e31)) ? 0.0f : -(_e24);
        float _e40 = g.pavement.inner[0].x;
        metal::float3 center_7 = metal::mkfloat3((_e40 + axis_2) + metal::rint(q_26.x - axis_2), 25.535f, v_16.p.z);
        metal::float4 _e52 = g.eye;
        metal::float4 _e57 = g.origin;
        bool _e63 = at_night(g);
        bool _e69 = at_night(g);
        float radius_3 = metal::clamp(metal::length((center_7 - _e52.xyz) - _e57.xyz) * (_e63 ? 0.00255f : 0.00195f), 1.0f, _e69 ? 4.5f : 10.0f);
        metal::float3 _e81 = world_1;
        world_1 = _e81 + metal::mkfloat3((v_16.p.xy - center_7.xy) * (radius_3 - 1.0f), 0.0f);
    }
    if (v_16.part == 88.0f) {
        metal::float3 _e86 = world_1;
        float along_1 = metal::dot(_e86.xz - metal::mkfloat2(-7968.0f, 5088.0f), metal::mkfloat2(-0.36f, 0.9329523f));
        float phase_2 = metal::rint(along_1 / 32.0f) * 0.76f;
        float _e104 = g.eye.w;
        float _e112 = g.climate.x;
        float sway = metal::sin((_e104 * 1.62f) + phase_2) * (0.026f + (0.012f * _e112));
        metal::float3 _e123 = world_1;
        world_1 = _e123 + (metal::mkfloat3(0.9329523f, 0.0f, 0.36f) * sway);
    } else {
        if (v_16.part == 87.0f) {
            metal::float2 q_27 = metal::mkfloat2(-7936.0f + ((v_16.c.w - 2.5f) * 4.8f), 4905.2f);
            float _e141 = g.eye.w;
            float roll = 0.046f * metal::sin((_e141 * 1.86f) + (v_16.c.w * 1.73f));
            metal::float3 _e152 = world_1;
            metal::float2 _e158 = rotate(_e152.xy - metal::mkfloat2(q_27.x, 738.0f), roll);
            float _e162 = g.eye.w;
            float bob = 0.076f * metal::sin((_e162 * 1.25f) + (1.51f * v_16.c.w));
            float _e179 = world_1.z;
            world_1 = metal::mkfloat3(_e158 + metal::mkfloat2(q_27.x, 738.0f + bob), _e179);
            metal::float2 _e183 = rotate(v_16.n.xy, roll);
            normal_1 = metal::mkfloat3(_e183, v_16.n.z);
        } else {
            if ((v_16.part >= 70.0f) && (v_16.part < 84.0f)) {
                uint bits = static_cast<uint>(v_16.c.w);
                metal::float2 delta_4 = (metal::mkfloat2(static_cast<float>(bits & 4095u), static_cast<float>(bits >> 12u)) - metal::mkfloat2(2048.0f)) / metal::mkfloat2(16.0f);
                metal::float2 centre = (metal::rint(v_16.p.xz * 16.0f) / metal::mkfloat2(16.0f)) - delta_4;
                metal::float4 _e221 = g.origin;
                metal::float4 _e226 = g.eye;
                float reach_10 = metal::length((centre - _e221.xz) - _e226.xz);
                if (reach_10 < 1008.0f) {
                    metal::float3 _e232 = surface_swell(centre, g);
                    metal::float3 wave = _e232 * (1.0f - metal::smoothstep(690.0f, 1008.0f, reach_10));
                    float strength_1 = (v_16.part >= 79.0f) ? 0.39f : 0.76f;
                    float _e253 = world_1.y;
                    world_1.y = _e253 + (strength_1 * (wave.x + (metal::dot(wave.yz, delta_4) * 0.22f)));
                }
            } else {
                if ((v_16.part > 9.5f) && (v_16.part < 58.0f)) {
                    int k_9 = static_cast<int>(v_16.part) - 10;
                    int park_1 = k_9 / 16;
                    float i_20 = static_cast<float>((k_9 % 16) / 4);
                    float j_4 = static_cast<float>(k_9 % 4);
                    if (park_1 == 1) {
                        farm = metal::mkfloat4(1820.0f, 9360.0f, 421.0f, 453.0f);
                    }
                    if (park_1 == 2) {
                        farm = metal::mkfloat4(-2690.0f, 5280.0f, 457.0f, 480.0f);
                    }
                    metal::float4 _e296 = farm;
                    float _e299 = farm.z;
                    float _e305 = farm.w;
                    metal::float2 centre_1 = _e296.xy + metal::mkfloat2((i_20 * _e299) + (j_4 * 31.0f), (j_4 * _e305) - (i_20 * 79.0f));
                    float _e313 = hash(v_16.part);
                    float _e319 = g.eye.w;
                    float _e323 = hash(v_16.part + 0.3f);
                    float a_22 = (_e313 * 6.28f) + (_e319 * (0.77f + (0.11f * _e323)));
                    metal::float2 _e332 = rotate(v_16.p.xy, a_22);
                    metal::float3 pos_4 = metal::mkfloat3(_e332, v_16.p.z) + metal::mkfloat3(0.0f, 128.0f, 8.31f);
                    metal::float2 _e343 = rotate(pos_4.xz, -0.486f);
                    metal::float2 xz_7 = _e343 + centre_1;
                    world_1 = metal::mkfloat3(xz_7.x, pos_4.y, xz_7.y);
                    metal::float2 _e351 = rotate(v_16.n.xy, a_22);
                    metal::float3 n_33 = metal::mkfloat3(_e351, v_16.n.z);
                    metal::float2 _e357 = rotate(n_33.xz, -0.486f);
                    normal_1 = metal::mkfloat3(_e357.x, n_33.y, _e357.y);
                } else {
                    if (v_16.part == 6.0f) {
                        metal::float3 _e374 = surface_swell(metal::rint(v_16.p.xz / metal::mkfloat2(10.0f)) * 10.0f, g);
                        float _e378 = world_1.y;
                        world_1.y = _e378 + (_e374.x * 0.5f);
                    }
                }
            }
        }
    }
    metal::float4 payload = v_16.c;
    metal::float3 _e381 = world_1;
    metal::float4 _e384 = g.origin;
    metal::float3 p_71 = _e381 - _e384.xyz;
    metal::float3 _e387 = world_1;
    metal::float4 _e390 = g.eye;
    metal::float3 local_6 = (v_16.part == 3.5f) ? (p_71 - _e390.xyz) : _e387;
    bool _e399 = no_direct_sun(g);
    if (!(_e399)) {
        if (v_16.part == 7.0f) {
            bool _e408 = sunset(g);
            if ((v_16.c.w <= -1.0f) && _e408) {
                ridge_1 = -1.0f - v_16.c.w;
            } else {
                metal::float3 _e414 = world_1;
                float _e415 = water_shadow(_e414, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
                ridge_1 = _e415;
            }
        } else {
            if ((v_16.part == 86.0f) || (v_16.part == 89.0f)) {
                metal::float3 _e423 = world_1;
                float _e424 = ridge_eclipse(_e423, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
                ridge_1 = _e424;
            }
        }
    }
    metal::float4x4 _e427 = g.vp;
    metal::float3 _e431 = normal_1;
    float _e433 = ridge_1;
    return Surface {_e427 * metal::mkfloat4(p_71, 1.0f), p_71, _e431, payload, local_6, v_16.part, metal::mkfloat2(_e433, 0.0f)};
}

struct F1Surface {
    metal::float4 color;
    bool complete;
};

inline F1Surface f1_forward(
    Surface s_22,
    metal::float3 p_72, metal::float3 n_27, float dist_16, float footprint_1,
    float light_5, float vis_3, metal::float3 c_23,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 finish = {};
    if ((s_22.paint.w >= 47.0f) && (s_22.paint.w <= 53.0f)) {
        if (s_22.paint.w == 51.0f) {
            float d_17 = metal::length(p_72.xz - metal::mkfloat2(2462.0f, -3302.0f));
            float _e2222 = g.eye.w;
            float _e2229 = noise(p_72.xz * 0.77f, noise_tex, repeat_samp);
            float ripple_2 = metal::sin(((d_17 * 3.1f) - (_e2222 * 3.8f)) + (_e2229 * 5.0f));
            metal::float3 _e2234 = c_23;
            metal::float3 _e2249 = fog((_e2234 * (0.86f + (0.18f * ripple_2))) + (metal::mkfloat3(0.11f) * metal::pow(metal::max(0.0f, ripple_2), 9.0f)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2250 = tonemap(_e2249);
            return F1Surface { _e2250, true };
        }
        if (s_22.paint.w == 52.0f) {
            float _e2260 = g.eye.w;
            float _e2267 = noise3_((p_72 * 0.93f) - metal::mkfloat3(0.0f, 4.1f * _e2260, 0.0f), noise_tex, repeat_samp);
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
            metal::float3 soft = (_e2314 * 0.092f) + metal::mkfloat3(0.008f, 0.012f, 0.018f);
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
                finish = _e2488 + ((metal::mix(metal::mkfloat3(0.076f, 0.066f, 0.054f), metal::mkfloat3(0.38f, 0.46f, 0.52f), _e2480) * rim_6) * _e2486);
                metal::float3 _e2490 = sunColor(g);
                float _e2493 = vis_3;
                metal::float3 _e2497 = finish;
                finish = _e2497 + ((((_e2490 * glint_1) * light_5) * _e2493) * 0.44f);
            } else {
                if (s_22.paint.w == 35.0f) {
                    float _e2511 = noise((p_72.xz * 2.4f) + metal::mkfloat2(p_72.y * 1.8f), noise_tex, repeat_samp);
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
    return F1Surface { metal::mkfloat4(c_23, 0.0f), false };
}

inline metal::float4 f1_landscape(
    Surface s_22,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_27 = {};
    float vis_3 = 0.0f;
    float jet_1 = 1.0f;
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::mkfloat3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
    float exposed = 1.0f;
    metal::float3 reflectedSky = metal::mkfloat3(0.0f);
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
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::mkfloat4(0.106f, 0.069f, 0.043f, 0.026f), metal::mkfloat4(0.198f, 0.276f, 0.236f, 0.406f), metal::mkfloat4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mkfloat4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mkfloat2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::mkfloat2(-0.31f, 0.24f) * _e329)) / metal::mkfloat2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::mkfloat2(0.27f, -0.11f) * _e347)) / metal::mkfloat2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mkfloat3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mkfloat3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mkfloat3(0.33f, 0.155f, 0.147f), metal::mkfloat3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mkfloat3(0.172f, 0.157f, 0.118f), metal::mkfloat3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mkfloat3(0.009f, 0.033f, 0.046f), metal::mkfloat3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mkfloat3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::mkfloat2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise((p_72.xz - advect) * metal::mkfloat2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::mkfloat2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::mkfloat2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mkfloat3(0.5f, 0.36f, 0.51f);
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
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mkfloat2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mkfloat2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mkfloat2(1.04f, 0.41f));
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
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mkfloat2(3276.0f, -4989.0f) : (east_1 ? metal::mkfloat2(9048.0f, -4722.0f) : (upper_2 ? metal::mkfloat2(5071.0f, -7345.0f) : metal::mkfloat2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mkfloat2(0.9f, 0.436f) : (east_1 ? metal::mkfloat2(0.841f, 0.541f) : (upper_2 ? metal::mkfloat2(0.982f, 0.189f) : metal::mkfloat2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::mkfloat3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::mkfloat2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::mkfloat2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::mkfloat2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mkfloat3(0.037f, 0.144f, 0.165f), metal::mkfloat3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mkfloat3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::mkfloat2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mkfloat3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mkfloat3(1.03f, 0.67f, 0.84f);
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
                metal::float3 _e1040 = runway(metal::mkfloat3(0.0f), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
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
            float _e1088 = fbm((p_72.xz + metal::mkfloat2(p_72.y * 0.21f, p_72.y * 0.14f)) * 0.026f, noise_tex, repeat_samp);
            float _e1092 = n_27.y;
            float rock_3 = metal::smoothstep(0.196f, 0.517f, (1.0f - _e1092) + (0.16f * _e1088));
            float _e1102 = fbm(p_72.xz * 0.0031f, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::mkfloat3(0.067f, 0.133f, 0.047f), metal::mkfloat3(0.36f, 0.32f, 0.137f), _e1102 * _e1102);
            c_23 = metal::mix(fields, metal::mkfloat3(0.013f, 0.066f, 0.042f), metal::smoothstep(0.46f, 0.66f, (_e1088 * 0.41f) + (_e1102 * 0.59f)));
            metal::float3 _e1126 = c_23;
            c_23 = metal::mix(_e1126, metal::mkfloat3(0.148f, 0.136f, 0.115f) * (0.53f + (_e1088 * 0.97f)), rock_3);
            metal::float3 _e1146 = c_23;
            c_23 = metal::mix(metal::mkfloat3(0.61f, 0.467f, 0.261f) * (0.79f + (0.26f * _e1088)), _e1146, metal::smoothstep(0.55f, 5.8f, p_72.y + (2.0f * _e1102)));
            float _e1173 = fbm(metal::mkfloat2((p_72.x * 0.031f) + (p_72.z * 0.026f), (p_72.y * 0.064f) + (metal::sin(p_72.z * 0.004f) * 0.66f)), noise_tex, repeat_samp);
            float _e1186 = fbm(metal::mkfloat2((p_72.z + (p_72.x * 0.67f)) * 0.018f, (p_72.y * 0.009f) + _e1102), noise_tex, repeat_samp);
            float _e1204 = fbm(metal::mkfloat2((p_72.x - p_72.z) * 0.02f, ((p_72.y + (p_72.x * 0.037f)) + (p_72.z * 0.17f)) * 0.151f), noise_tex, repeat_samp);
            metal::float3 _e1212 = c_23;
            c_23 = _e1212 * ((0.4f + (_e1088 * 0.45f)) + (_e1173 * 0.27f));
            metal::float3 _e1223 = c_23;
            c_23 = _e1223 * metal::mix(1.0f, (0.49f + (_e1186 * 0.52f)) + (_e1204 * 0.44f), rock_3);
            float _e1228 = n_27.y;
            float grove = ((1.0f - metal::smoothstep(0.31f, 0.58f, 1.0f - _e1228)) * metal::smoothstep(15.0f, 100.0f, p_72.y)) * (1.0f - metal::smoothstep(760.0f, 1190.0f, p_72.y));
            metal::float3 _e1246 = c_23;
            float _e1254 = noise(p_72.xz * 0.25f, noise_tex, repeat_samp);
            c_23 = metal::mix(_e1246, metal::mkfloat3(0.013f, 0.067f, 0.034f) * (0.48f + (_e1254 * 0.91f)), grove * metal::smoothstep(0.32f, 0.65f, _e1102));
            float _e1283 = fbm(metal::mkfloat2((((p_72.x * 0.75f) - p_72.z) * 0.0065f) + (_e1102 * 0.82f), (p_72.y + (p_72.z * 0.26f)) * 0.019f), noise_tex, repeat_samp);
            float _e1289 = noise((p_72.xz * 0.134f) + metal::mkfloat2(_e1102), noise_tex, repeat_samp);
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
                    metal::float3 gravel = metal::mix(metal::mkfloat3(0.14f, 0.127f, 0.095f), metal::mkfloat3(0.32f, 0.285f, 0.216f), _e1395);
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
                metal::float2 dunes = _e1517 * metal::mkfloat2(0.57f, 2.29f);
                float _e1528 = noise(dunes * 0.077f, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07f * _e1399)) + (_e1528 * 6.42f));
                float _e1536 = noise(p_72.xz * 7.25f, noise_tex, repeat_samp);
                float close = 1.0f - metal::smoothstep(0.08f, 0.41f, footprint_1);
                float grain_4 = ((0.28f * (_e1536 - 0.5f)) - (0.33f * metal::smoothstep(0.83f, 0.97f, _e1536))) * close;
                float line_1 = 0.16f * metal::smoothstep(0.66f, 0.81f, _e1395);
                metal::float3 _e1576 = c_23;
                c_23 = _e1576 * (1.0f + ((beach * ((((0.064f * dune) + grain_4) + (0.14f * (_e1399 - 0.5f))) - line_1)) * (1.0f - metal::smoothstep(430.0f, 740.0f, dist_16))));
                metal::float3 _e1584 = c_23;
                c_23 = _e1584 + ((metal::mkfloat3(0.004f, 0.012f, 0.02f) * beach) * tide);
            }
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68f, 0.95f, _e1589) * metal::smoothstep(2.0f, 8.0f, p_72.y)) * (1.0f - metal::smoothstep(670.0f, 1010.0f, p_72.y));
            metal::float2 _e1605 = rotate(p_72.xz, 0.417f);
            float _e1612 = noise((_e1605 * metal::mkfloat2(0.064f, 0.48f)) + metal::mkfloat2(_e1283), noise_tex, repeat_samp);
            float _e1619 = noise((_e1605 * 0.109f) + metal::mkfloat2(_e1399 * 0.24f), noise_tex, repeat_samp);
            float _e1624 = noise(_e1605 * metal::mkfloat2(0.61f, 1.31f), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43f, 0.8f, ((0.41f * _e1102) + (0.35f * _e1619)) + (0.24f * _e1399));
            metal::float3 turf = metal::mix(metal::mkfloat3(0.041f, 0.088f, 0.034f), metal::mkfloat3(0.252f, 0.2f, 0.091f), fieldWear);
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
            c_23 = metal::mix(_e1699, metal::mkfloat3(0.029f, 0.086f, 0.024f) * (0.66f + (0.72f * _e1619)), (_e1685.z * lotMask) * 0.93f);
            if (_e1685.y > 0.0f) {
                metal::float2 slab_2 = p_72.xz / metal::mkfloat2(3.6f);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::mkfloat2(0.5f)) * 3.6f;
                float cut_2 = (1.0f - metal::smoothstep(0.009f, 0.024f + (footprint_1 * 0.45f), metal::min(joint_6.x, joint_6.y))) * (1.0f - metal::smoothstep(0.05f, 0.47f, footprint_1));
                float _e1753 = noise(metal::floor(slab_2 + metal::mkfloat2(0.5f)), noise_tex, repeat_samp);
                metal::float3 cement = metal::mkfloat3(0.272f, 0.264f, 0.244f) * (((0.73f + (0.18f * _e1753)) + (0.32f * _e1624)) - (0.29f * cut_2));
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
                            float _e2007 = noise3_((p_72 * 0.416f) + metal::mkfloat3(shelf_1 * 5.0f), noise_tex, repeat_samp);
                            float _e2015 = noise3_((p_72 * metal::mkfloat3(0.95f, 3.0f, 1.4f)) + metal::mkfloat3(_e2007), noise_tex, repeat_samp);
                            float _e2018 = noise3_(p_72 * 5.1f, noise_tex, repeat_samp);
                            float _e2022 = n_27.y;
                            float _e2023 = sat(_e2022);
                            float moss = metal::smoothstep(0.63f, 0.98f, _e2015 + (0.25f * _e2023)) * metal::smoothstep(0.67f, 1.7f, p_72.y);
                            metal::float3 _e2034 = surface_swell(p_72.xz, g);
                            float _e2043 = noise(p_72.xz * 0.71f, noise_tex, repeat_samp);
                            float waterline = ((_e2034.x * 0.36f) + 0.63f) + (0.32f * _e2043);
                            float damp = 1.0f - metal::smoothstep(waterline - 0.19f, waterline + 0.55f, p_72.y);
                            metal::float3 lichen = metal::mkfloat3(0.203f, 0.227f, 0.06f) * (0.56f + (0.51f * _e2018));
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
                            c_23 = metal::mix(_e2098, ((_e2099 * 0.54f) + metal::mkfloat3(0.01f, 0.026f, 0.026f)) + (((_e2107 * 0.37f) * spec) * _e2111), damp);
                        } else {
                            if (s_22.part == 85.0f) {
                                metal::float2 line_2 = metal::mkfloat2(metal::dot(p_72.xz, metal::mkfloat2(0.487f, 0.81f)), p_72.y);
                                float wood_2 = 1.0f - metal::smoothstep(0.005f, 0.028f + footprint_1, metal::abs(metal::fract(line_2.y * 6.0f) - 0.5f));
                                float _e2145 = noise(metal::mkfloat2(line_2.x * 1.45f, line_2.y * 22.0f), noise_tex, repeat_samp);
                                float _e2149 = noise(p_72.xz * 0.33f, noise_tex, repeat_samp);
                                metal::float3 _e2166 = c_23;
                                c_23 = _e2166 * (((0.76f + (0.26f * _e2149)) + (0.22f * _e2145)) - ((0.23f * wood_2) * (1.0f - metal::smoothstep(0.021f, 0.22f, footprint_1))));
                                float _e2169 = n_27.y;
                                if ((_e2169 > 0.87f) && (p_72.x < -7800.0f)) {
                                    metal::float2 boards = metal::mkfloat2(p_72.x, p_72.z) * metal::mkfloat2(0.415f, 4.7f);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::mkfloat2(0.5f));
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
                                        metal::float2 uv_26 = metal::mkfloat2(metal::dot(p_72.xz, metal::normalize(metal::mkfloat2(_e2585, -(_e2587)) + metal::mkfloat2(0.00001f))) * (0.254f + (0.09f * k_10)), p_72.y * 0.292f);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::mkfloat2(0.5f));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127f, 0.003f, 0.35f);
                                        metal::float2 mask_5 = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.416f, 0.32f) - metal::mkfloat2(radius_4), metal::mkfloat2(0.416f, 0.32f) + metal::mkfloat2(radius_4), brick_1);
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
                                        metal::float3 paneColor = (metal::mkfloat3(0.022f, 0.052f, 0.079f) + (_e2671 * (0.086f + (0.11f * k_10)))) + metal::mkfloat3(0.082f * metal::mix(_e2679, 0.5f, blur_2));
                                        float stripe_1 = 1.0f - metal::smoothstep(0.19f, 0.22f, metal::abs(metal::fract((p_72.y * 0.028f) + k_10) - 0.5f));
                                        metal::float3 _e2699 = c_23;
                                        c_23 = (metal::mix(_e2699, paneColor, window_1) * (0.8f + (0.2f * metal::smoothstep(8.0f, 62.0f, p_72.y)))) * (1.0f - (0.153f * stripe_1));
                                        if (k_10 < 0.21f) {
                                            metal::float3 _e2721 = c_23;
                                            c_23 = _e2721 * metal::mkfloat3(1.38f, 0.88f, 0.71f);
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
                                                float tire_1 = metal::length((p_72.xz - metal::mkfloat2(1316.0f, 6436.0f)) * metal::mkfloat2(0.92f, 1.0f));
                                                float _e2777 = curb_line(metal::abs(tire_1 - 26.0f) - 0.98f, 0.171f, footprint_1);
                                                float turn = _e2777 * (1.0f - metal::smoothstep(0.19f, 1.06f, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0f, 27.0f, metal::length((p_72.xz - metal::mkfloat2(1314.5f, 6425.0f)) * metal::mkfloat2(0.77f, 1.45f)));
                                                metal::float3 _e2812 = c_23;
                                                c_23 = _e2812 * ((((0.938f + (0.118f * _e2752)) - (0.235f * stains)) - (0.175f * turn)) * (0.76f + (0.24f * apron_ao)));
                                            }
                                        } else {
                                            if (s_22.part == 8.0f) {
                                                metal::float2 plane = metal::mkfloat2(p_72.x + p_72.z, p_72.y);
                                                metal::float2 pane = metal::fract(plane * metal::mkfloat2(0.374f, 0.323f));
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
                                                metal::float2 parallax = plane - (metal::mkfloat2(ray_14.x + ray_14.z, ray_14.y) * 1.46f);
                                                metal::float2 room_1 = metal::floor(parallax * metal::mkfloat2(0.078f, 0.233f));
                                                float _e2884 = noise(room_1 + metal::mkfloat2(1.7f), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27f, 0.76f, _e2884);
                                                float shade_6 = metal::fract(parallax.y * 0.233f);
                                                metal::float3 inside = metal::mix(metal::mkfloat3(0.022f, 0.044f, 0.058f), metal::mkfloat3(0.198f, 0.161f, 0.12f), blinds) * (0.51f + (0.47f * shade_6));
                                                float _e2910 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82f, 0.965f, shade_6) * (0.16f + (0.84f * (1.0f - _e2910)));
                                                c_23 = metal::mix(inside + (metal::mkfloat3(0.63f, 0.415f, 0.179f) * lamps_1), _e2852, 0.64f + (0.36f * oblique));
                                                metal::float3 _e2929 = c_23;
                                                c_23 = metal::mix(_e2929, metal::mkfloat3(0.174f, 0.219f, 0.241f), trim);
                                                metal::float3 _e2935 = c_23;
                                                metal::float3 _e2937 = fog(_e2935, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e2938 = tonemap(_e2937);
                                                return _e2938;
                                            } else {
                                                if (s_22.part == 9.0f) {
                                                    float corrugation = metal::cos((p_72.x + p_72.z) * 15.6f) * (1.0f - metal::smoothstep(0.125f, 0.46f, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_72.y * 0.338f) - 0.5f);
                                                    float _e2970 = noise(metal::mkfloat2((p_72.x + p_72.z) * 0.45f, p_72.y * 0.04f), noise_tex, repeat_samp);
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

metal::float4 landscape(
    Surface s_22,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_27 = {};
    float vis_3 = 0.0f;
    float jet_1 = 1.0f;
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::mkfloat3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
    float exposed = 1.0f;
    metal::float3 finish = {};
    metal::float3 reflectedSky = metal::mkfloat3(0.0f);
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
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::mkfloat4(0.106f, 0.069f, 0.043f, 0.026f), metal::mkfloat4(0.198f, 0.276f, 0.236f, 0.406f), metal::mkfloat4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mkfloat4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mkfloat2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::mkfloat2(-0.31f, 0.24f) * _e329)) / metal::mkfloat2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::mkfloat2(0.27f, -0.11f) * _e347)) / metal::mkfloat2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mkfloat3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mkfloat3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mkfloat3(0.33f, 0.155f, 0.147f), metal::mkfloat3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mkfloat3(0.172f, 0.157f, 0.118f), metal::mkfloat3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mkfloat3(0.009f, 0.033f, 0.046f), metal::mkfloat3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mkfloat3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::mkfloat2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise((p_72.xz - advect) * metal::mkfloat2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::mkfloat2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::mkfloat2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mkfloat3(0.5f, 0.36f, 0.51f);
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
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mkfloat2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mkfloat2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mkfloat2(1.04f, 0.41f));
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
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mkfloat2(3276.0f, -4989.0f) : (east_1 ? metal::mkfloat2(9048.0f, -4722.0f) : (upper_2 ? metal::mkfloat2(5071.0f, -7345.0f) : metal::mkfloat2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mkfloat2(0.9f, 0.436f) : (east_1 ? metal::mkfloat2(0.841f, 0.541f) : (upper_2 ? metal::mkfloat2(0.982f, 0.189f) : metal::mkfloat2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::mkfloat3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::mkfloat2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::mkfloat2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::mkfloat2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mkfloat3(0.037f, 0.144f, 0.165f), metal::mkfloat3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mkfloat3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::mkfloat2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mkfloat3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mkfloat3(1.03f, 0.67f, 0.84f);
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
                metal::float3 _e1040 = runway(metal::mkfloat3(0.0f), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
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
            float _e1088 = fbm((p_72.xz + metal::mkfloat2(p_72.y * 0.21f, p_72.y * 0.14f)) * 0.026f, noise_tex, repeat_samp);
            float _e1092 = n_27.y;
            float rock_3 = metal::smoothstep(0.196f, 0.517f, (1.0f - _e1092) + (0.16f * _e1088));
            float _e1102 = fbm(p_72.xz * 0.0031f, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::mkfloat3(0.067f, 0.133f, 0.047f), metal::mkfloat3(0.36f, 0.32f, 0.137f), _e1102 * _e1102);
            c_23 = metal::mix(fields, metal::mkfloat3(0.013f, 0.066f, 0.042f), metal::smoothstep(0.46f, 0.66f, (_e1088 * 0.41f) + (_e1102 * 0.59f)));
            metal::float3 _e1126 = c_23;
            c_23 = metal::mix(_e1126, metal::mkfloat3(0.148f, 0.136f, 0.115f) * (0.53f + (_e1088 * 0.97f)), rock_3);
            metal::float3 _e1146 = c_23;
            c_23 = metal::mix(metal::mkfloat3(0.61f, 0.467f, 0.261f) * (0.79f + (0.26f * _e1088)), _e1146, metal::smoothstep(0.55f, 5.8f, p_72.y + (2.0f * _e1102)));
            float _e1173 = fbm(metal::mkfloat2((p_72.x * 0.031f) + (p_72.z * 0.026f), (p_72.y * 0.064f) + (metal::sin(p_72.z * 0.004f) * 0.66f)), noise_tex, repeat_samp);
            float _e1186 = fbm(metal::mkfloat2((p_72.z + (p_72.x * 0.67f)) * 0.018f, (p_72.y * 0.009f) + _e1102), noise_tex, repeat_samp);
            float _e1204 = fbm(metal::mkfloat2((p_72.x - p_72.z) * 0.02f, ((p_72.y + (p_72.x * 0.037f)) + (p_72.z * 0.17f)) * 0.151f), noise_tex, repeat_samp);
            metal::float3 _e1212 = c_23;
            c_23 = _e1212 * ((0.4f + (_e1088 * 0.45f)) + (_e1173 * 0.27f));
            metal::float3 _e1223 = c_23;
            c_23 = _e1223 * metal::mix(1.0f, (0.49f + (_e1186 * 0.52f)) + (_e1204 * 0.44f), rock_3);
            float _e1228 = n_27.y;
            float grove = ((1.0f - metal::smoothstep(0.31f, 0.58f, 1.0f - _e1228)) * metal::smoothstep(15.0f, 100.0f, p_72.y)) * (1.0f - metal::smoothstep(760.0f, 1190.0f, p_72.y));
            metal::float3 _e1246 = c_23;
            float _e1254 = noise(p_72.xz * 0.25f, noise_tex, repeat_samp);
            c_23 = metal::mix(_e1246, metal::mkfloat3(0.013f, 0.067f, 0.034f) * (0.48f + (_e1254 * 0.91f)), grove * metal::smoothstep(0.32f, 0.65f, _e1102));
            float _e1283 = fbm(metal::mkfloat2((((p_72.x * 0.75f) - p_72.z) * 0.0065f) + (_e1102 * 0.82f), (p_72.y + (p_72.z * 0.26f)) * 0.019f), noise_tex, repeat_samp);
            float _e1289 = noise((p_72.xz * 0.134f) + metal::mkfloat2(_e1102), noise_tex, repeat_samp);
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
                    metal::float3 gravel = metal::mix(metal::mkfloat3(0.14f, 0.127f, 0.095f), metal::mkfloat3(0.32f, 0.285f, 0.216f), _e1395);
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
                metal::float2 dunes = _e1517 * metal::mkfloat2(0.57f, 2.29f);
                float _e1528 = noise(dunes * 0.077f, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07f * _e1399)) + (_e1528 * 6.42f));
                float _e1536 = noise(p_72.xz * 7.25f, noise_tex, repeat_samp);
                float close = 1.0f - metal::smoothstep(0.08f, 0.41f, footprint_1);
                float grain_4 = ((0.28f * (_e1536 - 0.5f)) - (0.33f * metal::smoothstep(0.83f, 0.97f, _e1536))) * close;
                float line_1 = 0.16f * metal::smoothstep(0.66f, 0.81f, _e1395);
                metal::float3 _e1576 = c_23;
                c_23 = _e1576 * (1.0f + ((beach * ((((0.064f * dune) + grain_4) + (0.14f * (_e1399 - 0.5f))) - line_1)) * (1.0f - metal::smoothstep(430.0f, 740.0f, dist_16))));
                metal::float3 _e1584 = c_23;
                c_23 = _e1584 + ((metal::mkfloat3(0.004f, 0.012f, 0.02f) * beach) * tide);
            }
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68f, 0.95f, _e1589) * metal::smoothstep(2.0f, 8.0f, p_72.y)) * (1.0f - metal::smoothstep(670.0f, 1010.0f, p_72.y));
            metal::float2 _e1605 = rotate(p_72.xz, 0.417f);
            float _e1612 = noise((_e1605 * metal::mkfloat2(0.064f, 0.48f)) + metal::mkfloat2(_e1283), noise_tex, repeat_samp);
            float _e1619 = noise((_e1605 * 0.109f) + metal::mkfloat2(_e1399 * 0.24f), noise_tex, repeat_samp);
            float _e1624 = noise(_e1605 * metal::mkfloat2(0.61f, 1.31f), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43f, 0.8f, ((0.41f * _e1102) + (0.35f * _e1619)) + (0.24f * _e1399));
            metal::float3 turf = metal::mix(metal::mkfloat3(0.041f, 0.088f, 0.034f), metal::mkfloat3(0.252f, 0.2f, 0.091f), fieldWear);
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
            c_23 = metal::mix(_e1699, metal::mkfloat3(0.029f, 0.086f, 0.024f) * (0.66f + (0.72f * _e1619)), (_e1685.z * lotMask) * 0.93f);
            if (_e1685.y > 0.0f) {
                metal::float2 slab_2 = p_72.xz / metal::mkfloat2(3.6f);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::mkfloat2(0.5f)) * 3.6f;
                float cut_2 = (1.0f - metal::smoothstep(0.009f, 0.024f + (footprint_1 * 0.45f), metal::min(joint_6.x, joint_6.y))) * (1.0f - metal::smoothstep(0.05f, 0.47f, footprint_1));
                float _e1753 = noise(metal::floor(slab_2 + metal::mkfloat2(0.5f)), noise_tex, repeat_samp);
                metal::float3 cement = metal::mkfloat3(0.272f, 0.264f, 0.244f) * (((0.73f + (0.18f * _e1753)) + (0.32f * _e1624)) - (0.29f * cut_2));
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
                            float _e2007 = noise3_((p_72 * 0.416f) + metal::mkfloat3(shelf_1 * 5.0f), noise_tex, repeat_samp);
                            float _e2015 = noise3_((p_72 * metal::mkfloat3(0.95f, 3.0f, 1.4f)) + metal::mkfloat3(_e2007), noise_tex, repeat_samp);
                            float _e2018 = noise3_(p_72 * 5.1f, noise_tex, repeat_samp);
                            float _e2022 = n_27.y;
                            float _e2023 = sat(_e2022);
                            float moss = metal::smoothstep(0.63f, 0.98f, _e2015 + (0.25f * _e2023)) * metal::smoothstep(0.67f, 1.7f, p_72.y);
                            metal::float3 _e2034 = surface_swell(p_72.xz, g);
                            float _e2043 = noise(p_72.xz * 0.71f, noise_tex, repeat_samp);
                            float waterline = ((_e2034.x * 0.36f) + 0.63f) + (0.32f * _e2043);
                            float damp = 1.0f - metal::smoothstep(waterline - 0.19f, waterline + 0.55f, p_72.y);
                            metal::float3 lichen = metal::mkfloat3(0.203f, 0.227f, 0.06f) * (0.56f + (0.51f * _e2018));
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
                            c_23 = metal::mix(_e2098, ((_e2099 * 0.54f) + metal::mkfloat3(0.01f, 0.026f, 0.026f)) + (((_e2107 * 0.37f) * spec) * _e2111), damp);
                        } else {
                            if (s_22.part == 85.0f) {
                                metal::float2 line_2 = metal::mkfloat2(metal::dot(p_72.xz, metal::mkfloat2(0.487f, 0.81f)), p_72.y);
                                float wood_2 = 1.0f - metal::smoothstep(0.005f, 0.028f + footprint_1, metal::abs(metal::fract(line_2.y * 6.0f) - 0.5f));
                                float _e2145 = noise(metal::mkfloat2(line_2.x * 1.45f, line_2.y * 22.0f), noise_tex, repeat_samp);
                                float _e2149 = noise(p_72.xz * 0.33f, noise_tex, repeat_samp);
                                metal::float3 _e2166 = c_23;
                                c_23 = _e2166 * (((0.76f + (0.26f * _e2149)) + (0.22f * _e2145)) - ((0.23f * wood_2) * (1.0f - metal::smoothstep(0.021f, 0.22f, footprint_1))));
                                float _e2169 = n_27.y;
                                if ((_e2169 > 0.87f) && (p_72.x < -7800.0f)) {
                                    metal::float2 boards = metal::mkfloat2(p_72.x, p_72.z) * metal::mkfloat2(0.415f, 4.7f);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::mkfloat2(0.5f));
                                    float _e2192 = curb_line(gaps.y, 0.063f, footprint_1 * 4.7f);
                                    float _e2194 = noise(metal::floor(boards), noise_tex, repeat_samp);
                                    metal::float3 _e2202 = c_23;
                                    c_23 = _e2202 * ((0.819f + (0.3f * _e2194)) - (0.23f * _e2192));
                                }
                            } else {
                                if (s_22.part == 3.5f) {
                                    if (s_22.paint.w == 51.0f) {
                                        float d_17 = metal::length(p_72.xz - metal::mkfloat2(2462.0f, -3302.0f));
                                        float _e2222 = g.eye.w;
                                        float _e2229 = noise(p_72.xz * 0.77f, noise_tex, repeat_samp);
                                        float ripple_2 = metal::sin(((d_17 * 3.1f) - (_e2222 * 3.8f)) + (_e2229 * 5.0f));
                                        metal::float3 _e2234 = c_23;
                                        metal::float3 _e2249 = fog((_e2234 * (0.86f + (0.18f * ripple_2))) + (metal::mkfloat3(0.11f) * metal::pow(metal::max(0.0f, ripple_2), 9.0f)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2250 = tonemap(_e2249);
                                        return _e2250;
                                    }
                                    if (s_22.paint.w == 52.0f) {
                                        float _e2260 = g.eye.w;
                                        float _e2267 = noise3_((p_72 * 0.93f) - metal::mkfloat3(0.0f, 4.1f * _e2260, 0.0f), noise_tex, repeat_samp);
                                        metal::float3 _e2268 = c_23;
                                        metal::float3 _e2275 = fog(_e2268 * (0.55f + (1.1f * _e2267)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2276 = tonemap(_e2275);
                                        return _e2276;
                                    }
                                    if ((s_22.paint.w == 47.0f) || (s_22.paint.w == 53.0f)) {
                                        metal::float3 _e2286 = c_23;
                                        float _e2294 = g.sun.w;
                                        metal::float3 _e2299 = fog(_e2286 * metal::mix(4.2f, 0.79f, metal::smoothstep(0.24f, 0.79f, _e2294)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2300 = tonemap(_e2299);
                                        return _e2300;
                                    }
                                    if (s_22.paint.w == 49.0f) {
                                        metal::float4 _e2308 = g.eye;
                                        metal::float3 _e2312 = n_27;
                                        metal::float3 ray_12 = metal::reflect(metal::normalize(s_22.p - _e2308.xyz), _e2312);
                                        metal::float3 _e2314 = sky_from(p_72, ray_12, g, noise_tex, repeat_samp, twilight_map);
                                        metal::float3 soft = (_e2314 * 0.092f) + metal::mkfloat3(0.008f, 0.012f, 0.018f);
                                        metal::float3 _e2322 = c_23;
                                        float _e2324 = n_27.y;
                                        float _e2325 = sat(_e2324);
                                        metal::float3 _e2333 = fog(soft + (_e2322 * (0.34f + (0.12f * _e2325))), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2334 = tonemap(_e2333);
                                        return _e2334;
                                    }
                                    float material_1 = metal::rint(s_22.paint.w);
                                    if ((material_1 >= 54.0f) && (material_1 <= 60.0f)) {
                                        metal::float3 _e2343 = c_23;
                                        metal::float3 _e2344 = n_27;
                                        float _e2345 = vis_3;
                                        metal::float3 _e2347 = kovik_surface(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                        metal::float3 _e2349 = fog(_e2347, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2350 = tonemap(_e2349);
                                        return _e2350;
                                    }
                                    if (((material_1 == 32.0f) || (material_1 == 37.0f)) || (material_1 == 63.0f)) {
                                        metal::float3 _e2359 = n_27;
                                        metal::float3 _e2360 = c_23;
                                        float _e2361 = vis_3;
                                        metal::float3 _e2365 = facade_glass(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0f, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                        metal::float3 _e2367 = fog(_e2365, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2368 = tonemap(_e2367);
                                        return _e2368;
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
                                        return _e2405;
                                    }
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
                                            finish = _e2488 + ((metal::mix(metal::mkfloat3(0.076f, 0.066f, 0.054f), metal::mkfloat3(0.38f, 0.46f, 0.52f), _e2480) * rim_6) * _e2486);
                                            metal::float3 _e2490 = sunColor(g);
                                            float _e2493 = vis_3;
                                            metal::float3 _e2497 = finish;
                                            finish = _e2497 + ((((_e2490 * glint_1) * light_5) * _e2493) * 0.44f);
                                        } else {
                                            if (s_22.paint.w == 35.0f) {
                                                float _e2511 = noise((p_72.xz * 2.4f) + metal::mkfloat2(p_72.y * 1.8f), noise_tex, repeat_samp);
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
                                        return _e2524;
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
                                        return _e2572;
                                    }
                                } else {
                                    float _e2577 = n_27.y;
                                    if ((s_22.part < 1.5f) && (_e2577 < 0.7f)) {
                                        float k_10 = s_22.paint.w;
                                        float _e2585 = n_27.z;
                                        float _e2587 = n_27.x;
                                        metal::float2 uv_26 = metal::mkfloat2(metal::dot(p_72.xz, metal::normalize(metal::mkfloat2(_e2585, -(_e2587)) + metal::mkfloat2(0.00001f))) * (0.254f + (0.09f * k_10)), p_72.y * 0.292f);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::mkfloat2(0.5f));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127f, 0.003f, 0.35f);
                                        metal::float2 mask_5 = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.416f, 0.32f) - metal::mkfloat2(radius_4), metal::mkfloat2(0.416f, 0.32f) + metal::mkfloat2(radius_4), brick_1);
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
                                        metal::float3 paneColor = (metal::mkfloat3(0.022f, 0.052f, 0.079f) + (_e2671 * (0.086f + (0.11f * k_10)))) + metal::mkfloat3(0.082f * metal::mix(_e2679, 0.5f, blur_2));
                                        float stripe_1 = 1.0f - metal::smoothstep(0.19f, 0.22f, metal::abs(metal::fract((p_72.y * 0.028f) + k_10) - 0.5f));
                                        metal::float3 _e2699 = c_23;
                                        c_23 = (metal::mix(_e2699, paneColor, window_1) * (0.8f + (0.2f * metal::smoothstep(8.0f, 62.0f, p_72.y)))) * (1.0f - (0.153f * stripe_1));
                                        if (k_10 < 0.21f) {
                                            metal::float3 _e2721 = c_23;
                                            c_23 = _e2721 * metal::mkfloat3(1.38f, 0.88f, 0.71f);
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
                                                float tire_1 = metal::length((p_72.xz - metal::mkfloat2(1316.0f, 6436.0f)) * metal::mkfloat2(0.92f, 1.0f));
                                                float _e2777 = curb_line(metal::abs(tire_1 - 26.0f) - 0.98f, 0.171f, footprint_1);
                                                float turn = _e2777 * (1.0f - metal::smoothstep(0.19f, 1.06f, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0f, 27.0f, metal::length((p_72.xz - metal::mkfloat2(1314.5f, 6425.0f)) * metal::mkfloat2(0.77f, 1.45f)));
                                                metal::float3 _e2812 = c_23;
                                                c_23 = _e2812 * ((((0.938f + (0.118f * _e2752)) - (0.235f * stains)) - (0.175f * turn)) * (0.76f + (0.24f * apron_ao)));
                                            }
                                        } else {
                                            if (s_22.part == 8.0f) {
                                                metal::float2 plane = metal::mkfloat2(p_72.x + p_72.z, p_72.y);
                                                metal::float2 pane = metal::fract(plane * metal::mkfloat2(0.374f, 0.323f));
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
                                                metal::float2 parallax = plane - (metal::mkfloat2(ray_14.x + ray_14.z, ray_14.y) * 1.46f);
                                                metal::float2 room_1 = metal::floor(parallax * metal::mkfloat2(0.078f, 0.233f));
                                                float _e2884 = noise(room_1 + metal::mkfloat2(1.7f), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27f, 0.76f, _e2884);
                                                float shade_6 = metal::fract(parallax.y * 0.233f);
                                                metal::float3 inside = metal::mix(metal::mkfloat3(0.022f, 0.044f, 0.058f), metal::mkfloat3(0.198f, 0.161f, 0.12f), blinds) * (0.51f + (0.47f * shade_6));
                                                float _e2910 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82f, 0.965f, shade_6) * (0.16f + (0.84f * (1.0f - _e2910)));
                                                c_23 = metal::mix(inside + (metal::mkfloat3(0.63f, 0.415f, 0.179f) * lamps_1), _e2852, 0.64f + (0.36f * oblique));
                                                metal::float3 _e2929 = c_23;
                                                c_23 = metal::mix(_e2929, metal::mkfloat3(0.174f, 0.219f, 0.241f), trim);
                                                metal::float3 _e2935 = c_23;
                                                metal::float3 _e2937 = fog(_e2935, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e2938 = tonemap(_e2937);
                                                return _e2938;
                                            } else {
                                                if (s_22.part == 9.0f) {
                                                    float corrugation = metal::cos((p_72.x + p_72.z) * 15.6f) * (1.0f - metal::smoothstep(0.125f, 0.46f, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_72.y * 0.338f) - 0.5f);
                                                    float _e2970 = noise(metal::mkfloat2((p_72.x + p_72.z) * 0.45f, p_72.y * 0.04f), noise_tex, repeat_samp);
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
        return metal::mkfloat3(0.0f);
    }
    metal::float3 _e6 = surface_swell(p_61, g);
    float _e7 = swell_fade(dist_13);
    return _e6 * _e7;
}

float grid_axis(
    float v_17
) {
    return v_17 * (65.0f + ((v_17 * v_17) * (850.0f + ((((v_17 * v_17) * v_17) * v_17) * 35000.0f))));
}

metal::float3 car_rot(
    metal::float4 q_9,
    metal::float3 v_18
) {
    return v_18 + (2.0f * metal::cross(q_9.xyz, metal::cross(q_9.xyz, v_18) + (q_9.w * v_18)));
}

Particle billboard(
    metal::float3 center_3,
    metal::float2 uv_4,
    metal::float2 sz,
    float angle,
    metal::float4 tint_4,
    metal::float2 brush,
    const Globals& g
) {
    metal::float4x4 _e8 = g.vp;
    metal::float4 a_23 = _e8 * metal::mkfloat4(center_3, 1.0f);
    float _e16 = g.vp[0].y;
    float _e21 = g.vp[1].y;
    float _e26 = g.vp[2].y;
    float k_11 = metal::length(metal::mkfloat3(_e16, _e21, _e26));
    metal::float2 _e30 = rotate(uv_4 * sz, angle);
    float _e34 = g.size.y;
    float _e38 = g.size.x;
    metal::float2 off = (_e30 * metal::mkfloat2(_e34 / _e38, 1.0f)) * k_11;
    return Particle {a_23 + metal::mkfloat4(off, 0.0f, 0.0f), uv_4, {}, tint_4, brush};
}

Particle shore_spray(
    TrailIn v_19,
    uint vid_5,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float id_5 = static_cast<float>(vid_5 / 6u);
    float lake_3 = v_19.flow.x;
    metal::float2 axis_3 = v_19.track.xy;
    metal::float2 along_2 = metal::mkfloat2(-(axis_3.y), axis_3.x);
    float seed_3 = metal::dot(v_19.track.zw, metal::mkfloat2(0.41f, 0.37f)) + (id_5 * 0.91f);
    float _e22 = hash(seed_3);
    float _e25 = hash(seed_3 + 4.2f);
    float _e28 = hash(seed_3 + 7.4f);
    float k_12 = metal::mix(1.0f, 0.6f, lake_3);
    metal::float2 lateral_3 = along_2 * ((_e22 - 0.5f) * 15.0f);
    metal::float2 pos_5 = v_19.track.zw + lateral_3;
    float _e43 = g.eye.w;
    float _e44 = wash_phase(pos_5, _e43, lake_3, noise_tex, repeat_samp);
    float t_10 = metal::fract((_e44 - 0.45f) - (0.08f * _e25)) / metal::mix(0.294f, 0.412f, lake_3);
    float speed = ((2.8f + (3.2f * _e25)) * k_12) * (0.69f + (0.31f * v_19.flow.y));
    bool foglet = id_5 < 17.0f;
    float y_8 = 0.06f + ((t_10 * (speed - (4.905f * t_10))) * (foglet ? 0.55f : 1.0f));
    metal::float2 offset_6 = (lateral_3 + (axis_3 * (((t_10 * (1.9f + (2.8f * _e28))) - 2.8f) * k_12))) + (along_2 * (((_e22 - 0.5f) * 1.6f) * t_10));
    metal::float3 p_73 = v_19.anchor.xyz + metal::mkfloat3(offset_6.x, y_8, offset_6.y);
    metal::float4 _e104 = g.eye;
    float range_2 = metal::length(p_73 - _e104.xyz);
    float fade_3 = (metal::smoothstep(0.0f, 0.095f, t_10) * (1.0f - metal::smoothstep(0.54f, 1.0f, (t_10 * 5.2f) / speed))) * (1.0f - metal::smoothstep(44.0f, 128.0f, range_2));
    metal::float2 size = (foglet ? (metal::mkfloat2(1.53f, 0.48f) * ((0.86f + _e28) + t_10)) : (metal::mkfloat2(0.027f, 0.056f) * (0.5f + _e28))) * k_12;
    float alpha_4 = fade_3 * (foglet ? 0.27f : 0.89f);
    float _e158 = sat((y_8 * 0.54f) + (0.21f * _e25));
    bool _e163 = no_direct_sun(g);
    bool _e164 = at_night(g);
    float _e168 = water_light((_e163 && !(_e164)) ? 0.0f : v_19.flow.z);
    metal::float3 tint_6 = metal::mix(metal::mkfloat3(0.48f, 0.39f, 0.59f), metal::mkfloat3(0.98f, 0.74f, 0.7f), _e158) * metal::sqrt(_e168);
    metal::float2 _e173 = corner(vid_5 % 6u);
    Particle _e188 = billboard(p_73, _e173, (alpha_4 > 0.001f) ? size : metal::mkfloat2(0.0f), (_e22 - 0.5f) * 0.5f, metal::mkfloat4(tint_6, alpha_4), metal::mkfloat2(foglet ? 1.0f : 0.0f, seed_3), g);
    return _e188;
}

metal::float3 flame_extent(
    const Globals& g
) {
    float _e3 = g.power.z;
    return metal::mkfloat3(1.14f, 0.85f, 0.68f + (3.55f * _e3));
}

Surface deck_vertex(
    metal::float3 p_62,
    metal::float3 n_28,
    metal::float4 paint,
    float part_3,
    const Globals& g
) {
    metal::float4x4 _e6 = g.body;
    metal::float4 _e9 = g.seat;
    metal::float3 l_4 = (_e6 * metal::mkfloat4(p_62 + _e9.xyz, 0.0f)).xyz;
    metal::float4x4 _e18 = g.vp;
    metal::float4x4 _e24 = g.body;
    return Surface {_e18 * metal::mkfloat4(l_4, 1.0f), l_4, (_e24 * metal::mkfloat4(n_28, 0.0f)).xyz, paint, p_62, part_3, metal::mkfloat2(0.0f)};
}

float line2_(
    metal::float2 q_10,
    metal::float2 start,
    metal::float2 end,
    float width
) {
    metal::float2 ab = end - start;
    float _e11 = sat(metal::dot(q_10 - start, ab) / metal::max(0.000001f, metal::dot(ab, ab)));
    metal::float2 closest_1 = start + (ab * _e11);
    return 1.0f - metal::smoothstep(width * 0.45f, width, metal::length(q_10 - closest_1));
}

float readout(
    metal::float2 q_11,
    float value_1,
    int count
) {
    if ((metal::abs(q_11.y) > 0.75f) || (metal::abs(q_11.x) > (static_cast<float>(count) * 0.5f))) {
        return 0.0f;
    }
    float x_6 = (static_cast<float>(count) * 0.5f) - q_11.x;
    float _e36 = digit(metal::mkfloat2((metal::fract(x_6) * -1.0f) + 0.5f, q_11.y), static_cast<uint>(metal::rint(metal::abs(value_1)) / metal::pow(10.0f, metal::floor(x_6))) % 10u);
    return _e36;
}

float label4_(
    metal::float2 p_63,
    metal::uint4 chars,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> letters
) {
    metal::float2 q_28 = metal::mkfloat2((p_63.x / 0.107f) + 2.0f, 0.5f - (p_63.y / 0.206f));
    if ((((q_28.x < 0.0f) || (q_28.x >= 4.0f)) || (q_28.y < 0.03f)) || (q_28.y > 0.97f)) {
        return 0.0f;
    }
    uint k_13 = chars[static_cast<uint>(q_28.x)] - 32u;
    metal::float2 glyph = metal::mkfloat2(static_cast<float>(k_13 % 16u), static_cast<float>(k_13 / 16u));
    metal::float2 uv_27 = metal::mkfloat2(0.128f + (metal::fract(q_28.x) * 0.744f), q_28.y);
    metal::float4 _e57 = letters.sample(repeat_samp, (glyph + uv_27) / metal::mkfloat2(16.0f, 6.0f), metal::level(0.0f));
    return _e57.x;
}

float signed4_(
    metal::float2 p_64,
    float v_20
) {
    float _e6 = readout(p_64 / metal::mkfloat2(0.154f), v_20, 4);
    metal::float2 local_8 = p_64 + metal::mkfloat2(0.4f, 0.0f);
    float _e19 = line2_(local_8, metal::mkfloat2(0.0f, -0.047f), metal::mkfloat2(0.0f, 0.047f), 0.017f);
    float plus = (v_20 >= 0.0f) ? _e19 : 0.0f;
    float _e30 = line2_(local_8, metal::mkfloat2(-0.056f, 0.0f), metal::mkfloat2(0.056f, 0.0f), 0.017f);
    return metal::max(_e6, metal::max(plus, _e30));
}

metal::float3 display(
    metal::float2 u_2,
    float id_3,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> letters
) {
    metal::float3 c_24 = {};
    int j_2 = 0;
    int i_15 = 0;
    int j_3 = 0;
    int i_16 = 0;
    metal::float3 b_10 = metal::mkfloat3(0.002f, 0.011f, 0.024f);
    c_24 = b_10;
    float r_12 = metal::length(u_2);
    float box = metal::max(metal::abs(u_2.x), metal::abs(u_2.y));
    metal::float2 grid_2 = metal::abs(metal::fract((u_2 * 4.0f) + metal::mkfloat2(0.5f)) - metal::mkfloat2(0.5f));
    float _e30 = line2_(u_2, metal::mkfloat2(-0.25f, 0.0f), metal::mkfloat2(0.25f, 0.0f), 0.016f);
    float _e38 = line2_(u_2, metal::mkfloat2(0.0f, 0.1f), metal::mkfloat2(0.0f, -0.093f), 0.024f);
    float cross = metal::max(_e30, _e38);
    metal::float3 white = metal::mkfloat3(0.68f, 0.87f, 0.92f);
    if (id_3 == 11.0f) {
        metal::float4 _e48 = g.origin;
        float _e57 = g.page.x;
        float _e64 = g.panel.z;
        metal::float2 _e65 = rotate((metal::mkfloat2(u_2.x, -(u_2.y)) * _e57) * 1000.0f, _e64);
        metal::float2 map = _e48.xz + _e65;
        float _e67 = bed(map, height_tex);
        float _e72 = bed(map + metal::mkfloat2(34.0f, -23.0f), height_tex);
        float _e78 = sat(0.45f + ((_e72 - _e67) * 0.033f));
        float _e89 = sat(_e67 / 1120.0f);
        metal::float3 slope_4 = metal::mkfloat3(0.024f, 0.129f, 0.087f) + (metal::mkfloat3(0.158f, 0.083f, 0.018f) * _e89);
        c_24 = metal::mix(metal::mkfloat3(0.004f, 0.034f, 0.072f) + (metal::mkfloat3(0.0f, 0.034f, 0.038f) * metal::smoothstep(-35.0f, 3.0f, _e67)), slope_4 * (0.53f + (0.58f * _e78)), metal::smoothstep(-2.0f, 5.0f, _e67));
        metal::float3 _e127 = c_24;
        c_24 = _e127 + (metal::mkfloat3(0.009f, 0.032f, 0.035f) * (1.0f - metal::smoothstep(0.0f, 0.039f, metal::min(grid_2.x, grid_2.y))));
        metal::float3 _e140 = c_24;
        c_24 = _e140 + (metal::mkfloat3(0.055f, 0.155f, 0.073f) * (1.0f - metal::smoothstep(2.0f, 23.0f, metal::abs(_e67))));
        metal::float3 _e154 = c_24;
        c_24 = _e154 + ((mint * (1.0f - metal::smoothstep(0.001f, 0.012f, metal::abs(r_12 - 0.69f)))) * 0.37f);
        metal::float3 _e168 = c_24;
        c_24 = _e168 + ((cyan * (1.0f - metal::smoothstep(0.003f, 0.017f, metal::abs(r_12 - 0.35f)))) * 0.17f);
        metal::float4 airfield = g.pavement.inner[0];
        float _e182 = g.parallel_field.x;
        metal::float2 offset_7 = metal::min(metal::abs(map - airfield.xy), metal::abs((map - airfield.xy) + metal::mkfloat2(_e182, 0.0f)));
        metal::float3 _e205 = c_24;
        c_24 = _e205 + ((amber * (1.0f - metal::smoothstep(58.0f, 158.0f, offset_7.x))) * (1.0f - metal::smoothstep(airfield.w, airfield.w + 80.0f, offset_7.y)));
        float _e215 = line2_(u_2, metal::mkfloat2(0.0f, 0.15f), metal::mkfloat2(0.0f, 0.64f), 0.013f);
        metal::float3 _e219 = c_24;
        c_24 = _e219 + ((mint * _e215) * 0.8f);
        float _e228 = line2_(u_2, metal::mkfloat2(0.0f, 0.13f), metal::mkfloat2(0.0f, -0.18f), 0.021f);
        metal::float3 _e231 = c_24;
        c_24 = _e231 + (white * metal::max(cross, _e228));
        float _e241 = g.panel.z;
        float angle_3 = metal::atan2(u_2.x, u_2.y + 0.0001f) + _e241;
        if (((r_12 > 0.665f) && (r_12 < 0.744f)) && (metal::abs(metal::fract((angle_3 * 5.729578f) + 0.5f) - 0.5f) < 0.061f)) {
            metal::float3 _e261 = c_24;
            c_24 = _e261 + (white * 0.68f);
        }
        if (metal::abs(u_2.y) > 0.73f) {
            metal::float3 _e267 = c_24;
            c_24 = metal::mix(_e267, b_10, 0.83f);
        }
        float _e280 = label4_(u_2 - metal::mkfloat2(-0.66f, 0.842f), metal::mkuint4(78u, 65u, 86u, 32u), repeat_samp, letters);
        metal::float3 _e282 = c_24;
        c_24 = _e282 + (mint * _e280);
        float _e294 = g.panel.x;
        float _e296 = readout((u_2 - metal::mkfloat2(0.65f, 0.839f)) / metal::mkfloat2(0.133f), _e294, 3);
        metal::float3 _e298 = c_24;
        c_24 = _e298 + (white * _e296);
        float _e309 = label4_(u_2 - metal::mkfloat2(-0.67f, -0.855f), metal::mkuint4(82u, 78u, 71u, 32u), repeat_samp, letters);
        metal::float3 _e311 = c_24;
        c_24 = _e311 + (white * _e309);
        float _e324 = g.page.x;
        float _e326 = readout((u_2 - metal::mkfloat2(0.41f, -0.85f)) / metal::mkfloat2(0.13f), _e324, 2);
        metal::float3 _e328 = c_24;
        c_24 = _e328 + (cyan * _e326);
        float _e340 = label4_(u_2 - metal::mkfloat2(0.82f, -0.856f), metal::mkuint4(75u, 77u, 32u, 32u), repeat_samp, letters);
        metal::float3 _e342 = c_24;
        c_24 = _e342 + (cyan * _e340);
        float _e351 = g.panel.z;
        metal::float2 _e352 = rotate(metal::mkfloat2(0.071f, 0.55f), _e351);
        float _e362 = label4_((u_2 - _e352) / metal::mkfloat2(0.92f), metal::mkuint4(32u, 78u, 32u, 32u), repeat_samp, letters);
        metal::float3 _e364 = c_24;
        c_24 = _e364 + (amber * _e362);
    } else {
        float _e371 = g.page.y;
        if ((id_3 == 12.0f) && (_e371 < 0.5f)) {
            float _e378 = g.flight.z;
            metal::float2 _e380 = rotate(u_2, -(_e378));
            float _e385 = g.flight.w;
            float v_35 = _e380.y + (_e385 * 1.4f);
            c_24 = metal::mix(metal::mkfloat3(0.174f, 0.071f, 0.023f), metal::mkfloat3(0.014f, 0.147f, 0.308f), metal::smoothstep(-0.011f, 0.011f, v_35));
            metal::float3 _e408 = c_24;
            c_24 = _e408 + (white * (1.0f - metal::smoothstep(0.002f, 0.016f, metal::abs(v_35))));
            float mark_1 = metal::abs(metal::fract((v_35 * 5.9f) + 0.5f) - 0.5f);
            if (((metal::abs(_e380.x) < 0.27f) && (metal::abs(_e380.x) > 0.068f)) && (mark_1 < 0.06f)) {
                metal::float3 _e432 = c_24;
                c_24 = _e432 + (white * 0.72f);
            }
            if (r_12 > 0.7f) {
                c_24 = b_10 + ((cyan * (1.0f - metal::smoothstep(0.004f, 0.015f, metal::abs(r_12 - 0.73f)))) * 0.44f);
            }
            float angle_4 = metal::atan2(_e380.x, _e380.y + 0.0001f);
            if ((((r_12 > 0.705f) && (r_12 < 0.807f)) && (metal::abs(angle_4) < 1.64f)) && (metal::abs(metal::fract((angle_4 * 5.72958f) + 0.5f) - 0.5f) < 0.065f)) {
                metal::float3 _e476 = c_24;
                c_24 = _e476 + (white * 0.76f);
            }
            float _e486 = line2_(u_2, metal::mkfloat2(-0.039f, -0.042f), metal::mkfloat2(0.039f, -0.042f), 0.025f);
            metal::float3 _e489 = c_24;
            c_24 = _e489 + (amber * metal::max(cross, _e486));
            float _e499 = line2_(_e380, metal::mkfloat2(0.0f, 0.626f), metal::mkfloat2(0.0f, 0.716f), 0.033f);
            metal::float3 _e501 = c_24;
            c_24 = _e501 + (amber * _e499);
            float _e512 = label4_(u_2 - metal::mkfloat2(-0.64f, 0.846f), metal::mkuint4(72u, 68u, 71u, 32u), repeat_samp, letters);
            metal::float3 _e514 = c_24;
            c_24 = _e514 + (white * _e512);
            float _e527 = g.panel.y;
            float _e529 = readout((u_2 - metal::mkfloat2(0.0f, 0.864f)) / metal::mkfloat2(0.135f), _e527, 3);
            metal::float3 _e531 = c_24;
            c_24 = _e531 + (cyan * _e529);
            float _e538 = g.controls.w;
            float _e544 = g.controls.w;
            float _e566 = g.controls.w;
            float _e570 = label4_(u_2 - metal::mkfloat2(0.728f, 0.85f), (_e566 > 0.5f) ? metal::mkuint4(32u, 68u, 78u, 32u) : metal::mkuint4(32u, 85u, 80u, 32u), repeat_samp, letters);
            metal::float3 _e572 = c_24;
            c_24 = _e572 + ((((_e538 < 0.01f) || (_e544 > 0.99f)) ? mint : amber) * _e570);
            float _e587 = g.size.z;
            metal::uint4 state = (_e587 > 0.5f) ? metal::mkuint4(76u, 73u, 86u, 69u) : metal::mkuint4(65u, 85u, 84u, 79u);
            float _e599 = g.size.w;
            float _e611 = g.size.w;
            metal::uint4 word = (_e611 > 1.5f) ? metal::mkuint4(69u, 78u, 68u, 32u) : ((_e599 > 0.5f) ? metal::mkuint4(80u, 65u, 85u, 83u) : state);
            float _e620 = g.size.w;
            float _e631 = label4_((u_2 - metal::mkfloat2(-0.674f, -0.842f)) / metal::mkfloat2(0.94f), word, repeat_samp, letters);
            metal::float3 _e633 = c_24;
            c_24 = _e633 + (((_e620 > 0.5f) ? amber : cyan) * _e631);
            float _e647 = label4_((u_2 - metal::mkfloat2(-0.112f, -0.84f)) / metal::mkfloat2(0.94f), metal::mkuint4(65u, 71u, 76u, 32u), repeat_samp, letters);
            metal::float3 _e649 = c_24;
            c_24 = _e649 + (white * _e647);
            float _e662 = g.flight.y;
            float _e664 = readout((u_2 - metal::mkfloat2(0.42f, -0.842f)) / metal::mkfloat2(0.132f), _e662, 4);
            metal::float3 _e666 = c_24;
            c_24 = _e666 + (mint * _e664);
            float _e678 = label4_(u_2 - metal::mkfloat2(0.923f, -0.85f), metal::mkuint4(77u, 32u, 32u, 32u), repeat_samp, letters);
            metal::float3 _e680 = c_24;
            c_24 = _e680 + (mint * _e678);
        } else {
            if (id_3 == 12.0f) {
                float _e694 = label4_(u_2 - metal::mkfloat2(-0.6f, 0.799f), metal::mkuint4(68u, 65u, 84u, 65u), repeat_samp, letters);
                metal::float3 _e696 = c_24;
                c_24 = _e696 + (mint * _e694);
                float _e708 = label4_(u_2 - metal::mkfloat2(0.66f, 0.799f), metal::mkuint4(65u, 73u, 82u, 32u), repeat_samp, letters);
                metal::float3 _e710 = c_24;
                c_24 = _e710 + (cyan * _e708);
                bool loop_init_10 = true;
                while(true) {
                    if (!loop_init_10) {
                        int _e807 = j_2;
                        j_2 = _e807 + 1;
                    }
                    loop_init_10 = false;
                    int _e714 = j_2;
                    if (_e714 < 4) {
                    } else {
                        break;
                    }
                    {
                        int _e717 = j_2;
                        float y_9 = 0.431f - (0.369f * static_cast<float>(_e717));
                        metal::float2 p_74 = u_2 - metal::mkfloat2(-0.61f, y_9);
                        type_22 ids = type_22 {metal::mkuint4(77u, 47u, 83u, 32u), metal::mkuint4(86u, 47u, 83u, 32u), metal::mkuint4(82u, 79u, 76u, 76u), metal::mkuint4(80u, 73u, 84u, 32u)};
                        float _e750 = g.panel.x;
                        float _e754 = g.aero.w;
                        float _e758 = g.flight.z;
                        float _e763 = g.flight.w;
                        metal::float4 v_36 = metal::mkfloat4(_e750, _e754, ((_e758) * 57.295779513082322865f), ((_e763) * 57.295779513082322865f));
                        int _e766 = j_2;
                        float _e768 = label4_(p_74, ids.inner[_e766], repeat_samp, letters);
                        metal::float3 _e770 = c_24;
                        c_24 = _e770 + (white * _e768);
                        int _e774 = j_2;
                        int _e783 = j_2;
                        float _e785 = signed4_(u_2 - metal::mkfloat2(0.481f, y_9), v_36[_e783]);
                        metal::float3 _e787 = c_24;
                        c_24 = _e787 + ((((_e774 % 2) == 0) ? cyan : mint) * _e785);
                        if ((metal::abs(p_74.y - 0.186f) < 0.009f) && (metal::abs(u_2.x) < 0.89f)) {
                            metal::float3 _e804 = c_24;
                            c_24 = _e804 + metal::mkfloat3(0.024840001f, 0.16928001f, 0.23f);
                        }
                    }
                    LOOP_IS_BOUNDED
                }
            } else {
                float _e812 = g.page.z;
                if (_e812 < 0.5f) {
                    bool loop_init_11 = true;
                    while(true) {
                        if (!loop_init_11) {
                            int _e937 = i_15;
                            i_15 = _e937 + 1;
                        }
                        loop_init_11 = false;
                        int _e817 = i_15;
                        if (_e817 < 2) {
                        } else {
                            break;
                        }
                        {
                            int _e820 = i_15;
                            metal::float2 offset_8 = metal::mkfloat2(-0.46f + (0.92f * static_cast<float>(_e820)), 0.424f);
                            metal::float2 p_75 = u_2 - offset_8;
                            float a_24 = (metal::atan2(p_75.x, p_75.y + 0.0001f) + 2.45f) / 4.9f;
                            float circle = 1.0f - metal::smoothstep(0.016f, 0.042f, metal::abs(metal::length(p_75) - 0.336f));
                            float _e850 = g.engine.x;
                            float _e854 = g.engine.y;
                            int _e855 = i_15;
                            float pct = (_e855 == 1) ? _e854 : _e850;
                            if ((a_24 >= 0.0f) && (a_24 < 1.0f)) {
                                metal::float3 _e878 = c_24;
                                c_24 = _e878 + (metal::mix(metal::mkfloat3(0.061f), (a_24 > 0.94f) ? amber : mint, 1.0f - metal::step(pct * 0.01f, a_24)) * circle);
                                if (((metal::length(p_75) > 0.376f) && (metal::length(p_75) < 0.426f)) && (metal::abs(metal::fract((a_24 * 10.0f) + 0.5f) - 0.5f) < 0.047f)) {
                                    metal::float3 _e900 = c_24;
                                    c_24 = _e900 + (white * 0.67f);
                                }
                            }
                            float _e906 = readout(p_75 / metal::mkfloat2(0.131f), pct, 3);
                            metal::float3 _e908 = c_24;
                            c_24 = _e908 + (white * _e906);
                            int _e928 = i_15;
                            float _e932 = label4_((p_75 + metal::mkfloat2(-0.057f, 0.21f)) / metal::mkfloat2(0.88f), (_e928 == 1) ? metal::mkuint4(32u, 78u, 50u, 32u) : metal::mkuint4(32u, 78u, 49u, 32u), repeat_samp, letters);
                            metal::float3 _e934 = c_24;
                            c_24 = _e934 + (cyan * _e932);
                        }
                        LOOP_IS_BOUNDED
                    }
                    bool loop_init_12 = true;
                    while(true) {
                        if (!loop_init_12) {
                            int _e1080 = j_3;
                            j_3 = _e1080 + 1;
                        }
                        loop_init_12 = false;
                        int _e941 = j_3;
                        if (_e941 < 3) {
                        } else {
                            break;
                        }
                        {
                            int _e944 = j_3;
                            float y_10 = -0.21f - (0.292f * static_cast<float>(_e944));
                            float _e953 = g.system.y;
                            float _e957 = g.panel.w;
                            float _e963 = g.engine.z;
                            metal::float3 vals = metal::mkfloat3(_e953, _e957 * 100.0f, _e963 * 100.0f);
                            float _e970 = g.system.y;
                            float _e973 = sat(_e970 / 1100.0f);
                            float _e977 = g.panel.w;
                            float _e980 = sat(_e977 / 1.2f);
                            float _e984 = g.engine.z;
                            int _e986 = j_3;
                            float fill_3 = metal::mkfloat3(_e973, _e980, _e984)[_e986];
                            type_23 ids_1 = type_23 {metal::mkuint4(69u, 71u, 84u, 32u), metal::mkuint4(84u, 72u, 82u, 32u), metal::mkuint4(70u, 85u, 69u, 76u)};
                            int _e1006 = j_3;
                            int _e1011 = j_3;
                            float _e1017 = g.panel.w;
                            int _e1021 = j_3;
                            metal::float3 tint_7 = (((_e1011 == 1) && (_e1017 > 1.0f)) || ((_e1021 == 2) && (fill_3 < 0.15f))) ? amber : ((_e1006 == 0) ? cyan : mint);
                            int _e1032 = j_3;
                            float _e1034 = label4_(u_2 - metal::mkfloat2(-0.67f, y_10), ids_1.inner[_e1032], repeat_samp, letters);
                            metal::float3 _e1036 = c_24;
                            c_24 = _e1036 + (white * _e1034);
                            int _e1044 = j_3;
                            int _e1048 = j_3;
                            float _e1052 = readout((u_2 - metal::mkfloat2(0.646f, y_10)) / metal::mkfloat2(0.111f), vals[_e1044], (_e1048 == 0) ? 4 : 3);
                            metal::float3 _e1054 = c_24;
                            c_24 = _e1054 + (tint_7 * _e1052);
                            if ((metal::abs(u_2.y - y_10) < 0.035f) && (metal::abs(u_2.x + 0.031f) < 0.358f)) {
                                metal::float3 _e1077 = c_24;
                                c_24 = _e1077 + (((u_2.x + 0.389f) < (fill_3 * 0.716f)) ? tint_7 : metal::mkfloat3(0.044f));
                            }
                        }
                        LOOP_IS_BOUNDED
                    }
                } else {
                    float _e1092 = label4_(u_2 - metal::mkfloat2(-0.621f, 0.79f), metal::mkuint4(70u, 85u, 69u, 76u), repeat_samp, letters);
                    metal::float3 _e1094 = c_24;
                    c_24 = _e1094 + (mint * _e1092);
                    float _e1106 = g.system.w;
                    float _e1108 = readout((u_2 - metal::mkfloat2(0.287f, 0.79f)) / metal::mkfloat2(0.14f), _e1106, 4);
                    metal::float3 _e1110 = c_24;
                    c_24 = _e1110 + (white * _e1108);
                    float _e1122 = label4_(u_2 - metal::mkfloat2(0.836f, 0.79f), metal::mkuint4(75u, 71u, 32u, 32u), repeat_samp, letters);
                    metal::float3 _e1124 = c_24;
                    c_24 = _e1124 + (cyan * _e1122);
                    bool loop_init_13 = true;
                    while(true) {
                        if (!loop_init_13) {
                            int _e1245 = i_16;
                            i_16 = _e1245 + 1;
                        }
                        loop_init_13 = false;
                        int _e1128 = i_16;
                        if (_e1128 < 4) {
                        } else {
                            break;
                        }
                        {
                            int _e1131 = i_16;
                            float x_7 = (static_cast<float>(_e1131) - 1.5f) * 0.45f;
                            metal::float4 capacity = metal::mkfloat4(1500.0f, 1500.0f, 2500.0f, 2700.0f);
                            int _e1144 = i_16;
                            float _e1146 = g.tanks[_e1144];
                            int _e1147 = i_16;
                            float _e1150 = sat(_e1146 / capacity[_e1147]);
                            if ((metal::abs(u_2.y - 0.133f) < 0.4f) && (metal::abs(u_2.x - x_7) < 0.12f)) {
                                metal::float3 _e1179 = c_24;
                                c_24 = _e1179 + (((u_2.y + 0.267f) < (_e1150 * 0.8f)) ? ((_e1150 > 0.16f) ? mint : amber) : metal::mkfloat3(0.031f, 0.059f, 0.086f));
                                if (metal::abs(metal::fract((u_2.y + 0.267f) * 6.25f) - 0.5f) < 0.049f) {
                                    metal::float3 _e1193 = c_24;
                                    c_24 = _e1193 * 0.51f;
                                }
                            }
                            float _e1204 = readout((u_2 - metal::mkfloat2(x_7, -0.431f)) / metal::mkfloat2(0.104f), _e1150 * 100.0f, 3);
                            metal::float3 _e1206 = c_24;
                            c_24 = _e1206 + (white * _e1204);
                            int _e1238 = i_16;
                            float _e1240 = label4_((u_2 - metal::mkfloat2(x_7 + 0.044f, -0.729f)) / metal::mkfloat2(0.84f), type_22 {metal::mkuint4(32u, 76u, 32u, 32u), metal::mkuint4(32u, 82u, 32u, 32u), metal::mkuint4(70u, 87u, 68u, 32u), metal::mkuint4(65u, 70u, 84u, 32u)}.inner[_e1238], repeat_samp, letters);
                            metal::float3 _e1242 = c_24;
                            c_24 = _e1242 + (cyan * _e1240);
                        }
                        LOOP_IS_BOUNDED
                    }
                }
            }
        }
    }
    metal::float3 _e1247 = c_24;
    return _e1247 + ((cyan * (1.0f - metal::smoothstep(0.004f, 0.019f, metal::abs(box - 0.982f)))) * 0.28f);
}

float deck_light(
    metal::float3 p_65,
    const Globals& g
) {
    metal::float4x4 _e3 = g.body;
    metal::float4 _e7 = g.sun;
    metal::float3 sun_9 = (metal::transpose(_e3) * metal::mkfloat4(_e7.xyz, 0.0f)).xyz;
    metal::float2 q_29 = p_65.xy + metal::mkfloat2(0.0f, 0.14f);
    float a_25 = metal::dot(sun_9.xy, sun_9.xy);
    float h_11 = metal::dot(q_29, sun_9.xy);
    float t_11 = (-(h_11) + metal::sqrt(metal::max(0.0f, (h_11 * h_11) - (a_25 * (metal::dot(q_29, q_29) - 0.378225f))))) / metal::max(0.00001f, a_25);
    metal::float3 hit_4 = p_65 + (t_11 * sun_9);
    float hoop = hit_4.z - ((hit_4.y + 0.14f) * 0.415f);
    float soft_1 = 0.008f + (0.014f * t_11);
    float rim_7 = metal::smoothstep(0.016f, 0.03f + soft_1, metal::abs(hoop + 0.64f)) * metal::smoothstep(0.021f, 0.037f + soft_1, metal::abs(hoop - 0.24f));
    float vis_4 = metal::smoothstep(-0.116f, -0.069f, hit_4.y) * metal::smoothstep(0.569f, 0.62f, metal::length(hit_4.xy + metal::mkfloat2(0.0f, 0.14f)));
    float k_14 = (-0.092f - p_65.y) / metal::max(0.001f, sun_9.y);
    metal::float2 hood = metal::abs((p_65.xz + (sun_9.xz * k_14)) - metal::mkfloat2(0.0f, -0.774f)) - metal::mkfloat2(0.613f, 0.155f);
    float mask_6 = ((k_14 > 0.0f) && (sun_9.y > 0.001f)) ? metal::smoothstep(-0.012f, 0.009f, metal::max(hood.x, hood.y)) : 1.0f;
    return 0.19f + (((0.81f * vis_4) * rim_7) * mask_6);
}

metal::float3 standby(
    metal::float2 p_66,
    bool right,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> letters
) {
    metal::float3 dial = {};
    float r_13 = metal::length(p_66);
    float a_26 = metal::atan2(p_66.x, p_66.y + 0.00001f);
    float u_13 = (a_26 + 2.45f) / 4.9f;
    float _e15 = g.panel.x;
    float _e19 = g.flight.y;
    float value_2 = right ? _e19 : _e15;
    float scale_2 = right ? 10000.0f : 500.0f;
    float power_1 = g.page.w;
    metal::float2 _e28 = metal::fwidth(p_66);
    float aa_6 = metal::clamp(metal::length(_e28), 0.012f, 0.14f);
    metal::float3 light_6 = metal::mkfloat3(0.62f, 0.83f, 0.84f) * power_1;
    dial = metal::mix(metal::mkfloat3(0.01f, 0.026f, 0.039f), metal::mkfloat3(0.001f, 0.005f, 0.009f), metal::smoothstep(0.21f, 0.98f, r_13));
    float arc = 1.0f - metal::smoothstep(0.009f, 0.009f + aa_6, metal::abs(r_13 - 0.912f));
    float major = metal::abs(metal::fract((u_13 * 10.0f) + 0.5f) - 0.5f);
    float minor_1 = metal::abs(metal::fract((u_13 * 50.0f) + 0.5f) - 0.5f);
    if ((u_13 >= 0.0f) && (u_13 <= 1.0f)) {
        float marking = metal::max((1.0f - metal::smoothstep(0.018f, 0.019f + aa_6, major)) * metal::smoothstep(0.65f, 0.72f, r_13), (1.0f - metal::smoothstep(0.06f, 0.06f + (aa_6 * 3.0f), minor_1)) * metal::smoothstep(0.77f, 0.81f, r_13));
        metal::float3 _e111 = dial;
        dial = _e111 + ((light_6 * marking) * (1.0f - metal::smoothstep(0.88f, 0.935f, r_13)));
        metal::float3 _e120 = dial;
        dial = _e120 + ((((u_13 > 0.88f) ? amber : cyan) * arc) * power_1);
    }
    float _e132 = readout((p_66 - metal::mkfloat2(0.0f, -0.423f)) / metal::mkfloat2(0.161f), value_2, right ? 4 : 3);
    metal::uint4 name = right ? metal::mkuint4(65u, 71u, 76u, 32u) : metal::mkuint4(32u, 77u, 47u, 83u);
    float _e151 = label4_((p_66 - metal::mkfloat2(0.0f, 0.39f)) / metal::mkfloat2(1.12f), name, repeat_samp, letters);
    metal::float3 _e154 = dial;
    dial = _e154 + (light_6 * (_e132 + _e151));
    float _e157 = sat(value_2 / scale_2);
    metal::float2 _e162 = rotate(p_66, (_e157 - 0.5f) * 4.9f);
    metal::float3 _e163 = dial;
    float _e179 = line2_(_e162, metal::mkfloat2(0.0f, -0.2f), metal::mkfloat2(0.0f, 0.76f), 0.029f + (aa_6 * 0.45f));
    dial = metal::mix(_e163, metal::mkfloat3(1.5f, 0.678f, 0.0555f) * power_1, _e179);
    metal::float3 _e181 = dial;
    dial = metal::mix(_e181, metal::mkfloat3(0.26f, 0.31f, 0.34f), 1.0f - metal::smoothstep(0.078f, 0.1f, r_13));
    metal::float3 _e192 = dial;
    dial = metal::mix(_e192, metal::mkfloat3(0.017f, 0.027f, 0.03f), 1.0f - metal::smoothstep(0.047f, 0.064f, r_13));
    metal::float3 _e203 = dial;
    return _e203;
}

struct sky_vsInput {
};
struct sky_vsOutput {
    metal::float4 clip;
    metal::float2 uv;
};
inline sky_vsOutput sky_vs(
  uint i
) {
    metal::float2 xy_1 = (metal::mkfloat2(static_cast<float>((i << 1u) & 2u), static_cast<float>(i & 2u)) * 2.0f) - metal::mkfloat2(1.0f);
    const auto _tmp = Quad {metal::mkfloat4(xy_1, 0.0f, 1.0f), xy_1};
    return sky_vsOutput { _tmp.clip, _tmp.uv };
}


struct cloud_fsInput {
    metal::float2 uv;
};
struct cloud_fsOutput {
    metal::float4 member_1;
};
inline cloud_fsOutput cloud_fs(
  cloud_fsInput varyings_1
, metal::float4 clip_4
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> twilight_map
) {
    const Quad in = { clip_4, varyings_1.uv };
    metal::float3 _e2 = ray_direction(in.uv, g);
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_76 = _e5.xyz + _e9.xyz;
    float jitter_1 = metal::fract(52.982f * metal::fract(metal::dot(in.clip.xy, metal::mkfloat2(0.06711056f, 0.00583715f))));
    float climb = metal::smoothstep(1420.0f, 1850.0f, p_76.y);
    float _e37 = g.optics.y;
    float steps_1 = (_e37 > 0.5f) ? (23.0f + (15.0f * climb)) : (29.0f + (20.0f * climb));
    metal::float2 _e44 = interval(p_76.y, _e2.y, 35600.0f);
    metal::float4 _e51 = volume(p_76, _e2, _e44, 0.5f + ((jitter_1 - 0.5f) * 0.43f), steps_1, g, noise_tex, repeat_samp, twilight_map);
    return cloud_fsOutput { _e51 };
}


struct sky_fsInput {
    metal::float2 uv;
};
struct sky_fsOutput {
    metal::float4 member_2;
};
inline sky_fsOutput sky_fs(
  sky_fsInput varyings_2
, metal::float4 clip_5
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::texture2d<float, metal::access::sample> sky_volume
) {
    const Quad in_1 = { clip_5, varyings_2.uv };
    metal::float3 col = {};
    metal::float4 layer = metal::mkfloat4(0.0f, 0.0f, 0.0f, 1.0f);
    metal::float3 _e2 = ray_direction(in_1.uv, g);
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_77 = _e5.xyz + _e9.xyz;
    metal::float4 _e14 = g.sun;
    float _e17 = sat(metal::dot(_e2, _e14.xyz));
    metal::float3 _e18 = skyBase(_e2, g, noise_tex, repeat_samp, twilight_map);
    col = _e18;
    bool _e20 = at_night(g);
    if (_e20 && (_e2.y > 0.004f)) {
        float _e27 = sat(metal::dot(_e2, MOON));
        float _e32 = moon_strength(g);
        metal::float3 _e45 = col;
        col = _e45 + ((metal::mkfloat3(0.65f, 0.79f, 1.0f) * _e32) * ((1.58f * metal::smoothstep(0.999937f, 0.999985f, _e27)) + (0.078f * metal::pow(_e27, 570.0f))));
        metal::float2 dir_3 = _e2.xz / metal::mkfloat2(_e2.y + 0.15f);
        metal::float2 uv_28 = dir_3 * 640.0f;
        float _e58 = noise(metal::floor(uv_28), noise_tex, repeat_samp);
        float _e69 = sat(1.0f - (metal::length(metal::fract(uv_28) - metal::mkfloat2(0.5f)) * 2.0f));
        float _e70 = sq(_e69);
        float star = metal::smoothstep(0.995f, 1.0f, _e58) * _e70;
        metal::float2 deck = p_77.xz + ((_e2.xz * metal::max(0.0f, 1200.0f - p_77.y)) / metal::mkfloat2(metal::max(_e2.y, 0.035f)));
        metal::float2 _e86 = marine_drift(g);
        float _e90 = fbm((deck - _e86) * 0.00052f, noise_tex, repeat_samp);
        float _e94 = city_halo(deck);
        float haze_5 = ((metal::smoothstep(0.36f, 0.72f, _e90) * _e94) * metal::smoothstep(0.01f, 0.19f, _e2.y)) * (1.0f - metal::smoothstep(600.0f, 1200.0f, p_77.y));
        float _e121 = g.climate.x;
        float _e122 = sat(_e121);
        metal::float3 _e126 = col;
        col = _e126 + (((metal::mkfloat3(0.18f, 0.24f, 0.31f) * star) * metal::smoothstep(0.15f, 0.44f, _e2.y)) * (1.0f - _e122));
        metal::float3 _e133 = col;
        col = _e133 + (metal::mkfloat3(0.062349997f, 0.033540003f, 0.00516f) * haze_5);
    } else {
        bool _e138 = afterglow(g);
        if ((_e2.y > 0.004f) && !(_e138)) {
            metal::float2 u_14 = (p_77.xz * 0.00014f) + ((_e2.xz / metal::mkfloat2(_e2.y + 0.39f)) * 1.24f);
            metal::float2 _e154 = rotate(u_14, 0.28f);
            float _e159 = fbm(_e154 * metal::mkfloat2(2.0f, 8.3f), noise_tex, repeat_samp);
            float _e168 = noise((_e154 * metal::mkfloat2(11.0f, 43.0f)) + metal::mkfloat2(_e159 * 2.85f), noise_tex, repeat_samp);
            float cirrus = metal::smoothstep(0.376f, 0.809f, _e159 + (0.125f * (_e168 - 0.5f))) * metal::smoothstep(0.003f, 0.22f, _e2.y);
            float _e193 = g.sun.w;
            bool _e199 = sunset(g);
            metal::float3 highTint = _e199 ? metal::mkfloat3(0.102f, 0.033f, 0.084f) : metal::mix(metal::mkfloat3(0.15f, 0.079f, 0.06f), metal::mkfloat3(0.093f, 0.115f, 0.128f), _e193);
            metal::float3 _e202 = col;
            col = _e202 + (highTint * cirrus);
            metal::float3 _e212 = col;
            col = _e212 + ((metal::mkfloat3(0.021f, 0.013f, 0.004f) * metal::pow(_e17, 12.0f)) * cirrus);
        }
    }
    metal::float3 _e214 = sunColor(g);
    metal::float3 _e226 = col;
    col = _e226 + (_e214 * ((metal::smoothstep(0.999932f, 0.999956f, _e17) * 8.0f) + (metal::pow(_e17, 6300.0f) * 2.0f)));
    float _e237 = g.origin.w;
    if (_e237 > 0.5f) {
        float _e245 = g.optics.y;
        float detail_2 = (_e245 > 0.5f) ? 8.0f : 10.0f;
        metal::float2 _e252 = interval(p_77.y, _e2.y, 35600.0f);
        metal::float4 _e254 = volume(p_77, _e2, _e252, 0.5f, detail_2, g, noise_tex, repeat_samp, twilight_map);
        layer = _e254;
    } else {
        metal::float4 _e263 = sky_lookup((in_1.uv * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f), repeat_samp, sky_volume);
        layer = _e263;
    }
    float _e268 = g.climate.x;
    float veil = (1.0f - metal::smoothstep(0.0f, 0.046f + (0.083f * _e268), metal::abs(_e2.y))) * metal::exp(-(metal::max(0.0f, p_77.y)) * 0.00144f);
    bool _e288 = afterglow(g);
    float _e294 = g.climate.x;
    float _e295 = sat(_e294);
    float coverage_1 = metal::mix(_e288 ? 0.24f : 0.66f, 0.997f, _e295);
    float limit_7 = g.atmosphere.x;
    float blanket = (limit_7 > 0.0f) ? (1.0f - metal::smoothstep(0.015f, 0.185f + metal::min(1.0f, metal::max(0.0f, p_77.y) / metal::max(1.0f, limit_7)), _e2.y)) : 0.0f;
    float _e325 = g.origin.w;
    float mirrorSky = (_e325 > 0.5f) ? 0.0f : 1.0f;
    metal::float3 _e329 = col;
    float _e331 = layer.w;
    metal::float4 _e333 = layer;
    metal::float3 _e336 = marine_scatter(_e2, g);
    metal::float4 _e340 = tonemap(metal::mix((_e329 * _e331) + _e333.xyz, _e336, metal::max(coverage_1 * veil, blanket)));
    return sky_fsOutput { metal::mkfloat4(_e340.xyz, mirrorSky) };
}


struct grove_vsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 c;
    float part;
};
struct grove_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline grove_vsOutput grove_vs(
  grove_vsInput varyings_3
, uint i_1
, const Globals& g
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> ridge_mask
) {
    const MeshIn v = { varyings_3.p, varyings_3.n, varyings_3.c, varyings_3.part };
    metal::float2 uv = {};
    metal::float3 offset = {};
    float tip = {};
    metal::float4 _e5 = g.origin;
    metal::float3 root_1 = v.p - _e5.xyz;
    metal::float4 _e10 = g.eye;
    metal::float3 eye_10 = _e10.xyz - root_1;
    float d2_1 = metal::dot(eye_10, eye_10);
    float h_12 = v.n.x;
    float radius_5 = v.n.y;
    bool overhead = (i_1 >= 6u) && (i_1 < 12u);
    bool close_1 = i_1 >= 12u;
    float reach_11 = ((h_12 >= 12.0f) ? 5400.0f : ((h_12 < 4.0f) ? 940.0f : 2300.0f)) * (0.68f + (0.32f * v.c.z));
    float rise_3 = eye_10.y * eye_10.y;
    float branch_range = metal::min(282.0f, h_12 * 17.0f) * (0.68f + (0.32f * v.c.z));
    if ((((d2_1 > (reach_11 * reach_11)) || (close_1 && (d2_1 > (branch_range * branch_range)))) || (overhead && (rise_3 < (d2_1 * 0.008f)))) || (!(overhead) && (rise_3 > (d2_1 * 0.972f)))) {
        const auto _tmp = Surface {metal::mkfloat4(0.0f, 0.0f, -1.0f, 1.0f), root_1, v.n, v.c, v.p, 2.0f, metal::mkfloat2(0.0f)};
        return grove_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
    }
    type_17 corner_1 = type_17 {metal::mkfloat2(-1.0f, 0.0f), metal::mkfloat2(1.0f, 0.0f), metal::mkfloat2(1.0f, 1.0f), metal::mkfloat2(-1.0f, 0.0f), metal::mkfloat2(1.0f, 1.0f), metal::mkfloat2(-1.0f, 1.0f)};
    uv = corner_1.inner[i_1 % 6u];
    float _e108 = crown_angle(v.p);
    metal::float2 right_2 = metal::mkfloat2(eye_10.z, -(eye_10.x)) * metal::rsqrt(metal::max(0.0001f, metal::dot(eye_10.xz, eye_10.xz)));
    float _e122 = uv.x;
    float _e126 = uv.y;
    float _e130 = uv.x;
    offset = metal::mkfloat3((right_2.x * _e122) * radius_5, h_12 * _e126, (right_2.y * _e130) * radius_5);
    float _e136 = uv.y;
    tip = _e136;
    if (close_1) {
        float side_7 = (i_1 >= 18u) ? 1.0f : -1.0f;
        metal::float2 turn_1 = (right_2 * metal::mkfloat2(0.5f, 0.5f)) + ((side_7 * 0.866f) * metal::mkfloat2(-(right_2.y), right_2.x));
        float _e157 = uv.y;
        uv.y = 0.21f + (0.79f * _e157);
        float _e163 = uv.y;
        tip = _e163;
        float _e165 = uv.x;
        metal::float2 bough = ((turn_1 * _e165) * radius_5) * 0.89f;
        float _e172 = uv.y;
        metal::float2 lean = (((right_2 * side_7) * _e172) * radius_5) * 0.14f;
        float _e181 = uv.y;
        offset = metal::mkfloat3(bough.x + lean.x, (_e181 * h_12) * 0.92f, bough.y + lean.y);
    }
    if (overhead) {
        float _e190 = uv.x;
        float _e192 = uv.y;
        metal::float2 _e199 = rotate(metal::mkfloat2(_e190, (_e192 * 2.0f) - 1.0f) * radius_5, _e108);
        tip = (h_12 < 4.0f) ? 0.49f : 0.625f;
        float _e206 = tip;
        offset = metal::mkfloat3(_e199.x, h_12 * _e206, _e199.y);
    }
    float _e222 = g.eye.w;
    float _e226 = g.climate.x;
    float phase_4 = ((v.p.x * 0.049f) + (v.p.z * 0.082f)) + (_e222 * (1.47f + (0.54f * _e226)));
    float _e236 = g.eye.w;
    float wave_1 = metal::sin(((_e236 * 0.89f) + (0.016f * v.p.x)) - (0.019f * v.p.z));
    float _e257 = g.climate.x;
    float wind_1 = (metal::sin(phase_4) + (0.37f * wave_1)) * (1.0f + (_e257 * 0.66f));
    float _e268 = tip;
    float _e270 = tip;
    float flex_1 = ((wind_1 * metal::min(0.28f, h_12 * 0.023f)) * _e268) * _e270;
    metal::float3 _e279 = offset;
    offset = _e279 + metal::mkfloat3(flex_1, 0.0f, flex_1 * (0.23f + (0.11f * wave_1)));
    float tile_4 = v.c.x + (overhead ? 36.0f : 0.0f);
    float _e288 = uv.x;
    float _e294 = uv.y;
    metal::float2 st_1 = metal::mkfloat2((_e288 * 0.5f) + 0.5f, _e294);
    float _e300 = g.vp[0].y;
    float _e305 = g.vp[1].y;
    float _e310 = g.vp[2].y;
    float fov = metal::length(metal::mkfloat3(_e300, _e305, _e310));
    float _e316 = g.size.y;
    float pixels = (((h_12 * _e316) * 0.5f) * fov) * metal::rsqrt(metal::max(1.0f, d2_1));
    float filtered_1 = 1.0f - metal::smoothstep(13.0f, 38.0f, pixels);
    float _e344 = g.sun.w;
    float _e348 = periodShade(v.p, (_e344 > 0.5f) ? (metal::floor(v.c.w) / 255.0f) : (metal::fract(v.c.w) * 2.0f), g, repeat_samp, ridge_mask);
    metal::float3 _e349 = offset;
    metal::float3 p_78 = root_1 + _e349;
    float center_8 = (h_12 < 4.0f) ? 0.48f : 0.61f;
    float halfHeight = h_12 * ((h_12 < 4.0f) ? 0.52f : 0.445f);
    float _e363 = offset.x;
    float _e366 = offset.y;
    float _e371 = offset.z;
    metal::float3 unit = metal::mkfloat3(_e363 / radius_5, (_e366 - (center_8 * h_12)) / halfHeight, _e371 / radius_5);
    metal::float4x4 _e376 = g.vp;
    const auto _tmp = Surface {_e376 * metal::mkfloat4(p_78, 1.0f), p_78, unit, metal::mkfloat4(st_1, v.n.z, _e348), v.p, tile_4 + (filtered_1 * 0.5f), metal::mkfloat2(radius_5, halfHeight)};
    return grove_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct tree_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct tree_fsOutput {
    metal::float4 member_4;
};
inline tree_fsOutput tree_fs(
  tree_fsInput varyings_4
, metal::float4 clip_6
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> grove_atlas
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s = { clip_6, varyings_4.p, varyings_4.n, varyings_4.paint, varyings_4.local, varyings_4.part, varyings_4.occlusion };
    metal::float4 leaf = {};
    float mask = {};
    float tile_5 = metal::floor(s.part);
    float filtered_2 = metal::fract(s.part) * 2.0f;
    metal::float2 full = (((metal::mkfloat2(metal::fmod(tile_5, 8.0f), metal::floor(tile_5 / 8.0f)) * metal::mkfloat2(128.0f, 112.0f)) + (s.paint.xy * metal::mkfloat2(127.0f, 111.0f))) + metal::mkfloat2(0.5f)) / metal::mkfloat2(1024.0f);
    metal::float2 small = (metal::mkfloat2(1.0f + (tile_5 * 14.0f), 1009.0f) + (s.paint.xy * metal::mkfloat2(12.0f, 14.0f))) / metal::mkfloat2(1024.0f);
    metal::float4 _e52 = grove_atlas.sample(repeat_samp, (filtered_2 >= 1.0f) ? small : full, metal::level(0.0f));
    leaf = _e52;
    if ((filtered_2 > 0.0f) && (filtered_2 < 1.0f)) {
        metal::float4 _e59 = leaf;
        metal::float4 _e63 = grove_atlas.sample(repeat_samp, small, metal::level(0.0f));
        leaf = metal::mix(_e59, _e63, filtered_2);
    }
    float _e66 = leaf.w;
    if (_e66 < 0.415f) {
        metal::discard_fragment();
    }
    metal::float4 _e69 = leaf;
    float _e72 = leaf.w;
    metal::float3 rgb = _e69.xyz / metal::mkfloat3(_e72);
    float k_15 = s.paint.z;
    metal::float3 raw_1 = rgb * rgb;
    float lightness = metal::dot(raw_1, metal::mkfloat3(0.25f, 0.59f, 0.16f));
    metal::float3 moss_1 = metal::mkfloat3(0.68f, 0.96f, 0.56f) * lightness;
    metal::float3 leafColor = (metal::mix(raw_1, moss_1, 0.41f) * metal::mix(metal::mkfloat3(0.33f, 0.49f, 0.54f), metal::mkfloat3(0.56f, 0.53f, 0.39f), k_15)) / metal::mkfloat3(1.0f + (2.8f * lightness));
    metal::float3 scale_3 = s.occlusion.xyx;
    metal::float4 _e110 = g.eye;
    metal::float3 toward = _e110.xyz - s.p;
    float d_18 = metal::length(toward);
    metal::float3 view_3 = metal::normalize(toward / scale_3);
    metal::float3 lateral_4 = s.n - (view_3 * metal::dot(s.n, view_3));
    metal::float3 point = lateral_4 + (view_3 * metal::sqrt(metal::max(0.025f, 1.0f - metal::dot(lateral_4, lateral_4))));
    float level_1 = (tile_5 >= 36.0f) ? point.y : s.n.y;
    metal::float3 pigment_1 = leafColor * metal::mix(0.44f, 1.0f, metal::smoothstep(-0.94f, 0.09f, level_1));
    metal::float3 n_34 = metal::normalize(point / scale_3);
    metal::float4 _e148 = g.origin;
    metal::float3 pos_6 = (s.p + _e148.xyz) + ((point - s.n) * scale_3);
    bool _e155 = at_night(g);
    if (_e155) {
        metal::float3 _e168 = fog((pigment_1 * metal::mkfloat3(0.014f, 0.036f, 0.078f)) * (0.71f + (0.29f * point.y)), s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e169 = tonemap(_e168);
        return tree_fsOutput { _e169 };
    }
    bool _e170 = afterglow(g);
    if (_e170) {
        float _e176 = sat(0.54f + (0.46f * point.y));
        float _e182 = sat(n_34.y);
        metal::float3 fillSky = (metal::mkfloat3(0.174f, 0.225f, 0.272f) * (0.76f + (0.24f * _e182))) + metal::mkfloat3(0.051f);
        float tint_8 = metal::smoothstep(0.69f, 0.92f, k_15) * metal::smoothstep(0.41f, 0.76f, _e176);
        metal::float3 colour_1 = metal::mix(pigment_1, pigment_1 * metal::mkfloat3(1.42f, 1.06f, 0.77f), tint_8);
        metal::float3 _e204 = late_fill(g);
        float _e206 = twilight(g);
        metal::float3 ambient_3 = (_e204 * fillSky) * (1.0f - (_e206 * 0.12f));
        metal::float3 _e219 = fog((colour_1 * ambient_3) * (0.73f + (0.41f * _e176)), s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e220 = tonemap(_e219);
        return tree_fsOutput { _e220 };
    }
    metal::float4 _e223 = g.sun;
    float incidence_1 = metal::dot(n_34, _e223.xyz);
    float _e230 = sat((incidence_1 + 0.28f) / 1.28f);
    float _e231 = sq(_e230);
    float _e234 = sat(incidence_1);
    float key_1 = (_e231 * 0.52f) + (0.69f * _e234);
    float _e243 = sat(0.54f + (0.46f * point.y));
    float _e249 = sat(n_34.y);
    metal::float3 sky_3 = (metal::mkfloat3(0.174f, 0.225f, 0.272f) * (0.76f + (0.24f * _e249))) + metal::mkfloat3(0.051f);
    float _e264 = sun_visibility(pos_6, g, noise_tex, repeat_samp);
    metal::float4 _e268 = g.origin;
    float _e271 = flight_sun(pos_6 - _e268.xyz, g, shadow_tex, shadow_sampler);
    mask = ((1.0f - (0.96f * s.paint.w)) * _e264) * _e271;
    float _e277 = g.optics.x;
    if (_e277 > 0.5f) {
        float _e280 = town_sun(pos_6, d_18, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float _e281 = mask;
        mask = _e281 * _e280;
    } else {
        metal::float4 _e285 = g.origin;
        float _e288 = district_shadow(pos_6 - _e285.xyz, g, shadow_sampler, district_depth);
        float _e289 = mask;
        mask = _e289 * _e288;
    }
    if (d_18 < 620.0f) {
        float _e294 = canopy_visibility(pos_6, d_18, s.local, g, shadow_sampler, leafDepth);
        float _e295 = mask;
        mask = _e295 * _e294;
    }
    metal::float4 _e301 = g.sun;
    float _e304 = sat(metal::dot(-(metal::normalize(toward)), _e301.xyz));
    float larch = metal::smoothstep(0.69f, 0.92f, k_15) * metal::smoothstep(0.41f, 0.76f, _e243);
    float _e320 = noise((pos_6.xz * 0.69f) + metal::mkfloat2(0.24f * pos_6.y), noise_tex, repeat_samp);
    float dapple = 0.76f + (0.46f * _e320);
    metal::float3 warm_3 = metal::mix(pigment_1, pigment_1 * metal::mkfloat3(1.42f, 1.06f, 0.77f), larch);
    float _e332 = sat(metal::dot(lateral_4, lateral_4));
    float rim_8 = (((0.24f + (0.76f * _e332)) * _e304) * _e304) * _e243;
    float _e340 = twilight(g);
    float _e344 = g.sun.w;
    float _e357 = sat(-(incidence_1));
    float light_7 = ((key_1 * ((1.0f + (0.46f * (1.0f - _e344))) + (0.42f * _e340))) * dapple) + ((_e357 * 0.095f) * (1.0f - (0.82f * _e340)));
    metal::float3 _e366 = late_fill(g);
    float _e368 = mask;
    float _e370 = sat(incidence_1 * _e368);
    metal::float3 fill_4 = (_e366 * sky_3) * (1.0f - (_e340 * (0.55f - (0.34f * _e370))));
    metal::float3 _e379 = sunColor(g);
    float _e380 = mask;
    metal::float3 lit_10 = (warm_3 * (((_e379 * _e380) * (metal::mkfloat3(light_7) + (metal::mkfloat3(0.49f, 0.32f, 0.105f) * rim_8))) + fill_4)) * (0.73f + (0.41f * _e243));
    metal::float3 _e398 = fog(lit_10, s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e399 = tonemap(_e398);
    return tree_fsOutput { _e399 };
}


struct solar_depthInput {
    metal::float2 uv;
};
struct solar_depthOutput {
    float member_5;
};
inline solar_depthOutput solar_depth(
  solar_depthInput varyings_5
, metal::float4 clip_7
, const Globals& g
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, const _mslBufferSizes& _buffer_sizes
) {
    const Quad q = { clip_7, varyings_5.uv };
    Bounce best = Bounce {2250.0f, {}, metal::mkfloat3(0.0f), 0.0f};
    uint k = 0u;
    metal::float3 a = {};
    metal::float3 b = {};
    metal::float4 _e3 = g.sun;
    metal::float3 sun_10 = _e3.xyz;
    metal::float3 right_3 = metal::normalize(metal::cross(metal::mkfloat3(0.0f, 1.0f, 0.0f), sun_10));
    metal::float3 up_1 = metal::cross(sun_10, right_3);
    metal::float4 _e15 = g.body[0];
    metal::float4 _e20 = g.body[1];
    metal::float4 _e25 = g.body[2];
    metal::float3x3 inv_5 = metal::transpose(metal::mkfloat3x3(_e15.xyz, _e20.xyz, _e25.xyz));
    metal::float3 o_5 = inv_5 * ((sun_10 * 32.0f) + (12.0f * ((right_3 * q.uv.x) + (up_1 * q.uv.y))));
    metal::float3 r_14 = inv_5 * -(sun_10);
    float _e55 = g.controls.w;
    float _e63 = g.flap.w;
    uint groupCount = (_e63 > 0.5f) ? 1u : ((_e55 > 0.01f) ? 9u : 3u);
    bool loop_init_14 = true;
    while(true) {
        if (!loop_init_14) {
            uint _e266 = k;
            k = _e266 + 1u;
        }
        loop_init_14 = false;
        uint _e69 = k;
        if (_e69 < groupCount) {
        } else {
            break;
        }
        {
            uint _e71 = k;
            uint _e72 = k;
            uint _e75 = k;
            uint id_6 = (_e75 >= 3u) ? (_e72 + 5u) : _e71;
            a = o_5;
            b = r_14;
            if (id_6 >= 8u) {
                uint i_21 = (id_6 - 8u) / 2u;
                float side_8 = (i_21 == 0u) ? 0.0f : ((i_21 == 1u) ? -1.0f : 1.0f);
                metal::float3 pivot_4 = metal::mkfloat3(side_8 * 1.7f, -0.27f, (i_21 == 0u) ? -5.13f : 1.02f);
                float _e110 = g.controls.w;
                float fold_3 = 1.0f - metal::smoothstep(0.015f, 0.985f, _e110);
                float _e117 = g.gear[i_21];
                float stroke_1 = (_e117 + ((0.213f * fold_3) * fold_3)) - ((i_21 == 0u) ? 0.1f : 0.0f);
                float len_1 = (i_21 == 0u) ? 1.43f : 1.33f;
                metal::float3 _e143 = a;
                a = _e143 - (pivot_4 + metal::mkfloat3(0.0f, ((i_21 == 0u) ? 0.204f : 0.087f) * fold_3, 0.0f));
                if (i_21 == 0u) {
                    float _e148 = a.x;
                    metal::float3 _e149 = a;
                    metal::float2 _e153 = rotate(_e149.yz, -1.74f * fold_3);
                    a = metal::mkfloat3(_e148, _e153);
                    float _e156 = b.x;
                    metal::float3 _e157 = b;
                    metal::float2 _e161 = rotate(_e157.yz, -1.74f * fold_3);
                    b = metal::mkfloat3(_e156, _e161);
                } else {
                    metal::float3 _e163 = a;
                    metal::float2 _e168 = rotate(_e163.xy, (side_8 * 1.89f) * fold_3);
                    float _e170 = a.z;
                    a = metal::mkfloat3(_e168, _e170);
                    metal::float3 _e172 = b;
                    metal::float2 _e177 = rotate(_e172.xy, (side_8 * 1.89f) * fold_3);
                    float _e179 = b.z;
                    b = metal::mkfloat3(_e177, _e179);
                }
                if ((id_6 % 2u) == 1u) {
                    float _e188 = g.gear.w;
                    float spin_1 = _e188 / ((i_21 == 0u) ? 0.3f : 0.4f);
                    float _e196 = a.x;
                    metal::float3 _e197 = a;
                    metal::float2 _e203 = rotate(_e197.yz + metal::mkfloat2(len_1 - stroke_1, 0.0f), spin_1);
                    a = metal::mkfloat3(_e196, _e203 - metal::mkfloat2(len_1, 0.0f));
                    float _e209 = b.x;
                    metal::float3 _e210 = b;
                    metal::float2 _e212 = rotate(_e210.yz, spin_1);
                    b = metal::mkfloat3(_e209, _e212);
                } else {
                    float _e218 = a.y;
                    a.y = _e218 / (1.0f - (stroke_1 / len_1));
                    float _e224 = b.y;
                    b.y = _e224 / (1.0f - (stroke_1 / len_1));
                }
                metal::float3 _e226 = a;
                a = _e226 + pivot_4;
            } else {
                if (id_6 > 0u) {
                    float _e235 = g.tail[id_6 - 1u];
                    float tilt_1 = -(_e235);
                    float _e238 = a.x;
                    metal::float3 _e239 = a;
                    metal::float4 _e243 = g.tail;
                    metal::float2 _e246 = rotate(_e239.yz - _e243.zw, tilt_1);
                    metal::float4 _e249 = g.tail;
                    a = metal::mkfloat3(_e238, _e246 + _e249.zw);
                    float _e254 = b.x;
                    metal::float3 _e255 = b;
                    metal::float2 _e257 = rotate(_e255.yz, tilt_1);
                    b = metal::mkfloat3(_e254, _e257);
                }
            }
            metal::float3 _e259 = a;
            metal::float3 _e260 = b;
            metal::float3 _e261 = b;
            Bounce _e262 = best;
            Bounce _e264 = air_intersection(id_6, _e259, _e260, _e261, _e262, true, g, vehicleColors, nativeVehicle, _buffer_sizes);
            best = _e264;
        }
        LOOP_IS_BOUNDED
    }
    float _e269 = best.d;
    float _e274 = sat((_e269 - 0.01f) / 2249.99f);
    return solar_depthOutput { _e274 };
}


struct leaf_vsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 c;
    float part;
};
struct leaf_vsOutput {
    metal::float4 position;
    metal::float2 uv;
};
inline leaf_vsOutput leaf_vs(
  leaf_vsInput varyings_6
, uint i_2
, const Globals& g
) {
    const MeshIn v_1 = { varyings_6.p, varyings_6.n, varyings_6.c, varyings_6.part };
    metal::float3 offset_1 = {};
    bool overhead_1 = i_2 >= 6u;
    type_17 corners = type_17 {metal::mkfloat2(-1.0f, 0.0f), metal::mkfloat2(1.0f, 0.0f), metal::mkfloat2(1.0f, 1.0f), metal::mkfloat2(-1.0f, 0.0f), metal::mkfloat2(1.0f, 1.0f), metal::mkfloat2(-1.0f, 1.0f)};
    metal::float2 uv_29 = corners.inner[i_2 % 6u];
    float _e29 = g.sun.z;
    float _e33 = g.sun.x;
    metal::float2 right_4 = metal::normalize(metal::mkfloat2(_e29, -(_e33)));
    metal::float2 side_9 = (right_4 * corners.inner[i_2 % 6u].x) * v_1.n.y;
    offset_1 = metal::mkfloat3(side_9.x, v_1.n.x * corners.inner[i_2 % 6u].y, side_9.y);
    if (overhead_1) {
        float _e61 = crown_angle(v_1.p);
        metal::float2 _e62 = rotate(metal::mkfloat2(corners.inner[i_2 % 6u].x, (corners.inner[i_2 % 6u].y * 2.0f) - 1.0f) * v_1.n.y, _e61);
        offset_1 = metal::mkfloat3(_e62.x, v_1.n.x * ((v_1.n.x < 4.0f) ? 0.49f : 0.625f), _e62.y);
    }
    float tile_6 = v_1.c.x + (overhead_1 ? 36.0f : 0.0f);
    metal::float2 st_2 = metal::mkfloat2((corners.inner[i_2 % 6u].x * 0.5f) + 0.5f, corners.inner[i_2 % 6u].y);
    metal::float2 texel_1 = ((metal::mkfloat2(metal::fmod(tile_6, 8.0f), metal::floor(tile_6 / 8.0f)) * metal::mkfloat2(128.0f, 112.0f)) + (st_2 * metal::mkfloat2(127.0f, 111.0f))) + metal::mkfloat2(0.5f);
    metal::float3 _e108 = offset_1;
    metal::float4 _e110 = leaf_space(v_1.p + _e108, g);
    const auto _tmp = LeafDepth {_e110, texel_1 / metal::mkfloat2(1024.0f)};
    return leaf_vsOutput { _tmp.position, _tmp.uv };
}


struct leaf_fsInput {
    metal::float2 uv;
};
inline void leaf_fs(
  leaf_fsInput varyings_7
, metal::float4 position
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> grove_atlas
) {
    const LeafDepth f = { position, varyings_7.uv };
    metal::float4 _e5 = grove_atlas.sample(repeat_samp, f.uv, metal::level(0.0f));
    if (_e5.w < 0.415f) {
        metal::discard_fragment();
    } else {
        return;
    }
}


struct mist_fsInput {
    metal::float2 uv;
};
struct mist_fsOutput {
    metal::float4 color;
    float z;
};
inline mist_fsOutput mist_fs(
  mist_fsInput varyings_8
, metal::float4 clip_8
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> shock_layer
) {
    const Quad input = { clip_8, varyings_8.uv };
    float _e4 = g.leaf_center.w;
    if (_e4 > 0.5f) {
        MistPixel _e7 = shock_pixel(input, g, repeat_samp, shock_layer);
        const auto _tmp = _e7;
        return mist_fsOutput { _tmp.color, _tmp.z };
    }
    metal::float3 _e9 = ray_direction(input.uv, g);
    MistPixel _e13 = mist_volume(_e9, 10000.0f, input.clip.xy, g, noise_tex, repeat_samp);
    if (_e13.color.w < 0.002f) {
        metal::discard_fragment();
    }
    metal::float4 _e20 = tonemap(_e13.color.xyz);
    const auto _tmp = MistPixel {metal::mkfloat4(_e20.xyz, _e13.color.w), _e13.z};
    return mist_fsOutput { _tmp.color, _tmp.z };
}


struct eddy_vsInput {
    metal::float4 anchor;
    metal::float4 track;
    metal::float4 flow;
};
struct eddy_vsOutput {
    metal::float4 pos;
    metal::float2 uv;
    metal::float2 gain;
};
inline eddy_vsOutput eddy_vs(
  eddy_vsInput varyings_9
, uint idx
, const Globals& g
) {
    const TrailIn t = { varyings_9.anchor, varyings_9.track, varyings_9.flow };
    metal::float2 _e2 = corner(idx);
    float u_15 = 0.5f + (0.5f * _e2.x);
    metal::float3 a_27 = t.anchor.xyz;
    metal::float3 b_11 = t.track.xyz;
    metal::float3 dir_4 = metal::normalize(b_11 - a_27);
    metal::float3 center_9 = metal::mix(a_27, b_11, u_15);
    metal::float4 _e17 = g.eye;
    metal::float3 side_10 = metal::normalize(metal::cross(dir_4, _e17.xyz - center_9) + metal::mkfloat3(0.000001f));
    float width_2 = metal::mix(t.anchor.w, t.track.w, u_15);
    metal::float3 p_79 = (center_9 + ((side_10 * _e2.y) * width_2)) + ((dir_4 * _e2.x) * metal::min(width_2 * 0.46f, metal::length(b_11 - a_27) * 0.21f));
    metal::float4x4 _e47 = g.vp;
    const auto _tmp = Eddy {_e47 * metal::mkfloat4(p_79, 1.0f), _e2, metal::mkfloat2(metal::mix(t.flow.x, t.flow.y, u_15), metal::mix(t.flow.z, t.flow.w, u_15))};
    return eddy_vsOutput { _tmp.pos, _tmp.uv, _tmp.gain };
}


struct eddy_fsInput {
    metal::float2 uv;
    metal::float2 gain;
};
struct eddy_fsOutput {
    metal::float4 member_10;
};
inline eddy_fsOutput eddy_fs(
  eddy_fsInput varyings_10
, metal::float4 pos_7
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
) {
    const Eddy s_1 = { pos_7, varyings_10.uv, varyings_10.gain };
    float _e12 = g.eye.w;
    float _e15 = noise(metal::mkfloat2(s_1.gain.y * 0.72f, (s_1.uv.y * 1.3f) + _e12), noise_tex, repeat_samp);
    float edge_13 = metal::abs(s_1.uv.y + (0.21f * (_e15 - 0.5f)));
    float _e31 = g.eye.w;
    float roll_1 = (s_1.gain.y * 1.17f) - (_e31 * 3.2f);
    float curl_1 = 0.49f * metal::sin(roll_1 + (2.68f * _e15));
    float _e44 = sq(s_1.uv.y - curl_1);
    float braid_1 = metal::exp(-31.0f * _e44);
    float _e53 = sq(s_1.uv.y + (0.64f * curl_1));
    float shear_1 = metal::exp(-16.0f * _e53);
    float depth_5 = (((0.7f * metal::exp((-4.3f * edge_13) * edge_13)) + (0.27f * braid_1)) + (0.16f * shear_1)) * (1.0f - (metal::smoothstep(0.57f, 1.0f, metal::abs(s_1.uv.x)) * 0.58f));
    metal::float3 _e84 = sunColor(g);
    metal::float3 _e87 = horizon(g);
    bool _e90 = no_direct_sun(g);
    bool _e91 = at_night(g);
    metal::float3 light_8 = metal::mix(metal::mkfloat3(0.66f, 0.78f, 0.86f), (_e90 && !(_e91)) ? (_e87 * 2.0f) : (_e84 * 1.18f), 0.5f + (0.35f * _e15));
    metal::float4 _e106 = tonemap(NIGHT_CLOUD * (1.0f + (0.5f * _e15)));
    bool _e108 = at_night(g);
    float _e118 = sat((s_1.gain.x * depth_5) * (0.62f + (0.59f * _e15)));
    return eddy_fsOutput { metal::mkfloat4(_e108 ? _e106.xyz : light_8, _e118) };
}


struct air_vsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 c;
    float part;
};
struct air_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline air_vsOutput air_vs(
  air_vsInput varyings_11
, const Globals& g
) {
    const MeshIn v_2 = { varyings_11.p, varyings_11.n, varyings_11.c, varyings_11.part };
    Surface _e1 = articulate(v_2, g);
    const auto _tmp = _e1;
    return air_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct shadow_vsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 c;
    float part;
};
struct shadow_vsOutput {
    metal::float4 member_12;
};
inline shadow_vsOutput shadow_vs(
  shadow_vsInput varyings_12
, const Globals& g
) {
    const MeshIn v_3 = { varyings_12.p, varyings_12.n, varyings_12.c, varyings_12.part };
    metal::float4x4 _e3 = g.light;
    Surface _e4 = articulate(v_3, g);
    return shadow_vsOutput { _e3 * metal::mkfloat4(_e4.p, 1.0f) };
}


struct air_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct air_fsOutput {
    metal::float4 member_13;
};
inline air_fsOutput air_fs(
  air_fsInput varyings_13
, metal::float4 clip_9

, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_2 = { clip_9, varyings_13.p, varyings_13.n, varyings_13.paint, varyings_13.local, varyings_13.part, varyings_13.occlusion };
    float sunMask = 1.0f;
    float vis = 0.0f;
    metal::float3 c = {};
    metal::float3 c_1 = {};

    float chrome = 0.0f;
    metal::float3 env = {};
    metal::float3 color = {};
    metal::float3 p_80 = s_2.local;
    float x_8 = metal::abs(s_2.local[0]);
    float z_3 = s_2.local[2];
    metal::float4 _e7 = g.eye;
    metal::float3 v_37 = metal::normalize(_e7.xyz - s_2.p);
    metal::float3 _e13 = metal::dfdx(s_2.p);
    metal::float3 _e15 = metal::dfdy(s_2.p);
    metal::float3 normal_5 = (metal::length(s_2.n) > 0.1f) ? metal::normalize(s_2.n) : metal::normalize(metal::cross(_e13, _e15));
    metal::float3 n_35 = (metal::dot(normal_5, v_37) > 0.0f) ? normal_5 : -(normal_5);
    bool _e30 = no_direct_sun(g);
    metal::float4 _e33 = g.sun;
    metal::float3 l_5 = _e33.xyz;
    float _e36 = sat(metal::dot(n_35, l_5));
    bool _e38 = at_night(g);
    float nl_2 = (_e30 && !(_e38)) ? 0.0f : _e36;
    if (!(_e30)) {
        float _e48 = fuselage_sun(s_2.p, n_35, nl_2, g, shadow_tex, shadow_sampler);
        sunMask = _e48;
        float _e49 = sunMask;
        float _e53 = g.atmosphere.z;
        metal::float4 _e61 = g.origin;
        float _e65 = sun_visibility(_e61.xyz + s_2.p, g, noise_tex, repeat_samp);
        vis = (_e49 * (1.0f - (0.96f * _e53))) * _e65;
        float _e70 = g.optics.x;
        if (_e70 > 0.5f) {
            metal::float4 _e76 = g.origin;
            float _e80 = town_sun(s_2.p + _e76.xyz, 0.0f, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e81 = vis;
            vis = _e81 * _e80;
        } else {
            float _e84 = district_shadow(s_2.p, g, shadow_sampler, district_depth);
            float _e85 = vis;
            vis = _e85 * _e84;
        }
    }
    float _e96 = g.climate.x;
    float _e97 = sat(_e96);
    float evening = (1.0f - metal::smoothstep(0.16f, 0.58f, l_5.y)) * (1.0f - (0.74f * _e97));
    metal::float3 r_15 = metal::reflect(-(v_37), n_35);
    float _e106 = sat(metal::dot(n_35, v_37));
    if (s_2.part >= 20.0f) {
        metal::float3 base_6 = s_2.paint.xyz * s_2.paint.xyz;
        if (s_2.paint.w > 2.5f) {
            metal::float4 _e123 = tonemap(s_2.paint.xyz * 1.6f);
            return air_fsOutput { _e123 };
        }
        bool metal_1 = s_2.paint.w > 0.5f;
        bool lens = s_2.paint.w > 1.5f;
        float hemi = 0.32f + (0.2f * n_35.y);
        float _e148 = g.sun.w;
        metal::float3 key_2 = metal::mix(metal::mkfloat3(1.1f, 0.61f, 0.32f), metal::mkfloat3(1.19f, 1.11f, 1.0f), _e148);
        float fresnel_4 = metal::pow(1.0f - _e106, 4.0f);
        float _e155 = sat(metal::dot(r_15, l_5));
        float _e160 = vis;
        float spec_1 = metal::pow(_e155, metal_1 ? 95.0f : 28.0f) * _e160;
        metal::float3 _e162 = late_fill(g);
        float _e170 = vis;
        c = (base_6 * (((_e162 * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * hemi) + ((key_2 * nl_2) * _e170))) + ((key_2 * spec_1) * (metal_1 ? 0.5f : 0.11f));
        float _e188 = sat(r_15.y + 0.2f);
        metal::float3 _e197 = c;
        c = _e197 + ((metal::mkfloat3(0.53f, 0.72f, 0.94f) * _e188) * ((fresnel_4 * 0.14f) + (lens ? 0.071f : 0.008f)));
        bool _e199 = at_night(g);
        if (_e199) {
            c = ((base_6 * metal::mkfloat3(0.022f, 0.034f, 0.065f)) * hemi) + (metal::mkfloat3(0.01f, 0.019f, 0.032f) * fresnel_4);
        }
        metal::float3 _e212 = c;
        metal::float4 _e213 = tonemap(_e212);
        return air_fsOutput { _e213 };
    }
    bool alloy = metal::abs(s_2.paint.w - 2.0f) < 0.35f;
    bool glass_5 = s_2.part == 2.0f;
    bool panel = (s_2.part == 0.0f) && (s_2.paint.w < 2.5f);


    bool enamel = (s_2.paint.w < 1.5f);
    bool rubber_1 = metal::abs(s_2.paint.w - 7.0f) < 0.35f;
    bool aft = (s_2.part == 9.0f) || (s_2.part == 14.0f);
    float metal_2 = alloy ? 0.865f : (enamel ? 0.33f : 0.0f);
    c_1 = metal::pow(metal::max(s_2.paint.xyz, metal::mkfloat3(0.001f)), metal::mkfloat3(1.78f));

    float _e310 = metal::fwidth(s_2.local[0]);
    float _e314 = metal::fwidth(s_2.local[2]);

    bool fin = (s_2.local[1] > 0.84f) && (x_8 > 1.6f);
    bool wing = (s_2.local[1] < 0.44f) && (x_8 > 2.15f);
    float u_16 = x_8 - 1.33f;
    float chord_1 = (4.52f - (u_16 * 0.17f)) - z_3;
    float port_1 = fin ? s_2.local[1] : (x_8 + (s_2.local[1] * 0.36f));
    metal::float2 uv_30 = wing ? metal::mkfloat2((u_16 + (0.17f * z_3)) * 1.046f, chord_1 * 1.03f) : metal::mkfloat2(port_1 * 1.56f, (z_3 * 0.761f) - (0.17f * port_1));
    metal::float2 _e385 = metal::fwidth(uv_30);
    metal::float2 aa_7 = metal::max(metal::mkfloat2(0.001f), _e385);
    float detail_3 = 1.0f - metal::smoothstep(0.042f, 0.178f, metal::max(aa_7.x, aa_7.y));
    float _e398 = band(uv_30.x, 0.0027f, aa_7.x);
    float _e402 = band(uv_30.y, 0.0033f, aa_7.y);
    float seam_4 = metal::max(_e398, _e402);
    float _e409 = band(uv_30.x - 0.005f, 0.0025f, aa_7.x);
    float _e415 = band(uv_30.y - 0.006f, 0.0035f, aa_7.y);
    float bevel_1 = metal::max(_e409, _e415);
    float pitch_7 = uv_30.y * 10.0f;
    float _e425 = band(uv_30.x - 0.024f, 0.007f, aa_7.x);
    float _e430 = band(pitch_7, 0.064f, aa_7.y * 10.0f);
    float rivets = _e425 * _e430;
    float _e435 = noise(metal::floor(uv_30) * 0.41f, noise_tex, repeat_samp);
    float _e443 = noise(metal::mkfloat2(uv_30.x * 96.0f, uv_30.y * 13.0f), noise_tex, repeat_samp);
    if (panel) {
        float _e447 = c_1.x;
        float _e451 = c_1.z;
        bool bright = (_e447 > 0.25f) && (_e451 > 0.2f);
        if (bright && wing) {
            float stripe_2 = (z_3 - 1.62f) - ((x_8 - 4.0f) * 0.635f);
            if (metal::abs(stripe_2) < 0.47f) {
                c_1 = metal::mkfloat3(0.012f, 0.041f, 0.085f);
            }
            if (((metal::abs(stripe_2 - 0.065f) < 0.085f) || (metal::abs(stripe_2 - 0.68f) < 0.048f)) || (x_8 > 7.63f)) {
                c_1 = metal::mkfloat3(0.973f, 0.236f, 0.015f);
            }
            if ((metal::abs(stripe_2 + 0.527f) < 0.016f) || (metal::abs(x_8 - 7.449f) < 0.027f)) {
                chrome = 0.72f;
            }
        }
        if (fin) {
            float stripe_3 = s_2.local[1] + (0.206f * z_3);
            if (stripe_3 > 2.48f) {
                c_1 = metal::mkfloat3(0.012f, 0.032f, 0.069f);
            }
            if ((metal::abs(stripe_3 - 3.74f) < 0.163f) || (s_2.local[1] > 3.13f)) {
                c_1 = metal::mkfloat3(1.0f, 0.28f, 0.018f);
            }
            if (metal::abs(stripe_3 - 3.48f) < 0.044f) {
                c_1 = metal::mkfloat3(0.92f, 0.89f, 0.84f);
            }
            float hinge_3 = metal::abs((z_3 - 4.59f) - (0.317f * s_2.local[1]));
            metal::float3 _e551 = c_1;
            c_1 = _e551 * (1.0f - ((0.68f * (1.0f - metal::smoothstep(0.006f, 0.012f + aa_7.y, hinge_3))) * detail_3));
        }
        if ((bright && !(wing)) && !(fin)) {
            metal::float3 _e561 = c_1;
            c_1 = _e561 * metal::mkfloat3(0.845f, 0.923f, 0.972f);
            float copper = 1.0f - metal::smoothstep(0.026f, 0.032f + aa_7.y, metal::abs((x_8 - 0.812f) + (0.073f * z_3)));
            float enamel_arc = metal::smoothstep(2.32f, 3.25f, z_3) * (1.0f - metal::smoothstep(5.3f, 6.09f, z_3));
            metal::float3 _e585 = c_1;
            c_1 = metal::mix(_e585, metal::mkfloat3(0.836f, 0.231f, 0.055f), copper * enamel_arc);
        }
        metal::float3 _e592 = c_1;
        float _e597 = chrome;
        c_1 = metal::mix(_e592, metal::mkfloat3(0.31f, 0.36f, 0.408f), _e597);
        metal::float3 _e615 = c_1;
        c_1 = _e615 * ((1.0f + (0.105f * (_e435 - 0.5f))) + ((((0.156f * bevel_1) - (0.474f * seam_4)) - (0.504f * rivets)) * detail_3));
    }
    bool silver_1 = (alloy && (s_2.part == 1.0f)) && (z_3 < 6.51f);
    if (silver_1) {
        metal::float3 _e633 = c_1;
        c_1 = _e633 * metal::mix(metal::mkfloat3(0.893f, 0.957f, 1.08f), metal::mkfloat3(1.047f, 0.98f, 0.919f), _e435);
    }
    float _e635 = chrome;
    float _e637 = sat(metal_2 + _e635);
    float _e640 = c_1.y;
    float _e641 = sat(_e640);
    float satin = silver_1 ? (0.309f - (0.081f * _e641)) : 0.362f;

    float rough_3 = (glass_5 ? 0.143f : (rubber_1 ? 0.812f : (((alloy ? satin : 0.31f) + (0.094f * (_e435 - 0.5f))) + ((0.092f * (_e443 - 0.5f)) * detail_3))));
    metal::float3 _e670 = skyBase(r_15, g, noise_tex, repeat_samp, twilight_map);
    env = metal::mix(metal::mkfloat3(0.032f, 0.081f, 0.103f), _e670, metal::smoothstep(-0.22f, 0.103f, r_15.y));
    metal::float2 _e677 = marine_drift(g);
    metal::float2 drift_1 = _e677 * 0.00038f;
    float _e684 = noise((r_15.xz * 4.12f) - drift_1, noise_tex, repeat_samp);
    float _e693 = noise((r_15.xz * 11.4f) - (drift_1 * 2.76f), noise_tex, repeat_samp);
    float distant_1 = (0.39f * _e684) + (0.14f * _e693);
    float _e703 = sat(r_15.y * 12.0f);
    metal::float3 _e707 = env;
    env = _e707 + metal::mkfloat3((metal::smoothstep(0.21f, 0.464f, distant_1) * _e703) * 0.39f);
    metal::float3 _e723 = env;
    env = _e723 + (metal::mkfloat3(0.43f, 0.482f, 0.53f) * metal::exp(-(metal::abs(r_15.y - 0.044f)) * 18.0f));
    metal::float3 _e727 = c_1;
    metal::float3 f0_1 = metal::mix(metal::mkfloat3(0.044f), _e727, _e637);
    metal::float3 fs = f0_1 + ((metal::mkfloat3(1.0f) - f0_1) * metal::pow(1.0f - _e106, 5.0f));
    float _e743 = sat((n_35.y * 0.57f) + 0.5f);
    float _e744 = sunMask;
    float occluded_1 = (1.0f - _e744) * metal::smoothstep(0.018f, 0.161f, nl_2);
    metal::float3 _e751 = late_fill(g);
    metal::float3 fill_5 = (((_e751 * (0.087f + (0.246f * _e743))) * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * (1.0f - (0.31f * evening))) * (1.0f - (0.29f * occluded_1));
    metal::float3 _e772 = sunColor(g);
    float _e774 = vis;
    metal::float3 key_3 = ((_e772 * nl_2) * _e774) * (1.04f + (1.12f * evening));
    float _e782 = sat(metal::dot(r_15, l_5));
    float _e783 = vis;
    float blocked_2 = 1.0f - _e783;
    metal::float3 _e788 = env;
    metal::float3 _e789 = sunColor(g);
    env = metal::max(metal::mkfloat3(0.0f), _e788 - ((_e789 * blocked_2) * (((0.454f * metal::pow(_e782, 23.0f)) + (0.81f * metal::pow(_e782, 162.0f))) + (1.02f * metal::pow(_e782, 920.0f)))));
    metal::float3 _e817 = env;
    env = _e817 * ((1.0f - (0.38f * occluded_1)) * (1.0f - (0.27f * evening)));
    metal::float3 _e819 = c_1;
    color = (_e819 * (fill_5 + key_3)) * (1.0f - (_e637 * 0.69f));
    metal::float3 _e828 = env;
    metal::float3 _e835 = color;
    color = _e835 + ((_e828 * fs) * (0.94f - (0.36f * rough_3)));
    metal::float3 _e837 = brdf(n_35, v_37, l_5, rough_3, f0_1);
    metal::float3 _e841 = sunColor(g);
    float _e844 = vis;
    metal::float3 _e848 = color;
    color = _e848 + ((((metal::min(_e837, metal::mkfloat3(3.8f)) * _e841) * nl_2) * _e844) * 1.71f);
    if (enamel || alloy) {
        float coat_2 = 0.048f + (0.332f * metal::pow(1.0f - _e106, 3.0f));
        float _e860 = sat(metal::dot(r_15, l_5));
        float clear_4 = metal::pow(_e860, 249.0f);
        metal::float3 _e863 = env;
        metal::float3 _e866 = sunColor(g);
        float _e867 = vis;
        metal::float3 _e874 = color;
        color = _e874 + (coat_2 * ((_e863 * 0.78f) + (((_e866 * _e867) * clear_4) * 4.1f)));
    }
    if (aft && enamel) {
        float fold_4 = metal::abs(x_8 - 0.925f);
        float joint_7 = (z_3 + (0.722f * fold_4)) - (0.278f * metal::smoothstep(0.398f, 0.493f, fold_4));
        float contact_3 = metal::smoothstep(5.85f, 6.34f, joint_7);
        metal::float3 _e896 = color;
        color = _e896 * (1.0f - (0.42f * contact_3));
        float jointMark = 1.0f - metal::smoothstep(0.001f, 0.008f + aa_7.x, metal::abs(joint_7 - 6.177f));
        float hardware = 1.0f - metal::smoothstep(0.005f, 0.015f + aa_7.x, metal::length(metal::mkfloat2(joint_7 - 6.137f, (metal::fract((fold_4 * 8.45f) + 0.28f) * 0.119f) - 0.06f)));
        metal::float3 _e940 = color;
        color = _e940 * (1.0f - ((((0.24f * jointMark) + (0.32f * hardware)) * detail_3) * metal::smoothstep(0.17f, 0.28f, x_8)));
        float _e946 = band(z_3 * 0.938f, 0.0038f, aa_7.y);
        float _e954 = band((x_8 - (0.16f * z_3)) * 1.13f, 0.003f, aa_7.x);
        metal::float3 _e961 = color;
        color = _e961 * (1.0f - ((0.27f * metal::max(_e946, _e954)) * detail_3));
    }
    if (aft && alloy) {
        float grainMask = 1.0f - metal::smoothstep(0.006f, 0.037f, aa_7.x + aa_7.y);
        float _e977 = noise(metal::mkfloat2(x_8 * 81.0f, z_3 * 8.0f), noise_tex, repeat_samp);
        float _e987 = noise(metal::mkfloat2(x_8 * 33.0f, z_3 * 19.0f), noise_tex, repeat_samp);
        float brush_1 = 1.0f + (grainMask * ((0.37f * (_e977 - 0.5f)) + (0.134f * (_e987 - 0.5f))));
        float _e1001 = sat(r_15.y);
        float broad = ((0.16f + (0.37f * _e743)) + (0.23f * _e1001)) + (0.11f * metal::pow(1.0f - _e106, 2.0f));
        float _e1018 = sat(1.0f - metal::abs(r_15.y - 0.15f));
        float bandSky = metal::pow(_e1018, 8.0f);
        float brushedLight = (0.027f + (0.21f * bandSky)) * (0.18f + (0.82f * _e743));
        float seamShade = 1.0f - (0.24f * (1.0f - metal::smoothstep(0.017f, 0.093f, metal::abs(x_8 - 0.925f))));
        float _e1047 = noise(metal::mkfloat2(x_8 * 5.0f, z_3 * 11.0f), noise_tex, repeat_samp);
        float brushedWear = 0.83f + (0.17f * _e1047);
        float soot = 1.0f - (0.31f * metal::smoothstep(6.21f, 7.09f, z_3));
        metal::float3 skyLight = metal::mix(metal::mkfloat3(0.79f, 0.84f, 0.94f), metal::mkfloat3(1.0f, 0.97f, 0.89f), _e743);
        metal::float3 _e1068 = c_1;
        metal::float3 satinMetal = (((_e1068 * brush_1) * soot) * brushedWear) * ((broad * skyLight) + (key_3 * 0.38f));
        metal::float3 _e1080 = color;
        float _e1088 = c_1.y;
        color = satinMetal + (((brushedLight * skyLight) + (metal::min(metal::mkfloat3(0.42f), _e1080) * 0.16f)) * metal::smoothstep(0.03f, 0.19f, _e1088));
        metal::float3 _e1092 = color;
        color = _e1092 * seamShade;
        if (s_2.part == 9.0f) {
            float folded = metal::abs(x_8 - 0.925f);
            float border = metal::abs((z_3 + (0.46f * folded)) - 7.161f);
            float wear_1 = 1.0f - metal::smoothstep(0.01f, 0.13f, border);
            metal::float3 darken = metal::mix(metal::mkfloat3(0.75f, 0.69f, 0.63f), metal::mkfloat3(1.0f), metal::smoothstep(0.08f, 0.28f, border));
            metal::float3 _e1121 = color;
            float _e1127 = sat(nl_2 + 0.18f);
            float _e1132 = c_1.y;
            color = (_e1121 * darken) + metal::mkfloat3(((0.105f * wear_1) * _e1127) * metal::smoothstep(0.052f, 0.14f, _e1132));
        }
        if (s_2.local[1] < 0.0f) {
            metal::float3 _e1141 = color;
            color = _e1141 * 0.49f;
        }
        if ((s_2.part == 14.0f) && (x_8 < 0.23f)) {
            float groove = 1.0f - metal::smoothstep(0.004f, 0.016f + aa_7.x, metal::abs(x_8 - 0.059f));
            metal::float3 _e1164 = color;
            color = _e1164 * (1.0f - ((0.49f * groove) * detail_3));
        }
    }
    if (glass_5) {
        metal::float3 tint_9 = metal::mix(metal::mkfloat3(0.009f, 0.026f, 0.045f), metal::mkfloat3(0.126f, 0.086f, 0.044f), metal::pow(1.0f - _e106, 1.6f));
        metal::float3 _e1179 = env;
        float _e1194 = vis;
        float _e1197 = sat(metal::dot(r_15, l_5));
        color = (tint_9 + (_e1179 * (0.13f + (0.26f * metal::pow(1.0f - _e106, 2.0f))))) + ((metal::mkfloat3(0.95f, 0.56f, 0.22f) * _e1194) * metal::pow(_e1197, 356.0f));
    }
    bool _e1202 = at_night(g);
    if (_e1202) {
        float coat_3 = (0.024f + (0.033f * _e637)) + (0.084f * metal::pow(1.0f - _e106, 3.0f));
        metal::float4 _e1217 = g.origin;
        metal::float3 _e1224 = night_air_reflection(s_2.p + _e1217.xyz, n_35, r_15, metal::min(0.94f, rough_3 + 0.27f), g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float horizonBand = (metal::exp(-(metal::abs(r_15.y - 0.14f)) * 22.0f) * _e637) * _e743;
        float _e1241 = sat(metal::dot(n_35, metal::normalize(metal::mkfloat3(-0.68f, 0.76f, 0.14f))));
        float diffuse_1 = (0.042f + (0.33f * metal::pow(_e743, 4.0f))) + (0.67f * metal::pow(_e1241, 3.0f));
        metal::float3 _e1253 = c_1;
        metal::float3 _e1254 = c_1;
        metal::float3 finish_3 = metal::mix(_e1253, metal::mkfloat3(metal::dot(_e1254, metal::mkfloat3(0.21f, 0.72f, 0.07f))), 0.38f);
        color = (((finish_3 * metal::mkfloat3(0.021f, 0.026f, 0.034f)) * diffuse_1) + ((coat_3 * _e1224) / (metal::mkfloat3(1.0f) + (5.0f * _e1224)))) + (metal::mkfloat3(0.025f, 0.028f, 0.034f) * horizonBand);
        if ((x_8 > 3.8f) && (s_2.occlusion.x < 0.5f)) {
            metal::float3 tip_1 = metal::mkfloat3(x_8 - 7.956f, s_2.local[1] + 0.105f, z_3 - 1.94f);
            metal::float3 nav = (s_2.local[0] > 0.0f) ? metal::mkfloat3(0.002f, 1.0f, 0.19f) : metal::mkfloat3(1.0f, 0.007f, 0.002f);
            metal::float3 strip_1 = metal::mkfloat3(metal::max(0.0f, metal::abs(x_8 - 5.805f) - 1.355f), (s_2.local[1] - 0.08f) + (0.051f * (x_8 - 4.5f)), z_3 - 1.7f);
            metal::float3 _e1347 = color;
            color = _e1347 + (((nav * 0.115f) * metal::exp(-(metal::dot(tip_1, tip_1)) * 5.0f)) + (metal::mkfloat3(0.001f, 0.012f, 0.014f) * metal::exp(-(metal::dot(strip_1, strip_1)) * 12.0f)));
        }
        if ((z_3 > 5.8f) && (x_8 < 2.4f)) {
            metal::float3 hot = metal::mkfloat3(x_8 - 0.925f, s_2.local[1], z_3 - 7.09f);
            float _e1373 = g.power.z;
            metal::float3 _e1375 = color;
            color = _e1375 + ((metal::mkfloat3(0.055f, 0.012f, 0.002f) * metal::exp(-(metal::dot(hot, hot)) * 1.63f)) * _e1373);
        }
        if (metal::abs(s_2.paint.w - 10.0f) < 0.2f) {
            color = s_2.paint.xyz * 0.21f;
        }
        if (metal::abs(s_2.paint.w - 11.0f) < 0.2f) {
            color = s_2.paint.xyz * 2.3f;
        }
        if (metal::abs(s_2.paint.w - 4.0f) < 0.2f) {
            metal::float3 _e1406 = c_1;
            color = 3.7f * _e1406;
        }
    }
    bool _e1409 = at_night(g);
    if ((!(_e1409) && (metal::abs(s_2.paint.w - 4.0f) < 0.2f)) || (metal::abs(s_2.paint.w - 6.0f) < 0.2f)) {
        metal::float3 _e1427 = c_1;
        float _e1432 = g.eye.w;
        metal::float3 _e1444 = color;
        color = _e1444 + (_e1427 * (2.0f + (3.0f * metal::pow(metal::max(0.0f, metal::sin(_e1432 * 6.28f)), 20.0f))));
    }
    if ((s_2.part == 9.0f) && ((s_2.paint.w == 9.0f) || (s_2.paint.w == 12.0f))) {
        float heat = g.power.z;
        metal::float2 local_9 = metal::mkfloat2(x_8 - 0.925f, s_2.local[1]);
        float _e1474 = g.eye.w;

        float bar = metal::abs(local_9.y + (0.019 * metal::sin((local_9.x * 6.0) + (_e1474 * 4.0))));

        float hot_1 = ((1.0 - metal::smoothstep(0.02, 0.26, bar)) * (1.0 - (0.56 * metal::smoothstep(0.32, 0.65, metal::abs(local_9.x)))));
        float _e1528 = g.eye.w;
        float _e1534 = noise((local_9 * metal::mkfloat2(17.0f, 4.0f)) + (_e1528 * metal::mkfloat2(0.7f, 8.0f)), noise_tex, repeat_samp);
        bool inner_2 = s_2.paint.w == 9.0f;
        metal::float3 ramp = metal::mix(metal::mkfloat3(1.0f, 0.05f, 0.008f), metal::mkfloat3(1.0f, 0.42f, 0.081f), hot_1);
        float sideFade = 1.0f - (0.9f * metal::smoothstep(0.49f, 0.706f, metal::abs(local_9.x)));
        float gain = (inner_2 ? (0.036f + ((2.16f * hot_1) * hot_1)) : (0.01f + (0.058f * hot_1))) * (0.56f + (0.65f * _e1534));
        float glint_2 = 1.0f - metal::smoothstep(0.13f, 0.225f, bar);
        metal::float3 _e1577 = c_1;
        metal::float3 reflected_1 = (_e1577 * ((fill_5 + (key_3 * 0.07f)) + metal::mkfloat3(0.09f))) * (inner_2 ? 0.28f : (0.47f + (glint_2 * 0.85f)));
        float ember = metal::smoothstep(0.1f, 0.32f, bar) * (0.69f + (0.31f * _e1534));
        float line_3 = 1.0f - metal::smoothstep(0.19f, 0.46f, metal::abs(local_9.x));
        metal::float3 _e1607 = color;
        bool _e1610 = at_night(g);
        color = (_e1610 ? (_e1607 * 0.14f) : reflected_1) + (((ramp * heat) * gain) * sideFade);
        if (!(inner_2)) {
            float depth_6 = (z_3 + (0.17f * metal::abs(local_9.x))) + (0.032f * (_e1534 - 0.5f));
            float recess = 1.0f - metal::smoothstep(0.49f, 0.73f, metal::abs(local_9.x));
            float rail = 1.0f - metal::smoothstep(0.18f, 0.23f, bar);
            float hotEdge = 1.0f - metal::smoothstep(6.51f, 6.96f, depth_6);
            float _e1648 = sq((depth_6 - 6.65f) * 10.1f);
            float thinCore = metal::exp(-(_e1648)) * recess;
            metal::float3 coreColor = metal::mix(metal::mkfloat3(0.74f, 0.026f, 0.005f), metal::mkfloat3(1.0f, 0.243f, 0.014f), thinCore);
            bool _e1667 = at_night(g);
            metal::float3 _e1677 = color;
            color = _e1677 + ((((heat * coreColor) * ember) * ((hotEdge * 0.33f) + (thinCore * (_e1667 ? 0.62f : 1.63f)))) * (0.76f + (line_3 * 0.5f)));
            metal::float3 _e1690 = color;
            color = _e1690 + (((((heat * rail) * hotEdge) * metal::mkfloat3(0.51f, 0.097f, 0.008f)) * (0.54f + _e1534)) * sideFade);
        }
    }
    float _e1695 = g.aero.x;
    float _e1699 = g.pulse.x;
    float _e1703 = g.pulse.y;
    if (metal::max(_e1695, metal::max(_e1699, _e1703)) > 0.007f) {
        metal::float4 _e1711 = g.eye;
        MistPixel _e1718 = mist_volume(-(v_37), metal::length(_e1711.xyz - s_2.p), s_2.clip.xy, g, noise_tex, repeat_samp);
        metal::float3 _e1719 = color;
        color = metal::mix(_e1719, _e1718.color.xyz, _e1718.color.w);
    }
    bool _e1725 = at_night(g);
    if (!(_e1725) && ((metal::abs(s_2.paint.w - 10.0f) < 0.2f) || (metal::abs(s_2.paint.w - 11.0f) < 0.2f))) {
        metal::discard_fragment();
    }
    float _e1746 = g.seat.w;
    float _e1752 = g.origin.w;


    if (((_e1746 > 0.5) && (_e1752 < 0.5)) && (glass_5 || ((x_8 < 1.12) && (z_3 > -5.73 && z_3 < -1.43)))) {
        metal::discard_fragment();
    }
    metal::float3 _e1787 = color;
    metal::float4 _e1788 = tonemap(_e1787);
    return air_fsOutput { _e1788 };
}


struct canopy_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct canopy_fsOutput {
    metal::float4 member_14;
};
inline canopy_fsOutput canopy_fs(
  canopy_fsInput varyings_14
, metal::float4 clip_10
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_3 = { clip_10, varyings_14.p, varyings_14.n, varyings_14.paint, varyings_14.local, varyings_14.part, varyings_14.occlusion };
    metal::float4 _e3 = g.eye;
    metal::float3 v_38 = metal::normalize(_e3.xyz - s_3.p);
    metal::float3 n_36 = metal::normalize(s_3.n);
    float nv_2 = metal::dot(n_36, v_38);
    if (nv_2 <= 0.0f) {
        metal::discard_fragment();
    }
    float grazing_2 = metal::pow(1.0f - nv_2, 3.0f);
    metal::float3 r_16 = metal::reflect(-(v_38), n_36);
    bool _e19 = at_night(g);
    if (_e19) {
        metal::float4 _e23 = g.origin;
        metal::float3 _e27 = night_air_reflection(s_3.p + _e23.xyz, n_36, r_16, 0.0f, g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        metal::float3 _e28 = skyBase(r_16, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sky_4 = _e28 * metal::smoothstep(-0.09f, 0.2f, r_16.y);
        float _e36 = sat(metal::dot(r_16, MOON));
        float _e39 = moon_strength(g);
        float moon = metal::pow(_e36, 510.0f) * _e39;
        float _e55 = sat(n_36.y);
        metal::float3 sheen_1 = (metal::mkfloat3(0.042f, 0.052f, 0.069f) * metal::exp(-(metal::abs(r_16.y - 0.18f)) * 32.0f)) * _e55;
        metal::float3 coat_4 = ((_e27 + sky_4) + sheen_1) + (metal::mkfloat3(0.54f, 0.74f, 1.0f) * moon);
        float highlight = metal::smoothstep(0.027f, 0.41f, metal::max(coat_4.x, metal::max(coat_4.y, coat_4.z)));
        metal::float4 _e73 = tonemap(coat_4);
        return canopy_fsOutput { metal::mkfloat4(_e73.xyz, (0.37f + (0.42f * grazing_2)) + (0.18f * highlight)) };
    }
    metal::float3 land = metal::mkfloat3(0.042f, 0.086f, 0.101f);
    metal::float3 _e87 = skyBase(r_16, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 sky_5 = metal::mix(land, _e87, metal::smoothstep(-0.12f, 0.09f, r_16.y));
    metal::float4 _e95 = g.sun;
    float _e98 = sat(metal::dot(r_16, _e95.xyz));
    bool _e100 = at_night(g);
    bool _e101 = no_direct_sun(g);
    float light_9 = (_e100 || _e101) ? 0.0f : _e98;
    float haze_6 = (metal::pow(light_9, 37.0f) * 0.076f) + (metal::pow(light_9, 470.0f) * 1.83f);
    bool _e124 = at_night(g);
    metal::float3 coat_5 = metal::mix(metal::mkfloat3(0.011f, 0.041f, 0.065f), metal::mkfloat3(0.21f, 0.108f, 0.045f), grazing_2) * (_e124 ? 0.076f : 1.0f);
    metal::float3 through_1 = metal::refract(-(v_38), n_36, 0.667f);
    metal::float3 _e134 = horizon(g);
    metal::float3 _e135 = skyBase(through_1, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 tint_10 = metal::mkfloat3(0.49f, 0.81f, 0.913f) * metal::mix(_e134, _e135, metal::smoothstep(0.02f, 0.6f, through_1.y));
    float edge_14 = metal::pow(1.0f - nv_2, 5.0f);
    metal::float3 film = metal::mix(metal::mkfloat3(0.79f, 0.963f, 1.08f), metal::mkfloat3(1.09f, 0.886f, 0.715f), metal::smoothstep(0.24f, 0.86f, 1.0f - nv_2));
    metal::float2 _e168 = marine_drift(g);
    float _e172 = fbm(((r_16.xz * 2.8f) + metal::mkfloat2(r_16.y * 4.0f)) - (_e168 * 0.00038f), noise_tex, repeat_samp);
    metal::float3 _e181 = sunColor(g);
    float _e190 = sat(r_16.y * 4.0f);
    metal::float3 polish = (sky_5 * ((0.14f + (0.31f * grazing_2)) + (0.24f * edge_14))) + (_e181 * (haze_6 + ((0.089f * metal::smoothstep(0.42f, 0.78f, _e172)) * _e190)));
    float sheen_2 = ((0.212f + (0.426f * grazing_2)) + (0.284f * edge_14)) + (0.293f * metal::smoothstep(0.82f, 0.999f, light_9));
    metal::float4 _e216 = tonemap((coat_5 + (polish * film)) + ((tint_10 * 0.052f) * (1.0f - edge_14)));
    float _e218 = sat(sheen_2);
    return canopy_fsOutput { metal::mkfloat4(_e216.xyz, _e218) };
}


struct rotor_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct rotor_fsOutput {
    metal::float4 member_15;
};
inline rotor_fsOutput rotor_fs(
  rotor_fsInput varyings_15
, metal::float4 clip_11
, const Globals& g
) {
    const Surface s_4 = { clip_11, varyings_15.p, varyings_15.n, varyings_15.paint, varyings_15.local, varyings_15.part, varyings_15.occlusion };
    metal::float2 corner_2 = metal::sign(metal::mkfloat3(s_4.local).xz);
    metal::float2 q_30 = metal::mkfloat3(s_4.local).xz - (corner_2 * metal::mkfloat2(1.88f, 1.52f));
    float r_17 = metal::length(q_30);
    float _e13 = metal::fwidth(r_17);
    float edge_15 = metal::max(0.006f, _e13);
    float disk = metal::smoothstep(0.08f, 0.12f, r_17) * (1.0f - metal::smoothstep(1.21f - edge_15, 1.21f + edge_15, r_17));
    float _e32 = g.eye.w;
    float phase_5 = (((corner_2.x * corner_2.y) * ((_e32 * 28.0f) + 0.48f)) + (corner_2.x * 0.71f)) + (corner_2.y * 0.32f);
    metal::float2 _e51 = rotate(q_30, -(phase_5) - ((0.12f * r_17) * r_17));
    float blade = metal::abs(_e51.y);
    float width_3 = 0.078f + (0.32f * r_17);
    float sweep_1 = 1.0f - metal::smoothstep(0.06f, width_3, blade);
    float paint_2 = metal::smoothstep(1.09f, 1.115f, r_17) * (1.0f - metal::smoothstep(1.15f, 1.18f, r_17));
    metal::float3 col_3 = metal::mix(metal::mkfloat3(0.018f, 0.024f, 0.031f), metal::mkfloat3(0.87f, 0.34f, 0.027f), paint_2);
    float alpha_5 = disk * ((0.058f + (0.34f * sweep_1)) + (0.11f * (1.0f - metal::smoothstep(0.12f, 0.38f, r_17))));
    float _e97 = g.sun.w;
    bool _e102 = at_night(g);
    metal::float4 _e106 = tonemap(col_3 * (!(_e102) ? (0.52f + (0.45f * _e97)) : 0.04f));
    return rotor_fsOutput { metal::mkfloat4(_e106.xyz, alpha_5) };
}


struct district_vsInput {
    metal::float3 p;
    metal::int4 type_normal;
    float u;
    metal::int2 vw;
    float info;
};
struct district_vsOutput {
    metal::float4 member_16;
};
inline district_vsOutput district_vs(
  district_vsInput varyings_16
, const Globals& g
) {
    const Survey v_4 = { varyings_16.p, varyings_16.type_normal, varyings_16.u, {}, varyings_16.vw, varyings_16.info };
    metal::float4x4 _e3 = g.district;
    metal::float4 _e7 = g.origin;
    return district_vsOutput { _e3 * metal::mkfloat4(v_4.p - _e7.xyz, 1.0f) };
}


struct ridge_vsInput {
    metal::float3 p;
    metal::int4 type_normal;
    float u;
    metal::int2 vw;
    float info;
};
struct ridge_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline ridge_vsOutput ridge_vs(
  ridge_vsInput varyings_17
, const Globals& g
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> ridge_mask
) {
    const Survey input_1 = { varyings_17.p, varyings_17.type_normal, varyings_17.u, {}, varyings_17.vw, varyings_17.info };
    MeshIn _e1 = unpack_survey(input_1);
    metal::float4 _e5 = g.origin;
    metal::float3 p_81 = _e1.p - _e5.xyz;
    float _e16 = g.sun.w;
    float _e20 = periodShade(_e1.p, (_e16 > 0.5f) ? _e1.c.x : _e1.c.y, g, repeat_samp, ridge_mask);
    bool _e22 = no_direct_sun(g);
    metal::float4 painted = metal::mkfloat4(0.0f, 0.0f, 0.0f, _e22 ? 0.0f : _e20);
    metal::float4x4 _e30 = g.vp;
    const auto _tmp = Surface {_e30 * metal::mkfloat4(p_81, 1.0f), p_81, _e1.n, painted, _e1.p, 0.0f, metal::mkfloat2(0.0f)};
    return ridge_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct ridge_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct ridge_fsOutput {
    metal::float4 member_18;
};
inline ridge_fsOutput ridge_fs(
  ridge_fsInput varyings_18
, metal::float4 clip_12
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_5 = { clip_12, varyings_18.p, varyings_18.n, varyings_18.paint, varyings_18.local, varyings_18.part, varyings_18.occlusion };
    metal::float4 _e1 = hills(s_5, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
    return ridge_fsOutput { _e1 };
}


struct mirror_ridge_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct mirror_ridge_fsOutput {
    metal::float4 member_19;
};
inline mirror_ridge_fsOutput mirror_ridge_fs(
  mirror_ridge_fsInput varyings_19
, metal::float4 clip_13
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_6 = { clip_13, varyings_19.p, varyings_19.n, varyings_19.paint, varyings_19.local, varyings_19.part, varyings_19.occlusion };
    if (s_6.local[1] < 0.0f) {
        metal::discard_fragment();
    }
    metal::float4 _e5 = hills(s_6, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
    return mirror_ridge_fsOutput { _e5 };
}


struct settlement_vsInput {
    metal::float3 p;
    metal::int4 type_normal;
    float u;
    metal::int2 vw;
    float info;
};
struct settlement_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline settlement_vsOutput settlement_vs(
  settlement_vsInput varyings_20
, const Globals& g
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Survey input_2 = { varyings_20.p, varyings_20.type_normal, varyings_20.u, {}, varyings_20.vw, varyings_20.info };
    MeshIn _e1 = unpack_survey(input_2);
    Surface _e2 = place(_e1, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    const auto _tmp = _e2;
    return settlement_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct land_vsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 c;
    float part;
};
struct land_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline land_vsOutput land_vs(
  land_vsInput varyings_21
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> ridge_mask
) {
    const MeshIn v_5 = { varyings_21.p, varyings_21.n, varyings_21.c, varyings_21.part };
    metal::float4 _e4 = g.origin;
    metal::float3 p_82 = v_5.p - _e4.xyz;
    metal::float3 _e9 = terrain_irradiance(v_5.p, v_5.n, g, noise_tex, repeat_samp, height_tex);
    float _e12 = grove_occlusion(v_5.c, v_5.p, g, repeat_samp, ridge_mask);
    metal::float4 payload_1 = metal::mkfloat4(_e9, _e12);
    metal::float4x4 _e16 = g.vp;
    const auto _tmp = Surface {_e16 * metal::mkfloat4(p_82, 1.0f), p_82, v_5.n, payload_1, v_5.p, 0.0f, metal::mkfloat2(0.0f)};
    return land_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct mirror_land_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct mirror_land_fsOutput {
    metal::float4 member_22;
};
inline mirror_land_fsOutput mirror_land_fs(
  mirror_land_fsInput varyings_22
, metal::float4 clip_14
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_7 = { clip_14, varyings_22.p, varyings_22.n, varyings_22.paint, varyings_22.local, varyings_22.part, varyings_22.occlusion };
    float _e6 = g.origin.y;
    float _e13 = g.optics.x;
    if (((s_7.p.y + _e6) < 0.0f) || ((_e13 > 0.5f) && (s_7.part >= 91.0f))) {
        metal::discard_fragment();
    }
    metal::float4 _e21 = landscape(s_7, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return mirror_land_fsOutput { _e21 };
}


struct land_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct land_fsOutput {
    metal::float4 member_23;
};
inline land_fsOutput land_fs(
  land_fsInput varyings_23
, metal::float4 clip_15
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_8 = { clip_15, varyings_23.p, varyings_23.n, varyings_23.paint, varyings_23.local, varyings_23.part, varyings_23.occlusion };
    metal::float4 _e1 = landscape(s_8, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return land_fsOutput { _e1 };
}


struct sea_vsInput {
};
struct sea_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline sea_vsOutput sea_vs(
  uint i_3
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    float eclipse = 0.0f;
    metal::float2 uv_31 = (metal::mkfloat2(static_cast<float>(i_3 % 385u), static_cast<float>(i_3 / 385u)) / metal::mkfloat2(192.0f)) - metal::mkfloat2(1.0f);
    float _e15 = grid_axis(uv_31.x);
    float _e17 = grid_axis(uv_31.y);
    metal::float4 _e21 = g.eye;
    metal::float2 xz_8 = metal::mkfloat2(_e15, _e17) + _e21.xz;
    metal::float4 _e26 = g.origin;
    metal::float2 xy_2 = xz_8 + _e26.xz;
    metal::float4 _e31 = g.eye;
    float d_19 = metal::length(xz_8 - _e31.xz);
    metal::float3 _e35 = ocean(xy_2, d_19, g);
    float _e36 = bed(xy_2, height_tex);
    float depth_7 = -(_e36);
    float _e40 = swell_depth(depth_7, g);
    float _e45 = g.origin.y;
    metal::float3 p_83 = metal::mkfloat3(xz_8.x, (_e35.x * _e40) - _e45, xz_8.y);
    metal::float3 norm_1 = metal::mkfloat3(-(_e35.y), 1.0f, -(_e35.z));
    bool _e57 = no_direct_sun(g);
    if (!(_e57)) {
        float _e63 = water_shadow(metal::mkfloat3(xy_2.x, 0.0f, xy_2.y), g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
        eclipse = _e63;
    }
    metal::float4x4 _e66 = g.vp;
    float _e76 = eclipse;
    float _e81 = sun_visibility(metal::mkfloat3(xy_2.x, 0.0f, xy_2.y), g, noise_tex, repeat_samp);
    const auto _tmp = Surface {_e66 * metal::mkfloat4(p_83, 1.0f), p_83, norm_1, metal::mkfloat4(depth_7, 0.0f, 0.0f, 0.0f), metal::mkfloat3(xy_2, _e35.x), 0.0f, metal::mkfloat2(_e76, _e81)};
    return sea_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct sea_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct sea_fsOutput {
    metal::float4 member_25;
};
inline sea_fsOutput sea_fs(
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
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, metal::texture2d<float, metal::access::sample> reflected
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_9 = { clip_16, varyings_25.p, varyings_25.n, varyings_25.paint, varyings_25.local, varyings_25.part, varyings_25.occlusion };
    metal::float2 rough = metal::mkfloat2(0.0f);
    metal::float2 shortwave = metal::mkfloat2(0.0f);
    metal::float3 distant = metal::mkfloat3(0.0f);
    metal::float2 catspaw = metal::mkfloat2(0.0f);
    float depth = {};
    float kelp = 0.0f;
    float sand = 0.0f;
    metal::float3 bottom = {};
    float reef = 0.0f;
    float vis_1 = 0.0f;
    metal::float3 body = {};
    metal::float3 whitecap = {};
    float specular = {};
    metal::float3 mirrorTint = metal::mkfloat3(0.71f, 0.84f, 0.91f);
    metal::float3 c_2 = {};
    metal::float3 reflection = metal::mkfloat3(0.0f);
    float blocked = 0.0f;
    float lace = 0.0f;
    float foam = {};
    float coverage = 0.0f;
    metal::float3 value = {};
    metal::float2 xz_9 = metal::mkfloat3(s_9.local).xy;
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
    metal::float2 drift_2 = metal::mkfloat2(-0.737f, 0.166f) * _e58;
    float _e62 = fbm(xz_9 * 0.023f, noise_tex, repeat_samp);
    metal::float2 w_4 = (xz_9 + drift_2) + (metal::mkfloat2(0.31f, 0.51f) * _e62);
    metal::float2 _e70 = rotate(xz_9, 0.78f);
    metal::float2 u_17 = _e70 - (drift_2 * 0.85f);
    if (dist_17 < 760.0f) {
        metal::float2 _e85 = gradient(w_4 / metal::mkfloat2(410.0f), noise_tex, repeat_samp);
        metal::float2 _e91 = gradient(u_17 / metal::mkfloat2(173.0f), noise_tex, repeat_samp);
        rough = (_e85 * 0.19f) + (_e91 * 0.14f);
    }
    if (dist_17 < 154.0f) {
        metal::float2 _e100 = gradient(w_4 / metal::mkfloat2(62.0f), noise_tex, repeat_samp);
        metal::float2 _e109 = gradient((u_17 + (drift_2 * 0.71f)) / metal::mkfloat2(23.0f), noise_tex, repeat_samp);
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
    metal::float2 _e160 = gradient((xz_9 / metal::mkfloat2(3300.0f)) + (drift_2 * 0.00023f), noise_tex, repeat_samp);
    metal::float2 delta_5 = ((metal::mix(s_9.n.xz, -(_e136.yz), metal::smoothstep(90.0f, 190.0f, dist_17)) * (1.0f - metal::smoothstep(370.0f, 2300.0f, dist_17))) * (1.0f - (0.85f * aerial))) + ((_e160 * metal::smoothstep(150.0f, 1200.0f, dist_17)) * 0.055f);
    metal::float2 _e169 = rotate(xz_9, 0.63f);
    metal::float2 wind_2 = (_e169 * metal::mkfloat2(1.0f, 3.1f)) + drift_2;
    if ((dist_17 > 160.0f) && (dist_17 < 8400.0f)) {
        metal::float2 _e186 = gradient(wind_2 / metal::mkfloat2(2360.0f), noise_tex, repeat_samp);
        metal::float2 _e192 = gradient(wind_2 / metal::mkfloat2(7400.0f), noise_tex, repeat_samp);
        catspaw = (_e186 * 0.044f) + (_e192 * 0.029f);
    }
    float glint_3 = metal::smoothstep(160.0f, 563.0f, dist_17) * (1.0f - metal::smoothstep(2100.0f, 8400.0f, dist_17));
    metal::float2 slopes_1 = (delta_5 + (slope_5 * (0.61f + (0.23f * _e62)))) * (1.0f - (0.83f * metal::smoothstep(55.0f, 690.0f, dist_17)));
    metal::float2 _e220 = rotate(xz_9, 0.42f);
    float _e228 = noise((_e220 * metal::mkfloat2(0.004f, 0.022f)) + (drift_2 * 0.003f), noise_tex, repeat_samp);
    metal::float2 _e229 = catspaw;
    bool _e243 = period_has(PERIOD_STRONG_WAVES, g);
    metal::float2 chop = (slopes_1 + ((glint_3 * _e229) * ((0.37f + (1.47f * _e228)) + (0.45f * _e62)))) * (_e243 ? 1.22f : 1.0f);
    metal::float3 n_37 = metal::normalize(metal::mkfloat3(chop.x, 1.0f, chop.y));
    float _e252 = sat(metal::dot(n_37, v_39));
    metal::float3 r_18 = metal::reflect(-(v_39), n_37);
    metal::float4 _e257 = g.origin;
    metal::float3 _e267 = sky_from(_e257.xyz + s_9.p, metal::mkfloat3(r_18.x, metal::max(0.018f, r_18.y), r_18.z), g, noise_tex, repeat_samp, twilight_map);
    metal::float4 _e270 = g.sun;
    metal::float3 light_10 = _e270.xyz;
    float _e274 = fbm(w_4 * 0.52f, noise_tex, repeat_samp);
    bool _e275 = at_night(g);
    if (_e275) {
        metal::float4 _e280 = g.size;
        metal::float2 uv_32 = metal::clamp((s_9.clip.xy / _e280.xy) + ((chop * 0.065f) * steady), metal::mkfloat2(0.002f), metal::mkfloat2(0.998f));
        float shimmer = (glint_3 * metal::pow(_e228, 4.0f)) * (0.3f + _e62);
        metal::float3 _e298 = moon_water(r_18, _e252, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sea_1 = _e298 + (metal::mkfloat3(0.004f, 0.006f, 0.009f) * shimmer);
        metal::float3 _e306 = fog(sea_1, s_9.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e307 = tonemap(_e306);
        metal::float3 surface_2 = _e307.xyz;
        float _e312 = g.atmosphere.w;
        if (_e312 <= 0.0f) {
            return sea_fsOutput { metal::mkfloat4(surface_2, 1.0f) };
        }
        metal::float4 _e320 = reflected.sample(repeat_samp, uv_32, metal::level(0.0f));
        metal::float3 mirror = _e320.xyz;
        float highlights = metal::smoothstep(0.026f, 0.31f, metal::max(mirror.x, metal::max(mirror.y, mirror.z)));
        float _e333 = g.atmosphere.w;
        float _e347 = water_reflection_visibility(s_9.p, g);
        float f_10 = (_e333 * ((0.088f + (0.22f * metal::pow(1.0f - _e252, 3.0f))) + (0.29f * highlights))) * _e347;
        return sea_fsOutput { metal::mkfloat4(surface_2 + ((mirror * metal::mkfloat3(0.66f, 0.75f, 0.82f)) * f_10), 1.0f) };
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
        float _e396 = noise((xz_9 * 0.088f) + metal::mkfloat2(0.5f * _e62), noise_tex, repeat_samp);
        kelp = _e396;
        metal::float2 _e398 = rotate(xz_9, 0.48f);
        float _e408 = noise((_e398 * metal::mkfloat2(0.45f, 1.6f)) + metal::mkfloat2(0.1f * drift_2.y), noise_tex, repeat_samp);
        sand = _e408;
    }
    float _e419 = kelp;
    float _e420 = sand;
    bottom = metal::mix(metal::mkfloat3(0.014f, 0.114f, 0.105f), metal::mkfloat3(0.105f, 0.368f, 0.34f), metal::smoothstep(0.09f, 0.86f, _e419 + (0.24f * _e420)));
    float _e430 = g.optics.x;
    float _e433 = depth;
    float _e440 = depth;
    if ((((_e430 > 0.5f) && (_e433 < 6.0f)) && (dist_17 < 360.0f)) && (_e440 > 0.05f)) {
        float _e445 = depth;
        metal::float3 floor_1 = metal::mkfloat3(xz_9.x, -(_e445), xz_9.y);
        bool _e451 = no_direct_sun(g);
        if (!(_e451)) {
            float _e453 = detail_sun(floor_1, dist_17, g, nativeScene);
            reef = _e453;
        }
        float _e456 = reef;
        metal::float3 _e458 = bottom;
        bottom = _e458 * metal::mix(0.32f, 1.0f, _e456);
        if (metal::all(metal::abs(xz_9 - metal::mkfloat2(3690.0f, 21584.0f)) < metal::mkfloat2(44.0f, 65.0f))) {
            metal::float3 rayIn = metal::refract(-(v_39), n_37, 0.751f);
            metal::float4 _e475 = g.origin;
            float _e479 = depth;
            Bounce _e487 = reefHit(_e475.xyz + s_9.p, rayIn, (_e479 / metal::max(0.42f, -(rayIn.y))) + 0.24f, g, nativeScene, surfaceColors, _buffer_sizes);
            metal::float3 waterTint = metal::exp(metal::mkfloat3(-0.48f, -0.18f, -0.13f) * _e487.d);
            metal::float3 _e495 = bottom;
            bottom = metal::mix(_e495, _e487.rgb * waterTint, _e487.weight * (1.0f - metal::smoothstep(165.0f, 360.0f, dist_17)));
        }
    }
    float _e510 = noise(xz_9 * 0.003f, noise_tex, repeat_samp);
    float shelf_2 = metal::smoothstep(0.29f, 0.83f, _e510 + (0.17f * (_e62 - 0.5f)));
    metal::float3 basin = metal::mix(metal::mkfloat3(0.004f, 0.035f, 0.048f), metal::mkfloat3(0.011f, 0.062f, 0.066f), shelf_2);
    metal::float3 _e526 = bottom;
    metal::float3 absorb = metal::mix(basin, _e526 * metal::mkfloat3(0.87f, 0.77f, 0.63f), shallows);
    float fres = 0.022f + (0.955f * metal::pow(1.0f - _e252, 4.35f));
    float crest_1 = metal::mix(metal::smoothstep(-0.22f, 0.92f, s_9.local[2]), 0.097f + ((0.336f * swellSq) / (swellSq + 0.4f)), aerial);
    bool _e554 = no_direct_sun(g);
    float _e562 = sat(metal::dot(v_39, -(light_10)));
    metal::float3 scattering = (metal::mkfloat3(0.005f, 0.087f, 0.066f) * crest_1) * (0.38f + (_e554 ? 0.0f : _e562));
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
    body = ((absorb * (0.54f + (0.48f * swellTone))) + (scattering * 0.74f)) * metal::mix(metal::mkfloat3(0.135f, 0.176f, 0.24f), metal::mkfloat3(1.0f), direct_3);
    whitecap = metal::mkfloat3(0.784f, 0.895f, 0.859f) * metal::mix(0.23f, 1.0f, direct_3);
    specular = fres;
    bool _e661 = period_has(PERIOD_LIT_WATER, g);
    if (_e661) {
        metal::float3 deep = metal::mix(metal::mkfloat3(0.016f, 0.011f, 0.031f), metal::mkfloat3(0.037f, 0.021f, 0.045f), shelf_2);
        float _e679 = kelp;
        float _e682 = sand;
        metal::float3 sandGlow = metal::mix(metal::mkfloat3(0.041f, 0.023f, 0.049f), metal::mkfloat3(0.113f, 0.064f, 0.078f), (_e679 * 0.72f) + (_e682 * 0.28f));
        metal::float3 through_2 = metal::mkfloat3(0.047f, 0.016f, 0.025f) * metal::mix(metal::smoothstep(0.26f, 1.95f, s_9.local[2]), 0.093f * swellSq, aerial);
        body = ((metal::mix(deep, sandGlow, shallows) * (0.76f + (0.43f * swellTone))) + through_2) * metal::mix(0.34f, 1.0f, direct_3);
        whitecap = metal::mix(metal::mkfloat3(0.05f, 0.034f, 0.076f), metal::mkfloat3(0.63f, 0.43f, 0.5f), direct_3);
        specular = 0.104f + (0.855f * metal::pow(1.0f - _e252, 3.6f));
        mirrorTint = metal::mkfloat3(0.92f, 0.83f, 0.89f);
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
    metal::float2 warp_1 = metal::mkfloat2(metal::dot(chop, metal::mkfloat2(_e753, _e758)), metal::dot(chop, metal::mkfloat2(_e765, _e770)));
    metal::float2 lookup = metal::clamp((uv_33 + ((warp_1 * metal::mkfloat2(0.079f, 0.134f)) * steady)) + metal::mkfloat2(0.0f, (s_9.local[2] * 0.009f) * (1.0f - aerial)), metal::mkfloat2(0.002f), metal::mkfloat2(0.998f));
    float _e799 = sat(metal::dot(r_18, light_10));
    float shine = _e554 ? 0.0f : _e799;
    float _e807 = g.atmosphere.w;
    if (_e807 > 0.0f) {
        metal::float4 mirror_1 = reflected.sample(repeat_samp, lookup, metal::level(0.0f));
        metal::float2 smudge = metal::mkfloat2(0.0005f, 0.0018f + (0.0017f * _e62));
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
        metal::float3 rayRT = metal::reflect(-(v_39), metal::normalize(metal::mkfloat3(slopeRT.x, 1.0f, slopeRT.y)));
        metal::float4 _e1067 = g.origin;
        Bounce _e1079 = scene_ray((_e1067.xyz + s_9.p) + metal::mkfloat3(0.0f, 0.035f, 0.0f), rayRT, dist_17 * 0.001f, dist_17, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        coverage = _e1079.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_17));
        float _e1093 = sat(metal::dot(v_39, metal::normalize(metal::mkfloat3(slopeRT.x, 1.0f, slopeRT.y))));
        float spec_2 = 0.042f + (0.91f * metal::pow(1.0f - _e1093, 3.8f));
        metal::float3 _e1102 = body;
        metal::float3 _e1109 = mirrorTint;
        bool _e1111 = period_has(PERIOD_LIT_WATER, g);
        float _e1114 = specular;
        bool _e1116 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 bounce_1 = metal::mix(_e1102, (_e1079.rgb * exposure_5) * (_e1111 ? _e1109 : metal::mkfloat3(0.77f, 0.88f, 0.94f)), _e1116 ? _e1114 : spec_2);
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
    return sea_fsOutput { metal::mkfloat4(metal::mix(_e1235, (_e1236 * _e1237) * metal::sqrt(exposure_5), factor), 1.0f) };
}


struct traffic_vsInput {
    metal::float3 xyz;
    metal::float3 normal;
    metal::float4 coat;
    metal::float3 center;
    metal::float4 q_1;
    metal::float3 tint;
};
struct traffic_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline traffic_vsOutput traffic_vs(
  traffic_vsInput varyings_26
, const Globals& g
) {
    const auto xyz = varyings_26.xyz;
    const auto normal = varyings_26.normal;
    const auto coat = varyings_26.coat;
    const auto center = varyings_26.center;
    const auto q_1 = varyings_26.q_1;
    const auto tint = varyings_26.tint;
    metal::float4 _e8 = g.origin;
    metal::float3 anchor = center - _e8.xyz;
    metal::float4 _e15 = g.eye;
    float scale_4 = 1.0f - metal::smoothstep(1100.0f, 1350.0f, metal::distance(anchor, _e15.xyz));
    metal::float3 _e21 = car_rot(q_1, xyz);
    metal::float3 p_84 = anchor + (_e21 * scale_4);
    metal::float3 paint_3 = (coat.w > 0.5f) ? coat.xyz : (coat.xyz * tint);
    metal::float4x4 _e33 = g.vp;
    metal::float3 _e37 = car_rot(q_1, normal);
    const auto _tmp = Surface {_e33 * metal::mkfloat4(p_84, 1.0f), p_84, _e37, metal::mkfloat4(paint_3, coat.w), xyz, 0.0f, metal::mkfloat2(0.0f)};
    return traffic_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct traffic_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct traffic_fsOutput {
    metal::float4 member_27;
};
inline traffic_fsOutput traffic_fs(
  traffic_fsInput varyings_27
, metal::float4 clip_17
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_10 = { clip_17, varyings_27.p, varyings_27.n, varyings_27.paint, varyings_27.local, varyings_27.part, varyings_27.occlusion };
    float direct = 0.0f;
    metal::float3 c_3 = {};
    metal::float3 n_38 = metal::normalize(s_10.n);
    bool _e5 = no_direct_sun(g);
    if (!(_e5)) {
        float _e8 = flight_sun(s_10.p, g, shadow_tex, shadow_sampler);
        metal::float4 _e11 = g.origin;
        metal::float4 _e18 = g.eye;
        float _e22 = crown_sun(_e11.xyz + s_10.p, metal::length(s_10.p - _e18.xyz), g, shadow_sampler, leafDepth);
        direct = _e8 * _e22;
        float _e27 = g.optics.x;
        if (_e27 > 0.5f) {
            metal::float4 _e32 = g.origin;
            metal::float4 _e39 = g.eye;
            float _e43 = town_sun(_e32.xyz + s_10.p, metal::length(s_10.p - _e39.xyz), g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e44 = direct;
            direct = _e44 * _e43;
        } else {
            float _e47 = district_shadow(s_10.p, g, shadow_sampler, district_depth);
            float _e48 = direct;
            direct = _e48 * _e47;
        }
    }
    metal::float4 _e52 = g.sun;
    float _e55 = sat(metal::dot(n_38, _e52.xyz));
    float _e56 = direct;
    float sun_11 = _e55 * _e56;
    float kind = s_10.paint.w;
    metal::float4 _e63 = g.eye;
    metal::float3 view_4 = metal::normalize(s_10.p - _e63.xyz);
    metal::float3 ray_16 = metal::reflect(view_4, n_38);
    metal::float3 _e79 = sunColor(g);
    c_3 = s_10.paint.xyz * ((metal::mkfloat3(0.34f, 0.39f, 0.45f) + metal::mkfloat3(0.14f * n_38.y)) + ((_e79 * 0.86f) * sun_11));
    if ((kind < 0.5f) || (metal::abs(kind - 2.0f) < 0.5f)) {
        float gloss_2 = (kind > 1.0f) ? 0.29f : 0.052f;
        float _e112 = sat(0.45f + (0.72f * ray_16.y));
        metal::float3 _e115 = c_3;
        c_3 = _e115 + (metal::mix(metal::mkfloat3(0.12f, 0.16f, 0.21f), metal::mkfloat3(0.51f, 0.69f, 0.89f), _e112) * gloss_2);
        metal::float3 _e117 = sunColor(g);
        float _e118 = direct;
        metal::float4 _e124 = g.sun;
        float _e127 = sat(metal::dot(ray_16, _e124.xyz));
        metal::float3 _e131 = c_3;
        c_3 = _e131 + (((_e117 * _e118) * 0.67f) * metal::pow(_e127, 48.0f));
    }
    bool _e133 = at_night(g);
    if (_e133) {
        metal::float4 _e143 = g.origin;
        metal::float3 _e146 = street_lux(s_10.p + _e143.xyz, n_38, blocks, _buffer_sizes);
        c_3 = s_10.paint.xyz * (metal::mkfloat3(0.003f, 0.005f, 0.009f) + _e146);
        if (kind > 2.5f) {
            c_3 = (s_10.local[2] > 0.0f) ? metal::mkfloat3(3.6f, 3.15f, 2.28f) : metal::mkfloat3(3.8f, 0.013f, 0.003f);
        }
    } else {
        if (kind > 2.5f) {
            float _e173 = g.sun.w;
            metal::float3 _e176 = c_3;
            c_3 = _e176 + (s_10.paint.xyz * metal::mix(2.4f, 0.37f, _e173));
        }
    }
    metal::float3 _e178 = c_3;
    metal::float3 _e180 = fog(_e178, s_10.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e181 = tonemap(_e180);
    return traffic_fsOutput { _e181 };
}


struct headlights_vsInput {
    metal::float3 center_1;
    metal::float4 q_2;
    metal::float3 tint_1;
    float nose;
};
struct headlights_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline headlights_vsOutput headlights_vs(
  headlights_vsInput varyings_28
, uint vid
, const Globals& g
) {
    const auto center_1 = varyings_28.center_1;
    const auto q_2 = varyings_28.q_2;
    const auto tint_1 = varyings_28.tint_1;
    const auto nose = varyings_28.nose;
    metal::float3 local = {};
    type_17 corner_3 = type_17 {metal::mkfloat2(-1.0f, 0.0f), metal::mkfloat2(1.0f, 0.0f), metal::mkfloat2(1.0f, 1.0f), metal::mkfloat2(-1.0f, 0.0f), metal::mkfloat2(1.0f, 1.0f), metal::mkfloat2(-1.0f, 1.0f)};
    uint i_22 = vid / 6u;
    metal::float2 uv_34 = corner_3.inner[vid % 6u];
    metal::float4 _e31 = g.origin;
    metal::float3 anchor_1 = center_1 - _e31.xyz;
    metal::float4 _e36 = g.eye;
    float dist_18 = metal::distance(anchor_1, _e36.xyz);
    bool front_2 = i_22 < 3u;
    float side_11 = ((i_22 % 2u) == 0u) ? 1.0f : -1.0f;
    float sign_z = front_2 ? 1.0f : -1.0f;
    float scale_5 = 1.0f - metal::smoothstep(1100.0f, 1350.0f, dist_18);
    float width_4 = (nose > 2.64f) ? 0.94f : 0.73f;
    float height_3 = (nose > 2.64f) ? 0.9f : 0.65f;
    float radius_6 = metal::clamp(0.32f + (dist_18 * 0.0016f), 0.32f, 0.66f);
    local = metal::mkfloat3((side_11 * width_4) + (corner_3.inner[vid % 6u].x * radius_6), height_3 + (((corner_3.inner[vid % 6u].y - 0.5f) * radius_6) * 1.58f), sign_z * (nose + 0.055f));
    if (i_22 == 0u) {
        local = metal::mkfloat3((1.25f + (corner_3.inner[vid % 6u].y * 2.6f)) * corner_3.inner[vid % 6u].x, 0.11f, nose + (corner_3.inner[vid % 6u].y * 16.0f));
    }
    metal::float3 _e104 = local;
    metal::float3 _e105 = car_rot(q_2, _e104);
    metal::float3 p_85 = anchor_1 + (_e105 * scale_5);
    metal::float3 _e111 = car_rot(q_2, metal::mkfloat3(0.0f, 0.0f, sign_z));
    metal::float4 _e114 = g.eye;
    float facing_2 = metal::dot(_e111, metal::normalize(_e114.xyz - anchor_1));
    metal::float3 glow_2 = front_2 ? metal::mkfloat3(1.0f, 0.928f, 0.767f) : metal::mkfloat3(1.0f, 0.025f, 0.008f);
    metal::float4x4 _e130 = g.vp;
    const auto _tmp = Surface {_e130 * metal::mkfloat4(p_85, 1.0f), p_85, metal::mkfloat3(0.0f, 1.0f, 0.0f), metal::mkfloat4(glow_2, scale_5), metal::mkfloat3(uv_34, facing_2), static_cast<float>(i_22), metal::mkfloat2(dist_18, width_4)};
    return headlights_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct headlights_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct headlights_fsOutput {
    metal::float4 member_29;
};
inline headlights_fsOutput headlights_fs(
  headlights_fsInput varyings_29
, metal::float4 clip_18
) {
    const Surface s_11 = { clip_18, varyings_29.p, varyings_29.n, varyings_29.paint, varyings_29.local, varyings_29.part, varyings_29.occlusion };
    float a_1 = 0.0f;
    metal::float2 uv_35 = metal::mkfloat3(s_11.local).xy;
    if (s_11.part < 0.5f) {
        float spread_1 = 0.34f + (1.56f * uv_35.y);
        float x_9 = (1.25f + (uv_35.y * 2.6f)) * metal::abs(uv_35.x);
        float _e25 = sq((x_9 - s_11.occlusion.y) / spread_1);
        float lobes = metal::exp(-(_e25));
        a_1 = ((0.52f * lobes) * (1.0f - metal::smoothstep(0.02f, 1.0f, uv_35.y))) * metal::smoothstep(0.0f, 0.08f, uv_35.y);
        float _e49 = a_1;
        a_1 = _e49 * (1.0f - metal::smoothstep(500.0f, 950.0f, s_11.occlusion.x));
    } else {
        float d_20 = metal::length(metal::mkfloat2(uv_35.x, (uv_35.y * 2.0f) - 1.0f));
        a_1 = (1.0f - metal::smoothstep(0.41f, 1.0f, d_20)) * metal::smoothstep(-0.02f, 0.24f, s_11.local[2]);
    }
    float _e72 = a_1;
    float _e73 = sat(_e72);
    return headlights_fsOutput { metal::mkfloat4(s_11.paint.xyz, _e73 * s_11.paint.w) };
}


struct spray_vsInput {
    metal::float4 anchor;
    metal::float4 track;
    metal::float4 flow;
};
struct spray_vsOutput {
    metal::float4 pos;
    metal::float2 uv;
    metal::float4 tint;
    metal::float2 brush;
};
inline spray_vsOutput spray_vs(
  spray_vsInput varyings_30
, uint vid_1
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
) {
    const TrailIn v_6 = { varyings_30.anchor, varyings_30.track, varyings_30.flow };
    float height = {};
    float side = {};
    float alpha = {};
    metal::float2 dim = {};
    float spin = {};
    float detail = 1.0f;
    if (v_6.anchor.w < 0.0f) {
        Particle _e6 = shore_spray(v_6, vid_1, g, noise_tex, repeat_samp);
        const auto _tmp = _e6;
        return spray_vsOutput { _tmp.pos, _tmp.uv, _tmp.tint, _tmp.brush };
    }
    uint id_7 = vid_1 / 6u;
    float sign_x_1 = ((id_7 % 2u) == 1u) ? 1.0f : -1.0f;
    float k_16 = (sign_x_1 > 0.0f) ? v_6.flow.y : v_6.flow.x;
    uint j_5 = id_7 / 2u;
    float seed_4 = static_cast<float>(((static_cast<uint>(v_6.anchor.w) * 73u) + (id_7 * 179u)) % 1021u);
    float _e36 = hash(seed_4);
    float _e39 = hash(seed_4 + 1.3f);
    float _e42 = hash(seed_4 + 3.7f);
    float _e45 = hash(seed_4 + 7.0f);
    float _e50 = g.eye.w;
    float time = metal::max(0.0f, _e50 - v_6.track.w);
    metal::float2 u_18 = metal::mkfloat2(-(v_6.track.y), v_6.track.x);
    float _e63 = sat(k_16 * 1.38f);
    float power_2 = metal::sqrt(_e63);
    float fade_4 = metal::smoothstep(0.0f, 0.026f, time);
    float speed_1 = metal::clamp(v_6.track.z / 250.0f, 0.55f, 1.47f);
    float age = time * (0.91f + (0.21f * _e36));
    float phase_7 = v_6.anchor.w;
    float burst = (0.84f + (0.32f * metal::sin((phase_7 * 0.373f) + (sign_x_1 * 2.4f)))) + (0.22f * metal::cos((phase_7 * 0.807f) - (sign_x_1 * 0.5f)));
    float radius_7 = ((1.46f + (2.6f * burst)) + (0.89f * metal::sin(phase_7 * 2.81f))) + ((((4.0f + (39.0f * power_2)) * speed_1) * age) / (1.0f + (age * 1.56f)));
    float peak = ((metal::pow(age, 0.78f) * metal::exp(-(age) * 3.94f)) * power_2) * burst;
    height = (peak * (16.0f + (13.0f * _e36))) * v_6.flow.w;
    side = ((radius_7 * (0.67f + (0.56f * _e42))) + (0.9f * _e39)) + ((metal::sin((11.0f * age) + (2.7f * _e42)) * peak) * 10.0f);
    alpha = (fade_4 * k_16) * 1.26f;
    dim = metal::mkfloat2(1.0f + (age * 2.5f));
    spin = _e36 * 3.0f;
    if (j_5 < 8u) {
        float curve_1 = (0.12f + (1.72f * _e42)) + (age * 2.64f);
        side = (radius_7 + (0.85f * _e39)) + ((peak * 16.0f) * metal::sin(curve_1));
        height = (((peak * 24.0f) * (1.0f - metal::cos(curve_1))) * v_6.flow.w) + 0.15f;
        dim = metal::mkfloat2(0.97f + (age * 2.75f), 0.67f + (age * 3.72f));
        float _e219 = alpha;
        alpha = _e219 * (0.58f * (1.0f - metal::smoothstep(0.08f, 0.46f, age)));
        spin = sign_x_1 * (0.8f - curve_1);
    } else {
        if (j_5 < 29u) {
            float t_12 = age * (0.8f + (0.42f * _e42));
            side = ((1.6f + (burst * 2.28f)) + (_e42 * 2.11f)) + (((t_12 * (12.0f + (53.0f * _e39))) * power_2) / (1.0f + (t_12 * 1.04f)));
            height = ((((t_12 * (6.0f + (_e36 * 42.0f))) * power_2) * v_6.flow.w) - ((8.5f * t_12) * t_12)) / (1.0f + (t_12 * 2.2f));
            float _e274 = sat(t_12);
            dim = metal::mkfloat2(0.017f + (0.067f * _e45), 0.031f + ((0.22f * _e45) * (1.0f - _e274)));
            spin = -(sign_x_1) * (0.42f + (1.31f * _e39));
            float _e294 = alpha;
            alpha = _e294 * (1.91f * (1.0f - metal::smoothstep(0.22f, 0.95f, age)));
            detail = 0.0f;
        } else {
            float _e297 = height;
            float _e311 = g.climate.x;
            height = ((0.31f + (_e297 * 0.83f)) + ((4.41f * _e39) * age)) + (metal::pow(age, 1.32f) * (0.44f + (0.55f * _e311)));
            float _e323 = side;
            side = _e323 + (age * ((4.0f * _e45) - 2.0f));
            dim = metal::mkfloat2(1.23f + (age * 4.85f), 1.2f + (age * 3.0f));
            float _e346 = alpha;
            alpha = _e346 * ((0.21f * (1.0f - metal::smoothstep(0.065f, 2.35f, age))) * metal::exp(-(age) * 1.74f));
        }
    }
    float _e361 = side;
    metal::float2 drift_3 = (v_6.track.xy * (((_e42 * 5.6f) - 2.8f) + (age * (7.0f + (5.0f * _e45))))) + (u_18 * ((_e361 * sign_x_1) + ((v_6.flow.z * age) * 8.0f)));
    float sail = (j_5 >= 29u) ? 0.88f : 0.14f;
    float _e384 = g.climate.x;
    metal::float2 breeze = (((metal::mkfloat2(1.0f, -0.47f) * age) * age) * (0.84f + (2.4f * _e384))) * sail;
    metal::float2 local_10 = drift_3 + breeze;
    float _e395 = height;
    metal::float3 p_86 = v_6.anchor.xyz + metal::mkfloat3(local_10.x, _e395 + ((_e36 - 0.5f) * 0.63f), local_10.y);
    float _e404 = alpha;
    float _e407 = height;
    if (((_e404 < 0.001f) || (_e407 < -0.3f)) || (age > 2.44f)) {
        alpha = 0.0f;
        dim = metal::mkfloat2(0.0f);
    }
    metal::float2 _e419 = corner(vid_1 % 6u);
    metal::float2 _e420 = dim;
    float _e421 = spin;
    float _e430 = height;
    float _e433 = sat(_e430 * 0.15f);
    bool _e437 = at_night(g);
    float _e440 = alpha;
    float _e442 = detail;
    Particle _e446 = billboard(p_86, _e419, _e420, _e421, metal::mkfloat4(metal::mix(metal::mkfloat3(0.633f, 0.77f, 0.89f), metal::mkfloat3(0.99f, 0.933f, 0.806f), _e433) * (_e437 ? 0.073f : 1.0f), _e440), metal::mkfloat2(_e442, _e42 * 27.0f), g);
    const auto _tmp = _e446;
    return spray_vsOutput { _tmp.pos, _tmp.uv, _tmp.tint, _tmp.brush };
}


struct plume_vsInput {
};
struct plume_vsOutput {
    metal::float4 clip;
    metal::float3 q;
    metal::float3 eye;
    float side;
};
inline plume_vsOutput plume_vs(
  uint vid_2
, const Globals& g
) {
    metal::float3 q_3 = {};
    metal::float4 clip = {};
    float side_12 = (vid_2 >= 36u) ? 1.0f : -1.0f;
    uint face_1 = (vid_2 / 6u) % 6u;
    uint axis_4 = face_1 / 2u;
    float sign_dir = ((face_1 % 2u) == 1u) ? 1.0f : -1.0f;
    metal::float3 _e19 = flame_extent(g);
    metal::float3 center_10 = metal::mkfloat3(0.0f, 0.0f, _e19.z);
    metal::float3 _e29 = arcJetTurn(metal::mkfloat3(1.0f, 0.0f, 0.0f), side_12, 1.0f, g);
    metal::float3 _e35 = arcJetTurn(metal::mkfloat3(0.0f, 1.0f, 0.0f), side_12, 1.0f, g);
    metal::float3 _e41 = arcJetTurn(metal::mkfloat3(0.0f, 0.0f, 1.0f), side_12, 1.0f, g);
    metal::float3x3 basis_2 = metal::mkfloat3x3(_e29, _e35, _e41);
    metal::float3 _e43 = arcSocket(side_12);

    metal::float3 pin_2 = _e43 + (basis_2 * metal::mkfloat3(0.0, 0.0, 0.6));
    metal::float4x4 _e61 = g.body;
    metal::float4 _e65 = g.eye;
    metal::float3 eye_12 = metal::transpose(basis_2) * ((metal::transpose(_e61) * metal::mkfloat4(_e65.xyz, 0.0f)).xyz - pin_2);
    metal::float2 _e75 = corner(vid_2 % 6u);
    q_3 = center_10;
    float _e80 = q_3[axis_4];
    q_3[axis_4] = _e80 + (sign_dir * _e19[axis_4]);
    float _e94 = q_3[(axis_4 + 1u) % 3u];
    q_3[(axis_4 + 1u) % 3u] = _e94 + (_e75.x * _e19[(axis_4 + 1u) % 3u]);
    float _e108 = q_3[(axis_4 + 2u) % 3u];
    q_3[(axis_4 + 2u) % 3u] = _e108 + (_e75.y * _e19[(axis_4 + 2u) % 3u]);
    metal::float4x4 _e112 = g.body;
    metal::float3 _e113 = q_3;
    metal::float4 world_2 = _e112 * metal::mkfloat4(pin_2 + (basis_2 * _e113), 1.0f);
    metal::float4x4 _e121 = g.vp;
    clip = _e121 * metal::mkfloat4(world_2.xyz, 1.0f);
    if (((eye_12[axis_4] - center_10[axis_4]) * sign_dir) <= _e19[axis_4]) {
        clip = metal::mkfloat4(0.0f, 0.0f, -1.0f, 1.0f);
    }
    metal::float4 _e138 = clip;
    metal::float3 _e139 = q_3;
    const auto _tmp = Flame {_e138, _e139, eye_12, side_12};
    return plume_vsOutput { _tmp.clip, _tmp.q, _tmp.eye, _tmp.side };
}


struct plume_fsInput {
    metal::float3 q;
    metal::float3 eye;
    float side;
};
struct plume_fsOutput {
    metal::float4 member_32;
};
inline plume_fsOutput plume_fs(
  plume_fsInput varyings_32
, metal::float4 clip_19
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
) {
    const Flame f_1 = { clip_19, varyings_32.q, varyings_32.eye, varyings_32.side };
    metal::float3 color_1 = metal::mkfloat3(0.0f);
    int i_4 = 0;
    metal::float3 v_40 = metal::normalize(f_1.q - f_1.eye);
    metal::float3 _e5 = flame_extent(g);
    metal::float3 end_5 = (_e5 * metal::sign(v_40)) + metal::mkfloat3(0.0f, 0.0f, _e5.z);
    metal::float3 far_4 = metal::select(metal::mkfloat3(10000.0f), (end_5 - f_1.q) / metal::select(metal::mkfloat3(1.0f), v_40, metal::abs(v_40) > metal::mkfloat3(0.00001f)), metal::abs(v_40) > metal::mkfloat3(0.00001f));
    float segment = metal::max(0.0f, metal::min(far_4.x, metal::min(far_4.y, far_4.z)));
    int samples = static_cast<int>(metal::clamp(metal::ceil(segment * 4.0f), 9.0f, 24.0f));
    float dt_1 = segment / static_cast<float>(samples);
    float b_12 = g.power.z;
    float time_1 = g.eye.w;
    float phase_8 = (f_1.side * 2.41f) + (time_1 * 8.1f);
    bool loop_init_15 = true;
    while(true) {
        if (!loop_init_15) {
            int _e264 = i_4;
            i_4 = _e264 + 1;
        }
        loop_init_15 = false;
        int _e65 = i_4;
        if (_e65 < samples) {
        } else {
            break;
        }
        {
            int _e68 = i_4;
            metal::float3 p_87 = f_1.q + ((v_40 * (static_cast<float>(_e68) + 0.5f)) * dt_1);
            float u_19 = p_87.z / (2.0f * _e5.z);
            float phase_z = (p_87.z * 4.3f) - phase_8;
            metal::float2 bend_3 = ((metal::mkfloat2(metal::sin(phase_z * 0.53f), metal::cos(phase_z * 0.77f)) * u_19) * u_19) * 0.115f;
            float baseRadius_1 = metal::length(p_87.xy);
            if (baseRadius_1 > 0.99f) {
                continue;
            }
            float _e114 = noise3_(metal::mkfloat3(p_87.xy * 6.4f, (p_87.z * 1.96f) - (time_1 * 8.0f)) + metal::mkfloat3(f_1.side * 6.0f), noise_tex, repeat_samp);

            metal::float2 rad = (p_87.xy + bend_3) / (metal::mkfloat2(0.65 - (0.225 * u_19), 0.197 + (0.2 * u_19)));

            float r_19 = metal::mix(metal::max(metal::abs(rad.x), metal::abs(rad.y)), metal::length(rad), metal::smoothstep(0.0, 0.48, u_19));
            float pulse_1 = 0.72f + (0.28f * metal::cos(((p_87.z * 5.1f) + (0.22f * metal::sin(phase_8))) + ((p_87.z * p_87.z) * 0.32f)));
            float d_21 = r_19 + ((0.11f + (0.43f * u_19)) * (_e114 - 0.5f));
            float core_1 = 1.0f - metal::smoothstep(0.07f, 0.72f * pulse_1, d_21);
            float fringe_1 = 1.0f - metal::smoothstep(0.53f, 1.18f, d_21);
            float _e208 = noise(metal::mkfloat2((p_87.x * 14.0f) + (p_87.z * 0.21f), (p_87.y * 16.0f) + (phase_8 * 0.41f)), noise_tex, repeat_samp);
            float decay = ((1.0f - metal::smoothstep(0.04f, 1.0f, u_19)) * (0.39f + (0.91f * _e114))) * (0.59f + (0.82f * _e208));
            metal::float3 fire = metal::mix(metal::mkfloat3(1.0f, 0.182f, 0.026f), metal::mkfloat3(0.59f, 0.18f, 0.27f), metal::smoothstep(0.09f, 0.72f, u_19));
            float glints = 1.0f - metal::smoothstep(0.032f, 0.24f, metal::abs(d_21 - (0.71f * pulse_1)));
            metal::float3 light_11 = (fire * ((fringe_1 * 0.19f) + ((0.24f * glints) * pulse_1))) + ((metal::mkfloat3(1.0f, 0.72f, 0.43f) * core_1) * pulse_1);
            metal::float3 _e261 = color_1;
            color_1 = _e261 + ((light_11 * decay) * dt_1);
        }
        LOOP_IS_BOUNDED
    }
    bool _e268 = at_night(g);
    float scale_6 = _e268 ? 1.22f : 0.262f;
    metal::float3 _e270 = color_1;
    return plume_fsOutput { metal::mkfloat4(metal::mkfloat3(1.0f) - metal::exp((-(_e270) * b_12) * scale_6), 0.0f) };
}


struct spray_fsInput {
    metal::float2 uv;
    metal::float4 tint;
    metal::float2 brush;
};
struct spray_fsOutput {
    metal::float4 member_33;
};
inline spray_fsOutput spray_fs(
  spray_fsInput varyings_33
, metal::float4 pos_8
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
) {
    const Particle v_7 = { pos_8, varyings_33.uv, {}, varyings_33.tint, varyings_33.brush };
    float density = {};
    float r_20 = metal::dot(v_7.uv, v_7.uv);
    if (r_20 >= 1.0f) {
        metal::discard_fragment();
    }
    density = (1.0f - r_20) * (1.0f - r_20);
    if (v_7.brush.x > 0.5f) {
        float _e25 = fbm((v_7.uv * 4.0f) + metal::mkfloat2(v_7.brush.y), noise_tex, repeat_samp);
        float _e27 = density;
        density = _e27 * metal::smoothstep(0.29f, 0.78f, _e25);
    }
    float _e33 = density;
    float _e35 = sat(v_7.tint.w * _e33);
    return spray_fsOutput { metal::mkfloat4(v_7.tint.xyz, _e35) };
}


struct crest_vsInput {
    metal::float4 anchor;
    metal::float4 track;
    metal::float4 flow;
    metal::float4 next_anchor;
    metal::float4 next_track;
    metal::float4 next_flow;
};
struct crest_vsOutput {
    metal::float4 pos;
    metal::float3 st;
    metal::float2 amp;
};
inline crest_vsOutput crest_vs(
  crest_vsInput varyings_34
, uint vid_3
, const Globals& g
) {
    const TrailIn prev = { varyings_34.anchor, varyings_34.track, varyings_34.flow };
    const auto next_anchor = varyings_34.next_anchor;
    const auto next_track = varyings_34.next_track;
    const auto next_flow = varyings_34.next_flow;
    metal::float2 _e7 = corner(vid_3 % 6u);
    metal::float2 uv_36 = (_e7 * 0.5f) + metal::mkfloat2(0.5f);
    if ((next_anchor.w - prev.anchor.w) != 1.0f) {
        const auto _tmp = Crest {metal::mkfloat4(0.0f, 0.0f, -1.0f, 1.0f), metal::mkfloat3(0.0f), metal::mkfloat2(0.0f)};
        return crest_vsOutput { _tmp.pos, _tmp.st, _tmp.amp };
    }
    TrailIn v_41 = TrailIn {(uv_36.y > 0.5f) ? next_anchor : prev.anchor, (uv_36.y > 0.5f) ? next_track : prev.track, (uv_36.y > 0.5f) ? next_flow : prev.flow};
    float sign_x_2 = (vid_3 >= 72u) ? 1.0f : -1.0f;
    float force = (sign_x_2 > 0.0f) ? v_41.flow.y : v_41.flow.x;
    float t_13 = (static_cast<float>((vid_3 / 6u) % 12u) + uv_36.x) / 12.0f;
    float _e69 = g.eye.w;
    float age_1 = _e69 - v_41.track.w;
    float ph = v_41.anchor.w;
    float pulse_2 = (0.88f + (0.189f * metal::sin((ph * 0.62f) + (sign_x_2 * 1.4f)))) + (0.096f * metal::cos((ph * 1.7f) + sign_x_2));
    float _e94 = sat(force * 1.35f);
    float K = metal::sqrt(_e94) * pulse_2;
    float lift_1 = (metal::smoothstep(0.0f, 0.106f, age_1) * (1.0f - metal::smoothstep(0.21f, 0.63f, age_1))) * K;
    float curve_2 = (t_13 * 2.47f) + (age_1 * 1.5f);
    float r_21 = ((3.4f + ((age_1 * 30.0f) * K)) + (metal::sin(ph * 0.41f) * 0.47f)) + (lift_1 * ((2.08f * metal::sin(curve_2 * 1.65f)) + (1.62f * t_13)));
    metal::float2 right_5 = metal::mkfloat2(-(v_41.track.y), v_41.track.x);
    metal::float2 xz_10 = v_41.anchor.xz + (right_5 * ((sign_x_2 * r_21) + ((v_41.flow.z * age_1) * 9.0f)));
    metal::float4 _e152 = g.origin;
    metal::float3 _e156 = ocean(xz_10 + _e152.xz, 0.0f, g);
    float level_2 = _e156.x;
    float y_11 = (level_2 - 0.3f) + (((lift_1 * 2.28f) * (1.0f - metal::cos(curve_2))) * v_41.flow.w);
    metal::float4x4 _e172 = g.vp;
    metal::float4 pos_9 = _e172 * metal::mkfloat4(xz_10.x, v_41.anchor.y + y_11, xz_10.y, 1.0f);
    const auto _tmp = Crest {pos_9, metal::mkfloat3(ph * 0.48f, t_13, age_1), metal::mkfloat2(lift_1, force)};
    return crest_vsOutput { _tmp.pos, _tmp.st, _tmp.amp };
}


struct crest_fsInput {
    metal::float3 st;
    metal::float2 amp;
};
struct crest_fsOutput {
    metal::float4 member_35;
};
inline crest_fsOutput crest_fs(
  crest_fsInput varyings_35
, metal::float4 pos_10
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
) {
    const Crest v_8 = { pos_10, varyings_35.st, varyings_35.amp };
    float _e7 = fbm(v_8.st.xy * metal::mkfloat2(0.81f, 5.71f), noise_tex, repeat_samp);
    float t_14 = v_8.st.y;
    float k_17 = 1.0f - metal::smoothstep(0.72f, 1.15f, t_14 + (0.38f * (0.48f - _e7)));
    float white_1 = metal::smoothstep(0.1f, 0.78f, t_14) * (0.28f + (0.8f * _e7));
    metal::float4 _e36 = g.sun;
    float _e39 = sat(metal::dot(metal::normalize(metal::mkfloat3(0.23f, 1.0f, t_14 - 0.4f)), _e36.xyz));
    bool _e41 = no_direct_sun(g);
    bool _e42 = at_night(g);
    float sunlight = (_e41 && !(_e42)) ? 0.0f : _e39;
    float thin_1 = metal::smoothstep(0.53f, 0.99f, t_14);
    metal::float3 _e57 = sunColor(g);
    metal::float3 backlit = metal::mix(metal::mkfloat3(0.263f, 0.418f, 0.476f), metal::mkfloat3(0.84f, 0.897f, 0.916f) * _e57, 0.45f + (0.51f * sunlight));
    metal::float3 c_29 = metal::mix(metal::mkfloat3(0.022f, 0.167f, 0.232f), backlit, white_1) + (thin_1 * metal::mkfloat3(0.049f, 0.068f, 0.076f));
    float a_28 = ((v_8.amp.x * (0.075f + (0.59f * metal::smoothstep(0.37f, 0.75f, _e7)))) * k_17) * metal::smoothstep(0.0f, 0.19f, t_14);
    bool _e92 = at_night(g);
    return crest_fsOutput { metal::mkfloat4(c_29 * (_e92 ? 0.11f : 1.0f), a_28) };
}


struct obstruction_vsInput {
    metal::float4 lamp;
};
struct obstruction_vsOutput {
    metal::float4 pos;
    metal::float2 uv;
    metal::float4 tint;
    metal::float2 brush;
};
inline obstruction_vsOutput obstruction_vs(
  obstruction_vsInput varyings_36
, uint vid_4
, const Globals& g
) {
    const auto lamp = varyings_36.lamp;
    metal::float4 _e10 = g.origin;
    metal::float3 centre_2 = (lamp.xyz + metal::mkfloat3(0.0f, 1.07f, 0.0f)) - _e10.xyz;
    metal::float4 _e15 = g.eye;
    float d_22 = metal::length(centre_2 - _e15.xyz);
    float _e22 = g.eye.w;
    float phase_9 = metal::fract((_e22 * 0.72f) + lamp.w);
    float flash_2 = 1.0f - metal::smoothstep(0.055f, 0.17f, metal::abs(phase_9 - 0.5f));
    float _e41 = g.sun.w;
    bool _e48 = at_night(g);
    float energy = _e48 ? (0.114f + (0.66f * flash_2)) : (metal::mix(0.39f, 0.085f, _e41) + flash_2);
    float fade_5 = 1.0f - metal::smoothstep(2100.0f, 4350.0f, d_22);
    metal::float4x4 _e57 = g.vp;
    metal::float4 clip_20 = _e57 * metal::mkfloat4(centre_2, 1.0f);
    float _e65 = g.vp[0].y;
    float _e70 = g.vp[1].y;
    float _e75 = g.vp[2].y;
    float f_11 = metal::length(metal::mkfloat3(_e65, _e70, _e75));
    float _e85 = g.sun.w;
    bool _e88 = at_night(g);
    float _e94 = g.size.y;
    float radius_8 = metal::max(0.54f, (clip_20.w * (_e88 ? 8.0f : metal::mix(15.0f, 10.0f, _e85))) / (f_11 * _e94));
    metal::float2 _e98 = corner(vid_4);
    Particle _e108 = billboard(centre_2, _e98, metal::mkfloat2(radius_8), 0.0f, metal::mkfloat4(1.0f, 0.016f, 0.004f, energy * fade_5), metal::mkfloat2(flash_2, 0.0f), g);
    const auto _tmp = _e108;
    return obstruction_vsOutput { _tmp.pos, _tmp.uv, _tmp.tint, _tmp.brush };
}


struct obstruction_fsInput {
    metal::float2 uv;
    metal::float4 tint;
    metal::float2 brush;
};
struct obstruction_fsOutput {
    metal::float4 member_37;
};
inline obstruction_fsOutput obstruction_fs(
  obstruction_fsInput varyings_37
, metal::float4 pos_11
) {
    const Particle v_9 = { pos_11, varyings_37.uv, {}, varyings_37.tint, varyings_37.brush };
    float r_22 = metal::dot(v_9.uv, v_9.uv);
    float core_2 = metal::exp(-19.0f * r_22);
    float halo = metal::exp(-5.3f * r_22);
    float _e18 = sat(((1.62f * core_2) + (0.39f * halo)) * v_9.tint.w);
    return obstruction_fsOutput { metal::mkfloat4(v_9.tint.xyz + ((metal::mkfloat3(0.0f, 0.145f, 0.042f) * core_2) * v_9.brush.x), _e18) };
}


struct deck_vsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 c;
    float part;
};
struct deck_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline deck_vsOutput deck_vs(
  deck_vsInput varyings_38
, const Globals& g
) {
    const MeshIn v_10 = { varyings_38.p, varyings_38.n, varyings_38.c, varyings_38.part };
    metal::float3 p = {};
    p = v_10.p;
    if (v_10.part == 23.0f) {
        float _e10 = g.controls.w;
        float _e15 = p.z;
        p.z = _e15 + ((_e10 - 0.5f) * 0.062f);
    }
    if (v_10.part == 16.0f) {
        float _e24 = g.controls.y;
        float _e26 = p.y;
        float _e32 = p.x;
        p.x = _e32 + ((_e24 * (_e26 + 0.48f)) * 0.21f);
        float _e38 = g.controls.x;
        float _e40 = p.y;
        float _e46 = p.z;
        p.z = _e46 + ((_e38 * (_e40 + 0.48f)) * 0.23f);
    }
    if (v_10.part == 17.0f) {
        float _e55 = g.panel.w;
        float _e60 = p.z;
        p.z = _e60 + ((0.5f - _e55) * 0.135f);
    }
    metal::float3 _e62 = p;
    Surface _e66 = deck_vertex(_e62, v_10.n, v_10.c, v_10.part, g);
    const auto _tmp = _e66;
    return deck_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct deck_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct deck_fsOutput {
    metal::float4 member_39;
};
inline deck_fsOutput deck_fs(
  deck_fsInput varyings_39
, metal::float4 clip_21
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> letters
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_12 = { clip_21, varyings_39.p, varyings_39.n, varyings_39.paint, varyings_39.local, varyings_39.part, varyings_39.occlusion };
    float reach = 0.0f;
    metal::float3 c_4 = {};
    metal::float3 env_1 = {};
    float id_8 = s_12.part;
    metal::float3 p_88 = s_12.local;
    metal::float3 n_39 = metal::normalize(s_12.n);
    metal::float4 _e7 = g.eye;
    metal::float3 eye_13 = metal::normalize(_e7.xyz - s_12.p);
    metal::float4 _e14 = g.sun;
    float _e19 = sat(metal::dot(n_39, metal::normalize(_e14.xyz + eye_13)));
    metal::float4 _e23 = g.body[1];
    float _e26 = sat(metal::dot(n_39, _e23.xyz));
    if (((id_8 >= 11.0f) && (id_8 <= 13.0f)) && (s_12.local[2] > -0.613f)) {
        metal::float2 u_20 = (metal::mkfloat3(p_88).xy - metal::mkfloat2((id_8 - 12.0f) * 0.338f, -0.297f)) / metal::mkfloat2(0.125f);
        float bezel = metal::smoothstep(0.82f, 1.0f, metal::max(metal::abs(u_20.x), metal::abs(u_20.y)));
        float _e58 = sat(metal::dot(n_39, eye_13));
        float coat_6 = (0.12f + bezel) * (0.06f + (0.84f * metal::pow(1.0f - _e58, 3.0f)));
        metal::float3 _e70 = skyBase(metal::reflect(-(eye_13), n_39), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sky_6 = metal::min(_e70, metal::mkfloat3(1.0f));
        metal::float3 _e74 = display(u_20, id_8, g, repeat_samp, height_tex, letters);
        float lens_1 = (1.0f - (0.14f * bezel)) - (0.06f * metal::dot(u_20, u_20));
        float _e90 = g.page.w;
        metal::float3 edgeLight = ((metal::mkfloat3(0.014f, 0.074f, 0.077f) * _e90) * bezel) * (0.43f + (0.49f * u_20.y));
        float _e104 = g.page.w;
        metal::float4 _e112 = tonemap(((((_e74 * 1.32f) * _e104) * lens_1) + ((coat_6 * sky_6) * 0.53f)) + edgeLight);
        return deck_fsOutput { _e112 };
    }
    if ((id_8 == 25.0f) || (id_8 == 26.0f)) {
        metal::float2 uv_37 = (metal::mkfloat3(p_88).xy - metal::mkfloat2((id_8 == 26.0f) ? 0.224f : -0.224f, -0.548f)) / metal::mkfloat2(0.052f);
        metal::float3 _e132 = skyBase(metal::reflect(-(eye_13), n_39), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 coat_7 = (_e132 * 0.053f) * (1.0f + (0.42f * uv_37.y));
        metal::float3 _e143 = standby(uv_37, id_8 == 26.0f, g, repeat_samp, letters);
        metal::float4 _e145 = tonemap(_e143 + coat_7);
        return deck_fsOutput { _e145 };
    }
    if (id_8 == 15.0f) {
        float _e155 = g.page.w;
        metal::float4 _e157 = tonemap((s_12.paint.xyz * 1.53f) * _e155);
        return deck_fsOutput { _e157 };
    }
    if ((id_8 >= 19.0f) && (id_8 <= 21.0f)) {
        float _e166 = g.controls.w;
        float _e172 = g.controls.w;
        bool moving = (_e166 > 0.016f) && (_e172 < 0.985f);
        float _e179 = g.flap.z;
        metal::float4 _e182 = g.system;
        float wheel_1 = metal::mkfloat3(_e179, _e182.xz)[static_cast<uint>(id_8 - 19.0f)];
        float _e196 = sat(wheel_1 * 7.0f);
        float _e205 = g.controls.w;
        metal::float3 state_1 = (_e205 >= 0.985f) ? (mint * (0.77f + (0.76f * _e196))) : metal::mkfloat3(0.034f, 0.07f, 0.072f);
        float _e213 = g.eye.w;
        float _e226 = g.page.w;
        metal::float4 _e228 = tonemap((moving ? (amber * (0.62f + (0.42f * metal::sin(_e213 * 15.0f)))) : state_1) * _e226);
        return deck_fsOutput { _e228 };
    }
    if (id_8 == 22.0f) {
        float _e242 = g.panel.w;
        float _e249 = g.page.w;
        metal::float4 _e251 = tonemap(((_e242 > 1.0f) ? metal::mkfloat3(1.52f, 0.68704f, 0.05624f) : metal::mkfloat3(0.08f, 0.05f, 0.025f)) * _e249);
        return deck_fsOutput { _e251 };
    }
    float rough_4 = s_12.paint.w;
    metal::float2 brush_2 = metal::mkfloat2(s_12.local[0] + (s_12.local[2] * 0.44f), s_12.local[1] + (s_12.local[2] * 0.76f));
    metal::float2 _e267 = metal::fwidth(brush_2);
    float grain_5 = 1.0f - metal::smoothstep(0.0005f, 0.0032f, metal::length(_e267));
    metal::float2 _e273 = rotate(brush_2, 0.72f);
    metal::float2 wave_2 = _e273 * 1580.0f;
    float threads = metal::cos(wave_2.x) * metal::sin(wave_2.y);
    float weave = 1.0f - metal::smoothstep(0.064f, 0.19f, metal::abs(rough_4 - 0.56f));
    float metal_3 = 0.67f + (0.32f * (1.0f - metal::smoothstep(0.24f, 0.63f, rough_4)));
    float _e300 = noise(brush_2 * 422.0f, noise_tex, repeat_samp);
    float fibre_1 = (0.91f + (0.17f * _e300)) + (((weave * threads) * 0.185f) * grain_5);
    float _e317 = noise(brush_2 * metal::mkfloat2(23.0f, 700.0f), noise_tex, repeat_samp);
    float linear = 1.0f + (((grain_5 * 0.23f) * metal_3) * (_e317 - 0.5f));
    bool _e323 = no_direct_sun(g);
    if (!(_e323)) {
        float _e327 = deck_light(p_88, g);
        reach = _e327;
    }
    metal::float4 _e330 = g.sun;
    float _e333 = sat(metal::dot(n_39, _e330.xyz));
    float _e334 = reach;
    float sun_12 = _e333 * _e334;
    float _e337 = sat(metal::dot(n_39, eye_13));
    float rim_9 = metal::pow(1.0f - _e337, 3.0f);
    metal::float3 environment_1 = metal::reflect(-(eye_13), n_39);
    metal::float3 _e344 = skyBase(environment_1, g, noise_tex, repeat_samp, twilight_map);
    float lacquer = metal_3 * (0.31f + (0.69f * rim_9));
    metal::float3 steel = metal::mix(metal::mkfloat3(metal::dot(s_12.paint.xyz, metal::mkfloat3(0.21f, 0.72f, 0.07f))), s_12.paint.xyz, 0.17f);
    metal::float3 _e373 = sunColor(g);
    c_4 = ((steel * fibre_1) * linear) * ((metal::mkfloat3(0.168f, 0.212f, 0.25f) * (0.74f + (0.76f * _e26))) + ((_e373 * (0.4f + (0.54f * _e26))) * sun_12));
    metal::float3 _e388 = sunColor(g);
    float _e389 = reach;
    metal::float3 _e402 = c_4;
    c_4 = _e402 + ((metal::mkfloat3(0.016f, 0.026f, 0.033f) * rim_9) + (((_e388 * _e389) * metal::pow(_e19, metal::mix(36.0f, 192.0f, metal_3))) * (0.038f + (0.29f * metal_3))));
    env_1 = _e344;
    float _e408 = g.optics.x;
    metal::float4 _e417 = g.body[1];
    if ((((_e408 > 0.5f) && (rough_4 < 0.51f)) && (metal::dot(environment_1, _e417.xyz) > 0.14f)) && ((rim_9 > 0.08f) || (rough_4 < 0.34f))) {
        metal::float4 _e431 = g.origin;
        metal::float3 origin_1 = (_e431.xyz + s_12.p) + (0.12f * n_39);
        bool _e438 = at_night(g);
        if (_e438) {
            metal::float3 _e440 = night_air_reflection(origin_1, n_39, environment_1, 0.34f, g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
            metal::float3 _e443 = env_1;
            env_1 = _e443 + (_e440 * 0.85f);
        } else {
            CityHit _e446 = city_ray(origin_1, environment_1, 620.0f, g, nativeScene, surfaceColors, _buffer_sizes);
            if (_e446.d < 620.0f) {
                metal::float4 _e453 = g.sun;
                float _e456 = sat(metal::dot(_e446.face, _e453.xyz));
                float incident = 0.16f + (_e323 ? 0.0f : (0.69f * _e456));
                env_1 = metal::mix(_e344, _e446.color.xyz * incident, 1.0f - metal::smoothstep(410.0f, 620.0f, _e446.d));
            }
        }
    }
    metal::float3 _e473 = env_1;
    metal::float3 _e480 = env_1;
    metal::float3 brushed = metal::mix(metal::mkfloat3(metal::dot(_e473, metal::mkfloat3(0.21f, 0.72f, 0.07f))), _e480, 0.34f);
    metal::float3 _e498 = c_4;
    c_4 = _e498 + (((metal::min(brushed, metal::mkfloat3(1.4f)) * ((lacquer * 0.48f) + (0.009f * weave))) * (1.0f - (0.85f * rough_4))) * linear);
    float _e507 = g.page.w;
    float _e517 = sat(1.0f - (metal::abs(s_12.local[2] + 0.56f) * 5.0f));
    float _e523 = sat(-(s_12.local[1]) * 4.0f);
    metal::float3 _e525 = c_4;
    c_4 = _e525 + (((metal::mkfloat3(0.009f, 0.021f, 0.019f) * _e507) * _e517) * _e523);
    metal::float3 _e527 = c_4;
    bool _e534 = at_night(g);
    metal::float4 _e537 = tonemap(_e527 * (_e534 ? metal::mkfloat3(0.21f, 0.31f, 0.49f) : metal::mkfloat3(1.0f)));
    return deck_fsOutput { _e537 };
}


struct glass_vsInput {
};
struct glass_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline glass_vsOutput glass_vs(
  uint id
, const Globals& g
) {
    metal::float2 _e3 = corner(id % 6u);
    metal::float3 p_89 = metal::mkfloat3(_e3.x * (0.158f + (_e3.y * 0.009f)), (_e3.y * 0.106f) + 0.012f, -0.767f - (_e3.y * 0.016f));
    Surface _e30 = deck_vertex(p_89, metal::mkfloat3(0.0f, 0.0f, 1.0f), metal::mkfloat4(_e3, 0.0f, 1.0f), 18.0f, g);
    const auto _tmp = _e30;
    return glass_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct glass_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct glass_fsOutput {
    metal::float4 member_41;
};
inline glass_fsOutput glass_fs(
  glass_fsInput varyings_41
, metal::float4 clip_22
, const Globals& g
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> letters
) {
    const Surface s_13 = { clip_22, varyings_41.p, varyings_41.n, varyings_41.paint, varyings_41.local, varyings_41.part, varyings_41.occlusion };
    metal::float4x4 _e3 = g.body;
    metal::float4 _e8 = g.eye;
    metal::float3 ray_17 = (metal::transpose(_e3) * metal::mkfloat4(s_13.p - _e8.xyz, 0.0f)).xyz;
    metal::float2 plane_1 = ray_17.xy * (0.767f / metal::max(0.0001f, -(ray_17.z)));
    metal::float2 q_31 = plane_1 / metal::mkfloat2(0.158f, 0.106f);
    float _e31 = g.body[0].y;
    float _e36 = g.body[1].y;
    metal::float2 up_2 = metal::mkfloat2(_e31, _e36);
    float across = (metal::dot(plane_1, metal::mkfloat2(up_2.y, -(up_2.x))) / metal::max(0.0001f, metal::length(up_2))) / 0.158f;
    metal::float4 _e52 = g.eye;
    float elevation_1 = metal::asin(metal::clamp(metal::normalize(s_13.p - _e52.xyz).y, -1.0f, 1.0f));
    float stripe_4 = metal::abs(metal::fract((elevation_1 / 0.08726646f) + 0.5f) - 0.5f);
    float bars_2 = ((metal::abs(across) > 0.14f) && (metal::abs(across) < 0.32f)) ? (0.86f * (1.0f - metal::smoothstep(0.009f, 0.035f, stripe_4))) : 0.0f;
    float _e92 = line2_(q_31, metal::mkfloat2(-0.046f, 0.0f), metal::mkfloat2(0.046f, 0.0f), 0.012f);
    float _e100 = line2_(q_31, metal::mkfloat2(0.0f, -0.056f), metal::mkfloat2(0.0f, 0.056f), 0.014f);
    float crosshair = metal::max(_e92, _e100);
    metal::float4x4 _e104 = g.body;
    metal::float4 _e108 = g.direction;
    metal::float3 speed_2 = (metal::transpose(_e104) * metal::mkfloat4(_e108.xyz, 0.0f)).xyz;
    metal::float2 fpv = (plane_1 - (speed_2.xy * (0.767f / metal::max(0.05f, -(speed_2.z))))) / metal::mkfloat2(0.106f);
    float _e134 = line2_(metal::abs(fpv), metal::mkfloat2(0.061f, 0.0f), metal::mkfloat2(0.174f, 0.0f), 0.017f);
    float _e142 = line2_(fpv, metal::mkfloat2(0.0f, 0.06f), metal::mkfloat2(0.0f, 0.115f), 0.017f);
    float wings = metal::max(_e134, _e142);
    float path_2 = metal::max(wings, 1.0f - metal::smoothstep(0.008f, 0.019f, metal::abs(metal::length(fpv) - 0.069f)));
    float _e161 = g.panel.x;
    float sym = metal::max(crosshair, ((speed_2.z < -0.25f) && (_e161 > 4.0f)) ? path_2 : 0.0f);
    float _e178 = g.panel.x;
    float _e180 = readout((q_31 - metal::mkfloat2(-0.647f, 0.3f)) / metal::mkfloat2(0.098f, 0.149f), _e178, 3);
    float _e192 = g.flight.y;
    float _e194 = readout((q_31 - metal::mkfloat2(0.647f, 0.3f)) / metal::mkfloat2(0.085f, 0.116f), _e192, 4);
    float _e206 = g.panel.y;
    float _e208 = readout((q_31 - metal::mkfloat2(0.0f, 0.76f)) / metal::mkfloat2(0.087f, 0.124f), _e206, 3);
    float tick = ((((metal::abs(q_31.x) > 0.83f) && (metal::abs(q_31.x) < 0.91f)) && (metal::abs(q_31.y) < 0.57f)) && (metal::abs(metal::fract(q_31.y * 7.0f) - 0.5f) < 0.086f)) ? 0.79f : 0.0f;
    float _e247 = g.aero.y;
    float _e250 = readout((q_31 - metal::mkfloat2(-0.648f, -0.335f)) / metal::mkfloat2(0.082f, 0.106f), ((_e247) * 57.295779513082322865f), 2);
    float _e262 = g.engine.w;
    float _e266 = readout((q_31 - metal::mkfloat2(0.646f, -0.335f)) / metal::mkfloat2(0.082f, 0.106f), _e262 * 10.0f, 2);
    float _e272 = g.aero.y;
    float _e292 = g.engine.w;
    float signs = ((((_e272 < 0.0f) && (metal::abs(q_31.x + 0.771f) < 0.029f)) && (metal::abs(q_31.y + 0.335f) < 0.009f)) || (((_e292 < 0.0f) && (metal::abs(q_31.x - 0.52f) < 0.029f)) && (metal::abs(q_31.y + 0.335f) < 0.009f))) ? 0.8f : 0.0f;
    float _e323 = label4_((q_31 - metal::mkfloat2(-0.64f, -0.495f)) / metal::mkfloat2(0.551f), metal::mkuint4(32u, 65u, 79u, 65u), repeat_samp, letters);
    float _e336 = label4_((q_31 - metal::mkfloat2(0.64f, -0.495f)) / metal::mkfloat2(0.551f), metal::mkuint4(32u, 71u, 32u, 32u), repeat_samp, letters);
    float label = metal::max(_e323, _e336);
    float decimal = 1.0f - metal::smoothstep(0.012f, 0.022f, metal::length((q_31 - metal::mkfloat2(0.646f, -0.39f)) * metal::mkfloat2(1.46f, 1.0f)));
    float telemetry = metal::max(metal::max(_e250, _e266), metal::max(signs, metal::max(label, decimal)));
    float d_23 = metal::max(telemetry, metal::max(tick, metal::max(metal::max(metal::max(bars_2, sym), metal::max(_e180, _e194)), _e208)));
    float _e374 = sat(0.6f - metal::abs((s_13.paint.x + (s_13.paint.y * 0.36f)) + 0.53f));
    float shade_7 = metal::max((metal::smoothstep(0.18f, 0.28f, metal::abs(q_31.x)) * metal::smoothstep(0.17f, 0.25f, q_31.y)) * (1.0f - metal::smoothstep(0.39f, 0.49f, q_31.y)), metal::smoothstep(0.54f, 0.65f, q_31.y) * (1.0f - metal::smoothstep(0.86f, 0.946f, q_31.y)));
    float edge_16 = metal::smoothstep(0.957f, 0.997f, metal::max(metal::abs(s_13.paint.x), metal::abs(s_13.paint.y)));
    metal::float3 tint_11 = metal::mix(metal::mkfloat3(0.005f, 0.041f, 0.061f), metal::mkfloat3(0.216f, 0.486f, 0.513f), edge_16 * 0.49f);
    metal::float4 _e428 = g.eye;
    metal::float3 outlook = metal::normalize(s_13.p - _e428.xyz);
    float _e437 = sat(0.83f + (outlook.y * 0.74f));
    float _e441 = g.sun.w;
    float sky_7 = _e437 * (0.37f + (0.63f * _e441));
    float surround_1 = metal::abs(metal::abs(q_31.x) - 0.637f);
    float field_3 = (1.0f - metal::smoothstep(0.147f, 0.207f, surround_1)) * (1.0f - metal::smoothstep(0.122f, 0.19f, metal::abs(q_31.y + 0.343f)));
    float opacity = ((0.112f + (0.078f * _e374)) + (metal::max(field_3 * 0.76f, shade_7) * (0.27f + (0.26f * sky_7)))) + (edge_16 * 0.18f);
    float _e490 = g.page.w;
    metal::float3 projector = (metal::mkfloat3(0.055f, 1.0f, 0.39f) * _e490) * (1.0f + (0.115f * sky_7));
    return glass_fsOutput { metal::mkfloat4((tint_11 * opacity) + (projector * d_23), opacity + (((1.0f - opacity) * d_23) * 0.94f)) };
}


struct windscreen_vsInput {
};
struct windscreen_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline windscreen_vsOutput windscreen_vs(
  uint index
, const Globals& g
) {
    uint cell_8 = index / 6u;
    metal::float2 _e15 = corner(index % 6u);
    metal::float2 grid_3 = (metal::mkfloat2(static_cast<float>(cell_8 % 56u), static_cast<float>(cell_8 / 56u)) + metal::mkfloat2(0.5f)) + (0.5f * _e15);
    float phi = (((grid_3.x / 56.0f) - 0.5f) * 2.0f) * PI;
    float theta_3 = (grid_3.y * PI) / 40.0f;
    metal::float3 radius_9 = metal::mkfloat3(0.655f, 0.666f, 1.311f);
    metal::float3 v_42 = metal::mkfloat3(metal::sin(phi) * metal::cos(theta_3), metal::sin(theta_3), -(metal::cos(phi)) * metal::cos(theta_3));
    metal::float3 p_90 = metal::mkfloat3(0.0f, -0.149f, -0.29f) + (radius_9 * v_42);
    Surface _e58 = deck_vertex(p_90, metal::normalize(v_42 / radius_9), metal::mkfloat4(phi, theta_3, 0.0f, 0.0f), 24.0f, g);
    const auto _tmp = _e58;
    return windscreen_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct windscreen_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct windscreen_fsOutput {
    metal::float4 member_43;
};
inline windscreen_fsOutput windscreen_fs(
  windscreen_fsInput varyings_43
, metal::float4 clip_23
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
) {
    const Surface s_14 = { clip_23, varyings_43.p, varyings_43.n, varyings_43.paint, varyings_43.local, varyings_43.part, varyings_43.occlusion };
    float wet = {};
    metal::float3 c_5 = {};
    float alpha_1 = {};
    metal::float4 _e4 = g.eye;
    metal::float3 ray_18 = metal::normalize(s_14.p - _e4.xyz);
    metal::float3 n_40 = metal::normalize(s_14.n);
    float _e11 = sat(metal::dot(n_40, ray_18));
    float rim_10 = metal::pow(1.0f - _e11, 3.0f);
    metal::float4 _e19 = g.sun;
    float _e23 = sat(metal::dot(metal::reflect(ray_18, n_40), -(_e19.xyz)));
    metal::float3 _e26 = skyBase(metal::reflect(-(ray_18), n_40), g, noise_tex, repeat_samp, twilight_map);
    metal::float2 uv_38 = s_14.paint.xy;
    float _e43 = noise((uv_38 * metal::mkfloat2(18.0f, 410.0f)) + (metal::mkfloat2(uv_38.y, uv_38.x * 0.56f) * 91.0f), noise_tex, repeat_samp);
    float scuff = metal::smoothstep(0.76f, 0.99f, _e43);
    float sun_13 = (metal::pow(_e23, 92.0f) * (0.024f + (0.25f * scuff))) + (0.1f * metal::pow(_e23, 650.0f));
    metal::float4 _e59 = g.origin;
    metal::float3 outside = _e59.xyz;
    float _e70 = bed(outside.xz, height_tex);
    float sea_2 = (1.0f - metal::smoothstep(1.0f, 19.0f, outside.y)) * (1.0f - metal::smoothstep(-0.3f, 1.0f, _e70));
    wet = sea_2 * 0.46f;
    if ((outside.y > LOW) && (outside.y < HIGH)) {
        float _e85 = wet;
        float _e86 = field(outside, g, noise_tex, repeat_samp);
        wet = metal::max(_e85, _e86);
    }
    float _e93 = g.climate.x;
    float drizzle = metal::smoothstep(1.2f, 1.99f, _e93) * (1.0f - metal::smoothstep(1180.0f, 1980.0f, outside.y));
    float _e102 = wet;
    float _e108 = g.panel.x;
    wet = metal::max(_e102 * metal::smoothstep(12.0f, 86.0f, _e108), drizzle * 0.78f);
    float pane_1 = metal::smoothstep(-0.115f, -0.064f, s_14.local[1]);
    metal::float3 fresnel_5 = (metal::mkfloat3(0.22f, 0.45f, 0.68f) * metal::min(_e26, metal::mkfloat3(1.0f))) * (0.05f + (0.28f * rim_10));
    metal::float3 _e132 = sunColor(g);
    c_5 = fresnel_5 + (sun_13 * _e132);
    alpha_1 = 0.021f + (0.077f * rim_10);
    float _e141 = wet;
    if (_e141 > 0.002f) {
        float angle_5 = metal::abs(uv_38.x);
        float slope_6 = uv_38.y - (0.36f * angle_5);
        metal::float2 cell_9 = metal::mkfloat2(angle_5 * 21.0f, slope_6 * 35.0f);
        float lane_3 = metal::floor(cell_9.y);
        float _e159 = hash(lane_3 + 37.0f);
        float _e165 = g.panel.x;
        float speed_3 = (0.73f + _e159) * (0.64f + (_e165 * 0.004f));
        float _e174 = g.eye.w;
        float _e176 = hash(lane_3);
        metal::float2 grid_4 = cell_9 - metal::mkfloat2((_e174 * speed_3) + (23.0f * _e176), 0.0f);
        metal::float2 id_9 = metal::floor(grid_4);
        float _e186 = noise(id_9 * 3.27f, noise_tex, repeat_samp);
        float _e193 = hash(id_9.x + (id_9.y * 36.0f));
        metal::float2 bead = (metal::fract(grid_4) - metal::mkfloat2(0.53f, 0.29f + (0.4f * _e193))) * metal::mkfloat2(0.73f, 1.1f);
        float r_23 = metal::length(bead) / (0.038f + (0.102f * _e186));
        float _e211 = wet;
        float k_18 = (metal::smoothstep(0.82f - (0.48f * _e211), 1.0f, _e186) * metal::smoothstep(0.17f, 0.86f, angle_5)) * (1.0f - metal::smoothstep(1.12f, 1.48f, angle_5));
        float spark = (metal::smoothstep(-0.08f, 0.05f, bead.y) * metal::exp(-9.0f * metal::abs(r_23 - 0.78f))) + (0.7f * metal::exp(-69.0f * metal::dot(bead - metal::mkfloat2(0.023f), bead - metal::mkfloat2(0.023f))));
        float streak_1 = (metal::exp(-89.0f * metal::abs(bead.y)) * metal::smoothstep(-0.35f, -0.18f, bead.x)) * (1.0f - metal::smoothstep(-0.17f, 0.04f, bead.x));
        float _e272 = g.eye.w;
        float spread_2 = 0.66f + (0.34f * metal::sin((_e272 * 2.1f) + (_e186 * 9.0f)));
        metal::float3 _e296 = c_5;
        c_5 = _e296 + ((k_18 * metal::mkfloat3(0.65f, 0.84f, 1.0f)) * ((spark * 0.43f) + (((0.16f * drizzle) * streak_1) * spread_2)));
        float _e306 = alpha_1;
        alpha_1 = _e306 + ((k_18 * 0.295f) * (1.0f - metal::smoothstep(0.68f, 1.21f, r_23)));
    }
    metal::float3 _e308 = c_5;
    float _e309 = alpha_1;
    return windscreen_fsOutput { metal::mkfloat4(_e308, _e309) * pane_1 };
}


struct facade_vsInput {
    metal::float3 p;
    metal::int4 normal_material;
    float u;
    metal::int2 vw;
};
struct facade_vsOutput {
    metal::float4 clip;
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
inline facade_vsOutput facade_vs(
  facade_vsInput varyings_44
, const Globals& g
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Facade a_2 = { varyings_44.p, varyings_44.normal_material, varyings_44.u, {}, varyings_44.vw };
    Survey packed_2 = Survey {a_2.p, metal::mkint4(a_2.normal_material.xyz, 127), a_2.u, {}, a_2.vw, static_cast<float>(a_2.normal_material.w)};
    MeshIn _e12 = unpack_survey(packed_2);
    Surface _e13 = place(_e12, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    const auto _tmp = _e13;
    return facade_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct facade_depth_vsInput {
    metal::float3 p;
    metal::int4 normal_material;
    float u;
    metal::int2 vw;
};
struct facade_depth_vsOutput {
    metal::float4 member_45;
};
inline facade_depth_vsOutput facade_depth_vs(
  facade_depth_vsInput varyings_45
, const Globals& g
) {
    const Facade a_3 = { varyings_45.p, varyings_45.normal_material, varyings_45.u, {}, varyings_45.vw };
    metal::float4x4 _e3 = g.district;
    metal::float4 _e7 = g.origin;
    return facade_depth_vsOutput { _e3 * metal::mkfloat4(a_3.p - _e7.xyz, 1.0f) };
}


struct shock_fsInput {
    metal::float2 uv;
};
struct shock_fsOutput {
    metal::float4 member_46;
};
inline shock_fsOutput shock_fs(
  shock_fsInput varyings_46
, metal::float4 clip_24
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
) {
    const Quad input_3 = { clip_24, varyings_46.uv };
    metal::float4 _e11 = g.size;
    metal::float2 px_1 = ((input_3.uv * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f)) * _e11.xy;
    metal::float3 _e15 = ray_direction(input_3.uv, g);
    MistPixel _e17 = mist_volume(_e15, 10000.0f, px_1, g, noise_tex, repeat_samp);
    float a_29 = _e17.color.w;
    if (a_29 < 0.002f) {
        return shock_fsOutput { metal::mkfloat4(0.0f) };
    }
    metal::float4 _e26 = tonemap(_e17.color.xyz);
    return shock_fsOutput { metal::mkfloat4(_e26.xyz * a_29, a_29) };
}


struct skin_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct skin_fsOutput {
    metal::float4 member_47;
};
inline skin_fsOutput skin_fs(
  skin_fsInput varyings_47
, metal::float4 clip_25

, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_15 = { clip_25, varyings_47.p, varyings_47.n, varyings_47.paint, varyings_47.local, varyings_47.part, varyings_47.occlusion };
    float sunMask_1 = 1.0f;
    float vis_2 = 0.0f;
    metal::float3 c_6 = {};
    metal::float3 c_7 = {};

    float chrome_1 = 0.0f;
    metal::float3 env_2 = {};
    metal::float3 color_2 = {};
    metal::float3 p_91 = s_15.local;
    float x_10 = metal::abs(s_15.local[0]);
    float z_4 = s_15.local[2];
    metal::float4 _e7 = g.eye;
    metal::float3 v_43 = metal::normalize(_e7.xyz - s_15.p);
    metal::float3 _e13 = metal::dfdx(s_15.p);
    metal::float3 _e15 = metal::dfdy(s_15.p);
    metal::float3 normal_6 = (metal::length(s_15.n) > 0.1f) ? metal::normalize(s_15.n) : metal::normalize(metal::cross(_e13, _e15));
    metal::float3 n_41 = (metal::dot(normal_6, v_43) > 0.0f) ? normal_6 : -(normal_6);
    bool _e30 = no_direct_sun(g);
    metal::float4 _e33 = g.sun;
    metal::float3 l_6 = _e33.xyz;
    float _e36 = sat(metal::dot(n_41, l_6));
    bool _e38 = at_night(g);
    float nl_3 = (_e30 && !(_e38)) ? 0.0f : _e36;
    if (!(_e30)) {
        float _e48 = fuselage_sun(s_15.p, n_41, nl_3, g, shadow_tex, shadow_sampler);
        sunMask_1 = _e48;
        float _e49 = sunMask_1;
        float _e53 = g.atmosphere.z;
        metal::float4 _e61 = g.origin;
        float _e65 = sun_visibility(_e61.xyz + s_15.p, g, noise_tex, repeat_samp);
        vis_2 = (_e49 * (1.0f - (0.96f * _e53))) * _e65;
        float _e70 = g.optics.x;
        if (_e70 > 0.5f) {
            metal::float4 _e76 = g.origin;
            float _e80 = town_sun(s_15.p + _e76.xyz, 0.0f, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e81 = vis_2;
            vis_2 = _e81 * _e80;
        } else {
            float _e84 = district_shadow(s_15.p, g, shadow_sampler, district_depth);
            float _e85 = vis_2;
            vis_2 = _e85 * _e84;
        }
    }
    float _e96 = g.climate.x;
    float _e97 = sat(_e96);
    float evening_1 = (1.0f - metal::smoothstep(0.16f, 0.58f, l_6.y)) * (1.0f - (0.74f * _e97));
    metal::float3 r_24 = metal::reflect(-(v_43), n_41);
    float _e106 = sat(metal::dot(n_41, v_43));
    if (s_15.part >= 20.0f) {
        metal::float3 base_7 = s_15.paint.xyz * s_15.paint.xyz;
        if (s_15.paint.w > 2.5f) {
            metal::float4 _e123 = tonemap(s_15.paint.xyz * 1.6f);
            return skin_fsOutput { _e123 };
        }
        bool metal_4 = s_15.paint.w > 0.5f;
        bool lens_2 = s_15.paint.w > 1.5f;
        float hemi_1 = 0.32f + (0.2f * n_41.y);
        float _e148 = g.sun.w;
        metal::float3 key_4 = metal::mix(metal::mkfloat3(1.1f, 0.61f, 0.32f), metal::mkfloat3(1.19f, 1.11f, 1.0f), _e148);
        float fresnel_6 = metal::pow(1.0f - _e106, 4.0f);
        float _e155 = sat(metal::dot(r_24, l_6));
        float _e160 = vis_2;
        float spec_3 = metal::pow(_e155, metal_4 ? 95.0f : 28.0f) * _e160;
        metal::float3 _e162 = late_fill(g);
        float _e170 = vis_2;
        c_6 = (base_7 * (((_e162 * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * hemi_1) + ((key_4 * nl_3) * _e170))) + ((key_4 * spec_3) * (metal_4 ? 0.5f : 0.11f));
        float _e188 = sat(r_24.y + 0.2f);
        metal::float3 _e197 = c_6;
        c_6 = _e197 + ((metal::mkfloat3(0.53f, 0.72f, 0.94f) * _e188) * ((fresnel_6 * 0.14f) + (lens_2 ? 0.071f : 0.008f)));
        bool _e199 = at_night(g);
        if (_e199) {
            c_6 = ((base_7 * metal::mkfloat3(0.022f, 0.034f, 0.065f)) * hemi_1) + (metal::mkfloat3(0.01f, 0.019f, 0.032f) * fresnel_6);
        }
        metal::float3 _e212 = c_6;
        metal::float4 _e213 = tonemap(_e212);
        return skin_fsOutput { _e213 };
    }
    bool alloy_1 = metal::abs(s_15.paint.w - 2.0f) < 0.35f;
    bool glass_6 = s_15.part == 2.0f;
    bool panel_1 = (s_15.part == 0.0f) && (s_15.paint.w < 2.5f);


    bool enamel_1 = (s_15.paint.w < 1.5f);
    bool rubber_2 = metal::abs(s_15.paint.w - 7.0f) < 0.35f;
    bool aft_1 = (s_15.part == 9.0f) || (s_15.part == 14.0f);
    float metal_5 = alloy_1 ? 0.865f : (enamel_1 ? 0.33f : 0.0f);
    c_7 = metal::pow(metal::max(s_15.paint.xyz, metal::mkfloat3(0.001f)), metal::mkfloat3(1.78f));

    float _e310 = metal::fwidth(s_15.local[0]);
    float _e314 = metal::fwidth(s_15.local[2]);

    bool fin_1 = (s_15.local[1] > 0.84f) && (x_10 > 1.6f);
    bool wing_1 = (s_15.local[1] < 0.44f) && (x_10 > 2.15f);
    float u_21 = x_10 - 1.33f;
    float chord_2 = (4.52f - (u_21 * 0.17f)) - z_4;
    float port_2 = fin_1 ? s_15.local[1] : (x_10 + (s_15.local[1] * 0.36f));
    metal::float2 uv_39 = wing_1 ? metal::mkfloat2((u_21 + (0.17f * z_4)) * 1.046f, chord_2 * 1.03f) : metal::mkfloat2(port_2 * 1.56f, (z_4 * 0.761f) - (0.17f * port_2));
    metal::float2 _e385 = metal::fwidth(uv_39);
    metal::float2 aa_8 = metal::max(metal::mkfloat2(0.001f), _e385);
    float detail_4 = 1.0f - metal::smoothstep(0.042f, 0.178f, metal::max(aa_8.x, aa_8.y));
    float _e398 = band(uv_39.x, 0.0027f, aa_8.x);
    float _e402 = band(uv_39.y, 0.0033f, aa_8.y);
    float seam_5 = metal::max(_e398, _e402);
    float _e409 = band(uv_39.x - 0.005f, 0.0025f, aa_8.x);
    float _e415 = band(uv_39.y - 0.006f, 0.0035f, aa_8.y);
    float bevel_2 = metal::max(_e409, _e415);
    float pitch_8 = uv_39.y * 10.0f;
    float _e425 = band(uv_39.x - 0.024f, 0.007f, aa_8.x);
    float _e430 = band(pitch_8, 0.064f, aa_8.y * 10.0f);
    float rivets_1 = _e425 * _e430;
    float _e435 = noise(metal::floor(uv_39) * 0.41f, noise_tex, repeat_samp);
    float _e443 = noise(metal::mkfloat2(uv_39.x * 96.0f, uv_39.y * 13.0f), noise_tex, repeat_samp);
    if (panel_1) {
        float _e447 = c_7.x;
        float _e451 = c_7.z;
        bool bright_1 = (_e447 > 0.25f) && (_e451 > 0.2f);
        if (bright_1 && wing_1) {
            float stripe_5 = (z_4 - 1.62f) - ((x_10 - 4.0f) * 0.635f);
            if (metal::abs(stripe_5) < 0.47f) {
                c_7 = metal::mkfloat3(0.012f, 0.041f, 0.085f);
            }
            if (((metal::abs(stripe_5 - 0.065f) < 0.085f) || (metal::abs(stripe_5 - 0.68f) < 0.048f)) || (x_10 > 7.63f)) {
                c_7 = metal::mkfloat3(0.973f, 0.236f, 0.015f);
            }
            if ((metal::abs(stripe_5 + 0.527f) < 0.016f) || (metal::abs(x_10 - 7.449f) < 0.027f)) {
                chrome_1 = 0.72f;
            }
        }
        if (fin_1) {
            float stripe_6 = s_15.local[1] + (0.206f * z_4);
            if (stripe_6 > 2.48f) {
                c_7 = metal::mkfloat3(0.012f, 0.032f, 0.069f);
            }
            if ((metal::abs(stripe_6 - 3.74f) < 0.163f) || (s_15.local[1] > 3.13f)) {
                c_7 = metal::mkfloat3(1.0f, 0.28f, 0.018f);
            }
            if (metal::abs(stripe_6 - 3.48f) < 0.044f) {
                c_7 = metal::mkfloat3(0.92f, 0.89f, 0.84f);
            }
            float hinge_4 = metal::abs((z_4 - 4.59f) - (0.317f * s_15.local[1]));
            metal::float3 _e551 = c_7;
            c_7 = _e551 * (1.0f - ((0.68f * (1.0f - metal::smoothstep(0.006f, 0.012f + aa_8.y, hinge_4))) * detail_4));
        }
        if ((bright_1 && !(wing_1)) && !(fin_1)) {
            metal::float3 _e561 = c_7;
            c_7 = _e561 * metal::mkfloat3(0.845f, 0.923f, 0.972f);
            float copper_1 = 1.0f - metal::smoothstep(0.026f, 0.032f + aa_8.y, metal::abs((x_10 - 0.812f) + (0.073f * z_4)));
            float enamel_arc_1 = metal::smoothstep(2.32f, 3.25f, z_4) * (1.0f - metal::smoothstep(5.3f, 6.09f, z_4));
            metal::float3 _e585 = c_7;
            c_7 = metal::mix(_e585, metal::mkfloat3(0.836f, 0.231f, 0.055f), copper_1 * enamel_arc_1);
        }
        metal::float3 _e592 = c_7;
        float _e597 = chrome_1;
        c_7 = metal::mix(_e592, metal::mkfloat3(0.31f, 0.36f, 0.408f), _e597);
        metal::float3 _e615 = c_7;
        c_7 = _e615 * ((1.0f + (0.105f * (_e435 - 0.5f))) + ((((0.156f * bevel_2) - (0.474f * seam_5)) - (0.504f * rivets_1)) * detail_4));
    }
    bool silver_2 = (alloy_1 && (s_15.part == 1.0f)) && (z_4 < 6.51f);
    if (silver_2) {
        metal::float3 _e633 = c_7;
        c_7 = _e633 * metal::mix(metal::mkfloat3(0.893f, 0.957f, 1.08f), metal::mkfloat3(1.047f, 0.98f, 0.919f), _e435);
    }
    float _e635 = chrome_1;
    float _e637 = sat(metal_5 + _e635);
    float _e640 = c_7.y;
    float _e641 = sat(_e640);
    float satin_1 = silver_2 ? (0.309f - (0.081f * _e641)) : 0.362f;

    float rough_5 = (glass_6 ? 0.143f : (rubber_2 ? 0.812f : (((alloy_1 ? satin_1 : 0.31f) + (0.094f * (_e435 - 0.5f))) + ((0.092f * (_e443 - 0.5f)) * detail_4))));
    metal::float3 _e670 = skyBase(r_24, g, noise_tex, repeat_samp, twilight_map);
    env_2 = metal::mix(metal::mkfloat3(0.032f, 0.081f, 0.103f), _e670, metal::smoothstep(-0.22f, 0.103f, r_24.y));
    metal::float2 _e677 = marine_drift(g);
    metal::float2 drift_4 = _e677 * 0.00038f;
    float _e684 = noise((r_24.xz * 4.12f) - drift_4, noise_tex, repeat_samp);
    float _e693 = noise((r_24.xz * 11.4f) - (drift_4 * 2.76f), noise_tex, repeat_samp);
    float distant_2 = (0.39f * _e684) + (0.14f * _e693);
    float _e703 = sat(r_24.y * 12.0f);
    metal::float3 _e707 = env_2;
    env_2 = _e707 + metal::mkfloat3((metal::smoothstep(0.21f, 0.464f, distant_2) * _e703) * 0.39f);
    metal::float3 _e723 = env_2;
    env_2 = _e723 + (metal::mkfloat3(0.43f, 0.482f, 0.53f) * metal::exp(-(metal::abs(r_24.y - 0.044f)) * 18.0f));
    metal::float3 _e727 = c_7;
    metal::float3 f0_2 = metal::mix(metal::mkfloat3(0.044f), _e727, _e637);
    metal::float3 fs_1 = f0_2 + ((metal::mkfloat3(1.0f) - f0_2) * metal::pow(1.0f - _e106, 5.0f));
    float _e743 = sat((n_41.y * 0.57f) + 0.5f);
    float _e744 = sunMask_1;
    float occluded_2 = (1.0f - _e744) * metal::smoothstep(0.018f, 0.161f, nl_3);
    metal::float3 _e751 = late_fill(g);
    metal::float3 fill_6 = (((_e751 * (0.087f + (0.246f * _e743))) * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * (1.0f - (0.31f * evening_1))) * (1.0f - (0.29f * occluded_2));
    metal::float3 _e772 = sunColor(g);
    float _e774 = vis_2;
    metal::float3 key_5 = ((_e772 * nl_3) * _e774) * (1.04f + (1.12f * evening_1));
    float _e782 = sat(metal::dot(r_24, l_6));
    float _e783 = vis_2;
    float blocked_3 = 1.0f - _e783;
    metal::float3 _e788 = env_2;
    metal::float3 _e789 = sunColor(g);
    env_2 = metal::max(metal::mkfloat3(0.0f), _e788 - ((_e789 * blocked_3) * (((0.454f * metal::pow(_e782, 23.0f)) + (0.81f * metal::pow(_e782, 162.0f))) + (1.02f * metal::pow(_e782, 920.0f)))));
    metal::float3 _e817 = env_2;
    env_2 = _e817 * ((1.0f - (0.38f * occluded_2)) * (1.0f - (0.27f * evening_1)));
    metal::float3 _e819 = c_7;
    color_2 = (_e819 * (fill_6 + key_5)) * (1.0f - (_e637 * 0.69f));
    metal::float3 _e828 = env_2;
    metal::float3 _e835 = color_2;
    color_2 = _e835 + ((_e828 * fs_1) * (0.94f - (0.36f * rough_5)));
    metal::float3 _e837 = brdf(n_41, v_43, l_6, rough_5, f0_2);
    metal::float3 _e841 = sunColor(g);
    float _e844 = vis_2;
    metal::float3 _e848 = color_2;
    color_2 = _e848 + ((((metal::min(_e837, metal::mkfloat3(3.8f)) * _e841) * nl_3) * _e844) * 1.71f);
    if (enamel_1 || alloy_1) {
        float coat_8 = 0.048f + (0.332f * metal::pow(1.0f - _e106, 3.0f));
        float _e860 = sat(metal::dot(r_24, l_6));
        float clear_5 = metal::pow(_e860, 249.0f);
        metal::float3 _e863 = env_2;
        metal::float3 _e866 = sunColor(g);
        float _e867 = vis_2;
        metal::float3 _e874 = color_2;
        color_2 = _e874 + (coat_8 * ((_e863 * 0.78f) + (((_e866 * _e867) * clear_5) * 4.1f)));
    }
    if (aft_1 && enamel_1) {
        float fold_5 = metal::abs(x_10 - 0.925f);
        float joint_8 = (z_4 + (0.722f * fold_5)) - (0.278f * metal::smoothstep(0.398f, 0.493f, fold_5));
        float contact_4 = metal::smoothstep(5.85f, 6.34f, joint_8);
        metal::float3 _e896 = color_2;
        color_2 = _e896 * (1.0f - (0.42f * contact_4));
        float jointMark_1 = 1.0f - metal::smoothstep(0.001f, 0.008f + aa_8.x, metal::abs(joint_8 - 6.177f));
        float hardware_1 = 1.0f - metal::smoothstep(0.005f, 0.015f + aa_8.x, metal::length(metal::mkfloat2(joint_8 - 6.137f, (metal::fract((fold_5 * 8.45f) + 0.28f) * 0.119f) - 0.06f)));
        metal::float3 _e940 = color_2;
        color_2 = _e940 * (1.0f - ((((0.24f * jointMark_1) + (0.32f * hardware_1)) * detail_4) * metal::smoothstep(0.17f, 0.28f, x_10)));
        float _e946 = band(z_4 * 0.938f, 0.0038f, aa_8.y);
        float _e954 = band((x_10 - (0.16f * z_4)) * 1.13f, 0.003f, aa_8.x);
        metal::float3 _e961 = color_2;
        color_2 = _e961 * (1.0f - ((0.27f * metal::max(_e946, _e954)) * detail_4));
    }
    if (aft_1 && alloy_1) {
        float grainMask_1 = 1.0f - metal::smoothstep(0.006f, 0.037f, aa_8.x + aa_8.y);
        float _e977 = noise(metal::mkfloat2(x_10 * 81.0f, z_4 * 8.0f), noise_tex, repeat_samp);
        float _e987 = noise(metal::mkfloat2(x_10 * 33.0f, z_4 * 19.0f), noise_tex, repeat_samp);
        float brush_3 = 1.0f + (grainMask_1 * ((0.37f * (_e977 - 0.5f)) + (0.134f * (_e987 - 0.5f))));
        float _e1001 = sat(r_24.y);
        float broad_1 = ((0.16f + (0.37f * _e743)) + (0.23f * _e1001)) + (0.11f * metal::pow(1.0f - _e106, 2.0f));
        float _e1018 = sat(1.0f - metal::abs(r_24.y - 0.15f));
        float bandSky_1 = metal::pow(_e1018, 8.0f);
        float brushedLight_1 = (0.027f + (0.21f * bandSky_1)) * (0.18f + (0.82f * _e743));
        float seamShade_1 = 1.0f - (0.24f * (1.0f - metal::smoothstep(0.017f, 0.093f, metal::abs(x_10 - 0.925f))));
        float _e1047 = noise(metal::mkfloat2(x_10 * 5.0f, z_4 * 11.0f), noise_tex, repeat_samp);
        float brushedWear_1 = 0.83f + (0.17f * _e1047);
        float soot_1 = 1.0f - (0.31f * metal::smoothstep(6.21f, 7.09f, z_4));
        metal::float3 skyLight_1 = metal::mix(metal::mkfloat3(0.79f, 0.84f, 0.94f), metal::mkfloat3(1.0f, 0.97f, 0.89f), _e743);
        metal::float3 _e1068 = c_7;
        metal::float3 satinMetal_1 = (((_e1068 * brush_3) * soot_1) * brushedWear_1) * ((broad_1 * skyLight_1) + (key_5 * 0.38f));
        metal::float3 _e1080 = color_2;
        float _e1088 = c_7.y;
        color_2 = satinMetal_1 + (((brushedLight_1 * skyLight_1) + (metal::min(metal::mkfloat3(0.42f), _e1080) * 0.16f)) * metal::smoothstep(0.03f, 0.19f, _e1088));
        metal::float3 _e1092 = color_2;
        color_2 = _e1092 * seamShade_1;
        if (s_15.part == 9.0f) {
            float folded_1 = metal::abs(x_10 - 0.925f);
            float border_1 = metal::abs((z_4 + (0.46f * folded_1)) - 7.161f);
            float wear_2 = 1.0f - metal::smoothstep(0.01f, 0.13f, border_1);
            metal::float3 darken_1 = metal::mix(metal::mkfloat3(0.75f, 0.69f, 0.63f), metal::mkfloat3(1.0f), metal::smoothstep(0.08f, 0.28f, border_1));
            metal::float3 _e1121 = color_2;
            float _e1127 = sat(nl_3 + 0.18f);
            float _e1132 = c_7.y;
            color_2 = (_e1121 * darken_1) + metal::mkfloat3(((0.105f * wear_2) * _e1127) * metal::smoothstep(0.052f, 0.14f, _e1132));
        }
        if (s_15.local[1] < 0.0f) {
            metal::float3 _e1141 = color_2;
            color_2 = _e1141 * 0.49f;
        }
        if ((s_15.part == 14.0f) && (x_10 < 0.23f)) {
            float groove_1 = 1.0f - metal::smoothstep(0.004f, 0.016f + aa_8.x, metal::abs(x_10 - 0.059f));
            metal::float3 _e1164 = color_2;
            color_2 = _e1164 * (1.0f - ((0.49f * groove_1) * detail_4));
        }
    }
    if (glass_6) {
        metal::float3 tint_12 = metal::mix(metal::mkfloat3(0.009f, 0.026f, 0.045f), metal::mkfloat3(0.126f, 0.086f, 0.044f), metal::pow(1.0f - _e106, 1.6f));
        metal::float3 _e1179 = env_2;
        float _e1194 = vis_2;
        float _e1197 = sat(metal::dot(r_24, l_6));
        color_2 = (tint_12 + (_e1179 * (0.13f + (0.26f * metal::pow(1.0f - _e106, 2.0f))))) + ((metal::mkfloat3(0.95f, 0.56f, 0.22f) * _e1194) * metal::pow(_e1197, 356.0f));
    }
    bool _e1202 = at_night(g);
    if (_e1202) {
        float coat_9 = (0.024f + (0.033f * _e637)) + (0.084f * metal::pow(1.0f - _e106, 3.0f));
        metal::float4 _e1217 = g.origin;
        metal::float3 _e1224 = night_air_reflection(s_15.p + _e1217.xyz, n_41, r_24, metal::min(0.94f, rough_5 + 0.27f), g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float horizonBand_1 = (metal::exp(-(metal::abs(r_24.y - 0.14f)) * 22.0f) * _e637) * _e743;
        float _e1241 = sat(metal::dot(n_41, metal::normalize(metal::mkfloat3(-0.68f, 0.76f, 0.14f))));
        float diffuse_2 = (0.042f + (0.33f * metal::pow(_e743, 4.0f))) + (0.67f * metal::pow(_e1241, 3.0f));
        metal::float3 _e1253 = c_7;
        metal::float3 _e1254 = c_7;
        metal::float3 finish_4 = metal::mix(_e1253, metal::mkfloat3(metal::dot(_e1254, metal::mkfloat3(0.21f, 0.72f, 0.07f))), 0.38f);
        color_2 = (((finish_4 * metal::mkfloat3(0.021f, 0.026f, 0.034f)) * diffuse_2) + ((coat_9 * _e1224) / (metal::mkfloat3(1.0f) + (5.0f * _e1224)))) + (metal::mkfloat3(0.025f, 0.028f, 0.034f) * horizonBand_1);
        if ((x_10 > 3.8f) && (s_15.occlusion.x < 0.5f)) {
            metal::float3 tip_2 = metal::mkfloat3(x_10 - 7.956f, s_15.local[1] + 0.105f, z_4 - 1.94f);
            metal::float3 nav_1 = (s_15.local[0] > 0.0f) ? metal::mkfloat3(0.002f, 1.0f, 0.19f) : metal::mkfloat3(1.0f, 0.007f, 0.002f);
            metal::float3 strip_2 = metal::mkfloat3(metal::max(0.0f, metal::abs(x_10 - 5.805f) - 1.355f), (s_15.local[1] - 0.08f) + (0.051f * (x_10 - 4.5f)), z_4 - 1.7f);
            metal::float3 _e1347 = color_2;
            color_2 = _e1347 + (((nav_1 * 0.115f) * metal::exp(-(metal::dot(tip_2, tip_2)) * 5.0f)) + (metal::mkfloat3(0.001f, 0.012f, 0.014f) * metal::exp(-(metal::dot(strip_2, strip_2)) * 12.0f)));
        }
        if ((z_4 > 5.8f) && (x_10 < 2.4f)) {
            metal::float3 hot_2 = metal::mkfloat3(x_10 - 0.925f, s_15.local[1], z_4 - 7.09f);
            float _e1373 = g.power.z;
            metal::float3 _e1375 = color_2;
            color_2 = _e1375 + ((metal::mkfloat3(0.055f, 0.012f, 0.002f) * metal::exp(-(metal::dot(hot_2, hot_2)) * 1.63f)) * _e1373);
        }
        if (metal::abs(s_15.paint.w - 10.0f) < 0.2f) {
            color_2 = s_15.paint.xyz * 0.21f;
        }
        if (metal::abs(s_15.paint.w - 11.0f) < 0.2f) {
            color_2 = s_15.paint.xyz * 2.3f;
        }
        if (metal::abs(s_15.paint.w - 4.0f) < 0.2f) {
            metal::float3 _e1406 = c_7;
            color_2 = 3.7f * _e1406;
        }
    }
    bool _e1409 = at_night(g);
    if ((!(_e1409) && (metal::abs(s_15.paint.w - 4.0f) < 0.2f)) || (metal::abs(s_15.paint.w - 6.0f) < 0.2f)) {
        metal::float3 _e1427 = c_7;
        float _e1432 = g.eye.w;
        metal::float3 _e1444 = color_2;
        color_2 = _e1444 + (_e1427 * (2.0f + (3.0f * metal::pow(metal::max(0.0f, metal::sin(_e1432 * 6.28f)), 20.0f))));
    }
    if ((s_15.part == 9.0f) && ((s_15.paint.w == 9.0f) || (s_15.paint.w == 12.0f))) {
        float heat_1 = g.power.z;
        metal::float2 local_11 = metal::mkfloat2(x_10 - 0.925f, s_15.local[1]);
        float _e1474 = g.eye.w;

        float bar_1 = metal::abs(local_11.y + (0.019 * metal::sin((local_11.x * 6.0) + (_e1474 * 4.0))));

        float hot_3 = ((1.0 - metal::smoothstep(0.02, 0.26, bar_1)) * (1.0 - (0.56 * metal::smoothstep(0.32, 0.65, metal::abs(local_11.x)))));
        float _e1528 = g.eye.w;
        float _e1534 = noise((local_11 * metal::mkfloat2(17.0f, 4.0f)) + (_e1528 * metal::mkfloat2(0.7f, 8.0f)), noise_tex, repeat_samp);
        bool inner_3 = s_15.paint.w == 9.0f;
        metal::float3 ramp_1 = metal::mix(metal::mkfloat3(1.0f, 0.05f, 0.008f), metal::mkfloat3(1.0f, 0.42f, 0.081f), hot_3);
        float sideFade_1 = 1.0f - (0.9f * metal::smoothstep(0.49f, 0.706f, metal::abs(local_11.x)));
        float gain_1 = (inner_3 ? (0.036f + ((2.16f * hot_3) * hot_3)) : (0.01f + (0.058f * hot_3))) * (0.56f + (0.65f * _e1534));
        float glint_4 = 1.0f - metal::smoothstep(0.13f, 0.225f, bar_1);
        metal::float3 _e1577 = c_7;
        metal::float3 reflected_2 = (_e1577 * ((fill_6 + (key_5 * 0.07f)) + metal::mkfloat3(0.09f))) * (inner_3 ? 0.28f : (0.47f + (glint_4 * 0.85f)));
        float ember_1 = metal::smoothstep(0.1f, 0.32f, bar_1) * (0.69f + (0.31f * _e1534));
        float line_4 = 1.0f - metal::smoothstep(0.19f, 0.46f, metal::abs(local_11.x));
        metal::float3 _e1607 = color_2;
        bool _e1610 = at_night(g);
        color_2 = (_e1610 ? (_e1607 * 0.14f) : reflected_2) + (((ramp_1 * heat_1) * gain_1) * sideFade_1);
        if (!(inner_3)) {
            float depth_8 = (z_4 + (0.17f * metal::abs(local_11.x))) + (0.032f * (_e1534 - 0.5f));
            float recess_1 = 1.0f - metal::smoothstep(0.49f, 0.73f, metal::abs(local_11.x));
            float rail_1 = 1.0f - metal::smoothstep(0.18f, 0.23f, bar_1);
            float hotEdge_1 = 1.0f - metal::smoothstep(6.51f, 6.96f, depth_8);
            float _e1648 = sq((depth_8 - 6.65f) * 10.1f);
            float thinCore_1 = metal::exp(-(_e1648)) * recess_1;
            metal::float3 coreColor_1 = metal::mix(metal::mkfloat3(0.74f, 0.026f, 0.005f), metal::mkfloat3(1.0f, 0.243f, 0.014f), thinCore_1);
            bool _e1667 = at_night(g);
            metal::float3 _e1677 = color_2;
            color_2 = _e1677 + ((((heat_1 * coreColor_1) * ember_1) * ((hotEdge_1 * 0.33f) + (thinCore_1 * (_e1667 ? 0.62f : 1.63f)))) * (0.76f + (line_4 * 0.5f)));
            metal::float3 _e1690 = color_2;
            color_2 = _e1690 + (((((heat_1 * rail_1) * hotEdge_1) * metal::mkfloat3(0.51f, 0.097f, 0.008f)) * (0.54f + _e1534)) * sideFade_1);
        }
    }
    float _e1695 = g.aero.x;
    float _e1699 = g.pulse.x;
    float _e1703 = g.pulse.y;
    if (metal::max(_e1695, metal::max(_e1699, _e1703)) > 0.007f) {
        metal::float4 _e1711 = g.eye;
        MistPixel _e1718 = mist_volume(-(v_43), metal::length(_e1711.xyz - s_15.p), s_15.clip.xy, g, noise_tex, repeat_samp);
        metal::float3 _e1719 = color_2;
        color_2 = metal::mix(_e1719, _e1718.color.xyz, _e1718.color.w);
    }
    metal::float3 _e1725 = color_2;
    metal::float4 _e1726 = tonemap(_e1725);
    return skin_fsOutput { _e1726 };
}


struct covered_vsInput {
    metal::float4 rect;
};
struct covered_vsOutput {
    metal::float4 member_48;
};
inline covered_vsOutput covered_vs(
  covered_vsInput varyings_48
, uint i_5
) {
    const auto rect = varyings_48.rect;
    metal::float2 _e4 = corner(i_5);
    metal::float2 p_92 = metal::select(rect.xy, rect.zw, _e4 > metal::mkfloat2(0.0f));
    return covered_vsOutput { metal::mkfloat4(p_92, 1.0f, 1.0f) };
}


struct covered_fsOutput {
    metal::float4 member_49;
};
inline covered_fsOutput covered_fs(
) {
    return covered_fsOutput { metal::mkfloat4(0.0f, 0.0f, 0.0f, 0.0f) };
}


struct facade_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct facade_fsOutput {
    metal::float4 member_50;
};
inline facade_fsOutput facade_fs(
  facade_fsInput varyings_50
, metal::float4 clip_26
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_16 = { clip_26, varyings_50.p, varyings_50.n, varyings_50.paint, varyings_50.local, varyings_50.part, varyings_50.occlusion };
    Surface f_2 = {};
    f_2 = s_16;
    f_2.part = 3.5f;
    Surface _e4 = f_2;
    metal::float4 _e5 = f1_landscape(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return facade_fsOutput { _e5 };
}


struct facade_clip_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct facade_clip_fsOutput {
    metal::float4 member_51;
};
inline facade_clip_fsOutput facade_clip_fs(
  facade_clip_fsInput varyings_51
, metal::float4 clip_27
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_17 = { clip_27, varyings_51.p, varyings_51.n, varyings_51.paint, varyings_51.local, varyings_51.part, varyings_51.occlusion };
    Surface f_3 = {};
    float _e6 = g.origin.y;
    if ((s_17.p.y + _e6) < 0.0f) {
        metal::discard_fragment();
    }
    f_3 = s_17;
    f_3.part = 3.5f;
    Surface _e13 = f_3;
    metal::float4 _e14 = landscape(_e13, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return facade_clip_fsOutput { _e14 };
}


struct terrain_fsInput {
    metal::float3 p;
    metal::float3 n;
    metal::float4 paint;
    metal::float3 local;
    float part;
    metal::float2 occlusion;
};
struct terrain_fsOutput {
    metal::float4 member_52;
};
inline terrain_fsOutput terrain_fs(
  terrain_fsInput varyings_52
, metal::float4 clip_28
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_18 = { clip_28, varyings_52.p, varyings_52.n, varyings_52.paint, varyings_52.local, varyings_52.part, varyings_52.occlusion };
    Surface f_4 = {};
    f_4 = s_18;
    f_4.part = 0.0f;
    Surface _e4 = f_4;
    metal::float4 _e5 = landscape(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return terrain_fsOutput { _e5 };
}

// ---- X2 begin (F above is untouched) ----
inline metal::float4 x2_landscape(
    Surface s_22,
    metal::float3 x2_normal,
    float x2_footprint,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_27 = {};
    float vis_3 = 0.0f;
    float jet_1 = 1.0f;
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::mkfloat3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
    float exposed = 1.0f;
    metal::float3 reflectedSky = metal::mkfloat3(0.0f);
    float contact_1 = 1.0f;
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_72 = (s_22.part == 3.5f) ? (s_22.local + (_e5.xyz + _e9.xyz)) : s_22.local;
    metal::float3 _e22 = x2_normal;
    n_27 = _e22;
    metal::float4 _e27 = g.eye;
    float dist_16 = metal::length(s_22.p - _e27.xyz);
    metal::float3 _e44 = n_27;
    if ((((s_22.part == 3.5f) && (s_22.paint.w >= 53.9f)) && (s_22.paint.w < 60.1f)) && (metal::dot(_e44, s_22.local) > 0.0f)) {
        metal::float3 _e50 = n_27;
        n_27 = -(_e50);
    }
    float footprint_1 = x2_footprint;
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
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::mkfloat4(0.106f, 0.069f, 0.043f, 0.026f), metal::mkfloat4(0.198f, 0.276f, 0.236f, 0.406f), metal::mkfloat4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mkfloat4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mkfloat2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::mkfloat2(-0.31f, 0.24f) * _e329)) / metal::mkfloat2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::mkfloat2(0.27f, -0.11f) * _e347)) / metal::mkfloat2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mkfloat3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mkfloat3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mkfloat3(0.33f, 0.155f, 0.147f), metal::mkfloat3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mkfloat3(0.172f, 0.157f, 0.118f), metal::mkfloat3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mkfloat3(0.009f, 0.033f, 0.046f), metal::mkfloat3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mkfloat3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise((p_72.xz * 0.087f) + (0.08f * metal::mkfloat2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise((p_72.xz - advect) * metal::mkfloat2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::mkfloat2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise((p_72.xz * 0.54f) + metal::mkfloat2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mkfloat3(0.5f, 0.36f, 0.51f);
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
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mkfloat2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mkfloat2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mkfloat2(1.04f, 0.41f));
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
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mkfloat2(3276.0f, -4989.0f) : (east_1 ? metal::mkfloat2(9048.0f, -4722.0f) : (upper_2 ? metal::mkfloat2(5071.0f, -7345.0f) : metal::mkfloat2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mkfloat2(0.9f, 0.436f) : (east_1 ? metal::mkfloat2(0.841f, 0.541f) : (upper_2 ? metal::mkfloat2(0.982f, 0.189f) : metal::mkfloat2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04f) + metal::mkfloat3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::mkfloat2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::mkfloat2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::mkfloat2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mkfloat3(0.037f, 0.144f, 0.165f), metal::mkfloat3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mkfloat3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16f) + metal::mkfloat2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mkfloat3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mkfloat3(1.03f, 0.67f, 0.84f);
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
                metal::float3 _e1040 = runway(metal::mkfloat3(0.0f), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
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
            float _e1088 = fbm((p_72.xz + metal::mkfloat2(p_72.y * 0.21f, p_72.y * 0.14f)) * 0.026f, noise_tex, repeat_samp);
            float _e1092 = n_27.y;
            float rock_3 = metal::smoothstep(0.196f, 0.517f, (1.0f - _e1092) + (0.16f * _e1088));
            float _e1102 = fbm(p_72.xz * 0.0031f, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::mkfloat3(0.067f, 0.133f, 0.047f), metal::mkfloat3(0.36f, 0.32f, 0.137f), _e1102 * _e1102);
            c_23 = metal::mix(fields, metal::mkfloat3(0.013f, 0.066f, 0.042f), metal::smoothstep(0.46f, 0.66f, (_e1088 * 0.41f) + (_e1102 * 0.59f)));
            metal::float3 _e1126 = c_23;
            c_23 = metal::mix(_e1126, metal::mkfloat3(0.148f, 0.136f, 0.115f) * (0.53f + (_e1088 * 0.97f)), rock_3);
            metal::float3 _e1146 = c_23;
            c_23 = metal::mix(metal::mkfloat3(0.61f, 0.467f, 0.261f) * (0.79f + (0.26f * _e1088)), _e1146, metal::smoothstep(0.55f, 5.8f, p_72.y + (2.0f * _e1102)));
            float _e1173 = fbm(metal::mkfloat2((p_72.x * 0.031f) + (p_72.z * 0.026f), (p_72.y * 0.064f) + (metal::sin(p_72.z * 0.004f) * 0.66f)), noise_tex, repeat_samp);
            float _e1186 = fbm(metal::mkfloat2((p_72.z + (p_72.x * 0.67f)) * 0.018f, (p_72.y * 0.009f) + _e1102), noise_tex, repeat_samp);
            float _e1204 = fbm(metal::mkfloat2((p_72.x - p_72.z) * 0.02f, ((p_72.y + (p_72.x * 0.037f)) + (p_72.z * 0.17f)) * 0.151f), noise_tex, repeat_samp);
            metal::float3 _e1212 = c_23;
            c_23 = _e1212 * ((0.4f + (_e1088 * 0.45f)) + (_e1173 * 0.27f));
            metal::float3 _e1223 = c_23;
            c_23 = _e1223 * metal::mix(1.0f, (0.49f + (_e1186 * 0.52f)) + (_e1204 * 0.44f), rock_3);
            float _e1228 = n_27.y;
            float grove = ((1.0f - metal::smoothstep(0.31f, 0.58f, 1.0f - _e1228)) * metal::smoothstep(15.0f, 100.0f, p_72.y)) * (1.0f - metal::smoothstep(760.0f, 1190.0f, p_72.y));
            metal::float3 _e1246 = c_23;
            float _e1254 = noise(p_72.xz * 0.25f, noise_tex, repeat_samp);
            c_23 = metal::mix(_e1246, metal::mkfloat3(0.013f, 0.067f, 0.034f) * (0.48f + (_e1254 * 0.91f)), grove * metal::smoothstep(0.32f, 0.65f, _e1102));
            float _e1283 = fbm(metal::mkfloat2((((p_72.x * 0.75f) - p_72.z) * 0.0065f) + (_e1102 * 0.82f), (p_72.y + (p_72.z * 0.26f)) * 0.019f), noise_tex, repeat_samp);
            float _e1289 = noise((p_72.xz * 0.134f) + metal::mkfloat2(_e1102), noise_tex, repeat_samp);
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
                    metal::float3 gravel = metal::mix(metal::mkfloat3(0.14f, 0.127f, 0.095f), metal::mkfloat3(0.32f, 0.285f, 0.216f), _e1395);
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
                metal::float2 dunes = _e1517 * metal::mkfloat2(0.57f, 2.29f);
                float _e1528 = noise(dunes * 0.077f, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07f * _e1399)) + (_e1528 * 6.42f));
                float _e1536 = noise(p_72.xz * 7.25f, noise_tex, repeat_samp);
                float close = 1.0f - metal::smoothstep(0.08f, 0.41f, footprint_1);
                float grain_4 = ((0.28f * (_e1536 - 0.5f)) - (0.33f * metal::smoothstep(0.83f, 0.97f, _e1536))) * close;
                float line_1 = 0.16f * metal::smoothstep(0.66f, 0.81f, _e1395);
                metal::float3 _e1576 = c_23;
                c_23 = _e1576 * (1.0f + ((beach * ((((0.064f * dune) + grain_4) + (0.14f * (_e1399 - 0.5f))) - line_1)) * (1.0f - metal::smoothstep(430.0f, 740.0f, dist_16))));
                metal::float3 _e1584 = c_23;
                c_23 = _e1584 + ((metal::mkfloat3(0.004f, 0.012f, 0.02f) * beach) * tide);
            }
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68f, 0.95f, _e1589) * metal::smoothstep(2.0f, 8.0f, p_72.y)) * (1.0f - metal::smoothstep(670.0f, 1010.0f, p_72.y));
            metal::float2 _e1605 = rotate(p_72.xz, 0.417f);
            float _e1612 = noise((_e1605 * metal::mkfloat2(0.064f, 0.48f)) + metal::mkfloat2(_e1283), noise_tex, repeat_samp);
            float _e1619 = noise((_e1605 * 0.109f) + metal::mkfloat2(_e1399 * 0.24f), noise_tex, repeat_samp);
            float _e1624 = noise(_e1605 * metal::mkfloat2(0.61f, 1.31f), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43f, 0.8f, ((0.41f * _e1102) + (0.35f * _e1619)) + (0.24f * _e1399));
            metal::float3 turf = metal::mix(metal::mkfloat3(0.041f, 0.088f, 0.034f), metal::mkfloat3(0.252f, 0.2f, 0.091f), fieldWear);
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
            c_23 = metal::mix(_e1699, metal::mkfloat3(0.029f, 0.086f, 0.024f) * (0.66f + (0.72f * _e1619)), (_e1685.z * lotMask) * 0.93f);
            if (_e1685.y > 0.0f) {
                metal::float2 slab_2 = p_72.xz / metal::mkfloat2(3.6f);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::mkfloat2(0.5f)) * 3.6f;
                float cut_2 = (1.0f - metal::smoothstep(0.009f, 0.024f + (footprint_1 * 0.45f), metal::min(joint_6.x, joint_6.y))) * (1.0f - metal::smoothstep(0.05f, 0.47f, footprint_1));
                float _e1753 = noise(metal::floor(slab_2 + metal::mkfloat2(0.5f)), noise_tex, repeat_samp);
                metal::float3 cement = metal::mkfloat3(0.272f, 0.264f, 0.244f) * (((0.73f + (0.18f * _e1753)) + (0.32f * _e1624)) - (0.29f * cut_2));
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
                            float _e2007 = noise3_((p_72 * 0.416f) + metal::mkfloat3(shelf_1 * 5.0f), noise_tex, repeat_samp);
                            float _e2015 = noise3_((p_72 * metal::mkfloat3(0.95f, 3.0f, 1.4f)) + metal::mkfloat3(_e2007), noise_tex, repeat_samp);
                            float _e2018 = noise3_(p_72 * 5.1f, noise_tex, repeat_samp);
                            float _e2022 = n_27.y;
                            float _e2023 = sat(_e2022);
                            float moss = metal::smoothstep(0.63f, 0.98f, _e2015 + (0.25f * _e2023)) * metal::smoothstep(0.67f, 1.7f, p_72.y);
                            metal::float3 _e2034 = surface_swell(p_72.xz, g);
                            float _e2043 = noise(p_72.xz * 0.71f, noise_tex, repeat_samp);
                            float waterline = ((_e2034.x * 0.36f) + 0.63f) + (0.32f * _e2043);
                            float damp = 1.0f - metal::smoothstep(waterline - 0.19f, waterline + 0.55f, p_72.y);
                            metal::float3 lichen = metal::mkfloat3(0.203f, 0.227f, 0.06f) * (0.56f + (0.51f * _e2018));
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
                            c_23 = metal::mix(_e2098, ((_e2099 * 0.54f) + metal::mkfloat3(0.01f, 0.026f, 0.026f)) + (((_e2107 * 0.37f) * spec) * _e2111), damp);
                        } else {
                            if (s_22.part == 85.0f) {
                                metal::float2 line_2 = metal::mkfloat2(metal::dot(p_72.xz, metal::mkfloat2(0.487f, 0.81f)), p_72.y);
                                float wood_2 = 1.0f - metal::smoothstep(0.005f, 0.028f + footprint_1, metal::abs(metal::fract(line_2.y * 6.0f) - 0.5f));
                                float _e2145 = noise(metal::mkfloat2(line_2.x * 1.45f, line_2.y * 22.0f), noise_tex, repeat_samp);
                                float _e2149 = noise(p_72.xz * 0.33f, noise_tex, repeat_samp);
                                metal::float3 _e2166 = c_23;
                                c_23 = _e2166 * (((0.76f + (0.26f * _e2149)) + (0.22f * _e2145)) - ((0.23f * wood_2) * (1.0f - metal::smoothstep(0.021f, 0.22f, footprint_1))));
                                float _e2169 = n_27.y;
                                if ((_e2169 > 0.87f) && (p_72.x < -7800.0f)) {
                                    metal::float2 boards = metal::mkfloat2(p_72.x, p_72.z) * metal::mkfloat2(0.415f, 4.7f);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::mkfloat2(0.5f));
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
                                        metal::float2 uv_26 = metal::mkfloat2(metal::dot(p_72.xz, metal::normalize(metal::mkfloat2(_e2585, -(_e2587)) + metal::mkfloat2(0.00001f))) * (0.254f + (0.09f * k_10)), p_72.y * 0.292f);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::mkfloat2(0.5f));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127f, 0.003f, 0.35f);
                                        metal::float2 mask_5 = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.416f, 0.32f) - metal::mkfloat2(radius_4), metal::mkfloat2(0.416f, 0.32f) + metal::mkfloat2(radius_4), brick_1);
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
                                        metal::float3 paneColor = (metal::mkfloat3(0.022f, 0.052f, 0.079f) + (_e2671 * (0.086f + (0.11f * k_10)))) + metal::mkfloat3(0.082f * metal::mix(_e2679, 0.5f, blur_2));
                                        float stripe_1 = 1.0f - metal::smoothstep(0.19f, 0.22f, metal::abs(metal::fract((p_72.y * 0.028f) + k_10) - 0.5f));
                                        metal::float3 _e2699 = c_23;
                                        c_23 = (metal::mix(_e2699, paneColor, window_1) * (0.8f + (0.2f * metal::smoothstep(8.0f, 62.0f, p_72.y)))) * (1.0f - (0.153f * stripe_1));
                                        if (k_10 < 0.21f) {
                                            metal::float3 _e2721 = c_23;
                                            c_23 = _e2721 * metal::mkfloat3(1.38f, 0.88f, 0.71f);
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
                                                float tire_1 = metal::length((p_72.xz - metal::mkfloat2(1316.0f, 6436.0f)) * metal::mkfloat2(0.92f, 1.0f));
                                                float _e2777 = curb_line(metal::abs(tire_1 - 26.0f) - 0.98f, 0.171f, footprint_1);
                                                float turn = _e2777 * (1.0f - metal::smoothstep(0.19f, 1.06f, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0f, 27.0f, metal::length((p_72.xz - metal::mkfloat2(1314.5f, 6425.0f)) * metal::mkfloat2(0.77f, 1.45f)));
                                                metal::float3 _e2812 = c_23;
                                                c_23 = _e2812 * ((((0.938f + (0.118f * _e2752)) - (0.235f * stains)) - (0.175f * turn)) * (0.76f + (0.24f * apron_ao)));
                                            }
                                        } else {
                                            if (s_22.part == 8.0f) {
                                                metal::float2 plane = metal::mkfloat2(p_72.x + p_72.z, p_72.y);
                                                metal::float2 pane = metal::fract(plane * metal::mkfloat2(0.374f, 0.323f));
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
                                                metal::float2 parallax = plane - (metal::mkfloat2(ray_14.x + ray_14.z, ray_14.y) * 1.46f);
                                                metal::float2 room_1 = metal::floor(parallax * metal::mkfloat2(0.078f, 0.233f));
                                                float _e2884 = noise(room_1 + metal::mkfloat2(1.7f), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27f, 0.76f, _e2884);
                                                float shade_6 = metal::fract(parallax.y * 0.233f);
                                                metal::float3 inside = metal::mix(metal::mkfloat3(0.022f, 0.044f, 0.058f), metal::mkfloat3(0.198f, 0.161f, 0.12f), blinds) * (0.51f + (0.47f * shade_6));
                                                float _e2910 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82f, 0.965f, shade_6) * (0.16f + (0.84f * (1.0f - _e2910)));
                                                c_23 = metal::mix(inside + (metal::mkfloat3(0.63f, 0.415f, 0.179f) * lamps_1), _e2852, 0.64f + (0.36f * oblique));
                                                metal::float3 _e2929 = c_23;
                                                c_23 = metal::mix(_e2929, metal::mkfloat3(0.174f, 0.219f, 0.241f), trim);
                                                metal::float3 _e2935 = c_23;
                                                metal::float3 _e2937 = fog(_e2935, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e2938 = tonemap(_e2937);
                                                return _e2938;
                                            } else {
                                                if (s_22.part == 9.0f) {
                                                    float corrugation = metal::cos((p_72.x + p_72.z) * 15.6f) * (1.0f - metal::smoothstep(0.125f, 0.46f, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_72.y * 0.338f) - 0.5f);
                                                    float _e2970 = noise(metal::mkfloat2((p_72.x + p_72.z) * 0.45f, p_72.y * 0.04f), noise_tex, repeat_samp);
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

// X2 · single-pass deferred facade. Appended to an unmodified F library by gen.py.
// Attachments 1.. are memoryless and die with this pass. color(0) is F's scene target.
// Owner = stencil 1 (facade) / 0 (every other opaque draw).
// Every opaque pipeline writes every attachment. A shader that skips one counts as write
// masking and weakens hidden surface removal (WWDC20-10632), so gen.py also emits x2_<fs>60/24
// for the other opaque fragments: F's body, plus zeros in 1..4.
struct X2View { metal::float4 right, up, look; };  // xyz scaled so local = t*(look + ndc.x*right + ndc.y*up)

//X2_CODEC_BEGIN
inline metal::float2 x2_fold(metal::float3 n) {
    metal::float2 q = n.xy / (metal::abs(n.x) + metal::abs(n.y) + metal::abs(n.z));
    metal::float2 s = metal::select(metal::mkfloat2(-1.0f), metal::mkfloat2(1.0f), q >= metal::mkfloat2(0.0f));
    return (n.z >= 0.0f) ? q : ((metal::mkfloat2(1.0f) - metal::abs(q.yx)) * s);
}
inline metal::float3 x2_unfold(metal::float2 q) {
    metal::float3 n = metal::mkfloat3(q, (1.0f - metal::abs(q.x)) - metal::abs(q.y));
    metal::float2 s = metal::select(metal::mkfloat2(-1.0f), metal::mkfloat2(1.0f), q >= metal::mkfloat2(0.0f));
    return metal::normalize((n.z >= 0.0f) ? n : metal::mkfloat3((metal::mkfloat2(1.0f) - metal::abs(q.yx)) * s, n.z));
}
//X2_CODEC_END

struct X2G60 {                              // 56 B + color0 4 B = 60 B per pixel, all values as F computed them
    metal::float4 a;           // s.p, footprint
    metal::float4 b;           // s.local, raw paint.w (never rint)
    metal::float4 c;           // district_normal result, paint.r
    metal::float2 d;           // paint.gb
};
struct X2G24 {                              // 20 B + 4 B = 24 B per pixel, lossy
    float t;                   // R32Float   distance along the view axis
    float raw;                 // R32Float   raw paint.w
    metal::float4 tint;        // RGBA16Float paint.rgb, footprint
    metal::float2 n;           // RG16Snorm  octahedral normal
};
struct X2Out60 { metal::float4 scene; metal::float4 a; metal::float4 b; metal::float4 c; metal::float2 d; };
struct X2Out24 { metal::float4 scene; float t; float raw; metal::float4 tint; metal::float2 n; };
inline X2Out60 x2_other60(metal::float4 c) { return X2Out60 { c, metal::mkfloat4(0.0f), metal::mkfloat4(0.0f), metal::mkfloat4(0.0f), metal::mkfloat2(0.0f) }; }
inline X2Out24 x2_other24(metal::float4 c) { return X2Out24 { c, 0.0f, 0.0f, metal::mkfloat4(0.0f), metal::mkfloat2(0.0f) }; }
struct X2Screen { metal::float4 pos; };

inline Surface x2_surface(facade_fsInput v, metal::float4 clip) {
    return Surface { clip, v.p, v.n, v.paint, v.local, 3.5f, v.occlusion };
}
inline float x2_foot(metal::float3 local) { return metal::max(0.01f, metal::length(metal::fwidth(local))); }

inline X2Out60 x2_store60(facade_fsInput v, const Globals& g) {
    metal::float3 n = district_normal(v.n, v.local, true, g);
    return X2Out60 { metal::mkfloat4(0.0f), metal::mkfloat4(v.p, x2_foot(v.local)), metal::mkfloat4(v.local, v.paint.w), metal::mkfloat4(n, v.paint.x), v.paint.yz };
}
inline X2Out24 x2_store24(facade_fsInput v, const Globals& g, const X2View& view) {
    metal::float3 n = district_normal(v.n, v.local, true, g);
    return X2Out24 { metal::mkfloat4(0.0f), metal::dot(v.local, view.look.xyz), v.paint.w, metal::mkfloat4(v.paint.xyz, x2_foot(v.local)), x2_fold(n) };
}
inline X2Screen x2_screen(uint i) {
    return X2Screen { metal::mkfloat4((i == 1u) ? 3.0f : -1.0f, (i == 2u) ? 3.0f : -1.0f, 0.0f, 1.0f) };
}

#define X2_RESOURCES \
  const Globals& g \
, metal::texture2d<float, metal::access::sample> noise_tex \
, metal::sampler repeat_samp \
, metal::texture2d<float, metal::access::sample> height_tex \
, metal::texture2d<float, metal::access::sample> twilight_map \
, metal::depth2d<float, metal::access::sample> shadow_tex \
, metal::sampler shadow_sampler \
, metal::texture2d<float, metal::access::sample> sky_volume \
, metal::depth2d<float, metal::access::sample> district_depth \
, const metal::float4* vehicleColors \
, metal::raytracing::primitive_acceleration_structure nativeVehicle \
, metal::raytracing::primitive_acceleration_structure nativeScene \
, const metal::float4* surfaceColors \
, metal::raytracing::primitive_acceleration_structure nativeRelief \
, metal::texture2d<float, metal::access::sample> ridge_mask \
, const metal::float4* blocks \
, metal::depth2d<float, metal::access::sample> leafDepth \
, const _mslBufferSizes& _buffer_sizes
#define X2_LIGHT(s, n, fp) x2_landscape(s, n, fp, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes)

inline facade_fsOutput x2_resolve60(X2Screen v, X2G60 q, X2_RESOURCES) {
    const Surface s = { v.pos, q.a.xyz, q.c.xyz, metal::mkfloat4(q.c.w, q.d, q.b.w), q.b.xyz, 3.5f, metal::mkfloat2(0.0f) };
    return facade_fsOutput { X2_LIGHT(s, q.c.xyz, q.a.w) };
}
inline facade_fsOutput x2_resolve24(X2Screen v, X2G24 q, const X2View& view, X2_RESOURCES) {
    metal::float2 ndc = ((v.pos.xy / g.size.xy) * metal::mkfloat2(2.0f, -2.0f)) + metal::mkfloat2(-1.0f, 1.0f);
    metal::float3 local = ((view.look.xyz + (view.right.xyz * ndc.x)) + (view.up.xyz * ndc.y)) * q.t;
    metal::float3 n = x2_unfold(q.n);
    const Surface s = { v.pos, local + g.eye.xyz, n, metal::mkfloat4(q.tint.xyz, q.raw), local, 3.5f, metal::mkfloat2(0.0f) };
    return facade_fsOutput { X2_LIGHT(s, n, q.tint.w) };
}
// Fixed-cost control: same store, stencil, screen draw and attachment reads, no lighting. Never shown.
inline facade_fsOutput x2_empty60(X2Screen v, X2G60 q) {
    return facade_fsOutput { metal::mkfloat4(q.c.w, q.d, 1.0f) + (metal::mkfloat4(q.a.w + q.b.w) * 0.0000001f) };
}

// F opaque fragments with every attachment written
inline X2Out60 x2_air_fs60(
  air_fsInput varyings_13
, metal::float4 clip_9

, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_2 = { clip_9, varyings_13.p, varyings_13.n, varyings_13.paint, varyings_13.local, varyings_13.part, varyings_13.occlusion };
    float sunMask = 1.0f;
    float vis = 0.0f;
    metal::float3 c = {};
    metal::float3 c_1 = {};

    float chrome = 0.0f;
    metal::float3 env = {};
    metal::float3 color = {};
    metal::float3 p_80 = s_2.local;
    float x_8 = metal::abs(s_2.local[0]);
    float z_3 = s_2.local[2];
    metal::float4 _e7 = g.eye;
    metal::float3 v_37 = metal::normalize(_e7.xyz - s_2.p);
    metal::float3 _e13 = metal::dfdx(s_2.p);
    metal::float3 _e15 = metal::dfdy(s_2.p);
    metal::float3 normal_5 = (metal::length(s_2.n) > 0.1f) ? metal::normalize(s_2.n) : metal::normalize(metal::cross(_e13, _e15));
    metal::float3 n_35 = (metal::dot(normal_5, v_37) > 0.0f) ? normal_5 : -(normal_5);
    bool _e30 = no_direct_sun(g);
    metal::float4 _e33 = g.sun;
    metal::float3 l_5 = _e33.xyz;
    float _e36 = sat(metal::dot(n_35, l_5));
    bool _e38 = at_night(g);
    float nl_2 = (_e30 && !(_e38)) ? 0.0f : _e36;
    if (!(_e30)) {
        float _e48 = fuselage_sun(s_2.p, n_35, nl_2, g, shadow_tex, shadow_sampler);
        sunMask = _e48;
        float _e49 = sunMask;
        float _e53 = g.atmosphere.z;
        metal::float4 _e61 = g.origin;
        float _e65 = sun_visibility(_e61.xyz + s_2.p, g, noise_tex, repeat_samp);
        vis = (_e49 * (1.0f - (0.96f * _e53))) * _e65;
        float _e70 = g.optics.x;
        if (_e70 > 0.5f) {
            metal::float4 _e76 = g.origin;
            float _e80 = town_sun(s_2.p + _e76.xyz, 0.0f, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e81 = vis;
            vis = _e81 * _e80;
        } else {
            float _e84 = district_shadow(s_2.p, g, shadow_sampler, district_depth);
            float _e85 = vis;
            vis = _e85 * _e84;
        }
    }
    float _e96 = g.climate.x;
    float _e97 = sat(_e96);
    float evening = (1.0f - metal::smoothstep(0.16f, 0.58f, l_5.y)) * (1.0f - (0.74f * _e97));
    metal::float3 r_15 = metal::reflect(-(v_37), n_35);
    float _e106 = sat(metal::dot(n_35, v_37));
    if (s_2.part >= 20.0f) {
        metal::float3 base_6 = s_2.paint.xyz * s_2.paint.xyz;
        if (s_2.paint.w > 2.5f) {
            metal::float4 _e123 = tonemap(s_2.paint.xyz * 1.6f);
            return x2_other60(_e123);
        }
        bool metal_1 = s_2.paint.w > 0.5f;
        bool lens = s_2.paint.w > 1.5f;
        float hemi = 0.32f + (0.2f * n_35.y);
        float _e148 = g.sun.w;
        metal::float3 key_2 = metal::mix(metal::mkfloat3(1.1f, 0.61f, 0.32f), metal::mkfloat3(1.19f, 1.11f, 1.0f), _e148);
        float fresnel_4 = metal::pow(1.0f - _e106, 4.0f);
        float _e155 = sat(metal::dot(r_15, l_5));
        float _e160 = vis;
        float spec_1 = metal::pow(_e155, metal_1 ? 95.0f : 28.0f) * _e160;
        metal::float3 _e162 = late_fill(g);
        float _e170 = vis;
        c = (base_6 * (((_e162 * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * hemi) + ((key_2 * nl_2) * _e170))) + ((key_2 * spec_1) * (metal_1 ? 0.5f : 0.11f));
        float _e188 = sat(r_15.y + 0.2f);
        metal::float3 _e197 = c;
        c = _e197 + ((metal::mkfloat3(0.53f, 0.72f, 0.94f) * _e188) * ((fresnel_4 * 0.14f) + (lens ? 0.071f : 0.008f)));
        bool _e199 = at_night(g);
        if (_e199) {
            c = ((base_6 * metal::mkfloat3(0.022f, 0.034f, 0.065f)) * hemi) + (metal::mkfloat3(0.01f, 0.019f, 0.032f) * fresnel_4);
        }
        metal::float3 _e212 = c;
        metal::float4 _e213 = tonemap(_e212);
        return x2_other60(_e213);
    }
    bool alloy = metal::abs(s_2.paint.w - 2.0f) < 0.35f;
    bool glass_5 = s_2.part == 2.0f;
    bool panel = (s_2.part == 0.0f) && (s_2.paint.w < 2.5f);


    bool enamel = (s_2.paint.w < 1.5f);
    bool rubber_1 = metal::abs(s_2.paint.w - 7.0f) < 0.35f;
    bool aft = (s_2.part == 9.0f) || (s_2.part == 14.0f);
    float metal_2 = alloy ? 0.865f : (enamel ? 0.33f : 0.0f);
    c_1 = metal::pow(metal::max(s_2.paint.xyz, metal::mkfloat3(0.001f)), metal::mkfloat3(1.78f));

    float _e310 = metal::fwidth(s_2.local[0]);
    float _e314 = metal::fwidth(s_2.local[2]);

    bool fin = (s_2.local[1] > 0.84f) && (x_8 > 1.6f);
    bool wing = (s_2.local[1] < 0.44f) && (x_8 > 2.15f);
    float u_16 = x_8 - 1.33f;
    float chord_1 = (4.52f - (u_16 * 0.17f)) - z_3;
    float port_1 = fin ? s_2.local[1] : (x_8 + (s_2.local[1] * 0.36f));
    metal::float2 uv_30 = wing ? metal::mkfloat2((u_16 + (0.17f * z_3)) * 1.046f, chord_1 * 1.03f) : metal::mkfloat2(port_1 * 1.56f, (z_3 * 0.761f) - (0.17f * port_1));
    metal::float2 _e385 = metal::fwidth(uv_30);
    metal::float2 aa_7 = metal::max(metal::mkfloat2(0.001f), _e385);
    float detail_3 = 1.0f - metal::smoothstep(0.042f, 0.178f, metal::max(aa_7.x, aa_7.y));
    float _e398 = band(uv_30.x, 0.0027f, aa_7.x);
    float _e402 = band(uv_30.y, 0.0033f, aa_7.y);
    float seam_4 = metal::max(_e398, _e402);
    float _e409 = band(uv_30.x - 0.005f, 0.0025f, aa_7.x);
    float _e415 = band(uv_30.y - 0.006f, 0.0035f, aa_7.y);
    float bevel_1 = metal::max(_e409, _e415);
    float pitch_7 = uv_30.y * 10.0f;
    float _e425 = band(uv_30.x - 0.024f, 0.007f, aa_7.x);
    float _e430 = band(pitch_7, 0.064f, aa_7.y * 10.0f);
    float rivets = _e425 * _e430;
    float _e435 = noise(metal::floor(uv_30) * 0.41f, noise_tex, repeat_samp);
    float _e443 = noise(metal::mkfloat2(uv_30.x * 96.0f, uv_30.y * 13.0f), noise_tex, repeat_samp);
    if (panel) {
        float _e447 = c_1.x;
        float _e451 = c_1.z;
        bool bright = (_e447 > 0.25f) && (_e451 > 0.2f);
        if (bright && wing) {
            float stripe_2 = (z_3 - 1.62f) - ((x_8 - 4.0f) * 0.635f);
            if (metal::abs(stripe_2) < 0.47f) {
                c_1 = metal::mkfloat3(0.012f, 0.041f, 0.085f);
            }
            if (((metal::abs(stripe_2 - 0.065f) < 0.085f) || (metal::abs(stripe_2 - 0.68f) < 0.048f)) || (x_8 > 7.63f)) {
                c_1 = metal::mkfloat3(0.973f, 0.236f, 0.015f);
            }
            if ((metal::abs(stripe_2 + 0.527f) < 0.016f) || (metal::abs(x_8 - 7.449f) < 0.027f)) {
                chrome = 0.72f;
            }
        }
        if (fin) {
            float stripe_3 = s_2.local[1] + (0.206f * z_3);
            if (stripe_3 > 2.48f) {
                c_1 = metal::mkfloat3(0.012f, 0.032f, 0.069f);
            }
            if ((metal::abs(stripe_3 - 3.74f) < 0.163f) || (s_2.local[1] > 3.13f)) {
                c_1 = metal::mkfloat3(1.0f, 0.28f, 0.018f);
            }
            if (metal::abs(stripe_3 - 3.48f) < 0.044f) {
                c_1 = metal::mkfloat3(0.92f, 0.89f, 0.84f);
            }
            float hinge_3 = metal::abs((z_3 - 4.59f) - (0.317f * s_2.local[1]));
            metal::float3 _e551 = c_1;
            c_1 = _e551 * (1.0f - ((0.68f * (1.0f - metal::smoothstep(0.006f, 0.012f + aa_7.y, hinge_3))) * detail_3));
        }
        if ((bright && !(wing)) && !(fin)) {
            metal::float3 _e561 = c_1;
            c_1 = _e561 * metal::mkfloat3(0.845f, 0.923f, 0.972f);
            float copper = 1.0f - metal::smoothstep(0.026f, 0.032f + aa_7.y, metal::abs((x_8 - 0.812f) + (0.073f * z_3)));
            float enamel_arc = metal::smoothstep(2.32f, 3.25f, z_3) * (1.0f - metal::smoothstep(5.3f, 6.09f, z_3));
            metal::float3 _e585 = c_1;
            c_1 = metal::mix(_e585, metal::mkfloat3(0.836f, 0.231f, 0.055f), copper * enamel_arc);
        }
        metal::float3 _e592 = c_1;
        float _e597 = chrome;
        c_1 = metal::mix(_e592, metal::mkfloat3(0.31f, 0.36f, 0.408f), _e597);
        metal::float3 _e615 = c_1;
        c_1 = _e615 * ((1.0f + (0.105f * (_e435 - 0.5f))) + ((((0.156f * bevel_1) - (0.474f * seam_4)) - (0.504f * rivets)) * detail_3));
    }
    bool silver_1 = (alloy && (s_2.part == 1.0f)) && (z_3 < 6.51f);
    if (silver_1) {
        metal::float3 _e633 = c_1;
        c_1 = _e633 * metal::mix(metal::mkfloat3(0.893f, 0.957f, 1.08f), metal::mkfloat3(1.047f, 0.98f, 0.919f), _e435);
    }
    float _e635 = chrome;
    float _e637 = sat(metal_2 + _e635);
    float _e640 = c_1.y;
    float _e641 = sat(_e640);
    float satin = silver_1 ? (0.309f - (0.081f * _e641)) : 0.362f;

    float rough_3 = (glass_5 ? 0.143f : (rubber_1 ? 0.812f : (((alloy ? satin : 0.31f) + (0.094f * (_e435 - 0.5f))) + ((0.092f * (_e443 - 0.5f)) * detail_3))));
    metal::float3 _e670 = skyBase(r_15, g, noise_tex, repeat_samp, twilight_map);
    env = metal::mix(metal::mkfloat3(0.032f, 0.081f, 0.103f), _e670, metal::smoothstep(-0.22f, 0.103f, r_15.y));
    metal::float2 _e677 = marine_drift(g);
    metal::float2 drift_1 = _e677 * 0.00038f;
    float _e684 = noise((r_15.xz * 4.12f) - drift_1, noise_tex, repeat_samp);
    float _e693 = noise((r_15.xz * 11.4f) - (drift_1 * 2.76f), noise_tex, repeat_samp);
    float distant_1 = (0.39f * _e684) + (0.14f * _e693);
    float _e703 = sat(r_15.y * 12.0f);
    metal::float3 _e707 = env;
    env = _e707 + metal::mkfloat3((metal::smoothstep(0.21f, 0.464f, distant_1) * _e703) * 0.39f);
    metal::float3 _e723 = env;
    env = _e723 + (metal::mkfloat3(0.43f, 0.482f, 0.53f) * metal::exp(-(metal::abs(r_15.y - 0.044f)) * 18.0f));
    metal::float3 _e727 = c_1;
    metal::float3 f0_1 = metal::mix(metal::mkfloat3(0.044f), _e727, _e637);
    metal::float3 fs = f0_1 + ((metal::mkfloat3(1.0f) - f0_1) * metal::pow(1.0f - _e106, 5.0f));
    float _e743 = sat((n_35.y * 0.57f) + 0.5f);
    float _e744 = sunMask;
    float occluded_1 = (1.0f - _e744) * metal::smoothstep(0.018f, 0.161f, nl_2);
    metal::float3 _e751 = late_fill(g);
    metal::float3 fill_5 = (((_e751 * (0.087f + (0.246f * _e743))) * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * (1.0f - (0.31f * evening))) * (1.0f - (0.29f * occluded_1));
    metal::float3 _e772 = sunColor(g);
    float _e774 = vis;
    metal::float3 key_3 = ((_e772 * nl_2) * _e774) * (1.04f + (1.12f * evening));
    float _e782 = sat(metal::dot(r_15, l_5));
    float _e783 = vis;
    float blocked_2 = 1.0f - _e783;
    metal::float3 _e788 = env;
    metal::float3 _e789 = sunColor(g);
    env = metal::max(metal::mkfloat3(0.0f), _e788 - ((_e789 * blocked_2) * (((0.454f * metal::pow(_e782, 23.0f)) + (0.81f * metal::pow(_e782, 162.0f))) + (1.02f * metal::pow(_e782, 920.0f)))));
    metal::float3 _e817 = env;
    env = _e817 * ((1.0f - (0.38f * occluded_1)) * (1.0f - (0.27f * evening)));
    metal::float3 _e819 = c_1;
    color = (_e819 * (fill_5 + key_3)) * (1.0f - (_e637 * 0.69f));
    metal::float3 _e828 = env;
    metal::float3 _e835 = color;
    color = _e835 + ((_e828 * fs) * (0.94f - (0.36f * rough_3)));
    metal::float3 _e837 = brdf(n_35, v_37, l_5, rough_3, f0_1);
    metal::float3 _e841 = sunColor(g);
    float _e844 = vis;
    metal::float3 _e848 = color;
    color = _e848 + ((((metal::min(_e837, metal::mkfloat3(3.8f)) * _e841) * nl_2) * _e844) * 1.71f);
    if (enamel || alloy) {
        float coat_2 = 0.048f + (0.332f * metal::pow(1.0f - _e106, 3.0f));
        float _e860 = sat(metal::dot(r_15, l_5));
        float clear_4 = metal::pow(_e860, 249.0f);
        metal::float3 _e863 = env;
        metal::float3 _e866 = sunColor(g);
        float _e867 = vis;
        metal::float3 _e874 = color;
        color = _e874 + (coat_2 * ((_e863 * 0.78f) + (((_e866 * _e867) * clear_4) * 4.1f)));
    }
    if (aft && enamel) {
        float fold_4 = metal::abs(x_8 - 0.925f);
        float joint_7 = (z_3 + (0.722f * fold_4)) - (0.278f * metal::smoothstep(0.398f, 0.493f, fold_4));
        float contact_3 = metal::smoothstep(5.85f, 6.34f, joint_7);
        metal::float3 _e896 = color;
        color = _e896 * (1.0f - (0.42f * contact_3));
        float jointMark = 1.0f - metal::smoothstep(0.001f, 0.008f + aa_7.x, metal::abs(joint_7 - 6.177f));
        float hardware = 1.0f - metal::smoothstep(0.005f, 0.015f + aa_7.x, metal::length(metal::mkfloat2(joint_7 - 6.137f, (metal::fract((fold_4 * 8.45f) + 0.28f) * 0.119f) - 0.06f)));
        metal::float3 _e940 = color;
        color = _e940 * (1.0f - ((((0.24f * jointMark) + (0.32f * hardware)) * detail_3) * metal::smoothstep(0.17f, 0.28f, x_8)));
        float _e946 = band(z_3 * 0.938f, 0.0038f, aa_7.y);
        float _e954 = band((x_8 - (0.16f * z_3)) * 1.13f, 0.003f, aa_7.x);
        metal::float3 _e961 = color;
        color = _e961 * (1.0f - ((0.27f * metal::max(_e946, _e954)) * detail_3));
    }
    if (aft && alloy) {
        float grainMask = 1.0f - metal::smoothstep(0.006f, 0.037f, aa_7.x + aa_7.y);
        float _e977 = noise(metal::mkfloat2(x_8 * 81.0f, z_3 * 8.0f), noise_tex, repeat_samp);
        float _e987 = noise(metal::mkfloat2(x_8 * 33.0f, z_3 * 19.0f), noise_tex, repeat_samp);
        float brush_1 = 1.0f + (grainMask * ((0.37f * (_e977 - 0.5f)) + (0.134f * (_e987 - 0.5f))));
        float _e1001 = sat(r_15.y);
        float broad = ((0.16f + (0.37f * _e743)) + (0.23f * _e1001)) + (0.11f * metal::pow(1.0f - _e106, 2.0f));
        float _e1018 = sat(1.0f - metal::abs(r_15.y - 0.15f));
        float bandSky = metal::pow(_e1018, 8.0f);
        float brushedLight = (0.027f + (0.21f * bandSky)) * (0.18f + (0.82f * _e743));
        float seamShade = 1.0f - (0.24f * (1.0f - metal::smoothstep(0.017f, 0.093f, metal::abs(x_8 - 0.925f))));
        float _e1047 = noise(metal::mkfloat2(x_8 * 5.0f, z_3 * 11.0f), noise_tex, repeat_samp);
        float brushedWear = 0.83f + (0.17f * _e1047);
        float soot = 1.0f - (0.31f * metal::smoothstep(6.21f, 7.09f, z_3));
        metal::float3 skyLight = metal::mix(metal::mkfloat3(0.79f, 0.84f, 0.94f), metal::mkfloat3(1.0f, 0.97f, 0.89f), _e743);
        metal::float3 _e1068 = c_1;
        metal::float3 satinMetal = (((_e1068 * brush_1) * soot) * brushedWear) * ((broad * skyLight) + (key_3 * 0.38f));
        metal::float3 _e1080 = color;
        float _e1088 = c_1.y;
        color = satinMetal + (((brushedLight * skyLight) + (metal::min(metal::mkfloat3(0.42f), _e1080) * 0.16f)) * metal::smoothstep(0.03f, 0.19f, _e1088));
        metal::float3 _e1092 = color;
        color = _e1092 * seamShade;
        if (s_2.part == 9.0f) {
            float folded = metal::abs(x_8 - 0.925f);
            float border = metal::abs((z_3 + (0.46f * folded)) - 7.161f);
            float wear_1 = 1.0f - metal::smoothstep(0.01f, 0.13f, border);
            metal::float3 darken = metal::mix(metal::mkfloat3(0.75f, 0.69f, 0.63f), metal::mkfloat3(1.0f), metal::smoothstep(0.08f, 0.28f, border));
            metal::float3 _e1121 = color;
            float _e1127 = sat(nl_2 + 0.18f);
            float _e1132 = c_1.y;
            color = (_e1121 * darken) + metal::mkfloat3(((0.105f * wear_1) * _e1127) * metal::smoothstep(0.052f, 0.14f, _e1132));
        }
        if (s_2.local[1] < 0.0f) {
            metal::float3 _e1141 = color;
            color = _e1141 * 0.49f;
        }
        if ((s_2.part == 14.0f) && (x_8 < 0.23f)) {
            float groove = 1.0f - metal::smoothstep(0.004f, 0.016f + aa_7.x, metal::abs(x_8 - 0.059f));
            metal::float3 _e1164 = color;
            color = _e1164 * (1.0f - ((0.49f * groove) * detail_3));
        }
    }
    if (glass_5) {
        metal::float3 tint_9 = metal::mix(metal::mkfloat3(0.009f, 0.026f, 0.045f), metal::mkfloat3(0.126f, 0.086f, 0.044f), metal::pow(1.0f - _e106, 1.6f));
        metal::float3 _e1179 = env;
        float _e1194 = vis;
        float _e1197 = sat(metal::dot(r_15, l_5));
        color = (tint_9 + (_e1179 * (0.13f + (0.26f * metal::pow(1.0f - _e106, 2.0f))))) + ((metal::mkfloat3(0.95f, 0.56f, 0.22f) * _e1194) * metal::pow(_e1197, 356.0f));
    }
    bool _e1202 = at_night(g);
    if (_e1202) {
        float coat_3 = (0.024f + (0.033f * _e637)) + (0.084f * metal::pow(1.0f - _e106, 3.0f));
        metal::float4 _e1217 = g.origin;
        metal::float3 _e1224 = night_air_reflection(s_2.p + _e1217.xyz, n_35, r_15, metal::min(0.94f, rough_3 + 0.27f), g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float horizonBand = (metal::exp(-(metal::abs(r_15.y - 0.14f)) * 22.0f) * _e637) * _e743;
        float _e1241 = sat(metal::dot(n_35, metal::normalize(metal::mkfloat3(-0.68f, 0.76f, 0.14f))));
        float diffuse_1 = (0.042f + (0.33f * metal::pow(_e743, 4.0f))) + (0.67f * metal::pow(_e1241, 3.0f));
        metal::float3 _e1253 = c_1;
        metal::float3 _e1254 = c_1;
        metal::float3 finish_3 = metal::mix(_e1253, metal::mkfloat3(metal::dot(_e1254, metal::mkfloat3(0.21f, 0.72f, 0.07f))), 0.38f);
        color = (((finish_3 * metal::mkfloat3(0.021f, 0.026f, 0.034f)) * diffuse_1) + ((coat_3 * _e1224) / (metal::mkfloat3(1.0f) + (5.0f * _e1224)))) + (metal::mkfloat3(0.025f, 0.028f, 0.034f) * horizonBand);
        if ((x_8 > 3.8f) && (s_2.occlusion.x < 0.5f)) {
            metal::float3 tip_1 = metal::mkfloat3(x_8 - 7.956f, s_2.local[1] + 0.105f, z_3 - 1.94f);
            metal::float3 nav = (s_2.local[0] > 0.0f) ? metal::mkfloat3(0.002f, 1.0f, 0.19f) : metal::mkfloat3(1.0f, 0.007f, 0.002f);
            metal::float3 strip_1 = metal::mkfloat3(metal::max(0.0f, metal::abs(x_8 - 5.805f) - 1.355f), (s_2.local[1] - 0.08f) + (0.051f * (x_8 - 4.5f)), z_3 - 1.7f);
            metal::float3 _e1347 = color;
            color = _e1347 + (((nav * 0.115f) * metal::exp(-(metal::dot(tip_1, tip_1)) * 5.0f)) + (metal::mkfloat3(0.001f, 0.012f, 0.014f) * metal::exp(-(metal::dot(strip_1, strip_1)) * 12.0f)));
        }
        if ((z_3 > 5.8f) && (x_8 < 2.4f)) {
            metal::float3 hot = metal::mkfloat3(x_8 - 0.925f, s_2.local[1], z_3 - 7.09f);
            float _e1373 = g.power.z;
            metal::float3 _e1375 = color;
            color = _e1375 + ((metal::mkfloat3(0.055f, 0.012f, 0.002f) * metal::exp(-(metal::dot(hot, hot)) * 1.63f)) * _e1373);
        }
        if (metal::abs(s_2.paint.w - 10.0f) < 0.2f) {
            color = s_2.paint.xyz * 0.21f;
        }
        if (metal::abs(s_2.paint.w - 11.0f) < 0.2f) {
            color = s_2.paint.xyz * 2.3f;
        }
        if (metal::abs(s_2.paint.w - 4.0f) < 0.2f) {
            metal::float3 _e1406 = c_1;
            color = 3.7f * _e1406;
        }
    }
    bool _e1409 = at_night(g);
    if ((!(_e1409) && (metal::abs(s_2.paint.w - 4.0f) < 0.2f)) || (metal::abs(s_2.paint.w - 6.0f) < 0.2f)) {
        metal::float3 _e1427 = c_1;
        float _e1432 = g.eye.w;
        metal::float3 _e1444 = color;
        color = _e1444 + (_e1427 * (2.0f + (3.0f * metal::pow(metal::max(0.0f, metal::sin(_e1432 * 6.28f)), 20.0f))));
    }
    if ((s_2.part == 9.0f) && ((s_2.paint.w == 9.0f) || (s_2.paint.w == 12.0f))) {
        float heat = g.power.z;
        metal::float2 local_9 = metal::mkfloat2(x_8 - 0.925f, s_2.local[1]);
        float _e1474 = g.eye.w;

        float bar = metal::abs(local_9.y + (0.019 * metal::sin((local_9.x * 6.0) + (_e1474 * 4.0))));

        float hot_1 = ((1.0 - metal::smoothstep(0.02, 0.26, bar)) * (1.0 - (0.56 * metal::smoothstep(0.32, 0.65, metal::abs(local_9.x)))));
        float _e1528 = g.eye.w;
        float _e1534 = noise((local_9 * metal::mkfloat2(17.0f, 4.0f)) + (_e1528 * metal::mkfloat2(0.7f, 8.0f)), noise_tex, repeat_samp);
        bool inner_2 = s_2.paint.w == 9.0f;
        metal::float3 ramp = metal::mix(metal::mkfloat3(1.0f, 0.05f, 0.008f), metal::mkfloat3(1.0f, 0.42f, 0.081f), hot_1);
        float sideFade = 1.0f - (0.9f * metal::smoothstep(0.49f, 0.706f, metal::abs(local_9.x)));
        float gain = (inner_2 ? (0.036f + ((2.16f * hot_1) * hot_1)) : (0.01f + (0.058f * hot_1))) * (0.56f + (0.65f * _e1534));
        float glint_2 = 1.0f - metal::smoothstep(0.13f, 0.225f, bar);
        metal::float3 _e1577 = c_1;
        metal::float3 reflected_1 = (_e1577 * ((fill_5 + (key_3 * 0.07f)) + metal::mkfloat3(0.09f))) * (inner_2 ? 0.28f : (0.47f + (glint_2 * 0.85f)));
        float ember = metal::smoothstep(0.1f, 0.32f, bar) * (0.69f + (0.31f * _e1534));
        float line_3 = 1.0f - metal::smoothstep(0.19f, 0.46f, metal::abs(local_9.x));
        metal::float3 _e1607 = color;
        bool _e1610 = at_night(g);
        color = (_e1610 ? (_e1607 * 0.14f) : reflected_1) + (((ramp * heat) * gain) * sideFade);
        if (!(inner_2)) {
            float depth_6 = (z_3 + (0.17f * metal::abs(local_9.x))) + (0.032f * (_e1534 - 0.5f));
            float recess = 1.0f - metal::smoothstep(0.49f, 0.73f, metal::abs(local_9.x));
            float rail = 1.0f - metal::smoothstep(0.18f, 0.23f, bar);
            float hotEdge = 1.0f - metal::smoothstep(6.51f, 6.96f, depth_6);
            float _e1648 = sq((depth_6 - 6.65f) * 10.1f);
            float thinCore = metal::exp(-(_e1648)) * recess;
            metal::float3 coreColor = metal::mix(metal::mkfloat3(0.74f, 0.026f, 0.005f), metal::mkfloat3(1.0f, 0.243f, 0.014f), thinCore);
            bool _e1667 = at_night(g);
            metal::float3 _e1677 = color;
            color = _e1677 + ((((heat * coreColor) * ember) * ((hotEdge * 0.33f) + (thinCore * (_e1667 ? 0.62f : 1.63f)))) * (0.76f + (line_3 * 0.5f)));
            metal::float3 _e1690 = color;
            color = _e1690 + (((((heat * rail) * hotEdge) * metal::mkfloat3(0.51f, 0.097f, 0.008f)) * (0.54f + _e1534)) * sideFade);
        }
    }
    float _e1695 = g.aero.x;
    float _e1699 = g.pulse.x;
    float _e1703 = g.pulse.y;
    if (metal::max(_e1695, metal::max(_e1699, _e1703)) > 0.007f) {
        metal::float4 _e1711 = g.eye;
        MistPixel _e1718 = mist_volume(-(v_37), metal::length(_e1711.xyz - s_2.p), s_2.clip.xy, g, noise_tex, repeat_samp);
        metal::float3 _e1719 = color;
        color = metal::mix(_e1719, _e1718.color.xyz, _e1718.color.w);
    }
    bool _e1725 = at_night(g);
    if (!(_e1725) && ((metal::abs(s_2.paint.w - 10.0f) < 0.2f) || (metal::abs(s_2.paint.w - 11.0f) < 0.2f))) {
        metal::discard_fragment();
    }
    float _e1746 = g.seat.w;
    float _e1752 = g.origin.w;


    if (((_e1746 > 0.5) && (_e1752 < 0.5)) && (glass_5 || ((x_8 < 1.12) && (z_3 > -5.73 && z_3 < -1.43)))) {
        metal::discard_fragment();
    }
    metal::float3 _e1787 = color;
    metal::float4 _e1788 = tonemap(_e1787);
    return x2_other60(_e1788);
}

inline X2Out24 x2_air_fs24(
  air_fsInput varyings_13
, metal::float4 clip_9

, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_2 = { clip_9, varyings_13.p, varyings_13.n, varyings_13.paint, varyings_13.local, varyings_13.part, varyings_13.occlusion };
    float sunMask = 1.0f;
    float vis = 0.0f;
    metal::float3 c = {};
    metal::float3 c_1 = {};

    float chrome = 0.0f;
    metal::float3 env = {};
    metal::float3 color = {};
    metal::float3 p_80 = s_2.local;
    float x_8 = metal::abs(s_2.local[0]);
    float z_3 = s_2.local[2];
    metal::float4 _e7 = g.eye;
    metal::float3 v_37 = metal::normalize(_e7.xyz - s_2.p);
    metal::float3 _e13 = metal::dfdx(s_2.p);
    metal::float3 _e15 = metal::dfdy(s_2.p);
    metal::float3 normal_5 = (metal::length(s_2.n) > 0.1f) ? metal::normalize(s_2.n) : metal::normalize(metal::cross(_e13, _e15));
    metal::float3 n_35 = (metal::dot(normal_5, v_37) > 0.0f) ? normal_5 : -(normal_5);
    bool _e30 = no_direct_sun(g);
    metal::float4 _e33 = g.sun;
    metal::float3 l_5 = _e33.xyz;
    float _e36 = sat(metal::dot(n_35, l_5));
    bool _e38 = at_night(g);
    float nl_2 = (_e30 && !(_e38)) ? 0.0f : _e36;
    if (!(_e30)) {
        float _e48 = fuselage_sun(s_2.p, n_35, nl_2, g, shadow_tex, shadow_sampler);
        sunMask = _e48;
        float _e49 = sunMask;
        float _e53 = g.atmosphere.z;
        metal::float4 _e61 = g.origin;
        float _e65 = sun_visibility(_e61.xyz + s_2.p, g, noise_tex, repeat_samp);
        vis = (_e49 * (1.0f - (0.96f * _e53))) * _e65;
        float _e70 = g.optics.x;
        if (_e70 > 0.5f) {
            metal::float4 _e76 = g.origin;
            float _e80 = town_sun(s_2.p + _e76.xyz, 0.0f, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e81 = vis;
            vis = _e81 * _e80;
        } else {
            float _e84 = district_shadow(s_2.p, g, shadow_sampler, district_depth);
            float _e85 = vis;
            vis = _e85 * _e84;
        }
    }
    float _e96 = g.climate.x;
    float _e97 = sat(_e96);
    float evening = (1.0f - metal::smoothstep(0.16f, 0.58f, l_5.y)) * (1.0f - (0.74f * _e97));
    metal::float3 r_15 = metal::reflect(-(v_37), n_35);
    float _e106 = sat(metal::dot(n_35, v_37));
    if (s_2.part >= 20.0f) {
        metal::float3 base_6 = s_2.paint.xyz * s_2.paint.xyz;
        if (s_2.paint.w > 2.5f) {
            metal::float4 _e123 = tonemap(s_2.paint.xyz * 1.6f);
            return x2_other24(_e123);
        }
        bool metal_1 = s_2.paint.w > 0.5f;
        bool lens = s_2.paint.w > 1.5f;
        float hemi = 0.32f + (0.2f * n_35.y);
        float _e148 = g.sun.w;
        metal::float3 key_2 = metal::mix(metal::mkfloat3(1.1f, 0.61f, 0.32f), metal::mkfloat3(1.19f, 1.11f, 1.0f), _e148);
        float fresnel_4 = metal::pow(1.0f - _e106, 4.0f);
        float _e155 = sat(metal::dot(r_15, l_5));
        float _e160 = vis;
        float spec_1 = metal::pow(_e155, metal_1 ? 95.0f : 28.0f) * _e160;
        metal::float3 _e162 = late_fill(g);
        float _e170 = vis;
        c = (base_6 * (((_e162 * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * hemi) + ((key_2 * nl_2) * _e170))) + ((key_2 * spec_1) * (metal_1 ? 0.5f : 0.11f));
        float _e188 = sat(r_15.y + 0.2f);
        metal::float3 _e197 = c;
        c = _e197 + ((metal::mkfloat3(0.53f, 0.72f, 0.94f) * _e188) * ((fresnel_4 * 0.14f) + (lens ? 0.071f : 0.008f)));
        bool _e199 = at_night(g);
        if (_e199) {
            c = ((base_6 * metal::mkfloat3(0.022f, 0.034f, 0.065f)) * hemi) + (metal::mkfloat3(0.01f, 0.019f, 0.032f) * fresnel_4);
        }
        metal::float3 _e212 = c;
        metal::float4 _e213 = tonemap(_e212);
        return x2_other24(_e213);
    }
    bool alloy = metal::abs(s_2.paint.w - 2.0f) < 0.35f;
    bool glass_5 = s_2.part == 2.0f;
    bool panel = (s_2.part == 0.0f) && (s_2.paint.w < 2.5f);


    bool enamel = (s_2.paint.w < 1.5f);
    bool rubber_1 = metal::abs(s_2.paint.w - 7.0f) < 0.35f;
    bool aft = (s_2.part == 9.0f) || (s_2.part == 14.0f);
    float metal_2 = alloy ? 0.865f : (enamel ? 0.33f : 0.0f);
    c_1 = metal::pow(metal::max(s_2.paint.xyz, metal::mkfloat3(0.001f)), metal::mkfloat3(1.78f));

    float _e310 = metal::fwidth(s_2.local[0]);
    float _e314 = metal::fwidth(s_2.local[2]);

    bool fin = (s_2.local[1] > 0.84f) && (x_8 > 1.6f);
    bool wing = (s_2.local[1] < 0.44f) && (x_8 > 2.15f);
    float u_16 = x_8 - 1.33f;
    float chord_1 = (4.52f - (u_16 * 0.17f)) - z_3;
    float port_1 = fin ? s_2.local[1] : (x_8 + (s_2.local[1] * 0.36f));
    metal::float2 uv_30 = wing ? metal::mkfloat2((u_16 + (0.17f * z_3)) * 1.046f, chord_1 * 1.03f) : metal::mkfloat2(port_1 * 1.56f, (z_3 * 0.761f) - (0.17f * port_1));
    metal::float2 _e385 = metal::fwidth(uv_30);
    metal::float2 aa_7 = metal::max(metal::mkfloat2(0.001f), _e385);
    float detail_3 = 1.0f - metal::smoothstep(0.042f, 0.178f, metal::max(aa_7.x, aa_7.y));
    float _e398 = band(uv_30.x, 0.0027f, aa_7.x);
    float _e402 = band(uv_30.y, 0.0033f, aa_7.y);
    float seam_4 = metal::max(_e398, _e402);
    float _e409 = band(uv_30.x - 0.005f, 0.0025f, aa_7.x);
    float _e415 = band(uv_30.y - 0.006f, 0.0035f, aa_7.y);
    float bevel_1 = metal::max(_e409, _e415);
    float pitch_7 = uv_30.y * 10.0f;
    float _e425 = band(uv_30.x - 0.024f, 0.007f, aa_7.x);
    float _e430 = band(pitch_7, 0.064f, aa_7.y * 10.0f);
    float rivets = _e425 * _e430;
    float _e435 = noise(metal::floor(uv_30) * 0.41f, noise_tex, repeat_samp);
    float _e443 = noise(metal::mkfloat2(uv_30.x * 96.0f, uv_30.y * 13.0f), noise_tex, repeat_samp);
    if (panel) {
        float _e447 = c_1.x;
        float _e451 = c_1.z;
        bool bright = (_e447 > 0.25f) && (_e451 > 0.2f);
        if (bright && wing) {
            float stripe_2 = (z_3 - 1.62f) - ((x_8 - 4.0f) * 0.635f);
            if (metal::abs(stripe_2) < 0.47f) {
                c_1 = metal::mkfloat3(0.012f, 0.041f, 0.085f);
            }
            if (((metal::abs(stripe_2 - 0.065f) < 0.085f) || (metal::abs(stripe_2 - 0.68f) < 0.048f)) || (x_8 > 7.63f)) {
                c_1 = metal::mkfloat3(0.973f, 0.236f, 0.015f);
            }
            if ((metal::abs(stripe_2 + 0.527f) < 0.016f) || (metal::abs(x_8 - 7.449f) < 0.027f)) {
                chrome = 0.72f;
            }
        }
        if (fin) {
            float stripe_3 = s_2.local[1] + (0.206f * z_3);
            if (stripe_3 > 2.48f) {
                c_1 = metal::mkfloat3(0.012f, 0.032f, 0.069f);
            }
            if ((metal::abs(stripe_3 - 3.74f) < 0.163f) || (s_2.local[1] > 3.13f)) {
                c_1 = metal::mkfloat3(1.0f, 0.28f, 0.018f);
            }
            if (metal::abs(stripe_3 - 3.48f) < 0.044f) {
                c_1 = metal::mkfloat3(0.92f, 0.89f, 0.84f);
            }
            float hinge_3 = metal::abs((z_3 - 4.59f) - (0.317f * s_2.local[1]));
            metal::float3 _e551 = c_1;
            c_1 = _e551 * (1.0f - ((0.68f * (1.0f - metal::smoothstep(0.006f, 0.012f + aa_7.y, hinge_3))) * detail_3));
        }
        if ((bright && !(wing)) && !(fin)) {
            metal::float3 _e561 = c_1;
            c_1 = _e561 * metal::mkfloat3(0.845f, 0.923f, 0.972f);
            float copper = 1.0f - metal::smoothstep(0.026f, 0.032f + aa_7.y, metal::abs((x_8 - 0.812f) + (0.073f * z_3)));
            float enamel_arc = metal::smoothstep(2.32f, 3.25f, z_3) * (1.0f - metal::smoothstep(5.3f, 6.09f, z_3));
            metal::float3 _e585 = c_1;
            c_1 = metal::mix(_e585, metal::mkfloat3(0.836f, 0.231f, 0.055f), copper * enamel_arc);
        }
        metal::float3 _e592 = c_1;
        float _e597 = chrome;
        c_1 = metal::mix(_e592, metal::mkfloat3(0.31f, 0.36f, 0.408f), _e597);
        metal::float3 _e615 = c_1;
        c_1 = _e615 * ((1.0f + (0.105f * (_e435 - 0.5f))) + ((((0.156f * bevel_1) - (0.474f * seam_4)) - (0.504f * rivets)) * detail_3));
    }
    bool silver_1 = (alloy && (s_2.part == 1.0f)) && (z_3 < 6.51f);
    if (silver_1) {
        metal::float3 _e633 = c_1;
        c_1 = _e633 * metal::mix(metal::mkfloat3(0.893f, 0.957f, 1.08f), metal::mkfloat3(1.047f, 0.98f, 0.919f), _e435);
    }
    float _e635 = chrome;
    float _e637 = sat(metal_2 + _e635);
    float _e640 = c_1.y;
    float _e641 = sat(_e640);
    float satin = silver_1 ? (0.309f - (0.081f * _e641)) : 0.362f;

    float rough_3 = (glass_5 ? 0.143f : (rubber_1 ? 0.812f : (((alloy ? satin : 0.31f) + (0.094f * (_e435 - 0.5f))) + ((0.092f * (_e443 - 0.5f)) * detail_3))));
    metal::float3 _e670 = skyBase(r_15, g, noise_tex, repeat_samp, twilight_map);
    env = metal::mix(metal::mkfloat3(0.032f, 0.081f, 0.103f), _e670, metal::smoothstep(-0.22f, 0.103f, r_15.y));
    metal::float2 _e677 = marine_drift(g);
    metal::float2 drift_1 = _e677 * 0.00038f;
    float _e684 = noise((r_15.xz * 4.12f) - drift_1, noise_tex, repeat_samp);
    float _e693 = noise((r_15.xz * 11.4f) - (drift_1 * 2.76f), noise_tex, repeat_samp);
    float distant_1 = (0.39f * _e684) + (0.14f * _e693);
    float _e703 = sat(r_15.y * 12.0f);
    metal::float3 _e707 = env;
    env = _e707 + metal::mkfloat3((metal::smoothstep(0.21f, 0.464f, distant_1) * _e703) * 0.39f);
    metal::float3 _e723 = env;
    env = _e723 + (metal::mkfloat3(0.43f, 0.482f, 0.53f) * metal::exp(-(metal::abs(r_15.y - 0.044f)) * 18.0f));
    metal::float3 _e727 = c_1;
    metal::float3 f0_1 = metal::mix(metal::mkfloat3(0.044f), _e727, _e637);
    metal::float3 fs = f0_1 + ((metal::mkfloat3(1.0f) - f0_1) * metal::pow(1.0f - _e106, 5.0f));
    float _e743 = sat((n_35.y * 0.57f) + 0.5f);
    float _e744 = sunMask;
    float occluded_1 = (1.0f - _e744) * metal::smoothstep(0.018f, 0.161f, nl_2);
    metal::float3 _e751 = late_fill(g);
    metal::float3 fill_5 = (((_e751 * (0.087f + (0.246f * _e743))) * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * (1.0f - (0.31f * evening))) * (1.0f - (0.29f * occluded_1));
    metal::float3 _e772 = sunColor(g);
    float _e774 = vis;
    metal::float3 key_3 = ((_e772 * nl_2) * _e774) * (1.04f + (1.12f * evening));
    float _e782 = sat(metal::dot(r_15, l_5));
    float _e783 = vis;
    float blocked_2 = 1.0f - _e783;
    metal::float3 _e788 = env;
    metal::float3 _e789 = sunColor(g);
    env = metal::max(metal::mkfloat3(0.0f), _e788 - ((_e789 * blocked_2) * (((0.454f * metal::pow(_e782, 23.0f)) + (0.81f * metal::pow(_e782, 162.0f))) + (1.02f * metal::pow(_e782, 920.0f)))));
    metal::float3 _e817 = env;
    env = _e817 * ((1.0f - (0.38f * occluded_1)) * (1.0f - (0.27f * evening)));
    metal::float3 _e819 = c_1;
    color = (_e819 * (fill_5 + key_3)) * (1.0f - (_e637 * 0.69f));
    metal::float3 _e828 = env;
    metal::float3 _e835 = color;
    color = _e835 + ((_e828 * fs) * (0.94f - (0.36f * rough_3)));
    metal::float3 _e837 = brdf(n_35, v_37, l_5, rough_3, f0_1);
    metal::float3 _e841 = sunColor(g);
    float _e844 = vis;
    metal::float3 _e848 = color;
    color = _e848 + ((((metal::min(_e837, metal::mkfloat3(3.8f)) * _e841) * nl_2) * _e844) * 1.71f);
    if (enamel || alloy) {
        float coat_2 = 0.048f + (0.332f * metal::pow(1.0f - _e106, 3.0f));
        float _e860 = sat(metal::dot(r_15, l_5));
        float clear_4 = metal::pow(_e860, 249.0f);
        metal::float3 _e863 = env;
        metal::float3 _e866 = sunColor(g);
        float _e867 = vis;
        metal::float3 _e874 = color;
        color = _e874 + (coat_2 * ((_e863 * 0.78f) + (((_e866 * _e867) * clear_4) * 4.1f)));
    }
    if (aft && enamel) {
        float fold_4 = metal::abs(x_8 - 0.925f);
        float joint_7 = (z_3 + (0.722f * fold_4)) - (0.278f * metal::smoothstep(0.398f, 0.493f, fold_4));
        float contact_3 = metal::smoothstep(5.85f, 6.34f, joint_7);
        metal::float3 _e896 = color;
        color = _e896 * (1.0f - (0.42f * contact_3));
        float jointMark = 1.0f - metal::smoothstep(0.001f, 0.008f + aa_7.x, metal::abs(joint_7 - 6.177f));
        float hardware = 1.0f - metal::smoothstep(0.005f, 0.015f + aa_7.x, metal::length(metal::mkfloat2(joint_7 - 6.137f, (metal::fract((fold_4 * 8.45f) + 0.28f) * 0.119f) - 0.06f)));
        metal::float3 _e940 = color;
        color = _e940 * (1.0f - ((((0.24f * jointMark) + (0.32f * hardware)) * detail_3) * metal::smoothstep(0.17f, 0.28f, x_8)));
        float _e946 = band(z_3 * 0.938f, 0.0038f, aa_7.y);
        float _e954 = band((x_8 - (0.16f * z_3)) * 1.13f, 0.003f, aa_7.x);
        metal::float3 _e961 = color;
        color = _e961 * (1.0f - ((0.27f * metal::max(_e946, _e954)) * detail_3));
    }
    if (aft && alloy) {
        float grainMask = 1.0f - metal::smoothstep(0.006f, 0.037f, aa_7.x + aa_7.y);
        float _e977 = noise(metal::mkfloat2(x_8 * 81.0f, z_3 * 8.0f), noise_tex, repeat_samp);
        float _e987 = noise(metal::mkfloat2(x_8 * 33.0f, z_3 * 19.0f), noise_tex, repeat_samp);
        float brush_1 = 1.0f + (grainMask * ((0.37f * (_e977 - 0.5f)) + (0.134f * (_e987 - 0.5f))));
        float _e1001 = sat(r_15.y);
        float broad = ((0.16f + (0.37f * _e743)) + (0.23f * _e1001)) + (0.11f * metal::pow(1.0f - _e106, 2.0f));
        float _e1018 = sat(1.0f - metal::abs(r_15.y - 0.15f));
        float bandSky = metal::pow(_e1018, 8.0f);
        float brushedLight = (0.027f + (0.21f * bandSky)) * (0.18f + (0.82f * _e743));
        float seamShade = 1.0f - (0.24f * (1.0f - metal::smoothstep(0.017f, 0.093f, metal::abs(x_8 - 0.925f))));
        float _e1047 = noise(metal::mkfloat2(x_8 * 5.0f, z_3 * 11.0f), noise_tex, repeat_samp);
        float brushedWear = 0.83f + (0.17f * _e1047);
        float soot = 1.0f - (0.31f * metal::smoothstep(6.21f, 7.09f, z_3));
        metal::float3 skyLight = metal::mix(metal::mkfloat3(0.79f, 0.84f, 0.94f), metal::mkfloat3(1.0f, 0.97f, 0.89f), _e743);
        metal::float3 _e1068 = c_1;
        metal::float3 satinMetal = (((_e1068 * brush_1) * soot) * brushedWear) * ((broad * skyLight) + (key_3 * 0.38f));
        metal::float3 _e1080 = color;
        float _e1088 = c_1.y;
        color = satinMetal + (((brushedLight * skyLight) + (metal::min(metal::mkfloat3(0.42f), _e1080) * 0.16f)) * metal::smoothstep(0.03f, 0.19f, _e1088));
        metal::float3 _e1092 = color;
        color = _e1092 * seamShade;
        if (s_2.part == 9.0f) {
            float folded = metal::abs(x_8 - 0.925f);
            float border = metal::abs((z_3 + (0.46f * folded)) - 7.161f);
            float wear_1 = 1.0f - metal::smoothstep(0.01f, 0.13f, border);
            metal::float3 darken = metal::mix(metal::mkfloat3(0.75f, 0.69f, 0.63f), metal::mkfloat3(1.0f), metal::smoothstep(0.08f, 0.28f, border));
            metal::float3 _e1121 = color;
            float _e1127 = sat(nl_2 + 0.18f);
            float _e1132 = c_1.y;
            color = (_e1121 * darken) + metal::mkfloat3(((0.105f * wear_1) * _e1127) * metal::smoothstep(0.052f, 0.14f, _e1132));
        }
        if (s_2.local[1] < 0.0f) {
            metal::float3 _e1141 = color;
            color = _e1141 * 0.49f;
        }
        if ((s_2.part == 14.0f) && (x_8 < 0.23f)) {
            float groove = 1.0f - metal::smoothstep(0.004f, 0.016f + aa_7.x, metal::abs(x_8 - 0.059f));
            metal::float3 _e1164 = color;
            color = _e1164 * (1.0f - ((0.49f * groove) * detail_3));
        }
    }
    if (glass_5) {
        metal::float3 tint_9 = metal::mix(metal::mkfloat3(0.009f, 0.026f, 0.045f), metal::mkfloat3(0.126f, 0.086f, 0.044f), metal::pow(1.0f - _e106, 1.6f));
        metal::float3 _e1179 = env;
        float _e1194 = vis;
        float _e1197 = sat(metal::dot(r_15, l_5));
        color = (tint_9 + (_e1179 * (0.13f + (0.26f * metal::pow(1.0f - _e106, 2.0f))))) + ((metal::mkfloat3(0.95f, 0.56f, 0.22f) * _e1194) * metal::pow(_e1197, 356.0f));
    }
    bool _e1202 = at_night(g);
    if (_e1202) {
        float coat_3 = (0.024f + (0.033f * _e637)) + (0.084f * metal::pow(1.0f - _e106, 3.0f));
        metal::float4 _e1217 = g.origin;
        metal::float3 _e1224 = night_air_reflection(s_2.p + _e1217.xyz, n_35, r_15, metal::min(0.94f, rough_3 + 0.27f), g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float horizonBand = (metal::exp(-(metal::abs(r_15.y - 0.14f)) * 22.0f) * _e637) * _e743;
        float _e1241 = sat(metal::dot(n_35, metal::normalize(metal::mkfloat3(-0.68f, 0.76f, 0.14f))));
        float diffuse_1 = (0.042f + (0.33f * metal::pow(_e743, 4.0f))) + (0.67f * metal::pow(_e1241, 3.0f));
        metal::float3 _e1253 = c_1;
        metal::float3 _e1254 = c_1;
        metal::float3 finish_3 = metal::mix(_e1253, metal::mkfloat3(metal::dot(_e1254, metal::mkfloat3(0.21f, 0.72f, 0.07f))), 0.38f);
        color = (((finish_3 * metal::mkfloat3(0.021f, 0.026f, 0.034f)) * diffuse_1) + ((coat_3 * _e1224) / (metal::mkfloat3(1.0f) + (5.0f * _e1224)))) + (metal::mkfloat3(0.025f, 0.028f, 0.034f) * horizonBand);
        if ((x_8 > 3.8f) && (s_2.occlusion.x < 0.5f)) {
            metal::float3 tip_1 = metal::mkfloat3(x_8 - 7.956f, s_2.local[1] + 0.105f, z_3 - 1.94f);
            metal::float3 nav = (s_2.local[0] > 0.0f) ? metal::mkfloat3(0.002f, 1.0f, 0.19f) : metal::mkfloat3(1.0f, 0.007f, 0.002f);
            metal::float3 strip_1 = metal::mkfloat3(metal::max(0.0f, metal::abs(x_8 - 5.805f) - 1.355f), (s_2.local[1] - 0.08f) + (0.051f * (x_8 - 4.5f)), z_3 - 1.7f);
            metal::float3 _e1347 = color;
            color = _e1347 + (((nav * 0.115f) * metal::exp(-(metal::dot(tip_1, tip_1)) * 5.0f)) + (metal::mkfloat3(0.001f, 0.012f, 0.014f) * metal::exp(-(metal::dot(strip_1, strip_1)) * 12.0f)));
        }
        if ((z_3 > 5.8f) && (x_8 < 2.4f)) {
            metal::float3 hot = metal::mkfloat3(x_8 - 0.925f, s_2.local[1], z_3 - 7.09f);
            float _e1373 = g.power.z;
            metal::float3 _e1375 = color;
            color = _e1375 + ((metal::mkfloat3(0.055f, 0.012f, 0.002f) * metal::exp(-(metal::dot(hot, hot)) * 1.63f)) * _e1373);
        }
        if (metal::abs(s_2.paint.w - 10.0f) < 0.2f) {
            color = s_2.paint.xyz * 0.21f;
        }
        if (metal::abs(s_2.paint.w - 11.0f) < 0.2f) {
            color = s_2.paint.xyz * 2.3f;
        }
        if (metal::abs(s_2.paint.w - 4.0f) < 0.2f) {
            metal::float3 _e1406 = c_1;
            color = 3.7f * _e1406;
        }
    }
    bool _e1409 = at_night(g);
    if ((!(_e1409) && (metal::abs(s_2.paint.w - 4.0f) < 0.2f)) || (metal::abs(s_2.paint.w - 6.0f) < 0.2f)) {
        metal::float3 _e1427 = c_1;
        float _e1432 = g.eye.w;
        metal::float3 _e1444 = color;
        color = _e1444 + (_e1427 * (2.0f + (3.0f * metal::pow(metal::max(0.0f, metal::sin(_e1432 * 6.28f)), 20.0f))));
    }
    if ((s_2.part == 9.0f) && ((s_2.paint.w == 9.0f) || (s_2.paint.w == 12.0f))) {
        float heat = g.power.z;
        metal::float2 local_9 = metal::mkfloat2(x_8 - 0.925f, s_2.local[1]);
        float _e1474 = g.eye.w;

        float bar = metal::abs(local_9.y + (0.019 * metal::sin((local_9.x * 6.0) + (_e1474 * 4.0))));

        float hot_1 = ((1.0 - metal::smoothstep(0.02, 0.26, bar)) * (1.0 - (0.56 * metal::smoothstep(0.32, 0.65, metal::abs(local_9.x)))));
        float _e1528 = g.eye.w;
        float _e1534 = noise((local_9 * metal::mkfloat2(17.0f, 4.0f)) + (_e1528 * metal::mkfloat2(0.7f, 8.0f)), noise_tex, repeat_samp);
        bool inner_2 = s_2.paint.w == 9.0f;
        metal::float3 ramp = metal::mix(metal::mkfloat3(1.0f, 0.05f, 0.008f), metal::mkfloat3(1.0f, 0.42f, 0.081f), hot_1);
        float sideFade = 1.0f - (0.9f * metal::smoothstep(0.49f, 0.706f, metal::abs(local_9.x)));
        float gain = (inner_2 ? (0.036f + ((2.16f * hot_1) * hot_1)) : (0.01f + (0.058f * hot_1))) * (0.56f + (0.65f * _e1534));
        float glint_2 = 1.0f - metal::smoothstep(0.13f, 0.225f, bar);
        metal::float3 _e1577 = c_1;
        metal::float3 reflected_1 = (_e1577 * ((fill_5 + (key_3 * 0.07f)) + metal::mkfloat3(0.09f))) * (inner_2 ? 0.28f : (0.47f + (glint_2 * 0.85f)));
        float ember = metal::smoothstep(0.1f, 0.32f, bar) * (0.69f + (0.31f * _e1534));
        float line_3 = 1.0f - metal::smoothstep(0.19f, 0.46f, metal::abs(local_9.x));
        metal::float3 _e1607 = color;
        bool _e1610 = at_night(g);
        color = (_e1610 ? (_e1607 * 0.14f) : reflected_1) + (((ramp * heat) * gain) * sideFade);
        if (!(inner_2)) {
            float depth_6 = (z_3 + (0.17f * metal::abs(local_9.x))) + (0.032f * (_e1534 - 0.5f));
            float recess = 1.0f - metal::smoothstep(0.49f, 0.73f, metal::abs(local_9.x));
            float rail = 1.0f - metal::smoothstep(0.18f, 0.23f, bar);
            float hotEdge = 1.0f - metal::smoothstep(6.51f, 6.96f, depth_6);
            float _e1648 = sq((depth_6 - 6.65f) * 10.1f);
            float thinCore = metal::exp(-(_e1648)) * recess;
            metal::float3 coreColor = metal::mix(metal::mkfloat3(0.74f, 0.026f, 0.005f), metal::mkfloat3(1.0f, 0.243f, 0.014f), thinCore);
            bool _e1667 = at_night(g);
            metal::float3 _e1677 = color;
            color = _e1677 + ((((heat * coreColor) * ember) * ((hotEdge * 0.33f) + (thinCore * (_e1667 ? 0.62f : 1.63f)))) * (0.76f + (line_3 * 0.5f)));
            metal::float3 _e1690 = color;
            color = _e1690 + (((((heat * rail) * hotEdge) * metal::mkfloat3(0.51f, 0.097f, 0.008f)) * (0.54f + _e1534)) * sideFade);
        }
    }
    float _e1695 = g.aero.x;
    float _e1699 = g.pulse.x;
    float _e1703 = g.pulse.y;
    if (metal::max(_e1695, metal::max(_e1699, _e1703)) > 0.007f) {
        metal::float4 _e1711 = g.eye;
        MistPixel _e1718 = mist_volume(-(v_37), metal::length(_e1711.xyz - s_2.p), s_2.clip.xy, g, noise_tex, repeat_samp);
        metal::float3 _e1719 = color;
        color = metal::mix(_e1719, _e1718.color.xyz, _e1718.color.w);
    }
    bool _e1725 = at_night(g);
    if (!(_e1725) && ((metal::abs(s_2.paint.w - 10.0f) < 0.2f) || (metal::abs(s_2.paint.w - 11.0f) < 0.2f))) {
        metal::discard_fragment();
    }
    float _e1746 = g.seat.w;
    float _e1752 = g.origin.w;


    if (((_e1746 > 0.5) && (_e1752 < 0.5)) && (glass_5 || ((x_8 < 1.12) && (z_3 > -5.73 && z_3 < -1.43)))) {
        metal::discard_fragment();
    }
    metal::float3 _e1787 = color;
    metal::float4 _e1788 = tonemap(_e1787);
    return x2_other24(_e1788);
}

inline X2Out60 x2_skin_fs60(
  skin_fsInput varyings_47
, metal::float4 clip_25

, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_15 = { clip_25, varyings_47.p, varyings_47.n, varyings_47.paint, varyings_47.local, varyings_47.part, varyings_47.occlusion };
    float sunMask_1 = 1.0f;
    float vis_2 = 0.0f;
    metal::float3 c_6 = {};
    metal::float3 c_7 = {};

    float chrome_1 = 0.0f;
    metal::float3 env_2 = {};
    metal::float3 color_2 = {};
    metal::float3 p_91 = s_15.local;
    float x_10 = metal::abs(s_15.local[0]);
    float z_4 = s_15.local[2];
    metal::float4 _e7 = g.eye;
    metal::float3 v_43 = metal::normalize(_e7.xyz - s_15.p);
    metal::float3 _e13 = metal::dfdx(s_15.p);
    metal::float3 _e15 = metal::dfdy(s_15.p);
    metal::float3 normal_6 = (metal::length(s_15.n) > 0.1f) ? metal::normalize(s_15.n) : metal::normalize(metal::cross(_e13, _e15));
    metal::float3 n_41 = (metal::dot(normal_6, v_43) > 0.0f) ? normal_6 : -(normal_6);
    bool _e30 = no_direct_sun(g);
    metal::float4 _e33 = g.sun;
    metal::float3 l_6 = _e33.xyz;
    float _e36 = sat(metal::dot(n_41, l_6));
    bool _e38 = at_night(g);
    float nl_3 = (_e30 && !(_e38)) ? 0.0f : _e36;
    if (!(_e30)) {
        float _e48 = fuselage_sun(s_15.p, n_41, nl_3, g, shadow_tex, shadow_sampler);
        sunMask_1 = _e48;
        float _e49 = sunMask_1;
        float _e53 = g.atmosphere.z;
        metal::float4 _e61 = g.origin;
        float _e65 = sun_visibility(_e61.xyz + s_15.p, g, noise_tex, repeat_samp);
        vis_2 = (_e49 * (1.0f - (0.96f * _e53))) * _e65;
        float _e70 = g.optics.x;
        if (_e70 > 0.5f) {
            metal::float4 _e76 = g.origin;
            float _e80 = town_sun(s_15.p + _e76.xyz, 0.0f, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e81 = vis_2;
            vis_2 = _e81 * _e80;
        } else {
            float _e84 = district_shadow(s_15.p, g, shadow_sampler, district_depth);
            float _e85 = vis_2;
            vis_2 = _e85 * _e84;
        }
    }
    float _e96 = g.climate.x;
    float _e97 = sat(_e96);
    float evening_1 = (1.0f - metal::smoothstep(0.16f, 0.58f, l_6.y)) * (1.0f - (0.74f * _e97));
    metal::float3 r_24 = metal::reflect(-(v_43), n_41);
    float _e106 = sat(metal::dot(n_41, v_43));
    if (s_15.part >= 20.0f) {
        metal::float3 base_7 = s_15.paint.xyz * s_15.paint.xyz;
        if (s_15.paint.w > 2.5f) {
            metal::float4 _e123 = tonemap(s_15.paint.xyz * 1.6f);
            return x2_other60(_e123);
        }
        bool metal_4 = s_15.paint.w > 0.5f;
        bool lens_2 = s_15.paint.w > 1.5f;
        float hemi_1 = 0.32f + (0.2f * n_41.y);
        float _e148 = g.sun.w;
        metal::float3 key_4 = metal::mix(metal::mkfloat3(1.1f, 0.61f, 0.32f), metal::mkfloat3(1.19f, 1.11f, 1.0f), _e148);
        float fresnel_6 = metal::pow(1.0f - _e106, 4.0f);
        float _e155 = sat(metal::dot(r_24, l_6));
        float _e160 = vis_2;
        float spec_3 = metal::pow(_e155, metal_4 ? 95.0f : 28.0f) * _e160;
        metal::float3 _e162 = late_fill(g);
        float _e170 = vis_2;
        c_6 = (base_7 * (((_e162 * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * hemi_1) + ((key_4 * nl_3) * _e170))) + ((key_4 * spec_3) * (metal_4 ? 0.5f : 0.11f));
        float _e188 = sat(r_24.y + 0.2f);
        metal::float3 _e197 = c_6;
        c_6 = _e197 + ((metal::mkfloat3(0.53f, 0.72f, 0.94f) * _e188) * ((fresnel_6 * 0.14f) + (lens_2 ? 0.071f : 0.008f)));
        bool _e199 = at_night(g);
        if (_e199) {
            c_6 = ((base_7 * metal::mkfloat3(0.022f, 0.034f, 0.065f)) * hemi_1) + (metal::mkfloat3(0.01f, 0.019f, 0.032f) * fresnel_6);
        }
        metal::float3 _e212 = c_6;
        metal::float4 _e213 = tonemap(_e212);
        return x2_other60(_e213);
    }
    bool alloy_1 = metal::abs(s_15.paint.w - 2.0f) < 0.35f;
    bool glass_6 = s_15.part == 2.0f;
    bool panel_1 = (s_15.part == 0.0f) && (s_15.paint.w < 2.5f);


    bool enamel_1 = (s_15.paint.w < 1.5f);
    bool rubber_2 = metal::abs(s_15.paint.w - 7.0f) < 0.35f;
    bool aft_1 = (s_15.part == 9.0f) || (s_15.part == 14.0f);
    float metal_5 = alloy_1 ? 0.865f : (enamel_1 ? 0.33f : 0.0f);
    c_7 = metal::pow(metal::max(s_15.paint.xyz, metal::mkfloat3(0.001f)), metal::mkfloat3(1.78f));

    float _e310 = metal::fwidth(s_15.local[0]);
    float _e314 = metal::fwidth(s_15.local[2]);

    bool fin_1 = (s_15.local[1] > 0.84f) && (x_10 > 1.6f);
    bool wing_1 = (s_15.local[1] < 0.44f) && (x_10 > 2.15f);
    float u_21 = x_10 - 1.33f;
    float chord_2 = (4.52f - (u_21 * 0.17f)) - z_4;
    float port_2 = fin_1 ? s_15.local[1] : (x_10 + (s_15.local[1] * 0.36f));
    metal::float2 uv_39 = wing_1 ? metal::mkfloat2((u_21 + (0.17f * z_4)) * 1.046f, chord_2 * 1.03f) : metal::mkfloat2(port_2 * 1.56f, (z_4 * 0.761f) - (0.17f * port_2));
    metal::float2 _e385 = metal::fwidth(uv_39);
    metal::float2 aa_8 = metal::max(metal::mkfloat2(0.001f), _e385);
    float detail_4 = 1.0f - metal::smoothstep(0.042f, 0.178f, metal::max(aa_8.x, aa_8.y));
    float _e398 = band(uv_39.x, 0.0027f, aa_8.x);
    float _e402 = band(uv_39.y, 0.0033f, aa_8.y);
    float seam_5 = metal::max(_e398, _e402);
    float _e409 = band(uv_39.x - 0.005f, 0.0025f, aa_8.x);
    float _e415 = band(uv_39.y - 0.006f, 0.0035f, aa_8.y);
    float bevel_2 = metal::max(_e409, _e415);
    float pitch_8 = uv_39.y * 10.0f;
    float _e425 = band(uv_39.x - 0.024f, 0.007f, aa_8.x);
    float _e430 = band(pitch_8, 0.064f, aa_8.y * 10.0f);
    float rivets_1 = _e425 * _e430;
    float _e435 = noise(metal::floor(uv_39) * 0.41f, noise_tex, repeat_samp);
    float _e443 = noise(metal::mkfloat2(uv_39.x * 96.0f, uv_39.y * 13.0f), noise_tex, repeat_samp);
    if (panel_1) {
        float _e447 = c_7.x;
        float _e451 = c_7.z;
        bool bright_1 = (_e447 > 0.25f) && (_e451 > 0.2f);
        if (bright_1 && wing_1) {
            float stripe_5 = (z_4 - 1.62f) - ((x_10 - 4.0f) * 0.635f);
            if (metal::abs(stripe_5) < 0.47f) {
                c_7 = metal::mkfloat3(0.012f, 0.041f, 0.085f);
            }
            if (((metal::abs(stripe_5 - 0.065f) < 0.085f) || (metal::abs(stripe_5 - 0.68f) < 0.048f)) || (x_10 > 7.63f)) {
                c_7 = metal::mkfloat3(0.973f, 0.236f, 0.015f);
            }
            if ((metal::abs(stripe_5 + 0.527f) < 0.016f) || (metal::abs(x_10 - 7.449f) < 0.027f)) {
                chrome_1 = 0.72f;
            }
        }
        if (fin_1) {
            float stripe_6 = s_15.local[1] + (0.206f * z_4);
            if (stripe_6 > 2.48f) {
                c_7 = metal::mkfloat3(0.012f, 0.032f, 0.069f);
            }
            if ((metal::abs(stripe_6 - 3.74f) < 0.163f) || (s_15.local[1] > 3.13f)) {
                c_7 = metal::mkfloat3(1.0f, 0.28f, 0.018f);
            }
            if (metal::abs(stripe_6 - 3.48f) < 0.044f) {
                c_7 = metal::mkfloat3(0.92f, 0.89f, 0.84f);
            }
            float hinge_4 = metal::abs((z_4 - 4.59f) - (0.317f * s_15.local[1]));
            metal::float3 _e551 = c_7;
            c_7 = _e551 * (1.0f - ((0.68f * (1.0f - metal::smoothstep(0.006f, 0.012f + aa_8.y, hinge_4))) * detail_4));
        }
        if ((bright_1 && !(wing_1)) && !(fin_1)) {
            metal::float3 _e561 = c_7;
            c_7 = _e561 * metal::mkfloat3(0.845f, 0.923f, 0.972f);
            float copper_1 = 1.0f - metal::smoothstep(0.026f, 0.032f + aa_8.y, metal::abs((x_10 - 0.812f) + (0.073f * z_4)));
            float enamel_arc_1 = metal::smoothstep(2.32f, 3.25f, z_4) * (1.0f - metal::smoothstep(5.3f, 6.09f, z_4));
            metal::float3 _e585 = c_7;
            c_7 = metal::mix(_e585, metal::mkfloat3(0.836f, 0.231f, 0.055f), copper_1 * enamel_arc_1);
        }
        metal::float3 _e592 = c_7;
        float _e597 = chrome_1;
        c_7 = metal::mix(_e592, metal::mkfloat3(0.31f, 0.36f, 0.408f), _e597);
        metal::float3 _e615 = c_7;
        c_7 = _e615 * ((1.0f + (0.105f * (_e435 - 0.5f))) + ((((0.156f * bevel_2) - (0.474f * seam_5)) - (0.504f * rivets_1)) * detail_4));
    }
    bool silver_2 = (alloy_1 && (s_15.part == 1.0f)) && (z_4 < 6.51f);
    if (silver_2) {
        metal::float3 _e633 = c_7;
        c_7 = _e633 * metal::mix(metal::mkfloat3(0.893f, 0.957f, 1.08f), metal::mkfloat3(1.047f, 0.98f, 0.919f), _e435);
    }
    float _e635 = chrome_1;
    float _e637 = sat(metal_5 + _e635);
    float _e640 = c_7.y;
    float _e641 = sat(_e640);
    float satin_1 = silver_2 ? (0.309f - (0.081f * _e641)) : 0.362f;

    float rough_5 = (glass_6 ? 0.143f : (rubber_2 ? 0.812f : (((alloy_1 ? satin_1 : 0.31f) + (0.094f * (_e435 - 0.5f))) + ((0.092f * (_e443 - 0.5f)) * detail_4))));
    metal::float3 _e670 = skyBase(r_24, g, noise_tex, repeat_samp, twilight_map);
    env_2 = metal::mix(metal::mkfloat3(0.032f, 0.081f, 0.103f), _e670, metal::smoothstep(-0.22f, 0.103f, r_24.y));
    metal::float2 _e677 = marine_drift(g);
    metal::float2 drift_4 = _e677 * 0.00038f;
    float _e684 = noise((r_24.xz * 4.12f) - drift_4, noise_tex, repeat_samp);
    float _e693 = noise((r_24.xz * 11.4f) - (drift_4 * 2.76f), noise_tex, repeat_samp);
    float distant_2 = (0.39f * _e684) + (0.14f * _e693);
    float _e703 = sat(r_24.y * 12.0f);
    metal::float3 _e707 = env_2;
    env_2 = _e707 + metal::mkfloat3((metal::smoothstep(0.21f, 0.464f, distant_2) * _e703) * 0.39f);
    metal::float3 _e723 = env_2;
    env_2 = _e723 + (metal::mkfloat3(0.43f, 0.482f, 0.53f) * metal::exp(-(metal::abs(r_24.y - 0.044f)) * 18.0f));
    metal::float3 _e727 = c_7;
    metal::float3 f0_2 = metal::mix(metal::mkfloat3(0.044f), _e727, _e637);
    metal::float3 fs_1 = f0_2 + ((metal::mkfloat3(1.0f) - f0_2) * metal::pow(1.0f - _e106, 5.0f));
    float _e743 = sat((n_41.y * 0.57f) + 0.5f);
    float _e744 = sunMask_1;
    float occluded_2 = (1.0f - _e744) * metal::smoothstep(0.018f, 0.161f, nl_3);
    metal::float3 _e751 = late_fill(g);
    metal::float3 fill_6 = (((_e751 * (0.087f + (0.246f * _e743))) * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * (1.0f - (0.31f * evening_1))) * (1.0f - (0.29f * occluded_2));
    metal::float3 _e772 = sunColor(g);
    float _e774 = vis_2;
    metal::float3 key_5 = ((_e772 * nl_3) * _e774) * (1.04f + (1.12f * evening_1));
    float _e782 = sat(metal::dot(r_24, l_6));
    float _e783 = vis_2;
    float blocked_3 = 1.0f - _e783;
    metal::float3 _e788 = env_2;
    metal::float3 _e789 = sunColor(g);
    env_2 = metal::max(metal::mkfloat3(0.0f), _e788 - ((_e789 * blocked_3) * (((0.454f * metal::pow(_e782, 23.0f)) + (0.81f * metal::pow(_e782, 162.0f))) + (1.02f * metal::pow(_e782, 920.0f)))));
    metal::float3 _e817 = env_2;
    env_2 = _e817 * ((1.0f - (0.38f * occluded_2)) * (1.0f - (0.27f * evening_1)));
    metal::float3 _e819 = c_7;
    color_2 = (_e819 * (fill_6 + key_5)) * (1.0f - (_e637 * 0.69f));
    metal::float3 _e828 = env_2;
    metal::float3 _e835 = color_2;
    color_2 = _e835 + ((_e828 * fs_1) * (0.94f - (0.36f * rough_5)));
    metal::float3 _e837 = brdf(n_41, v_43, l_6, rough_5, f0_2);
    metal::float3 _e841 = sunColor(g);
    float _e844 = vis_2;
    metal::float3 _e848 = color_2;
    color_2 = _e848 + ((((metal::min(_e837, metal::mkfloat3(3.8f)) * _e841) * nl_3) * _e844) * 1.71f);
    if (enamel_1 || alloy_1) {
        float coat_8 = 0.048f + (0.332f * metal::pow(1.0f - _e106, 3.0f));
        float _e860 = sat(metal::dot(r_24, l_6));
        float clear_5 = metal::pow(_e860, 249.0f);
        metal::float3 _e863 = env_2;
        metal::float3 _e866 = sunColor(g);
        float _e867 = vis_2;
        metal::float3 _e874 = color_2;
        color_2 = _e874 + (coat_8 * ((_e863 * 0.78f) + (((_e866 * _e867) * clear_5) * 4.1f)));
    }
    if (aft_1 && enamel_1) {
        float fold_5 = metal::abs(x_10 - 0.925f);
        float joint_8 = (z_4 + (0.722f * fold_5)) - (0.278f * metal::smoothstep(0.398f, 0.493f, fold_5));
        float contact_4 = metal::smoothstep(5.85f, 6.34f, joint_8);
        metal::float3 _e896 = color_2;
        color_2 = _e896 * (1.0f - (0.42f * contact_4));
        float jointMark_1 = 1.0f - metal::smoothstep(0.001f, 0.008f + aa_8.x, metal::abs(joint_8 - 6.177f));
        float hardware_1 = 1.0f - metal::smoothstep(0.005f, 0.015f + aa_8.x, metal::length(metal::mkfloat2(joint_8 - 6.137f, (metal::fract((fold_5 * 8.45f) + 0.28f) * 0.119f) - 0.06f)));
        metal::float3 _e940 = color_2;
        color_2 = _e940 * (1.0f - ((((0.24f * jointMark_1) + (0.32f * hardware_1)) * detail_4) * metal::smoothstep(0.17f, 0.28f, x_10)));
        float _e946 = band(z_4 * 0.938f, 0.0038f, aa_8.y);
        float _e954 = band((x_10 - (0.16f * z_4)) * 1.13f, 0.003f, aa_8.x);
        metal::float3 _e961 = color_2;
        color_2 = _e961 * (1.0f - ((0.27f * metal::max(_e946, _e954)) * detail_4));
    }
    if (aft_1 && alloy_1) {
        float grainMask_1 = 1.0f - metal::smoothstep(0.006f, 0.037f, aa_8.x + aa_8.y);
        float _e977 = noise(metal::mkfloat2(x_10 * 81.0f, z_4 * 8.0f), noise_tex, repeat_samp);
        float _e987 = noise(metal::mkfloat2(x_10 * 33.0f, z_4 * 19.0f), noise_tex, repeat_samp);
        float brush_3 = 1.0f + (grainMask_1 * ((0.37f * (_e977 - 0.5f)) + (0.134f * (_e987 - 0.5f))));
        float _e1001 = sat(r_24.y);
        float broad_1 = ((0.16f + (0.37f * _e743)) + (0.23f * _e1001)) + (0.11f * metal::pow(1.0f - _e106, 2.0f));
        float _e1018 = sat(1.0f - metal::abs(r_24.y - 0.15f));
        float bandSky_1 = metal::pow(_e1018, 8.0f);
        float brushedLight_1 = (0.027f + (0.21f * bandSky_1)) * (0.18f + (0.82f * _e743));
        float seamShade_1 = 1.0f - (0.24f * (1.0f - metal::smoothstep(0.017f, 0.093f, metal::abs(x_10 - 0.925f))));
        float _e1047 = noise(metal::mkfloat2(x_10 * 5.0f, z_4 * 11.0f), noise_tex, repeat_samp);
        float brushedWear_1 = 0.83f + (0.17f * _e1047);
        float soot_1 = 1.0f - (0.31f * metal::smoothstep(6.21f, 7.09f, z_4));
        metal::float3 skyLight_1 = metal::mix(metal::mkfloat3(0.79f, 0.84f, 0.94f), metal::mkfloat3(1.0f, 0.97f, 0.89f), _e743);
        metal::float3 _e1068 = c_7;
        metal::float3 satinMetal_1 = (((_e1068 * brush_3) * soot_1) * brushedWear_1) * ((broad_1 * skyLight_1) + (key_5 * 0.38f));
        metal::float3 _e1080 = color_2;
        float _e1088 = c_7.y;
        color_2 = satinMetal_1 + (((brushedLight_1 * skyLight_1) + (metal::min(metal::mkfloat3(0.42f), _e1080) * 0.16f)) * metal::smoothstep(0.03f, 0.19f, _e1088));
        metal::float3 _e1092 = color_2;
        color_2 = _e1092 * seamShade_1;
        if (s_15.part == 9.0f) {
            float folded_1 = metal::abs(x_10 - 0.925f);
            float border_1 = metal::abs((z_4 + (0.46f * folded_1)) - 7.161f);
            float wear_2 = 1.0f - metal::smoothstep(0.01f, 0.13f, border_1);
            metal::float3 darken_1 = metal::mix(metal::mkfloat3(0.75f, 0.69f, 0.63f), metal::mkfloat3(1.0f), metal::smoothstep(0.08f, 0.28f, border_1));
            metal::float3 _e1121 = color_2;
            float _e1127 = sat(nl_3 + 0.18f);
            float _e1132 = c_7.y;
            color_2 = (_e1121 * darken_1) + metal::mkfloat3(((0.105f * wear_2) * _e1127) * metal::smoothstep(0.052f, 0.14f, _e1132));
        }
        if (s_15.local[1] < 0.0f) {
            metal::float3 _e1141 = color_2;
            color_2 = _e1141 * 0.49f;
        }
        if ((s_15.part == 14.0f) && (x_10 < 0.23f)) {
            float groove_1 = 1.0f - metal::smoothstep(0.004f, 0.016f + aa_8.x, metal::abs(x_10 - 0.059f));
            metal::float3 _e1164 = color_2;
            color_2 = _e1164 * (1.0f - ((0.49f * groove_1) * detail_4));
        }
    }
    if (glass_6) {
        metal::float3 tint_12 = metal::mix(metal::mkfloat3(0.009f, 0.026f, 0.045f), metal::mkfloat3(0.126f, 0.086f, 0.044f), metal::pow(1.0f - _e106, 1.6f));
        metal::float3 _e1179 = env_2;
        float _e1194 = vis_2;
        float _e1197 = sat(metal::dot(r_24, l_6));
        color_2 = (tint_12 + (_e1179 * (0.13f + (0.26f * metal::pow(1.0f - _e106, 2.0f))))) + ((metal::mkfloat3(0.95f, 0.56f, 0.22f) * _e1194) * metal::pow(_e1197, 356.0f));
    }
    bool _e1202 = at_night(g);
    if (_e1202) {
        float coat_9 = (0.024f + (0.033f * _e637)) + (0.084f * metal::pow(1.0f - _e106, 3.0f));
        metal::float4 _e1217 = g.origin;
        metal::float3 _e1224 = night_air_reflection(s_15.p + _e1217.xyz, n_41, r_24, metal::min(0.94f, rough_5 + 0.27f), g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float horizonBand_1 = (metal::exp(-(metal::abs(r_24.y - 0.14f)) * 22.0f) * _e637) * _e743;
        float _e1241 = sat(metal::dot(n_41, metal::normalize(metal::mkfloat3(-0.68f, 0.76f, 0.14f))));
        float diffuse_2 = (0.042f + (0.33f * metal::pow(_e743, 4.0f))) + (0.67f * metal::pow(_e1241, 3.0f));
        metal::float3 _e1253 = c_7;
        metal::float3 _e1254 = c_7;
        metal::float3 finish_4 = metal::mix(_e1253, metal::mkfloat3(metal::dot(_e1254, metal::mkfloat3(0.21f, 0.72f, 0.07f))), 0.38f);
        color_2 = (((finish_4 * metal::mkfloat3(0.021f, 0.026f, 0.034f)) * diffuse_2) + ((coat_9 * _e1224) / (metal::mkfloat3(1.0f) + (5.0f * _e1224)))) + (metal::mkfloat3(0.025f, 0.028f, 0.034f) * horizonBand_1);
        if ((x_10 > 3.8f) && (s_15.occlusion.x < 0.5f)) {
            metal::float3 tip_2 = metal::mkfloat3(x_10 - 7.956f, s_15.local[1] + 0.105f, z_4 - 1.94f);
            metal::float3 nav_1 = (s_15.local[0] > 0.0f) ? metal::mkfloat3(0.002f, 1.0f, 0.19f) : metal::mkfloat3(1.0f, 0.007f, 0.002f);
            metal::float3 strip_2 = metal::mkfloat3(metal::max(0.0f, metal::abs(x_10 - 5.805f) - 1.355f), (s_15.local[1] - 0.08f) + (0.051f * (x_10 - 4.5f)), z_4 - 1.7f);
            metal::float3 _e1347 = color_2;
            color_2 = _e1347 + (((nav_1 * 0.115f) * metal::exp(-(metal::dot(tip_2, tip_2)) * 5.0f)) + (metal::mkfloat3(0.001f, 0.012f, 0.014f) * metal::exp(-(metal::dot(strip_2, strip_2)) * 12.0f)));
        }
        if ((z_4 > 5.8f) && (x_10 < 2.4f)) {
            metal::float3 hot_2 = metal::mkfloat3(x_10 - 0.925f, s_15.local[1], z_4 - 7.09f);
            float _e1373 = g.power.z;
            metal::float3 _e1375 = color_2;
            color_2 = _e1375 + ((metal::mkfloat3(0.055f, 0.012f, 0.002f) * metal::exp(-(metal::dot(hot_2, hot_2)) * 1.63f)) * _e1373);
        }
        if (metal::abs(s_15.paint.w - 10.0f) < 0.2f) {
            color_2 = s_15.paint.xyz * 0.21f;
        }
        if (metal::abs(s_15.paint.w - 11.0f) < 0.2f) {
            color_2 = s_15.paint.xyz * 2.3f;
        }
        if (metal::abs(s_15.paint.w - 4.0f) < 0.2f) {
            metal::float3 _e1406 = c_7;
            color_2 = 3.7f * _e1406;
        }
    }
    bool _e1409 = at_night(g);
    if ((!(_e1409) && (metal::abs(s_15.paint.w - 4.0f) < 0.2f)) || (metal::abs(s_15.paint.w - 6.0f) < 0.2f)) {
        metal::float3 _e1427 = c_7;
        float _e1432 = g.eye.w;
        metal::float3 _e1444 = color_2;
        color_2 = _e1444 + (_e1427 * (2.0f + (3.0f * metal::pow(metal::max(0.0f, metal::sin(_e1432 * 6.28f)), 20.0f))));
    }
    if ((s_15.part == 9.0f) && ((s_15.paint.w == 9.0f) || (s_15.paint.w == 12.0f))) {
        float heat_1 = g.power.z;
        metal::float2 local_11 = metal::mkfloat2(x_10 - 0.925f, s_15.local[1]);
        float _e1474 = g.eye.w;

        float bar_1 = metal::abs(local_11.y + (0.019 * metal::sin((local_11.x * 6.0) + (_e1474 * 4.0))));

        float hot_3 = ((1.0 - metal::smoothstep(0.02, 0.26, bar_1)) * (1.0 - (0.56 * metal::smoothstep(0.32, 0.65, metal::abs(local_11.x)))));
        float _e1528 = g.eye.w;
        float _e1534 = noise((local_11 * metal::mkfloat2(17.0f, 4.0f)) + (_e1528 * metal::mkfloat2(0.7f, 8.0f)), noise_tex, repeat_samp);
        bool inner_3 = s_15.paint.w == 9.0f;
        metal::float3 ramp_1 = metal::mix(metal::mkfloat3(1.0f, 0.05f, 0.008f), metal::mkfloat3(1.0f, 0.42f, 0.081f), hot_3);
        float sideFade_1 = 1.0f - (0.9f * metal::smoothstep(0.49f, 0.706f, metal::abs(local_11.x)));
        float gain_1 = (inner_3 ? (0.036f + ((2.16f * hot_3) * hot_3)) : (0.01f + (0.058f * hot_3))) * (0.56f + (0.65f * _e1534));
        float glint_4 = 1.0f - metal::smoothstep(0.13f, 0.225f, bar_1);
        metal::float3 _e1577 = c_7;
        metal::float3 reflected_2 = (_e1577 * ((fill_6 + (key_5 * 0.07f)) + metal::mkfloat3(0.09f))) * (inner_3 ? 0.28f : (0.47f + (glint_4 * 0.85f)));
        float ember_1 = metal::smoothstep(0.1f, 0.32f, bar_1) * (0.69f + (0.31f * _e1534));
        float line_4 = 1.0f - metal::smoothstep(0.19f, 0.46f, metal::abs(local_11.x));
        metal::float3 _e1607 = color_2;
        bool _e1610 = at_night(g);
        color_2 = (_e1610 ? (_e1607 * 0.14f) : reflected_2) + (((ramp_1 * heat_1) * gain_1) * sideFade_1);
        if (!(inner_3)) {
            float depth_8 = (z_4 + (0.17f * metal::abs(local_11.x))) + (0.032f * (_e1534 - 0.5f));
            float recess_1 = 1.0f - metal::smoothstep(0.49f, 0.73f, metal::abs(local_11.x));
            float rail_1 = 1.0f - metal::smoothstep(0.18f, 0.23f, bar_1);
            float hotEdge_1 = 1.0f - metal::smoothstep(6.51f, 6.96f, depth_8);
            float _e1648 = sq((depth_8 - 6.65f) * 10.1f);
            float thinCore_1 = metal::exp(-(_e1648)) * recess_1;
            metal::float3 coreColor_1 = metal::mix(metal::mkfloat3(0.74f, 0.026f, 0.005f), metal::mkfloat3(1.0f, 0.243f, 0.014f), thinCore_1);
            bool _e1667 = at_night(g);
            metal::float3 _e1677 = color_2;
            color_2 = _e1677 + ((((heat_1 * coreColor_1) * ember_1) * ((hotEdge_1 * 0.33f) + (thinCore_1 * (_e1667 ? 0.62f : 1.63f)))) * (0.76f + (line_4 * 0.5f)));
            metal::float3 _e1690 = color_2;
            color_2 = _e1690 + (((((heat_1 * rail_1) * hotEdge_1) * metal::mkfloat3(0.51f, 0.097f, 0.008f)) * (0.54f + _e1534)) * sideFade_1);
        }
    }
    float _e1695 = g.aero.x;
    float _e1699 = g.pulse.x;
    float _e1703 = g.pulse.y;
    if (metal::max(_e1695, metal::max(_e1699, _e1703)) > 0.007f) {
        metal::float4 _e1711 = g.eye;
        MistPixel _e1718 = mist_volume(-(v_43), metal::length(_e1711.xyz - s_15.p), s_15.clip.xy, g, noise_tex, repeat_samp);
        metal::float3 _e1719 = color_2;
        color_2 = metal::mix(_e1719, _e1718.color.xyz, _e1718.color.w);
    }
    metal::float3 _e1725 = color_2;
    metal::float4 _e1726 = tonemap(_e1725);
    return x2_other60(_e1726);
}

inline X2Out24 x2_skin_fs24(
  skin_fsInput varyings_47
, metal::float4 clip_25

, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_15 = { clip_25, varyings_47.p, varyings_47.n, varyings_47.paint, varyings_47.local, varyings_47.part, varyings_47.occlusion };
    float sunMask_1 = 1.0f;
    float vis_2 = 0.0f;
    metal::float3 c_6 = {};
    metal::float3 c_7 = {};

    float chrome_1 = 0.0f;
    metal::float3 env_2 = {};
    metal::float3 color_2 = {};
    metal::float3 p_91 = s_15.local;
    float x_10 = metal::abs(s_15.local[0]);
    float z_4 = s_15.local[2];
    metal::float4 _e7 = g.eye;
    metal::float3 v_43 = metal::normalize(_e7.xyz - s_15.p);
    metal::float3 _e13 = metal::dfdx(s_15.p);
    metal::float3 _e15 = metal::dfdy(s_15.p);
    metal::float3 normal_6 = (metal::length(s_15.n) > 0.1f) ? metal::normalize(s_15.n) : metal::normalize(metal::cross(_e13, _e15));
    metal::float3 n_41 = (metal::dot(normal_6, v_43) > 0.0f) ? normal_6 : -(normal_6);
    bool _e30 = no_direct_sun(g);
    metal::float4 _e33 = g.sun;
    metal::float3 l_6 = _e33.xyz;
    float _e36 = sat(metal::dot(n_41, l_6));
    bool _e38 = at_night(g);
    float nl_3 = (_e30 && !(_e38)) ? 0.0f : _e36;
    if (!(_e30)) {
        float _e48 = fuselage_sun(s_15.p, n_41, nl_3, g, shadow_tex, shadow_sampler);
        sunMask_1 = _e48;
        float _e49 = sunMask_1;
        float _e53 = g.atmosphere.z;
        metal::float4 _e61 = g.origin;
        float _e65 = sun_visibility(_e61.xyz + s_15.p, g, noise_tex, repeat_samp);
        vis_2 = (_e49 * (1.0f - (0.96f * _e53))) * _e65;
        float _e70 = g.optics.x;
        if (_e70 > 0.5f) {
            metal::float4 _e76 = g.origin;
            float _e80 = town_sun(s_15.p + _e76.xyz, 0.0f, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e81 = vis_2;
            vis_2 = _e81 * _e80;
        } else {
            float _e84 = district_shadow(s_15.p, g, shadow_sampler, district_depth);
            float _e85 = vis_2;
            vis_2 = _e85 * _e84;
        }
    }
    float _e96 = g.climate.x;
    float _e97 = sat(_e96);
    float evening_1 = (1.0f - metal::smoothstep(0.16f, 0.58f, l_6.y)) * (1.0f - (0.74f * _e97));
    metal::float3 r_24 = metal::reflect(-(v_43), n_41);
    float _e106 = sat(metal::dot(n_41, v_43));
    if (s_15.part >= 20.0f) {
        metal::float3 base_7 = s_15.paint.xyz * s_15.paint.xyz;
        if (s_15.paint.w > 2.5f) {
            metal::float4 _e123 = tonemap(s_15.paint.xyz * 1.6f);
            return x2_other24(_e123);
        }
        bool metal_4 = s_15.paint.w > 0.5f;
        bool lens_2 = s_15.paint.w > 1.5f;
        float hemi_1 = 0.32f + (0.2f * n_41.y);
        float _e148 = g.sun.w;
        metal::float3 key_4 = metal::mix(metal::mkfloat3(1.1f, 0.61f, 0.32f), metal::mkfloat3(1.19f, 1.11f, 1.0f), _e148);
        float fresnel_6 = metal::pow(1.0f - _e106, 4.0f);
        float _e155 = sat(metal::dot(r_24, l_6));
        float _e160 = vis_2;
        float spec_3 = metal::pow(_e155, metal_4 ? 95.0f : 28.0f) * _e160;
        metal::float3 _e162 = late_fill(g);
        float _e170 = vis_2;
        c_6 = (base_7 * (((_e162 * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * hemi_1) + ((key_4 * nl_3) * _e170))) + ((key_4 * spec_3) * (metal_4 ? 0.5f : 0.11f));
        float _e188 = sat(r_24.y + 0.2f);
        metal::float3 _e197 = c_6;
        c_6 = _e197 + ((metal::mkfloat3(0.53f, 0.72f, 0.94f) * _e188) * ((fresnel_6 * 0.14f) + (lens_2 ? 0.071f : 0.008f)));
        bool _e199 = at_night(g);
        if (_e199) {
            c_6 = ((base_7 * metal::mkfloat3(0.022f, 0.034f, 0.065f)) * hemi_1) + (metal::mkfloat3(0.01f, 0.019f, 0.032f) * fresnel_6);
        }
        metal::float3 _e212 = c_6;
        metal::float4 _e213 = tonemap(_e212);
        return x2_other24(_e213);
    }
    bool alloy_1 = metal::abs(s_15.paint.w - 2.0f) < 0.35f;
    bool glass_6 = s_15.part == 2.0f;
    bool panel_1 = (s_15.part == 0.0f) && (s_15.paint.w < 2.5f);


    bool enamel_1 = (s_15.paint.w < 1.5f);
    bool rubber_2 = metal::abs(s_15.paint.w - 7.0f) < 0.35f;
    bool aft_1 = (s_15.part == 9.0f) || (s_15.part == 14.0f);
    float metal_5 = alloy_1 ? 0.865f : (enamel_1 ? 0.33f : 0.0f);
    c_7 = metal::pow(metal::max(s_15.paint.xyz, metal::mkfloat3(0.001f)), metal::mkfloat3(1.78f));

    float _e310 = metal::fwidth(s_15.local[0]);
    float _e314 = metal::fwidth(s_15.local[2]);

    bool fin_1 = (s_15.local[1] > 0.84f) && (x_10 > 1.6f);
    bool wing_1 = (s_15.local[1] < 0.44f) && (x_10 > 2.15f);
    float u_21 = x_10 - 1.33f;
    float chord_2 = (4.52f - (u_21 * 0.17f)) - z_4;
    float port_2 = fin_1 ? s_15.local[1] : (x_10 + (s_15.local[1] * 0.36f));
    metal::float2 uv_39 = wing_1 ? metal::mkfloat2((u_21 + (0.17f * z_4)) * 1.046f, chord_2 * 1.03f) : metal::mkfloat2(port_2 * 1.56f, (z_4 * 0.761f) - (0.17f * port_2));
    metal::float2 _e385 = metal::fwidth(uv_39);
    metal::float2 aa_8 = metal::max(metal::mkfloat2(0.001f), _e385);
    float detail_4 = 1.0f - metal::smoothstep(0.042f, 0.178f, metal::max(aa_8.x, aa_8.y));
    float _e398 = band(uv_39.x, 0.0027f, aa_8.x);
    float _e402 = band(uv_39.y, 0.0033f, aa_8.y);
    float seam_5 = metal::max(_e398, _e402);
    float _e409 = band(uv_39.x - 0.005f, 0.0025f, aa_8.x);
    float _e415 = band(uv_39.y - 0.006f, 0.0035f, aa_8.y);
    float bevel_2 = metal::max(_e409, _e415);
    float pitch_8 = uv_39.y * 10.0f;
    float _e425 = band(uv_39.x - 0.024f, 0.007f, aa_8.x);
    float _e430 = band(pitch_8, 0.064f, aa_8.y * 10.0f);
    float rivets_1 = _e425 * _e430;
    float _e435 = noise(metal::floor(uv_39) * 0.41f, noise_tex, repeat_samp);
    float _e443 = noise(metal::mkfloat2(uv_39.x * 96.0f, uv_39.y * 13.0f), noise_tex, repeat_samp);
    if (panel_1) {
        float _e447 = c_7.x;
        float _e451 = c_7.z;
        bool bright_1 = (_e447 > 0.25f) && (_e451 > 0.2f);
        if (bright_1 && wing_1) {
            float stripe_5 = (z_4 - 1.62f) - ((x_10 - 4.0f) * 0.635f);
            if (metal::abs(stripe_5) < 0.47f) {
                c_7 = metal::mkfloat3(0.012f, 0.041f, 0.085f);
            }
            if (((metal::abs(stripe_5 - 0.065f) < 0.085f) || (metal::abs(stripe_5 - 0.68f) < 0.048f)) || (x_10 > 7.63f)) {
                c_7 = metal::mkfloat3(0.973f, 0.236f, 0.015f);
            }
            if ((metal::abs(stripe_5 + 0.527f) < 0.016f) || (metal::abs(x_10 - 7.449f) < 0.027f)) {
                chrome_1 = 0.72f;
            }
        }
        if (fin_1) {
            float stripe_6 = s_15.local[1] + (0.206f * z_4);
            if (stripe_6 > 2.48f) {
                c_7 = metal::mkfloat3(0.012f, 0.032f, 0.069f);
            }
            if ((metal::abs(stripe_6 - 3.74f) < 0.163f) || (s_15.local[1] > 3.13f)) {
                c_7 = metal::mkfloat3(1.0f, 0.28f, 0.018f);
            }
            if (metal::abs(stripe_6 - 3.48f) < 0.044f) {
                c_7 = metal::mkfloat3(0.92f, 0.89f, 0.84f);
            }
            float hinge_4 = metal::abs((z_4 - 4.59f) - (0.317f * s_15.local[1]));
            metal::float3 _e551 = c_7;
            c_7 = _e551 * (1.0f - ((0.68f * (1.0f - metal::smoothstep(0.006f, 0.012f + aa_8.y, hinge_4))) * detail_4));
        }
        if ((bright_1 && !(wing_1)) && !(fin_1)) {
            metal::float3 _e561 = c_7;
            c_7 = _e561 * metal::mkfloat3(0.845f, 0.923f, 0.972f);
            float copper_1 = 1.0f - metal::smoothstep(0.026f, 0.032f + aa_8.y, metal::abs((x_10 - 0.812f) + (0.073f * z_4)));
            float enamel_arc_1 = metal::smoothstep(2.32f, 3.25f, z_4) * (1.0f - metal::smoothstep(5.3f, 6.09f, z_4));
            metal::float3 _e585 = c_7;
            c_7 = metal::mix(_e585, metal::mkfloat3(0.836f, 0.231f, 0.055f), copper_1 * enamel_arc_1);
        }
        metal::float3 _e592 = c_7;
        float _e597 = chrome_1;
        c_7 = metal::mix(_e592, metal::mkfloat3(0.31f, 0.36f, 0.408f), _e597);
        metal::float3 _e615 = c_7;
        c_7 = _e615 * ((1.0f + (0.105f * (_e435 - 0.5f))) + ((((0.156f * bevel_2) - (0.474f * seam_5)) - (0.504f * rivets_1)) * detail_4));
    }
    bool silver_2 = (alloy_1 && (s_15.part == 1.0f)) && (z_4 < 6.51f);
    if (silver_2) {
        metal::float3 _e633 = c_7;
        c_7 = _e633 * metal::mix(metal::mkfloat3(0.893f, 0.957f, 1.08f), metal::mkfloat3(1.047f, 0.98f, 0.919f), _e435);
    }
    float _e635 = chrome_1;
    float _e637 = sat(metal_5 + _e635);
    float _e640 = c_7.y;
    float _e641 = sat(_e640);
    float satin_1 = silver_2 ? (0.309f - (0.081f * _e641)) : 0.362f;

    float rough_5 = (glass_6 ? 0.143f : (rubber_2 ? 0.812f : (((alloy_1 ? satin_1 : 0.31f) + (0.094f * (_e435 - 0.5f))) + ((0.092f * (_e443 - 0.5f)) * detail_4))));
    metal::float3 _e670 = skyBase(r_24, g, noise_tex, repeat_samp, twilight_map);
    env_2 = metal::mix(metal::mkfloat3(0.032f, 0.081f, 0.103f), _e670, metal::smoothstep(-0.22f, 0.103f, r_24.y));
    metal::float2 _e677 = marine_drift(g);
    metal::float2 drift_4 = _e677 * 0.00038f;
    float _e684 = noise((r_24.xz * 4.12f) - drift_4, noise_tex, repeat_samp);
    float _e693 = noise((r_24.xz * 11.4f) - (drift_4 * 2.76f), noise_tex, repeat_samp);
    float distant_2 = (0.39f * _e684) + (0.14f * _e693);
    float _e703 = sat(r_24.y * 12.0f);
    metal::float3 _e707 = env_2;
    env_2 = _e707 + metal::mkfloat3((metal::smoothstep(0.21f, 0.464f, distant_2) * _e703) * 0.39f);
    metal::float3 _e723 = env_2;
    env_2 = _e723 + (metal::mkfloat3(0.43f, 0.482f, 0.53f) * metal::exp(-(metal::abs(r_24.y - 0.044f)) * 18.0f));
    metal::float3 _e727 = c_7;
    metal::float3 f0_2 = metal::mix(metal::mkfloat3(0.044f), _e727, _e637);
    metal::float3 fs_1 = f0_2 + ((metal::mkfloat3(1.0f) - f0_2) * metal::pow(1.0f - _e106, 5.0f));
    float _e743 = sat((n_41.y * 0.57f) + 0.5f);
    float _e744 = sunMask_1;
    float occluded_2 = (1.0f - _e744) * metal::smoothstep(0.018f, 0.161f, nl_3);
    metal::float3 _e751 = late_fill(g);
    metal::float3 fill_6 = (((_e751 * (0.087f + (0.246f * _e743))) * metal::mkfloat3(0.76f, 0.88f, 1.0f)) * (1.0f - (0.31f * evening_1))) * (1.0f - (0.29f * occluded_2));
    metal::float3 _e772 = sunColor(g);
    float _e774 = vis_2;
    metal::float3 key_5 = ((_e772 * nl_3) * _e774) * (1.04f + (1.12f * evening_1));
    float _e782 = sat(metal::dot(r_24, l_6));
    float _e783 = vis_2;
    float blocked_3 = 1.0f - _e783;
    metal::float3 _e788 = env_2;
    metal::float3 _e789 = sunColor(g);
    env_2 = metal::max(metal::mkfloat3(0.0f), _e788 - ((_e789 * blocked_3) * (((0.454f * metal::pow(_e782, 23.0f)) + (0.81f * metal::pow(_e782, 162.0f))) + (1.02f * metal::pow(_e782, 920.0f)))));
    metal::float3 _e817 = env_2;
    env_2 = _e817 * ((1.0f - (0.38f * occluded_2)) * (1.0f - (0.27f * evening_1)));
    metal::float3 _e819 = c_7;
    color_2 = (_e819 * (fill_6 + key_5)) * (1.0f - (_e637 * 0.69f));
    metal::float3 _e828 = env_2;
    metal::float3 _e835 = color_2;
    color_2 = _e835 + ((_e828 * fs_1) * (0.94f - (0.36f * rough_5)));
    metal::float3 _e837 = brdf(n_41, v_43, l_6, rough_5, f0_2);
    metal::float3 _e841 = sunColor(g);
    float _e844 = vis_2;
    metal::float3 _e848 = color_2;
    color_2 = _e848 + ((((metal::min(_e837, metal::mkfloat3(3.8f)) * _e841) * nl_3) * _e844) * 1.71f);
    if (enamel_1 || alloy_1) {
        float coat_8 = 0.048f + (0.332f * metal::pow(1.0f - _e106, 3.0f));
        float _e860 = sat(metal::dot(r_24, l_6));
        float clear_5 = metal::pow(_e860, 249.0f);
        metal::float3 _e863 = env_2;
        metal::float3 _e866 = sunColor(g);
        float _e867 = vis_2;
        metal::float3 _e874 = color_2;
        color_2 = _e874 + (coat_8 * ((_e863 * 0.78f) + (((_e866 * _e867) * clear_5) * 4.1f)));
    }
    if (aft_1 && enamel_1) {
        float fold_5 = metal::abs(x_10 - 0.925f);
        float joint_8 = (z_4 + (0.722f * fold_5)) - (0.278f * metal::smoothstep(0.398f, 0.493f, fold_5));
        float contact_4 = metal::smoothstep(5.85f, 6.34f, joint_8);
        metal::float3 _e896 = color_2;
        color_2 = _e896 * (1.0f - (0.42f * contact_4));
        float jointMark_1 = 1.0f - metal::smoothstep(0.001f, 0.008f + aa_8.x, metal::abs(joint_8 - 6.177f));
        float hardware_1 = 1.0f - metal::smoothstep(0.005f, 0.015f + aa_8.x, metal::length(metal::mkfloat2(joint_8 - 6.137f, (metal::fract((fold_5 * 8.45f) + 0.28f) * 0.119f) - 0.06f)));
        metal::float3 _e940 = color_2;
        color_2 = _e940 * (1.0f - ((((0.24f * jointMark_1) + (0.32f * hardware_1)) * detail_4) * metal::smoothstep(0.17f, 0.28f, x_10)));
        float _e946 = band(z_4 * 0.938f, 0.0038f, aa_8.y);
        float _e954 = band((x_10 - (0.16f * z_4)) * 1.13f, 0.003f, aa_8.x);
        metal::float3 _e961 = color_2;
        color_2 = _e961 * (1.0f - ((0.27f * metal::max(_e946, _e954)) * detail_4));
    }
    if (aft_1 && alloy_1) {
        float grainMask_1 = 1.0f - metal::smoothstep(0.006f, 0.037f, aa_8.x + aa_8.y);
        float _e977 = noise(metal::mkfloat2(x_10 * 81.0f, z_4 * 8.0f), noise_tex, repeat_samp);
        float _e987 = noise(metal::mkfloat2(x_10 * 33.0f, z_4 * 19.0f), noise_tex, repeat_samp);
        float brush_3 = 1.0f + (grainMask_1 * ((0.37f * (_e977 - 0.5f)) + (0.134f * (_e987 - 0.5f))));
        float _e1001 = sat(r_24.y);
        float broad_1 = ((0.16f + (0.37f * _e743)) + (0.23f * _e1001)) + (0.11f * metal::pow(1.0f - _e106, 2.0f));
        float _e1018 = sat(1.0f - metal::abs(r_24.y - 0.15f));
        float bandSky_1 = metal::pow(_e1018, 8.0f);
        float brushedLight_1 = (0.027f + (0.21f * bandSky_1)) * (0.18f + (0.82f * _e743));
        float seamShade_1 = 1.0f - (0.24f * (1.0f - metal::smoothstep(0.017f, 0.093f, metal::abs(x_10 - 0.925f))));
        float _e1047 = noise(metal::mkfloat2(x_10 * 5.0f, z_4 * 11.0f), noise_tex, repeat_samp);
        float brushedWear_1 = 0.83f + (0.17f * _e1047);
        float soot_1 = 1.0f - (0.31f * metal::smoothstep(6.21f, 7.09f, z_4));
        metal::float3 skyLight_1 = metal::mix(metal::mkfloat3(0.79f, 0.84f, 0.94f), metal::mkfloat3(1.0f, 0.97f, 0.89f), _e743);
        metal::float3 _e1068 = c_7;
        metal::float3 satinMetal_1 = (((_e1068 * brush_3) * soot_1) * brushedWear_1) * ((broad_1 * skyLight_1) + (key_5 * 0.38f));
        metal::float3 _e1080 = color_2;
        float _e1088 = c_7.y;
        color_2 = satinMetal_1 + (((brushedLight_1 * skyLight_1) + (metal::min(metal::mkfloat3(0.42f), _e1080) * 0.16f)) * metal::smoothstep(0.03f, 0.19f, _e1088));
        metal::float3 _e1092 = color_2;
        color_2 = _e1092 * seamShade_1;
        if (s_15.part == 9.0f) {
            float folded_1 = metal::abs(x_10 - 0.925f);
            float border_1 = metal::abs((z_4 + (0.46f * folded_1)) - 7.161f);
            float wear_2 = 1.0f - metal::smoothstep(0.01f, 0.13f, border_1);
            metal::float3 darken_1 = metal::mix(metal::mkfloat3(0.75f, 0.69f, 0.63f), metal::mkfloat3(1.0f), metal::smoothstep(0.08f, 0.28f, border_1));
            metal::float3 _e1121 = color_2;
            float _e1127 = sat(nl_3 + 0.18f);
            float _e1132 = c_7.y;
            color_2 = (_e1121 * darken_1) + metal::mkfloat3(((0.105f * wear_2) * _e1127) * metal::smoothstep(0.052f, 0.14f, _e1132));
        }
        if (s_15.local[1] < 0.0f) {
            metal::float3 _e1141 = color_2;
            color_2 = _e1141 * 0.49f;
        }
        if ((s_15.part == 14.0f) && (x_10 < 0.23f)) {
            float groove_1 = 1.0f - metal::smoothstep(0.004f, 0.016f + aa_8.x, metal::abs(x_10 - 0.059f));
            metal::float3 _e1164 = color_2;
            color_2 = _e1164 * (1.0f - ((0.49f * groove_1) * detail_4));
        }
    }
    if (glass_6) {
        metal::float3 tint_12 = metal::mix(metal::mkfloat3(0.009f, 0.026f, 0.045f), metal::mkfloat3(0.126f, 0.086f, 0.044f), metal::pow(1.0f - _e106, 1.6f));
        metal::float3 _e1179 = env_2;
        float _e1194 = vis_2;
        float _e1197 = sat(metal::dot(r_24, l_6));
        color_2 = (tint_12 + (_e1179 * (0.13f + (0.26f * metal::pow(1.0f - _e106, 2.0f))))) + ((metal::mkfloat3(0.95f, 0.56f, 0.22f) * _e1194) * metal::pow(_e1197, 356.0f));
    }
    bool _e1202 = at_night(g);
    if (_e1202) {
        float coat_9 = (0.024f + (0.033f * _e637)) + (0.084f * metal::pow(1.0f - _e106, 3.0f));
        metal::float4 _e1217 = g.origin;
        metal::float3 _e1224 = night_air_reflection(s_15.p + _e1217.xyz, n_41, r_24, metal::min(0.94f, rough_5 + 0.27f), g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float horizonBand_1 = (metal::exp(-(metal::abs(r_24.y - 0.14f)) * 22.0f) * _e637) * _e743;
        float _e1241 = sat(metal::dot(n_41, metal::normalize(metal::mkfloat3(-0.68f, 0.76f, 0.14f))));
        float diffuse_2 = (0.042f + (0.33f * metal::pow(_e743, 4.0f))) + (0.67f * metal::pow(_e1241, 3.0f));
        metal::float3 _e1253 = c_7;
        metal::float3 _e1254 = c_7;
        metal::float3 finish_4 = metal::mix(_e1253, metal::mkfloat3(metal::dot(_e1254, metal::mkfloat3(0.21f, 0.72f, 0.07f))), 0.38f);
        color_2 = (((finish_4 * metal::mkfloat3(0.021f, 0.026f, 0.034f)) * diffuse_2) + ((coat_9 * _e1224) / (metal::mkfloat3(1.0f) + (5.0f * _e1224)))) + (metal::mkfloat3(0.025f, 0.028f, 0.034f) * horizonBand_1);
        if ((x_10 > 3.8f) && (s_15.occlusion.x < 0.5f)) {
            metal::float3 tip_2 = metal::mkfloat3(x_10 - 7.956f, s_15.local[1] + 0.105f, z_4 - 1.94f);
            metal::float3 nav_1 = (s_15.local[0] > 0.0f) ? metal::mkfloat3(0.002f, 1.0f, 0.19f) : metal::mkfloat3(1.0f, 0.007f, 0.002f);
            metal::float3 strip_2 = metal::mkfloat3(metal::max(0.0f, metal::abs(x_10 - 5.805f) - 1.355f), (s_15.local[1] - 0.08f) + (0.051f * (x_10 - 4.5f)), z_4 - 1.7f);
            metal::float3 _e1347 = color_2;
            color_2 = _e1347 + (((nav_1 * 0.115f) * metal::exp(-(metal::dot(tip_2, tip_2)) * 5.0f)) + (metal::mkfloat3(0.001f, 0.012f, 0.014f) * metal::exp(-(metal::dot(strip_2, strip_2)) * 12.0f)));
        }
        if ((z_4 > 5.8f) && (x_10 < 2.4f)) {
            metal::float3 hot_2 = metal::mkfloat3(x_10 - 0.925f, s_15.local[1], z_4 - 7.09f);
            float _e1373 = g.power.z;
            metal::float3 _e1375 = color_2;
            color_2 = _e1375 + ((metal::mkfloat3(0.055f, 0.012f, 0.002f) * metal::exp(-(metal::dot(hot_2, hot_2)) * 1.63f)) * _e1373);
        }
        if (metal::abs(s_15.paint.w - 10.0f) < 0.2f) {
            color_2 = s_15.paint.xyz * 0.21f;
        }
        if (metal::abs(s_15.paint.w - 11.0f) < 0.2f) {
            color_2 = s_15.paint.xyz * 2.3f;
        }
        if (metal::abs(s_15.paint.w - 4.0f) < 0.2f) {
            metal::float3 _e1406 = c_7;
            color_2 = 3.7f * _e1406;
        }
    }
    bool _e1409 = at_night(g);
    if ((!(_e1409) && (metal::abs(s_15.paint.w - 4.0f) < 0.2f)) || (metal::abs(s_15.paint.w - 6.0f) < 0.2f)) {
        metal::float3 _e1427 = c_7;
        float _e1432 = g.eye.w;
        metal::float3 _e1444 = color_2;
        color_2 = _e1444 + (_e1427 * (2.0f + (3.0f * metal::pow(metal::max(0.0f, metal::sin(_e1432 * 6.28f)), 20.0f))));
    }
    if ((s_15.part == 9.0f) && ((s_15.paint.w == 9.0f) || (s_15.paint.w == 12.0f))) {
        float heat_1 = g.power.z;
        metal::float2 local_11 = metal::mkfloat2(x_10 - 0.925f, s_15.local[1]);
        float _e1474 = g.eye.w;

        float bar_1 = metal::abs(local_11.y + (0.019 * metal::sin((local_11.x * 6.0) + (_e1474 * 4.0))));

        float hot_3 = ((1.0 - metal::smoothstep(0.02, 0.26, bar_1)) * (1.0 - (0.56 * metal::smoothstep(0.32, 0.65, metal::abs(local_11.x)))));
        float _e1528 = g.eye.w;
        float _e1534 = noise((local_11 * metal::mkfloat2(17.0f, 4.0f)) + (_e1528 * metal::mkfloat2(0.7f, 8.0f)), noise_tex, repeat_samp);
        bool inner_3 = s_15.paint.w == 9.0f;
        metal::float3 ramp_1 = metal::mix(metal::mkfloat3(1.0f, 0.05f, 0.008f), metal::mkfloat3(1.0f, 0.42f, 0.081f), hot_3);
        float sideFade_1 = 1.0f - (0.9f * metal::smoothstep(0.49f, 0.706f, metal::abs(local_11.x)));
        float gain_1 = (inner_3 ? (0.036f + ((2.16f * hot_3) * hot_3)) : (0.01f + (0.058f * hot_3))) * (0.56f + (0.65f * _e1534));
        float glint_4 = 1.0f - metal::smoothstep(0.13f, 0.225f, bar_1);
        metal::float3 _e1577 = c_7;
        metal::float3 reflected_2 = (_e1577 * ((fill_6 + (key_5 * 0.07f)) + metal::mkfloat3(0.09f))) * (inner_3 ? 0.28f : (0.47f + (glint_4 * 0.85f)));
        float ember_1 = metal::smoothstep(0.1f, 0.32f, bar_1) * (0.69f + (0.31f * _e1534));
        float line_4 = 1.0f - metal::smoothstep(0.19f, 0.46f, metal::abs(local_11.x));
        metal::float3 _e1607 = color_2;
        bool _e1610 = at_night(g);
        color_2 = (_e1610 ? (_e1607 * 0.14f) : reflected_2) + (((ramp_1 * heat_1) * gain_1) * sideFade_1);
        if (!(inner_3)) {
            float depth_8 = (z_4 + (0.17f * metal::abs(local_11.x))) + (0.032f * (_e1534 - 0.5f));
            float recess_1 = 1.0f - metal::smoothstep(0.49f, 0.73f, metal::abs(local_11.x));
            float rail_1 = 1.0f - metal::smoothstep(0.18f, 0.23f, bar_1);
            float hotEdge_1 = 1.0f - metal::smoothstep(6.51f, 6.96f, depth_8);
            float _e1648 = sq((depth_8 - 6.65f) * 10.1f);
            float thinCore_1 = metal::exp(-(_e1648)) * recess_1;
            metal::float3 coreColor_1 = metal::mix(metal::mkfloat3(0.74f, 0.026f, 0.005f), metal::mkfloat3(1.0f, 0.243f, 0.014f), thinCore_1);
            bool _e1667 = at_night(g);
            metal::float3 _e1677 = color_2;
            color_2 = _e1677 + ((((heat_1 * coreColor_1) * ember_1) * ((hotEdge_1 * 0.33f) + (thinCore_1 * (_e1667 ? 0.62f : 1.63f)))) * (0.76f + (line_4 * 0.5f)));
            metal::float3 _e1690 = color_2;
            color_2 = _e1690 + (((((heat_1 * rail_1) * hotEdge_1) * metal::mkfloat3(0.51f, 0.097f, 0.008f)) * (0.54f + _e1534)) * sideFade_1);
        }
    }
    float _e1695 = g.aero.x;
    float _e1699 = g.pulse.x;
    float _e1703 = g.pulse.y;
    if (metal::max(_e1695, metal::max(_e1699, _e1703)) > 0.007f) {
        metal::float4 _e1711 = g.eye;
        MistPixel _e1718 = mist_volume(-(v_43), metal::length(_e1711.xyz - s_15.p), s_15.clip.xy, g, noise_tex, repeat_samp);
        metal::float3 _e1719 = color_2;
        color_2 = metal::mix(_e1719, _e1718.color.xyz, _e1718.color.w);
    }
    metal::float3 _e1725 = color_2;
    metal::float4 _e1726 = tonemap(_e1725);
    return x2_other24(_e1726);
}

inline X2Out60 x2_deck_fs60(
  deck_fsInput varyings_39
, metal::float4 clip_21
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> letters
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_12 = { clip_21, varyings_39.p, varyings_39.n, varyings_39.paint, varyings_39.local, varyings_39.part, varyings_39.occlusion };
    float reach = 0.0f;
    metal::float3 c_4 = {};
    metal::float3 env_1 = {};
    float id_8 = s_12.part;
    metal::float3 p_88 = s_12.local;
    metal::float3 n_39 = metal::normalize(s_12.n);
    metal::float4 _e7 = g.eye;
    metal::float3 eye_13 = metal::normalize(_e7.xyz - s_12.p);
    metal::float4 _e14 = g.sun;
    float _e19 = sat(metal::dot(n_39, metal::normalize(_e14.xyz + eye_13)));
    metal::float4 _e23 = g.body[1];
    float _e26 = sat(metal::dot(n_39, _e23.xyz));
    if (((id_8 >= 11.0f) && (id_8 <= 13.0f)) && (s_12.local[2] > -0.613f)) {
        metal::float2 u_20 = (metal::mkfloat3(p_88).xy - metal::mkfloat2((id_8 - 12.0f) * 0.338f, -0.297f)) / metal::mkfloat2(0.125f);
        float bezel = metal::smoothstep(0.82f, 1.0f, metal::max(metal::abs(u_20.x), metal::abs(u_20.y)));
        float _e58 = sat(metal::dot(n_39, eye_13));
        float coat_6 = (0.12f + bezel) * (0.06f + (0.84f * metal::pow(1.0f - _e58, 3.0f)));
        metal::float3 _e70 = skyBase(metal::reflect(-(eye_13), n_39), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sky_6 = metal::min(_e70, metal::mkfloat3(1.0f));
        metal::float3 _e74 = display(u_20, id_8, g, repeat_samp, height_tex, letters);
        float lens_1 = (1.0f - (0.14f * bezel)) - (0.06f * metal::dot(u_20, u_20));
        float _e90 = g.page.w;
        metal::float3 edgeLight = ((metal::mkfloat3(0.014f, 0.074f, 0.077f) * _e90) * bezel) * (0.43f + (0.49f * u_20.y));
        float _e104 = g.page.w;
        metal::float4 _e112 = tonemap(((((_e74 * 1.32f) * _e104) * lens_1) + ((coat_6 * sky_6) * 0.53f)) + edgeLight);
        return x2_other60(_e112);
    }
    if ((id_8 == 25.0f) || (id_8 == 26.0f)) {
        metal::float2 uv_37 = (metal::mkfloat3(p_88).xy - metal::mkfloat2((id_8 == 26.0f) ? 0.224f : -0.224f, -0.548f)) / metal::mkfloat2(0.052f);
        metal::float3 _e132 = skyBase(metal::reflect(-(eye_13), n_39), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 coat_7 = (_e132 * 0.053f) * (1.0f + (0.42f * uv_37.y));
        metal::float3 _e143 = standby(uv_37, id_8 == 26.0f, g, repeat_samp, letters);
        metal::float4 _e145 = tonemap(_e143 + coat_7);
        return x2_other60(_e145);
    }
    if (id_8 == 15.0f) {
        float _e155 = g.page.w;
        metal::float4 _e157 = tonemap((s_12.paint.xyz * 1.53f) * _e155);
        return x2_other60(_e157);
    }
    if ((id_8 >= 19.0f) && (id_8 <= 21.0f)) {
        float _e166 = g.controls.w;
        float _e172 = g.controls.w;
        bool moving = (_e166 > 0.016f) && (_e172 < 0.985f);
        float _e179 = g.flap.z;
        metal::float4 _e182 = g.system;
        float wheel_1 = metal::mkfloat3(_e179, _e182.xz)[static_cast<uint>(id_8 - 19.0f)];
        float _e196 = sat(wheel_1 * 7.0f);
        float _e205 = g.controls.w;
        metal::float3 state_1 = (_e205 >= 0.985f) ? (mint * (0.77f + (0.76f * _e196))) : metal::mkfloat3(0.034f, 0.07f, 0.072f);
        float _e213 = g.eye.w;
        float _e226 = g.page.w;
        metal::float4 _e228 = tonemap((moving ? (amber * (0.62f + (0.42f * metal::sin(_e213 * 15.0f)))) : state_1) * _e226);
        return x2_other60(_e228);
    }
    if (id_8 == 22.0f) {
        float _e242 = g.panel.w;
        float _e249 = g.page.w;
        metal::float4 _e251 = tonemap(((_e242 > 1.0f) ? metal::mkfloat3(1.52f, 0.68704f, 0.05624f) : metal::mkfloat3(0.08f, 0.05f, 0.025f)) * _e249);
        return x2_other60(_e251);
    }
    float rough_4 = s_12.paint.w;
    metal::float2 brush_2 = metal::mkfloat2(s_12.local[0] + (s_12.local[2] * 0.44f), s_12.local[1] + (s_12.local[2] * 0.76f));
    metal::float2 _e267 = metal::fwidth(brush_2);
    float grain_5 = 1.0f - metal::smoothstep(0.0005f, 0.0032f, metal::length(_e267));
    metal::float2 _e273 = rotate(brush_2, 0.72f);
    metal::float2 wave_2 = _e273 * 1580.0f;
    float threads = metal::cos(wave_2.x) * metal::sin(wave_2.y);
    float weave = 1.0f - metal::smoothstep(0.064f, 0.19f, metal::abs(rough_4 - 0.56f));
    float metal_3 = 0.67f + (0.32f * (1.0f - metal::smoothstep(0.24f, 0.63f, rough_4)));
    float _e300 = noise(brush_2 * 422.0f, noise_tex, repeat_samp);
    float fibre_1 = (0.91f + (0.17f * _e300)) + (((weave * threads) * 0.185f) * grain_5);
    float _e317 = noise(brush_2 * metal::mkfloat2(23.0f, 700.0f), noise_tex, repeat_samp);
    float linear = 1.0f + (((grain_5 * 0.23f) * metal_3) * (_e317 - 0.5f));
    bool _e323 = no_direct_sun(g);
    if (!(_e323)) {
        float _e327 = deck_light(p_88, g);
        reach = _e327;
    }
    metal::float4 _e330 = g.sun;
    float _e333 = sat(metal::dot(n_39, _e330.xyz));
    float _e334 = reach;
    float sun_12 = _e333 * _e334;
    float _e337 = sat(metal::dot(n_39, eye_13));
    float rim_9 = metal::pow(1.0f - _e337, 3.0f);
    metal::float3 environment_1 = metal::reflect(-(eye_13), n_39);
    metal::float3 _e344 = skyBase(environment_1, g, noise_tex, repeat_samp, twilight_map);
    float lacquer = metal_3 * (0.31f + (0.69f * rim_9));
    metal::float3 steel = metal::mix(metal::mkfloat3(metal::dot(s_12.paint.xyz, metal::mkfloat3(0.21f, 0.72f, 0.07f))), s_12.paint.xyz, 0.17f);
    metal::float3 _e373 = sunColor(g);
    c_4 = ((steel * fibre_1) * linear) * ((metal::mkfloat3(0.168f, 0.212f, 0.25f) * (0.74f + (0.76f * _e26))) + ((_e373 * (0.4f + (0.54f * _e26))) * sun_12));
    metal::float3 _e388 = sunColor(g);
    float _e389 = reach;
    metal::float3 _e402 = c_4;
    c_4 = _e402 + ((metal::mkfloat3(0.016f, 0.026f, 0.033f) * rim_9) + (((_e388 * _e389) * metal::pow(_e19, metal::mix(36.0f, 192.0f, metal_3))) * (0.038f + (0.29f * metal_3))));
    env_1 = _e344;
    float _e408 = g.optics.x;
    metal::float4 _e417 = g.body[1];
    if ((((_e408 > 0.5f) && (rough_4 < 0.51f)) && (metal::dot(environment_1, _e417.xyz) > 0.14f)) && ((rim_9 > 0.08f) || (rough_4 < 0.34f))) {
        metal::float4 _e431 = g.origin;
        metal::float3 origin_1 = (_e431.xyz + s_12.p) + (0.12f * n_39);
        bool _e438 = at_night(g);
        if (_e438) {
            metal::float3 _e440 = night_air_reflection(origin_1, n_39, environment_1, 0.34f, g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
            metal::float3 _e443 = env_1;
            env_1 = _e443 + (_e440 * 0.85f);
        } else {
            CityHit _e446 = city_ray(origin_1, environment_1, 620.0f, g, nativeScene, surfaceColors, _buffer_sizes);
            if (_e446.d < 620.0f) {
                metal::float4 _e453 = g.sun;
                float _e456 = sat(metal::dot(_e446.face, _e453.xyz));
                float incident = 0.16f + (_e323 ? 0.0f : (0.69f * _e456));
                env_1 = metal::mix(_e344, _e446.color.xyz * incident, 1.0f - metal::smoothstep(410.0f, 620.0f, _e446.d));
            }
        }
    }
    metal::float3 _e473 = env_1;
    metal::float3 _e480 = env_1;
    metal::float3 brushed = metal::mix(metal::mkfloat3(metal::dot(_e473, metal::mkfloat3(0.21f, 0.72f, 0.07f))), _e480, 0.34f);
    metal::float3 _e498 = c_4;
    c_4 = _e498 + (((metal::min(brushed, metal::mkfloat3(1.4f)) * ((lacquer * 0.48f) + (0.009f * weave))) * (1.0f - (0.85f * rough_4))) * linear);
    float _e507 = g.page.w;
    float _e517 = sat(1.0f - (metal::abs(s_12.local[2] + 0.56f) * 5.0f));
    float _e523 = sat(-(s_12.local[1]) * 4.0f);
    metal::float3 _e525 = c_4;
    c_4 = _e525 + (((metal::mkfloat3(0.009f, 0.021f, 0.019f) * _e507) * _e517) * _e523);
    metal::float3 _e527 = c_4;
    bool _e534 = at_night(g);
    metal::float4 _e537 = tonemap(_e527 * (_e534 ? metal::mkfloat3(0.21f, 0.31f, 0.49f) : metal::mkfloat3(1.0f)));
    return x2_other60(_e537);
}

inline X2Out24 x2_deck_fs24(
  deck_fsInput varyings_39
, metal::float4 clip_21
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> letters
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_12 = { clip_21, varyings_39.p, varyings_39.n, varyings_39.paint, varyings_39.local, varyings_39.part, varyings_39.occlusion };
    float reach = 0.0f;
    metal::float3 c_4 = {};
    metal::float3 env_1 = {};
    float id_8 = s_12.part;
    metal::float3 p_88 = s_12.local;
    metal::float3 n_39 = metal::normalize(s_12.n);
    metal::float4 _e7 = g.eye;
    metal::float3 eye_13 = metal::normalize(_e7.xyz - s_12.p);
    metal::float4 _e14 = g.sun;
    float _e19 = sat(metal::dot(n_39, metal::normalize(_e14.xyz + eye_13)));
    metal::float4 _e23 = g.body[1];
    float _e26 = sat(metal::dot(n_39, _e23.xyz));
    if (((id_8 >= 11.0f) && (id_8 <= 13.0f)) && (s_12.local[2] > -0.613f)) {
        metal::float2 u_20 = (metal::mkfloat3(p_88).xy - metal::mkfloat2((id_8 - 12.0f) * 0.338f, -0.297f)) / metal::mkfloat2(0.125f);
        float bezel = metal::smoothstep(0.82f, 1.0f, metal::max(metal::abs(u_20.x), metal::abs(u_20.y)));
        float _e58 = sat(metal::dot(n_39, eye_13));
        float coat_6 = (0.12f + bezel) * (0.06f + (0.84f * metal::pow(1.0f - _e58, 3.0f)));
        metal::float3 _e70 = skyBase(metal::reflect(-(eye_13), n_39), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sky_6 = metal::min(_e70, metal::mkfloat3(1.0f));
        metal::float3 _e74 = display(u_20, id_8, g, repeat_samp, height_tex, letters);
        float lens_1 = (1.0f - (0.14f * bezel)) - (0.06f * metal::dot(u_20, u_20));
        float _e90 = g.page.w;
        metal::float3 edgeLight = ((metal::mkfloat3(0.014f, 0.074f, 0.077f) * _e90) * bezel) * (0.43f + (0.49f * u_20.y));
        float _e104 = g.page.w;
        metal::float4 _e112 = tonemap(((((_e74 * 1.32f) * _e104) * lens_1) + ((coat_6 * sky_6) * 0.53f)) + edgeLight);
        return x2_other24(_e112);
    }
    if ((id_8 == 25.0f) || (id_8 == 26.0f)) {
        metal::float2 uv_37 = (metal::mkfloat3(p_88).xy - metal::mkfloat2((id_8 == 26.0f) ? 0.224f : -0.224f, -0.548f)) / metal::mkfloat2(0.052f);
        metal::float3 _e132 = skyBase(metal::reflect(-(eye_13), n_39), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 coat_7 = (_e132 * 0.053f) * (1.0f + (0.42f * uv_37.y));
        metal::float3 _e143 = standby(uv_37, id_8 == 26.0f, g, repeat_samp, letters);
        metal::float4 _e145 = tonemap(_e143 + coat_7);
        return x2_other24(_e145);
    }
    if (id_8 == 15.0f) {
        float _e155 = g.page.w;
        metal::float4 _e157 = tonemap((s_12.paint.xyz * 1.53f) * _e155);
        return x2_other24(_e157);
    }
    if ((id_8 >= 19.0f) && (id_8 <= 21.0f)) {
        float _e166 = g.controls.w;
        float _e172 = g.controls.w;
        bool moving = (_e166 > 0.016f) && (_e172 < 0.985f);
        float _e179 = g.flap.z;
        metal::float4 _e182 = g.system;
        float wheel_1 = metal::mkfloat3(_e179, _e182.xz)[static_cast<uint>(id_8 - 19.0f)];
        float _e196 = sat(wheel_1 * 7.0f);
        float _e205 = g.controls.w;
        metal::float3 state_1 = (_e205 >= 0.985f) ? (mint * (0.77f + (0.76f * _e196))) : metal::mkfloat3(0.034f, 0.07f, 0.072f);
        float _e213 = g.eye.w;
        float _e226 = g.page.w;
        metal::float4 _e228 = tonemap((moving ? (amber * (0.62f + (0.42f * metal::sin(_e213 * 15.0f)))) : state_1) * _e226);
        return x2_other24(_e228);
    }
    if (id_8 == 22.0f) {
        float _e242 = g.panel.w;
        float _e249 = g.page.w;
        metal::float4 _e251 = tonemap(((_e242 > 1.0f) ? metal::mkfloat3(1.52f, 0.68704f, 0.05624f) : metal::mkfloat3(0.08f, 0.05f, 0.025f)) * _e249);
        return x2_other24(_e251);
    }
    float rough_4 = s_12.paint.w;
    metal::float2 brush_2 = metal::mkfloat2(s_12.local[0] + (s_12.local[2] * 0.44f), s_12.local[1] + (s_12.local[2] * 0.76f));
    metal::float2 _e267 = metal::fwidth(brush_2);
    float grain_5 = 1.0f - metal::smoothstep(0.0005f, 0.0032f, metal::length(_e267));
    metal::float2 _e273 = rotate(brush_2, 0.72f);
    metal::float2 wave_2 = _e273 * 1580.0f;
    float threads = metal::cos(wave_2.x) * metal::sin(wave_2.y);
    float weave = 1.0f - metal::smoothstep(0.064f, 0.19f, metal::abs(rough_4 - 0.56f));
    float metal_3 = 0.67f + (0.32f * (1.0f - metal::smoothstep(0.24f, 0.63f, rough_4)));
    float _e300 = noise(brush_2 * 422.0f, noise_tex, repeat_samp);
    float fibre_1 = (0.91f + (0.17f * _e300)) + (((weave * threads) * 0.185f) * grain_5);
    float _e317 = noise(brush_2 * metal::mkfloat2(23.0f, 700.0f), noise_tex, repeat_samp);
    float linear = 1.0f + (((grain_5 * 0.23f) * metal_3) * (_e317 - 0.5f));
    bool _e323 = no_direct_sun(g);
    if (!(_e323)) {
        float _e327 = deck_light(p_88, g);
        reach = _e327;
    }
    metal::float4 _e330 = g.sun;
    float _e333 = sat(metal::dot(n_39, _e330.xyz));
    float _e334 = reach;
    float sun_12 = _e333 * _e334;
    float _e337 = sat(metal::dot(n_39, eye_13));
    float rim_9 = metal::pow(1.0f - _e337, 3.0f);
    metal::float3 environment_1 = metal::reflect(-(eye_13), n_39);
    metal::float3 _e344 = skyBase(environment_1, g, noise_tex, repeat_samp, twilight_map);
    float lacquer = metal_3 * (0.31f + (0.69f * rim_9));
    metal::float3 steel = metal::mix(metal::mkfloat3(metal::dot(s_12.paint.xyz, metal::mkfloat3(0.21f, 0.72f, 0.07f))), s_12.paint.xyz, 0.17f);
    metal::float3 _e373 = sunColor(g);
    c_4 = ((steel * fibre_1) * linear) * ((metal::mkfloat3(0.168f, 0.212f, 0.25f) * (0.74f + (0.76f * _e26))) + ((_e373 * (0.4f + (0.54f * _e26))) * sun_12));
    metal::float3 _e388 = sunColor(g);
    float _e389 = reach;
    metal::float3 _e402 = c_4;
    c_4 = _e402 + ((metal::mkfloat3(0.016f, 0.026f, 0.033f) * rim_9) + (((_e388 * _e389) * metal::pow(_e19, metal::mix(36.0f, 192.0f, metal_3))) * (0.038f + (0.29f * metal_3))));
    env_1 = _e344;
    float _e408 = g.optics.x;
    metal::float4 _e417 = g.body[1];
    if ((((_e408 > 0.5f) && (rough_4 < 0.51f)) && (metal::dot(environment_1, _e417.xyz) > 0.14f)) && ((rim_9 > 0.08f) || (rough_4 < 0.34f))) {
        metal::float4 _e431 = g.origin;
        metal::float3 origin_1 = (_e431.xyz + s_12.p) + (0.12f * n_39);
        bool _e438 = at_night(g);
        if (_e438) {
            metal::float3 _e440 = night_air_reflection(origin_1, n_39, environment_1, 0.34f, g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
            metal::float3 _e443 = env_1;
            env_1 = _e443 + (_e440 * 0.85f);
        } else {
            CityHit _e446 = city_ray(origin_1, environment_1, 620.0f, g, nativeScene, surfaceColors, _buffer_sizes);
            if (_e446.d < 620.0f) {
                metal::float4 _e453 = g.sun;
                float _e456 = sat(metal::dot(_e446.face, _e453.xyz));
                float incident = 0.16f + (_e323 ? 0.0f : (0.69f * _e456));
                env_1 = metal::mix(_e344, _e446.color.xyz * incident, 1.0f - metal::smoothstep(410.0f, 620.0f, _e446.d));
            }
        }
    }
    metal::float3 _e473 = env_1;
    metal::float3 _e480 = env_1;
    metal::float3 brushed = metal::mix(metal::mkfloat3(metal::dot(_e473, metal::mkfloat3(0.21f, 0.72f, 0.07f))), _e480, 0.34f);
    metal::float3 _e498 = c_4;
    c_4 = _e498 + (((metal::min(brushed, metal::mkfloat3(1.4f)) * ((lacquer * 0.48f) + (0.009f * weave))) * (1.0f - (0.85f * rough_4))) * linear);
    float _e507 = g.page.w;
    float _e517 = sat(1.0f - (metal::abs(s_12.local[2] + 0.56f) * 5.0f));
    float _e523 = sat(-(s_12.local[1]) * 4.0f);
    metal::float3 _e525 = c_4;
    c_4 = _e525 + (((metal::mkfloat3(0.009f, 0.021f, 0.019f) * _e507) * _e517) * _e523);
    metal::float3 _e527 = c_4;
    bool _e534 = at_night(g);
    metal::float4 _e537 = tonemap(_e527 * (_e534 ? metal::mkfloat3(0.21f, 0.31f, 0.49f) : metal::mkfloat3(1.0f)));
    return x2_other24(_e537);
}

inline X2Out60 x2_terrain_fs60(
  terrain_fsInput varyings_52
, metal::float4 clip_28
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_18 = { clip_28, varyings_52.p, varyings_52.n, varyings_52.paint, varyings_52.local, varyings_52.part, varyings_52.occlusion };
    Surface f_4 = {};
    f_4 = s_18;
    f_4.part = 0.0f;
    Surface _e4 = f_4;
    metal::float4 _e5 = landscape(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return x2_other60(_e5);
}

inline X2Out24 x2_terrain_fs24(
  terrain_fsInput varyings_52
, metal::float4 clip_28
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_18 = { clip_28, varyings_52.p, varyings_52.n, varyings_52.paint, varyings_52.local, varyings_52.part, varyings_52.occlusion };
    Surface f_4 = {};
    f_4 = s_18;
    f_4.part = 0.0f;
    Surface _e4 = f_4;
    metal::float4 _e5 = landscape(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return x2_other24(_e5);
}

inline X2Out60 x2_land_fs60(
  land_fsInput varyings_23
, metal::float4 clip_15
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_8 = { clip_15, varyings_23.p, varyings_23.n, varyings_23.paint, varyings_23.local, varyings_23.part, varyings_23.occlusion };
    metal::float4 _e1 = landscape(s_8, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return x2_other60(_e1);
}

inline X2Out24 x2_land_fs24(
  land_fsInput varyings_23
, metal::float4 clip_15
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_8 = { clip_15, varyings_23.p, varyings_23.n, varyings_23.paint, varyings_23.local, varyings_23.part, varyings_23.occlusion };
    metal::float4 _e1 = landscape(s_8, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return x2_other24(_e1);
}

inline X2Out60 x2_ridge_fs60(
  ridge_fsInput varyings_18
, metal::float4 clip_12
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_5 = { clip_12, varyings_18.p, varyings_18.n, varyings_18.paint, varyings_18.local, varyings_18.part, varyings_18.occlusion };
    metal::float4 _e1 = hills(s_5, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
    return x2_other60(_e1);
}

inline X2Out24 x2_ridge_fs24(
  ridge_fsInput varyings_18
, metal::float4 clip_12
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_5 = { clip_12, varyings_18.p, varyings_18.n, varyings_18.paint, varyings_18.local, varyings_18.part, varyings_18.occlusion };
    metal::float4 _e1 = hills(s_5, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
    return x2_other24(_e1);
}

inline X2Out60 x2_sea_fs60(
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
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, metal::texture2d<float, metal::access::sample> reflected
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_9 = { clip_16, varyings_25.p, varyings_25.n, varyings_25.paint, varyings_25.local, varyings_25.part, varyings_25.occlusion };
    metal::float2 rough = metal::mkfloat2(0.0f);
    metal::float2 shortwave = metal::mkfloat2(0.0f);
    metal::float3 distant = metal::mkfloat3(0.0f);
    metal::float2 catspaw = metal::mkfloat2(0.0f);
    float depth = {};
    float kelp = 0.0f;
    float sand = 0.0f;
    metal::float3 bottom = {};
    float reef = 0.0f;
    float vis_1 = 0.0f;
    metal::float3 body = {};
    metal::float3 whitecap = {};
    float specular = {};
    metal::float3 mirrorTint = metal::mkfloat3(0.71f, 0.84f, 0.91f);
    metal::float3 c_2 = {};
    metal::float3 reflection = metal::mkfloat3(0.0f);
    float blocked = 0.0f;
    float lace = 0.0f;
    float foam = {};
    float coverage = 0.0f;
    metal::float3 value = {};
    metal::float2 xz_9 = metal::mkfloat3(s_9.local).xy;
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
    metal::float2 drift_2 = metal::mkfloat2(-0.737f, 0.166f) * _e58;
    float _e62 = fbm(xz_9 * 0.023f, noise_tex, repeat_samp);
    metal::float2 w_4 = (xz_9 + drift_2) + (metal::mkfloat2(0.31f, 0.51f) * _e62);
    metal::float2 _e70 = rotate(xz_9, 0.78f);
    metal::float2 u_17 = _e70 - (drift_2 * 0.85f);
    if (dist_17 < 760.0f) {
        metal::float2 _e85 = gradient(w_4 / metal::mkfloat2(410.0f), noise_tex, repeat_samp);
        metal::float2 _e91 = gradient(u_17 / metal::mkfloat2(173.0f), noise_tex, repeat_samp);
        rough = (_e85 * 0.19f) + (_e91 * 0.14f);
    }
    if (dist_17 < 154.0f) {
        metal::float2 _e100 = gradient(w_4 / metal::mkfloat2(62.0f), noise_tex, repeat_samp);
        metal::float2 _e109 = gradient((u_17 + (drift_2 * 0.71f)) / metal::mkfloat2(23.0f), noise_tex, repeat_samp);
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
    metal::float2 _e160 = gradient((xz_9 / metal::mkfloat2(3300.0f)) + (drift_2 * 0.00023f), noise_tex, repeat_samp);
    metal::float2 delta_5 = ((metal::mix(s_9.n.xz, -(_e136.yz), metal::smoothstep(90.0f, 190.0f, dist_17)) * (1.0f - metal::smoothstep(370.0f, 2300.0f, dist_17))) * (1.0f - (0.85f * aerial))) + ((_e160 * metal::smoothstep(150.0f, 1200.0f, dist_17)) * 0.055f);
    metal::float2 _e169 = rotate(xz_9, 0.63f);
    metal::float2 wind_2 = (_e169 * metal::mkfloat2(1.0f, 3.1f)) + drift_2;
    if ((dist_17 > 160.0f) && (dist_17 < 8400.0f)) {
        metal::float2 _e186 = gradient(wind_2 / metal::mkfloat2(2360.0f), noise_tex, repeat_samp);
        metal::float2 _e192 = gradient(wind_2 / metal::mkfloat2(7400.0f), noise_tex, repeat_samp);
        catspaw = (_e186 * 0.044f) + (_e192 * 0.029f);
    }
    float glint_3 = metal::smoothstep(160.0f, 563.0f, dist_17) * (1.0f - metal::smoothstep(2100.0f, 8400.0f, dist_17));
    metal::float2 slopes_1 = (delta_5 + (slope_5 * (0.61f + (0.23f * _e62)))) * (1.0f - (0.83f * metal::smoothstep(55.0f, 690.0f, dist_17)));
    metal::float2 _e220 = rotate(xz_9, 0.42f);
    float _e228 = noise((_e220 * metal::mkfloat2(0.004f, 0.022f)) + (drift_2 * 0.003f), noise_tex, repeat_samp);
    metal::float2 _e229 = catspaw;
    bool _e243 = period_has(PERIOD_STRONG_WAVES, g);
    metal::float2 chop = (slopes_1 + ((glint_3 * _e229) * ((0.37f + (1.47f * _e228)) + (0.45f * _e62)))) * (_e243 ? 1.22f : 1.0f);
    metal::float3 n_37 = metal::normalize(metal::mkfloat3(chop.x, 1.0f, chop.y));
    float _e252 = sat(metal::dot(n_37, v_39));
    metal::float3 r_18 = metal::reflect(-(v_39), n_37);
    metal::float4 _e257 = g.origin;
    metal::float3 _e267 = sky_from(_e257.xyz + s_9.p, metal::mkfloat3(r_18.x, metal::max(0.018f, r_18.y), r_18.z), g, noise_tex, repeat_samp, twilight_map);
    metal::float4 _e270 = g.sun;
    metal::float3 light_10 = _e270.xyz;
    float _e274 = fbm(w_4 * 0.52f, noise_tex, repeat_samp);
    bool _e275 = at_night(g);
    if (_e275) {
        metal::float4 _e280 = g.size;
        metal::float2 uv_32 = metal::clamp((s_9.clip.xy / _e280.xy) + ((chop * 0.065f) * steady), metal::mkfloat2(0.002f), metal::mkfloat2(0.998f));
        float shimmer = (glint_3 * metal::pow(_e228, 4.0f)) * (0.3f + _e62);
        metal::float3 _e298 = moon_water(r_18, _e252, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sea_1 = _e298 + (metal::mkfloat3(0.004f, 0.006f, 0.009f) * shimmer);
        metal::float3 _e306 = fog(sea_1, s_9.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e307 = tonemap(_e306);
        metal::float3 surface_2 = _e307.xyz;
        float _e312 = g.atmosphere.w;
        if (_e312 <= 0.0f) {
            return x2_other60(metal::mkfloat4(surface_2, 1.0f));
        }
        metal::float4 _e320 = reflected.sample(repeat_samp, uv_32, metal::level(0.0f));
        metal::float3 mirror = _e320.xyz;
        float highlights = metal::smoothstep(0.026f, 0.31f, metal::max(mirror.x, metal::max(mirror.y, mirror.z)));
        float _e333 = g.atmosphere.w;
        float _e347 = water_reflection_visibility(s_9.p, g);
        float f_10 = (_e333 * ((0.088f + (0.22f * metal::pow(1.0f - _e252, 3.0f))) + (0.29f * highlights))) * _e347;
        return x2_other60(metal::mkfloat4(surface_2 + ((mirror * metal::mkfloat3(0.66f, 0.75f, 0.82f)) * f_10), 1.0f));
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
        float _e396 = noise((xz_9 * 0.088f) + metal::mkfloat2(0.5f * _e62), noise_tex, repeat_samp);
        kelp = _e396;
        metal::float2 _e398 = rotate(xz_9, 0.48f);
        float _e408 = noise((_e398 * metal::mkfloat2(0.45f, 1.6f)) + metal::mkfloat2(0.1f * drift_2.y), noise_tex, repeat_samp);
        sand = _e408;
    }
    float _e419 = kelp;
    float _e420 = sand;
    bottom = metal::mix(metal::mkfloat3(0.014f, 0.114f, 0.105f), metal::mkfloat3(0.105f, 0.368f, 0.34f), metal::smoothstep(0.09f, 0.86f, _e419 + (0.24f * _e420)));
    float _e430 = g.optics.x;
    float _e433 = depth;
    float _e440 = depth;
    if ((((_e430 > 0.5f) && (_e433 < 6.0f)) && (dist_17 < 360.0f)) && (_e440 > 0.05f)) {
        float _e445 = depth;
        metal::float3 floor_1 = metal::mkfloat3(xz_9.x, -(_e445), xz_9.y);
        bool _e451 = no_direct_sun(g);
        if (!(_e451)) {
            float _e453 = detail_sun(floor_1, dist_17, g, nativeScene);
            reef = _e453;
        }
        float _e456 = reef;
        metal::float3 _e458 = bottom;
        bottom = _e458 * metal::mix(0.32f, 1.0f, _e456);
        if (metal::all(metal::abs(xz_9 - metal::mkfloat2(3690.0f, 21584.0f)) < metal::mkfloat2(44.0f, 65.0f))) {
            metal::float3 rayIn = metal::refract(-(v_39), n_37, 0.751f);
            metal::float4 _e475 = g.origin;
            float _e479 = depth;
            Bounce _e487 = reefHit(_e475.xyz + s_9.p, rayIn, (_e479 / metal::max(0.42f, -(rayIn.y))) + 0.24f, g, nativeScene, surfaceColors, _buffer_sizes);
            metal::float3 waterTint = metal::exp(metal::mkfloat3(-0.48f, -0.18f, -0.13f) * _e487.d);
            metal::float3 _e495 = bottom;
            bottom = metal::mix(_e495, _e487.rgb * waterTint, _e487.weight * (1.0f - metal::smoothstep(165.0f, 360.0f, dist_17)));
        }
    }
    float _e510 = noise(xz_9 * 0.003f, noise_tex, repeat_samp);
    float shelf_2 = metal::smoothstep(0.29f, 0.83f, _e510 + (0.17f * (_e62 - 0.5f)));
    metal::float3 basin = metal::mix(metal::mkfloat3(0.004f, 0.035f, 0.048f), metal::mkfloat3(0.011f, 0.062f, 0.066f), shelf_2);
    metal::float3 _e526 = bottom;
    metal::float3 absorb = metal::mix(basin, _e526 * metal::mkfloat3(0.87f, 0.77f, 0.63f), shallows);
    float fres = 0.022f + (0.955f * metal::pow(1.0f - _e252, 4.35f));
    float crest_1 = metal::mix(metal::smoothstep(-0.22f, 0.92f, s_9.local[2]), 0.097f + ((0.336f * swellSq) / (swellSq + 0.4f)), aerial);
    bool _e554 = no_direct_sun(g);
    float _e562 = sat(metal::dot(v_39, -(light_10)));
    metal::float3 scattering = (metal::mkfloat3(0.005f, 0.087f, 0.066f) * crest_1) * (0.38f + (_e554 ? 0.0f : _e562));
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
    body = ((absorb * (0.54f + (0.48f * swellTone))) + (scattering * 0.74f)) * metal::mix(metal::mkfloat3(0.135f, 0.176f, 0.24f), metal::mkfloat3(1.0f), direct_3);
    whitecap = metal::mkfloat3(0.784f, 0.895f, 0.859f) * metal::mix(0.23f, 1.0f, direct_3);
    specular = fres;
    bool _e661 = period_has(PERIOD_LIT_WATER, g);
    if (_e661) {
        metal::float3 deep = metal::mix(metal::mkfloat3(0.016f, 0.011f, 0.031f), metal::mkfloat3(0.037f, 0.021f, 0.045f), shelf_2);
        float _e679 = kelp;
        float _e682 = sand;
        metal::float3 sandGlow = metal::mix(metal::mkfloat3(0.041f, 0.023f, 0.049f), metal::mkfloat3(0.113f, 0.064f, 0.078f), (_e679 * 0.72f) + (_e682 * 0.28f));
        metal::float3 through_2 = metal::mkfloat3(0.047f, 0.016f, 0.025f) * metal::mix(metal::smoothstep(0.26f, 1.95f, s_9.local[2]), 0.093f * swellSq, aerial);
        body = ((metal::mix(deep, sandGlow, shallows) * (0.76f + (0.43f * swellTone))) + through_2) * metal::mix(0.34f, 1.0f, direct_3);
        whitecap = metal::mix(metal::mkfloat3(0.05f, 0.034f, 0.076f), metal::mkfloat3(0.63f, 0.43f, 0.5f), direct_3);
        specular = 0.104f + (0.855f * metal::pow(1.0f - _e252, 3.6f));
        mirrorTint = metal::mkfloat3(0.92f, 0.83f, 0.89f);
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
    metal::float2 warp_1 = metal::mkfloat2(metal::dot(chop, metal::mkfloat2(_e753, _e758)), metal::dot(chop, metal::mkfloat2(_e765, _e770)));
    metal::float2 lookup = metal::clamp((uv_33 + ((warp_1 * metal::mkfloat2(0.079f, 0.134f)) * steady)) + metal::mkfloat2(0.0f, (s_9.local[2] * 0.009f) * (1.0f - aerial)), metal::mkfloat2(0.002f), metal::mkfloat2(0.998f));
    float _e799 = sat(metal::dot(r_18, light_10));
    float shine = _e554 ? 0.0f : _e799;
    float _e807 = g.atmosphere.w;
    if (_e807 > 0.0f) {
        metal::float4 mirror_1 = reflected.sample(repeat_samp, lookup, metal::level(0.0f));
        metal::float2 smudge = metal::mkfloat2(0.0005f, 0.0018f + (0.0017f * _e62));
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
        metal::float3 rayRT = metal::reflect(-(v_39), metal::normalize(metal::mkfloat3(slopeRT.x, 1.0f, slopeRT.y)));
        metal::float4 _e1067 = g.origin;
        Bounce _e1079 = scene_ray((_e1067.xyz + s_9.p) + metal::mkfloat3(0.0f, 0.035f, 0.0f), rayRT, dist_17 * 0.001f, dist_17, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        coverage = _e1079.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_17));
        float _e1093 = sat(metal::dot(v_39, metal::normalize(metal::mkfloat3(slopeRT.x, 1.0f, slopeRT.y))));
        float spec_2 = 0.042f + (0.91f * metal::pow(1.0f - _e1093, 3.8f));
        metal::float3 _e1102 = body;
        metal::float3 _e1109 = mirrorTint;
        bool _e1111 = period_has(PERIOD_LIT_WATER, g);
        float _e1114 = specular;
        bool _e1116 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 bounce_1 = metal::mix(_e1102, (_e1079.rgb * exposure_5) * (_e1111 ? _e1109 : metal::mkfloat3(0.77f, 0.88f, 0.94f)), _e1116 ? _e1114 : spec_2);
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
    return x2_other60(metal::mkfloat4(metal::mix(_e1235, (_e1236 * _e1237) * metal::sqrt(exposure_5), factor), 1.0f));
}

inline X2Out24 x2_sea_fs24(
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
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, metal::texture2d<float, metal::access::sample> reflected
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_9 = { clip_16, varyings_25.p, varyings_25.n, varyings_25.paint, varyings_25.local, varyings_25.part, varyings_25.occlusion };
    metal::float2 rough = metal::mkfloat2(0.0f);
    metal::float2 shortwave = metal::mkfloat2(0.0f);
    metal::float3 distant = metal::mkfloat3(0.0f);
    metal::float2 catspaw = metal::mkfloat2(0.0f);
    float depth = {};
    float kelp = 0.0f;
    float sand = 0.0f;
    metal::float3 bottom = {};
    float reef = 0.0f;
    float vis_1 = 0.0f;
    metal::float3 body = {};
    metal::float3 whitecap = {};
    float specular = {};
    metal::float3 mirrorTint = metal::mkfloat3(0.71f, 0.84f, 0.91f);
    metal::float3 c_2 = {};
    metal::float3 reflection = metal::mkfloat3(0.0f);
    float blocked = 0.0f;
    float lace = 0.0f;
    float foam = {};
    float coverage = 0.0f;
    metal::float3 value = {};
    metal::float2 xz_9 = metal::mkfloat3(s_9.local).xy;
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
    metal::float2 drift_2 = metal::mkfloat2(-0.737f, 0.166f) * _e58;
    float _e62 = fbm(xz_9 * 0.023f, noise_tex, repeat_samp);
    metal::float2 w_4 = (xz_9 + drift_2) + (metal::mkfloat2(0.31f, 0.51f) * _e62);
    metal::float2 _e70 = rotate(xz_9, 0.78f);
    metal::float2 u_17 = _e70 - (drift_2 * 0.85f);
    if (dist_17 < 760.0f) {
        metal::float2 _e85 = gradient(w_4 / metal::mkfloat2(410.0f), noise_tex, repeat_samp);
        metal::float2 _e91 = gradient(u_17 / metal::mkfloat2(173.0f), noise_tex, repeat_samp);
        rough = (_e85 * 0.19f) + (_e91 * 0.14f);
    }
    if (dist_17 < 154.0f) {
        metal::float2 _e100 = gradient(w_4 / metal::mkfloat2(62.0f), noise_tex, repeat_samp);
        metal::float2 _e109 = gradient((u_17 + (drift_2 * 0.71f)) / metal::mkfloat2(23.0f), noise_tex, repeat_samp);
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
    metal::float2 _e160 = gradient((xz_9 / metal::mkfloat2(3300.0f)) + (drift_2 * 0.00023f), noise_tex, repeat_samp);
    metal::float2 delta_5 = ((metal::mix(s_9.n.xz, -(_e136.yz), metal::smoothstep(90.0f, 190.0f, dist_17)) * (1.0f - metal::smoothstep(370.0f, 2300.0f, dist_17))) * (1.0f - (0.85f * aerial))) + ((_e160 * metal::smoothstep(150.0f, 1200.0f, dist_17)) * 0.055f);
    metal::float2 _e169 = rotate(xz_9, 0.63f);
    metal::float2 wind_2 = (_e169 * metal::mkfloat2(1.0f, 3.1f)) + drift_2;
    if ((dist_17 > 160.0f) && (dist_17 < 8400.0f)) {
        metal::float2 _e186 = gradient(wind_2 / metal::mkfloat2(2360.0f), noise_tex, repeat_samp);
        metal::float2 _e192 = gradient(wind_2 / metal::mkfloat2(7400.0f), noise_tex, repeat_samp);
        catspaw = (_e186 * 0.044f) + (_e192 * 0.029f);
    }
    float glint_3 = metal::smoothstep(160.0f, 563.0f, dist_17) * (1.0f - metal::smoothstep(2100.0f, 8400.0f, dist_17));
    metal::float2 slopes_1 = (delta_5 + (slope_5 * (0.61f + (0.23f * _e62)))) * (1.0f - (0.83f * metal::smoothstep(55.0f, 690.0f, dist_17)));
    metal::float2 _e220 = rotate(xz_9, 0.42f);
    float _e228 = noise((_e220 * metal::mkfloat2(0.004f, 0.022f)) + (drift_2 * 0.003f), noise_tex, repeat_samp);
    metal::float2 _e229 = catspaw;
    bool _e243 = period_has(PERIOD_STRONG_WAVES, g);
    metal::float2 chop = (slopes_1 + ((glint_3 * _e229) * ((0.37f + (1.47f * _e228)) + (0.45f * _e62)))) * (_e243 ? 1.22f : 1.0f);
    metal::float3 n_37 = metal::normalize(metal::mkfloat3(chop.x, 1.0f, chop.y));
    float _e252 = sat(metal::dot(n_37, v_39));
    metal::float3 r_18 = metal::reflect(-(v_39), n_37);
    metal::float4 _e257 = g.origin;
    metal::float3 _e267 = sky_from(_e257.xyz + s_9.p, metal::mkfloat3(r_18.x, metal::max(0.018f, r_18.y), r_18.z), g, noise_tex, repeat_samp, twilight_map);
    metal::float4 _e270 = g.sun;
    metal::float3 light_10 = _e270.xyz;
    float _e274 = fbm(w_4 * 0.52f, noise_tex, repeat_samp);
    bool _e275 = at_night(g);
    if (_e275) {
        metal::float4 _e280 = g.size;
        metal::float2 uv_32 = metal::clamp((s_9.clip.xy / _e280.xy) + ((chop * 0.065f) * steady), metal::mkfloat2(0.002f), metal::mkfloat2(0.998f));
        float shimmer = (glint_3 * metal::pow(_e228, 4.0f)) * (0.3f + _e62);
        metal::float3 _e298 = moon_water(r_18, _e252, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sea_1 = _e298 + (metal::mkfloat3(0.004f, 0.006f, 0.009f) * shimmer);
        metal::float3 _e306 = fog(sea_1, s_9.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e307 = tonemap(_e306);
        metal::float3 surface_2 = _e307.xyz;
        float _e312 = g.atmosphere.w;
        if (_e312 <= 0.0f) {
            return x2_other24(metal::mkfloat4(surface_2, 1.0f));
        }
        metal::float4 _e320 = reflected.sample(repeat_samp, uv_32, metal::level(0.0f));
        metal::float3 mirror = _e320.xyz;
        float highlights = metal::smoothstep(0.026f, 0.31f, metal::max(mirror.x, metal::max(mirror.y, mirror.z)));
        float _e333 = g.atmosphere.w;
        float _e347 = water_reflection_visibility(s_9.p, g);
        float f_10 = (_e333 * ((0.088f + (0.22f * metal::pow(1.0f - _e252, 3.0f))) + (0.29f * highlights))) * _e347;
        return x2_other24(metal::mkfloat4(surface_2 + ((mirror * metal::mkfloat3(0.66f, 0.75f, 0.82f)) * f_10), 1.0f));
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
        float _e396 = noise((xz_9 * 0.088f) + metal::mkfloat2(0.5f * _e62), noise_tex, repeat_samp);
        kelp = _e396;
        metal::float2 _e398 = rotate(xz_9, 0.48f);
        float _e408 = noise((_e398 * metal::mkfloat2(0.45f, 1.6f)) + metal::mkfloat2(0.1f * drift_2.y), noise_tex, repeat_samp);
        sand = _e408;
    }
    float _e419 = kelp;
    float _e420 = sand;
    bottom = metal::mix(metal::mkfloat3(0.014f, 0.114f, 0.105f), metal::mkfloat3(0.105f, 0.368f, 0.34f), metal::smoothstep(0.09f, 0.86f, _e419 + (0.24f * _e420)));
    float _e430 = g.optics.x;
    float _e433 = depth;
    float _e440 = depth;
    if ((((_e430 > 0.5f) && (_e433 < 6.0f)) && (dist_17 < 360.0f)) && (_e440 > 0.05f)) {
        float _e445 = depth;
        metal::float3 floor_1 = metal::mkfloat3(xz_9.x, -(_e445), xz_9.y);
        bool _e451 = no_direct_sun(g);
        if (!(_e451)) {
            float _e453 = detail_sun(floor_1, dist_17, g, nativeScene);
            reef = _e453;
        }
        float _e456 = reef;
        metal::float3 _e458 = bottom;
        bottom = _e458 * metal::mix(0.32f, 1.0f, _e456);
        if (metal::all(metal::abs(xz_9 - metal::mkfloat2(3690.0f, 21584.0f)) < metal::mkfloat2(44.0f, 65.0f))) {
            metal::float3 rayIn = metal::refract(-(v_39), n_37, 0.751f);
            metal::float4 _e475 = g.origin;
            float _e479 = depth;
            Bounce _e487 = reefHit(_e475.xyz + s_9.p, rayIn, (_e479 / metal::max(0.42f, -(rayIn.y))) + 0.24f, g, nativeScene, surfaceColors, _buffer_sizes);
            metal::float3 waterTint = metal::exp(metal::mkfloat3(-0.48f, -0.18f, -0.13f) * _e487.d);
            metal::float3 _e495 = bottom;
            bottom = metal::mix(_e495, _e487.rgb * waterTint, _e487.weight * (1.0f - metal::smoothstep(165.0f, 360.0f, dist_17)));
        }
    }
    float _e510 = noise(xz_9 * 0.003f, noise_tex, repeat_samp);
    float shelf_2 = metal::smoothstep(0.29f, 0.83f, _e510 + (0.17f * (_e62 - 0.5f)));
    metal::float3 basin = metal::mix(metal::mkfloat3(0.004f, 0.035f, 0.048f), metal::mkfloat3(0.011f, 0.062f, 0.066f), shelf_2);
    metal::float3 _e526 = bottom;
    metal::float3 absorb = metal::mix(basin, _e526 * metal::mkfloat3(0.87f, 0.77f, 0.63f), shallows);
    float fres = 0.022f + (0.955f * metal::pow(1.0f - _e252, 4.35f));
    float crest_1 = metal::mix(metal::smoothstep(-0.22f, 0.92f, s_9.local[2]), 0.097f + ((0.336f * swellSq) / (swellSq + 0.4f)), aerial);
    bool _e554 = no_direct_sun(g);
    float _e562 = sat(metal::dot(v_39, -(light_10)));
    metal::float3 scattering = (metal::mkfloat3(0.005f, 0.087f, 0.066f) * crest_1) * (0.38f + (_e554 ? 0.0f : _e562));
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
    body = ((absorb * (0.54f + (0.48f * swellTone))) + (scattering * 0.74f)) * metal::mix(metal::mkfloat3(0.135f, 0.176f, 0.24f), metal::mkfloat3(1.0f), direct_3);
    whitecap = metal::mkfloat3(0.784f, 0.895f, 0.859f) * metal::mix(0.23f, 1.0f, direct_3);
    specular = fres;
    bool _e661 = period_has(PERIOD_LIT_WATER, g);
    if (_e661) {
        metal::float3 deep = metal::mix(metal::mkfloat3(0.016f, 0.011f, 0.031f), metal::mkfloat3(0.037f, 0.021f, 0.045f), shelf_2);
        float _e679 = kelp;
        float _e682 = sand;
        metal::float3 sandGlow = metal::mix(metal::mkfloat3(0.041f, 0.023f, 0.049f), metal::mkfloat3(0.113f, 0.064f, 0.078f), (_e679 * 0.72f) + (_e682 * 0.28f));
        metal::float3 through_2 = metal::mkfloat3(0.047f, 0.016f, 0.025f) * metal::mix(metal::smoothstep(0.26f, 1.95f, s_9.local[2]), 0.093f * swellSq, aerial);
        body = ((metal::mix(deep, sandGlow, shallows) * (0.76f + (0.43f * swellTone))) + through_2) * metal::mix(0.34f, 1.0f, direct_3);
        whitecap = metal::mix(metal::mkfloat3(0.05f, 0.034f, 0.076f), metal::mkfloat3(0.63f, 0.43f, 0.5f), direct_3);
        specular = 0.104f + (0.855f * metal::pow(1.0f - _e252, 3.6f));
        mirrorTint = metal::mkfloat3(0.92f, 0.83f, 0.89f);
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
    metal::float2 warp_1 = metal::mkfloat2(metal::dot(chop, metal::mkfloat2(_e753, _e758)), metal::dot(chop, metal::mkfloat2(_e765, _e770)));
    metal::float2 lookup = metal::clamp((uv_33 + ((warp_1 * metal::mkfloat2(0.079f, 0.134f)) * steady)) + metal::mkfloat2(0.0f, (s_9.local[2] * 0.009f) * (1.0f - aerial)), metal::mkfloat2(0.002f), metal::mkfloat2(0.998f));
    float _e799 = sat(metal::dot(r_18, light_10));
    float shine = _e554 ? 0.0f : _e799;
    float _e807 = g.atmosphere.w;
    if (_e807 > 0.0f) {
        metal::float4 mirror_1 = reflected.sample(repeat_samp, lookup, metal::level(0.0f));
        metal::float2 smudge = metal::mkfloat2(0.0005f, 0.0018f + (0.0017f * _e62));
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
        metal::float3 rayRT = metal::reflect(-(v_39), metal::normalize(metal::mkfloat3(slopeRT.x, 1.0f, slopeRT.y)));
        metal::float4 _e1067 = g.origin;
        Bounce _e1079 = scene_ray((_e1067.xyz + s_9.p) + metal::mkfloat3(0.0f, 0.035f, 0.0f), rayRT, dist_17 * 0.001f, dist_17, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        coverage = _e1079.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_17));
        float _e1093 = sat(metal::dot(v_39, metal::normalize(metal::mkfloat3(slopeRT.x, 1.0f, slopeRT.y))));
        float spec_2 = 0.042f + (0.91f * metal::pow(1.0f - _e1093, 3.8f));
        metal::float3 _e1102 = body;
        metal::float3 _e1109 = mirrorTint;
        bool _e1111 = period_has(PERIOD_LIT_WATER, g);
        float _e1114 = specular;
        bool _e1116 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 bounce_1 = metal::mix(_e1102, (_e1079.rgb * exposure_5) * (_e1111 ? _e1109 : metal::mkfloat3(0.77f, 0.88f, 0.94f)), _e1116 ? _e1114 : spec_2);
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
    return x2_other24(metal::mkfloat4(metal::mix(_e1235, (_e1236 * _e1237) * metal::sqrt(exposure_5), factor), 1.0f));
}

inline X2Out60 x2_tree_fs60(
  tree_fsInput varyings_4
, metal::float4 clip_6
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> grove_atlas
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s = { clip_6, varyings_4.p, varyings_4.n, varyings_4.paint, varyings_4.local, varyings_4.part, varyings_4.occlusion };
    metal::float4 leaf = {};
    float mask = {};
    float tile_5 = metal::floor(s.part);
    float filtered_2 = metal::fract(s.part) * 2.0f;
    metal::float2 full = (((metal::mkfloat2(metal::fmod(tile_5, 8.0f), metal::floor(tile_5 / 8.0f)) * metal::mkfloat2(128.0f, 112.0f)) + (s.paint.xy * metal::mkfloat2(127.0f, 111.0f))) + metal::mkfloat2(0.5f)) / metal::mkfloat2(1024.0f);
    metal::float2 small = (metal::mkfloat2(1.0f + (tile_5 * 14.0f), 1009.0f) + (s.paint.xy * metal::mkfloat2(12.0f, 14.0f))) / metal::mkfloat2(1024.0f);
    metal::float4 _e52 = grove_atlas.sample(repeat_samp, (filtered_2 >= 1.0f) ? small : full, metal::level(0.0f));
    leaf = _e52;
    if ((filtered_2 > 0.0f) && (filtered_2 < 1.0f)) {
        metal::float4 _e59 = leaf;
        metal::float4 _e63 = grove_atlas.sample(repeat_samp, small, metal::level(0.0f));
        leaf = metal::mix(_e59, _e63, filtered_2);
    }
    float _e66 = leaf.w;
    if (_e66 < 0.415f) {
        metal::discard_fragment();
    }
    metal::float4 _e69 = leaf;
    float _e72 = leaf.w;
    metal::float3 rgb = _e69.xyz / metal::mkfloat3(_e72);
    float k_15 = s.paint.z;
    metal::float3 raw_1 = rgb * rgb;
    float lightness = metal::dot(raw_1, metal::mkfloat3(0.25f, 0.59f, 0.16f));
    metal::float3 moss_1 = metal::mkfloat3(0.68f, 0.96f, 0.56f) * lightness;
    metal::float3 leafColor = (metal::mix(raw_1, moss_1, 0.41f) * metal::mix(metal::mkfloat3(0.33f, 0.49f, 0.54f), metal::mkfloat3(0.56f, 0.53f, 0.39f), k_15)) / metal::mkfloat3(1.0f + (2.8f * lightness));
    metal::float3 scale_3 = s.occlusion.xyx;
    metal::float4 _e110 = g.eye;
    metal::float3 toward = _e110.xyz - s.p;
    float d_18 = metal::length(toward);
    metal::float3 view_3 = metal::normalize(toward / scale_3);
    metal::float3 lateral_4 = s.n - (view_3 * metal::dot(s.n, view_3));
    metal::float3 point = lateral_4 + (view_3 * metal::sqrt(metal::max(0.025f, 1.0f - metal::dot(lateral_4, lateral_4))));
    float level_1 = (tile_5 >= 36.0f) ? point.y : s.n.y;
    metal::float3 pigment_1 = leafColor * metal::mix(0.44f, 1.0f, metal::smoothstep(-0.94f, 0.09f, level_1));
    metal::float3 n_34 = metal::normalize(point / scale_3);
    metal::float4 _e148 = g.origin;
    metal::float3 pos_6 = (s.p + _e148.xyz) + ((point - s.n) * scale_3);
    bool _e155 = at_night(g);
    if (_e155) {
        metal::float3 _e168 = fog((pigment_1 * metal::mkfloat3(0.014f, 0.036f, 0.078f)) * (0.71f + (0.29f * point.y)), s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e169 = tonemap(_e168);
        return x2_other60(_e169);
    }
    bool _e170 = afterglow(g);
    if (_e170) {
        float _e176 = sat(0.54f + (0.46f * point.y));
        float _e182 = sat(n_34.y);
        metal::float3 fillSky = (metal::mkfloat3(0.174f, 0.225f, 0.272f) * (0.76f + (0.24f * _e182))) + metal::mkfloat3(0.051f);
        float tint_8 = metal::smoothstep(0.69f, 0.92f, k_15) * metal::smoothstep(0.41f, 0.76f, _e176);
        metal::float3 colour_1 = metal::mix(pigment_1, pigment_1 * metal::mkfloat3(1.42f, 1.06f, 0.77f), tint_8);
        metal::float3 _e204 = late_fill(g);
        float _e206 = twilight(g);
        metal::float3 ambient_3 = (_e204 * fillSky) * (1.0f - (_e206 * 0.12f));
        metal::float3 _e219 = fog((colour_1 * ambient_3) * (0.73f + (0.41f * _e176)), s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e220 = tonemap(_e219);
        return x2_other60(_e220);
    }
    metal::float4 _e223 = g.sun;
    float incidence_1 = metal::dot(n_34, _e223.xyz);
    float _e230 = sat((incidence_1 + 0.28f) / 1.28f);
    float _e231 = sq(_e230);
    float _e234 = sat(incidence_1);
    float key_1 = (_e231 * 0.52f) + (0.69f * _e234);
    float _e243 = sat(0.54f + (0.46f * point.y));
    float _e249 = sat(n_34.y);
    metal::float3 sky_3 = (metal::mkfloat3(0.174f, 0.225f, 0.272f) * (0.76f + (0.24f * _e249))) + metal::mkfloat3(0.051f);
    float _e264 = sun_visibility(pos_6, g, noise_tex, repeat_samp);
    metal::float4 _e268 = g.origin;
    float _e271 = flight_sun(pos_6 - _e268.xyz, g, shadow_tex, shadow_sampler);
    mask = ((1.0f - (0.96f * s.paint.w)) * _e264) * _e271;
    float _e277 = g.optics.x;
    if (_e277 > 0.5f) {
        float _e280 = town_sun(pos_6, d_18, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float _e281 = mask;
        mask = _e281 * _e280;
    } else {
        metal::float4 _e285 = g.origin;
        float _e288 = district_shadow(pos_6 - _e285.xyz, g, shadow_sampler, district_depth);
        float _e289 = mask;
        mask = _e289 * _e288;
    }
    if (d_18 < 620.0f) {
        float _e294 = canopy_visibility(pos_6, d_18, s.local, g, shadow_sampler, leafDepth);
        float _e295 = mask;
        mask = _e295 * _e294;
    }
    metal::float4 _e301 = g.sun;
    float _e304 = sat(metal::dot(-(metal::normalize(toward)), _e301.xyz));
    float larch = metal::smoothstep(0.69f, 0.92f, k_15) * metal::smoothstep(0.41f, 0.76f, _e243);
    float _e320 = noise((pos_6.xz * 0.69f) + metal::mkfloat2(0.24f * pos_6.y), noise_tex, repeat_samp);
    float dapple = 0.76f + (0.46f * _e320);
    metal::float3 warm_3 = metal::mix(pigment_1, pigment_1 * metal::mkfloat3(1.42f, 1.06f, 0.77f), larch);
    float _e332 = sat(metal::dot(lateral_4, lateral_4));
    float rim_8 = (((0.24f + (0.76f * _e332)) * _e304) * _e304) * _e243;
    float _e340 = twilight(g);
    float _e344 = g.sun.w;
    float _e357 = sat(-(incidence_1));
    float light_7 = ((key_1 * ((1.0f + (0.46f * (1.0f - _e344))) + (0.42f * _e340))) * dapple) + ((_e357 * 0.095f) * (1.0f - (0.82f * _e340)));
    metal::float3 _e366 = late_fill(g);
    float _e368 = mask;
    float _e370 = sat(incidence_1 * _e368);
    metal::float3 fill_4 = (_e366 * sky_3) * (1.0f - (_e340 * (0.55f - (0.34f * _e370))));
    metal::float3 _e379 = sunColor(g);
    float _e380 = mask;
    metal::float3 lit_10 = (warm_3 * (((_e379 * _e380) * (metal::mkfloat3(light_7) + (metal::mkfloat3(0.49f, 0.32f, 0.105f) * rim_8))) + fill_4)) * (0.73f + (0.41f * _e243));
    metal::float3 _e398 = fog(lit_10, s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e399 = tonemap(_e398);
    return x2_other60(_e399);
}

inline X2Out24 x2_tree_fs24(
  tree_fsInput varyings_4
, metal::float4 clip_6
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> grove_atlas
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s = { clip_6, varyings_4.p, varyings_4.n, varyings_4.paint, varyings_4.local, varyings_4.part, varyings_4.occlusion };
    metal::float4 leaf = {};
    float mask = {};
    float tile_5 = metal::floor(s.part);
    float filtered_2 = metal::fract(s.part) * 2.0f;
    metal::float2 full = (((metal::mkfloat2(metal::fmod(tile_5, 8.0f), metal::floor(tile_5 / 8.0f)) * metal::mkfloat2(128.0f, 112.0f)) + (s.paint.xy * metal::mkfloat2(127.0f, 111.0f))) + metal::mkfloat2(0.5f)) / metal::mkfloat2(1024.0f);
    metal::float2 small = (metal::mkfloat2(1.0f + (tile_5 * 14.0f), 1009.0f) + (s.paint.xy * metal::mkfloat2(12.0f, 14.0f))) / metal::mkfloat2(1024.0f);
    metal::float4 _e52 = grove_atlas.sample(repeat_samp, (filtered_2 >= 1.0f) ? small : full, metal::level(0.0f));
    leaf = _e52;
    if ((filtered_2 > 0.0f) && (filtered_2 < 1.0f)) {
        metal::float4 _e59 = leaf;
        metal::float4 _e63 = grove_atlas.sample(repeat_samp, small, metal::level(0.0f));
        leaf = metal::mix(_e59, _e63, filtered_2);
    }
    float _e66 = leaf.w;
    if (_e66 < 0.415f) {
        metal::discard_fragment();
    }
    metal::float4 _e69 = leaf;
    float _e72 = leaf.w;
    metal::float3 rgb = _e69.xyz / metal::mkfloat3(_e72);
    float k_15 = s.paint.z;
    metal::float3 raw_1 = rgb * rgb;
    float lightness = metal::dot(raw_1, metal::mkfloat3(0.25f, 0.59f, 0.16f));
    metal::float3 moss_1 = metal::mkfloat3(0.68f, 0.96f, 0.56f) * lightness;
    metal::float3 leafColor = (metal::mix(raw_1, moss_1, 0.41f) * metal::mix(metal::mkfloat3(0.33f, 0.49f, 0.54f), metal::mkfloat3(0.56f, 0.53f, 0.39f), k_15)) / metal::mkfloat3(1.0f + (2.8f * lightness));
    metal::float3 scale_3 = s.occlusion.xyx;
    metal::float4 _e110 = g.eye;
    metal::float3 toward = _e110.xyz - s.p;
    float d_18 = metal::length(toward);
    metal::float3 view_3 = metal::normalize(toward / scale_3);
    metal::float3 lateral_4 = s.n - (view_3 * metal::dot(s.n, view_3));
    metal::float3 point = lateral_4 + (view_3 * metal::sqrt(metal::max(0.025f, 1.0f - metal::dot(lateral_4, lateral_4))));
    float level_1 = (tile_5 >= 36.0f) ? point.y : s.n.y;
    metal::float3 pigment_1 = leafColor * metal::mix(0.44f, 1.0f, metal::smoothstep(-0.94f, 0.09f, level_1));
    metal::float3 n_34 = metal::normalize(point / scale_3);
    metal::float4 _e148 = g.origin;
    metal::float3 pos_6 = (s.p + _e148.xyz) + ((point - s.n) * scale_3);
    bool _e155 = at_night(g);
    if (_e155) {
        metal::float3 _e168 = fog((pigment_1 * metal::mkfloat3(0.014f, 0.036f, 0.078f)) * (0.71f + (0.29f * point.y)), s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e169 = tonemap(_e168);
        return x2_other24(_e169);
    }
    bool _e170 = afterglow(g);
    if (_e170) {
        float _e176 = sat(0.54f + (0.46f * point.y));
        float _e182 = sat(n_34.y);
        metal::float3 fillSky = (metal::mkfloat3(0.174f, 0.225f, 0.272f) * (0.76f + (0.24f * _e182))) + metal::mkfloat3(0.051f);
        float tint_8 = metal::smoothstep(0.69f, 0.92f, k_15) * metal::smoothstep(0.41f, 0.76f, _e176);
        metal::float3 colour_1 = metal::mix(pigment_1, pigment_1 * metal::mkfloat3(1.42f, 1.06f, 0.77f), tint_8);
        metal::float3 _e204 = late_fill(g);
        float _e206 = twilight(g);
        metal::float3 ambient_3 = (_e204 * fillSky) * (1.0f - (_e206 * 0.12f));
        metal::float3 _e219 = fog((colour_1 * ambient_3) * (0.73f + (0.41f * _e176)), s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e220 = tonemap(_e219);
        return x2_other24(_e220);
    }
    metal::float4 _e223 = g.sun;
    float incidence_1 = metal::dot(n_34, _e223.xyz);
    float _e230 = sat((incidence_1 + 0.28f) / 1.28f);
    float _e231 = sq(_e230);
    float _e234 = sat(incidence_1);
    float key_1 = (_e231 * 0.52f) + (0.69f * _e234);
    float _e243 = sat(0.54f + (0.46f * point.y));
    float _e249 = sat(n_34.y);
    metal::float3 sky_3 = (metal::mkfloat3(0.174f, 0.225f, 0.272f) * (0.76f + (0.24f * _e249))) + metal::mkfloat3(0.051f);
    float _e264 = sun_visibility(pos_6, g, noise_tex, repeat_samp);
    metal::float4 _e268 = g.origin;
    float _e271 = flight_sun(pos_6 - _e268.xyz, g, shadow_tex, shadow_sampler);
    mask = ((1.0f - (0.96f * s.paint.w)) * _e264) * _e271;
    float _e277 = g.optics.x;
    if (_e277 > 0.5f) {
        float _e280 = town_sun(pos_6, d_18, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float _e281 = mask;
        mask = _e281 * _e280;
    } else {
        metal::float4 _e285 = g.origin;
        float _e288 = district_shadow(pos_6 - _e285.xyz, g, shadow_sampler, district_depth);
        float _e289 = mask;
        mask = _e289 * _e288;
    }
    if (d_18 < 620.0f) {
        float _e294 = canopy_visibility(pos_6, d_18, s.local, g, shadow_sampler, leafDepth);
        float _e295 = mask;
        mask = _e295 * _e294;
    }
    metal::float4 _e301 = g.sun;
    float _e304 = sat(metal::dot(-(metal::normalize(toward)), _e301.xyz));
    float larch = metal::smoothstep(0.69f, 0.92f, k_15) * metal::smoothstep(0.41f, 0.76f, _e243);
    float _e320 = noise((pos_6.xz * 0.69f) + metal::mkfloat2(0.24f * pos_6.y), noise_tex, repeat_samp);
    float dapple = 0.76f + (0.46f * _e320);
    metal::float3 warm_3 = metal::mix(pigment_1, pigment_1 * metal::mkfloat3(1.42f, 1.06f, 0.77f), larch);
    float _e332 = sat(metal::dot(lateral_4, lateral_4));
    float rim_8 = (((0.24f + (0.76f * _e332)) * _e304) * _e304) * _e243;
    float _e340 = twilight(g);
    float _e344 = g.sun.w;
    float _e357 = sat(-(incidence_1));
    float light_7 = ((key_1 * ((1.0f + (0.46f * (1.0f - _e344))) + (0.42f * _e340))) * dapple) + ((_e357 * 0.095f) * (1.0f - (0.82f * _e340)));
    metal::float3 _e366 = late_fill(g);
    float _e368 = mask;
    float _e370 = sat(incidence_1 * _e368);
    metal::float3 fill_4 = (_e366 * sky_3) * (1.0f - (_e340 * (0.55f - (0.34f * _e370))));
    metal::float3 _e379 = sunColor(g);
    float _e380 = mask;
    metal::float3 lit_10 = (warm_3 * (((_e379 * _e380) * (metal::mkfloat3(light_7) + (metal::mkfloat3(0.49f, 0.32f, 0.105f) * rim_8))) + fill_4)) * (0.73f + (0.41f * _e243));
    metal::float3 _e398 = fog(lit_10, s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e399 = tonemap(_e398);
    return x2_other24(_e399);
}

inline X2Out60 x2_traffic_fs60(
  traffic_fsInput varyings_27
, metal::float4 clip_17
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_10 = { clip_17, varyings_27.p, varyings_27.n, varyings_27.paint, varyings_27.local, varyings_27.part, varyings_27.occlusion };
    float direct = 0.0f;
    metal::float3 c_3 = {};
    metal::float3 n_38 = metal::normalize(s_10.n);
    bool _e5 = no_direct_sun(g);
    if (!(_e5)) {
        float _e8 = flight_sun(s_10.p, g, shadow_tex, shadow_sampler);
        metal::float4 _e11 = g.origin;
        metal::float4 _e18 = g.eye;
        float _e22 = crown_sun(_e11.xyz + s_10.p, metal::length(s_10.p - _e18.xyz), g, shadow_sampler, leafDepth);
        direct = _e8 * _e22;
        float _e27 = g.optics.x;
        if (_e27 > 0.5f) {
            metal::float4 _e32 = g.origin;
            metal::float4 _e39 = g.eye;
            float _e43 = town_sun(_e32.xyz + s_10.p, metal::length(s_10.p - _e39.xyz), g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e44 = direct;
            direct = _e44 * _e43;
        } else {
            float _e47 = district_shadow(s_10.p, g, shadow_sampler, district_depth);
            float _e48 = direct;
            direct = _e48 * _e47;
        }
    }
    metal::float4 _e52 = g.sun;
    float _e55 = sat(metal::dot(n_38, _e52.xyz));
    float _e56 = direct;
    float sun_11 = _e55 * _e56;
    float kind = s_10.paint.w;
    metal::float4 _e63 = g.eye;
    metal::float3 view_4 = metal::normalize(s_10.p - _e63.xyz);
    metal::float3 ray_16 = metal::reflect(view_4, n_38);
    metal::float3 _e79 = sunColor(g);
    c_3 = s_10.paint.xyz * ((metal::mkfloat3(0.34f, 0.39f, 0.45f) + metal::mkfloat3(0.14f * n_38.y)) + ((_e79 * 0.86f) * sun_11));
    if ((kind < 0.5f) || (metal::abs(kind - 2.0f) < 0.5f)) {
        float gloss_2 = (kind > 1.0f) ? 0.29f : 0.052f;
        float _e112 = sat(0.45f + (0.72f * ray_16.y));
        metal::float3 _e115 = c_3;
        c_3 = _e115 + (metal::mix(metal::mkfloat3(0.12f, 0.16f, 0.21f), metal::mkfloat3(0.51f, 0.69f, 0.89f), _e112) * gloss_2);
        metal::float3 _e117 = sunColor(g);
        float _e118 = direct;
        metal::float4 _e124 = g.sun;
        float _e127 = sat(metal::dot(ray_16, _e124.xyz));
        metal::float3 _e131 = c_3;
        c_3 = _e131 + (((_e117 * _e118) * 0.67f) * metal::pow(_e127, 48.0f));
    }
    bool _e133 = at_night(g);
    if (_e133) {
        metal::float4 _e143 = g.origin;
        metal::float3 _e146 = street_lux(s_10.p + _e143.xyz, n_38, blocks, _buffer_sizes);
        c_3 = s_10.paint.xyz * (metal::mkfloat3(0.003f, 0.005f, 0.009f) + _e146);
        if (kind > 2.5f) {
            c_3 = (s_10.local[2] > 0.0f) ? metal::mkfloat3(3.6f, 3.15f, 2.28f) : metal::mkfloat3(3.8f, 0.013f, 0.003f);
        }
    } else {
        if (kind > 2.5f) {
            float _e173 = g.sun.w;
            metal::float3 _e176 = c_3;
            c_3 = _e176 + (s_10.paint.xyz * metal::mix(2.4f, 0.37f, _e173));
        }
    }
    metal::float3 _e178 = c_3;
    metal::float3 _e180 = fog(_e178, s_10.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e181 = tonemap(_e180);
    return x2_other60(_e181);
}

inline X2Out24 x2_traffic_fs24(
  traffic_fsInput varyings_27
, metal::float4 clip_17
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_10 = { clip_17, varyings_27.p, varyings_27.n, varyings_27.paint, varyings_27.local, varyings_27.part, varyings_27.occlusion };
    float direct = 0.0f;
    metal::float3 c_3 = {};
    metal::float3 n_38 = metal::normalize(s_10.n);
    bool _e5 = no_direct_sun(g);
    if (!(_e5)) {
        float _e8 = flight_sun(s_10.p, g, shadow_tex, shadow_sampler);
        metal::float4 _e11 = g.origin;
        metal::float4 _e18 = g.eye;
        float _e22 = crown_sun(_e11.xyz + s_10.p, metal::length(s_10.p - _e18.xyz), g, shadow_sampler, leafDepth);
        direct = _e8 * _e22;
        float _e27 = g.optics.x;
        if (_e27 > 0.5f) {
            metal::float4 _e32 = g.origin;
            metal::float4 _e39 = g.eye;
            float _e43 = town_sun(_e32.xyz + s_10.p, metal::length(s_10.p - _e39.xyz), g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e44 = direct;
            direct = _e44 * _e43;
        } else {
            float _e47 = district_shadow(s_10.p, g, shadow_sampler, district_depth);
            float _e48 = direct;
            direct = _e48 * _e47;
        }
    }
    metal::float4 _e52 = g.sun;
    float _e55 = sat(metal::dot(n_38, _e52.xyz));
    float _e56 = direct;
    float sun_11 = _e55 * _e56;
    float kind = s_10.paint.w;
    metal::float4 _e63 = g.eye;
    metal::float3 view_4 = metal::normalize(s_10.p - _e63.xyz);
    metal::float3 ray_16 = metal::reflect(view_4, n_38);
    metal::float3 _e79 = sunColor(g);
    c_3 = s_10.paint.xyz * ((metal::mkfloat3(0.34f, 0.39f, 0.45f) + metal::mkfloat3(0.14f * n_38.y)) + ((_e79 * 0.86f) * sun_11));
    if ((kind < 0.5f) || (metal::abs(kind - 2.0f) < 0.5f)) {
        float gloss_2 = (kind > 1.0f) ? 0.29f : 0.052f;
        float _e112 = sat(0.45f + (0.72f * ray_16.y));
        metal::float3 _e115 = c_3;
        c_3 = _e115 + (metal::mix(metal::mkfloat3(0.12f, 0.16f, 0.21f), metal::mkfloat3(0.51f, 0.69f, 0.89f), _e112) * gloss_2);
        metal::float3 _e117 = sunColor(g);
        float _e118 = direct;
        metal::float4 _e124 = g.sun;
        float _e127 = sat(metal::dot(ray_16, _e124.xyz));
        metal::float3 _e131 = c_3;
        c_3 = _e131 + (((_e117 * _e118) * 0.67f) * metal::pow(_e127, 48.0f));
    }
    bool _e133 = at_night(g);
    if (_e133) {
        metal::float4 _e143 = g.origin;
        metal::float3 _e146 = street_lux(s_10.p + _e143.xyz, n_38, blocks, _buffer_sizes);
        c_3 = s_10.paint.xyz * (metal::mkfloat3(0.003f, 0.005f, 0.009f) + _e146);
        if (kind > 2.5f) {
            c_3 = (s_10.local[2] > 0.0f) ? metal::mkfloat3(3.6f, 3.15f, 2.28f) : metal::mkfloat3(3.8f, 0.013f, 0.003f);
        }
    } else {
        if (kind > 2.5f) {
            float _e173 = g.sun.w;
            metal::float3 _e176 = c_3;
            c_3 = _e176 + (s_10.paint.xyz * metal::mix(2.4f, 0.37f, _e173));
        }
    }
    metal::float3 _e178 = c_3;
    metal::float3 _e180 = fog(_e178, s_10.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e181 = tonemap(_e180);
    return x2_other24(_e181);
}

inline X2Out60 x2_facade_fs60(
  facade_fsInput varyings_50
, metal::float4 clip_26
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_16 = { clip_26, varyings_50.p, varyings_50.n, varyings_50.paint, varyings_50.local, varyings_50.part, varyings_50.occlusion };
    Surface f_2 = {};
    f_2 = s_16;
    f_2.part = 3.5f;
    Surface _e4 = f_2;
    metal::float4 _e5 = f1_landscape(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return x2_other60(_e5);
}

inline X2Out24 x2_facade_fs24(
  facade_fsInput varyings_50
, metal::float4 clip_26
, const Globals& g
, metal::texture2d<float, metal::access::sample> noise_tex
, metal::sampler repeat_samp
, metal::texture2d<float, metal::access::sample> height_tex
, metal::texture2d<float, metal::access::sample> twilight_map
, metal::depth2d<float, metal::access::sample> shadow_tex
, metal::sampler shadow_sampler
, metal::texture2d<float, metal::access::sample> sky_volume
, metal::depth2d<float, metal::access::sample> district_depth
, const metal::float4* vehicleColors
, metal::raytracing::primitive_acceleration_structure nativeVehicle
, metal::raytracing::primitive_acceleration_structure nativeScene
, const metal::float4* surfaceColors
, metal::raytracing::primitive_acceleration_structure nativeRelief
, metal::texture2d<float, metal::access::sample> ridge_mask
, const metal::float4* blocks
, metal::depth2d<float, metal::access::sample> leafDepth
, const _mslBufferSizes& _buffer_sizes
) {
    const Surface s_16 = { clip_26, varyings_50.p, varyings_50.n, varyings_50.paint, varyings_50.local, varyings_50.part, varyings_50.occlusion };
    Surface f_2 = {};
    f_2 = s_16;
    f_2.part = 3.5f;
    Surface _e4 = f_2;
    metal::float4 _e5 = f1_landscape(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return x2_other24(_e5);
}
