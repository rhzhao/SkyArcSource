#include <metal_raytracing>
// language: metal2.4
// duo219 JF1-01 on
#include <metal_stdlib>
#include <simd/simd.h>

using metal::uint;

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
    type_6 pools = type_6 {metal::float4(9010.0, 907.0, -4660.0, 92.0), metal::float4(5058.0, 863.0, -7276.0, 65.0), metal::float4(5625.0, 502.0, -4142.0, 72.0)};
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





float curb_line(
    float distance,
    float half_width,
    float pixel
) {
    float radius_2 = metal::max(0.012, pixel * 0.5);
    float _e14 = sat(half_width / radius_2);
    return (1.0 - metal::smoothstep(half_width - radius_2, half_width + radius_2, metal::abs(distance))) * _e14;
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































MeshIn unpack_survey(
    Survey vertex_
) {
    int tag_1 = vertex_.type_normal.w;
    metal::int3 n_31 = vertex_.type_normal.xyz;
    metal::float3 normal_3 = metal::all(n_31 == metal::int3(0)) ? metal::float3(0.6, -0.8, 0.0) : (static_cast<metal::float3>(n_31) / metal::float3(127.0));
    return MeshIn {vertex_.p, normal_3, metal::float4(vertex_.u, static_cast<metal::float2>(vertex_.vw) / metal::float2(1024.0), vertex_.info), (tag_1 == 127) ? 3.5 : static_cast<float>(tag_1)};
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
                    metal::float3 pos_4 = metal::float3(_e332, v_16.p.z) + metal::float3(0.0, 128.0, 8.31);
                    metal::float2 _e343 = rotate(pos_4.xz, -0.486);
                    metal::float2 xz_7 = _e343 + centre_1;
                    world_1 = metal::float3(xz_7.x, pos_4.y, xz_7.y);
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

CityHit f1_shadow_query(
    metal::float3 p_17,
    metal::float3 ray_3,
    float limit_2,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {
    CityHit miss = CityHit {limit_2, {}, metal::float3(0.0), metal::float4(0.0)};
    float _e12 = g.optics.x;
    if (_e12 < 0.5) {
        return miss;
    }
    {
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
}

float f1_town_sun(
    metal::float3 p_24,
    float dist_5,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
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
    CityHit _e60 = f1_shadow_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, g, nativeScene);
    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));
}

metal::float3 f1_page_night(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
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
    if (((s_20.part == 4.0) || ((s_20.part == 3.5) && (k_8 == 47.0))) || ((s_20.part >= 90.0) && (k_8 == 4.0))) {
        metal::float3 _e215 = c_22;
        return (airport ? 1.12 : 4.6) * _e215;
    }
    {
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
    metal::float3 _e888 = c_22;
    metal::float3 _e889 = lit_1;
    return (_e888 * _e889) * (1.0 - (0.32 * s_20.occlusion.y));
}

metal::float3 f1_core_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 c_19 = a_8.xyz;
    metal::float2 uv_3 = {};
    float k_6 = metal::rint(a_8.w);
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
    float _e1137 = curb_line(metal::fract(p_42.y * 0.193) - 0.5, 0.036, fp_6 * 0.193);
    float _e1141 = noise(p_42.xz * 0.23, noise_tex, repeat_samp);
    metal::float3 _e1154 = c_19;
    c_19 = _e1154 * ((0.85 + (0.16 * _e1141)) - ((0.21 * _e1137) * (1.0 - metal::abs(n_12.y))));
    metal::float3 _e1156 = c_19;
    return _e1156;
}

metal::float3 f1_forward(
    Surface s_22,
    metal::float3 p_72, metal::float3 n_27, float dist_16, float footprint_1,
    float light_5, float vis_3, metal::float3 c_23,
    bool base_5, float jet_1, float contact_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 finish = {};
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
        return _e2521;
    }
    float material_1 = metal::rint(s_22.paint.w);
    if (((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) || (material_1 == 64.0)) {
        metal::float3 _e2387 = c_23;
        metal::float3 _e2388 = n_27;
        metal::float3 _e2389 = wall_finish((material_1 == 64.0) ? 39.0 : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
        metal::float3 _e2390 = n_27;
        float _e2391 = vis_3;
        metal::float3 _e2394 = c_23;
        metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
        return _e2395 * (1.0 - (0.18 * s_22.occlusion.y));
    }
    if ((s_22.paint.w == 47.0) || (s_22.paint.w == 53.0)) {
        metal::float3 _e2286 = c_23;
        float _e2294 = g.sun.w;
        return _e2286 * metal::mix(4.2, 0.79, metal::smoothstep(0.24, 0.79, _e2294));
    }
    metal::float3 _e2526 = n_27;
    float _e2527 = vis_3;
    metal::float3 _e2529 = f1_core_paving(s_22.paint, p_72, footprint_1, _e2526, noise_tex, repeat_samp);
    c_23 = _e2529;
    if ((((s_22.paint.w >= 24.0) && (s_22.paint.w <= 28.0)) || (s_22.paint.w == 46.0)) || (s_22.paint.w == 48.0)) {
        metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
        metal::float3 _e2551 = c_23;
        c_23 = _e2551 * _e2549.x;
    }
    metal::float3 _e3031 = c_23;
    metal::float3 _e3032 = n_27;
    float _e3033 = vis_3;
    float _e3038 = jet_1;
    float _e3039 = contact_1;
    metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);
    metal::float3 lit_9 = _e3040 * (1.0 - (0.18 * (base_5 ? 0.0 : s_22.occlusion.y)));
    return lit_9;
}

bool f1_at_night(
    constant Globals& g
) {
    float _e3 = g.sun.w;
    bool _e6 = sunset(g);
    return (_e3 == 0.0) && !(_e6);
}

metal::float4 f1_opaque_core(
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
    metal::raytracing::primitive_acceleration_structure nativeScene,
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
    bool _e60 = f1_at_night(g);
    if (_e60) {
        metal::float3 _e61 = n_27;
        metal::float3 _e62 = f1_page_night(s_22, p_72, _e61, footprint_1, g, noise_tex, repeat_samp, twilight_map, blocks, _buffer_sizes);
        metal::float3 _e64 = fog(_e62, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e65 = tonemap(_e64);
        return _e65;
    }
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_72.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0) < 710.0) && (metal::abs(runway_q.y) < 2210.0);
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
        float _e163 = g.optics.x;
        if (_e163 < 0.5) {
            float _e167 = district_shadow(s_22.p, g, shadow_sampler, district_depth);
            float _e168 = vis_3;
            vis_3 = _e168 * _e167;
        } else {
            float _e173 = g.origin.w;
            if (_e173 < 0.5) {
                float _e176 = f1_town_sun(p_72, dist_16, g, nativeScene, blocks, _buffer_sizes);
                float _e177 = vis_3;
                vis_3 = _e177 * _e176;
            }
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
    if (landing_1) {
        float _e3030 = gear_contact(s_22.p, g);
        contact_1 = _e3030;
    }
    metal::float3 lit_9 = f1_forward(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, base_5, jet_1, contact_1, g, noise_tex, repeat_samp, height_tex, blocks, _buffer_sizes);
    metal::float3 _e3051 = fog(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap(_e3051);
    return _e3052;
}



































struct sky_vsInput {
};
struct sky_vsOutput {
    metal::float4 clip [[position]];
    metal::float2 uv [[user(loc0), center_perspective]];
};



struct cloud_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct cloud_fsOutput {
    metal::float4 member_1 [[color(0)]];
};



struct sky_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct sky_fsOutput {
    metal::float4 member_2 [[color(0)]];
};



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



struct solar_depthInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct solar_depthOutput {
    float member_5 [[depth(any)]];
};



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



struct leaf_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};



struct mist_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct mist_fsOutput {
    metal::float4 color [[color(0)]];
    float z [[depth(any)]];
};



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



struct eddy_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float2 gain [[user(loc1), center_perspective]];
};
struct eddy_fsOutput {
    metal::float4 member_10 [[color(0)]];
};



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



struct shadow_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::float3 n [[attribute(1)]];
    metal::float4 c [[attribute(2)]];
    float part [[attribute(3)]];
};
struct shadow_vsOutput {
    metal::float4 member_12 [[position]];
};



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



struct plume_vsInput {
};
struct plume_vsOutput {
    metal::float4 clip [[position]];
    metal::float3 q [[user(loc0), center_perspective]];
    metal::float3 eye [[user(loc1), center_perspective]];
    float side [[user(loc2), center_perspective]];
};



struct plume_fsInput {
    metal::float3 q [[user(loc0), center_perspective]];
    metal::float3 eye [[user(loc1), center_perspective]];
    float side [[user(loc2), center_perspective]];
};
struct plume_fsOutput {
    metal::float4 member_32 [[color(0)]];
};



struct spray_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float4 tint [[user(loc1), center_perspective]];
    metal::float2 brush [[user(loc2), center_perspective]];
};
struct spray_fsOutput {
    metal::float4 member_33 [[color(0)]];
};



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



struct crest_fsInput {
    metal::float3 st [[user(loc0), center_perspective]];
    metal::float2 amp [[user(loc1), center_perspective]];
};
struct crest_fsOutput {
    metal::float4 member_35 [[color(0)]];
};



struct obstruction_vsInput {
    metal::float4 lamp [[attribute(0)]];
};
struct obstruction_vsOutput {
    metal::float4 pos [[position]];
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float4 tint [[user(loc1), center_perspective]];
    metal::float2 brush [[user(loc2), center_perspective]];
};



struct obstruction_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float4 tint [[user(loc1), center_perspective]];
    metal::float2 brush [[user(loc2), center_perspective]];
};
struct obstruction_fsOutput {
    metal::float4 member_37 [[color(0)]];
};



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



struct shock_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct shock_fsOutput {
    metal::float4 member_46 [[color(0)]];
};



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



struct covered_vsInput {
    metal::float4 rect [[attribute(0)]];
};
struct covered_vsOutput {
    metal::float4 member_48 [[position]];
};



struct covered_fsOutput {
    metal::float4 member_49 [[color(0)]];
};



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
    metal::float4 _e5 = f1_opaque_core(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, nativeScene, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);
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

