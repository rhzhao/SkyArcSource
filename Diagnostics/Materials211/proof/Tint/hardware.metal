#include <metal_raytracing>
// language: metal2.4
#include <metal_stdlib>
#include <simd/simd.h>

using metal::uint;

struct _mslBufferSizes {
    uint size11;
    uint size14;
    uint size17;
};

struct type_5 {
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
    type_5 pavement;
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
constant float PI = 3.1415927;
constant uint PERIOD_PURPLE_SKY = 1u;
constant uint PERIOD_LIT_WATER = 2u;
constant uint PERIOD_COAST_SPRAY = 4u;
constant uint PERIOD_SUNSET_RIDGES = 8u;
constant uint PERIOD_STRONG_WAVES = 16u;
constant metal::float3 MOON = metal::float3(-0.48, 0.6, -0.64);
constant metal::float3 NIGHT_CLOUD = metal::float3(0.005, 0.011, 0.031);
constant metal::float3 CITY_UPLIGHT = metal::float3(0.145, 0.078, 0.012);
constant float TW_HIGH_ALT = 8500.0;
constant float TW_MID_ALT = 3000.0;
constant float EARTH_RADIUS = 6371000.0;
constant float LOW = 1660.0;
constant float HIGH = 3760.0;
constant float SNOW_BASE = 1600.0;
constant float SNOW_BAND = 160.0;
constant float SNOW_MARGIN = 100.0;
constant float SNOW_START = 1340.0;
constant metal::float3 mint = metal::float3(0.055, 1.0, 0.57);
constant metal::float3 cyan = metal::float3(0.108, 0.736, 1.0);
constant metal::float3 amber = metal::float3(1.0, 0.452, 0.037);

metal::float3 packet(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81 * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_23 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::float4(1.0) + (0.44 * s_23));
    return metal::float3(metal::dot(amplitude, s_23 + (0.22 * ((s_23 * s_23) - metal::float4(0.5)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
}

metal::float3 swell(
    metal::float2 xz,
    float t_2
) {
    float u_3 = metal::dot(xz, metal::float2(0.009, -0.018)) + (0.114 * t_2);
    float v_21 = metal::dot(xz, metal::float2(0.029, 0.013)) - (0.193 * t_2);
    metal::float2 p_67 = xz + metal::float2((7.2 * metal::sin(u_3)) + (2.3 * metal::cos(v_21)), (4.8 * metal::sin(v_21)) - (5.3 * metal::cos(u_3)));
    metal::float3 _e52 = packet(p_67, t_2, metal::float4(0.382, 0.222, 0.153, 0.091), metal::float4(0.07, 0.098, 0.137, 0.178), metal::float4(0.032, 0.027, -0.024, 0.115), metal::float4(0.0, 1.36, 3.41, 5.235));
    metal::float3 _e73 = packet(p_67, t_2, metal::float4(0.041, 0.037, 0.026, 0.018), metal::float4(-0.066, 0.24, 0.169, 0.045), metal::float4(0.132, 0.042, -0.133, 0.203), metal::float4(4.68, 1.1, 2.65, 3.92));
    metal::float3 h = _e52 + _e73;
    float a_9 = ((7.2 * h.y) * metal::cos(u_3)) + ((5.3 * h.z) * metal::sin(u_3));
    float b_2 = ((4.8 * h.z) * metal::cos(v_21)) - ((2.3 * h.y) * metal::sin(v_21));
    return metal::float3(h.x, (h.y + (0.009 * a_9)) + (0.029 * b_2), (h.z - (0.018 * a_9)) + (0.013 * b_2)) * 2.2432432;
}

metal::float2 rotate(
    metal::float2 v_11,
    float a_4
) {
    return metal::float2((metal::cos(a_4) * v_11.x) - (metal::sin(a_4) * v_11.y), (metal::sin(a_4) * v_11.x) + (metal::cos(a_4) * v_11.y));
}

float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0, 1.0);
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
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0) - (2.0 * v_22)))) + metal::float2(0.5)) / metal::float2(256.0), metal::level(0.0));
    return _e20.x;
}

float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::float3(3.0) - (2.0 * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::float2(37.0, 17.0) * i_18.z)) + a_10.xy) + metal::float2(0.5);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::float2(256.0), metal::level(0.0));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
}

float hash(
    float n
) {
    return metal::fract(metal::sin((n * 87.229) + 0.387) * 18436.67);
}

float fbm(
    metal::float2 p_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 u = {};
    float s_19 = 0.0;
    float k_1 = 0.53;
    int i_6 = 0;
    metal::float2x2 r_8 = metal::float2x2(metal::float2(1.58, 1.29), metal::float2(-1.29, 1.58));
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
            u = (r_8 * _e24) + metal::float2(1.43);
            float _e30 = k_1;
            k_1 = _e30 * 0.5;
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
    float edge = static_cast<float>(metal::uint2(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0)) + metal::float2(0.5 * edge), metal::float2(0.0), metal::float2(edge - 0.001));
    metal::int2 m = static_cast<metal::int2>(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::uint2(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::uint2(m + metal::int2(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::uint2(m + metal::int2(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::uint2(m + metal::int2(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0) ? ((e + ((c_25 - e) * (1.0 - d_6.x))) + ((b_3 - e) * (1.0 - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}

bool no_direct_sun(
    constant Globals& g
) {
    float _e3 = g.sun.w;
    return _e3 <= 0.0;
}

float district_shadow(
    metal::float3 p_5,
    constant Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> district_depth
) {
    bool _e1 = no_direct_sun(g);
    if (_e1) {
        return 1.0;
    }
    float _e6 = g.optics.x;
    if (_e6 > 0.5) {
        return 1.0;
    }
    metal::float4x4 _e12 = g.district;
    metal::float4 v_24 = _e12 * metal::float4(p_5, 1.0);
    metal::float2 uv_6 = (v_24.xy * metal::float2(0.5, -0.5)) + metal::float2(0.5);
    float edge_1 = metal::max(metal::abs(uv_6.x - 0.5), metal::abs(uv_6.y - 0.5));
    if (((edge_1 > 0.498) || (v_24.z <= 0.0)) || (v_24.z >= 1.0)) {
        return 1.0;
    }
    float visibility_1 = district_depth.sample_compare(shadow_sampler, uv_6, v_24.z - 0.00049);
    return metal::mix(0.26 + (0.74 * visibility_1), 1.0, metal::smoothstep(0.424, 0.495, edge_1));
}

metal::float4 tonemap(
    metal::float3 c_8
) {
    metal::float3 x_1 = metal::max(metal::float3(0.0), c_8 * 1.02);
    return metal::float4(metal::clamp((x_1 * ((2.51 * x_1) + metal::float3(0.03))) / ((x_1 * ((2.43 * x_1) + metal::float3(0.59))) + metal::float3(0.14)), metal::float3(0.0), metal::float3(1.0)), 1.0);
}

bool period_has(
    uint bit,
    constant Globals& g
) {
    float _e4 = g.canopy_origin.w;
    return (static_cast<uint>(_e4) & bit) != 0u;
}

bool sunset(
    constant Globals& g
) {
    bool _e1 = period_has(PERIOD_PURPLE_SKY, g);
    return _e1;
}

metal::float3 late_fill(
    constant Globals& g
) {
    float _e9 = g.atmosphere.y;
    float _e13 = g.climate.x;
    float _e14 = sat(_e13);
    return metal::mix(metal::float3(1.0), metal::float3(0.81, 0.66, 1.08), _e9 * (1.0 - (0.4 * _e14)));
}

bool at_night(
    constant Globals& g
) {
    float _e3 = g.sun.w;
    bool _e6 = sunset(g);
    return (_e3 == 0.0) && !(_e6);
}

bool afterglow(
    constant Globals& g
) {
    bool _e0 = sunset(g);
    bool _e1 = no_direct_sun(g);
    return _e0 && _e1;
}

float moon_strength(
    constant Globals& g
) {
    float _e3 = g.climate.x;
    float _e6 = sat(_e3 * 0.76);
    return 1.0 - (0.84 * _e6);
}

float twilight(
    constant Globals& g
) {
    float _e4 = g.climate.x;
    float _e5 = sat(_e4);
    float _e13 = g.sun.w;
    float _e19 = g.sun.w;
    bool _e23 = afterglow(g);
    return (((_e13 > 0.0) && (_e19 < 0.5)) || _e23) ? (1.0 - (0.78 * _e5)) : 0.0;
}

float city_halo(
    metal::float2 p_6
) {
    metal::float2 core = (p_6 - metal::float2(2250.0, -2970.0)) * metal::float2(0.0003, 0.00023);
    metal::float2 port = (p_6 - metal::float2(1010.0, 6200.0)) * metal::float2(0.00049, 0.00034);
    return metal::exp2(-(metal::dot(core, core))) + (0.46 * metal::exp2(-(metal::dot(port, port))));
}

metal::float3 sunColor(
    constant Globals& g
) {
    bool _e0 = no_direct_sun(g);
    if (_e0) {
        return metal::float3(0.0);
    }
    float _e14 = g.sun.w;
    bool _e20 = sunset(g);
    metal::float3 dry = _e20 ? metal::float3(1.08, 0.465, 0.216) : metal::mix(metal::float3(1.0, 0.592, 0.303), metal::float3(1.05, 0.959, 0.833), _e14);
    float _e25 = g.climate.x;
    float _e33 = g.climate.x;
    float _e36 = sat(_e33 - 1.0);
    return dry * ((1.0 - (0.105 * _e25)) - (0.16 * _e36));
}

metal::float3 horizon(
    constant Globals& g
) {
    bool _e0 = at_night(g);
    if (_e0) {
        return metal::float3(0.008, 0.017, 0.042);
    }
    bool _e5 = sunset(g);
    if (_e5) {
        float _e17 = g.climate.x;
        float _e20 = sat(_e17 * 0.46);
        return metal::mix(metal::float3(0.205, 0.137, 0.26), metal::float3(0.168, 0.142, 0.191), _e20);
    }
    float _e33 = g.sun.w;
    metal::float3 clear = metal::mix(metal::float3(0.49, 0.339, 0.241), metal::float3(0.399, 0.528, 0.682), _e33);
    float _e46 = g.sun.w;
    metal::float3 overcast = metal::mix(metal::float3(0.287, 0.237, 0.216), metal::float3(0.336, 0.407, 0.462), _e46);
    float _e51 = g.climate.x;
    float _e54 = sat(_e51 * 0.46);
    return metal::mix(clear, overcast, _e54);
}

metal::float2 marine_drift(
    constant Globals& g
) {
    metal::float4 _e2 = g.optics;
    return _e2.zw;
}

metal::float3 marine_scatter(
    metal::float3 rd,
    constant Globals& g
) {
    metal::float4 _e3 = g.sun;
    float _e6 = sat(metal::dot(rd, _e3.xyz));
    float _e7 = sq(_e6);
    float _e8 = sq(_e7);
    bool _e9 = sunset(g);
    if (_e9) {
        float _e27 = g.climate.x;
        float _e30 = sat(_e27 * 0.5);
        return metal::float3(0.081, 0.11, 0.176) + (((metal::float3(0.235, 0.101, 0.044) * _e8) * (0.32 + (0.68 * _e8))) * (1.0 - (0.8 * _e30)));
    }
    metal::float3 _e37 = horizon(g);
    metal::float3 _e43 = sunColor(g);
    return (_e37 * metal::float3(0.8, 0.853, 0.914)) + ((_e43 * _e8) * (0.043 + (0.13 * _e8)));
}

metal::float3 twilight_sky(
    metal::float3 rd_1,
    constant Globals& g
) {
    metal::float3 c_9 = {};
    float y_1 = metal::max(rd_1.y, 0.0);
    metal::float4 _e7 = g.sun;
    float az = metal::dot(rd_1.xz, metal::normalize(_e7.xz));
    float _e11 = sat(az);
    float _e13 = sat(-(az));
    float _e17 = g.sun.y;
    float dep = metal::max(-(_e17), 0.0);
    float _e24 = g.climate.x;
    float _e27 = sat(_e24 * 0.5);
    float _e33 = g.origin.y;
    float _e37 = g.eye.y;
    float haze = _e27 * (1.0 - metal::smoothstep(2300.0, 4200.0, _e33 + _e37));
    metal::float3 zenith = metal::mix(metal::float3(0.065, 0.095, 0.183), metal::float3(0.036, 0.061, 0.156), metal::smoothstep(0.3, 0.96, y_1));
    c_9 = metal::mix(metal::float3(0.18, 0.17, 0.222), zenith, 1.0 - metal::exp(-(y_1) * 4.3));
    metal::float3 _e79 = c_9;
    c_9 = _e79 + ((((metal::float3(0.95, 0.195, 0.008) * metal::exp(-(y_1) * 36.0)) * _e11) * _e11) * _e11);
    float _e89 = sq((y_1 - 0.046) * 18.0);
    metal::float3 _e95 = c_9;
    c_9 = _e95 + (((metal::float3(0.44, 0.148, 0.01) * metal::exp(-(_e89))) * _e11) * _e11);
    float _e105 = sq((y_1 - 0.145) * 8.5);
    metal::float3 _e115 = c_9;
    c_9 = _e115 + (((metal::float3(0.15, 0.058, 0.074) * metal::exp(-(_e105))) * _e11) * (0.4 + (0.6 * _e11)));
    float _e125 = sq((y_1 - 0.29) * 5.0);
    metal::float3 _e134 = c_9;
    c_9 = _e134 + ((metal::float3(0.039, 0.027, 0.05) * metal::exp(-(_e125))) * (0.35 + (0.65 * _e11)));
    float top = 0.016 + (0.95 * dep);
    float reach_1 = metal::smoothstep(0.05, 0.85, _e13);
    float shadow_1 = 1.0 - metal::smoothstep(top - 0.028, top + 0.025, y_1);
    metal::float3 _e150 = c_9;
    c_9 = metal::mix(_e150, metal::float3(0.055, 0.134, 0.215), (shadow_1 * reach_1) * 0.94);
    float _e168 = sq(((y_1 - top) - 0.062) / 0.048);
    metal::float3 _e173 = c_9;
    c_9 = _e173 + ((metal::float3(0.125, 0.047, 0.062) * metal::exp(-(_e168))) * reach_1);
    metal::float3 _e175 = c_9;
    return metal::mix(_e175, metal::float3(0.148, 0.122, 0.19), haze * 0.85);
}

float tw_sun_reach(
    metal::float3 p_7,
    constant Globals& g
) {
    float _e4 = g.sun.y;
    metal::float4 _e9 = g.sun;
    float dep_1 = -(_e4) - (metal::dot(p_7.xz, metal::normalize(_e9.xz)) / EARTH_RADIUS);
    return metal::smoothstep(-0.0046, 0.0046, metal::sqrt((2.0 * metal::max(p_7.y, 0.0)) / EARTH_RADIUS) - dep_1);
}

float tw_footprint(
    float t_3,
    metal::float3 rd_2,
    constant Globals& g
) {
    float _e7 = g.size.y;
    return ((t_3 * 1.1) / metal::max(_e7, 240.0)) / metal::max(metal::abs(rd_2.y), 0.06);
}

metal::float3 tw_sheet(
    metal::float3 c_10,
    metal::float3 eye,
    metal::float3 rd_3,
    float limit,
    bool high,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float alt = high ? TW_HIGH_ALT : TW_MID_ALT;
    float t_6 = (alt - eye.y) / (((rd_3.y >= 0.0) ? 1.0 : -1.0) * metal::max(metal::abs(rd_3.y), 0.00001));
    metal::float2 far_1 = high ? metal::float2(42000.0, 88000.0) : metal::float2(24000.0, 52000.0);
    if (((t_6 <= 0.0) || (t_6 >= limit)) || (t_6 >= far_1.y)) {
        return c_10;
    }
    metal::float2 w_2 = eye.xz + (rd_3.xz * t_6);
    float _e40 = tw_footprint(t_6, rd_3, g);
    metal::float2 uv_7 = (w_2 / metal::float2(245760.0)) + metal::float2(0.5);
    if (metal::any(metal::abs(uv_7 - metal::float2(0.5)) > metal::float2(0.499))) {
        return c_10;
    }
    metal::float4 _e58 = twilight_map.sample(repeat_samp, uv_7, metal::level(0.0));
    metal::float2 cover = _e58.xy;
    float amount = high ? cover.x : cover.y;
    if (amount < 0.002) {
        return c_10;
    }
    metal::float2 _e66 = rotate(w_2, -0.47);
    float _e71 = noise(_e66 * metal::float2(0.003, 0.009), noise_tex, repeat_samp);
    float _e74 = noise(w_2 * 0.0137, noise_tex, repeat_samp);
    float dens = amount * metal::mix((0.52 + (0.65 * _e71)) + (0.3 * _e74), 1.0, metal::smoothstep(48.0, 260.0, _e40));
    float alpha_2 = (dens * metal::smoothstep(0.0, 60.0, t_6)) * (1.0 - metal::smoothstep(far_1.x, far_1.y, t_6));
    if (alpha_2 < 0.002) {
        return c_10;
    }
    float _e103 = tw_sun_reach(metal::float3(w_2.x, alt, w_2.y), g);
    float _e107 = g.climate.x;
    float _e110 = sat(_e107 * 0.5);
    float lit_2 = _e103 * (1.0 - (0.62 * _e110));
    metal::float4 _e118 = g.sun;
    float _e121 = sat(metal::dot(rd_3, _e118.xyz));
    float thin = 1.0 - metal::smoothstep(0.12, 0.68, dens);
    metal::float3 shade_1 = high ? metal::float3(0.118, 0.09, 0.156) : metal::float3(0.074, 0.06, 0.132);
    float _e144 = sq(_e121);
    float _e145 = sq(_e144);
    metal::float3 warm = metal::mix(metal::float3(0.64, 0.24, 0.27), metal::float3(0.9, 0.47, 0.23), _e145);
    metal::float3 light_3 = (shade_1 * (0.86 + (0.14 * thin))) + (((warm * lit_2) * (0.3 + (0.42 * thin))) * (0.55 + (((0.95 * _e121) * _e121) * _e121)));
    metal::float3 _e166 = marine_scatter(rd_3, g);
    return metal::mix(c_10, metal::mix(light_3, _e166, 0.75 * (1.0 - metal::exp(-(t_6) / 46000.0))), alpha_2);
}

metal::float3 twilight_clouds(
    metal::float3 c_11,
    metal::float3 eye_1,
    metal::float3 rd_4,
    float limit_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    if (eye_1.y < 5750.0) {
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
    constant Globals& g,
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
    metal::float3 _e18 = twilight_clouds(c_12, _e7.xyz + _e11.xyz, ray / metal::float3(metal::max(0.001, d)), d, g, noise_tex, repeat_samp, twilight_map);
    return _e18;
}

metal::float3 twilight_distance(
    metal::float3 rd_5,
    metal::float3 eye_2,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float dep_2 = metal::sqrt((2.0 * metal::max(eye_2.y, 0.0)) / EARTH_RADIUS);
    float sea = metal::smoothstep(metal::max(0.0, dep_2 - 0.005), dep_2 + 0.005, -(rd_5.y));
    metal::float3 _e19 = twilight_sky(rd_5, g);
    metal::float3 _e20 = marine_scatter(rd_5, g);
    metal::float3 haze_1 = metal::mix(_e19, _e20 * 0.82, sea);
    metal::float3 _e25 = twilight_clouds(haze_1, eye_2, rd_5, 1000000000.0, g, noise_tex, repeat_samp, twilight_map);
    return _e25;
}

metal::float3 sky_from(
    metal::float3 world,
    metal::float3 rd_6,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 c_13 = {};
    bool _e2 = at_night(g);
    if (_e2) {
        float y_2 = metal::max(0.0, rd_6.y);
        float air = metal::exp(-5.2 * y_2);
        metal::float3 _e13 = horizon(g);
        return metal::mix(metal::float3(0.002, 0.0055, 0.019), _e13, air);
    }
    metal::float4 _e17 = g.sun;
    float _e20 = sat(metal::dot(rd_6, _e17.xyz));
    float y_3 = metal::max(rd_6.y, 0.0);
    float _e35 = g.sun.w;
    metal::float3 clear_1 = metal::mix(metal::float3(0.024, 0.096, 0.202), metal::float3(0.015, 0.094, 0.295), _e35);
    float _e40 = g.climate.x;
    float _e43 = sat(_e40 * 0.5);
    float _e49 = g.origin.y;
    float _e53 = g.eye.y;
    float above = metal::smoothstep(2300.0, 4200.0, _e49 + _e53);
    bool _e56 = afterglow(g);
    if (_e56) {
        if ((world.y > 0.0) && (rd_6.y < 0.0)) {
            metal::float3 _e64 = twilight_distance(rd_6, world, g, noise_tex, repeat_samp, twilight_map);
            return _e64;
        }
        metal::float3 _e65 = twilight_sky(rd_6, g);
        metal::float3 _e67 = twilight_clouds(_e65, world, rd_6, 1000000000.0, g, noise_tex, repeat_samp, twilight_map);
        return _e67;
    }
    bool _e68 = sunset(g);
    if (_e68) {
        float haze_2 = _e43 * (1.0 - above);
        metal::float3 violet = metal::mix(metal::float3(0.063, 0.052, 0.18), metal::float3(0.042, 0.032, 0.121), metal::smoothstep(0.31, 0.94, y_3));
        metal::float3 _e84 = horizon(g);
        metal::float3 belt = metal::mix(_e84, violet, 1.0 - metal::exp(-(y_3) * 5.7));
        float _e100 = sq((y_3 - 0.115) * 7.4);
        metal::float3 rose = metal::float3(0.075, 0.019, 0.027) * metal::exp(-(_e100));
        metal::float3 glow = (metal::float3(0.55, 0.187, 0.036) * metal::pow(_e20, 6.0)) * metal::exp(-(y_3) * 3.2);
        metal::float3 _e116 = sunColor(g);
        metal::float3 disc = _e116 * (((0.295 * metal::pow(_e20, 23.0)) + (0.65 * metal::pow(_e20, 162.0))) + (1.22 * metal::pow(_e20, 920.0)));
        return metal::mix(((belt + rose) + glow) + disc, metal::float3(0.155, 0.127, 0.196) + (0.24 * disc), haze_2 * 0.88);
    }
    metal::float3 zenith_1 = metal::mix(clear_1, metal::float3(0.136, 0.206, 0.303), _e43 * (1.0 - above));
    metal::float3 _e153 = horizon(g);
    c_13 = metal::mix(_e153, zenith_1, 1.0 - metal::exp(-(y_3) * metal::mix(6.2, 3.6, _e43)));
    metal::float3 _e164 = sunColor(g);
    metal::float3 _e185 = c_13;
    c_13 = _e185 + (_e164 * ((((0.166 * metal::pow(_e20, 4.0)) + (0.454 * metal::pow(_e20, 23.0))) + (0.81 * metal::pow(_e20, 162.0))) + (1.02 * metal::pow(_e20, 920.0))));
    metal::float3 _e187 = c_13;
    return _e187;
}

metal::float3 skyBase(
    metal::float3 rd_7,
    constant Globals& g,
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
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    type_5 pools = type_5 {metal::float4(9010.0, 907.0, -4660.0, 92.0), metal::float4(5058.0, 863.0, -7276.0, 65.0), metal::float4(5625.0, 502.0, -4142.0, 72.0)};
    metal::float4 pivot = pools.inner[(eye_3.x > 7300.0) ? 0 : ((eye_3.z < -5710.0) ? 1 : 2)];
    metal::float3 q_12 = eye_3 - pivot.xyz;
    if (metal::dot(q_12, q_12) > 1260000.0) {
        return c_14;
    }
    metal::float3 inv = metal::float3(1.0) / metal::float3(98.0, 55.0, pivot.w * 1.27);
    metal::float3 axis = rd_8 * inv;
    metal::float3 origin = q_12 * inv;
    float norm = metal::dot(axis, axis);
    float mid = -(metal::dot(origin, axis)) / norm;
    metal::float3 closest = origin + (mid * axis);
    float delta = 1.0 - metal::dot(closest, closest);
    if (delta <= 0.0) {
        return c_14;
    }
    float radius = metal::sqrt(delta / norm);
    float enter = metal::max(0.0, mid - radius);
    float leave = metal::min(d_1, mid + radius);
    if (enter >= leave) {
        return c_14;
    }
    float _e83 = g.eye.w;
    metal::float3 uv_8 = ((q_12 + ((rd_8 * (enter + leave)) * 0.5)) * 0.049) + (metal::float3(0.47, -0.58, 0.17) * _e83);
    float _e86 = noise3_(uv_8, noise_tex, repeat_samp);
    float _e91 = noise3_(uv_8 * 2.4, noise_tex, repeat_samp);
    float plume = (_e86 * 0.67) + (_e91 * 0.33);
    float scatter = (1.0 - metal::exp((-0.017 * (leave - enter)) * delta)) * (0.26 + (0.74 * plume));
    float _e114 = g.sun.w;
    return metal::mix(c_14, metal::float3(0.52, 0.64, 0.7) * (0.49 + (0.51 * _e114)), scatter);
}

metal::float2 interval(
    float y,
    float dy,
    float max_dist
) {
    float inv_1 = ((dy >= 0.0) ? 1.0 : -1.0) / metal::max(0.00001, metal::abs(dy));
    float a_12 = (LOW - y) * inv_1;
    float b_4 = (HIGH - y) * inv_1;
    return metal::float2(metal::max(0.0, metal::min(a_12, b_4)), metal::min(metal::max(a_12, b_4), max_dist));
}

metal::float3 wind_coord(
    metal::float3 p_8,
    constant Globals& g
) {
    bool _e1 = afterglow(g);
    if (_e1) {
        return (p_8 * metal::float3(0.00037, 0.00064, 0.00037)) + metal::float3(0.0, 42.0, 3.81);
    }
    float shear = (p_8.y - 2560.0) * 0.00034;
    metal::float2 _e17 = marine_drift(g);
    float _e28 = g.eye.w;
    metal::float3 drift = (metal::float3(9.6 + (shear * 5.0), 0.25, -3.2) * _e28) - (metal::float3(_e17.x, 0.0, _e17.y) * 1.54);
    return ((p_8 + drift) * metal::float3(0.00037, 0.00064, 0.00037)) + metal::float3(0.0, 42.0, 3.81);
}

float mass(
    metal::float3 q_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e1 = noise3_(q_4, noise_tex, repeat_samp);
    float _e6 = noise3_(q_4 * 2.16, noise_tex, repeat_samp);
    float _e12 = noise3_(q_4 * 4.48, noise_tex, repeat_samp);
    return ((0.59 * _e1) + (0.26 * _e6)) + (0.125 * _e12);
}

float cloud_density(
    metal::float3 pos,
    float ds,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float curl = 0.5;
    float grit = 0.5;
    bool _e2 = afterglow(g);
    float _e6 = g.climate.x;
    if (_e2 && (_e6 == 0.0)) {
        return 0.0;
    }
    metal::float3 _e11 = wind_coord(pos, g);
    float h_1 = (pos.y - LOW) / 2100.0;
    float _e17 = mass(_e11, noise_tex, repeat_samp);
    bool _e20 = at_night(g);
    float _e28 = sq((pos.y - 2660.0) / 958.0);
    float _e35 = g.climate.x;
    float bulk = ((_e17 - (_e20 ? 0.536 : 0.576)) - (0.285 * _e28)) + (0.052 * _e35);
    if (bulk < -0.174) {
        return 0.0;
    }
    float _e47 = g.eye.w;
    bool _e52 = afterglow(g);
    float _e58 = noise3_((_e11 * 10.1) + metal::float3(0.0, _e52 ? 0.0 : (-(_e47) * 0.009), 0.0), noise_tex, repeat_samp);
    if (ds < 360.0) {
        float _e69 = noise3_((_e11 * 23.0) + metal::float3(_e58), noise_tex, repeat_samp);
        curl = metal::mix(_e69, 0.5, metal::smoothstep(96.0, 360.0, ds));
    }
    if (ds < 172.0) {
        float _e79 = curl;
        float _e82 = noise3_((_e11 * 53.0) - metal::float3(_e79), noise_tex, repeat_samp);
        grit = metal::mix(_e82, 0.5, metal::smoothstep(48.0, 172.0, ds));
    }
    float _e90 = curl;
    float _e94 = grit;
    float details = ((0.085 * _e58) + (0.051 * _e90)) + (0.027 * _e94);
    float padding = metal::smoothstep(0.27, 0.68, h_1) * (1.0 - metal::smoothstep(0.74, 0.98, h_1));
    float _e118 = curl;
    float d_7 = ((bulk + details) - (((1.0 - padding) * 0.031) * (1.0 - _e58))) + ((0.021 * padding) * (_e118 - 0.5));
    float _e125 = sat(d_7 * 7.8);
    return (_e125 * metal::smoothstep(0.0, 0.21, h_1)) * (1.0 - metal::smoothstep(0.69, 1.0, h_1));
}

metal::float3 density_color(
    metal::float3 pl,
    float den,
    float sun,
    float ds_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float nearMass = {};
    float far = {};
    float _e9 = sat((pl.y - 1770.0) * 0.00056);
    float _e13 = g.climate.x;
    float _e16 = sat(0.5 * _e13);
    bool _e17 = at_night(g);
    if (_e17) {
        float _e19 = city_halo(pl.xz);
        float lower = (1.0 - metal::smoothstep(0.14, 0.78, _e9)) * (0.54 + (0.46 * den));
        return (NIGHT_CLOUD * (0.75 + (0.54 * _e9))) + ((CITY_UPLIGHT * _e19) * lower);
    }
    metal::float4 _e42 = g.sun;
    metal::float3 _e47 = wind_coord(pl + (_e42.xyz * 107.0), g);
    metal::float4 _e50 = g.sun;
    metal::float3 _e55 = wind_coord(pl + (_e50.xyz * 415.0), g);
    float _e56 = noise3_(_e47, noise_tex, repeat_samp);
    float _e61 = noise3_(_e47 * 2.16, noise_tex, repeat_samp);
    nearMass = ((0.59 * _e56) + (0.26 * _e61)) + 0.0625;
    if (ds_1 < 205.0) {
        float _e72 = noise3_(_e47 * 4.48, noise_tex, repeat_samp);
        float _e83 = nearMass;
        nearMass = _e83 + ((0.125 * (_e72 - 0.5)) * (1.0 - metal::smoothstep(85.0, 205.0, ds_1)));
    }
    float _e85 = nearMass;
    float _e96 = sq((pl.y - 2660.0) / 958.0);
    float _e102 = sat((((_e85 - 0.483) + (0.102 * _e16)) - (0.285 * _e96)) * 7.4);
    float _e103 = noise3_(_e55, noise_tex, repeat_samp);
    far = (0.59 * _e103) + 0.1925;
    float _e112 = g.origin.w;
    if ((_e112 < 0.5) && (ds_1 < 520.0)) {
        float _e125 = noise3_(_e55 * 2.16, noise_tex, repeat_samp);
        float _e130 = noise3_(_e55 * 4.48, noise_tex, repeat_samp);
        float _e137 = far;
        far = _e137 + ((1.0 - metal::smoothstep(180.0, 520.0, ds_1)) * (((0.26 * _e125) + (0.125 * _e130)) - 0.1925));
    }
    float _e139 = far;
    float _e147 = sat(((_e139 - 0.466) + (0.102 * _e16)) * 5.0);
    float direct_2 = metal::exp((-1.84 * _e102) - (1.06 * _e147));
    float _e159 = sat(0.49 + ((den - _e102) * 0.67));
    metal::float3 skylight = metal::mix(metal::float3(0.067, 0.094, 0.145), metal::float3(0.37, 0.469, 0.575), _e9) * (1.0 - (0.19 * _e16));
    float forward = (0.56 + (metal::pow(sun, 7.0) * 0.93)) + (metal::pow(sun, 32.0) * 1.76);
    float multiple = metal::exp((-0.46 * _e102) - (0.26 * _e147));
    float silver = (metal::pow(sun, 28.0) * _e159) * (1.0 - metal::smoothstep(0.19, 0.91, den));
    float under = 1.0 - metal::smoothstep(0.05, 0.53, _e9);
    metal::float3 scattered = (skylight * (0.81 + (0.19 * multiple))) + (metal::float3(0.026, 0.037, 0.049) * under);
    bool _e216 = sunset(g);
    if (_e216) {
        metal::float3 base_2 = metal::mix(metal::float3(0.058, 0.038, 0.098), metal::float3(0.209, 0.141, 0.261), _e9);
        metal::float3 shade_2 = (base_2 * (0.65 + (0.35 * multiple))) + (metal::float3(0.038, 0.012, 0.03) * under);
        float _e245 = sq(sun);
        float _e246 = sq(_e245);
        metal::float3 rim = metal::mix(metal::float3(0.66, 0.221, 0.243), metal::float3(1.19, 0.515, 0.223), _e246);
        float _e249 = tw_sun_reach(pl, g);
        bool _e250 = afterglow(g);
        float reach_2 = _e250 ? _e249 : 1.0;
        float lit_3 = ((((direct_2 * (0.36 + (0.6 * _e159))) * forward) + (0.092 * _e159)) + (0.36 * silver)) * reach_2;
        return metal::mix(shade_2 + (rim * lit_3), (scattered * metal::float3(0.83, 0.75, 0.9)) + ((rim * lit_3) * 0.35), _e16);
    }
    float _e286 = g.sun.w;
    metal::float3 warm_1 = metal::mix(metal::float3(1.26, 0.71, 0.4), metal::float3(1.0), _e286);
    metal::float3 _e288 = sunColor(g);
    return scattered + ((_e288 * warm_1) * ((((0.169 * multiple) + ((direct_2 * (0.56 + (0.63 * _e159))) * forward)) + (0.142 * _e159)) + (0.48 * silver)));
}

metal::float4 volume(
    metal::float3 p_9,
    metal::float3 rd_9,
    metal::float2 span,
    float seed,
    float n_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float trans = 1.0;
    metal::float3 inscatter = metal::float3(0.0);
    float a_5 = {};
    int i_7 = 1;
    bool _e8 = afterglow(g);
    float _e12 = g.climate.x;
    if ((span.y <= span.x) || (_e8 && (_e12 == 0.0))) {
        return metal::float4(0.0, 0.0, 0.0, 1.0);
    }
    metal::float4 _e24 = g.sun;
    float _e27 = sat(metal::dot(rd_9, _e24.xyz));
    metal::float3 _e28 = skyBase(rd_9, g, noise_tex, repeat_samp, twilight_map);
    a_5 = span.x;
    float budget = 1.0 - (0.21 * metal::smoothstep(1800.0, 6200.0, span.y - span.x));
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
            float _e67 = sq(metal::max(0.0, t0_ - 0.38) / (budget - 0.38));
            float u_5 = metal::min(1.0, t0_ + ((1.0 - budget) * _e67));
            float b_5 = metal::mix(span.x, span.y, u_5 * (0.18 + (u_5 * 0.82)));
            float _e79 = a_5;
            float t_7 = metal::mix(_e79, b_5, seed);
            metal::float3 pl_1 = p_9 + (rd_9 * t_7);
            float _e83 = a_5;
            float _e85 = cloud_density(pl_1, b_5 - _e83, g, noise_tex, repeat_samp);
            if (_e85 > 0.0005) {
                float _e88 = a_5;
                metal::float3 _e90 = density_color(pl_1, _e85, _e27, b_5 - _e88, g, noise_tex, repeat_samp);
                float _e92 = a_5;
                float alpha_3 = 1.0 - metal::exp((-(_e85) * (b_5 - _e92)) * 0.00425);
                float _e106 = trans;
                metal::float3 _e109 = inscatter;
                inscatter = _e109 + ((metal::mix(_e90, _e28, metal::smoothstep(3700.0, 23800.0, t_7) * 0.91) * _e106) * alpha_3);
                float _e113 = trans;
                trans = _e113 * (1.0 - alpha_3);
                float _e115 = trans;
                if (_e115 < 0.009) {
                    break;
                }
            }
            a_5 = b_5;
        }
        LOOP_IS_BOUNDED
    }
    metal::float3 _e121 = inscatter;
    float _e122 = trans;
    return metal::float4(_e121, _e122);
}

metal::float4 sky_lookup(
    metal::float2 uv_1,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    metal::float2 pad = metal::float2(0.51) / static_cast<metal::float2>(metal::uint2(sky_volume.get_width(), sky_volume.get_height()));
    metal::float4 _e14 = sky_volume.sample(repeat_samp, metal::clamp(uv_1, pad, metal::float2(1.0) - pad), metal::level(0.0));
    return _e14;
}

metal::float3 aerial_clouds(
    metal::float3 c_15,
    metal::float3 p_10,
    metal::float3 ray_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    metal::float4 fogbank = metal::float4(0.0, 0.0, 0.0, 1.0);
    metal::float4 _e5 = g.origin;
    metal::float4 _e9 = g.eye;
    metal::float3 eye_5 = _e5.xyz + _e9.xyz;
    float _e15 = g.origin.y;
    float y_4 = _e15 + p_10.y;
    float _e21 = g.origin.w;
    if (((_e21 > 0.5) || (metal::max(eye_5.y, y_4) < LOW)) || (metal::min(eye_5.y, y_4) > HIGH)) {
        return c_15;
    }
    metal::float3 rd_11 = metal::normalize(ray_1);
    metal::float2 _e38 = interval(eye_5.y, rd_11.y, 35600.0);
    float limit_5 = metal::length(ray_1);
    if (limit_5 <= _e38.x) {
        return c_15;
    }
    if (limit_5 < _e38.y) {
        metal::float4 _e54 = volume(eye_5, rd_11, metal::float2(_e38.x, limit_5), 0.5, 12.0, g, noise_tex, repeat_samp, twilight_map);
        fogbank = _e54;
    } else {
        metal::float4x4 _e57 = g.vp;
        metal::float4 clip_1 = _e57 * metal::float4(p_10, 1.0);
        metal::float4 _e72 = sky_lookup(((clip_1.xy / metal::float2(clip_1.w)) * metal::float2(0.5, -0.5)) + metal::float2(0.5), repeat_samp, sky_volume);
        fogbank = _e72;
    }
    float _e74 = fogbank.w;
    metal::float4 _e76 = fogbank;
    return (c_15 * _e74) + _e76.xyz;
}

metal::float3 fog(
    metal::float3 c_16,
    metal::float3 p_11,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    float extinction = {};
    metal::float3 shaded = {};
    metal::float4 _e4 = g.eye;
    metal::float3 ray_7 = p_11 - _e4.xyz;
    float d_8 = metal::max(0.01, metal::length(ray_7));
    metal::float3 rd_12 = ray_7 / metal::float3(d_8);
    float _e16 = g.origin.y;
    float _e20 = g.eye.y;
    float h0_ = metal::max(0.0, _e16 + _e20);
    float _e27 = g.origin.y;
    float h1_ = metal::max(0.0, _e27 + p_11.y);
    float h_2 = (h0_ + h1_) * 0.5;
    float _e37 = g.climate.x;
    float _e38 = sat(_e37);
    float _e42 = g.climate.x;
    float _e45 = sat(_e42 - 1.0);
    float falloff = 1.0 / ((435.0 - (_e38 * 260.0)) + (_e45 * 170.0));
    float slope_1 = metal::abs(h1_ - h0_) * falloff;
    float path = metal::exp(-(metal::min(h0_, h1_)) * falloff) * ((slope_1 < 0.002) ? (1.0 - (0.5 * slope_1)) : ((1.0 - metal::exp(-(slope_1))) / metal::max(slope_1, 0.002)));
    extinction = (0.000051 + (_e38 * 0.00033)) + (_e45 * 0.00047);
    if ((_e38 > 0.01) && (metal::min(h0_, h1_) < 1080.0)) {
        metal::float4 _e93 = g.origin;
        metal::float4 _e97 = g.eye;
        metal::float2 _e104 = marine_drift(g);
        metal::float2 uv_9 = (_e93.xz + ((_e97.xz + p_11.xz) * 0.5)) - _e104;
        float _e108 = noise(uv_9 * 0.00092, noise_tex, repeat_samp);
        float _e115 = noise(uv_9 * 0.0024, noise_tex, repeat_samp);
        float bank = (0.71 + (0.39 * _e108)) + (0.2 * _e115);
        float _e121 = extinction;
        extinction = _e121 * metal::mix(1.0, bank, _e38);
    }
    float clear_2 = ((0.000032 + (0.000012 * _e38)) + (0.000043 * _e45)) * metal::exp(-(h_2) * 0.00015);
    float reach_3 = 1.0 - ((0.26 * (1.0 - _e38)) * metal::smoothstep(1500.0, 9200.0, d_8));
    float v_25 = g.atmosphere.x;
    float ratio = (v_25 > 0.0) ? (d_8 / metal::max(v_25, 1.0)) : 0.0;
    float _e156 = extinction;
    float attenuation = metal::max((d_8 * (clear_2 + (path * _e156))) * reach_3, 3.912 * ratio);
    metal::float3 _e164 = marine_scatter(rd_12, g);
    float transmittance = metal::exp(-(attenuation)) * (1.0 - metal::smoothstep(0.96, 1.32, ratio));
    if (transmittance < 0.002) {
        metal::float3 _e175 = twilight_veil(_e164, ray_7, d_8, g, noise_tex, repeat_samp, twilight_map);
        return _e175;
    }
    metal::float4 _e178 = g.origin;
    metal::float4 _e182 = g.eye;
    metal::float3 eye_6 = _e178.xyz + _e182.xyz;
    shaded = c_16;
    if ((((eye_6.x > 3800.0) && (eye_6.x < 10300.0)) && (eye_6.z < -2700.0)) && (eye_6.z > -8500.0)) {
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
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e2 = cloud_density(pos_1, 0.0, g, noise_tex, repeat_samp);
    return _e2;
}

float sun_visibility(
    metal::float3 p_12,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    bool _e1 = no_direct_sun(g);
    if (_e1) {
        return 0.0;
    }
    if (p_12.y >= HIGH) {
        return 1.0;
    }
    metal::float4 _e9 = g.sun;
    float _e18 = g.sun.y;
    metal::float3 _e23 = wind_coord(p_12 + (_e9.xyz * metal::max(0.0, (2600.0 - p_12.y) / _e18)), g);
    float _e26 = mass(_e23, noise_tex, repeat_samp);
    float _e30 = g.climate.x;
    float _e38 = g.climate.x;
    return 1.0 - (metal::smoothstep(0.463, 0.695, _e26 + (_e30 * 0.052)) * (0.43 + (0.058 * _e38)));
}

metal::float3 ray_direction(
    metal::float2 uv_2,
    constant Globals& g
) {
    metal::float4x4 _e3 = g.inv;
    metal::float4 h_3 = _e3 * metal::float4(uv_2, 0.5, 1.0);
    metal::float4 _e14 = g.eye;
    return metal::normalize((h_3.xyz / metal::float3(h_3.w)) - _e14.xyz);
}

float snow_coverage(
    metal::float2 xz_2,
    float height_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if (height_1 <= SNOW_START) {
        return 0.0;
    }
    if (height_1 >= 1860.0) {
        return 1.0;
    }
    float _e11 = noise(xz_2 / metal::float2(815.0), noise_tex, repeat_samp);
    float _e19 = noise((xz_2 / metal::float2(173.0)) + metal::float2(17.0, -9.0), noise_tex, repeat_samp);
    float _e27 = noise((xz_2 / metal::float2(39.0)) + metal::float2(-4.0, 56.0), noise_tex, repeat_samp);
    float offset_2 = SNOW_MARGIN * metal::clamp(3.1 * ((((0.58 * _e11) + (0.28 * _e19)) + (0.14 * _e27)) - 0.5), -1.0, 1.0);
    return metal::smoothstep(-160.0, SNOW_BAND, (height_1 - SNOW_BASE) - offset_2);
}

metal::float3 slope_albedo(
    metal::float2 xz_3,
    float height_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 inland = metal::mix(metal::float3(0.49, 0.355, 0.196), metal::float3(0.086, 0.158, 0.077), metal::smoothstep(1.0, 19.0, height_2));
    metal::float3 high_1 = metal::mix(inland, metal::float3(0.185, 0.168, 0.156), metal::smoothstep(720.0, 1090.0, height_2));
    float _e26 = snow_coverage(xz_3, height_2, noise_tex, repeat_samp);
    return metal::mix(high_1, metal::float3(0.76, 0.803, 0.84), _e26);
}

metal::float3 terrain_irradiance(
    metal::float3 p_13,
    metal::float3 n_2,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float2 dir = metal::float2(0.93412, 0.35696);
    metal::float3 bounce = metal::float3(0.0);
    int i_8 = 0;
    float slope = {};
    float hit = {};
    float reachHit = {};
    metal::float4 _e4 = g.origin;
    metal::float4 _e9 = g.eye;
    float range = metal::length((p_13 - _e4.xyz) - _e9.xyz);
    float _e16 = g.optics.y;
    bool mobile = _e16 > 0.5;
    float reach_4 = mobile ? 3080.0 : 4850.0;
    bool _e22 = at_night(g);
    float _e26 = g.optics.x;
    float _e33 = g.origin.w;
    if (((_e22 || (_e26 < 0.5)) || (_e33 > 0.5)) || (range >= reach_4)) {
        return metal::float3(0.0);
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
            float _e58 = bed(p_13.xz + (_e54 * 44.0), height_tex);
            metal::float2 _e60 = dir;
            float _e64 = bed(p_13.xz + (_e60 * 137.0), height_tex);
            slope = ((_e58 - p_13.y) - 1.2) / 44.0;
            hit = _e58;
            reachHit = 44.0;
            float mid_1 = ((_e64 - p_13.y) - 1.2) / 137.0;
            float _e81 = slope;
            if (mid_1 > _e81) {
                slope = mid_1;
                hit = _e64;
                reachHit = 137.0;
            }
            if (!(mobile)) {
                metal::float2 _e86 = dir;
                float _e90 = bed(p_13.xz + (_e86 * 384.0), height_tex);
                float far_2 = ((_e90 - p_13.y) - 1.2) / 384.0;
                float _e97 = slope;
                if (far_2 > _e97) {
                    slope = far_2;
                    hit = _e90;
                    reachHit = 384.0;
                }
            }
            metal::float2 _e101 = dir;
            float _e104 = slope;
            float rise = metal::dot(n_2.xz, _e101) + (n_2.y * _e104);
            float _e107 = slope;
            float _e108 = slope;
            float _e114 = sat(rise * metal::rsqrt(1.0 + (_e107 * _e108)));
            float occluded = _e114 * _e114;
            float _e119 = g.sun.y;
            metal::float4 _e122 = g.sun;
            metal::float2 _e124 = dir;
            float _e129 = sat(_e119 - (0.86 * metal::dot(_e122.xz, _e124)));
            metal::float2 _e131 = dir;
            float _e132 = reachHit;
            float _e135 = hit;
            metal::float3 _e136 = slope_albedo(p_13.xz + (_e131 * _e132), _e135, noise_tex, repeat_samp);
            metal::float3 _e137 = sunColor(g);
            metal::float3 returned = _e136 * (metal::float3(0.09) + ((_e129 * _e137) * 0.66));
            metal::float3 _e151 = bounce;
            bounce = _e151 + (occluded * (returned - metal::float3(0.144, 0.194, 0.232)));
            float _e154 = dir.y;
            float _e157 = dir.x;
            dir = metal::float2(-(_e154), _e157);
        }
        LOOP_IS_BOUNDED
    }
    metal::float3 _e162 = bounce;
    return (_e162 * 0.25) * (1.0 - metal::smoothstep(reach_4 * 0.58, reach_4, range));
}

bool architectural_surface(
    float part
) {
    return (((((part == 1.0) || (part == 3.0)) || (part == 3.5)) || (part == 8.0)) || (part == 9.0)) || (part == 85.0);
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
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float3 ambient = {};
    metal::float3 lit = {};
    bool _e9 = no_direct_sun(g);
    float visibility_2 = _e9 ? 0.0 : sunlit;
    float _e13 = sat(n_3.y);
    float day = g.sun.w;
    float _e21 = g.climate.x;
    float _e24 = sat(_e21 - 1.0);
    metal::float3 sky_1 = metal::mix(metal::float3(0.149, 0.157, 0.196), metal::float3(0.157, 0.207, 0.271), day);
    ambient = (sky_1 * (0.53 + (0.47 * _e13))) + metal::float3(0.038, 0.042, 0.043);
    if (part_1 == 0.0) {
        metal::float3 _e47 = ambient;
        ambient = _e47 + transfer;
    } else {
        float _e52 = g.optics.x;
        float _e58 = g.origin.w;
        if ((((_e52 > 0.5) && (_e58 < 0.5)) && (dist < 1550.0)) && (n_3.y < 0.9)) {
            float _e70 = bed(p_14.xz, height_tex);
            float dh = metal::max(p_14.y - _e70, 0.0);
            float blend = 1.0 - metal::smoothstep(740.0, 1550.0, dist);
            float foot_1 = (1.0 - metal::smoothstep(0.0, 5.0, dh)) * blend;
            metal::float3 _e90 = ambient;
            ambient = _e90 * (1.0 - (0.32 * foot_1));
            metal::float3 pigment = metal::mix(metal::float3(0.028, 0.152, 0.162), metal::float3(0.234, 0.188, 0.146), metal::smoothstep(-0.8, 2.0, _e70));
            metal::float3 _e106 = sunColor(g);
            float _e107 = sat(visibility_2);
            metal::float4 _e110 = g.sun;
            float _e113 = sat(metal::dot(n_3, _e110.xyz));
            metal::float3 fill = metal::mix(sky_1 * 0.66, _e106, _e107 * (0.26 + (0.74 * _e113)));
            metal::float3 _e132 = ambient;
            ambient = _e132 + ((pigment * fill) * (((0.29 * blend) * (1.0 - _e13)) / (1.0 + (dh * 0.026))));
        }
    }
    metal::float4 _e136 = g.sun;
    float _e139 = sat(metal::dot(n_3, _e136.xyz));
    float incidence = _e9 ? 0.0 : _e139;
    bool _e142 = architectural_surface(part_1);
    if (_e142) {
        float _e148 = g.climate.x;
        float _e153 = sat(1.0 - (_e148 * 0.39));
        float side_3 = (1.0 - _e13) * _e153;
        metal::float3 _e170 = ambient;
        ambient = _e170 * metal::mix(metal::float3(1.0), metal::float3(0.84, 0.94, 1.06), side_3 * (1.0 - metal::smoothstep(0.0, 0.42, (incidence * visibility_2) * jet)));
    }
    float _e177 = g.sun.y;
    float _e184 = g.climate.x;
    float _e185 = sat(_e184);
    float lowSun = (1.0 - metal::smoothstep(0.13, 0.59, _e177)) * (1.0 - _e185);
    float _e189 = twilight(g);
    float beam = incidence * visibility_2;
    metal::float3 _e191 = sunColor(g);
    metal::float3 diffuse = _e191 * (((1.38 + (0.87 * lowSun)) + (0.59 * _e189)) * beam);
    metal::float3 _e201 = late_fill(g);
    metal::float3 _e202 = ambient;
    ambient = _e202 * _e201;
    float _e211 = g.controls.w;
    float _e219 = g.power.w;
    float penumbra = ((1.0 - jet) * metal::smoothstep(0.9, 0.995, _e211)) * (1.0 - metal::smoothstep(4.0, 12.0, _e219));
    float skyVis = visibility_2 * (jet + penumbra);
    float dusk_loss = _e9 ? 0.1 : (0.51 - (0.42 * metal::smoothstep(0.0, 0.37, incidence * skyVis)));
    metal::float3 _e239 = ambient;
    ambient = _e239 * (1.0 - (_e189 * dusk_loss));
    float _e241 = sat(skyVis);
    metal::float3 _e253 = ambient;
    ambient = _e253 * (1.0 - ((0.26 * (1.0 - _e241)) * (0.46 + (0.54 * _e13))));
    metal::float3 _e255 = ambient;
    metal::float3 fill_1 = _e255 + (sky_1 * (((0.18 * _e189) * penumbra) * visibility_2));
    lit = albedo * ((metal::max(fill_1, metal::float3(0.036)) * contact) + (diffuse * jet));
    if (((_e24 > 0.0) && (_e13 > 0.58)) && (dist < 850.0)) {
        metal::float4 _e280 = g.origin;
        metal::float4 _e284 = g.eye;
        metal::float3 v_26 = metal::normalize((_e280.xyz + _e284.xyz) - p_14);
        float _e290 = sat(metal::dot(v_26, n_3));
        float sheen = 0.045 + (0.215 * metal::pow(1.0 - _e290, 4.0));
        float water_2 = (_e24 * metal::smoothstep(0.58, 0.97, _e13)) * (1.0 - metal::smoothstep(180.0, 850.0, dist));
        metal::float3 _e309 = lit;
        metal::float3 _e310 = lit;
        metal::float3 _e313 = horizon(g);
        lit = metal::mix(_e309, (0.8 * _e310) + ((_e313 * sheen) * 0.56), water_2);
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
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float3 _e9 = ground_radiance(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0, 1.0, g, height_tex);
    return _e9;
}

float water_reflection_visibility(
    metal::float3 local_1,
    constant Globals& g
) {
    metal::float4 _e3 = g.eye;
    metal::float3 ray_8 = local_1 - _e3.xyz;
    float _e10 = g.origin.y;
    float _e14 = g.eye.y;
    float elevation = metal::max(0.0, _e10 + _e14);
    float near_sea = 1.0 / (1.0 + (elevation * 0.002));
    float _e26 = g.climate.x;
    float _e27 = sat(_e26);
    float _e33 = g.climate.x;
    float _e36 = sat(_e33 - 1.0);
    float ext = 0.000024 + (near_sea * ((0.00027 * _e27) + (0.00059 * _e36)));
    float _e47 = g.atmosphere.x;
    float _e55 = g.atmosphere.x;
    float cap = (_e55 > 0.0) ? (3.912 / metal::max(_e47, 1.0)) : 0.0;
    return metal::exp(-(metal::length(ray_8)) * metal::max(ext, cap));
}

metal::float4 vehicleBox(
    uint i_9,
    device type_15 const& vehicleColors,
    constant _mslBufferSizes& _buffer_sizes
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
    if (hit.type == intersection_type::none) return metal::float2(rayBound, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
}

metal::float4 vehiclePaint(
    float index_1,
    device type_15 const& vehicleColors,
    constant _mslBufferSizes& _buffer_sizes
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
    metal::float2 q_13 = (metal::float2(static_cast<float>(packed & 255u), static_cast<float>((packed >> 8u) & 255u)) * 0.007843138) - metal::float2(1.0);
    n_5 = metal::float3(q_13, (1.0 - metal::abs(q_13.x)) - metal::abs(q_13.y));
    float _e29 = n_5.z;
    if (_e29 < 0.0) {
        metal::float2 xy = (metal::float2(1.0) - metal::abs(q_13.yx)) * metal::select(metal::float2(-1.0), metal::float2(1.0), q_13 >= metal::float2(0.0));
        float _e47 = n_5.z;
        n_5 = metal::float3(xy, _e47);
    }
    metal::float3 _e49 = n_5;
    n_5 = metal::normalize(_e49);
    metal::float3 _e51 = n_5;
    metal::float3 _e52 = n_5;
    metal::float3 _e54 = n_5;
    return CityHit {d_2, {}, (metal::dot(_e54, ray_2) > 0.0) ? -(_e52) : _e51, metal::float4(tint_2.xyz, static_cast<float>(packed >> 16u) - 2.0)};
}

Bounce air_intersection(
    uint id_1,
    metal::float3 o,
    metal::float3 r,
    metal::float3 sun_1,
    Bounce best_1,
    bool depthOnly,
    constant Globals& g,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 color_3 = {};
    float _e9 = g.flap.w;
    if ((_e9 > 0.5) && (id_1 > 0u)) {
        return best_1;
    }
    float center_4 = -(metal::dot(o, r)) / metal::max(metal::dot(r, r), 0.00001);
    float start_1 = metal::max(0.0, center_4 - 15.0);
    float span_2 = metal::min(center_4 + 15.0, best_1.d) - start_1;
    if (span_2 <= 0.035) {
        return best_1;
    }
    uint group_1 = (id_1 >= 8u) ? (id_1 - 5u) : id_1;
    metal::float4 _e39 = vehicleBox(2u * group_1, vehicleColors, _buffer_sizes);
    if (_e39.w < 0.5) {
        return best_1;
    }
    metal::float3 safe = metal::select(r, metal::float3(0.0000001), metal::abs(r) < metal::float3(0.0000001));
    metal::float3 a_13 = (_e39.xyz - o) / safe;
    metal::float4 _e57 = vehicleBox((2u * group_1) + 1u, vehicleColors, _buffer_sizes);
    metal::float3 b_6 = (_e57.xyz - o) / safe;
    metal::float3 lo = metal::min(a_13, b_6);
    metal::float3 hi_1 = metal::max(a_13, b_6);
    if (metal::max(start_1, metal::max(metal::max(lo.x, lo.y), lo.z)) > metal::min(start_1 + span_2, metal::min(metal::min(hi_1.x, hi_1.y), hi_1.z))) {
        return best_1;
    }
    metal::float2 _e87 = airHit((o + (r * start_1)) + metal::float3(static_cast<float>(group_1) * 64.0, 0.0, 0.0), r, span_2, 0.035, nativeVehicle);
    if (_e87.y < 0.0) {
        return best_1;
    }
    float d_9 = start_1 + _e87.x;
    if (depthOnly) {
        return Bounce {d_9, {}, metal::float3(0.0), 1.0};
    }
    metal::float4 _e98 = vehiclePaint(_e87.y, vehicleColors, _buffer_sizes);
    CityHit _e99 = surface_hit(d_9, r, _e98);
    metal::float3 n_29 = _e99.face;
    metal::float3 paint_1 = _e98.xyz;
    float _e104 = sat(-(metal::dot(r, n_29)));
    float edge_2 = metal::pow(1.0 - _e104, 4.0);
    float _e111 = sat(metal::dot(metal::reflect(r, n_29), sun_1));
    float gloss = metal::pow(_e111, 76.0);
    metal::float3 _e118 = sunColor(g);
    float _e120 = sat(metal::dot(n_29, sun_1));
    metal::float3 _e124 = horizon(g);
    metal::float3 _e131 = sunColor(g);
    color_3 = ((paint_1 * (metal::float3(0.19, 0.245, 0.31) + (_e118 * _e120))) + (_e124 * (0.046 + (0.27 * edge_2)))) + (_e131 * gloss);
    float _e142 = sat(-(_e99.face.y));
    metal::float3 _e149 = color_3;
    color_3 = _e149 + (((paint_1 * metal::float3(0.047, 0.098, 0.135)) * _e142) + metal::float3(0.009, 0.023, 0.032));
    if (id_1 == 0u) {
        metal::float3 p_68 = o + (r * d_9);
        float radial = metal::max(metal::abs(metal::abs(p_68.x) - 0.925), metal::abs(p_68.y) * 2.78);
        if (((p_68.z > 6.29) && (p_68.z < 6.81)) && (radial < 0.66)) {
            float _e182 = g.power.z;
            metal::float3 _e186 = color_3;
            color_3 = _e186 + (metal::float3(1.0, 0.237, 0.046) * (2.15 * _e182));
        }
    }
    metal::float3 _e188 = color_3;
    return Bounce {d_9, {}, _e188, 1.0};
}

Bounce flying(
    metal::float3 p_16,
    metal::float3 r_1,
    Bounce hit_1,
    constant Globals& g,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    constant _mslBufferSizes& _buffer_sizes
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
    metal::float3 near = diff + (r_1 * metal::clamp(-(metal::dot(diff, r_1)), 0.0, _e13));
    if (metal::dot(near, near) >= 128.0) {
        Bounce _e20 = best_2;
        return _e20;
    }
    metal::float4 _e24 = g.body[0];
    metal::float4 _e29 = g.body[1];
    metal::float4 _e34 = g.body[2];
    metal::float3x3 inv_2 = metal::transpose(metal::float3x3(_e24.xyz, _e29.xyz, _e34.xyz));
    bool loop_init_3 = true;
    while(true) {
        if (!loop_init_3) {
            uint _e104 = id_2;
            id_2 = _e104 + 1u;
        }
        loop_init_3 = false;
        uint _e40 = id_2;
        if (_e40 < 3u) {
        } else {
            break;
        }
        {
            a_6 = inv_2 * diff;
            b_1 = inv_2 * r_1;
            metal::float4 _e49 = g.sun;
            l = inv_2 * _e49.xyz;
            uint _e53 = id_2;
            uint _e56 = id_2;
            if ((_e53 == 1u) || (_e56 == 2u)) {
                uint _e62 = id_2;
                float _e66 = g.tail[_e62 - 1u];
                float angle_1 = -(_e66);
                float _e69 = a_6.x;
                metal::float3 _e70 = a_6;
                metal::float4 _e74 = g.tail;
                metal::float2 _e77 = rotate(_e70.yz - _e74.zw, angle_1);
                metal::float4 _e80 = g.tail;
                a_6 = metal::float3(_e69, _e77 + _e80.zw);
                float _e85 = b_1.x;
                metal::float3 _e86 = b_1;
                metal::float2 _e88 = rotate(_e86.yz, angle_1);
                b_1 = metal::float3(_e85, _e88);
                float _e91 = l.x;
                metal::float3 _e92 = l;
                metal::float2 _e94 = rotate(_e92.yz, angle_1);
                l = metal::float3(_e91, _e94);
            }
            uint _e96 = id_2;
            metal::float3 _e97 = a_6;
            metal::float3 _e98 = b_1;
            metal::float3 _e99 = l;
            Bounce _e100 = best_2;
            Bounce _e102 = air_intersection(_e96, _e97, _e98, _e99, _e100, false, g, vehicleColors, nativeVehicle, _buffer_sizes);
            best_2 = _e102;
        }
        LOOP_IS_BOUNDED
    }
    Bounce _e106 = best_2;
    return _e106;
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
    if (hit.type == intersection_type::none) return metal::float2(rayBound_1, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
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
    if (hit.type == intersection_type::none) return metal::float2(rayBound_2, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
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
    if (hit.type == intersection_type::none) return metal::float2(rayBound_3, -1.0f);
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
    return metal::float2(closest, float(index));
}

metal::float4 material(
    float index_2,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e4 = surfaceColors[static_cast<uint>(index_2)];
    return _e4;
}

CityHit city_query(
    metal::float3 p_17,
    metal::float3 ray_3,
    float limit_2,
    bool shadow,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    CityHit miss = CityHit {limit_2, {}, metal::float3(0.0), metal::float4(0.0)};
    float _e12 = g.optics.x;
    if (_e12 < 0.5) {
        return miss;
    }
    if (shadow) {
        metal::float2 _e16 = nativeAny(p_17, ray_3, limit_2, 0.58, nativeScene);
        if (_e16.y < 0.0) {
            return miss;
        }
        if (_e16.x <= (0.84 * limit_2)) {
            return CityHit {_e16.x, {}, metal::float3(0.0), metal::float4(0.0)};
        }
        metal::float2 _e31 = nativeHit(p_17, ray_3, limit_2, 0.58, nativeScene);
        return CityHit {_e31.x, {}, metal::float3(0.0), metal::float4(0.0)};
    }
    metal::float2 _e39 = reflectedHit(p_17, ray_3, limit_2, 0.11, nativeScene);
    if (_e39.y < 0.0) {
        return miss;
    }
    metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);
    if (_e44.w < 0.5) {
        return miss;
    }
    CityHit _e49 = surface_hit(_e39.x, ray_3, _e44);
    return _e49;
}

CityHit city_ray(
    metal::float3 p_18,
    metal::float3 ray_4,
    float limit_3,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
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
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 result = {};
    metal::float3 q_14 = o_1 + (ray_5 * hit_2.d);
    metal::float4 _e11 = g.sun;
    float _e14 = sat(metal::dot(hit_2.face, _e11.xyz));
    bool _e16 = sunset(g);
    float sun_4 = _e16 ? 0.0 : _e14;
    metal::float3 _e26 = sunColor(g);
    metal::float3 wall_1 = hit_2.color.xyz * (metal::float3(0.135, 0.167, 0.215) + ((0.95 * sun_4) * _e26));
    if (hit_2.color.w < 0.0) {
        return wall_1;
    }
    result = wall_1;
    if (metal::abs(hit_2.face.y) < 0.5) {
        metal::float2 uv_10 = metal::float2(metal::dot(q_14.xz, metal::float2(hit_2.face.z, -(hit_2.face.x))), q_14.y) / metal::float2(3.4, 3.65);
        metal::float2 window = metal::abs(metal::fract(uv_10) - metal::float2(0.5));
        metal::float2 band_1 = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), window);
        if ((hit_2.color.w >= 1.0) && (hit_2.color.w <= 5.0)) {
            metal::float3 finish_1 = (hit_2.color.w == 3.0) ? metal::float3(0.293, 0.124, 0.073) : metal::float3(0.35, 0.323, 0.275);
            metal::float3 _e97 = sunColor(g);
            result = metal::mix(wall_1, finish_1 * (metal::float3(0.15, 0.167, 0.215) + ((0.95 * sun_4) * _e97)), 0.64);
        }
        float filtered = metal::mix(band_1.x * band_1.y, 0.35, metal::smoothstep(0.48, 2.7, fp * (1.0 + (hit_2.d / metal::max(12.0, dist_2)))));
        metal::float3 _e124 = sky_from(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 glazing = metal::float3(0.022, 0.048, 0.072) + (_e124 * 0.19);
        metal::float3 _e128 = result;
        result = metal::mix(_e128, glazing, filtered * ((hit_2.color.w > 0.0) ? 0.91 : 0.51));
    } else {
        result = metal::mix(wall_1, metal::float3(0.21, 0.236, 0.247) * (0.29 + (0.69 * sun_4)), 0.51);
    }
    float _e154 = g.climate.x;
    float haze_3 = metal::exp(-(hit_2.d) * (0.00075 + (0.0006 * _e154)));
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
    if (hit.type == intersection_type::none) return metal::float2(rayBound_4, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
}

Bounce terrainReturn(
    metal::float3 p_19,
    metal::float3 r_2,
    float hi,
    bool water,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    float sun_2 = {};
    metal::float3 shade = {};
    metal::float3 h_4 = p_19 + (hi * r_2);
    float _e7 = bed(h_4.xz, height_tex);
    metal::float2 step = metal::float2(16.0, 0.0);
    float _e13 = bed(h_4.xz + step, height_tex);
    float _e16 = bed(h_4.xz - step, height_tex);
    float dx = _e13 - _e16;
    float _e21 = bed(h_4.xz + step.yx, height_tex);
    float _e25 = bed(h_4.xz - step.yx, height_tex);
    float dz = _e21 - _e25;
    metal::float3 n_30 = metal::normalize(metal::float3(-(dx), 32.0, -(dz)));
    float rock_1 = metal::smoothstep(0.1, 0.58, 1.0 - n_30.y);
    float _e41 = noise(h_4.xz * 0.0059, noise_tex, repeat_samp);
    float _e45 = noise(h_4.xz * 0.023, noise_tex, repeat_samp);
    float variation_1 = _e41 + (0.46 * _e45);
    float _e50 = snow_coverage(h_4.xz, _e7, noise_tex, repeat_samp);
    metal::float3 _e54 = slope_albedo(h_4.xz, metal::min(970.0, _e7), noise_tex, repeat_samp);
    metal::float3 albedo_3 = metal::mix(metal::mix(_e54, metal::float3(0.173, 0.162, 0.161), rock_1), metal::float3(0.73, 0.81, 0.87), _e50);
    metal::float4 _e67 = g.sun;
    float _e70 = sat(metal::dot(n_30, _e67.xyz));
    bool _e72 = no_direct_sun(g);
    sun_2 = _e72 ? 0.0 : _e70;
    bool _e76 = period_has(PERIOD_SUNSET_RIDGES, g);
    float _e78 = sun_2;
    if ((water && _e76) && (_e78 > 0.0)) {
        metal::float2 dim_1 = static_cast<metal::float2>(metal::uint2(ridge_mask.get_width(), ridge_mask.get_height()));
        metal::float2 uv_11 = ((metal::clamp((h_4.xz / metal::float2(49152.0)) + metal::float2(0.5), metal::float2(0.0), metal::float2(1.0)) * (dim_1 - metal::float2(1.0))) + metal::float2(0.5)) / dim_1;
        metal::float4 _e108 = ridge_mask.sample(repeat_samp, uv_11, metal::level(0.0));
        float _e114 = sun_2;
        sun_2 = _e114 * (1.0 - (0.97 * _e108.x));
    }
    metal::float3 _e120 = sunColor(g);
    float _e121 = sun_2;
    shade = (albedo_3 * (metal::float3(0.145, 0.194, 0.25) + (_e120 * _e121))) * (0.73 + (0.39 * variation_1));
    if (_e7 < 0.2) {
        metal::float3 _e137 = horizon(g);
        float _e140 = sat(-(r_2.y));
        shade = metal::mix(metal::float3(0.015, 0.079, 0.109), _e137, 0.29 * metal::pow(1.0 - _e140, 3.0));
    }
    float urban = 1.0 - metal::smoothstep(0.71, 1.22, metal::length((h_4.xz - metal::float2(2160.0, -2430.0)) / metal::float2(1730.0, 3370.0)));
    if (((_e7 > 0.2) && (_e7 < 90.0)) && (urban > 0.0)) {
        float _e174 = noise(h_4.xz * 0.013, noise_tex, repeat_samp);
        float _e178 = noise(h_4.xz * 0.09, noise_tex, repeat_samp);
        float block = _e174 + (0.38 * _e178);
        metal::float3 paving = metal::mix(metal::float3(0.071, 0.117, 0.104), metal::float3(0.262, 0.269, 0.271), metal::smoothstep(0.24, 0.66, block));
        metal::float3 _e194 = shade;
        float _e195 = sun_2;
        shade = metal::mix(_e194, paving * (0.31 + (0.61 * _e195)), urban);
    }
    float _e206 = g.climate.x;
    float haze_4 = metal::exp(-(hi) * (0.000092 + (0.00024 * _e206)));
    metal::float3 _e213 = horizon(g);
    metal::float3 _e214 = shade;
    return Bounce {hi, {}, metal::mix(_e213, _e214, haze_4), 1.0 - metal::smoothstep(8200.0, 12600.0, hi)};
}

Bounce scene_ray(
    metal::float3 p_20,
    metal::float3 r_3,
    float fp_1,
    float dist_3,
    bool water_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    Bounce hit_3 = Bounce {12600.0, {}, metal::float3(0.0), 0.0};
    float _e14 = g.optics.x;
    if (_e14 < 0.5) {
        Bounce _e17 = hit_3;
        return _e17;
    }
    float _e21 = g.canopy_origin.z;
    if (_e21 < 0.5) {
        Bounce _e24 = hit_3;
        Bounce _e25 = flying(p_20, r_3, _e24, g, vehicleColors, nativeVehicle, _buffer_sizes);
        hit_3 = _e25;
    }
    float reach_5 = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        CityHit _e43 = city_ray(p_20, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e43.d < limit_6) {
            metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
            hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
        }
    }
    float _e65 = hit_3.d;
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (_e65 > 6.0)) {
        float _e70 = hit_3.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {
            Bounce _e89 = terrainReturn(p_20, r_3, _e72.x, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            hit_3 = _e89;
        }
    }
    float _e95 = g.atmosphere.x;
    float _e102 = g.atmosphere.x;
    float extinction_1 = (_e102 > 0.0) ? (3.912 / metal::max(1.0, _e95)) : 0.000035;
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
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e9 = sky_from(p_21, metal::float3(r_4.x, metal::max(0.018, r_4.y), r_4.z), g, noise_tex, repeat_samp, twilight_map);
    float _e13 = g.optics.x;
    float _e19 = g.origin.w;
    if ((((_e13 < 0.5) || (_e19 > 0.5)) || (dist_4 >= 3900.0)) || (r_4.y <= 0.0)) {
        return _e9;
    }
    Bounce _e38 = scene_ray(p_21 + metal::float3(0.0, 0.04, 0.0), r_4, dist_4 * 0.001, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0 - metal::smoothstep(2350.0, 3900.0, dist_4)));
}

float periodShade(
    metal::float3 p_22,
    float standard,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    bool _e2 = sunset(g);
    if (_e2) {
        return 0.0;
    }
    bool _e5 = period_has(PERIOD_SUNSET_RIDGES, g);
    if (!(_e5)) {
        return standard;
    }
    metal::float2 dim_2 = static_cast<metal::float2>(metal::uint2(ridge_mask.get_width(), ridge_mask.get_height()));
    metal::float2 uv_12 = ((metal::clamp((p_22.xz / metal::float2(49152.0)) + metal::float2(0.5), metal::float2(0.0), metal::float2(1.0)) * (dim_2 - metal::float2(1.0))) + metal::float2(0.5)) / dim_2;
    metal::float4 _e33 = ridge_mask.sample(repeat_samp, uv_12, metal::level(0.0));
    return _e33.x;
}

float grove_occlusion(
    metal::float4 c_17,
    metal::float3 p_23,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    bool _e2 = no_direct_sun(g);
    bool _e3 = at_night(g);
    if (_e2 && !(_e3)) {
        return 0.0;
    }
    float _e12 = g.sun.w;
    float _e16 = periodShade(p_23, (_e12 > 0.5) ? c_17.x : c_17.y, g, repeat_samp, ridge_mask);
    float _e22 = g.sun.w;
    metal::float2 layers = metal::float2(_e16, (_e22 > 0.5) ? c_17.z : c_17.w);
    metal::float4 _e29 = g.origin;
    metal::float4 _e34 = g.eye;
    float dist_14 = metal::length((p_23 - _e29.xyz) - _e34.xyz);
    float reach_6 = metal::smoothstep(360.0, 620.0, dist_14) * (1.0 - metal::smoothstep(2880.0, 4540.0, dist_14));
    return layers.x + (((1.0 - layers.x) * layers.y) * reach_6);
}

float crown_angle(
    metal::float3 root
) {
    return 6.2831855 * metal::fract(metal::dot(root.xz, metal::float2(0.12371, 0.39453)));
}

float flight_sun(
    metal::float3 local_2,
    constant Globals& g,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler
) {
    float blocked_1 = 0.0;
    uint i_10 = 0u;
    float _e4 = g.canopy_origin.z;
    bool _e7 = no_direct_sun(g);
    if ((_e4 > 0.5) || _e7) {
        return 1.0;
    }
    metal::float4 _e12 = g.sun;
    metal::float3 sun_5 = _e12.xyz;
    float depth_3 = -(metal::dot(local_2, sun_5));
    metal::float3 radial_1 = local_2 + (depth_3 * sun_5);
    float _e28 = sq(12.0 + (depth_3 * 0.00465));
    if (((depth_3 < -12.0) || (depth_3 > 2200.0)) || (metal::dot(radial_1, radial_1) > _e28)) {
        return 1.0;
    }
    metal::float4x4 _e34 = g.light;
    metal::float4 v_27 = _e34 * metal::float4(local_2, 1.0);
    metal::float2 uv_13 = (v_27.xy * metal::float2(0.5, -0.5)) + metal::float2(0.5);
    float _e52 = g.controls.w;
    float _e59 = g.power.w;
    float _e67 = g.flap.w;
    float landing = (_e67 < 0.5) ? (metal::smoothstep(0.9, 0.995, _e52) * (1.0 - metal::smoothstep(4.0, 12.0, _e59))) : 0.0;
    float spread = landing * (1.0 - metal::smoothstep(35.0, 65.0, depth_3));
    metal::float2 texel = metal::float2(1.0) / static_cast<metal::float2>(metal::uint2(shadow_tex.get_width(), shadow_tex.get_height()));
    float baseRadius = metal::clamp((depth_3 * 0.00465) / 24.0, 0.00093, 0.135);
    metal::float2 foot_2 = texel * metal::mix(0.73, 1.42, metal::smoothstep(1.0, 9.0, depth_3));
    metal::float2 discRadius = metal::float2(metal::clamp((depth_3 * 0.00465) / 24.0, 0.0, 0.135));
    metal::float2 radius_1 = metal::mix(metal::float2(baseRadius), metal::max(foot_2, discRadius), spread);
    float z = v_27.z - metal::mix(0.000037, (texel.y < 0.001) ? 0.000008 : 0.000037, spread);
    float _e123 = g.optics.x;
    if (_e123 < 0.0) {
        if (metal::any(metal::abs(uv_13 - metal::float2(0.5)) >= metal::float2(0.499))) {
            return 1.0;
        }
        float _e137 = shadow_tex.sample_compare(shadow_sampler, uv_13, z);
        return metal::mix(_e137, 1.0, metal::smoothstep(300.0, 640.0, depth_3));
    }
    uint count_2 = ((depth_3 > 65.0) || (spread > 0.0)) ? 9u : 5u;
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
            type_18 disc_1 = type_18 {metal::float2(0.0), metal::float2(0.66, 0.22), metal::float2(-0.66, -0.22), metal::float2(-0.22, 0.66), metal::float2(0.22, -0.66), metal::float2(0.44, 0.77), metal::float2(-0.44, -0.77), metal::float2(-0.77, 0.44), metal::float2(0.77, -0.44)};
            uint _e182 = i_10;
            metal::float2 tap = uv_13 + (disc_1.inner[_e182] * radius_1);
            if (metal::all(metal::abs(tap - metal::float2(0.5)) < metal::float2(0.499))) {
                float _e196 = shadow_tex.sample_compare(shadow_sampler, tap, z);
                float _e199 = blocked_1;
                blocked_1 = _e199 + (1.0 - _e196);
            }
        }
        LOOP_IS_BOUNDED
    }
    float _e204 = blocked_1;
    return 1.0 - ((_e204 / static_cast<float>(count_2)) * (1.0 - metal::smoothstep(640.0, 2200.0, depth_3)));
}

float town_sun(
    metal::float3 p_24,
    float dist_5,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    bool _e2 = no_direct_sun(g);
    if (_e2) {
        return 1.0;
    }
    if ((dist_5 > 3250.0) || metal::any(metal::abs(p_24.xz) >= metal::float2(24576.0))) {
        return 1.0;
    }
    metal::uint2 cell_1 = static_cast<metal::uint2>((p_24.xz + metal::float2(24576.0)) / metal::float2(64.0));
    float _e30 = blocks[cell_1.x + (768u * cell_1.y)].z;
    uint limits = static_cast<uint>(_e30);
    float _e39 = g.sun.w;
    uint packed_1 = (_e39 > 0.5) ? (limits & 4095u) : (limits >> 12u);
    if (p_24.y >= (static_cast<float>(packed_1) - 8.0)) {
        return 1.0;
    }
    metal::float4 _e57 = g.sun;
    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);
    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));
}

metal::float4 leaf_space(
    metal::float3 p_25,
    constant Globals& g
) {
    metal::float4 _e3 = g.sun;
    metal::float3 sun_6 = _e3.xyz;
    metal::float3 right_1 = metal::normalize(metal::cross(sun_6, metal::float3(0.0, 1.0, 0.0)));
    metal::float3 up = metal::cross(right_1, sun_6);
    metal::float3 q_15 = metal::float3(metal::dot(right_1, p_25), metal::dot(up, p_25), metal::dot(sun_6, p_25));
    metal::float4 _e18 = g.leaf_center;
    metal::float3 delta_1 = q_15 - _e18.xyz;
    return metal::float4(delta_1.xy / metal::float2(768.0), 0.5 - (delta_1.z / 4096.0), 1.0);
}

float canopy_visibility(
    metal::float3 p_26,
    float dist_6,
    metal::float3 owner,
    constant Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> leafDepth
) {
    float _e6 = g.optics.x;
    float _e19 = g.origin.w;
    bool _e23 = no_direct_sun(g);
    if (((((_e6 < 0.0) || (dist_6 >= 620.0)) || (p_26.y > 1450.0)) || (_e19 > 0.5)) || _e23) {
        return 1.0;
    }
    metal::float4 _e26 = leaf_space(p_26, g);
    metal::float2 uv_14 = (_e26.xy * metal::float2(0.5, -0.5)) + metal::float2(0.5);
    bool tree = owner.x < 100000.0;
    float bias = tree ? metal::clamp(metal::abs(p_26.y - owner.y) * 0.64, 1.25, 9.0) : 0.35;
    float light_4 = leafDepth.sample_compare(shadow_sampler, uv_14, _e26.z - (bias / 4096.0));
    return 1.0 - (((tree ? 0.53 : 0.82) * (1.0 - light_4)) * (1.0 - metal::smoothstep(360.0, 620.0, dist_6)));
}

metal::float3 lamp_irradiance(
    metal::float3 p_27,
    metal::float3 n_6,
    bool wall,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    float pool = 0.0;
    uint j = 0u;
    if ((!(wall) && (p_27.y > 100.0)) || metal::any(metal::abs(p_27.xz) >= metal::float2(24576.0))) {
        return metal::float3(0.0);
    }
    metal::uint2 tile_1 = static_cast<metal::uint2>((p_27.xz + metal::float2(24576.0)) / metal::float2(64.0));
    metal::float4 h_5 = blocks[tile_1.x + (768u * tile_1.y)];
    uint first = static_cast<uint>(h_5.x) + (3u * static_cast<uint>(h_5.y));
    uint count_3 = static_cast<uint>(metal::rint(metal::fract(h_5.y) * 256.0));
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
                if (r2_ >= 1156.0) {
                    continue;
                }
                float _e71 = sat(metal::dot(n_6.xz, delta_2.xz) * metal::rsqrt(metal::max(0.01, r2_)));
                float pole = lamp_1.y - lamp_1.w;
                float reach_7 = 4.0 * (pole + metal::min(12.0, metal::sqrt(1156.0 - r2_)));
                float _e87 = sat((p_27.y - lamp_1.w) / reach_7);
                float fade = (1.0 - _e87) * (1.0 - metal::smoothstep(0.28, 1.0, _e87));
                float _e110 = pool;
                pool = _e110 + ((((_e71 * (1.0 - metal::smoothstep(225.0, 1156.0, r2_))) * fade) * 26.0) / ((36.0 + r2_) + (pole * pole)));
                continue;
            }
            float d2_ = metal::dot(delta_2, delta_2);
            float _e118 = sat(metal::dot(n_6, delta_2) * metal::rsqrt(metal::max(0.01, d2_)));
            float _e135 = pool;
            pool = _e135 + ((((_e118 * (1.0 - metal::smoothstep(225.0, 1156.0, d2_))) * metal::smoothstep(-12.0, 1.0, delta_2.y)) * 26.0) / (36.0 + d2_));
        }
        LOOP_IS_BOUNDED
    }
    float _e140 = pool;
    return metal::min(_e140, 0.6) * metal::float3(1.0, 0.5, 0.18);
}

metal::float3 street_lux(
    metal::float3 p_28,
    metal::float3 n_7,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e3 = lamp_irradiance(p_28, n_7, false, blocks, _buffer_sizes);
    return _e3;
}

metal::float3 street_contact(
    metal::float3 p_29,
    float dist_7,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    float visibility = 1.0;
    float paved = 0.0;
    float planted = 0.0;
    uint j_1 = 0u;
    if (((dist_7 > 2400.0) || (p_29.y > 126.0)) || metal::any(metal::abs(p_29.xz) >= metal::float2(24576.0))) {
        return metal::float3(1.0, 0.0, 0.0);
    }
    metal::uint2 tile_2 = static_cast<metal::uint2>((p_29.xz + metal::float2(24576.0)) / metal::float2(64.0));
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
            if (_e61 < 0.0) {
                continue;
            }
            metal::float4 halfSize = blocks[index_3 + 1u];
            metal::float2 u_6 = metal::float2(b_7.w, halfSize.w);
            metal::float2 q_16 = p_29.xz - b_7.xz;
            metal::float2 along = metal::float2(metal::dot(q_16, u_6), metal::dot(q_16, metal::float2(-(u_6.y), u_6.x)));
            metal::float2 gap = metal::max(metal::abs(along) - halfSize.xz, metal::float2(0.0));
            float above_1 = (p_29.y - b_7.y) - halfSize.y;
            float below = (b_7.y - halfSize.y) - p_29.y;
            float weight = (1.0 - metal::smoothstep(0.0, 1.2, above_1)) * (1.0 - metal::smoothstep(1.0, 4.0, below));
            float edge_3 = metal::max(gap.x, gap.y);
            float key = metal::fract(metal::dot(b_7.xz, metal::float2(0.1721, 0.2941)));
            float apron = ((halfSize.y > 6.0) || (metal::min(halfSize.x, halfSize.z) > 10.0)) ? (3.85 + (key * 0.78)) : (1.22 + (key * 0.94));
            float path_1 = (1.0 - metal::smoothstep(apron - 0.25, apron + 0.31, edge_3)) * weight;
            float _e144 = paved;
            paved = metal::max(_e144, path_1);
            float width_1 = 2.46 + (key * 0.97);
            float garden = (1.0 - metal::smoothstep(width_1 - 0.38, width_1, edge_3)) * weight;
            float _e156 = planted;
            planted = metal::max(_e156, garden * (0.52 + (0.48 * key)));
            float reach_8 = metal::clamp(halfSize.y * 0.49, 1.65, 4.99);
            float _e169 = visibility;
            float _e174 = sat(metal::length(gap) / reach_8);
            float _e177 = sq(1.0 - _e174);
            visibility = metal::min(_e169, 1.0 - ((0.61 * weight) * _e177));
        }
        LOOP_IS_BOUNDED
    }
    float _e185 = visibility;
    float _e186 = paved;
    float _e187 = planted;
    return metal::mix(metal::float3(_e185, _e186, _e187), metal::float3(1.0, 0.0, 0.0), metal::smoothstep(1480.0, 2400.0, dist_7));
}

metal::float3 city_reflection(
    metal::float3 p_30,
    metal::float3 n_8,
    metal::float3 ray_6,
    float fp_2,
    metal::float3 background,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e7 = g.origin;
    metal::float4 _e12 = g.eye;
    float dist_15 = metal::length((p_30 - _e7.xyz) - _e12.xyz);
    float _e19 = g.optics.x;
    float _e25 = g.origin.w;
    if (((_e19 < 0.5) || (_e25 > 0.5)) || (dist_15 >= 3200.0)) {
        return background;
    }
    metal::float3 o_3 = p_30 + (((metal::dot(n_8, ray_6) > 0.0) ? n_8 : -(n_8)) * 0.11);
    Bounce _e41 = scene_ray(o_3, ray_6, fp_2, dist_15, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(background, _e41.rgb, _e41.weight * (1.0 - metal::smoothstep(2350.0, 3200.0, dist_15)));
}

float fuselage_sun(
    metal::float3 p_31,
    metal::float3 n_9,
    float nl,
    constant Globals& g,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler
) {
    bool _e3 = no_direct_sun(g);
    if (_e3) {
        return 1.0;
    }
    float pitch_1 = 24.0 / static_cast<float>(metal::uint2(shadow_tex.get_width(), shadow_tex.get_height()).x);
    metal::float4x4 _e13 = g.light;
    metal::float4 v_28 = _e13 * metal::float4(p_31 + ((n_9 * pitch_1) * (1.14 - (0.55 * nl))), 1.0);
    metal::float2 uv_15 = metal::float2(0.5) + (v_28.xy * metal::float2(0.5, -0.5));
    float bias_1 = (0.061 + ((pitch_1 * 0.68) / metal::max(0.099, nl))) / 2249.99;
    float lit_4 = shadow_tex.sample_compare(shadow_sampler, uv_15, v_28.z - bias_1);
    return metal::smoothstep(0.08, 0.92, lit_4);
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
    if (hit.type == intersection_type::none) return metal::float2(rayBound_5, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
}

float ridge_eclipse(
    metal::float3 p_32,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    bool _e1 = no_direct_sun(g);
    float _e5 = g.optics.x;
    bool _e8 = sunset(g);
    if (_e1 || ((_e5 < 0.0) && !(_e8))) {
        return 0.0;
    }
    bool _e13 = sunset(g);
    if (!(_e13)) {
        metal::int2 cell_2 = static_cast<metal::int2>(metal::floor((p_32.xz + metal::float2(2048.0, 7168.0)) / metal::float2(64.0)));
        if (metal::all(cell_2 >= metal::int2(0)) && metal::all(cell_2 < metal::int2(128))) {
            float _e38 = g.canopy_origin.x;
            metal::float4 h_7 = blocks[(static_cast<uint>(_e38) - 16384u) + static_cast<uint>(cell_2.x + (128 * cell_2.y))];
            float _e57 = g.sun.w;
            if (p_32.y >= ((_e57 > 0.5) ? h_7.x : h_7.y)) {
                return 0.0;
            }
        }
    }
    metal::float2 dim_3 = static_cast<metal::float2>(metal::uint2(ridge_mask.get_width(), ridge_mask.get_height()));
    metal::float2 uv_16 = ((metal::clamp((p_32.xz / metal::float2(49152.0)) + metal::float2(0.5), metal::float2(0.0), metal::float2(1.0)) * (dim_3 - metal::float2(1.0))) + metal::float2(0.5)) / dim_3;
    metal::float4 _e89 = ridge_mask.sample(repeat_samp, uv_16, metal::level(0.0));
    metal::float3 occlusion = _e89.xyz;
    float _e96 = g.sun.w;
    bool _e101 = sunset(g);
    return _e101 ? occlusion.x : ((_e96 > 0.5) ? occlusion.y : occlusion.z);
}

float building_eclipse(
    metal::float3 p_33,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    float _e1 = ridge_eclipse(p_33, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    float _e7 = g.optics.x;
    if ((_e1 <= 0.0) || (_e7 < 0.5)) {
        return _e1;
    }
    float _e14 = bed(p_33.xz, height_tex);
    float rise_1 = p_33.y - metal::max(0.0, _e14);
    if (rise_1 <= 1.5) {
        return _e1;
    }
    metal::float4 _e26 = g.sun;
    metal::float2 _e30 = reliefAny(p_33 + metal::float3(0.0, 1.55, 0.0), _e26.xyz, 12741.0, 16.0, nativeRelief);
    float shadow_2 = (_e30.y >= 0.0) ? 1.0 : 0.0;
    return metal::mix(_e1, shadow_2, metal::smoothstep(1.5, 7.5, rise_1));
}

Bounce reefHit(
    metal::float3 o_2,
    metal::float3 r_5,
    float limit_4,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    float _e6 = g.optics.x;
    if (_e6 > 0.5) {
        metal::float2 _e10 = nativeHit(o_2, r_5, limit_4, 0.035, nativeScene);
        metal::float4 _e15 = material(_e10.y, surfaceColors, _buffer_sizes);
        if ((_e10.y >= 0.0) && (_e15.w < 0.0)) {
            metal::float4 _e22 = material(_e10.y, surfaceColors, _buffer_sizes);
            return Bounce {_e10.x, {}, _e22.xyz, 1.0};
        }
    }
    return Bounce {limit_4, {}, metal::float3(0.0), 0.0};
}

float crown_sun(
    metal::float3 p_34,
    float dist_8,
    constant Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> leafDepth
) {
    float _e4 = canopy_visibility(p_34, dist_8, metal::float3(1000000.0), g, shadow_sampler, leafDepth);
    return _e4;
}

float detail_sun(
    metal::float3 p_35,
    float dist_9,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {
    bool _e2 = no_direct_sun(g);
    if (_e2) {
        return 1.0;
    }
    float _e7 = g.optics.x;
    float _e16 = g.origin.w;
    if (((_e7 < 0.5) || (dist_9 > 1650.0)) || (_e16 > 0.5)) {
        return 1.0;
    }
    metal::float4 _e25 = g.pavement.inner[0];
    bool field_1 = metal::all(metal::abs(p_35.xz - _e25.xy) < metal::float2(850.0, 2580.0));
    bool inland_1 = (((p_35.x > 3500.0) && (p_35.x < 10200.0)) && (p_35.z < -500.0)) && (p_35.z > -8600.0);
    if (!(field_1) && !(inland_1)) {
        if ((p_35.y > 12.0) || (p_35.y < -9.0)) {
            return 1.0;
        }
        metal::float2 q_17 = p_35.xz;
        if (!(((((metal::all(metal::abs(q_17 - metal::float2(3770.0, 21620.0)) < metal::float2(320.0, 425.0)) || metal::all(metal::abs(q_17 - metal::float2(1685.0, 11210.0)) < metal::float2(480.0, 250.0))) || metal::all(metal::abs(q_17 - metal::float2(3050.0, 9196.0)) < metal::float2(480.0, 270.0))) || metal::all(metal::abs(q_17 - metal::float2(-2165.0, -4003.0)) < metal::float2(520.0, 300.0))) || metal::all(metal::abs(q_17 - metal::float2(2175.0, -8190.0)) < metal::float2(490.0, 490.0))))) {
            return 1.0;
        }
    }
    metal::float4 _e119 = g.sun;
    metal::float3 sun_7 = _e119.xyz;
    metal::float2 _e130 = nativeAny(p_35 + (sun_7 * 0.017), sun_7, field_1 ? 495.0 : 190.0, field_1 ? 0.58 : 0.07, nativeScene);
    return 1.0 - ((0.97 * ((_e130.y >= 0.0) ? 1.0 : 0.0)) * (1.0 - metal::smoothstep(1180.0, 1650.0, dist_9)));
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
    if (metal::all(metal::abs(raw - metal::float3(0.6, -0.8, 0.0)) < metal::float3(0.0001))) {
        metal::float3 normal_2 = f_6 * metal::rsqrt(metal::max(0.000000000000000001, metal::dot(f_6, f_6)));
        metal::float4 _e24 = g.eye;
        metal::float4 _e28 = g.origin;
        return (metal::dot(normal_2, relative ? -(p_36) : ((_e24.xyz + _e28.xyz) - p_36)) >= 0.0) ? normal_2 : -(normal_2);
    }
    return metal::normalize(raw);
}

metal::float3 park_turf(
    metal::float2 p_37,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e5 = noise(p_37 * 0.012, noise_tex, repeat_samp);
    float _e10 = noise((p_37 * 0.029) + metal::float2(_e5 * 1.7), noise_tex, repeat_samp);
    float _e13 = noise(p_37 * 0.13, noise_tex, repeat_samp);
    float _e18 = noise(p_37 * 0.69, noise_tex, repeat_samp);
    float _e24 = noise(p_37 * 2.7, noise_tex, repeat_samp);
    float lawn = ((_e13 * 0.54) + (_e18 * 0.31)) + (0.15 * _e24);
    metal::float3 leaf_1 = metal::mix(metal::float3(0.031, 0.071, 0.021), metal::float3(0.148, 0.183, 0.055), metal::smoothstep(0.23, 0.81, _e10));
    return leaf_1 * (0.66 + (0.68 * lawn));
}

metal::float3 neighbourhood(
    metal::float3 c_18,
    metal::float3 p_38,
    float fp_3,
    metal::float3 n_10,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if ((((p_38.x < 530.0) || (p_38.x > 4100.0)) || (p_38.z < -5440.0)) || (p_38.z > 6770.0)) {
        return c_18;
    }
    metal::float2 edge_4 = metal::abs((p_38.xz - metal::float2(2170.0, -2410.0)) / metal::float2(1560.0, 2660.0));
    float city = ((1.0 - metal::smoothstep(0.76, 1.08, metal::length(edge_4))) * metal::smoothstep(7.0, 17.0, p_38.y)) * (1.0 - metal::smoothstep(42.0, 78.0, p_38.y));
    float _e53 = noise(p_38.xz * 0.011, noise_tex, repeat_samp);
    float _e56 = noise((p_38.xz * 0.053) + metal::float2(_e53), noise_tex, repeat_samp);
    metal::float2 _e59 = rotate(p_38.xz, 0.73);
    float _e64 = noise(_e59 * metal::float2(0.11, 0.29), noise_tex, repeat_samp);
    metal::float3 verge = metal::mix(metal::float3(0.032, 0.071, 0.026), metal::float3(0.25, 0.227, 0.104), metal::smoothstep(0.26, 0.83, (0.67 * _e56) + (0.33 * _e64)));
    metal::float2 park = (p_38.xz - metal::float2(2390.0, -3220.0)) / metal::float2(205.0, 145.0);
    float turfBlend = 1.0 - metal::smoothstep(0.99, 1.19, metal::length(park));
    metal::float3 ground = metal::mix(c_18, verge, city * 0.61);
    if (turfBlend > 0.0) {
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
    float radius_2 = metal::max(0.012, pixel * 0.5);
    float _e14 = sat(half_width / radius_2);
    return (1.0 - metal::smoothstep(half_width - radius_2, half_width + radius_2, metal::abs(distance))) * _e14;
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
    float _e7 = noise(p_39.xz * 0.43, noise_tex, repeat_samp);
    float grain_1 = metal::mix(_e7, 0.5, metal::smoothstep(0.6, 2.0, fp_4));
    float _e16 = noise(p_39.xz * 0.017, noise_tex, repeat_samp);
    float near_1 = 1.0 - metal::smoothstep(0.4, 1.8, fp_4);
    metal::float2 st = a_7.xy;
    if (tag == 27.0) {
        bool flagstone = a_7.z > 8.0;
        bool promenade = a_7.z > 4.0;
        bool brick = a_7.z < 2.6;
        metal::float2 spacing = promenade ? (flagstone ? metal::float2(0.51, 0.88) : metal::float2(0.65, 1.1)) : (brick ? metal::float2(1.72, 2.31) : metal::float2(0.88, 1.37));
        tile = st * spacing;
        float _e53 = tile.y;
        float _e60 = tile.x;
        tile.x = _e60 + (0.5 * metal::fract(metal::floor(_e53) * 0.5));
        metal::float2 _e62 = tile;
        metal::float2 seam = metal::abs(metal::fract(_e62) - metal::float2(0.5));
        float _e72 = curb_line(metal::min(seam.x, seam.y), 0.027, fp_4);
        float grout = 0.31 * _e72;
        float _e84 = curb_line((metal::abs(st.y) - (a_7.z * 0.5)) - 0.13, 0.13, fp_4);
        if (metal::abs(a_7.z - 8.5) < 0.01) {
            float _e96 = curb_line(metal::abs(st.y) - 3.55, 0.25, fp_4);
            float _e102 = curb_line(metal::abs(st.y) - 3.05, 0.07, fp_4);
            float _e112 = curb_line(metal::fract(st.x / 11.0) - 0.5, 0.011, fp_4 / 11.0);
            metal::float3 stone_1 = metal::mix(metal::float3(0.441, 0.453, 0.435), metal::float3(0.139, 0.158, 0.173), _e96);
            return metal::mix(stone_1, metal::float3(0.58, 0.341, 0.175), _e102) * (((0.91 + (0.16 * grain_1)) + (0.09 * _e16)) - (near_1 * (grout + (0.23 * _e112))));
        }
        metal::float3 paving_1 = promenade ? (flagstone ? metal::float3(0.506, 0.437, 0.326) : metal::float3(0.425, 0.43, 0.414)) : (brick ? metal::float3(0.36, 0.235, 0.172) : metal::float3(0.446, 0.423, 0.361));
        float _e168 = curb_line((metal::abs(st.y) - (a_7.z * 0.5)) + 0.52, 0.126, fp_4);
        metal::float3 c_26 = paving_1 * (((0.87 + (0.18 * grain_1)) + (0.12 * _e16)) + (near_1 * ((0.16 * _e84) - grout)));
        return metal::mix(c_26, metal::float3(0.733, 0.528, 0.222), (_e168 * near_1) * (promenade ? 0.79 : 0.19));
    }
    float half_road = metal::max(1.0, a_7.z * 0.5) - 0.57;
    bool minor = tag == 26.0;
    bool avenue = a_7.z > 14.5;
    float lane = avenue ? (half_road * 0.5) : half_road;
    float lateral = metal::abs(st.y);
    float wheel = metal::abs(metal::fract(lateral / lane) - 0.5) * lane;
    float _e221 = curb_line(wheel - metal::min(0.764, 0.241 * lane), 0.26, fp_4);
    float slope_2 = 1.0 - (0.168 * metal::smoothstep(half_road - 0.47, half_road + 0.4, lateral));
    bool quay = avenue && (a_7.z < 19.4);
    bool narrow = a_7.z < 12.3;
    bool bus = (a_7.z > 13.2) && !(avenue);
    color_4 = minor ? metal::float3(0.173, 0.175, 0.171) : metal::float3(0.122, 0.138, 0.152);
    if (quay) {
        color_4 = metal::float3(0.132, 0.142, 0.145);
    }
    if (narrow && !(minor)) {
        color_4 = metal::float3(0.152, 0.144, 0.126);
    }
    if (minor) {
        metal::float2 cobble = metal::fract(st * metal::float2(1.87, 2.45));
        float _e276 = curb_line(metal::min(cobble.x, cobble.y), 0.057, fp_4 * 2.0);
        metal::float3 _e280 = color_4;
        color_4 = _e280 * (1.0 - ((near_1 * 0.29) * _e276));
    }
    float _e286 = curb_line((lateral - half_road) + 0.21, 0.18, fp_4);
    float _e296 = curb_line(metal::fract(st.x / 27.0) - 0.5, 0.021, fp_4 / 27.0);
    metal::float3 _e304 = color_4;
    color_4 = _e304 * (1.0 - (_e286 * (0.12 + (0.45 * _e296))));
    if (bus || quay) {
        float bike = 1.0 - metal::smoothstep(1.35, 1.6, half_road - lateral);
        metal::float3 _e313 = color_4;
        color_4 = metal::mix(_e313, quay ? metal::float3(0.085, 0.239, 0.174) : metal::float3(0.327, 0.096, 0.069), 0.66 * bike);
    }
    float repair = 1.0 - metal::smoothstep(0.91, 1.01, metal::abs(metal::fract((st.x * 0.028) + (0.009 * grain_1)) - 0.5) * 2.0);
    metal::float3 _e351 = color_4;
    color_4 = _e351 * (1.0 - (((0.115 * near_1) * repair) * metal::step(0.69, _e16)));
    float _e361 = noise((st * metal::float2(0.041, 0.76)) + metal::float2(0.26 * _e16), noise_tex, repeat_samp);
    float _e370 = noise(metal::floor(st * metal::float2(0.054, 0.34)) + metal::float2(0.047), noise_tex, repeat_samp);
    metal::float3 _e393 = color_4;
    color_4 = _e393 * (slope_2 * ((((0.73 + (0.31 * _e16)) + (0.18 * grain_1)) - (0.18 * _e221)) + (near_1 * ((0.16 * (_e361 - 0.5)) + (0.19 * (_e370 - 0.5))))));
    metal::float3 _e403 = color_4;
    color_4 = _e403 * (0.83 + (0.17 * metal::smoothstep(0.0, 1.35, half_road - lateral)));
    if (!(minor)) {
        float _e413 = curb_line(lateral - ((tag == 24.0) ? 0.187 : 0.0), 0.095, fp_4);
        center_2 = _e413;
        float _e417 = curb_line(lateral - half_road, 0.113, fp_4);
        stripe = _e417;
        if (avenue) {
            float _e421 = curb_line(lateral - lane, 0.096, fp_4);
            float _e431 = curb_line(metal::fract(st.x / 8.4) - 0.5, 0.226, fp_4 / 8.4);
            float _e433 = stripe;
            stripe = _e433 + (_e421 * _e431);
        }
        if (tag == 28.0) {
            center_2 = 0.0;
            if (avenue) {
                metal::float3 _e438 = color_4;
                color_4 = metal::mix(_e438, metal::float3(0.31, 0.145, 0.088), 0.38);
            }
            float _e454 = curb_line(metal::fract(st.y / 1.188) - 0.5, 0.245, fp_4 / 1.188);
            float _e457 = curb_line(lateral, half_road - 0.22, fp_4);
            stripe = _e454 * _e457;
        }
        if (narrow) {
            float _e468 = curb_line(metal::fract(st.x / 6.0) - 0.5, 0.23, fp_4 / 6.0);
            float _e469 = center_2;
            center_2 = _e469 * _e468;
        }
        if (quay || bus) {
            float _e476 = curb_line((lateral - half_road) + 1.5, 0.086, fp_4);
            float _e477 = stripe;
            stripe = _e477 + _e476;
        }
        float fresh = 0.72 + (0.16 * grain_1);
        metal::float3 _e483 = color_4;
        float _e488 = stripe;
        float _e490 = sat(_e488 * fresh);
        color_4 = metal::mix(_e483, metal::float3(0.94, 0.94, 0.86), _e490);
        metal::float3 _e492 = color_4;
        float _e497 = center_2;
        color_4 = metal::mix(_e492, metal::float3(0.98, 0.66, 0.14), _e497 * fresh);
    }
    metal::float3 _e500 = color_4;
    return _e500;
}

metal::float3 window_sky(
    metal::float3 p_40,
    metal::float3 dir_1,
    float exposure,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float4 _e5 = g.sun;
    float _e8 = sat(metal::dot(dir_1, _e5.xyz));
    float disc_2 = ((0.454 * metal::pow(_e8, 23.0)) + (0.81 * metal::pow(_e8, 162.0))) + (1.02 * metal::pow(_e8, 920.0));
    metal::float3 _e25 = sky_from(p_40, dir_1, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 _e26 = sunColor(g);
    float _e28 = sat(exposure);
    return metal::max(metal::float3(0.0), _e25 - ((_e26 * disc_2) * (1.0 - _e28)));
}

float water_light(
    float exposure_1
) {
    return metal::mix(0.18, 1.0, metal::smoothstep(0.045, 0.83, exposure_1));
}

metal::float3 facade_glass(
    metal::float3 p_41,
    metal::float3 n_11,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 environment = {};
    float ridge = -2.0;
    int i_11 = 0;
    metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
    bool _e18 = no_direct_sun(g);
    metal::float4 _e21 = g.sun;
    float _e24 = sat(metal::dot(n_11, _e21.xyz));
    float exposure_2 = _e18 ? 0.0 : (light * _e24);
    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);
    environment = _e28;
    float _e33 = g.optics.x;
    bool _e40 = afterglow(g);
    if (((_e33 > 0.5) && (ray_9.y > 0.025)) && !(_e40)) {
        metal::float3 _e52 = wind_coord(p_41 + (ray_9 * metal::max(1.0, (2450.0 - p_41.y) / ray_9.y)), g);
        float _e53 = mass(_e52, noise_tex, repeat_samp);
        metal::float3 _e54 = environment;
        float _e62 = g.sun.w;
        float _e73 = g.climate.x;
        environment = metal::mix(_e54, metal::float3(0.69, 0.74, 0.79) * (0.44 + (0.56 * _e62)), 0.64 * metal::smoothstep(0.43, 0.68, _e53 + (0.035 * _e73)));
    }
    float blend_1 = metal::smoothstep(-0.04, 0.06, ray_9.y);
    float _e88 = g.optics.x;
    float _e94 = g.optics.x;
    float _e100 = g.origin.w;
    if ((_e88 >= 0.0) && ((_e94 < 0.5) || (_e100 > 0.5))) {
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
                float d_10 = metal::float3(420.0, 2250.0, 6380.0)[_e116];
                float _e118 = ridge;
                float _e127 = bed(p_41.xz + (metal::normalize(ray_9.xz + metal::float2(0.00001)) * d_10), height_tex);
                ridge = metal::max(_e118, (metal::max(_e127, 0.0) - p_41.y) / d_10);
            }
            LOOP_IS_BOUNDED
        }
        float slope_3 = ray_9.y / metal::max(metal::length(ray_9.xz), 0.001);
        metal::float3 _e147 = environment;
        float _e148 = ridge;
        float _e151 = ridge;
        environment = metal::mix(metal::float3(0.073, 0.112, 0.12), _e147, metal::smoothstep(_e148 - 0.017, _e151 + 0.017, slope_3));
    } else {
        if (ray_9.y < 0.0) {
            metal::float3 _e163 = environment;
            environment = metal::mix(metal::float3(0.042, 0.097, 0.105), _e163, blend_1);
        }
    }
    metal::float3 _e165 = environment;
    metal::float3 _e166 = city_reflection(p_41, n_11, ray_9, fp_5, _e165, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    float _e169 = sat(metal::abs(metal::dot(eyeRay, n_11)));
    float fresnel = 0.055 + (0.945 * metal::pow(1.0 - _e169, 5.0));
    metal::float4 _e180 = g.sun;
    float _e183 = sat(metal::dot(ray_9, _e180.xyz));
    float gloss_1 = _e18 ? 0.0 : metal::pow(_e183, 1650.0 / (1.0 + (metal::min(fp_5, 3.0) * 2.0)));
    float _e198 = g.sun.w;
    metal::float3 back = (tint_3 * (0.28 + (0.23 * _e198))) + metal::float3(0.009, 0.016, 0.021);
    float clear_3 = 1.0 - metal::smoothstep(0.049, 0.084, tint_3.x);
    float _e226 = g.optics.x;
    float faceWeight = (_e226 > 0.5) ? (0.25 + (0.39 * clear_3)) : (0.15 + (0.18 * clear_3));
    float _e235 = twilight(g);
    metal::float3 _e250 = sunColor(g);
    metal::float4 _e257 = g.sun;
    metal::float3 glass_2 = metal::mix(back * (0.5 + (0.71 * exposure_2)), _e166 * (1.0 - (_e235 * (0.43 - (0.52 * metal::smoothstep(0.0, 0.46, exposure_2))))), metal::mix(faceWeight, 0.965, fresnel)) + (((((_e250 * gloss_1) * light) * metal::smoothstep(0.0, 0.07, metal::dot(n_11, _e257.xyz))) * (0.69 + (1.6 * fresnel))) * blend_1);
    if (framed) {
        float _e276 = g.sun.w;
        float _e279 = sq(1.0 - _e276);
        float occupied = metal::smoothstep(0.103, 0.131, tint_3.x) * _e279;
        return glass_2 + ((metal::float3(0.63, 0.34, 0.14) * occupied) * (1.0 - fresnel));
    }
    metal::float2 cells = metal::float2((metal::abs(n_11.x) > metal::abs(n_11.z)) ? p_41.z : p_41.x, p_41.y) / metal::float2(2.55, 3.35);
    metal::float2 joint = metal::abs(metal::fract(cells) - metal::float2(0.5));
    float _e313 = curb_line(joint.x, 0.009, fp_5 / 2.55);
    float _e318 = curb_line(joint.y, 0.009, fp_5 / 3.35);
    float mullion = metal::max(_e313, _e318);
    return metal::mix(glass_2, metal::float3(0.024, 0.036, 0.051), (0.67 * mullion) * (1.0 - metal::smoothstep(0.15, 0.56, fp_5)));
}

constant metal::float4 towerLut[1280]={
metal::float4(0.037393935f,0.0755735189f,0.0941795781f,0.432683945f),
metal::float4(0.0344785079f,0.0770852193f,0.0986067057f,0.197947428f),
metal::float4(0.0410735495f,0.0736655742f,0.0885920152f,0.728949249f),
metal::float4(0.0381899886f,0.0751607493f,0.0929707587f,0.496778518f),
metal::float4(0.033843521f,0.0774144754f,0.0995709449f,0.14682126f),
metal::float4(0.0431600362f,0.0725836903f,0.0854236484f,0.896943212f),
metal::float4(0.0363955833f,0.0760911852f,0.0956955925f,0.352301389f),
metal::float4(0.0400617421f,0.0741902143f,0.0901284665f,0.647483289f),
metal::float4(0.0412885174f,0.0735541061f,0.0882655829f,0.746257365f),
metal::float4(0.0387103334f,0.0748909414f,0.0921806097f,0.538673997f),
metal::float4(0.0338292792f,0.0774218589f,0.0995925739f,0.145674556f),
metal::float4(0.0339416414f,0.0773635954f,0.0994219482f,0.154721394f),
metal::float4(0.0415425114f,0.0734224021f,0.0878798887f,0.766707778f),
metal::float4(0.0403819084f,0.0740242004f,0.0896422863f,0.673261702f),
metal::float4(0.0436030328f,0.0723539889f,0.0847509503f,0.932611048f),
metal::float4(0.0426444933f,0.0728510097f,0.0862065107f,0.85543406f),
metal::float4(0.0393629447f,0.0745525509f,0.0911896005f,0.591219246f),
metal::float4(0.0411214679f,0.0736407191f,0.0885192454f,0.732807517f),
metal::float4(0.0375166833f,0.0755098686f,0.093993187f,0.44256705f),
metal::float4(0.0403077118f,0.0740626678f,0.089754954f,0.667287588f),
metal::float4(0.0359825678f,0.0763053373f,0.0963227674f,0.319047242f),
metal::float4(0.0394350961f,0.0745151341f,0.0910800397f,0.597028732f),
metal::float4(0.0336759239f,0.077501379f,0.0998254493f,0.133327037f),
metal::float4(0.0401636399f,0.0741373748f,0.0899737328f,0.655687571f),
metal::float4(0.0367100872f,0.0759281069f,0.0952180177f,0.377623618f),
metal::float4(0.0427612588f,0.0727904588f,0.0860291943f,0.864835739f),
metal::float4(0.0392947234f,0.0745879263f,0.0912931934f,0.5857265f),
metal::float4(0.036254108f,0.0761645436f,0.09591043f,0.340910435f),
metal::float4(0.0358067825f,0.0763964877f,0.0965896994f,0.30489403f),
metal::float4(0.0342253782f,0.0772164762f,0.0989910886f,0.177566618f),
metal::float4(0.0357390381f,0.0764316097f,0.0966925696f,0.2994394f),
metal::float4(0.0400589891f,0.0741916373f,0.0901326463f,0.64726162f),
metal::float4(0.0405214988f,0.073951818f,0.0894303173f,0.684500635f),
metal::float4(0.0366873443f,0.0759399012f,0.0952525437f,0.375792712f),
metal::float4(0.0413605943f,0.0735167339f,0.0881561339f,0.752060533f),
metal::float4(0.0428017043f,0.0727694929f,0.0859677792f,0.86809206f),
metal::float4(0.0422768779f,0.0730416253f,0.086764738f,0.825835466f),
metal::float4(0.0352039784f,0.076709047f,0.0975050628f,0.25635913f),
metal::float4(0.033653181f,0.0775131658f,0.0998599827f,0.131496131f),
metal::float4(0.0394888408f,0.0744872689f,0.0909984261f,0.601355791f),
metal::float4(0.0432984419f,0.0725119263f,0.0852134749f,0.908087015f),
metal::float4(0.034418311f,0.0771164373f,0.0986981168f,0.19310081f),
metal::float4(0.0321628153f,0.0782859549f,0.102123134f,0.0114986459f),
metal::float4(0.0392402746f,0.0746161565f,0.0913758799f,0.581342459f),
metal::float4(0.0427686572f,0.0727866292f,0.0860179663f,0.86543119f),
metal::float4(0.0373075381f,0.0756183192f,0.0943107754f,0.425727755f),
metal::float4(0.0381186232f,0.0751977563f,0.0930791274f,0.491032332f),
metal::float4(0.032323882f,0.0782024339f,0.101878546f,0.0244670585f),
metal::float4(0.0424170941f,0.0729689151f,0.0865518153f,0.837125063f),
metal::float4(0.0386609957f,0.0749165267f,0.0922555253f,0.534701765f),
metal::float4(0.0422568135f,0.0730520263f,0.0867952108f,0.824219942f),
metal::float4(0.0380264819f,0.0752455294f,0.0932190418f,0.48361364f),
metal::float4(0.0372204371f,0.0756634772f,0.0944430381f,0.418714583f),
metal::float4(0.0435814708f,0.0723651648f,0.0847836882f,0.930875242f),
metal::float4(0.0390615053f,0.0747088566f,0.0916473418f,0.566948652f),
metal::float4(0.03961749f,0.0744205639f,0.0908030719f,0.611714065f),
metal::float4(0.0424230732f,0.0729658157f,0.0865427405f,0.83760643f),
metal::float4(0.0371827483f,0.0756830275f,0.0945002735f,0.415679991f),
metal::float4(0.0384402052f,0.0750310048f,0.092590794f,0.516924798f),
metal::float4(0.0421333537f,0.0731160417f,0.0869826823f,0.814279795f),
metal::float4(0.0382412933f,0.0751341507f,0.0928928554f,0.50090915f),
metal::float4(0.0430718288f,0.0726294219f,0.0855575874f,0.889841259f),
metal::float4(0.0358041078f,0.0763978735f,0.09659376f,0.304678649f),
metal::float4(0.0434563607f,0.072430037f,0.0849736705f,0.920801938f),
metal::float4(0.0360741578f,0.0762578472f,0.0961836874f,0.326421559f),
metal::float4(0.0364120267f,0.0760826543f,0.0956706256f,0.353625387f),
metal::float4(0.0367679186f,0.0758981183f,0.0951301977f,0.382280052f),
metal::float4(0.0366594903f,0.0759543404f,0.0952948481f,0.373549968f),
metal::float4(0.0426426046f,0.0728519857f,0.0862093791f,0.855282009f),
metal::float4(0.0387123004f,0.0748899207f,0.092177622f,0.538832366f),
metal::float4(0.0368672982f,0.0758465901f,0.0949792862f,0.390281588f),
metal::float4(0.0348765738f,0.0768788159f,0.0980022401f,0.229997873f),
metal::float4(0.035041023f,0.076793544f,0.097752519f,0.243238643f),
metal::float4(0.0355793089f,0.0765144378f,0.0969351232f,0.286578655f),
metal::float4(0.0386934131f,0.0748997182f,0.0922062993f,0.537311912f),
metal::float4(0.0329829454f,0.0778606981f,0.100877747f,0.0775318146f),
metal::float4(0.0333525278f,0.0776690617f,0.100316532f,0.107288823f),
metal::float4(0.0392433442f,0.0746145695f,0.0913712159f,0.58158958f),
metal::float4(0.0358782299f,0.0763594359f,0.096481204f,0.310646504f),
metal::float4(0.0407534614f,0.0738315433f,0.0890780762f,0.703177094f),
metal::float4(0.0366488695f,0.0759598464f,0.0953109711f,0.37269479f),
metal::float4(0.0343799144f,0.0771363452f,0.0987564251f,0.190009207f),
metal::float4(0.0440757722f,0.0721088648f,0.0840330869f,0.97067374f),
metal::float4(0.0354072228f,0.0766036659f,0.0971964374f,0.272723287f),
metal::float4(0.0351194739f,0.0767528713f,0.0976333916f,0.249555022f),
metal::float4(0.0355054215f,0.0765527487f,0.0970473215f,0.280629724f),
metal::float4(0.0414085127f,0.0734918863f,0.0880833715f,0.755918801f),
metal::float4(0.0339506865f,0.0773589015f,0.0994082093f,0.155449972f),
metal::float4(0.0380652733f,0.0752254128f,0.0931601375f,0.486737043f),
metal::float4(0.0337979645f,0.0774380937f,0.099640131f,0.143153146f),
metal::float4(0.0430996865f,0.0726149827f,0.0855152905f,0.892084002f),
metal::float4(0.0391889736f,0.0746427551f,0.0914537832f,0.577211797f),
metal::float4(0.0415429845f,0.0734221637f,0.0878791735f,0.766745865f),
metal::float4(0.0372183919f,0.0756645426f,0.094446145f,0.418549925f),
metal::float4(0.0368197709f,0.0758712292f,0.0950514525f,0.386455089f),
metal::float4(0.032602977f,0.0780577213f,0.101454735f,0.0469385348f),
metal::float4(0.0323920213f,0.0781671032f,0.101775073f,0.0299534723f),
metal::float4(0.0347123593f,0.0769639686f,0.0982516035f,0.216775998f),
metal::float4(0.0370112136f,0.0757719651f,0.0947607458f,0.401868999f),
metal::float4(0.0390563086f,0.0747115463f,0.091655232f,0.566530526f),
metal::float4(0.0348980539f,0.0768676773f,0.0979696214f,0.231727391f),
metal::float4(0.0337933227f,0.0774405003f,0.0996471792f,0.14277941f),
metal::float4(0.0321654081f,0.0782846063f,0.102119192f,0.011707712f),
metal::float4(0.0414437652f,0.07347361f,0.0880298391f,0.758756936f),
metal::float4(0.0341104977f,0.0772760436f,0.0991655365f,0.168317005f),
metal::float4(0.0375281721f,0.0755039155f,0.0939757377f,0.443492085f),
metal::float4(0.0359878391f,0.0763026029f,0.0963147581f,0.319471687f),
metal::float4(0.0338875055f,0.0773916692f,0.0995041579f,0.15036279f),
metal::float4(0.0361196361f,0.0762342662f,0.0961146206f,0.33008337f),
metal::float4(0.0443361364f,0.0719738603f,0.0836377144f,0.991637349f),
metal::float4(0.042024374f,0.0731725469f,0.0871481672f,0.805505335f),
metal::float4(0.0430959053f,0.0726169422f,0.0855210274f,0.89177984f),
metal::float4(0.0434252024f,0.0724461973f,0.0850209892f,0.918293178f),
metal::float4(0.0437629148f,0.0722710863f,0.0845081657f,0.9454844f),
metal::float4(0.0416527502f,0.0733652413f,0.0877124891f,0.775583625f),
metal::float4(0.0395007208f,0.0744811147f,0.0909803882f,0.602312326f),
metal::float4(0.0367021412f,0.0759322271f,0.0952300802f,0.376983821f),
metal::float4(0.0369905196f,0.0757826939f,0.0947921723f,0.400202781f),
metal::float4(0.0360644013f,0.0762629062f,0.0961984992f,0.32563597f),
metal::float4(0.042407494f,0.0729738921f,0.0865663961f,0.83635205f),
metal::float4(0.0322939828f,0.0782179385f,0.10192395f,0.0220596455f),
metal::float4(0.0357123651f,0.0764454454f,0.0967330784f,0.297291726f),
metal::float4(0.0396245718f,0.0744168907f,0.0907923132f,0.612284243f),
metal::float4(0.0397292227f,0.0743626282f,0.0906334072f,0.620710194f),
metal::float4(0.0336310714f,0.0775246322f,0.099893555f,0.129715919f),
metal::float4(0.0347181819f,0.0769609436f,0.0982427597f,0.217244819f),
metal::float4(0.0430835523f,0.0726233497f,0.085539788f,0.890785217f),
metal::float4(0.034120176f,0.0772710219f,0.0991508439f,0.169096276f),
metal::float4(0.0353969149f,0.076609008f,0.0972120911f,0.271893322f),
metal::float4(0.0337803364f,0.0774472356f,0.0996668935f,0.141734064f),
metal::float4(0.0351053886f,0.0767601728f,0.0976547748f,0.248420924f),
metal::float4(0.0407528318f,0.0738318712f,0.0890790373f,0.703126431f),
metal::float4(0.0400298759f,0.0742067322f,0.0901768506f,0.644917488f),
metal::float4(0.0382276811f,0.0751412064f,0.0929135233f,0.499813139f),
metal::float4(0.041347608f,0.0735234618f,0.0881758481f,0.751015186f),
metal::float4(0.0407112092f,0.073853448f,0.0891422406f,0.69977504f),
metal::float4(0.0375931635f,0.0754702166f,0.0938770473f,0.448725045f),
metal::float4(0.0437693708f,0.072267741f,0.0844983608f,0.946003914f),
metal::float4(0.033514224f,0.0775852203f,0.100070991f,0.12030793f),
metal::float4(0.0396650136f,0.0743959248f,0.0907309055f,0.615540504f),
metal::float4(0.0434609242f,0.0724276751f,0.0849667415f,0.9211694f),
metal::float4(0.0382862203f,0.0751108527f,0.092824623f,0.504526615f),
metal::float4(0.0323049985f,0.0782122239f,0.101907223f,0.0229466017f),
metal::float4(0.0320823193f,0.0783276856f,0.102245368f,0.00501759117f),
metal::float4(0.0352331735f,0.0766939148f,0.0974607319f,0.25870955f),
metal::float4(0.0390056372f,0.074737817f,0.0917321742f,0.562450588f),
metal::float4(0.0438029692f,0.0722503141f,0.0844473392f,0.94870919f),
metal::float4(0.0335863791f,0.0775478035f,0.0999614224f,0.126117408f),
metal::float4(0.037174955f,0.0756870657f,0.094512105f,0.415052772f),
metal::float4(0.0358248055f,0.0763871446f,0.0965623334f,0.306344897f),
metal::float4(0.0428638682f,0.0727372617f,0.0858733878f,0.873097062f),
metal::float4(0.0364028215f,0.0760874301f,0.0956846029f,0.352884203f),
metal::float4(0.0385213308f,0.0749889463f,0.0924676061f,0.523456573f),
metal::float4(0.0410240591f,0.073691234f,0.0886671692f,0.72496438f),
metal::float4(0.0427432433f,0.0727998018f,0.0860565603f,0.863384902f),
metal::float4(0.0343934484f,0.0771293268f,0.0987358689f,0.191098928f),
metal::float4(0.0426887125f,0.0728280768f,0.0861393586f,0.858994544f),
metal::float4(0.0416016057f,0.0733917654f,0.0877901539f,0.7714656f),
metal::float4(0.0432095267f,0.0725580305f,0.0853484944f,0.90092808f),
metal::float4(0.0367372334f,0.0759140328f,0.0951767936f,0.37980935f),
metal::float4(0.0349325165f,0.0768498108f,0.0979172885f,0.234502241f),
metal::float4(0.0376126803f,0.0754600987f,0.0938474089f,0.450296193f),
metal::float4(0.0378120691f,0.075356707f,0.0935446396f,0.46634993f),
metal::float4(0.0335861444f,0.0775479302f,0.09996178f,0.126098484f),
metal::float4(0.0324180685f,0.0781535953f,0.101735525f,0.0320504382f),
metal::float4(0.0411618352f,0.0736197904f,0.0884579569f,0.73605752f),
metal::float4(0.0399747975f,0.0742352977f,0.0902604908f,0.640482724f),
metal::float4(0.0366269164f,0.0759712309f,0.0953443125f,0.370927185f),
metal::float4(0.0424543098f,0.0729496181f,0.0864953101f,0.840121567f),
metal::float4(0.0433270037f,0.0724971145f,0.0851701051f,0.910386741f),
metal::float4(0.0338720046f,0.0773997009f,0.0995276943f,0.149114698f),
metal::float4(0.0415365323f,0.0734255016f,0.087888971f,0.766226351f),
metal::float4(0.0429556891f,0.072689645f,0.0857339501f,0.880490243f),
metal::float4(0.041409377f,0.0734914392f,0.0880820528f,0.755988419f),
metal::float4(0.0366618522f,0.0759531185f,0.0952912569f,0.373740137f),
metal::float4(0.0430418476f,0.0726449713f,0.0856031179f,0.887427509f),
metal::float4(0.0372139812f,0.0756668299f,0.0944528431f,0.418195069f),
metal::float4(0.0384783708f,0.0750112161f,0.0925328434f,0.519997478f),
metal::float4(0.0331051424f,0.0777973384f,0.10069219f,0.0873705372f),
metal::float4(0.0321472324f,0.0782940313f,0.102146789f,0.0102442484f),
metal::float4(0.0430561714f,0.0726375431f,0.0855813697f,0.888580561f),
metal::float4(0.0380205028f,0.0752486289f,0.0932281241f,0.483132213f),
metal::float4(0.0347350985f,0.0769521743f,0.0982170701f,0.218606904f),
metal::float4(0.0349928699f,0.0768185183f,0.0978256389f,0.239361465f),
metal::float4(0.0358150452f,0.0763922036f,0.0965771526f,0.305559307f),
metal::float4(0.0327886716f,0.07796143f,0.101172753f,0.0618899241f),
metal::float4(0.0365612917f,0.0760052577f,0.095443964f,0.365643531f),
metal::float4(0.0408253819f,0.0737942532f,0.0889688656f,0.708967686f),
metal::float4(0.043480359f,0.0724175945f,0.0849372298f,0.922734261f),
metal::float4(0.0397303998f,0.0743620172f,0.0906316116f,0.620805264f),
metal::float4(0.044151701f,0.0720694959f,0.0839177892f,0.976787329f),
metal::float4(0.0327614471f,0.0779755488f,0.101214096f,0.0596978813f),
metal::float4(0.0406566001f,0.0738817677f,0.0892251581f,0.695378363f),
metal::float4(0.0406767428f,0.073871322f,0.0891945735f,0.697000206f),
metal::float4(0.034576077f,0.0770346299f,0.0984585509f,0.205803171f),
metal::float4(0.0378867388f,0.0753179938f,0.0934312493f,0.472362161f),
metal::float4(0.0339641459f,0.0773519278f,0.0993877798f,0.15653339f),
metal::float4(0.0360299349f,0.0762807801f,0.0962508395f,0.322861135f),
metal::float4(0.0407969728f,0.073808983f,0.0890120044f,0.706680536f),
metal::float4(0.0332850143f,0.077704072f,0.100419044f,0.101853102f),
metal::float4(0.039844729f,0.0743027329f,0.0904579982f,0.630010486f),
metal::float4(0.0425528251f,0.0728985369f,0.0863457099f,0.848053455f),
metal::float4(0.0422893092f,0.0730351806f,0.0867458656f,0.826836407f),
metal::float4(0.0431236848f,0.0726025403f,0.0854788497f,0.894016266f),
metal::float4(0.0383894555f,0.0750573203f,0.0926678628f,0.512838542f),
metal::float4(0.0373379141f,0.0756025687f,0.0942646489f,0.428173274f),
metal::float4(0.0438790545f,0.0722108632f,0.084331803f,0.954835355f),
metal::float4(0.032967288f,0.0778688192f,0.100901522f,0.0762711167f),
metal::float4(0.0373537242f,0.0755943656f,0.0942406356f,0.429446578f),
metal::float4(0.0407397673f,0.0738386437f,0.0890988708f,0.702074766f),
metal::float4(0.039125789f,0.0746755227f,0.0915497243f,0.5721246f),
metal::float4(0.0355586112f,0.0765251666f,0.0969665498f,0.284912437f),
metal::float4(0.0366716087f,0.0759480596f,0.0952764452f,0.374525696f),
metal::float4(0.041815076f,0.0732810721f,0.0874659941f,0.788653433f),
metal::float4(0.0335610434f,0.0775609463f,0.0999998972f,0.124077424f),
metal::float4(0.0336849727f,0.0774966851f,0.0998117104f,0.134055614f),
metal::float4(0.0405714624f,0.0739259124f,0.0893544406f,0.688523591f),
metal::float4(0.0361755788f,0.0762052611f,0.096029669f,0.334587753f),
metal::float4(0.0433197655f,0.0725008696f,0.0851810947f,0.909803927f),
metal::float4(0.0327265114f,0.0779936612f,0.101267152f,0.0568849407f),
metal::float4(0.0394557938f,0.0745044053f,0.0910486132f,0.598694921f),
metal::float4(0.0423607528f,0.0729981288f,0.0866373777f,0.832588851f),
metal::float4(0.0350481048f,0.0767898709f,0.0977417603f,0.243808851f),
metal::float4(0.0334954187f,0.0775949731f,0.100099549f,0.118793771f),
metal::float4(0.0356255732f,0.0764904469f,0.0968648642f,0.290303767f),
metal::float4(0.0393316299f,0.0745687857f,0.0912371576f,0.588697851f),
metal::float4(0.0389582701f,0.0747623816f,0.0918041095f,0.558636665f),
metal::float4(0.0390257798f,0.0747273788f,0.0917015895f,0.56407243f),
metal::float4(0.0394981243f,0.0744824558f,0.0909843296f,0.602103293f),
metal::float4(0.0433794856f,0.0724698976f,0.0850904062f,0.914612472f),
metal::float4(0.0330350325f,0.0778336897f,0.100798652f,0.0817257464f),
metal::float4(0.035641782f,0.0764820427f,0.096840255f,0.29160887f),
metal::float4(0.0435964987f,0.0723573714f,0.0847608671f,0.932085216f),
metal::float4(0.0437414348f,0.0722822249f,0.0845407844f,0.943754852f),
metal::float4(0.0340927169f,0.07728526f,0.0991925374f,0.166885331f),
metal::float4(0.0403695554f,0.0740306005f,0.0896610394f,0.672267079f),
metal::float4(0.0383971669f,0.0750533268f,0.0926561505f,0.513459444f),
metal::float4(0.0417145938f,0.073333174f,0.0876185745f,0.780563176f),
metal::float4(0.0394363552f,0.0745144859f,0.0910781249f,0.59713006f),
metal::float4(0.0368691869f,0.0758456141f,0.0949764177f,0.390433639f),
metal::float4(0.0325360969f,0.0780923963f,0.101556301f,0.041553501f),
metal::float4(0.034244027f,0.0772068053f,0.0989627689f,0.179068163f),
metal::float4(0.0393544473f,0.0745569542f,0.0912025049f,0.590535045f),
metal::float4(0.0412247851f,0.0735871494f,0.088362366f,0.741125822f),
metal::float4(0.0344227999f,0.0771141052f,0.098691307f,0.193461955f),
metal::float4(0.037893977f,0.0753142387f,0.0934202522f,0.472944975f),
metal::float4(0.0384882055f,0.0750061199f,0.0925179124f,0.520789385f),
metal::float4(0.040601287f,0.073910445f,0.0893091559f,0.690924704f),
metal::float4(0.0369185209f,0.0758200288f,0.0949015021f,0.394405901f),
metal::float4(0.0377394408f,0.0753943697f,0.0936549231f,0.460502356f),
metal::float4(0.0414216518f,0.0734850764f,0.0880634189f,0.756976724f),
metal::float4(0.0349883847f,0.0768208429f,0.0978324562f,0.23900032f),
metal::float4(0.0390525311f,0.0747135058f,0.091660969f,0.566226363f),
metal::float4(0.0410442799f,0.0736807436f,0.0886364579f,0.726592541f),
metal::float4(0.037369702f,0.0755860806f,0.0942163765f,0.430732757f),
metal::float4(0.0330168568f,0.0778431147f,0.100826249f,0.080262281f),
metal::float4(0.0428780615f,0.0727299005f,0.0858518332f,0.874239862f),
metal::float4(0.0409001485f,0.0737554803f,0.0888553262f,0.714987695f),
metal::float4(0.0365199707f,0.0760266855f,0.0955067128f,0.362316489f),
metal::float4(0.040120855f,0.0741595626f,0.0900387019f,0.652242601f),
metal::float4(0.0386634246f,0.0749152675f,0.0922518373f,0.534897268f),
metal::float4(0.0324104838f,0.0781575292f,0.101747036f,0.0314400382f),
metal::float4(0.0363581292f,0.0761106014f,0.0957524702f,0.349285662f),
metal::float4(0.0346933044f,0.076973848f,0.0982805341f,0.215241745f),
metal::float4(0.0338919722f,0.077389352f,0.0994973779f,0.150722429f),
metal::float4(0.0394568145f,0.0745038763f,0.091047056f,0.598777413f),
metal::float4(0.0410251617f,0.0736906603f,0.0886654854f,0.725053489f),
metal::float4(0.0382259563f,0.0751421005f,0.0929161385f,0.499674559f),
metal::float4(0.0357791781f,0.0764108002f,0.0966316164f,0.302671373f),
metal::float4(0.0361235216f,0.0762322545f,0.0961087272f,0.330396205f),
metal::float4(0.0346318781f,0.0770056993f,0.0983738154f,0.210296139f),
metal::float4(0.0349389017f,0.0768464953f,0.0979075879f,0.235016361f),
metal::float4(0.0343485661f,0.0771525949f,0.0988040268f,0.187485114f),
metal::float4(0.0369096175f,0.0758246481f,0.0949150175f,0.393689036f),
metal::float4(0.0388659388f,0.074810259f,0.0919443145f,0.551202655f),
metal::float4(0.0336755067f,0.077501595f,0.0998260751f,0.133293733f),
metal::float4(0.033529833f,0.077577129f,0.10004729f,0.121564716f),
metal::float4(0.0341630578f,0.0772487894f,0.0990857258f,0.172549024f),
metal::float4(0.0390955135f,0.0746912211f,0.0915956944f,0.569687188f),
metal::float4(0.0386389233f,0.0749279708f,0.092289038f,0.532924533f),
metal::float4(0.0399371199f,0.0742548332f,0.0903177038f,0.637449265f),
metal::float4(0.0397033021f,0.074376069f,0.0906727612f,0.618623435f),
metal::float4(0.03349429f,0.0775955543f,0.100101262f,0.118702888f),
metal::float4(0.0384169854f,0.075043045f,0.0926260576f,0.51505518f),
metal::float4(0.0373446196f,0.0755990893f,0.0942544639f,0.428713173f),
metal::float4(0.0438699275f,0.0722156018f,0.0843456686f,0.954100192f),
metal::float4(0.0358854644f,0.0763556883f,0.0964702219f,0.311228991f),
metal::float4(0.035932593f,0.0763312504f,0.0963986591f,0.315023392f),
metal::float4(0.0358262584f,0.0763863921f,0.096560128f,0.306461871f),
metal::float4(0.0346818194f,0.0769798011f,0.0982979834f,0.214316994f),
metal::float4(0.0396625847f,0.074397184f,0.0907345936f,0.615344942f),
metal::float4(0.0413229242f,0.0735362694f,0.0882133394f,0.749027431f),
metal::float4(0.0414215177f,0.0734851435f,0.08806362f,0.756965935f),
metal::float4(0.0437276512f,0.07228937f,0.084561713f,0.942645073f),
metal::float4(0.0404126942f,0.0740082338f,0.0895955414f,0.675740242f),
metal::float4(0.03464159f,0.0770006627f,0.0983590633f,0.211078107f),
metal::float4(0.0386258587f,0.0749347433f,0.0923088789f,0.53187263f),
metal::float4(0.0360006727f,0.0762959495f,0.0962952748f,0.320504993f),
metal::float4(0.0352002755f,0.0767109692f,0.097510688f,0.256060988f),
metal::float4(0.0359024219f,0.0763468966f,0.0964444727f,0.312594354f),
metal::float4(0.0345353521f,0.0770557448f,0.0985203907f,0.202524394f),
metal::float4(0.0366581008f,0.0759550631f,0.0952969566f,0.37343809f),
metal::float4(0.0394936427f,0.0744847804f,0.0909911394f,0.601742446f),
metal::float4(0.0370930508f,0.075729534f,0.0946364701f,0.408458352f),
metal::float4(0.041902218f,0.0732358918f,0.0873336643f,0.795669615f),
metal::float4(0.0422834344f,0.0730382204f,0.086754784f,0.826363385f),
metal::float4(0.0429572314f,0.0726888478f,0.0857316107f,0.8806144f),
metal::float4(0.0373806544f,0.0755804032f,0.0941997468f,0.431614637f),
metal::float4(0.0385012366f,0.0749993622f,0.0924981236f,0.521838605f),
metal::float4(0.0409040377f,0.0737534612f,0.0888494179f,0.715301156f),
metal::float4(0.0402767807f,0.0740787089f,0.0898019224f,0.664797068f),
metal::float4(0.0386931971f,0.0748998225f,0.0922066271f,0.537294507f),
metal::float4(0.0340046175f,0.0773309395f,0.09932632f,0.159792066f),
metal::float4(0.0415388942f,0.0734242797f,0.0878853798f,0.76641655f),
metal::float4(0.0348703787f,0.0768820271f,0.0980116427f,0.229499072f),
metal::float4(0.0403728634f,0.0740288869f,0.0896560252f,0.672533154f),
metal::float4(0.0344387293f,0.07710585f,0.0986671075f,0.194744855f),
metal::float4(0.0426556803f,0.0728452057f,0.0861895233f,0.856334865f),
metal::float4(0.0432706662f,0.0725263283f,0.0852556527f,0.905850589f),
metal::float4(0.0364713147f,0.0760519132f,0.0955805928f,0.358398795f),
metal::float4(0.0367931798f,0.0758850202f,0.0950918421f,0.384313732f),
metal::float4(0.036058791f,0.0762658119f,0.0962070152f,0.325184554f),
metal::float4(0.0370337479f,0.0757602826f,0.0947265252f,0.403683424f),
metal::float4(0.0378380865f,0.0753432214f,0.0935051292f,0.468444824f),
metal::float4(0.0341117904f,0.077275373f,0.099163577f,0.16842109f),
metal::float4(0.0416189544f,0.0733827651f,0.0877638087f,0.772862494f),
metal::float4(0.0406139269f,0.0739038959f,0.0892899632f,0.691942453f),
metal::float4(0.0351672471f,0.0767280981f,0.0975608453f,0.253401607f),
metal::float4(0.0326252244f,0.0780461803f,0.101420954f,0.0487298556f),
metal::float4(0.0386360139f,0.0749294758f,0.0922934562f,0.532690287f),
metal::float4(0.0363793746f,0.0760995895f,0.0957202092f,0.350996286f),
metal::float4(0.0385528989f,0.0749725774f,0.092419669f,0.525998294f),
metal::float4(0.0412504561f,0.0735738426f,0.0883233845f,0.743192792f),
metal::float4(0.0416007638f,0.0733921975f,0.0877914354f,0.771397829f),
metal::float4(0.0345573425f,0.0770443454f,0.0984869972f,0.204294711f),
metal::float4(0.0388104767f,0.0748390108f,0.0920285285f,0.546737313f),
metal::float4(0.0394839272f,0.074489817f,0.0910058841f,0.600960493f),
metal::float4(0.035891477f,0.0763525739f,0.0964610875f,0.311713129f),
metal::float4(0.0336056538f,0.0775378123f,0.0999321565f,0.127669334f),
metal::float4(0.0398298986f,0.0743104294f,0.0904805213f,0.628816366f),
metal::float4(0.0432452261f,0.0725395158f,0.0852942765f,0.903802514f),
metal::float4(0.037974f,0.0752727464f,0.0932987407f,0.479387939f),
metal::float4(0.0440300405f,0.0721325725f,0.0841025263f,0.96699214f),
metal::float4(0.036110457f,0.0762390271f,0.0961285681f,0.329344273f),
metal::float4(0.0428153537f,0.0727624148f,0.0859470516f,0.869191051f),
metal::float4(0.041744221f,0.0733178183f,0.0875735879f,0.782948375f),
metal::float4(0.0327527076f,0.0779800788f,0.101227365f,0.0589942038f),
metal::float4(0.0336179771f,0.0775314197f,0.0999134406f,0.128661588f),
metal::float4(0.0333079472f,0.0776921809f,0.100384228f,0.103699304f),
metal::float4(0.0382293127f,0.075140357f,0.0929110423f,0.499944508f),
metal::float4(0.0407171547f,0.0738503635f,0.089133203f,0.700254083f),
metal::float4(0.0414783061f,0.0734556913f,0.0879773796f,0.761538386f),
metal::float4(0.0361947045f,0.0761953443f,0.0960006267f,0.336127698f),
metal::float4(0.0370278321f,0.0757633522f,0.0947355106f,0.403207093f),
metal::float4(0.0416989625f,0.0733412802f,0.087642312f,0.779304564f),
metal::float4(0.033354532f,0.0776680261f,0.100313485f,0.107450202f),
metal::float4(0.0418594256f,0.0732580796f,0.0873986483f,0.792224348f),
metal::float4(0.0425887816f,0.0728798956f,0.0862911046f,0.850948632f),
metal::float4(0.0406650975f,0.0738773644f,0.0892122611f,0.696062565f),
metal::float4(0.041446954f,0.0734719485f,0.0880249888f,0.75901401f),
metal::float4(0.0357736573f,0.0764136612f,0.0966399983f,0.302226841f),
metal::float4(0.0392293595f,0.074621819f,0.0913924575f,0.580463588f),
metal::float4(0.0422741659f,0.073043026f,0.0867688581f,0.825617075f),
metal::float4(0.0399210006f,0.0742631853f,0.0903421789f,0.636151433f),
metal::float4(0.0365784392f,0.0759963691f,0.0954179317f,0.367023915f),
metal::float4(0.0383992381f,0.0750522539f,0.0926530063f,0.513626218f),
metal::float4(0.0360270441f,0.0762822777f,0.0962552279f,0.322628379f),
metal::float4(0.0375550687f,0.0754899681f,0.0939348936f,0.44565776f),
metal::float4(0.0360824093f,0.0762535706f,0.0961711556f,0.327085912f),
metal::float4(0.0416963995f,0.0733426139f,0.0876462087f,0.779098153f),
metal::float4(0.0360846259f,0.0762524232f,0.0961677879f,0.327264428f),
metal::float4(0.0338800922f,0.0773955137f,0.0995154157f,0.149765879f),
metal::float4(0.0369392931f,0.0758092552f,0.0948699564f,0.396078438f),
metal::float4(0.0403736979f,0.0740284547f,0.0896547511f,0.672600627f),
metal::float4(0.0340804867f,0.0772916004f,0.0992111117f,0.165900588f),
metal::float4(0.0346089564f,0.077017583f,0.0984086245f,0.208450526f),
metal::float4(0.0378451869f,0.0753395334f,0.0934943482f,0.469016492f),
metal::float4(0.0373568945f,0.0755927265f,0.0942358226f,0.429701507f),
metal::float4(0.0399925821f,0.0742260739f,0.0902334899f,0.641914666f),
metal::float4(0.0392700285f,0.0746007264f,0.0913306996f,0.583738148f),
metal::float4(0.0392907821f,0.0745899677f,0.0912991837f,0.585409164f),
metal::float4(0.0343090817f,0.0771730691f,0.0988639891f,0.184305906f),
metal::float4(0.0348812751f,0.0768763795f,0.0979951024f,0.230376393f),
metal::float4(0.0422597677f,0.0730504915f,0.0867907181f,0.824458063f),
metal::float4(0.041046761f,0.0736794621f,0.0886327028f,0.726791978f),
metal::float4(0.036738161f,0.0759135485f,0.0951753855f,0.379884064f),
metal::float4(0.0419196188f,0.0732268691f,0.0873072445f,0.797070682f),
metal::float4(0.0411762632f,0.07361231f,0.0884360448f,0.737219214f),
metal::float4(0.0417735502f,0.0733026117f,0.0875290558f,0.785309911f),
metal::float4(0.038403824f,0.0750498697f,0.0926460475f,0.513995469f),
metal::float4(0.0404130407f,0.074008055f,0.0895950124f,0.675768137f),
metal::float4(0.0340329632f,0.0773162469f,0.099283278f,0.162074402f),
metal::float4(0.0329860337f,0.0778590962f,0.100873061f,0.0777804703f),
metal::float4(0.0380408466f,0.0752380788f,0.0931972265f,0.484770238f),
metal::float4(0.0368872359f,0.0758362487f,0.094949007f,0.39188692f),
metal::float4(0.0417726114f,0.0733030885f,0.0875304714f,0.785234571f),
metal::float4(0.0395282991f,0.0744668096f,0.0909385085f,0.604532897f),
metal::float4(0.0433206521f,0.0725004077f,0.0851797462f,0.909875333f),
metal::float4(0.0394987203f,0.0744821504f,0.0909834206f,0.602151275f),
metal::float4(0.0348346904f,0.0769005343f,0.0980658382f,0.226625502f),
metal::float4(0.032756947f,0.0779778808f,0.101220928f,0.0593355522f),
metal::float4(0.0425582677f,0.0728957132f,0.0863374397f,0.848491728f),
metal::float4(0.0431050286f,0.0726122111f,0.0855071843f,0.89251411f),
metal::float4(0.0345700122f,0.077037774f,0.0984677598f,0.205314845f),
metal::float4(0.043169409f,0.0725788325f,0.0854094177f,0.897697866f),
metal::float4(0.0353481211f,0.0766343102f,0.0972861871f,0.267964572f),
metal::float4(0.0374801382f,0.0755288228f,0.0940486789f,0.439624518f),
metal::float4(0.0356492288f,0.0764781833f,0.096828945f,0.292208463f),
metal::float4(0.0333278142f,0.0776818767f,0.100354061f,0.105298936f),
metal::float4(0.0406159461f,0.0739028454f,0.0892868936f,0.692105293f),
metal::float4(0.043409586f,0.0724542886f,0.0850446969f,0.917035758f),
metal::float4(0.0365941599f,0.0759882182f,0.0953940451f,0.368290007f),
metal::float4(0.0385170095f,0.0749911815f,0.09247417f,0.523108602f),
metal::float4(0.0333282575f,0.0776816458f,0.10035339f,0.10533464f),
metal::float4(0.0396278314f,0.0744151995f,0.090787366f,0.612546682f),
metal::float4(0.0389083326f,0.0747882724f,0.0918799341f,0.554616153f),
metal::float4(0.0391416587f,0.0746672899f,0.0915256292f,0.573402405f),
metal::float4(0.0384102799f,0.0750465244f,0.0926362425f,0.514515281f),
metal::float4(0.0364589393f,0.0760583282f,0.0955993831f,0.357402653f),
metal::float4(0.0367521122f,0.075906314f,0.095154196f,0.381007373f),
metal::float4(0.0425226763f,0.0729141757f,0.0863914937f,0.845625937f),
metal::float4(0.0381213501f,0.0751963407f,0.0930749848f,0.491251916f),
metal::float4(0.0407180935f,0.0738498792f,0.0891317874f,0.700329363f),
metal::float4(0.0339555144f,0.0773563981f,0.099400878f,0.155838713f),
metal::float4(0.0415825248f,0.0734016597f,0.0878191292f,0.76992929f),
metal::float4(0.0410513431f,0.0736770853f,0.0886257365f,0.727161229f),
metal::float4(0.036159113f,0.076213792f,0.0960546732f,0.333261967f),
metal::float4(0.0397422016f,0.0743559003f,0.090613693f,0.621755242f),
metal::float4(0.0397752784f,0.0743387491f,0.0905634612f,0.624418497f),
metal::float4(0.0410665758f,0.0736691877f,0.0886026025f,0.728387713f),
metal::float4(0.0430271365f,0.0726526007f,0.0856254548f,0.886242747f),
metal::float4(0.0385262296f,0.0749864057f,0.0924601704f,0.523850977f),
metal::float4(0.0334481001f,0.0776195079f,0.100171402f,0.114983782f),
metal::float4(0.0434129871f,0.0724525303f,0.0850395411f,0.917309642f),
metal::float4(0.0381785817f,0.075166665f,0.0929880738f,0.4958601f),
metal::float4(0.0414872319f,0.073451072f,0.0879638344f,0.762256801f),
metal::float4(0.0350508094f,0.0767884701f,0.0977376625f,0.244026333f),
metal::float4(0.0398528203f,0.0742985383f,0.0904457122f,0.630661964f),
metal::float4(0.0422783047f,0.0730408803f,0.0867625698f,0.825950623f),
metal::float4(0.0380654931f,0.0752253011f,0.0931598023f,0.486754745f),
metal::float4(0.036036361f,0.0762774423f,0.0962410793f,0.323378563f),
metal::float4(0.0420217142f,0.0731739327f,0.0871522129f,0.805290878f),
metal::float4(0.0391976088f,0.0746382773f,0.0914406627f,0.577907383f),
metal::float4(0.0407545194f,0.073830992f,0.0890764669f,0.703262568f),
metal::float4(0.0351655222f,0.0767289922f,0.0975634605f,0.253262728f),
metal::float4(0.0410780609f,0.0736632273f,0.0885851607f,0.729312479f),
metal::float4(0.0332621969f,0.0777159035f,0.100453697f,0.100015894f),
metal::float4(0.0332821161f,0.077705577f,0.100423455f,0.101619445f),
metal::float4(0.0401081815f,0.074166134f,0.0900579393f,0.651222467f),
metal::float4(0.0370227061f,0.0757660046f,0.0947432965f,0.402794361f),
metal::float4(0.0396028347f,0.0744281635f,0.0908253193f,0.61053431f),
metal::float4(0.0423372686f,0.0730103105f,0.0866730362f,0.830697656f),
metal::float4(0.0378194526f,0.0753528774f,0.0935334265f,0.466944456f),
metal::float4(0.0355996378f,0.0765038952f,0.0969042554f,0.288215488f),
metal::float4(0.04040806f,0.0740106404f,0.0896025747f,0.675367117f),
metal::float4(0.0369524062f,0.0758024603f,0.0948500484f,0.397134274f),
metal::float4(0.0361561552f,0.0762153268f,0.0960591733f,0.333023787f),
metal::float4(0.0343133658f,0.0771708488f,0.0988574773f,0.184651166f),
metal::float4(0.0352214761f,0.0766999796f,0.0974785015f,0.257767707f),
metal::float4(0.0374305919f,0.0755545124f,0.0941239148f,0.435635477f),
metal::float4(0.0372988731f,0.0756228119f,0.0943239331f,0.425029784f),
metal::float4(0.0350816697f,0.0767724738f,0.0976907983f,0.246511102f),
metal::float4(0.0393166132f,0.0745765716f,0.0912599564f,0.587489009f),
metal::float4(0.0428589806f,0.0727397949f,0.0858808011f,0.872703791f),
metal::float4(0.0366030335f,0.0759836137f,0.0953805745f,0.369004488f),
metal::float4(0.0431749299f,0.072575964f,0.0854010284f,0.898142397f),
metal::float4(0.034748368f,0.07694529f,0.0981969237f,0.219675332f),
metal::float4(0.0357843526f,0.076408118f,0.096623756f,0.303088009f),
metal::float4(0.0373463407f,0.0755981952f,0.0942518488f,0.428852081f),
metal::float4(0.040799778f,0.0738075227f,0.0890077427f,0.706906438f),
metal::float4(0.0399810448f,0.0742320567f,0.0902509987f,0.640986025f),
metal::float4(0.0359308645f,0.0763321444f,0.0964012742f,0.314884514f),
metal::float4(0.0351075493f,0.0767590553f,0.0976514965f,0.24859488f),
metal::float4(0.0347191356f,0.0769604519f,0.0982413143f,0.217321604f),
metal::float4(0.0348182246f,0.0769090727f,0.0980908424f,0.225299716f),
metal::float4(0.037630938f,0.075450629f,0.0938196853f,0.451766282f),
metal::float4(0.034255296f,0.0772009641f,0.0989456624f,0.17997551f),
metal::float4(0.0370858088f,0.0757332891f,0.0946474746f,0.407874942f),
metal::float4(0.0339919478f,0.0773375109f,0.0993455574f,0.158771947f),
metal::float4(0.0359168164f,0.0763394311f,0.0964226127f,0.313753366f),
metal::float4(0.0344862044f,0.0770812333f,0.0985950232f,0.198567137f),
metal::float4(0.0345717371f,0.07703688f,0.0984651446f,0.205453724f),
metal::float4(0.0356174335f,0.076494664f,0.0968772322f,0.289648354f),
metal::float4(0.0422809198f,0.0730395243f,0.0867585987f,0.826160908f),
metal::float4(0.0350546017f,0.0767865032f,0.0977318957f,0.244331986f),
metal::float4(0.0370989665f,0.0757264644f,0.0946274921f,0.408934653f),
metal::float4(0.0423609763f,0.0729980171f,0.086637035f,0.832606852f),
metal::float4(0.0341743976f,0.0772429109f,0.0990685001f,0.173462063f),
metal::float4(0.041902218f,0.0732358918f,0.0873336643f,0.795669615f),
metal::float4(0.0397346094f,0.0743598342f,0.0906252265f,0.621143937f),
metal::float4(0.040434286f,0.0739970356f,0.0895627439f,0.677478731f),
metal::float4(0.0418179668f,0.0732795745f,0.0874616057f,0.788886189f),
metal::float4(0.0431690142f,0.0725790337f,0.0854100138f,0.897666097f),
metal::float4(0.0423422456f,0.0730077252f,0.0866654813f,0.831098676f),
metal::float4(0.0432033241f,0.0725612417f,0.0853579119f,0.900428653f),
metal::float4(0.0359625667f,0.0763157085f,0.0963531435f,0.317436785f),
metal::float4(0.0364131927f,0.0760820508f,0.0956688523f,0.353719234f),
metal::float4(0.0377300233f,0.0753992498f,0.0936692208f,0.459744394f),
metal::float4(0.0368778706f,0.0758411065f,0.0949632376f,0.391132832f),
metal::float4(0.0338559859f,0.0774080083f,0.0995520204f,0.147824898f),
metal::float4(0.0368863009f,0.075836733f,0.0949504301f,0.391811609f),
metal::float4(0.0376024954f,0.0754653737f,0.0938628763f,0.449476123f),
metal::float4(0.0432054438f,0.0725601465f,0.0853547007f,0.900599301f),
metal::float4(0.033812359f,0.0774306357f,0.099618271f,0.144312173f),
metal::float4(0.039915923f,0.0742658228f,0.0903498903f,0.635742545f),
metal::float4(0.0353556648f,0.0766303986f,0.0972747281f,0.268571973f),
metal::float4(0.0346479006f,0.0769973844f,0.0983494818f,0.211586222f),
metal::float4(0.0366123058f,0.0759788081f,0.0953665003f,0.369750768f),
metal::float4(0.0365106054f,0.0760315433f,0.0955209285f,0.361562371f),
metal::float4(0.0421876535f,0.073087886f,0.0869002342f,0.818651319f),
metal::float4(0.0422376841f,0.0730619431f,0.0868242532f,0.822679996f),
metal::float4(0.0365728661f,0.0759992599f,0.0954263806f,0.36657548f),
metal::float4(0.0406960286f,0.0738613233f,0.0891652852f,0.698553026f),
metal::float4(0.0343391784f,0.0771574676f,0.0988182873f,0.186729282f),
metal::float4(0.0372363701f,0.0756552219f,0.0944188386f,0.419997662f),
metal::float4(0.0399170294f,0.0742652491f,0.0903482139f,0.635831594f),
metal::float4(0.0381854773f,0.0751630887f,0.0929776132f,0.496415079f),
metal::float4(0.0365990885f,0.0759856626f,0.0953865722f,0.368686527f),
metal::float4(0.0388182104f,0.0748350024f,0.0920167863f,0.547360063f),
metal::float4(0.0411485359f,0.0736266896f,0.088478148f,0.73498702f),
metal::float4(0.0379665196f,0.0752766207f,0.0933100954f,0.478785753f),
metal::float4(0.0417238399f,0.0733283833f,0.0876045376f,0.781307578f),
metal::float4(0.0397478789f,0.0743529573f,0.0906050727f,0.62221241f),
metal::float4(0.0414082035f,0.0734920427f,0.0880838335f,0.755894184f),
metal::float4(0.0348772183f,0.0768784806f,0.098001264f,0.23004961f),
metal::float4(0.0350512825f,0.0767882243f,0.0977369398f,0.244064495f),
metal::float4(0.0366983339f,0.0759342015f,0.0952358618f,0.376677334f),
metal::float4(0.0372891836f,0.0756278336f,0.0943386406f,0.424249947f),
metal::float4(0.0362249166f,0.0761796758f,0.0959547535f,0.338560134f),
metal::float4(0.0391774178f,0.0746487528f,0.0914713293f,0.576281607f),
metal::float4(0.0380566679f,0.0752298757f,0.0931732059f,0.486044168f),
metal::float4(0.0428466424f,0.0727461874f,0.0858995393f,0.87171036f),
metal::float4(0.0405692048f,0.0739270821f,0.0893578753f,0.688341618f),
metal::float4(0.0366215333f,0.0759740248f,0.0953524858f,0.37049374f),
metal::float4(0.0403412245f,0.074045293f,0.0897040665f,0.669985831f),
metal::float4(0.0410329401f,0.0736866295f,0.0886536837f,0.725679219f),
metal::float4(0.0338131711f,0.077430211f,0.0996170342f,0.14437753f),
metal::float4(0.0390827954f,0.0746978149f,0.0916150138f,0.568662882f),
metal::float4(0.0414918289f,0.0734486878f,0.0879568532f,0.762627006f),
metal::float4(0.0383864604f,0.0750588775f,0.0926724076f,0.512597442f),
metal::float4(0.03551054f,0.0765500963f,0.0970395505f,0.281041831f),
metal::float4(0.0354716629f,0.0765702501f,0.0970985815f,0.277911663f),
metal::float4(0.04123649f,0.0735810846f,0.0883445889f,0.742068231f),
metal::float4(0.0400358588f,0.0742036328f,0.0901677683f,0.645399272f),
metal::float4(0.041965317f,0.0732031763f,0.0872378498f,0.800750077f),
metal::float4(0.0358027034f,0.0763986036f,0.0965958983f,0.30456531f),
metal::float4(0.0348702483f,0.0768820941f,0.0980118439f,0.229488552f),
metal::float4(0.0344714299f,0.0770888925f,0.0986174569f,0.197377741f),
metal::float4(0.0334091447f,0.0776397064f,0.10023056f,0.111847386f),
metal::float4(0.0351833142f,0.0767197683f,0.0975364447f,0.254695237f),
metal::float4(0.0382723249f,0.0751180574f,0.0928457305f,0.503407717f),
metal::float4(0.0353945717f,0.0766102225f,0.0972156525f,0.271704465f),
metal::float4(0.0331471302f,0.0777755678f,0.100628428f,0.0907512382f),
metal::float4(0.0405312069f,0.0739467889f,0.0894155726f,0.68528229f),
metal::float4(0.0359978192f,0.0762974322f,0.0962996036f,0.320275217f),
metal::float4(0.0382286794f,0.0751406848f,0.0929120034f,0.499893695f),
metal::float4(0.0360551812f,0.0762676895f,0.0962125063f,0.324893713f),
metal::float4(0.0433824807f,0.0724683478f,0.0850858614f,0.914853513f),
metal::float4(0.0351840481f,0.0767193884f,0.0975353345f,0.254754335f),
metal::float4(0.0400862508f,0.0741775036f,0.0900912434f,0.64945662f),
metal::float4(0.0379952751f,0.0752617121f,0.093266435f,0.481100917f),
metal::float4(0.0398284197f,0.0743111968f,0.0904827714f,0.628697157f),
metal::float4(0.0414872058f,0.0734510794f,0.0879638717f,0.762254894f),
metal::float4(0.0408330522f,0.0737902746f,0.0889572129f,0.709585428f),
metal::float4(0.0387593098f,0.0748655498f,0.0921062306f,0.5426175f),
metal::float4(0.0397154577f,0.0743697658f,0.0906543061f,0.619601965f),
metal::float4(0.0346683823f,0.0769867674f,0.0983183831f,0.213235289f),
metal::float4(0.0437788777f,0.0722628087f,0.0844839215f,0.946769416f),
metal::float4(0.0353715383f,0.0766221657f,0.0972506255f,0.269849986f),
metal::float4(0.0381615609f,0.0751754865f,0.0930139199f,0.494489729f),
metal::float4(0.0393238291f,0.0745728314f,0.0912489966f,0.588069916f),
metal::float4(0.0391403735f,0.0746679604f,0.0915275812f,0.57329911f),
metal::float4(0.0364688113f,0.0760532096f,0.0955843925f,0.35819751f),
metal::float4(0.0394487493f,0.074508056f,0.0910593048f,0.598127842f),
metal::float4(0.0346661098f,0.0769879445f,0.0983218327f,0.213052213f),
metal::float4(0.036270909f,0.0761558264f,0.0958849117f,0.342263162f),
metal::float4(0.0374814421f,0.0755281448f,0.094046697f,0.439729512f),
metal::float4(0.0398852676f,0.0742817149f,0.0903964415f,0.633274317f),
metal::float4(0.038358219f,0.0750735179f,0.0927152932f,0.510323644f),
metal::float4(0.0387810953f,0.0748542473f,0.09207315f,0.544371605f),
metal::float4(0.0413435847f,0.0735255554f,0.0881819651f,0.750690997f),
metal::float4(0.0367718302f,0.0758960918f,0.0951242521f,0.382595092f),
metal::float4(0.0410050601f,0.0737010837f,0.0886960179f,0.723434925f),
metal::float4(0.0397042334f,0.0743755847f,0.0906713456f,0.618698359f),
metal::float4(0.0376635008f,0.075433746f,0.0937702358f,0.454388171f),
metal::float4(0.0404646769f,0.0739812851f,0.0895166025f,0.679925621f),
metal::float4(0.0375514179f,0.0754918605f,0.0939404368f,0.44536382f),
metal::float4(0.0371599384f,0.0756948516f,0.0945349038f,0.413843632f),
metal::float4(0.0397313721f,0.0743615106f,0.0906301364f,0.620883524f),
metal::float4(0.0383883677f,0.0750578865f,0.0926695168f,0.512750983f),
metal::float4(0.0381546691f,0.0751790628f,0.093024388f,0.493934572f),
metal::float4(0.0348010063f,0.0769179985f,0.0981169939f,0.223913312f),
metal::float4(0.0366957635f,0.0759355351f,0.0952397585f,0.376470596f),
metal::float4(0.0367866494f,0.0758884102f,0.0951017588f,0.383788109f),
metal::float4(0.0415147878f,0.0734367818f,0.0879219919f,0.764475524f),
metal::float4(0.0375008807f,0.0755180642f,0.0940171778f,0.441294611f),
metal::float4(0.0374473333f,0.0755458325f,0.0940984935f,0.436983258f),
metal::float4(0.0382908098f,0.075108476f,0.0928176567f,0.504896045f),
metal::float4(0.0369841121f,0.0757860169f,0.0948019028f,0.399686992f),
metal::float4(0.0417564102f,0.0733114928f,0.0875550807f,0.783929825f),
metal::float4(0.03716214f,0.0756937116f,0.0945315659f,0.414020807f),
metal::float4(0.0394389927f,0.0745131224f,0.091074124f,0.597342312f),
metal::float4(0.040380761f,0.0740247965f,0.0896440297f,0.673169136f),
metal::float4(0.039323099f,0.0745732114f,0.0912501067f,0.588010907f),
metal::float4(0.0395322964f,0.0744647384f,0.0909324363f,0.604854763f),
metal::float4(0.0402512923f,0.0740919262f,0.0898406282f,0.662745118f),
metal::float4(0.0355566069f,0.0765262097f,0.096969597f,0.28475076f),
metal::float4(0.0373539552f,0.0755942464f,0.0942402929f,0.429464936f),
metal::float4(0.0334439874f,0.0776216388f,0.100177646f,0.114652723f),
metal::float4(0.0355730355f,0.0765176862f,0.096944645f,0.286073714f),
metal::float4(0.0366269611f,0.0759712085f,0.0953442454f,0.370930791f),
metal::float4(0.0405736789f,0.073924765f,0.0893510804f,0.688701868f),
metal::float4(0.0387803614f,0.0748546273f,0.0920742601f,0.544312537f),
metal::float4(0.0418007895f,0.0732884854f,0.0874876902f,0.787503004f),
metal::float4(0.0426307693f,0.072858125f,0.0862273499f,0.854329109f),
metal::float4(0.0383957773f,0.075054042f,0.0926582664f,0.513347507f),
metal::float4(0.035364937f,0.076625593f,0.097260654f,0.269318491f),
metal::float4(0.0379670337f,0.0752763599f,0.0933093205f,0.478827089f),
metal::float4(0.0382583886f,0.0751252845f,0.0928668901f,0.5022856f),
metal::float4(0.0383797884f,0.0750623345f,0.0926825404f,0.512060046f),
metal::float4(0.04042954f,0.0739995018f,0.0895699561f,0.677096605f),
metal::float4(0.0383657031f,0.0750696361f,0.092703931f,0.510926068f),
metal::float4(0.0377783701f,0.0753741786f,0.0935958028f,0.463636875f),
metal::float4(0.0378488638f,0.0753376335f,0.0934887603f,0.469312549f),
metal::float4(0.0397250652f,0.0743647814f,0.0906397104f,0.620375633f),
metal::float4(0.0384191051f,0.0750419497f,0.0926228464f,0.515225649f),
metal::float4(0.0415618792f,0.0734123588f,0.0878504813f,0.768267214f),
metal::float4(0.0375233255f,0.0755064264f,0.0939830989f,0.443101823f),
metal::float4(0.0378409401f,0.0753417388f,0.093500793f,0.46867469f),
metal::float4(0.0354110003f,0.0766017064f,0.0971907005f,0.27302742f),
metal::float4(0.0402540825f,0.0740904808f,0.0898363888f,0.66296953f),
metal::float4(0.0397782475f,0.0743372068f,0.090558961f,0.624657452f),
metal::float4(0.0398493968f,0.074300319f,0.0904509127f,0.630386233f),
metal::float4(0.0358398184f,0.0763793588f,0.0965395346f,0.307553738f),
metal::float4(0.0405922383f,0.0739151388f,0.0893228948f,0.690196097f),
metal::float4(0.0408815369f,0.0737651289f,0.0888835862f,0.713489294f),
metal::float4(0.0360072814f,0.0762925223f,0.0962852389f,0.321037114f),
metal::float4(0.038008403f,0.0752549022f,0.0932464972f,0.482158065f),
metal::float4(0.0365516283f,0.0760102719f,0.0954586416f,0.364865363f),
metal::float4(0.0332795307f,0.0777069107f,0.100427374f,0.101411536f),
metal::float4(0.0382129103f,0.0751488656f,0.0929359496f,0.498623908f),
metal::float4(0.0325534195f,0.0780834183f,0.101529993f,0.0429482646f),
metal::float4(0.0378644131f,0.0753295645f,0.0934651494f,0.470564604f),
metal::float4(0.0340518579f,0.0773064494f,0.0992545858f,0.163595572f),
metal::float4(0.0409890711f,0.0737093762f,0.0887202993f,0.722147465f),
metal::float4(0.0336482003f,0.0775157511f,0.0998675451f,0.131094977f),
metal::float4(0.0414499417f,0.0734704062f,0.0880204588f,0.759254634f),
metal::float4(0.0380617306f,0.0752272531f,0.0931655169f,0.486451715f),
metal::float4(0.0346201174f,0.0770117939f,0.0983916745f,0.20934917f),
metal::float4(0.034545958f,0.0770502463f,0.0985042825f,0.20337823f),
metal::float4(0.0406760797f,0.0738716647f,0.0891955867f,0.696946621f),
metal::float4(0.0376787595f,0.0754258335f,0.0937470645f,0.455616593f),
metal::float4(0.038474042f,0.0750134587f,0.0925394148f,0.519649148f),
metal::float4(0.0410908833f,0.0736565813f,0.0885656923f,0.730344951f),
metal::float4(0.0381595083f,0.0751765519f,0.0930170417f,0.494324386f),
metal::float4(0.0393403322f,0.0745642781f,0.0912239403f,0.589398801f),
metal::float4(0.0395200476f,0.0744710937f,0.0909510404f,0.603868365f),
metal::float4(0.033567071f,0.0775578171f,0.0999907404f,0.124562964f),
metal::float4(0.0363962688f,0.0760908276f,0.0956945568f,0.352356493f),
metal::float4(0.0338895284f,0.0773906186f,0.0995010883f,0.150525644f),
metal::float4(0.0364736542f,0.0760506988f,0.0955770388f,0.358587325f),
metal::float4(0.0401814617f,0.074128136f,0.0899466649f,0.657122612f),
metal::float4(0.0401904136f,0.0741234943f,0.089933075f,0.657843113f),
metal::float4(0.0380523428f,0.0752321258f,0.0931797773f,0.48569572f),
metal::float4(0.0407568365f,0.0738297924f,0.0890729502f,0.70344913f),
metal::float4(0.0388523191f,0.0748173147f,0.0919649899f,0.550106287f),
metal::float4(0.03350465f,0.0775901824f,0.100085527f,0.119536981f),
metal::float4(0.0367288478f,0.0759183764f,0.0951895267f,0.379134208f),
metal::float4(0.0335764624f,0.0775529519f,0.09997648f,0.12531893f),
metal::float4(0.0362548456f,0.0761641562f,0.0959093049f,0.340969771f),
metal::float4(0.0375033021f,0.0755168125f,0.0940135047f,0.441489518f),
metal::float4(0.0359673053f,0.0763132498f,0.0963459462f,0.317818344f),
metal::float4(0.0362831578f,0.0761494786f,0.0958663076f,0.3432495f),
metal::float4(0.0406178348f,0.0739018694f,0.0892840251f,0.692257285f),
metal::float4(0.0361757725f,0.0762051567f,0.0960293859f,0.334603131f),
metal::float4(0.0384258516f,0.075038448f,0.0926125944f,0.515768945f),
metal::float4(0.0437487289f,0.07227844f,0.0845297053f,0.944342077f),
metal::float4(0.039722573f,0.0743660778f,0.0906434953f,0.620174825f),
metal::float4(0.0367418304f,0.0759116486f,0.0951698124f,0.380179524f),
metal::float4(0.0406597182f,0.0738801509f,0.0892204195f,0.695629597f),
metal::float4(0.0338756666f,0.0773978084f,0.0995221362f,0.149409413f),
metal::float4(0.0395925194f,0.074433513f,0.0908409879f,0.609703541f),
metal::float4(0.0402277485f,0.0741041303f,0.0898763835f,0.660849273f),
metal::float4(0.0389032997f,0.0747908875f,0.0918875784f,0.554210961f),
metal::float4(0.0366657637f,0.0759510919f,0.0952853188f,0.374055058f),
metal::float4(0.040083833f,0.0741787553f,0.090094924f,0.649261713f),
metal::float4(0.0392996967f,0.0745853484f,0.091285646f,0.586126804f),
metal::float4(0.0358684249f,0.0763645247f,0.0964960903f,0.3098571f),
metal::float4(0.036052905f,0.0762688667f,0.0962159559f,0.324710608f),
metal::float4(0.0359184518f,0.0763385817f,0.0964201242f,0.313884944f),
metal::float4(0.037671715f,0.0754294842f,0.0937577635f,0.455049604f),
metal::float4(0.0379453935f,0.0752875805f,0.0933421776f,0.477084816f),
metal::float4(0.0410904437f,0.0736568123f,0.0885663629f,0.730309486f),
metal::float4(0.0404508151f,0.0739884675f,0.0895376503f,0.678809404f),
metal::float4(0.0429509506f,0.0726921037f,0.0857411474f,0.880108654f),
metal::float4(0.0340887532f,0.0772873163f,0.0991985574f,0.166566268f),
metal::float4(0.0409840122f,0.0737119988f,0.0887279809f,0.721739888f),
metal::float4(0.037134558f,0.0757080093f,0.0945734456f,0.411800146f),
metal::float4(0.0339636877f,0.0773521662f,0.0993884727f,0.156496584f),
metal::float4(0.0365401134f,0.0760162398f,0.0954761282f,0.363938093f),
metal::float4(0.042589251f,0.0728796497f,0.0862903967f,0.850986302f),
metal::float4(0.0371917747f,0.0756783411f,0.0944865644f,0.41640681f),
metal::float4(0.0358916037f,0.0763525069f,0.0964608938f,0.311723381f),
metal::float4(0.0406798907f,0.0738696903f,0.0891897902f,0.697253704f),
metal::float4(0.0380644426f,0.075225845f,0.0931613967f,0.486670226f),
metal::float4(0.0385027975f,0.0749985501f,0.0924957544f,0.521964371f),
metal::float4(0.0420046337f,0.073182784f,0.0871781483f,0.803915679f),
metal::float4(0.0421208963f,0.0731225014f,0.0870015994f,0.813276649f),
metal::float4(0.0363199823f,0.0761303827f,0.0958103985f,0.346214265f),
metal::float4(0.0377445556f,0.0753917173f,0.0936471522f,0.460914254f),
metal::float4(0.0365448818f,0.0760137662f,0.0954688862f,0.364322007f),
metal::float4(0.0388404354f,0.0748234838f,0.0919830352f,0.549149513f),
metal::float4(0.0418449454f,0.0732655898f,0.0874206349f,0.791058362f),
metal::float4(0.0378975682f,0.075312376f,0.0934147984f,0.473234117f),
metal::float4(0.0400213338f,0.0742111653f,0.090189822f,0.644229889f),
metal::float4(0.039686922f,0.0743845627f,0.0906976312f,0.617304504f),
metal::float4(0.0371154845f,0.0757178962f,0.094602406f,0.410264581f),
metal::float4(0.0369954817f,0.0757801235f,0.0947846323f,0.40060246f),
metal::float4(0.0365852974f,0.0759928152f,0.0954075083f,0.367576212f),
metal::float4(0.0381986797f,0.0751562417f,0.0929575562f,0.497478157f),
metal::float4(0.0362905674f,0.0761456341f,0.0958550647f,0.343845993f),
metal::float4(0.037772648f,0.0753771514f,0.0936044902f,0.46317625f),
metal::float4(0.0376236737f,0.075454399f,0.0938307196f,0.451181233f),
metal::float4(0.0367634706f,0.075900428f,0.0951369554f,0.381921828f),
metal::float4(0.0393566191f,0.0745558292f,0.0911992043f,0.590709925f),
metal::float4(0.0395998508f,0.0744297057f,0.0908298492f,0.610294104f),
metal::float4(0.0366571844f,0.0759555399f,0.0952983499f,0.373364061f),
metal::float4(0.0410140865f,0.0736964047f,0.0886823088f,0.724161386f),
metal::float4(0.0380901173f,0.0752125382f,0.0931224078f,0.488737345f),
metal::float4(0.0410096124f,0.0736987218f,0.0886891112f,0.723801076f),
metal::float4(0.0406942666f,0.0738622323f,0.08916796f,0.698411286f),
metal::float4(0.0369156748f,0.075821504f,0.0949058235f,0.394176722f),
metal::float4(0.0368253067f,0.0758683607f,0.0950430557f,0.386900544f),
metal::float4(0.0415707529f,0.0734077618f,0.0878370032f,0.768981814f),
metal::float4(0.0412648767f,0.0735663623f,0.0883014798f,0.74435389f),
metal::float4(0.0364942662f,0.0760400146f,0.0955457389f,0.360246897f),
metal::float4(0.0331542455f,0.0777718723f,0.100617625f,0.0913241282f),
metal::float4(0.0395251065f,0.0744684637f,0.0909433514f,0.604275942f),
metal::float4(0.0386352725f,0.0749298632f,0.0922945887f,0.532630563f),
metal::float4(0.0412458032f,0.0735762566f,0.0883304477f,0.742818356f),
metal::float4(0.0352045149f,0.0767087713f,0.0975042582f,0.256402075f),
metal::float4(0.0380752273f,0.075220257f,0.0931450278f,0.487538397f),
metal::float4(0.037331067f,0.0756061152f,0.0942750424f,0.427622259f),
metal::float4(0.036802344f,0.0758802667f,0.095077917f,0.385051966f),
metal::float4(0.0322728455f,0.0782288983f,0.101956047f,0.0203579031f),
metal::float4(0.0329245068f,0.0778909996f,0.100966491f,0.0728266016f),
metal::float4(0.0329964645f,0.0778536871f,0.100857221f,0.0786203668f),
metal::float4(0.0380197726f,0.0752490088f,0.0932292342f,0.483073473f),
metal::float4(0.0415711217f,0.073407568f,0.0878364444f,0.769011378f),
metal::float4(0.0409350097f,0.0737374052f,0.0888023898f,0.717794657f),
metal::float4(0.0349145532f,0.076859124f,0.0979445651f,0.233055755f),
metal::float4(0.0402749144f,0.0740796775f,0.0898047537f,0.664646864f),
metal::float4(0.0417816415f,0.0732984096f,0.0875167623f,0.785961509f),
metal::float4(0.0421320461f,0.0731167197f,0.0869846717f,0.814174354f),
metal::float4(0.0370177105f,0.0757685974f,0.0947508886f,0.402391911f),
metal::float4(0.0359353945f,0.0763297975f,0.0963943973f,0.315249264f),
metal::float4(0.0378110856f,0.0753572211f,0.0935461223f,0.466270983f),
metal::float4(0.0381853282f,0.0751631632f,0.0929778293f,0.496403277f),
metal::float4(0.0431341827f,0.0725970939f,0.085462898f,0.894861817f),
metal::float4(0.0394411907f,0.074511975f,0.0910707787f,0.597519457f),
metal::float4(0.0381983854f,0.0751563981f,0.0929580033f,0.497454524f),
metal::float4(0.0426006205f,0.0728737563f,0.0862731338f,0.85190171f),
metal::float4(0.0392768085f,0.0745972097f,0.0913203955f,0.584284186f),
metal::float4(0.0358123109f,0.0763936192f,0.0965813026f,0.305339009f),
metal::float4(0.0380056873f,0.0752563104f,0.0932506174f,0.481939495f),
metal::float4(0.036415264f,0.0760809779f,0.0956657082f,0.353886157f),
metal::float4(0.0423967019f,0.0729794949f,0.0865827799f,0.835483134f),
metal::float4(0.0374050066f,0.0755677745f,0.0941627622f,0.433575481f),
metal::float4(0.0328970402f,0.0779052377f,0.101008192f,0.0706152096f),
metal::float4(0.0426397547f,0.0728534609f,0.0862137079f,0.85505259f),
metal::float4(0.0407644287f,0.0738258511f,0.0890614167f,0.704060376f),
metal::float4(0.0380647108f,0.0752257109f,0.0931609944f,0.486691535f),
metal::float4(0.0398298204f,0.0743104666f,0.0904806405f,0.628809929f),
metal::float4(0.0374919772f,0.0755226836f,0.0940306932f,0.440577924f),
metal::float4(0.0356377065f,0.0764841586f,0.0968464464f,0.291280746f),
metal::float4(0.0352317132f,0.0766946673f,0.0974629521f,0.25859201f),
metal::float4(0.0432085469f,0.0725585371f,0.0853499845f,0.900849164f),
metal::float4(0.0366718918f,0.0759479105f,0.095276013f,0.374548614f),
metal::float4(0.0400244482f,0.0742095485f,0.0901850984f,0.644480407f),
metal::float4(0.0389916562f,0.0747450739f,0.0917534083f,0.561324954f),
metal::float4(0.0411235914f,0.0736396238f,0.0885160267f,0.732978165f),
metal::float4(0.0406387374f,0.0738910288f,0.0892522857f,0.693940043f),
metal::float4(0.034993168f,0.0768183619f,0.0978251919f,0.239385396f),
metal::float4(0.0381100103f,0.0752022192f,0.0930922031f,0.490338832f),
metal::float4(0.0398347043f,0.0743079334f,0.0904732272f,0.62920326f),
metal::float4(0.0386822075f,0.0749055222f,0.092223309f,0.536409676f),
metal::float4(0.0344611444f,0.0770942271f,0.0986330733f,0.196549401f),
metal::float4(0.0359163731f,0.0763396621f,0.0964232832f,0.313717604f),
metal::float4(0.0390604921f,0.0747093782f,0.0916488767f,0.566867292f),
metal::float4(0.0379222333f,0.0752995834f,0.0933773443f,0.475220203f),
metal::float4(0.0365024768f,0.0760357529f,0.0955332741f,0.360907972f),
metal::float4(0.0408041775f,0.0738052428f,0.089001067f,0.70726037f),
metal::float4(0.0361689627f,0.0762086883f,0.0960397273f,0.334054917f),
metal::float4(0.0422206223f,0.0730707943f,0.0868501663f,0.821306169f),
metal::float4(0.0377637483f,0.0753817633f,0.0936180055f,0.462459624f),
metal::float4(0.0417927653f,0.0732926428f,0.0874998719f,0.786857307f),
metal::float4(0.0375942364f,0.0754696578f,0.0938754231f,0.448811114f),
metal::float4(0.0352715962f,0.076673992f,0.0974023938f,0.26180318f),
metal::float4(0.0379910693f,0.0752638951f,0.0932728201f,0.480762482f),
metal::float4(0.0384844095f,0.0750080869f,0.0925236717f,0.520483971f),
metal::float4(0.0413006321f,0.0735478252f,0.0882471949f,0.747232497f),
metal::float4(0.0381854214f,0.0751631185f,0.0929776952f,0.496410608f),
metal::float4(0.0390443429f,0.0747177526f,0.091673404f,0.565566897f),
metal::float4(0.033757735f,0.0774589553f,0.0997012183f,0.13991423f),
metal::float4(0.0380016677f,0.0752583966f,0.0932567269f,0.481615603f),
metal::float4(0.0375481695f,0.0754935443f,0.0939453691f,0.445102006f),
metal::float4(0.0388356149f,0.0748259798f,0.0919903666f,0.548761129f),
metal::float4(0.0349785909f,0.0768259168f,0.0978473201f,0.23821196f),
metal::float4(0.0344346352f,0.0771079734f,0.0986733288f,0.194414958f),
metal::float4(0.0407129452f,0.0738525465f,0.0891395956f,0.699915171f),
metal::float4(0.0391446277f,0.074665755f,0.0915211141f,0.573641539f),
metal::float4(0.0345389023f,0.0770539045f,0.0985150039f,0.20280996f),
metal::float4(0.037301667f,0.0756213591f,0.0943196937f,0.425254732f),
metal::float4(0.0411890745f,0.0736056715f,0.0884165913f,0.738250792f),
metal::float4(0.0403392166f,0.0740463361f,0.0897071138f,0.669823945f),
metal::float4(0.0418564826f,0.073259607f,0.0874031186f,0.791987181f),
metal::float4(0.0360639282f,0.0762631521f,0.0961992145f,0.325598091f),
metal::float4(0.0419978537f,0.0731863007f,0.087188445f,0.803369701f),
metal::float4(0.0376333073f,0.0754493997f,0.0938160866f,0.451957166f),
metal::float4(0.0367682055f,0.0758979693f,0.0951297656f,0.38230297f),
metal::float4(0.0345014594f,0.0770733207f,0.0985718593f,0.19979544f),
metal::float4(0.0361520424f,0.0762174651f,0.0960654169f,0.332692683f),
metal::float4(0.0390653387f,0.0747068673f,0.0916415229f,0.567257345f),
metal::float4(0.0359954275f,0.076298669f,0.0963032395f,0.320082754f),
metal::float4(0.0416382588f,0.0733727589f,0.0877344906f,0.774417043f),
metal::float4(0.0354178101f,0.0765981749f,0.0971803591f,0.273575783f),
metal::float4(0.0370963439f,0.0757278278f,0.0946314782f,0.408723235f),
metal::float4(0.037236847f,0.0756549686f,0.0944181159f,0.420036048f),
metal::float4(0.0389358997f,0.0747739822f,0.0918380767f,0.556835771f),
metal::float4(0.0370593369f,0.0757470131f,0.0946876705f,0.405743569f),
metal::float4(0.0394581929f,0.074503161f,0.0910449624f,0.598888397f),
metal::float4(0.0367185324f,0.075923726f,0.0952051878f,0.378303766f),
metal::float4(0.0396903604f,0.074382782f,0.0906924158f,0.617581308f),
metal::float4(0.0369737595f,0.0757913888f,0.0948176235f,0.39885354f),
metal::float4(0.0401495695f,0.0741446689f,0.0899951011f,0.654554665f),
metal::float4(0.0386185944f,0.0749385059f,0.0923199058f,0.53128773f),
metal::float4(0.0419102684f,0.0732317194f,0.0873214453f,0.796317875f),
metal::float4(0.040178284f,0.0741297826f,0.0899514928f,0.656866729f),
metal::float4(0.0357176699f,0.0764426962f,0.0967250168f,0.297718883f),
metal::float4(0.0342934988f,0.077181153f,0.0988876447f,0.183051482f),
metal::float4(0.0377520509f,0.0753878281f,0.0936357751f,0.461517751f),
metal::float4(0.0367866568f,0.0758884028f,0.0951017439f,0.383788824f),
metal::float4(0.0344545245f,0.0770976543f,0.0986431241f,0.19601661f),
metal::float4(0.039535854f,0.0744628981f,0.0909270346f,0.605141103f),
metal::float4(0.0357066393f,0.0764484107f,0.0967417657f,0.296830922f),
metal::float4(0.0378685854f,0.0753274038f,0.093458809f,0.470900685f),
metal::float4(0.0390395001f,0.0747202635f,0.0916807652f,0.565176845f),
metal::float4(0.0402995683f,0.0740668923f,0.0897673219f,0.666631818f),
metal::float4(0.0403511487f,0.0740401447f,0.089688994f,0.670784891f),
metal::float4(0.0381568447f,0.0751779377f,0.0930210873f,0.49410978f),
metal::float4(0.0422550887f,0.0730529204f,0.0867978185f,0.824081302f),
metal::float4(0.0393673033f,0.0745502934f,0.0911829844f,0.591570139f),
metal::float4(0.0370065533f,0.0757743865f,0.0947678238f,0.401493788f),
metal::float4(0.0345233232f,0.077061981f,0.0985386595f,0.20155561f),
metal::float4(0.0355152227f,0.0765476674f,0.0970324352f,0.28141892f),
metal::float4(0.0391366705f,0.0746698752f,0.091533199f,0.573000908f),
metal::float4(0.0405465029f,0.073938854f,0.0893923491f,0.686513901f),
metal::float4(0.0370687321f,0.0757421404f,0.0946734101f,0.406499982f),
metal::float4(0.0405788645f,0.0739220753f,0.0893432051f,0.689119339f),
metal::float4(0.0321635753f,0.0782855526f,0.102121972f,0.011560142f),
metal::float4(0.037381053f,0.0755801946f,0.0941991359f,0.431646824f),
metal::float4(0.0336483866f,0.0775156543f,0.0998672619f,0.131110102f),
metal::float4(0.0381709859f,0.0751706064f,0.0929996148f,0.495248348f),
metal::float4(0.0379434675f,0.0752885789f,0.0933451056f,0.476929724f),
metal::float4(0.038395822f,0.0750540197f,0.0926581919f,0.513351202f),
metal::float4(0.0385130309f,0.0749932453f,0.0924802125f,0.522788167f),
metal::float4(0.036792174f,0.0758855417f,0.0950933695f,0.384232819f),
metal::float4(0.04154272f,0.0734222978f,0.0878795683f,0.766724586f),
metal::float4(0.0396438614f,0.0744068921f,0.090763025f,0.613837302f),
metal::float4(0.0395102091f,0.0744761899f,0.0909659788f,0.603076339f),
metal::float4(0.0424590707f,0.072947152f,0.0864880756f,0.840504885f),
metal::float4(0.0386571363f,0.0749185234f,0.0922613814f,0.534391046f),
metal::float4(0.0402811132f,0.0740764663f,0.089795351f,0.665145934f),
metal::float4(0.0348059647f,0.076915428f,0.0981094614f,0.224312812f),
metal::float4(0.0406925231f,0.0738631412f,0.0891706124f,0.698270798f),
metal::float4(0.0400426649f,0.0742001012f,0.0901574343f,0.645947218f),
metal::float4(0.0368669555f,0.0758467689f,0.0949798077f,0.390253961f),
metal::float4(0.0404424742f,0.0739927962f,0.0895503163f,0.678138018f),
metal::float4(0.0397579521f,0.0743477345f,0.0905897692f,0.623023629f),
metal::float4(0.0379520543f,0.0752841234f,0.0933320671f,0.477621019f),
metal::float4(0.0371587574f,0.0756954625f,0.0945366994f,0.413748503f),
metal::float4(0.0431412905f,0.0725934058f,0.085452117f,0.895433843f),
metal::float4(0.0379866175f,0.0752662048f,0.0932795778f,0.48040399f),
metal::float4(0.0387322567f,0.0748795718f,0.0921473131f,0.540439129f),
metal::float4(0.0408480354f,0.0737825036f,0.0889344662f,0.710791945f),
metal::float4(0.0429290161f,0.0727034807f,0.0857744589f,0.878342569f),
metal::float4(0.0393197984f,0.074574925f,0.0912551209f,0.587745309f),
metal::float4(0.0390946232f,0.0746916831f,0.0915970504f,0.569615424f),
metal::float4(0.034690097f,0.0769755095f,0.0982854068f,0.214983791f),
metal::float4(0.0391451009f,0.0746655092f,0.0915203989f,0.573679686f),
metal::float4(0.038765382f,0.0748623982f,0.0920970142f,0.543106377f),
metal::float4(0.0379252508f,0.0752980188f,0.0933727697f,0.475462914f),
metal::float4(0.0360411629f,0.0762749538f,0.0962337926f,0.32376489f),
metal::float4(0.0361250043f,0.0762314796f,0.0961064771f,0.330515504f),
metal::float4(0.0352701582f,0.076674737f,0.0974045694f,0.261687458f),
metal::float4(0.0360391922f,0.0762759745f,0.0962367803f,0.323606372f),
metal::float4(0.0394978411f,0.0744826049f,0.0909847617f,0.602080524f),
metal::float4(0.0417851433f,0.0732965916f,0.0875114426f,0.786243618f),
metal::float4(0.0400226749f,0.074210465f,0.090187788f,0.644337714f),
metal::float4(0.0381653309f,0.0751735345f,0.0930081978f,0.494793177f),
metal::float4(0.0378243923f,0.0753503218f,0.0935259238f,0.467342198f),
metal::float4(0.0395974591f,0.07443095f,0.0908334851f,0.610101223f),
metal::float4(0.0438944101f,0.072202906f,0.0843084902f,0.956071436f),
metal::float4(0.0412563346f,0.0735707954f,0.0883144513f,0.743666112f),
metal::float4(0.0369447097f,0.0758064464f,0.0948617309f,0.396514535f),
metal::float4(0.0371553078f,0.0756972507f,0.0945419371f,0.413470924f),
metal::float4(0.0422435887f,0.0730588809f,0.0868152902f,0.823155165f),
metal::float4(0.0408129022f,0.0738007203f,0.0889878124f,0.707962871f),
metal::float4(0.0373387709f,0.0756021217f,0.094263345f,0.428242266f),
metal::float4(0.0402327403f,0.0741015449f,0.0898687989f,0.661251366f),
metal::float4(0.0379454382f,0.0752875507f,0.0933421105f,0.477088243f),
metal::float4(0.0391126052f,0.0746823549f,0.0915697441f,0.571063161f),
metal::float4(0.0393724814f,0.0745476037f,0.091175124f,0.591987133f),
metal::float4(0.0400958806f,0.0741725117f,0.0900766253f,0.650231838f),
metal::float4(0.0407793373f,0.0738181248f,0.0890387744f,0.705260754f),
metal::float4(0.0373205505f,0.075611569f,0.0942910165f,0.426775485f),
metal::float4(0.041898571f,0.0732377842f,0.0873392075f,0.795375943f),
metal::float4(0.041000098f,0.0737036541f,0.0887035504f,0.723035455f),
metal::float4(0.0377611108f,0.0753831342f,0.0936220139f,0.462247163f),
metal::float4(0.0367665701f,0.0758988187f,0.0951322466f,0.382171392f),
metal::float4(0.038049031f,0.0752338395f,0.093184799f,0.485429287f),
metal::float4(0.0388172977f,0.0748354793f,0.0920181721f,0.547286391f),
metal::float4(0.0358772576f,0.0763599426f,0.0964826792f,0.310568243f),
metal::float4(0.0384894945f,0.0750054494f,0.0925159529f,0.520893097f),
metal::float4(0.0407648645f,0.0738256276f,0.089060761f,0.704095244f),
metal::float4(0.0415768512f,0.0734046027f,0.0878277421f,0.769472718f),
metal::float4(0.0346551985f,0.0769935995f,0.0983383954f,0.212173834f),
metal::float4(0.0335858762f,0.0775480643f,0.0999621898f,0.126076922f),
metal::float4(0.0386002772f,0.0749480054f,0.0923477262f,0.529813051f),
metal::float4(0.0402117446f,0.0741124302f,0.0899006799f,0.659560859f),
metal::float4(0.0360447057f,0.0762731209f,0.0962284058f,0.324050367f),
metal::float4(0.0438944101f,0.072202906f,0.0843084902f,0.956071436f),
metal::float4(0.0380934253f,0.0752108172f,0.0931173861f,0.489003599f),
metal::float4(0.0369866602f,0.0757846981f,0.0947980285f,0.399892122f),
metal::float4(0.0382011384f,0.0751549676f,0.092953831f,0.497676134f),
metal::float4(0.0377088599f,0.0754102245f,0.0937013626f,0.458040178f),
metal::float4(0.0324547105f,0.0781345963f,0.101679884f,0.0350007564f),
metal::float4(0.0425209105f,0.0729150847f,0.0863941684f,0.845484138f),
metal::float4(0.0377504155f,0.0753886774f,0.0936382562f,0.461386174f),
metal::float4(0.0397169665f,0.0743689835f,0.0906520113f,0.619723618f),
metal::float4(0.0416078717f,0.0733885169f,0.0877806395f,0.771970153f),
metal::float4(0.0369371884f,0.0758103505f,0.0948731601f,0.395908743f),
metal::float4(0.0368317217f,0.0758650377f,0.0950333104f,0.387417048f),
metal::float4(0.0340126306f,0.0773267895f,0.0993141532f,0.160437018f),
metal::float4(0.0416064337f,0.073389262f,0.0877828225f,0.771854401f),
metal::float4(0.0367199704f,0.0759229809f,0.0952030048f,0.378419548f),
metal::float4(0.0359872766f,0.0763029009f,0.0963156149f,0.319426298f),
metal::float4(0.0396987498f,0.0743784308f,0.0906796753f,0.618256807f),
metal::float4(0.0383590534f,0.0750730857f,0.0927140266f,0.510390639f),
metal::float4(0.0358358398f,0.0763814226f,0.096545577f,0.307233393f),
metal::float4(0.0412261784f,0.0735864267f,0.0883602425f,0.741238296f),
metal::float4(0.0412199944f,0.0735896379f,0.0883696377f,0.740740418f),
metal::float4(0.0398901254f,0.0742791966f,0.0903890654f,0.633665502f),
metal::float4(0.0366414487f,0.0759636983f,0.0953222439f,0.372097135f),
metal::float4(0.0430911481f,0.0726194084f,0.0855282545f,0.891396523f),
metal::float4(0.03422888f,0.0772146583f,0.0989857763f,0.177848592f),
metal::float4(0.0359458551f,0.0763243735f,0.0963785127f,0.316091478f),
metal::float4(0.0363266803f,0.0761269107f,0.095800221f,0.346753627f),
metal::float4(0.0372189246f,0.0756642669f,0.0944453329f,0.41859293f),
metal::float4(0.0425855368f,0.0728815794f,0.0862960368f,0.850687027f),
metal::float4(0.0347903855f,0.0769235045f,0.098133117f,0.223058462f),
metal::float4(0.0414253175f,0.0734831691f,0.0880578533f,0.757271886f),
metal::float4(0.0338249952f,0.0774240792f,0.0995990783f,0.14532958f),
metal::float4(0.0359743349f,0.0763096064f,0.0963352695f,0.318384409f),
metal::float4(0.0362905413f,0.076145649f,0.0958551019f,0.343843699f),
metal::float4(0.0381326377f,0.0751904845f,0.0930578411f,0.492160827f),
metal::float4(0.0393417962f,0.0745635182f,0.0912217125f,0.58951664f),
metal::float4(0.0391974524f,0.0746383592f,0.0914409012f,0.577894628f),
metal::float4(0.0391645208f,0.074655436f,0.0914909095f,0.575243235f),
metal::float4(0.0369941853f,0.075780794f,0.0947866067f,0.400497943f),
metal::float4(0.0366877094f,0.0759397075f,0.0952519923f,0.375822037f),
metal::float4(0.0379659981f,0.0752768964f,0.0933108926f,0.478743821f),
metal::float4(0.0399639048f,0.0742409453f,0.0902770311f,0.639605761f),
metal::float4(0.0389301516f,0.0747769624f,0.0918468088f,0.556372762f),
metal::float4(0.038924735f,0.0747797713f,0.0918550342f,0.555936635f),
metal::float4(0.0368851721f,0.0758373216f,0.0949521437f,0.391720772f),
metal::float4(0.0369143188f,0.0758222044f,0.0949078798f,0.394067675f),
metal::float4(0.0388145223f,0.0748369172f,0.0920223892f,0.547062755f),
metal::float4(0.0397716239f,0.0743406415f,0.0905690193f,0.62412405f),
metal::float4(0.0372246765f,0.0756612793f,0.0944366008f,0.419055998f),
metal::float4(0.0351883247f,0.0767171681f,0.0975288376f,0.255098641f),
metal::float4(0.0344033763f,0.0771241784f,0.0987207964f,0.191898361f),
metal::float4(0.0388766006f,0.0748047307f,0.0919281244f,0.552061081f),
metal::float4(0.0367972553f,0.0758829117f,0.0950856507f,0.384641975f),
metal::float4(0.0371479243f,0.0757010803f,0.0945531502f,0.412876338f),
metal::float4(0.0332660265f,0.0777139142f,0.100447878f,0.100324273f),
metal::float4(0.040482454f,0.0739720613f,0.089489609f,0.681357086f),
metal::float4(0.0362140238f,0.0761853233f,0.0959712937f,0.337683111f),
metal::float4(0.0365276895f,0.0760226846f,0.0954949856f,0.362937838f),
metal::float4(0.0345544778f,0.0770458281f,0.0984913483f,0.20406431f),
metal::float4(0.036369063f,0.0761049315f,0.0957358629f,0.350166082f),
metal::float4(0.0409931466f,0.0737072602f,0.0887141079f,0.722475708f),
metal::float4(0.0389325917f,0.0747756958f,0.0918430984f,0.556569397f),
metal::float4(0.0394616015f,0.0745013952f,0.0910397917f,0.599162698f),
metal::float4(0.0379561707f,0.0752819926f,0.0933258086f,0.47795254f),
metal::float4(0.0415346622f,0.0734264702f,0.0878918022f,0.766076028f),
metal::float4(0.0351019427f,0.076761961f,0.0976600125f,0.248143479f),
metal::float4(0.0368232317f,0.075869441f,0.0950461999f,0.386733651f),
metal::float4(0.0401796252f,0.0741290897f,0.0899494588f,0.656974554f),
metal::float4(0.0389116965f,0.0747865289f,0.0918748304f,0.554886818f),
metal::float4(0.0346577391f,0.0769922882f,0.0983345434f,0.212378398f),
metal::float4(0.0396865755f,0.0743847415f,0.0906981602f,0.617276728f),
metal::float4(0.0408118926f,0.0738012418f,0.0889893472f,0.707881927f),
metal::float4(0.0348481536f,0.0768935531f,0.0980453938f,0.227709487f),
metal::float4(0.0408125669f,0.0738008916f,0.0889883265f,0.707935929f),
metal::float4(0.035859473f,0.0763691664f,0.0965096876f,0.309136301f),
metal::float4(0.0369737595f,0.0757913888f,0.0948176235f,0.39885354f),
metal::float4(0.0360777341f,0.0762559921f,0.0961782485f,0.326709688f),
metal::float4(0.0374356508f,0.0755518898f,0.0941162333f,0.436042666f),
metal::float4(0.0377658568f,0.075380668f,0.0936148092f,0.462629318f),
metal::float4(0.0389595367f,0.074761726f,0.0918021873f,0.558738708f),
metal::float4(0.0338064395f,0.0774336979f,0.0996272564f,0.143835798f),
metal::float4(0.0390030593f,0.0747391582f,0.0917360932f,0.562243223f),
metal::float4(0.0360343084f,0.0762785077f,0.0962442011f,0.323213041f),
metal::float4(0.0357052013f,0.0764491558f,0.0967439488f,0.29671517f),
metal::float4(0.0403240696f,0.074054189f,0.0897301137f,0.668604434f),
metal::float4(0.0389230996f,0.0747806206f,0.0918575153f,0.555805087f),
metal::float4(0.0379402563f,0.0752902403f,0.0933499783f,0.476671219f),
metal::float4(0.0372152813f,0.0756661519f,0.0944508687f,0.418299556f),
metal::float4(0.0383510962f,0.0750772133f,0.0927261114f,0.509750009f),
metal::float4(0.0403799638f,0.0740252063f,0.0896452367f,0.673104823f),
metal::float4(0.0396465957f,0.074405469f,0.0907588676f,0.61405766f),
metal::float4(0.0348605216f,0.0768871382f,0.0980266184f,0.228705332f),
metal::float4(0.0360053927f,0.0762934983f,0.0962880999f,0.320885241f),
metal::float4(0.0369186476f,0.0758199617f,0.0949013159f,0.394415855f),
metal::float4(0.0371769704f,0.0756860152f,0.0945090428f,0.415215015f),
metal::float4(0.0390075445f,0.0747368336f,0.0917292833f,0.56260401f),
metal::float4(0.0408248603f,0.0737945214f,0.0889696553f,0.708925843f),
metal::float4(0.04061912f,0.0739011988f,0.0892820805f,0.69236052f),
metal::float4(0.0400985554f,0.0741711259f,0.0900725648f,0.650447071f),
metal::float4(0.0340465456f,0.0773091987f,0.0992626548f,0.163167894f),
metal::float4(0.0357645079f,0.0764184073f,0.0966538936f,0.301490009f),
metal::float4(0.0420156196f,0.0731770918f,0.0871614665f,0.804800153f),
metal::float4(0.0330759436f,0.0778124779f,0.100736529f,0.0850196853f),
metal::float4(0.0363470316f,0.0761163533f,0.095769316f,0.348392218f),
metal::float4(0.0374945477f,0.0755213499f,0.0940267965f,0.440784752f),
metal::float4(0.0344763286f,0.0770863518f,0.0986100137f,0.197772056f),
metal::float4(0.0339744613f,0.0773465782f,0.0993721113f,0.1573641f),
metal::float4(0.0365028828f,0.0760355443f,0.0955326632f,0.360940456f),
metal::float4(0.0410212353f,0.0736926943f,0.0886714533f,0.724737227f),
metal::float4(0.0371890627f,0.0756797493f,0.0944906771f,0.416188598f),
metal::float4(0.0414782949f,0.0734557062f,0.0879774019f,0.761537313f),
metal::float4(0.0359250344f,0.0763351694f,0.0964101329f,0.314414978f),
metal::float4(0.041197747f,0.0736011714f,0.0884034187f,0.738949001f),
metal::float4(0.0334379263f,0.0776247829f,0.100186847f,0.114164785f),
metal::float4(0.0343516432f,0.0771510005f,0.0987993553f,0.187732965f),
metal::float4(0.0353366733f,0.0766402483f,0.0973035693f,0.267042935f),
metal::float4(0.0341034345f,0.0772797018f,0.0991762653f,0.167748392f),
metal::float4(0.0410177335f,0.0736945122f,0.088676773f,0.724454999f),
metal::float4(0.0349665023f,0.0768321902f,0.0978656858f,0.237238407f),
metal::float4(0.0397408642f,0.0743565932f,0.0906157196f,0.621647716f),
metal::float4(0.0422240756f,0.0730689988f,0.0868449211f,0.821584165f),
metal::float4(0.0383685119f,0.0750681832f,0.0926996619f,0.511152267f),
metal::float4(0.0361436382f,0.0762218237f,0.0960781723f,0.332015961f),
metal::float4(0.0384756811f,0.0750126168f,0.0925369263f,0.519780993f),
metal::float4(0.0394680984f,0.0744980276f,0.0910299271f,0.599685788f),
metal::float4(0.0383268371f,0.0750897899f,0.0927629545f,0.507796645f),
metal::float4(0.0356994383f,0.0764521435f,0.0967527032f,0.296251059f),
metal::float4(0.0349178091f,0.0768574327f,0.0979396254f,0.233317822f),
metal::float4(0.0351652279f,0.0767291412f,0.097563915f,0.253238887f),
metal::float4(0.0348718315f,0.0768812746f,0.0980094448f,0.229615897f),
metal::float4(0.0347366109f,0.076951392f,0.0982147753f,0.218728781f),
metal::float4(0.0373963453f,0.0755722672f,0.0941759199f,0.432878047f),
metal::float4(0.0367035568f,0.0759314895f,0.095227927f,0.377097994f),
metal::float4(0.0371894538f,0.0756795481f,0.0944900885f,0.416220129f),
metal::float4(0.0407469235f,0.0738349333f,0.0890880078f,0.702650785f),
metal::float4(0.03937966f,0.0745438859f,0.0911642164f,0.592565179f),
metal::float4(0.0409787707f,0.0737147182f,0.0887359381f,0.721317947f),
metal::float4(0.0432332642f,0.0725457221f,0.0853124484f,0.902839363f),
metal::float4(0.0384967104f,0.0750017092f,0.0925049931f,0.521474123f),
metal::float4(0.036612384f,0.0759787709f,0.0953663737f,0.369757175f),
metal::float4(0.0362449475f,0.0761692896f,0.0959243402f,0.340172797f),
metal::float4(0.0424781255f,0.0729372725f,0.0864591449f,0.842039049f),
metal::float4(0.0429168716f,0.0727097765f,0.0857928991f,0.877364695f),
metal::float4(0.0390141681f,0.0747333989f,0.091719225f,0.563137352f),
metal::float4(0.0341673419f,0.0772465691f,0.0990792215f,0.172893763f),
metal::float4(0.0408268124f,0.0737935081f,0.08896669f,0.709082961f),
metal::float4(0.0387192033f,0.0748863444f,0.0921671316f,0.539388299f),
metal::float4(0.0359647907f,0.0763145536f,0.0963497609f,0.317616045f),
metal::float4(0.0363984667f,0.0760896876f,0.095691219f,0.3525334f),
metal::float4(0.0350081921f,0.0768105686f,0.0978023708f,0.240595102f),
metal::float4(0.0417872816f,0.073295489f,0.0875082016f,0.786415637f),
metal::float4(0.0350300297f,0.0767992511f,0.0977692157f,0.242353246f),
metal::float4(0.040381819f,0.0740242451f,0.0896424204f,0.67325449f),
metal::float4(0.0364647023f,0.0760553405f,0.0955906361f,0.357866406f),
metal::float4(0.0415667519f,0.0734098405f,0.0878430828f,0.768659472f),
metal::float4(0.0401160829f,0.0741620362f,0.0900459439f,0.651858509f),
metal::float4(0.0412573665f,0.0735702589f,0.0883128941f,0.743749142f),
metal::float4(0.0359585471f,0.0763177946f,0.096359238f,0.317113221f),
metal::float4(0.0353619978f,0.0766271129f,0.0972651169f,0.269081771f),
metal::float4(0.0377524793f,0.0753876045f,0.0936351195f,0.461552352f),
metal::float4(0.0357220247f,0.0764404312f,0.0967184007f,0.298069775f),
metal::float4(0.0405992568f,0.073911503f,0.0893122405f,0.690761447f),
metal::float4(0.0358482786f,0.0763749704f,0.0965266898f,0.3082349f),
metal::float4(0.0344685391f,0.07709039f,0.0986218452f,0.197144657f),
metal::float4(0.0369833261f,0.0757864267f,0.0948030949f,0.399623752f),
metal::float4(0.0395296738f,0.0744661018f,0.0909364223f,0.604643583f),
metal::float4(0.0361397378f,0.0762238428f,0.096084103f,0.331701785f),
metal::float4(0.0442401133f,0.072023645f,0.0837835297f,0.983905971f),
metal::float4(0.0388438851f,0.0748216957f,0.0919778049f,0.549426913f),
metal::float4(0.0339027755f,0.0773837492f,0.0994809642f,0.151592299f),
metal::float4(0.0335637815f,0.0775595233f,0.0999957398f,0.124297917f),
metal::float4(0.0417826176f,0.0732979029f,0.0875152871f,0.786039829f),
metal::float4(0.035930112f,0.0763325393f,0.0964024216f,0.314823717f),
metal::float4(0.0422778577f,0.0730411112f,0.0867632478f,0.825914502f),
metal::float4(0.0329968482f,0.0778534934f,0.100856639f,0.0786510184f),
metal::float4(0.0383369625f,0.0750845373f,0.0927475691f,0.508612156f),
metal::float4(0.0384413898f,0.0750303939f,0.0925889984f,0.517020166f),
metal::float4(0.0366466679f,0.0759609938f,0.0953143165f,0.372517526f),
metal::float4(0.0332189426f,0.0777383298f,0.100519381f,0.0965332389f),
metal::float4(0.0362581909f,0.0761624202f,0.0959042311f,0.341239035f),
metal::float4(0.0371220373f,0.0757144988f,0.0945924595f,0.410792083f),
metal::float4(0.0351551026f,0.0767343938f,0.0975792855f,0.252423853f),
metal::float4(0.0383743718f,0.0750651434f,0.0926907659f,0.511624157f),
metal::float4(0.0383428112f,0.0750815123f,0.092738688f,0.509082973f),
metal::float4(0.0408084989f,0.0738030076f,0.088994503f,0.707608461f),
metal::float4(0.0369965658f,0.0757795647f,0.0947829932f,0.400689483f),
metal::float4(0.0370503403f,0.0757516772f,0.0947013348f,0.405019313f),
metal::float4(0.0382025354f,0.0751542449f,0.0929517075f,0.497788548f),
metal::float4(0.0369416252f,0.0758080482f,0.0948664173f,0.396266073f),
metal::float4(0.0335357264f,0.0775740743f,0.100038342f,0.122038946f),
metal::float4(0.0392849632f,0.0745929852f,0.0913080126f,0.584940672f),
metal::float4(0.0387963578f,0.0748463348f,0.0920499712f,0.545600414f),
metal::float4(0.0421929061f,0.0730851591f,0.0868922472f,0.819074512f),
metal::float4(0.0369778648f,0.0757892579f,0.0948113874f,0.399183989f),
metal::float4(0.0413921922f,0.0735003501f,0.0881081522f,0.754604757f),
metal::float4(0.0351508111f,0.0767366216f,0.0975858048f,0.252078116f),
metal::float4(0.0383377336f,0.0750841424f,0.0927464068f,0.508674204f),
metal::float4(0.0424231924f,0.0729657561f,0.0865425617f,0.837616086f),
metal::float4(0.0378194973f,0.075352855f,0.093533352f,0.46694833f),
metal::float4(0.0420222469f,0.0731736571f,0.0871514007f,0.805333972f),
metal::float4(0.0406288616f,0.0738961473f,0.0892672837f,0.693145037f),
metal::float4(0.0432305411f,0.0725471303f,0.0853165835f,0.90261972f),
metal::float4(0.0378725044f,0.0753253698f,0.0934528634f,0.471216142f),
metal::float4(0.0343415141f,0.0771562532f,0.0988147333f,0.186917439f),
metal::float4(0.0338361412f,0.0774182975f,0.0995821506f,0.146227285f),
metal::float4(0.0425884053f,0.0728800893f,0.0862916782f,0.850918293f),
metal::float4(0.0366704427f,0.0759486631f,0.0952782184f,0.374431729f),
metal::float4(0.0352166593f,0.0767024755f,0.0974858105f,0.257380128f),
metal::float4(0.0412748978f,0.0735611692f,0.0882862657f,0.74516058f),
metal::float4(0.0385360643f,0.074981302f,0.0924452394f,0.524642646f),
metal::float4(0.043703571f,0.0723018572f,0.0845982805f,0.940706134f),
metal::float4(0.0406943224f,0.0738622099f,0.089167878f,0.698415518f),
metal::float4(0.0358533487f,0.0763723403f,0.0965189859f,0.308643162f),
metal::float4(0.0375159793f,0.0755102336f,0.0939942524f,0.442510337f),
metal::float4(0.037994463f,0.0752621368f,0.0932676643f,0.48103559f),
metal::float4(0.0415192097f,0.073434487f,0.0879152715f,0.764831483f),
metal::float4(0.0339039452f,0.0773831457f,0.099479191f,0.151686355f),
metal::float4(0.0363668986f,0.0761060566f,0.095739156f,0.349991769f),
metal::float4(0.0419127569f,0.073230423f,0.0873176605f,0.796518207f),
metal::float4(0.0333946794f,0.0776472092f,0.100252524f,0.110682495f),
metal::float4(0.0336245596f,0.0775280073f,0.099903442f,0.129191637f),
metal::float4(0.0418449491f,0.0732655823f,0.0874206349f,0.79105866f),
metal::float4(0.0354672f,0.0765725672f,0.0971053615f,0.277552307f),
metal::float4(0.0407231674f,0.0738472492f,0.0891240835f,0.700737953f),
metal::float4(0.0345336162f,0.0770566463f,0.0985230207f,0.202384561f),
metal::float4(0.0418055952f,0.0732859895f,0.0874803886f,0.787890077f),
metal::float4(0.0373503752f,0.075596109f,0.0942457244f,0.429176629f),
metal::float4(0.0403872766f,0.0740214139f,0.0896341354f,0.673693776f),
metal::float4(0.0373959541f,0.0755724683f,0.0941765085f,0.432846576f),
metal::float4(0.0346415378f,0.077000685f,0.0983591452f,0.211073756f),
metal::float4(0.0393707007f,0.0745485276f,0.0911778286f,0.591843665f),
metal::float4(0.0387223139f,0.0748847276f,0.0921624079f,0.539638996f),
metal::float4(0.032572519f,0.078073509f,0.101500988f,0.0444861427f),
metal::float4(0.0388275348f,0.0748301744f,0.0920026302f,0.548110485f),
metal::float4(0.0367362797f,0.0759145245f,0.095178239f,0.379732788f),
metal::float4(0.0359979011f,0.0762973875f,0.0962994844f,0.320281804f),
metal::float4(0.0398507416f,0.0742996186f,0.0904488713f,0.630494475f),
metal::float4(0.0376418307f,0.0754449815f,0.0938031375f,0.452643514f),
metal::float4(0.0334788412f,0.0776035637f,0.100124724f,0.11745894f),
metal::float4(0.0360789523f,0.0762553588f,0.0961764082f,0.326807588f),
metal::float4(0.0383782573f,0.0750631317f,0.092684865f,0.511936843f),
metal::float4(0.0412456766f,0.0735763162f,0.0883306339f,0.742808044f),
metal::float4(0.0340664163f,0.0772988945f,0.0992324725f,0.164767921f),
metal::float4(0.0352922566f,0.076663278f,0.0973710194f,0.263466567f),
metal::float4(0.0378331393f,0.0753457844f,0.0935126394f,0.468046606f),
metal::float4(0.0424321517f,0.0729611069f,0.0865289494f,0.8383376f),
metal::float4(0.0342608504f,0.0771980807f,0.0989372283f,0.180422723f),
metal::float4(0.0351593792f,0.0767321736f,0.0975727886f,0.25276807f),
metal::float4(0.0372303613f,0.0756583363f,0.0944279656f,0.419513792f),
metal::float4(0.042014841f,0.0731774941f,0.0871626437f,0.804737568f),
metal::float4(0.0403510481f,0.0740401968f,0.089689143f,0.670776844f),
metal::float4(0.0380260162f,0.0752457753f,0.0932197496f,0.483576238f),
metal::float4(0.0377330109f,0.0753977001f,0.0936646834f,0.459984809f),
metal::float4(0.0377408043f,0.0753936619f,0.0936528519f,0.460612237f),
metal::float4(0.0358354151f,0.0763816386f,0.0965462178f,0.30719924f),
metal::float4(0.0385138616f,0.0749928132f,0.0924789533f,0.522854984f),
metal::float4(0.0341513716f,0.0772548467f,0.0991034731f,0.171607912f),
metal::float4(0.032933332f,0.077886425f,0.100953087f,0.0735371709f),
metal::float4(0.0385707431f,0.0749633238f,0.0923925713f,0.527435005f),
metal::float4(0.0371251553f,0.075712882f,0.0945877209f,0.411043227f),
metal::float4(0.0336370319f,0.0775215402f,0.0998845026f,0.130195782f),
metal::float4(0.0343130678f,0.0771710053f,0.0988579318f,0.184626937f),
metal::float4(0.0336191058f,0.0775308385f,0.099911727f,0.128752351f),
metal::float4(0.043364577f,0.0724776313f,0.0851130486f,0.913411796f),
metal::float4(0.0361518115f,0.0762175843f,0.0960657671f,0.332673907f),
metal::float4(0.0394061431f,0.0745301545f,0.0911239982f,0.594697595f),
metal::float4(0.0380170569f,0.075250417f,0.0932333544f,0.482854784f),
metal::float4(0.0407547206f,0.0738308877f,0.0890761614f,0.703278661f),
metal::float4(0.0409538262f,0.0737276524f,0.0887738168f,0.719309688f),
metal::float4(0.0428716764f,0.0727332085f,0.0858615264f,0.873725772f),
metal::float4(0.0366599225f,0.0759541169f,0.0952941924f,0.373584688f),
metal::float4(0.038016282f,0.0752508193f,0.093234539f,0.482792228f),
metal::float4(0.0403736457f,0.0740284845f,0.0896548331f,0.672596097f),
metal::float4(0.0344381444f,0.077106148f,0.0986680016f,0.194697529f),
metal::float4(0.0344069786f,0.0771223083f,0.0987153277f,0.192188382f),
metal::float4(0.0416501388f,0.0733665973f,0.0877164602f,0.77537334f),
metal::float4(0.0403685868f,0.0740311071f,0.0896625146f,0.672188818f),
metal::float4(0.0402325988f,0.0741016194f,0.0898690149f,0.661239624f),
metal::float4(0.0358673669f,0.0763650686f,0.0964976996f,0.309771925f),
metal::float4(0.0361713022f,0.0762074739f,0.096036166f,0.334243447f),
metal::float4(0.0397042409f,0.0743755847f,0.0906713381f,0.618698716f),
metal::float4(0.0349610448f,0.0768350139f,0.0978739634f,0.236799121f),
metal::float4(0.0417171493f,0.0733318478f,0.0876146927f,0.780768931f),
metal::float4(0.0342534557f,0.0772019178f,0.0989484563f,0.179827303f),
metal::float4(0.0426445156f,0.0728509948f,0.0862064809f,0.855435848f),
metal::float4(0.0370370969f,0.0757585466f,0.094721444f,0.403953075f),
metal::float4(0.0389880612f,0.0747469366f,0.0917588696f,0.561035514f),
metal::float4(0.034955591f,0.0768378451f,0.0978822559f,0.236359835f),
metal::float4(0.0347845405f,0.0769265369f,0.0981419906f,0.222587794f),
metal::float4(0.0350908004f,0.0767677352f,0.0976769328f,0.247246474f),
metal::float4(0.0424341038f,0.0729600936f,0.0865259841f,0.838494718f),
metal::float4(0.0408018753f,0.0738064423f,0.0890045613f,0.707075119f),
metal::float4(0.0392588712f,0.0746065155f,0.0913476348f,0.582839787f),
metal::float4(0.035247054f,0.0766867176f,0.0974396542f,0.259827197f),
metal::float4(0.0372346491f,0.0756561086f,0.0944214612f,0.419858992f),
metal::float4(0.0424867049f,0.0729328245f,0.0864461213f,0.842729509f),
metal::float4(0.0361288264f,0.0762294978f,0.0961006731f,0.330823213f),
metal::float4(0.0407625139f,0.0738268495f,0.0890643299f,0.703906059f),
metal::float4(0.0367312245f,0.0759171471f,0.0951859206f,0.379325479f),
metal::float4(0.0331565961f,0.0777706578f,0.100614056f,0.0915134549f),
metal::float4(0.0349922217f,0.0768188536f,0.0978266224f,0.239309251f),
metal::float4(0.0353245996f,0.0766465068f,0.0973219052f,0.266070783f),
metal::float4(0.0417237766f,0.0733284131f,0.0876046345f,0.781302273f),
metal::float4(0.0359819345f,0.0763056651f,0.0963237286f,0.318996429f),
metal::float4(0.0355073288f,0.0765517578f,0.0970444232f,0.280783415f),
metal::float4(0.0437912419f,0.0722564012f,0.0844651535f,0.947764814f),
metal::float4(0.0335322171f,0.0775758922f,0.100043669f,0.121756755f),
metal::float4(0.0405832753f,0.073919788f,0.089336507f,0.689474642f),
metal::float4(0.0420039296f,0.0731831491f,0.0871792138f,0.803859055f),
metal::float4(0.0390488505f,0.0747154132f,0.0916665643f,0.565929711f),
metal::float4(0.0425720327f,0.0728885829f,0.0863165408f,0.849600017f),
metal::float4(0.0388933793f,0.0747960284f,0.0919026434f,0.55341202f),
metal::float4(0.0389444195f,0.074769564f,0.0918251425f,0.557521701f),
metal::float4(0.0356191657f,0.0764937699f,0.0968746021f,0.289787829f),
metal::float4(0.0346812829f,0.0769800767f,0.0982987881f,0.21427387f),
metal::float4(0.0390242971f,0.0747281462f,0.0917038471f,0.563952923f),
metal::float4(0.0400689468f,0.0741864741f,0.0901175216f,0.648063481f),
metal::float4(0.0340948664f,0.0772841424f,0.099189274f,0.167058438f),
metal::float4(0.0408459008f,0.0737836137f,0.0889377072f,0.710619926f),
metal::float4(0.0376114398f,0.0754607394f,0.0938492939f,0.450196385f),
metal::float4(0.0368060358f,0.0758783519f,0.0950723141f,0.385348916f),
metal::float4(0.0419427529f,0.0732148737f,0.0872721151f,0.798933327f),
metal::float4(0.0370550193f,0.0757492557f,0.094694227f,0.405396044f),
metal::float4(0.0331055559f,0.0777971223f,0.100691564f,0.0874037594f),
metal::float4(0.0345897228f,0.0770275518f,0.0984378234f,0.206902027f),
metal::float4(0.0410270914f,0.0736896619f,0.0886625648f,0.725208521f),
metal::float4(0.0437698066f,0.07226751f,0.0844976977f,0.94603914f),
metal::float4(0.0364759974f,0.0760494843f,0.0955734849f,0.358776033f),
metal::float4(0.0384261832f,0.0750382766f,0.0926120877f,0.515795827f),
metal::float4(0.0354921483f,0.076559633f,0.0970674753f,0.279561102f),
metal::float4(0.0336136557f,0.0775336623f,0.0999200046f,0.128313556f),
metal::float4(0.0412717871f,0.0735627785f,0.0882909894f,0.744910419f),
metal::float4(0.0387001149f,0.0748962387f,0.0921961218f,0.537851334f),
metal::float4(0.0382204503f,0.075144954f,0.0929245055f,0.499231011f),
metal::float4(0.0431880653f,0.0725691542f,0.0853810906f,0.899199963f),
metal::float4(0.0353101827f,0.0766539797f,0.097343795f,0.264910012f),
metal::float4(0.0356877372f,0.0764582157f,0.0967704728f,0.295308948f),
metal::float4(0.0426472425f,0.0728495792f,0.0862023383f,0.855655432f),
metal::float4(0.0392841846f,0.0745933875f,0.0913091972f,0.584878087f),
metal::float4(0.0377934054f,0.0753663853f,0.0935729742f,0.464847505f),
metal::float4(0.0403806642f,0.0740248412f,0.0896441787f,0.673161447f),
metal::float4(0.0369685143f,0.0757941082f,0.0948255882f,0.398431003f),
metal::float4(0.0373043939f,0.0756199434f,0.0943155438f,0.425474703f),
metal::float4(0.033730939f,0.0774728507f,0.0997419059f,0.137756735f),
metal::float4(0.0375631265f,0.0754857883f,0.0939226598f,0.446306348f),
metal::float4(0.0363029912f,0.0761391893f,0.0958361924f,0.344846368f),
metal::float4(0.035670992f,0.0764668956f,0.0967959017f,0.293960571f),
metal::float4(0.0391053408f,0.0746861249f,0.0915807784f,0.570478201f),
metal::float4(0.0361381695f,0.0762246549f,0.0960864797f,0.331575692f)
};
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
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_19 = {};
    metal::float2 uv_3 = {};
    metal::float2 w = metal::float2(0.355, 0.313);
    metal::float3 glass = {};
    float k_6 = metal::rint(a_8.w);
    c_19 = a_8.xyz;
    if (k_6 == 50.0) {
        metal::float3 _e12 = park_turf(p_42.xz, noise_tex, repeat_samp);
        return _e12;
    }
    if ((k_6 == 66.0) || (k_6 == 65.0)) {
        metal::float2 _e20 = rotate(p_42.xz, 0.13);
        metal::float2 uv_17 = _e20 * 0.24;
        metal::float2 gap_1 = metal::abs(metal::fract(uv_17) - metal::float2(0.5));
        float _e34 = curb_line(metal::min(gap_1.x, gap_1.y), 0.009, fp_6 * 0.24);
        metal::float3 _e35 = c_19;
        float _e37 = noise(metal::floor(uv_17), noise_tex, repeat_samp);
        float _e45 = noise(p_42.xz * 1.35, noise_tex, repeat_samp);
        return _e35 * (((0.93 + (0.09 * _e37)) + (0.05 * _e45)) - ((0.23 * _e34) * (1.0 - metal::smoothstep(0.15, 1.6, fp_6))));
    }
    if (k_6 == 67.0) {
        metal::float2 _e63 = rotate(p_42.xz, 0.06);
        uv_3 = _e63 * metal::float2(1.14, 2.6);
        float _e71 = uv_3.y;
        float _e77 = uv_3.x;
        uv_3.x = _e77 + (0.5 * metal::fmod(metal::floor(_e71), 2.0));
        metal::float2 _e79 = uv_3;
        metal::float2 gap_2 = metal::abs(metal::fract(_e79 + metal::float2(0.5)) - metal::float2(0.5));
        metal::float3 _e88 = c_19;
        metal::float2 _e89 = uv_3;
        float _e91 = noise(metal::floor(_e89), noise_tex, repeat_samp);
        float _e100 = curb_line(metal::min(gap_2.x, gap_2.y), 0.042, fp_6);
        return _e88 * ((0.83 + (0.27 * _e91)) - ((0.28 * _e100) * (1.0 - metal::smoothstep(0.1, 0.65, fp_6))));
    }
    if (k_6 == 48.0) {
        float _e116 = noise(p_42.xz * 13.0, noise_tex, repeat_samp);
        float grain_2 = metal::mix(_e116, 0.5, metal::smoothstep(0.026, 0.15, fp_6));
        metal::float3 _e122 = c_19;
        float _e126 = noise(p_42.xz * 0.36, noise_tex, repeat_samp);
        return _e122 * ((0.79 + (0.24 * _e126)) + (0.19 * grain_2));
    }
    if (k_6 == 46.0) {
        metal::float2 _e139 = rotate(p_42.xz, 0.25);
        metal::float2 uv_18 = _e139 * metal::float2(0.74, 1.57);
        metal::float2 joint_1 = metal::abs(metal::fract(uv_18) - metal::float2(0.5));
        float _e152 = noise(p_42.xz * 1.46, noise_tex, repeat_samp);
        float _e157 = curb_line(metal::min(joint_1.x, joint_1.y), 0.036, fp_6);
        float _e161 = noise(metal::floor(uv_18) * 0.28, noise_tex, repeat_samp);
        metal::float3 _e162 = c_19;
        return _e162 * (((0.84 + (0.28 * _e161)) + (0.19 * (_e152 - 0.5))) - ((0.28 * _e157) * (1.0 - metal::smoothstep(0.25, 1.0, fp_6))));
    }
    if ((k_6 >= 24.0) && (k_6 <= 28.0)) {
        metal::float3 _e187 = c_19;
        metal::float3 _e188 = district_road(k_6, _e187, p_42, fp_6, noise_tex, repeat_samp);
        return _e188;
    }
    if (k_6 == 31.0) {
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_42.xz * 0.092) + metal::float2(_e197 * 0.094, -(_e203) * 0.15), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_42.xz, 0.63);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413) - metal::float2(_e218 * 0.28, 0.0), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::float3((_e209 - 0.5) * 0.285, 1.0, (_e224 - 0.5) * 0.153));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041 + (0.122 * metal::pow(1.0 - _e262, 3.0));
        float wall_2 = metal::smoothstep(0.76, 1.0, metal::abs(a_8.y));
        bool _e285 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::float3(0.031, 0.017, 0.039) : metal::float3(0.014, 0.077, 0.071);
        bool _e302 = period_has(PERIOD_LIT_WATER, g);
        float _e307 = water_light(light_1);
        bool _e309 = period_has(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun(g);
        return (((river * ((0.72 + (0.43 * _e209)) + (0.19 * _e224))) * metal::mix(0.23, 1.0, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107 : 0.0))) * (_e312 ? 1.0 : (_e309 ? _e307 : 1.0)))) * (1.0 - (0.46 * wall_2));
    }
    float near_2 = 1.0 - metal::smoothstep(0.35, 1.8, fp_6);
    if (((k_6 >= 1.0) && (k_6 <= 5.0)) && (metal::abs(n_12.y) < 0.58)) {
        metal::float2 tangent = metal::normalize(metal::float2(n_12.z, -(n_12.x)) + metal::float2(0.00001));
        float u_7 = metal::dot(p_42.xz, tangent);
        metal::float2 pitch_2 = (k_6 == 3.0) ? metal::float2(4.25, 3.19) : metal::float2(2.45, 3.63);
        float _e366 = curb_line(metal::fract((p_42.y / 14.3) + 0.028) - 0.5, 0.058, fp_6 / 14.3);
        float _e379 = curb_line(metal::fract(u_7 / (pitch_2.x * 2.0)) - 0.5, 0.071, fp_6 / (pitch_2.x * 2.0));
        metal::float2 cells_1 = metal::float2(u_7, p_42.y) / pitch_2;
        metal::float2 panes = metal::abs(metal::fract(cells_1) - metal::float2(0.5));
        if (k_6 == 2.0) {
            w = metal::float2(0.332, 0.31);
        }
        if (k_6 == 3.0) {
            w = metal::float2(0.211, 0.246);
        }
        if (k_6 == 4.0) {
            w = metal::float2(0.286, 0.32);
        }
        if (k_6 == 5.0) {
            w = metal::float2(0.401, 0.362);
        }
        metal::float3 masonry = (k_6 == 3.0) ? metal::float3(0.36, 0.179, 0.111) : metal::float3(0.35, 0.338, 0.3);
        metal::float3 _e423 = c_19;
        c_19 = metal::mix(_e423, masonry, (k_6 == 5.0) ? 0.31 : 0.59);
        metal::float2 aa_1 = metal::clamp(metal::float2(0.55 * fp_6) / pitch_2, metal::float2(0.005), metal::float2(0.45));
        metal::float2 _e439 = w;
        metal::float2 _e441 = w;
        metal::float2 band_2 = metal::float2(1.0) - metal::smoothstep(_e439 - aa_1, _e441 + aa_1, panes);
        float fade_1 = metal::smoothstep(0.75, 3.8, fp_6);
        float _e454 = w.x;
        float _e456 = w.y;
        float mask_1 = metal::mix(band_2.x * band_2.y, (_e454 * _e456) * 4.0, fade_1);
        metal::float4 _e463 = g.origin;
        metal::float4 _e468 = g.eye;
        metal::float3 dir_2 = metal::reflect(metal::normalize((p_42 - _e463.xyz) - _e468.xyz), n_12);
        metal::float4 _e475 = g.sun;
        float _e478 = sat(metal::dot(n_12, _e475.xyz));
        bool _e481 = no_direct_sun(g);
        float exposure_3 = _e481 ? 0.0 : (_e478 * light_1);
        metal::float3 _e483 = window_sky(p_42, dir_2, exposure_3, g, noise_tex, repeat_samp, twilight_map);
        float _e485 = noise(metal::floor(cells_1), noise_tex, repeat_samp);
        float room = metal::mix(_e485, 0.5, fade_1);
        float _e496 = noise(metal::floor(cells_1 * metal::float2(0.25, 0.5)) + metal::float2(k_6, 12.0), noise_tex, repeat_samp);
        metal::float4 towerValue = towerLut[(int(k_6) - 1)*256 + (int(metal::floor(cells_1.y)) & 255)]; float _e502 = towerValue.w;
        float lamps = metal::smoothstep(0.589, 0.78, ((0.68 * room) + (0.23 * _e496)) + (0.21 * _e502));
        float _e517 = g.sun.w;
        float lit_5 = (1.0 - _e517) * metal::mix(lamps, 0.166, fade_1);
        metal::float3 shade_3 = metal::mix(metal::float3(1.0, 0.436, 0.153), metal::float3(0.7, 0.844, 1.0), metal::smoothstep(0.39, 0.87, _e496 + (0.11 * _e502)));
        float horizonFade = metal::smoothstep(17.0, 102.0, p_42.y);
        metal::float4 _e544 = g.origin;
        metal::float4 _e549 = g.eye;
        metal::float3 view = metal::normalize((p_42 - _e544.xyz) - _e549.xyz);
        float _e555 = sat(metal::abs(metal::dot(n_12, view)));
        float grazing = metal::pow(1.0 - _e555, 3.0);
        metal::float3 coating = towerValue.xyz;
        metal::float3 _e573 = c_19;
        glass = (((coating + (_e573 * 0.083)) * (0.48 + (0.77 * exposure_3))) + (_e483 * (((0.101 + (0.113 * room)) + (0.24 * grazing)) + (0.058 * horizonFade)))) + ((shade_3 * lit_5) * 1.41);
        if ((a_8.w - k_6) > 0.3125) {
            metal::float3 _e603 = c_19;
            glass = (((coating + (_e603 * 0.083)) * (0.52 + (0.53 * exposure_3))) + (_e483 * 0.072)) + ((shade_3 * lit_5) * 1.41);
        } else {
            float _e622 = g.optics.x;
            if (((_e622 > 0.5) && (mask_1 > 0.025)) && (k_6 != 3.0)) {
                metal::float3 _e632 = facade_glass(p_42, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                metal::float3 _e633 = glass;
                glass = metal::mix(_e633, _e632, ((k_6 == 1.0) || (k_6 == 5.0)) ? 0.69 : 0.42) + ((shade_3 * lit_5) * 0.54);
            }
        }
        float _e649 = w.y;
        float _e654 = curb_line(panes.y - _e649, 0.025, fp_6 / pitch_2.y);
        float _e659 = curb_line(panes.x, 0.012, fp_6 / pitch_2.x);
        metal::float3 frame = (k_6 == 4.0) ? metal::float3(0.424, 0.399, 0.342) : metal::float3(0.203, 0.217, 0.231);
        metal::float4 _e673 = g.origin;
        metal::float4 _e678 = g.eye;
        float d_11 = metal::length((p_42 - _e673.xyz) - _e678.xyz);
        metal::float3 _e682 = c_19;
        metal::float3 _e686 = land_radiance(_e682, p_42, n_12, d_11, light_1, 3.5, metal::float3(0.0), g, height_tex);
        metal::float3 _e690 = land_radiance(frame, p_42, n_12, d_11, light_1, 3.5, metal::float3(0.0), g, height_tex);
        metal::float3 _e691 = glass;
        metal::float3 surface_1 = metal::mix(_e686, _e691, mask_1 * (1.0 - (0.26 * _e659))) * (1.0 - (0.22 * _e654));
        metal::float3 frontage = metal::mix(surface_1, _e690, _e379 * ((k_6 == 3.0) ? 0.19 : 0.44)) * (1.0 - (0.27 * _e366));
        float _e727 = noise(metal::floor(cells_1) + metal::float2(0.91), noise_tex, repeat_samp);
        float lobby = (((1.0 - metal::smoothstep(25.0, 38.0, p_42.y)) * mask_1) * near_2) * _e727;
        float _e746 = g.sun.w;
        return (frontage * (0.88 + (0.12 * metal::smoothstep(23.0, 85.0, p_42.y)))) + ((metal::float3(0.355, 0.195, 0.068) * lobby) * (1.0 - _e746));
    } else {
        if (((((k_6 == 6.0) || (k_6 == 12.0)) || (k_6 == 11.0)) || (k_6 == 7.0)) || (k_6 == 19.0)) {
            float _e768 = noise(p_42.xz * 0.43, noise_tex, repeat_samp);
            metal::float2 scale = (k_6 == 12.0) ? metal::float2(2.82, 3.21) : metal::float2(0.72, 1.35);
            metal::float2 gap_3 = metal::abs(metal::fract(p_42.xz * scale) - metal::float2(0.5));
            float _e795 = curb_line(metal::min(gap_3.x, gap_3.y), 0.038, fp_6);
            metal::float3 _e798 = c_19;
            c_19 = _e798 * ((0.86 + (0.19 * _e768)) - ((0.25 * near_2) * _e795));
            if ((k_6 == 6.0) && (n_12.y > 0.85)) {
                metal::float2 panels = metal::abs(metal::fract((p_42.xz + metal::float2(p_42.y, 0.0)) / metal::float2(3.77, 7.55)) - metal::float2(0.5));
                float _e826 = curb_line(metal::min(panels.x, panels.y), 0.052, fp_6 * 0.23);
                float _e840 = noise(metal::floor((p_42.xz + metal::float2(p_42.y, 0.0)) / metal::float2(3.77, 7.55)) + metal::float2(0.13), noise_tex, repeat_samp);
                float _e846 = noise(p_42.xz * 0.23, noise_tex, repeat_samp);
                float _e852 = noise(p_42.xz * 0.064, noise_tex, repeat_samp);
                float stain = metal::smoothstep(0.54, 0.86, (_e846 * 0.54) + (_e852 * 0.46));
                float _e860 = noise(p_42.xz * 0.069, noise_tex, repeat_samp);
                metal::float3 _e879 = c_19;
                c_19 = _e879 * (((((0.67 + (0.26 * _e860)) + (0.17 * _e768)) - (0.29 * _e826)) + (0.28 * (_e840 - 0.5))) - (0.27 * stain));
                metal::float3 _e881 = c_19;
                metal::float3 _e882 = c_19;
                float _e895 = noise(metal::float2(metal::floor(p_42.y * 0.51), 0.2), noise_tex, repeat_samp);
                c_19 = metal::mix(_e881, _e882.zyx * metal::float3(1.26, 1.09, 0.81), 0.53 * _e895);
            }
            if (k_6 == 19.0) {
                metal::float2 uv_19 = metal::abs(metal::fract(p_42.xz / metal::float2(2.96, 12.8)) - metal::float2(0.5));
                float _e917 = curb_line(uv_19.x, 0.028, fp_6 / 3.0);
                metal::float3 _e924 = c_19;
                c_19 = _e924 + ((metal::float3(0.63) * _e917) * metal::smoothstep(0.15, 0.21, uv_19.y));
            }
            if (k_6 == 11.0) {
                metal::float3 _e932 = c_19;
                c_19 = _e932 + metal::float3(0.021, 0.052, 0.085);
            }
        } else {
            if (k_6 == 23.0) {
                metal::float3 _e936 = c_19;
                float _e952 = curb_line(metal::fract((p_42.x + p_42.z) * 0.54) - 0.5, 0.063, fp_6 * 0.54);
                c_19 = metal::mix(_e936, metal::float3(0.039, 0.091, 0.137), 0.61 * (1.0 - _e952));
            } else {
                if (((k_6 == 13.0) || (k_6 == 20.0)) || (k_6 == 21.0)) {
                    metal::float3 _e966 = c_19;
                    float _e977 = g.sun.w;
                    c_19 = ((k_6 != 13.0) ? metal::float3(1.0, 0.22, 0.07) : _e966) * (1.0 + (2.7 * (1.0 - _e977)));
                } else {
                    if (((k_6 == 14.0) || (k_6 == 18.0)) || (k_6 == 22.0)) {
                        if ((k_6 == 14.0) && (n_12.y > 0.8)) {
                            metal::float2 louver = metal::abs(metal::fract(p_42.xz * 0.237) - metal::float2(0.5));
                            float _e1010 = noise(p_42.xz * 0.128, noise_tex, repeat_samp);
                            float _e1021 = curb_line(metal::length(louver) - 0.24, 0.097, fp_6 * 0.237);
                            metal::float3 _e1025 = c_19;
                            c_19 = _e1025 * ((0.76 + (0.21 * _e1010)) - (0.43 * _e1021));
                        } else {
                            float _e1038 = curb_line(metal::fract(p_42.y * 2.7) - 0.5, 0.11, fp_6 * 2.7);
                            metal::float3 _e1042 = c_19;
                            c_19 = _e1042 * (1.0 - ((0.19 * near_2) * _e1038));
                        }
                    } else {
                        if (((k_6 == 30.0) || (k_6 == 9.0)) || (k_6 == 16.0)) {
                            float _e1060 = noise((p_42.xz * 0.44) + metal::float2(p_42.y * 0.24), noise_tex, repeat_samp);
                            float _e1069 = noise((p_42.xz * 0.96) - metal::float2(p_42.y * 0.31), noise_tex, repeat_samp);
                            float _e1073 = noise(p_42.xz * 0.061, noise_tex, repeat_samp);
                            metal::float3 _e1082 = c_19;
                            c_19 = _e1082 * ((0.53 + (0.63 * _e1060)) + ((0.28 * _e1069) * near_2));
                            if (k_6 == 30.0) {
                                metal::float3 _e1095 = c_19;
                                c_19 = _e1095 * metal::mix(metal::float3(0.61, 0.72, 0.79), metal::float3(1.25, 1.0, 0.72), _e1073);
                                float _e1100 = sat(n_12.y + 0.18);
                                metal::float3 _e1105 = c_19;
                                c_19 = _e1105 * (0.64 + (0.36 * _e1100));
                            }
                        } else {
                            if (k_6 == 29.0) {
                                metal::float3 _e1109 = c_19;
                                c_19 = metal::mix(_e1109, metal::float3(0.015, 0.046, 0.069), metal::smoothstep(0.06, 0.49, metal::abs(n_12.y)) * (1.0 - metal::smoothstep(0.74, 0.99, metal::abs(n_12.y))));
                            } else {
                                float _e1137 = curb_line(metal::fract(p_42.y * 0.193) - 0.5, 0.036, fp_6 * 0.193);
                                float _e1141 = noise(p_42.xz * 0.23, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85 + (0.16 * _e1141)) - ((0.21 * _e1137) * (1.0 - metal::abs(n_12.y))));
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
    metal::float2 span_1 = metal::float2(1.44, 0.68);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71) ? p_43.xz : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0) || (k_2 == 44.0)) {
        metal::float2 wood = (k_2 == 44.0) ? q_18.yx : q_18;
        float spacing_1 = (k_2 == 44.0) ? 0.208 : 0.169;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5);
        float fade_2 = 1.0 - metal::smoothstep(0.17, 0.87, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405, 0.495, offset_3);
        float bevel = 1.0 - metal::smoothstep(0.013, 0.061, metal::abs(offset_3 - 0.376));
        float _e62 = noise(wood * metal::float2(45.0, 1.73), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1, wood.y * 0.2), noise_tex, repeat_samp);
        float board = _e72 - 0.5;
        float _e79 = noise(wood * metal::float2(0.94, 0.27), noise_tex, repeat_samp);
        float wear = _e79 - 0.5;
        return colour * ((1.0 + (0.094 * wear)) + (fade_2 * ((((0.15 * board) - (0.36 * gap_4)) + (0.124 * bevel)) + (0.13 * fibre))));
    }
    if (k_2 == 45.0) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999) ? ((metal::abs(n_13.x) > 0.001) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515) - 0.5);
        float fold = 1.0 - metal::smoothstep(0.01, 0.054, rib);
        float gleam = 1.0 - metal::smoothstep(0.01, 0.044, metal::abs(rib - 0.057));
        float _e136 = noise(p_43.xz * 0.13, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27), 0.32), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135, 0.147, 0.143), 0.24 + (0.38 * _e143));
        float _e160 = noise(p_43.xz * 0.4, noise_tex, repeat_samp);
        return patina * (((0.79 + (0.21 * _e136)) + (0.14 * _e160)) + (((0.28 * gleam) - (0.52 * fold)) * (1.0 - metal::smoothstep(0.04, 0.275, fp_7))));
    }
    if (k_2 == 42.0) {
        float fins = metal::cos(q_18.y * 29.4) * (1.0 - metal::smoothstep(0.04, 0.21, fp_7));
        return colour * (0.78 + (0.46 * fins));
    }
    if (k_2 == 39.0) {
        span_1 = metal::float2(2.7, 1.65);
    }
    if (k_2 == 40.0) {
        span_1 = metal::float2(0.356, 0.132);
    }
    if (k_2 == 41.0) {
        span_1 = metal::float2(0.84, 1.21);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0) || (k_2 == 40.0)) ? ((0.5 * metal::fract(metal::floor(y_5) * 0.5)) * 2.0) : 0.0;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5 - local_4.x) * _e247, (0.5 - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0 - metal::smoothstep(0.23, 0.98, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0) ? 0.008 : 0.019, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0) ? 0.44 : -0.39;
    float _e287 = noise(metal::float2(horizontal * 1.31, q_18.y * 0.078), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);
    float variation_2 = (1.0 + (((0.31 * (_e275 - 0.5)) + (0.084 * (_e290 - 0.5))) * clarity)) + (0.12 * (_e287 - 0.5));
    return colour * (variation_2 + (lime * joint_2));
}

metal::float4 kovik_pane(
    float k_3
) {
    metal::float2 pitch = metal::float2(2.39, 3.36);
    metal::float2 halfPane = metal::float2(0.285, 0.295);
    if (k_3 == 54.0) {
        pitch = metal::float2(2.08, 3.32);
        halfPane = metal::float2(0.282, 0.325);
    }
    if (k_3 == 55.0) {
        pitch = metal::float2(2.66, 3.32);
        halfPane = metal::float2(0.226, 0.283);
    }
    if (k_3 == 57.0) {
        pitch.x = 3.64;
        halfPane = metal::float2(0.385, 0.31);
    }
    if (k_3 == 58.0) {
        pitch = metal::float2(3.24, 4.48);
        halfPane = metal::float2(0.377, 0.35);
    }
    if (k_3 == 59.0) {
        pitch = metal::float2(1.62, 4.06);
        halfPane = metal::float2(0.455, 0.363);
    }
    metal::float2 _e48 = pitch;
    metal::float2 _e49 = halfPane;
    return metal::float4(_e48, _e49);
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
    float u_8 = metal::dot(p_44.xz, metal::normalize(metal::float2(n_14.z, -(n_14.x)) + metal::float2(0.00001)));
    metal::float2 uv_20 = metal::float2(u_8, p_44.y - ((k_4 == 59.0) ? 42.69 : 22.25)) / _e4.xy;
    metal::float2 aa_2 = metal::clamp(metal::float2(0.47 * fp_8) / _e4.xy, metal::float2(0.008), metal::float2(0.405));
    metal::float2 f_7 = metal::abs(metal::fract(uv_20) - metal::float2(0.5));
    metal::float2 cover_1 = metal::float2(1.0) - metal::smoothstep(_e4.zw - aa_2, _e4.zw + aa_2, f_7);
    float mean = (4.0 * _e4.z) * _e4.w;
    float blur = metal::smoothstep(0.64, 3.2, fp_8);
    metal::float2 seed_2 = metal::floor(p_44.xz * 0.014);
    float _e70 = noise(metal::floor(uv_20 * metal::float2((k_4 == 59.0) ? 0.22 : 0.5, 1.0)) + seed_2, noise_tex, repeat_samp);
    float _e76 = noise(metal::floor(uv_20) + metal::float2(311.0, 151.0), noise_tex, repeat_samp);
    float level = metal::smoothstep(0.46, 0.69, (0.71 * _e70) + (0.29 * _e76));
    metal::float3 shade_4 = metal::mix(metal::float3(1.0, 0.512, 0.213), metal::float3(0.52, 0.72, 1.0), metal::smoothstep(0.48, 0.86, _e76) * ((k_4 >= 57.0) ? 0.94 : 0.26));
    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);
    return (metal::mix(shade_4 * level, metal::float3(0.34, 0.227, 0.163), blur) * mask_2) * metal::mix(1.04, 0.21, blur);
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
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float2 tangent_1 = metal::normalize(metal::float2(n_15.z, -(n_15.x)) + metal::float2(0.00001));
    float u_9 = metal::dot(p_45.xz, tangent_1);
    if (k_5 == 60.0) {
        float rib_1 = metal::abs(metal::fract(u_9 * 2.9) - 0.5);
        float seam_2 = metal::abs(metal::fract(p_45.y * 4.6) - 0.5);
        float detail_1 = 1.0 - metal::smoothstep(0.07, 0.38, fp_9);
        float _e45 = noise(metal::floor(metal::float2(u_9 * 2.9, p_45.y * 4.6)), noise_tex, repeat_samp);
        float tile_3 = metal::mix(1.0, ((0.88 + (0.23 * _e45)) - (0.16 * (1.0 - metal::smoothstep(0.02, 0.13, seam_2)))) + (0.1 * metal::smoothstep(0.3, 0.5, rib_1)), detail_1);
        metal::float3 _e67 = land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex);
        return _e67;
    }
    if (k_5 == 59.0) {
        metal::float2 uv_21 = metal::float2(u_9 / 1.62, (p_45.y - 42.69) / 4.06);
        metal::float2 cell_4 = metal::abs(metal::fract(uv_21) - metal::float2(0.5));
        float _e89 = curb_line(0.5 - cell_4.x, 0.029, fp_9 * 0.58);
        float apron_1 = metal::smoothstep(0.36 - metal::min(0.15, fp_9 * 0.21), 0.41 + metal::min(0.15, fp_9 * 0.21), cell_4.y);
        metal::float3 _e105 = facade_glass(p_45, n_15, albedo_2, sun_3, fp_9, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e109 = noise(metal::floor(uv_21) * 0.47, noise_tex, repeat_samp);
        metal::float3 glass_3 = _e105 * (0.93 + (0.15 * _e109));
        float band_3 = metal::mix(metal::max(_e89, apron_1), 0.25, metal::smoothstep(0.32, 2.1, fp_9));
        return metal::mix(glass_3, (glass_3 * 0.46) + (albedo_2 * 0.12), band_3);
    }
    metal::float4 _e127 = kovik_pane(k_5);
    metal::float2 pitch_3 = _e127.xy;
    metal::float2 halfPane_1 = _e127.zw;
    metal::float2 uv_22 = metal::float2(u_9, p_45.y - 22.25) / pitch_3;
    metal::float2 f_8 = metal::abs(metal::fract(uv_22) - metal::float2(0.5));
    metal::float2 aa_3 = metal::clamp(metal::float2(0.47 * fp_9) / pitch_3, metal::float2(0.002), metal::float2(0.39));
    metal::float2 cover_2 = metal::float2(1.0) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);
    metal::float2 surround = metal::float2(1.0) - metal::smoothstep((halfPane_1 + metal::float2(0.038)) - aa_3, (halfPane_1 + metal::float2(0.038)) + aa_3, f_8);
    float avg = (4.0 * halfPane_1.x) * halfPane_1.y;
    float blur_1 = metal::smoothstep(0.49, 2.44, fp_9);
    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
    float casing = metal::mix(surround.x * surround.y, avg + 0.074, blur_1);
    metal::float3 frames = (k_5 >= 57.0) ? metal::float3(0.075, 0.084, 0.085) : metal::float3(0.64, 0.605, 0.518);
    metal::float2 bars = metal::float2(1.0) - metal::smoothstep(metal::float2(0.009) - aa_3, metal::float2(0.017) + aa_3, f_8);
    float wood_1 = metal::max(bars.x, bars.y) * (1.0 - metal::smoothstep(0.07, 0.48, fp_9));
    float lintel = 1.0 - metal::smoothstep(0.01, 0.043 + metal::min(0.2, fp_9 * 0.25), metal::abs(metal::fract(uv_22.y) - 0.168));
    float _e234 = noise(metal::float2(u_9, p_45.y) * 0.28, noise_tex, repeat_samp);
    metal::float3 finish_2 = (albedo_2 * (0.92 + (0.16 * _e234))) * (1.0 - ((0.24 * lintel) * (1.0 - blur_1)));
    metal::float3 _e250 = land_radiance(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex);
    float _e257 = noise(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021), noise_tex, repeat_samp);
    float cell_5 = metal::mix(_e257, 0.5, blur_1);
    metal::float4 _e262 = g.sun;
    float _e265 = sat(metal::dot(n_15, _e262.xyz));
    bool _e268 = no_direct_sun(g);
    float facing = _e268 ? 0.0 : (_e265 * sun_3);
    metal::float3 aperture = (metal::float3(0.02, 0.044, 0.066) * (0.56 + cell_5)) * (1.0 + (facing * 0.35));
    metal::float3 sash = frames * (0.135 + (0.68 * facing));
    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);
}

float condensate(
    metal::float3 p_46,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float d_4 = 0.0;
    metal::float4 pulse = g.pulse;
    float z_1 = p_46.z;
    float x_2 = metal::abs(p_46.x);
    float t_8 = g.eye.w;
    float _e15 = sat((x_2 - 1.15) / 6.54);
    float lip = -4.6 + (_e15 * 6.92);
    float chord = (z_1 - lip) / (7.87 - (6.41 * _e15));
    if (((pulse.x + pulse.y) <= 0.005) && ((((x_2 <= 0.72) || (x_2 > 8.3)) || (chord < -0.13)) || (chord > 1.31))) {
        return 0.0;
    }
    float _e47 = g.aero.x;
    float _e48 = sat(_e47);
    float _e54 = g.engine.w;
    float top_1 = (_e54 >= 0.0) ? 1.0 : -1.0;
    float base_3 = (p_46.y - (0.39 - (0.59 * _e15))) * top_1;
    bool wingHere = ((((((_e48 > 0.006) && (x_2 > 1.03)) && (x_2 < 8.21)) && (chord > -0.35)) && (chord < (0.632 + (0.57 * _e48)))) && (base_3 > (-0.59 - (0.81 * _e48)))) && (base_3 < (0.89 + (2.12 * _e48)));
    float _e100 = g.aero.y;
    float yy = p_46.y + ((z_1 - 1.0) * metal::clamp(_e100, -0.28, 0.28));
    float _e109 = g.aero.z;
    float slip = metal::clamp(_e109, -0.14, 0.14);
    float r_9 = metal::length(metal::float2(p_46.x - (z_1 * slip), yy * 1.18));
    float plume_1 = (z_1 - 4.5) - (3.0 * pulse.z);
    bool shock = (pulse.x + pulse.y) > 0.005;
    bool wake = (((shock && (pulse.y > 0.0)) && (plume_1 > -2.01)) && (plume_1 < 6.01)) && (metal::abs(((r_9 - 5.14) - (0.38 * plume_1)) - (0.83 * pulse.z)) < 3.47);
    float advance = ((1.55 * pulse.z) - (0.68 * pulse.x)) + (0.38 * metal::sin((t_8 * 9.0) + pulse.w));
    float pad_1 = (0.64 * (0.48 + pulse.z)) + (0.555 * (1.58 + (2.48 * pulse.z)));
    float dz_1 = (z_1 + 2.94) - advance;
    bool cone = (((((shock && (pulse.x > 0.0)) && (z_1 < 11.61)) && (r_9 > 0.67)) && (r_9 < 10.4)) && (dz_1 > (((0.94 * r_9) - pad_1) - 0.22))) && (dz_1 < (((1.32 * r_9) + pad_1) + 2.42));
    if ((!(wingHere) && !(wake)) && !(cone)) {
        return 0.0;
    }
    metal::float3 a_14 = metal::float3(p_46.xy, z_1 - (t_8 * 10.0));
    float _e228 = noise3_((a_14 * 0.53) + metal::float3(pulse.w), noise_tex, repeat_samp);
    float _e233 = noise3_((a_14 * 1.39) + metal::float3(_e228), noise_tex, repeat_samp);
    float _e238 = noise3_((a_14 * 3.81) + metal::float3(_e233), noise_tex, repeat_samp);
    float vapor = (((_e228 - 0.5) * 0.61) + ((_e233 - 0.5) * 0.32)) + ((_e238 - 0.5) * 0.18);
    if (wake || cone) {
        float theta_1 = metal::atan2(yy, p_46.x + 0.00001);
        float lobe = (0.41 * metal::cos(((theta_1 * 3.0) + pulse.w) + (t_8 * 3.0))) + (0.23 * metal::sin((theta_1 * 7.0) - (t_8 * 3.2)));
        if (cone) {
            float sweep = metal::abs(metal::cos(theta_1));
            float _e283 = sq(sweep);
            float front = ((-2.94 + advance) + (r_9 * (1.32 - (0.38 * _e283)))) + (lobe * (0.48 + pulse.z));
            float delta_3 = (z_1 - front) + (vapor * (1.58 + (2.48 * pulse.z)));
            float rim_1 = 1.0 - metal::smoothstep(5.6, 8.36, (r_9 + (vapor * 2.5)) + lobe);
            float hole = metal::smoothstep(0.68, 1.68, r_9);
            float inner = metal::smoothstep(-0.21, 0.38, delta_3) * (1.0 - metal::smoothstep(0.54, 2.96 + vapor, delta_3));
            float cut = metal::smoothstep(-0.26, 0.085, (vapor + 0.132) - (pulse.z * (0.4 + (0.19 * metal::sin((6.0 * theta_1) + z_1)))));
            float cap_1 = 1.0 - metal::smoothstep(7.4, 11.6, z_1);
            float _e357 = d_4;
            d_4 = _e357 + ((((((pulse.x * hole) * rim_1) * inner) * cut) * cap_1) * (0.48 + (vapor * 0.93)));
        }
        if (wake) {
            float shell = metal::abs(((((r_9 - 5.14) - (0.38 * plume_1)) - (0.83 * pulse.z)) - (1.6 * vapor)) - lobe);
            float _e396 = d_4;
            d_4 = _e396 + (((((pulse.y * metal::smoothstep(-2.0, 1.0, plume_1)) * (1.0 - metal::smoothstep(1.0, 6.0, plume_1))) * (1.0 - metal::smoothstep(0.14, 1.93, shell))) * metal::smoothstep(-0.035, 0.29, vapor)) * 0.35);
        }
    }
    if (wingHere) {
        float side_4 = (p_46.x > 0.0) ? 1.0 : -1.0;
        float phase_1 = ((side_4 * 1.73) + (z_1 * 1.29)) - (t_8 * 5.7);
        float _e415 = g.aero.z;
        float _e421 = g.controls.y;
        float skew = side_4 * metal::clamp((_e415 * 1.4) + (_e421 * 0.17), -0.26, 0.26);
        float q_19 = (chord + (0.035 * metal::sin(phase_1))) + (vapor * 0.17);
        float span_3 = metal::smoothstep(1.04, 1.97, x_2) * (1.0 - metal::smoothstep(5.33, 7.73, x_2 + (vapor * 0.84)));
        float fan = metal::smoothstep(-0.067, 0.125, q_19) * (1.0 - metal::smoothstep(0.22 + (0.19 * _e48), 0.5 + (0.57 * _e48), q_19));
        float rise_2 = metal::smoothstep(-0.03, 0.35, q_19);
        float dx_1 = x_2 - (((2.12 + (1.55 * rise_2)) + (0.38 * q_19)) + skew);
        float arch = metal::exp((-0.43 * dx_1) * dx_1);
        float thickness = 0.14 + ((0.33 + (0.57 * arch)) * _e48);
        float lift = (0.146 + (0.09 * _e48)) + ((rise_2 * _e48) * (0.29 + (0.84 * arch)));
        float center_5 = (lift + (vapor * (0.21 + (0.69 * rise_2)))) + ((0.092 * metal::sin(phase_1)) * rise_2);
        float falloff_1 = 1.0 - metal::smoothstep(0.057, thickness, metal::abs(base_3 - center_5));
        float fringe = metal::smoothstep(-0.15, 0.17, (((vapor + 0.19) - (0.42 * q_19)) + (0.17 * arch)) - (0.095 * _e15));
        float striae = 0.5 + (0.5 * metal::cos((((base_3 - lift) * 6.0) + (_e15 * 8.0)) + (vapor * 5.0)));
        float ridge_2 = (1.0 - metal::smoothstep(0.045, 0.36, metal::abs((base_3 - 0.22) - (0.19 * rise_2)))) * (1.0 - metal::smoothstep(0.07, 0.31, metal::abs(q_19 - 0.1)));
        float _e580 = d_4;
        d_4 = _e580 + (((_e48 * span_3) * (1.0 + skew)) * (((fan * falloff_1) * (((0.12 + (1.51 * fringe)) + vapor) + (0.15 * striae))) + (0.53 * ridge_2)));
    }
    float _e583 = d_4;
    return metal::max(0.0, _e583);
}

MistPixel mist_volume(
    metal::float3 rd_10,
    float stop,
    metal::float2 px,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 p_47 = {};
    float remain = 1.0;
    metal::float3 col_1 = metal::float3(0.0);
    int i_12 = 0;
    metal::float4x4 _e5 = g.body;
    metal::float4x4 basis = metal::transpose(_e5);
    metal::float4 _e9 = g.eye;
    metal::float3 eye_7 = (basis * metal::float4(_e9.xyz, 0.0)).xyz;
    metal::float3 v_29 = (basis * metal::float4(rd_10, 0.0)).xyz;
    metal::float3 inv_3 = metal::float3(1.0) / metal::select(metal::float3(0.00001), v_29, metal::abs(v_29) > metal::float3(0.00001));
    float _e32 = g.pulse.x;
    float _e36 = g.pulse.y;
    bool wing_only = (_e32 + _e36) <= 0.005;
    metal::float3 lower_1 = wing_only ? metal::float3(-8.51, -2.79, -5.65) : metal::float3(-10.0, -8.5, -6.3);
    metal::float3 upper = wing_only ? metal::float3(8.51, 3.17, 5.86) : metal::float3(10.0, 8.5, 15.0);
    metal::float3 a_15 = (lower_1 - eye_7) * inv_3;
    metal::float3 b_8 = (upper - eye_7) * inv_3;
    metal::float3 lo_1 = metal::min(a_15, b_8);
    metal::float3 hi_2 = metal::max(a_15, b_8);
    float start_2 = metal::max(metal::max(lo_1.x, lo_1.y), metal::max(lo_1.z, 0.0));
    float end_1 = metal::min(metal::min(hi_2.x, hi_2.y), metal::min(hi_2.z, stop));
    if (start_2 >= end_1) {
        return MistPixel {metal::float4(0.0), 0.0};
    }
    int steps = wing_only ? static_cast<int>(metal::clamp(metal::ceil((end_1 - start_2) * 2.6), 9.0, 38.0)) : 42;
    float dt = (end_1 - start_2) / static_cast<float>(steps);
    metal::float4 _e105 = noise_tex.sample(repeat_samp, (metal::floor(px) + metal::float2(0.5)) / metal::float2(256.0), metal::level(0.0));
    float offset_4 = 0.18 + (0.64 * _e105.x);
    p_47 = eye_7 + (v_29 * (start_2 + (dt * offset_4)));
    metal::float4 _e123 = g.sun;
    metal::float3 to_sun = (basis * metal::float4(_e123.xyz, 0.0)).xyz;
    bool _e129 = at_night(g);
    bool _e130 = no_direct_sun(g);
    bool dim_4 = _e130 && !(_e129);
    metal::float4 _e135 = g.sun;
    float _e138 = sat(metal::dot(rd_10, _e135.xyz));
    float glare = dim_4 ? 0.0 : metal::pow(_e138, 5.0);
    float _e146 = g.climate.x;
    float moist = 1.0 + (0.127 * _e146);
    metal::float3 _e151 = sunColor(g);
    metal::float3 _e152 = horizon(g);
    metal::float3 sun_8 = dim_4 ? (_e152 * 2.0) : _e151;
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
            if (_e161 > 0.003) {
                float extinction_2 = 1.0 - metal::exp(((-(_e161) * dt) * 1.15) * moist);
                if (!(_e129)) {
                    metal::float3 _e173 = p_47;
                    float face = dim_4 ? 0.0 : metal::dot(metal::normalize(metal::float3(_e173.xy, 0.34)), to_sun);
                    float silhouette = metal::smoothstep(0.04, 0.31, _e161) * (1.0 - metal::smoothstep(0.32, 0.79, _e161));
                    float _e191 = sat(_e161);
                    float _e195 = p_47.y;
                    float _e200 = sat(1.2 - (_e195 * 0.53));
                    float selfShade = wing_only ? ((0.105 * _e191) * _e200) : 0.0;
                    float _e204 = p_47.y;
                    float _e221 = sat(((((0.36 + (_e204 * 0.043)) + (0.42 * glare)) + (0.197 * (1.0 - _e161))) + (0.162 * face)) - selfShade);
                    float _e238 = sat(face);
                    metal::float3 c_27 = metal::mix(metal::float3(0.261, 0.343, 0.46), metal::float3(1.37, 1.45, 1.52) * sun_8, _e221) + (((sun_8 * (0.24 + (0.37 * glare))) * silhouette) * _e238);
                    float _e241 = remain;
                    metal::float3 _e244 = col_1;
                    col_1 = _e244 + ((c_27 * _e241) * extinction_2);
                }
                float _e248 = remain;
                remain = _e248 * (1.0 - extinction_2);
            }
            metal::float3 _e251 = p_47;
            p_47 = _e251 + (dt * v_29);
            float _e253 = remain;
            if (_e253 < 0.025) {
                break;
            }
        }
        LOOP_IS_BOUNDED
    }
    metal::float4x4 _e261 = g.vp;
    metal::float4 _e264 = g.eye;
    metal::float4 clip_2 = _e261 * metal::float4(_e264.xyz + (rd_10 * end_1), 1.0);
    metal::float3 _e271 = col_1;
    float _e273 = remain;
    float _e280 = remain;
    bool _e286 = at_night(g);
    float _e288 = remain;
    float _e295 = sat(clip_2.z / clip_2.w);
    return MistPixel {metal::float4(_e286 ? (NIGHT_CLOUD * (0.85 + (0.45 * _e280))) : (_e271 / metal::float3(metal::max(0.00001, 1.0 - _e273))), 1.0 - _e288), _e295};
}

MistPixel shock_pixel(
    Quad input_4,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> shock_layer
) {
    metal::float3 _e2 = ray_direction(input_4.uv, g);
    metal::float4x4 _e5 = g.body;
    metal::float4x4 basis_1 = metal::transpose(_e5);
    metal::float4 _e9 = g.eye;
    metal::float3 eye_8 = (basis_1 * metal::float4(_e9.xyz, 0.0)).xyz;
    metal::float3 v_30 = (basis_1 * metal::float4(_e2, 0.0)).xyz;
    metal::float3 inv_4 = metal::float3(1.0) / metal::select(metal::float3(0.00001), v_30, metal::abs(v_30) > metal::float3(0.00001));
    metal::float3 a_16 = (metal::float3(-10.0, -8.5, -6.3) - eye_8) * inv_4;
    metal::float3 b_9 = (metal::float3(10.0, 8.5, 15.0) - eye_8) * inv_4;
    metal::float3 lo_2 = metal::min(a_16, b_9);
    metal::float3 hi_3 = metal::max(a_16, b_9);
    float start_3 = metal::max(metal::max(lo_2.x, lo_2.y), metal::max(lo_2.z, 0.0));
    float end_2 = metal::min(metal::min(hi_3.x, hi_3.y), metal::min(hi_3.z, 10000.0));
    if (start_3 >= end_2) {
        metal::discard_fragment();
    }
    metal::float3 ext_a = (metal::float3(-10.0, -8.5, -10.6) - eye_8) * inv_4;
    metal::float3 extra = metal::max(ext_a, b_9);
    float depth_stop = metal::min(metal::min(extra.x, extra.y), metal::min(extra.z, 10000.0));
    metal::float2 pad_2 = metal::float2(0.51) / static_cast<metal::float2>(metal::uint2(shock_layer.get_width(), shock_layer.get_height()));
    metal::float4 _e82 = g.size;
    metal::float2 uv_23 = metal::clamp(input_4.clip.xy / _e82.xy, pad_2, metal::float2(1.0) - pad_2);
    metal::float4 c_28 = shock_layer.sample(repeat_samp, uv_23, metal::level(0.0));
    if (c_28.w < 0.002) {
        metal::discard_fragment();
    }
    metal::float4x4 _e98 = g.vp;
    metal::float4 _e101 = g.eye;
    metal::float4 clip_3 = _e98 * metal::float4(_e101.xyz + (_e2 * depth_stop), 1.0);
    float _e117 = sat(clip_3.z / clip_3.w);
    return MistPixel {metal::float4(c_28.xyz / metal::float3(c_28.w), c_28.w), _e117};
}

metal::float2 corner(
    uint i_13
) {
    float x_3 = (((i_13 == 1u) || (i_13 == 4u)) || (i_13 == 5u)) ? 1.0 : -1.0;
    float y_6 = (((i_13 == 2u) || (i_13 == 3u)) || (i_13 == 5u)) ? 1.0 : -1.0;
    return metal::float2(x_3, y_6);
}

metal::float3 arcSocket(
    float side_1
) {
    return metal::float3(side_1 * 0.925, 0.0, 6.32);
}

metal::float3 arcJetTurn(
    metal::float3 q_5,
    float side_2,
    float bend,
    constant Globals& g
) {
    float _e6 = g.controls.x;
    float _e12 = g.controls.y;
    float tilt = ((0.267 * _e6) + ((0.077 * _e12) * side_2)) * bend;
    float _e21 = g.controls.z;
    float steer = (0.032 * _e21) * bend;
    metal::float2 _e26 = rotate(q_5.yz, tilt);
    metal::float2 _e30 = rotate(metal::float2(q_5.x, _e26.y), steer);
    return metal::float3(_e30.x, _e26.x, _e30.y);
}

Surface articulate(
    MeshIn v_14,
    constant Globals& g
) {
    metal::float3 p_48 = {};
    metal::float3 n_16 = {};
    p_48 = v_14.p;
    n_16 = v_14.n;
    float _e6 = p_48.x;
    float w_3 = metal::abs(_e6);
    float _e9 = p_48.x;
    float sign_x = metal::sign(_e9);
    if (v_14.part >= 20.0) {
        metal::float4x4 _e16 = g.body;
        metal::float3 _e17 = p_48;
        metal::float3 pos_2 = (_e16 * metal::float4(_e17, 1.0)).xyz;
        metal::float4x4 _e24 = g.vp;
        metal::float4x4 _e30 = g.body;
        metal::float3 _e31 = n_16;
        metal::float3 _e37 = p_48;
        return Surface {_e24 * metal::float4(pos_2, 1.0), pos_2, (_e30 * metal::float4(_e31, 0.0)).xyz, v_14.c, _e37, v_14.part, metal::float2(0.0)};
    } else {
        if (v_14.part == 15.0) {
            metal::float4 _e47 = g.tail;
            metal::float2 hinge = _e47.zw;
            float _e52 = g.tail.x;
            float _e56 = g.tail.y;
            float _e58 = p_48.x;
            float angle_2 = (_e58 > 0.0) ? _e56 : _e52;
            float _e63 = p_48.x;
            metal::float3 _e64 = p_48;
            metal::float2 _e67 = rotate(_e64.yz - hinge, angle_2);
            p_48 = metal::float3(_e63, _e67 + hinge);
            float _e71 = n_16.x;
            metal::float3 _e72 = n_16;
            metal::float2 _e74 = rotate(_e72.yz, angle_2);
            n_16 = metal::float3(_e71, _e74);
        } else {
            if ((v_14.part >= 3.0) && (v_14.part < 9.0)) {
                uint i_19 = static_cast<uint>((v_14.part - 3.0) / 2.0);
                float side_5 = (i_19 == 0u) ? 0.0 : ((i_19 == 1u) ? -1.0 : 1.0);
                metal::float3 pivot_1 = metal::float3(side_5 * 1.7, -0.27, (i_19 == 0u) ? -5.13 : 1.02);
                float _e112 = g.controls.w;
                float fold_1 = 1.0 - metal::smoothstep(0.015, 0.985, _e112);
                float _e119 = g.gear[i_19];
                float stroke = (_e119 + ((0.213 * fold_1) * fold_1)) - ((i_19 == 0u) ? 0.1 : 0.0);
                float len = (i_19 == 0u) ? 1.43 : 1.33;
                metal::float3 _e135 = p_48;
                p_48 = _e135 - pivot_1;
                if (((static_cast<uint>(v_14.part) - 3u) % 2u) == 1u) {
                    float _e148 = g.gear.w;
                    float a_17 = -(_e148) / ((i_19 == 0u) ? 0.3 : 0.4);
                    metal::float3 _e156 = p_48;
                    metal::float2 _e161 = rotate(_e156.yz + metal::float2(len, 0.0), a_17);
                    float _e163 = p_48.x;
                    p_48 = metal::float3(_e163, (_e161.x - len) + stroke, _e161.y);
                    float _e170 = n_16.x;
                    metal::float3 _e171 = n_16;
                    metal::float2 _e173 = rotate(_e171.yz, a_17);
                    n_16 = metal::float3(_e170, _e173);
                } else {
                    float _e179 = p_48.y;
                    p_48.y = _e179 * (1.0 - (stroke / len));
                }
                if (i_19 == 0u) {
                    float _e184 = p_48.x;
                    metal::float3 _e185 = p_48;
                    metal::float2 _e189 = rotate(_e185.yz, 1.74 * fold_1);
                    p_48 = metal::float3(_e184, _e189);
                    float _e192 = n_16.x;
                    metal::float3 _e193 = n_16;
                    metal::float2 _e197 = rotate(_e193.yz, 1.74 * fold_1);
                    n_16 = metal::float3(_e192, _e197);
                } else {
                    metal::float3 _e199 = p_48;
                    metal::float2 _e205 = rotate(_e199.xy, (-(side_5) * 1.89) * fold_1);
                    float _e207 = p_48.z;
                    p_48 = metal::float3(_e205, _e207);
                    metal::float3 _e209 = n_16;
                    metal::float2 _e215 = rotate(_e209.xy, (-(side_5) * 1.89) * fold_1);
                    float _e217 = n_16.z;
                    n_16 = metal::float3(_e215, _e217);
                }
                metal::float3 _e219 = p_48;
                p_48 = _e219 + pivot_1;
                float _e228 = p_48.y;
                p_48.y = _e228 + (((i_19 == 0u) ? 0.204 : 0.087) * fold_1);
            } else {
                if (v_14.part == 9.0) {
                    metal::float3 _e233 = arcSocket(sign_x);
                    float _e237 = p_48.z;
                    float bend_1 = metal::smoothstep(6.32, 6.71, _e237);
                    float _e242 = g.power.z;
                    float _e248 = g.power.y;
                    float flex = ((0.13 * _e242) - (0.031 * _e248)) * bend_1;
                    metal::float3 _e253 = p_48;
                    p_48 = _e253 - _e233;
                    metal::float3 _e255 = p_48;
                    float _e263 = p_48.z;
                    metal::float3 _e265 = arcJetTurn(metal::float3(_e255.xy * metal::float2(1.0, 1.0 + flex), _e263), sign_x, bend_1, g);
                    p_48 = _e265 + _e233;
                    metal::float3 _e267 = n_16;
                    metal::float3 _e268 = arcJetTurn(_e267, sign_x, bend_1, g);
                    n_16 = _e268;
                } else {
                    if ((v_14.part == 10.0) || (v_14.part == 13.0)) {
                        metal::float2 pin = metal::float2(1.01, 0.531);
                        float _e284 = g.climate.w;
                        float a_18 = -1.013 * metal::smoothstep(0.02, 0.99, _e284);
                        if (v_14.part == 10.0) {
                            float _e292 = p_48.x;
                            metal::float3 _e293 = p_48;
                            metal::float2 _e296 = rotate(_e293.yz - pin, a_18);
                            p_48 = metal::float3(_e292, _e296 + pin);
                            float _e300 = n_16.x;
                            metal::float3 _e301 = n_16;
                            metal::float2 _e303 = rotate(_e301.yz, a_18);
                            n_16 = metal::float3(_e300, _e303);
                        } else {
                            metal::float2 upper_1 = metal::float2(0.91, 1.727);
                            metal::float2 lower_2 = metal::float2(0.961, 0.908);
                            metal::float2 _e312 = rotate(upper_1 - pin, a_18);
                            metal::float2 top_2 = _e312 + pin;
                            metal::float2 axis_1 = upper_1 - lower_2;
                            metal::float3 _e315 = p_48;
                            float _e321 = sat(metal::dot(_e315.yz - lower_2, axis_1) / metal::dot(axis_1, axis_1));
                            float twist = metal::atan2(top_2.y - lower_2.y, top_2.x - lower_2.x) - metal::atan2(axis_1.y, axis_1.x);
                            metal::float3 _e333 = p_48;
                            metal::float2 _e337 = rotate(_e333.yz - metal::mix(lower_2, upper_1, _e321), twist);
                            float _e339 = p_48.x;
                            p_48 = metal::float3(_e339, metal::mix(lower_2, top_2, _e321) + _e337);
                            float _e344 = n_16.x;
                            metal::float3 _e345 = n_16;
                            metal::float2 _e347 = rotate(_e345.yz, twist);
                            n_16 = metal::float3(_e344, _e347);
                        }
                    } else {
                        if ((v_14.part == 11.0) || (v_14.part == 12.0)) {
                            bool nose_1 = v_14.part == 12.0;
                            metal::float2 pin_1 = metal::float2(sign_x * (nose_1 ? 0.399 : 0.655), nose_1 ? -0.59 : -0.675);
                            float _e376 = g.controls.w;
                            float a_19 = (sign_x * (nose_1 ? 1.24 : -0.834)) * metal::smoothstep(0.002, 0.32, _e376);
                            metal::float3 _e379 = p_48;
                            metal::float2 _e382 = rotate(_e379.xy - pin_1, a_19);
                            float _e385 = p_48.z;
                            p_48 = metal::float3(_e382 + pin_1, _e385);
                            metal::float3 _e387 = n_16;
                            metal::float2 _e389 = rotate(_e387.xy, a_19);
                            float _e391 = n_16.z;
                            n_16 = metal::float3(_e389, _e391);
                        } else {
                            float _e394 = p_48.y;
                            float _e401 = p_48.z;
                            if (((_e394 > 0.8) && (w_3 > 1.68)) && (_e401 > 4.58)) {
                                float _e406 = p_48.y;
                                float hinge_1 = 4.59 + (0.317 * _e406);
                                float _e414 = g.controls.z;
                                float _e420 = p_48.y;
                                float a_20 = (0.283 * _e414) * metal::smoothstep(0.8, 1.14, _e420);
                                float _e424 = p_48.z;
                                if (_e424 > hinge_1) {
                                    float _e427 = p_48.y;
                                    float hinge_x = sign_x * (1.415 + (0.521 * _e427));
                                    float _e434 = p_48.x;
                                    float _e437 = p_48.z;
                                    metal::float2 _e440 = rotate(metal::float2(_e434 - hinge_x, _e437 - hinge_1), a_20);
                                    float _e444 = p_48.y;
                                    p_48 = metal::float3(_e440.x + hinge_x, _e444, _e440.y + hinge_1);
                                    metal::float3 _e448 = n_16;
                                    metal::float2 _e450 = rotate(_e448.xz, a_20);
                                    float _e453 = n_16.y;
                                    n_16 = metal::float3(_e450.x, _e453, _e450.y);
                                }
                            } else {
                                float _e459 = p_48.y;
                                if ((w_3 > 2.23) && (metal::abs(_e459) < 0.4)) {
                                    float edge_5 = 4.52 - ((w_3 - 1.33) * 0.17);
                                    float hinge_2 = edge_5 - ((1.0 - (0.112 * (w_3 - 1.3))) * 1.97);
                                    float _e480 = p_48.z;
                                    float _e483 = p_48.z;
                                    if ((_e480 > hinge_2) && (_e483 <= (edge_5 + 0.15))) {
                                        float _e493 = g.controls.w;
                                        float droop = metal::smoothstep(0.25, 1.0, _e493) * (1.0 - metal::smoothstep(4.8, 6.6, w_3));
                                        float _e504 = g.flap.x;
                                        float _e508 = g.flap.y;
                                        float _e510 = p_48.x;
                                        float command = (_e510 > 0.0) ? _e508 : _e504;
                                        float _e522 = sat(metal::abs(command) / 0.4363323);
                                        float a_21 = metal::smoothstep(2.23, 2.86, w_3) * metal::clamp(command + ((0.113 * droop) * (1.0 - _e522)), -0.4363323, 0.4363323);
                                        metal::float2 pivot_2 = metal::float2(-0.051 * (w_3 - 4.5), hinge_2);
                                        float _e537 = p_48.x;
                                        metal::float3 _e538 = p_48;
                                        metal::float2 _e541 = rotate(_e538.yz - pivot_2, a_21);
                                        p_48 = metal::float3(_e537, _e541 + pivot_2);
                                        float _e545 = n_16.x;
                                        metal::float3 _e546 = n_16;
                                        metal::float2 _e548 = rotate(_e546.yz, a_21);
                                        n_16 = metal::float3(_e545, _e548);
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    metal::float4x4 _e552 = g.body;
    metal::float3 _e553 = p_48;
    metal::float3 l_2 = (_e552 * metal::float4(_e553, 1.0)).xyz;
    metal::float4x4 _e560 = g.vp;
    metal::float4x4 _e566 = g.body;
    metal::float3 _e567 = n_16;
    metal::float3 _e573 = p_48;
    return Surface {_e560 * metal::float4(l_2, 1.0), l_2, (_e566 * metal::float4(_e567, 0.0)).xyz, v_14.c, ((v_14.part == 15.0) || (v_14.part == 9.0)) ? v_14.p : _e573, (v_14.part == 15.0) ? 0.0 : v_14.part, metal::float2(0.0)};
}

float band(
    float x,
    float w_1,
    float aa
) {
    return 1.0 - metal::smoothstep(w_1, w_1 + aa, metal::abs(metal::fract(x + 0.5) - 0.5));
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
    float nv_1 = metal::max(0.001, metal::dot(n_17, v_15));
    float nl_1 = metal::max(0.001, metal::dot(n_17, l_1));
    float _e16 = sq(rough_1 * rough_1);
    float _e19 = sq(rough_1 + 1.0);
    float k_7 = _e19 * 0.125;
    float _e29 = sq(((_e8 * _e8) * (_e16 - 1.0)) + 1.0);
    float d_12 = _e16 / (PI * _e29);
    float _e36 = sat(metal::dot(v_15, h_8));
    metal::float3 f_9 = f0_ + ((metal::float3(1.0) - f0_) * metal::pow(1.0 - _e36, 5.0));
    return (f_9 * d_12) / metal::float3((4.0 * metal::mix(nv_1, 1.0, k_7)) * metal::mix(nl_1, 1.0, k_7));
}

bool occupied_room(
    metal::float2 cell,
    metal::float2 group
) {
    uint seed_1 = {};
    metal::uint2 id_4 = as_type<metal::uint2>(static_cast<metal::int2>(cell));
    metal::uint2 block_1 = as_type<metal::uint2>(static_cast<metal::int2>(group));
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
    float u_10 = metal::dot(p_49.xz, metal::normalize(metal::float2(n_18.z, -(n_18.x)) + metal::float2(0.0001)));
    metal::float2 uv_24 = metal::float2(u_10, p_49.y) / metal::float2(3.04, 3.48);
    metal::float2 group_2 = metal::floor(uv_24 * metal::float2(0.333, 1.0)) + metal::floor(p_49.xz * 0.012);
    bool _e33 = occupied_room(metal::floor(uv_24), group_2);
    if (ordinary && !(_e33)) {
        return metal::float3(0.0);
    }
    float _e41 = noise(group_2 + metal::float2(1.71), noise_tex, repeat_samp);
    float _e47 = noise(metal::floor(uv_24) + metal::float2(81.0, 41.0), noise_tex, repeat_samp);
    float lit_6 = metal::smoothstep(0.51, 0.76, (0.61 * _e47) + (0.39 * _e41));
    metal::float3 shade_5 = metal::mix(metal::float3(1.0, 0.438, 0.129), metal::float3(0.55, 0.745, 1.0), metal::smoothstep(0.62, 0.86, _e41));
    metal::float2 frames_1 = metal::abs(metal::fract(uv_24) - metal::float2(0.5));
    metal::float2 aperture_1 = terminal ? metal::float2(0.32, 0.246) : (glass_1 ? metal::float2(0.431, 0.362) : metal::float2(0.244, 0.25));
    float aa_4 = metal::clamp(0.16 * fp_10, 0.01, 0.45);
    metal::float2 edge_6 = metal::float2(1.0) - metal::smoothstep(aperture_1 - metal::float2(aa_4), aperture_1 + metal::float2(aa_4), frames_1);
    float mask_4 = metal::mix(edge_6.x * edge_6.y, (4.0 * aperture_1.x) * aperture_1.y, metal::smoothstep(0.82, 3.9, fp_10));
    float power = terminal ? (0.116 + (0.4 * _e47)) : (lit_6 * metal::mix(1.88, 0.63, metal::smoothstep(0.71, 3.4, fp_10)));
    float _e125 = sat(fp_10 * 0.19);
    return ((shade_5 * power) * mask_4) * (1.0 - (0.56 * _e125));
}

metal::float3 night_air_reflection(
    metal::float3 p_50,
    metal::float3 n_19,
    metal::float3 r_6,
    float rough_2,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 light_2 = metal::float3(0.0);
    float t_4 = {};
    metal::float3 _e4 = skyBase(r_6, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 sky_2 = (_e4 * 0.036) * metal::smoothstep(-0.15, 0.18, r_6.y);
    float _e15 = g.optics.x;
    float _e21 = g.origin.w;
    if ((((_e15 < 0.5) || (_e21 > 0.5)) || (p_50.y > 1350.0)) || ((p_50.y > 420.0) && (r_6.y >= 0.0))) {
        return sky_2;
    }
    metal::float3 o_4 = p_50 + (0.08 * n_19);
    CityHit _e41 = city_ray(o_4, r_6, 1100.0, g, nativeScene, surfaceColors, _buffer_sizes);
    if (_e41.d < 1100.0) {
        metal::float3 q_20 = o_4 + (r_6 * _e41.d);
        metal::float3 _e52 = street_lux(q_20, _e41.face, blocks, _buffer_sizes);
        light_2 = _e52 * _e41.color.xyz;
        if ((metal::abs(_e41.face.y) < 0.5) && (_e41.color.w >= 0.0)) {
            bool ordinary_1 = (_e41.color.w == 49.0) || (metal::fract(_e41.color.w) > 0.125);
            float fp_17 = metal::clamp(_e41.d * (0.002 + (0.009 * rough_2)), 0.15, 4.0);
            metal::float3 _e91 = room_light(q_20, _e41.face, fp_17, _e41.color.w >= 32.0, false, ordinary_1, noise_tex, repeat_samp);
            metal::float3 _e92 = light_2;
            light_2 = _e92 + _e91;
        }
    } else {
        if (r_6.y < -0.02) {
            t_4 = -(o_4.y) / r_6.y;
            float _e102 = t_4;
            if (_e102 > 1450.0) {
                return sky_2;
            }
            float _e106 = t_4;
            float _e110 = bed(o_4.xz + (_e106 * r_6.xz), height_tex);
            t_4 = (_e110 - o_4.y) / r_6.y;
            float _e115 = t_4;
            float _e118 = t_4;
            if ((_e115 < 0.0) || (_e118 > 1100.0)) {
                return sky_2;
            }
            float _e122 = t_4;
            metal::float3 _e129 = street_lux(o_4 + (_e122 * r_6), metal::float3(0.0, 1.0, 0.0), blocks, _buffer_sizes);
            light_2 = 0.49 * _e129;
        } else {
            return sky_2;
        }
    }
    metal::float3 _e132 = light_2;
    return metal::min(_e132, metal::float3(1.8)) * (1.0 - (0.85 * rough_2));
}

MeshIn unpack_survey(
    Survey vertex_
) {
    int tag_1 = vertex_.type_normal.w;
    metal::int3 n_31 = vertex_.type_normal.xyz;
    metal::float3 normal_3 = metal::all(n_31 == metal::int3(0)) ? metal::float3(0.6, -0.8, 0.0) : (static_cast<metal::float3>(n_31) / metal::float3(127.0));
    return MeshIn {vertex_.p, normal_3, metal::float4(vertex_.u, static_cast<metal::float2>(vertex_.vw) / metal::float2(1024.0), vertex_.info), (tag_1 == 127) ? 3.5 : static_cast<float>(tag_1)};
}

metal::float3 crags(
    metal::float3 p_51,
    float foot,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 t_9 = metal::float2((0.77 * p_51.x) - (0.64 * p_51.z), ((0.81 * p_51.y) + (0.17 * p_51.x)) + (0.072 * p_51.z));
    float _e29 = noise((p_51.xz * 0.011) + metal::float2(p_51.y * 0.004), noise_tex, repeat_samp);
    float warp = _e29 - 0.5;
    metal::float2 q_21 = t_9 + metal::float2(warp * 14.0, 5.0 * warp);
    float _e43 = noise3_(p_51 * metal::float3(0.017, 0.016, 0.013), noise_tex, repeat_samp);
    float _e48 = noise(q_21 * metal::float2(0.053, 0.014), noise_tex, repeat_samp);
    float joint_3 = (0.54 * _e48) + (0.46 * _e43);
    float gully = metal::abs(joint_3 - 0.44);
    float _e68 = noise(metal::float2((q_21.x * 0.021) + (joint_3 * 0.58), (q_21.y * 0.087) + warp), noise_tex, repeat_samp);
    float fold_2 = metal::abs(_e68 - 0.49);
    float _e76 = noise3_((p_51 * 0.098) + metal::float3(warp), noise_tex, repeat_samp);
    float _e82 = noise3_(p_51 * metal::float3(0.67, 0.88, 0.59), noise_tex, repeat_samp);
    float cut_1 = metal::smoothstep(0.014, 0.108, gully);
    float stone_2 = ((0.72 + (0.34 * cut_1)) + (0.63 * (_e76 - 0.5))) + (0.5 * (fold_2 - 0.21));
    float _e110 = noise(metal::float2(0.096 * q_21.x, (0.37 * q_21.y) + (1.18 * _e76)), noise_tex, repeat_samp);
    float fine = 1.0 + ((1.0 - metal::smoothstep(0.7, 6.0, foot)) * ((0.59 * (_e110 - 0.5)) + (0.34 * (_e82 - 0.5))));
    float _e139 = noise3_(p_51 * 0.0037, noise_tex, repeat_samp);
    float bedrock = (((p_51.y + (0.26 * p_51.x)) - (0.11 * p_51.z)) + (75.0 * _e139)) + (13.0 * _e43);
    float _e155 = noise(metal::float2(0.049 * bedrock, (0.007 * q_21.x) + (_e43 * 0.25)), noise_tex, repeat_samp);
    float _e164 = noise(metal::float2((q_21.x * 0.043) + warp, 0.005 * p_51.y), noise_tex, repeat_samp);
    float splits = metal::abs(_e164 - 0.49);
    metal::float3 patina_1 = metal::mix(metal::float3(0.087, 0.105, 0.126), metal::float3(0.231, 0.204, 0.18), metal::smoothstep(0.14, 0.86, ((0.37 * _e155) + (0.41 * joint_3)) + (0.22 * _e43)));
    float ledge = 1.0 - metal::smoothstep(0.03, 0.12, metal::abs(_e155 - 0.48));
    return ((patina_1 * stone_2) * fine) * ((0.72 + (0.33 * metal::smoothstep(0.012, 0.095, splits))) + (0.1 * ledge));
}

metal::float4 snowpack(
    metal::float3 p_52,
    metal::float3 n_20,
    float variation,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e7 = noise3_((p_52 * 0.036) + metal::float3(variation), noise_tex, repeat_samp);
    float _e16 = noise((p_52.xz * 0.015) + metal::float2(p_52.y * 0.026), noise_tex, repeat_samp);
    float _e22 = noise3_(p_52 * metal::float3(0.17, 0.09, 0.18), noise_tex, repeat_samp);
    metal::float3 ice = metal::mix(metal::float3(0.407, 0.524, 0.642), metal::float3(0.855, 0.88, 0.91), metal::smoothstep(0.21, 0.77, (_e7 * 0.63) + (_e16 * 0.37)));
    float relief = 1.0 - ((0.34 * (1.0 - metal::smoothstep(0.1, 0.62, n_20.y))) * (0.46 + (0.54 * _e7)));
    float _e63 = snow_coverage(p_52.xz, p_52.y, noise_tex, repeat_samp);
    return metal::float4((ice * relief) * (0.94 + (0.14 * _e22)), _e63);
}

metal::float3 resort_sand(
    metal::float3 base,
    metal::float3 p_53,
    metal::float3 n_21,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if (((((p_53.x < -805.0) || (p_53.x > 429.0)) || (p_53.z < -2410.0)) || (p_53.z > -1210.0)) || (p_53.y > 6.8)) {
        return base;
    }
    float _e25 = noise(p_53.xz * 0.043, noise_tex, repeat_samp);
    float _e29 = noise(p_53.xz * 0.121, noise_tex, repeat_samp);
    float shelf = ((1.0 - metal::smoothstep(3.0, 5.85, (p_53.y + (1.33 * (_e25 - 0.5))) + (0.64 * (_e29 - 0.5)))) * metal::smoothstep(0.924, 0.991, n_21.y)) * metal::smoothstep(-0.42, 0.36, p_53.y);
    metal::float3 sand_1 = (metal::float3(0.74, 0.56, 0.33) * ((0.77 + (0.23 * _e25)) + (0.18 * _e29))) * (0.52 + (0.48 * metal::smoothstep(0.26, 1.95, p_53.y)));
    return metal::mix(base, sand_1, shelf);
}

metal::float3 ridge_color(
    metal::float3 p_54,
    metal::float3 n_22,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 stone = {};
    float _e13 = noise((p_54.xz + metal::float2(p_54.y * 0.16, p_54.y * 0.1)) * 0.015, noise_tex, repeat_samp);
    float _e17 = noise(p_54.xz * 0.0024, noise_tex, repeat_samp);
    float rock_2 = metal::smoothstep(0.166, 0.51, (1.0 - n_22.y) + (0.163 * _e13));
    metal::float3 grass = metal::mix(metal::float3(0.082, 0.123, 0.051), metal::float3(0.011, 0.056, 0.033), metal::smoothstep(0.39, 0.66, (0.4 * _e13) + (0.6 * _e17)));
    metal::float4 _e46 = g.origin;
    metal::float4 _e51 = g.eye;
    float scale_1 = metal::length((p_54 - _e46.xyz) - _e51.xyz) * 0.0013;
    float _e65 = noise((p_54.xz * 0.049) + metal::float2(_e17, 0.08 * p_54.y), noise_tex, repeat_samp);
    float trees = metal::mix(0.87 + (0.29 * _e17), 0.49 + (0.92 * _e65), metal::smoothstep(0.09, 0.38, _e13) * (1.0 - metal::smoothstep(700.0, 1120.0, p_54.y)));
    metal::float3 _e86 = crags(p_54, scale_1, noise_tex, repeat_samp);
    metal::float3 ridge_3 = metal::mix(grass * trees, _e86 * ((0.65 + (0.48 * _e13)) + (0.31 * _e17)), rock_2);
    stone = ridge_3;
    if (p_54.y > SNOW_START) {
        metal::float4 _e100 = snowpack(p_54, n_22, _e13, noise_tex, repeat_samp);
        stone = metal::mix(ridge_3, _e100.xyz, _e100.w);
    }
    metal::float3 _e108 = stone;
    metal::float3 _e117 = resort_sand(metal::mix(metal::float3(0.5, 0.376, 0.198), _e108, metal::smoothstep(0.55, 5.8, p_54.y + (2.0 * _e17))), p_54, n_22, noise_tex, repeat_samp);
    return _e117;
}

metal::float3 rock_face(
    metal::float3 p_55,
    metal::float3 n_23,
    float fp_11,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float alpine = metal::smoothstep(540.0, 1600.0, p_55.y) * metal::smoothstep(0.018, 0.31, 1.0 - n_23.y);
    if ((alpine < 0.01) || (fp_11 > 15.0)) {
        return n_23;
    }
    metal::float3 joint_4 = metal::float3(0.684, 0.323, -0.655);
    metal::float3 fault = metal::float3(-0.269, 0.522, -0.796);
    metal::float2 v_31 = metal::float2(metal::dot(joint_4, p_55), metal::dot(fault, p_55));
    float _e32 = noise3_(p_55 * 0.009, noise_tex, repeat_samp);
    float bend_2 = _e32 - 0.5;
    float _e43 = noise((v_31 * metal::float2(0.048, 0.019)) + metal::float2(bend_2 * 1.8), noise_tex, repeat_samp);
    metal::float2 _e45 = rotate(v_31, 0.81);
    float _e54 = noise((_e45 * metal::float2(0.021, 0.064)) - metal::float2(bend_2 * 1.4), noise_tex, repeat_samp);
    metal::float2 edge_7 = metal::float2(_e43, _e54) - metal::float2(0.5);
    metal::float3 chisel = (joint_4 * edge_7.x) + (fault * edge_7.y);
    return metal::normalize(n_23 + ((chisel - (n_23 * metal::dot(n_23, chisel))) * ((0.33 * alpine) * (1.0 - metal::smoothstep(2.0, 15.0, fp_11)))));
}

metal::float3 night_rock(
    metal::float3 p_56,
    metal::float3 n_24,
    metal::float3 eye_4,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 _e3 = ridge_color(p_56, n_24, g, noise_tex, repeat_samp);
    float _e6 = snow_coverage(p_56.xz, p_56.y, noise_tex, repeat_samp);
    metal::float3 base_4 = (_e3 * metal::float3(0.011, 0.021, 0.043)) * (0.7 + (0.3 * n_24.y));
    if (_e6 <= 0.0) {
        return base_4;
    }
    float _e22 = sat(metal::dot(n_24, MOON));
    float _e23 = moon_strength(g);
    float amount_1 = (_e22 * _e23) * _e6;
    float _e28 = noise3_(p_56 * 0.021, noise_tex, repeat_samp);
    float _e33 = sat(metal::dot(metal::reflect(-(eye_4), n_24), MOON));
    float ice_1 = metal::pow(_e33, 49.0) * metal::smoothstep(0.29, 0.77, _e28);
    metal::float3 ambient_1 = (_e3 * metal::float3(0.012, 0.028, 0.064)) * (0.7 + (0.3 * n_24.y));
    metal::float3 lit_7 = base_4 + ((metal::float3(0.57, 0.74, 1.0) * amount_1) * ((_e3 * (0.048 + (0.073 * _e28))) + metal::float3(0.23 * ice_1)));
    return metal::mix(lit_7, ambient_1, 0.5 * _e6);
}

metal::float3 moon_water(
    metal::float3 r_7,
    float nv,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float _e2 = sat(nv);
    float fresnel_2 = metal::pow(1.0 - _e2, 3.0);
    float _e9 = sat(metal::dot(r_7, MOON));
    float _e19 = moon_strength(g);
    float flash = ((0.033 * metal::pow(_e9, 88.0)) + (0.52 * metal::pow(_e9, 1470.0))) * _e19;
    metal::float3 _e25 = skyBase(r_7, g, noise_tex, repeat_samp, twilight_map);
    return (metal::float3(0.00036, 0.0011, 0.0023) + (_e25 * (0.047 + (0.16 * fresnel_2)))) + (metal::float3(0.62, 0.77, 1.0) * flash);
}

float slab_finish(
    metal::float2 p_57,
    float fp_12,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 slab = metal::abs(metal::fract(p_57 * 0.25) - metal::float2(0.5));
    float joint_5 = 1.0 - metal::smoothstep(0.003, 0.014 + (fp_12 * 0.095), metal::min(slab.x, slab.y));
    float _e22 = noise(p_57 * 1.32, noise_tex, repeat_samp);
    return (0.728 + (0.15 * _e22)) - ((0.17 * joint_5) * (1.0 - metal::smoothstep(0.4, 2.0, fp_12)));
}

metal::float3 city_floor(
    metal::float3 base_1,
    metal::float3 p_58,
    float fp_13,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    if (((((p_58.x < 512.0) || (p_58.x > 4550.0)) || (p_58.z < -5600.0)) || (p_58.z > -510.0)) || (p_58.y < 1.0)) {
        return base_1;
    }
    metal::float2 grid = (p_58.xz + metal::float2(2048.0, 7168.0)) / metal::float2(64.0);
    metal::uint2 cell_6 = static_cast<metal::uint2>(grid);
    metal::uint2 sub = static_cast<metal::uint2>(metal::fract(grid) * 6.0);
    uint bit_1 = sub.x + (6u * sub.y);
    float _e44 = g.canopy_origin.x;
    metal::float4 _e55 = blocks[((static_cast<uint>(_e44) - 16384u) + cell_6.x) + (128u * cell_6.y)];
    metal::float2 flags = _e55.zw;
    if ((static_cast<uint>((bit_1 >= 18u) ? flags.y : flags.x) & (1u << (bit_1 % 18u))) == 0u) {
        return base_1;
    }
    float _e75 = slab_finish(p_58.xz, fp_13, noise_tex, repeat_samp);
    return metal::float3(0.29, 0.28, 0.26) * _e75;
}

float digit(
    metal::float2 q_6,
    uint n_25
) {
    if (metal::any(metal::abs(q_6) > metal::float2(0.47, 0.74))) {
        return 0.0;
    }
    uint flags_1 = type_20 {63u, 6u, 91u, 79u, 102u, 109u, 125u, 7u, 127u, 111u}.inner[metal::min(n_25, 9u)];
    metal::float2 u_11 = metal::abs(q_6);
    uint horizontal_1 = (u_11.y < 0.28) ? 64u : ((q_6.y > 0.0) ? 1u : 8u);
    uint vertical = (q_6.x > 0.0) ? ((q_6.y > 0.0) ? 2u : 4u) : ((q_6.y > 0.0) ? 32u : 16u);
    float h_9 = metal::length(metal::float2(metal::max(0.0, u_11.x - 0.21), metal::min(u_11.y, metal::abs(u_11.y - 0.565))));
    float v_32 = metal::length(metal::float2(metal::abs(u_11.x - 0.314), metal::max(0.0, metal::abs(u_11.y - 0.28) - 0.166)));
    return 1.0 - metal::smoothstep(0.056, 0.101, metal::min(((horizontal_1 & flags_1) != 0u) ? h_9 : 1.0, ((vertical & flags_1) != 0u) ? v_32 : 1.0));
}

metal::float3 runway(
    metal::float3 c_20,
    metal::float2 q_7,
    float grit_1,
    float dist_10,
    float fp_14,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 asphalt = {};
    metal::float3 color_5 = {};
    float ident = 0.0;
    metal::float4 cs = g.parallel_field;
    metal::float4 field_2 = g.pavement.inner[0];
    metal::float4 taxi = g.pavement.inner[1];
    metal::float4 crossway = g.pavement.inner[2];
    metal::float2 p_69 = metal::float2(metal::min(metal::abs(q_7.x), metal::abs(q_7.x + cs.x)), metal::abs(q_7.y));
    if ((p_69.x > 550.0) || (p_69.y > 2180.0)) {
        return c_20;
    }
    bool inner_1 = metal::abs(q_7.x + (0.5 * cs.x)) < (0.5 * cs.x);
    float dz_2 = metal::min(metal::min(metal::min(metal::abs(p_69.y - crossway.x), metal::abs(p_69.y - crossway.y)), p_69.y), metal::min(metal::abs(p_69.y - cs.y), metal::abs(p_69.y - cs.z)));
    float dx_2 = metal::abs(p_69.x - taxi.x);
    bool link = ((inner_1 || (metal::abs(p_69.y - crossway.x) < cs.w)) || (metal::abs(p_69.y - crossway.y) < cs.w)) || ((q_7.x < -(cs.x)) && (metal::abs(p_69.y - cs.z) < cs.w));
    float side_6 = metal::min(dx_2, metal::max((p_69.x - field_2.z) + taxi.y, 0.0));
    float fillet = metal::length(metal::max(metal::float2(0.0), cs.ww - metal::float2(side_6, dz_2)));
    float diagonal = metal::abs((p_69.y - 920.0) - (1.75 * (p_69.x - field_2.z))) * 0.49614;
    bool endCap = metal::length(metal::max(metal::float2(0.0), metal::float2(p_69.x - taxi.x, p_69.y - cs.y))) < taxi.y;
    bool taxiway = ((p_69.x <= (cs.x * 0.5)) && (p_69.y <= (cs.y + taxi.y))) && ((((dx_2 < taxi.y) && endCap) || (((p_69.x <= taxi.x) || link) && (fillet > (cs.w - taxi.y)))) || ((p_69.x < taxi.x) && (diagonal < taxi.y)));
    if (!(taxiway) && ((p_69.x >= field_2.z) || (p_69.y >= field_2.w))) {
        if (((p_69.y < cs.y) && (p_69.x > field_2.z)) && (p_69.x < taxi.x)) {
            float _e204 = noise(q_7 * 0.028, noise_tex, repeat_samp);
            return metal::float3(0.089, 0.108, 0.046) * (((0.8 + (0.042 * metal::sin(q_7.x * 0.32))) + (0.16 * _e204)) + (0.1 * grit_1));
        }
        float u_12 = q_7.x + 150.0;
        float rim_2 = (u_12 > 0.0) ? (573.0 - metal::clamp((p_69.y - 1335.0) * 1.2, 0.0, 208.0)) : (572.0 - metal::clamp((p_69.y - 1220.0) * 0.82, 0.0, 185.0));
        float bank_1 = metal::min(metal::min(rim_2 - metal::abs(u_12), 1792.0 - p_69.y), ((2050.0 - metal::abs(u_12)) - p_69.y) * 0.7071);
        metal::float2 cell_7 = metal::float2(7.0, 9.0);
        metal::float2 uv_25 = q_7 / cell_7;
        metal::float2 seam_3 = metal::abs(metal::fract(uv_25 + metal::float2(0.5)) - metal::float2(0.5)) * cell_7;
        float _e269 = curb_line(metal::min(seam_3.x, seam_3.y), 0.044, fp_14);
        float _e271 = noise(metal::floor(uv_25), noise_tex, repeat_samp);
        float _e281 = noise(q_7 * 0.037, noise_tex, repeat_samp);
        float weather = ((0.775 + (0.14 * _e271)) + (0.19 * grit_1)) + (0.095 * _e281);
        metal::float3 slab_1 = metal::float3(0.341, 0.328, 0.302) * (weather - (0.19 * _e269));
        metal::float3 asphalt_1 = metal::float3(0.104, 0.117, 0.127) * weather;
        float _e307 = noise(metal::floor(q_7 * metal::float2(0.37, 0.46)), noise_tex, repeat_samp);
        metal::float3 edge_8 = metal::float3(0.159, 0.154, 0.142) * ((0.56 + (0.58 * _e307)) + (0.21 * grit_1));
        if (bank_1 < 2.0) {
            float _e319 = curb_line(bank_1, 0.86, fp_14);
            return metal::mix(edge_8, slab_1, _e319);
        }
        float service = metal::abs(bank_1 - 18.0);
        float parallelRoad = metal::abs(metal::abs(u_12) - 337.0);
        float lane_1 = metal::min(service, (p_69.y < 1460.0) ? parallelRoad : 1000.0);
        float grid_1 = metal::abs(metal::fract(((q_7.y + 29.0) / 145.0) + 0.5) - 0.5) * 145.0;
        float linkRoad = ((metal::abs(u_12) > 337.0) && (p_69.y < 1450.0)) ? grid_1 : 100.0;
        float road = metal::min(lane_1, linkRoad);
        float _e360 = curb_line(road - 5.45, 0.22, fp_14);
        float _e362 = curb_line(road, 0.23, fp_14);
        float dash = _e362 * ((metal::fract((q_7.x + q_7.y) / 10.0) < 0.54) ? 1.0 : 0.0);
        metal::float3 servicePaint = metal::mix(asphalt_1, metal::float3(0.78, 0.756, 0.655), metal::max(_e360, dash));
        float _e382 = curb_line(dz_2, 0.36, fp_14);
        float gate = _e382 * ((link && (p_69.x < 193.0)) ? 1.0 : 0.0);
        metal::float3 pad_3 = metal::mix(slab_1, metal::float3(0.88, 0.49, 0.06), gate);
        metal::float3 strip = metal::mix(pad_3, slab_1 * 0.64, metal::smoothstep(310.0, 319.0, metal::abs(u_12)));
        float endZone = ((p_69.y > 1620.0) && (p_69.x < 47.0)) ? 1.0 : 0.0;
        float _e427 = curb_line(metal::abs(metal::fract((p_69.y - (0.52 * p_69.x)) / 29.0) - 0.5) * 29.0, 0.75, fp_14);
        metal::float3 blast = metal::mix(asphalt_1, metal::float3(0.87, 0.55, 0.07), _e427);
        return metal::mix(servicePaint, metal::mix(strip, blast, endZone), metal::smoothstep(6.0, 6.9, road));
    }
    float near_3 = 1.0 - metal::smoothstep(0.18, 1.35, fp_14);
    metal::float2 slabs = metal::float2(q_7.x / 5.4, (q_7.y + 7.0) / 9.0);
    metal::float2 stitch = metal::abs(metal::fract(slabs + metal::float2(0.5)) - metal::float2(0.5)) * metal::float2(5.4, 9.0);
    float aa_5 = metal::max(0.012, fp_14 * 0.48);
    float gap_5 = 1.0 - metal::smoothstep(0.015, 0.027 + aa_5, metal::min(stitch.x, stitch.y));
    float _e482 = noise(metal::floor(slabs) + metal::float2(42.0, 136.0), noise_tex, repeat_samp);
    float _e485 = noise(q_7 * 21.0, noise_tex, repeat_samp);
    float grain_3 = metal::mix(0.5, _e485, 1.0 - metal::smoothstep(0.024, 0.092, fp_14));
    float _e499 = noise(q_7 * 0.177, noise_tex, repeat_samp);
    float aggregate = (0.926 + (0.085 * _e482)) + (0.036 * _e499);
    asphalt = (metal::float3(0.154, 0.16, 0.166) * aggregate) * (1.0 - ((gap_5 * 0.317) * near_3));
    metal::float3 _e522 = asphalt;
    asphalt = _e522 * ((0.76 + (0.29 * grit_1)) + (0.19 * grain_3));
    float _e529 = noise(q_7 * 0.455, noise_tex, repeat_samp);
    float _e535 = noise(metal::float2((q_7.x * 0.54) + _e529, q_7.y * 0.014), noise_tex, repeat_samp);
    metal::float3 _e544 = asphalt;
    asphalt = _e544 * (1.0 - ((0.17 * near_3) * metal::smoothstep(0.696, 0.82, _e535)));
    color_5 = c_20;
    if ((p_69.x < field_2.z) && (p_69.y < field_2.w)) {
        metal::float3 _e554 = asphalt;
        color_5 = _e554;
        if ((p_69.x > 41.0) || (p_69.y > 1580.0)) {
            metal::float3 _e563 = color_5;
            color_5 = _e563 * 1.28;
        }
        bool lane_2 = (metal::fract((q_7.y + 5.0) / 47.0) < 0.57) && (p_69.y < 1474.0);
        bool bars_1 = (((p_69.y > 1550.0) && (p_69.y < 1599.0)) && (p_69.x < 37.0)) && (metal::fract(p_69.x * 0.19) > 0.29);
        bool mark = ((p_69.y > 1230.0) && (p_69.y < 1283.0)) && (metal::abs(p_69.x - 18.0) < 4.0);
        bool shortmark = (metal::abs(p_69.x - 22.0) < 4.0) && (metal::abs(p_69.y - 1410.0) < 9.0);
        float _e625 = sq(p_69.x - 3.7);
        float wheels = metal::exp(-0.17 * _e625) * (1.0 - metal::smoothstep(0.0, 600.0, metal::abs(p_69.y - 970.0)));
        float _e644 = noise(q_7 * 0.02, noise_tex, repeat_samp);
        float track = metal::abs((p_69.x - 3.61) + (_e644 * 0.59));
        float rubber = 1.0 - metal::smoothstep(0.18, 0.5 + aa_5, track);
        float line = 1.0 - metal::smoothstep(0.018, 0.034 + aa_5, metal::abs(track - 0.43));
        float _e671 = noise(metal::float2(p_69.x * 14.0, q_7.y * 0.15), noise_tex, repeat_samp);
        metal::float3 _e689 = color_5;
        color_5 = _e689 * ((1.0 - (0.3 * wheels)) - ((((0.095 + (0.22 * wheels)) * (rubber + (0.74 * line))) * (0.42 + _e671)) * near_3));
        float centerlight = metal::length(metal::float2(p_69.x - 0.98, metal::abs(metal::fract(q_7.y / 15.0) - 0.5) * 15.0));
        metal::float3 _e705 = color_5;
        color_5 = metal::mix(_e705, metal::float3(0.88, 0.805, 0.533), near_3 * (1.0 - metal::smoothstep(0.062, 0.13 + aa_5, centerlight)));
        float lead = metal::abs(metal::length(metal::float2(47.0 - p_69.x, 47.0 - dz_2)) - 47.0);
        float fastLead = metal::abs((p_69.y - 920.0) - (1.75 * (p_69.x - field_2.z))) * 0.49614;
        if (p_69.x > 2.0) {
            metal::float3 _e743 = color_5;
            float _e749 = curb_line(fastLead, 0.28, fp_14);
            color_5 = metal::mix(_e743, metal::float3(0.91, 0.56, 0.063), _e749);
        }
        if (((dz_2 < 47.0) && (p_69.x > 1.0)) && (p_69.y < cs.y)) {
            metal::float3 _e761 = color_5;
            float _e767 = curb_line(lead, 0.28, fp_14);
            color_5 = metal::mix(_e761, metal::float3(0.91, 0.56, 0.063), _e767);
        }
        bool threshold = (metal::abs(p_69.y - 1601.0) < 1.55) && (p_69.x < 38.0);
        float rx = ((q_7.x > (-0.5 * cs.x)) ? q_7.x : (q_7.x + cs.x)) * metal::sign(q_7.y);
        bool left = (q_7.x > (-0.5 * cs.x)) != (q_7.y > 0.0);
        float dy_1 = 1510.0 - p_69.y;
        if ((metal::abs(dy_1) < 32.0) && (p_69.x < 22.0)) {
            uint tens = (q_7.y > 0.0) ? 3u : 1u;
            uint ones = (q_7.y > 0.0) ? 6u : 8u;
            float _e832 = digit(metal::float2((rx + 8.0) / 18.0, dy_1 / 22.0), tens);
            float _e840 = digit(metal::float2((rx - 8.0) / 18.0, dy_1 / 22.0), ones);
            ident = metal::max(_e832, _e840);
            metal::float2 letter = metal::float2(rx, dy_1 - 23.0);
            bool l_3 = ((metal::abs(letter.x + 4.0) < 1.4) && (metal::abs(letter.y) < 7.0)) || ((metal::abs(letter.y + 6.0) < 1.35) && (metal::abs(letter.x) < 5.0));
            bool r_10 = ((((metal::abs(letter.x + 4.0) < 1.4) && (metal::abs(letter.y) < 7.0)) || ((metal::abs(letter.x) < 5.0) && ((metal::abs(letter.y) < 1.1) || (metal::abs(letter.y - 6.0) < 1.1)))) || (((metal::abs(letter.x - 4.0) < 1.35) && (letter.y > 0.0)) && (letter.y < 6.0))) || (((letter.y < 0.0) && (letter.y > -7.0)) && (metal::abs(letter.x + (0.7 * letter.y)) < 1.6));
            if (left ? l_3 : r_10) {
                ident = 1.0;
            }
        }
        float bars_aa = ((((fp_14 > 3.2) && (p_69.y > 1550.0)) && (p_69.y < 1599.0)) && (p_69.x < 37.0)) ? 0.67 : (bars_1 ? 1.0 : 0.0);
        float _e953 = curb_line(p_69.x - 38.0, 0.71, fp_14);
        float _e957 = curb_line(p_69.x, 0.84, fp_14);
        float edge_9 = metal::max(_e953, lane_2 ? _e957 : 0.0);
        metal::float3 _e960 = color_5;
        float _e965 = ident;
        color_5 = metal::mix(_e960, metal::float3(0.94, 0.912, 0.842), 0.94 * metal::max(metal::max(edge_9, _e965), metal::max(bars_aa, ((threshold || mark) || shortmark) ? 1.0 : 0.0)));
    } else {
        color_5 = (metal::float3(0.345, 0.323, 0.289) * aggregate) * (((0.79 + (0.26 * grit_1)) + (0.14 * grain_3)) - ((0.21 * gap_5) * near_3));
        float curve = ((((dx_2 <= cs.w) && (dz_2 <= cs.w)) && ((p_69.x < taxi.x) || link)) && (p_69.y < cs.y)) ? metal::abs(metal::length(cs.ww - metal::float2(dx_2, dz_2)) - cs.w) : 100.0;
        float through = ((p_69.x <= taxi.x) || link) ? dz_2 : 100.0;
        float fast = (p_69.x <= taxi.x) ? diagonal : 100.0;
        float center_6 = metal::min(metal::min(through, fast), metal::min(curve, dx_2));
        bool stop_1 = ((metal::abs(p_69.x - 73.0) < 2.2) && (dz_2 < 14.0)) && (metal::fract(p_69.x * 0.61) > 0.51);
        float _e1048 = curb_line(center_6, 0.35, fp_14);
        metal::float3 _e1056 = color_5;
        color_5 = _e1056 * (0.8 + (0.2 * metal::smoothstep(0.4, 5.0, center_6)));
        metal::float3 _e1058 = color_5;
        float _e1066 = curb_line(dx_2 - 15.0, 0.19, fp_14);
        color_5 = metal::mix(_e1058, metal::float3(0.89, 0.754, 0.51), (_e1066 * metal::smoothstep(29.0, 36.0, dz_2)) * metal::smoothstep(18.0, 23.0, fast));
        metal::float3 _e1076 = color_5;
        color_5 = metal::mix(_e1076, metal::float3(0.98, 0.566, 0.026), metal::max(_e1048, stop_1 ? 1.0 : 0.0));
    }
    metal::float3 _e1086 = color_5;
    return _e1086;
}

float gear_contact(
    metal::float3 local_3,
    constant Globals& g
) {
    float tire = 0.0;
    uint i_14 = 0u;
    float _e4 = g.canopy_origin.z;
    float _e10 = g.flap.w;
    float _e17 = g.controls.w;
    float _e24 = g.power.w;
    if ((((((_e4 > 0.5) || (_e10 > 0.5)) || (_e17 < 0.9)) || (_e24 >= 9.0)) || (local_3.y >= 0.0)) || (metal::dot(local_3, local_3) > 196.0)) {
        return 1.0;
    }
    metal::float4 _e40 = g.body[0];
    metal::float4 _e45 = g.body[1];
    metal::float4 _e50 = g.body[2];
    metal::float3 body_1 = metal::transpose(metal::float3x3(_e40.xyz, _e45.xyz, _e50.xyz)) * local_3;
    metal::float2 d_13 = body_1.xz / metal::float2(2.65, 7.5);
    float _e61 = sat(metal::dot(d_13, d_13));
    float _e64 = sq(1.0 - _e61);
    float belly = (0.24 * _e64) * (1.0 - metal::smoothstep(1.8, 5.8, -(body_1.y)));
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
            metal::float3 hub = metal::float3(nose_2 ? 0.0 : ((_e87 == 1u) ? -2.17 : 2.17), (nose_2 ? -1.8 : -1.6) + _e100, nose_2 ? -5.13 : 1.02);
            metal::float4x4 _e108 = g.body;
            metal::float3 dz_3 = local_3 - (_e108 * metal::float4(hub, 0.0)).xyz;
            float gap_6 = -(dz_3.y) - (nose_2 ? 0.3 : 0.4);
            metal::float2 offset_5 = body_1.xz - hub.xz;
            float falloff_2 = (1.0 - metal::smoothstep(0.015, 0.46, gap_6)) * (1.0 - metal::smoothstep(-0.12, 0.0, dz_3.y));
            metal::float2 q_22 = offset_5 / metal::float2(0.56, 0.76);
            float _e139 = tire;
            float _e141 = sat(metal::dot(q_22, q_22));
            float _e144 = sq(1.0 - _e141);
            tire = metal::max(_e139, (0.68 * _e144) * falloff_2);
        }
        LOOP_IS_BOUNDED
    }
    float _e157 = g.controls.w;
    float _e161 = tire;
    return 1.0 - (metal::smoothstep(0.9, 0.995, _e157) * (belly + ((1.0 - belly) * _e161)));
}

metal::float3 field_light(
    metal::float2 q_8,
    float fp_15,
    constant Globals& g
) {
    metal::float3 c_21 = {};
    float z_2 = metal::abs(q_8.y);
    float _e10 = g.parallel_field.x;
    float x_4 = metal::min(metal::abs(q_8.x), metal::abs(q_8.x + _e10));
    float pitch_4 = metal::abs(metal::fract((q_8.y / 30.0) + 0.5) - 0.5) * 30.0;
    float r_11 = metal::clamp(fp_15 * 0.52, 0.6, 4.1);
    float _e34 = g.pavement.inner[0].z;
    float _e42 = g.pavement.inner[1].x;
    float _e48 = g.pavement.inner[1].y;
    metal::float3 d_14 = metal::float3(x_4, (x_4 - _e34) + 2.0, ((x_4 - _e42) + _e48) - 0.5);
    metal::float3 dots = metal::exp2(-(((d_14 * d_14) + metal::float3(pitch_4 * pitch_4))) / metal::float3(r_11 * r_11)) * metal::min(1.24, 0.84 / r_11);
    float _e70 = sq((z_2 - 1601.0) / r_11);
    float end_3 = metal::exp2(-(_e70)) * ((x_4 < 46.0) ? 0.64 : 0.0);
    float runway_1 = (dots.x * 0.56) + dots.y;
    c_21 = metal::mix(metal::float3(0.87, 0.91, 1.0), metal::float3(1.0, 0.44, 0.085), metal::smoothstep(1100.0, 1510.0, z_2)) * runway_1;
    metal::float3 _e110 = c_21;
    c_21 = _e110 + ((metal::float3(0.022, 0.235, 1.0) * dots.z) + (metal::float3(0.047, 1.0, 0.55) * end_3));
    float apron_2 = metal::smoothstep(162.0, 238.0, x_4) * (1.0 - metal::smoothstep(380.0, 540.0, x_4));
    metal::float3 _e121 = c_21;
    return (_e121 + (metal::float3(0.007, 0.004, 0.0018) * apron_2)) * (1.0 - metal::smoothstep(1620.0, 1650.0, z_2));
}

metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0;
    float _e7 = noise(v_33 + metal::float2(0.43, 0.0), noise_tex, repeat_samp);
    float _e12 = noise(v_33 - metal::float2(0.43, 0.0), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise(v_33 + metal::float2(0.0, 0.43), noise_tex, repeat_samp);
    float _e23 = noise(v_33 - metal::float2(0.0, 0.43), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::float2(x_5, y_7);
}

metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_22 = {};
    metal::float3 lit_1 = {};
    metal::float3 sky = {};
    float k_8 = metal::rint(s_20.paint.w);
    float _e8 = sat(n_26.y);
    metal::float4 _e13 = g.pavement.inner[0];
    metal::float2 q_23 = p_59.xz - _e13.xy;
    bool airport = (metal::abs(q_23.x + 150.0) < 584.0) && (metal::abs(q_23.y) < 1792.0);
    metal::float3 ambient_2 = metal::float3(0.022, 0.046, 0.104) * (0.54 + (0.46 * _e8));
    float _e37 = city_halo(p_59.xz);
    metal::float3 warm_2 = metal::float3(0.137, 0.057, 0.014) * _e37;
    c_22 = s_20.paint.xyz;
    if (s_20.part < 0.5) {
        if (p_59.y > SNOW_START) {
            metal::float4 _e54 = g.eye;
            metal::float3 _e59 = night_rock(p_59, n_26, metal::normalize(_e54.xyz - s_20.p), g, noise_tex, repeat_samp);
            return _e59;
        }
        metal::float3 _e60 = ridge_color(p_59, n_26, g, noise_tex, repeat_samp);
        if (airport && (p_59.y > 20.0)) {
            metal::float3 _e67 = runway(_e60, q_23, 0.5, 0.0, fp_16, g, noise_tex, repeat_samp);
            float _e72 = gear_contact(s_20.p, g);
            metal::float3 _e74 = field_light(q_23, fp_16, g);
            return (((_e67 * ambient_2) * 0.6) * _e72) + _e74;
        }
        metal::float3 _e76 = city_floor(_e60, p_59, fp_16, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
        return _e76 * (ambient_2 + (warm_2 * 0.25));
    }
    if ((s_20.part == 3.5) && (k_8 == 51.0)) {
        float _e97 = g.eye.w;
        float _e102 = noise((p_59.xz * 0.53) + metal::float2(_e97 * 0.28), noise_tex, repeat_samp);
        return metal::float3(0.004, 0.103, 0.139) * (0.88 + (0.44 * _e102));
    }
    if ((s_20.part == 3.5) && (k_8 == 52.0)) {
        float _e125 = g.eye.w;
        float _e130 = noise((p_59.xz + metal::float2(p_59.y)) - metal::float2(_e125 * 3.0), noise_tex, repeat_samp);
        return metal::float3(0.132, 0.44, 0.53) * (0.75 + (0.58 * _e130));
    }
    if ((s_20.part == 4.0) && (k_8 == 2.0)) {
        float _e148 = g.pavement.inner[0].w;
        float end_4 = metal::abs(q_23.y) - _e148;
        float _e153 = g.eye.w;
        float chase = metal::fract((_e153 * 1.7) + (end_4 / 420.0));
        float flash_1 = (end_4 > 450.0) ? (1.0 - metal::smoothstep(0.045, 0.16, metal::abs(chase - 0.5))) : 0.0;
        metal::float4 _e176 = g.eye;
        float incoming = metal::smoothstep(0.0, 0.4, metal::normalize(_e176.xyz - s_20.p).z * metal::sign(q_23.y));
        metal::float3 _e186 = c_22;
        return _e186 * (0.038 + (incoming * (0.96 + (3.5 * flash_1))));
    }
    if (((s_20.part == 4.0) || ((s_20.part == 3.5) && (k_8 == 47.0))) || ((s_20.part >= 90.0) && (k_8 == 4.0))) {
        metal::float3 _e215 = c_22;
        return (airport ? 1.12 : 4.6) * _e215;
    }
    if ((s_20.part == 7.0) || ((s_20.part == 3.5) && (k_8 == 31.0))) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_59.xz + (_e235 * 0.06)) / metal::float2(470.0), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0) ? n_26 : -(n_26)) + metal::float3(ripple_1.x, 0.0, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5) || (_e277 > 0.5)) || (range_1 >= 2200.0)) || (ray_11.y <= 0.0)) {
            return _e260;
        }
        float strength = (0.14 + (0.68 * metal::pow(1.0 - _e259, 3.0))) * (1.0 - metal::smoothstep(1200.0, 2200.0, range_1));
        CityHit _e308 = city_ray(p_59 + metal::float3(0.0, 0.05, 0.0), ray_11, 850.0, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0) {
            metal::float3 _e312 = street_lux(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0) && (metal::abs(_e308.face.y) < 0.5)) ? 0.68 : 0.0));
        return metal::mix(_e260, (_e260 * 0.28) + glow_1, strength * (1.0 - metal::smoothstep(550.0, 850.0, _e308.d)));
    }
    if (s_20.part == 3.5) {
        if ((k_8 >= 24.0) && (k_8 <= 28.0)) {
            float _e370 = c_22.z;
            float _e378 = c_22.z;
            bool avenue_1 = ((k_8 == 24.0) || ((k_8 == 27.0) && (_e370 >= 4.5))) || ((k_8 == 28.0) && (_e378 > 14.5));
            float _e386 = c_22.z;
            bool riverwalk = (k_8 == 27.0) && (metal::abs(_e386 - 8.5) < 0.01);
            float pitch_5 = riverwalk ? 62.0 : (avenue_1 ? 31.0 : 93.0);
            float dx_3 = metal::abs(metal::fract((s_20.paint.x / pitch_5) + (riverwalk ? 0.0 : 0.5)) - 0.5) * pitch_5;
            float dy_2 = riverwalk ? (s_20.paint.y + 3.39) : (metal::abs(s_20.paint.y) - (s_20.paint.z * 0.43));
            float pool_1 = metal::exp2(-0.023 * ((dx_3 * dx_3) + (dy_2 * dy_2)));
            metal::float3 _e429 = c_22;
            metal::float3 _e430 = district_road(k_8, _e429, p_59, fp_16, noise_tex, repeat_samp);
            metal::float3 _e434 = street_lux(p_59, n_26, blocks, _buffer_sizes);
            float _e448 = c_22.z;
            return (((_e430 * ambient_2) * 0.3) + (_e434 * 0.63)) + ((metal::float3(0.94, 0.387, 0.104) * (0.003 + (0.046 * pool_1))) * (0.68 + (metal::min(_e448, 18.0) * 0.021)));
        }
        if (airport && ((k_8 == 48.0) || (k_8 == 46.0))) {
            float _e466 = noise(p_59.xz * 0.058, noise_tex, repeat_samp);
            metal::float3 _e467 = c_22;
            return ((_e467 * ambient_2) * 0.54) + ((metal::float3(0.019, 0.009, 0.003) * _e466) * _e466);
        }
    }
    if (((s_20.part == 3.5) && (k_8 >= 61.0)) && (k_8 <= 65.0)) {
        if (k_8 == 63.0) {
            metal::float3 _e493 = c_22;
            return metal::float3(0.36, 0.208, 0.102) + (0.08 * _e493);
        }
        if (k_8 == 64.0) {
            float edge_10 = metal::abs(p_59.x - 1917.0);
            float _e505 = sq(edge_10 - 24.0);
            float aisle = metal::exp2(-0.004 * _e505) * (1.0 - metal::smoothstep(-2040.0, -2010.0, p_59.z));
            metal::float3 _e516 = c_22;
            return _e516 * ((metal::float3(0.021, 0.037, 0.071) * (0.5 + (0.7 * _e8))) + (metal::float3(0.14, 0.078, 0.032) * aisle));
        }
        if ((k_8 == 62.0) || (k_8 == 65.0)) {
            metal::float2 q0_ = p_59.xz - metal::float2(1625.0, -3720.0);
            float row_1 = metal::clamp(metal::rint(((q0_.y * 29.0) - (4.4 * q0_.x)) / 1364.8), 0.0, 3.0);
            float col_2 = metal::clamp(metal::rint((q0_.x + (7.0 * row_1)) / 29.0), 0.0, 1.0);
            metal::float2 local_5 = q0_ - metal::float2((29.0 * col_2) - (7.0 * row_1), (46.0 * row_1) + (4.4 * col_2));
            metal::float2 d_15 = metal::abs(metal::float2(metal::dot(local_5, metal::float2(0.988, 0.1544)), metal::dot(local_5, metal::float2(-0.1544, 0.988))));
            float _e591 = sq(d_15.x - 6.0);
            float _e597 = sq(d_15.y - 9.0);
            float spill = metal::exp2((-0.008 * _e591) - (0.007 * _e597));
            float edge_11 = 1.0 - metal::smoothstep(16.0, 28.0, metal::max(d_15.x, d_15.y));
            metal::float3 lux = (metal::float3(0.36, 0.391, 0.416) * (0.1 + (0.9 * spill))) * edge_11;
            metal::float3 _e620 = c_22;
            metal::float3 _e626 = lamp_irradiance(p_59, n_26, false, blocks, _buffer_sizes);
            metal::float3 _e627 = c_22;
            return (_e620 * (lux + (ambient_2 * 0.12))) + (_e626 * _e627);
        }
        float theta_2 = metal::atan2(p_59.x - 1484.0, p_59.z + 2975.0);
        float _e646 = sq(metal::sin(theta_2 * 12.0));
        float graze = ((0.12 + (0.16 * (1.0 - _e8))) + (0.19 * _e646)) * (1.0 - (0.83 * metal::smoothstep(52.0, 83.0, p_59.y)));
        metal::float3 _e659 = c_22;
        return (_e659 * graze) * metal::float3(1.0, 0.812, 0.6);
    }
    bool glass_4 = (s_20.part == 3.5) && ((((k_8 == 32.0) || (k_8 == 37.0)) || (k_8 == 49.0)) || (k_8 == 59.0));
    bool block_2 = (s_20.part == 3.5) && (((k_8 >= 1.0) && (k_8 <= 5.0)) || ((k_8 >= 54.0) && (k_8 <= 58.0)));
    bool terminal_1 = (s_20.part == 8.0) && airport;
    lit_1 = ambient_2 + ((warm_2 * (0.5 + (0.42 * (1.0 - _e8)))) * (1.0 - metal::smoothstep(45.0, 209.0, p_59.y)));
    if (airport) {
        bool east = q_23.x > 0.0;
        float row_2 = east ? ((p_59.z > 6200.0) ? 7040.0 : 4910.0) : 5517.0;
        float last = (east && (p_59.z > 6200.0)) ? 5.0 : 4.0;
        float dz_4 = p_59.z - (row_2 + (64.0 * metal::clamp(metal::rint((p_59.z - row_2) / 64.0), 0.0, last)));
        float dx_4 = p_59.x - (east ? 1357.0 : 602.0);
        float pool_2 = metal::exp2(((-0.0016 * dx_4) * dx_4) - ((0.0031 * dz_4) * dz_4)) * (1.0 - metal::smoothstep(2.0, 10.0, p_59.y - 24.0));
        sky = ambient_2 * 0.64;
        if ((s_20.part == 1.0) && (n_26.y > 0.9)) {
            float _e779 = gear_contact(s_20.p, g);
            metal::float3 _e780 = sky;
            sky = _e780 * _e779;
        }
        metal::float3 _e782 = sky;
        lit_1 = (_e782 + metal::float3(0.017, 0.012, 0.007)) + (metal::float3(0.127, 0.076, 0.033) * pool_2);
    }
    if (!(airport) && ((s_20.part == 3.5) || (s_20.part == 1.0))) {
        bool wall_3 = (metal::abs(n_26.y) < 0.7) && !(glass_4);
        bool masonry_1 = wall_3 && ((block_2 || (s_20.part == 1.0)) || ((k_8 >= 38.0) && (k_8 <= 41.0)));
        metal::float3 _e824 = lamp_irradiance(p_59, n_26, masonry_1, blocks, _buffer_sizes);
        lit_1 = metal::float3(0.0004, 0.00066, 0.0011) + (_e824 * (wall_3 ? 1.78 : 1.0));
    }
    if ((metal::abs(n_26.y) < 0.67) && (((glass_4 || block_2) || terminal_1) || (s_20.part == 1.0))) {
        if (((s_20.part == 3.5) && (k_8 >= 54.0)) && (k_8 <= 59.0)) {
            metal::float3 _e850 = kovik_rooms(k_8, p_59, n_26, fp_16, noise_tex, repeat_samp);
            metal::float3 _e851 = c_22;
            metal::float3 _e852 = lit_1;
            return _e850 + (_e851 * ((0.64 * _e852) + (0.14 * ambient_2)));
        }
        bool ordinary_2 = (s_20.part == 1.0) || ((s_20.part == 3.5) && ((k_8 == 49.0) || ((s_20.paint.w - k_8) > 0.125)));
        metal::float3 _e877 = room_light(p_59, n_26, fp_16, glass_4 || terminal_1, terminal_1, ordinary_2, noise_tex, repeat_samp);
        metal::float3 _e882 = c_22;
        metal::float3 _e883 = lit_1;
        return (_e877 * (airport ? 0.39 : 1.0)) + ((_e882 * _e883) * 0.64);
    }
    metal::float3 _e888 = c_22;
    metal::float3 _e889 = lit_1;
    return (_e888 * _e889) * (1.0 - (0.32 * s_20.occlusion.y));
}

metal::float4 hills(
    Surface s_21,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 rock = {};
    float direct_1 = 0.0;
    float cloud = 1.0;
    metal::float3 n_32 = metal::normalize(s_21.n);
    metal::float3 p_70 = s_21.local;
    metal::float4 _e8 = g.pavement.inner[0];
    metal::float2 q_25 = metal::float3(p_70).xz - _e8.xy;
    bool airport_1 = ((metal::abs(q_25.x + 150.0) < 710.0) && (metal::abs(q_25.y) < 2210.0)) && (s_21.local[1] > 20.0);
    metal::float3 _e28 = metal::fwidth(s_21.local);
    float footprint = metal::max(0.01, metal::length(_e28));
    bool _e31 = at_night(g);
    if (_e31) {
        if (airport_1 || metal::all(metal::abs(metal::float3(p_70).xz - metal::float2(2496.0, -3072.0)) < metal::float2(2048.0, 2560.0))) {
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
        metal::float3 _e71 = runway(_e62, q_25, 0.5, metal::length(s_21.p - _e67.xyz), footprint, g, noise_tex, repeat_samp);
        rock = _e71;
    }
    bool _e72 = no_direct_sun(g);
    if (!(_e72)) {
        metal::float4 _e80 = g.sun;
        float _e83 = sat(metal::dot(n_32, _e80.xyz));
        direct_1 = _e83 * (1.0 - (0.97 * s_21.paint.w));
        metal::float4 _e96 = g.sun;
        float _e106 = g.sun.y;
        float _e113 = noise((metal::float3(p_70).xz + ((_e96.xz * (2600.0 - s_21.local[1])) / metal::float2(metal::max(0.02, _e106)))) * 0.0005, noise_tex, repeat_samp);
        cloud = 1.0 - (0.52 * metal::smoothstep(0.42, 0.72, _e113));
    }
    float _e119 = twilight(g);
    metal::float3 _e120 = rock;
    metal::float3 _e128 = sunColor(g);
    float _e129 = direct_1;
    float _e135 = cloud;
    metal::float3 _e138 = late_fill(g);
    float _e150 = direct_1;
    metal::float3 lit_8 = (_e120 * (1.0 - (s_21.paint.w * 0.2))) * ((_e128 * ((_e129 * (1.19 + (0.64 * _e119))) * _e135)) + (((_e138 * metal::float3(0.184, 0.225, 0.266)) * (0.67 + (0.33 * n_32.y))) * (1.0 - (_e119 * (_e72 ? 0.24 : (0.51 - (0.31 * _e150)))))));
    metal::float3 _e164 = fog(lit_8, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e165 = tonemap(_e164);
    return _e165;
}

float water_shadow(
    metal::float3 p_60,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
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
    float _e9 = noise(xz_4 * 0.038, noise_tex, repeat_samp);
    float _e15 = noise(xz_4 * 0.115, noise_tex, repeat_samp);
    return ((t_5 * metal::mix(0.294, 0.412, lake)) + (_e9 * 0.81)) + (_e15 * 0.24);
}

float shore_wash(
    metal::float2 xz_5,
    float depth_1,
    float dist_11,
    float lake_1,
    float grain,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float d_16 = metal::max(0.0, depth_1) * metal::mix(1.0, 1.85, lake_1);
    float reach_9 = 1.0 - metal::smoothstep(1.5, 7.6, d_16);
    float fine_1 = 1.0 - metal::smoothstep(95.0, 530.0, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367);
    float _e37 = g.eye.w;
    float _e40 = noise((xz_5 * 0.38) + (metal::float2(0.21, -0.32) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21 * (_e40 - 0.5))) + (0.08 * (grain - 0.5))) - 0.5);
    float head = 1.0 - metal::smoothstep(0.03, 0.15, lip_1);
    float back_1 = 1.0 - metal::smoothstep(0.09, 0.36, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise((xz_5 * 1.96) + (metal::float2(0.56, -0.64) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33, 0.68, ((0.43 * _e40) + (0.32 * grain)) + (0.25 * _e76));
    float churn = ((1.0 - metal::smoothstep(0.2, 1.75, d_16)) * (0.09 + (0.4 * streak))) * (0.43 + (0.57 * _e40));
    float _e127 = sat(((churn + (reach_9 * metal::mix(0.25 * streak, (head * (0.18 + (0.88 * streak))) + ((back_1 * streak) * 0.48), fine_1))) * (1.0 - metal::smoothstep(810.0, 1960.0, dist_11))) * metal::mix(1.0, 0.92, lake_1));
    return _e127;
}

metal::float3 surface_swell(
    metal::float2 xz_6,
    constant Globals& g
) {
    float _e4 = g.eye.w;
    metal::float3 _e5 = swell(xz_6, _e4);
    bool _e9 = period_has(PERIOD_STRONG_WAVES, g);
    return _e5 * (_e9 ? 1.38 : 1.0);
}

Surface place(
    MeshIn v_16,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 world_1 = {};
    metal::float3 normal_1 = {};
    metal::float4 farm = metal::float4(-855.0, 8490.0, -448.0, -475.0);
    float ridge_1 = 0.0;
    world_1 = v_16.p;
    normal_1 = v_16.n;
    if ((v_16.part == 4.0) && (v_16.c.w == 2.0)) {
        metal::float4 _e18 = g.pavement.inner[0];
        metal::float2 q_26 = v_16.p.xz - _e18.xy;
        float _e24 = g.parallel_field.x;
        float _e31 = g.parallel_field.x;
        float axis_2 = (q_26.x > (-0.5 * _e31)) ? 0.0 : -(_e24);
        float _e40 = g.pavement.inner[0].x;
        metal::float3 center_7 = metal::float3((_e40 + axis_2) + metal::rint(q_26.x - axis_2), 25.535, v_16.p.z);
        metal::float4 _e52 = g.eye;
        metal::float4 _e57 = g.origin;
        bool _e63 = at_night(g);
        bool _e69 = at_night(g);
        float radius_3 = metal::clamp(metal::length((center_7 - _e52.xyz) - _e57.xyz) * (_e63 ? 0.00255 : 0.00195), 1.0, _e69 ? 4.5 : 10.0);
        metal::float3 _e81 = world_1;
        world_1 = _e81 + metal::float3((v_16.p.xy - center_7.xy) * (radius_3 - 1.0), 0.0);
    }
    if (v_16.part == 88.0) {
        metal::float3 _e86 = world_1;
        float along_1 = metal::dot(_e86.xz - metal::float2(-7968.0, 5088.0), metal::float2(-0.36, 0.9329523));
        float phase_2 = metal::rint(along_1 / 32.0) * 0.76;
        float _e104 = g.eye.w;
        float _e112 = g.climate.x;
        float sway = metal::sin((_e104 * 1.62) + phase_2) * (0.026 + (0.012 * _e112));
        metal::float3 _e123 = world_1;
        world_1 = _e123 + (metal::float3(0.9329523, 0.0, 0.36) * sway);
    } else {
        if (v_16.part == 87.0) {
            metal::float2 q_27 = metal::float2(-7936.0 + ((v_16.c.w - 2.5) * 4.8), 4905.2);
            float _e141 = g.eye.w;
            float roll = 0.046 * metal::sin((_e141 * 1.86) + (v_16.c.w * 1.73));
            metal::float3 _e152 = world_1;
            metal::float2 _e158 = rotate(_e152.xy - metal::float2(q_27.x, 738.0), roll);
            float _e162 = g.eye.w;
            float bob = 0.076 * metal::sin((_e162 * 1.25) + (1.51 * v_16.c.w));
            float _e179 = world_1.z;
            world_1 = metal::float3(_e158 + metal::float2(q_27.x, 738.0 + bob), _e179);
            metal::float2 _e183 = rotate(v_16.n.xy, roll);
            normal_1 = metal::float3(_e183, v_16.n.z);
        } else {
            if ((v_16.part >= 70.0) && (v_16.part < 84.0)) {
                uint bits = static_cast<uint>(v_16.c.w);
                metal::float2 delta_4 = (metal::float2(static_cast<float>(bits & 4095u), static_cast<float>(bits >> 12u)) - metal::float2(2048.0)) / metal::float2(16.0);
                metal::float2 centre = (metal::rint(v_16.p.xz * 16.0) / metal::float2(16.0)) - delta_4;
                metal::float4 _e221 = g.origin;
                metal::float4 _e226 = g.eye;
                float reach_10 = metal::length((centre - _e221.xz) - _e226.xz);
                if (reach_10 < 1008.0) {
                    metal::float3 _e232 = surface_swell(centre, g);
                    metal::float3 wave = _e232 * (1.0 - metal::smoothstep(690.0, 1008.0, reach_10));
                    float strength_1 = (v_16.part >= 79.0) ? 0.39 : 0.76;
                    float _e253 = world_1.y;
                    world_1.y = _e253 + (strength_1 * (wave.x + (metal::dot(wave.yz, delta_4) * 0.22)));
                }
            } else {
                if ((v_16.part > 9.5) && (v_16.part < 58.0)) {
                    int k_9 = static_cast<int>(v_16.part) - 10;
                    int park_1 = k_9 / 16;
                    float i_20 = static_cast<float>((k_9 % 16) / 4);
                    float j_4 = static_cast<float>(k_9 % 4);
                    if (park_1 == 1) {
                        farm = metal::float4(1820.0, 9360.0, 421.0, 453.0);
                    }
                    if (park_1 == 2) {
                        farm = metal::float4(-2690.0, 5280.0, 457.0, 480.0);
                    }
                    metal::float4 _e296 = farm;
                    float _e299 = farm.z;
                    float _e305 = farm.w;
                    metal::float2 centre_1 = _e296.xy + metal::float2((i_20 * _e299) + (j_4 * 31.0), (j_4 * _e305) - (i_20 * 79.0));
                    float _e313 = hash(v_16.part);
                    float _e319 = g.eye.w;
                    float _e323 = hash(v_16.part + 0.3);
                    float a_22 = (_e313 * 6.28) + (_e319 * (0.77 + (0.11 * _e323)));
                    metal::float2 _e332 = rotate(v_16.p.xy, a_22);
                    metal::float3 pos_3 = metal::float3(_e332, v_16.p.z) + metal::float3(0.0, 128.0, 8.31);
                    metal::float2 _e343 = rotate(pos_3.xz, -0.486);
                    metal::float2 xz_7 = _e343 + centre_1;
                    world_1 = metal::float3(xz_7.x, pos_3.y, xz_7.y);
                    metal::float2 _e351 = rotate(v_16.n.xy, a_22);
                    metal::float3 n_33 = metal::float3(_e351, v_16.n.z);
                    metal::float2 _e357 = rotate(n_33.xz, -0.486);
                    normal_1 = metal::float3(_e357.x, n_33.y, _e357.y);
                } else {
                    if (v_16.part == 6.0) {
                        metal::float3 _e374 = surface_swell(metal::rint(v_16.p.xz / metal::float2(10.0)) * 10.0, g);
                        float _e378 = world_1.y;
                        world_1.y = _e378 + (_e374.x * 0.5);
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
    metal::float3 local_6 = (v_16.part == 3.5) ? (p_71 - _e390.xyz) : _e387;
    bool _e399 = no_direct_sun(g);
    if (!(_e399)) {
        if (v_16.part == 7.0) {
            bool _e408 = sunset(g);
            if ((v_16.c.w <= -1.0) && _e408) {
                ridge_1 = -1.0 - v_16.c.w;
            } else {
                metal::float3 _e414 = world_1;
                float _e415 = water_shadow(_e414, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
                ridge_1 = _e415;
            }
        } else {
            if ((v_16.part == 86.0) || (v_16.part == 89.0)) {
                metal::float3 _e423 = world_1;
                float _e424 = ridge_eclipse(_e423, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
                ridge_1 = _e424;
            }
        }
    }
    metal::float4x4 _e427 = g.vp;
    metal::float3 _e431 = normal_1;
    float _e433 = ridge_1;
    return Surface {_e427 * metal::float4(p_71, 1.0), p_71, _e431, payload, local_6, v_16.part, metal::float2(_e433, 0.0)};
}

metal::float4 landscape(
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
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_27 = {};
    float vis_3 = 0.0;
    float jet_1 = 1.0;
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::float3(0.62, 0.75, 0.76);
    metal::float3 surface = {};
    float exposed = 1.0;
    metal::float3 finish = {};
    metal::float3 reflectedSky = metal::float3(0.0);
    float contact_1 = 1.0;
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_72 = (s_22.part == 3.5) ? (s_22.local + (_e5.xyz + _e9.xyz)) : s_22.local;
    metal::float3 _e22 = district_normal(s_22.n, s_22.local, s_22.part == 3.5, g);
    n_27 = _e22;
    metal::float4 _e27 = g.eye;
    float dist_16 = metal::length(s_22.p - _e27.xyz);
    metal::float3 _e44 = n_27;
    if ((((s_22.part == 3.5) && (s_22.paint.w >= 53.9)) && (s_22.paint.w < 60.1)) && (metal::dot(_e44, s_22.local) > 0.0)) {
        metal::float3 _e50 = n_27;
        n_27 = -(_e50);
    }
    metal::float3 _e54 = metal::fwidth(s_22.local);
    float footprint_1 = metal::max(0.01, metal::length(_e54));
    bool base_5 = s_22.part < 0.5;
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
    bool airport_2 = (metal::abs(runway_q.x + 150.0) < 710.0) && (metal::abs(runway_q.y) < 2210.0);
    if ((base_5 && (dist_16 >= 5180.0)) && !(airport_2)) {
        metal::float4 _e89 = hills(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
        return _e89;
    }
    bool _e90 = no_direct_sun(g);
    float _e99 = n_27.y;
    float _e108 = g.flap.w;
    float _e115 = g.controls.w;
    float _e122 = g.power.w;
    bool landing_1 = (((airport_2 && (base_5 || ((s_22.part == 1.0) && (_e99 > 0.9)))) && (_e108 < 0.5)) && (_e115 > 0.9)) && (_e122 < 12.0);
    if (!(_e90)) {
        float _e128 = flight_sun(s_22.p, g, shadow_tex, shadow_sampler);
        if (landing_1) {
            jet_1 = _e128;
        }
        float _e131 = crown_sun(p_72, dist_16, g, shadow_sampler, leafDepth);
        vis_3 = (landing_1 ? 1.0 : _e128) * _e131;
        if ((((((base_5 || (s_22.part == 1.0)) || (s_22.part == 7.0)) || (s_22.part == 86.0)) || (s_22.part == 89.0)) || (s_22.part == 90.0)) || (s_22.part == 3.0)) {
            float _e157 = detail_sun(p_72, dist_16, g, nativeScene);
            float _e158 = vis_3;
            vis_3 = _e158 * _e157;
        }
        float _e163 = g.optics.x;
        if (_e163 < 0.5) {
            float _e167 = district_shadow(s_22.p, g, shadow_sampler, district_depth);
            float _e168 = vis_3;
            vis_3 = _e168 * _e167;
        } else {
            float _e173 = g.origin.w;
            if (_e173 < 0.5) {
                float _e176 = town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                float _e177 = vis_3;
                vis_3 = _e177 * _e176;
            }
        }
        if (((s_22.part == 7.0) || (s_22.part == 86.0)) || (s_22.part == 89.0)) {
            float _e196 = vis_3;
            vis_3 = _e196 * (1.0 - (0.97 * s_22.occlusion.x));
        }
        bool _e199 = architectural_surface(s_22.part);
        float _e200 = vis_3;
        metal::float3 _e204 = n_27;
        metal::float4 _e207 = g.sun;
        if ((_e199 && (_e200 > 0.04)) && (metal::dot(_e204, _e207.xyz) > 0.0)) {
            float _e213 = building_eclipse(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);
            float _e218 = vis_3;
            vis_3 = _e218 * (1.0 - (0.97 * _e213));
        }
    }
    c_23 = s_22.paint.xyz;
    float _e226 = fbm(p_72.xz * 0.00073, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0 : ((0.9 + (0.1 * _e226)) * _e231);
    if (s_22.part == 7.0) {
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet(p_72.xz, _e242, metal::float4(0.106, 0.069, 0.043, 0.026), metal::float4(0.198, 0.276, 0.236, 0.406), metal::float4(-0.144, -0.118, -0.279, 0.082), metal::float4(3.24, 1.36, 4.91, 0.77));
        float _e266 = sat(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06, 0.42, s_22.paint.y);
        metal::float2 current = (metal::float2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4 + (5.8 * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24);
        metal::float2 advect = (current * (phase_3 - 0.5)) * 4.16667;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5) - 0.5)) * 4.16667;
        float weight_1 = metal::abs((phase_3 * 2.0) - 1.0);
        float _e315 = noise((p_72.xz - advect) * 0.115, noise_tex, repeat_samp);
        float _e320 = noise((p_72.xz - next) * 0.115, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient((p_72.xz + (metal::float2(-0.31, 0.24) * _e329)) / metal::float2(298.0), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate(p_72.xz, 1.6);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient((_e340 + (metal::float2(0.27, -0.11) * _e347)) / metal::float2(95.0), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14) + (_e353 * 0.052);
        metal::float2 ripples = ((micro * metal::mix(0.44, 1.0, _e266)) + ((current * (stream - 0.5)) * 0.055)) * (1.0 - metal::smoothstep(95.0, 675.0, dist_16));
        bool _e378 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62, 1.0, _e266) : 1.0;
        bool _e394 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52 + (0.64 * stream)) * (1.0 - (0.8 * metal::smoothstep(300.0, 1800.0, dist_16)))) : 1.0;
        metal::float3 slopes = ((metal::float3(-(_e263.y), 0.0, -(_e263.z)) * metal::mix(0.42, 0.85, _e266)) * jitter) + metal::float3(ripples.x, 0.0, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0 - (0.64 * metal::smoothstep(0.7, 5.0, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0, p_72.y - _e442);
        float _e447 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0 + metal::rsqrt(0.44 + ((0.56 * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02, 0.45, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::float3(0.33, 0.155, 0.147), metal::float3(0.64, 0.39, 0.44), sediment));
        metal::float3 bottom_1 = metal::mix(metal::float3(0.172, 0.157, 0.118), metal::float3(0.113, 0.112, 0.085), sediment);
        metal::float3 scatter_1 = metal::mix(metal::float3(0.009, 0.033, 0.046), metal::float3(0.015, 0.039, 0.038), sediment);
        float _e496 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::float3(1.0), metal::float3(0.61, 0.48, 0.63), _e496);
        bool _e504 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::float3(0.7, 0.34, 0.62) : fill_2);
        float _e516 = noise((p_72.xz * 0.087) + (0.08 * metal::float2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise((p_72.xz - advect) * metal::float2(0.31, 0.135), noise_tex, repeat_samp);
        float _e531 = noise((p_72.xz - next) * metal::float2(0.31, 0.135), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38, 0.74, braid);
        float _e547 = noise((p_72.xz * 0.54) + metal::float2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55, 0.81, stream) * (0.48 + (0.52 * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0 - metal::smoothstep(0.16, 0.91, depth_4)) * metal::smoothstep(0.46, 0.81, braid)) * (0.34 + (0.23 * metal::sin((_e263.x * 4.0) + _e568))), (riffles * whitewater) * (0.2 + (0.56 * (1.0 - metal::smoothstep(1.0, 7.0, depth_4)))));
        float grazing_1 = 1.0 - _e447;
        float fresnel_3 = (0.046 + (0.83 * metal::pow(grazing_1, 4.0))) * (1.0 - (0.58 * rapid));
        bool _e608 = period_has(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::float3(0.5, 0.36, 0.51);
        }
        bool _e614 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95)) && (depth_4 < 4.2)) && (dist_16 < 1960.0)) {
            float _e624 = foam_1;
            float _e627 = shore_wash(p_72.xz, depth_4, dist_16, 1.0, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0 - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light(light_5 * _e638);
        bool _e642 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0 : (_e642 ? _e640 : metal::mix(0.65, 1.0, _e636));
        bool _e649 = period_has(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24 : 0.46, 1.0, _e654);
        metal::float3 _e656 = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0, exposure_4, 0.14 + (0.6 * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::float2(-7936.0, 4912.0));
        float pier = metal::min(metal::max(foot_3.x - 18.0, foot_3.y - 4.0), metal::max(foot_3.x - 2.5, metal::abs(p_72.z - 4948.0) - 32.0));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0) / 4.8) + 2.5), 0.0, 5.0);
        metal::float2 mooring = p_72.xz - metal::float2(-7936.0 + (4.8 * (pitch_6 - 2.5)), 4905.2);
        float hull = metal::length(mooring * metal::float2(1.04, 0.41));
        float hull_ao = 0.44 + (0.56 * metal::smoothstep(0.32, 1.39, hull + (0.42 * _e263.x)));
        float contact_2 = (0.64 + (0.36 * metal::smoothstep(-1.0, 2.56, pier + (0.53 * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95 + (0.1 * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0) * 0.93) * (_e761 ? metal::smoothstep(0.04, 0.45, _e758) : 1.0);
        metal::float3 _e764 = sunColor(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5) {
            float plunge = metal::smoothstep(0.52, 2.5, s_22.paint.y) * metal::smoothstep(0.14, 0.7, _e266);
            bool east_1 = p_72.x > 7300.0;
            bool upper_2 = p_72.z < -5700.0;
            metal::float2 pivot_3 = (p_72.x < 3500.0) ? metal::float2(3276.0, -4989.0) : (east_1 ? metal::float2(9048.0, -4722.0) : (upper_2 ? metal::float2(5071.0, -7345.0) : metal::float2(5637.0, -4207.0)));
            metal::float2 lateral_2 = (p_72.x < 3500.0) ? metal::float2(0.9, 0.436) : (east_1 ? metal::float2(0.841, 0.541) : (upper_2 ? metal::float2(0.982, 0.189) : metal::float2(0.985, 0.173)));
            float _e838 = g.eye.w;
            float _e845 = noise3_((p_72 * 0.04) + metal::float3(0.0, _e838 * 0.45, 0.0), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6 * _e845);
            float _e853 = sat(s_22.paint.w - 1.0);
            float _e862 = g.eye.w;
            float _e867 = noise(metal::float2(crossflow * 0.081, (p_72.y * 0.009) + (_e862 * 0.23)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise(metal::float2((crossflow * 0.32) + _e867, (p_72.y + (31.0 * _e875)) * 0.042), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise(metal::float2((crossflow * 0.77) + (0.33 * _e867), (p_72.y + (47.0 * _e892)) * 0.078), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22, 0.79, ((0.42 * _e867) + (0.38 * _e882)) + (0.2 * _e899));
            metal::float3 aerated = metal::mix(metal::float3(0.037, 0.144, 0.165), metal::float3(0.53, 0.67, 0.725), 0.07 + (0.89 * strands));
            float wash = metal::smoothstep(0.034, 0.29, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44, 0.82, (stream + (0.18 * (braid - 0.5))) + (0.22 * (_e899 - 0.5)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::float3(0.52, 0.68, 0.73) * shade_lake, (wash * breaking) * 0.57);
            float froth = metal::smoothstep(0.17, 0.81, (_e853 * 1.28) + (0.49 * (stream - 0.45))) * metal::smoothstep(0.01, 0.16, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise((p_72.xz * 0.16) + metal::float2(_e975 * 0.83), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22, 0.76, _e980 + (0.44 * (stream - 0.5)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::float3(0.57, 0.73, 0.77) * shade_lake, froth * (0.51 + (0.49 * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38, 1.0, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset(g);
        if (_e1007 && (s_22.paint.w > 0.5)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::float3(1.03, 0.67, 0.84);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap(_e1021);
        return _e1022;
    } else {
        if (s_22.part < 0.5) {
            metal::float4 _e1030 = g.pavement.inner[0];
            if (metal::all(metal::abs(runway_q) < _e1030.zw)) {
                float _e1039 = noise(p_72.xz * 0.84, noise_tex, repeat_samp);
                metal::float3 _e1040 = runway(metal::float3(0.0), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
                c_23 = _e1040;
                if (dist_16 < 380.0) {
                    float _e1046 = noise(p_72.xz * 3.31, noise_tex, repeat_samp);
                    metal::float3 _e1051 = c_23;
                    c_23 = _e1051 * (0.92 + (_e1046 * 0.16));
                }
                float _e1059 = vis_3;
                vis_3 = _e1059 * (1.0 - (0.97 * s_22.paint.w));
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
            float _e1088 = fbm((p_72.xz + metal::float2(p_72.y * 0.21, p_72.y * 0.14)) * 0.026, noise_tex, repeat_samp);
            float _e1092 = n_27.y;
            float rock_3 = metal::smoothstep(0.196, 0.517, (1.0 - _e1092) + (0.16 * _e1088));
            float _e1102 = fbm(p_72.xz * 0.0031, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::float3(0.067, 0.133, 0.047), metal::float3(0.36, 0.32, 0.137), _e1102 * _e1102);
            c_23 = metal::mix(fields, metal::float3(0.013, 0.066, 0.042), metal::smoothstep(0.46, 0.66, (_e1088 * 0.41) + (_e1102 * 0.59)));
            metal::float3 _e1126 = c_23;
            c_23 = metal::mix(_e1126, metal::float3(0.148, 0.136, 0.115) * (0.53 + (_e1088 * 0.97)), rock_3);
            metal::float3 _e1146 = c_23;
            c_23 = metal::mix(metal::float3(0.61, 0.467, 0.261) * (0.79 + (0.26 * _e1088)), _e1146, metal::smoothstep(0.55, 5.8, p_72.y + (2.0 * _e1102)));
            float _e1173 = fbm(metal::float2((p_72.x * 0.031) + (p_72.z * 0.026), (p_72.y * 0.064) + (metal::sin(p_72.z * 0.004) * 0.66)), noise_tex, repeat_samp);
            float _e1186 = fbm(metal::float2((p_72.z + (p_72.x * 0.67)) * 0.018, (p_72.y * 0.009) + _e1102), noise_tex, repeat_samp);
            float _e1204 = fbm(metal::float2((p_72.x - p_72.z) * 0.02, ((p_72.y + (p_72.x * 0.037)) + (p_72.z * 0.17)) * 0.151), noise_tex, repeat_samp);
            metal::float3 _e1212 = c_23;
            c_23 = _e1212 * ((0.4 + (_e1088 * 0.45)) + (_e1173 * 0.27));
            metal::float3 _e1223 = c_23;
            c_23 = _e1223 * metal::mix(1.0, (0.49 + (_e1186 * 0.52)) + (_e1204 * 0.44), rock_3);
            float _e1228 = n_27.y;
            float grove = ((1.0 - metal::smoothstep(0.31, 0.58, 1.0 - _e1228)) * metal::smoothstep(15.0, 100.0, p_72.y)) * (1.0 - metal::smoothstep(760.0, 1190.0, p_72.y));
            metal::float3 _e1246 = c_23;
            float _e1254 = noise(p_72.xz * 0.25, noise_tex, repeat_samp);
            c_23 = metal::mix(_e1246, metal::float3(0.013, 0.067, 0.034) * (0.48 + (_e1254 * 0.91)), grove * metal::smoothstep(0.32, 0.65, _e1102));
            float _e1283 = fbm(metal::float2((((p_72.x * 0.75) - p_72.z) * 0.0065) + (_e1102 * 0.82), (p_72.y + (p_72.z * 0.26)) * 0.019), noise_tex, repeat_samp);
            float _e1289 = noise((p_72.xz * 0.134) + metal::float2(_e1102), noise_tex, repeat_samp);
            float _e1293 = noise(p_72.xz * 0.284, noise_tex, repeat_samp);
            float canopy = _e1289 + (0.39 * _e1293);
            float local_7 = metal::mix(1.0, 0.32 + (0.99 * canopy), grove);
            metal::float3 _e1313 = c_23;
            c_23 = _e1313 * ((local_7 * (0.75 + (0.43 * _e1283))) * (0.88 + (0.22 * _e1186)));
            metal::float3 _e1315 = crags(p_72, footprint_1, noise_tex, repeat_samp);
            metal::float3 outcrop = _e1315 * ((0.61 + (0.57 * _e1283)) + (0.35 * _e1088));
            metal::float3 _e1324 = c_23;
            c_23 = metal::mix(_e1324, outcrop, (0.84 * rock_3) * (1.0 - metal::smoothstep(890.0, 1270.0, (p_72.y - (400.0 * rock_3)) + ((_e1088 - 0.5) * 262.0))));
            metal::float3 _e1351 = c_23;
            c_23 = _e1351 * (1.0 - ((0.19 * metal::smoothstep(0.42, 0.76, _e1173)) * rock_3));
            if (p_72.y > SNOW_START) {
                metal::float3 _e1356 = n_27;
                metal::float4 _e1357 = snowpack(p_72, _e1356, _e1088, noise_tex, repeat_samp);
                metal::float3 _e1358 = c_23;
                c_23 = metal::mix(_e1358, _e1357.xyz, _e1357.w);
                exposed = 1.0 - _e1357.w;
            }
            float _e1365 = exposed;
            if ((rock_3 * _e1365) > 0.001) {
                metal::float3 _e1369 = n_27;
                metal::float3 _e1370 = n_27;
                metal::float3 _e1371 = rock_face(p_72, _e1370, footprint_1, noise_tex, repeat_samp);
                float _e1372 = exposed;
                n_27 = metal::normalize(metal::mix(_e1369, _e1371, rock_3 * _e1372));
            }
            float _e1382 = vis_3;
            vis_3 = _e1382 * (1.0 - (0.97 * s_22.paint.w));
            metal::float3 _e1390 = c_23;
            c_23 = _e1390 * (1.0 - (0.2 * s_22.paint.w));
            float _e1395 = noise(p_72.xz * 0.72, noise_tex, repeat_samp);
            float _e1399 = noise(p_72.xz * 0.121, noise_tex, repeat_samp);
            float wetline = (p_72.y + (0.54 * _e1395)) + (0.71 * _e1399);
            if ((p_72.y > 690.0) && (p_72.y < 1292.0)) {
                bool west = (((p_72.x + 6800.0) * (p_72.x + 6800.0)) + ((p_72.z - 4340.0) * (p_72.z - 4340.0))) < 8317440.0;
                bool east_2 = (((p_72.x - 8920.0) * (p_72.x - 8920.0)) + ((p_72.z + 7930.0) * (p_72.z + 7930.0))) < 7182400.0;
                if (west || east_2) {
                    float h_10 = p_72.y - (west ? 738.0 : 1264.0);
                    float rim_4 = (metal::smoothstep(-1.0, 0.3, h_10) * (1.0 - metal::smoothstep(0.75, 6.8, h_10 + (_e1399 * 2.0)))) * 0.88;
                    metal::float3 gravel = metal::mix(metal::float3(0.14, 0.127, 0.095), metal::float3(0.32, 0.285, 0.216), _e1395);
                    metal::float3 _e1477 = c_23;
                    c_23 = metal::mix(_e1477, gravel * (0.55 + (0.45 * metal::smoothstep(0.2, 2.1, h_10))), rim_4);
                }
            }
            float tide = (1.0 - metal::smoothstep(1.0, 2.48, wetline)) * metal::smoothstep(-2.5, 0.0, p_72.y);
            metal::float3 _e1501 = c_23;
            c_23 = _e1501 * (1.0 - (tide * 0.47));
            if ((p_72.y < 5.9) && (dist_16 < 740.0)) {
                float beach = 1.0 - metal::smoothstep(1.9, 5.9, p_72.y);
                metal::float2 _e1517 = rotate(p_72.xz, 0.61);
                metal::float2 dunes = _e1517 * metal::float2(0.57, 2.29);
                float _e1528 = noise(dunes * 0.077, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07 * _e1399)) + (_e1528 * 6.42));
                float _e1536 = noise(p_72.xz * 7.25, noise_tex, repeat_samp);
                float close = 1.0 - metal::smoothstep(0.08, 0.41, footprint_1);
                float grain_4 = ((0.28 * (_e1536 - 0.5)) - (0.33 * metal::smoothstep(0.83, 0.97, _e1536))) * close;
                float line_1 = 0.16 * metal::smoothstep(0.66, 0.81, _e1395);
                metal::float3 _e1576 = c_23;
                c_23 = _e1576 * (1.0 + ((beach * ((((0.064 * dune) + grain_4) + (0.14 * (_e1399 - 0.5))) - line_1)) * (1.0 - metal::smoothstep(430.0, 740.0, dist_16))));
                metal::float3 _e1584 = c_23;
                c_23 = _e1584 + ((metal::float3(0.004, 0.012, 0.02) * beach) * tide);
            }
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68, 0.95, _e1589) * metal::smoothstep(2.0, 8.0, p_72.y)) * (1.0 - metal::smoothstep(670.0, 1010.0, p_72.y));
            metal::float2 _e1605 = rotate(p_72.xz, 0.417);
            float _e1612 = noise((_e1605 * metal::float2(0.064, 0.48)) + metal::float2(_e1283), noise_tex, repeat_samp);
            float _e1619 = noise((_e1605 * 0.109) + metal::float2(_e1399 * 0.24), noise_tex, repeat_samp);
            float _e1624 = noise(_e1605 * metal::float2(0.61, 1.31), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43, 0.8, ((0.41 * _e1102) + (0.35 * _e1619)) + (0.24 * _e1399));
            metal::float3 turf = metal::mix(metal::float3(0.041, 0.088, 0.034), metal::float3(0.252, 0.2, 0.091), fieldWear);
            metal::float3 _e1645 = c_23;
            c_23 = metal::mix(_e1645, turf, (0.42 * flats) * (1.0 - (0.72 * grove)));
            metal::float3 _e1683 = c_23;
            c_23 = _e1683 * (1.0 + (flats * (((0.34 * (_e1619 - 0.5)) + ((0.23 * (_e1612 - 0.5)) * (1.0 - metal::smoothstep(0.6, 2.2, footprint_1)))) + ((0.24 * (_e1624 - 0.5)) * (1.0 - metal::smoothstep(0.18, 0.8, footprint_1))))));
            metal::float3 _e1685 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
            metal::float3 _e1686 = c_23;
            metal::float3 _e1687 = n_27;
            metal::float3 _e1688 = neighbourhood(_e1686, p_72, footprint_1, _e1687, noise_tex, repeat_samp);
            c_23 = _e1688;
            float _e1692 = n_27.y;
            float lotMask = metal::smoothstep(0.87, 0.98, _e1692) * metal::smoothstep(1.3, 3.5, p_72.y);
            metal::float3 _e1699 = c_23;
            c_23 = metal::mix(_e1699, metal::float3(0.029, 0.086, 0.024) * (0.66 + (0.72 * _e1619)), (_e1685.z * lotMask) * 0.93);
            if (_e1685.y > 0.0) {
                metal::float2 slab_2 = p_72.xz / metal::float2(3.6);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::float2(0.5)) * 3.6;
                float cut_2 = (1.0 - metal::smoothstep(0.009, 0.024 + (footprint_1 * 0.45), metal::min(joint_6.x, joint_6.y))) * (1.0 - metal::smoothstep(0.05, 0.47, footprint_1));
                float _e1753 = noise(metal::floor(slab_2 + metal::float2(0.5)), noise_tex, repeat_samp);
                metal::float3 cement = metal::float3(0.272, 0.264, 0.244) * (((0.73 + (0.18 * _e1753)) + (0.32 * _e1624)) - (0.29 * cut_2));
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
            float _e1787 = noise(p_72.xz * 0.84, noise_tex, repeat_samp);
            metal::float3 _e1788 = runway(_e1776, p_72.xz - _e1781.xy, _e1787, dist_16, footprint_1, g, noise_tex, repeat_samp);
            c_23 = _e1788;
            if (dist_16 < 380.0) {
                float _e1794 = noise(p_72.xz * 3.31, noise_tex, repeat_samp);
                metal::float3 _e1799 = c_23;
                c_23 = _e1799 * (0.92 + (_e1794 * 0.16));
            }
            if ((dist_16 > 2170.0) && !(airport_2)) {
                metal::float3 _e1805 = c_23;
                metal::float3 _e1806 = n_27;
                float _e1807 = vis_3;
                metal::float3 _e1812 = land_radiance(_e1805, p_72, _e1806, dist_16, light_5 * _e1807, s_22.part, s_22.paint.xyz, g, height_tex);
                metal::float3 _e1814 = fog(_e1812, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1815 = tonemap(_e1814);
                metal::float4 _e1816 = hills(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
                return metal::mix(_e1815, _e1816, metal::smoothstep(3290.0, 5180.0, dist_16));
            }
        } else {
            if (s_22.part >= 90.0) {
                metal::float4 _e1827 = g.eye;
                metal::float3 _e1831 = n_27;
                metal::float3 _e1833 = sky_from(p_72, metal::reflect(metal::normalize(s_22.p - _e1827.xyz), _e1831), g, noise_tex, repeat_samp, twilight_map);
                if (s_22.paint.w == 4.0) {
                    metal::float3 _e1838 = c_23;
                    metal::float3 _e1842 = fog(_e1838 * 2.5, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                    metal::float4 _e1843 = tonemap(_e1842);
                    return _e1843;
                }
                if (s_22.paint.w == 3.0) {
                    metal::float3 _e1848 = c_23;
                    c_23 = (0.42 * _e1848) + (0.61 * _e1833);
                }
                if (s_22.paint.w == 2.0) {
                    metal::float3 _e1858 = c_23;
                    c_23 = metal::mix(_e1858, _e1833, 0.29);
                }
                metal::float4 _e1864 = g.eye;
                metal::float3 _e1868 = n_27;
                metal::float3 glint = metal::reflect(metal::normalize(s_22.p - _e1864.xyz), _e1868);
                metal::float4 _e1873 = g.eye;
                metal::float3 _e1877 = n_27;
                float facing_1 = 1.0 - metal::abs(metal::dot(metal::normalize(s_22.p - _e1873.xyz), _e1877));
                metal::float4 _e1884 = g.sun;
                float _e1887 = sat(metal::dot(glint, _e1884.xyz));
                float _e1892 = vis_3;
                float coat_1 = (metal::pow(_e1887, 93.0) * 0.79) * _e1892;
                metal::float3 _e1894 = c_23;
                metal::float3 _e1902 = sunColor(g);
                c_23 = metal::mix(_e1894, _e1833, 0.037 + (((0.137 * facing_1) * facing_1) * facing_1)) + (coat_1 * _e1902);
                float _e1908 = noise(p_72.xz * 3.7, noise_tex, repeat_samp);
                metal::float3 _e1913 = c_23;
                c_23 = _e1913 * (0.965 + (0.062 * _e1908));
            } else {
                if (s_22.part == 88.0) {
                    metal::float4 _e1921 = g.eye;
                    metal::float3 v_34 = metal::normalize(s_22.p - _e1921.xyz);
                    metal::float3 _e1925 = n_27;
                    metal::float3 _e1927 = sky_from(p_72, metal::reflect(v_34, _e1925), g, noise_tex, repeat_samp, twilight_map);
                    float _e1929 = c_23.z;
                    float _e1931 = c_23.x;
                    if (_e1929 > (_e1931 + 0.06)) {
                        metal::float3 _e1935 = n_27;
                        float _e1940 = sat(1.0 - metal::abs(metal::dot(v_34, _e1935)));
                        float tint_5 = 0.24 + (0.53 * metal::pow(_e1940, 4.0));
                        float band_4 = 1.0 - metal::smoothstep(0.06, 0.23, metal::abs(metal::fract((p_72.x + p_72.z) * 0.72) - 0.5));
                        metal::float3 _e1961 = c_23;
                        c_23 = metal::mix(_e1961, _e1927, tint_5) * (0.77 + (0.24 * band_4));
                    } else {
                        metal::float3 _e1970 = c_23;
                        c_23 = _e1970 + (0.071 * _e1927);
                    }
                } else {
                    if (s_22.part == 87.0) {
                        metal::float4 _e1978 = g.eye;
                        metal::float3 _e1982 = n_27;
                        float _e1985 = sat(metal::abs(metal::dot(metal::normalize(s_22.p - _e1978.xyz), _e1982)));
                        float rim_5 = metal::pow(1.0 - _e1985, 3.0);
                        metal::float3 _e1992 = horizon(g);
                        metal::float3 _e1994 = c_23;
                        c_23 = _e1994 + ((0.13 * rim_5) * _e1992);
                    } else {
                        if (s_22.part == 86.0) {
                            float shelf_1 = s_22.paint.w;
                            float _e2007 = noise3_((p_72 * 0.416) + metal::float3(shelf_1 * 5.0), noise_tex, repeat_samp);
                            float _e2015 = noise3_((p_72 * metal::float3(0.95, 3.0, 1.4)) + metal::float3(_e2007), noise_tex, repeat_samp);
                            float _e2018 = noise3_(p_72 * 5.1, noise_tex, repeat_samp);
                            float _e2022 = n_27.y;
                            float _e2023 = sat(_e2022);
                            float moss = metal::smoothstep(0.63, 0.98, _e2015 + (0.25 * _e2023)) * metal::smoothstep(0.67, 1.7, p_72.y);
                            metal::float3 _e2034 = surface_swell(p_72.xz, g);
                            float _e2043 = noise(p_72.xz * 0.71, noise_tex, repeat_samp);
                            float waterline = ((_e2034.x * 0.36) + 0.63) + (0.32 * _e2043);
                            float damp = 1.0 - metal::smoothstep(waterline - 0.19, waterline + 0.55, p_72.y);
                            metal::float3 lichen = metal::float3(0.203, 0.227, 0.06) * (0.56 + (0.51 * _e2018));
                            float mica = ((0.66 + (0.38 * _e2007)) + (0.35 * (_e2015 - 0.5))) + (0.17 * _e2018);
                            metal::float3 _e2076 = c_23;
                            c_23 = metal::mix(_e2076 * mica, lichen, moss * 0.49);
                            metal::float4 _e2084 = g.eye;
                            metal::float3 _e2088 = n_27;
                            metal::float4 _e2092 = g.sun;
                            float _e2095 = sat(metal::dot(metal::reflect(metal::normalize(s_22.p - _e2084.xyz), _e2088), _e2092.xyz));
                            float spec = metal::pow(_e2095, 57.0);
                            metal::float3 _e2098 = c_23;
                            metal::float3 _e2099 = c_23;
                            metal::float3 _e2107 = sunColor(g);
                            float _e2111 = vis_3;
                            c_23 = metal::mix(_e2098, ((_e2099 * 0.54) + metal::float3(0.01, 0.026, 0.026)) + (((_e2107 * 0.37) * spec) * _e2111), damp);
                        } else {
                            if (s_22.part == 85.0) {
                                metal::float2 line_2 = metal::float2(metal::dot(p_72.xz, metal::float2(0.487, 0.81)), p_72.y);
                                float wood_2 = 1.0 - metal::smoothstep(0.005, 0.028 + footprint_1, metal::abs(metal::fract(line_2.y * 6.0) - 0.5));
                                float _e2145 = noise(metal::float2(line_2.x * 1.45, line_2.y * 22.0), noise_tex, repeat_samp);
                                float _e2149 = noise(p_72.xz * 0.33, noise_tex, repeat_samp);
                                metal::float3 _e2166 = c_23;
                                c_23 = _e2166 * (((0.76 + (0.26 * _e2149)) + (0.22 * _e2145)) - ((0.23 * wood_2) * (1.0 - metal::smoothstep(0.021, 0.22, footprint_1))));
                                float _e2169 = n_27.y;
                                if ((_e2169 > 0.87) && (p_72.x < -7800.0)) {
                                    metal::float2 boards = metal::float2(p_72.x, p_72.z) * metal::float2(0.415, 4.7);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::float2(0.5));
                                    float _e2192 = curb_line(gaps.y, 0.063, footprint_1 * 4.7);
                                    float _e2194 = noise(metal::floor(boards), noise_tex, repeat_samp);
                                    metal::float3 _e2202 = c_23;
                                    c_23 = _e2202 * ((0.819 + (0.3 * _e2194)) - (0.23 * _e2192));
                                }
                            } else {
                                if (s_22.part == 3.5) {
                                    if (s_22.paint.w == 51.0) {
                                        float d_17 = metal::length(p_72.xz - metal::float2(2462.0, -3302.0));
                                        float _e2222 = g.eye.w;
                                        float _e2229 = noise(p_72.xz * 0.77, noise_tex, repeat_samp);
                                        float ripple_2 = metal::sin(((d_17 * 3.1) - (_e2222 * 3.8)) + (_e2229 * 5.0));
                                        metal::float3 _e2234 = c_23;
                                        metal::float3 _e2249 = fog((_e2234 * (0.86 + (0.18 * ripple_2))) + (metal::float3(0.11) * metal::pow(metal::max(0.0, ripple_2), 9.0)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2250 = tonemap(_e2249);
                                        return _e2250;
                                    }
                                    if (s_22.paint.w == 52.0) {
                                        float _e2260 = g.eye.w;
                                        float _e2267 = noise3_((p_72 * 0.93) - metal::float3(0.0, 4.1 * _e2260, 0.0), noise_tex, repeat_samp);
                                        metal::float3 _e2268 = c_23;
                                        metal::float3 _e2275 = fog(_e2268 * (0.55 + (1.1 * _e2267)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2276 = tonemap(_e2275);
                                        return _e2276;
                                    }
                                    if ((s_22.paint.w == 47.0) || (s_22.paint.w == 53.0)) {
                                        metal::float3 _e2286 = c_23;
                                        float _e2294 = g.sun.w;
                                        metal::float3 _e2299 = fog(_e2286 * metal::mix(4.2, 0.79, metal::smoothstep(0.24, 0.79, _e2294)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2300 = tonemap(_e2299);
                                        return _e2300;
                                    }
                                    if (s_22.paint.w == 49.0) {
                                        metal::float4 _e2308 = g.eye;
                                        metal::float3 _e2312 = n_27;
                                        metal::float3 ray_12 = metal::reflect(metal::normalize(s_22.p - _e2308.xyz), _e2312);
                                        metal::float3 _e2314 = sky_from(p_72, ray_12, g, noise_tex, repeat_samp, twilight_map);
                                        metal::float3 soft = (_e2314 * 0.092) + metal::float3(0.008, 0.012, 0.018);
                                        metal::float3 _e2322 = c_23;
                                        float _e2324 = n_27.y;
                                        float _e2325 = sat(_e2324);
                                        metal::float3 _e2333 = fog(soft + (_e2322 * (0.34 + (0.12 * _e2325))), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2334 = tonemap(_e2333);
                                        return _e2334;
                                    }
                                    float material_1 = metal::rint(s_22.paint.w);
                                    if ((material_1 >= 54.0) && (material_1 <= 60.0)) {
                                        metal::float3 _e2343 = c_23;
                                        metal::float3 _e2344 = n_27;
                                        float _e2345 = vis_3;
                                        metal::float3 _e2347 = kovik_surface(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                        metal::float3 _e2349 = fog(_e2347, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2350 = tonemap(_e2349);
                                        return _e2350;
                                    }
                                    if (((material_1 == 32.0) || (material_1 == 37.0)) || (material_1 == 63.0)) {
                                        metal::float3 _e2359 = n_27;
                                        metal::float3 _e2360 = c_23;
                                        float _e2361 = vis_3;
                                        metal::float3 _e2365 = facade_glass(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                        metal::float3 _e2367 = fog(_e2365, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2368 = tonemap(_e2367);
                                        return _e2368;
                                    }
                                    if (((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) || (material_1 == 64.0)) {
                                        metal::float3 _e2387 = c_23;
                                        metal::float3 _e2388 = n_27;
                                        metal::float3 _e2389 = wall_finish((material_1 == 64.0) ? 39.0 : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
                                        metal::float3 _e2390 = n_27;
                                        float _e2391 = vis_3;
                                        metal::float3 _e2394 = c_23;
                                        metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
                                        metal::float3 _e2404 = fog(_e2395 * (1.0 - (0.18 * s_22.occlusion.y)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2405 = tonemap(_e2404);
                                        return _e2405;
                                    }
                                    if (((s_22.paint.w == 33.0) || (s_22.paint.w == 34.0)) || (s_22.paint.w == 35.0)) {
                                        bool metal_ = s_22.paint.w == 33.0;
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
                                        float glint_1 = metal::pow(_e2442, 68.0) * _e2451;
                                        float rim_6 = 0.046 + (0.34 * metal::pow(1.0 - _e2436, 4.0));
                                        metal::float3 _e2461 = c_23;
                                        metal::float3 _e2462 = n_27;
                                        float _e2463 = vis_3;
                                        metal::float3 _e2466 = c_23;
                                        metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);
                                        finish = _e2467;
                                        if (metal_) {
                                            float _e2480 = sat(ray_13.y + 0.28);
                                            float _e2486 = g.sun.w;
                                            metal::float3 _e2488 = finish;
                                            finish = _e2488 + ((metal::mix(metal::float3(0.076, 0.066, 0.054), metal::float3(0.38, 0.46, 0.52), _e2480) * rim_6) * _e2486);
                                            metal::float3 _e2490 = sunColor(g);
                                            float _e2493 = vis_3;
                                            metal::float3 _e2497 = finish;
                                            finish = _e2497 + ((((_e2490 * glint_1) * light_5) * _e2493) * 0.44);
                                        } else {
                                            if (s_22.paint.w == 35.0) {
                                                float _e2511 = noise((p_72.xz * 2.4) + metal::float2(p_72.y * 1.8), noise_tex, repeat_samp);
                                                metal::float3 _e2516 = finish;
                                                finish = _e2516 * (0.71 + (0.48 * _e2511));
                                            } else {
                                                metal::float3 _e2519 = finish;
                                                finish = _e2519 * 0.78;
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
                                    if ((((s_22.paint.w >= 24.0) && (s_22.paint.w <= 28.0)) || (s_22.paint.w == 46.0)) || (s_22.paint.w == 48.0)) {
                                        metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
                                        metal::float3 _e2551 = c_23;
                                        c_23 = _e2551 * _e2549.x;
                                    }
                                    float _e2559 = n_27.y;
                                    if ((((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(_e2559) < 0.58)) || (s_22.paint.w == 31.0)) {
                                        metal::float3 _e2569 = c_23;
                                        metal::float3 _e2571 = fog(_e2569, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2572 = tonemap(_e2571);
                                        return _e2572;
                                    }
                                } else {
                                    float _e2577 = n_27.y;
                                    if ((s_22.part < 1.5) && (_e2577 < 0.7)) {
                                        float k_10 = s_22.paint.w;
                                        float _e2585 = n_27.z;
                                        float _e2587 = n_27.x;
                                        metal::float2 uv_26 = metal::float2(metal::dot(p_72.xz, metal::normalize(metal::float2(_e2585, -(_e2587)) + metal::float2(0.00001))) * (0.254 + (0.09 * k_10)), p_72.y * 0.292);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::float2(0.5));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127, 0.003, 0.35);
                                        metal::float2 mask_5 = metal::float2(1.0) - metal::smoothstep(metal::float2(0.416, 0.32) - metal::float2(radius_4), metal::float2(0.416, 0.32) + metal::float2(radius_4), brick_1);
                                        float blur_2 = metal::smoothstep(0.92, 4.3, footprint_1);
                                        float glazing_1 = (k_10 > 0.69) ? 0.39 : 0.73;
                                        float window_1 = metal::mix(mask_5.x * mask_5.y, glazing_1, blur_2);
                                        metal::float4 _e2643 = g.eye;
                                        metal::float3 view_2 = metal::normalize(s_22.p - _e2643.xyz);
                                        metal::float3 _e2647 = n_27;
                                        metal::float3 paneRay = metal::reflect(view_2, _e2647);
                                        if (window_1 > 0.0) {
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
                                        metal::float3 paneColor = (metal::float3(0.022, 0.052, 0.079) + (_e2671 * (0.086 + (0.11 * k_10)))) + metal::float3(0.082 * metal::mix(_e2679, 0.5, blur_2));
                                        float stripe_1 = 1.0 - metal::smoothstep(0.19, 0.22, metal::abs(metal::fract((p_72.y * 0.028) + k_10) - 0.5));
                                        metal::float3 _e2699 = c_23;
                                        c_23 = (metal::mix(_e2699, paneColor, window_1) * (0.8 + (0.2 * metal::smoothstep(8.0, 62.0, p_72.y)))) * (1.0 - (0.153 * stripe_1));
                                        if (k_10 < 0.21) {
                                            metal::float3 _e2721 = c_23;
                                            c_23 = _e2721 * metal::float3(1.38, 0.88, 0.71);
                                        }
                                    } else {
                                        if (s_22.part == 1.0) {
                                            float _e2727 = slab_finish(p_72.xz, footprint_1, noise_tex, repeat_samp);
                                            metal::float3 _e2728 = c_23;
                                            c_23 = _e2728 * _e2727;
                                            if (((p_72.z < 8300.0) && (p_72.z > 4200.0)) && (metal::abs(p_72.x - 1010.0) < 506.0)) {
                                                float _e2747 = noise(p_72.xz * 0.49, noise_tex, repeat_samp);
                                                float _e2752 = noise(metal::floor(p_72.xz * 0.25), noise_tex, repeat_samp);
                                                float stains = metal::smoothstep(0.57, 0.84, (_e2747 * 0.61) + (_e2752 * 0.39));
                                                float tire_1 = metal::length((p_72.xz - metal::float2(1316.0, 6436.0)) * metal::float2(0.92, 1.0));
                                                float _e2777 = curb_line(metal::abs(tire_1 - 26.0) - 0.98, 0.171, footprint_1);
                                                float turn = _e2777 * (1.0 - metal::smoothstep(0.19, 1.06, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0, 27.0, metal::length((p_72.xz - metal::float2(1314.5, 6425.0)) * metal::float2(0.77, 1.45)));
                                                metal::float3 _e2812 = c_23;
                                                c_23 = _e2812 * ((((0.938 + (0.118 * _e2752)) - (0.235 * stains)) - (0.175 * turn)) * (0.76 + (0.24 * apron_ao)));
                                            }
                                        } else {
                                            if (s_22.part == 8.0) {
                                                metal::float2 plane = metal::float2(p_72.x + p_72.z, p_72.y);
                                                metal::float2 pane = metal::fract(plane * metal::float2(0.374, 0.323));
                                                float edge_12 = metal::min(metal::abs(pane.x - 0.5), metal::abs(pane.y - 0.5));
                                                float trim = (1.0 - metal::smoothstep(0.012, 0.043, edge_12)) * (1.0 - metal::smoothstep(0.43, 1.7, footprint_1));
                                                metal::float3 _e2847 = n_27;
                                                metal::float3 _e2848 = c_23;
                                                float _e2849 = vis_3;
                                                metal::float3 _e2852 = facade_glass(p_72, _e2847, _e2848, light_5 * _e2849, footprint_1, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                                metal::float4 _e2856 = g.eye;
                                                metal::float3 ray_14 = metal::normalize(s_22.p - _e2856.xyz);
                                                metal::float3 _e2860 = n_27;
                                                float _e2863 = sat(metal::abs(metal::dot(ray_14, _e2860)));
                                                float oblique = 1.0 - _e2863;
                                                metal::float2 parallax = plane - (metal::float2(ray_14.x + ray_14.z, ray_14.y) * 1.46);
                                                metal::float2 room_1 = metal::floor(parallax * metal::float2(0.078, 0.233));
                                                float _e2884 = noise(room_1 + metal::float2(1.7), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27, 0.76, _e2884);
                                                float shade_6 = metal::fract(parallax.y * 0.233);
                                                metal::float3 inside = metal::mix(metal::float3(0.022, 0.044, 0.058), metal::float3(0.198, 0.161, 0.12), blinds) * (0.51 + (0.47 * shade_6));
                                                float _e2910 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82, 0.965, shade_6) * (0.16 + (0.84 * (1.0 - _e2910)));
                                                c_23 = metal::mix(inside + (metal::float3(0.63, 0.415, 0.179) * lamps_1), _e2852, 0.64 + (0.36 * oblique));
                                                metal::float3 _e2929 = c_23;
                                                c_23 = metal::mix(_e2929, metal::float3(0.174, 0.219, 0.241), trim);
                                                metal::float3 _e2935 = c_23;
                                                metal::float3 _e2937 = fog(_e2935, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e2938 = tonemap(_e2937);
                                                return _e2938;
                                            } else {
                                                if (s_22.part == 9.0) {
                                                    float corrugation = metal::cos((p_72.x + p_72.z) * 15.6) * (1.0 - metal::smoothstep(0.125, 0.46, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_72.y * 0.338) - 0.5);
                                                    float _e2970 = noise(metal::float2((p_72.x + p_72.z) * 0.45, p_72.y * 0.04), noise_tex, repeat_samp);
                                                    float _e2977 = noise(p_72.xz * 0.39, noise_tex, repeat_samp);
                                                    float runoff = metal::smoothstep(0.62, 0.91, _e2970) * (0.19 + (0.18 * _e2977));
                                                    metal::float3 _e3006 = c_23;
                                                    c_23 = _e3006 * (((1.0 - runoff) * (0.95 + (0.076 * corrugation))) * (1.0 - ((0.205 * (1.0 - metal::smoothstep(0.012, 0.037, reveal))) * (1.0 - metal::smoothstep(0.32, 2.0, footprint_1)))));
                                                } else {
                                                    if (s_22.part == 4.0) {
                                                        float _e3014 = g.sun.w;
                                                        metal::float3 _e3025 = fog((1.71 + (0.99 * (1.0 - _e3014))) * s_22.paint.xyz, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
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
    metal::float3 lit_9 = _e3040 * (1.0 - (0.18 * (base_5 ? 0.0 : s_22.occlusion.y)));
    metal::float3 _e3051 = fog(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap(_e3051);
    return _e3052;
}

float swell_fade(
    float dist_12
) {
    return 1.0 - metal::smoothstep(690.0, 1008.0, dist_12);
}

float swell_depth(
    float depth_2,
    constant Globals& g
) {
    bool _e4 = period_has(PERIOD_STRONG_WAVES, g);
    return metal::mix(_e4 ? 0.26 : 0.15, 1.0, metal::smoothstep(-0.8, 7.0, depth_2));
}

metal::float3 ocean(
    metal::float2 p_61,
    float dist_13,
    constant Globals& g
) {
    if (dist_13 >= 1008.0) {
        return metal::float3(0.0);
    }
    metal::float3 _e6 = surface_swell(p_61, g);
    float _e7 = swell_fade(dist_13);
    return _e6 * _e7;
}

float grid_axis(
    float v_17
) {
    return v_17 * (65.0 + ((v_17 * v_17) * (850.0 + ((((v_17 * v_17) * v_17) * v_17) * 35000.0))));
}

metal::float3 car_rot(
    metal::float4 q_9,
    metal::float3 v_18
) {
    return v_18 + (2.0 * metal::cross(q_9.xyz, metal::cross(q_9.xyz, v_18) + (q_9.w * v_18)));
}

Particle billboard(
    metal::float3 center_3,
    metal::float2 uv_4,
    metal::float2 sz,
    float angle,
    metal::float4 tint_4,
    metal::float2 brush,
    constant Globals& g
) {
    metal::float4x4 _e8 = g.vp;
    metal::float4 a_23 = _e8 * metal::float4(center_3, 1.0);
    float _e16 = g.vp[0].y;
    float _e21 = g.vp[1].y;
    float _e26 = g.vp[2].y;
    float k_11 = metal::length(metal::float3(_e16, _e21, _e26));
    metal::float2 _e30 = rotate(uv_4 * sz, angle);
    float _e34 = g.size.y;
    float _e38 = g.size.x;
    metal::float2 off = (_e30 * metal::float2(_e34 / _e38, 1.0)) * k_11;
    return Particle {a_23 + metal::float4(off, 0.0, 0.0), uv_4, {}, tint_4, brush};
}

Particle shore_spray(
    TrailIn v_19,
    uint vid_5,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float id_5 = static_cast<float>(vid_5 / 6u);
    float lake_3 = v_19.flow.x;
    metal::float2 axis_3 = v_19.track.xy;
    metal::float2 along_2 = metal::float2(-(axis_3.y), axis_3.x);
    float seed_3 = metal::dot(v_19.track.zw, metal::float2(0.41, 0.37)) + (id_5 * 0.91);
    float _e22 = hash(seed_3);
    float _e25 = hash(seed_3 + 4.2);
    float _e28 = hash(seed_3 + 7.4);
    float k_12 = metal::mix(1.0, 0.6, lake_3);
    metal::float2 lateral_3 = along_2 * ((_e22 - 0.5) * 15.0);
    metal::float2 pos_4 = v_19.track.zw + lateral_3;
    float _e43 = g.eye.w;
    float _e44 = wash_phase(pos_4, _e43, lake_3, noise_tex, repeat_samp);
    float t_10 = metal::fract((_e44 - 0.45) - (0.08 * _e25)) / metal::mix(0.294, 0.412, lake_3);
    float speed = ((2.8 + (3.2 * _e25)) * k_12) * (0.69 + (0.31 * v_19.flow.y));
    bool foglet = id_5 < 17.0;
    float y_8 = 0.06 + ((t_10 * (speed - (4.905 * t_10))) * (foglet ? 0.55 : 1.0));
    metal::float2 offset_6 = (lateral_3 + (axis_3 * (((t_10 * (1.9 + (2.8 * _e28))) - 2.8) * k_12))) + (along_2 * (((_e22 - 0.5) * 1.6) * t_10));
    metal::float3 p_73 = v_19.anchor.xyz + metal::float3(offset_6.x, y_8, offset_6.y);
    metal::float4 _e104 = g.eye;
    float range_2 = metal::length(p_73 - _e104.xyz);
    float fade_3 = (metal::smoothstep(0.0, 0.095, t_10) * (1.0 - metal::smoothstep(0.54, 1.0, (t_10 * 5.2) / speed))) * (1.0 - metal::smoothstep(44.0, 128.0, range_2));
    metal::float2 size = (foglet ? (metal::float2(1.53, 0.48) * ((0.86 + _e28) + t_10)) : (metal::float2(0.027, 0.056) * (0.5 + _e28))) * k_12;
    float alpha_4 = fade_3 * (foglet ? 0.27 : 0.89);
    float _e158 = sat((y_8 * 0.54) + (0.21 * _e25));
    bool _e163 = no_direct_sun(g);
    bool _e164 = at_night(g);
    float _e168 = water_light((_e163 && !(_e164)) ? 0.0 : v_19.flow.z);
    metal::float3 tint_6 = metal::mix(metal::float3(0.48, 0.39, 0.59), metal::float3(0.98, 0.74, 0.7), _e158) * metal::sqrt(_e168);
    metal::float2 _e173 = corner(vid_5 % 6u);
    Particle _e188 = billboard(p_73, _e173, (alpha_4 > 0.001) ? size : metal::float2(0.0), (_e22 - 0.5) * 0.5, metal::float4(tint_6, alpha_4), metal::float2(foglet ? 1.0 : 0.0, seed_3), g);
    return _e188;
}

metal::float3 flame_extent(
    constant Globals& g
) {
    float _e3 = g.power.z;
    return metal::float3(1.14, 0.85, 0.68 + (3.55 * _e3));
}

Surface deck_vertex(
    metal::float3 p_62,
    metal::float3 n_28,
    metal::float4 paint,
    float part_3,
    constant Globals& g
) {
    metal::float4x4 _e6 = g.body;
    metal::float4 _e9 = g.seat;
    metal::float3 l_4 = (_e6 * metal::float4(p_62 + _e9.xyz, 0.0)).xyz;
    metal::float4x4 _e18 = g.vp;
    metal::float4x4 _e24 = g.body;
    return Surface {_e18 * metal::float4(l_4, 1.0), l_4, (_e24 * metal::float4(n_28, 0.0)).xyz, paint, p_62, part_3, metal::float2(0.0)};
}

float line2_(
    metal::float2 q_10,
    metal::float2 start,
    metal::float2 end,
    float width
) {
    metal::float2 ab = end - start;
    float _e11 = sat(metal::dot(q_10 - start, ab) / metal::max(0.000001, metal::dot(ab, ab)));
    metal::float2 closest_1 = start + (ab * _e11);
    return 1.0 - metal::smoothstep(width * 0.45, width, metal::length(q_10 - closest_1));
}

float readout(
    metal::float2 q_11,
    float value_1,
    int count
) {
    if ((metal::abs(q_11.y) > 0.75) || (metal::abs(q_11.x) > (static_cast<float>(count) * 0.5))) {
        return 0.0;
    }
    float x_6 = (static_cast<float>(count) * 0.5) - q_11.x;
    float _e36 = digit(metal::float2((metal::fract(x_6) * -1.0) + 0.5, q_11.y), static_cast<uint>(metal::rint(metal::abs(value_1)) / metal::pow(10.0, metal::floor(x_6))) % 10u);
    return _e36;
}

float label4_(
    metal::float2 p_63,
    metal::uint4 chars,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> letters
) {
    metal::float2 q_28 = metal::float2((p_63.x / 0.107) + 2.0, 0.5 - (p_63.y / 0.206));
    if ((((q_28.x < 0.0) || (q_28.x >= 4.0)) || (q_28.y < 0.03)) || (q_28.y > 0.97)) {
        return 0.0;
    }
    uint k_13 = chars[static_cast<uint>(q_28.x)] - 32u;
    metal::float2 glyph = metal::float2(static_cast<float>(k_13 % 16u), static_cast<float>(k_13 / 16u));
    metal::float2 uv_27 = metal::float2(0.128 + (metal::fract(q_28.x) * 0.744), q_28.y);
    metal::float4 _e57 = letters.sample(repeat_samp, (glyph + uv_27) / metal::float2(16.0, 6.0), metal::level(0.0));
    return _e57.x;
}

float signed4_(
    metal::float2 p_64,
    float v_20
) {
    float _e6 = readout(p_64 / metal::float2(0.154), v_20, 4);
    metal::float2 local_8 = p_64 + metal::float2(0.4, 0.0);
    float _e19 = line2_(local_8, metal::float2(0.0, -0.047), metal::float2(0.0, 0.047), 0.017);
    float plus = (v_20 >= 0.0) ? _e19 : 0.0;
    float _e30 = line2_(local_8, metal::float2(-0.056, 0.0), metal::float2(0.056, 0.0), 0.017);
    return metal::max(_e6, metal::max(plus, _e30));
}

metal::float3 display(
    metal::float2 u_2,
    float id_3,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> letters
) {
    metal::float3 c_24 = {};
    int j_2 = 0;
    int i_15 = 0;
    int j_3 = 0;
    int i_16 = 0;
    metal::float3 b_10 = metal::float3(0.002, 0.011, 0.024);
    c_24 = b_10;
    float r_12 = metal::length(u_2);
    float box = metal::max(metal::abs(u_2.x), metal::abs(u_2.y));
    metal::float2 grid_2 = metal::abs(metal::fract((u_2 * 4.0) + metal::float2(0.5)) - metal::float2(0.5));
    float _e30 = line2_(u_2, metal::float2(-0.25, 0.0), metal::float2(0.25, 0.0), 0.016);
    float _e38 = line2_(u_2, metal::float2(0.0, 0.1), metal::float2(0.0, -0.093), 0.024);
    float cross = metal::max(_e30, _e38);
    metal::float3 white = metal::float3(0.68, 0.87, 0.92);
    if (id_3 == 11.0) {
        metal::float4 _e48 = g.origin;
        float _e57 = g.page.x;
        float _e64 = g.panel.z;
        metal::float2 _e65 = rotate((metal::float2(u_2.x, -(u_2.y)) * _e57) * 1000.0, _e64);
        metal::float2 map = _e48.xz + _e65;
        float _e67 = bed(map, height_tex);
        float _e72 = bed(map + metal::float2(34.0, -23.0), height_tex);
        float _e78 = sat(0.45 + ((_e72 - _e67) * 0.033));
        float _e89 = sat(_e67 / 1120.0);
        metal::float3 slope_4 = metal::float3(0.024, 0.129, 0.087) + (metal::float3(0.158, 0.083, 0.018) * _e89);
        c_24 = metal::mix(metal::float3(0.004, 0.034, 0.072) + (metal::float3(0.0, 0.034, 0.038) * metal::smoothstep(-35.0, 3.0, _e67)), slope_4 * (0.53 + (0.58 * _e78)), metal::smoothstep(-2.0, 5.0, _e67));
        metal::float3 _e127 = c_24;
        c_24 = _e127 + (metal::float3(0.009, 0.032, 0.035) * (1.0 - metal::smoothstep(0.0, 0.039, metal::min(grid_2.x, grid_2.y))));
        metal::float3 _e140 = c_24;
        c_24 = _e140 + (metal::float3(0.055, 0.155, 0.073) * (1.0 - metal::smoothstep(2.0, 23.0, metal::abs(_e67))));
        metal::float3 _e154 = c_24;
        c_24 = _e154 + ((mint * (1.0 - metal::smoothstep(0.001, 0.012, metal::abs(r_12 - 0.69)))) * 0.37);
        metal::float3 _e168 = c_24;
        c_24 = _e168 + ((cyan * (1.0 - metal::smoothstep(0.003, 0.017, metal::abs(r_12 - 0.35)))) * 0.17);
        metal::float4 airfield = g.pavement.inner[0];
        float _e182 = g.parallel_field.x;
        metal::float2 offset_7 = metal::min(metal::abs(map - airfield.xy), metal::abs((map - airfield.xy) + metal::float2(_e182, 0.0)));
        metal::float3 _e205 = c_24;
        c_24 = _e205 + ((amber * (1.0 - metal::smoothstep(58.0, 158.0, offset_7.x))) * (1.0 - metal::smoothstep(airfield.w, airfield.w + 80.0, offset_7.y)));
        float _e215 = line2_(u_2, metal::float2(0.0, 0.15), metal::float2(0.0, 0.64), 0.013);
        metal::float3 _e219 = c_24;
        c_24 = _e219 + ((mint * _e215) * 0.8);
        float _e228 = line2_(u_2, metal::float2(0.0, 0.13), metal::float2(0.0, -0.18), 0.021);
        metal::float3 _e231 = c_24;
        c_24 = _e231 + (white * metal::max(cross, _e228));
        float _e241 = g.panel.z;
        float angle_3 = metal::atan2(u_2.x, u_2.y + 0.0001) + _e241;
        if (((r_12 > 0.665) && (r_12 < 0.744)) && (metal::abs(metal::fract((angle_3 * 5.729578) + 0.5) - 0.5) < 0.061)) {
            metal::float3 _e261 = c_24;
            c_24 = _e261 + (white * 0.68);
        }
        if (metal::abs(u_2.y) > 0.73) {
            metal::float3 _e267 = c_24;
            c_24 = metal::mix(_e267, b_10, 0.83);
        }
        float _e280 = label4_(u_2 - metal::float2(-0.66, 0.842), metal::uint4(78u, 65u, 86u, 32u), repeat_samp, letters);
        metal::float3 _e282 = c_24;
        c_24 = _e282 + (mint * _e280);
        float _e294 = g.panel.x;
        float _e296 = readout((u_2 - metal::float2(0.65, 0.839)) / metal::float2(0.133), _e294, 3);
        metal::float3 _e298 = c_24;
        c_24 = _e298 + (white * _e296);
        float _e309 = label4_(u_2 - metal::float2(-0.67, -0.855), metal::uint4(82u, 78u, 71u, 32u), repeat_samp, letters);
        metal::float3 _e311 = c_24;
        c_24 = _e311 + (white * _e309);
        float _e324 = g.page.x;
        float _e326 = readout((u_2 - metal::float2(0.41, -0.85)) / metal::float2(0.13), _e324, 2);
        metal::float3 _e328 = c_24;
        c_24 = _e328 + (cyan * _e326);
        float _e340 = label4_(u_2 - metal::float2(0.82, -0.856), metal::uint4(75u, 77u, 32u, 32u), repeat_samp, letters);
        metal::float3 _e342 = c_24;
        c_24 = _e342 + (cyan * _e340);
        float _e351 = g.panel.z;
        metal::float2 _e352 = rotate(metal::float2(0.071, 0.55), _e351);
        float _e362 = label4_((u_2 - _e352) / metal::float2(0.92), metal::uint4(32u, 78u, 32u, 32u), repeat_samp, letters);
        metal::float3 _e364 = c_24;
        c_24 = _e364 + (amber * _e362);
    } else {
        float _e371 = g.page.y;
        if ((id_3 == 12.0) && (_e371 < 0.5)) {
            float _e378 = g.flight.z;
            metal::float2 _e380 = rotate(u_2, -(_e378));
            float _e385 = g.flight.w;
            float v_35 = _e380.y + (_e385 * 1.4);
            c_24 = metal::mix(metal::float3(0.174, 0.071, 0.023), metal::float3(0.014, 0.147, 0.308), metal::smoothstep(-0.011, 0.011, v_35));
            metal::float3 _e408 = c_24;
            c_24 = _e408 + (white * (1.0 - metal::smoothstep(0.002, 0.016, metal::abs(v_35))));
            float mark_1 = metal::abs(metal::fract((v_35 * 5.9) + 0.5) - 0.5);
            if (((metal::abs(_e380.x) < 0.27) && (metal::abs(_e380.x) > 0.068)) && (mark_1 < 0.06)) {
                metal::float3 _e432 = c_24;
                c_24 = _e432 + (white * 0.72);
            }
            if (r_12 > 0.7) {
                c_24 = b_10 + ((cyan * (1.0 - metal::smoothstep(0.004, 0.015, metal::abs(r_12 - 0.73)))) * 0.44);
            }
            float angle_4 = metal::atan2(_e380.x, _e380.y + 0.0001);
            if ((((r_12 > 0.705) && (r_12 < 0.807)) && (metal::abs(angle_4) < 1.64)) && (metal::abs(metal::fract((angle_4 * 5.72958) + 0.5) - 0.5) < 0.065)) {
                metal::float3 _e476 = c_24;
                c_24 = _e476 + (white * 0.76);
            }
            float _e486 = line2_(u_2, metal::float2(-0.039, -0.042), metal::float2(0.039, -0.042), 0.025);
            metal::float3 _e489 = c_24;
            c_24 = _e489 + (amber * metal::max(cross, _e486));
            float _e499 = line2_(_e380, metal::float2(0.0, 0.626), metal::float2(0.0, 0.716), 0.033);
            metal::float3 _e501 = c_24;
            c_24 = _e501 + (amber * _e499);
            float _e512 = label4_(u_2 - metal::float2(-0.64, 0.846), metal::uint4(72u, 68u, 71u, 32u), repeat_samp, letters);
            metal::float3 _e514 = c_24;
            c_24 = _e514 + (white * _e512);
            float _e527 = g.panel.y;
            float _e529 = readout((u_2 - metal::float2(0.0, 0.864)) / metal::float2(0.135), _e527, 3);
            metal::float3 _e531 = c_24;
            c_24 = _e531 + (cyan * _e529);
            float _e538 = g.controls.w;
            float _e544 = g.controls.w;
            float _e566 = g.controls.w;
            float _e570 = label4_(u_2 - metal::float2(0.728, 0.85), (_e566 > 0.5) ? metal::uint4(32u, 68u, 78u, 32u) : metal::uint4(32u, 85u, 80u, 32u), repeat_samp, letters);
            metal::float3 _e572 = c_24;
            c_24 = _e572 + ((((_e538 < 0.01) || (_e544 > 0.99)) ? mint : amber) * _e570);
            float _e587 = g.size.z;
            metal::uint4 state = (_e587 > 0.5) ? metal::uint4(76u, 73u, 86u, 69u) : metal::uint4(65u, 85u, 84u, 79u);
            float _e599 = g.size.w;
            float _e611 = g.size.w;
            metal::uint4 word = (_e611 > 1.5) ? metal::uint4(69u, 78u, 68u, 32u) : ((_e599 > 0.5) ? metal::uint4(80u, 65u, 85u, 83u) : state);
            float _e620 = g.size.w;
            float _e631 = label4_((u_2 - metal::float2(-0.674, -0.842)) / metal::float2(0.94), word, repeat_samp, letters);
            metal::float3 _e633 = c_24;
            c_24 = _e633 + (((_e620 > 0.5) ? amber : cyan) * _e631);
            float _e647 = label4_((u_2 - metal::float2(-0.112, -0.84)) / metal::float2(0.94), metal::uint4(65u, 71u, 76u, 32u), repeat_samp, letters);
            metal::float3 _e649 = c_24;
            c_24 = _e649 + (white * _e647);
            float _e662 = g.flight.y;
            float _e664 = readout((u_2 - metal::float2(0.42, -0.842)) / metal::float2(0.132), _e662, 4);
            metal::float3 _e666 = c_24;
            c_24 = _e666 + (mint * _e664);
            float _e678 = label4_(u_2 - metal::float2(0.923, -0.85), metal::uint4(77u, 32u, 32u, 32u), repeat_samp, letters);
            metal::float3 _e680 = c_24;
            c_24 = _e680 + (mint * _e678);
        } else {
            if (id_3 == 12.0) {
                float _e694 = label4_(u_2 - metal::float2(-0.6, 0.799), metal::uint4(68u, 65u, 84u, 65u), repeat_samp, letters);
                metal::float3 _e696 = c_24;
                c_24 = _e696 + (mint * _e694);
                float _e708 = label4_(u_2 - metal::float2(0.66, 0.799), metal::uint4(65u, 73u, 82u, 32u), repeat_samp, letters);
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
                        float y_9 = 0.431 - (0.369 * static_cast<float>(_e717));
                        metal::float2 p_74 = u_2 - metal::float2(-0.61, y_9);
                        type_22 ids = type_22 {metal::uint4(77u, 47u, 83u, 32u), metal::uint4(86u, 47u, 83u, 32u), metal::uint4(82u, 79u, 76u, 76u), metal::uint4(80u, 73u, 84u, 32u)};
                        float _e750 = g.panel.x;
                        float _e754 = g.aero.w;
                        float _e758 = g.flight.z;
                        float _e763 = g.flight.w;
                        metal::float4 v_36 = metal::float4(_e750, _e754, ((_e758) * 57.295779513082322865), ((_e763) * 57.295779513082322865));
                        int _e766 = j_2;
                        float _e768 = label4_(p_74, ids.inner[_e766], repeat_samp, letters);
                        metal::float3 _e770 = c_24;
                        c_24 = _e770 + (white * _e768);
                        int _e774 = j_2;
                        int _e783 = j_2;
                        float _e785 = signed4_(u_2 - metal::float2(0.481, y_9), v_36[_e783]);
                        metal::float3 _e787 = c_24;
                        c_24 = _e787 + ((((_e774 % 2) == 0) ? cyan : mint) * _e785);
                        if ((metal::abs(p_74.y - 0.186) < 0.009) && (metal::abs(u_2.x) < 0.89)) {
                            metal::float3 _e804 = c_24;
                            c_24 = _e804 + metal::float3(0.024840001, 0.16928001, 0.23);
                        }
                    }
                    LOOP_IS_BOUNDED
                }
            } else {
                float _e812 = g.page.z;
                if (_e812 < 0.5) {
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
                            metal::float2 offset_8 = metal::float2(-0.46 + (0.92 * static_cast<float>(_e820)), 0.424);
                            metal::float2 p_75 = u_2 - offset_8;
                            float a_24 = (metal::atan2(p_75.x, p_75.y + 0.0001) + 2.45) / 4.9;
                            float circle = 1.0 - metal::smoothstep(0.016, 0.042, metal::abs(metal::length(p_75) - 0.336));
                            float _e850 = g.engine.x;
                            float _e854 = g.engine.y;
                            int _e855 = i_15;
                            float pct = (_e855 == 1) ? _e854 : _e850;
                            if ((a_24 >= 0.0) && (a_24 < 1.0)) {
                                metal::float3 _e878 = c_24;
                                c_24 = _e878 + (metal::mix(metal::float3(0.061), (a_24 > 0.94) ? amber : mint, 1.0 - metal::step(pct * 0.01, a_24)) * circle);
                                if (((metal::length(p_75) > 0.376) && (metal::length(p_75) < 0.426)) && (metal::abs(metal::fract((a_24 * 10.0) + 0.5) - 0.5) < 0.047)) {
                                    metal::float3 _e900 = c_24;
                                    c_24 = _e900 + (white * 0.67);
                                }
                            }
                            float _e906 = readout(p_75 / metal::float2(0.131), pct, 3);
                            metal::float3 _e908 = c_24;
                            c_24 = _e908 + (white * _e906);
                            int _e928 = i_15;
                            float _e932 = label4_((p_75 + metal::float2(-0.057, 0.21)) / metal::float2(0.88), (_e928 == 1) ? metal::uint4(32u, 78u, 50u, 32u) : metal::uint4(32u, 78u, 49u, 32u), repeat_samp, letters);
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
                            float y_10 = -0.21 - (0.292 * static_cast<float>(_e944));
                            float _e953 = g.system.y;
                            float _e957 = g.panel.w;
                            float _e963 = g.engine.z;
                            metal::float3 vals = metal::float3(_e953, _e957 * 100.0, _e963 * 100.0);
                            float _e970 = g.system.y;
                            float _e973 = sat(_e970 / 1100.0);
                            float _e977 = g.panel.w;
                            float _e980 = sat(_e977 / 1.2);
                            float _e984 = g.engine.z;
                            int _e986 = j_3;
                            float fill_3 = metal::float3(_e973, _e980, _e984)[_e986];
                            type_23 ids_1 = type_23 {metal::uint4(69u, 71u, 84u, 32u), metal::uint4(84u, 72u, 82u, 32u), metal::uint4(70u, 85u, 69u, 76u)};
                            int _e1006 = j_3;
                            int _e1011 = j_3;
                            float _e1017 = g.panel.w;
                            int _e1021 = j_3;
                            metal::float3 tint_7 = (((_e1011 == 1) && (_e1017 > 1.0)) || ((_e1021 == 2) && (fill_3 < 0.15))) ? amber : ((_e1006 == 0) ? cyan : mint);
                            int _e1032 = j_3;
                            float _e1034 = label4_(u_2 - metal::float2(-0.67, y_10), ids_1.inner[_e1032], repeat_samp, letters);
                            metal::float3 _e1036 = c_24;
                            c_24 = _e1036 + (white * _e1034);
                            int _e1044 = j_3;
                            int _e1048 = j_3;
                            float _e1052 = readout((u_2 - metal::float2(0.646, y_10)) / metal::float2(0.111), vals[_e1044], (_e1048 == 0) ? 4 : 3);
                            metal::float3 _e1054 = c_24;
                            c_24 = _e1054 + (tint_7 * _e1052);
                            if ((metal::abs(u_2.y - y_10) < 0.035) && (metal::abs(u_2.x + 0.031) < 0.358)) {
                                metal::float3 _e1077 = c_24;
                                c_24 = _e1077 + (((u_2.x + 0.389) < (fill_3 * 0.716)) ? tint_7 : metal::float3(0.044));
                            }
                        }
                        LOOP_IS_BOUNDED
                    }
                } else {
                    float _e1092 = label4_(u_2 - metal::float2(-0.621, 0.79), metal::uint4(70u, 85u, 69u, 76u), repeat_samp, letters);
                    metal::float3 _e1094 = c_24;
                    c_24 = _e1094 + (mint * _e1092);
                    float _e1106 = g.system.w;
                    float _e1108 = readout((u_2 - metal::float2(0.287, 0.79)) / metal::float2(0.14), _e1106, 4);
                    metal::float3 _e1110 = c_24;
                    c_24 = _e1110 + (white * _e1108);
                    float _e1122 = label4_(u_2 - metal::float2(0.836, 0.79), metal::uint4(75u, 71u, 32u, 32u), repeat_samp, letters);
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
                            float x_7 = (static_cast<float>(_e1131) - 1.5) * 0.45;
                            metal::float4 capacity = metal::float4(1500.0, 1500.0, 2500.0, 2700.0);
                            int _e1144 = i_16;
                            float _e1146 = g.tanks[_e1144];
                            int _e1147 = i_16;
                            float _e1150 = sat(_e1146 / capacity[_e1147]);
                            if ((metal::abs(u_2.y - 0.133) < 0.4) && (metal::abs(u_2.x - x_7) < 0.12)) {
                                metal::float3 _e1179 = c_24;
                                c_24 = _e1179 + (((u_2.y + 0.267) < (_e1150 * 0.8)) ? ((_e1150 > 0.16) ? mint : amber) : metal::float3(0.031, 0.059, 0.086));
                                if (metal::abs(metal::fract((u_2.y + 0.267) * 6.25) - 0.5) < 0.049) {
                                    metal::float3 _e1193 = c_24;
                                    c_24 = _e1193 * 0.51;
                                }
                            }
                            float _e1204 = readout((u_2 - metal::float2(x_7, -0.431)) / metal::float2(0.104), _e1150 * 100.0, 3);
                            metal::float3 _e1206 = c_24;
                            c_24 = _e1206 + (white * _e1204);
                            int _e1238 = i_16;
                            float _e1240 = label4_((u_2 - metal::float2(x_7 + 0.044, -0.729)) / metal::float2(0.84), type_22 {metal::uint4(32u, 76u, 32u, 32u), metal::uint4(32u, 82u, 32u, 32u), metal::uint4(70u, 87u, 68u, 32u), metal::uint4(65u, 70u, 84u, 32u)}.inner[_e1238], repeat_samp, letters);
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
    return _e1247 + ((cyan * (1.0 - metal::smoothstep(0.004, 0.019, metal::abs(box - 0.982)))) * 0.28);
}

float deck_light(
    metal::float3 p_65,
    constant Globals& g
) {
    metal::float4x4 _e3 = g.body;
    metal::float4 _e7 = g.sun;
    metal::float3 sun_9 = (metal::transpose(_e3) * metal::float4(_e7.xyz, 0.0)).xyz;
    metal::float2 q_29 = p_65.xy + metal::float2(0.0, 0.14);
    float a_25 = metal::dot(sun_9.xy, sun_9.xy);
    float h_11 = metal::dot(q_29, sun_9.xy);
    float t_11 = (-(h_11) + metal::sqrt(metal::max(0.0, (h_11 * h_11) - (a_25 * (metal::dot(q_29, q_29) - 0.378225))))) / metal::max(0.00001, a_25);
    metal::float3 hit_4 = p_65 + (t_11 * sun_9);
    float hoop = hit_4.z - ((hit_4.y + 0.14) * 0.415);
    float soft_1 = 0.008 + (0.014 * t_11);
    float rim_7 = metal::smoothstep(0.016, 0.03 + soft_1, metal::abs(hoop + 0.64)) * metal::smoothstep(0.021, 0.037 + soft_1, metal::abs(hoop - 0.24));
    float vis_4 = metal::smoothstep(-0.116, -0.069, hit_4.y) * metal::smoothstep(0.569, 0.62, metal::length(hit_4.xy + metal::float2(0.0, 0.14)));
    float k_14 = (-0.092 - p_65.y) / metal::max(0.001, sun_9.y);
    metal::float2 hood = metal::abs((p_65.xz + (sun_9.xz * k_14)) - metal::float2(0.0, -0.774)) - metal::float2(0.613, 0.155);
    float mask_6 = ((k_14 > 0.0) && (sun_9.y > 0.001)) ? metal::smoothstep(-0.012, 0.009, metal::max(hood.x, hood.y)) : 1.0;
    return 0.19 + (((0.81 * vis_4) * rim_7) * mask_6);
}

metal::float3 standby(
    metal::float2 p_66,
    bool right,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> letters
) {
    metal::float3 dial = {};
    float r_13 = metal::length(p_66);
    float a_26 = metal::atan2(p_66.x, p_66.y + 0.00001);
    float u_13 = (a_26 + 2.45) / 4.9;
    float _e15 = g.panel.x;
    float _e19 = g.flight.y;
    float value_2 = right ? _e19 : _e15;
    float scale_2 = right ? 10000.0 : 500.0;
    float power_1 = g.page.w;
    metal::float2 _e28 = metal::fwidth(p_66);
    float aa_6 = metal::clamp(metal::length(_e28), 0.012, 0.14);
    metal::float3 light_6 = metal::float3(0.62, 0.83, 0.84) * power_1;
    dial = metal::mix(metal::float3(0.01, 0.026, 0.039), metal::float3(0.001, 0.005, 0.009), metal::smoothstep(0.21, 0.98, r_13));
    float arc = 1.0 - metal::smoothstep(0.009, 0.009 + aa_6, metal::abs(r_13 - 0.912));
    float major = metal::abs(metal::fract((u_13 * 10.0) + 0.5) - 0.5);
    float minor_1 = metal::abs(metal::fract((u_13 * 50.0) + 0.5) - 0.5);
    if ((u_13 >= 0.0) && (u_13 <= 1.0)) {
        float marking = metal::max((1.0 - metal::smoothstep(0.018, 0.019 + aa_6, major)) * metal::smoothstep(0.65, 0.72, r_13), (1.0 - metal::smoothstep(0.06, 0.06 + (aa_6 * 3.0), minor_1)) * metal::smoothstep(0.77, 0.81, r_13));
        metal::float3 _e111 = dial;
        dial = _e111 + ((light_6 * marking) * (1.0 - metal::smoothstep(0.88, 0.935, r_13)));
        metal::float3 _e120 = dial;
        dial = _e120 + ((((u_13 > 0.88) ? amber : cyan) * arc) * power_1);
    }
    float _e132 = readout((p_66 - metal::float2(0.0, -0.423)) / metal::float2(0.161), value_2, right ? 4 : 3);
    metal::uint4 name = right ? metal::uint4(65u, 71u, 76u, 32u) : metal::uint4(32u, 77u, 47u, 83u);
    float _e151 = label4_((p_66 - metal::float2(0.0, 0.39)) / metal::float2(1.12), name, repeat_samp, letters);
    metal::float3 _e154 = dial;
    dial = _e154 + (light_6 * (_e132 + _e151));
    float _e157 = sat(value_2 / scale_2);
    metal::float2 _e162 = rotate(p_66, (_e157 - 0.5) * 4.9);
    metal::float3 _e163 = dial;
    float _e179 = line2_(_e162, metal::float2(0.0, -0.2), metal::float2(0.0, 0.76), 0.029 + (aa_6 * 0.45));
    dial = metal::mix(_e163, metal::float3(1.5, 0.678, 0.0555) * power_1, _e179);
    metal::float3 _e181 = dial;
    dial = metal::mix(_e181, metal::float3(0.26, 0.31, 0.34), 1.0 - metal::smoothstep(0.078, 0.1, r_13));
    metal::float3 _e192 = dial;
    dial = metal::mix(_e192, metal::float3(0.017, 0.027, 0.03), 1.0 - metal::smoothstep(0.047, 0.064, r_13));
    metal::float3 _e203 = dial;
    return _e203;
}

struct sky_vsInput {
};
struct sky_vsOutput {
    metal::float4 clip [[position]];
    metal::float2 uv [[user(loc0), center_perspective]];
};
vertex sky_vsOutput sky_vs(
  uint i [[vertex_id]]
) {
    metal::float2 xy_1 = (metal::float2(static_cast<float>((i << 1u) & 2u), static_cast<float>(i & 2u)) * 2.0) - metal::float2(1.0);
    const auto _tmp = Quad {metal::float4(xy_1, 0.0, 1.0), xy_1};
    return sky_vsOutput { _tmp.clip, _tmp.uv };
}


struct cloud_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct cloud_fsOutput {
    metal::float4 member_1 [[color(0)]];
};
fragment cloud_fsOutput cloud_fs(
  cloud_fsInput varyings_1 [[stage_in]]
, metal::float4 clip_4 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
) {
    const Quad in = { clip_4, varyings_1.uv };
    metal::float3 _e2 = ray_direction(in.uv, g);
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_76 = _e5.xyz + _e9.xyz;
    float jitter_1 = metal::fract(52.982 * metal::fract(metal::dot(in.clip.xy, metal::float2(0.06711056, 0.00583715))));
    float climb = metal::smoothstep(1420.0, 1850.0, p_76.y);
    float _e37 = g.optics.y;
    float steps_1 = (_e37 > 0.5) ? (23.0 + (15.0 * climb)) : (29.0 + (20.0 * climb));
    metal::float2 _e44 = interval(p_76.y, _e2.y, 35600.0);
    metal::float4 _e51 = volume(p_76, _e2, _e44, 0.5 + ((jitter_1 - 0.5) * 0.43), steps_1, g, noise_tex, repeat_samp, twilight_map);
    return cloud_fsOutput { _e51 };
}


struct sky_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct sky_fsOutput {
    metal::float4 member_2 [[color(0)]];
};
fragment sky_fsOutput sky_fs(
  sky_fsInput varyings_2 [[stage_in]]
, metal::float4 clip_5 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
) {
    const Quad in_1 = { clip_5, varyings_2.uv };
    metal::float3 col = {};
    metal::float4 layer = metal::float4(0.0, 0.0, 0.0, 1.0);
    metal::float3 _e2 = ray_direction(in_1.uv, g);
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_77 = _e5.xyz + _e9.xyz;
    metal::float4 _e14 = g.sun;
    float _e17 = sat(metal::dot(_e2, _e14.xyz));
    metal::float3 _e18 = skyBase(_e2, g, noise_tex, repeat_samp, twilight_map);
    col = _e18;
    bool _e20 = at_night(g);
    if (_e20 && (_e2.y > 0.004)) {
        float _e27 = sat(metal::dot(_e2, MOON));
        float _e32 = moon_strength(g);
        metal::float3 _e45 = col;
        col = _e45 + ((metal::float3(0.65, 0.79, 1.0) * _e32) * ((1.58 * metal::smoothstep(0.999937, 0.999985, _e27)) + (0.078 * metal::pow(_e27, 570.0))));
        metal::float2 dir_3 = _e2.xz / metal::float2(_e2.y + 0.15);
        metal::float2 uv_28 = dir_3 * 640.0;
        float _e58 = noise(metal::floor(uv_28), noise_tex, repeat_samp);
        float _e69 = sat(1.0 - (metal::length(metal::fract(uv_28) - metal::float2(0.5)) * 2.0));
        float _e70 = sq(_e69);
        float star = metal::smoothstep(0.995, 1.0, _e58) * _e70;
        metal::float2 deck = p_77.xz + ((_e2.xz * metal::max(0.0, 1200.0 - p_77.y)) / metal::float2(metal::max(_e2.y, 0.035)));
        metal::float2 _e86 = marine_drift(g);
        float _e90 = fbm((deck - _e86) * 0.00052, noise_tex, repeat_samp);
        float _e94 = city_halo(deck);
        float haze_5 = ((metal::smoothstep(0.36, 0.72, _e90) * _e94) * metal::smoothstep(0.01, 0.19, _e2.y)) * (1.0 - metal::smoothstep(600.0, 1200.0, p_77.y));
        float _e121 = g.climate.x;
        float _e122 = sat(_e121);
        metal::float3 _e126 = col;
        col = _e126 + (((metal::float3(0.18, 0.24, 0.31) * star) * metal::smoothstep(0.15, 0.44, _e2.y)) * (1.0 - _e122));
        metal::float3 _e133 = col;
        col = _e133 + (metal::float3(0.062349997, 0.033540003, 0.00516) * haze_5);
    } else {
        bool _e138 = afterglow(g);
        if ((_e2.y > 0.004) && !(_e138)) {
            metal::float2 u_14 = (p_77.xz * 0.00014) + ((_e2.xz / metal::float2(_e2.y + 0.39)) * 1.24);
            metal::float2 _e154 = rotate(u_14, 0.28);
            float _e159 = fbm(_e154 * metal::float2(2.0, 8.3), noise_tex, repeat_samp);
            float _e168 = noise((_e154 * metal::float2(11.0, 43.0)) + metal::float2(_e159 * 2.85), noise_tex, repeat_samp);
            float cirrus = metal::smoothstep(0.376, 0.809, _e159 + (0.125 * (_e168 - 0.5))) * metal::smoothstep(0.003, 0.22, _e2.y);
            float _e193 = g.sun.w;
            bool _e199 = sunset(g);
            metal::float3 highTint = _e199 ? metal::float3(0.102, 0.033, 0.084) : metal::mix(metal::float3(0.15, 0.079, 0.06), metal::float3(0.093, 0.115, 0.128), _e193);
            metal::float3 _e202 = col;
            col = _e202 + (highTint * cirrus);
            metal::float3 _e212 = col;
            col = _e212 + ((metal::float3(0.021, 0.013, 0.004) * metal::pow(_e17, 12.0)) * cirrus);
        }
    }
    metal::float3 _e214 = sunColor(g);
    metal::float3 _e226 = col;
    col = _e226 + (_e214 * ((metal::smoothstep(0.999932, 0.999956, _e17) * 8.0) + (metal::pow(_e17, 6300.0) * 2.0)));
    float _e237 = g.origin.w;
    if (_e237 > 0.5) {
        float _e245 = g.optics.y;
        float detail_2 = (_e245 > 0.5) ? 8.0 : 10.0;
        metal::float2 _e252 = interval(p_77.y, _e2.y, 35600.0);
        metal::float4 _e254 = volume(p_77, _e2, _e252, 0.5, detail_2, g, noise_tex, repeat_samp, twilight_map);
        layer = _e254;
    } else {
        metal::float4 _e263 = sky_lookup((in_1.uv * metal::float2(0.5, -0.5)) + metal::float2(0.5), repeat_samp, sky_volume);
        layer = _e263;
    }
    float _e268 = g.climate.x;
    float veil = (1.0 - metal::smoothstep(0.0, 0.046 + (0.083 * _e268), metal::abs(_e2.y))) * metal::exp(-(metal::max(0.0, p_77.y)) * 0.00144);
    bool _e288 = afterglow(g);
    float _e294 = g.climate.x;
    float _e295 = sat(_e294);
    float coverage_1 = metal::mix(_e288 ? 0.24 : 0.66, 0.997, _e295);
    float limit_7 = g.atmosphere.x;
    float blanket = (limit_7 > 0.0) ? (1.0 - metal::smoothstep(0.015, 0.185 + metal::min(1.0, metal::max(0.0, p_77.y) / metal::max(1.0, limit_7)), _e2.y)) : 0.0;
    float _e325 = g.origin.w;
    float mirrorSky = (_e325 > 0.5) ? 0.0 : 1.0;
    metal::float3 _e329 = col;
    float _e331 = layer.w;
    metal::float4 _e333 = layer;
    metal::float3 _e336 = marine_scatter(_e2, g);
    metal::float4 _e340 = tonemap(metal::mix((_e329 * _e331) + _e333.xyz, _e336, metal::max(coverage_1 * veil, blanket)));
    return sky_fsOutput { metal::float4(_e340.xyz, mirrorSky) };
}


struct grove_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::float3 n [[attribute(1)]];
    metal::float4 c [[attribute(2)]];
    float part [[attribute(3)]];
};
struct grove_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex grove_vsOutput grove_vs(
  grove_vsInput varyings_3 [[stage_in]]
, uint i_1 [[vertex_id]]
, constant Globals& g [[buffer(1)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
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
    float reach_11 = ((h_12 >= 12.0) ? 5400.0 : ((h_12 < 4.0) ? 940.0 : 2300.0)) * (0.68 + (0.32 * v.c.z));
    float rise_3 = eye_10.y * eye_10.y;
    float branch_range = metal::min(282.0, h_12 * 17.0) * (0.68 + (0.32 * v.c.z));
    if ((((d2_1 > (reach_11 * reach_11)) || (close_1 && (d2_1 > (branch_range * branch_range)))) || (overhead && (rise_3 < (d2_1 * 0.008)))) || (!(overhead) && (rise_3 > (d2_1 * 0.972)))) {
        const auto _tmp = Surface {metal::float4(0.0, 0.0, -1.0, 1.0), root_1, v.n, v.c, v.p, 2.0, metal::float2(0.0)};
        return grove_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
    }
    type_17 corner_1 = type_17 {metal::float2(-1.0, 0.0), metal::float2(1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 1.0)};
    uv = corner_1.inner[i_1 % 6u];
    float _e108 = crown_angle(v.p);
    metal::float2 right_2 = metal::float2(eye_10.z, -(eye_10.x)) * metal::rsqrt(metal::max(0.0001, metal::dot(eye_10.xz, eye_10.xz)));
    float _e122 = uv.x;
    float _e126 = uv.y;
    float _e130 = uv.x;
    offset = metal::float3((right_2.x * _e122) * radius_5, h_12 * _e126, (right_2.y * _e130) * radius_5);
    float _e136 = uv.y;
    tip = _e136;
    if (close_1) {
        float side_7 = (i_1 >= 18u) ? 1.0 : -1.0;
        metal::float2 turn_1 = (right_2 * metal::float2(0.5, 0.5)) + ((side_7 * 0.866) * metal::float2(-(right_2.y), right_2.x));
        float _e157 = uv.y;
        uv.y = 0.21 + (0.79 * _e157);
        float _e163 = uv.y;
        tip = _e163;
        float _e165 = uv.x;
        metal::float2 bough = ((turn_1 * _e165) * radius_5) * 0.89;
        float _e172 = uv.y;
        metal::float2 lean = (((right_2 * side_7) * _e172) * radius_5) * 0.14;
        float _e181 = uv.y;
        offset = metal::float3(bough.x + lean.x, (_e181 * h_12) * 0.92, bough.y + lean.y);
    }
    if (overhead) {
        float _e190 = uv.x;
        float _e192 = uv.y;
        metal::float2 _e199 = rotate(metal::float2(_e190, (_e192 * 2.0) - 1.0) * radius_5, _e108);
        tip = (h_12 < 4.0) ? 0.49 : 0.625;
        float _e206 = tip;
        offset = metal::float3(_e199.x, h_12 * _e206, _e199.y);
    }
    float _e222 = g.eye.w;
    float _e226 = g.climate.x;
    float phase_4 = ((v.p.x * 0.049) + (v.p.z * 0.082)) + (_e222 * (1.47 + (0.54 * _e226)));
    float _e236 = g.eye.w;
    float wave_1 = metal::sin(((_e236 * 0.89) + (0.016 * v.p.x)) - (0.019 * v.p.z));
    float _e257 = g.climate.x;
    float wind_1 = (metal::sin(phase_4) + (0.37 * wave_1)) * (1.0 + (_e257 * 0.66));
    float _e268 = tip;
    float _e270 = tip;
    float flex_1 = ((wind_1 * metal::min(0.28, h_12 * 0.023)) * _e268) * _e270;
    metal::float3 _e279 = offset;
    offset = _e279 + metal::float3(flex_1, 0.0, flex_1 * (0.23 + (0.11 * wave_1)));
    float tile_4 = v.c.x + (overhead ? 36.0 : 0.0);
    float _e288 = uv.x;
    float _e294 = uv.y;
    metal::float2 st_1 = metal::float2((_e288 * 0.5) + 0.5, _e294);
    float _e300 = g.vp[0].y;
    float _e305 = g.vp[1].y;
    float _e310 = g.vp[2].y;
    float fov = metal::length(metal::float3(_e300, _e305, _e310));
    float _e316 = g.size.y;
    float pixels = (((h_12 * _e316) * 0.5) * fov) * metal::rsqrt(metal::max(1.0, d2_1));
    float filtered_1 = 1.0 - metal::smoothstep(13.0, 38.0, pixels);
    float _e344 = g.sun.w;
    float _e348 = periodShade(v.p, (_e344 > 0.5) ? (metal::floor(v.c.w) / 255.0) : (metal::fract(v.c.w) * 2.0), g, repeat_samp, ridge_mask);
    metal::float3 _e349 = offset;
    metal::float3 p_78 = root_1 + _e349;
    float center_8 = (h_12 < 4.0) ? 0.48 : 0.61;
    float halfHeight = h_12 * ((h_12 < 4.0) ? 0.52 : 0.445);
    float _e363 = offset.x;
    float _e366 = offset.y;
    float _e371 = offset.z;
    metal::float3 unit = metal::float3(_e363 / radius_5, (_e366 - (center_8 * h_12)) / halfHeight, _e371 / radius_5);
    metal::float4x4 _e376 = g.vp;
    const auto _tmp = Surface {_e376 * metal::float4(p_78, 1.0), p_78, unit, metal::float4(st_1, v.n.z, _e348), v.p, tile_4 + (filtered_1 * 0.5), metal::float2(radius_5, halfHeight)};
    return grove_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct tree_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct tree_fsOutput {
    metal::float4 member_4 [[color(0)]];
};
fragment tree_fsOutput tree_fs(
  tree_fsInput varyings_4 [[stage_in]]
, metal::float4 clip_6 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, device type_15 const& blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s = { clip_6, varyings_4.p, varyings_4.n, varyings_4.paint, varyings_4.local, varyings_4.part, varyings_4.occlusion };
    metal::float4 leaf = {};
    float mask = {};
    float tile_5 = metal::floor(s.part);
    float filtered_2 = metal::fract(s.part) * 2.0;
    metal::float2 full = (((metal::float2(metal::fmod(tile_5, 8.0), metal::floor(tile_5 / 8.0)) * metal::float2(128.0, 112.0)) + (s.paint.xy * metal::float2(127.0, 111.0))) + metal::float2(0.5)) / metal::float2(1024.0);
    metal::float2 small = (metal::float2(1.0 + (tile_5 * 14.0), 1009.0) + (s.paint.xy * metal::float2(12.0, 14.0))) / metal::float2(1024.0);
    metal::float4 _e52 = grove_atlas.sample(repeat_samp, (filtered_2 >= 1.0) ? small : full, metal::level(0.0));
    leaf = _e52;
    if ((filtered_2 > 0.0) && (filtered_2 < 1.0)) {
        metal::float4 _e59 = leaf;
        metal::float4 _e63 = grove_atlas.sample(repeat_samp, small, metal::level(0.0));
        leaf = metal::mix(_e59, _e63, filtered_2);
    }
    float _e66 = leaf.w;
    if (_e66 < 0.415) {
        metal::discard_fragment();
    }
    metal::float4 _e69 = leaf;
    float _e72 = leaf.w;
    metal::float3 rgb = _e69.xyz / metal::float3(_e72);
    float k_15 = s.paint.z;
    metal::float3 raw_1 = rgb * rgb;
    float lightness = metal::dot(raw_1, metal::float3(0.25, 0.59, 0.16));
    metal::float3 moss_1 = metal::float3(0.68, 0.96, 0.56) * lightness;
    metal::float3 leafColor = (metal::mix(raw_1, moss_1, 0.41) * metal::mix(metal::float3(0.33, 0.49, 0.54), metal::float3(0.56, 0.53, 0.39), k_15)) / metal::float3(1.0 + (2.8 * lightness));
    metal::float3 scale_3 = s.occlusion.xyx;
    metal::float4 _e110 = g.eye;
    metal::float3 toward = _e110.xyz - s.p;
    float d_18 = metal::length(toward);
    metal::float3 view_3 = metal::normalize(toward / scale_3);
    metal::float3 lateral_4 = s.n - (view_3 * metal::dot(s.n, view_3));
    metal::float3 point = lateral_4 + (view_3 * metal::sqrt(metal::max(0.025, 1.0 - metal::dot(lateral_4, lateral_4))));
    float level_1 = (tile_5 >= 36.0) ? point.y : s.n.y;
    metal::float3 pigment_1 = leafColor * metal::mix(0.44, 1.0, metal::smoothstep(-0.94, 0.09, level_1));
    metal::float3 n_34 = metal::normalize(point / scale_3);
    metal::float4 _e148 = g.origin;
    metal::float3 pos_5 = (s.p + _e148.xyz) + ((point - s.n) * scale_3);
    bool _e155 = at_night(g);
    if (_e155) {
        metal::float3 _e168 = fog((pigment_1 * metal::float3(0.014, 0.036, 0.078)) * (0.71 + (0.29 * point.y)), s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e169 = tonemap(_e168);
        return tree_fsOutput { _e169 };
    }
    bool _e170 = afterglow(g);
    if (_e170) {
        float _e176 = sat(0.54 + (0.46 * point.y));
        float _e182 = sat(n_34.y);
        metal::float3 fillSky = (metal::float3(0.174, 0.225, 0.272) * (0.76 + (0.24 * _e182))) + metal::float3(0.051);
        float tint_8 = metal::smoothstep(0.69, 0.92, k_15) * metal::smoothstep(0.41, 0.76, _e176);
        metal::float3 colour_1 = metal::mix(pigment_1, pigment_1 * metal::float3(1.42, 1.06, 0.77), tint_8);
        metal::float3 _e204 = late_fill(g);
        float _e206 = twilight(g);
        metal::float3 ambient_3 = (_e204 * fillSky) * (1.0 - (_e206 * 0.12));
        metal::float3 _e219 = fog((colour_1 * ambient_3) * (0.73 + (0.41 * _e176)), s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e220 = tonemap(_e219);
        return tree_fsOutput { _e220 };
    }
    metal::float4 _e223 = g.sun;
    float incidence_1 = metal::dot(n_34, _e223.xyz);
    float _e230 = sat((incidence_1 + 0.28) / 1.28);
    float _e231 = sq(_e230);
    float _e234 = sat(incidence_1);
    float key_1 = (_e231 * 0.52) + (0.69 * _e234);
    float _e243 = sat(0.54 + (0.46 * point.y));
    float _e249 = sat(n_34.y);
    metal::float3 sky_3 = (metal::float3(0.174, 0.225, 0.272) * (0.76 + (0.24 * _e249))) + metal::float3(0.051);
    float _e264 = sun_visibility(pos_5, g, noise_tex, repeat_samp);
    metal::float4 _e268 = g.origin;
    float _e271 = flight_sun(pos_5 - _e268.xyz, g, shadow_tex, shadow_sampler);
    mask = ((1.0 - (0.96 * s.paint.w)) * _e264) * _e271;
    float _e277 = g.optics.x;
    if (_e277 > 0.5) {
        float _e280 = town_sun(pos_5, d_18, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float _e281 = mask;
        mask = _e281 * _e280;
    } else {
        metal::float4 _e285 = g.origin;
        float _e288 = district_shadow(pos_5 - _e285.xyz, g, shadow_sampler, district_depth);
        float _e289 = mask;
        mask = _e289 * _e288;
    }
    if (d_18 < 620.0) {
        float _e294 = canopy_visibility(pos_5, d_18, s.local, g, shadow_sampler, leafDepth);
        float _e295 = mask;
        mask = _e295 * _e294;
    }
    metal::float4 _e301 = g.sun;
    float _e304 = sat(metal::dot(-(metal::normalize(toward)), _e301.xyz));
    float larch = metal::smoothstep(0.69, 0.92, k_15) * metal::smoothstep(0.41, 0.76, _e243);
    float _e320 = noise((pos_5.xz * 0.69) + metal::float2(0.24 * pos_5.y), noise_tex, repeat_samp);
    float dapple = 0.76 + (0.46 * _e320);
    metal::float3 warm_3 = metal::mix(pigment_1, pigment_1 * metal::float3(1.42, 1.06, 0.77), larch);
    float _e332 = sat(metal::dot(lateral_4, lateral_4));
    float rim_8 = (((0.24 + (0.76 * _e332)) * _e304) * _e304) * _e243;
    float _e340 = twilight(g);
    float _e344 = g.sun.w;
    float _e357 = sat(-(incidence_1));
    float light_7 = ((key_1 * ((1.0 + (0.46 * (1.0 - _e344))) + (0.42 * _e340))) * dapple) + ((_e357 * 0.095) * (1.0 - (0.82 * _e340)));
    metal::float3 _e366 = late_fill(g);
    float _e368 = mask;
    float _e370 = sat(incidence_1 * _e368);
    metal::float3 fill_4 = (_e366 * sky_3) * (1.0 - (_e340 * (0.55 - (0.34 * _e370))));
    metal::float3 _e379 = sunColor(g);
    float _e380 = mask;
    metal::float3 lit_10 = (warm_3 * (((_e379 * _e380) * (metal::float3(light_7) + (metal::float3(0.49, 0.32, 0.105) * rim_8))) + fill_4)) * (0.73 + (0.41 * _e243));
    metal::float3 _e398 = fog(lit_10, s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e399 = tonemap(_e398);
    return tree_fsOutput { _e399 };
}


struct solar_depthInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct solar_depthOutput {
    float member_5 [[depth(any)]];
};
fragment solar_depthOutput solar_depth(
  solar_depthInput varyings_5 [[stage_in]]
, metal::float4 clip_7 [[position]]
, constant Globals& g [[buffer(1)]]
, device type_15 const& vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Quad q = { clip_7, varyings_5.uv };
    Bounce best = Bounce {2250.0, {}, metal::float3(0.0), 0.0};
    uint k = 0u;
    metal::float3 a = {};
    metal::float3 b = {};
    metal::float4 _e3 = g.sun;
    metal::float3 sun_10 = _e3.xyz;
    metal::float3 right_3 = metal::normalize(metal::cross(metal::float3(0.0, 1.0, 0.0), sun_10));
    metal::float3 up_1 = metal::cross(sun_10, right_3);
    metal::float4 _e15 = g.body[0];
    metal::float4 _e20 = g.body[1];
    metal::float4 _e25 = g.body[2];
    metal::float3x3 inv_5 = metal::transpose(metal::float3x3(_e15.xyz, _e20.xyz, _e25.xyz));
    metal::float3 o_5 = inv_5 * ((sun_10 * 32.0) + (12.0 * ((right_3 * q.uv.x) + (up_1 * q.uv.y))));
    metal::float3 r_14 = inv_5 * -(sun_10);
    float _e55 = g.controls.w;
    float _e63 = g.flap.w;
    uint groupCount = (_e63 > 0.5) ? 1u : ((_e55 > 0.01) ? 9u : 3u);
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
                float side_8 = (i_21 == 0u) ? 0.0 : ((i_21 == 1u) ? -1.0 : 1.0);
                metal::float3 pivot_4 = metal::float3(side_8 * 1.7, -0.27, (i_21 == 0u) ? -5.13 : 1.02);
                float _e110 = g.controls.w;
                float fold_3 = 1.0 - metal::smoothstep(0.015, 0.985, _e110);
                float _e117 = g.gear[i_21];
                float stroke_1 = (_e117 + ((0.213 * fold_3) * fold_3)) - ((i_21 == 0u) ? 0.1 : 0.0);
                float len_1 = (i_21 == 0u) ? 1.43 : 1.33;
                metal::float3 _e143 = a;
                a = _e143 - (pivot_4 + metal::float3(0.0, ((i_21 == 0u) ? 0.204 : 0.087) * fold_3, 0.0));
                if (i_21 == 0u) {
                    float _e148 = a.x;
                    metal::float3 _e149 = a;
                    metal::float2 _e153 = rotate(_e149.yz, -1.74 * fold_3);
                    a = metal::float3(_e148, _e153);
                    float _e156 = b.x;
                    metal::float3 _e157 = b;
                    metal::float2 _e161 = rotate(_e157.yz, -1.74 * fold_3);
                    b = metal::float3(_e156, _e161);
                } else {
                    metal::float3 _e163 = a;
                    metal::float2 _e168 = rotate(_e163.xy, (side_8 * 1.89) * fold_3);
                    float _e170 = a.z;
                    a = metal::float3(_e168, _e170);
                    metal::float3 _e172 = b;
                    metal::float2 _e177 = rotate(_e172.xy, (side_8 * 1.89) * fold_3);
                    float _e179 = b.z;
                    b = metal::float3(_e177, _e179);
                }
                if ((id_6 % 2u) == 1u) {
                    float _e188 = g.gear.w;
                    float spin_1 = _e188 / ((i_21 == 0u) ? 0.3 : 0.4);
                    float _e196 = a.x;
                    metal::float3 _e197 = a;
                    metal::float2 _e203 = rotate(_e197.yz + metal::float2(len_1 - stroke_1, 0.0), spin_1);
                    a = metal::float3(_e196, _e203 - metal::float2(len_1, 0.0));
                    float _e209 = b.x;
                    metal::float3 _e210 = b;
                    metal::float2 _e212 = rotate(_e210.yz, spin_1);
                    b = metal::float3(_e209, _e212);
                } else {
                    float _e218 = a.y;
                    a.y = _e218 / (1.0 - (stroke_1 / len_1));
                    float _e224 = b.y;
                    b.y = _e224 / (1.0 - (stroke_1 / len_1));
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
                    a = metal::float3(_e238, _e246 + _e249.zw);
                    float _e254 = b.x;
                    metal::float3 _e255 = b;
                    metal::float2 _e257 = rotate(_e255.yz, tilt_1);
                    b = metal::float3(_e254, _e257);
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
    float _e274 = sat((_e269 - 0.01) / 2249.99);
    return solar_depthOutput { _e274 };
}


struct leaf_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::float3 n [[attribute(1)]];
    metal::float4 c [[attribute(2)]];
    float part [[attribute(3)]];
};
struct leaf_vsOutput {
    metal::float4 position [[position]];
    metal::float2 uv [[user(loc0), center_perspective]];
};
vertex leaf_vsOutput leaf_vs(
  leaf_vsInput varyings_6 [[stage_in]]
, uint i_2 [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    const MeshIn v_1 = { varyings_6.p, varyings_6.n, varyings_6.c, varyings_6.part };
    metal::float3 offset_1 = {};
    bool overhead_1 = i_2 >= 6u;
    type_17 corners = type_17 {metal::float2(-1.0, 0.0), metal::float2(1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 1.0)};
    metal::float2 uv_29 = corners.inner[i_2 % 6u];
    float _e29 = g.sun.z;
    float _e33 = g.sun.x;
    metal::float2 right_4 = metal::normalize(metal::float2(_e29, -(_e33)));
    metal::float2 side_9 = (right_4 * corners.inner[i_2 % 6u].x) * v_1.n.y;
    offset_1 = metal::float3(side_9.x, v_1.n.x * corners.inner[i_2 % 6u].y, side_9.y);
    if (overhead_1) {
        float _e61 = crown_angle(v_1.p);
        metal::float2 _e62 = rotate(metal::float2(corners.inner[i_2 % 6u].x, (corners.inner[i_2 % 6u].y * 2.0) - 1.0) * v_1.n.y, _e61);
        offset_1 = metal::float3(_e62.x, v_1.n.x * ((v_1.n.x < 4.0) ? 0.49 : 0.625), _e62.y);
    }
    float tile_6 = v_1.c.x + (overhead_1 ? 36.0 : 0.0);
    metal::float2 st_2 = metal::float2((corners.inner[i_2 % 6u].x * 0.5) + 0.5, corners.inner[i_2 % 6u].y);
    metal::float2 texel_1 = ((metal::float2(metal::fmod(tile_6, 8.0), metal::floor(tile_6 / 8.0)) * metal::float2(128.0, 112.0)) + (st_2 * metal::float2(127.0, 111.0))) + metal::float2(0.5);
    metal::float3 _e108 = offset_1;
    metal::float4 _e110 = leaf_space(v_1.p + _e108, g);
    const auto _tmp = LeafDepth {_e110, texel_1 / metal::float2(1024.0)};
    return leaf_vsOutput { _tmp.position, _tmp.uv };
}


struct leaf_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
fragment void leaf_fs(
  leaf_fsInput varyings_7 [[stage_in]]
, metal::float4 position [[position]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
) {
    const LeafDepth f = { position, varyings_7.uv };
    metal::float4 _e5 = grove_atlas.sample(repeat_samp, f.uv, metal::level(0.0));
    if (_e5.w < 0.415) {
        metal::discard_fragment();
    } else {
        return;
    }
}


struct mist_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct mist_fsOutput {
    metal::float4 color [[color(0)]];
    float z [[depth(any)]];
};
fragment mist_fsOutput mist_fs(
  mist_fsInput varyings_8 [[stage_in]]
, metal::float4 clip_8 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> shock_layer [[texture(10)]]
) {
    const Quad input = { clip_8, varyings_8.uv };
    float _e4 = g.leaf_center.w;
    if (_e4 > 0.5) {
        MistPixel _e7 = shock_pixel(input, g, repeat_samp, shock_layer);
        const auto _tmp = _e7;
        return mist_fsOutput { _tmp.color, _tmp.z };
    }
    metal::float3 _e9 = ray_direction(input.uv, g);
    MistPixel _e13 = mist_volume(_e9, 10000.0, input.clip.xy, g, noise_tex, repeat_samp);
    if (_e13.color.w < 0.002) {
        metal::discard_fragment();
    }
    metal::float4 _e20 = tonemap(_e13.color.xyz);
    const auto _tmp = MistPixel {metal::float4(_e20.xyz, _e13.color.w), _e13.z};
    return mist_fsOutput { _tmp.color, _tmp.z };
}


struct eddy_vsInput {
    metal::float4 anchor [[attribute(0)]];
    metal::float4 track [[attribute(1)]];
    metal::float4 flow [[attribute(2)]];
};
struct eddy_vsOutput {
    metal::float4 pos [[position]];
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float2 gain [[user(loc1), center_perspective]];
};
vertex eddy_vsOutput eddy_vs(
  eddy_vsInput varyings_9 [[stage_in]]
, uint idx [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    const TrailIn t = { varyings_9.anchor, varyings_9.track, varyings_9.flow };
    metal::float2 _e2 = corner(idx);
    float u_15 = 0.5 + (0.5 * _e2.x);
    metal::float3 a_27 = t.anchor.xyz;
    metal::float3 b_11 = t.track.xyz;
    metal::float3 dir_4 = metal::normalize(b_11 - a_27);
    metal::float3 center_9 = metal::mix(a_27, b_11, u_15);
    metal::float4 _e17 = g.eye;
    metal::float3 side_10 = metal::normalize(metal::cross(dir_4, _e17.xyz - center_9) + metal::float3(0.000001));
    float width_2 = metal::mix(t.anchor.w, t.track.w, u_15);
    metal::float3 p_79 = (center_9 + ((side_10 * _e2.y) * width_2)) + ((dir_4 * _e2.x) * metal::min(width_2 * 0.46, metal::length(b_11 - a_27) * 0.21));
    metal::float4x4 _e47 = g.vp;
    const auto _tmp = Eddy {_e47 * metal::float4(p_79, 1.0), _e2, metal::float2(metal::mix(t.flow.x, t.flow.y, u_15), metal::mix(t.flow.z, t.flow.w, u_15))};
    return eddy_vsOutput { _tmp.pos, _tmp.uv, _tmp.gain };
}


struct eddy_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float2 gain [[user(loc1), center_perspective]];
};
struct eddy_fsOutput {
    metal::float4 member_10 [[color(0)]];
};
fragment eddy_fsOutput eddy_fs(
  eddy_fsInput varyings_10 [[stage_in]]
, metal::float4 pos_6 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const Eddy s_1 = { pos_6, varyings_10.uv, varyings_10.gain };
    float _e12 = g.eye.w;
    float _e15 = noise(metal::float2(s_1.gain.y * 0.72, (s_1.uv.y * 1.3) + _e12), noise_tex, repeat_samp);
    float edge_13 = metal::abs(s_1.uv.y + (0.21 * (_e15 - 0.5)));
    float _e31 = g.eye.w;
    float roll_1 = (s_1.gain.y * 1.17) - (_e31 * 3.2);
    float curl_1 = 0.49 * metal::sin(roll_1 + (2.68 * _e15));
    float _e44 = sq(s_1.uv.y - curl_1);
    float braid_1 = metal::exp(-31.0 * _e44);
    float _e53 = sq(s_1.uv.y + (0.64 * curl_1));
    float shear_1 = metal::exp(-16.0 * _e53);
    float depth_5 = (((0.7 * metal::exp((-4.3 * edge_13) * edge_13)) + (0.27 * braid_1)) + (0.16 * shear_1)) * (1.0 - (metal::smoothstep(0.57, 1.0, metal::abs(s_1.uv.x)) * 0.58));
    metal::float3 _e84 = sunColor(g);
    metal::float3 _e87 = horizon(g);
    bool _e90 = no_direct_sun(g);
    bool _e91 = at_night(g);
    metal::float3 light_8 = metal::mix(metal::float3(0.66, 0.78, 0.86), (_e90 && !(_e91)) ? (_e87 * 2.0) : (_e84 * 1.18), 0.5 + (0.35 * _e15));
    metal::float4 _e106 = tonemap(NIGHT_CLOUD * (1.0 + (0.5 * _e15)));
    bool _e108 = at_night(g);
    float _e118 = sat((s_1.gain.x * depth_5) * (0.62 + (0.59 * _e15)));
    return eddy_fsOutput { metal::float4(_e108 ? _e106.xyz : light_8, _e118) };
}


struct air_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::float3 n [[attribute(1)]];
    metal::float4 c [[attribute(2)]];
    float part [[attribute(3)]];
};
struct air_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex air_vsOutput air_vs(
  air_vsInput varyings_11 [[stage_in]]
, constant Globals& g [[buffer(1)]]
) {
    const MeshIn v_2 = { varyings_11.p, varyings_11.n, varyings_11.c, varyings_11.part };
    Surface _e1 = articulate(v_2, g);
    const auto _tmp = _e1;
    return air_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct shadow_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::float3 n [[attribute(1)]];
    metal::float4 c [[attribute(2)]];
    float part [[attribute(3)]];
};
struct shadow_vsOutput {
    metal::float4 member_12 [[position]];
};
vertex shadow_vsOutput shadow_vs(
  shadow_vsInput varyings_12 [[stage_in]]
, constant Globals& g [[buffer(1)]]
) {
    const MeshIn v_3 = { varyings_12.p, varyings_12.n, varyings_12.c, varyings_12.part };
    metal::float4x4 _e3 = g.light;
    Surface _e4 = articulate(v_3, g);
    return shadow_vsOutput { _e3 * metal::float4(_e4.p, 1.0) };
}


struct air_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct air_fsOutput {
    metal::float4 member_13 [[color(0)]];
};
fragment air_fsOutput air_fs(
  air_fsInput varyings_13 [[stage_in]]
, metal::float4 clip_9 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, device type_15 const& blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_2 = { clip_9, varyings_13.p, varyings_13.n, varyings_13.paint, varyings_13.local, varyings_13.part, varyings_13.occlusion };
    float sunMask = 1.0;
    float vis = 0.0;
    metal::float3 c = {};
    metal::float3 c_1 = {};
    float chrome = 0.0;
    metal::float3 env = {};
    metal::float3 color = {};
    metal::float3 p_80 = s_2.local;
    float x_8 = metal::abs(s_2.local[0]);
    float z_3 = s_2.local[2];
    metal::float4 _e7 = g.eye;
    metal::float3 v_37 = metal::normalize(_e7.xyz - s_2.p);
    metal::float3 _e13 = metal::dfdx(s_2.p);
    metal::float3 _e15 = metal::dfdy(s_2.p);
    metal::float3 normal_5 = (metal::length(s_2.n) > 0.1) ? metal::normalize(s_2.n) : metal::normalize(metal::cross(_e13, _e15));
    metal::float3 n_35 = (metal::dot(normal_5, v_37) > 0.0) ? normal_5 : -(normal_5);
    bool _e30 = no_direct_sun(g);
    metal::float4 _e33 = g.sun;
    metal::float3 l_5 = _e33.xyz;
    float _e36 = sat(metal::dot(n_35, l_5));
    bool _e38 = at_night(g);
    float nl_2 = (_e30 && !(_e38)) ? 0.0 : _e36;
    if (!(_e30)) {
        float _e48 = fuselage_sun(s_2.p, n_35, nl_2, g, shadow_tex, shadow_sampler);
        sunMask = _e48;
        float _e49 = sunMask;
        float _e53 = g.atmosphere.z;
        metal::float4 _e61 = g.origin;
        float _e65 = sun_visibility(_e61.xyz + s_2.p, g, noise_tex, repeat_samp);
        vis = (_e49 * (1.0 - (0.96 * _e53))) * _e65;
        float _e70 = g.optics.x;
        if (_e70 > 0.5) {
            metal::float4 _e76 = g.origin;
            float _e80 = town_sun(s_2.p + _e76.xyz, 0.0, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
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
    float evening = (1.0 - metal::smoothstep(0.16, 0.58, l_5.y)) * (1.0 - (0.74 * _e97));
    metal::float3 r_15 = metal::reflect(-(v_37), n_35);
    float _e106 = sat(metal::dot(n_35, v_37));
    if (s_2.part >= 20.0) {
        metal::float3 base_6 = s_2.paint.xyz * s_2.paint.xyz;
        if (s_2.paint.w > 2.5) {
            metal::float4 _e123 = tonemap(s_2.paint.xyz * 1.6);
            return air_fsOutput { _e123 };
        }
        bool metal_1 = s_2.paint.w > 0.5;
        bool lens = s_2.paint.w > 1.5;
        float hemi = 0.32 + (0.2 * n_35.y);
        float _e148 = g.sun.w;
        metal::float3 key_2 = metal::mix(metal::float3(1.1, 0.61, 0.32), metal::float3(1.19, 1.11, 1.0), _e148);
        float fresnel_4 = metal::pow(1.0 - _e106, 4.0);
        float _e155 = sat(metal::dot(r_15, l_5));
        float _e160 = vis;
        float spec_1 = metal::pow(_e155, metal_1 ? 95.0 : 28.0) * _e160;
        metal::float3 _e162 = late_fill(g);
        float _e170 = vis;
        c = (base_6 * (((_e162 * metal::float3(0.76, 0.88, 1.0)) * hemi) + ((key_2 * nl_2) * _e170))) + ((key_2 * spec_1) * (metal_1 ? 0.5 : 0.11));
        float _e188 = sat(r_15.y + 0.2);
        metal::float3 _e197 = c;
        c = _e197 + ((metal::float3(0.53, 0.72, 0.94) * _e188) * ((fresnel_4 * 0.14) + (lens ? 0.071 : 0.008)));
        bool _e199 = at_night(g);
        if (_e199) {
            c = ((base_6 * metal::float3(0.022, 0.034, 0.065)) * hemi) + (metal::float3(0.01, 0.019, 0.032) * fresnel_4);
        }
        metal::float3 _e212 = c;
        metal::float4 _e213 = tonemap(_e212);
        return air_fsOutput { _e213 };
    }
    bool alloy = metal::abs(s_2.paint.w - 2.0) < 0.35;
    bool glass_5 = s_2.part == 2.0;
    bool panel = (s_2.part == 0.0) && (s_2.paint.w < 2.5);
    bool enamel = s_2.paint.w < 1.5;
    bool rubber_1 = metal::abs(s_2.paint.w - 7.0) < 0.35;
    bool aft = (s_2.part == 9.0) || (s_2.part == 14.0);
    float metal_2 = alloy ? 0.865 : (enamel ? 0.33 : 0.0);
    c_1 = metal::pow(metal::max(s_2.paint.xyz, metal::float3(0.001)), metal::float3(1.78));
    bool fin = (s_2.local[1] > 0.84) && (x_8 > 1.6);
    bool wing = (s_2.local[1] < 0.44) && (x_8 > 2.15);
    float u_16 = x_8 - 1.33;
    float chord_1 = (4.52 - (u_16 * 0.17)) - z_3;
    float port_1 = fin ? s_2.local[1] : (x_8 + (s_2.local[1] * 0.36));
    metal::float2 uv_30 = wing ? metal::float2((u_16 + (0.17 * z_3)) * 1.046, chord_1 * 1.03) : metal::float2(port_1 * 1.56, (z_3 * 0.761) - (0.17 * port_1));
    metal::float2 _e308 = metal::fwidth(uv_30);
    metal::float2 aa_7 = metal::max(metal::float2(0.001), _e308);
    float detail_3 = 1.0 - metal::smoothstep(0.042, 0.178, metal::max(aa_7.x, aa_7.y));
    float _e321 = band(uv_30.x, 0.0027, aa_7.x);
    float _e325 = band(uv_30.y, 0.0033, aa_7.y);
    float seam_4 = metal::max(_e321, _e325);
    float _e332 = band(uv_30.x - 0.005, 0.0025, aa_7.x);
    float _e338 = band(uv_30.y - 0.006, 0.0035, aa_7.y);
    float bevel_1 = metal::max(_e332, _e338);
    float pitch_7 = uv_30.y * 10.0;
    float _e348 = band(uv_30.x - 0.024, 0.007, aa_7.x);
    float _e353 = band(pitch_7, 0.064, aa_7.y * 10.0);
    float rivets = _e348 * _e353;
    float _e358 = noise(metal::floor(uv_30) * 0.41, noise_tex, repeat_samp);
    float _e366 = noise(metal::float2(uv_30.x * 96.0, uv_30.y * 13.0), noise_tex, repeat_samp);
    if (panel) {
        float _e370 = c_1.x;
        float _e374 = c_1.z;
        bool bright = (_e370 > 0.25) && (_e374 > 0.2);
        if (bright && wing) {
            float stripe_2 = (z_3 - 1.62) - ((x_8 - 4.0) * 0.635);
            if (metal::abs(stripe_2) < 0.47) {
                c_1 = metal::float3(0.012, 0.041, 0.085);
            }
            if (((metal::abs(stripe_2 - 0.065) < 0.085) || (metal::abs(stripe_2 - 0.68) < 0.048)) || (x_8 > 7.63)) {
                c_1 = metal::float3(0.973, 0.236, 0.015);
            }
            if ((metal::abs(stripe_2 + 0.527) < 0.016) || (metal::abs(x_8 - 7.449) < 0.027)) {
                chrome = 0.72;
            }
        }
        if (fin) {
            float stripe_3 = s_2.local[1] + (0.206 * z_3);
            if (stripe_3 > 2.48) {
                c_1 = metal::float3(0.012, 0.032, 0.069);
            }
            if ((metal::abs(stripe_3 - 3.74) < 0.163) || (s_2.local[1] > 3.13)) {
                c_1 = metal::float3(1.0, 0.28, 0.018);
            }
            if (metal::abs(stripe_3 - 3.48) < 0.044) {
                c_1 = metal::float3(0.92, 0.89, 0.84);
            }
            float hinge_3 = metal::abs((z_3 - 4.59) - (0.317 * s_2.local[1]));
            metal::float3 _e474 = c_1;
            c_1 = _e474 * (1.0 - ((0.68 * (1.0 - metal::smoothstep(0.006, 0.012 + aa_7.y, hinge_3))) * detail_3));
        }
        if ((bright && !(wing)) && !(fin)) {
            metal::float3 _e484 = c_1;
            c_1 = _e484 * metal::float3(0.845, 0.923, 0.972);
            float copper = 1.0 - metal::smoothstep(0.026, 0.032 + aa_7.y, metal::abs((x_8 - 0.812) + (0.073 * z_3)));
            float enamel_arc = metal::smoothstep(2.32, 3.25, z_3) * (1.0 - metal::smoothstep(5.3, 6.09, z_3));
            metal::float3 _e508 = c_1;
            c_1 = metal::mix(_e508, metal::float3(0.836, 0.231, 0.055), copper * enamel_arc);
        }
        metal::float3 _e515 = c_1;
        float _e520 = chrome;
        c_1 = metal::mix(_e515, metal::float3(0.31, 0.36, 0.408), _e520);
        metal::float3 _e538 = c_1;
        c_1 = _e538 * ((1.0 + (0.105 * (_e358 - 0.5))) + ((((0.156 * bevel_1) - (0.474 * seam_4)) - (0.504 * rivets)) * detail_3));
    }
    bool silver_1 = (alloy && (s_2.part == 1.0)) && (z_3 < 6.51);
    if (silver_1) {
        metal::float3 _e556 = c_1;
        c_1 = _e556 * metal::mix(metal::float3(0.893, 0.957, 1.08), metal::float3(1.047, 0.98, 0.919), _e358);
    }
    float _e558 = chrome;
    float _e560 = sat(metal_2 + _e558);
    float _e563 = c_1.y;
    float _e564 = sat(_e563);
    float satin = silver_1 ? (0.309 - (0.081 * _e564)) : 0.362;
    float rough_3 = glass_5 ? 0.143 : (rubber_1 ? 0.812 : (((alloy ? satin : 0.31) + (0.094 * (_e358 - 0.5))) + ((0.092 * (_e366 - 0.5)) * detail_3)));
    metal::float3 _e591 = skyBase(r_15, g, noise_tex, repeat_samp, twilight_map);
    env = metal::mix(metal::float3(0.032, 0.081, 0.103), _e591, metal::smoothstep(-0.22, 0.103, r_15.y));
    metal::float2 _e598 = marine_drift(g);
    metal::float2 drift_1 = _e598 * 0.00038;
    float _e605 = noise((r_15.xz * 4.12) - drift_1, noise_tex, repeat_samp);
    float _e614 = noise((r_15.xz * 11.4) - (drift_1 * 2.76), noise_tex, repeat_samp);
    float distant_1 = (0.39 * _e605) + (0.14 * _e614);
    float _e624 = sat(r_15.y * 12.0);
    metal::float3 _e628 = env;
    env = _e628 + metal::float3((metal::smoothstep(0.21, 0.464, distant_1) * _e624) * 0.39);
    metal::float3 _e644 = env;
    env = _e644 + (metal::float3(0.43, 0.482, 0.53) * metal::exp(-(metal::abs(r_15.y - 0.044)) * 18.0));
    metal::float3 _e648 = c_1;
    metal::float3 f0_1 = metal::mix(metal::float3(0.044), _e648, _e560);
    metal::float3 fs = f0_1 + ((metal::float3(1.0) - f0_1) * metal::pow(1.0 - _e106, 5.0));
    float _e664 = sat((n_35.y * 0.57) + 0.5);
    float _e665 = sunMask;
    float occluded_1 = (1.0 - _e665) * metal::smoothstep(0.018, 0.161, nl_2);
    metal::float3 _e672 = late_fill(g);
    metal::float3 fill_5 = (((_e672 * (0.087 + (0.246 * _e664))) * metal::float3(0.76, 0.88, 1.0)) * (1.0 - (0.31 * evening))) * (1.0 - (0.29 * occluded_1));
    metal::float3 _e693 = sunColor(g);
    float _e695 = vis;
    metal::float3 key_3 = ((_e693 * nl_2) * _e695) * (1.04 + (1.12 * evening));
    float _e703 = sat(metal::dot(r_15, l_5));
    float _e704 = vis;
    float blocked_2 = 1.0 - _e704;
    metal::float3 _e709 = env;
    metal::float3 _e710 = sunColor(g);
    env = metal::max(metal::float3(0.0), _e709 - ((_e710 * blocked_2) * (((0.454 * metal::pow(_e703, 23.0)) + (0.81 * metal::pow(_e703, 162.0))) + (1.02 * metal::pow(_e703, 920.0)))));
    metal::float3 _e738 = env;
    env = _e738 * ((1.0 - (0.38 * occluded_1)) * (1.0 - (0.27 * evening)));
    metal::float3 _e740 = c_1;
    color = (_e740 * (fill_5 + key_3)) * (1.0 - (_e560 * 0.69));
    metal::float3 _e749 = env;
    metal::float3 _e756 = color;
    color = _e756 + ((_e749 * fs) * (0.94 - (0.36 * rough_3)));
    metal::float3 _e758 = brdf(n_35, v_37, l_5, rough_3, f0_1);
    metal::float3 _e762 = sunColor(g);
    float _e765 = vis;
    metal::float3 _e769 = color;
    color = _e769 + ((((metal::min(_e758, metal::float3(3.8)) * _e762) * nl_2) * _e765) * 1.71);
    if (enamel || alloy) {
        float coat_2 = 0.048 + (0.332 * metal::pow(1.0 - _e106, 3.0));
        float _e781 = sat(metal::dot(r_15, l_5));
        float clear_4 = metal::pow(_e781, 249.0);
        metal::float3 _e784 = env;
        metal::float3 _e787 = sunColor(g);
        float _e788 = vis;
        metal::float3 _e795 = color;
        color = _e795 + (coat_2 * ((_e784 * 0.78) + (((_e787 * _e788) * clear_4) * 4.1)));
    }
    if (aft && enamel) {
        float fold_4 = metal::abs(x_8 - 0.925);
        float joint_7 = (z_3 + (0.722 * fold_4)) - (0.278 * metal::smoothstep(0.398, 0.493, fold_4));
        float contact_3 = metal::smoothstep(5.85, 6.34, joint_7);
        metal::float3 _e817 = color;
        color = _e817 * (1.0 - (0.42 * contact_3));
        float jointMark = 1.0 - metal::smoothstep(0.001, 0.008 + aa_7.x, metal::abs(joint_7 - 6.177));
        float hardware = 1.0 - metal::smoothstep(0.005, 0.015 + aa_7.x, metal::length(metal::float2(joint_7 - 6.137, (metal::fract((fold_4 * 8.45) + 0.28) * 0.119) - 0.06)));
        metal::float3 _e861 = color;
        color = _e861 * (1.0 - ((((0.24 * jointMark) + (0.32 * hardware)) * detail_3) * metal::smoothstep(0.17, 0.28, x_8)));
        float _e867 = band(z_3 * 0.938, 0.0038, aa_7.y);
        float _e875 = band((x_8 - (0.16 * z_3)) * 1.13, 0.003, aa_7.x);
        metal::float3 _e882 = color;
        color = _e882 * (1.0 - ((0.27 * metal::max(_e867, _e875)) * detail_3));
    }
    if (aft && alloy) {
        float grainMask = 1.0 - metal::smoothstep(0.006, 0.037, aa_7.x + aa_7.y);
        float _e898 = noise(metal::float2(x_8 * 81.0, z_3 * 8.0), noise_tex, repeat_samp);
        float _e908 = noise(metal::float2(x_8 * 33.0, z_3 * 19.0), noise_tex, repeat_samp);
        float brush_1 = 1.0 + (grainMask * ((0.37 * (_e898 - 0.5)) + (0.134 * (_e908 - 0.5))));
        float _e922 = sat(r_15.y);
        float broad = ((0.16 + (0.37 * _e664)) + (0.23 * _e922)) + (0.11 * metal::pow(1.0 - _e106, 2.0));
        float _e939 = sat(1.0 - metal::abs(r_15.y - 0.15));
        float bandSky = metal::pow(_e939, 8.0);
        float brushedLight = (0.027 + (0.21 * bandSky)) * (0.18 + (0.82 * _e664));
        float seamShade = 1.0 - (0.24 * (1.0 - metal::smoothstep(0.017, 0.093, metal::abs(x_8 - 0.925))));
        float _e968 = noise(metal::float2(x_8 * 5.0, z_3 * 11.0), noise_tex, repeat_samp);
        float brushedWear = 0.83 + (0.17 * _e968);
        float soot = 1.0 - (0.31 * metal::smoothstep(6.21, 7.09, z_3));
        metal::float3 skyLight = metal::mix(metal::float3(0.79, 0.84, 0.94), metal::float3(1.0, 0.97, 0.89), _e664);
        metal::float3 _e989 = c_1;
        metal::float3 satinMetal = (((_e989 * brush_1) * soot) * brushedWear) * ((broad * skyLight) + (key_3 * 0.38));
        metal::float3 _e1001 = color;
        float _e1009 = c_1.y;
        color = satinMetal + (((brushedLight * skyLight) + (metal::min(metal::float3(0.42), _e1001) * 0.16)) * metal::smoothstep(0.03, 0.19, _e1009));
        metal::float3 _e1013 = color;
        color = _e1013 * seamShade;
        if (s_2.part == 9.0) {
            float folded = metal::abs(x_8 - 0.925);
            float border = metal::abs((z_3 + (0.46 * folded)) - 7.161);
            float wear_1 = 1.0 - metal::smoothstep(0.01, 0.13, border);
            metal::float3 darken = metal::mix(metal::float3(0.75, 0.69, 0.63), metal::float3(1.0), metal::smoothstep(0.08, 0.28, border));
            metal::float3 _e1042 = color;
            float _e1048 = sat(nl_2 + 0.18);
            float _e1053 = c_1.y;
            color = (_e1042 * darken) + metal::float3(((0.105 * wear_1) * _e1048) * metal::smoothstep(0.052, 0.14, _e1053));
        }
        if (s_2.local[1] < 0.0) {
            metal::float3 _e1062 = color;
            color = _e1062 * 0.49;
        }
        if ((s_2.part == 14.0) && (x_8 < 0.23)) {
            float groove = 1.0 - metal::smoothstep(0.004, 0.016 + aa_7.x, metal::abs(x_8 - 0.059));
            metal::float3 _e1085 = color;
            color = _e1085 * (1.0 - ((0.49 * groove) * detail_3));
        }
    }
    if (glass_5) {
        metal::float3 tint_9 = metal::mix(metal::float3(0.009, 0.026, 0.045), metal::float3(0.126, 0.086, 0.044), metal::pow(1.0 - _e106, 1.6));
        metal::float3 _e1100 = env;
        float _e1115 = vis;
        float _e1118 = sat(metal::dot(r_15, l_5));
        color = (tint_9 + (_e1100 * (0.13 + (0.26 * metal::pow(1.0 - _e106, 2.0))))) + ((metal::float3(0.95, 0.56, 0.22) * _e1115) * metal::pow(_e1118, 356.0));
    }
    bool _e1123 = at_night(g);
    if (_e1123) {
        float coat_3 = (0.024 + (0.033 * _e560)) + (0.084 * metal::pow(1.0 - _e106, 3.0));
        metal::float4 _e1138 = g.origin;
        metal::float3 _e1145 = night_air_reflection(s_2.p + _e1138.xyz, n_35, r_15, metal::min(0.94, rough_3 + 0.27), g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float horizonBand = (metal::exp(-(metal::abs(r_15.y - 0.14)) * 22.0) * _e560) * _e664;
        float _e1162 = sat(metal::dot(n_35, metal::normalize(metal::float3(-0.68, 0.76, 0.14))));
        float diffuse_1 = (0.042 + (0.33 * metal::pow(_e664, 4.0))) + (0.67 * metal::pow(_e1162, 3.0));
        metal::float3 _e1174 = c_1;
        metal::float3 _e1175 = c_1;
        metal::float3 finish_3 = metal::mix(_e1174, metal::float3(metal::dot(_e1175, metal::float3(0.21, 0.72, 0.07))), 0.38);
        color = (((finish_3 * metal::float3(0.021, 0.026, 0.034)) * diffuse_1) + ((coat_3 * _e1145) / (metal::float3(1.0) + (5.0 * _e1145)))) + (metal::float3(0.025, 0.028, 0.034) * horizonBand);
        if (x_8 > 3.8) {
            metal::float3 tip_1 = metal::float3(x_8 - 7.956, s_2.local[1] + 0.105, z_3 - 1.94);
            metal::float3 nav = (s_2.local[0] > 0.0) ? metal::float3(0.002, 1.0, 0.19) : metal::float3(1.0, 0.007, 0.002);
            metal::float3 strip_1 = metal::float3(metal::max(0.0, metal::abs(x_8 - 5.805) - 1.355), (s_2.local[1] - 0.08) + (0.051 * (x_8 - 4.5)), z_3 - 1.7);
            metal::float3 _e1263 = color;
            color = _e1263 + (((nav * 0.115) * metal::exp(-(metal::dot(tip_1, tip_1)) * 5.0)) + (metal::float3(0.001, 0.012, 0.014) * metal::exp(-(metal::dot(strip_1, strip_1)) * 12.0)));
        }
        if ((z_3 > 5.8) && (x_8 < 2.4)) {
            metal::float3 hot = metal::float3(x_8 - 0.925, s_2.local[1], z_3 - 7.09);
            float _e1289 = g.power.z;
            metal::float3 _e1291 = color;
            color = _e1291 + ((metal::float3(0.055, 0.012, 0.002) * metal::exp(-(metal::dot(hot, hot)) * 1.63)) * _e1289);
        }
        if (metal::abs(s_2.paint.w - 10.0) < 0.2) {
            color = s_2.paint.xyz * 0.21;
        }
        if (metal::abs(s_2.paint.w - 11.0) < 0.2) {
            color = s_2.paint.xyz * 2.3;
        }
        if (metal::abs(s_2.paint.w - 4.0) < 0.2) {
            metal::float3 _e1322 = c_1;
            color = 3.7 * _e1322;
        }
    }
    bool _e1325 = at_night(g);
    if ((!(_e1325) && (metal::abs(s_2.paint.w - 4.0) < 0.2)) || (metal::abs(s_2.paint.w - 6.0) < 0.2)) {
        metal::float3 _e1343 = c_1;
        float _e1348 = g.eye.w;
        metal::float3 _e1360 = color;
        color = _e1360 + (_e1343 * (2.0 + (3.0 * metal::pow(metal::max(0.0, metal::sin(_e1348 * 6.28)), 20.0))));
    }
    if ((s_2.part == 9.0) && ((s_2.paint.w == 9.0) || (s_2.paint.w == 12.0))) {
        float heat = g.power.z;
        metal::float2 local_9 = metal::float2(x_8 - 0.925, s_2.local[1]);
        float _e1390 = g.eye.w;
        float bar = metal::abs(local_9.y + (0.019 * metal::sin((local_9.x * 6.0) + (_e1390 * 4.0))));
        float hot_1 = (1.0 - metal::smoothstep(0.02, 0.26, bar)) * (1.0 - (0.56 * metal::smoothstep(0.32, 0.65, metal::abs(local_9.x))));
        float _e1421 = g.eye.w;
        float _e1427 = noise((local_9 * metal::float2(17.0, 4.0)) + (_e1421 * metal::float2(0.7, 8.0)), noise_tex, repeat_samp);
        bool inner_2 = s_2.paint.w == 9.0;
        metal::float3 ramp = metal::mix(metal::float3(1.0, 0.05, 0.008), metal::float3(1.0, 0.42, 0.081), hot_1);
        float sideFade = 1.0 - (0.9 * metal::smoothstep(0.49, 0.706, metal::abs(local_9.x)));
        float gain = (inner_2 ? (0.036 + ((2.16 * hot_1) * hot_1)) : (0.01 + (0.058 * hot_1))) * (0.56 + (0.65 * _e1427));
        float glint_2 = 1.0 - metal::smoothstep(0.13, 0.225, bar);
        metal::float3 _e1470 = c_1;
        metal::float3 reflected_1 = (_e1470 * ((fill_5 + (key_3 * 0.07)) + metal::float3(0.09))) * (inner_2 ? 0.28 : (0.47 + (glint_2 * 0.85)));
        float ember = metal::smoothstep(0.1, 0.32, bar) * (0.69 + (0.31 * _e1427));
        float line_3 = 1.0 - metal::smoothstep(0.19, 0.46, metal::abs(local_9.x));
        metal::float3 _e1500 = color;
        bool _e1503 = at_night(g);
        color = (_e1503 ? (_e1500 * 0.14) : reflected_1) + (((ramp * heat) * gain) * sideFade);
        if (!(inner_2)) {
            float depth_6 = (z_3 + (0.17 * metal::abs(local_9.x))) + (0.032 * (_e1427 - 0.5));
            float recess = 1.0 - metal::smoothstep(0.49, 0.73, metal::abs(local_9.x));
            float rail = 1.0 - metal::smoothstep(0.18, 0.23, bar);
            float hotEdge = 1.0 - metal::smoothstep(6.51, 6.96, depth_6);
            float _e1541 = sq((depth_6 - 6.65) * 10.1);
            float thinCore = metal::exp(-(_e1541)) * recess;
            metal::float3 coreColor = metal::mix(metal::float3(0.74, 0.026, 0.005), metal::float3(1.0, 0.243, 0.014), thinCore);
            bool _e1560 = at_night(g);
            metal::float3 _e1570 = color;
            color = _e1570 + ((((heat * coreColor) * ember) * ((hotEdge * 0.33) + (thinCore * (_e1560 ? 0.62 : 1.63)))) * (0.76 + (line_3 * 0.5)));
            metal::float3 _e1583 = color;
            color = _e1583 + (((((heat * rail) * hotEdge) * metal::float3(0.51, 0.097, 0.008)) * (0.54 + _e1427)) * sideFade);
        }
    }
    float _e1588 = g.aero.x;
    float _e1592 = g.pulse.x;
    float _e1596 = g.pulse.y;
    if (metal::max(_e1588, metal::max(_e1592, _e1596)) > 0.007) {
        metal::float4 _e1604 = g.eye;
        MistPixel _e1611 = mist_volume(-(v_37), metal::length(_e1604.xyz - s_2.p), s_2.clip.xy, g, noise_tex, repeat_samp);
        metal::float3 _e1612 = color;
        color = metal::mix(_e1612, _e1611.color.xyz, _e1611.color.w);
    }
    bool _e1618 = at_night(g);
    if (!(_e1618) && ((metal::abs(s_2.paint.w - 10.0) < 0.2) || (metal::abs(s_2.paint.w - 11.0) < 0.2))) {
        metal::discard_fragment();
    }
    float _e1639 = g.seat.w;
    float _e1645 = g.origin.w;
    if (((_e1639 > 0.5) && (_e1645 < 0.5)) && (glass_5 || (((x_8 < 1.12) && (z_3 > -5.73)) && (z_3 < -1.43)))) {
        metal::discard_fragment();
    }
    metal::float3 _e1659 = color;
    metal::float4 _e1660 = tonemap(_e1659);
    return air_fsOutput { _e1660 };
}


struct canopy_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct canopy_fsOutput {
    metal::float4 member_14 [[color(0)]];
};
fragment canopy_fsOutput canopy_fs(
  canopy_fsInput varyings_14 [[stage_in]]
, metal::float4 clip_10 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, device type_15 const& blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_3 = { clip_10, varyings_14.p, varyings_14.n, varyings_14.paint, varyings_14.local, varyings_14.part, varyings_14.occlusion };
    metal::float4 _e3 = g.eye;
    metal::float3 v_38 = metal::normalize(_e3.xyz - s_3.p);
    metal::float3 n_36 = metal::normalize(s_3.n);
    float nv_2 = metal::dot(n_36, v_38);
    if (nv_2 <= 0.0) {
        metal::discard_fragment();
    }
    float grazing_2 = metal::pow(1.0 - nv_2, 3.0);
    metal::float3 r_16 = metal::reflect(-(v_38), n_36);
    bool _e19 = at_night(g);
    if (_e19) {
        metal::float4 _e23 = g.origin;
        metal::float3 _e27 = night_air_reflection(s_3.p + _e23.xyz, n_36, r_16, 0.0, g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        metal::float3 _e28 = skyBase(r_16, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sky_4 = _e28 * metal::smoothstep(-0.09, 0.2, r_16.y);
        float _e36 = sat(metal::dot(r_16, MOON));
        float _e39 = moon_strength(g);
        float moon = metal::pow(_e36, 510.0) * _e39;
        float _e55 = sat(n_36.y);
        metal::float3 sheen_1 = (metal::float3(0.042, 0.052, 0.069) * metal::exp(-(metal::abs(r_16.y - 0.18)) * 32.0)) * _e55;
        metal::float3 coat_4 = ((_e27 + sky_4) + sheen_1) + (metal::float3(0.54, 0.74, 1.0) * moon);
        float highlight = metal::smoothstep(0.027, 0.41, metal::max(coat_4.x, metal::max(coat_4.y, coat_4.z)));
        metal::float4 _e73 = tonemap(coat_4);
        return canopy_fsOutput { metal::float4(_e73.xyz, (0.37 + (0.42 * grazing_2)) + (0.18 * highlight)) };
    }
    metal::float3 land = metal::float3(0.042, 0.086, 0.101);
    metal::float3 _e87 = skyBase(r_16, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 sky_5 = metal::mix(land, _e87, metal::smoothstep(-0.12, 0.09, r_16.y));
    metal::float4 _e95 = g.sun;
    float _e98 = sat(metal::dot(r_16, _e95.xyz));
    bool _e100 = at_night(g);
    bool _e101 = no_direct_sun(g);
    float light_9 = (_e100 || _e101) ? 0.0 : _e98;
    float haze_6 = (metal::pow(light_9, 37.0) * 0.076) + (metal::pow(light_9, 470.0) * 1.83);
    bool _e124 = at_night(g);
    metal::float3 coat_5 = metal::mix(metal::float3(0.011, 0.041, 0.065), metal::float3(0.21, 0.108, 0.045), grazing_2) * (_e124 ? 0.076 : 1.0);
    metal::float3 through_1 = metal::refract(-(v_38), n_36, 0.667);
    metal::float3 _e134 = horizon(g);
    metal::float3 _e135 = skyBase(through_1, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 tint_10 = metal::float3(0.49, 0.81, 0.913) * metal::mix(_e134, _e135, metal::smoothstep(0.02, 0.6, through_1.y));
    float edge_14 = metal::pow(1.0 - nv_2, 5.0);
    metal::float3 film = metal::mix(metal::float3(0.79, 0.963, 1.08), metal::float3(1.09, 0.886, 0.715), metal::smoothstep(0.24, 0.86, 1.0 - nv_2));
    metal::float2 _e168 = marine_drift(g);
    float _e172 = fbm(((r_16.xz * 2.8) + metal::float2(r_16.y * 4.0)) - (_e168 * 0.00038), noise_tex, repeat_samp);
    metal::float3 _e181 = sunColor(g);
    float _e190 = sat(r_16.y * 4.0);
    metal::float3 polish = (sky_5 * ((0.14 + (0.31 * grazing_2)) + (0.24 * edge_14))) + (_e181 * (haze_6 + ((0.089 * metal::smoothstep(0.42, 0.78, _e172)) * _e190)));
    float sheen_2 = ((0.212 + (0.426 * grazing_2)) + (0.284 * edge_14)) + (0.293 * metal::smoothstep(0.82, 0.999, light_9));
    metal::float4 _e216 = tonemap((coat_5 + (polish * film)) + ((tint_10 * 0.052) * (1.0 - edge_14)));
    float _e218 = sat(sheen_2);
    return canopy_fsOutput { metal::float4(_e216.xyz, _e218) };
}


struct rotor_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct rotor_fsOutput {
    metal::float4 member_15 [[color(0)]];
};
fragment rotor_fsOutput rotor_fs(
  rotor_fsInput varyings_15 [[stage_in]]
, metal::float4 clip_11 [[position]]
, constant Globals& g [[buffer(1)]]
) {
    const Surface s_4 = { clip_11, varyings_15.p, varyings_15.n, varyings_15.paint, varyings_15.local, varyings_15.part, varyings_15.occlusion };
    metal::float2 corner_2 = metal::sign(metal::float3(s_4.local).xz);
    metal::float2 q_30 = metal::float3(s_4.local).xz - (corner_2 * metal::float2(1.88, 1.52));
    float r_17 = metal::length(q_30);
    float _e13 = metal::fwidth(r_17);
    float edge_15 = metal::max(0.006, _e13);
    float disk = metal::smoothstep(0.08, 0.12, r_17) * (1.0 - metal::smoothstep(1.21 - edge_15, 1.21 + edge_15, r_17));
    float _e32 = g.eye.w;
    float phase_5 = (((corner_2.x * corner_2.y) * ((_e32 * 28.0) + 0.48)) + (corner_2.x * 0.71)) + (corner_2.y * 0.32);
    metal::float2 _e51 = rotate(q_30, -(phase_5) - ((0.12 * r_17) * r_17));
    float blade = metal::abs(_e51.y);
    float width_3 = 0.078 + (0.32 * r_17);
    float sweep_1 = 1.0 - metal::smoothstep(0.06, width_3, blade);
    float paint_2 = metal::smoothstep(1.09, 1.115, r_17) * (1.0 - metal::smoothstep(1.15, 1.18, r_17));
    metal::float3 col_3 = metal::mix(metal::float3(0.018, 0.024, 0.031), metal::float3(0.87, 0.34, 0.027), paint_2);
    float alpha_5 = disk * ((0.058 + (0.34 * sweep_1)) + (0.11 * (1.0 - metal::smoothstep(0.12, 0.38, r_17))));
    float _e97 = g.sun.w;
    bool _e102 = at_night(g);
    metal::float4 _e106 = tonemap(col_3 * (!(_e102) ? (0.52 + (0.45 * _e97)) : 0.04));
    return rotor_fsOutput { metal::float4(_e106.xyz, alpha_5) };
}


struct district_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::int4 type_normal [[attribute(1)]];
    float u [[attribute(2)]];
    metal::int2 vw [[attribute(3)]];
    float info [[attribute(4)]];
};
struct district_vsOutput {
    metal::float4 member_16 [[position]];
};
vertex district_vsOutput district_vs(
  district_vsInput varyings_16 [[stage_in]]
, constant Globals& g [[buffer(1)]]
) {
    const Survey v_4 = { varyings_16.p, varyings_16.type_normal, varyings_16.u, {}, varyings_16.vw, varyings_16.info };
    metal::float4x4 _e3 = g.district;
    metal::float4 _e7 = g.origin;
    return district_vsOutput { _e3 * metal::float4(v_4.p - _e7.xyz, 1.0) };
}


struct ridge_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::int4 type_normal [[attribute(1)]];
    float u [[attribute(2)]];
    metal::int2 vw [[attribute(3)]];
    float info [[attribute(4)]];
};
struct ridge_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex ridge_vsOutput ridge_vs(
  ridge_vsInput varyings_17 [[stage_in]]
, constant Globals& g [[buffer(1)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
) {
    const Survey input_1 = { varyings_17.p, varyings_17.type_normal, varyings_17.u, {}, varyings_17.vw, varyings_17.info };
    MeshIn _e1 = unpack_survey(input_1);
    metal::float4 _e5 = g.origin;
    metal::float3 p_81 = _e1.p - _e5.xyz;
    float _e16 = g.sun.w;
    float _e20 = periodShade(_e1.p, (_e16 > 0.5) ? _e1.c.x : _e1.c.y, g, repeat_samp, ridge_mask);
    bool _e22 = no_direct_sun(g);
    metal::float4 painted = metal::float4(0.0, 0.0, 0.0, _e22 ? 0.0 : _e20);
    metal::float4x4 _e30 = g.vp;
    const auto _tmp = Surface {_e30 * metal::float4(p_81, 1.0), p_81, _e1.n, painted, _e1.p, 0.0, metal::float2(0.0)};
    return ridge_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct ridge_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct ridge_fsOutput {
    metal::float4 member_18 [[color(0)]];
};
fragment ridge_fsOutput ridge_fs(
  ridge_fsInput varyings_18 [[stage_in]]
, metal::float4 clip_12 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, device type_15 const& blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_5 = { clip_12, varyings_18.p, varyings_18.n, varyings_18.paint, varyings_18.local, varyings_18.part, varyings_18.occlusion };
    metal::float4 _e1 = hills(s_5, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
    return ridge_fsOutput { _e1 };
}


struct mirror_ridge_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct mirror_ridge_fsOutput {
    metal::float4 member_19 [[color(0)]];
};
fragment mirror_ridge_fsOutput mirror_ridge_fs(
  mirror_ridge_fsInput varyings_19 [[stage_in]]
, metal::float4 clip_13 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, device type_15 const& blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_6 = { clip_13, varyings_19.p, varyings_19.n, varyings_19.paint, varyings_19.local, varyings_19.part, varyings_19.occlusion };
    if (s_6.local[1] < 0.0) {
        metal::discard_fragment();
    }
    metal::float4 _e5 = hills(s_6, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
    return mirror_ridge_fsOutput { _e5 };
}


struct settlement_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::int4 type_normal [[attribute(1)]];
    float u [[attribute(2)]];
    metal::int2 vw [[attribute(3)]];
    float info [[attribute(4)]];
};
struct settlement_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex settlement_vsOutput settlement_vs(
  settlement_vsInput varyings_20 [[stage_in]]
, constant Globals& g [[buffer(1)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device type_15 const& blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Survey input_2 = { varyings_20.p, varyings_20.type_normal, varyings_20.u, {}, varyings_20.vw, varyings_20.info };
    MeshIn _e1 = unpack_survey(input_2);
    Surface _e2 = place(_e1, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    const auto _tmp = _e2;
    return settlement_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct land_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::float3 n [[attribute(1)]];
    metal::float4 c [[attribute(2)]];
    float part [[attribute(3)]];
};
struct land_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex land_vsOutput land_vs(
  land_vsInput varyings_21 [[stage_in]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
) {
    const MeshIn v_5 = { varyings_21.p, varyings_21.n, varyings_21.c, varyings_21.part };
    metal::float4 _e4 = g.origin;
    metal::float3 p_82 = v_5.p - _e4.xyz;
    metal::float3 _e9 = terrain_irradiance(v_5.p, v_5.n, g, noise_tex, repeat_samp, height_tex);
    float _e12 = grove_occlusion(v_5.c, v_5.p, g, repeat_samp, ridge_mask);
    metal::float4 payload_1 = metal::float4(_e9, _e12);
    metal::float4x4 _e16 = g.vp;
    const auto _tmp = Surface {_e16 * metal::float4(p_82, 1.0), p_82, v_5.n, payload_1, v_5.p, 0.0, metal::float2(0.0)};
    return land_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct mirror_land_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct mirror_land_fsOutput {
    metal::float4 member_22 [[color(0)]];
};
fragment mirror_land_fsOutput mirror_land_fs(
  mirror_land_fsInput varyings_22 [[stage_in]]
, metal::float4 clip_14 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, device type_15 const& vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device type_15 const& blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_7 = { clip_14, varyings_22.p, varyings_22.n, varyings_22.paint, varyings_22.local, varyings_22.part, varyings_22.occlusion };
    float _e6 = g.origin.y;
    float _e13 = g.optics.x;
    if (((s_7.p.y + _e6) < 0.0) || ((_e13 > 0.5) && (s_7.part >= 91.0))) {
        metal::discard_fragment();
    }
    metal::float4 _e21 = landscape(s_7, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return mirror_land_fsOutput { _e21 };
}


struct land_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct land_fsOutput {
    metal::float4 member_23 [[color(0)]];
};
fragment land_fsOutput land_fs(
  land_fsInput varyings_23 [[stage_in]]
, metal::float4 clip_15 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, device type_15 const& vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device type_15 const& blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_8 = { clip_15, varyings_23.p, varyings_23.n, varyings_23.paint, varyings_23.local, varyings_23.part, varyings_23.occlusion };
    metal::float4 _e1 = landscape(s_8, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return land_fsOutput { _e1 };
}


struct sea_vsInput {
};
struct sea_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex sea_vsOutput sea_vs(
  uint i_3 [[vertex_id]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device type_15 const& blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    float eclipse = 0.0;
    metal::float2 uv_31 = (metal::float2(static_cast<float>(i_3 % 385u), static_cast<float>(i_3 / 385u)) / metal::float2(192.0)) - metal::float2(1.0);
    float _e15 = grid_axis(uv_31.x);
    float _e17 = grid_axis(uv_31.y);
    metal::float4 _e21 = g.eye;
    metal::float2 xz_8 = metal::float2(_e15, _e17) + _e21.xz;
    metal::float4 _e26 = g.origin;
    metal::float2 xy_2 = xz_8 + _e26.xz;
    metal::float4 _e31 = g.eye;
    float d_19 = metal::length(xz_8 - _e31.xz);
    metal::float3 _e35 = ocean(xy_2, d_19, g);
    float _e36 = bed(xy_2, height_tex);
    float depth_7 = -(_e36);
    float _e40 = swell_depth(depth_7, g);
    float _e45 = g.origin.y;
    metal::float3 p_83 = metal::float3(xz_8.x, (_e35.x * _e40) - _e45, xz_8.y);
    metal::float3 norm_1 = metal::float3(-(_e35.y), 1.0, -(_e35.z));
    bool _e57 = no_direct_sun(g);
    if (!(_e57)) {
        float _e63 = water_shadow(metal::float3(xy_2.x, 0.0, xy_2.y), g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
        eclipse = _e63;
    }
    metal::float4x4 _e66 = g.vp;
    float _e76 = eclipse;
    float _e81 = sun_visibility(metal::float3(xy_2.x, 0.0, xy_2.y), g, noise_tex, repeat_samp);
    const auto _tmp = Surface {_e66 * metal::float4(p_83, 1.0), p_83, norm_1, metal::float4(depth_7, 0.0, 0.0, 0.0), metal::float3(xy_2, _e35.x), 0.0, metal::float2(_e76, _e81)};
    return sea_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct sea_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct sea_fsOutput {
    metal::float4 member_25 [[color(0)]];
};
fragment sea_fsOutput sea_fs(
  sea_fsInput varyings_25 [[stage_in]]
, metal::float4 clip_16 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, device type_15 const& vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device type_15 const& blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, metal::texture2d<float, metal::access::sample> reflected [[texture(8)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_9 = { clip_16, varyings_25.p, varyings_25.n, varyings_25.paint, varyings_25.local, varyings_25.part, varyings_25.occlusion };
    metal::float2 rough = metal::float2(0.0);
    metal::float2 shortwave = metal::float2(0.0);
    metal::float3 distant = metal::float3(0.0);
    metal::float2 catspaw = metal::float2(0.0);
    float depth = {};
    float kelp = 0.0;
    float sand = 0.0;
    metal::float3 bottom = {};
    float reef = 0.0;
    float vis_1 = 0.0;
    metal::float3 body = {};
    metal::float3 whitecap = {};
    float specular = {};
    metal::float3 mirrorTint = metal::float3(0.71, 0.84, 0.91);
    metal::float3 c_2 = {};
    metal::float3 reflection = metal::float3(0.0);
    float blocked = 0.0;
    float lace = 0.0;
    float foam = {};
    float coverage = 0.0;
    metal::float3 value = {};
    metal::float2 xz_9 = metal::float3(s_9.local).xy;
    metal::float4 _e5 = g.eye;
    metal::float3 v_39 = metal::normalize(_e5.xyz - s_9.p);
    metal::float4 _e12 = g.eye;
    metal::float3 ray_15 = _e12.xyz - s_9.p;
    float dist_17 = metal::length(ray_15);
    float aerial = metal::smoothstep(0.14, 0.42, v_39.y) * metal::smoothstep(150.0, 430.0, dist_17);
    float steady = 1.0 - (0.55 * metal::smoothstep(1200.0, 5200.0, dist_17));
    metal::float4 _e36 = g.eye;
    float _e40 = swell_fade(metal::length(s_9.p.xz - _e36.xz));
    float _e43 = swell_depth(s_9.paint.x, g);
    bool _e48 = period_has(PERIOD_STRONG_WAVES, g);
    float swellAmp = (_e40 * _e43) * (_e48 ? 1.38 : 1.0);
    float swellSq = swellAmp * swellAmp;
    float _e58 = g.eye.w;
    metal::float2 drift_2 = metal::float2(-0.737, 0.166) * _e58;
    float _e62 = fbm(xz_9 * 0.023, noise_tex, repeat_samp);
    metal::float2 w_4 = (xz_9 + drift_2) + (metal::float2(0.31, 0.51) * _e62);
    metal::float2 _e70 = rotate(xz_9, 0.78);
    metal::float2 u_17 = _e70 - (drift_2 * 0.85);
    if (dist_17 < 760.0) {
        metal::float2 _e85 = gradient(w_4 / metal::float2(410.0), noise_tex, repeat_samp);
        metal::float2 _e91 = gradient(u_17 / metal::float2(173.0), noise_tex, repeat_samp);
        rough = (_e85 * 0.19) + (_e91 * 0.14);
    }
    if (dist_17 < 154.0) {
        metal::float2 _e100 = gradient(w_4 / metal::float2(62.0), noise_tex, repeat_samp);
        metal::float2 _e109 = gradient((u_17 + (drift_2 * 0.71)) / metal::float2(23.0), noise_tex, repeat_samp);
        shortwave = (_e100 * 0.091) + (_e109 * 0.054);
    }
    metal::float2 _e113 = rough;
    metal::float2 _e120 = shortwave;
    metal::float2 slope_5 = (_e113 * (1.0 - metal::smoothstep(145.0, 760.0, dist_17))) + (_e120 * (1.0 - metal::smoothstep(16.0, 154.0, dist_17)));
    if (dist_17 > 90.0) {
        metal::float3 _e133 = ocean(xz_9, dist_17, g);
        distant = _e133;
    }
    metal::float3 _e136 = distant;
    metal::float2 _e160 = gradient((xz_9 / metal::float2(3300.0)) + (drift_2 * 0.00023), noise_tex, repeat_samp);
    metal::float2 delta_5 = ((metal::mix(s_9.n.xz, -(_e136.yz), metal::smoothstep(90.0, 190.0, dist_17)) * (1.0 - metal::smoothstep(370.0, 2300.0, dist_17))) * (1.0 - (0.85 * aerial))) + ((_e160 * metal::smoothstep(150.0, 1200.0, dist_17)) * 0.055);
    metal::float2 _e169 = rotate(xz_9, 0.63);
    metal::float2 wind_2 = (_e169 * metal::float2(1.0, 3.1)) + drift_2;
    if ((dist_17 > 160.0) && (dist_17 < 8400.0)) {
        metal::float2 _e186 = gradient(wind_2 / metal::float2(2360.0), noise_tex, repeat_samp);
        metal::float2 _e192 = gradient(wind_2 / metal::float2(7400.0), noise_tex, repeat_samp);
        catspaw = (_e186 * 0.044) + (_e192 * 0.029);
    }
    float glint_3 = metal::smoothstep(160.0, 563.0, dist_17) * (1.0 - metal::smoothstep(2100.0, 8400.0, dist_17));
    metal::float2 slopes_1 = (delta_5 + (slope_5 * (0.61 + (0.23 * _e62)))) * (1.0 - (0.83 * metal::smoothstep(55.0, 690.0, dist_17)));
    metal::float2 _e220 = rotate(xz_9, 0.42);
    float _e228 = noise((_e220 * metal::float2(0.004, 0.022)) + (drift_2 * 0.003), noise_tex, repeat_samp);
    metal::float2 _e229 = catspaw;
    bool _e243 = period_has(PERIOD_STRONG_WAVES, g);
    metal::float2 chop = (slopes_1 + ((glint_3 * _e229) * ((0.37 + (1.47 * _e228)) + (0.45 * _e62)))) * (_e243 ? 1.22 : 1.0);
    metal::float3 n_37 = metal::normalize(metal::float3(chop.x, 1.0, chop.y));
    float _e252 = sat(metal::dot(n_37, v_39));
    metal::float3 r_18 = metal::reflect(-(v_39), n_37);
    metal::float4 _e257 = g.origin;
    metal::float3 _e267 = sky_from(_e257.xyz + s_9.p, metal::float3(r_18.x, metal::max(0.018, r_18.y), r_18.z), g, noise_tex, repeat_samp, twilight_map);
    metal::float4 _e270 = g.sun;
    metal::float3 light_10 = _e270.xyz;
    float _e274 = fbm(w_4 * 0.52, noise_tex, repeat_samp);
    bool _e275 = at_night(g);
    if (_e275) {
        metal::float4 _e280 = g.size;
        metal::float2 uv_32 = metal::clamp((s_9.clip.xy / _e280.xy) + ((chop * 0.065) * steady), metal::float2(0.002), metal::float2(0.998));
        float shimmer = (glint_3 * metal::pow(_e228, 4.0)) * (0.3 + _e62);
        metal::float3 _e298 = moon_water(r_18, _e252, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sea_1 = _e298 + (metal::float3(0.004, 0.006, 0.009) * shimmer);
        metal::float3 _e306 = fog(sea_1, s_9.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e307 = tonemap(_e306);
        metal::float3 surface_2 = _e307.xyz;
        float _e312 = g.atmosphere.w;
        if (_e312 <= 0.0) {
            return sea_fsOutput { metal::float4(surface_2, 1.0) };
        }
        metal::float4 _e320 = reflected.sample(repeat_samp, uv_32, metal::level(0.0));
        metal::float3 mirror = _e320.xyz;
        float highlights = metal::smoothstep(0.026, 0.31, metal::max(mirror.x, metal::max(mirror.y, mirror.z)));
        float _e333 = g.atmosphere.w;
        float _e347 = water_reflection_visibility(s_9.p, g);
        float f_10 = (_e333 * ((0.088 + (0.22 * metal::pow(1.0 - _e252, 3.0))) + (0.29 * highlights))) * _e347;
        return sea_fsOutput { metal::float4(surface_2 + ((mirror * metal::float3(0.66, 0.75, 0.82)) * f_10), 1.0) };
    }
    depth = s_9.paint.x;
    bool _e362 = period_has(PERIOD_COAST_SPRAY, g);
    float _e363 = depth;
    if ((_e362 && (_e363 < 26.0)) && (dist_17 < 1960.0)) {
        float _e370 = bed(xz_9, height_tex);
        float _e372 = depth;
        depth = metal::mix(-(_e370), _e372, metal::smoothstep(950.0, 1960.0, dist_17));
    }
    float _e379 = depth;
    float shallows = 1.0 - metal::smoothstep(2.0, 17.0, _e379);
    float _e387 = depth;
    if (_e387 < 17.0) {
        float _e396 = noise((xz_9 * 0.088) + metal::float2(0.5 * _e62), noise_tex, repeat_samp);
        kelp = _e396;
        metal::float2 _e398 = rotate(xz_9, 0.48);
        float _e408 = noise((_e398 * metal::float2(0.45, 1.6)) + metal::float2(0.1 * drift_2.y), noise_tex, repeat_samp);
        sand = _e408;
    }
    float _e419 = kelp;
    float _e420 = sand;
    bottom = metal::mix(metal::float3(0.014, 0.114, 0.105), metal::float3(0.105, 0.368, 0.34), metal::smoothstep(0.09, 0.86, _e419 + (0.24 * _e420)));
    float _e430 = g.optics.x;
    float _e433 = depth;
    float _e440 = depth;
    if ((((_e430 > 0.5) && (_e433 < 6.0)) && (dist_17 < 360.0)) && (_e440 > 0.05)) {
        float _e445 = depth;
        metal::float3 floor_1 = metal::float3(xz_9.x, -(_e445), xz_9.y);
        bool _e451 = no_direct_sun(g);
        if (!(_e451)) {
            float _e453 = detail_sun(floor_1, dist_17, g, nativeScene);
            reef = _e453;
        }
        float _e456 = reef;
        metal::float3 _e458 = bottom;
        bottom = _e458 * metal::mix(0.32, 1.0, _e456);
        if (metal::all(metal::abs(xz_9 - metal::float2(3690.0, 21584.0)) < metal::float2(44.0, 65.0))) {
            metal::float3 rayIn = metal::refract(-(v_39), n_37, 0.751);
            metal::float4 _e475 = g.origin;
            float _e479 = depth;
            Bounce _e487 = reefHit(_e475.xyz + s_9.p, rayIn, (_e479 / metal::max(0.42, -(rayIn.y))) + 0.24, g, nativeScene, surfaceColors, _buffer_sizes);
            metal::float3 waterTint = metal::exp(metal::float3(-0.48, -0.18, -0.13) * _e487.d);
            metal::float3 _e495 = bottom;
            bottom = metal::mix(_e495, _e487.rgb * waterTint, _e487.weight * (1.0 - metal::smoothstep(165.0, 360.0, dist_17)));
        }
    }
    float _e510 = noise(xz_9 * 0.003, noise_tex, repeat_samp);
    float shelf_2 = metal::smoothstep(0.29, 0.83, _e510 + (0.17 * (_e62 - 0.5)));
    metal::float3 basin = metal::mix(metal::float3(0.004, 0.035, 0.048), metal::float3(0.011, 0.062, 0.066), shelf_2);
    metal::float3 _e526 = bottom;
    metal::float3 absorb = metal::mix(basin, _e526 * metal::float3(0.87, 0.77, 0.63), shallows);
    float fres = 0.022 + (0.955 * metal::pow(1.0 - _e252, 4.35));
    float crest_1 = metal::mix(metal::smoothstep(-0.22, 0.92, s_9.local[2]), 0.097 + ((0.336 * swellSq) / (swellSq + 0.4)), aerial);
    bool _e554 = no_direct_sun(g);
    float _e562 = sat(metal::dot(v_39, -(light_10)));
    metal::float3 scattering = (metal::float3(0.005, 0.087, 0.066) * crest_1) * (0.38 + (_e554 ? 0.0 : _e562));
    if (!(_e554)) {
        float _e572 = flight_sun(s_9.p, g, shadow_tex, shadow_sampler);
        vis_1 = _e572 * (1.0 - (0.97 * s_9.occlusion.x));
        float _e583 = g.optics.x;
        if (_e583 > 0.5) {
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
        if (_e605 < 24.0) {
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
    float exposure_5 = _e554 ? 1.0 : (_e620 ? _e618 : 1.0);
    float swellTone = metal::mix(_e62, 0.5, 0.55 * aerial);
    body = ((absorb * (0.54 + (0.48 * swellTone))) + (scattering * 0.74)) * metal::mix(metal::float3(0.135, 0.176, 0.24), metal::float3(1.0), direct_3);
    whitecap = metal::float3(0.784, 0.895, 0.859) * metal::mix(0.23, 1.0, direct_3);
    specular = fres;
    bool _e661 = period_has(PERIOD_LIT_WATER, g);
    if (_e661) {
        metal::float3 deep = metal::mix(metal::float3(0.016, 0.011, 0.031), metal::float3(0.037, 0.021, 0.045), shelf_2);
        float _e679 = kelp;
        float _e682 = sand;
        metal::float3 sandGlow = metal::mix(metal::float3(0.041, 0.023, 0.049), metal::float3(0.113, 0.064, 0.078), (_e679 * 0.72) + (_e682 * 0.28));
        metal::float3 through_2 = metal::float3(0.047, 0.016, 0.025) * metal::mix(metal::smoothstep(0.26, 1.95, s_9.local[2]), 0.093 * swellSq, aerial);
        body = ((metal::mix(deep, sandGlow, shallows) * (0.76 + (0.43 * swellTone))) + through_2) * metal::mix(0.34, 1.0, direct_3);
        whitecap = metal::mix(metal::float3(0.05, 0.034, 0.076), metal::float3(0.63, 0.43, 0.5), direct_3);
        specular = 0.104 + (0.855 * metal::pow(1.0 - _e252, 3.6));
        mirrorTint = metal::float3(0.92, 0.83, 0.89);
    }
    metal::float3 _e732 = body;
    float _e739 = specular;
    c_2 = metal::mix(_e732, (_e267 * (0.36 + (0.177 * swellTone))) * exposure_5, _e739);
    metal::float4 _e746 = g.size;
    metal::float2 uv_33 = s_9.clip.xy / _e746.xy;
    float _e753 = g.vp[0].x;
    float _e758 = g.vp[2].x;
    float _e765 = g.vp[0].y;
    float _e770 = g.vp[2].y;
    metal::float2 warp_1 = metal::float2(metal::dot(chop, metal::float2(_e753, _e758)), metal::dot(chop, metal::float2(_e765, _e770)));
    metal::float2 lookup = metal::clamp((uv_33 + ((warp_1 * metal::float2(0.079, 0.134)) * steady)) + metal::float2(0.0, (s_9.local[2] * 0.009) * (1.0 - aerial)), metal::float2(0.002), metal::float2(0.998));
    float _e799 = sat(metal::dot(r_18, light_10));
    float shine = _e554 ? 0.0 : _e799;
    float _e807 = g.atmosphere.w;
    if (_e807 > 0.0) {
        metal::float4 mirror_1 = reflected.sample(repeat_samp, lookup, metal::level(0.0));
        metal::float2 smudge = metal::float2(0.0005, 0.0018 + (0.0017 * _e62));
        metal::float4 _e824 = reflected.sample(repeat_samp, lookup + smudge, metal::level(0.0));
        metal::float4 _e829 = reflected.sample(repeat_samp, lookup - smudge, metal::level(0.0));
        metal::float4 blur_3 = 0.5 * (_e824 + _e829);
        metal::float4 mixed = metal::mix(mirror_1, blur_3, 0.61 * glint_3);
        reflection = mixed.xyz;
        float _e840 = g.atmosphere.w;
        float _e842 = sat(mixed.w);
        blocked = _e840 * _e842;
    }
    float sunpath = (glint_3 * (0.12 + (0.88 * _e228))) * (0.38 + (0.62 * _e62));
    metal::float3 _e854 = sunColor(g);
    float _e856 = blocked;
    float _e863 = vis_1;
    bool _e866 = period_has(PERIOD_LIT_WATER, g);
    metal::float3 _e890 = c_2;
    c_2 = _e890 + ((((_e854 * direct_3) * (1.0 - _e856)) * (_e866 ? metal::smoothstep(0.04, 0.46, _e863) : 1.0)) * (((((metal::pow(shine, 41.0) * 0.22) * sunpath) + (metal::pow(shine, 210.0) * 0.63)) + (metal::pow(shine, 950.0) * 4.78)) + (metal::pow(shine, 5500.0) * 14.0)));
    float _e892 = depth;
    float _e898 = g.eye.w;
    float _e902 = kelp;
    float phase_6 = (((_e892 * 0.57) + (_e898 * 0.315)) + (_e902 * 0.44)) + (0.74 * _e62);
    float front_1 = metal::fract(phase_6);
    float _e912 = depth;
    if (_e912 < 4.33) {
        float _e920 = noise((xz_9 + (drift_2 * 0.46)) * 0.62, noise_tex, repeat_samp);
        lace = _e920;
    }
    float _e925 = lace;
    float foamline = 1.0 - metal::smoothstep(0.045, 0.165, metal::abs((front_1 - 0.58) + (0.134 * (_e925 - 0.5))));
    float sheet = metal::smoothstep(0.12, 0.49, front_1) * (1.0 - metal::smoothstep(0.52, 0.76, front_1));
    float _e946 = depth;
    float _e956 = lace;
    float surf = (1.0 - metal::smoothstep(0.88, 4.33, _e946)) * ((0.065 + (foamline * 0.89)) + ((sheet * 0.54) * _e956));
    float _e962 = sand;
    float swash = ((shallows * metal::smoothstep(0.54, 0.92, _e962)) * metal::smoothstep(0.21, 0.62, _e274)) * 0.22;
    float breaking_1 = (metal::smoothstep(0.88, 1.55, s_9.local[2] + (0.136 * _e62)) * metal::smoothstep(0.54, 0.85, _e274)) * 0.62;
    float _e999 = sat(swash + (((surf + (breaking_1 * (1.0 - metal::smoothstep(56.0, 206.0, dist_17)))) * metal::smoothstep(0.26, 0.66, _e274)) * 1.23));
    foam = _e999;
    bool _e1002 = period_has(PERIOD_COAST_SPRAY, g);
    if (_e1002) {
        foam = ((metal::smoothstep(1.28, 2.25, s_9.local[2] + (0.17 * _e62)) * metal::smoothstep(0.38, 0.79, _e274)) * 0.55) * (1.0 - metal::smoothstep(150.0, 620.0, dist_17));
        float _e1023 = depth;
        if ((_e1023 < 7.6) && (dist_17 < 1960.0)) {
            float _e1029 = foam;
            float _e1030 = depth;
            float _e1032 = shore_wash(xz_9, _e1030, dist_17, 0.0, _e274, g, noise_tex, repeat_samp);
            foam = metal::max(_e1029, _e1032);
        }
    }
    metal::float3 _e1034 = c_2;
    metal::float3 _e1035 = whitecap;
    float _e1036 = foam;
    c_2 = metal::mix(_e1034, _e1035, _e1036);
    float _e1043 = g.optics.x;
    if ((_e1043 > 0.5) && (dist_17 < 3900.0)) {
        metal::float2 slopeRT = metal::mix((delta_5 * 0.44) + (chop * 0.16), chop, metal::smoothstep(62.0, 240.0, dist_17));
        metal::float3 rayRT = metal::reflect(-(v_39), metal::normalize(metal::float3(slopeRT.x, 1.0, slopeRT.y)));
        metal::float4 _e1067 = g.origin;
        Bounce _e1079 = scene_ray((_e1067.xyz + s_9.p) + metal::float3(0.0, 0.035, 0.0), rayRT, dist_17 * 0.001, dist_17, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        coverage = _e1079.weight * (1.0 - metal::smoothstep(2350.0, 3900.0, dist_17));
        float _e1093 = sat(metal::dot(v_39, metal::normalize(metal::float3(slopeRT.x, 1.0, slopeRT.y))));
        float spec_2 = 0.042 + (0.91 * metal::pow(1.0 - _e1093, 3.8));
        metal::float3 _e1102 = body;
        metal::float3 _e1109 = mirrorTint;
        bool _e1111 = period_has(PERIOD_LIT_WATER, g);
        float _e1114 = specular;
        bool _e1116 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 bounce_1 = metal::mix(_e1102, (_e1079.rgb * exposure_5) * (_e1111 ? _e1109 : metal::float3(0.77, 0.88, 0.94)), _e1116 ? _e1114 : spec_2);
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
    if (_e1133 && (off_1 > 23500.0)) {
        metal::float3 rd_13 = -(v_39);
        float _e1141 = g.atmosphere.x;
        float _e1147 = g.climate.x;
        if ((_e1141 <= 0.0) && (_e1147 == 0.0)) {
            metal::float4 _e1153 = g.origin;
            metal::float4 _e1157 = g.eye;
            metal::float3 eye_11 = _e1153.xyz + _e1157.xyz;
            float veil_1 = (1.0 - metal::smoothstep(0.0, 0.046, metal::abs(rd_13.y))) * metal::exp(-(metal::max(0.0, eye_11.y)) * 0.00144);
            metal::float3 _e1175 = twilight_distance(rd_13, eye_11, g, noise_tex, repeat_samp, twilight_map);
            metal::float3 _e1176 = marine_scatter(rd_13, g);
            metal::float3 far_3 = metal::mix(_e1175, _e1176, 0.24 * veil_1);
            metal::float3 _e1180 = value;
            metal::float4 _e1181 = tonemap(far_3);
            value = metal::mix(_e1180, _e1181.xyz, metal::smoothstep(23500.0, 34500.0, off_1));
        }
    }
    float _e1199 = g.optics.x;
    float baseReflect = (_e1199 > 0.5) ? metal::mix(0.062, 0.19, metal::smoothstep(0.18, 0.84, 1.0 - _e252)) : 0.163;
    float _e1203 = coverage;
    float _e1207 = water_reflection_visibility(s_9.p, g);
    float _e1212 = g.atmosphere.w;
    float _e1217 = foam;
    float _e1226 = blocked;
    float _e1233 = sat(((baseReflect + (0.72 * fres)) * (1.0 - _e1217)) * (1.0 - ((0.75 * metal::smoothstep(0.967, 0.999, shine)) * (1.0 - _e1226))));
    float factor = (((1.0 - _e1203) * _e1207) * _e1212) * _e1233;
    metal::float3 _e1235 = value;
    metal::float3 _e1236 = reflection;
    metal::float3 _e1237 = mirrorTint;
    return sea_fsOutput { metal::float4(metal::mix(_e1235, (_e1236 * _e1237) * metal::sqrt(exposure_5), factor), 1.0) };
}


struct traffic_vsInput {
    metal::float3 xyz [[attribute(0)]];
    metal::float3 normal [[attribute(1)]];
    metal::float4 coat [[attribute(2)]];
    metal::float3 center [[attribute(3)]];
    metal::float4 q_1 [[attribute(4)]];
    metal::float3 tint [[attribute(5)]];
};
struct traffic_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex traffic_vsOutput traffic_vs(
  traffic_vsInput varyings_26 [[stage_in]]
, constant Globals& g [[buffer(1)]]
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
    float scale_4 = 1.0 - metal::smoothstep(1100.0, 1350.0, metal::distance(anchor, _e15.xyz));
    metal::float3 _e21 = car_rot(q_1, xyz);
    metal::float3 p_84 = anchor + (_e21 * scale_4);
    metal::float3 paint_3 = (coat.w > 0.5) ? coat.xyz : (coat.xyz * tint);
    metal::float4x4 _e33 = g.vp;
    metal::float3 _e37 = car_rot(q_1, normal);
    const auto _tmp = Surface {_e33 * metal::float4(p_84, 1.0), p_84, _e37, metal::float4(paint_3, coat.w), xyz, 0.0, metal::float2(0.0)};
    return traffic_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct traffic_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct traffic_fsOutput {
    metal::float4 member_27 [[color(0)]];
};
fragment traffic_fsOutput traffic_fs(
  traffic_fsInput varyings_27 [[stage_in]]
, metal::float4 clip_17 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, device type_15 const& blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_10 = { clip_17, varyings_27.p, varyings_27.n, varyings_27.paint, varyings_27.local, varyings_27.part, varyings_27.occlusion };
    float direct = 0.0;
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
        if (_e27 > 0.5) {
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
    c_3 = s_10.paint.xyz * ((metal::float3(0.34, 0.39, 0.45) + metal::float3(0.14 * n_38.y)) + ((_e79 * 0.86) * sun_11));
    if ((kind < 0.5) || (metal::abs(kind - 2.0) < 0.5)) {
        float gloss_2 = (kind > 1.0) ? 0.29 : 0.052;
        float _e112 = sat(0.45 + (0.72 * ray_16.y));
        metal::float3 _e115 = c_3;
        c_3 = _e115 + (metal::mix(metal::float3(0.12, 0.16, 0.21), metal::float3(0.51, 0.69, 0.89), _e112) * gloss_2);
        metal::float3 _e117 = sunColor(g);
        float _e118 = direct;
        metal::float4 _e124 = g.sun;
        float _e127 = sat(metal::dot(ray_16, _e124.xyz));
        metal::float3 _e131 = c_3;
        c_3 = _e131 + (((_e117 * _e118) * 0.67) * metal::pow(_e127, 48.0));
    }
    bool _e133 = at_night(g);
    if (_e133) {
        metal::float4 _e143 = g.origin;
        metal::float3 _e146 = street_lux(s_10.p + _e143.xyz, n_38, blocks, _buffer_sizes);
        c_3 = s_10.paint.xyz * (metal::float3(0.003, 0.005, 0.009) + _e146);
        if (kind > 2.5) {
            c_3 = (s_10.local[2] > 0.0) ? metal::float3(3.6, 3.15, 2.28) : metal::float3(3.8, 0.013, 0.003);
        }
    } else {
        if (kind > 2.5) {
            float _e173 = g.sun.w;
            metal::float3 _e176 = c_3;
            c_3 = _e176 + (s_10.paint.xyz * metal::mix(2.4, 0.37, _e173));
        }
    }
    metal::float3 _e178 = c_3;
    metal::float3 _e180 = fog(_e178, s_10.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e181 = tonemap(_e180);
    return traffic_fsOutput { _e181 };
}


struct headlights_vsInput {
    metal::float3 center_1 [[attribute(0)]];
    metal::float4 q_2 [[attribute(1)]];
    metal::float3 tint_1 [[attribute(2)]];
    float nose [[attribute(3)]];
};
struct headlights_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex headlights_vsOutput headlights_vs(
  headlights_vsInput varyings_28 [[stage_in]]
, uint vid [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    const auto center_1 = varyings_28.center_1;
    const auto q_2 = varyings_28.q_2;
    const auto tint_1 = varyings_28.tint_1;
    const auto nose = varyings_28.nose;
    metal::float3 local = {};
    type_17 corner_3 = type_17 {metal::float2(-1.0, 0.0), metal::float2(1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 1.0)};
    uint i_22 = vid / 6u;
    metal::float2 uv_34 = corner_3.inner[vid % 6u];
    metal::float4 _e31 = g.origin;
    metal::float3 anchor_1 = center_1 - _e31.xyz;
    metal::float4 _e36 = g.eye;
    float dist_18 = metal::distance(anchor_1, _e36.xyz);
    bool front_2 = i_22 < 3u;
    float side_11 = ((i_22 % 2u) == 0u) ? 1.0 : -1.0;
    float sign_z = front_2 ? 1.0 : -1.0;
    float scale_5 = 1.0 - metal::smoothstep(1100.0, 1350.0, dist_18);
    float width_4 = (nose > 2.64) ? 0.94 : 0.73;
    float height_3 = (nose > 2.64) ? 0.9 : 0.65;
    float radius_6 = metal::clamp(0.32 + (dist_18 * 0.0016), 0.32, 0.66);
    local = metal::float3((side_11 * width_4) + (corner_3.inner[vid % 6u].x * radius_6), height_3 + (((corner_3.inner[vid % 6u].y - 0.5) * radius_6) * 1.58), sign_z * (nose + 0.055));
    if (i_22 == 0u) {
        local = metal::float3((1.25 + (corner_3.inner[vid % 6u].y * 2.6)) * corner_3.inner[vid % 6u].x, 0.11, nose + (corner_3.inner[vid % 6u].y * 16.0));
    }
    metal::float3 _e104 = local;
    metal::float3 _e105 = car_rot(q_2, _e104);
    metal::float3 p_85 = anchor_1 + (_e105 * scale_5);
    metal::float3 _e111 = car_rot(q_2, metal::float3(0.0, 0.0, sign_z));
    metal::float4 _e114 = g.eye;
    float facing_2 = metal::dot(_e111, metal::normalize(_e114.xyz - anchor_1));
    metal::float3 glow_2 = front_2 ? metal::float3(1.0, 0.928, 0.767) : metal::float3(1.0, 0.025, 0.008);
    metal::float4x4 _e130 = g.vp;
    const auto _tmp = Surface {_e130 * metal::float4(p_85, 1.0), p_85, metal::float3(0.0, 1.0, 0.0), metal::float4(glow_2, scale_5), metal::float3(uv_34, facing_2), static_cast<float>(i_22), metal::float2(dist_18, width_4)};
    return headlights_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct headlights_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct headlights_fsOutput {
    metal::float4 member_29 [[color(0)]];
};
fragment headlights_fsOutput headlights_fs(
  headlights_fsInput varyings_29 [[stage_in]]
, metal::float4 clip_18 [[position]]
) {
    const Surface s_11 = { clip_18, varyings_29.p, varyings_29.n, varyings_29.paint, varyings_29.local, varyings_29.part, varyings_29.occlusion };
    float a_1 = 0.0;
    metal::float2 uv_35 = metal::float3(s_11.local).xy;
    if (s_11.part < 0.5) {
        float spread_1 = 0.34 + (1.56 * uv_35.y);
        float x_9 = (1.25 + (uv_35.y * 2.6)) * metal::abs(uv_35.x);
        float _e25 = sq((x_9 - s_11.occlusion.y) / spread_1);
        float lobes = metal::exp(-(_e25));
        a_1 = ((0.52 * lobes) * (1.0 - metal::smoothstep(0.02, 1.0, uv_35.y))) * metal::smoothstep(0.0, 0.08, uv_35.y);
        float _e49 = a_1;
        a_1 = _e49 * (1.0 - metal::smoothstep(500.0, 950.0, s_11.occlusion.x));
    } else {
        float d_20 = metal::length(metal::float2(uv_35.x, (uv_35.y * 2.0) - 1.0));
        a_1 = (1.0 - metal::smoothstep(0.41, 1.0, d_20)) * metal::smoothstep(-0.02, 0.24, s_11.local[2]);
    }
    float _e72 = a_1;
    float _e73 = sat(_e72);
    return headlights_fsOutput { metal::float4(s_11.paint.xyz, _e73 * s_11.paint.w) };
}


struct spray_vsInput {
    metal::float4 anchor [[attribute(0)]];
    metal::float4 track [[attribute(1)]];
    metal::float4 flow [[attribute(2)]];
};
struct spray_vsOutput {
    metal::float4 pos [[position]];
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float4 tint [[user(loc1), center_perspective]];
    metal::float2 brush [[user(loc2), center_perspective]];
};
vertex spray_vsOutput spray_vs(
  spray_vsInput varyings_30 [[stage_in]]
, uint vid_1 [[vertex_id]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const TrailIn v_6 = { varyings_30.anchor, varyings_30.track, varyings_30.flow };
    float height = {};
    float side = {};
    float alpha = {};
    metal::float2 dim = {};
    float spin = {};
    float detail = 1.0;
    if (v_6.anchor.w < 0.0) {
        Particle _e6 = shore_spray(v_6, vid_1, g, noise_tex, repeat_samp);
        const auto _tmp = _e6;
        return spray_vsOutput { _tmp.pos, _tmp.uv, _tmp.tint, _tmp.brush };
    }
    uint id_7 = vid_1 / 6u;
    float sign_x_1 = ((id_7 % 2u) == 1u) ? 1.0 : -1.0;
    float k_16 = (sign_x_1 > 0.0) ? v_6.flow.y : v_6.flow.x;
    uint j_5 = id_7 / 2u;
    float seed_4 = static_cast<float>(((static_cast<uint>(v_6.anchor.w) * 73u) + (id_7 * 179u)) % 1021u);
    float _e36 = hash(seed_4);
    float _e39 = hash(seed_4 + 1.3);
    float _e42 = hash(seed_4 + 3.7);
    float _e45 = hash(seed_4 + 7.0);
    float _e50 = g.eye.w;
    float time = metal::max(0.0, _e50 - v_6.track.w);
    metal::float2 u_18 = metal::float2(-(v_6.track.y), v_6.track.x);
    float _e63 = sat(k_16 * 1.38);
    float power_2 = metal::sqrt(_e63);
    float fade_4 = metal::smoothstep(0.0, 0.026, time);
    float speed_1 = metal::clamp(v_6.track.z / 250.0, 0.55, 1.47);
    float age = time * (0.91 + (0.21 * _e36));
    float phase_7 = v_6.anchor.w;
    float burst = (0.84 + (0.32 * metal::sin((phase_7 * 0.373) + (sign_x_1 * 2.4)))) + (0.22 * metal::cos((phase_7 * 0.807) - (sign_x_1 * 0.5)));
    float radius_7 = ((1.46 + (2.6 * burst)) + (0.89 * metal::sin(phase_7 * 2.81))) + ((((4.0 + (39.0 * power_2)) * speed_1) * age) / (1.0 + (age * 1.56)));
    float peak = ((metal::pow(age, 0.78) * metal::exp(-(age) * 3.94)) * power_2) * burst;
    height = (peak * (16.0 + (13.0 * _e36))) * v_6.flow.w;
    side = ((radius_7 * (0.67 + (0.56 * _e42))) + (0.9 * _e39)) + ((metal::sin((11.0 * age) + (2.7 * _e42)) * peak) * 10.0);
    alpha = (fade_4 * k_16) * 1.26;
    dim = metal::float2(1.0 + (age * 2.5));
    spin = _e36 * 3.0;
    if (j_5 < 8u) {
        float curve_1 = (0.12 + (1.72 * _e42)) + (age * 2.64);
        side = (radius_7 + (0.85 * _e39)) + ((peak * 16.0) * metal::sin(curve_1));
        height = (((peak * 24.0) * (1.0 - metal::cos(curve_1))) * v_6.flow.w) + 0.15;
        dim = metal::float2(0.97 + (age * 2.75), 0.67 + (age * 3.72));
        float _e219 = alpha;
        alpha = _e219 * (0.58 * (1.0 - metal::smoothstep(0.08, 0.46, age)));
        spin = sign_x_1 * (0.8 - curve_1);
    } else {
        if (j_5 < 29u) {
            float t_12 = age * (0.8 + (0.42 * _e42));
            side = ((1.6 + (burst * 2.28)) + (_e42 * 2.11)) + (((t_12 * (12.0 + (53.0 * _e39))) * power_2) / (1.0 + (t_12 * 1.04)));
            height = ((((t_12 * (6.0 + (_e36 * 42.0))) * power_2) * v_6.flow.w) - ((8.5 * t_12) * t_12)) / (1.0 + (t_12 * 2.2));
            float _e274 = sat(t_12);
            dim = metal::float2(0.017 + (0.067 * _e45), 0.031 + ((0.22 * _e45) * (1.0 - _e274)));
            spin = -(sign_x_1) * (0.42 + (1.31 * _e39));
            float _e294 = alpha;
            alpha = _e294 * (1.91 * (1.0 - metal::smoothstep(0.22, 0.95, age)));
            detail = 0.0;
        } else {
            float _e297 = height;
            float _e311 = g.climate.x;
            height = ((0.31 + (_e297 * 0.83)) + ((4.41 * _e39) * age)) + (metal::pow(age, 1.32) * (0.44 + (0.55 * _e311)));
            float _e323 = side;
            side = _e323 + (age * ((4.0 * _e45) - 2.0));
            dim = metal::float2(1.23 + (age * 4.85), 1.2 + (age * 3.0));
            float _e346 = alpha;
            alpha = _e346 * ((0.21 * (1.0 - metal::smoothstep(0.065, 2.35, age))) * metal::exp(-(age) * 1.74));
        }
    }
    float _e361 = side;
    metal::float2 drift_3 = (v_6.track.xy * (((_e42 * 5.6) - 2.8) + (age * (7.0 + (5.0 * _e45))))) + (u_18 * ((_e361 * sign_x_1) + ((v_6.flow.z * age) * 8.0)));
    float sail = (j_5 >= 29u) ? 0.88 : 0.14;
    float _e384 = g.climate.x;
    metal::float2 breeze = (((metal::float2(1.0, -0.47) * age) * age) * (0.84 + (2.4 * _e384))) * sail;
    metal::float2 local_10 = drift_3 + breeze;
    float _e395 = height;
    metal::float3 p_86 = v_6.anchor.xyz + metal::float3(local_10.x, _e395 + ((_e36 - 0.5) * 0.63), local_10.y);
    float _e404 = alpha;
    float _e407 = height;
    if (((_e404 < 0.001) || (_e407 < -0.3)) || (age > 2.44)) {
        alpha = 0.0;
        dim = metal::float2(0.0);
    }
    metal::float2 _e419 = corner(vid_1 % 6u);
    metal::float2 _e420 = dim;
    float _e421 = spin;
    float _e430 = height;
    float _e433 = sat(_e430 * 0.15);
    bool _e437 = at_night(g);
    float _e440 = alpha;
    float _e442 = detail;
    Particle _e446 = billboard(p_86, _e419, _e420, _e421, metal::float4(metal::mix(metal::float3(0.633, 0.77, 0.89), metal::float3(0.99, 0.933, 0.806), _e433) * (_e437 ? 0.073 : 1.0), _e440), metal::float2(_e442, _e42 * 27.0), g);
    const auto _tmp = _e446;
    return spray_vsOutput { _tmp.pos, _tmp.uv, _tmp.tint, _tmp.brush };
}


struct plume_vsInput {
};
struct plume_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 q [[user(loc0), center_perspective]];
    metal::float3 eye [[user(loc1), center_perspective]];
    float side [[user(loc2), center_perspective]];
};
vertex plume_vsOutput plume_vs(
  uint vid_2 [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    metal::float3 q_3 = {};
    metal::float4 clip = {};
    float side_12 = (vid_2 >= 36u) ? 1.0 : -1.0;
    uint face_1 = (vid_2 / 6u) % 6u;
    uint axis_4 = face_1 / 2u;
    float sign_dir = ((face_1 % 2u) == 1u) ? 1.0 : -1.0;
    metal::float3 _e19 = flame_extent(g);
    metal::float3 center_10 = metal::float3(0.0, 0.0, _e19.z);
    metal::float3 _e29 = arcJetTurn(metal::float3(1.0, 0.0, 0.0), side_12, 1.0, g);
    metal::float3 _e35 = arcJetTurn(metal::float3(0.0, 1.0, 0.0), side_12, 1.0, g);
    metal::float3 _e41 = arcJetTurn(metal::float3(0.0, 0.0, 1.0), side_12, 1.0, g);
    metal::float3x3 basis_2 = metal::float3x3(_e29, _e35, _e41);
    metal::float3 _e43 = arcSocket(side_12);
    metal::float3 pin_2 = _e43 + (basis_2 * metal::float3(0.0, 0.0, 0.6));
    metal::float4x4 _e53 = g.body;
    metal::float4 _e57 = g.eye;
    metal::float3 eye_12 = metal::transpose(basis_2) * ((metal::transpose(_e53) * metal::float4(_e57.xyz, 0.0)).xyz - pin_2);
    metal::float2 _e67 = corner(vid_2 % 6u);
    q_3 = center_10;
    float _e72 = q_3[axis_4];
    q_3[axis_4] = _e72 + (sign_dir * _e19[axis_4]);
    float _e86 = q_3[(axis_4 + 1u) % 3u];
    q_3[(axis_4 + 1u) % 3u] = _e86 + (_e67.x * _e19[(axis_4 + 1u) % 3u]);
    float _e100 = q_3[(axis_4 + 2u) % 3u];
    q_3[(axis_4 + 2u) % 3u] = _e100 + (_e67.y * _e19[(axis_4 + 2u) % 3u]);
    metal::float4x4 _e104 = g.body;
    metal::float3 _e105 = q_3;
    metal::float4 world_2 = _e104 * metal::float4(pin_2 + (basis_2 * _e105), 1.0);
    metal::float4x4 _e113 = g.vp;
    clip = _e113 * metal::float4(world_2.xyz, 1.0);
    if (((eye_12[axis_4] - center_10[axis_4]) * sign_dir) <= _e19[axis_4]) {
        clip = metal::float4(0.0, 0.0, -1.0, 1.0);
    }
    metal::float4 _e130 = clip;
    metal::float3 _e131 = q_3;
    const auto _tmp = Flame {_e130, _e131, eye_12, side_12};
    return plume_vsOutput { _tmp.clip, _tmp.q, _tmp.eye, _tmp.side };
}


struct plume_fsInput {
    metal::float3 q [[user(loc0), center_perspective]];
    metal::float3 eye [[user(loc1), center_perspective]];
    float side [[user(loc2), center_perspective]];
};
struct plume_fsOutput {
    metal::float4 member_32 [[color(0)]];
};
fragment plume_fsOutput plume_fs(
  plume_fsInput varyings_32 [[stage_in]]
, metal::float4 clip_19 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const Flame f_1 = { clip_19, varyings_32.q, varyings_32.eye, varyings_32.side };
    metal::float3 color_1 = metal::float3(0.0);
    int i_4 = 0;
    metal::float3 v_40 = metal::normalize(f_1.q - f_1.eye);
    metal::float3 _e5 = flame_extent(g);
    metal::float3 end_5 = (_e5 * metal::sign(v_40)) + metal::float3(0.0, 0.0, _e5.z);
    metal::float3 far_4 = metal::select(metal::float3(10000.0), (end_5 - f_1.q) / metal::select(metal::float3(1.0), v_40, metal::abs(v_40) > metal::float3(0.00001)), metal::abs(v_40) > metal::float3(0.00001));
    float segment = metal::max(0.0, metal::min(far_4.x, metal::min(far_4.y, far_4.z)));
    int samples = static_cast<int>(metal::clamp(metal::ceil(segment * 4.0), 9.0, 24.0));
    float dt_1 = segment / static_cast<float>(samples);
    float b_12 = g.power.z;
    float time_1 = g.eye.w;
    float phase_8 = (f_1.side * 2.41) + (time_1 * 8.1);
    bool loop_init_15 = true;
    while(true) {
        if (!loop_init_15) {
            int _e244 = i_4;
            i_4 = _e244 + 1;
        }
        loop_init_15 = false;
        int _e65 = i_4;
        if (_e65 < samples) {
        } else {
            break;
        }
        {
            int _e68 = i_4;
            metal::float3 p_87 = f_1.q + ((v_40 * (static_cast<float>(_e68) + 0.5)) * dt_1);
            float u_19 = p_87.z / (2.0 * _e5.z);
            float phase_z = (p_87.z * 4.3) - phase_8;
            metal::float2 bend_3 = ((metal::float2(metal::sin(phase_z * 0.53), metal::cos(phase_z * 0.77)) * u_19) * u_19) * 0.115;
            float baseRadius_1 = metal::length(p_87.xy);
            if (baseRadius_1 > 0.99) {
                continue;
            }
            float _e114 = noise3_(metal::float3(p_87.xy * 6.4, (p_87.z * 1.96) - (time_1 * 8.0)) + metal::float3(f_1.side * 6.0), noise_tex, repeat_samp);
            metal::float2 rad = (p_87.xy + bend_3) / metal::float2(0.65 - (0.225 * u_19), 0.197 + (0.2 * u_19));
            float r_19 = metal::mix(metal::max(metal::abs(rad.x), metal::abs(rad.y)), metal::length(rad), metal::smoothstep(0.0, 0.48, u_19));
            float pulse_1 = 0.72 + (0.28 * metal::cos(((p_87.z * 5.1) + (0.22 * metal::sin(phase_8))) + ((p_87.z * p_87.z) * 0.32)));
            float d_21 = r_19 + ((0.11 + (0.43 * u_19)) * (_e114 - 0.5));
            float core_1 = 1.0 - metal::smoothstep(0.07, 0.72 * pulse_1, d_21);
            float fringe_1 = 1.0 - metal::smoothstep(0.53, 1.18, d_21);
            float _e188 = noise(metal::float2((p_87.x * 14.0) + (p_87.z * 0.21), (p_87.y * 16.0) + (phase_8 * 0.41)), noise_tex, repeat_samp);
            float decay = ((1.0 - metal::smoothstep(0.04, 1.0, u_19)) * (0.39 + (0.91 * _e114))) * (0.59 + (0.82 * _e188));
            metal::float3 fire = metal::mix(metal::float3(1.0, 0.182, 0.026), metal::float3(0.59, 0.18, 0.27), metal::smoothstep(0.09, 0.72, u_19));
            float glints = 1.0 - metal::smoothstep(0.032, 0.24, metal::abs(d_21 - (0.71 * pulse_1)));
            metal::float3 light_11 = (fire * ((fringe_1 * 0.19) + ((0.24 * glints) * pulse_1))) + ((metal::float3(1.0, 0.72, 0.43) * core_1) * pulse_1);
            metal::float3 _e241 = color_1;
            color_1 = _e241 + ((light_11 * decay) * dt_1);
        }
        LOOP_IS_BOUNDED
    }
    bool _e248 = at_night(g);
    float scale_6 = _e248 ? 1.22 : 0.262;
    metal::float3 _e250 = color_1;
    return plume_fsOutput { metal::float4(metal::float3(1.0) - metal::exp((-(_e250) * b_12) * scale_6), 0.0) };
}


struct spray_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float4 tint [[user(loc1), center_perspective]];
    metal::float2 brush [[user(loc2), center_perspective]];
};
struct spray_fsOutput {
    metal::float4 member_33 [[color(0)]];
};
fragment spray_fsOutput spray_fs(
  spray_fsInput varyings_33 [[stage_in]]
, metal::float4 pos_7 [[position]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const Particle v_7 = { pos_7, varyings_33.uv, {}, varyings_33.tint, varyings_33.brush };
    float density = {};
    float r_20 = metal::dot(v_7.uv, v_7.uv);
    if (r_20 >= 1.0) {
        metal::discard_fragment();
    }
    density = (1.0 - r_20) * (1.0 - r_20);
    if (v_7.brush.x > 0.5) {
        float _e25 = fbm((v_7.uv * 4.0) + metal::float2(v_7.brush.y), noise_tex, repeat_samp);
        float _e27 = density;
        density = _e27 * metal::smoothstep(0.29, 0.78, _e25);
    }
    float _e33 = density;
    float _e35 = sat(v_7.tint.w * _e33);
    return spray_fsOutput { metal::float4(v_7.tint.xyz, _e35) };
}


struct crest_vsInput {
    metal::float4 anchor [[attribute(0)]];
    metal::float4 track [[attribute(1)]];
    metal::float4 flow [[attribute(2)]];
    metal::float4 next_anchor [[attribute(3)]];
    metal::float4 next_track [[attribute(4)]];
    metal::float4 next_flow [[attribute(5)]];
};
struct crest_vsOutput {
    metal::float4 pos [[position]];
    metal::float3 st [[user(loc0), center_perspective]];
    metal::float2 amp [[user(loc1), center_perspective]];
};
vertex crest_vsOutput crest_vs(
  crest_vsInput varyings_34 [[stage_in]]
, uint vid_3 [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    const TrailIn prev = { varyings_34.anchor, varyings_34.track, varyings_34.flow };
    const auto next_anchor = varyings_34.next_anchor;
    const auto next_track = varyings_34.next_track;
    const auto next_flow = varyings_34.next_flow;
    metal::float2 _e7 = corner(vid_3 % 6u);
    metal::float2 uv_36 = (_e7 * 0.5) + metal::float2(0.5);
    if ((next_anchor.w - prev.anchor.w) != 1.0) {
        const auto _tmp = Crest {metal::float4(0.0, 0.0, -1.0, 1.0), metal::float3(0.0), metal::float2(0.0)};
        return crest_vsOutput { _tmp.pos, _tmp.st, _tmp.amp };
    }
    TrailIn v_41 = TrailIn {(uv_36.y > 0.5) ? next_anchor : prev.anchor, (uv_36.y > 0.5) ? next_track : prev.track, (uv_36.y > 0.5) ? next_flow : prev.flow};
    float sign_x_2 = (vid_3 >= 72u) ? 1.0 : -1.0;
    float force = (sign_x_2 > 0.0) ? v_41.flow.y : v_41.flow.x;
    float t_13 = (static_cast<float>((vid_3 / 6u) % 12u) + uv_36.x) / 12.0;
    float _e69 = g.eye.w;
    float age_1 = _e69 - v_41.track.w;
    float ph = v_41.anchor.w;
    float pulse_2 = (0.88 + (0.189 * metal::sin((ph * 0.62) + (sign_x_2 * 1.4)))) + (0.096 * metal::cos((ph * 1.7) + sign_x_2));
    float _e94 = sat(force * 1.35);
    float K = metal::sqrt(_e94) * pulse_2;
    float lift_1 = (metal::smoothstep(0.0, 0.106, age_1) * (1.0 - metal::smoothstep(0.21, 0.63, age_1))) * K;
    float curve_2 = (t_13 * 2.47) + (age_1 * 1.5);
    float r_21 = ((3.4 + ((age_1 * 30.0) * K)) + (metal::sin(ph * 0.41) * 0.47)) + (lift_1 * ((2.08 * metal::sin(curve_2 * 1.65)) + (1.62 * t_13)));
    metal::float2 right_5 = metal::float2(-(v_41.track.y), v_41.track.x);
    metal::float2 xz_10 = v_41.anchor.xz + (right_5 * ((sign_x_2 * r_21) + ((v_41.flow.z * age_1) * 9.0)));
    metal::float4 _e152 = g.origin;
    metal::float3 _e156 = ocean(xz_10 + _e152.xz, 0.0, g);
    float level_2 = _e156.x;
    float y_11 = (level_2 - 0.3) + (((lift_1 * 2.28) * (1.0 - metal::cos(curve_2))) * v_41.flow.w);
    metal::float4x4 _e172 = g.vp;
    metal::float4 pos_8 = _e172 * metal::float4(xz_10.x, v_41.anchor.y + y_11, xz_10.y, 1.0);
    const auto _tmp = Crest {pos_8, metal::float3(ph * 0.48, t_13, age_1), metal::float2(lift_1, force)};
    return crest_vsOutput { _tmp.pos, _tmp.st, _tmp.amp };
}


struct crest_fsInput {
    metal::float3 st [[user(loc0), center_perspective]];
    metal::float2 amp [[user(loc1), center_perspective]];
};
struct crest_fsOutput {
    metal::float4 member_35 [[color(0)]];
};
fragment crest_fsOutput crest_fs(
  crest_fsInput varyings_35 [[stage_in]]
, metal::float4 pos_9 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const Crest v_8 = { pos_9, varyings_35.st, varyings_35.amp };
    float _e7 = fbm(v_8.st.xy * metal::float2(0.81, 5.71), noise_tex, repeat_samp);
    float t_14 = v_8.st.y;
    float k_17 = 1.0 - metal::smoothstep(0.72, 1.15, t_14 + (0.38 * (0.48 - _e7)));
    float white_1 = metal::smoothstep(0.1, 0.78, t_14) * (0.28 + (0.8 * _e7));
    metal::float4 _e36 = g.sun;
    float _e39 = sat(metal::dot(metal::normalize(metal::float3(0.23, 1.0, t_14 - 0.4)), _e36.xyz));
    bool _e41 = no_direct_sun(g);
    bool _e42 = at_night(g);
    float sunlight = (_e41 && !(_e42)) ? 0.0 : _e39;
    float thin_1 = metal::smoothstep(0.53, 0.99, t_14);
    metal::float3 _e57 = sunColor(g);
    metal::float3 backlit = metal::mix(metal::float3(0.263, 0.418, 0.476), metal::float3(0.84, 0.897, 0.916) * _e57, 0.45 + (0.51 * sunlight));
    metal::float3 c_29 = metal::mix(metal::float3(0.022, 0.167, 0.232), backlit, white_1) + (thin_1 * metal::float3(0.049, 0.068, 0.076));
    float a_28 = ((v_8.amp.x * (0.075 + (0.59 * metal::smoothstep(0.37, 0.75, _e7)))) * k_17) * metal::smoothstep(0.0, 0.19, t_14);
    bool _e92 = at_night(g);
    return crest_fsOutput { metal::float4(c_29 * (_e92 ? 0.11 : 1.0), a_28) };
}


struct obstruction_vsInput {
    metal::float4 lamp [[attribute(0)]];
};
struct obstruction_vsOutput {
    metal::float4 pos [[position]];
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float4 tint [[user(loc1), center_perspective]];
    metal::float2 brush [[user(loc2), center_perspective]];
};
vertex obstruction_vsOutput obstruction_vs(
  obstruction_vsInput varyings_36 [[stage_in]]
, uint vid_4 [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    const auto lamp = varyings_36.lamp;
    metal::float4 _e10 = g.origin;
    metal::float3 centre_2 = (lamp.xyz + metal::float3(0.0, 1.07, 0.0)) - _e10.xyz;
    metal::float4 _e15 = g.eye;
    float d_22 = metal::length(centre_2 - _e15.xyz);
    float _e22 = g.eye.w;
    float phase_9 = metal::fract((_e22 * 0.72) + lamp.w);
    float flash_2 = 1.0 - metal::smoothstep(0.055, 0.17, metal::abs(phase_9 - 0.5));
    float _e41 = g.sun.w;
    bool _e48 = at_night(g);
    float energy = _e48 ? (0.114 + (0.66 * flash_2)) : (metal::mix(0.39, 0.085, _e41) + flash_2);
    float fade_5 = 1.0 - metal::smoothstep(2100.0, 4350.0, d_22);
    metal::float4x4 _e57 = g.vp;
    metal::float4 clip_20 = _e57 * metal::float4(centre_2, 1.0);
    float _e65 = g.vp[0].y;
    float _e70 = g.vp[1].y;
    float _e75 = g.vp[2].y;
    float f_11 = metal::length(metal::float3(_e65, _e70, _e75));
    float _e85 = g.sun.w;
    bool _e88 = at_night(g);
    float _e94 = g.size.y;
    float radius_8 = metal::max(0.54, (clip_20.w * (_e88 ? 8.0 : metal::mix(15.0, 10.0, _e85))) / (f_11 * _e94));
    metal::float2 _e98 = corner(vid_4);
    Particle _e108 = billboard(centre_2, _e98, metal::float2(radius_8), 0.0, metal::float4(1.0, 0.016, 0.004, energy * fade_5), metal::float2(flash_2, 0.0), g);
    const auto _tmp = _e108;
    return obstruction_vsOutput { _tmp.pos, _tmp.uv, _tmp.tint, _tmp.brush };
}


struct obstruction_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float4 tint [[user(loc1), center_perspective]];
    metal::float2 brush [[user(loc2), center_perspective]];
};
struct obstruction_fsOutput {
    metal::float4 member_37 [[color(0)]];
};
fragment obstruction_fsOutput obstruction_fs(
  obstruction_fsInput varyings_37 [[stage_in]]
, metal::float4 pos_10 [[position]]
) {
    const Particle v_9 = { pos_10, varyings_37.uv, {}, varyings_37.tint, varyings_37.brush };
    float r_22 = metal::dot(v_9.uv, v_9.uv);
    float core_2 = metal::exp(-19.0 * r_22);
    float halo = metal::exp(-5.3 * r_22);
    float _e18 = sat(((1.62 * core_2) + (0.39 * halo)) * v_9.tint.w);
    return obstruction_fsOutput { metal::float4(v_9.tint.xyz + ((metal::float3(0.0, 0.145, 0.042) * core_2) * v_9.brush.x), _e18) };
}


struct deck_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::float3 n [[attribute(1)]];
    metal::float4 c [[attribute(2)]];
    float part [[attribute(3)]];
};
struct deck_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex deck_vsOutput deck_vs(
  deck_vsInput varyings_38 [[stage_in]]
, constant Globals& g [[buffer(1)]]
) {
    const MeshIn v_10 = { varyings_38.p, varyings_38.n, varyings_38.c, varyings_38.part };
    metal::float3 p = {};
    p = v_10.p;
    if (v_10.part == 23.0) {
        float _e10 = g.controls.w;
        float _e15 = p.z;
        p.z = _e15 + ((_e10 - 0.5) * 0.062);
    }
    if (v_10.part == 16.0) {
        float _e24 = g.controls.y;
        float _e26 = p.y;
        float _e32 = p.x;
        p.x = _e32 + ((_e24 * (_e26 + 0.48)) * 0.21);
        float _e38 = g.controls.x;
        float _e40 = p.y;
        float _e46 = p.z;
        p.z = _e46 + ((_e38 * (_e40 + 0.48)) * 0.23);
    }
    if (v_10.part == 17.0) {
        float _e55 = g.panel.w;
        float _e60 = p.z;
        p.z = _e60 + ((0.5 - _e55) * 0.135);
    }
    metal::float3 _e62 = p;
    Surface _e66 = deck_vertex(_e62, v_10.n, v_10.c, v_10.part, g);
    const auto _tmp = _e66;
    return deck_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct deck_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct deck_fsOutput {
    metal::float4 member_39 [[color(0)]];
};
fragment deck_fsOutput deck_fs(
  deck_fsInput varyings_39 [[stage_in]]
, metal::float4 clip_21 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> letters [[texture(2)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, device type_15 const& blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_12 = { clip_21, varyings_39.p, varyings_39.n, varyings_39.paint, varyings_39.local, varyings_39.part, varyings_39.occlusion };
    float reach = 0.0;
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
    if (((id_8 >= 11.0) && (id_8 <= 13.0)) && (s_12.local[2] > -0.613)) {
        metal::float2 u_20 = (metal::float3(p_88).xy - metal::float2((id_8 - 12.0) * 0.338, -0.297)) / metal::float2(0.125);
        float bezel = metal::smoothstep(0.82, 1.0, metal::max(metal::abs(u_20.x), metal::abs(u_20.y)));
        float _e58 = sat(metal::dot(n_39, eye_13));
        float coat_6 = (0.12 + bezel) * (0.06 + (0.84 * metal::pow(1.0 - _e58, 3.0)));
        metal::float3 _e70 = skyBase(metal::reflect(-(eye_13), n_39), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sky_6 = metal::min(_e70, metal::float3(1.0));
        metal::float3 _e74 = display(u_20, id_8, g, repeat_samp, height_tex, letters);
        float lens_1 = (1.0 - (0.14 * bezel)) - (0.06 * metal::dot(u_20, u_20));
        float _e90 = g.page.w;
        metal::float3 edgeLight = ((metal::float3(0.014, 0.074, 0.077) * _e90) * bezel) * (0.43 + (0.49 * u_20.y));
        float _e104 = g.page.w;
        metal::float4 _e112 = tonemap(((((_e74 * 1.32) * _e104) * lens_1) + ((coat_6 * sky_6) * 0.53)) + edgeLight);
        return deck_fsOutput { _e112 };
    }
    if ((id_8 == 25.0) || (id_8 == 26.0)) {
        metal::float2 uv_37 = (metal::float3(p_88).xy - metal::float2((id_8 == 26.0) ? 0.224 : -0.224, -0.548)) / metal::float2(0.052);
        metal::float3 _e132 = skyBase(metal::reflect(-(eye_13), n_39), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 coat_7 = (_e132 * 0.053) * (1.0 + (0.42 * uv_37.y));
        metal::float3 _e143 = standby(uv_37, id_8 == 26.0, g, repeat_samp, letters);
        metal::float4 _e145 = tonemap(_e143 + coat_7);
        return deck_fsOutput { _e145 };
    }
    if (id_8 == 15.0) {
        float _e155 = g.page.w;
        metal::float4 _e157 = tonemap((s_12.paint.xyz * 1.53) * _e155);
        return deck_fsOutput { _e157 };
    }
    if ((id_8 >= 19.0) && (id_8 <= 21.0)) {
        float _e166 = g.controls.w;
        float _e172 = g.controls.w;
        bool moving = (_e166 > 0.016) && (_e172 < 0.985);
        float _e179 = g.flap.z;
        metal::float4 _e182 = g.system;
        float wheel_1 = metal::float3(_e179, _e182.xz)[static_cast<uint>(id_8 - 19.0)];
        float _e196 = sat(wheel_1 * 7.0);
        float _e205 = g.controls.w;
        metal::float3 state_1 = (_e205 >= 0.985) ? (mint * (0.77 + (0.76 * _e196))) : metal::float3(0.034, 0.07, 0.072);
        float _e213 = g.eye.w;
        float _e226 = g.page.w;
        metal::float4 _e228 = tonemap((moving ? (amber * (0.62 + (0.42 * metal::sin(_e213 * 15.0)))) : state_1) * _e226);
        return deck_fsOutput { _e228 };
    }
    if (id_8 == 22.0) {
        float _e242 = g.panel.w;
        float _e249 = g.page.w;
        metal::float4 _e251 = tonemap(((_e242 > 1.0) ? metal::float3(1.52, 0.68704, 0.05624) : metal::float3(0.08, 0.05, 0.025)) * _e249);
        return deck_fsOutput { _e251 };
    }
    float rough_4 = s_12.paint.w;
    metal::float2 brush_2 = metal::float2(s_12.local[0] + (s_12.local[2] * 0.44), s_12.local[1] + (s_12.local[2] * 0.76));
    metal::float2 _e267 = metal::fwidth(brush_2);
    float grain_5 = 1.0 - metal::smoothstep(0.0005, 0.0032, metal::length(_e267));
    metal::float2 _e273 = rotate(brush_2, 0.72);
    metal::float2 wave_2 = _e273 * 1580.0;
    float threads = metal::cos(wave_2.x) * metal::sin(wave_2.y);
    float weave = 1.0 - metal::smoothstep(0.064, 0.19, metal::abs(rough_4 - 0.56));
    float metal_3 = 0.67 + (0.32 * (1.0 - metal::smoothstep(0.24, 0.63, rough_4)));
    float _e300 = noise(brush_2 * 422.0, noise_tex, repeat_samp);
    float fibre_1 = (0.91 + (0.17 * _e300)) + (((weave * threads) * 0.185) * grain_5);
    float _e317 = noise(brush_2 * metal::float2(23.0, 700.0), noise_tex, repeat_samp);
    float linear = 1.0 + (((grain_5 * 0.23) * metal_3) * (_e317 - 0.5));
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
    float rim_9 = metal::pow(1.0 - _e337, 3.0);
    metal::float3 environment_1 = metal::reflect(-(eye_13), n_39);
    metal::float3 _e344 = skyBase(environment_1, g, noise_tex, repeat_samp, twilight_map);
    float lacquer = metal_3 * (0.31 + (0.69 * rim_9));
    metal::float3 steel = metal::mix(metal::float3(metal::dot(s_12.paint.xyz, metal::float3(0.21, 0.72, 0.07))), s_12.paint.xyz, 0.17);
    metal::float3 _e373 = sunColor(g);
    c_4 = ((steel * fibre_1) * linear) * ((metal::float3(0.168, 0.212, 0.25) * (0.74 + (0.76 * _e26))) + ((_e373 * (0.4 + (0.54 * _e26))) * sun_12));
    metal::float3 _e388 = sunColor(g);
    float _e389 = reach;
    metal::float3 _e402 = c_4;
    c_4 = _e402 + ((metal::float3(0.016, 0.026, 0.033) * rim_9) + (((_e388 * _e389) * metal::pow(_e19, metal::mix(36.0, 192.0, metal_3))) * (0.038 + (0.29 * metal_3))));
    env_1 = _e344;
    float _e408 = g.optics.x;
    metal::float4 _e417 = g.body[1];
    if ((((_e408 > 0.5) && (rough_4 < 0.51)) && (metal::dot(environment_1, _e417.xyz) > 0.14)) && ((rim_9 > 0.08) || (rough_4 < 0.34))) {
        metal::float4 _e431 = g.origin;
        metal::float3 origin_1 = (_e431.xyz + s_12.p) + (0.12 * n_39);
        bool _e438 = at_night(g);
        if (_e438) {
            metal::float3 _e440 = night_air_reflection(origin_1, n_39, environment_1, 0.34, g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
            metal::float3 _e443 = env_1;
            env_1 = _e443 + (_e440 * 0.85);
        } else {
            CityHit _e446 = city_ray(origin_1, environment_1, 620.0, g, nativeScene, surfaceColors, _buffer_sizes);
            if (_e446.d < 620.0) {
                metal::float4 _e453 = g.sun;
                float _e456 = sat(metal::dot(_e446.face, _e453.xyz));
                float incident = 0.16 + (_e323 ? 0.0 : (0.69 * _e456));
                env_1 = metal::mix(_e344, _e446.color.xyz * incident, 1.0 - metal::smoothstep(410.0, 620.0, _e446.d));
            }
        }
    }
    metal::float3 _e473 = env_1;
    metal::float3 _e480 = env_1;
    metal::float3 brushed = metal::mix(metal::float3(metal::dot(_e473, metal::float3(0.21, 0.72, 0.07))), _e480, 0.34);
    metal::float3 _e498 = c_4;
    c_4 = _e498 + (((metal::min(brushed, metal::float3(1.4)) * ((lacquer * 0.48) + (0.009 * weave))) * (1.0 - (0.85 * rough_4))) * linear);
    float _e507 = g.page.w;
    float _e517 = sat(1.0 - (metal::abs(s_12.local[2] + 0.56) * 5.0));
    float _e523 = sat(-(s_12.local[1]) * 4.0);
    metal::float3 _e525 = c_4;
    c_4 = _e525 + (((metal::float3(0.009, 0.021, 0.019) * _e507) * _e517) * _e523);
    metal::float3 _e527 = c_4;
    bool _e534 = at_night(g);
    metal::float4 _e537 = tonemap(_e527 * (_e534 ? metal::float3(0.21, 0.31, 0.49) : metal::float3(1.0)));
    return deck_fsOutput { _e537 };
}


struct glass_vsInput {
};
struct glass_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex glass_vsOutput glass_vs(
  uint id [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    metal::float2 _e3 = corner(id % 6u);
    metal::float3 p_89 = metal::float3(_e3.x * (0.158 + (_e3.y * 0.009)), (_e3.y * 0.106) + 0.012, -0.767 - (_e3.y * 0.016));
    Surface _e30 = deck_vertex(p_89, metal::float3(0.0, 0.0, 1.0), metal::float4(_e3, 0.0, 1.0), 18.0, g);
    const auto _tmp = _e30;
    return glass_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct glass_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct glass_fsOutput {
    metal::float4 member_41 [[color(0)]];
};
fragment glass_fsOutput glass_fs(
  glass_fsInput varyings_41 [[stage_in]]
, metal::float4 clip_22 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> letters [[texture(2)]]
) {
    const Surface s_13 = { clip_22, varyings_41.p, varyings_41.n, varyings_41.paint, varyings_41.local, varyings_41.part, varyings_41.occlusion };
    metal::float4x4 _e3 = g.body;
    metal::float4 _e8 = g.eye;
    metal::float3 ray_17 = (metal::transpose(_e3) * metal::float4(s_13.p - _e8.xyz, 0.0)).xyz;
    metal::float2 plane_1 = ray_17.xy * (0.767 / metal::max(0.0001, -(ray_17.z)));
    metal::float2 q_31 = plane_1 / metal::float2(0.158, 0.106);
    float _e31 = g.body[0].y;
    float _e36 = g.body[1].y;
    metal::float2 up_2 = metal::float2(_e31, _e36);
    float across = (metal::dot(plane_1, metal::float2(up_2.y, -(up_2.x))) / metal::max(0.0001, metal::length(up_2))) / 0.158;
    metal::float4 _e52 = g.eye;
    float elevation_1 = metal::asin(metal::clamp(metal::normalize(s_13.p - _e52.xyz).y, -1.0, 1.0));
    float stripe_4 = metal::abs(metal::fract((elevation_1 / 0.08726646) + 0.5) - 0.5);
    float bars_2 = ((metal::abs(across) > 0.14) && (metal::abs(across) < 0.32)) ? (0.86 * (1.0 - metal::smoothstep(0.009, 0.035, stripe_4))) : 0.0;
    float _e92 = line2_(q_31, metal::float2(-0.046, 0.0), metal::float2(0.046, 0.0), 0.012);
    float _e100 = line2_(q_31, metal::float2(0.0, -0.056), metal::float2(0.0, 0.056), 0.014);
    float crosshair = metal::max(_e92, _e100);
    metal::float4x4 _e104 = g.body;
    metal::float4 _e108 = g.direction;
    metal::float3 speed_2 = (metal::transpose(_e104) * metal::float4(_e108.xyz, 0.0)).xyz;
    metal::float2 fpv = (plane_1 - (speed_2.xy * (0.767 / metal::max(0.05, -(speed_2.z))))) / metal::float2(0.106);
    float _e134 = line2_(metal::abs(fpv), metal::float2(0.061, 0.0), metal::float2(0.174, 0.0), 0.017);
    float _e142 = line2_(fpv, metal::float2(0.0, 0.06), metal::float2(0.0, 0.115), 0.017);
    float wings = metal::max(_e134, _e142);
    float path_2 = metal::max(wings, 1.0 - metal::smoothstep(0.008, 0.019, metal::abs(metal::length(fpv) - 0.069)));
    float _e161 = g.panel.x;
    float sym = metal::max(crosshair, ((speed_2.z < -0.25) && (_e161 > 4.0)) ? path_2 : 0.0);
    float _e178 = g.panel.x;
    float _e180 = readout((q_31 - metal::float2(-0.647, 0.3)) / metal::float2(0.098, 0.149), _e178, 3);
    float _e192 = g.flight.y;
    float _e194 = readout((q_31 - metal::float2(0.647, 0.3)) / metal::float2(0.085, 0.116), _e192, 4);
    float _e206 = g.panel.y;
    float _e208 = readout((q_31 - metal::float2(0.0, 0.76)) / metal::float2(0.087, 0.124), _e206, 3);
    float tick = ((((metal::abs(q_31.x) > 0.83) && (metal::abs(q_31.x) < 0.91)) && (metal::abs(q_31.y) < 0.57)) && (metal::abs(metal::fract(q_31.y * 7.0) - 0.5) < 0.086)) ? 0.79 : 0.0;
    float _e247 = g.aero.y;
    float _e250 = readout((q_31 - metal::float2(-0.648, -0.335)) / metal::float2(0.082, 0.106), ((_e247) * 57.295779513082322865), 2);
    float _e262 = g.engine.w;
    float _e266 = readout((q_31 - metal::float2(0.646, -0.335)) / metal::float2(0.082, 0.106), _e262 * 10.0, 2);
    float _e272 = g.aero.y;
    float _e292 = g.engine.w;
    float signs = ((((_e272 < 0.0) && (metal::abs(q_31.x + 0.771) < 0.029)) && (metal::abs(q_31.y + 0.335) < 0.009)) || (((_e292 < 0.0) && (metal::abs(q_31.x - 0.52) < 0.029)) && (metal::abs(q_31.y + 0.335) < 0.009))) ? 0.8 : 0.0;
    float _e323 = label4_((q_31 - metal::float2(-0.64, -0.495)) / metal::float2(0.551), metal::uint4(32u, 65u, 79u, 65u), repeat_samp, letters);
    float _e336 = label4_((q_31 - metal::float2(0.64, -0.495)) / metal::float2(0.551), metal::uint4(32u, 71u, 32u, 32u), repeat_samp, letters);
    float label = metal::max(_e323, _e336);
    float decimal = 1.0 - metal::smoothstep(0.012, 0.022, metal::length((q_31 - metal::float2(0.646, -0.39)) * metal::float2(1.46, 1.0)));
    float telemetry = metal::max(metal::max(_e250, _e266), metal::max(signs, metal::max(label, decimal)));
    float d_23 = metal::max(telemetry, metal::max(tick, metal::max(metal::max(metal::max(bars_2, sym), metal::max(_e180, _e194)), _e208)));
    float _e374 = sat(0.6 - metal::abs((s_13.paint.x + (s_13.paint.y * 0.36)) + 0.53));
    float shade_7 = metal::max((metal::smoothstep(0.18, 0.28, metal::abs(q_31.x)) * metal::smoothstep(0.17, 0.25, q_31.y)) * (1.0 - metal::smoothstep(0.39, 0.49, q_31.y)), metal::smoothstep(0.54, 0.65, q_31.y) * (1.0 - metal::smoothstep(0.86, 0.946, q_31.y)));
    float edge_16 = metal::smoothstep(0.957, 0.997, metal::max(metal::abs(s_13.paint.x), metal::abs(s_13.paint.y)));
    metal::float3 tint_11 = metal::mix(metal::float3(0.005, 0.041, 0.061), metal::float3(0.216, 0.486, 0.513), edge_16 * 0.49);
    metal::float4 _e428 = g.eye;
    metal::float3 outlook = metal::normalize(s_13.p - _e428.xyz);
    float _e437 = sat(0.83 + (outlook.y * 0.74));
    float _e441 = g.sun.w;
    float sky_7 = _e437 * (0.37 + (0.63 * _e441));
    float surround_1 = metal::abs(metal::abs(q_31.x) - 0.637);
    float field_3 = (1.0 - metal::smoothstep(0.147, 0.207, surround_1)) * (1.0 - metal::smoothstep(0.122, 0.19, metal::abs(q_31.y + 0.343)));
    float opacity = ((0.112 + (0.078 * _e374)) + (metal::max(field_3 * 0.76, shade_7) * (0.27 + (0.26 * sky_7)))) + (edge_16 * 0.18);
    float _e490 = g.page.w;
    metal::float3 projector = (metal::float3(0.055, 1.0, 0.39) * _e490) * (1.0 + (0.115 * sky_7));
    return glass_fsOutput { metal::float4((tint_11 * opacity) + (projector * d_23), opacity + (((1.0 - opacity) * d_23) * 0.94)) };
}


struct windscreen_vsInput {
};
struct windscreen_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex windscreen_vsOutput windscreen_vs(
  uint index [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    uint cell_8 = index / 6u;
    metal::float2 _e15 = corner(index % 6u);
    metal::float2 grid_3 = (metal::float2(static_cast<float>(cell_8 % 56u), static_cast<float>(cell_8 / 56u)) + metal::float2(0.5)) + (0.5 * _e15);
    float phi = (((grid_3.x / 56.0) - 0.5) * 2.0) * PI;
    float theta_3 = (grid_3.y * PI) / 40.0;
    metal::float3 radius_9 = metal::float3(0.655, 0.666, 1.311);
    metal::float3 v_42 = metal::float3(metal::sin(phi) * metal::cos(theta_3), metal::sin(theta_3), -(metal::cos(phi)) * metal::cos(theta_3));
    metal::float3 p_90 = metal::float3(0.0, -0.149, -0.29) + (radius_9 * v_42);
    Surface _e58 = deck_vertex(p_90, metal::normalize(v_42 / radius_9), metal::float4(phi, theta_3, 0.0, 0.0), 24.0, g);
    const auto _tmp = _e58;
    return windscreen_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct windscreen_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct windscreen_fsOutput {
    metal::float4 member_43 [[color(0)]];
};
fragment windscreen_fsOutput windscreen_fs(
  windscreen_fsInput varyings_43 [[stage_in]]
, metal::float4 clip_23 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
) {
    const Surface s_14 = { clip_23, varyings_43.p, varyings_43.n, varyings_43.paint, varyings_43.local, varyings_43.part, varyings_43.occlusion };
    float wet = {};
    metal::float3 c_5 = {};
    float alpha_1 = {};
    metal::float4 _e4 = g.eye;
    metal::float3 ray_18 = metal::normalize(s_14.p - _e4.xyz);
    metal::float3 n_40 = metal::normalize(s_14.n);
    float _e11 = sat(metal::dot(n_40, ray_18));
    float rim_10 = metal::pow(1.0 - _e11, 3.0);
    metal::float4 _e19 = g.sun;
    float _e23 = sat(metal::dot(metal::reflect(ray_18, n_40), -(_e19.xyz)));
    metal::float3 _e26 = skyBase(metal::reflect(-(ray_18), n_40), g, noise_tex, repeat_samp, twilight_map);
    metal::float2 uv_38 = s_14.paint.xy;
    float _e43 = noise((uv_38 * metal::float2(18.0, 410.0)) + (metal::float2(uv_38.y, uv_38.x * 0.56) * 91.0), noise_tex, repeat_samp);
    float scuff = metal::smoothstep(0.76, 0.99, _e43);
    float sun_13 = (metal::pow(_e23, 92.0) * (0.024 + (0.25 * scuff))) + (0.1 * metal::pow(_e23, 650.0));
    metal::float4 _e59 = g.origin;
    metal::float3 outside = _e59.xyz;
    float _e70 = bed(outside.xz, height_tex);
    float sea_2 = (1.0 - metal::smoothstep(1.0, 19.0, outside.y)) * (1.0 - metal::smoothstep(-0.3, 1.0, _e70));
    wet = sea_2 * 0.46;
    if ((outside.y > LOW) && (outside.y < HIGH)) {
        float _e85 = wet;
        float _e86 = field(outside, g, noise_tex, repeat_samp);
        wet = metal::max(_e85, _e86);
    }
    float _e93 = g.climate.x;
    float drizzle = metal::smoothstep(1.2, 1.99, _e93) * (1.0 - metal::smoothstep(1180.0, 1980.0, outside.y));
    float _e102 = wet;
    float _e108 = g.panel.x;
    wet = metal::max(_e102 * metal::smoothstep(12.0, 86.0, _e108), drizzle * 0.78);
    float pane_1 = metal::smoothstep(-0.115, -0.064, s_14.local[1]);
    metal::float3 fresnel_5 = (metal::float3(0.22, 0.45, 0.68) * metal::min(_e26, metal::float3(1.0))) * (0.05 + (0.28 * rim_10));
    metal::float3 _e132 = sunColor(g);
    c_5 = fresnel_5 + (sun_13 * _e132);
    alpha_1 = 0.021 + (0.077 * rim_10);
    float _e141 = wet;
    if (_e141 > 0.002) {
        float angle_5 = metal::abs(uv_38.x);
        float slope_6 = uv_38.y - (0.36 * angle_5);
        metal::float2 cell_9 = metal::float2(angle_5 * 21.0, slope_6 * 35.0);
        float lane_3 = metal::floor(cell_9.y);
        float _e159 = hash(lane_3 + 37.0);
        float _e165 = g.panel.x;
        float speed_3 = (0.73 + _e159) * (0.64 + (_e165 * 0.004));
        float _e174 = g.eye.w;
        float _e176 = hash(lane_3);
        metal::float2 grid_4 = cell_9 - metal::float2((_e174 * speed_3) + (23.0 * _e176), 0.0);
        metal::float2 id_9 = metal::floor(grid_4);
        float _e186 = noise(id_9 * 3.27, noise_tex, repeat_samp);
        float _e193 = hash(id_9.x + (id_9.y * 36.0));
        metal::float2 bead = (metal::fract(grid_4) - metal::float2(0.53, 0.29 + (0.4 * _e193))) * metal::float2(0.73, 1.1);
        float r_23 = metal::length(bead) / (0.038 + (0.102 * _e186));
        float _e211 = wet;
        float k_18 = (metal::smoothstep(0.82 - (0.48 * _e211), 1.0, _e186) * metal::smoothstep(0.17, 0.86, angle_5)) * (1.0 - metal::smoothstep(1.12, 1.48, angle_5));
        float spark = (metal::smoothstep(-0.08, 0.05, bead.y) * metal::exp(-9.0 * metal::abs(r_23 - 0.78))) + (0.7 * metal::exp(-69.0 * metal::dot(bead - metal::float2(0.023), bead - metal::float2(0.023))));
        float streak_1 = (metal::exp(-89.0 * metal::abs(bead.y)) * metal::smoothstep(-0.35, -0.18, bead.x)) * (1.0 - metal::smoothstep(-0.17, 0.04, bead.x));
        float _e272 = g.eye.w;
        float spread_2 = 0.66 + (0.34 * metal::sin((_e272 * 2.1) + (_e186 * 9.0)));
        metal::float3 _e296 = c_5;
        c_5 = _e296 + ((k_18 * metal::float3(0.65, 0.84, 1.0)) * ((spark * 0.43) + (((0.16 * drizzle) * streak_1) * spread_2)));
        float _e306 = alpha_1;
        alpha_1 = _e306 + ((k_18 * 0.295) * (1.0 - metal::smoothstep(0.68, 1.21, r_23)));
    }
    metal::float3 _e308 = c_5;
    float _e309 = alpha_1;
    return windscreen_fsOutput { metal::float4(_e308, _e309) * pane_1 };
}


struct facade_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::int4 normal_material [[attribute(1)]];
    float u [[attribute(2)]];
    metal::int2 vw [[attribute(3)]];
};
struct facade_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
vertex facade_vsOutput facade_vs(
  facade_vsInput varyings_44 [[stage_in]]
, constant Globals& g [[buffer(1)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device type_15 const& blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Facade a_2 = { varyings_44.p, varyings_44.normal_material, varyings_44.u, {}, varyings_44.vw };
    Survey packed_2 = Survey {a_2.p, metal::int4(a_2.normal_material.xyz, 127), a_2.u, {}, a_2.vw, static_cast<float>(a_2.normal_material.w)};
    MeshIn _e12 = unpack_survey(packed_2);
    Surface _e13 = place(_e12, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    const auto _tmp = _e13;
    return facade_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
}


struct facade_depth_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::int4 normal_material [[attribute(1)]];
    float u [[attribute(2)]];
    metal::int2 vw [[attribute(3)]];
};
struct facade_depth_vsOutput {
    metal::float4 member_45 [[position]];
};
vertex facade_depth_vsOutput facade_depth_vs(
  facade_depth_vsInput varyings_45 [[stage_in]]
, constant Globals& g [[buffer(1)]]
) {
    const Facade a_3 = { varyings_45.p, varyings_45.normal_material, varyings_45.u, {}, varyings_45.vw };
    metal::float4x4 _e3 = g.district;
    metal::float4 _e7 = g.origin;
    return facade_depth_vsOutput { _e3 * metal::float4(a_3.p - _e7.xyz, 1.0) };
}


struct shock_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct shock_fsOutput {
    metal::float4 member_46 [[color(0)]];
};
fragment shock_fsOutput shock_fs(
  shock_fsInput varyings_46 [[stage_in]]
, metal::float4 clip_24 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const Quad input_3 = { clip_24, varyings_46.uv };
    metal::float4 _e11 = g.size;
    metal::float2 px_1 = ((input_3.uv * metal::float2(0.5, -0.5)) + metal::float2(0.5)) * _e11.xy;
    metal::float3 _e15 = ray_direction(input_3.uv, g);
    MistPixel _e17 = mist_volume(_e15, 10000.0, px_1, g, noise_tex, repeat_samp);
    float a_29 = _e17.color.w;
    if (a_29 < 0.002) {
        return shock_fsOutput { metal::float4(0.0) };
    }
    metal::float4 _e26 = tonemap(_e17.color.xyz);
    return shock_fsOutput { metal::float4(_e26.xyz * a_29, a_29) };
}


struct skin_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct skin_fsOutput {
    metal::float4 member_47 [[color(0)]];
};
fragment skin_fsOutput skin_fs(
  skin_fsInput varyings_47 [[stage_in]]
, metal::float4 clip_25 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, device type_15 const& blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_15 = { clip_25, varyings_47.p, varyings_47.n, varyings_47.paint, varyings_47.local, varyings_47.part, varyings_47.occlusion };
    float sunMask_1 = 1.0;
    float vis_2 = 0.0;
    metal::float3 c_6 = {};
    metal::float3 c_7 = {};
    float chrome_1 = 0.0;
    metal::float3 env_2 = {};
    metal::float3 color_2 = {};
    metal::float3 p_91 = s_15.local;
    float x_10 = metal::abs(s_15.local[0]);
    float z_4 = s_15.local[2];
    metal::float4 _e7 = g.eye;
    metal::float3 v_43 = metal::normalize(_e7.xyz - s_15.p);
    metal::float3 _e13 = metal::dfdx(s_15.p);
    metal::float3 _e15 = metal::dfdy(s_15.p);
    metal::float3 normal_6 = (metal::length(s_15.n) > 0.1) ? metal::normalize(s_15.n) : metal::normalize(metal::cross(_e13, _e15));
    metal::float3 n_41 = (metal::dot(normal_6, v_43) > 0.0) ? normal_6 : -(normal_6);
    bool _e30 = no_direct_sun(g);
    metal::float4 _e33 = g.sun;
    metal::float3 l_6 = _e33.xyz;
    float _e36 = sat(metal::dot(n_41, l_6));
    bool _e38 = at_night(g);
    float nl_3 = (_e30 && !(_e38)) ? 0.0 : _e36;
    if (!(_e30)) {
        float _e48 = fuselage_sun(s_15.p, n_41, nl_3, g, shadow_tex, shadow_sampler);
        sunMask_1 = _e48;
        float _e49 = sunMask_1;
        float _e53 = g.atmosphere.z;
        metal::float4 _e61 = g.origin;
        float _e65 = sun_visibility(_e61.xyz + s_15.p, g, noise_tex, repeat_samp);
        vis_2 = (_e49 * (1.0 - (0.96 * _e53))) * _e65;
        float _e70 = g.optics.x;
        if (_e70 > 0.5) {
            metal::float4 _e76 = g.origin;
            float _e80 = town_sun(s_15.p + _e76.xyz, 0.0, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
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
    float evening_1 = (1.0 - metal::smoothstep(0.16, 0.58, l_6.y)) * (1.0 - (0.74 * _e97));
    metal::float3 r_24 = metal::reflect(-(v_43), n_41);
    float _e106 = sat(metal::dot(n_41, v_43));
    if (s_15.part >= 20.0) {
        metal::float3 base_7 = s_15.paint.xyz * s_15.paint.xyz;
        if (s_15.paint.w > 2.5) {
            metal::float4 _e123 = tonemap(s_15.paint.xyz * 1.6);
            return skin_fsOutput { _e123 };
        }
        bool metal_4 = s_15.paint.w > 0.5;
        bool lens_2 = s_15.paint.w > 1.5;
        float hemi_1 = 0.32 + (0.2 * n_41.y);
        float _e148 = g.sun.w;
        metal::float3 key_4 = metal::mix(metal::float3(1.1, 0.61, 0.32), metal::float3(1.19, 1.11, 1.0), _e148);
        float fresnel_6 = metal::pow(1.0 - _e106, 4.0);
        float _e155 = sat(metal::dot(r_24, l_6));
        float _e160 = vis_2;
        float spec_3 = metal::pow(_e155, metal_4 ? 95.0 : 28.0) * _e160;
        metal::float3 _e162 = late_fill(g);
        float _e170 = vis_2;
        c_6 = (base_7 * (((_e162 * metal::float3(0.76, 0.88, 1.0)) * hemi_1) + ((key_4 * nl_3) * _e170))) + ((key_4 * spec_3) * (metal_4 ? 0.5 : 0.11));
        float _e188 = sat(r_24.y + 0.2);
        metal::float3 _e197 = c_6;
        c_6 = _e197 + ((metal::float3(0.53, 0.72, 0.94) * _e188) * ((fresnel_6 * 0.14) + (lens_2 ? 0.071 : 0.008)));
        bool _e199 = at_night(g);
        if (_e199) {
            c_6 = ((base_7 * metal::float3(0.022, 0.034, 0.065)) * hemi_1) + (metal::float3(0.01, 0.019, 0.032) * fresnel_6);
        }
        metal::float3 _e212 = c_6;
        metal::float4 _e213 = tonemap(_e212);
        return skin_fsOutput { _e213 };
    }
    bool alloy_1 = metal::abs(s_15.paint.w - 2.0) < 0.35;
    bool glass_6 = s_15.part == 2.0;
    bool panel_1 = (s_15.part == 0.0) && (s_15.paint.w < 2.5);
    bool enamel_1 = s_15.paint.w < 1.5;
    bool rubber_2 = metal::abs(s_15.paint.w - 7.0) < 0.35;
    bool aft_1 = (s_15.part == 9.0) || (s_15.part == 14.0);
    float metal_5 = alloy_1 ? 0.865 : (enamel_1 ? 0.33 : 0.0);
    c_7 = metal::pow(metal::max(s_15.paint.xyz, metal::float3(0.001)), metal::float3(1.78));
    bool fin_1 = (s_15.local[1] > 0.84) && (x_10 > 1.6);
    bool wing_1 = (s_15.local[1] < 0.44) && (x_10 > 2.15);
    float u_21 = x_10 - 1.33;
    float chord_2 = (4.52 - (u_21 * 0.17)) - z_4;
    float port_2 = fin_1 ? s_15.local[1] : (x_10 + (s_15.local[1] * 0.36));
    metal::float2 uv_39 = wing_1 ? metal::float2((u_21 + (0.17 * z_4)) * 1.046, chord_2 * 1.03) : metal::float2(port_2 * 1.56, (z_4 * 0.761) - (0.17 * port_2));
    metal::float2 _e308 = metal::fwidth(uv_39);
    metal::float2 aa_8 = metal::max(metal::float2(0.001), _e308);
    float detail_4 = 1.0 - metal::smoothstep(0.042, 0.178, metal::max(aa_8.x, aa_8.y));
    float _e321 = band(uv_39.x, 0.0027, aa_8.x);
    float _e325 = band(uv_39.y, 0.0033, aa_8.y);
    float seam_5 = metal::max(_e321, _e325);
    float _e332 = band(uv_39.x - 0.005, 0.0025, aa_8.x);
    float _e338 = band(uv_39.y - 0.006, 0.0035, aa_8.y);
    float bevel_2 = metal::max(_e332, _e338);
    float pitch_8 = uv_39.y * 10.0;
    float _e348 = band(uv_39.x - 0.024, 0.007, aa_8.x);
    float _e353 = band(pitch_8, 0.064, aa_8.y * 10.0);
    float rivets_1 = _e348 * _e353;
    float _e358 = noise(metal::floor(uv_39) * 0.41, noise_tex, repeat_samp);
    float _e366 = noise(metal::float2(uv_39.x * 96.0, uv_39.y * 13.0), noise_tex, repeat_samp);
    if (panel_1) {
        float _e370 = c_7.x;
        float _e374 = c_7.z;
        bool bright_1 = (_e370 > 0.25) && (_e374 > 0.2);
        if (bright_1 && wing_1) {
            float stripe_5 = (z_4 - 1.62) - ((x_10 - 4.0) * 0.635);
            if (metal::abs(stripe_5) < 0.47) {
                c_7 = metal::float3(0.012, 0.041, 0.085);
            }
            if (((metal::abs(stripe_5 - 0.065) < 0.085) || (metal::abs(stripe_5 - 0.68) < 0.048)) || (x_10 > 7.63)) {
                c_7 = metal::float3(0.973, 0.236, 0.015);
            }
            if ((metal::abs(stripe_5 + 0.527) < 0.016) || (metal::abs(x_10 - 7.449) < 0.027)) {
                chrome_1 = 0.72;
            }
        }
        if (fin_1) {
            float stripe_6 = s_15.local[1] + (0.206 * z_4);
            if (stripe_6 > 2.48) {
                c_7 = metal::float3(0.012, 0.032, 0.069);
            }
            if ((metal::abs(stripe_6 - 3.74) < 0.163) || (s_15.local[1] > 3.13)) {
                c_7 = metal::float3(1.0, 0.28, 0.018);
            }
            if (metal::abs(stripe_6 - 3.48) < 0.044) {
                c_7 = metal::float3(0.92, 0.89, 0.84);
            }
            float hinge_4 = metal::abs((z_4 - 4.59) - (0.317 * s_15.local[1]));
            metal::float3 _e474 = c_7;
            c_7 = _e474 * (1.0 - ((0.68 * (1.0 - metal::smoothstep(0.006, 0.012 + aa_8.y, hinge_4))) * detail_4));
        }
        if ((bright_1 && !(wing_1)) && !(fin_1)) {
            metal::float3 _e484 = c_7;
            c_7 = _e484 * metal::float3(0.845, 0.923, 0.972);
            float copper_1 = 1.0 - metal::smoothstep(0.026, 0.032 + aa_8.y, metal::abs((x_10 - 0.812) + (0.073 * z_4)));
            float enamel_arc_1 = metal::smoothstep(2.32, 3.25, z_4) * (1.0 - metal::smoothstep(5.3, 6.09, z_4));
            metal::float3 _e508 = c_7;
            c_7 = metal::mix(_e508, metal::float3(0.836, 0.231, 0.055), copper_1 * enamel_arc_1);
        }
        metal::float3 _e515 = c_7;
        float _e520 = chrome_1;
        c_7 = metal::mix(_e515, metal::float3(0.31, 0.36, 0.408), _e520);
        metal::float3 _e538 = c_7;
        c_7 = _e538 * ((1.0 + (0.105 * (_e358 - 0.5))) + ((((0.156 * bevel_2) - (0.474 * seam_5)) - (0.504 * rivets_1)) * detail_4));
    }
    bool silver_2 = (alloy_1 && (s_15.part == 1.0)) && (z_4 < 6.51);
    if (silver_2) {
        metal::float3 _e556 = c_7;
        c_7 = _e556 * metal::mix(metal::float3(0.893, 0.957, 1.08), metal::float3(1.047, 0.98, 0.919), _e358);
    }
    float _e558 = chrome_1;
    float _e560 = sat(metal_5 + _e558);
    float _e563 = c_7.y;
    float _e564 = sat(_e563);
    float satin_1 = silver_2 ? (0.309 - (0.081 * _e564)) : 0.362;
    float rough_5 = glass_6 ? 0.143 : (rubber_2 ? 0.812 : (((alloy_1 ? satin_1 : 0.31) + (0.094 * (_e358 - 0.5))) + ((0.092 * (_e366 - 0.5)) * detail_4)));
    metal::float3 _e591 = skyBase(r_24, g, noise_tex, repeat_samp, twilight_map);
    env_2 = metal::mix(metal::float3(0.032, 0.081, 0.103), _e591, metal::smoothstep(-0.22, 0.103, r_24.y));
    metal::float2 _e598 = marine_drift(g);
    metal::float2 drift_4 = _e598 * 0.00038;
    float _e605 = noise((r_24.xz * 4.12) - drift_4, noise_tex, repeat_samp);
    float _e614 = noise((r_24.xz * 11.4) - (drift_4 * 2.76), noise_tex, repeat_samp);
    float distant_2 = (0.39 * _e605) + (0.14 * _e614);
    float _e624 = sat(r_24.y * 12.0);
    metal::float3 _e628 = env_2;
    env_2 = _e628 + metal::float3((metal::smoothstep(0.21, 0.464, distant_2) * _e624) * 0.39);
    metal::float3 _e644 = env_2;
    env_2 = _e644 + (metal::float3(0.43, 0.482, 0.53) * metal::exp(-(metal::abs(r_24.y - 0.044)) * 18.0));
    metal::float3 _e648 = c_7;
    metal::float3 f0_2 = metal::mix(metal::float3(0.044), _e648, _e560);
    metal::float3 fs_1 = f0_2 + ((metal::float3(1.0) - f0_2) * metal::pow(1.0 - _e106, 5.0));
    float _e664 = sat((n_41.y * 0.57) + 0.5);
    float _e665 = sunMask_1;
    float occluded_2 = (1.0 - _e665) * metal::smoothstep(0.018, 0.161, nl_3);
    metal::float3 _e672 = late_fill(g);
    metal::float3 fill_6 = (((_e672 * (0.087 + (0.246 * _e664))) * metal::float3(0.76, 0.88, 1.0)) * (1.0 - (0.31 * evening_1))) * (1.0 - (0.29 * occluded_2));
    metal::float3 _e693 = sunColor(g);
    float _e695 = vis_2;
    metal::float3 key_5 = ((_e693 * nl_3) * _e695) * (1.04 + (1.12 * evening_1));
    float _e703 = sat(metal::dot(r_24, l_6));
    float _e704 = vis_2;
    float blocked_3 = 1.0 - _e704;
    metal::float3 _e709 = env_2;
    metal::float3 _e710 = sunColor(g);
    env_2 = metal::max(metal::float3(0.0), _e709 - ((_e710 * blocked_3) * (((0.454 * metal::pow(_e703, 23.0)) + (0.81 * metal::pow(_e703, 162.0))) + (1.02 * metal::pow(_e703, 920.0)))));
    metal::float3 _e738 = env_2;
    env_2 = _e738 * ((1.0 - (0.38 * occluded_2)) * (1.0 - (0.27 * evening_1)));
    metal::float3 _e740 = c_7;
    color_2 = (_e740 * (fill_6 + key_5)) * (1.0 - (_e560 * 0.69));
    metal::float3 _e749 = env_2;
    metal::float3 _e756 = color_2;
    color_2 = _e756 + ((_e749 * fs_1) * (0.94 - (0.36 * rough_5)));
    metal::float3 _e758 = brdf(n_41, v_43, l_6, rough_5, f0_2);
    metal::float3 _e762 = sunColor(g);
    float _e765 = vis_2;
    metal::float3 _e769 = color_2;
    color_2 = _e769 + ((((metal::min(_e758, metal::float3(3.8)) * _e762) * nl_3) * _e765) * 1.71);
    if (enamel_1 || alloy_1) {
        float coat_8 = 0.048 + (0.332 * metal::pow(1.0 - _e106, 3.0));
        float _e781 = sat(metal::dot(r_24, l_6));
        float clear_5 = metal::pow(_e781, 249.0);
        metal::float3 _e784 = env_2;
        metal::float3 _e787 = sunColor(g);
        float _e788 = vis_2;
        metal::float3 _e795 = color_2;
        color_2 = _e795 + (coat_8 * ((_e784 * 0.78) + (((_e787 * _e788) * clear_5) * 4.1)));
    }
    if (aft_1 && enamel_1) {
        float fold_5 = metal::abs(x_10 - 0.925);
        float joint_8 = (z_4 + (0.722 * fold_5)) - (0.278 * metal::smoothstep(0.398, 0.493, fold_5));
        float contact_4 = metal::smoothstep(5.85, 6.34, joint_8);
        metal::float3 _e817 = color_2;
        color_2 = _e817 * (1.0 - (0.42 * contact_4));
        float jointMark_1 = 1.0 - metal::smoothstep(0.001, 0.008 + aa_8.x, metal::abs(joint_8 - 6.177));
        float hardware_1 = 1.0 - metal::smoothstep(0.005, 0.015 + aa_8.x, metal::length(metal::float2(joint_8 - 6.137, (metal::fract((fold_5 * 8.45) + 0.28) * 0.119) - 0.06)));
        metal::float3 _e861 = color_2;
        color_2 = _e861 * (1.0 - ((((0.24 * jointMark_1) + (0.32 * hardware_1)) * detail_4) * metal::smoothstep(0.17, 0.28, x_10)));
        float _e867 = band(z_4 * 0.938, 0.0038, aa_8.y);
        float _e875 = band((x_10 - (0.16 * z_4)) * 1.13, 0.003, aa_8.x);
        metal::float3 _e882 = color_2;
        color_2 = _e882 * (1.0 - ((0.27 * metal::max(_e867, _e875)) * detail_4));
    }
    if (aft_1 && alloy_1) {
        float grainMask_1 = 1.0 - metal::smoothstep(0.006, 0.037, aa_8.x + aa_8.y);
        float _e898 = noise(metal::float2(x_10 * 81.0, z_4 * 8.0), noise_tex, repeat_samp);
        float _e908 = noise(metal::float2(x_10 * 33.0, z_4 * 19.0), noise_tex, repeat_samp);
        float brush_3 = 1.0 + (grainMask_1 * ((0.37 * (_e898 - 0.5)) + (0.134 * (_e908 - 0.5))));
        float _e922 = sat(r_24.y);
        float broad_1 = ((0.16 + (0.37 * _e664)) + (0.23 * _e922)) + (0.11 * metal::pow(1.0 - _e106, 2.0));
        float _e939 = sat(1.0 - metal::abs(r_24.y - 0.15));
        float bandSky_1 = metal::pow(_e939, 8.0);
        float brushedLight_1 = (0.027 + (0.21 * bandSky_1)) * (0.18 + (0.82 * _e664));
        float seamShade_1 = 1.0 - (0.24 * (1.0 - metal::smoothstep(0.017, 0.093, metal::abs(x_10 - 0.925))));
        float _e968 = noise(metal::float2(x_10 * 5.0, z_4 * 11.0), noise_tex, repeat_samp);
        float brushedWear_1 = 0.83 + (0.17 * _e968);
        float soot_1 = 1.0 - (0.31 * metal::smoothstep(6.21, 7.09, z_4));
        metal::float3 skyLight_1 = metal::mix(metal::float3(0.79, 0.84, 0.94), metal::float3(1.0, 0.97, 0.89), _e664);
        metal::float3 _e989 = c_7;
        metal::float3 satinMetal_1 = (((_e989 * brush_3) * soot_1) * brushedWear_1) * ((broad_1 * skyLight_1) + (key_5 * 0.38));
        metal::float3 _e1001 = color_2;
        float _e1009 = c_7.y;
        color_2 = satinMetal_1 + (((brushedLight_1 * skyLight_1) + (metal::min(metal::float3(0.42), _e1001) * 0.16)) * metal::smoothstep(0.03, 0.19, _e1009));
        metal::float3 _e1013 = color_2;
        color_2 = _e1013 * seamShade_1;
        if (s_15.part == 9.0) {
            float folded_1 = metal::abs(x_10 - 0.925);
            float border_1 = metal::abs((z_4 + (0.46 * folded_1)) - 7.161);
            float wear_2 = 1.0 - metal::smoothstep(0.01, 0.13, border_1);
            metal::float3 darken_1 = metal::mix(metal::float3(0.75, 0.69, 0.63), metal::float3(1.0), metal::smoothstep(0.08, 0.28, border_1));
            metal::float3 _e1042 = color_2;
            float _e1048 = sat(nl_3 + 0.18);
            float _e1053 = c_7.y;
            color_2 = (_e1042 * darken_1) + metal::float3(((0.105 * wear_2) * _e1048) * metal::smoothstep(0.052, 0.14, _e1053));
        }
        if (s_15.local[1] < 0.0) {
            metal::float3 _e1062 = color_2;
            color_2 = _e1062 * 0.49;
        }
        if ((s_15.part == 14.0) && (x_10 < 0.23)) {
            float groove_1 = 1.0 - metal::smoothstep(0.004, 0.016 + aa_8.x, metal::abs(x_10 - 0.059));
            metal::float3 _e1085 = color_2;
            color_2 = _e1085 * (1.0 - ((0.49 * groove_1) * detail_4));
        }
    }
    if (glass_6) {
        metal::float3 tint_12 = metal::mix(metal::float3(0.009, 0.026, 0.045), metal::float3(0.126, 0.086, 0.044), metal::pow(1.0 - _e106, 1.6));
        metal::float3 _e1100 = env_2;
        float _e1115 = vis_2;
        float _e1118 = sat(metal::dot(r_24, l_6));
        color_2 = (tint_12 + (_e1100 * (0.13 + (0.26 * metal::pow(1.0 - _e106, 2.0))))) + ((metal::float3(0.95, 0.56, 0.22) * _e1115) * metal::pow(_e1118, 356.0));
    }
    bool _e1123 = at_night(g);
    if (_e1123) {
        float coat_9 = (0.024 + (0.033 * _e560)) + (0.084 * metal::pow(1.0 - _e106, 3.0));
        metal::float4 _e1138 = g.origin;
        metal::float3 _e1145 = night_air_reflection(s_15.p + _e1138.xyz, n_41, r_24, metal::min(0.94, rough_5 + 0.27), g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float horizonBand_1 = (metal::exp(-(metal::abs(r_24.y - 0.14)) * 22.0) * _e560) * _e664;
        float _e1162 = sat(metal::dot(n_41, metal::normalize(metal::float3(-0.68, 0.76, 0.14))));
        float diffuse_2 = (0.042 + (0.33 * metal::pow(_e664, 4.0))) + (0.67 * metal::pow(_e1162, 3.0));
        metal::float3 _e1174 = c_7;
        metal::float3 _e1175 = c_7;
        metal::float3 finish_4 = metal::mix(_e1174, metal::float3(metal::dot(_e1175, metal::float3(0.21, 0.72, 0.07))), 0.38);
        color_2 = (((finish_4 * metal::float3(0.021, 0.026, 0.034)) * diffuse_2) + ((coat_9 * _e1145) / (metal::float3(1.0) + (5.0 * _e1145)))) + (metal::float3(0.025, 0.028, 0.034) * horizonBand_1);
        if (x_10 > 3.8) {
            metal::float3 tip_2 = metal::float3(x_10 - 7.956, s_15.local[1] + 0.105, z_4 - 1.94);
            metal::float3 nav_1 = (s_15.local[0] > 0.0) ? metal::float3(0.002, 1.0, 0.19) : metal::float3(1.0, 0.007, 0.002);
            metal::float3 strip_2 = metal::float3(metal::max(0.0, metal::abs(x_10 - 5.805) - 1.355), (s_15.local[1] - 0.08) + (0.051 * (x_10 - 4.5)), z_4 - 1.7);
            metal::float3 _e1263 = color_2;
            color_2 = _e1263 + (((nav_1 * 0.115) * metal::exp(-(metal::dot(tip_2, tip_2)) * 5.0)) + (metal::float3(0.001, 0.012, 0.014) * metal::exp(-(metal::dot(strip_2, strip_2)) * 12.0)));
        }
        if ((z_4 > 5.8) && (x_10 < 2.4)) {
            metal::float3 hot_2 = metal::float3(x_10 - 0.925, s_15.local[1], z_4 - 7.09);
            float _e1289 = g.power.z;
            metal::float3 _e1291 = color_2;
            color_2 = _e1291 + ((metal::float3(0.055, 0.012, 0.002) * metal::exp(-(metal::dot(hot_2, hot_2)) * 1.63)) * _e1289);
        }
        if (metal::abs(s_15.paint.w - 10.0) < 0.2) {
            color_2 = s_15.paint.xyz * 0.21;
        }
        if (metal::abs(s_15.paint.w - 11.0) < 0.2) {
            color_2 = s_15.paint.xyz * 2.3;
        }
        if (metal::abs(s_15.paint.w - 4.0) < 0.2) {
            metal::float3 _e1322 = c_7;
            color_2 = 3.7 * _e1322;
        }
    }
    bool _e1325 = at_night(g);
    if ((!(_e1325) && (metal::abs(s_15.paint.w - 4.0) < 0.2)) || (metal::abs(s_15.paint.w - 6.0) < 0.2)) {
        metal::float3 _e1343 = c_7;
        float _e1348 = g.eye.w;
        metal::float3 _e1360 = color_2;
        color_2 = _e1360 + (_e1343 * (2.0 + (3.0 * metal::pow(metal::max(0.0, metal::sin(_e1348 * 6.28)), 20.0))));
    }
    if ((s_15.part == 9.0) && ((s_15.paint.w == 9.0) || (s_15.paint.w == 12.0))) {
        float heat_1 = g.power.z;
        metal::float2 local_11 = metal::float2(x_10 - 0.925, s_15.local[1]);
        float _e1390 = g.eye.w;
        float bar_1 = metal::abs(local_11.y + (0.019 * metal::sin((local_11.x * 6.0) + (_e1390 * 4.0))));
        float hot_3 = (1.0 - metal::smoothstep(0.02, 0.26, bar_1)) * (1.0 - (0.56 * metal::smoothstep(0.32, 0.65, metal::abs(local_11.x))));
        float _e1421 = g.eye.w;
        float _e1427 = noise((local_11 * metal::float2(17.0, 4.0)) + (_e1421 * metal::float2(0.7, 8.0)), noise_tex, repeat_samp);
        bool inner_3 = s_15.paint.w == 9.0;
        metal::float3 ramp_1 = metal::mix(metal::float3(1.0, 0.05, 0.008), metal::float3(1.0, 0.42, 0.081), hot_3);
        float sideFade_1 = 1.0 - (0.9 * metal::smoothstep(0.49, 0.706, metal::abs(local_11.x)));
        float gain_1 = (inner_3 ? (0.036 + ((2.16 * hot_3) * hot_3)) : (0.01 + (0.058 * hot_3))) * (0.56 + (0.65 * _e1427));
        float glint_4 = 1.0 - metal::smoothstep(0.13, 0.225, bar_1);
        metal::float3 _e1470 = c_7;
        metal::float3 reflected_2 = (_e1470 * ((fill_6 + (key_5 * 0.07)) + metal::float3(0.09))) * (inner_3 ? 0.28 : (0.47 + (glint_4 * 0.85)));
        float ember_1 = metal::smoothstep(0.1, 0.32, bar_1) * (0.69 + (0.31 * _e1427));
        float line_4 = 1.0 - metal::smoothstep(0.19, 0.46, metal::abs(local_11.x));
        metal::float3 _e1500 = color_2;
        bool _e1503 = at_night(g);
        color_2 = (_e1503 ? (_e1500 * 0.14) : reflected_2) + (((ramp_1 * heat_1) * gain_1) * sideFade_1);
        if (!(inner_3)) {
            float depth_8 = (z_4 + (0.17 * metal::abs(local_11.x))) + (0.032 * (_e1427 - 0.5));
            float recess_1 = 1.0 - metal::smoothstep(0.49, 0.73, metal::abs(local_11.x));
            float rail_1 = 1.0 - metal::smoothstep(0.18, 0.23, bar_1);
            float hotEdge_1 = 1.0 - metal::smoothstep(6.51, 6.96, depth_8);
            float _e1541 = sq((depth_8 - 6.65) * 10.1);
            float thinCore_1 = metal::exp(-(_e1541)) * recess_1;
            metal::float3 coreColor_1 = metal::mix(metal::float3(0.74, 0.026, 0.005), metal::float3(1.0, 0.243, 0.014), thinCore_1);
            bool _e1560 = at_night(g);
            metal::float3 _e1570 = color_2;
            color_2 = _e1570 + ((((heat_1 * coreColor_1) * ember_1) * ((hotEdge_1 * 0.33) + (thinCore_1 * (_e1560 ? 0.62 : 1.63)))) * (0.76 + (line_4 * 0.5)));
            metal::float3 _e1583 = color_2;
            color_2 = _e1583 + (((((heat_1 * rail_1) * hotEdge_1) * metal::float3(0.51, 0.097, 0.008)) * (0.54 + _e1427)) * sideFade_1);
        }
    }
    float _e1588 = g.aero.x;
    float _e1592 = g.pulse.x;
    float _e1596 = g.pulse.y;
    if (metal::max(_e1588, metal::max(_e1592, _e1596)) > 0.007) {
        metal::float4 _e1604 = g.eye;
        MistPixel _e1611 = mist_volume(-(v_43), metal::length(_e1604.xyz - s_15.p), s_15.clip.xy, g, noise_tex, repeat_samp);
        metal::float3 _e1612 = color_2;
        color_2 = metal::mix(_e1612, _e1611.color.xyz, _e1611.color.w);
    }
    metal::float3 _e1618 = color_2;
    metal::float4 _e1619 = tonemap(_e1618);
    return skin_fsOutput { _e1619 };
}


struct covered_vsInput {
    metal::float4 rect [[attribute(0)]];
};
struct covered_vsOutput {
    metal::float4 member_48 [[position]];
};
vertex covered_vsOutput covered_vs(
  covered_vsInput varyings_48 [[stage_in]]
, uint i_5 [[vertex_id]]
) {
    const auto rect = varyings_48.rect;
    metal::float2 _e4 = corner(i_5);
    metal::float2 p_92 = metal::select(rect.xy, rect.zw, _e4 > metal::float2(0.0));
    return covered_vsOutput { metal::float4(p_92, 1.0, 1.0) };
}


struct covered_fsOutput {
    metal::float4 member_49 [[color(0)]];
};
fragment covered_fsOutput covered_fs(
) {
    return covered_fsOutput { metal::float4(0.0, 0.0, 0.0, 0.0) };
}


struct facade_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct facade_fsOutput {
    metal::float4 member_50 [[color(0)]];
};
fragment facade_fsOutput facade_fs(
  facade_fsInput varyings_50 [[stage_in]]
, metal::float4 clip_26 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, device type_15 const& vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device type_15 const& blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_16 = { clip_26, varyings_50.p, varyings_50.n, varyings_50.paint, varyings_50.local, varyings_50.part, varyings_50.occlusion };
    Surface f_2 = {};
    f_2 = s_16;
    f_2.part = 3.5;
    Surface _e4 = f_2;
    metal::float4 _e5 = landscape(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return facade_fsOutput { _e5 };
}


struct facade_clip_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct facade_clip_fsOutput {
    metal::float4 member_51 [[color(0)]];
};
fragment facade_clip_fsOutput facade_clip_fs(
  facade_clip_fsInput varyings_51 [[stage_in]]
, metal::float4 clip_27 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, device type_15 const& vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device type_15 const& blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_17 = { clip_27, varyings_51.p, varyings_51.n, varyings_51.paint, varyings_51.local, varyings_51.part, varyings_51.occlusion };
    Surface f_3 = {};
    float _e6 = g.origin.y;
    if ((s_17.p.y + _e6) < 0.0) {
        metal::discard_fragment();
    }
    f_3 = s_17;
    f_3.part = 3.5;
    Surface _e13 = f_3;
    metal::float4 _e14 = landscape(_e13, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return facade_clip_fsOutput { _e14 };
}


struct terrain_fsInput {
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
struct terrain_fsOutput {
    metal::float4 member_52 [[color(0)]];
};
fragment terrain_fsOutput terrain_fs(
  terrain_fsInput varyings_52 [[stage_in]]
, metal::float4 clip_28 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, device type_15 const& vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device type_15 const& surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device type_15 const& blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_18 = { clip_28, varyings_52.p, varyings_52.n, varyings_52.paint, varyings_52.local, varyings_52.part, varyings_52.occlusion };
    Surface f_4 = {};
    f_4 = s_18;
    f_4.part = 0.0;
    Surface _e4 = f_4;
    metal::float4 _e5 = landscape(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
    return terrain_fsOutput { _e5 };
}
