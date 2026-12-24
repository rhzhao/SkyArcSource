#include <metal_raytracing>
// language: metal2.4
#include <metal_stdlib>
#include <simd/simd.h>

using metal::uint;

struct _mslBufferSizes {
    uint size13;
    uint size16;
    uint size18;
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
struct CragField {
    metal::packed_float3 tint;
    float seam;
    float grit;
};
struct TerrainShare {
    CragField crag;
    bool cragged;
    char _pad2[3];
    float relief;
    float hull;
    float open;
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
constant float CROWN_FADE = 720.0;
constant float CROWN_END = 1240.0;
constant float TOWN_END = 6500.0;
constant float TOWN_FADE = 4500.0;
constant float DETAIL_FADE = 2360.0;
constant float DETAIL_END = 3300.0;
constant uint FLEET = 589824u;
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
    metal::float4 s_24 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::float4(1.0) + (0.44 * s_24));
    return metal::float3(metal::dot(amplitude, s_24 + (0.22 * ((s_24 * s_24) - metal::float4(0.5)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
}

metal::float3 swell(
    metal::float2 xz,
    float t_2
) {
    float u_3 = metal::dot(xz, metal::float2(0.009, -0.018)) + (0.114 * t_2);
    float v_22 = metal::dot(xz, metal::float2(0.029, 0.013)) - (0.193 * t_2);
    metal::float2 p_75 = xz + metal::float2((7.2 * metal::sin(u_3)) + (2.3 * metal::cos(v_22)), (4.8 * metal::sin(v_22)) - (5.3 * metal::cos(u_3)));
    metal::float3 _e52 = packet(p_75, t_2, metal::float4(0.382, 0.222, 0.153, 0.091), metal::float4(0.07, 0.098, 0.137, 0.178), metal::float4(0.032, 0.027, -0.024, 0.115), metal::float4(0.0, 1.36, 3.41, 5.235));
    metal::float3 _e73 = packet(p_75, t_2, metal::float4(0.041, 0.037, 0.026, 0.018), metal::float4(-0.066, 0.24, 0.169, 0.045), metal::float4(0.132, 0.042, -0.133, 0.203), metal::float4(4.68, 1.1, 2.65, 3.92));
    metal::float3 h_1 = _e52 + _e73;
    float a_9 = ((7.2 * h_1.y) * metal::cos(u_3)) + ((5.3 * h_1.z) * metal::sin(u_3));
    float b_2 = ((4.8 * h_1.z) * metal::cos(v_22)) - ((2.3 * h_1.y) * metal::sin(v_22));
    return metal::float3(h_1.x, (h_1.y + (0.009 * a_9)) + (0.029 * b_2), (h_1.z - (0.018 * a_9)) + (0.013 * b_2)) * 2.2432432;
}

metal::float2 rotate(
    metal::float2 v_11,
    float a_4
) {
    return metal::float2((metal::cos(a_4) * v_11.x) - (metal::sin(a_4) * v_11.y), (metal::sin(a_4) * v_11.x) + (metal::cos(a_4) * v_11.y));
}

metal::float3 aircraft_hinge(
    uint id_1,
    constant Globals& g
) {
    metal::float4 _e30 = g.tail;
    float _e37 = g.tail[id_1 - 1u];
    return metal::float3(_e30.zw, _e37);
}

metal::float4 wheel_hub(
    uint i_6,
    constant Globals& g
) {
    float side_4 = (i_6 == 1u) ? -1.0 : 1.0;
    return (i_6 == 0u) ? metal::float4(0.0, -1.7, -5.13, 0.3) : metal::float4(2.17 * side_4, -1.6, 1.02, 0.4);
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
    metal::float2 i_21 = metal::floor(p_2);
    metal::float2 v_23 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_21 + ((v_23 * v_23) * (metal::float2(3.0) - (2.0 * v_23)))) + metal::float2(0.5)) / metal::float2(256.0), metal::level(0.0));
    return _e20.x;
}

float noise3_(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_22 = metal::floor(p_3);
    metal::float3 f_6 = metal::fract(p_3);
    metal::float3 a_10 = (f_6 * f_6) * (metal::float3(3.0) - (2.0 * f_6));
    metal::float2 u_4 = ((i_22.xy + (metal::float2(37.0, 17.0) * i_22.z)) + a_10.xy) + metal::float2(0.5);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::float2(256.0), metal::level(0.0));
    metal::float2 v_24 = _e28.xy;
    return metal::mix(v_24.x, v_24.y, a_10.z);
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
    int i_7 = 0;
    metal::float2x2 r_8 = metal::float2x2(metal::float2(1.58, 1.29), metal::float2(-1.29, 1.58));
    u = p_4;
    bool loop_init = true;
    while(true) {
        if (!loop_init) {
            int _e33 = i_7;
            i_7 = _e33 + 1;
        }
        loop_init = false;
        int _e15 = i_7;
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
    metal::float2 uv_6 = metal::clamp((xz_1 * (edge / 49152.0)) + metal::float2(0.5 * edge), metal::float2(0.0), metal::float2(edge - 0.001));
    metal::int2 m = static_cast<metal::int2>(uv_6);
    metal::float2 d_6 = metal::fract(uv_6);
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

float horizon_height(
    metal::int2 q_4,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    metal::float4 bytes = ridge_mask.read(metal::uint2(q_4), 0);
    float _e9 = g.sun.y;
    metal::float2 packed = (_e9 > 0.5) ? bytes.xy : bytes.zw;
    return (metal::dot(metal::rint(packed * 255.0), metal::float2(256.0, 1.0)) / 12.0) - 512.0;
}

bool no_direct_sun(
    constant Globals& g
) {
    return false;
}

float horizon_coverage(
    metal::float3 p_5,
    bool water,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    float bank = {};
    bool _e2 = no_direct_sun(g);
    if (_e2 || metal::any(metal::abs(p_5.xz) > metal::float2(24576.0))) {
        return 0.0;
    }
    float edge_1 = static_cast<float>(metal::uint2(ridge_mask.get_width(0), ridge_mask.get_height(0)).x - 1u);
    if (edge_1 < 1.0) {
        return 0.0;
    }
    metal::float2 uv_7 = metal::clamp((p_5.xz * (edge_1 / 49152.0)) + metal::float2(0.5 * edge_1), metal::float2(0.0), metal::float2(edge_1 - 0.001));
    metal::int2 q_13 = static_cast<metal::int2>(uv_7);
    metal::float2 f_7 = metal::fract(uv_7);
    float _e37 = horizon_height(q_13, g, ridge_mask);
    float _e42 = horizon_height(q_13 + metal::int2(1, 0), g, ridge_mask);
    float _e47 = horizon_height(q_13 + metal::int2(0, 1), g, ridge_mask);
    float _e51 = horizon_height(q_13 + metal::int2(1), g, ridge_mask);
    metal::float4 h_2 = metal::float4(_e37, _e42, _e47, _e51);
    metal::float4 o_3 = metal::smoothstep(metal::float4(0.25), metal::float4(2.25), h_2 - metal::float4(p_5.y));
    float coverage_1 = metal::mix(metal::mix(o_3.x, o_3.y, f_7.x), metal::mix(o_3.z, o_3.w, f_7.x), f_7.y);
    float low = metal::min(metal::min(h_2.x, h_2.y), metal::min(h_2.z, h_2.w));
    if (((water || (p_5.y <= 1.5)) || (low <= -511.9)) || (low <= (p_5.y - 16.0))) {
        return coverage_1;
    }
    bank = p_5.y;
    if ((metal::abs(p_5.y - 738.0) < 5.0) && metal::all(metal::abs(p_5.xz - metal::float2(-6800.0, 4340.0)) < metal::float2(3150.0, 2110.0))) {
        bank = metal::abs(p_5.y - 738.0);
    } else {
        if ((metal::abs(p_5.y - 1264.0) < 5.0) && metal::all(metal::abs(p_5.xz - metal::float2(8920.0, -7930.0)) < metal::float2(2230.0, 2940.0))) {
            bank = metal::abs(p_5.y - 1264.0);
        } else {
            if ((metal::abs(p_5.y - 20.2) < 5.7) && metal::all(metal::abs(p_5.xz - metal::float2(2392.0, -2968.0)) < metal::float2(2360.0, 2600.0))) {
                bank = metal::min(metal::abs(p_5.y - 19.6), metal::abs(p_5.y - 20.8));
            }
        }
    }
    float y_1 = metal::mix(metal::mix(h_2.x, h_2.y, f_7.x), metal::mix(h_2.z, h_2.w, f_7.x), f_7.y);
    float _e175 = bank;
    float plane_weight = metal::smoothstep(1.5, 5.0, _e175) * (1.0 - metal::smoothstep(8.0, 16.0, p_5.y - low));
    return metal::mix(coverage_1, metal::smoothstep(0.25, 2.25, y_1 - p_5.y), plane_weight);
}

float horizon_shadow(
    metal::float3 p_6,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    float _e2 = horizon_coverage(p_6, false, g, ridge_mask);
    return _e2;
}

float district_shadow(
    metal::float3 p_7,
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
    metal::float4 v_25 = _e12 * metal::float4(p_7, 1.0);
    metal::float2 uv_8 = (v_25.xy * metal::float2(0.5, -0.5)) + metal::float2(0.5);
    float edge_2 = metal::max(metal::abs(uv_8.x - 0.5), metal::abs(uv_8.y - 0.5));
    if (((edge_2 > 0.498) || (v_25.z <= 0.0)) || (v_25.z >= 1.0)) {
        return 1.0;
    }
    float visibility_1 = district_depth.sample_compare(shadow_sampler, uv_8, v_25.z - 0.000245);
    return metal::mix(0.26 + (0.74 * visibility_1), 1.0, metal::smoothstep(0.424, 0.495, edge_2));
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
    return false;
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
    return false;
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
    metal::float2 p_8
) {
    metal::float2 core = (p_8 - metal::float2(2250.0, -2970.0)) * metal::float2(0.0003, 0.00023);
    metal::float2 port = (p_8 - metal::float2(1010.0, 6200.0)) * metal::float2(0.00049, 0.00034);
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
    metal::float3 clear_1 = metal::mix(metal::float3(0.49, 0.339, 0.241), metal::float3(0.399, 0.528, 0.682), _e33);
    float _e46 = g.sun.w;
    metal::float3 overcast = metal::mix(metal::float3(0.287, 0.237, 0.216), metal::float3(0.336, 0.407, 0.462), _e46);
    float _e51 = g.climate.x;
    float _e54 = sat(_e51 * 0.46);
    return metal::mix(clear_1, overcast, _e54);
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
    float y_2 = metal::max(rd_1.y, 0.0);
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
    metal::float3 zenith = metal::mix(metal::float3(0.065, 0.095, 0.183), metal::float3(0.036, 0.061, 0.156), metal::smoothstep(0.3, 0.96, y_2));
    c_9 = metal::mix(metal::float3(0.18, 0.17, 0.222), zenith, 1.0 - metal::exp(-(y_2) * 4.3));
    metal::float3 _e79 = c_9;
    c_9 = _e79 + ((((metal::float3(0.95, 0.195, 0.008) * metal::exp(-(y_2) * 36.0)) * _e11) * _e11) * _e11);
    float _e89 = sq((y_2 - 0.046) * 18.0);
    metal::float3 _e95 = c_9;
    c_9 = _e95 + (((metal::float3(0.44, 0.148, 0.01) * metal::exp(-(_e89))) * _e11) * _e11);
    float _e105 = sq((y_2 - 0.145) * 8.5);
    metal::float3 _e115 = c_9;
    c_9 = _e115 + (((metal::float3(0.15, 0.058, 0.074) * metal::exp(-(_e105))) * _e11) * (0.4 + (0.6 * _e11)));
    float _e125 = sq((y_2 - 0.29) * 5.0);
    metal::float3 _e134 = c_9;
    c_9 = _e134 + ((metal::float3(0.039, 0.027, 0.05) * metal::exp(-(_e125))) * (0.35 + (0.65 * _e11)));
    float top = 0.016 + (0.95 * dep);
    float reach_1 = metal::smoothstep(0.05, 0.85, _e13);
    float shadow_1 = 1.0 - metal::smoothstep(top - 0.028, top + 0.025, y_2);
    metal::float3 _e150 = c_9;
    c_9 = metal::mix(_e150, metal::float3(0.055, 0.134, 0.215), (shadow_1 * reach_1) * 0.94);
    float _e168 = sq(((y_2 - top) - 0.062) / 0.048);
    metal::float3 _e173 = c_9;
    c_9 = _e173 + ((metal::float3(0.125, 0.047, 0.062) * metal::exp(-(_e168))) * reach_1);
    metal::float3 _e175 = c_9;
    return metal::mix(_e175, metal::float3(0.148, 0.122, 0.19), haze * 0.85);
}

float tw_sun_reach(
    metal::float3 p_9,
    constant Globals& g
) {
    float _e4 = g.sun.y;
    metal::float4 _e9 = g.sun;
    float dep_1 = -(_e4) - (metal::dot(p_9.xz, metal::normalize(_e9.xz)) / EARTH_RADIUS);
    return metal::smoothstep(-0.0046, 0.0046, metal::sqrt((2.0 * metal::max(p_9.y, 0.0)) / EARTH_RADIUS) - dep_1);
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
    metal::float2 uv_9 = (w_2 / metal::float2(245760.0)) + metal::float2(0.5);
    if (metal::any(metal::abs(uv_9 - metal::float2(0.5)) > metal::float2(0.499))) {
        return c_10;
    }
    metal::float4 _e58 = twilight_map.sample(repeat_samp, uv_9, metal::level(0.0));
    metal::float2 cover = _e58.xy;
    float amount = high ? cover.x : cover.y;
    if (amount < 0.002) {
        return c_10;
    }
    metal::float2 _e66 = rotate(w_2, -0.47);
    float _e71 = noise(_e66 * metal::float2(0.003, 0.009), noise_tex, repeat_samp);
    float _e74 = noise(w_2 * 0.0137, noise_tex, repeat_samp);
    float dens = amount * metal::mix((0.52 + (0.65 * _e71)) + (0.3 * _e74), 1.0, metal::smoothstep(48.0, 260.0, _e40));
    float alpha_3 = (dens * metal::smoothstep(0.0, 60.0, t_6)) * (1.0 - metal::smoothstep(far_1.x, far_1.y, t_6));
    if (alpha_3 < 0.002) {
        return c_10;
    }
    float _e103 = tw_sun_reach(metal::float3(w_2.x, alt, w_2.y), g);
    float _e107 = g.climate.x;
    float _e110 = sat(_e107 * 0.5);
    float lit_2 = _e103 * (1.0 - (0.62 * _e110));
    metal::float4 _e118 = g.sun;
    float _e121 = sat(metal::dot(rd_3, _e118.xyz));
    float thin = 1.0 - metal::smoothstep(0.12, 0.68, dens);
    metal::float3 shade_2 = high ? metal::float3(0.118, 0.09, 0.156) : metal::float3(0.074, 0.06, 0.132);
    float _e144 = sq(_e121);
    float _e145 = sq(_e144);
    metal::float3 warm = metal::mix(metal::float3(0.64, 0.24, 0.27), metal::float3(0.9, 0.47, 0.23), _e145);
    metal::float3 light_3 = (shade_2 * (0.86 + (0.14 * thin))) + (((warm * lit_2) * (0.3 + (0.42 * thin))) * (0.55 + (((0.95 * _e121) * _e121) * _e121)));
    metal::float3 _e166 = marine_scatter(rd_3, g);
    return metal::mix(c_10, metal::mix(light_3, _e166, 0.75 * (1.0 - metal::exp(-(t_6) / 46000.0))), alpha_3);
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
        float y_3 = metal::max(0.0, rd_6.y);
        float air = metal::exp(-5.2 * y_3);
        metal::float3 _e13 = horizon(g);
        return metal::mix(metal::float3(0.002, 0.0055, 0.019), _e13, air);
    }
    metal::float4 _e17 = g.sun;
    float _e20 = sat(metal::dot(rd_6, _e17.xyz));
    float y_4 = metal::max(rd_6.y, 0.0);
    float _e35 = g.sun.w;
    metal::float3 clear_2 = metal::mix(metal::float3(0.024, 0.096, 0.202), metal::float3(0.015, 0.094, 0.295), _e35);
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
        metal::float3 violet = metal::mix(metal::float3(0.063, 0.052, 0.18), metal::float3(0.042, 0.032, 0.121), metal::smoothstep(0.31, 0.94, y_4));
        metal::float3 _e84 = horizon(g);
        metal::float3 belt = metal::mix(_e84, violet, 1.0 - metal::exp(-(y_4) * 5.7));
        float _e100 = sq((y_4 - 0.115) * 7.4);
        metal::float3 rose = metal::float3(0.075, 0.019, 0.027) * metal::exp(-(_e100));
        metal::float3 glow = (metal::float3(0.55, 0.187, 0.036) * metal::pow(_e20, 6.0)) * metal::exp(-(y_4) * 3.2);
        metal::float3 _e116 = sunColor(g);
        metal::float3 disc = _e116 * (((0.295 * metal::pow(_e20, 23.0)) + (0.65 * metal::pow(_e20, 162.0))) + (1.22 * metal::pow(_e20, 920.0)));
        return metal::mix(((belt + rose) + glow) + disc, metal::float3(0.155, 0.127, 0.196) + (0.24 * disc), haze_2 * 0.88);
    }
    metal::float3 zenith_1 = metal::mix(clear_2, metal::float3(0.136, 0.206, 0.303), _e43 * (1.0 - above));
    metal::float3 _e153 = horizon(g);
    c_13 = metal::mix(_e153, zenith_1, 1.0 - metal::exp(-(y_4) * metal::mix(6.2, 3.6, _e43)));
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
    metal::float3 q_14 = eye_3 - pivot.xyz;
    if (metal::dot(q_14, q_14) > 1260000.0) {
        return c_14;
    }
    metal::float3 inv = metal::float3(1.0) / metal::float3(98.0, 55.0, pivot.w * 1.27);
    metal::float3 axis = rd_8 * inv;
    metal::float3 origin = q_14 * inv;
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
    metal::float3 uv_10 = ((q_14 + ((rd_8 * (enter + leave)) * 0.5)) * 0.049) + (metal::float3(0.47, -0.58, 0.17) * _e83);
    float _e86 = noise3_(uv_10, noise_tex, repeat_samp);
    float _e91 = noise3_(uv_10 * 2.4, noise_tex, repeat_samp);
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
    metal::float3 p_10,
    constant Globals& g
) {
    bool _e1 = afterglow(g);
    if (_e1) {
        return (p_10 * metal::float3(0.00037, 0.00064, 0.00037)) + metal::float3(0.0, 42.0, 3.81);
    }
    float shear = (p_10.y - 2560.0) * 0.00034;
    metal::float2 _e17 = marine_drift(g);
    float _e28 = g.eye.w;
    metal::float3 drift = (metal::float3(9.6 + (shear * 5.0), 0.25, -3.2) * _e28) - (metal::float3(_e17.x, 0.0, _e17.y) * 1.54);
    return ((p_10 + drift) * metal::float3(0.00037, 0.00064, 0.00037)) + metal::float3(0.0, 42.0, 3.81);
}

float mass(
    metal::float3 q_5,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e1 = noise3_(q_5, noise_tex, repeat_samp);
    float _e6 = noise3_(q_5 * 2.16, noise_tex, repeat_samp);
    float _e12 = noise3_(q_5 * 4.48, noise_tex, repeat_samp);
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
    float h_3 = (pos.y - LOW) / 2100.0;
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
    float padding = metal::smoothstep(0.27, 0.68, h_3) * (1.0 - metal::smoothstep(0.74, 0.98, h_3));
    float _e118 = curl;
    float d_7 = ((bulk + details) - (((1.0 - padding) * 0.031) * (1.0 - _e58))) + ((0.021 * padding) * (_e118 - 0.5));
    float _e125 = sat(d_7 * 7.8);
    return (_e125 * metal::smoothstep(0.0, 0.21, h_3)) * (1.0 - metal::smoothstep(0.69, 1.0, h_3));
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
        metal::float3 shade_3 = (base_2 * (0.65 + (0.35 * multiple))) + (metal::float3(0.038, 0.012, 0.03) * under);
        float _e245 = sq(sun);
        float _e246 = sq(_e245);
        metal::float3 rim = metal::mix(metal::float3(0.66, 0.221, 0.243), metal::float3(1.19, 0.515, 0.223), _e246);
        float _e249 = tw_sun_reach(pl, g);
        bool _e250 = afterglow(g);
        float reach_2 = _e250 ? _e249 : 1.0;
        float lit_3 = ((((direct_2 * (0.36 + (0.6 * _e159))) * forward) + (0.092 * _e159)) + (0.36 * silver)) * reach_2;
        return metal::mix(shade_3 + (rim * lit_3), (scattered * metal::float3(0.83, 0.75, 0.9)) + ((rim * lit_3) * 0.35), _e16);
    }
    float _e286 = g.sun.w;
    metal::float3 warm_1 = metal::mix(metal::float3(1.26, 0.71, 0.4), metal::float3(1.0), _e286);
    metal::float3 _e288 = sunColor(g);
    return scattered + ((_e288 * warm_1) * ((((0.169 * multiple) + ((direct_2 * (0.56 + (0.63 * _e159))) * forward)) + (0.142 * _e159)) + (0.48 * silver)));
}

metal::float4 volume(
    metal::float3 p_11,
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
    int i_8 = 1;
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
            int _e119 = i_8;
            i_8 = _e119 + 1;
        }
        loop_init_1 = false;
        int _e51 = i_8;
        if (_e51 <= count_1) {
        } else {
            break;
        }
        {
            int _e53 = i_8;
            float t0_ = metal::min(static_cast<float>(_e53) / n_1, budget);
            float _e67 = sq(metal::max(0.0, t0_ - 0.38) / (budget - 0.38));
            float u_5 = metal::min(1.0, t0_ + ((1.0 - budget) * _e67));
            float b_5 = metal::mix(span.x, span.y, u_5 * (0.18 + (u_5 * 0.82)));
            float _e79 = a_5;
            float t_7 = metal::mix(_e79, b_5, seed);
            metal::float3 pl_1 = p_11 + (rd_9 * t_7);
            float _e83 = a_5;
            float _e85 = cloud_density(pl_1, b_5 - _e83, g, noise_tex, repeat_samp);
            if (_e85 > 0.0005) {
                float _e88 = a_5;
                metal::float3 _e90 = density_color(pl_1, _e85, _e27, b_5 - _e88, g, noise_tex, repeat_samp);
                float _e92 = a_5;
                float alpha_4 = 1.0 - metal::exp((-(_e85) * (b_5 - _e92)) * 0.00425);
                float _e106 = trans;
                metal::float3 _e109 = inscatter;
                inscatter = _e109 + ((metal::mix(_e90, _e28, metal::smoothstep(3700.0, 23800.0, t_7) * 0.91) * _e106) * alpha_4);
                float _e113 = trans;
                trans = _e113 * (1.0 - alpha_4);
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
    metal::float3 p_12,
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
    float y_5 = _e15 + p_12.y;
    float _e21 = g.origin.w;
    if (((_e21 > 0.5) || (metal::max(eye_5.y, y_5) < LOW)) || (metal::min(eye_5.y, y_5) > HIGH)) {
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
        metal::float4 clip_1 = _e57 * metal::float4(p_12, 1.0);
        metal::float4 _e72 = sky_lookup(((clip_1.xy / metal::float2(clip_1.w)) * metal::float2(0.5, -0.5)) + metal::float2(0.5), repeat_samp, sky_volume);
        fogbank = _e72;
    }
    float _e74 = fogbank.w;
    metal::float4 _e76 = fogbank;
    return (c_15 * _e74) + _e76.xyz;
}

metal::float3 fog(
    metal::float3 c_16,
    metal::float3 p_13,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    float extinction = {};
    metal::float3 shaded = {};
    metal::float4 _e4 = g.eye;
    metal::float3 ray_7 = p_13 - _e4.xyz;
    float d_8 = metal::max(0.01, metal::length(ray_7));
    metal::float3 rd_12 = ray_7 / metal::float3(d_8);
    float _e16 = g.origin.y;
    float _e20 = g.eye.y;
    float h0_ = metal::max(0.0, _e16 + _e20);
    float _e27 = g.origin.y;
    float h1_ = metal::max(0.0, _e27 + p_13.y);
    float h_4 = (h0_ + h1_) * 0.5;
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
        metal::float2 uv_11 = (_e93.xz + ((_e97.xz + p_13.xz) * 0.5)) - _e104;
        float _e108 = noise(uv_11 * 0.00092, noise_tex, repeat_samp);
        float _e115 = noise(uv_11 * 0.0024, noise_tex, repeat_samp);
        float bank_1 = (0.71 + (0.39 * _e108)) + (0.2 * _e115);
        float _e121 = extinction;
        extinction = _e121 * metal::mix(1.0, bank_1, _e38);
    }
    float clear_3 = ((0.000032 + (0.000012 * _e38)) + (0.000043 * _e45)) * metal::exp(-(h_4) * 0.00015);
    float reach_3 = 1.0 - ((0.26 * (1.0 - _e38)) * metal::smoothstep(1500.0, 9200.0, d_8));
    float v_26 = g.atmosphere.x;
    float ratio = (v_26 > 0.0) ? (d_8 / metal::max(v_26, 1.0)) : 0.0;
    float _e156 = extinction;
    float attenuation = metal::max((d_8 * (clear_3 + (path * _e156))) * reach_3, 3.912 * ratio);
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
    metal::float3 _e204 = aerial_clouds(metal::mix(_e164, _e202, transmittance), p_13, ray_7, g, noise_tex, repeat_samp, twilight_map, sky_volume);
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
    metal::float3 p_14,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    bool _e1 = no_direct_sun(g);
    if (_e1) {
        return 0.0;
    }
    if (p_14.y >= HIGH) {
        return 1.0;
    }
    metal::float4 _e9 = g.sun;
    float _e18 = g.sun.y;
    metal::float3 _e23 = wind_coord(p_14 + (_e9.xyz * metal::max(0.0, (2600.0 - p_14.y) / _e18)), g);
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
    metal::float4 h_5 = _e3 * metal::float4(uv_2, 0.5, 1.0);
    metal::float4 _e14 = g.eye;
    return metal::normalize((h_5.xyz / metal::float3(h_5.w)) - _e14.xyz);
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
    metal::float3 p_15,
    metal::float3 n_2,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float2 dir = metal::float2(0.93412, 0.35696);
    metal::float3 bounce = metal::float3(0.0);
    int i_9 = 0;
    float slope = {};
    float hit = {};
    float reachHit = {};
    metal::float4 _e4 = g.origin;
    metal::float4 _e9 = g.eye;
    float range = metal::length((p_15 - _e4.xyz) - _e9.xyz);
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
            int _e160 = i_9;
            i_9 = _e160 + 1;
        }
        loop_init_2 = false;
        int _e50 = i_9;
        if (_e50 < 4) {
        } else {
            break;
        }
        {
            metal::float2 _e54 = dir;
            float _e58 = bed(p_15.xz + (_e54 * 44.0), height_tex);
            metal::float2 _e60 = dir;
            float _e64 = bed(p_15.xz + (_e60 * 137.0), height_tex);
            slope = ((_e58 - p_15.y) - 1.2) / 44.0;
            hit = _e58;
            reachHit = 44.0;
            float mid_1 = ((_e64 - p_15.y) - 1.2) / 137.0;
            float _e81 = slope;
            if (mid_1 > _e81) {
                slope = mid_1;
                hit = _e64;
                reachHit = 137.0;
            }
            if (!(mobile)) {
                metal::float2 _e86 = dir;
                float _e90 = bed(p_15.xz + (_e86 * 384.0), height_tex);
                float far_2 = ((_e90 - p_15.y) - 1.2) / 384.0;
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
            metal::float3 _e136 = slope_albedo(p_15.xz + (_e131 * _e132), _e135, noise_tex, repeat_samp);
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
    metal::float3 p_16,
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
            float _e70 = bed(p_16.xz, height_tex);
            float dh = metal::max(p_16.y - _e70, 0.0);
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
        float side_5 = (1.0 - _e13) * _e153;
        metal::float3 _e170 = ambient;
        ambient = _e170 * metal::mix(metal::float3(1.0), metal::float3(0.84, 0.94, 1.06), side_5 * (1.0 - metal::smoothstep(0.0, 0.42, (incidence * visibility_2) * jet)));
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
        metal::float3 v_27 = metal::normalize((_e280.xyz + _e284.xyz) - p_16);
        float _e290 = sat(metal::dot(v_27, n_3));
        float sheen = 0.045 + (0.215 * metal::pow(1.0 - _e290, 4.0));
        float water_3 = (_e24 * metal::smoothstep(0.58, 0.97, _e13)) * (1.0 - metal::smoothstep(180.0, 850.0, dist));
        metal::float3 _e309 = lit;
        metal::float3 _e310 = lit;
        metal::float3 _e313 = horizon(g);
        lit = metal::mix(_e309, (0.8 * _e310) + ((_e313 * sheen) * 0.56), water_3);
    }
    metal::float3 _e319 = lit;
    return _e319;
}

metal::float3 land_radiance(
    metal::float3 albedo_1,
    metal::float3 p_17,
    metal::float3 n_4,
    float dist_1,
    float sunlit_1,
    float part_2,
    metal::float3 transfer_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float3 _e9 = ground_radiance(albedo_1, p_17, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0, 1.0, g, height_tex);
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
    uint i_10,
    device const metal::float4* vehicleColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e3 = vehicleColors[i_10];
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
    device const metal::float4* vehicleColors,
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
    uint packed_1 = static_cast<uint>(tint_2.w);
    metal::float2 q_15 = (metal::float2(static_cast<float>(packed_1 & 255u), static_cast<float>((packed_1 >> 8u) & 255u)) * 0.007843138) - metal::float2(1.0);
    n_5 = metal::float3(q_15, (1.0 - metal::abs(q_15.x)) - metal::abs(q_15.y));
    float _e29 = n_5.z;
    if (_e29 < 0.0) {
        metal::float2 xy = (metal::float2(1.0) - metal::abs(q_15.yx)) * metal::select(metal::float2(-1.0), metal::float2(1.0), q_15 >= metal::float2(0.0));
        float _e47 = n_5.z;
        n_5 = metal::float3(xy, _e47);
    }
    metal::float3 _e49 = n_5;
    n_5 = metal::normalize(_e49);
    metal::float3 _e51 = n_5;
    metal::float3 _e52 = n_5;
    metal::float3 _e54 = n_5;
    return CityHit {d_2, {}, (metal::dot(_e54, ray_2) > 0.0) ? -(_e52) : _e51, metal::float4(tint_2.xyz, static_cast<float>(packed_1 >> 16u) - 2.0)};
}

Bounce air_intersection(
    uint id_2,
    metal::float3 o,
    metal::float3 r,
    metal::float3 sun_1,
    Bounce best_1,
    bool depthOnly,
    constant Globals& g,
    device const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 color_3 = {};
    float _e9 = g.flap.w;
    if ((_e9 > 0.5) && (id_2 > 0u)) {
        return best_1;
    }
    float center_4 = -(metal::dot(o, r)) / metal::max(metal::dot(r, r), 0.00001);
    float start_1 = metal::max(0.0, center_4 - 15.0);
    float span_2 = metal::min(center_4 + 15.0, best_1.d) - start_1;
    if (span_2 <= 0.035) {
        return best_1;
    }
    uint group_1 = (id_2 >= 8u) ? (id_2 - 5u) : id_2;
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
    metal::float3 n_30 = _e99.face;
    metal::float3 paint_1 = _e98.xyz;
    float _e104 = sat(-(metal::dot(r, n_30)));
    float edge_3 = metal::pow(1.0 - _e104, 4.0);
    float _e111 = sat(metal::dot(metal::reflect(r, n_30), sun_1));
    float gloss = metal::pow(_e111, 76.0);
    metal::float3 _e118 = sunColor(g);
    float _e120 = sat(metal::dot(n_30, sun_1));
    metal::float3 _e124 = horizon(g);
    metal::float3 _e131 = sunColor(g);
    color_3 = ((paint_1 * (metal::float3(0.19, 0.245, 0.31) + (_e118 * _e120))) + (_e124 * (0.046 + (0.27 * edge_3)))) + (_e131 * gloss);
    float _e142 = sat(-(_e99.face.y));
    metal::float3 _e149 = color_3;
    color_3 = _e149 + (((paint_1 * metal::float3(0.047, 0.098, 0.135)) * _e142) + metal::float3(0.009, 0.023, 0.032));
    if ((id_2 == 0u)) {
        metal::float3 p_76 = o + (r * d_9);
        float radial = metal::max(metal::abs(metal::abs(p_76.x) - 0.925), metal::abs(p_76.y) * 2.78);
        if (((p_76.z > 6.29) && (p_76.z < 6.81)) && (radial < 0.66)) {
            float _e192 = g.power.z;
            metal::float3 _e196 = color_3;
            color_3 = _e196 + (metal::float3(1.0, 0.237, 0.046) * (2.15 * _e192));
        }
    }
    metal::float3 _e198 = color_3;
    return Bounce {d_9, {}, _e198, 1.0};
}

Bounce flying(
    metal::float3 p_18,
    metal::float3 r_1,
    Bounce hit_1,
    constant Globals& g,
    device const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    constant _mslBufferSizes& _buffer_sizes
) {
    Bounce best_2 = {};
    uint id_3 = 0u;
    metal::float3 a_6 = {};
    metal::float3 b_1 = {};
    metal::float3 l = {};
    best_2 = hit_1;
    metal::float4 _e6 = g.origin;
    metal::float3 diff = p_18 - _e6.xyz;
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
            uint _e94 = id_3;
            id_3 = _e94 + 1u;
        }
        loop_init_3 = false;
        uint _e40 = id_3;
        if (_e40 < 3u) {
        } else {
            break;
        }
        {
            a_6 = inv_2 * diff;
            b_1 = inv_2 * r_1;
            metal::float4 _e49 = g.sun;
            l = inv_2 * _e49.xyz;
            uint _e53 = id_3;
            uint _e56 = id_3;
            if ((_e53 == 1u) || (_e56 == 2u)) {
                uint _e60 = id_3;
                metal::float3 _e61 = aircraft_hinge(_e60, g);
                float angle_1 = -(_e61.z);
                float _e65 = a_6.x;
                metal::float3 _e66 = a_6;
                metal::float2 _e70 = rotate(_e66.yz - _e61.xy, angle_1);
                a_6 = metal::float3(_e65, _e70 + _e61.xy);
                float _e75 = b_1.x;
                metal::float3 _e76 = b_1;
                metal::float2 _e78 = rotate(_e76.yz, angle_1);
                b_1 = metal::float3(_e75, _e78);
                float _e81 = l.x;
                metal::float3 _e82 = l;
                metal::float2 _e84 = rotate(_e82.yz, angle_1);
                l = metal::float3(_e81, _e84);
            }
            uint _e86 = id_3;
            metal::float3 _e87 = a_6;
            metal::float3 _e88 = b_1;
            metal::float3 _e89 = l;
            Bounce _e90 = best_2;
            Bounce _e92 = air_intersection(_e86, _e87, _e88, _e89, _e90, false, g, vehicleColors, nativeVehicle, _buffer_sizes);
            best_2 = _e92;
        }
        LOOP_IS_BOUNDED
    }
    Bounce _e96 = best_2;
    return _e96;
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
    device const metal::float4* surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e4 = surfaceColors[static_cast<uint>(index_2)];
    return _e4;
}

CityHit city_query(
    metal::float3 p_19,
    metal::float3 ray_3,
    float limit_2,
    bool shadow,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    CityHit miss = CityHit {limit_2, {}, metal::float3(0.0), metal::float4(0.0)};
    float _e12 = g.optics.x;
    if (_e12 < 0.5) {
        return miss;
    }
    if (shadow) {
        metal::float2 _e16 = nativeAny(p_19, ray_3, limit_2, 0.58, nativeScene);
        if (_e16.y < 0.0) {
            return miss;
        }
        if (_e16.x <= (0.84 * limit_2)) {
            return CityHit {_e16.x, {}, metal::float3(0.0), metal::float4(0.0)};
        }
        metal::float2 _e31 = nativeHit(p_19, ray_3, limit_2, 0.58, nativeScene);
        return CityHit {_e31.x, {}, metal::float3(0.0), metal::float4(0.0)};
    }
    metal::float2 _e39 = reflectedHit(p_19, ray_3, limit_2, 0.11, nativeScene);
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
    metal::float3 p_20,
    metal::float3 ray_4,
    float limit_3,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    CityHit _e4 = city_query(p_20, ray_4, limit_3, false, g, nativeScene, surfaceColors, _buffer_sizes);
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
    metal::float3 q_16 = o_1 + (ray_5 * hit_2.d);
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
        metal::float2 uv_12 = metal::float2(metal::dot(q_16.xz, metal::float2(hit_2.face.z, -(hit_2.face.x))), q_16.y) / metal::float2(3.4, 3.65);
        metal::float2 window = metal::abs(metal::fract(uv_12) - metal::float2(0.5));
        metal::float2 band_1 = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), window);
        if ((hit_2.color.w >= 1.0) && (hit_2.color.w <= 5.0)) {
            metal::float3 finish_1 = (hit_2.color.w == 3.0) ? metal::float3(0.293, 0.124, 0.073) : metal::float3(0.35, 0.323, 0.275);
            metal::float3 _e97 = sunColor(g);
            result = metal::mix(wall_1, finish_1 * (metal::float3(0.15, 0.167, 0.215) + ((0.95 * sun_4) * _e97)), 0.64);
        }
        float filtered = metal::mix(band_1.x * band_1.y, 0.35, metal::smoothstep(0.48, 2.7, fp * (1.0 + (hit_2.d / metal::max(12.0, dist_2)))));
        metal::float3 _e124 = sky_from(q_16, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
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
    metal::float3 p_21,
    metal::float3 r_2,
    float hi,
    bool water_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    float sun_2 = {};
    metal::float3 shade = {};
    metal::float3 h_6 = p_21 + (hi * r_2);
    float _e7 = bed(h_6.xz, height_tex);
    metal::float2 step = metal::float2(16.0, 0.0);
    float _e13 = bed(h_6.xz + step, height_tex);
    float _e16 = bed(h_6.xz - step, height_tex);
    float dx = _e13 - _e16;
    float _e21 = bed(h_6.xz + step.yx, height_tex);
    float _e25 = bed(h_6.xz - step.yx, height_tex);
    float dz = _e21 - _e25;
    metal::float3 n_31 = metal::normalize(metal::float3(-(dx), 32.0, -(dz)));
    float rock_1 = metal::smoothstep(0.1, 0.58, 1.0 - n_31.y);
    float _e41 = noise(h_6.xz * 0.0059, noise_tex, repeat_samp);
    float _e45 = noise(h_6.xz * 0.023, noise_tex, repeat_samp);
    float variation_1 = _e41 + (0.46 * _e45);
    float _e50 = snow_coverage(h_6.xz, _e7, noise_tex, repeat_samp);
    metal::float3 _e54 = slope_albedo(h_6.xz, metal::min(970.0, _e7), noise_tex, repeat_samp);
    metal::float3 albedo_3 = metal::mix(metal::mix(_e54, metal::float3(0.173, 0.162, 0.161), rock_1), metal::float3(0.73, 0.81, 0.87), _e50);
    metal::float4 _e67 = g.sun;
    float _e70 = sat(metal::dot(n_31, _e67.xyz));
    bool _e72 = no_direct_sun(g);
    sun_2 = _e72 ? 0.0 : _e70;
    float _e75 = sun_2;
    if (_e75 > 0.0) {
        float _e81 = horizon_shadow(metal::float3(h_6.x, _e7, h_6.z), g, ridge_mask);
        float _e86 = sun_2;
        sun_2 = _e86 * (1.0 - (0.97 * _e81));
    }
    metal::float3 _e92 = sunColor(g);
    float _e93 = sun_2;
    shade = (albedo_3 * (metal::float3(0.145, 0.194, 0.25) + (_e92 * _e93))) * (0.73 + (0.39 * variation_1));
    if (_e7 < 0.2) {
        metal::float3 _e109 = horizon(g);
        float _e112 = sat(-(r_2.y));
        shade = metal::mix(metal::float3(0.015, 0.079, 0.109), _e109, 0.29 * metal::pow(1.0 - _e112, 3.0));
    }
    float urban = 1.0 - metal::smoothstep(0.71, 1.22, metal::length((h_6.xz - metal::float2(2160.0, -2430.0)) / metal::float2(1730.0, 3370.0)));
    if (((_e7 > 0.2) && (_e7 < 90.0)) && (urban > 0.0)) {
        float _e146 = noise(h_6.xz * 0.013, noise_tex, repeat_samp);
        float _e150 = noise(h_6.xz * 0.09, noise_tex, repeat_samp);
        float block = _e146 + (0.38 * _e150);
        metal::float3 paving = metal::mix(metal::float3(0.071, 0.117, 0.104), metal::float3(0.262, 0.269, 0.271), metal::smoothstep(0.24, 0.66, block));
        metal::float3 _e166 = shade;
        float _e167 = sun_2;
        shade = metal::mix(_e166, paving * (0.31 + (0.61 * _e167)), urban);
    }
    float _e178 = g.climate.x;
    float haze_4 = metal::exp(-(hi) * (0.000092 + (0.00024 * _e178)));
    metal::float3 _e185 = horizon(g);
    metal::float3 _e186 = shade;
    return Bounce {hi, {}, metal::mix(_e185, _e186, haze_4), 1.0 - metal::smoothstep(8200.0, 12600.0, hi)};
}

Bounce scene_ray(
    metal::float3 p_22,
    metal::float3 r_3,
    float fp_1,
    float dist_3,
    bool water_2,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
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
        Bounce _e25 = flying(p_22, r_3, _e24, g, vehicleColors, nativeVehicle, _buffer_sizes);
        hit_3 = _e25;
    }
    float reach_5 = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
    if (!(water_2) || (metal::abs(p_22.z) < 7750.0)) {
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        CityHit _e43 = city_ray(p_22, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e43.d < limit_6) {
            metal::float3 _e47 = building_light(p_22, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
            hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
        }
    }
    float _e65 = hit_3.d;
    if (((r_3.y <= 0.78) && (!(water_2) || (r_3.y > 0.0))) && (_e65 > 6.0)) {
        float _e70 = hit_3.d;
        metal::float2 _e72 = reliefHit(p_22, r_3, _e70, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_2) || ((p_22.y + (_e72.x * r_3.y)) > (p_22.y + 0.26)))) {
            Bounce _e89 = terrainReturn(p_22, r_3, _e72.x, water_2, g, noise_tex, repeat_samp, height_tex, ridge_mask);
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
    metal::float3 p_23,
    metal::float3 r_4,
    float dist_4,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e9 = sky_from(p_23, metal::float3(r_4.x, metal::max(0.018, r_4.y), r_4.z), g, noise_tex, repeat_samp, twilight_map);
    float _e13 = g.optics.x;
    float _e19 = g.origin.w;
    if ((((_e13 < 0.5) || (_e19 > 0.5)) || (dist_4 >= 3900.0)) || (r_4.y <= 0.0)) {
        return _e9;
    }
    Bounce _e38 = scene_ray(p_23 + metal::float3(0.0, 0.04, 0.0), r_4, dist_4 * 0.001, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0 - metal::smoothstep(2350.0, 3900.0, dist_4)));
}

float periodShade(
    metal::float3 p_24,
    float standard,
    constant Globals& g
) {
    bool _e3 = no_direct_sun(g);
    return _e3 ? 0.0 : standard;
}

float grove_far_weight(
    float dist_5,
    constant Globals& g
) {
    float _e8 = g.origin.w;
    float _e14 = g.optics.x;
    return ((_e8 > 0.5) || (_e14 < 0.0)) ? 1.0 : metal::smoothstep(CROWN_FADE, CROWN_END, dist_5);
}

float grove_occlusion(
    metal::float4 c_17,
    metal::float3 p_25,
    constant Globals& g
) {
    bool _e2 = no_direct_sun(g);
    bool _e3 = at_night(g);
    if (_e2 && !(_e3)) {
        return 0.0;
    }
    float _e12 = g.sun.w;
    float _e16 = periodShade(p_25, (_e12 > 0.5) ? c_17.x : c_17.y, g);
    float _e22 = g.sun.w;
    metal::float2 layers = metal::float2(_e16, (_e22 > 0.5) ? c_17.z : c_17.w);
    metal::float4 _e29 = g.origin;
    metal::float4 _e34 = g.eye;
    float dist_17 = metal::length((p_25 - _e29.xyz) - _e34.xyz);
    float _e38 = grove_far_weight(dist_17, g);
    float reach_6 = _e38 * (1.0 - metal::smoothstep(4540.0, 5180.0, dist_17));
    return layers.x + (((1.0 - layers.x) * layers.y) * reach_6);
}

float grove_reach(
    float h,
    float variant
) {
    return ((h >= 12.0) ? 5400.0 : ((h < 4.0) ? 940.0 : 2300.0)) * (0.68 + (0.32 * variant));
}

float avenue_alpha(
    float tile,
    metal::float2 uv_3,
    float detail_1,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> grove_atlas
) {
    if (detail_1 > 0.0) {
        metal::float2 full = ((metal::float2(metal::fmod(tile, 8.0), metal::floor(tile / 8.0)) * metal::float2(128.0, 112.0)) + (uv_3 * metal::float2(127.0, 111.0))) + metal::float2(0.5);
        metal::float4 _e29 = grove_atlas.sample(repeat_samp, full / metal::float2(1024.0), metal::level(0.0));
        float alpha_5 = _e29.w;
        if (detail_1 >= 1.0) {
            return alpha_5;
        }
        metal::float2 small = metal::float2(1.0 + (tile * 14.0), 1009.0) + (uv_3 * metal::float2(12.0, 14.0));
        metal::float4 _e50 = grove_atlas.sample(repeat_samp, small / metal::float2(1024.0), metal::level(0.0));
        return metal::mix(_e50.w, alpha_5, detail_1);
    }
    metal::float2 texel = metal::float2(1.0 + (tile * 14.0), 1009.0) + (uv_3 * metal::float2(12.0, 14.0));
    metal::float4 _e70 = grove_atlas.sample(repeat_samp, texel / metal::float2(1024.0), metal::level(0.0));
    return _e70.w;
}

float crown_angle(
    metal::float3 root
) {
    return 6.2831855 * metal::fract(metal::dot(root.xz, metal::float2(0.12371, 0.39453)));
}

float avenue_opacity(
    metal::float3 p_26,
    metal::float3 owner,
    float detail_2,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> grove_atlas,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    float trans_1 = 1.0;
    uint i_11 = {};
    float alpha_2 = {};
    float _e6 = g.canopy_origin.x;
    float _e15 = g.sun.y;
    uint hdr = (static_cast<uint>(_e6) - 16392u) + ((_e15 > 0.5) ? 0u : 4u);
    metal::float4 up = blocks[hdr + 2u];
    if (p_26.y >= up.w) {
        return 0.0;
    }
    metal::float4 basis = blocks[hdr + 3u];
    metal::float4 _e37 = g.sun;
    if (metal::any(metal::abs(basis.xyz - _e37.xyz) > metal::float3(0.00001))) {
        return 0.0;
    }
    metal::float4 bounds = blocks[hdr];
    metal::float4 right_1 = blocks[hdr + 1u];
    metal::float2 uv_13 = metal::floor(metal::float2(metal::dot(p_26, right_1.xyz), metal::dot(p_26, up.xyz)) * basis.w) - bounds.xy;
    if (metal::any(uv_13 < metal::float2(0.0)) || metal::any(uv_13 >= (bounds.zw * 16.0))) {
        return 0.0;
    }
    metal::uint2 cell_1 = static_cast<metal::uint2>(uv_13);
    float _e92 = blocks[(static_cast<uint>(right_1.w) + (cell_1.x >> 4u)) + (static_cast<uint>(bounds.z) * (cell_1.y >> 4u))].x;
    uint page = static_cast<uint>(_e92);
    if (page == 0u) {
        return 0.0;
    }
    metal::float4 span_3 = blocks[(page + (cell_1.x & 15u)) + (16u * (cell_1.y & 15u))];
    if ((p_26.y >= span_3.z) || (span_3.x == span_3.y)) {
        return 0.0;
    }
    metal::float3 sun_5 = basis.xyz;
    i_11 = static_cast<uint>(span_3.x);
    bool loop_init_4 = true;
    while(true) {
        if (!loop_init_4) {
            uint _e268 = i_11;
            i_11 = _e268 + 2u;
        }
        loop_init_4 = false;
        uint _e124 = i_11;
        if (_e124 < static_cast<uint>(span_3.y)) {
        } else {
            break;
        }
        {
            uint _e129 = i_11;
            metal::float4 stem = blocks[_e129];
            float h_7 = stem.w;
            metal::float3 d_10 = p_26 - stem.xyz;
            if ((d_10.y >= h_7) || metal::all(metal::abs(stem.xyz - owner) < metal::float3(0.01))) {
                continue;
            }
            uint _e146 = i_11;
            metal::float4 info = blocks[_e146 + 1u];
            float r_9 = info.x;
            float x_2 = -(metal::dot(d_10, right_1.xyz)) / r_9;
            if (metal::abs(x_2) > 1.415) {
                continue;
            }
            metal::float4 _e161 = g.eye;
            metal::float4 _e166 = g.origin;
            metal::float3 eye_7 = _e161.xyz - (stem.xyz - _e166.xyz);
            float _e171 = grove_reach(h_7, info.z);
            float d2_ = metal::dot(eye_7, eye_7);
            if (d2_ > (_e171 * _e171)) {
                continue;
            }
            float t_8 = -(metal::dot(d_10.xz, sun_5.xz)) / metal::dot(sun_5.xz, sun_5.xz);
            float y_6 = (d_10.y + (t_8 * sun_5.y)) / h_7;
            alpha_2 = 0.0;
            if ((((metal::abs(x_2) < 1.0) && (t_8 > 0.04)) && (y_6 > 0.0)) && (y_6 < 1.0)) {
                float _e208 = avenue_alpha(info.y, metal::float2(0.5 + (0.5 * x_2), y_6), detail_2, repeat_samp, grove_atlas);
                alpha_2 = _e208;
            }
            float top_1 = ((h_7 * ((h_7 < 4.0) ? 0.49 : 0.625)) - d_10.y) / sun_5.y;
            if (top_1 > 0.04) {
                float _e228 = crown_angle(stem.xyz);
                metal::float2 _e230 = rotate((d_10.xz + (top_1 * sun_5.xz)) / metal::float2(r_9), -(_e228));
                if (metal::all(metal::abs(_e230) < metal::float2(1.0))) {
                    float _e236 = alpha_2;
                    float _e245 = avenue_alpha(36.0 + info.y, metal::float2(0.5) + (0.5 * _e230), detail_2, repeat_samp, grove_atlas);
                    alpha_2 = metal::max(_e236, 0.91 * _e245);
                }
            }
            float fade = 1.0 - metal::smoothstep((_e171 - 24.0) * (_e171 - 24.0), _e171 * _e171, d2_);
            float _e258 = alpha_2;
            float _e262 = trans_1;
            trans_1 = _e262 * (1.0 - (_e258 * fade));
            float _e264 = trans_1;
            if (_e264 < 0.04) {
                break;
            }
        }
        LOOP_IS_BOUNDED
    }
    float _e270 = trans_1;
    return (1.0 - _e270) * ((owner.x < 100000.0) ? 0.53 : 0.82);
}

metal::float4 leaf_space(
    metal::float3 p_27,
    constant Globals& g
) {
    metal::float4 _e3 = g.sun;
    metal::float3 sun_6 = _e3.xyz;
    metal::float3 right_2 = metal::normalize(metal::cross(sun_6, metal::float3(0.0, 1.0, 0.0)));
    metal::float3 up_1 = metal::cross(right_2, sun_6);
    metal::float3 q_17 = metal::float3(metal::dot(right_2, p_27), metal::dot(up_1, p_27), metal::dot(sun_6, p_27));
    metal::float4 _e18 = g.leaf_center;
    metal::float3 delta_1 = q_17 - _e18.xyz;
    return metal::float4(delta_1.xy / metal::float2(1536.0), 0.5 - (delta_1.z / 4096.0), 1.0);
}

float canopy_visibility(
    metal::float3 p_28,
    float dist_6,
    metal::float3 owner_1,
    constant Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> leafDepth
) {
    float _e6 = g.optics.x;
    float _e19 = g.origin.w;
    bool _e23 = no_direct_sun(g);
    if (((((_e6 < 0.0) || (dist_6 >= CROWN_END)) || (p_28.y > 1450.0)) || (_e19 > 0.5)) || _e23) {
        return 1.0;
    }
    metal::float4 _e26 = leaf_space(p_28, g);
    metal::float2 uv_14 = (_e26.xy * metal::float2(0.5, -0.5)) + metal::float2(0.5);
    bool tree = owner_1.x < 100000.0;
    float bias_1 = tree ? metal::clamp(metal::abs(p_28.y - owner_1.y) * 0.64, 1.25, 9.0) : 0.35;
    float light_4 = leafDepth.sample_compare(shadow_sampler, uv_14, _e26.z - (bias_1 / 4096.0));
    return 1.0 - (((tree ? 0.53 : 0.82) * (1.0 - light_4)) * (1.0 - metal::smoothstep(CROWN_FADE, CROWN_END, dist_6)));
}

bool street_in_leaf_pass(
) {
    return true;
}

float grove_visibility(
    metal::float3 p_29,
    float dist_7,
    metal::float3 owner_2,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> grove_atlas,
    metal::sampler shadow_sampler,
    device const metal::float4* blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    constant _mslBufferSizes& _buffer_sizes
) {
    bool _e3 = no_direct_sun(g);
    if (_e3) {
        return 1.0;
    }
    float _e5 = canopy_visibility(p_29, dist_7, owner_2, g, shadow_sampler, leafDepth);
    float _e6 = grove_far_weight(dist_7, g);
    bool _e7 = street_in_leaf_pass();
    if (!(_e7)) {
        float _e11 = avenue_opacity(p_29, owner_2, 1.0 - _e6, g, repeat_samp, grove_atlas, blocks, _buffer_sizes);
        return _e5 * (1.0 - _e11);
    }
    if (_e6 <= 0.0) {
        return _e5;
    }
    float _e19 = avenue_opacity(p_29, owner_2, 0.0, g, repeat_samp, grove_atlas, blocks, _buffer_sizes);
    return metal::max(0.0, _e5 - (_e6 * _e19));
}

float flight_sun(
    metal::float3 local_2,
    constant Globals& g,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler
) {
    float blocked_1 = 0.0;
    uint i_12 = 0u;
    float _e4 = g.canopy_origin.z;
    bool _e7 = no_direct_sun(g);
    if ((_e4 > 0.5) || _e7) {
        return 1.0;
    }
    metal::float4 _e12 = g.sun;
    metal::float3 sun_7 = _e12.xyz;
    float depth_3 = -(metal::dot(local_2, sun_7));
    metal::float3 radial_1 = local_2 + (depth_3 * sun_7);
    float _e28 = sq(12.0 + (depth_3 * 0.00465));
    if (((depth_3 < -12.0) || (depth_3 > 2200.0)) || (metal::dot(radial_1, radial_1) > _e28)) {
        return 1.0;
    }
    metal::float4x4 _e34 = g.light;
    metal::float4 v_28 = _e34 * metal::float4(local_2, 1.0);
    metal::float2 uv_15 = (v_28.xy * metal::float2(0.5, -0.5)) + metal::float2(0.5);
    float _e52 = g.controls.w;
    float _e59 = g.power.w;
    float _e67 = g.flap.w;
    float landing = (_e67 < 0.5) ? (metal::smoothstep(0.9, 0.995, _e52) * (1.0 - metal::smoothstep(4.0, 12.0, _e59))) : 0.0;
    float spread = landing * (1.0 - metal::smoothstep(35.0, 65.0, depth_3));
    metal::float2 texel_1 = metal::float2(1.0) / static_cast<metal::float2>(metal::uint2(shadow_tex.get_width(), shadow_tex.get_height()));
    float baseRadius = metal::clamp((depth_3 * 0.00465) / 24.0, 0.00093, 0.135);
    metal::float2 foot_2 = texel_1 * metal::mix(0.73, 1.42, metal::smoothstep(1.0, 9.0, depth_3));
    metal::float2 discRadius = metal::float2(metal::clamp((depth_3 * 0.00465) / 24.0, 0.0, 0.135));
    metal::float2 radius_1 = metal::mix(metal::float2(baseRadius), metal::max(foot_2, discRadius), spread);
    float z = v_28.z - metal::mix(0.000037, (texel_1.y < 0.001) ? 0.000008 : 0.000037, spread);
    float _e123 = g.optics.x;
    if (_e123 < 0.0) {
        if (metal::any(metal::abs(uv_15 - metal::float2(0.5)) >= metal::float2(0.499))) {
            return 1.0;
        }
        float _e137 = shadow_tex.sample_compare(shadow_sampler, uv_15, z);
        return metal::mix(_e137, 1.0, metal::smoothstep(300.0, 640.0, depth_3));
    }
    uint count_2 = ((depth_3 > 65.0) || (spread > 0.0)) ? 9u : 5u;
    bool loop_init_5 = true;
    while(true) {
        if (!loop_init_5) {
            uint _e202 = i_12;
            i_12 = _e202 + 1u;
        }
        loop_init_5 = false;
        uint _e153 = i_12;
        if (_e153 < count_2) {
        } else {
            break;
        }
        {
            type_18 disc_1 = type_18 {metal::float2(0.0), metal::float2(0.66, 0.22), metal::float2(-0.66, -0.22), metal::float2(-0.22, 0.66), metal::float2(0.22, -0.66), metal::float2(0.44, 0.77), metal::float2(-0.44, -0.77), metal::float2(-0.77, 0.44), metal::float2(0.77, -0.44)};
            uint _e182 = i_12;
            metal::float2 tap = uv_15 + (disc_1.inner[_e182] * radius_1);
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
    metal::float3 p_30,
    float dist_8,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    bool _e2 = no_direct_sun(g);
    if (_e2) {
        return 1.0;
    }
    if ((dist_8 > TOWN_END) || metal::any(metal::abs(p_30.xz) >= metal::float2(24576.0))) {
        return 1.0;
    }
    metal::uint2 cell_2 = static_cast<metal::uint2>((p_30.xz + metal::float2(24576.0)) / metal::float2(64.0));
    float _e30 = blocks[cell_2.x + (768u * cell_2.y)].z;
    uint limits = static_cast<uint>(_e30);
    float _e39 = g.sun.w;
    uint packed_2 = (_e39 > 0.5) ? (limits & 4095u) : (limits >> 12u);
    if (p_30.y >= (static_cast<float>(packed_2) - 8.0)) {
        return 1.0;
    }
    metal::float4 _e57 = g.sun;
    CityHit _e60 = city_query(p_30 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);
    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * (1.0 - metal::smoothstep(TOWN_FADE, TOWN_END, dist_8)));
}

metal::float3 lamp_irradiance(
    metal::float3 p_31,
    metal::float3 n_6,
    bool wall,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    float pool = 0.0;
    uint j = 0u;
    if ((!(wall) && (p_31.y > 100.0)) || metal::any(metal::abs(p_31.xz) >= metal::float2(24576.0))) {
        return metal::float3(0.0);
    }
    metal::uint2 tile_2 = static_cast<metal::uint2>((p_31.xz + metal::float2(24576.0)) / metal::float2(64.0));
    metal::float4 h_8 = blocks[tile_2.x + (768u * tile_2.y)];
    uint first = static_cast<uint>(h_8.x) + (3u * static_cast<uint>(h_8.y));
    uint count_3 = static_cast<uint>(metal::rint(metal::fract(h_8.y) * 256.0));
    bool loop_init_6 = true;
    while(true) {
        if (!loop_init_6) {
            uint _e138 = j;
            j = _e138 + 1u;
        }
        loop_init_6 = false;
        uint _e50 = j;
        if (_e50 < count_3) {
        } else {
            break;
        }
        {
            uint _e53 = j;
            metal::float4 lamp_1 = blocks[first + _e53];
            metal::float3 delta_2 = lamp_1.xyz - p_31;
            if (wall) {
                float r2_ = metal::dot(delta_2.xz, delta_2.xz);
                if (r2_ >= 1156.0) {
                    continue;
                }
                float _e71 = sat(metal::dot(n_6.xz, delta_2.xz) * metal::rsqrt(metal::max(0.01, r2_)));
                float pole = lamp_1.y - lamp_1.w;
                float reach_7 = 4.0 * (pole + metal::min(12.0, metal::sqrt(1156.0 - r2_)));
                float _e87 = sat((p_31.y - lamp_1.w) / reach_7);
                float fade_1 = (1.0 - _e87) * (1.0 - metal::smoothstep(0.28, 1.0, _e87));
                float _e110 = pool;
                pool = _e110 + ((((_e71 * (1.0 - metal::smoothstep(225.0, 1156.0, r2_))) * fade_1) * 26.0) / ((36.0 + r2_) + (pole * pole)));
                continue;
            }
            float d2_1 = metal::dot(delta_2, delta_2);
            float _e118 = sat(metal::dot(n_6, delta_2) * metal::rsqrt(metal::max(0.01, d2_1)));
            float _e135 = pool;
            pool = _e135 + ((((_e118 * (1.0 - metal::smoothstep(225.0, 1156.0, d2_1))) * metal::smoothstep(-12.0, 1.0, delta_2.y)) * 26.0) / (36.0 + d2_1));
        }
        LOOP_IS_BOUNDED
    }
    float _e140 = pool;
    return metal::min(_e140, 0.6) * metal::float3(1.0, 0.5, 0.18);
}

metal::float3 street_lux(
    metal::float3 p_32,
    metal::float3 n_7,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e3 = lamp_irradiance(p_32, n_7, false, blocks, _buffer_sizes);
    return _e3;
}

metal::float3 street_contact(
    metal::float3 p_33,
    float dist_9,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    float visibility = 1.0;
    float paved = 0.0;
    float planted = 0.0;
    uint j_1 = 0u;
    if (((dist_9 > 2400.0) || (p_33.y > 126.0)) || metal::any(metal::abs(p_33.xz) >= metal::float2(24576.0))) {
        return metal::float3(1.0, 0.0, 0.0);
    }
    metal::uint2 tile_3 = static_cast<metal::uint2>((p_33.xz + metal::float2(24576.0)) / metal::float2(64.0));
    metal::float4 h_9 = blocks[tile_3.x + (768u * tile_3.y)];
    bool loop_init_7 = true;
    while(true) {
        if (!loop_init_7) {
            uint _e183 = j_1;
            j_1 = _e183 + 1u;
        }
        loop_init_7 = false;
        uint _e43 = j_1;
        if (_e43 < static_cast<uint>(h_9.y)) {
        } else {
            break;
        }
        {
            uint _e50 = j_1;
            uint index_3 = static_cast<uint>(h_9.x) + (3u * _e50);
            metal::float4 b_7 = blocks[index_3];
            float _e61 = blocks[index_3 + 2u].w;
            if (_e61 < 0.0) {
                continue;
            }
            metal::float4 halfSize = blocks[index_3 + 1u];
            metal::float2 u_6 = metal::float2(b_7.w, halfSize.w);
            metal::float2 q_18 = p_33.xz - b_7.xz;
            metal::float2 along = metal::float2(metal::dot(q_18, u_6), metal::dot(q_18, metal::float2(-(u_6.y), u_6.x)));
            metal::float2 gap = metal::max(metal::abs(along) - halfSize.xz, metal::float2(0.0));
            float above_1 = (p_33.y - b_7.y) - halfSize.y;
            float below = (b_7.y - halfSize.y) - p_33.y;
            float weight = (1.0 - metal::smoothstep(0.0, 1.2, above_1)) * (1.0 - metal::smoothstep(1.0, 4.0, below));
            float edge_4 = metal::max(gap.x, gap.y);
            float key = metal::fract(metal::dot(b_7.xz, metal::float2(0.1721, 0.2941)));
            float apron = ((halfSize.y > 6.0) || (metal::min(halfSize.x, halfSize.z) > 10.0)) ? (3.85 + (key * 0.78)) : (1.22 + (key * 0.94));
            float path_1 = (1.0 - metal::smoothstep(apron - 0.25, apron + 0.31, edge_4)) * weight;
            float _e144 = paved;
            paved = metal::max(_e144, path_1);
            float width_1 = 2.46 + (key * 0.97);
            float garden = (1.0 - metal::smoothstep(width_1 - 0.38, width_1, edge_4)) * weight;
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
    return metal::mix(metal::float3(_e185, _e186, _e187), metal::float3(1.0, 0.0, 0.0), metal::smoothstep(1480.0, 2400.0, dist_9));
}

metal::float3 city_reflection(
    metal::float3 p_34,
    metal::float3 n_8,
    metal::float3 ray_6,
    float fp_2,
    metal::float3 background,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e7 = g.origin;
    metal::float4 _e12 = g.eye;
    float dist_18 = metal::length((p_34 - _e7.xyz) - _e12.xyz);
    float _e19 = g.optics.x;
    float _e25 = g.origin.w;
    if (((_e19 < 0.5) || (_e25 > 0.5)) || (dist_18 >= 3200.0)) {
        return background;
    }
    metal::float3 o_4 = p_34 + (((metal::dot(n_8, ray_6) > 0.0) ? n_8 : -(n_8)) * 0.11);
    Bounce _e41 = scene_ray(o_4, ray_6, fp_2, dist_18, false, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
    return metal::mix(background, _e41.rgb, _e41.weight * (1.0 - metal::smoothstep(2350.0, 3200.0, dist_18)));
}

float fuselage_sun(
    metal::float3 p_35,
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
    metal::float4 v_29 = _e13 * metal::float4(p_35 + ((n_9 * pitch_1) * (1.14 - (0.55 * nl))), 1.0);
    metal::float2 uv_16 = metal::float2(0.5) + (v_29.xy * metal::float2(0.5, -0.5));
    float bias_2 = (0.061 + ((pitch_1 * 0.68) / metal::max(0.099, nl))) / 2249.99;
    float lit_4 = shadow_tex.sample_compare(shadow_sampler, uv_16, v_29.z - bias_2);
    return metal::smoothstep(0.08, 0.92, lit_4);
}

float ridge_eclipse(
    metal::float3 p_36,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    float _e1 = horizon_shadow(p_36, g, ridge_mask);
    return _e1;
}

Bounce reefHit(
    metal::float3 o_2,
    metal::float3 r_5,
    float limit_4,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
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
    metal::float3 p_37,
    float dist_10,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> grove_atlas,
    metal::sampler shadow_sampler,
    device const metal::float4* blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    constant _mslBufferSizes& _buffer_sizes
) {
    float _e4 = grove_visibility(p_37, dist_10, metal::float3(1000000.0), g, repeat_samp, grove_atlas, shadow_sampler, blocks, leafDepth, _buffer_sizes);
    return _e4;
}

float detail_sun(
    metal::float3 p_38,
    float dist_11,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {
    bool _e2 = no_direct_sun(g);
    if (_e2) {
        return 1.0;
    }
    float _e7 = g.optics.x;
    float _e16 = g.origin.w;
    if (((_e7 < 0.5) || (dist_11 > DETAIL_END)) || (_e16 > 0.5)) {
        return 1.0;
    }
    metal::float4 _e25 = g.pavement.inner[0];
    bool field_2 = metal::all(metal::abs(p_38.xz - _e25.xy) < metal::float2(850.0, 2580.0));
    bool inland_1 = (((p_38.x > 3500.0) && (p_38.x < 10200.0)) && (p_38.z < -500.0)) && (p_38.z > -8600.0);
    if (!(field_2) && !(inland_1)) {
        if ((p_38.y > 12.0) || (p_38.y < -9.0)) {
            return 1.0;
        }
        metal::float2 q_19 = p_38.xz;
        if (!(((((metal::all(metal::abs(q_19 - metal::float2(3770.0, 21620.0)) < metal::float2(320.0, 425.0)) || metal::all(metal::abs(q_19 - metal::float2(1685.0, 11210.0)) < metal::float2(480.0, 250.0))) || metal::all(metal::abs(q_19 - metal::float2(3050.0, 9196.0)) < metal::float2(480.0, 270.0))) || metal::all(metal::abs(q_19 - metal::float2(-2165.0, -4003.0)) < metal::float2(520.0, 300.0))) || metal::all(metal::abs(q_19 - metal::float2(2175.0, -8190.0)) < metal::float2(490.0, 490.0))))) {
            return 1.0;
        }
    }
    metal::float4 _e119 = g.sun;
    metal::float3 sun_8 = _e119.xyz;
    metal::float2 _e130 = nativeAny(p_38 + (sun_8 * 0.017), sun_8, field_2 ? 495.0 : 190.0, field_2 ? 0.58 : 0.07, nativeScene);
    return 1.0 - ((0.97 * ((_e130.y >= 0.0) ? 1.0 : 0.0)) * (1.0 - metal::smoothstep(DETAIL_FADE, DETAIL_END, dist_11)));
}

metal::float3 district_normal(
    metal::float3 raw,
    metal::float3 p_39,
    bool relative,
    constant Globals& g
) {
    metal::float3 _e3 = metal::dfdy(p_39);
    metal::float3 _e4 = metal::dfdx(p_39);
    metal::float3 f_8 = metal::cross(_e3, _e4);
    if (metal::all(metal::abs(raw - metal::float3(0.6, -0.8, 0.0)) < metal::float3(0.0001))) {
        metal::float3 normal_3 = f_8 * metal::rsqrt(metal::max(0.000000000000000001, metal::dot(f_8, f_8)));
        metal::float4 _e24 = g.eye;
        metal::float4 _e28 = g.origin;
        return (metal::dot(normal_3, relative ? -(p_39) : ((_e24.xyz + _e28.xyz) - p_39)) >= 0.0) ? normal_3 : -(normal_3);
    }
    return metal::normalize(raw);
}

metal::float3 park_turf(
    metal::float2 p_40,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e5 = noise(p_40 * 0.012, noise_tex, repeat_samp);
    float _e10 = noise((p_40 * 0.029) + metal::float2(_e5 * 1.7), noise_tex, repeat_samp);
    float _e13 = noise(p_40 * 0.13, noise_tex, repeat_samp);
    float _e18 = noise(p_40 * 0.69, noise_tex, repeat_samp);
    float _e24 = noise(p_40 * 2.7, noise_tex, repeat_samp);
    float lawn = ((_e13 * 0.54) + (_e18 * 0.31)) + (0.15 * _e24);
    metal::float3 leaf_1 = metal::mix(metal::float3(0.031, 0.071, 0.021), metal::float3(0.148, 0.183, 0.055), metal::smoothstep(0.23, 0.81, _e10));
    return leaf_1 * (0.66 + (0.68 * lawn));
}

metal::float3 neighbourhood(
    metal::float3 c_18,
    metal::float3 p_41,
    float fp_3,
    metal::float3 n_10,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if ((((p_41.x < 530.0) || (p_41.x > 4100.0)) || (p_41.z < -5440.0)) || (p_41.z > 6770.0)) {
        return c_18;
    }
    metal::float2 edge_5 = metal::abs((p_41.xz - metal::float2(2170.0, -2410.0)) / metal::float2(1560.0, 2660.0));
    float city_2 = ((1.0 - metal::smoothstep(0.76, 1.08, metal::length(edge_5))) * metal::smoothstep(7.0, 17.0, p_41.y)) * (1.0 - metal::smoothstep(42.0, 78.0, p_41.y));
    float _e53 = noise(p_41.xz * 0.011, noise_tex, repeat_samp);
    float _e56 = noise((p_41.xz * 0.053) + metal::float2(_e53), noise_tex, repeat_samp);
    metal::float2 _e59 = rotate(p_41.xz, 0.73);
    float _e64 = noise(_e59 * metal::float2(0.11, 0.29), noise_tex, repeat_samp);
    metal::float3 verge = metal::mix(metal::float3(0.032, 0.071, 0.026), metal::float3(0.25, 0.227, 0.104), metal::smoothstep(0.26, 0.83, (0.67 * _e56) + (0.33 * _e64)));
    metal::float2 park = (p_41.xz - metal::float2(2390.0, -3220.0)) / metal::float2(205.0, 145.0);
    float turfBlend = 1.0 - metal::smoothstep(0.99, 1.19, metal::length(park));
    metal::float3 ground = metal::mix(c_18, verge, city_2 * 0.61);
    if (turfBlend > 0.0) {
        metal::float3 _e103 = park_turf(p_41.xz, noise_tex, repeat_samp);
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
    metal::float3 p_42,
    float fp_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 tile_1 = {};
    metal::float3 color_4 = {};
    float center_2 = {};
    float stripe = {};
    float _e7 = noise(p_42.xz * 0.43, noise_tex, repeat_samp);
    float grain_1 = metal::mix(_e7, 0.5, metal::smoothstep(0.6, 2.0, fp_4));
    float _e16 = noise(p_42.xz * 0.017, noise_tex, repeat_samp);
    float near_1 = 1.0 - metal::smoothstep(0.4, 1.8, fp_4);
    metal::float2 st = a_7.xy;
    if (tag == 27.0) {
        bool flagstone = a_7.z > 8.0;
        bool promenade = a_7.z > 4.0;
        bool brick = a_7.z < 2.6;
        metal::float2 spacing = promenade ? (flagstone ? metal::float2(0.51, 0.88) : metal::float2(0.65, 1.1)) : (brick ? metal::float2(1.72, 2.31) : metal::float2(0.88, 1.37));
        tile_1 = st * spacing;
        float _e53 = tile_1.y;
        float _e60 = tile_1.x;
        tile_1.x = _e60 + (0.5 * metal::fract(metal::floor(_e53) * 0.5));
        metal::float2 _e62 = tile_1;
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
    metal::float3 p_43,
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
    metal::float3 _e25 = sky_from(p_43, dir_1, g, noise_tex, repeat_samp, twilight_map);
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
    metal::float3 p_44,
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
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 environment = {};
    float ridge = -2.0;
    int i_13 = 0;
    metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_44 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
    bool _e18 = no_direct_sun(g);
    metal::float4 _e21 = g.sun;
    float _e24 = sat(metal::dot(n_11, _e21.xyz));
    float exposure_2 = _e18 ? 0.0 : (light * _e24);
    metal::float3 _e28 = window_sky(p_44, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);
    environment = _e28;
    float _e33 = g.optics.x;
    bool _e40 = afterglow(g);
    if (((_e33 > 0.5) && (ray_9.y > 0.025)) && !(_e40)) {
        metal::float3 _e52 = wind_coord(p_44 + (ray_9 * metal::max(1.0, (2450.0 - p_44.y) / ray_9.y)), g);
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
        bool loop_init_8 = true;
        while(true) {
            if (!loop_init_8) {
                int _e135 = i_13;
                i_13 = _e135 + 1;
            }
            loop_init_8 = false;
            int _e109 = i_13;
            if (_e109 < 3) {
            } else {
                break;
            }
            {
                int _e116 = i_13;
                float d_11 = metal::float3(420.0, 2250.0, 6380.0)[_e116];
                float _e118 = ridge;
                float _e127 = bed(p_44.xz + (metal::normalize(ray_9.xz + metal::float2(0.00001)) * d_11), height_tex);
                ridge = metal::max(_e118, (metal::max(_e127, 0.0) - p_44.y) / d_11);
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
    metal::float3 _e166 = city_reflection(p_44, n_11, ray_9, fp_5, _e165, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
    float _e169 = sat(metal::abs(metal::dot(eyeRay, n_11)));
    float fresnel = 0.055 + (0.945 * metal::pow(1.0 - _e169, 5.0));
    metal::float4 _e180 = g.sun;
    float _e183 = sat(metal::dot(ray_9, _e180.xyz));
    float gloss_1 = _e18 ? 0.0 : metal::pow(_e183, 1650.0 / (1.0 + (metal::min(fp_5, 3.0) * 2.0)));
    float _e198 = g.sun.w;
    metal::float3 back = (tint_3 * (0.28 + (0.23 * _e198))) + metal::float3(0.009, 0.016, 0.021);
    float clear_4 = 1.0 - metal::smoothstep(0.049, 0.084, tint_3.x);
    float _e226 = g.optics.x;
    float faceWeight = (_e226 > 0.5) ? (0.25 + (0.39 * clear_4)) : (0.15 + (0.18 * clear_4));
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
    metal::float2 cells = metal::float2((metal::abs(n_11.x) > metal::abs(n_11.z)) ? p_44.z : p_44.x, p_44.y) / metal::float2(2.55, 3.35);
    metal::float2 joint = metal::abs(metal::fract(cells) - metal::float2(0.5));
    float _e313 = curb_line(joint.x, 0.009, fp_5 / 2.55);
    float _e318 = curb_line(joint.y, 0.009, fp_5 / 3.35);
    float mullion = metal::max(_e313, _e318);
    return metal::mix(glass_2, metal::float3(0.024, 0.036, 0.051), (0.67 * mullion) * (1.0 - metal::smoothstep(0.15, 0.56, fp_5)));
}

metal::float3 district_paving(
    metal::float4 a_8,
    metal::float3 p_45,
    float fp_6,
    metal::float3 n_12,
    float light_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_19 = {};
    metal::float2 uv_4 = {};
    metal::float2 w = metal::float2(0.355, 0.313);
    metal::float3 glass = {};
    float k_6 = metal::rint(a_8.w);
    c_19 = a_8.xyz;
    if (k_6 == 50.0) {
        metal::float3 _e12 = park_turf(p_45.xz, noise_tex, repeat_samp);
        return _e12;
    }
    if ((k_6 == 66.0) || (k_6 == 65.0)) {
        metal::float2 _e20 = rotate(p_45.xz, 0.13);
        metal::float2 uv_17 = _e20 * 0.24;
        metal::float2 gap_1 = metal::abs(metal::fract(uv_17) - metal::float2(0.5));
        float _e34 = curb_line(metal::min(gap_1.x, gap_1.y), 0.009, fp_6 * 0.24);
        metal::float3 _e35 = c_19;
        float _e37 = noise(metal::floor(uv_17), noise_tex, repeat_samp);
        float _e45 = noise(p_45.xz * 1.35, noise_tex, repeat_samp);
        return _e35 * (((0.93 + (0.09 * _e37)) + (0.05 * _e45)) - ((0.23 * _e34) * (1.0 - metal::smoothstep(0.15, 1.6, fp_6))));
    }
    if (k_6 == 67.0) {
        metal::float2 _e63 = rotate(p_45.xz, 0.06);
        uv_4 = _e63 * metal::float2(1.14, 2.6);
        float _e71 = uv_4.y;
        float _e77 = uv_4.x;
        uv_4.x = _e77 + (0.5 * metal::fmod(metal::floor(_e71), 2.0));
        metal::float2 _e79 = uv_4;
        metal::float2 gap_2 = metal::abs(metal::fract(_e79 + metal::float2(0.5)) - metal::float2(0.5));
        metal::float3 _e88 = c_19;
        metal::float2 _e89 = uv_4;
        float _e91 = noise(metal::floor(_e89), noise_tex, repeat_samp);
        float _e100 = curb_line(metal::min(gap_2.x, gap_2.y), 0.042, fp_6);
        return _e88 * ((0.83 + (0.27 * _e91)) - ((0.28 * _e100) * (1.0 - metal::smoothstep(0.1, 0.65, fp_6))));
    }
    if (k_6 == 48.0) {
        float _e116 = noise(p_45.xz * 13.0, noise_tex, repeat_samp);
        float grain_2 = metal::mix(_e116, 0.5, metal::smoothstep(0.026, 0.15, fp_6));
        metal::float3 _e122 = c_19;
        float _e126 = noise(p_45.xz * 0.36, noise_tex, repeat_samp);
        return _e122 * ((0.79 + (0.24 * _e126)) + (0.19 * grain_2));
    }
    if (k_6 == 46.0) {
        metal::float2 _e139 = rotate(p_45.xz, 0.25);
        metal::float2 uv_18 = _e139 * metal::float2(0.74, 1.57);
        metal::float2 joint_1 = metal::abs(metal::fract(uv_18) - metal::float2(0.5));
        float _e152 = noise(p_45.xz * 1.46, noise_tex, repeat_samp);
        float _e157 = curb_line(metal::min(joint_1.x, joint_1.y), 0.036, fp_6);
        float _e161 = noise(metal::floor(uv_18) * 0.28, noise_tex, repeat_samp);
        metal::float3 _e162 = c_19;
        return _e162 * (((0.84 + (0.28 * _e161)) + (0.19 * (_e152 - 0.5))) - ((0.28 * _e157) * (1.0 - metal::smoothstep(0.25, 1.0, fp_6))));
    }
    if ((k_6 >= 24.0) && (k_6 <= 28.0)) {
        metal::float3 _e187 = c_19;
        metal::float3 _e188 = district_road(k_6, _e187, p_45, fp_6, noise_tex, repeat_samp);
        return _e188;
    }
    if (k_6 == 31.0) {
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise((p_45.xz * 0.092) + metal::float2(_e197 * 0.094, -(_e203) * 0.15), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate(p_45.xz, 0.63);
        float _e218 = g.eye.w;
        float _e224 = noise((_e212 * 0.413) - metal::float2(_e218 * 0.28, 0.0), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::float3((_e209 - 0.5) * 0.285, 1.0, (_e224 - 0.5) * 0.153));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_45 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance(p_45, metal::reflect(ray_10, ripple), metal::length((p_45 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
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
        float u_7 = metal::dot(p_45.xz, tangent);
        metal::float2 pitch_2 = (k_6 == 3.0) ? metal::float2(4.25, 3.19) : metal::float2(2.45, 3.63);
        float _e366 = curb_line(metal::fract((p_45.y / 14.3) + 0.028) - 0.5, 0.058, fp_6 / 14.3);
        float _e379 = curb_line(metal::fract(u_7 / (pitch_2.x * 2.0)) - 0.5, 0.071, fp_6 / (pitch_2.x * 2.0));
        metal::float2 cells_1 = metal::float2(u_7, p_45.y) / pitch_2;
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
        float fade_2 = metal::smoothstep(0.75, 3.8, fp_6);
        float _e454 = w.x;
        float _e456 = w.y;
        float mask_1 = metal::mix(band_2.x * band_2.y, (_e454 * _e456) * 4.0, fade_2);
        metal::float4 _e463 = g.origin;
        metal::float4 _e468 = g.eye;
        metal::float3 dir_2 = metal::reflect(metal::normalize((p_45 - _e463.xyz) - _e468.xyz), n_12);
        metal::float4 _e475 = g.sun;
        float _e478 = sat(metal::dot(n_12, _e475.xyz));
        bool _e481 = no_direct_sun(g);
        float exposure_3 = _e481 ? 0.0 : (_e478 * light_1);
        metal::float3 _e483 = window_sky(p_45, dir_2, exposure_3, g, noise_tex, repeat_samp, twilight_map);
        float _e485 = noise(metal::floor(cells_1), noise_tex, repeat_samp);
        float room = metal::mix(_e485, 0.5, fade_2);
        float _e496 = noise(metal::floor(cells_1 * metal::float2(0.25, 0.5)) + metal::float2(k_6, 12.0), noise_tex, repeat_samp);
        float _e502 = noise(metal::float2(metal::floor(cells_1.y), k_6 * 7.14), noise_tex, repeat_samp);
        float lamps = metal::smoothstep(0.589, 0.78, ((0.68 * room) + (0.23 * _e496)) + (0.21 * _e502));
        float _e517 = g.sun.w;
        float lit_5 = (1.0 - _e517) * metal::mix(lamps, 0.166, fade_2);
        metal::float3 shade_4 = metal::mix(metal::float3(1.0, 0.436, 0.153), metal::float3(0.7, 0.844, 1.0), metal::smoothstep(0.39, 0.87, _e496 + (0.11 * _e502)));
        float horizonFade = metal::smoothstep(17.0, 102.0, p_45.y);
        metal::float4 _e544 = g.origin;
        metal::float4 _e549 = g.eye;
        metal::float3 view = metal::normalize((p_45 - _e544.xyz) - _e549.xyz);
        float _e555 = sat(metal::abs(metal::dot(n_12, view)));
        float grazing = metal::pow(1.0 - _e555, 3.0);
        metal::float3 coating = metal::mix(metal::float3(0.025, 0.082, 0.113), metal::float3(0.052, 0.068, 0.072), 0.26 + (0.46 * _e502));
        metal::float3 _e573 = c_19;
        glass = (((coating + (_e573 * 0.083)) * (0.48 + (0.77 * exposure_3))) + (_e483 * (((0.101 + (0.113 * room)) + (0.24 * grazing)) + (0.058 * horizonFade)))) + ((shade_4 * lit_5) * 1.41);
        if ((a_8.w - k_6) > 0.3125) {
            metal::float3 _e603 = c_19;
            glass = (((coating + (_e603 * 0.083)) * (0.52 + (0.53 * exposure_3))) + (_e483 * 0.072)) + ((shade_4 * lit_5) * 1.41);
        } else {
            float _e622 = g.optics.x;
            if (((_e622 > 0.5) && (mask_1 > 0.025)) && (k_6 != 3.0)) {
                metal::float3 _e632 = facade_glass(p_45, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
                metal::float3 _e633 = glass;
                glass = metal::mix(_e633, _e632, ((k_6 == 1.0) || (k_6 == 5.0)) ? 0.69 : 0.42) + ((shade_4 * lit_5) * 0.54);
            }
        }
        float _e649 = w.y;
        float _e654 = curb_line(panes.y - _e649, 0.025, fp_6 / pitch_2.y);
        float _e659 = curb_line(panes.x, 0.012, fp_6 / pitch_2.x);
        metal::float3 frame = (k_6 == 4.0) ? metal::float3(0.424, 0.399, 0.342) : metal::float3(0.203, 0.217, 0.231);
        metal::float4 _e673 = g.origin;
        metal::float4 _e678 = g.eye;
        float d_12 = metal::length((p_45 - _e673.xyz) - _e678.xyz);
        metal::float3 _e682 = c_19;
        metal::float3 _e686 = land_radiance(_e682, p_45, n_12, d_12, light_1, 3.5, metal::float3(0.0), g, height_tex);
        metal::float3 _e690 = land_radiance(frame, p_45, n_12, d_12, light_1, 3.5, metal::float3(0.0), g, height_tex);
        metal::float3 _e691 = glass;
        metal::float3 surface_1 = metal::mix(_e686, _e691, mask_1 * (1.0 - (0.26 * _e659))) * (1.0 - (0.22 * _e654));
        metal::float3 frontage = metal::mix(surface_1, _e690, _e379 * ((k_6 == 3.0) ? 0.19 : 0.44)) * (1.0 - (0.27 * _e366));
        float _e727 = noise(metal::floor(cells_1) + metal::float2(0.91), noise_tex, repeat_samp);
        float lobby = (((1.0 - metal::smoothstep(25.0, 38.0, p_45.y)) * mask_1) * near_2) * _e727;
        float _e746 = g.sun.w;
        return (frontage * (0.88 + (0.12 * metal::smoothstep(23.0, 85.0, p_45.y)))) + ((metal::float3(0.355, 0.195, 0.068) * lobby) * (1.0 - _e746));
    } else {
        if (((((k_6 == 6.0) || (k_6 == 12.0)) || (k_6 == 11.0)) || (k_6 == 7.0)) || (k_6 == 19.0)) {
            float _e768 = noise(p_45.xz * 0.43, noise_tex, repeat_samp);
            metal::float2 scale = (k_6 == 12.0) ? metal::float2(2.82, 3.21) : metal::float2(0.72, 1.35);
            metal::float2 gap_3 = metal::abs(metal::fract(p_45.xz * scale) - metal::float2(0.5));
            float _e795 = curb_line(metal::min(gap_3.x, gap_3.y), 0.038, fp_6);
            metal::float3 _e798 = c_19;
            c_19 = _e798 * ((0.86 + (0.19 * _e768)) - ((0.25 * near_2) * _e795));
            if ((k_6 == 6.0) && (n_12.y > 0.85)) {
                metal::float2 panels = metal::abs(metal::fract((p_45.xz + metal::float2(p_45.y, 0.0)) / metal::float2(3.77, 7.55)) - metal::float2(0.5));
                float _e826 = curb_line(metal::min(panels.x, panels.y), 0.052, fp_6 * 0.23);
                float _e840 = noise(metal::floor((p_45.xz + metal::float2(p_45.y, 0.0)) / metal::float2(3.77, 7.55)) + metal::float2(0.13), noise_tex, repeat_samp);
                float _e846 = noise(p_45.xz * 0.23, noise_tex, repeat_samp);
                float _e852 = noise(p_45.xz * 0.064, noise_tex, repeat_samp);
                float stain = metal::smoothstep(0.54, 0.86, (_e846 * 0.54) + (_e852 * 0.46));
                float _e860 = noise(p_45.xz * 0.069, noise_tex, repeat_samp);
                metal::float3 _e879 = c_19;
                c_19 = _e879 * (((((0.67 + (0.26 * _e860)) + (0.17 * _e768)) - (0.29 * _e826)) + (0.28 * (_e840 - 0.5))) - (0.27 * stain));
                metal::float3 _e881 = c_19;
                metal::float3 _e882 = c_19;
                float _e895 = noise(metal::float2(metal::floor(p_45.y * 0.51), 0.2), noise_tex, repeat_samp);
                c_19 = metal::mix(_e881, _e882.zyx * metal::float3(1.26, 1.09, 0.81), 0.53 * _e895);
            }
            if (k_6 == 19.0) {
                metal::float2 uv_19 = metal::abs(metal::fract(p_45.xz / metal::float2(2.96, 12.8)) - metal::float2(0.5));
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
                float _e952 = curb_line(metal::fract((p_45.x + p_45.z) * 0.54) - 0.5, 0.063, fp_6 * 0.54);
                c_19 = metal::mix(_e936, metal::float3(0.039, 0.091, 0.137), 0.61 * (1.0 - _e952));
            } else {
                if (((k_6 == 13.0) || (k_6 == 20.0)) || (k_6 == 21.0)) {
                    metal::float3 _e966 = c_19;
                    float _e977 = g.sun.w;
                    c_19 = ((k_6 != 13.0) ? metal::float3(1.0, 0.22, 0.07) : _e966) * (1.0 + (2.7 * (1.0 - _e977)));
                } else {
                    if (((k_6 == 14.0) || (k_6 == 18.0)) || (k_6 == 22.0)) {
                        if ((k_6 == 14.0) && (n_12.y > 0.8)) {
                            metal::float2 louver = metal::abs(metal::fract(p_45.xz * 0.237) - metal::float2(0.5));
                            float _e1010 = noise(p_45.xz * 0.128, noise_tex, repeat_samp);
                            float _e1021 = curb_line(metal::length(louver) - 0.24, 0.097, fp_6 * 0.237);
                            metal::float3 _e1025 = c_19;
                            c_19 = _e1025 * ((0.76 + (0.21 * _e1010)) - (0.43 * _e1021));
                        } else {
                            float _e1038 = curb_line(metal::fract(p_45.y * 2.7) - 0.5, 0.11, fp_6 * 2.7);
                            metal::float3 _e1042 = c_19;
                            c_19 = _e1042 * (1.0 - ((0.19 * near_2) * _e1038));
                        }
                    } else {
                        if (((k_6 == 30.0) || (k_6 == 9.0)) || (k_6 == 16.0)) {
                            float _e1060 = noise((p_45.xz * 0.44) + metal::float2(p_45.y * 0.24), noise_tex, repeat_samp);
                            float _e1069 = noise((p_45.xz * 0.96) - metal::float2(p_45.y * 0.31), noise_tex, repeat_samp);
                            float _e1073 = noise(p_45.xz * 0.061, noise_tex, repeat_samp);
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
                                float _e1137 = curb_line(metal::fract(p_45.y * 0.193) - 0.5, 0.036, fp_6 * 0.193);
                                float _e1141 = noise(p_45.xz * 0.23, noise_tex, repeat_samp);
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
    metal::float3 p_46,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44, 0.68);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_46.z : p_46.x;
    metal::float2 q_20 = (metal::abs(n_13.y) > 0.71) ? p_46.xz : metal::float2(horizontal, p_46.y);
    if ((k_2 == 43.0) || (k_2 == 44.0)) {
        metal::float2 wood = (k_2 == 44.0) ? q_20.yx : q_20;
        float spacing_1 = (k_2 == 44.0) ? 0.208 : 0.169;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5);
        float fade_3 = 1.0 - metal::smoothstep(0.17, 0.87, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405, 0.495, offset_3);
        float bevel = 1.0 - metal::smoothstep(0.013, 0.061, metal::abs(offset_3 - 0.376));
        float _e62 = noise(wood * metal::float2(45.0, 1.73), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1, wood.y * 0.2), noise_tex, repeat_samp);
        float board = _e72 - 0.5;
        float _e79 = noise(wood * metal::float2(0.94, 0.27), noise_tex, repeat_samp);
        float wear = _e79 - 0.5;
        return colour * ((1.0 + (0.094 * wear)) + (fade_3 * ((((0.15 * board) - (0.36 * gap_4)) + (0.124 * bevel)) + (0.13 * fibre))));
    }
    if (k_2 == 45.0) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999) ? ((metal::abs(n_13.x) > 0.001) ? p_46.z : p_46.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515) - 0.5);
        float fold = 1.0 - metal::smoothstep(0.01, 0.054, rib);
        float gleam = 1.0 - metal::smoothstep(0.01, 0.044, metal::abs(rib - 0.057));
        float _e136 = noise(p_46.xz * 0.13, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_46.y * 0.27), 0.32), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135, 0.147, 0.143), 0.24 + (0.38 * _e143));
        float _e160 = noise(p_46.xz * 0.4, noise_tex, repeat_samp);
        return patina * (((0.79 + (0.21 * _e136)) + (0.14 * _e160)) + (((0.28 * gleam) - (0.52 * fold)) * (1.0 - metal::smoothstep(0.04, 0.275, fp_7))));
    }
    if (k_2 == 42.0) {
        float fins = metal::cos(q_20.y * 29.4) * (1.0 - metal::smoothstep(0.04, 0.21, fp_7));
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
    float y_7 = q_20.y / _e215;
    float stagger = ((k_2 == 38.0) || (k_2 == 40.0)) ? ((0.5 * metal::fract(metal::floor(y_7) * 0.5)) * 2.0) : 0.0;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_20.x / _e234) + stagger, y_7);
    metal::float2 local_5 = metal::abs(metal::fract(cell_3) - metal::float2(0.5));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5 - local_5.x) * _e247, (0.5 - local_5.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0 - metal::smoothstep(0.23, 0.98, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0) ? 0.008 : 0.019, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0) ? 0.44 : -0.39;
    float _e287 = noise(metal::float2(horizontal * 1.31, q_20.y * 0.078), noise_tex, repeat_samp);
    float _e290 = noise(q_20 * 11.0, noise_tex, repeat_samp);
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
    metal::float3 p_47,
    metal::float3 n_14,
    float fp_8,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float4 _e4 = kovik_pane(k_4);
    float u_8 = metal::dot(p_47.xz, metal::normalize(metal::float2(n_14.z, -(n_14.x)) + metal::float2(0.00001)));
    metal::float2 uv_20 = metal::float2(u_8, p_47.y - ((k_4 == 59.0) ? 42.69 : 22.25)) / _e4.xy;
    metal::float2 aa_2 = metal::clamp(metal::float2(0.47 * fp_8) / _e4.xy, metal::float2(0.008), metal::float2(0.405));
    metal::float2 f_9 = metal::abs(metal::fract(uv_20) - metal::float2(0.5));
    metal::float2 cover_1 = metal::float2(1.0) - metal::smoothstep(_e4.zw - aa_2, _e4.zw + aa_2, f_9);
    float mean = (4.0 * _e4.z) * _e4.w;
    float blur = metal::smoothstep(0.64, 3.2, fp_8);
    metal::float2 seed_2 = metal::floor(p_47.xz * 0.014);
    float _e70 = noise(metal::floor(uv_20 * metal::float2((k_4 == 59.0) ? 0.22 : 0.5, 1.0)) + seed_2, noise_tex, repeat_samp);
    float _e76 = noise(metal::floor(uv_20) + metal::float2(311.0, 151.0), noise_tex, repeat_samp);
    float level = metal::smoothstep(0.46, 0.69, (0.71 * _e70) + (0.29 * _e76));
    metal::float3 shade_5 = metal::mix(metal::float3(1.0, 0.512, 0.213), metal::float3(0.52, 0.72, 1.0), metal::smoothstep(0.48, 0.86, _e76) * ((k_4 >= 57.0) ? 0.94 : 0.26));
    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);
    return (metal::mix(shade_5 * level, metal::float3(0.34, 0.227, 0.163), blur) * mask_2) * metal::mix(1.04, 0.21, blur);
}

metal::float3 kovik_surface(
    float k_5,
    metal::float3 albedo_2,
    metal::float3 p_48,
    metal::float3 n_15,
    float d_3,
    float fp_9,
    float sun_3,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float2 tangent_1 = metal::normalize(metal::float2(n_15.z, -(n_15.x)) + metal::float2(0.00001));
    float u_9 = metal::dot(p_48.xz, tangent_1);
    if (k_5 == 60.0) {
        float rib_1 = metal::abs(metal::fract(u_9 * 2.9) - 0.5);
        float seam_2 = metal::abs(metal::fract(p_48.y * 4.6) - 0.5);
        float detail_3 = 1.0 - metal::smoothstep(0.07, 0.38, fp_9);
        float _e45 = noise(metal::floor(metal::float2(u_9 * 2.9, p_48.y * 4.6)), noise_tex, repeat_samp);
        float tile_4 = metal::mix(1.0, ((0.88 + (0.23 * _e45)) - (0.16 * (1.0 - metal::smoothstep(0.02, 0.13, seam_2)))) + (0.1 * metal::smoothstep(0.3, 0.5, rib_1)), detail_3);
        metal::float3 _e67 = land_radiance(albedo_2 * tile_4, p_48, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex);
        return _e67;
    }
    if (k_5 == 59.0) {
        metal::float2 uv_21 = metal::float2(u_9 / 1.62, (p_48.y - 42.69) / 4.06);
        metal::float2 cell_4 = metal::abs(metal::fract(uv_21) - metal::float2(0.5));
        float _e89 = curb_line(0.5 - cell_4.x, 0.029, fp_9 * 0.58);
        float apron_1 = metal::smoothstep(0.36 - metal::min(0.15, fp_9 * 0.21), 0.41 + metal::min(0.15, fp_9 * 0.21), cell_4.y);
        metal::float3 _e105 = facade_glass(p_48, n_15, albedo_2, sun_3, fp_9, true, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
        float _e109 = noise(metal::floor(uv_21) * 0.47, noise_tex, repeat_samp);
        metal::float3 glass_3 = _e105 * (0.93 + (0.15 * _e109));
        float band_3 = metal::mix(metal::max(_e89, apron_1), 0.25, metal::smoothstep(0.32, 2.1, fp_9));
        return metal::mix(glass_3, (glass_3 * 0.46) + (albedo_2 * 0.12), band_3);
    }
    metal::float4 _e127 = kovik_pane(k_5);
    metal::float2 pitch_3 = _e127.xy;
    metal::float2 halfPane_1 = _e127.zw;
    metal::float2 uv_22 = metal::float2(u_9, p_48.y - 22.25) / pitch_3;
    metal::float2 f_10 = metal::abs(metal::fract(uv_22) - metal::float2(0.5));
    metal::float2 aa_3 = metal::clamp(metal::float2(0.47 * fp_9) / pitch_3, metal::float2(0.002), metal::float2(0.39));
    metal::float2 cover_2 = metal::float2(1.0) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_10);
    metal::float2 surround = metal::float2(1.0) - metal::smoothstep((halfPane_1 + metal::float2(0.038)) - aa_3, (halfPane_1 + metal::float2(0.038)) + aa_3, f_10);
    float avg = (4.0 * halfPane_1.x) * halfPane_1.y;
    float blur_1 = metal::smoothstep(0.49, 2.44, fp_9);
    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
    float casing = metal::mix(surround.x * surround.y, avg + 0.074, blur_1);
    metal::float3 frames = (k_5 >= 57.0) ? metal::float3(0.075, 0.084, 0.085) : metal::float3(0.64, 0.605, 0.518);
    metal::float2 bars = metal::float2(1.0) - metal::smoothstep(metal::float2(0.009) - aa_3, metal::float2(0.017) + aa_3, f_10);
    float wood_1 = metal::max(bars.x, bars.y) * (1.0 - metal::smoothstep(0.07, 0.48, fp_9));
    float lintel = 1.0 - metal::smoothstep(0.01, 0.043 + metal::min(0.2, fp_9 * 0.25), metal::abs(metal::fract(uv_22.y) - 0.168));
    float _e234 = noise(metal::float2(u_9, p_48.y) * 0.28, noise_tex, repeat_samp);
    metal::float3 finish_2 = (albedo_2 * (0.92 + (0.16 * _e234))) * (1.0 - ((0.24 * lintel) * (1.0 - blur_1)));
    metal::float3 _e250 = land_radiance(metal::mix(finish_2, frames, casing), p_48, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex);
    float _e257 = noise(metal::floor(uv_22) + metal::floor(p_48.xz * 0.021), noise_tex, repeat_samp);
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
    metal::float3 p_49,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float d_4 = 0.0;
    metal::float4 pulse = g.pulse;
    float z_1 = p_49.z;
    float x_3 = metal::abs(p_49.x);
    float t_9 = g.eye.w;
    float _e15 = sat((x_3 - 1.15) / 6.54);
    float lip = -4.6 + (_e15 * 6.92);
    float chord = (z_1 - lip) / (7.87 - (6.41 * _e15));
    if (((pulse.x + pulse.y) <= 0.005) && ((((x_3 <= 0.72) || (x_3 > 8.3)) || (chord < -0.13)) || (chord > 1.31))) {
        return 0.0;
    }
    float _e47 = g.aero.x;
    float _e48 = sat(_e47);
    float _e54 = g.engine.w;
    float top_2 = (_e54 >= 0.0) ? 1.0 : -1.0;
    float base_3 = (p_49.y - (0.39 - (0.59 * _e15))) * top_2;
    bool wingHere = ((((((_e48 > 0.006) && (x_3 > 1.03)) && (x_3 < 8.21)) && (chord > -0.35)) && (chord < (0.632 + (0.57 * _e48)))) && (base_3 > (-0.59 - (0.81 * _e48)))) && (base_3 < (0.89 + (2.12 * _e48)));
    float _e100 = g.aero.y;
    float yy = p_49.y + ((z_1 - 1.0) * metal::clamp(_e100, -0.28, 0.28));
    float _e109 = g.aero.z;
    float slip = metal::clamp(_e109, -0.14, 0.14);
    float r_10 = metal::length(metal::float2(p_49.x - (z_1 * slip), yy * 1.18));
    float plume_1 = (z_1 - 4.5) - (3.0 * pulse.z);
    bool shock = (pulse.x + pulse.y) > 0.005;
    bool wake = (((shock && (pulse.y > 0.0)) && (plume_1 > -2.01)) && (plume_1 < 6.01)) && (metal::abs(((r_10 - 5.14) - (0.38 * plume_1)) - (0.83 * pulse.z)) < 3.47);
    float advance = ((1.55 * pulse.z) - (0.68 * pulse.x)) + (0.38 * metal::sin((t_9 * 9.0) + pulse.w));
    float pad_1 = (0.64 * (0.48 + pulse.z)) + (0.555 * (1.58 + (2.48 * pulse.z)));
    float dz_1 = (z_1 + 2.94) - advance;
    bool cone = (((((shock && (pulse.x > 0.0)) && (z_1 < 11.61)) && (r_10 > 0.67)) && (r_10 < 10.4)) && (dz_1 > (((0.94 * r_10) - pad_1) - 0.22))) && (dz_1 < (((1.32 * r_10) + pad_1) + 2.42));
    if ((!(wingHere) && !(wake)) && !(cone)) {
        return 0.0;
    }
    metal::float3 a_14 = metal::float3(p_49.xy, z_1 - (t_9 * 10.0));
    float _e228 = noise3_((a_14 * 0.53) + metal::float3(pulse.w), noise_tex, repeat_samp);
    float _e233 = noise3_((a_14 * 1.39) + metal::float3(_e228), noise_tex, repeat_samp);
    float _e238 = noise3_((a_14 * 3.81) + metal::float3(_e233), noise_tex, repeat_samp);
    float vapor = (((_e228 - 0.5) * 0.61) + ((_e233 - 0.5) * 0.32)) + ((_e238 - 0.5) * 0.18);
    if (wake || cone) {
        float theta_1 = metal::atan2(yy, p_49.x + 0.00001);
        float lobe = (0.41 * metal::cos(((theta_1 * 3.0) + pulse.w) + (t_9 * 3.0))) + (0.23 * metal::sin((theta_1 * 7.0) - (t_9 * 3.2)));
        if (cone) {
            float sweep = metal::abs(metal::cos(theta_1));
            float _e283 = sq(sweep);
            float front = ((-2.94 + advance) + (r_10 * (1.32 - (0.38 * _e283)))) + (lobe * (0.48 + pulse.z));
            float delta_3 = (z_1 - front) + (vapor * (1.58 + (2.48 * pulse.z)));
            float rim_1 = 1.0 - metal::smoothstep(5.6, 8.36, (r_10 + (vapor * 2.5)) + lobe);
            float hole = metal::smoothstep(0.68, 1.68, r_10);
            float inner = metal::smoothstep(-0.21, 0.38, delta_3) * (1.0 - metal::smoothstep(0.54, 2.96 + vapor, delta_3));
            float cut = metal::smoothstep(-0.26, 0.085, (vapor + 0.132) - (pulse.z * (0.4 + (0.19 * metal::sin((6.0 * theta_1) + z_1)))));
            float cap_1 = 1.0 - metal::smoothstep(7.4, 11.6, z_1);
            float _e357 = d_4;
            d_4 = _e357 + ((((((pulse.x * hole) * rim_1) * inner) * cut) * cap_1) * (0.48 + (vapor * 0.93)));
        }
        if (wake) {
            float shell = metal::abs(((((r_10 - 5.14) - (0.38 * plume_1)) - (0.83 * pulse.z)) - (1.6 * vapor)) - lobe);
            float _e396 = d_4;
            d_4 = _e396 + (((((pulse.y * metal::smoothstep(-2.0, 1.0, plume_1)) * (1.0 - metal::smoothstep(1.0, 6.0, plume_1))) * (1.0 - metal::smoothstep(0.14, 1.93, shell))) * metal::smoothstep(-0.035, 0.29, vapor)) * 0.35);
        }
    }
    if (wingHere) {
        float side_6 = (p_49.x > 0.0) ? 1.0 : -1.0;
        float phase_1 = ((side_6 * 1.73) + (z_1 * 1.29)) - (t_9 * 5.7);
        float _e415 = g.aero.z;
        float _e421 = g.controls.y;
        float skew = side_6 * metal::clamp((_e415 * 1.4) + (_e421 * 0.17), -0.26, 0.26);
        float q_21 = (chord + (0.035 * metal::sin(phase_1))) + (vapor * 0.17);
        float span_4 = metal::smoothstep(1.04, 1.97, x_3) * (1.0 - metal::smoothstep(5.33, 7.73, x_3 + (vapor * 0.84)));
        float fan = metal::smoothstep(-0.067, 0.125, q_21) * (1.0 - metal::smoothstep(0.22 + (0.19 * _e48), 0.5 + (0.57 * _e48), q_21));
        float rise_1 = metal::smoothstep(-0.03, 0.35, q_21);
        float dx_1 = x_3 - (((2.12 + (1.55 * rise_1)) + (0.38 * q_21)) + skew);
        float arch = metal::exp((-0.43 * dx_1) * dx_1);
        float thickness = 0.14 + ((0.33 + (0.57 * arch)) * _e48);
        float lift = (0.146 + (0.09 * _e48)) + ((rise_1 * _e48) * (0.29 + (0.84 * arch)));
        float center_5 = (lift + (vapor * (0.21 + (0.69 * rise_1)))) + ((0.092 * metal::sin(phase_1)) * rise_1);
        float falloff_1 = 1.0 - metal::smoothstep(0.057, thickness, metal::abs(base_3 - center_5));
        float fringe = metal::smoothstep(-0.15, 0.17, (((vapor + 0.19) - (0.42 * q_21)) + (0.17 * arch)) - (0.095 * _e15));
        float striae = 0.5 + (0.5 * metal::cos((((base_3 - lift) * 6.0) + (_e15 * 8.0)) + (vapor * 5.0)));
        float ridge_2 = (1.0 - metal::smoothstep(0.045, 0.36, metal::abs((base_3 - 0.22) - (0.19 * rise_1)))) * (1.0 - metal::smoothstep(0.07, 0.31, metal::abs(q_21 - 0.1)));
        float _e580 = d_4;
        d_4 = _e580 + (((_e48 * span_4) * (1.0 + skew)) * (((fan * falloff_1) * (((0.12 + (1.51 * fringe)) + vapor) + (0.15 * striae))) + (0.53 * ridge_2)));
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
    metal::float3 p_50 = {};
    float remain = 1.0;
    metal::float3 col_1 = metal::float3(0.0);
    int i_14 = 0;
    metal::float4x4 _e5 = g.body;
    metal::float4x4 basis_1 = metal::transpose(_e5);
    metal::float4 _e9 = g.eye;
    metal::float3 eye_8 = (basis_1 * metal::float4(_e9.xyz, 0.0)).xyz;
    metal::float3 v_30 = (basis_1 * metal::float4(rd_10, 0.0)).xyz;
    metal::float3 inv_3 = metal::float3(1.0) / metal::select(metal::float3(0.00001), v_30, metal::abs(v_30) > metal::float3(0.00001));
    float _e32 = g.pulse.x;
    float _e36 = g.pulse.y;
    bool wing_only = (_e32 + _e36) <= 0.005;
    metal::float3 lower_1 = wing_only ? metal::float3(-8.51, -2.79, -5.65) : metal::float3(-10.0, -8.5, -6.3);
    metal::float3 upper = wing_only ? metal::float3(8.51, 3.17, 5.86) : metal::float3(10.0, 8.5, 15.0);
    metal::float3 a_15 = (lower_1 - eye_8) * inv_3;
    metal::float3 b_8 = (upper - eye_8) * inv_3;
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
    p_50 = eye_8 + (v_30 * (start_2 + (dt * offset_4)));
    metal::float4 _e123 = g.sun;
    metal::float3 to_sun = (basis_1 * metal::float4(_e123.xyz, 0.0)).xyz;
    bool _e129 = at_night(g);
    bool _e130 = no_direct_sun(g);
    bool dim_1 = _e130 && !(_e129);
    metal::float4 _e135 = g.sun;
    float _e138 = sat(metal::dot(rd_10, _e135.xyz));
    float glare = dim_1 ? 0.0 : metal::pow(_e138, 5.0);
    float _e146 = g.climate.x;
    float moist = 1.0 + (0.127 * _e146);
    metal::float3 _e151 = sunColor(g);
    metal::float3 _e152 = horizon(g);
    metal::float3 sun_9 = dim_1 ? (_e152 * 2.0) : _e151;
    bool loop_init_9 = true;
    while(true) {
        if (!loop_init_9) {
            int _e257 = i_14;
            i_14 = _e257 + 1;
        }
        loop_init_9 = false;
        int _e158 = i_14;
        if (_e158 < steps) {
        } else {
            break;
        }
        {
            metal::float3 _e160 = p_50;
            float _e161 = condensate(_e160, g, noise_tex, repeat_samp);
            if (_e161 > 0.003) {
                float extinction_2 = 1.0 - metal::exp(((-(_e161) * dt) * 1.15) * moist);
                if (!(_e129)) {
                    metal::float3 _e173 = p_50;
                    float face = dim_1 ? 0.0 : metal::dot(metal::normalize(metal::float3(_e173.xy, 0.34)), to_sun);
                    float silhouette = metal::smoothstep(0.04, 0.31, _e161) * (1.0 - metal::smoothstep(0.32, 0.79, _e161));
                    float _e191 = sat(_e161);
                    float _e195 = p_50.y;
                    float _e200 = sat(1.2 - (_e195 * 0.53));
                    float selfShade = wing_only ? ((0.105 * _e191) * _e200) : 0.0;
                    float _e204 = p_50.y;
                    float _e221 = sat(((((0.36 + (_e204 * 0.043)) + (0.42 * glare)) + (0.197 * (1.0 - _e161))) + (0.162 * face)) - selfShade);
                    float _e238 = sat(face);
                    metal::float3 c_27 = metal::mix(metal::float3(0.261, 0.343, 0.46), metal::float3(1.37, 1.45, 1.52) * sun_9, _e221) + (((sun_9 * (0.24 + (0.37 * glare))) * silhouette) * _e238);
                    float _e241 = remain;
                    metal::float3 _e244 = col_1;
                    col_1 = _e244 + ((c_27 * _e241) * extinction_2);
                }
                float _e248 = remain;
                remain = _e248 * (1.0 - extinction_2);
            }
            metal::float3 _e251 = p_50;
            p_50 = _e251 + (dt * v_30);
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
    Quad input_5,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> shock_layer
) {
    metal::float3 _e2 = ray_direction(input_5.uv, g);
    metal::float4x4 _e5 = g.body;
    metal::float4x4 basis_2 = metal::transpose(_e5);
    metal::float4 _e9 = g.eye;
    metal::float3 eye_9 = (basis_2 * metal::float4(_e9.xyz, 0.0)).xyz;
    metal::float3 v_31 = (basis_2 * metal::float4(_e2, 0.0)).xyz;
    metal::float3 inv_4 = metal::float3(1.0) / metal::select(metal::float3(0.00001), v_31, metal::abs(v_31) > metal::float3(0.00001));
    metal::float3 a_16 = (metal::float3(-10.0, -8.5, -6.3) - eye_9) * inv_4;
    metal::float3 b_9 = (metal::float3(10.0, 8.5, 15.0) - eye_9) * inv_4;
    metal::float3 lo_2 = metal::min(a_16, b_9);
    metal::float3 hi_3 = metal::max(a_16, b_9);
    float start_3 = metal::max(metal::max(lo_2.x, lo_2.y), metal::max(lo_2.z, 0.0));
    float end_2 = metal::min(metal::min(hi_3.x, hi_3.y), metal::min(hi_3.z, 10000.0));
    if (start_3 >= end_2) {
        metal::discard_fragment();
    }
    metal::float3 ext_a = (metal::float3(-10.0, -8.5, -10.6) - eye_9) * inv_4;
    metal::float3 extra = metal::max(ext_a, b_9);
    float depth_stop = metal::min(metal::min(extra.x, extra.y), metal::min(extra.z, 10000.0));
    metal::float2 pad_2 = metal::float2(0.51) / static_cast<metal::float2>(metal::uint2(shock_layer.get_width(), shock_layer.get_height()));
    metal::float4 _e82 = g.size;
    metal::float2 uv_23 = metal::clamp(input_5.clip.xy / _e82.xy, pad_2, metal::float2(1.0) - pad_2);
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
    uint i_15
) {
    float x_4 = (((i_15 == 1u) || (i_15 == 4u)) || (i_15 == 5u)) ? 1.0 : -1.0;
    float y_8 = (((i_15 == 2u) || (i_15 == 3u)) || (i_15 == 5u)) ? 1.0 : -1.0;
    return metal::float2(x_4, y_8);
}

metal::float3 arcSocket(
    float side_1,
    constant Globals& g
) {
    return metal::float3(side_1 * 0.925, 0.0, 6.32);
}

metal::float3 arcJetTurn(
    metal::float3 q_6,
    float side_2,
    float bend,
    constant Globals& g
) {
    float _e19 = g.controls.x;
    float _e25 = g.controls.y;
    float tilt = ((0.267 * _e19) + ((0.077 * _e25) * side_2)) * bend;
    float _e34 = g.controls.z;
    float steer = (0.032 * _e34) * bend;
    metal::float2 _e39 = rotate(q_6.yz, tilt);
    metal::float2 _e43 = rotate(metal::float2(q_6.x, _e39.y), steer);
    return metal::float3(_e43.x, _e39.x, _e43.y);
}

Surface articulate(
    MeshIn v_14,
    constant Globals& g
) {
    metal::float3 point = {};
    metal::float3 normal_1 = {};
    metal::float3 p_51 = {};
    metal::float3 n_16 = {};
    p_51 = v_14.p;
    n_16 = v_14.n;
    float _e87 = p_51.x;
    float w_3 = metal::abs(_e87);
    float _e90 = p_51.x;
    float sign_x = metal::sign(_e90);
    if (v_14.part >= 20.0) {
        metal::float4x4 _e97 = g.body;
        metal::float3 _e98 = p_51;
        metal::float3 pos_3 = (_e97 * metal::float4(_e98, 1.0)).xyz;
        metal::float4x4 _e105 = g.vp;
        metal::float4x4 _e111 = g.body;
        metal::float3 _e112 = n_16;
        metal::float3 _e118 = p_51;
        return Surface {_e105 * metal::float4(pos_3, 1.0), pos_3, (_e111 * metal::float4(_e112, 0.0)).xyz, v_14.c, _e118, v_14.part, metal::float2(0.0)};
    } else {
        if (v_14.part == 15.0) {
            metal::float4 _e128 = g.tail;
            metal::float2 hinge = _e128.zw;
            float _e133 = g.tail.x;
            float _e137 = g.tail.y;
            float _e139 = p_51.x;
            float angle_2 = (_e139 > 0.0) ? _e137 : _e133;
            float _e144 = p_51.x;
            metal::float3 _e145 = p_51;
            metal::float2 _e148 = rotate(_e145.yz - hinge, angle_2);
            p_51 = metal::float3(_e144, _e148 + hinge);
            float _e152 = n_16.x;
            metal::float3 _e153 = n_16;
            metal::float2 _e155 = rotate(_e153.yz, angle_2);
            n_16 = metal::float3(_e152, _e155);
        } else {
            if ((v_14.part >= 3.0) && (v_14.part < 9.0)) {
                uint i_23 = static_cast<uint>((v_14.part - 3.0) / 2.0);
                float side_7 = (i_23 == 0u) ? 0.0 : ((i_23 == 1u) ? -1.0 : 1.0);
                metal::float4 _e179 = wheel_hub(i_23, g);
                metal::float3 pivot_1 = metal::float3((side_7 * 1.7), -0.27, _e179.z);
                float _e198 = g.controls.w;
                float fold_1 = 1.0 - metal::smoothstep(0.015, 0.985, _e198);
                float _e205 = g.gear[i_23];
                float stroke = (_e205 + ((0.213 * fold_1) * fold_1)) - ((i_23 == 0u) ? 0.1 : 0.0);
                float len = ((i_23 == 0u) ? 1.43 : 1.33);
                metal::float3 _e231 = p_51;
                p_51 = _e231 - pivot_1;
                if (((static_cast<uint>(v_14.part) - 3u) % 2u) == 1u) {
                    float _e244 = g.gear.w;
                    float a_17 = -(_e244) / _e179.w;
                    metal::float3 _e248 = p_51;
                    metal::float2 _e253 = rotate(_e248.yz + metal::float2(len, 0.0), a_17);
                    float _e255 = p_51.x;
                    p_51 = metal::float3(_e255, (_e253.x - len) + stroke, _e253.y);
                    float _e262 = n_16.x;
                    metal::float3 _e263 = n_16;
                    metal::float2 _e265 = rotate(_e263.yz, a_17);
                    n_16 = metal::float3(_e262, _e265);
                } else {
                    float _e271 = p_51.y;
                    p_51.y = _e271 * (1.0 - (stroke / len));
                }
                if (i_23 == 0u) {
                    float _e276 = p_51.x;
                    metal::float3 _e277 = p_51;
                    metal::float2 _e281 = rotate(_e277.yz, 1.74 * fold_1);
                    p_51 = metal::float3(_e276, _e281);
                    float _e284 = n_16.x;
                    metal::float3 _e285 = n_16;
                    metal::float2 _e289 = rotate(_e285.yz, 1.74 * fold_1);
                    n_16 = metal::float3(_e284, _e289);
                } else {
                    metal::float3 _e291 = p_51;
                    metal::float2 _e297 = rotate(_e291.xy, (-(side_7) * 1.89) * fold_1);
                    float _e299 = p_51.z;
                    p_51 = metal::float3(_e297, _e299);
                    metal::float3 _e301 = n_16;
                    metal::float2 _e307 = rotate(_e301.xy, (-(side_7) * 1.89) * fold_1);
                    float _e309 = n_16.z;
                    n_16 = metal::float3(_e307, _e309);
                }
                metal::float3 _e311 = p_51;
                p_51 = _e311 + pivot_1;
                float _e320 = p_51.y;
                p_51.y = _e320 + (((i_23 == 0u) ? 0.204 : 0.087) * fold_1);
            } else {
                if (v_14.part == 9.0) {
                    metal::float3 _e325 = arcSocket(sign_x, g);
                    float _e329 = p_51.z;
                    float bend_1 = metal::smoothstep(6.32, 6.71, _e329);
                    float _e334 = g.power.z;
                    float _e340 = g.power.y;
                    float flex = (((0.13 * _e334) - (0.031 * _e340)) * bend_1);
                    metal::float3 _e353 = p_51;
                    p_51 = _e353 - _e325;
                    metal::float3 _e355 = p_51;
                    float _e363 = p_51.z;
                    metal::float3 _e365 = arcJetTurn(metal::float3(_e355.xy * metal::float2(1.0, 1.0 + flex), _e363), sign_x, bend_1, g);
                    p_51 = _e365 + _e325;
                    metal::float3 _e367 = n_16;
                    metal::float3 _e368 = arcJetTurn(_e367, sign_x, bend_1, g);
                    n_16 = _e368;
                } else {
                    if ((v_14.part == 10.0) || (v_14.part == 13.0)) {
                        metal::float2 pin = metal::float2(1.01, 0.531);
                        float _e384 = g.climate.w;
                        float a_18 = -1.013 * metal::smoothstep(0.02, 0.99, _e384);
                        if (v_14.part == 10.0) {
                            float _e392 = p_51.x;
                            metal::float3 _e393 = p_51;
                            metal::float2 _e396 = rotate(_e393.yz - pin, a_18);
                            p_51 = metal::float3(_e392, _e396 + pin);
                            float _e400 = n_16.x;
                            metal::float3 _e401 = n_16;
                            metal::float2 _e403 = rotate(_e401.yz, a_18);
                            n_16 = metal::float3(_e400, _e403);
                        } else {
                            metal::float2 upper_1 = metal::float2(0.91, 1.727);
                            metal::float2 lower_2 = metal::float2(0.961, 0.908);
                            metal::float2 _e412 = rotate(upper_1 - pin, a_18);
                            metal::float2 top_3 = _e412 + pin;
                            metal::float2 axis_1 = upper_1 - lower_2;
                            metal::float3 _e415 = p_51;
                            float _e421 = sat(metal::dot(_e415.yz - lower_2, axis_1) / metal::dot(axis_1, axis_1));
                            float twist = metal::atan2(top_3.y - lower_2.y, top_3.x - lower_2.x) - metal::atan2(axis_1.y, axis_1.x);
                            metal::float3 _e433 = p_51;
                            metal::float2 _e437 = rotate(_e433.yz - metal::mix(lower_2, upper_1, _e421), twist);
                            float _e439 = p_51.x;
                            p_51 = metal::float3(_e439, metal::mix(lower_2, top_3, _e421) + _e437);
                            float _e444 = n_16.x;
                            metal::float3 _e445 = n_16;
                            metal::float2 _e447 = rotate(_e445.yz, twist);
                            n_16 = metal::float3(_e444, _e447);
                        }
                    } else {
                        if ((v_14.part == 11.0) || (v_14.part == 12.0)) {
                            bool nose_1 = v_14.part == 12.0;
                            metal::float2 pin_1 = metal::float2(sign_x * (nose_1 ? 0.399 : 0.655), nose_1 ? -0.59 : -0.675);
                            float _e476 = g.controls.w;
                            float a_19 = (sign_x * (nose_1 ? 1.24 : -0.834)) * metal::smoothstep(0.002, 0.32, _e476);
                            metal::float3 _e479 = p_51;
                            metal::float2 _e482 = rotate(_e479.xy - pin_1, a_19);
                            float _e485 = p_51.z;
                            p_51 = metal::float3(_e482 + pin_1, _e485);
                            metal::float3 _e487 = n_16;
                            metal::float2 _e489 = rotate(_e487.xy, a_19);
                            float _e491 = n_16.z;
                            n_16 = metal::float3(_e489, _e491);
                        } else {
                            float _e494 = p_51.y;
                            float _e501 = p_51.z;
                            if (((_e494 > 0.8) && (w_3 > 1.68)) && (_e501 > 4.58)) {
                                float _e506 = p_51.y;
                                float hinge_1 = 4.59 + (0.317 * _e506);
                                float _e514 = g.controls.z;
                                float _e520 = p_51.y;
                                float a_20 = (0.283 * _e514) * metal::smoothstep(0.8, 1.14, _e520);
                                float _e524 = p_51.z;
                                if (_e524 > hinge_1) {
                                    float _e527 = p_51.y;
                                    float hinge_x = sign_x * (1.415 + (0.521 * _e527));
                                    float _e534 = p_51.x;
                                    float _e537 = p_51.z;
                                    metal::float2 _e540 = rotate(metal::float2(_e534 - hinge_x, _e537 - hinge_1), a_20);
                                    float _e544 = p_51.y;
                                    p_51 = metal::float3(_e540.x + hinge_x, _e544, _e540.y + hinge_1);
                                    metal::float3 _e548 = n_16;
                                    metal::float2 _e550 = rotate(_e548.xz, a_20);
                                    float _e553 = n_16.y;
                                    n_16 = metal::float3(_e550.x, _e553, _e550.y);
                                }
                            } else {
                                float _e559 = p_51.y;
                                if ((w_3 > 2.23) && (metal::abs(_e559) < 0.4)) {
                                    float edge_6 = 4.52 - ((w_3 - 1.33) * 0.17);
                                    float hinge_2 = edge_6 - ((1.0 - (0.112 * (w_3 - 1.3))) * 1.97);
                                    float _e580 = p_51.z;
                                    float _e583 = p_51.z;
                                    if ((_e580 > hinge_2) && (_e583 <= (edge_6 + 0.15))) {
                                        float _e593 = g.controls.w;
                                        float droop = metal::smoothstep(0.25, 1.0, _e593) * (1.0 - metal::smoothstep(4.8, 6.6, w_3));
                                        float _e604 = g.flap.x;
                                        float _e608 = g.flap.y;
                                        float _e610 = p_51.x;
                                        float command = (_e610 > 0.0) ? _e608 : _e604;
                                        float _e622 = sat(metal::abs(command) / 0.4363323);
                                        float a_21 = metal::smoothstep(2.23, 2.86, w_3) * metal::clamp(command + ((0.113 * droop) * (1.0 - _e622)), -0.4363323, 0.4363323);
                                        metal::float2 pivot_2 = metal::float2(-0.051 * (w_3 - 4.5), hinge_2);
                                        float _e637 = p_51.x;
                                        metal::float3 _e638 = p_51;
                                        metal::float2 _e641 = rotate(_e638.yz - pivot_2, a_21);
                                        p_51 = metal::float3(_e637, _e641 + pivot_2);
                                        float _e645 = n_16.x;
                                        metal::float3 _e646 = n_16;
                                        metal::float2 _e648 = rotate(_e646.yz, a_21);
                                        n_16 = metal::float3(_e645, _e648);
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    metal::float4x4 _e652 = g.body;
    metal::float3 _e653 = p_51;
    metal::float3 l_3 = (_e652 * metal::float4(_e653, 1.0)).xyz;
    metal::float4x4 _e660 = g.vp;
    metal::float4x4 _e666 = g.body;
    metal::float3 _e667 = n_16;
    metal::float3 _e673 = p_51;
    return Surface {_e660 * metal::float4(l_3, 1.0), l_3, (_e666 * metal::float4(_e667, 0.0)).xyz, v_14.c, ((v_14.part == 15.0) || (v_14.part == 9.0)) ? v_14.p : _e673, (v_14.part == 15.0) ? 0.0 : v_14.part, metal::float2(0.0)};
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
    metal::float3 h_10 = metal::normalize(v_15 + l_1);
    float _e8 = sat(metal::dot(n_17, h_10));
    float nv_1 = metal::max(0.001, metal::dot(n_17, v_15));
    float nl_1 = metal::max(0.001, metal::dot(n_17, l_1));
    float _e16 = sq(rough_1 * rough_1);
    float _e19 = sq(rough_1 + 1.0);
    float k_7 = _e19 * 0.125;
    float _e29 = sq(((_e8 * _e8) * (_e16 - 1.0)) + 1.0);
    float d_13 = _e16 / (PI * _e29);
    float _e36 = sat(metal::dot(v_15, h_10));
    metal::float3 f_11 = f0_ + ((metal::float3(1.0) - f0_) * metal::pow(1.0 - _e36, 5.0));
    return (f_11 * d_13) / metal::float3((4.0 * metal::mix(nv_1, 1.0, k_7)) * metal::mix(nl_1, 1.0, k_7));
}

bool occupied_room(
    metal::float2 cell,
    metal::float2 group
) {
    uint seed_1 = {};
    metal::uint2 id_5 = as_type<metal::uint2>(static_cast<metal::int2>(cell));
    metal::uint2 block_1 = as_type<metal::uint2>(static_cast<metal::int2>(group));
    seed_1 = (((id_5.x * 2654435769u) ^ (id_5.y * 2246822507u)) ^ (block_1.x * 3266489909u)) ^ (block_1.y * 668265263u);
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
    metal::float3 p_52,
    metal::float3 n_18,
    float fp_10,
    bool glass_1,
    bool terminal,
    bool ordinary,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float u_10 = metal::dot(p_52.xz, metal::normalize(metal::float2(n_18.z, -(n_18.x)) + metal::float2(0.0001)));
    metal::float2 uv_24 = metal::float2(u_10, p_52.y) / metal::float2(3.04, 3.48);
    metal::float2 group_2 = metal::floor(uv_24 * metal::float2(0.333, 1.0)) + metal::floor(p_52.xz * 0.012);
    bool _e33 = occupied_room(metal::floor(uv_24), group_2);
    if (ordinary && !(_e33)) {
        return metal::float3(0.0);
    }
    float _e41 = noise(group_2 + metal::float2(1.71), noise_tex, repeat_samp);
    float _e47 = noise(metal::floor(uv_24) + metal::float2(81.0, 41.0), noise_tex, repeat_samp);
    float lit_6 = metal::smoothstep(0.51, 0.76, (0.61 * _e47) + (0.39 * _e41));
    metal::float3 shade_6 = metal::mix(metal::float3(1.0, 0.438, 0.129), metal::float3(0.55, 0.745, 1.0), metal::smoothstep(0.62, 0.86, _e41));
    metal::float2 frames_1 = metal::abs(metal::fract(uv_24) - metal::float2(0.5));
    metal::float2 aperture_1 = terminal ? metal::float2(0.32, 0.246) : (glass_1 ? metal::float2(0.431, 0.362) : metal::float2(0.244, 0.25));
    float aa_4 = metal::clamp(0.16 * fp_10, 0.01, 0.45);
    metal::float2 edge_7 = metal::float2(1.0) - metal::smoothstep(aperture_1 - metal::float2(aa_4), aperture_1 + metal::float2(aa_4), frames_1);
    float mask_4 = metal::mix(edge_7.x * edge_7.y, (4.0 * aperture_1.x) * aperture_1.y, metal::smoothstep(0.82, 3.9, fp_10));
    float power = terminal ? (0.116 + (0.4 * _e47)) : (lit_6 * metal::mix(1.88, 0.63, metal::smoothstep(0.71, 3.4, fp_10)));
    float _e125 = sat(fp_10 * 0.19);
    return ((shade_6 * power) * mask_4) * (1.0 - (0.56 * _e125));
}

metal::float3 night_air_reflection(
    metal::float3 p_53,
    metal::float3 n_19,
    metal::float3 r_6,
    float rough_2,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 light_2 = metal::float3(0.0);
    float t_4 = {};
    metal::float3 _e4 = skyBase(r_6, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 sky_2 = (_e4 * 0.036) * metal::smoothstep(-0.15, 0.18, r_6.y);
    float _e15 = g.optics.x;
    float _e21 = g.origin.w;
    if ((((_e15 < 0.5) || (_e21 > 0.5)) || (p_53.y > 1350.0)) || ((p_53.y > 420.0) && (r_6.y >= 0.0))) {
        return sky_2;
    }
    metal::float3 o_5 = p_53 + (0.08 * n_19);
    CityHit _e41 = city_ray(o_5, r_6, 1100.0, g, nativeScene, surfaceColors, _buffer_sizes);
    if (_e41.d < 1100.0) {
        metal::float3 q_22 = o_5 + (r_6 * _e41.d);
        metal::float3 _e52 = street_lux(q_22, _e41.face, blocks, _buffer_sizes);
        light_2 = _e52 * _e41.color.xyz;
        if ((metal::abs(_e41.face.y) < 0.5) && (_e41.color.w >= 0.0)) {
            bool ordinary_1 = (_e41.color.w == 49.0) || (metal::fract(_e41.color.w) > 0.125);
            float fp_17 = metal::clamp(_e41.d * (0.002 + (0.009 * rough_2)), 0.15, 4.0);
            metal::float3 _e91 = room_light(q_22, _e41.face, fp_17, _e41.color.w >= 32.0, false, ordinary_1, noise_tex, repeat_samp);
            metal::float3 _e92 = light_2;
            light_2 = _e92 + _e91;
        }
    } else {
        if (r_6.y < -0.02) {
            t_4 = -(o_5.y) / r_6.y;
            float _e102 = t_4;
            if (_e102 > 1450.0) {
                return sky_2;
            }
            float _e106 = t_4;
            float _e110 = bed(o_5.xz + (_e106 * r_6.xz), height_tex);
            t_4 = (_e110 - o_5.y) / r_6.y;
            float _e115 = t_4;
            float _e118 = t_4;
            if ((_e115 < 0.0) || (_e118 > 1100.0)) {
                return sky_2;
            }
            float _e122 = t_4;
            metal::float3 _e129 = street_lux(o_5 + (_e122 * r_6), metal::float3(0.0, 1.0, 0.0), blocks, _buffer_sizes);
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
    metal::int3 n_32 = vertex_.type_normal.xyz;
    metal::float3 normal_4 = metal::all(n_32 == metal::int3(0)) ? metal::float3(0.6, -0.8, 0.0) : (static_cast<metal::float3>(n_32) / metal::float3(127.0));
    return MeshIn {vertex_.p, normal_4, metal::float4(vertex_.u, static_cast<metal::float2>(vertex_.vw) / metal::float2(1024.0), vertex_.info), (tag_1 == 127) ? 3.5 : static_cast<float>(tag_1)};
}

TerrainShare no_share(
) {
    return TerrainShare {CragField {metal::float3(0.0), 0.0, 0.0}, false, {}, -1.0, -1.0, -1.0};
}

metal::float3 crag_color(
    CragField f_5,
    float foot
) {
    float fine = 1.0 + ((1.0 - metal::smoothstep(0.7, 6.0, foot)) * f_5.grit);
    return (f_5.tint * fine) * f_5.seam;
}

CragField crag_field(
    metal::float3 p_54,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 t_10 = metal::float2((0.77 * p_54.x) - (0.64 * p_54.z), ((0.81 * p_54.y) + (0.17 * p_54.x)) + (0.072 * p_54.z));
    float _e28 = noise((p_54.xz * 0.011) + metal::float2(p_54.y * 0.004), noise_tex, repeat_samp);
    float warp = _e28 - 0.5;
    metal::float2 q_23 = t_10 + metal::float2(warp * 14.0, 5.0 * warp);
    float _e42 = noise3_(p_54 * metal::float3(0.017, 0.016, 0.013), noise_tex, repeat_samp);
    float _e47 = noise(q_23 * metal::float2(0.053, 0.014), noise_tex, repeat_samp);
    float joint_3 = (0.54 * _e47) + (0.46 * _e42);
    float gully = metal::abs(joint_3 - 0.44);
    float _e67 = noise(metal::float2((q_23.x * 0.021) + (joint_3 * 0.58), (q_23.y * 0.087) + warp), noise_tex, repeat_samp);
    float fold_2 = metal::abs(_e67 - 0.49);
    float _e75 = noise3_((p_54 * 0.098) + metal::float3(warp), noise_tex, repeat_samp);
    float _e81 = noise3_(p_54 * metal::float3(0.67, 0.88, 0.59), noise_tex, repeat_samp);
    float cut_1 = metal::smoothstep(0.014, 0.108, gully);
    float stone_2 = ((0.72 + (0.34 * cut_1)) + (0.63 * (_e75 - 0.5))) + (0.5 * (fold_2 - 0.21));
    float _e109 = noise(metal::float2(0.096 * q_23.x, (0.37 * q_23.y) + (1.18 * _e75)), noise_tex, repeat_samp);
    float grit_2 = (0.59 * (_e109 - 0.5)) + (0.34 * (_e81 - 0.5));
    float _e130 = noise3_(p_54 * 0.0037, noise_tex, repeat_samp);
    float bedrock = (((p_54.y + (0.26 * p_54.x)) - (0.11 * p_54.z)) + (75.0 * _e130)) + (13.0 * _e42);
    float _e146 = noise(metal::float2(0.049 * bedrock, (0.007 * q_23.x) + (_e42 * 0.25)), noise_tex, repeat_samp);
    float _e155 = noise(metal::float2((q_23.x * 0.043) + warp, 0.005 * p_54.y), noise_tex, repeat_samp);
    float splits = metal::abs(_e155 - 0.49);
    metal::float3 patina_1 = metal::mix(metal::float3(0.087, 0.105, 0.126), metal::float3(0.231, 0.204, 0.18), metal::smoothstep(0.14, 0.86, ((0.37 * _e146) + (0.41 * joint_3)) + (0.22 * _e42)));
    float ledge = 1.0 - metal::smoothstep(0.03, 0.12, metal::abs(_e146 - 0.48));
    return CragField {patina_1 * stone_2, (0.72 + (0.33 * metal::smoothstep(0.012, 0.095, splits))) + (0.1 * ledge), grit_2};
}

metal::float4 snowpack(
    metal::float3 p_55,
    metal::float3 n_20,
    float variation,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e7 = noise3_((p_55 * 0.036) + metal::float3(variation), noise_tex, repeat_samp);
    float _e16 = noise((p_55.xz * 0.015) + metal::float2(p_55.y * 0.026), noise_tex, repeat_samp);
    float _e22 = noise3_(p_55 * metal::float3(0.17, 0.09, 0.18), noise_tex, repeat_samp);
    metal::float3 ice = metal::mix(metal::float3(0.407, 0.524, 0.642), metal::float3(0.855, 0.88, 0.91), metal::smoothstep(0.21, 0.77, (_e7 * 0.63) + (_e16 * 0.37)));
    float relief = 1.0 - ((0.34 * (1.0 - metal::smoothstep(0.1, 0.62, n_20.y))) * (0.46 + (0.54 * _e7)));
    float _e63 = snow_coverage(p_55.xz, p_55.y, noise_tex, repeat_samp);
    return metal::float4((ice * relief) * (0.94 + (0.14 * _e22)), _e63);
}

metal::float3 resort_sand(
    metal::float3 base,
    metal::float3 p_56,
    metal::float3 n_21,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if (((((p_56.x < -805.0) || (p_56.x > 429.0)) || (p_56.z < -2410.0)) || (p_56.z > -1210.0)) || (p_56.y > 6.8)) {
        return base;
    }
    float _e25 = noise(p_56.xz * 0.043, noise_tex, repeat_samp);
    float _e29 = noise(p_56.xz * 0.121, noise_tex, repeat_samp);
    float shelf = ((1.0 - metal::smoothstep(3.0, 5.85, (p_56.y + (1.33 * (_e25 - 0.5))) + (0.64 * (_e29 - 0.5)))) * metal::smoothstep(0.924, 0.991, n_21.y)) * metal::smoothstep(-0.42, 0.36, p_56.y);
    metal::float3 sand_1 = (metal::float3(0.74, 0.56, 0.33) * ((0.77 + (0.23 * _e25)) + (0.18 * _e29))) * (0.52 + (0.48 * metal::smoothstep(0.26, 1.95, p_56.y)));
    return metal::mix(base, sand_1, shelf);
}

float relief_umbra(
    float baked,
    metal::float3 p_57,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    if (baked >= 1.0) {
        return baked;
    }
    float _e4 = horizon_shadow(p_57, g, ridge_mask);
    return metal::max(baked, _e4);
}

metal::float3 ridge_shared(
    metal::float3 p_58,
    metal::float3 n_22,
    TerrainShare share,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 cliff = metal::float3(0.0);
    CragField field_1 = {};
    metal::float3 stone = {};
    float _e14 = noise((p_58.xz + metal::float2(p_58.y * 0.16, p_58.y * 0.1)) * 0.015, noise_tex, repeat_samp);
    float _e18 = noise(p_58.xz * 0.0024, noise_tex, repeat_samp);
    float rock_2 = metal::smoothstep(0.166, 0.51, (1.0 - n_22.y) + (0.163 * _e14));
    metal::float3 grass = metal::mix(metal::float3(0.082, 0.123, 0.051), metal::float3(0.011, 0.056, 0.033), metal::smoothstep(0.39, 0.66, (0.4 * _e14) + (0.6 * _e18)));
    metal::float4 _e47 = g.origin;
    metal::float4 _e52 = g.eye;
    float scale_1 = metal::length((p_58 - _e47.xyz) - _e52.xyz) * 0.0013;
    float _e66 = noise((p_58.xz * 0.049) + metal::float2(_e18, 0.08 * p_58.y), noise_tex, repeat_samp);
    float trees = metal::mix(0.87 + (0.29 * _e18), 0.49 + (0.92 * _e66), metal::smoothstep(0.09, 0.38, _e14) * (1.0 - metal::smoothstep(700.0, 1120.0, p_58.y)));
    if (rock_2 > 0.0) {
        field_1 = share.crag;
        if (!(share.cragged)) {
            CragField _e95 = crag_field(p_58, noise_tex, repeat_samp);
            field_1 = _e95;
        }
        CragField _e96 = field_1;
        metal::float3 _e97 = crag_color(_e96, scale_1);
        cliff = _e97 * ((0.65 + (0.48 * _e14)) + (0.31 * _e18));
    }
    metal::float3 _e107 = cliff;
    metal::float3 ridge_3 = metal::mix(grass * trees, _e107, rock_2);
    stone = ridge_3;
    if (p_58.y > SNOW_START) {
        metal::float4 _e113 = snowpack(p_58, n_22, _e14, noise_tex, repeat_samp);
        stone = metal::mix(ridge_3, _e113.xyz, _e113.w);
    }
    metal::float3 _e121 = stone;
    metal::float3 _e130 = resort_sand(metal::mix(metal::float3(0.5, 0.376, 0.198), _e121, metal::smoothstep(0.55, 5.8, p_58.y + (2.0 * _e18))), p_58, n_22, noise_tex, repeat_samp);
    return _e130;
}

metal::float3 ridge_color(
    metal::float3 p_59,
    metal::float3 n_23,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    TerrainShare _e2 = no_share();
    metal::float3 _e3 = ridge_shared(p_59, n_23, _e2, g, noise_tex, repeat_samp);
    return _e3;
}

metal::float3 rock_face(
    metal::float3 p_60,
    metal::float3 n_24,
    float fp_11,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float alpine = metal::smoothstep(540.0, 1600.0, p_60.y) * metal::smoothstep(0.018, 0.31, 1.0 - n_24.y);
    if ((alpine < 0.01) || (fp_11 > 15.0)) {
        return n_24;
    }
    metal::float3 joint_4 = metal::float3(0.684, 0.323, -0.655);
    metal::float3 fault = metal::float3(-0.269, 0.522, -0.796);
    metal::float2 v_32 = metal::float2(metal::dot(joint_4, p_60), metal::dot(fault, p_60));
    float _e32 = noise3_(p_60 * 0.009, noise_tex, repeat_samp);
    float bend_2 = _e32 - 0.5;
    float _e43 = noise((v_32 * metal::float2(0.048, 0.019)) + metal::float2(bend_2 * 1.8), noise_tex, repeat_samp);
    metal::float2 _e45 = rotate(v_32, 0.81);
    float _e54 = noise((_e45 * metal::float2(0.021, 0.064)) - metal::float2(bend_2 * 1.4), noise_tex, repeat_samp);
    metal::float2 edge_8 = metal::float2(_e43, _e54) - metal::float2(0.5);
    metal::float3 chisel = (joint_4 * edge_8.x) + (fault * edge_8.y);
    return metal::normalize(n_24 + ((chisel - (n_24 * metal::dot(n_24, chisel))) * ((0.33 * alpine) * (1.0 - metal::smoothstep(2.0, 15.0, fp_11)))));
}

metal::float3 night_rock(
    metal::float3 p_61,
    metal::float3 n_25,
    metal::float3 eye_4,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 _e3 = ridge_color(p_61, n_25, g, noise_tex, repeat_samp);
    float _e6 = snow_coverage(p_61.xz, p_61.y, noise_tex, repeat_samp);
    metal::float3 base_4 = (_e3 * metal::float3(0.011, 0.021, 0.043)) * (0.7 + (0.3 * n_25.y));
    if (_e6 <= 0.0) {
        return base_4;
    }
    float _e22 = sat(metal::dot(n_25, MOON));
    float _e23 = moon_strength(g);
    float amount_1 = (_e22 * _e23) * _e6;
    float _e28 = noise3_(p_61 * 0.021, noise_tex, repeat_samp);
    float _e33 = sat(metal::dot(metal::reflect(-(eye_4), n_25), MOON));
    float ice_1 = metal::pow(_e33, 49.0) * metal::smoothstep(0.29, 0.77, _e28);
    metal::float3 ambient_1 = (_e3 * metal::float3(0.012, 0.028, 0.064)) * (0.7 + (0.3 * n_25.y));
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
    metal::float2 p_62,
    float fp_12,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 slab = metal::abs(metal::fract(p_62 * 0.25) - metal::float2(0.5));
    float joint_5 = 1.0 - metal::smoothstep(0.003, 0.014 + (fp_12 * 0.095), metal::min(slab.x, slab.y));
    float _e22 = noise(p_62 * 1.32, noise_tex, repeat_samp);
    return (0.728 + (0.15 * _e22)) - ((0.17 * joint_5) * (1.0 - metal::smoothstep(0.4, 2.0, fp_12)));
}

metal::float3 city_floor(
    metal::float3 base_1,
    metal::float3 p_63,
    float fp_13,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    if (((((p_63.x < 512.0) || (p_63.x > 4550.0)) || (p_63.z < -5600.0)) || (p_63.z > -510.0)) || (p_63.y < 1.0)) {
        return base_1;
    }
    metal::float2 grid = (p_63.xz + metal::float2(2048.0, 7168.0)) / metal::float2(64.0);
    metal::uint2 cell_6 = static_cast<metal::uint2>(grid);
    metal::uint2 sub = static_cast<metal::uint2>(metal::fract(grid) * 6.0);
    uint bit_1 = sub.x + (6u * sub.y);
    float _e44 = g.canopy_origin.x;
    metal::float4 _e55 = blocks[((static_cast<uint>(_e44) - 16384u) + cell_6.x) + (128u * cell_6.y)];
    metal::float2 flags = _e55.zw;
    if ((static_cast<uint>((bit_1 >= 18u) ? flags.y : flags.x) & (1u << (bit_1 % 18u))) == 0u) {
        return base_1;
    }
    float _e75 = slab_finish(p_63.xz, fp_13, noise_tex, repeat_samp);
    return metal::float3(0.29, 0.28, 0.26) * _e75;
}

float city_shade(
    metal::float3 p_64,
    metal::float3 local_3,
    float dist_12,
    constant Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> district_depth,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    bool _e3 = no_direct_sun(g);
    if (_e3) {
        return 1.0;
    }
    float _e8 = g.optics.x;
    if (_e8 < 0.5) {
        float _e11 = district_shadow(local_3, g, shadow_sampler, district_depth);
        return _e11;
    }
    float _e15 = g.origin.w;
    if (_e15 > 0.5) {
        return 1.0;
    }
    float _e19 = town_sun(p_64, dist_12, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
    return _e19;
}

float digit(
    metal::float2 q_7,
    uint n_26
) {
    if (metal::any(metal::abs(q_7) > metal::float2(0.47, 0.74))) {
        return 0.0;
    }
    uint flags_1 = type_20 {63u, 6u, 91u, 79u, 102u, 109u, 125u, 7u, 127u, 111u}.inner[metal::min(n_26, 9u)];
    metal::float2 u_11 = metal::abs(q_7);
    uint horizontal_1 = (u_11.y < 0.28) ? 64u : ((q_7.y > 0.0) ? 1u : 8u);
    uint vertical = (q_7.x > 0.0) ? ((q_7.y > 0.0) ? 2u : 4u) : ((q_7.y > 0.0) ? 32u : 16u);
    float h_11 = metal::length(metal::float2(metal::max(0.0, u_11.x - 0.21), metal::min(u_11.y, metal::abs(u_11.y - 0.565))));
    float v_33 = metal::length(metal::float2(metal::abs(u_11.x - 0.314), metal::max(0.0, metal::abs(u_11.y - 0.28) - 0.166)));
    return 1.0 - metal::smoothstep(0.056, 0.101, metal::min(((horizontal_1 & flags_1) != 0u) ? h_11 : 1.0, ((vertical & flags_1) != 0u) ? v_33 : 1.0));
}

metal::float3 runway(
    metal::float3 c_20,
    metal::float2 q_8,
    float grit_1,
    float dist_13,
    float fp_14,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 asphalt = {};
    metal::float3 color_5 = {};
    float ident = 0.0;
    metal::float4 cs = g.parallel_field;
    metal::float4 field_3 = g.pavement.inner[0];
    metal::float4 taxi = g.pavement.inner[1];
    metal::float4 crossway = g.pavement.inner[2];
    metal::float2 p_77 = metal::float2(metal::min(metal::abs(q_8.x), metal::abs(q_8.x + cs.x)), metal::abs(q_8.y));
    if ((p_77.x > 550.0) || (p_77.y > 2180.0)) {
        return c_20;
    }
    bool inner_1 = metal::abs(q_8.x + (0.5 * cs.x)) < (0.5 * cs.x);
    float dz_2 = metal::min(metal::min(metal::min(metal::abs(p_77.y - crossway.x), metal::abs(p_77.y - crossway.y)), p_77.y), metal::min(metal::abs(p_77.y - cs.y), metal::abs(p_77.y - cs.z)));
    float dx_2 = metal::abs(p_77.x - taxi.x);
    bool link = ((inner_1 || (metal::abs(p_77.y - crossway.x) < cs.w)) || (metal::abs(p_77.y - crossway.y) < cs.w)) || ((q_8.x < -(cs.x)) && (metal::abs(p_77.y - cs.z) < cs.w));
    float side_8 = metal::min(dx_2, metal::max((p_77.x - field_3.z) + taxi.y, 0.0));
    float fillet = metal::length(metal::max(metal::float2(0.0), cs.ww - metal::float2(side_8, dz_2)));
    float diagonal = metal::abs((p_77.y - 920.0) - (1.75 * (p_77.x - field_3.z))) * 0.49614;
    bool endCap = metal::length(metal::max(metal::float2(0.0), metal::float2(p_77.x - taxi.x, p_77.y - cs.y))) < taxi.y;
    bool taxiway = ((p_77.x <= (cs.x * 0.5)) && (p_77.y <= (cs.y + taxi.y))) && ((((dx_2 < taxi.y) && endCap) || (((p_77.x <= taxi.x) || link) && (fillet > (cs.w - taxi.y)))) || ((p_77.x < taxi.x) && (diagonal < taxi.y)));
    if (!(taxiway) && ((p_77.x >= field_3.z) || (p_77.y >= field_3.w))) {
        if (((p_77.y < cs.y) && (p_77.x > field_3.z)) && (p_77.x < taxi.x)) {
            float _e204 = noise(q_8 * 0.028, noise_tex, repeat_samp);
            return metal::float3(0.089, 0.108, 0.046) * (((0.8 + (0.042 * metal::sin(q_8.x * 0.32))) + (0.16 * _e204)) + (0.1 * grit_1));
        }
        float u_12 = q_8.x + 150.0;
        float rim_2 = (u_12 > 0.0) ? (573.0 - metal::clamp((p_77.y - 1335.0) * 1.2, 0.0, 208.0)) : (572.0 - metal::clamp((p_77.y - 1220.0) * 0.82, 0.0, 185.0));
        float bank_2 = metal::min(metal::min(rim_2 - metal::abs(u_12), 1792.0 - p_77.y), ((2050.0 - metal::abs(u_12)) - p_77.y) * 0.7071);
        metal::float2 cell_7 = metal::float2(7.0, 9.0);
        metal::float2 uv_25 = q_8 / cell_7;
        metal::float2 seam_3 = metal::abs(metal::fract(uv_25 + metal::float2(0.5)) - metal::float2(0.5)) * cell_7;
        float _e269 = curb_line(metal::min(seam_3.x, seam_3.y), 0.044, fp_14);
        float _e271 = noise(metal::floor(uv_25), noise_tex, repeat_samp);
        float _e281 = noise(q_8 * 0.037, noise_tex, repeat_samp);
        float weather = ((0.775 + (0.14 * _e271)) + (0.19 * grit_1)) + (0.095 * _e281);
        metal::float3 slab_1 = metal::float3(0.341, 0.328, 0.302) * (weather - (0.19 * _e269));
        metal::float3 asphalt_1 = metal::float3(0.104, 0.117, 0.127) * weather;
        float _e307 = noise(metal::floor(q_8 * metal::float2(0.37, 0.46)), noise_tex, repeat_samp);
        metal::float3 edge_9 = metal::float3(0.159, 0.154, 0.142) * ((0.56 + (0.58 * _e307)) + (0.21 * grit_1));
        if (bank_2 < 2.0) {
            float _e319 = curb_line(bank_2, 0.86, fp_14);
            return metal::mix(edge_9, slab_1, _e319);
        }
        float service = metal::abs(bank_2 - 18.0);
        float parallelRoad = metal::abs(metal::abs(u_12) - 337.0);
        float lane_1 = metal::min(service, (p_77.y < 1460.0) ? parallelRoad : 1000.0);
        float grid_1 = metal::abs(metal::fract(((q_8.y + 29.0) / 145.0) + 0.5) - 0.5) * 145.0;
        float linkRoad = ((metal::abs(u_12) > 337.0) && (p_77.y < 1450.0)) ? grid_1 : 100.0;
        float road = metal::min(lane_1, linkRoad);
        float _e360 = curb_line(road - 5.45, 0.22, fp_14);
        float _e362 = curb_line(road, 0.23, fp_14);
        float dash = _e362 * ((metal::fract((q_8.x + q_8.y) / 10.0) < 0.54) ? 1.0 : 0.0);
        metal::float3 servicePaint = metal::mix(asphalt_1, metal::float3(0.78, 0.756, 0.655), metal::max(_e360, dash));
        float _e382 = curb_line(dz_2, 0.36, fp_14);
        float gate = _e382 * ((link && (p_77.x < 193.0)) ? 1.0 : 0.0);
        metal::float3 pad_3 = metal::mix(slab_1, metal::float3(0.88, 0.49, 0.06), gate);
        metal::float3 strip = metal::mix(pad_3, slab_1 * 0.64, metal::smoothstep(310.0, 319.0, metal::abs(u_12)));
        float endZone = ((p_77.y > 1620.0) && (p_77.x < 47.0)) ? 1.0 : 0.0;
        float _e427 = curb_line(metal::abs(metal::fract((p_77.y - (0.52 * p_77.x)) / 29.0) - 0.5) * 29.0, 0.75, fp_14);
        metal::float3 blast = metal::mix(asphalt_1, metal::float3(0.87, 0.55, 0.07), _e427);
        return metal::mix(servicePaint, metal::mix(strip, blast, endZone), metal::smoothstep(6.0, 6.9, road));
    }
    float near_3 = 1.0 - metal::smoothstep(0.18, 1.35, fp_14);
    metal::float2 slabs = metal::float2(q_8.x / 5.4, (q_8.y + 7.0) / 9.0);
    metal::float2 stitch = metal::abs(metal::fract(slabs + metal::float2(0.5)) - metal::float2(0.5)) * metal::float2(5.4, 9.0);
    float aa_5 = metal::max(0.012, fp_14 * 0.48);
    float gap_5 = 1.0 - metal::smoothstep(0.015, 0.027 + aa_5, metal::min(stitch.x, stitch.y));
    float _e482 = noise(metal::floor(slabs) + metal::float2(42.0, 136.0), noise_tex, repeat_samp);
    float _e485 = noise(q_8 * 21.0, noise_tex, repeat_samp);
    float grain_3 = metal::mix(0.5, _e485, 1.0 - metal::smoothstep(0.024, 0.092, fp_14));
    float _e499 = noise(q_8 * 0.177, noise_tex, repeat_samp);
    float aggregate = (0.926 + (0.085 * _e482)) + (0.036 * _e499);
    asphalt = (metal::float3(0.154, 0.16, 0.166) * aggregate) * (1.0 - ((gap_5 * 0.317) * near_3));
    metal::float3 _e522 = asphalt;
    asphalt = _e522 * ((0.76 + (0.29 * grit_1)) + (0.19 * grain_3));
    float _e529 = noise(q_8 * 0.455, noise_tex, repeat_samp);
    float _e535 = noise(metal::float2((q_8.x * 0.54) + _e529, q_8.y * 0.014), noise_tex, repeat_samp);
    metal::float3 _e544 = asphalt;
    asphalt = _e544 * (1.0 - ((0.17 * near_3) * metal::smoothstep(0.696, 0.82, _e535)));
    color_5 = c_20;
    if ((p_77.x < field_3.z) && (p_77.y < field_3.w)) {
        metal::float3 _e554 = asphalt;
        color_5 = _e554;
        if ((p_77.x > 41.0) || (p_77.y > 1580.0)) {
            metal::float3 _e563 = color_5;
            color_5 = _e563 * 1.28;
        }
        bool lane_2 = (metal::fract((q_8.y + 5.0) / 47.0) < 0.57) && (p_77.y < 1474.0);
        bool bars_1 = (((p_77.y > 1550.0) && (p_77.y < 1599.0)) && (p_77.x < 37.0)) && (metal::fract(p_77.x * 0.19) > 0.29);
        bool mark = ((p_77.y > 1230.0) && (p_77.y < 1283.0)) && (metal::abs(p_77.x - 18.0) < 4.0);
        bool shortmark = (metal::abs(p_77.x - 22.0) < 4.0) && (metal::abs(p_77.y - 1410.0) < 9.0);
        float _e625 = sq(p_77.x - 3.7);
        float wheels = metal::exp(-0.17 * _e625) * (1.0 - metal::smoothstep(0.0, 600.0, metal::abs(p_77.y - 970.0)));
        float _e644 = noise(q_8 * 0.02, noise_tex, repeat_samp);
        float track = metal::abs((p_77.x - 3.61) + (_e644 * 0.59));
        float rubber = 1.0 - metal::smoothstep(0.18, 0.5 + aa_5, track);
        float line = 1.0 - metal::smoothstep(0.018, 0.034 + aa_5, metal::abs(track - 0.43));
        float _e671 = noise(metal::float2(p_77.x * 14.0, q_8.y * 0.15), noise_tex, repeat_samp);
        metal::float3 _e689 = color_5;
        color_5 = _e689 * ((1.0 - (0.3 * wheels)) - ((((0.095 + (0.22 * wheels)) * (rubber + (0.74 * line))) * (0.42 + _e671)) * near_3));
        float centerlight = metal::length(metal::float2(p_77.x - 0.98, metal::abs(metal::fract(q_8.y / 15.0) - 0.5) * 15.0));
        metal::float3 _e705 = color_5;
        color_5 = metal::mix(_e705, metal::float3(0.88, 0.805, 0.533), near_3 * (1.0 - metal::smoothstep(0.062, 0.13 + aa_5, centerlight)));
        float lead = metal::abs(metal::length(metal::float2(47.0 - p_77.x, 47.0 - dz_2)) - 47.0);
        float fastLead = metal::abs((p_77.y - 920.0) - (1.75 * (p_77.x - field_3.z))) * 0.49614;
        if (p_77.x > 2.0) {
            metal::float3 _e743 = color_5;
            float _e749 = curb_line(fastLead, 0.28, fp_14);
            color_5 = metal::mix(_e743, metal::float3(0.91, 0.56, 0.063), _e749);
        }
        if (((dz_2 < 47.0) && (p_77.x > 1.0)) && (p_77.y < cs.y)) {
            metal::float3 _e761 = color_5;
            float _e767 = curb_line(lead, 0.28, fp_14);
            color_5 = metal::mix(_e761, metal::float3(0.91, 0.56, 0.063), _e767);
        }
        bool threshold = (metal::abs(p_77.y - 1601.0) < 1.55) && (p_77.x < 38.0);
        float rx = ((q_8.x > (-0.5 * cs.x)) ? q_8.x : (q_8.x + cs.x)) * metal::sign(q_8.y);
        bool left = (q_8.x > (-0.5 * cs.x)) != (q_8.y > 0.0);
        float dy_1 = 1510.0 - p_77.y;
        if ((metal::abs(dy_1) < 32.0) && (p_77.x < 22.0)) {
            uint tens = (q_8.y > 0.0) ? 3u : 1u;
            uint ones = (q_8.y > 0.0) ? 6u : 8u;
            float _e832 = digit(metal::float2((rx + 8.0) / 18.0, dy_1 / 22.0), tens);
            float _e840 = digit(metal::float2((rx - 8.0) / 18.0, dy_1 / 22.0), ones);
            ident = metal::max(_e832, _e840);
            metal::float2 letter = metal::float2(rx, dy_1 - 23.0);
            bool l_4 = ((metal::abs(letter.x + 4.0) < 1.4) && (metal::abs(letter.y) < 7.0)) || ((metal::abs(letter.y + 6.0) < 1.35) && (metal::abs(letter.x) < 5.0));
            bool r_11 = ((((metal::abs(letter.x + 4.0) < 1.4) && (metal::abs(letter.y) < 7.0)) || ((metal::abs(letter.x) < 5.0) && ((metal::abs(letter.y) < 1.1) || (metal::abs(letter.y - 6.0) < 1.1)))) || (((metal::abs(letter.x - 4.0) < 1.35) && (letter.y > 0.0)) && (letter.y < 6.0))) || (((letter.y < 0.0) && (letter.y > -7.0)) && (metal::abs(letter.x + (0.7 * letter.y)) < 1.6));
            if (left ? l_4 : r_11) {
                ident = 1.0;
            }
        }
        float bars_aa = ((((fp_14 > 3.2) && (p_77.y > 1550.0)) && (p_77.y < 1599.0)) && (p_77.x < 37.0)) ? 0.67 : (bars_1 ? 1.0 : 0.0);
        float _e953 = curb_line(p_77.x - 38.0, 0.71, fp_14);
        float _e957 = curb_line(p_77.x, 0.84, fp_14);
        float edge_10 = metal::max(_e953, lane_2 ? _e957 : 0.0);
        metal::float3 _e960 = color_5;
        float _e965 = ident;
        color_5 = metal::mix(_e960, metal::float3(0.94, 0.912, 0.842), 0.94 * metal::max(metal::max(edge_10, _e965), metal::max(bars_aa, ((threshold || mark) || shortmark) ? 1.0 : 0.0)));
    } else {
        color_5 = (metal::float3(0.345, 0.323, 0.289) * aggregate) * (((0.79 + (0.26 * grit_1)) + (0.14 * grain_3)) - ((0.21 * gap_5) * near_3));
        float curve = ((((dx_2 <= cs.w) && (dz_2 <= cs.w)) && ((p_77.x < taxi.x) || link)) && (p_77.y < cs.y)) ? metal::abs(metal::length(cs.ww - metal::float2(dx_2, dz_2)) - cs.w) : 100.0;
        float through = ((p_77.x <= taxi.x) || link) ? dz_2 : 100.0;
        float fast = (p_77.x <= taxi.x) ? diagonal : 100.0;
        float center_6 = metal::min(metal::min(through, fast), metal::min(curve, dx_2));
        bool stop_1 = ((metal::abs(p_77.x - 73.0) < 2.2) && (dz_2 < 14.0)) && (metal::fract(p_77.x * 0.61) > 0.51);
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
    metal::float3 local_4,
    constant Globals& g
) {
    float tire = 0.0;
    uint i_16 = 0u;
    float _e4 = g.canopy_origin.z;
    float _e10 = g.flap.w;
    float _e17 = g.controls.w;
    float _e24 = g.power.w;
    if ((((((_e4 > 0.5) || (_e10 > 0.5)) || (_e17 < 0.9)) || (_e24 >= 9.0)) || (local_4.y >= 0.0)) || (metal::dot(local_4, local_4) > 196.0)) {
        return 1.0;
    }
    metal::float4 _e40 = g.body[0];
    metal::float4 _e45 = g.body[1];
    metal::float4 _e50 = g.body[2];
    metal::float3 body_1 = metal::transpose(metal::float3x3(_e40.xyz, _e45.xyz, _e50.xyz)) * local_4;
    metal::float2 d_14 = body_1.xz / metal::float2(2.65, 7.5);
    float _e61 = sat(metal::dot(d_14, d_14));
    float _e64 = sq(1.0 - _e61);
    float belly = (0.24 * _e64) * (1.0 - metal::smoothstep(1.8, 5.8, -(body_1.y)));
    bool loop_init_10 = true;
    while(true) {
        if (!loop_init_10) {
            uint _e143 = i_16;
            i_16 = _e143 + 1u;
        }
        loop_init_10 = false;
        uint _e79 = i_16;
        if (_e79 < 3u) {
        } else {
            break;
        }
        {
            uint _e82 = i_16;
            bool nose_2 = _e82 == 0u;
            uint _e85 = i_16;
            metal::float4 _e86 = wheel_hub(_e85, g);
            uint _e90 = i_16;
            float _e92 = g.gear[_e90];
            metal::float3 hub = _e86.xyz + metal::float3(0.0, _e92 - (nose_2 ? 0.1 : 0.0), 0.0);
            metal::float4x4 _e103 = g.body;
            metal::float3 dz_3 = local_4 - (_e103 * metal::float4(hub, 0.0)).xyz;
            float gap_6 = -(dz_3.y) - _e86.w;
            metal::float2 offset_5 = body_1.xz - hub.xz;
            float falloff_2 = (1.0 - metal::smoothstep(0.015, 0.46, gap_6)) * (1.0 - metal::smoothstep(-0.12, 0.0, dz_3.y));
            metal::float2 q_24 = offset_5 / metal::float2(0.56, 0.76);
            float _e132 = tire;
            float _e134 = sat(metal::dot(q_24, q_24));
            float _e137 = sq(1.0 - _e134);
            tire = metal::max(_e132, (0.68 * _e137) * falloff_2);
        }
        LOOP_IS_BOUNDED
    }
    float _e150 = g.controls.w;
    float _e154 = tire;
    return 1.0 - (metal::smoothstep(0.9, 0.995, _e150) * (belly + ((1.0 - belly) * _e154)));
}

metal::float3 field_light(
    metal::float2 q_9,
    float fp_15,
    constant Globals& g
) {
    metal::float3 c_21 = {};
    float z_2 = metal::abs(q_9.y);
    float _e10 = g.parallel_field.x;
    float x_5 = metal::min(metal::abs(q_9.x), metal::abs(q_9.x + _e10));
    float pitch_4 = metal::abs(metal::fract((q_9.y / 30.0) + 0.5) - 0.5) * 30.0;
    float r_12 = metal::clamp(fp_15 * 0.52, 0.6, 4.1);
    float _e34 = g.pavement.inner[0].z;
    float _e42 = g.pavement.inner[1].x;
    float _e48 = g.pavement.inner[1].y;
    metal::float3 d_15 = metal::float3(x_5, (x_5 - _e34) + 2.0, ((x_5 - _e42) + _e48) - 0.5);
    metal::float3 dots = metal::exp2(-(((d_15 * d_15) + metal::float3(pitch_4 * pitch_4))) / metal::float3(r_12 * r_12)) * metal::min(1.24, 0.84 / r_12);
    float _e70 = sq((z_2 - 1601.0) / r_12);
    float end_3 = metal::exp2(-(_e70)) * ((x_5 < 46.0) ? 0.64 : 0.0);
    float runway_1 = (dots.x * 0.56) + dots.y;
    c_21 = metal::mix(metal::float3(0.87, 0.91, 1.0), metal::float3(1.0, 0.44, 0.085), metal::smoothstep(1100.0, 1510.0, z_2)) * runway_1;
    metal::float3 _e110 = c_21;
    c_21 = _e110 + ((metal::float3(0.022, 0.235, 1.0) * dots.z) + (metal::float3(0.047, 1.0, 0.55) * end_3));
    float apron_2 = metal::smoothstep(162.0, 238.0, x_5) * (1.0 - metal::smoothstep(380.0, 540.0, x_5));
    metal::float3 _e121 = c_21;
    return (_e121 + (metal::float3(0.007, 0.004, 0.0018) * apron_2)) * (1.0 - metal::smoothstep(1620.0, 1650.0, z_2));
}

metal::float2 gradient(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_34 = u_1 * 256.0;
    float _e7 = noise(v_34 + metal::float2(0.43, 0.0), noise_tex, repeat_samp);
    float _e12 = noise(v_34 - metal::float2(0.43, 0.0), noise_tex, repeat_samp);
    float x_6 = _e7 - _e12;
    float _e18 = noise(v_34 + metal::float2(0.0, 0.43), noise_tex, repeat_samp);
    float _e23 = noise(v_34 - metal::float2(0.0, 0.43), noise_tex, repeat_samp);
    float y_9 = _e18 - _e23;
    return metal::float2(x_6, y_9);
}

metal::float3 night_scene(
    Surface s_20,
    metal::float3 p_65,
    metal::float3 n_27,
    float fp_16,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_22 = {};
    metal::float3 lit_1 = {};
    metal::float3 sky = {};
    float k_8 = metal::rint(s_20.paint.w);
    float _e8 = sat(n_27.y);
    metal::float4 _e13 = g.pavement.inner[0];
    metal::float2 q_25 = p_65.xz - _e13.xy;
    bool airport = (metal::abs(q_25.x + 150.0) < 584.0) && (metal::abs(q_25.y) < 1792.0);
    metal::float3 ambient_2 = metal::float3(0.022, 0.046, 0.104) * (0.54 + (0.46 * _e8));
    float _e37 = city_halo(p_65.xz);
    metal::float3 warm_2 = metal::float3(0.137, 0.057, 0.014) * _e37;
    c_22 = s_20.paint.xyz;
    if (s_20.part < 0.5) {
        if (p_65.y > SNOW_START) {
            metal::float4 _e54 = g.eye;
            metal::float3 _e59 = night_rock(p_65, n_27, metal::normalize(_e54.xyz - s_20.p), g, noise_tex, repeat_samp);
            return _e59;
        }
        metal::float3 _e60 = ridge_color(p_65, n_27, g, noise_tex, repeat_samp);
        if (airport && (p_65.y > 20.0)) {
            metal::float3 _e67 = runway(_e60, q_25, 0.5, 0.0, fp_16, g, noise_tex, repeat_samp);
            float _e72 = gear_contact(s_20.p, g);
            metal::float3 _e74 = field_light(q_25, fp_16, g);
            return (((_e67 * ambient_2) * 0.6) * _e72) + _e74;
        }
        metal::float3 _e76 = city_floor(_e60, p_65, fp_16, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
        return _e76 * (ambient_2 + (warm_2 * 0.25));
    }
    if ((s_20.part == 3.5) && (k_8 == 51.0)) {
        float _e97 = g.eye.w;
        float _e102 = noise((p_65.xz * 0.53) + metal::float2(_e97 * 0.28), noise_tex, repeat_samp);
        return metal::float3(0.004, 0.103, 0.139) * (0.88 + (0.44 * _e102));
    }
    if ((s_20.part == 3.5) && (k_8 == 52.0)) {
        float _e125 = g.eye.w;
        float _e130 = noise((p_65.xz + metal::float2(p_65.y)) - metal::float2(_e125 * 3.0), noise_tex, repeat_samp);
        return metal::float3(0.132, 0.44, 0.53) * (0.75 + (0.58 * _e130));
    }
    if ((s_20.part == 4.0) && (k_8 == 2.0)) {
        float _e148 = g.pavement.inner[0].w;
        float end_4 = metal::abs(q_25.y) - _e148;
        float _e153 = g.eye.w;
        float chase = metal::fract((_e153 * 1.7) + (end_4 / 420.0));
        float flash_1 = (end_4 > 450.0) ? (1.0 - metal::smoothstep(0.045, 0.16, metal::abs(chase - 0.5))) : 0.0;
        metal::float4 _e176 = g.eye;
        float incoming = metal::smoothstep(0.0, 0.4, metal::normalize(_e176.xyz - s_20.p).z * metal::sign(q_25.y));
        metal::float3 _e186 = c_22;
        return _e186 * (0.038 + (incoming * (0.96 + (3.5 * flash_1))));
    }
    if (((s_20.part == 4.0) || ((s_20.part == 3.5) && (k_8 == 47.0))) || ((s_20.part >= 90.0) && (k_8 == 4.0))) {
        metal::float3 _e215 = c_22;
        return (airport ? 1.12 : 4.6) * _e215;
    }
    if ((s_20.part == 7.0) || ((s_20.part == 3.5) && (k_8 == 31.0))) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_10 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift(g);
        metal::float2 _e242 = gradient((p_65.xz + (_e235 * 0.06)) / metal::float2(470.0), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048;
        metal::float3 normal_5 = metal::normalize(((n_27.y >= 0.0) ? n_27 : -(n_27)) + metal::float3(ripple_1.x, 0.0, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_10), normal_5);
        float _e259 = sat(metal::dot(eye_10, normal_5));
        metal::float3 _e260 = moon_water(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5) || (_e277 > 0.5)) || (range_1 >= 2200.0)) || (ray_11.y <= 0.0)) {
            return _e260;
        }
        float strength = (0.14 + (0.68 * metal::pow(1.0 - _e259, 3.0))) * (1.0 - metal::smoothstep(1200.0, 2200.0, range_1));
        CityHit _e308 = city_ray(p_65 + metal::float3(0.0, 0.05, 0.0), ray_11, 850.0, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0) {
            metal::float3 _e312 = street_lux(p_65, normal_5, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23);
        }
        metal::float3 q_26 = p_65 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light(q_26, _e308.face, metal::max(fp_16, _e308.d * 0.002), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux(q_26, _e308.face, blocks, _buffer_sizes);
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
            metal::float3 _e430 = district_road(k_8, _e429, p_65, fp_16, noise_tex, repeat_samp);
            metal::float3 _e434 = street_lux(p_65, n_27, blocks, _buffer_sizes);
            float _e448 = c_22.z;
            return (((_e430 * ambient_2) * 0.3) + (_e434 * 0.63)) + ((metal::float3(0.94, 0.387, 0.104) * (0.003 + (0.046 * pool_1))) * (0.68 + (metal::min(_e448, 18.0) * 0.021)));
        }
        if (airport && ((k_8 == 48.0) || (k_8 == 46.0))) {
            float _e466 = noise(p_65.xz * 0.058, noise_tex, repeat_samp);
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
            float edge_11 = metal::abs(p_65.x - 1917.0);
            float _e505 = sq(edge_11 - 24.0);
            float aisle = metal::exp2(-0.004 * _e505) * (1.0 - metal::smoothstep(-2040.0, -2010.0, p_65.z));
            metal::float3 _e516 = c_22;
            return _e516 * ((metal::float3(0.021, 0.037, 0.071) * (0.5 + (0.7 * _e8))) + (metal::float3(0.14, 0.078, 0.032) * aisle));
        }
        if ((k_8 == 62.0) || (k_8 == 65.0)) {
            metal::float2 q0_ = p_65.xz - metal::float2(1625.0, -3720.0);
            float row_1 = metal::clamp(metal::rint(((q0_.y * 29.0) - (4.4 * q0_.x)) / 1364.8), 0.0, 3.0);
            float col_2 = metal::clamp(metal::rint((q0_.x + (7.0 * row_1)) / 29.0), 0.0, 1.0);
            metal::float2 local_6 = q0_ - metal::float2((29.0 * col_2) - (7.0 * row_1), (46.0 * row_1) + (4.4 * col_2));
            metal::float2 d_16 = metal::abs(metal::float2(metal::dot(local_6, metal::float2(0.988, 0.1544)), metal::dot(local_6, metal::float2(-0.1544, 0.988))));
            float _e591 = sq(d_16.x - 6.0);
            float _e597 = sq(d_16.y - 9.0);
            float spill = metal::exp2((-0.008 * _e591) - (0.007 * _e597));
            float edge_12 = 1.0 - metal::smoothstep(16.0, 28.0, metal::max(d_16.x, d_16.y));
            metal::float3 lux = (metal::float3(0.36, 0.391, 0.416) * (0.1 + (0.9 * spill))) * edge_12;
            metal::float3 _e620 = c_22;
            metal::float3 _e626 = lamp_irradiance(p_65, n_27, false, blocks, _buffer_sizes);
            metal::float3 _e627 = c_22;
            return (_e620 * (lux + (ambient_2 * 0.12))) + (_e626 * _e627);
        }
        float theta_2 = metal::atan2(p_65.x - 1484.0, p_65.z + 2975.0);
        float _e646 = sq(metal::sin(theta_2 * 12.0));
        float graze = ((0.12 + (0.16 * (1.0 - _e8))) + (0.19 * _e646)) * (1.0 - (0.83 * metal::smoothstep(52.0, 83.0, p_65.y)));
        metal::float3 _e659 = c_22;
        return (_e659 * graze) * metal::float3(1.0, 0.812, 0.6);
    }
    bool glass_4 = (s_20.part == 3.5) && ((((k_8 == 32.0) || (k_8 == 37.0)) || (k_8 == 49.0)) || (k_8 == 59.0));
    bool block_2 = (s_20.part == 3.5) && (((k_8 >= 1.0) && (k_8 <= 5.0)) || ((k_8 >= 54.0) && (k_8 <= 58.0)));
    bool terminal_1 = (s_20.part == 8.0) && airport;
    lit_1 = ambient_2 + ((warm_2 * (0.5 + (0.42 * (1.0 - _e8)))) * (1.0 - metal::smoothstep(45.0, 209.0, p_65.y)));
    if (airport) {
        bool east = q_25.x > 0.0;
        float row_2 = east ? ((p_65.z > 6200.0) ? 7040.0 : 4910.0) : 5517.0;
        float last = (east && (p_65.z > 6200.0)) ? 5.0 : 4.0;
        float dz_4 = p_65.z - (row_2 + (64.0 * metal::clamp(metal::rint((p_65.z - row_2) / 64.0), 0.0, last)));
        float dx_4 = p_65.x - (east ? 1357.0 : 602.0);
        float pool_2 = metal::exp2(((-0.0016 * dx_4) * dx_4) - ((0.0031 * dz_4) * dz_4)) * (1.0 - metal::smoothstep(2.0, 10.0, p_65.y - 24.0));
        sky = ambient_2 * 0.64;
        if ((s_20.part == 1.0) && (n_27.y > 0.9)) {
            float _e779 = gear_contact(s_20.p, g);
            metal::float3 _e780 = sky;
            sky = _e780 * _e779;
        }
        metal::float3 _e782 = sky;
        lit_1 = (_e782 + metal::float3(0.017, 0.012, 0.007)) + (metal::float3(0.127, 0.076, 0.033) * pool_2);
    }
    if (!(airport) && ((s_20.part == 3.5) || (s_20.part == 1.0))) {
        bool wall_3 = (metal::abs(n_27.y) < 0.7) && !(glass_4);
        bool masonry_1 = wall_3 && ((block_2 || (s_20.part == 1.0)) || ((k_8 >= 38.0) && (k_8 <= 41.0)));
        metal::float3 _e824 = lamp_irradiance(p_65, n_27, masonry_1, blocks, _buffer_sizes);
        lit_1 = metal::float3(0.0004, 0.00066, 0.0011) + (_e824 * (wall_3 ? 1.78 : 1.0));
    }
    if ((metal::abs(n_27.y) < 0.67) && (((glass_4 || block_2) || terminal_1) || (s_20.part == 1.0))) {
        if (((s_20.part == 3.5) && (k_8 >= 54.0)) && (k_8 <= 59.0)) {
            metal::float3 _e850 = kovik_rooms(k_8, p_65, n_27, fp_16, noise_tex, repeat_samp);
            metal::float3 _e851 = c_22;
            metal::float3 _e852 = lit_1;
            return _e850 + (_e851 * ((0.64 * _e852) + (0.14 * ambient_2)));
        }
        bool ordinary_2 = (s_20.part == 1.0) || ((s_20.part == 3.5) && ((k_8 == 49.0) || ((s_20.paint.w - k_8) > 0.125)));
        metal::float3 _e877 = room_light(p_65, n_27, fp_16, glass_4 || terminal_1, terminal_1, ordinary_2, noise_tex, repeat_samp);
        metal::float3 _e882 = c_22;
        metal::float3 _e883 = lit_1;
        return (_e877 * (airport ? 0.39 : 1.0)) + ((_e882 * _e883) * 0.64);
    }
    metal::float3 _e888 = c_22;
    metal::float3 _e889 = lit_1;
    return (_e888 * _e889) * (1.0 - (0.32 * s_20.occlusion.y));
}

metal::float3 vessel_light(
    metal::float3 p_66,
    uint slot_1,
    constant Globals& g,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float4 bound = blocks[589825u + slot_1];
    metal::float3 d_17 = (p_66 - bound.xyz) / metal::float3(bound.w);
    metal::float4 _e14 = g.sun;
    metal::float3 right_3 = metal::normalize(metal::cross(_e14.xyz, metal::float3(0.0, 1.0, 0.0)));
    metal::float4 _e24 = g.sun;
    metal::float3 up_2 = metal::cross(right_3, _e24.xyz);
    metal::float4 _e31 = g.sun;
    return metal::float3(metal::dot(d_17, right_3), metal::dot(d_17, up_2), metal::dot(d_17, _e31.xyz));
}

metal::float2 vessel_uv(
    metal::float3 l_2,
    uint slot_2,
    uint side_3
) {
    metal::float2 corner_1 = metal::float2(static_cast<float>(slot_2 % side_3), static_cast<float>(slot_2 / side_3));
    return ((corner_1 + metal::float2(0.5)) + (l_2.xy * metal::float2(0.5, -0.5))) / metal::float2(static_cast<float>(side_3));
}

float vessel_sun(
    metal::float3 p_67,
    float bias,
    constant Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> vessel_depth,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    float clear = 1.0;
    uint i_17 = {};
    if (metal::any(metal::abs(p_67.xz) >= metal::float2(24576.0))) {
        return 1.0;
    }
    metal::float4 header = blocks[589824];
    if (((header.x == 0.0) || (p_67.y < -4.0)) || ((p_67.y > header.w) && (metal::abs(p_67.y - 738.0) > 5.0))) {
        return 1.0;
    }
    metal::uint2 cell_8 = static_cast<metal::uint2>((p_67.xz + metal::float2(24576.0)) / metal::float2(256.0));
    metal::float4 span_5 = blocks[(static_cast<uint>(header.z) + cell_8.x) + (192u * cell_8.y)];
    i_17 = static_cast<uint>(span_5.x);
    bool loop_init_11 = true;
    while(true) {
        if (!loop_init_11) {
            uint _e106 = i_17;
            i_17 = _e106 + 1u;
        }
        loop_init_11 = false;
        uint _e55 = i_17;
        if (_e55 < static_cast<uint>(span_5.y)) {
        } else {
            break;
        }
        {
            uint _e60 = i_17;
            float _e63 = blocks[_e60].x;
            uint slot_3 = static_cast<uint>(_e63);
            metal::float3 _e65 = vessel_light(p_67, slot_3, g, blocks, _buffer_sizes);
            if ((_e65.z >= 1.0) || metal::any(metal::abs(_e65.xy) >= metal::float2(0.98))) {
                continue;
            }
            metal::float2 _e78 = vessel_uv(_e65, slot_3, static_cast<uint>(header.y));
            float _e91 = blocks[589825u + slot_3].w;
            float z_3 = metal::min(0.99999, ((0.5 - (0.5 * _e65.z)) - metal::min(0.001, 0.018 / _e91)) - (bias / 256.0));
            float _e100 = clear;
            float _e103 = vessel_depth.sample_compare(shadow_sampler, _e78, z_3);
            clear = metal::min(_e100, _e103);
        }
        LOOP_IS_BOUNDED
    }
    float _e110 = clear;
    return metal::mix(0.025, 1.0, _e110);
}

metal::float4 hills_lit(
    Surface s_21,
    float city,
    float footprint,
    TerrainShare share_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> grove_atlas,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> vessel_depth,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 rock = {};
    float direct_1 = 0.0;
    float cloud = 1.0;
    float ridge_shadow = {};
    float hull = 1.0;
    float open = {};
    metal::float3 n_33 = metal::normalize(s_21.n);
    metal::float3 p_78 = s_21.local;
    metal::float4 _e11 = g.pavement.inner[0];
    metal::float2 q_27 = metal::float3(p_78).xz - _e11.xy;
    bool airport_1 = ((metal::abs(q_27.x + 150.0) < 710.0) && (metal::abs(q_27.y) < 2210.0)) && (s_21.local[1] > 20.0);
    bool _e29 = at_night(g);
    if (_e29) {
        if (airport_1 || metal::all(metal::abs(metal::float3(p_78).xz - metal::float2(2496.0, -3072.0)) < metal::float2(2048.0, 2560.0))) {
            metal::float3 _e42 = night_scene(s_21, p_78, n_33, footprint, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
            metal::float3 _e44 = fog(_e42, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e45 = tonemap(_e44);
            return _e45;
        }
        metal::float4 _e48 = g.eye;
        metal::float3 _e53 = night_rock(p_78, n_33, metal::normalize(_e48.xyz - s_21.p), g, noise_tex, repeat_samp);
        metal::float3 _e55 = fog(_e53, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e56 = tonemap(_e55);
        return _e56;
    }
    metal::float3 _e57 = ridge_shared(p_78, n_33, share_1, g, noise_tex, repeat_samp);
    metal::float3 _e58 = city_floor(_e57, p_78, footprint, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
    rock = _e58;
    if (airport_1) {
        metal::float3 _e60 = rock;
        metal::float4 _e65 = g.eye;
        metal::float3 _e69 = runway(_e60, q_27, 0.5, metal::length(s_21.p - _e65.xyz), footprint, g, noise_tex, repeat_samp);
        rock = _e69;
    }
    bool _e70 = no_direct_sun(g);
    ridge_shadow = share_1.relief;
    float _e77 = ridge_shadow;
    if (_e77 < 0.0) {
        float _e82 = relief_umbra(s_21.paint.w, p_78, g, ridge_mask);
        ridge_shadow = _e82;
    }
    if ((!(_e70) && (s_21.local[1] >= -4.0)) && ((s_21.local[1] < 60.0) || (metal::abs(s_21.local[1] - 738.0) < 5.0))) {
        hull = share_1.hull;
        float _e102 = hull;
        if (_e102 < 0.0) {
            float _e106 = vessel_sun(p_78, 0.0, g, shadow_sampler, vessel_depth, blocks, _buffer_sizes);
            hull = _e106;
        }
    }
    if (!(_e70)) {
        open = share_1.open;
        float _e110 = open;
        if (_e110 < 0.0) {
            float _e116 = avenue_opacity(p_78, metal::float3(1000000.0), 0.0, g, repeat_samp, grove_atlas, blocks, _buffer_sizes);
            open = 1.0 - _e116;
        }
        metal::float4 _e121 = g.sun;
        float _e124 = sat(metal::dot(n_33, _e121.xyz));
        float _e125 = ridge_shadow;
        float _e131 = open;
        float _e134 = hull;
        direct_1 = (((_e124 * (1.0 - (0.97 * _e125))) * _e131) * city) * _e134;
        metal::float4 _e141 = g.sun;
        float _e151 = g.sun.y;
        float _e158 = noise((metal::float3(p_78).xz + ((_e141.xz * (2600.0 - s_21.local[1])) / metal::float2(metal::max(0.02, _e151)))) * 0.0005, noise_tex, repeat_samp);
        cloud = 1.0 - (0.52 * metal::smoothstep(0.42, 0.72, _e158));
    }
    float _e164 = twilight(g);
    metal::float3 _e165 = rock;
    float _e166 = ridge_shadow;
    metal::float3 _e172 = sunColor(g);
    float _e173 = direct_1;
    float _e179 = cloud;
    metal::float3 _e182 = late_fill(g);
    float _e194 = direct_1;
    metal::float3 lit_8 = (_e165 * (1.0 - (_e166 * 0.2))) * ((_e172 * ((_e173 * (1.19 + (0.64 * _e164))) * _e179)) + (((_e182 * metal::float3(0.184, 0.225, 0.266)) * (0.67 + (0.33 * n_33.y))) * (1.0 - (_e164 * (_e70 ? 0.24 : (0.51 - (0.31 * _e194)))))));
    metal::float3 _e208 = fog(lit_8, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e209 = tonemap(_e208);
    return _e209;
}

metal::float4 hills(
    Surface s_22,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> grove_atlas,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    metal::depth2d<float, metal::access::sample> vessel_depth,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    device const metal::float4* blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e6 = g.eye;
    float _e10 = city_shade(s_22.local, s_22.p, metal::length(s_22.p - _e6.xyz), g, shadow_sampler, district_depth, nativeScene, surfaceColors, blocks, _buffer_sizes);
    metal::float3 _e13 = metal::fwidth(s_22.local);
    TerrainShare _e16 = no_share();
    metal::float4 _e17 = hills_lit(s_22, _e10, metal::max(0.01, metal::length(_e13)), _e16, g, noise_tex, repeat_samp, grove_atlas, twilight_map, shadow_sampler, sky_volume, vessel_depth, ridge_mask, nativeScene, surfaceColors, blocks, _buffer_sizes);
    return _e17;
}

float water_shadow(
    metal::float3 p_68,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    float shade_1 = {};
    int i_18 = 0;
    bool _e1 = no_direct_sun(g);
    if (_e1) {
        return 0.0;
    }
    float _e4 = horizon_coverage(p_68, true, g, ridge_mask);
    shade_1 = _e4;
    float _e6 = shade_1;
    float _e18 = bed(p_68.xz, height_tex);
    if (((_e6 < 1.0) && metal::all(metal::abs(p_68.xz) < metal::float2(24544.0))) && ((p_68.y - _e18) < 60.0)) {
        bool loop_init_12 = true;
        while(true) {
            if (!loop_init_12) {
                int _e50 = i_18;
                i_18 = _e50 + 1;
            }
            loop_init_12 = false;
            int _e25 = i_18;
            if (_e25 < 5) {
            } else {
                break;
            }
            {
                metal::float4 _e30 = g.sun;
                int _e32 = i_18;
                metal::float3 q_28 = p_68 + (_e30.xyz * (3.0 + (5.0 * static_cast<float>(_e32))));
                float _e40 = shade_1;
                float _e44 = bed(q_28.xz, height_tex);
                shade_1 = metal::max(_e40, metal::smoothstep(0.25, 1.6, _e44 - q_28.y));
            }
            LOOP_IS_BOUNDED
        }
    }
    float _e52 = shade_1;
    return _e52;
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
    float dist_14,
    float lake_1,
    float grain,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float d_18 = metal::max(0.0, depth_1) * metal::mix(1.0, 1.85, lake_1);
    float reach_9 = 1.0 - metal::smoothstep(1.5, 7.6, d_18);
    float fine_1 = 1.0 - metal::smoothstep(95.0, 530.0, dist_14);
    float _e24 = g.eye.w;
    float _e25 = wash_phase(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_18 * 0.367);
    float _e37 = g.eye.w;
    float _e40 = noise((xz_5 * 0.38) + (metal::float2(0.21, -0.32) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21 * (_e40 - 0.5))) + (0.08 * (grain - 0.5))) - 0.5);
    float head = 1.0 - metal::smoothstep(0.03, 0.15, lip_1);
    float back_1 = 1.0 - metal::smoothstep(0.09, 0.36, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise((xz_5 * 1.96) + (metal::float2(0.56, -0.64) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33, 0.68, ((0.43 * _e40) + (0.32 * grain)) + (0.25 * _e76));
    float churn = ((1.0 - metal::smoothstep(0.2, 1.75, d_18)) * (0.09 + (0.4 * streak))) * (0.43 + (0.57 * _e40));
    float _e127 = sat(((churn + (reach_9 * metal::mix(0.25 * streak, (head * (0.18 + (0.88 * streak))) + ((back_1 * streak) * 0.48), fine_1))) * (1.0 - metal::smoothstep(810.0, 1960.0, dist_14))) * metal::mix(1.0, 0.92, lake_1));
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

metal::float3 vessel_position(
    MeshIn v_16,
    constant Globals& g
) {
    metal::float3 world_1 = {};
    world_1 = v_16.p;
    if (v_16.part == 87.0) {
        float q_29 = -7936.0 + ((v_16.c.w - 2.5) * 4.8);
        float _e17 = g.eye.w;
        float roll = 0.046 * metal::sin((_e17 * 1.86) + (v_16.c.w * 1.73));
        metal::float3 _e28 = world_1;
        metal::float2 _e33 = rotate(_e28.xy - metal::float2(q_29, 738.0), roll);
        float _e37 = g.eye.w;
        float bob = 0.076 * metal::sin((_e37 * 1.25) + (1.51 * v_16.c.w));
        float _e53 = world_1.z;
        world_1 = metal::float3(_e33 + metal::float2(q_29, 738.0 + bob), _e53);
    } else {
        if ((v_16.part >= 70.0) && (v_16.part < 84.0)) {
            uint bits = static_cast<uint>(v_16.c.w);
            metal::float2 delta_4 = (metal::float2(static_cast<float>(bits & 4095u), static_cast<float>(bits >> 12u)) - metal::float2(2048.0)) / metal::float2(16.0);
            metal::float2 centre = (metal::rint(v_16.p.xz * 16.0) / metal::float2(16.0)) - delta_4;
            metal::float4 _e89 = g.origin;
            metal::float4 _e94 = g.eye;
            float reach_10 = metal::length((centre - _e89.xz) - _e94.xz);
            if (reach_10 < 1008.0) {
                metal::float3 _e100 = surface_swell(centre, g);
                metal::float3 wave = _e100 * (1.0 - metal::smoothstep(690.0, 1008.0, reach_10));
                float strength_1 = (v_16.part >= 79.0) ? 0.39 : 0.76;
                float _e121 = world_1.y;
                world_1.y = _e121 + (strength_1 * (wave.x + (metal::dot(wave.yz, delta_4) * 0.22)));
            }
        }
    }
    metal::float3 _e123 = world_1;
    return _e123;
}

Surface place(
    MeshIn v_17,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    metal::float3 world_2 = {};
    metal::float3 normal_2 = {};
    metal::float4 farm = metal::float4(-855.0, 8490.0, -448.0, -475.0);
    float ridge_1 = 0.0;
    world_2 = v_17.p;
    normal_2 = v_17.n;
    if ((v_17.part == 4.0) && (v_17.c.w == 2.0)) {
        metal::float4 _e18 = g.pavement.inner[0];
        metal::float2 q_30 = v_17.p.xz - _e18.xy;
        float _e24 = g.parallel_field.x;
        float _e31 = g.parallel_field.x;
        float axis_2 = (q_30.x > (-0.5 * _e31)) ? 0.0 : -(_e24);
        float _e40 = g.pavement.inner[0].x;
        metal::float3 center_7 = metal::float3((_e40 + axis_2) + metal::rint(q_30.x - axis_2), 25.535, v_17.p.z);
        metal::float4 _e52 = g.eye;
        metal::float4 _e57 = g.origin;
        bool _e63 = at_night(g);
        bool _e69 = at_night(g);
        float radius_3 = metal::clamp(metal::length((center_7 - _e52.xyz) - _e57.xyz) * (_e63 ? 0.00255 : 0.00195), 1.0, _e69 ? 4.5 : 10.0);
        metal::float3 _e81 = world_2;
        world_2 = _e81 + metal::float3((v_17.p.xy - center_7.xy) * (radius_3 - 1.0), 0.0);
    }
    if (v_17.part == 88.0) {
        metal::float3 _e86 = world_2;
        float along_1 = metal::dot(_e86.xz - metal::float2(-7968.0, 5088.0), metal::float2(-0.36, 0.9329523));
        float phase_2 = metal::rint(along_1 / 32.0) * 0.76;
        float _e104 = g.eye.w;
        float _e112 = g.climate.x;
        float sway = metal::sin((_e104 * 1.62) + phase_2) * (0.026 + (0.012 * _e112));
        metal::float3 _e123 = world_2;
        world_2 = _e123 + (metal::float3(0.9329523, 0.0, 0.36) * sway);
    } else {
        if (v_17.part == 87.0) {
            float _e131 = g.eye.w;
            float roll_1 = 0.046 * metal::sin((_e131 * 1.86) + (v_17.c.w * 1.73));
            metal::float3 _e142 = vessel_position(v_17, g);
            world_2 = _e142;
            metal::float2 _e145 = rotate(v_17.n.xy, roll_1);
            normal_2 = metal::float3(_e145, v_17.n.z);
        } else {
            if ((v_17.part >= 70.0) && (v_17.part < 84.0)) {
                metal::float3 _e156 = vessel_position(v_17, g);
                world_2 = _e156;
            } else {
                if ((v_17.part > 9.5) && (v_17.part < 58.0)) {
                    int k_9 = static_cast<int>(v_17.part) - 10;
                    int park_1 = k_9 / 16;
                    float i_24 = static_cast<float>((k_9 % 16) / 4);
                    float j_4 = static_cast<float>(k_9 % 4);
                    if (park_1 == 1) {
                        farm = metal::float4(1820.0, 9360.0, 421.0, 453.0);
                    }
                    if (park_1 == 2) {
                        farm = metal::float4(-2690.0, 5280.0, 457.0, 480.0);
                    }
                    metal::float4 _e198 = farm;
                    float _e201 = farm.z;
                    float _e207 = farm.w;
                    metal::float2 centre_1 = _e198.xy + metal::float2((i_24 * _e201) + (j_4 * 31.0), (j_4 * _e207) - (i_24 * 79.0));
                    float _e215 = hash(v_17.part);
                    float _e221 = g.eye.w;
                    float _e225 = hash(v_17.part + 0.3);
                    float a_22 = (_e215 * 6.28) + (_e221 * (0.77 + (0.11 * _e225)));
                    metal::float2 _e234 = rotate(v_17.p.xy, a_22);
                    metal::float3 pos_4 = metal::float3(_e234, v_17.p.z) + metal::float3(0.0, 128.0, 8.31);
                    metal::float2 _e245 = rotate(pos_4.xz, -0.486);
                    metal::float2 xz_7 = _e245 + centre_1;
                    world_2 = metal::float3(xz_7.x, pos_4.y, xz_7.y);
                    metal::float2 _e253 = rotate(v_17.n.xy, a_22);
                    metal::float3 n_34 = metal::float3(_e253, v_17.n.z);
                    metal::float2 _e259 = rotate(n_34.xz, -0.486);
                    normal_2 = metal::float3(_e259.x, n_34.y, _e259.y);
                } else {
                    if (v_17.part == 6.0) {
                        metal::float3 _e276 = surface_swell(metal::rint(v_17.p.xz / metal::float2(10.0)) * 10.0, g);
                        float _e280 = world_2.y;
                        world_2.y = _e280 + (_e276.x * 0.5);
                    }
                }
            }
        }
    }
    metal::float4 payload = v_17.c;
    metal::float3 _e283 = world_2;
    metal::float4 _e286 = g.origin;
    metal::float3 p_79 = _e283 - _e286.xyz;
    metal::float3 _e289 = world_2;
    metal::float4 _e292 = g.eye;
    metal::float3 local_7 = (v_17.part == 3.5) ? (p_79 - _e292.xyz) : _e289;
    bool _e301 = no_direct_sun(g);
    if (!(_e301)) {
        if ((v_17.part == 86.0) || (v_17.part == 89.0)) {
            metal::float3 _e310 = world_2;
            float _e311 = ridge_eclipse(_e310, g, ridge_mask);
            ridge_1 = _e311;
        }
    }
    metal::float4x4 _e314 = g.vp;
    metal::float3 _e318 = normal_2;
    float _e320 = ridge_1;
    return Surface {_e314 * metal::float4(p_79, 1.0), p_79, _e318, payload, local_7, v_17.part, metal::float2(_e320, 0.0)};
}

// Dev 249 keeps the original flat tag for position and normal reconstruction.
// Specialize the material only: folding the other two can move a window boundary.
metal::float4 landscape(
    Surface s_23,
    float geometry_part,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> grove_atlas,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    metal::depth2d<float, metal::access::sample> vessel_depth,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    device const metal::float4* blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_28 = {};
    float vis_3 = 0.0;
    float city_1 = 1.0;
    float jet_1 = 1.0;
    TerrainShare share_2 = {};
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::float3(0.62, 0.75, 0.76);
    metal::float3 surface = {};
    float exposed = 1.0;
    float strata = 0.0;
    float canopy = 0.0;
    metal::float3 finish = {};
    metal::float3 reflectedSky = metal::float3(0.0);
    float contact_1 = 1.0;
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_80 = (geometry_part == 3.5) ? (s_23.local + (_e5.xyz + _e9.xyz)) : s_23.local;
    metal::float3 _e22 = district_normal(s_23.n, s_23.local, geometry_part == 3.5, g);
    n_28 = _e22;
    metal::float4 _e27 = g.eye;
    float dist_19 = metal::length(s_23.p - _e27.xyz);
    metal::float3 _e44 = n_28;
    if ((((s_23.part == 3.5) && (s_23.paint.w >= 53.9)) && (s_23.paint.w < 60.1)) && (metal::dot(_e44, s_23.local) > 0.0)) {
        metal::float3 _e50 = n_28;
        n_28 = -(_e50);
    }
    metal::float3 _e54 = metal::fwidth(s_23.local);
    float footprint_1 = metal::max(0.01, metal::length(_e54));
    bool base_5 = s_23.part < 0.5;
    bool _e60 = at_night(g);
    if (_e60) {
        metal::float3 _e61 = n_28;
        metal::float3 _e62 = night_scene(s_23, p_80, _e61, footprint_1, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        metal::float3 _e64 = fog(_e62, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e65 = tonemap(_e64);
        return _e65;
    }
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_80.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0) < 710.0) && (metal::abs(runway_q.y) < 2210.0);
    if ((base_5 && (dist_19 >= 5180.0)) && !(airport_2)) {
        float _e90 = city_shade(p_80, s_23.p, dist_19, g, shadow_sampler, district_depth, nativeScene, surfaceColors, blocks, _buffer_sizes);
        TerrainShare _e91 = no_share();
        metal::float4 _e92 = hills_lit(s_23, _e90, footprint_1, _e91, g, noise_tex, repeat_samp, grove_atlas, twilight_map, shadow_sampler, sky_volume, vessel_depth, ridge_mask, nativeScene, surfaceColors, blocks, _buffer_sizes);
        return _e92;
    }
    bool _e93 = no_direct_sun(g);
    bool blended = (base_5 && !(airport_2)) && (dist_19 > 3290.0);
    TerrainShare _e105 = no_share();
    share_2 = _e105;
    float _e111 = n_28.y;
    float _e120 = g.flap.w;
    float _e127 = g.controls.w;
    float _e134 = g.power.w;
    bool landing_1 = (((airport_2 && (base_5 || ((s_23.part == 1.0) && (_e111 > 0.9)))) && (_e120 < 0.5)) && (_e127 > 0.9)) && (_e134 < 12.0);
    if (!(_e93)) {
        float _e140 = flight_sun(s_23.p, g, shadow_tex, shadow_sampler);
        if (landing_1) {
            jet_1 = _e140;
        }
        float _e141 = crown_sun(p_80, dist_19, g, repeat_samp, grove_atlas, shadow_sampler, blocks, leafDepth, _buffer_sizes);
        if (blended) {
            share_2.open = _e141;
        }
        vis_3 = (landing_1 ? 1.0 : _e140) * _e141;
        if ((((((base_5 || (s_23.part == 1.0)) || (s_23.part == 7.0)) || (s_23.part == 86.0)) || (s_23.part == 89.0)) || (s_23.part == 90.0)) || (s_23.part == 3.0)) {
            float _e170 = detail_sun(p_80, dist_19, g, nativeScene);
            float _e171 = vis_3;
            vis_3 = _e171 * _e170;
        }
        float _e174 = city_shade(p_80, s_23.p, dist_19, g, shadow_sampler, district_depth, nativeScene, surfaceColors, blocks, _buffer_sizes);
        city_1 = _e174;
        float _e175 = city_1;
        float _e176 = vis_3;
        vis_3 = _e176 * _e175;
        if (s_23.part == 7.0) {
            float _e181 = water_shadow(p_80, g, height_tex, ridge_mask);
            float _e186 = vis_3;
            vis_3 = _e186 * (1.0 - (0.97 * _e181));
        }
        bool afloat = (((s_23.part == 5.0) || ((s_23.part >= 70.0) && (s_23.part < 84.0))) || (s_23.part == 6.0)) || (s_23.part == 87.0);
        float _e223 = vis_3;
        if ((((afloat || (s_23.part == 88.0)) || (s_23.part == 90.0)) || ((s_23.part > 9.5) && (s_23.part < 58.0))) && (_e223 > 0.0)) {
            float _e227 = horizon_shadow(p_80, g, ridge_mask);
            float _e232 = vis_3;
            vis_3 = _e232 * (1.0 - (0.97 * _e227));
        }
        bool _e236 = architectural_surface(s_23.part);
        float _e242 = vis_3;
        if ((((base_5 || afloat) || _e236) || (s_23.part == 7.0)) && (_e242 > 0.0)) {
            metal::float3 _e247 = n_28;
            metal::float4 _e250 = g.sun;
            float nl_2 = metal::min(1.0, metal::abs(metal::dot(_e247, _e250.xyz)));
            float slope_4 = metal::sqrt(metal::max(0.0, 1.0 - (nl_2 * nl_2))) / metal::max(nl_2, 0.14);
            float bias_3 = afloat ? metal::clamp((1.42 * slope_4) + 0.12, 0.6, 10.25) : 0.0;
            float _e273 = vessel_sun(p_80, bias_3, g, shadow_sampler, vessel_depth, blocks, _buffer_sizes);
            if (blended) {
                share_2.hull = _e273;
            }
            float _e275 = vis_3;
            vis_3 = _e275 * _e273;
        }
        if ((s_23.part == 86.0) || (s_23.part == 89.0)) {
            float _e290 = vis_3;
            vis_3 = _e290 * (1.0 - (0.97 * s_23.occlusion.x));
        }
        bool _e293 = architectural_surface(s_23.part);
        float _e294 = vis_3;
        metal::float3 _e298 = n_28;
        metal::float4 _e301 = g.sun;
        if ((_e293 && (_e294 > 0.04)) && (metal::dot(_e298, _e301.xyz) > 0.0)) {
            float _e307 = ridge_eclipse(p_80, g, ridge_mask);
            float _e312 = vis_3;
            vis_3 = _e312 * (1.0 - (0.97 * _e307));
        }
    }
    c_23 = s_23.paint.xyz;
    float _e320 = fbm(p_80.xz * 0.00073, noise_tex, repeat_samp);
    float _e325 = sun_visibility(p_80, g, noise_tex, repeat_samp);
    float light_5 = _e93 ? 1.0 : ((0.9 + (0.1 * _e320)) * _e325);
    if (s_23.part == 7.0) {
        float _e336 = g.eye.w;
        metal::float3 _e357 = packet(p_80.xz, _e336, metal::float4(0.106, 0.069, 0.043, 0.026), metal::float4(0.198, 0.276, 0.236, 0.406), metal::float4(-0.144, -0.118, -0.279, 0.082), metal::float4(3.24, 1.36, 4.91, 0.77));
        float _e360 = sat(s_23.paint.x);
        float rapid = _e360 * metal::smoothstep(0.06, 0.42, s_23.paint.y);
        metal::float2 current = (metal::float2(metal::cos(s_23.paint.z), metal::sin(s_23.paint.z)) * (2.4 + (5.8 * rapid))) * _e360;
        float _e383 = g.eye.w;
        float phase_3 = metal::fract(_e383 * 0.24);
        metal::float2 advect = (current * (phase_3 - 0.5)) * 4.16667;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5) - 0.5)) * 4.16667;
        float weight_1 = metal::abs((phase_3 * 2.0) - 1.0);
        float _e409 = noise((p_80.xz - advect) * 0.115, noise_tex, repeat_samp);
        float _e414 = noise((p_80.xz - next) * 0.115, noise_tex, repeat_samp);
        float stream = metal::mix(_e409, _e414, weight_1);
        float _e423 = g.eye.w;
        metal::float2 _e429 = gradient((p_80.xz + (metal::float2(-0.31, 0.24) * _e423)) / metal::float2(298.0), noise_tex, repeat_samp);
        metal::float2 _e434 = rotate(p_80.xz, 1.6);
        float _e441 = g.eye.w;
        metal::float2 _e447 = gradient((_e434 + (metal::float2(0.27, -0.11) * _e441)) / metal::float2(95.0), noise_tex, repeat_samp);
        metal::float2 micro = (_e429 * 0.14) + (_e447 * 0.052);
        metal::float2 ripples = ((micro * metal::mix(0.44, 1.0, _e360)) + ((current * (stream - 0.5)) * 0.055)) * (1.0 - metal::smoothstep(95.0, 675.0, dist_19));
        bool _e472 = period_has(PERIOD_STRONG_WAVES, g);
        float wind = _e472 ? metal::mix(1.62, 1.0, _e360) : 1.0;
        bool _e488 = period_has(PERIOD_STRONG_WAVES, g);
        float jitter = _e488 ? ((0.52 + (0.64 * stream)) * (1.0 - (0.8 * metal::smoothstep(300.0, 1800.0, dist_19)))) : 1.0;
        metal::float3 slopes = ((metal::float3(-(_e357.y), 0.0, -(_e357.z)) * metal::mix(0.42, 0.85, _e360)) * jitter) + metal::float3(ripples.x, 0.0, ripples.y);
        metal::float4 _e509 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_23.p - _e509.xyz);
        metal::float3 water_n = metal::normalize(((s_23.n.y >= 0.0) ? s_23.n : -(s_23.n)) + ((slopes * wind) * (1.0 - (0.64 * metal::smoothstep(0.7, 5.0, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e536 = bed(p_80.xz, height_tex);
        float depth_4 = metal::max(0.0, p_80.y - _e536);
        float _e541 = sat(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0 + metal::rsqrt(0.44 + ((0.56 * _e541) * _e541)));
        float sediment = metal::smoothstep(0.02, 0.45, _e360);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::float3(0.33, 0.155, 0.147), metal::float3(0.64, 0.39, 0.44), sediment));
        metal::float3 bottom_1 = metal::mix(metal::float3(0.172, 0.157, 0.118), metal::float3(0.113, 0.112, 0.085), sediment);
        metal::float3 scatter_1 = metal::mix(metal::float3(0.009, 0.033, 0.046), metal::float3(0.015, 0.039, 0.038), sediment);
        float _e590 = twilight(g);
        metal::float3 fill_2 = metal::mix(metal::float3(1.0), metal::float3(0.61, 0.48, 0.63), _e590);
        bool _e598 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e598 ? metal::float3(0.7, 0.34, 0.62) : fill_2);
        float _e610 = noise((p_80.xz * 0.087) + (0.08 * metal::float2(_e357.y, _e357.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e610, stream, _e360);
        float _e618 = noise((p_80.xz - advect) * metal::float2(0.31, 0.135), noise_tex, repeat_samp);
        float _e625 = noise((p_80.xz - next) * metal::float2(0.31, 0.135), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e618, _e625, weight_1)) * metal::smoothstep(0.38, 0.74, braid);
        float _e641 = noise((p_80.xz * 0.54) + metal::float2(_e357.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55, 0.81, stream) * (0.48 + (0.52 * _e641));
        float _e662 = g.eye.w;
        foam_1 = metal::max(((1.0 - metal::smoothstep(0.16, 0.91, depth_4)) * metal::smoothstep(0.46, 0.81, braid)) * (0.34 + (0.23 * metal::sin((_e357.x * 4.0) + _e662))), (riffles * whitewater) * (0.2 + (0.56 * (1.0 - metal::smoothstep(1.0, 7.0, depth_4)))));
        float grazing_1 = 1.0 - _e541;
        float fresnel_3 = (0.046 + (0.83 * metal::pow(grazing_1, 4.0))) * (1.0 - (0.58 * rapid));
        bool _e702 = period_has(PERIOD_LIT_WATER, g);
        if (_e702) {
            froth_color = metal::float3(0.5, 0.36, 0.51);
        }
        bool _e708 = period_has(PERIOD_COAST_SPRAY, g);
        if (((_e708 && (_e360 < 0.95)) && (depth_4 < 4.2)) && (dist_19 < 1960.0)) {
            float _e718 = foam_1;
            float _e721 = shore_wash(p_80.xz, depth_4, dist_19, 1.0, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e718, _e721 * (1.0 - _e360));
        }
        float _e728 = vis_3;
        float _e730 = sat(light_5 * _e728);
        float _e732 = vis_3;
        float _e734 = water_light(light_5 * _e732);
        bool _e736 = period_has(PERIOD_LIT_WATER, g);
        float exposure_4 = _e93 ? 1.0 : (_e736 ? _e734 : metal::mix(0.65, 1.0, _e730));
        bool _e743 = period_has(PERIOD_LIT_WATER, g);
        float _e746 = vis_3;
        float shade_lake = metal::mix(_e743 ? 0.115 : 0.26, 1.0, light_5 * _e746);
        metal::float3 _e749 = water_radiance(p_80, mirror_ray, dist_19, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
        metal::float3 shore = _e749 * exposure_4;
        metal::float2 foot_3 = metal::abs(p_80.xz - metal::float2(-7936.0, 4912.0));
        float pier = metal::min(metal::max(foot_3.x - 18.0, foot_3.y - 4.0), metal::max(foot_3.x - 2.5, metal::abs(p_80.z - 4948.0) - 32.0));
        float pitch_6 = metal::clamp(metal::rint(((p_80.x + 7936.0) / 4.8) + 2.5), 0.0, 5.0);
        metal::float2 mooring = p_80.xz - metal::float2(-7936.0 + (4.8 * (pitch_6 - 2.5)), 4905.2);
        float hull_1 = metal::length(mooring * metal::float2(1.04, 0.41));
        float hull_ao = 0.44 + (0.56 * metal::smoothstep(0.32, 1.39, hull_1 + (0.42 * _e357.x)));
        float contact_2 = (0.64 + (0.36 * metal::smoothstep(-1.0, 2.56, pier + (0.53 * _e357.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95 + (0.1 * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e834 = g.sun;
        float _e837 = sat(metal::dot(mirror_ray, _e834.xyz));
        float _e845 = vis_3;
        bool _e848 = period_has(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e837, 465.0) * 0.93) * (_e848 ? metal::smoothstep(0.04, 0.45, _e845) : 1.0);
        metal::float3 _e851 = sunColor(g);
        float _e854 = vis_3;
        metal::float3 _e857 = froth_color;
        float _e859 = foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e851) * light_5) * _e854), _e857 * shade_lake, _e859);
        if (s_23.paint.w > 0.5) {
            float plunge = metal::smoothstep(0.52, 2.5, s_23.paint.y) * metal::smoothstep(0.14, 0.7, _e360);
            bool east_1 = p_80.x > 7300.0;
            bool upper_2 = p_80.z < -5700.0;
            metal::float2 pivot_3 = (p_80.x < 3500.0) ? metal::float2(3276.0, -4989.0) : (east_1 ? metal::float2(9048.0, -4722.0) : (upper_2 ? metal::float2(5071.0, -7345.0) : metal::float2(5637.0, -4207.0)));
            metal::float2 lateral_2 = (p_80.x < 3500.0) ? metal::float2(0.9, 0.436) : (east_1 ? metal::float2(0.841, 0.541) : (upper_2 ? metal::float2(0.982, 0.189) : metal::float2(0.985, 0.173)));
            float _e925 = g.eye.w;
            float _e932 = noise3_((p_80 * 0.04) + metal::float3(0.0, _e925 * 0.45, 0.0), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_80.xz - pivot_3, lateral_2) + (1.6 * _e932);
            float _e940 = sat(s_23.paint.w - 1.0);
            float _e949 = g.eye.w;
            float _e954 = noise(metal::float2(crossflow * 0.081, (p_80.y * 0.009) + (_e949 * 0.23)), noise_tex, repeat_samp);
            float _e962 = g.eye.w;
            float _e969 = noise(metal::float2((crossflow * 0.32) + _e954, (p_80.y + (31.0 * _e962)) * 0.042), noise_tex, repeat_samp);
            float _e979 = g.eye.w;
            float _e986 = noise(metal::float2((crossflow * 0.77) + (0.33 * _e954), (p_80.y + (47.0 * _e979)) * 0.078), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22, 0.79, ((0.42 * _e954) + (0.38 * _e969)) + (0.2 * _e986));
            metal::float3 aerated = metal::mix(metal::float3(0.037, 0.144, 0.165), metal::float3(0.53, 0.67, 0.725), 0.07 + (0.89 * strands));
            float wash = metal::smoothstep(0.034, 0.29, s_23.paint.y) * _e360;
            float breaking = metal::smoothstep(0.44, 0.82, (stream + (0.18 * (braid - 0.5))) + (0.22 * (_e986 - 0.5)));
            metal::float3 _e1030 = surface;
            surface = metal::mix(_e1030, metal::float3(0.52, 0.68, 0.73) * shade_lake, (wash * breaking) * 0.57);
            float froth = metal::smoothstep(0.17, 0.81, (_e940 * 1.28) + (0.49 * (stream - 0.45))) * metal::smoothstep(0.01, 0.16, _e940);
            float _e1062 = g.eye.w;
            float _e1067 = noise((p_80.xz * 0.16) + metal::float2(_e1062 * 0.83), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22, 0.76, _e1067 + (0.44 * (stream - 0.5)));
            metal::float3 _e1074 = surface;
            surface = metal::mix(_e1074, metal::float3(0.57, 0.73, 0.77) * shade_lake, froth * (0.51 + (0.49 * spray)));
            metal::float3 _e1086 = surface;
            float _e1089 = vis_3;
            surface = metal::mix(_e1086, aerated * metal::mix(0.38, 1.0, light_5 * _e1089), plunge);
        }
        bool _e1094 = sunset(g);
        if (_e1094 && (s_23.paint.w > 0.5)) {
            metal::float3 _e1104 = surface;
            surface = _e1104 * metal::float3(1.03, 0.67, 0.84);
        }
        metal::float3 _e1106 = surface;
        metal::float3 _e1108 = fog(_e1106, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1109 = tonemap(_e1108);
        return _e1109;
    } else {
        if (s_23.part < 0.5) {
            metal::float4 _e1117 = g.pavement.inner[0];
            if (metal::all(metal::abs(runway_q) < _e1117.zw)) {
                float _e1126 = noise(p_80.xz * 0.84, noise_tex, repeat_samp);
                metal::float3 _e1127 = runway(metal::float3(0.0), runway_q, _e1126, dist_19, footprint_1, g, noise_tex, repeat_samp);
                c_23 = _e1127;
                if (dist_19 < 380.0) {
                    float _e1133 = noise(p_80.xz * 3.31, noise_tex, repeat_samp);
                    metal::float3 _e1138 = c_23;
                    c_23 = _e1138 * (0.92 + (_e1133 * 0.16));
                }
                float _e1142 = horizon_shadow(p_80, g, ridge_mask);
                float _e1148 = vis_3;
                vis_3 = _e1148 * (1.0 - (0.97 * metal::max(s_23.paint.w, _e1142)));
                metal::float3 _e1150 = c_23;
                metal::float3 _e1151 = n_28;
                float _e1152 = vis_3;
                float _e1157 = jet_1;
                float _e1159 = gear_contact(s_23.p, g);
                metal::float3 _e1160 = ground_radiance(_e1150, p_80, _e1151, dist_19, light_5 * _e1152, s_23.part, s_23.paint.xyz, _e1157, _e1159, g, height_tex);
                metal::float3 _e1162 = fog(_e1160, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1163 = tonemap(_e1162);
                return _e1163;
            }
            float _e1177 = fbm((p_80.xz + metal::float2(p_80.y * 0.21, p_80.y * 0.14)) * 0.026, noise_tex, repeat_samp);
            float _e1181 = n_28.y;
            float rock_3 = metal::smoothstep(0.196, 0.517, (1.0 - _e1181) + (0.16 * _e1177));
            float _e1191 = fbm(p_80.xz * 0.0031, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::float3(0.067, 0.133, 0.047), metal::float3(0.36, 0.32, 0.137), _e1191 * _e1191);
            c_23 = metal::mix(fields, metal::float3(0.013, 0.066, 0.042), metal::smoothstep(0.46, 0.66, (_e1177 * 0.41) + (_e1191 * 0.59)));
            metal::float3 _e1215 = c_23;
            c_23 = metal::mix(_e1215, metal::float3(0.148, 0.136, 0.115) * (0.53 + (_e1177 * 0.97)), rock_3);
            metal::float3 _e1235 = c_23;
            c_23 = metal::mix(metal::float3(0.61, 0.467, 0.261) * (0.79 + (0.26 * _e1177)), _e1235, metal::smoothstep(0.55, 5.8, p_80.y + (2.0 * _e1191)));
            float _e1262 = fbm(metal::float2((p_80.x * 0.031) + (p_80.z * 0.026), (p_80.y * 0.064) + (metal::sin(p_80.z * 0.004) * 0.66)), noise_tex, repeat_samp);
            float _e1275 = fbm(metal::float2((p_80.z + (p_80.x * 0.67)) * 0.018, (p_80.y * 0.009) + _e1191), noise_tex, repeat_samp);
            if (rock_3 > 0.0) {
                float _e1297 = fbm(metal::float2((p_80.x - p_80.z) * 0.02, ((p_80.y + (p_80.x * 0.037)) + (p_80.z * 0.17)) * 0.151), noise_tex, repeat_samp);
                strata = _e1297;
            }
            metal::float3 _e1305 = c_23;
            c_23 = _e1305 * ((0.4 + (_e1177 * 0.45)) + (_e1262 * 0.27));
            float _e1312 = strata;
            metal::float3 _e1317 = c_23;
            c_23 = _e1317 * metal::mix(1.0, (0.49 + (_e1275 * 0.52)) + (_e1312 * 0.44), rock_3);
            float _e1322 = n_28.y;
            float grove = ((1.0 - metal::smoothstep(0.31, 0.58, 1.0 - _e1322)) * metal::smoothstep(15.0, 100.0, p_80.y)) * (1.0 - metal::smoothstep(760.0, 1190.0, p_80.y));
            if (grove > 0.0) {
                metal::float3 _e1342 = c_23;
                float _e1350 = noise(p_80.xz * 0.25, noise_tex, repeat_samp);
                c_23 = metal::mix(_e1342, metal::float3(0.013, 0.067, 0.034) * (0.48 + (_e1350 * 0.91)), grove * metal::smoothstep(0.32, 0.65, _e1191));
            }
            float _e1379 = fbm(metal::float2((((p_80.x * 0.75) - p_80.z) * 0.0065) + (_e1191 * 0.82), (p_80.y + (p_80.z * 0.26)) * 0.019), noise_tex, repeat_samp);
            if (grove > 0.0) {
                float _e1389 = noise((p_80.xz * 0.134) + metal::float2(_e1191), noise_tex, repeat_samp);
                float _e1393 = noise(p_80.xz * 0.284, noise_tex, repeat_samp);
                canopy = _e1389 + (0.39 * _e1393);
            }
            float _e1398 = canopy;
            float local_8 = metal::mix(1.0, 0.32 + (0.99 * _e1398), grove);
            metal::float3 _e1414 = c_23;
            c_23 = _e1414 * ((local_8 * (0.75 + (0.43 * _e1379))) * (0.88 + (0.22 * _e1275)));
            float ledges = (0.84 * rock_3) * (1.0 - metal::smoothstep(890.0, 1270.0, (p_80.y - (400.0 * rock_3)) + ((_e1177 - 0.5) * 262.0)));
            if (ledges > 0.0) {
                CragField _e1435 = crag_field(p_80, noise_tex, repeat_samp);
                if (blended) {
                    share_2.crag = _e1435;
                    share_2.cragged = true;
                }
                metal::float3 _e1439 = c_23;
                metal::float3 _e1440 = crag_color(_e1435, footprint_1);
                c_23 = metal::mix(_e1439, _e1440 * ((0.61 + (0.57 * _e1379)) + (0.35 * _e1177)), ledges);
            }
            metal::float3 _e1458 = c_23;
            c_23 = _e1458 * (1.0 - ((0.19 * metal::smoothstep(0.42, 0.76, _e1262)) * rock_3));
            if (p_80.y > SNOW_START) {
                metal::float3 _e1463 = n_28;
                metal::float4 _e1464 = snowpack(p_80, _e1463, _e1177, noise_tex, repeat_samp);
                metal::float3 _e1465 = c_23;
                c_23 = metal::mix(_e1465, _e1464.xyz, _e1464.w);
                exposed = 1.0 - _e1464.w;
            }
            float _e1472 = exposed;
            if ((rock_3 * _e1472) > 0.001) {
                metal::float3 _e1476 = n_28;
                metal::float3 _e1477 = n_28;
                metal::float3 _e1478 = rock_face(p_80, _e1477, footprint_1, noise_tex, repeat_samp);
                float _e1479 = exposed;
                n_28 = metal::normalize(metal::mix(_e1476, _e1478, rock_3 * _e1479));
            }
            float _e1485 = relief_umbra(s_23.paint.w, p_80, g, ridge_mask);
            if (blended) {
                share_2.relief = _e1485;
            }
            float _e1491 = vis_3;
            vis_3 = _e1491 * (1.0 - (0.97 * _e1485));
            metal::float3 _e1497 = c_23;
            c_23 = _e1497 * (1.0 - (0.2 * _e1485));
            float _e1502 = noise(p_80.xz * 0.72, noise_tex, repeat_samp);
            float _e1506 = noise(p_80.xz * 0.121, noise_tex, repeat_samp);
            float wetline = (p_80.y + (0.54 * _e1502)) + (0.71 * _e1506);
            if ((p_80.y > 690.0) && (p_80.y < 1292.0)) {
                bool west = (((p_80.x + 6800.0) * (p_80.x + 6800.0)) + ((p_80.z - 4340.0) * (p_80.z - 4340.0))) < 8317440.0;
                bool east_2 = (((p_80.x - 8920.0) * (p_80.x - 8920.0)) + ((p_80.z + 7930.0) * (p_80.z + 7930.0))) < 7182400.0;
                if (west || east_2) {
                    float h_12 = p_80.y - (west ? 738.0 : 1264.0);
                    float rim_4 = (metal::smoothstep(-1.0, 0.3, h_12) * (1.0 - metal::smoothstep(0.75, 6.8, h_12 + (_e1506 * 2.0)))) * 0.88;
                    metal::float3 gravel = metal::mix(metal::float3(0.14, 0.127, 0.095), metal::float3(0.32, 0.285, 0.216), _e1502);
                    metal::float3 _e1584 = c_23;
                    c_23 = metal::mix(_e1584, gravel * (0.55 + (0.45 * metal::smoothstep(0.2, 2.1, h_12))), rim_4);
                }
            }
            float tide = (1.0 - metal::smoothstep(1.0, 2.48, wetline)) * metal::smoothstep(-2.5, 0.0, p_80.y);
            metal::float3 _e1608 = c_23;
            c_23 = _e1608 * (1.0 - (tide * 0.47));
            if ((p_80.y < 5.9) && (dist_19 < 740.0)) {
                float beach = 1.0 - metal::smoothstep(1.9, 5.9, p_80.y);
                metal::float2 _e1624 = rotate(p_80.xz, 0.61);
                metal::float2 dunes = _e1624 * metal::float2(0.57, 2.29);
                float _e1635 = noise(dunes * 0.077, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07 * _e1506)) + (_e1635 * 6.42));
                float _e1643 = noise(p_80.xz * 7.25, noise_tex, repeat_samp);
                float close = 1.0 - metal::smoothstep(0.08, 0.41, footprint_1);
                float grain_4 = ((0.28 * (_e1643 - 0.5)) - (0.33 * metal::smoothstep(0.83, 0.97, _e1643))) * close;
                float line_1 = 0.16 * metal::smoothstep(0.66, 0.81, _e1502);
                metal::float3 _e1683 = c_23;
                c_23 = _e1683 * (1.0 + ((beach * ((((0.064 * dune) + grain_4) + (0.14 * (_e1506 - 0.5))) - line_1)) * (1.0 - metal::smoothstep(430.0, 740.0, dist_19))));
                metal::float3 _e1691 = c_23;
                c_23 = _e1691 + ((metal::float3(0.004, 0.012, 0.02) * beach) * tide);
            }
            float _e1696 = n_28.y;
            float flats = (metal::smoothstep(0.68, 0.95, _e1696) * metal::smoothstep(2.0, 8.0, p_80.y)) * (1.0 - metal::smoothstep(670.0, 1010.0, p_80.y));
            metal::float2 _e1712 = rotate(p_80.xz, 0.417);
            float _e1719 = noise((_e1712 * metal::float2(0.064, 0.48)) + metal::float2(_e1379), noise_tex, repeat_samp);
            float _e1726 = noise((_e1712 * 0.109) + metal::float2(_e1506 * 0.24), noise_tex, repeat_samp);
            float _e1731 = noise(_e1712 * metal::float2(0.61, 1.31), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43, 0.8, ((0.41 * _e1191) + (0.35 * _e1726)) + (0.24 * _e1506));
            metal::float3 turf = metal::mix(metal::float3(0.041, 0.088, 0.034), metal::float3(0.252, 0.2, 0.091), fieldWear);
            metal::float3 _e1752 = c_23;
            c_23 = metal::mix(_e1752, turf, (0.42 * flats) * (1.0 - (0.72 * grove)));
            metal::float3 _e1790 = c_23;
            c_23 = _e1790 * (1.0 + (flats * (((0.34 * (_e1726 - 0.5)) + ((0.23 * (_e1719 - 0.5)) * (1.0 - metal::smoothstep(0.6, 2.2, footprint_1)))) + ((0.24 * (_e1731 - 0.5)) * (1.0 - metal::smoothstep(0.18, 0.8, footprint_1))))));
            metal::float3 _e1792 = street_contact(p_80, dist_19, blocks, _buffer_sizes);
            metal::float3 _e1793 = c_23;
            metal::float3 _e1794 = n_28;
            metal::float3 _e1795 = neighbourhood(_e1793, p_80, footprint_1, _e1794, noise_tex, repeat_samp);
            c_23 = _e1795;
            float _e1799 = n_28.y;
            float lotMask = metal::smoothstep(0.87, 0.98, _e1799) * metal::smoothstep(1.3, 3.5, p_80.y);
            metal::float3 _e1806 = c_23;
            c_23 = metal::mix(_e1806, metal::float3(0.029, 0.086, 0.024) * (0.66 + (0.72 * _e1726)), (_e1792.z * lotMask) * 0.93);
            if (_e1792.y > 0.0) {
                metal::float2 slab_2 = p_80.xz / metal::float2(3.6);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::float2(0.5)) * 3.6;
                float cut_2 = (1.0 - metal::smoothstep(0.009, 0.024 + (footprint_1 * 0.45), metal::min(joint_6.x, joint_6.y))) * (1.0 - metal::smoothstep(0.05, 0.47, footprint_1));
                float _e1860 = noise(metal::floor(slab_2 + metal::float2(0.5)), noise_tex, repeat_samp);
                metal::float3 cement = metal::float3(0.272, 0.264, 0.244) * (((0.73 + (0.18 * _e1860)) + (0.32 * _e1731)) - (0.29 * cut_2));
                metal::float3 _e1872 = c_23;
                c_23 = metal::mix(_e1872, cement, _e1792.y * lotMask);
            }
            metal::float3 _e1876 = c_23;
            metal::float3 _e1877 = city_floor(_e1876, p_80, footprint_1, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
            c_23 = _e1877 * _e1792.x;
            metal::float3 _e1880 = c_23;
            metal::float3 _e1881 = n_28;
            metal::float3 _e1882 = resort_sand(_e1880, p_80, _e1881, noise_tex, repeat_samp);
            c_23 = _e1882;
            metal::float3 _e1883 = c_23;
            metal::float4 _e1888 = g.pavement.inner[0];
            float _e1894 = noise(p_80.xz * 0.84, noise_tex, repeat_samp);
            metal::float3 _e1895 = runway(_e1883, p_80.xz - _e1888.xy, _e1894, dist_19, footprint_1, g, noise_tex, repeat_samp);
            c_23 = _e1895;
            if (dist_19 < 380.0) {
                float _e1901 = noise(p_80.xz * 3.31, noise_tex, repeat_samp);
                metal::float3 _e1906 = c_23;
                c_23 = _e1906 * (0.92 + (_e1901 * 0.16));
            }
            if ((dist_19 > 2170.0) && !(airport_2)) {
                metal::float3 _e1912 = c_23;
                metal::float3 _e1913 = n_28;
                float _e1914 = vis_3;
                metal::float3 _e1919 = land_radiance(_e1912, p_80, _e1913, dist_19, light_5 * _e1914, s_23.part, s_23.paint.xyz, g, height_tex);
                metal::float3 _e1921 = fog(_e1919, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1922 = tonemap(_e1921);
                if (dist_19 <= 3290.0) {
                    return _e1922;
                }
                float _e1925 = city_1;
                TerrainShare _e1926 = share_2;
                metal::float4 _e1927 = hills_lit(s_23, _e1925, footprint_1, _e1926, g, noise_tex, repeat_samp, grove_atlas, twilight_map, shadow_sampler, sky_volume, vessel_depth, ridge_mask, nativeScene, surfaceColors, blocks, _buffer_sizes);
                return metal::mix(_e1922, _e1927, metal::smoothstep(3290.0, 5180.0, dist_19));
            }
        } else {
            if (s_23.part >= 90.0) {
                metal::float4 _e1938 = g.eye;
                metal::float3 _e1942 = n_28;
                metal::float3 _e1944 = sky_from(p_80, metal::reflect(metal::normalize(s_23.p - _e1938.xyz), _e1942), g, noise_tex, repeat_samp, twilight_map);
                if (s_23.paint.w == 4.0) {
                    metal::float3 _e1949 = c_23;
                    metal::float3 _e1953 = fog(_e1949 * 2.5, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                    metal::float4 _e1954 = tonemap(_e1953);
                    return _e1954;
                }
                if (s_23.paint.w == 3.0) {
                    metal::float3 _e1959 = c_23;
                    c_23 = (0.42 * _e1959) + (0.61 * _e1944);
                }
                if (s_23.paint.w == 2.0) {
                    metal::float3 _e1969 = c_23;
                    c_23 = metal::mix(_e1969, _e1944, 0.29);
                }
                metal::float4 _e1975 = g.eye;
                metal::float3 _e1979 = n_28;
                metal::float3 glint = metal::reflect(metal::normalize(s_23.p - _e1975.xyz), _e1979);
                metal::float4 _e1984 = g.eye;
                metal::float3 _e1988 = n_28;
                float facing_1 = 1.0 - metal::abs(metal::dot(metal::normalize(s_23.p - _e1984.xyz), _e1988));
                metal::float4 _e1995 = g.sun;
                float _e1998 = sat(metal::dot(glint, _e1995.xyz));
                float _e2003 = vis_3;
                float coat_1 = (metal::pow(_e1998, 93.0) * 0.79) * _e2003;
                metal::float3 _e2005 = c_23;
                metal::float3 _e2013 = sunColor(g);
                c_23 = metal::mix(_e2005, _e1944, 0.037 + (((0.137 * facing_1) * facing_1) * facing_1)) + (coat_1 * _e2013);
                float _e2019 = noise(p_80.xz * 3.7, noise_tex, repeat_samp);
                metal::float3 _e2024 = c_23;
                c_23 = _e2024 * (0.965 + (0.062 * _e2019));
            } else {
                if (s_23.part == 88.0) {
                    metal::float4 _e2032 = g.eye;
                    metal::float3 v_35 = metal::normalize(s_23.p - _e2032.xyz);
                    metal::float3 _e2036 = n_28;
                    metal::float3 _e2038 = sky_from(p_80, metal::reflect(v_35, _e2036), g, noise_tex, repeat_samp, twilight_map);
                    float _e2040 = c_23.z;
                    float _e2042 = c_23.x;
                    if (_e2040 > (_e2042 + 0.06)) {
                        metal::float3 _e2046 = n_28;
                        float _e2051 = sat(1.0 - metal::abs(metal::dot(v_35, _e2046)));
                        float tint_5 = 0.24 + (0.53 * metal::pow(_e2051, 4.0));
                        float band_4 = 1.0 - metal::smoothstep(0.06, 0.23, metal::abs(metal::fract((p_80.x + p_80.z) * 0.72) - 0.5));
                        metal::float3 _e2072 = c_23;
                        c_23 = metal::mix(_e2072, _e2038, tint_5) * (0.77 + (0.24 * band_4));
                    } else {
                        metal::float3 _e2081 = c_23;
                        c_23 = _e2081 + (0.071 * _e2038);
                    }
                } else {
                    if (s_23.part == 87.0) {
                        metal::float4 _e2089 = g.eye;
                        metal::float3 _e2093 = n_28;
                        float _e2096 = sat(metal::abs(metal::dot(metal::normalize(s_23.p - _e2089.xyz), _e2093)));
                        float rim_5 = metal::pow(1.0 - _e2096, 3.0);
                        metal::float3 _e2103 = horizon(g);
                        metal::float3 _e2105 = c_23;
                        c_23 = _e2105 + ((0.13 * rim_5) * _e2103);
                    } else {
                        if (s_23.part == 86.0) {
                            float shelf_1 = s_23.paint.w;
                            float _e2118 = noise3_((p_80 * 0.416) + metal::float3(shelf_1 * 5.0), noise_tex, repeat_samp);
                            float _e2126 = noise3_((p_80 * metal::float3(0.95, 3.0, 1.4)) + metal::float3(_e2118), noise_tex, repeat_samp);
                            float _e2129 = noise3_(p_80 * 5.1, noise_tex, repeat_samp);
                            float _e2133 = n_28.y;
                            float _e2134 = sat(_e2133);
                            float moss = metal::smoothstep(0.63, 0.98, _e2126 + (0.25 * _e2134)) * metal::smoothstep(0.67, 1.7, p_80.y);
                            metal::float3 _e2145 = surface_swell(p_80.xz, g);
                            float _e2154 = noise(p_80.xz * 0.71, noise_tex, repeat_samp);
                            float waterline = ((_e2145.x * 0.36) + 0.63) + (0.32 * _e2154);
                            float damp = 1.0 - metal::smoothstep(waterline - 0.19, waterline + 0.55, p_80.y);
                            metal::float3 lichen = metal::float3(0.203, 0.227, 0.06) * (0.56 + (0.51 * _e2129));
                            float mica = ((0.66 + (0.38 * _e2118)) + (0.35 * (_e2126 - 0.5))) + (0.17 * _e2129);
                            metal::float3 _e2187 = c_23;
                            c_23 = metal::mix(_e2187 * mica, lichen, moss * 0.49);
                            metal::float4 _e2195 = g.eye;
                            metal::float3 _e2199 = n_28;
                            metal::float4 _e2203 = g.sun;
                            float _e2206 = sat(metal::dot(metal::reflect(metal::normalize(s_23.p - _e2195.xyz), _e2199), _e2203.xyz));
                            float spec = metal::pow(_e2206, 57.0);
                            metal::float3 _e2209 = c_23;
                            metal::float3 _e2210 = c_23;
                            metal::float3 _e2218 = sunColor(g);
                            float _e2222 = vis_3;
                            c_23 = metal::mix(_e2209, ((_e2210 * 0.54) + metal::float3(0.01, 0.026, 0.026)) + (((_e2218 * 0.37) * spec) * _e2222), damp);
                        } else {
                            if (s_23.part == 85.0) {
                                metal::float2 line_2 = metal::float2(metal::dot(p_80.xz, metal::float2(0.487, 0.81)), p_80.y);
                                float wood_2 = 1.0 - metal::smoothstep(0.005, 0.028 + footprint_1, metal::abs(metal::fract(line_2.y * 6.0) - 0.5));
                                float _e2256 = noise(metal::float2(line_2.x * 1.45, line_2.y * 22.0), noise_tex, repeat_samp);
                                float _e2260 = noise(p_80.xz * 0.33, noise_tex, repeat_samp);
                                metal::float3 _e2277 = c_23;
                                c_23 = _e2277 * (((0.76 + (0.26 * _e2260)) + (0.22 * _e2256)) - ((0.23 * wood_2) * (1.0 - metal::smoothstep(0.021, 0.22, footprint_1))));
                                float _e2280 = n_28.y;
                                if ((_e2280 > 0.87) && (p_80.x < -7800.0)) {
                                    metal::float2 boards = metal::float2(p_80.x, p_80.z) * metal::float2(0.415, 4.7);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::float2(0.5));
                                    float _e2303 = curb_line(gaps.y, 0.063, footprint_1 * 4.7);
                                    float _e2305 = noise(metal::floor(boards), noise_tex, repeat_samp);
                                    metal::float3 _e2313 = c_23;
                                    c_23 = _e2313 * ((0.819 + (0.3 * _e2305)) - (0.23 * _e2303));
                                }
                            } else {
                                if (s_23.part == 3.5) {
                                    if (s_23.paint.w == 51.0) {
                                        float d_19 = metal::length(p_80.xz - metal::float2(2462.0, -3302.0));
                                        float _e2333 = g.eye.w;
                                        float _e2340 = noise(p_80.xz * 0.77, noise_tex, repeat_samp);
                                        float ripple_2 = metal::sin(((d_19 * 3.1) - (_e2333 * 3.8)) + (_e2340 * 5.0));
                                        metal::float3 _e2345 = c_23;
                                        metal::float3 _e2360 = fog((_e2345 * (0.86 + (0.18 * ripple_2))) + (metal::float3(0.11) * metal::pow(metal::max(0.0, ripple_2), 9.0)), s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2361 = tonemap(_e2360);
                                        return _e2361;
                                    }
                                    if (s_23.paint.w == 52.0) {
                                        float _e2371 = g.eye.w;
                                        float _e2378 = noise3_((p_80 * 0.93) - metal::float3(0.0, 4.1 * _e2371, 0.0), noise_tex, repeat_samp);
                                        metal::float3 _e2379 = c_23;
                                        metal::float3 _e2386 = fog(_e2379 * (0.55 + (1.1 * _e2378)), s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2387 = tonemap(_e2386);
                                        return _e2387;
                                    }
                                    if ((s_23.paint.w == 47.0) || (s_23.paint.w == 53.0)) {
                                        metal::float3 _e2397 = c_23;
                                        float _e2405 = g.sun.w;
                                        metal::float3 _e2410 = fog(_e2397 * metal::mix(4.2, 0.79, metal::smoothstep(0.24, 0.79, _e2405)), s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2411 = tonemap(_e2410);
                                        return _e2411;
                                    }
                                    if (s_23.paint.w == 49.0) {
                                        metal::float4 _e2419 = g.eye;
                                        metal::float3 _e2423 = n_28;
                                        metal::float3 ray_12 = metal::reflect(metal::normalize(s_23.p - _e2419.xyz), _e2423);
                                        metal::float3 _e2425 = sky_from(p_80, ray_12, g, noise_tex, repeat_samp, twilight_map);
                                        metal::float3 soft = (_e2425 * 0.092) + metal::float3(0.008, 0.012, 0.018);
                                        metal::float3 _e2433 = c_23;
                                        float _e2435 = n_28.y;
                                        float _e2436 = sat(_e2435);
                                        metal::float3 _e2444 = fog(soft + (_e2433 * (0.34 + (0.12 * _e2436))), s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2445 = tonemap(_e2444);
                                        return _e2445;
                                    }
                                    float material_1 = metal::rint(s_23.paint.w);
                                    if ((material_1 >= 54.0) && (material_1 <= 60.0)) {
                                        metal::float3 _e2454 = c_23;
                                        metal::float3 _e2455 = n_28;
                                        float _e2456 = vis_3;
                                        metal::float3 _e2458 = kovik_surface(material_1, _e2454, p_80, _e2455, dist_19, footprint_1, light_5 * _e2456, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
                                        metal::float3 _e2460 = fog(_e2458, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2461 = tonemap(_e2460);
                                        return _e2461;
                                    }
                                    if (((material_1 == 32.0) || (material_1 == 37.0)) || (material_1 == 63.0)) {
                                        metal::float3 _e2470 = n_28;
                                        metal::float3 _e2471 = c_23;
                                        float _e2472 = vis_3;
                                        metal::float3 _e2476 = facade_glass(p_80, _e2470, _e2471, light_5 * _e2472, footprint_1, material_1 == 37.0, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
                                        metal::float3 _e2478 = fog(_e2476, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2479 = tonemap(_e2478);
                                        return _e2479;
                                    }
                                    if (((s_23.paint.w >= 38.0) && (s_23.paint.w <= 45.0)) || (material_1 == 64.0)) {
                                        metal::float3 _e2498 = c_23;
                                        metal::float3 _e2499 = n_28;
                                        metal::float3 _e2500 = wall_finish((material_1 == 64.0) ? 39.0 : s_23.paint.w, _e2498, p_80, _e2499, footprint_1, noise_tex, repeat_samp);
                                        metal::float3 _e2501 = n_28;
                                        float _e2502 = vis_3;
                                        metal::float3 _e2505 = c_23;
                                        metal::float3 _e2506 = land_radiance(_e2500, p_80, _e2501, dist_19, light_5 * _e2502, s_23.part, _e2505, g, height_tex);
                                        metal::float3 _e2515 = fog(_e2506 * (1.0 - (0.18 * s_23.occlusion.y)), s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2516 = tonemap(_e2515);
                                        return _e2516;
                                    }
                                    if (((s_23.paint.w == 33.0) || (s_23.paint.w == 34.0)) || (s_23.paint.w == 35.0)) {
                                        bool metal_ = s_23.paint.w == 33.0;
                                        metal::float4 _e2538 = g.eye;
                                        metal::float3 view_1 = metal::normalize(s_23.p - _e2538.xyz);
                                        metal::float3 _e2542 = n_28;
                                        metal::float3 ray_13 = metal::reflect(view_1, _e2542);
                                        metal::float3 _e2544 = n_28;
                                        float _e2547 = sat(metal::abs(metal::dot(view_1, _e2544)));
                                        metal::float4 _e2550 = g.sun;
                                        float _e2553 = sat(metal::dot(ray_13, _e2550.xyz));
                                        metal::float3 _e2556 = n_28;
                                        metal::float4 _e2559 = g.sun;
                                        float _e2562 = sat(metal::dot(_e2556, _e2559.xyz));
                                        float glint_1 = metal::pow(_e2553, 68.0) * _e2562;
                                        float rim_6 = 0.046 + (0.34 * metal::pow(1.0 - _e2547, 4.0));
                                        metal::float3 _e2572 = c_23;
                                        metal::float3 _e2573 = n_28;
                                        float _e2574 = vis_3;
                                        metal::float3 _e2577 = c_23;
                                        metal::float3 _e2578 = land_radiance(_e2572, p_80, _e2573, dist_19, light_5 * _e2574, s_23.part, _e2577, g, height_tex);
                                        finish = _e2578;
                                        if (metal_) {
                                            float _e2591 = sat(ray_13.y + 0.28);
                                            float _e2597 = g.sun.w;
                                            metal::float3 _e2599 = finish;
                                            finish = _e2599 + ((metal::mix(metal::float3(0.076, 0.066, 0.054), metal::float3(0.38, 0.46, 0.52), _e2591) * rim_6) * _e2597);
                                            metal::float3 _e2601 = sunColor(g);
                                            float _e2604 = vis_3;
                                            metal::float3 _e2608 = finish;
                                            finish = _e2608 + ((((_e2601 * glint_1) * light_5) * _e2604) * 0.44);
                                        } else {
                                            if (s_23.paint.w == 35.0) {
                                                float _e2622 = noise((p_80.xz * 2.4) + metal::float2(p_80.y * 1.8), noise_tex, repeat_samp);
                                                metal::float3 _e2627 = finish;
                                                finish = _e2627 * (0.71 + (0.48 * _e2622));
                                            } else {
                                                metal::float3 _e2630 = finish;
                                                finish = _e2630 * 0.78;
                                            }
                                        }
                                        metal::float3 _e2632 = finish;
                                        metal::float3 _e2634 = fog(_e2632, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2635 = tonemap(_e2634);
                                        return _e2635;
                                    }
                                    metal::float3 _e2637 = n_28;
                                    float _e2638 = vis_3;
                                    metal::float3 _e2640 = district_paving(s_23.paint, p_80, footprint_1, _e2637, light_5 * _e2638, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
                                    c_23 = _e2640;
                                    if ((((s_23.paint.w >= 24.0) && (s_23.paint.w <= 28.0)) || (s_23.paint.w == 46.0)) || (s_23.paint.w == 48.0)) {
                                        metal::float3 _e2660 = street_contact(p_80, dist_19, blocks, _buffer_sizes);
                                        metal::float3 _e2662 = c_23;
                                        c_23 = _e2662 * _e2660.x;
                                    }
                                    float _e2670 = n_28.y;
                                    if ((((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(_e2670) < 0.58)) || (s_23.paint.w == 31.0)) {
                                        metal::float3 _e2680 = c_23;
                                        metal::float3 _e2682 = fog(_e2680, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        metal::float4 _e2683 = tonemap(_e2682);
                                        return _e2683;
                                    }
                                } else {
                                    float _e2688 = n_28.y;
                                    if ((s_23.part < 1.5) && (_e2688 < 0.7)) {
                                        float k_10 = s_23.paint.w;
                                        float _e2696 = n_28.z;
                                        float _e2698 = n_28.x;
                                        metal::float2 uv_26 = metal::float2(metal::dot(p_80.xz, metal::normalize(metal::float2(_e2696, -(_e2698)) + metal::float2(0.00001))) * (0.254 + (0.09 * k_10)), p_80.y * 0.292);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::float2(0.5));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127, 0.003, 0.35);
                                        metal::float2 mask_5 = metal::float2(1.0) - metal::smoothstep(metal::float2(0.416, 0.32) - metal::float2(radius_4), metal::float2(0.416, 0.32) + metal::float2(radius_4), brick_1);
                                        float blur_2 = metal::smoothstep(0.92, 4.3, footprint_1);
                                        float glazing_1 = (k_10 > 0.69) ? 0.39 : 0.73;
                                        float window_1 = metal::mix(mask_5.x * mask_5.y, glazing_1, blur_2);
                                        metal::float4 _e2754 = g.eye;
                                        metal::float3 view_2 = metal::normalize(s_23.p - _e2754.xyz);
                                        metal::float3 _e2758 = n_28;
                                        metal::float3 paneRay = metal::reflect(view_2, _e2758);
                                        if (window_1 > 0.0) {
                                            metal::float3 _e2765 = n_28;
                                            float _e2766 = vis_3;
                                            metal::float3 _e2768 = n_28;
                                            metal::float4 _e2771 = g.sun;
                                            float _e2774 = sat(metal::dot(_e2768, _e2771.xyz));
                                            metal::float3 _e2776 = window_sky(p_80, paneRay, (light_5 * _e2766) * _e2774, g, noise_tex, repeat_samp, twilight_map);
                                            metal::float3 _e2777 = city_reflection(p_80, _e2765, paneRay, footprint_1, _e2776, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
                                            reflectedSky = _e2777;
                                        }
                                        metal::float3 _e2782 = reflectedSky;
                                        float _e2790 = noise(metal::floor(uv_26), noise_tex, repeat_samp);
                                        metal::float3 paneColor = (metal::float3(0.022, 0.052, 0.079) + (_e2782 * (0.086 + (0.11 * k_10)))) + metal::float3(0.082 * metal::mix(_e2790, 0.5, blur_2));
                                        float stripe_1 = 1.0 - metal::smoothstep(0.19, 0.22, metal::abs(metal::fract((p_80.y * 0.028) + k_10) - 0.5));
                                        metal::float3 _e2810 = c_23;
                                        c_23 = (metal::mix(_e2810, paneColor, window_1) * (0.8 + (0.2 * metal::smoothstep(8.0, 62.0, p_80.y)))) * (1.0 - (0.153 * stripe_1));
                                        if (k_10 < 0.21) {
                                            metal::float3 _e2832 = c_23;
                                            c_23 = _e2832 * metal::float3(1.38, 0.88, 0.71);
                                        }
                                    } else {
                                        if (s_23.part == 1.0) {
                                            float _e2838 = slab_finish(p_80.xz, footprint_1, noise_tex, repeat_samp);
                                            metal::float3 _e2839 = c_23;
                                            c_23 = _e2839 * _e2838;
                                            if (((p_80.z < 8300.0) && (p_80.z > 4200.0)) && (metal::abs(p_80.x - 1010.0) < 506.0)) {
                                                float _e2858 = noise(p_80.xz * 0.49, noise_tex, repeat_samp);
                                                float _e2863 = noise(metal::floor(p_80.xz * 0.25), noise_tex, repeat_samp);
                                                float stains = metal::smoothstep(0.57, 0.84, (_e2858 * 0.61) + (_e2863 * 0.39));
                                                float tire_1 = metal::length((p_80.xz - metal::float2(1316.0, 6436.0)) * metal::float2(0.92, 1.0));
                                                float _e2888 = curb_line(metal::abs(tire_1 - 26.0) - 0.98, 0.171, footprint_1);
                                                float turn = _e2888 * (1.0 - metal::smoothstep(0.19, 1.06, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0, 27.0, metal::length((p_80.xz - metal::float2(1314.5, 6425.0)) * metal::float2(0.77, 1.45)));
                                                metal::float3 _e2923 = c_23;
                                                c_23 = _e2923 * ((((0.938 + (0.118 * _e2863)) - (0.235 * stains)) - (0.175 * turn)) * (0.76 + (0.24 * apron_ao)));
                                            }
                                        } else {
                                            if (s_23.part == 8.0) {
                                                metal::float2 plane = metal::float2(p_80.x + p_80.z, p_80.y);
                                                metal::float2 pane = metal::fract(plane * metal::float2(0.374, 0.323));
                                                float edge_13 = metal::min(metal::abs(pane.x - 0.5), metal::abs(pane.y - 0.5));
                                                float trim = (1.0 - metal::smoothstep(0.012, 0.043, edge_13)) * (1.0 - metal::smoothstep(0.43, 1.7, footprint_1));
                                                metal::float3 _e2958 = n_28;
                                                metal::float3 _e2959 = c_23;
                                                float _e2960 = vis_3;
                                                metal::float3 _e2963 = facade_glass(p_80, _e2958, _e2959, light_5 * _e2960, footprint_1, false, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
                                                metal::float4 _e2967 = g.eye;
                                                metal::float3 ray_14 = metal::normalize(s_23.p - _e2967.xyz);
                                                metal::float3 _e2971 = n_28;
                                                float _e2974 = sat(metal::abs(metal::dot(ray_14, _e2971)));
                                                float oblique = 1.0 - _e2974;
                                                metal::float2 parallax = plane - (metal::float2(ray_14.x + ray_14.z, ray_14.y) * 1.46);
                                                metal::float2 room_1 = metal::floor(parallax * metal::float2(0.078, 0.233));
                                                float _e2995 = noise(room_1 + metal::float2(1.7), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27, 0.76, _e2995);
                                                float shade_7 = metal::fract(parallax.y * 0.233);
                                                metal::float3 inside = metal::mix(metal::float3(0.022, 0.044, 0.058), metal::float3(0.198, 0.161, 0.12), blinds) * (0.51 + (0.47 * shade_7));
                                                float _e3021 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82, 0.965, shade_7) * (0.16 + (0.84 * (1.0 - _e3021)));
                                                c_23 = metal::mix(inside + (metal::float3(0.63, 0.415, 0.179) * lamps_1), _e2963, 0.64 + (0.36 * oblique));
                                                metal::float3 _e3040 = c_23;
                                                c_23 = metal::mix(_e3040, metal::float3(0.174, 0.219, 0.241), trim);
                                                metal::float3 _e3046 = c_23;
                                                metal::float3 _e3048 = fog(_e3046, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e3049 = tonemap(_e3048);
                                                return _e3049;
                                            } else {
                                                if (s_23.part == 9.0) {
                                                    float corrugation = metal::cos((p_80.x + p_80.z) * 15.6) * (1.0 - metal::smoothstep(0.125, 0.46, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_80.y * 0.338) - 0.5);
                                                    float _e3081 = noise(metal::float2((p_80.x + p_80.z) * 0.45, p_80.y * 0.04), noise_tex, repeat_samp);
                                                    float _e3088 = noise(p_80.xz * 0.39, noise_tex, repeat_samp);
                                                    float runoff = metal::smoothstep(0.62, 0.91, _e3081) * (0.19 + (0.18 * _e3088));
                                                    metal::float3 _e3117 = c_23;
                                                    c_23 = _e3117 * (((1.0 - runoff) * (0.95 + (0.076 * corrugation))) * (1.0 - ((0.205 * (1.0 - metal::smoothstep(0.012, 0.037, reveal))) * (1.0 - metal::smoothstep(0.32, 2.0, footprint_1)))));
                                                } else {
                                                    if (s_23.part == 4.0) {
                                                        float _e3125 = g.sun.w;
                                                        metal::float3 _e3136 = fog((1.71 + (0.99 * (1.0 - _e3125))) * s_23.paint.xyz, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                        metal::float4 _e3137 = tonemap(_e3136);
                                                        return _e3137;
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
        float _e3141 = gear_contact(s_23.p, g);
        contact_1 = _e3141;
    }
    metal::float3 _e3142 = c_23;
    metal::float3 _e3143 = n_28;
    float _e3144 = vis_3;
    float _e3149 = jet_1;
    float _e3150 = contact_1;
    metal::float3 _e3151 = ground_radiance(_e3142, p_80, _e3143, dist_19, light_5 * _e3144, s_23.part, s_23.paint.xyz, _e3149, _e3150, g, height_tex);
    metal::float3 lit_9 = _e3151 * (1.0 - (0.18 * (base_5 ? 0.0 : s_23.occlusion.y)));
    metal::float3 _e3162 = fog(lit_9, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3163 = tonemap(_e3162);
    return _e3163;
}

float swell_fade(
    float dist_15
) {
    return 1.0 - metal::smoothstep(690.0, 1008.0, dist_15);
}

float swell_depth(
    float depth_2,
    constant Globals& g
) {
    bool _e4 = period_has(PERIOD_STRONG_WAVES, g);
    return metal::mix(_e4 ? 0.26 : 0.15, 1.0, metal::smoothstep(-0.8, 7.0, depth_2));
}

metal::float3 ocean(
    metal::float2 p_69,
    float dist_16,
    constant Globals& g
) {
    if (dist_16 >= 1008.0) {
        return metal::float3(0.0);
    }
    metal::float3 _e6 = surface_swell(p_69, g);
    float _e7 = swell_fade(dist_16);
    return _e6 * _e7;
}

float grid_axis(
    float v_18
) {
    return v_18 * (65.0 + ((v_18 * v_18) * (850.0 + ((((v_18 * v_18) * v_18) * v_18) * 35000.0))));
}

metal::float3 car_rot(
    metal::float4 q_10,
    metal::float3 v_19
) {
    return v_19 + (2.0 * metal::cross(q_10.xyz, metal::cross(q_10.xyz, v_19) + (q_10.w * v_19)));
}

Particle billboard(
    metal::float3 center_3,
    metal::float2 uv_5,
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
    metal::float2 _e30 = rotate(uv_5 * sz, angle);
    float _e34 = g.size.y;
    float _e38 = g.size.x;
    metal::float2 off = (_e30 * metal::float2(_e34 / _e38, 1.0)) * k_11;
    return Particle {a_23 + metal::float4(off, 0.0, 0.0), uv_5, {}, tint_4, brush};
}

Particle shore_spray(
    TrailIn v_20,
    uint vid_5,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float id_6 = static_cast<float>(vid_5 / 6u);
    float lake_3 = v_20.flow.x;
    metal::float2 axis_3 = v_20.track.xy;
    metal::float2 along_2 = metal::float2(-(axis_3.y), axis_3.x);
    float seed_3 = metal::dot(v_20.track.zw, metal::float2(0.41, 0.37)) + (id_6 * 0.91);
    float _e22 = hash(seed_3);
    float _e25 = hash(seed_3 + 4.2);
    float _e28 = hash(seed_3 + 7.4);
    float k_12 = metal::mix(1.0, 0.6, lake_3);
    metal::float2 lateral_3 = along_2 * ((_e22 - 0.5) * 15.0);
    metal::float2 pos_5 = v_20.track.zw + lateral_3;
    float _e43 = g.eye.w;
    float _e44 = wash_phase(pos_5, _e43, lake_3, noise_tex, repeat_samp);
    float t_11 = metal::fract((_e44 - 0.45) - (0.08 * _e25)) / metal::mix(0.294, 0.412, lake_3);
    float speed = ((2.8 + (3.2 * _e25)) * k_12) * (0.69 + (0.31 * v_20.flow.y));
    bool foglet = id_6 < 17.0;
    float y_10 = 0.06 + ((t_11 * (speed - (4.905 * t_11))) * (foglet ? 0.55 : 1.0));
    metal::float2 offset_6 = (lateral_3 + (axis_3 * (((t_11 * (1.9 + (2.8 * _e28))) - 2.8) * k_12))) + (along_2 * (((_e22 - 0.5) * 1.6) * t_11));
    metal::float3 p_81 = v_20.anchor.xyz + metal::float3(offset_6.x, y_10, offset_6.y);
    metal::float4 _e104 = g.eye;
    float range_2 = metal::length(p_81 - _e104.xyz);
    float fade_4 = (metal::smoothstep(0.0, 0.095, t_11) * (1.0 - metal::smoothstep(0.54, 1.0, (t_11 * 5.2) / speed))) * (1.0 - metal::smoothstep(44.0, 128.0, range_2));
    metal::float2 size = (foglet ? (metal::float2(1.53, 0.48) * ((0.86 + _e28) + t_11)) : (metal::float2(0.027, 0.056) * (0.5 + _e28))) * k_12;
    float alpha_6 = fade_4 * (foglet ? 0.27 : 0.89);
    float _e158 = sat((y_10 * 0.54) + (0.21 * _e25));
    bool _e163 = no_direct_sun(g);
    bool _e164 = at_night(g);
    float _e168 = water_light((_e163 && !(_e164)) ? 0.0 : v_20.flow.z);
    metal::float3 tint_6 = metal::mix(metal::float3(0.48, 0.39, 0.59), metal::float3(0.98, 0.74, 0.7), _e158) * metal::sqrt(_e168);
    metal::float2 _e173 = corner(vid_5 % 6u);
    Particle _e188 = billboard(p_81, _e173, (alpha_6 > 0.001) ? size : metal::float2(0.0), (_e22 - 0.5) * 0.5, metal::float4(tint_6, alpha_6), metal::float2(foglet ? 1.0 : 0.0, seed_3), g);
    return _e188;
}

metal::float3 flame_extent(
    constant Globals& g
) {
    float _e3 = g.power.z;
    return metal::float3(1.14, 0.85, 0.68 + (3.55 * _e3));
}

Surface deck_vertex(
    metal::float3 p_70,
    metal::float3 n_29,
    metal::float4 paint,
    float part_3,
    constant Globals& g
) {
    metal::float4x4 _e6 = g.body;
    metal::float4 _e9 = g.seat;
    metal::float3 l_5 = (_e6 * metal::float4(p_70 + _e9.xyz, 0.0)).xyz;
    metal::float4x4 _e18 = g.vp;
    metal::float4x4 _e24 = g.body;
    return Surface {_e18 * metal::float4(l_5, 1.0), l_5, (_e24 * metal::float4(n_29, 0.0)).xyz, paint, p_70, part_3, metal::float2(0.0)};
}

float line2_(
    metal::float2 q_11,
    metal::float2 start,
    metal::float2 end,
    float width
) {
    metal::float2 ab = end - start;
    float _e11 = sat(metal::dot(q_11 - start, ab) / metal::max(0.000001, metal::dot(ab, ab)));
    metal::float2 closest_1 = start + (ab * _e11);
    return 1.0 - metal::smoothstep(width * 0.45, width, metal::length(q_11 - closest_1));
}

float readout(
    metal::float2 q_12,
    float value_1,
    int count
) {
    if ((metal::abs(q_12.y) > 0.75) || (metal::abs(q_12.x) > (static_cast<float>(count) * 0.5))) {
        return 0.0;
    }
    float x_7 = (static_cast<float>(count) * 0.5) - q_12.x;
    float _e36 = digit(metal::float2((metal::fract(x_7) * -1.0) + 0.5, q_12.y), static_cast<uint>(metal::rint(metal::abs(value_1)) / metal::pow(10.0, metal::floor(x_7))) % 10u);
    return _e36;
}

float label4_(
    metal::float2 p_71,
    metal::uint4 chars,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> letters
) {
    metal::float2 q_31 = metal::float2((p_71.x / 0.107) + 2.0, 0.5 - (p_71.y / 0.206));
    if ((((q_31.x < 0.0) || (q_31.x >= 4.0)) || (q_31.y < 0.03)) || (q_31.y > 0.97)) {
        return 0.0;
    }
    uint k_13 = chars[static_cast<uint>(q_31.x)] - 32u;
    metal::float2 glyph = metal::float2(static_cast<float>(k_13 % 16u), static_cast<float>(k_13 / 16u));
    metal::float2 uv_27 = metal::float2(0.128 + (metal::fract(q_31.x) * 0.744), q_31.y);
    metal::float4 _e57 = letters.sample(repeat_samp, (glyph + uv_27) / metal::float2(16.0, 6.0), metal::level(0.0));
    return _e57.x;
}

float signed4_(
    metal::float2 p_72,
    float v_21
) {
    float _e6 = readout(p_72 / metal::float2(0.154), v_21, 4);
    metal::float2 local_9 = p_72 + metal::float2(0.4, 0.0);
    float _e19 = line2_(local_9, metal::float2(0.0, -0.047), metal::float2(0.0, 0.047), 0.017);
    float plus = (v_21 >= 0.0) ? _e19 : 0.0;
    float _e30 = line2_(local_9, metal::float2(-0.056, 0.0), metal::float2(0.056, 0.0), 0.017);
    return metal::max(_e6, metal::max(plus, _e30));
}

metal::float3 display(
    metal::float2 u_2,
    float id_4,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> letters
) {
    metal::float3 c_24 = {};
    int j_2 = 0;
    int i_19 = 0;
    int j_3 = 0;
    int i_20 = 0;
    metal::float3 b_10 = metal::float3(0.002, 0.011, 0.024);
    c_24 = b_10;
    float r_13 = metal::length(u_2);
    float box = metal::max(metal::abs(u_2.x), metal::abs(u_2.y));
    metal::float2 grid_2 = metal::abs(metal::fract((u_2 * 4.0) + metal::float2(0.5)) - metal::float2(0.5));
    float _e30 = line2_(u_2, metal::float2(-0.25, 0.0), metal::float2(0.25, 0.0), 0.016);
    float _e38 = line2_(u_2, metal::float2(0.0, 0.1), metal::float2(0.0, -0.093), 0.024);
    float cross = metal::max(_e30, _e38);
    metal::float3 white = metal::float3(0.68, 0.87, 0.92);
    if (id_4 == 11.0) {
        metal::float4 _e48 = g.origin;
        float _e57 = g.page.x;
        float _e64 = g.panel.z;
        metal::float2 _e65 = rotate((metal::float2(u_2.x, -(u_2.y)) * _e57) * 1000.0, _e64);
        metal::float2 map = _e48.xz + _e65;
        float _e67 = bed(map, height_tex);
        float _e72 = bed(map + metal::float2(34.0, -23.0), height_tex);
        float _e78 = sat(0.45 + ((_e72 - _e67) * 0.033));
        float _e89 = sat(_e67 / 1120.0);
        metal::float3 slope_5 = metal::float3(0.024, 0.129, 0.087) + (metal::float3(0.158, 0.083, 0.018) * _e89);
        c_24 = metal::mix(metal::float3(0.004, 0.034, 0.072) + (metal::float3(0.0, 0.034, 0.038) * metal::smoothstep(-35.0, 3.0, _e67)), slope_5 * (0.53 + (0.58 * _e78)), metal::smoothstep(-2.0, 5.0, _e67));
        metal::float3 _e127 = c_24;
        c_24 = _e127 + (metal::float3(0.009, 0.032, 0.035) * (1.0 - metal::smoothstep(0.0, 0.039, metal::min(grid_2.x, grid_2.y))));
        metal::float3 _e140 = c_24;
        c_24 = _e140 + (metal::float3(0.055, 0.155, 0.073) * (1.0 - metal::smoothstep(2.0, 23.0, metal::abs(_e67))));
        metal::float3 _e154 = c_24;
        c_24 = _e154 + ((mint * (1.0 - metal::smoothstep(0.001, 0.012, metal::abs(r_13 - 0.69)))) * 0.37);
        metal::float3 _e168 = c_24;
        c_24 = _e168 + ((cyan * (1.0 - metal::smoothstep(0.003, 0.017, metal::abs(r_13 - 0.35)))) * 0.17);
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
        if (((r_13 > 0.665) && (r_13 < 0.744)) && (metal::abs(metal::fract((angle_3 * 5.729578) + 0.5) - 0.5) < 0.061)) {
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
        if ((id_4 == 12.0) && (_e371 < 0.5)) {
            float _e378 = g.flight.z;
            metal::float2 _e380 = rotate(u_2, -(_e378));
            float _e385 = g.flight.w;
            float v_36 = _e380.y + (_e385 * 1.4);
            c_24 = metal::mix(metal::float3(0.174, 0.071, 0.023), metal::float3(0.014, 0.147, 0.308), metal::smoothstep(-0.011, 0.011, v_36));
            metal::float3 _e408 = c_24;
            c_24 = _e408 + (white * (1.0 - metal::smoothstep(0.002, 0.016, metal::abs(v_36))));
            float mark_1 = metal::abs(metal::fract((v_36 * 5.9) + 0.5) - 0.5);
            if (((metal::abs(_e380.x) < 0.27) && (metal::abs(_e380.x) > 0.068)) && (mark_1 < 0.06)) {
                metal::float3 _e432 = c_24;
                c_24 = _e432 + (white * 0.72);
            }
            if (r_13 > 0.7) {
                c_24 = b_10 + ((cyan * (1.0 - metal::smoothstep(0.004, 0.015, metal::abs(r_13 - 0.73)))) * 0.44);
            }
            float angle_4 = metal::atan2(_e380.x, _e380.y + 0.0001);
            if ((((r_13 > 0.705) && (r_13 < 0.807)) && (metal::abs(angle_4) < 1.64)) && (metal::abs(metal::fract((angle_4 * 5.72958) + 0.5) - 0.5) < 0.065)) {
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
            if (id_4 == 12.0) {
                float _e694 = label4_(u_2 - metal::float2(-0.6, 0.799), metal::uint4(68u, 65u, 84u, 65u), repeat_samp, letters);
                metal::float3 _e696 = c_24;
                c_24 = _e696 + (mint * _e694);
                float _e708 = label4_(u_2 - metal::float2(0.66, 0.799), metal::uint4(65u, 73u, 82u, 32u), repeat_samp, letters);
                metal::float3 _e710 = c_24;
                c_24 = _e710 + (cyan * _e708);
                bool loop_init_13 = true;
                while(true) {
                    if (!loop_init_13) {
                        int _e807 = j_2;
                        j_2 = _e807 + 1;
                    }
                    loop_init_13 = false;
                    int _e714 = j_2;
                    if (_e714 < 4) {
                    } else {
                        break;
                    }
                    {
                        int _e717 = j_2;
                        float y_11 = 0.431 - (0.369 * static_cast<float>(_e717));
                        metal::float2 p_82 = u_2 - metal::float2(-0.61, y_11);
                        type_22 ids = type_22 {metal::uint4(77u, 47u, 83u, 32u), metal::uint4(86u, 47u, 83u, 32u), metal::uint4(82u, 79u, 76u, 76u), metal::uint4(80u, 73u, 84u, 32u)};
                        float _e750 = g.panel.x;
                        float _e754 = g.aero.w;
                        float _e758 = g.flight.z;
                        float _e763 = g.flight.w;
                        metal::float4 v_37 = metal::float4(_e750, _e754, ((_e758) * 57.295779513082322865), ((_e763) * 57.295779513082322865));
                        int _e766 = j_2;
                        float _e768 = label4_(p_82, ids.inner[_e766], repeat_samp, letters);
                        metal::float3 _e770 = c_24;
                        c_24 = _e770 + (white * _e768);
                        int _e774 = j_2;
                        int _e783 = j_2;
                        float _e785 = signed4_(u_2 - metal::float2(0.481, y_11), v_37[_e783]);
                        metal::float3 _e787 = c_24;
                        c_24 = _e787 + ((((_e774 % 2) == 0) ? cyan : mint) * _e785);
                        if ((metal::abs(p_82.y - 0.186) < 0.009) && (metal::abs(u_2.x) < 0.89)) {
                            metal::float3 _e804 = c_24;
                            c_24 = _e804 + metal::float3(0.024840001, 0.16928001, 0.23);
                        }
                    }
                    LOOP_IS_BOUNDED
                }
            } else {
                float _e812 = g.page.z;
                if (_e812 < 0.5) {
                    bool loop_init_14 = true;
                    while(true) {
                        if (!loop_init_14) {
                            int _e937 = i_19;
                            i_19 = _e937 + 1;
                        }
                        loop_init_14 = false;
                        int _e817 = i_19;
                        if (_e817 < 2) {
                        } else {
                            break;
                        }
                        {
                            int _e820 = i_19;
                            metal::float2 offset_8 = metal::float2(-0.46 + (0.92 * static_cast<float>(_e820)), 0.424);
                            metal::float2 p_83 = u_2 - offset_8;
                            float a_24 = (metal::atan2(p_83.x, p_83.y + 0.0001) + 2.45) / 4.9;
                            float circle = 1.0 - metal::smoothstep(0.016, 0.042, metal::abs(metal::length(p_83) - 0.336));
                            float _e850 = g.engine.x;
                            float _e854 = g.engine.y;
                            int _e855 = i_19;
                            float pct = (_e855 == 1) ? _e854 : _e850;
                            if ((a_24 >= 0.0) && (a_24 < 1.0)) {
                                metal::float3 _e878 = c_24;
                                c_24 = _e878 + (metal::mix(metal::float3(0.061), (a_24 > 0.94) ? amber : mint, 1.0 - metal::step(pct * 0.01, a_24)) * circle);
                                if (((metal::length(p_83) > 0.376) && (metal::length(p_83) < 0.426)) && (metal::abs(metal::fract((a_24 * 10.0) + 0.5) - 0.5) < 0.047)) {
                                    metal::float3 _e900 = c_24;
                                    c_24 = _e900 + (white * 0.67);
                                }
                            }
                            float _e906 = readout(p_83 / metal::float2(0.131), pct, 3);
                            metal::float3 _e908 = c_24;
                            c_24 = _e908 + (white * _e906);
                            int _e928 = i_19;
                            float _e932 = label4_((p_83 + metal::float2(-0.057, 0.21)) / metal::float2(0.88), (_e928 == 1) ? metal::uint4(32u, 78u, 50u, 32u) : metal::uint4(32u, 78u, 49u, 32u), repeat_samp, letters);
                            metal::float3 _e934 = c_24;
                            c_24 = _e934 + (cyan * _e932);
                        }
                        LOOP_IS_BOUNDED
                    }
                    bool loop_init_15 = true;
                    while(true) {
                        if (!loop_init_15) {
                            int _e1080 = j_3;
                            j_3 = _e1080 + 1;
                        }
                        loop_init_15 = false;
                        int _e941 = j_3;
                        if (_e941 < 3) {
                        } else {
                            break;
                        }
                        {
                            int _e944 = j_3;
                            float y_12 = -0.21 - (0.292 * static_cast<float>(_e944));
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
                            float _e1034 = label4_(u_2 - metal::float2(-0.67, y_12), ids_1.inner[_e1032], repeat_samp, letters);
                            metal::float3 _e1036 = c_24;
                            c_24 = _e1036 + (white * _e1034);
                            int _e1044 = j_3;
                            int _e1048 = j_3;
                            float _e1052 = readout((u_2 - metal::float2(0.646, y_12)) / metal::float2(0.111), vals[_e1044], (_e1048 == 0) ? 4 : 3);
                            metal::float3 _e1054 = c_24;
                            c_24 = _e1054 + (tint_7 * _e1052);
                            if ((metal::abs(u_2.y - y_12) < 0.035) && (metal::abs(u_2.x + 0.031) < 0.358)) {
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
                    bool loop_init_16 = true;
                    while(true) {
                        if (!loop_init_16) {
                            int _e1245 = i_20;
                            i_20 = _e1245 + 1;
                        }
                        loop_init_16 = false;
                        int _e1128 = i_20;
                        if (_e1128 < 4) {
                        } else {
                            break;
                        }
                        {
                            int _e1131 = i_20;
                            float x_8 = (static_cast<float>(_e1131) - 1.5) * 0.45;
                            metal::float4 capacity = metal::float4(1500.0, 1500.0, 2500.0, 2700.0);
                            int _e1144 = i_20;
                            float _e1146 = g.tanks[_e1144];
                            int _e1147 = i_20;
                            float _e1150 = sat(_e1146 / capacity[_e1147]);
                            if ((metal::abs(u_2.y - 0.133) < 0.4) && (metal::abs(u_2.x - x_8) < 0.12)) {
                                metal::float3 _e1179 = c_24;
                                c_24 = _e1179 + (((u_2.y + 0.267) < (_e1150 * 0.8)) ? ((_e1150 > 0.16) ? mint : amber) : metal::float3(0.031, 0.059, 0.086));
                                if (metal::abs(metal::fract((u_2.y + 0.267) * 6.25) - 0.5) < 0.049) {
                                    metal::float3 _e1193 = c_24;
                                    c_24 = _e1193 * 0.51;
                                }
                            }
                            float _e1204 = readout((u_2 - metal::float2(x_8, -0.431)) / metal::float2(0.104), _e1150 * 100.0, 3);
                            metal::float3 _e1206 = c_24;
                            c_24 = _e1206 + (white * _e1204);
                            int _e1238 = i_20;
                            float _e1240 = label4_((u_2 - metal::float2(x_8 + 0.044, -0.729)) / metal::float2(0.84), type_22 {metal::uint4(32u, 76u, 32u, 32u), metal::uint4(32u, 82u, 32u, 32u), metal::uint4(70u, 87u, 68u, 32u), metal::uint4(65u, 70u, 84u, 32u)}.inner[_e1238], repeat_samp, letters);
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
    metal::float3 p_73,
    constant Globals& g
) {
    metal::float4x4 _e3 = g.body;
    metal::float4 _e7 = g.sun;
    metal::float3 sun_10 = (metal::transpose(_e3) * metal::float4(_e7.xyz, 0.0)).xyz;
    metal::float2 q_32 = p_73.xy + metal::float2(0.0, 0.14);
    float a_25 = metal::dot(sun_10.xy, sun_10.xy);
    float h_13 = metal::dot(q_32, sun_10.xy);
    float t_12 = (-(h_13) + metal::sqrt(metal::max(0.0, (h_13 * h_13) - (a_25 * (metal::dot(q_32, q_32) - 0.378225))))) / metal::max(0.00001, a_25);
    metal::float3 hit_4 = p_73 + (t_12 * sun_10);
    float hoop = hit_4.z - ((hit_4.y + 0.14) * 0.415);
    float soft_1 = 0.008 + (0.014 * t_12);
    float rim_7 = metal::smoothstep(0.016, 0.03 + soft_1, metal::abs(hoop + 0.64)) * metal::smoothstep(0.021, 0.037 + soft_1, metal::abs(hoop - 0.24));
    float vis_4 = metal::smoothstep(-0.116, -0.069, hit_4.y) * metal::smoothstep(0.569, 0.62, metal::length(hit_4.xy + metal::float2(0.0, 0.14)));
    float k_14 = (-0.092 - p_73.y) / metal::max(0.001, sun_10.y);
    metal::float2 hood = metal::abs((p_73.xz + (sun_10.xz * k_14)) - metal::float2(0.0, -0.774)) - metal::float2(0.613, 0.155);
    float mask_6 = ((k_14 > 0.0) && (sun_10.y > 0.001)) ? metal::smoothstep(-0.012, 0.009, metal::max(hood.x, hood.y)) : 1.0;
    return 0.19 + (((0.81 * vis_4) * rim_7) * mask_6);
}

metal::float3 standby(
    metal::float2 p_74,
    bool right,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> letters
) {
    metal::float3 dial = {};
    float r_14 = metal::length(p_74);
    float a_26 = metal::atan2(p_74.x, p_74.y + 0.00001);
    float u_13 = (a_26 + 2.45) / 4.9;
    float _e15 = g.panel.x;
    float _e19 = g.flight.y;
    float value_2 = right ? _e19 : _e15;
    float scale_2 = right ? 10000.0 : 500.0;
    float power_1 = g.page.w;
    metal::float2 _e28 = metal::fwidth(p_74);
    float aa_6 = metal::clamp(metal::length(_e28), 0.012, 0.14);
    metal::float3 light_6 = metal::float3(0.62, 0.83, 0.84) * power_1;
    dial = metal::mix(metal::float3(0.01, 0.026, 0.039), metal::float3(0.001, 0.005, 0.009), metal::smoothstep(0.21, 0.98, r_14));
    float arc = 1.0 - metal::smoothstep(0.009, 0.009 + aa_6, metal::abs(r_14 - 0.912));
    float major = metal::abs(metal::fract((u_13 * 10.0) + 0.5) - 0.5);
    float minor_1 = metal::abs(metal::fract((u_13 * 50.0) + 0.5) - 0.5);
    if ((u_13 >= 0.0) && (u_13 <= 1.0)) {
        float marking = metal::max((1.0 - metal::smoothstep(0.018, 0.019 + aa_6, major)) * metal::smoothstep(0.65, 0.72, r_14), (1.0 - metal::smoothstep(0.06, 0.06 + (aa_6 * 3.0), minor_1)) * metal::smoothstep(0.77, 0.81, r_14));
        metal::float3 _e111 = dial;
        dial = _e111 + ((light_6 * marking) * (1.0 - metal::smoothstep(0.88, 0.935, r_14)));
        metal::float3 _e120 = dial;
        dial = _e120 + ((((u_13 > 0.88) ? amber : cyan) * arc) * power_1);
    }
    float _e132 = readout((p_74 - metal::float2(0.0, -0.423)) / metal::float2(0.161), value_2, right ? 4 : 3);
    metal::uint4 name = right ? metal::uint4(65u, 71u, 76u, 32u) : metal::uint4(32u, 77u, 47u, 83u);
    float _e151 = label4_((p_74 - metal::float2(0.0, 0.39)) / metal::float2(1.12), name, repeat_samp, letters);
    metal::float3 _e154 = dial;
    dial = _e154 + (light_6 * (_e132 + _e151));
    float _e157 = sat(value_2 / scale_2);
    metal::float2 _e162 = rotate(p_74, (_e157 - 0.5) * 4.9);
    metal::float3 _e163 = dial;
    float _e179 = line2_(_e162, metal::float2(0.0, -0.2), metal::float2(0.0, 0.76), 0.029 + (aa_6 * 0.45));
    dial = metal::mix(_e163, metal::float3(1.5, 0.678, 0.0555) * power_1, _e179);
    metal::float3 _e181 = dial;
    dial = metal::mix(_e181, metal::float3(0.26, 0.31, 0.34), 1.0 - metal::smoothstep(0.078, 0.1, r_14));
    metal::float3 _e192 = dial;
    dial = metal::mix(_e192, metal::float3(0.017, 0.027, 0.03), 1.0 - metal::smoothstep(0.047, 0.064, r_14));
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
    metal::float3 p_84 = _e5.xyz + _e9.xyz;
    float jitter_1 = metal::fract(52.982 * metal::fract(metal::dot(in.clip.xy, metal::float2(0.06711056, 0.00583715))));
    float climb = metal::smoothstep(1420.0, 1850.0, p_84.y);
    float _e37 = g.optics.y;
    float steps_1 = (_e37 > 0.5) ? (23.0 + (15.0 * climb)) : (29.0 + (20.0 * climb));
    metal::float2 _e44 = interval(p_84.y, _e2.y, 35600.0);
    metal::float4 _e51 = volume(p_84, _e2, _e44, 0.5 + ((jitter_1 - 0.5) * 0.43), steps_1, g, noise_tex, repeat_samp, twilight_map);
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
    metal::float3 p_85 = _e5.xyz + _e9.xyz;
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
        metal::float2 deck = p_85.xz + ((_e2.xz * metal::max(0.0, 1200.0 - p_85.y)) / metal::float2(metal::max(_e2.y, 0.035)));
        metal::float2 _e86 = marine_drift(g);
        float _e90 = fbm((deck - _e86) * 0.00052, noise_tex, repeat_samp);
        float _e94 = city_halo(deck);
        float haze_5 = ((metal::smoothstep(0.36, 0.72, _e90) * _e94) * metal::smoothstep(0.01, 0.19, _e2.y)) * (1.0 - metal::smoothstep(600.0, 1200.0, p_85.y));
        float _e121 = g.climate.x;
        float _e122 = sat(_e121);
        metal::float3 _e126 = col;
        col = _e126 + (((metal::float3(0.18, 0.24, 0.31) * star) * metal::smoothstep(0.15, 0.44, _e2.y)) * (1.0 - _e122));
        metal::float3 _e133 = col;
        col = _e133 + (metal::float3(0.062349997, 0.033540003, 0.00516) * haze_5);
    } else {
        bool _e138 = afterglow(g);
        if ((_e2.y > 0.004) && !(_e138)) {
            metal::float2 u_14 = (p_85.xz * 0.00014) + ((_e2.xz / metal::float2(_e2.y + 0.39)) * 1.24);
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
        float detail_4 = (_e245 > 0.5) ? 8.0 : 10.0;
        metal::float2 _e252 = interval(p_85.y, _e2.y, 35600.0);
        metal::float4 _e254 = volume(p_85, _e2, _e252, 0.5, detail_4, g, noise_tex, repeat_samp, twilight_map);
        layer = _e254;
    } else {
        metal::float4 _e263 = sky_lookup((in_1.uv * metal::float2(0.5, -0.5)) + metal::float2(0.5), repeat_samp, sky_volume);
        layer = _e263;
    }
    float _e268 = g.climate.x;
    float veil = (1.0 - metal::smoothstep(0.0, 0.046 + (0.083 * _e268), metal::abs(_e2.y))) * metal::exp(-(metal::max(0.0, p_85.y)) * 0.00144);
    bool _e288 = afterglow(g);
    float _e294 = g.climate.x;
    float _e295 = sat(_e294);
    float coverage_2 = metal::mix(_e288 ? 0.24 : 0.66, 0.997, _e295);
    float limit_7 = g.atmosphere.x;
    float blanket = (limit_7 > 0.0) ? (1.0 - metal::smoothstep(0.015, 0.185 + metal::min(1.0, metal::max(0.0, p_85.y) / metal::max(1.0, limit_7)), _e2.y)) : 0.0;
    float _e325 = g.origin.w;
    float mirrorSky = (_e325 > 0.5) ? 0.0 : 1.0;
    metal::float3 _e329 = col;
    float _e331 = layer.w;
    metal::float4 _e333 = layer;
    metal::float3 _e336 = marine_scatter(_e2, g);
    metal::float4 _e340 = tonemap(metal::mix((_e329 * _e331) + _e333.xyz, _e336, metal::max(coverage_2 * veil, blanket)));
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
) {
    const MeshIn v = { varyings_3.p, varyings_3.n, varyings_3.c, varyings_3.part };
    metal::float2 uv = {};
    metal::float3 offset = {};
    float tip = {};
    metal::float4 _e5 = g.origin;
    metal::float3 root_1 = v.p - _e5.xyz;
    metal::float4 _e10 = g.eye;
    metal::float3 eye_11 = _e10.xyz - root_1;
    float d2_2 = metal::dot(eye_11, eye_11);
    float h_14 = v.n.x;
    float radius_5 = v.n.y;
    bool overhead = (i_1 >= 6u) && (i_1 < 12u);
    bool close_1 = i_1 >= 12u;
    float _e27 = grove_reach(h_14, v.c.z);
    float rise_2 = eye_11.y * eye_11.y;
    float branch_range = metal::min(282.0, h_14 * 17.0) * (0.68 + (0.32 * v.c.z));
    if ((((d2_2 > (_e27 * _e27)) || (close_1 && (d2_2 > (branch_range * branch_range)))) || (overhead && (rise_2 < (d2_2 * 0.008)))) || (!(overhead) && (rise_2 > (d2_2 * 0.972)))) {
        const auto _tmp = Surface {metal::float4(0.0, 0.0, -1.0, 1.0), root_1, v.n, v.c, v.p, 2.0, metal::float2(0.0)};
        return grove_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };
    }
    type_17 corner_2 = type_17 {metal::float2(-1.0, 0.0), metal::float2(1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 1.0)};
    uv = corner_2.inner[i_1 % 6u];
    float _e95 = crown_angle(v.p);
    metal::float2 right_4 = metal::float2(eye_11.z, -(eye_11.x)) * metal::rsqrt(metal::max(0.0001, metal::dot(eye_11.xz, eye_11.xz)));
    float _e109 = uv.x;
    float _e113 = uv.y;
    float _e117 = uv.x;
    offset = metal::float3((right_4.x * _e109) * radius_5, h_14 * _e113, (right_4.y * _e117) * radius_5);
    float _e123 = uv.y;
    tip = _e123;
    if (close_1) {
        float side_9 = (i_1 >= 18u) ? 1.0 : -1.0;
        metal::float2 turn_1 = (right_4 * metal::float2(0.5, 0.5)) + ((side_9 * 0.866) * metal::float2(-(right_4.y), right_4.x));
        float _e144 = uv.y;
        uv.y = 0.21 + (0.79 * _e144);
        float _e150 = uv.y;
        tip = _e150;
        float _e152 = uv.x;
        metal::float2 bough = ((turn_1 * _e152) * radius_5) * 0.89;
        float _e159 = uv.y;
        metal::float2 lean = (((right_4 * side_9) * _e159) * radius_5) * 0.14;
        float _e168 = uv.y;
        offset = metal::float3(bough.x + lean.x, (_e168 * h_14) * 0.92, bough.y + lean.y);
    }
    if (overhead) {
        float _e177 = uv.x;
        float _e179 = uv.y;
        metal::float2 _e186 = rotate(metal::float2(_e177, (_e179 * 2.0) - 1.0) * radius_5, _e95);
        tip = (h_14 < 4.0) ? 0.49 : 0.625;
        float _e193 = tip;
        offset = metal::float3(_e186.x, h_14 * _e193, _e186.y);
    }
    float _e209 = g.eye.w;
    float _e213 = g.climate.x;
    float phase_4 = ((v.p.x * 0.049) + (v.p.z * 0.082)) + (_e209 * (1.47 + (0.54 * _e213)));
    float _e223 = g.eye.w;
    float wave_1 = metal::sin(((_e223 * 0.89) + (0.016 * v.p.x)) - (0.019 * v.p.z));
    float _e244 = g.climate.x;
    float wind_1 = (metal::sin(phase_4) + (0.37 * wave_1)) * (1.0 + (_e244 * 0.66));
    float _e255 = tip;
    float _e257 = tip;
    float flex_1 = ((wind_1 * metal::min(0.28, h_14 * 0.023)) * _e255) * _e257;
    metal::float3 _e266 = offset;
    offset = _e266 + metal::float3(flex_1, 0.0, flex_1 * (0.23 + (0.11 * wave_1)));
    float tile_5 = v.c.x + (overhead ? 36.0 : 0.0);
    float _e275 = uv.x;
    float _e281 = uv.y;
    metal::float2 st_1 = metal::float2((_e275 * 0.5) + 0.5, _e281);
    float _e287 = g.vp[0].y;
    float _e292 = g.vp[1].y;
    float _e297 = g.vp[2].y;
    float fov = metal::length(metal::float3(_e287, _e292, _e297));
    float _e303 = g.size.y;
    float pixels = (((h_14 * _e303) * 0.5) * fov) * metal::rsqrt(metal::max(1.0, d2_2));
    float filtered_1 = 1.0 - metal::smoothstep(13.0, 38.0, pixels);
    float _e331 = g.sun.w;
    float _e335 = periodShade(v.p, (_e331 > 0.5) ? (metal::floor(v.c.w) / 255.0) : (metal::fract(v.c.w) * 2.0), g);
    metal::float3 _e336 = offset;
    metal::float3 p_86 = root_1 + _e336;
    float center_8 = (h_14 < 4.0) ? 0.48 : 0.61;
    float halfHeight = h_14 * ((h_14 < 4.0) ? 0.52 : 0.445);
    float _e350 = offset.x;
    float _e353 = offset.y;
    float _e358 = offset.z;
    metal::float3 unit = metal::float3(_e350 / radius_5, (_e353 - (center_8 * h_14)) / halfHeight, _e358 / radius_5);
    metal::float4x4 _e363 = g.vp;
    const auto _tmp = Surface {_e363 * metal::float4(p_86, 1.0), p_86, unit, metal::float4(st_1, v.n.z, _e335), v.p, tile_5 + (filtered_1 * 0.5), metal::float2(radius_5, halfHeight)};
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
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, device const metal::float4* blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s = { clip_6, varyings_4.p, varyings_4.n, varyings_4.paint, varyings_4.local, varyings_4.part, varyings_4.occlusion };
    metal::float4 leaf = {};
    float mask = {};
    float tile_6 = metal::floor(s.part);
    float filtered_2 = metal::fract(s.part) * 2.0;
    metal::float2 full_1 = (((metal::float2(metal::fmod(tile_6, 8.0), metal::floor(tile_6 / 8.0)) * metal::float2(128.0, 112.0)) + (s.paint.xy * metal::float2(127.0, 111.0))) + metal::float2(0.5)) / metal::float2(1024.0);
    metal::float2 small_1 = (metal::float2(1.0 + (tile_6 * 14.0), 1009.0) + (s.paint.xy * metal::float2(12.0, 14.0))) / metal::float2(1024.0);
    metal::float4 _e52 = grove_atlas.sample(repeat_samp, (filtered_2 >= 1.0) ? small_1 : full_1, metal::level(0.0));
    leaf = _e52;
    if ((filtered_2 > 0.0) && (filtered_2 < 1.0)) {
        metal::float4 _e59 = leaf;
        metal::float4 _e63 = grove_atlas.sample(repeat_samp, small_1, metal::level(0.0));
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
    float d_20 = metal::length(toward);
    metal::float3 view_3 = metal::normalize(toward / scale_3);
    metal::float3 lateral_4 = s.n - (view_3 * metal::dot(s.n, view_3));
    metal::float3 point_1 = lateral_4 + (view_3 * metal::sqrt(metal::max(0.025, 1.0 - metal::dot(lateral_4, lateral_4))));
    float level_1 = (tile_6 >= 36.0) ? point_1.y : s.n.y;
    metal::float3 pigment_1 = leafColor * metal::mix(0.44, 1.0, metal::smoothstep(-0.94, 0.09, level_1));
    metal::float3 n_35 = metal::normalize(point_1 / scale_3);
    metal::float4 _e148 = g.origin;
    metal::float3 pos_6 = (s.p + _e148.xyz) + ((point_1 - s.n) * scale_3);
    bool _e155 = at_night(g);
    if (_e155) {
        metal::float3 _e168 = fog((pigment_1 * metal::float3(0.014, 0.036, 0.078)) * (0.71 + (0.29 * point_1.y)), s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e169 = tonemap(_e168);
        return tree_fsOutput { _e169 };
    }
    bool _e170 = afterglow(g);
    if (_e170) {
        float _e176 = sat(0.54 + (0.46 * point_1.y));
        float _e182 = sat(n_35.y);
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
    float incidence_1 = metal::dot(n_35, _e223.xyz);
    float _e230 = sat((incidence_1 + 0.28) / 1.28);
    float _e231 = sq(_e230);
    float _e234 = sat(incidence_1);
    float key_1 = (_e231 * 0.52) + (0.69 * _e234);
    float _e243 = sat(0.54 + (0.46 * point_1.y));
    float _e249 = sat(n_35.y);
    metal::float3 sky_3 = (metal::float3(0.174, 0.225, 0.272) * (0.76 + (0.24 * _e249))) + metal::float3(0.051);
    float _e260 = horizon_shadow(pos_6, g, ridge_mask);
    float _e266 = sun_visibility(pos_6, g, noise_tex, repeat_samp);
    metal::float4 _e270 = g.origin;
    float _e273 = flight_sun(pos_6 - _e270.xyz, g, shadow_tex, shadow_sampler);
    mask = ((1.0 - (0.96 * metal::max(s.paint.w, _e260))) * _e266) * _e273;
    float _e279 = g.optics.x;
    if (_e279 > 0.5) {
        float _e282 = town_sun(pos_6, d_20, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float _e283 = mask;
        mask = _e283 * _e282;
    } else {
        metal::float4 _e287 = g.origin;
        float _e290 = district_shadow(pos_6 - _e287.xyz, g, shadow_sampler, district_depth);
        float _e291 = mask;
        mask = _e291 * _e290;
    }
    float _e294 = grove_visibility(pos_6, d_20, s.local, g, repeat_samp, grove_atlas, shadow_sampler, blocks, leafDepth, _buffer_sizes);
    float _e295 = mask;
    mask = _e295 * _e294;
    metal::float4 _e301 = g.sun;
    float _e304 = sat(metal::dot(-(metal::normalize(toward)), _e301.xyz));
    float larch = metal::smoothstep(0.69, 0.92, k_15) * metal::smoothstep(0.41, 0.76, _e243);
    float _e320 = noise((pos_6.xz * 0.69) + metal::float2(0.24 * pos_6.y), noise_tex, repeat_samp);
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
, device const metal::float4* vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Quad q = { clip_7, varyings_5.uv };
    Bounce best = Bounce {2250.0, {}, metal::float3(0.0), 0.0};
    uint k = 0u;
    metal::float3 a = {};
    metal::float3 b = {};
    metal::float4 _e3 = g.sun;
    metal::float3 sun_11 = _e3.xyz;
    metal::float3 right_5 = metal::normalize(metal::cross(metal::float3(0.0, 1.0, 0.0), sun_11));
    metal::float3 up_3 = metal::cross(sun_11, right_5);
    metal::float4 _e15 = g.body[0];
    metal::float4 _e20 = g.body[1];
    metal::float4 _e25 = g.body[2];
    metal::float3x3 inv_5 = metal::transpose(metal::float3x3(_e15.xyz, _e20.xyz, _e25.xyz));
    metal::float3 o_6 = inv_5 * ((sun_11 * 32.0) + (12.0 * ((right_5 * q.uv.x) + (up_3 * q.uv.y))));
    metal::float3 r_15 = inv_5 * -(sun_11);
    float _e55 = g.controls.w;
    float _e63 = g.flap.w;
    uint groupCount = (_e63 > 0.5) ? 1u : ((_e55 > 0.01) ? 9u : 3u);
    bool loop_init_17 = true;
    while(true) {
        if (!loop_init_17) {
            uint _e267 = k;
            k = _e267 + 1u;
        }
        loop_init_17 = false;
        uint _e69 = k;
        if (_e69 < groupCount) {
        } else {
            break;
        }
        {
            uint _e71 = k;
            uint _e72 = k;
            uint _e75 = k;
            uint id_7 = (_e75 >= 3u) ? (_e72 + 5u) : _e71;
            a = o_6;
            b = r_15;
            if (id_7 >= 8u) {
                uint i_25 = (id_7 - 8u) / 2u;
                float side_10 = (i_25 == 0u) ? 0.0 : ((i_25 == 1u) ? -1.0 : 1.0);
                metal::float4 _e96 = wheel_hub(i_25, g);
                metal::float3 pivot_4 = metal::float3((side_10 * 1.7), -0.27, _e96.z);
                float _e115 = g.controls.w;
                float fold_3 = 1.0 - metal::smoothstep(0.015, 0.985, _e115);
                float _e122 = g.gear[i_25];
                float stroke_1 = (_e122 + ((0.213 * fold_3) * fold_3)) - ((i_25 == 0u) ? 0.1 : 0.0);
                float len_1 = ((i_25 == 0u) ? 1.43 : 1.33);
                metal::float3 _e158 = a;
                a = _e158 - (pivot_4 + metal::float3(0.0, ((i_25 == 0u) ? 0.204 : 0.087) * fold_3, 0.0));
                if (i_25 == 0u) {
                    float _e163 = a.x;
                    metal::float3 _e164 = a;
                    metal::float2 _e168 = rotate(_e164.yz, -1.74 * fold_3);
                    a = metal::float3(_e163, _e168);
                    float _e171 = b.x;
                    metal::float3 _e172 = b;
                    metal::float2 _e176 = rotate(_e172.yz, -1.74 * fold_3);
                    b = metal::float3(_e171, _e176);
                } else {
                    metal::float3 _e178 = a;
                    metal::float2 _e183 = rotate(_e178.xy, (side_10 * 1.89) * fold_3);
                    float _e185 = a.z;
                    a = metal::float3(_e183, _e185);
                    metal::float3 _e187 = b;
                    metal::float2 _e192 = rotate(_e187.xy, (side_10 * 1.89) * fold_3);
                    float _e194 = b.z;
                    b = metal::float3(_e192, _e194);
                }
                if ((id_7 % 2u) == 1u) {
                    float _e203 = g.gear.w;
                    float spin_1 = _e203 / _e96.w;
                    float _e207 = a.x;
                    metal::float3 _e208 = a;
                    metal::float2 _e214 = rotate(_e208.yz + metal::float2(len_1 - stroke_1, 0.0), spin_1);
                    a = metal::float3(_e207, _e214 - metal::float2(len_1, 0.0));
                    float _e220 = b.x;
                    metal::float3 _e221 = b;
                    metal::float2 _e223 = rotate(_e221.yz, spin_1);
                    b = metal::float3(_e220, _e223);
                } else {
                    float _e229 = a.y;
                    a.y = _e229 / (1.0 - (stroke_1 / len_1));
                    float _e235 = b.y;
                    b.y = _e235 / (1.0 - (stroke_1 / len_1));
                }
                metal::float3 _e237 = a;
                a = _e237 + pivot_4;
            } else {
                if (id_7 > 0u) {
                    metal::float3 _e241 = aircraft_hinge(id_7, g);
                    float tilt_1 = -(_e241.z);
                    float _e245 = a.x;
                    metal::float3 _e246 = a;
                    metal::float2 _e250 = rotate(_e246.yz - _e241.xy, tilt_1);
                    a = metal::float3(_e245, _e250 + _e241.xy);
                    float _e255 = b.x;
                    metal::float3 _e256 = b;
                    metal::float2 _e258 = rotate(_e256.yz, tilt_1);
                    b = metal::float3(_e255, _e258);
                }
            }
            metal::float3 _e260 = a;
            metal::float3 _e261 = b;
            metal::float3 _e262 = b;
            Bounce _e263 = best;
            Bounce _e265 = air_intersection(id_7, _e260, _e261, _e262, _e263, true, g, vehicleColors, nativeVehicle, _buffer_sizes);
            best = _e265;
        }
        LOOP_IS_BOUNDED
    }
    float _e270 = best.d;
    float _e275 = sat((_e270 - 0.01) / 2249.99);
    return solar_depthOutput { _e275 };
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
    metal::float4 _e4 = g.sun;
    metal::float3 axis_4 = metal::normalize(metal::cross(_e4.xyz, metal::float3(0.0, 1.0, 0.0)));
    float _e15 = g.leaf_center.x;
    metal::float4 _e19 = g.sun;
    float _e25 = g.leaf_center.y;
    metal::float4 _e30 = g.sun;
    float _e35 = g.leaf_center.z;
    metal::float3 hub_1 = ((axis_4 * _e15) + (metal::cross(axis_4, _e19.xyz) * _e25)) + (_e30.xyz * _e35);
    float _e48 = grove_reach(v_1.n.x, v_1.c.z);
    if ((v_1.n.x < 4.0) && (metal::distance(v_1.p, hub_1) > _e48)) {
        const auto _tmp = LeafDepth {metal::float4(0.0, 0.0, -1.0, 1.0), metal::float2(0.0)};
        return leaf_vsOutput { _tmp.position, _tmp.uv };
    }
    bool overhead_1 = i_2 >= 6u;
    type_17 corners = type_17 {metal::float2(-1.0, 0.0), metal::float2(1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 1.0)};
    metal::float2 uv_29 = corners.inner[i_2 % 6u];
    float _e86 = g.sun.z;
    float _e90 = g.sun.x;
    metal::float2 right_6 = metal::normalize(metal::float2(_e86, -(_e90)));
    metal::float2 side_11 = (right_6 * corners.inner[i_2 % 6u].x) * v_1.n.y;
    offset_1 = metal::float3(side_11.x, v_1.n.x * corners.inner[i_2 % 6u].y, side_11.y);
    if (overhead_1) {
        float _e118 = crown_angle(v_1.p);
        metal::float2 _e119 = rotate(metal::float2(corners.inner[i_2 % 6u].x, (corners.inner[i_2 % 6u].y * 2.0) - 1.0) * v_1.n.y, _e118);
        offset_1 = metal::float3(_e119.x, v_1.n.x * ((v_1.n.x < 4.0) ? 0.49 : 0.625), _e119.y);
    }
    float tile_7 = v_1.c.x + (overhead_1 ? 36.0 : 0.0);
    metal::float2 st_2 = metal::float2((corners.inner[i_2 % 6u].x * 0.5) + 0.5, corners.inner[i_2 % 6u].y);
    metal::float2 texel_2 = ((metal::float2(metal::fmod(tile_7, 8.0), metal::floor(tile_7 / 8.0)) * metal::float2(128.0, 112.0)) + (st_2 * metal::float2(127.0, 111.0))) + metal::float2(0.5);
    metal::float3 _e165 = offset_1;
    metal::float4 _e167 = leaf_space(v_1.p + _e165, g);
    const auto _tmp = LeafDepth {_e167, texel_2 / metal::float2(1024.0)};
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
    metal::float3 side_12 = metal::normalize(metal::cross(dir_4, _e17.xyz - center_9) + metal::float3(0.000001));
    float width_2 = metal::mix(t.anchor.w, t.track.w, u_15);
    metal::float3 p_87 = (center_9 + ((side_12 * _e2.y) * width_2)) + ((dir_4 * _e2.x) * metal::min(width_2 * 0.46, metal::length(b_11 - a_27) * 0.21));
    metal::float4x4 _e47 = g.vp;
    const auto _tmp = Eddy {_e47 * metal::float4(p_87, 1.0), _e2, metal::float2(metal::mix(t.flow.x, t.flow.y, u_15), metal::mix(t.flow.z, t.flow.w, u_15))};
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
, metal::float4 pos_7 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const Eddy s_1 = { pos_7, varyings_10.uv, varyings_10.gain };
    float _e12 = g.eye.w;
    float _e15 = noise(metal::float2(s_1.gain.y * 0.72, (s_1.uv.y * 1.3) + _e12), noise_tex, repeat_samp);
    float edge_14 = metal::abs(s_1.uv.y + (0.21 * (_e15 - 0.5)));
    float _e31 = g.eye.w;
    float roll_2 = (s_1.gain.y * 1.17) - (_e31 * 3.2);
    float curl_1 = 0.49 * metal::sin(roll_2 + (2.68 * _e15));
    float _e44 = sq(s_1.uv.y - curl_1);
    float braid_1 = metal::exp(-31.0 * _e44);
    float _e53 = sq(s_1.uv.y + (0.64 * curl_1));
    float shear_1 = metal::exp(-16.0 * _e53);
    float depth_5 = (((0.7 * metal::exp((-4.3 * edge_14) * edge_14)) + (0.27 * braid_1)) + (0.16 * shear_1)) * (1.0 - (metal::smoothstep(0.57, 1.0, metal::abs(s_1.uv.x)) * 0.58));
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
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, device const metal::float4* blocks [[buffer(4)]]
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
    metal::float3 p_88 = s_2.local;
    float x_9 = metal::abs(s_2.local[0]);
    float z_4 = s_2.local[2];
    metal::float4 _e7 = g.eye;
    metal::float3 v_38 = metal::normalize(_e7.xyz - s_2.p);
    metal::float3 _e13 = metal::dfdx(s_2.p);
    metal::float3 _e15 = metal::dfdy(s_2.p);
    metal::float3 normal_6 = (metal::length(s_2.n) > 0.1) ? metal::normalize(s_2.n) : metal::normalize(metal::cross(_e13, _e15));
    metal::float3 n_36 = (metal::dot(normal_6, v_38) > 0.0) ? normal_6 : -(normal_6);
    bool _e30 = no_direct_sun(g);
    metal::float4 _e33 = g.sun;
    metal::float3 l_6 = _e33.xyz;
    float _e36 = sat(metal::dot(n_36, l_6));
    bool _e38 = at_night(g);
    float nl_3 = (_e30 && !(_e38)) ? 0.0 : _e36;
    if (!(_e30)) {
        float _e48 = fuselage_sun(s_2.p, n_36, nl_3, g, shadow_tex, shadow_sampler);
        sunMask = _e48;
        float _e49 = sunMask;
        float _e53 = g.atmosphere.z;
        metal::float4 _e56 = g.origin;
        float _e60 = horizon_shadow(_e56.xyz + s_2.p, g, ridge_mask);
        metal::float4 _e69 = g.origin;
        float _e73 = sun_visibility(_e69.xyz + s_2.p, g, noise_tex, repeat_samp);
        vis = (_e49 * (1.0 - (0.96 * metal::max(_e53, _e60)))) * _e73;
        float _e78 = g.optics.x;
        if (_e78 > 0.5) {
            metal::float4 _e84 = g.origin;
            float _e88 = town_sun(s_2.p + _e84.xyz, 0.0, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e89 = vis;
            vis = _e89 * _e88;
        } else {
            float _e92 = district_shadow(s_2.p, g, shadow_sampler, district_depth);
            float _e93 = vis;
            vis = _e93 * _e92;
        }
    }
    float _e104 = g.climate.x;
    float _e105 = sat(_e104);
    float evening = (1.0 - metal::smoothstep(0.16, 0.58, l_6.y)) * (1.0 - (0.74 * _e105));
    metal::float3 r_16 = metal::reflect(-(v_38), n_36);
    float _e114 = sat(metal::dot(n_36, v_38));
    if (s_2.part >= 20.0) {
        metal::float3 base_6 = s_2.paint.xyz * s_2.paint.xyz;
        if (s_2.paint.w > 2.5) {
            metal::float4 _e131 = tonemap(s_2.paint.xyz * 1.6);
            return air_fsOutput { _e131 };
        }
        bool metal_1 = s_2.paint.w > 0.5;
        bool lens = s_2.paint.w > 1.5;
        float hemi = 0.32 + (0.2 * n_36.y);
        float _e156 = g.sun.w;
        metal::float3 key_2 = metal::mix(metal::float3(1.1, 0.61, 0.32), metal::float3(1.19, 1.11, 1.0), _e156);
        float fresnel_4 = metal::pow(1.0 - _e114, 4.0);
        float _e163 = sat(metal::dot(r_16, l_6));
        float _e168 = vis;
        float spec_1 = metal::pow(_e163, metal_1 ? 95.0 : 28.0) * _e168;
        metal::float3 _e170 = late_fill(g);
        float _e178 = vis;
        c = (base_6 * (((_e170 * metal::float3(0.76, 0.88, 1.0)) * hemi) + ((key_2 * nl_3) * _e178))) + ((key_2 * spec_1) * (metal_1 ? 0.5 : 0.11));
        float _e196 = sat(r_16.y + 0.2);
        metal::float3 _e205 = c;
        c = _e205 + ((metal::float3(0.53, 0.72, 0.94) * _e196) * ((fresnel_4 * 0.14) + (lens ? 0.071 : 0.008)));
        bool _e207 = at_night(g);
        if (_e207) {
            c = ((base_6 * metal::float3(0.022, 0.034, 0.065)) * hemi) + (metal::float3(0.01, 0.019, 0.032) * fresnel_4);
        }
        metal::float3 _e220 = c;
        metal::float4 _e221 = tonemap(_e220);
        return air_fsOutput { _e221 };
    }
    bool alloy = metal::abs(s_2.paint.w - 2.0) < 0.35;
    bool glass_5 = s_2.part == 2.0;
    bool panel = (s_2.part == 0.0) && (s_2.paint.w < 2.5);
    bool enamel = s_2.paint.w < 1.5;
    bool rubber_1 = metal::abs(s_2.paint.w - 7.0) < 0.35;
    bool aft = (s_2.part == 9.0) || (s_2.part == 14.0);
    float metal_2 = alloy ? 0.865 : (enamel ? 0.33 : 0.0);
    c_1 = metal::pow(metal::max(s_2.paint.xyz, metal::float3(0.001)), metal::float3(1.78));
    bool fin = (s_2.local[1] > 0.84) && (x_9 > 1.6);
    bool wing = (s_2.local[1] < 0.44) && (x_9 > 2.15);
    float u_16 = x_9 - 1.33;
    float chord_1 = (4.52 - (u_16 * 0.17)) - z_4;
    float port_1 = fin ? s_2.local[1] : (x_9 + (s_2.local[1] * 0.36));
    metal::float2 uv_30 = wing ? metal::float2((u_16 + (0.17 * z_4)) * 1.046, chord_1 * 1.03) : metal::float2(port_1 * 1.56, (z_4 * 0.761) - (0.17 * port_1));
    metal::float2 _e316 = metal::fwidth(uv_30);
    metal::float2 aa_7 = metal::max(metal::float2(0.001), _e316);
    float detail_5 = 1.0 - metal::smoothstep(0.042, 0.178, metal::max(aa_7.x, aa_7.y));
    float _e329 = band(uv_30.x, 0.0027, aa_7.x);
    float _e333 = band(uv_30.y, 0.0033, aa_7.y);
    float seam_4 = metal::max(_e329, _e333);
    float _e340 = band(uv_30.x - 0.005, 0.0025, aa_7.x);
    float _e346 = band(uv_30.y - 0.006, 0.0035, aa_7.y);
    float bevel_1 = metal::max(_e340, _e346);
    float pitch_7 = uv_30.y * 10.0;
    float _e356 = band(uv_30.x - 0.024, 0.007, aa_7.x);
    float _e361 = band(pitch_7, 0.064, aa_7.y * 10.0);
    float rivets = _e356 * _e361;
    float _e366 = noise(metal::floor(uv_30) * 0.41, noise_tex, repeat_samp);
    float _e374 = noise(metal::float2(uv_30.x * 96.0, uv_30.y * 13.0), noise_tex, repeat_samp);
    if (panel) {
        float _e378 = c_1.x;
        float _e382 = c_1.z;
        bool bright = (_e378 > 0.25) && (_e382 > 0.2);
        if (bright && wing) {
            float stripe_2 = (z_4 - 1.62) - ((x_9 - 4.0) * 0.635);
            if (metal::abs(stripe_2) < 0.47) {
                c_1 = metal::float3(0.012, 0.041, 0.085);
            }
            if (((metal::abs(stripe_2 - 0.065) < 0.085) || (metal::abs(stripe_2 - 0.68) < 0.048)) || (x_9 > 7.63)) {
                c_1 = metal::float3(0.973, 0.236, 0.015);
            }
            if ((metal::abs(stripe_2 + 0.527) < 0.016) || (metal::abs(x_9 - 7.449) < 0.027)) {
                chrome = 0.72;
            }
        }
        if (fin) {
            float stripe_3 = s_2.local[1] + (0.206 * z_4);
            if (stripe_3 > 2.48) {
                c_1 = metal::float3(0.012, 0.032, 0.069);
            }
            if ((metal::abs(stripe_3 - 3.74) < 0.163) || (s_2.local[1] > 3.13)) {
                c_1 = metal::float3(1.0, 0.28, 0.018);
            }
            if (metal::abs(stripe_3 - 3.48) < 0.044) {
                c_1 = metal::float3(0.92, 0.89, 0.84);
            }
            float hinge_3 = metal::abs((z_4 - 4.59) - (0.317 * s_2.local[1]));
            metal::float3 _e482 = c_1;
            c_1 = _e482 * (1.0 - ((0.68 * (1.0 - metal::smoothstep(0.006, 0.012 + aa_7.y, hinge_3))) * detail_5));
        }
        if ((bright && !(wing)) && !(fin)) {
            metal::float3 _e492 = c_1;
            c_1 = _e492 * metal::float3(0.845, 0.923, 0.972);
            float copper = 1.0 - metal::smoothstep(0.026, 0.032 + aa_7.y, metal::abs((x_9 - 0.812) + (0.073 * z_4)));
            float enamel_arc = metal::smoothstep(2.32, 3.25, z_4) * (1.0 - metal::smoothstep(5.3, 6.09, z_4));
            metal::float3 _e516 = c_1;
            c_1 = metal::mix(_e516, metal::float3(0.836, 0.231, 0.055), copper * enamel_arc);
        }
        metal::float3 _e523 = c_1;
        float _e528 = chrome;
        c_1 = metal::mix(_e523, metal::float3(0.31, 0.36, 0.408), _e528);
        metal::float3 _e546 = c_1;
        c_1 = _e546 * ((1.0 + (0.105 * (_e366 - 0.5))) + ((((0.156 * bevel_1) - (0.474 * seam_4)) - (0.504 * rivets)) * detail_5));
    }
    bool silver_1 = (alloy && (s_2.part == 1.0)) && (z_4 < 6.51);
    if (silver_1) {
        metal::float3 _e564 = c_1;
        c_1 = _e564 * metal::mix(metal::float3(0.893, 0.957, 1.08), metal::float3(1.047, 0.98, 0.919), _e366);
    }
    float _e566 = chrome;
    float _e568 = sat(metal_2 + _e566);
    float _e571 = c_1.y;
    float _e572 = sat(_e571);
    float satin = silver_1 ? (0.309 - (0.081 * _e572)) : 0.362;
    float rough_3 = glass_5 ? 0.143 : (rubber_1 ? 0.812 : (((alloy ? satin : 0.31) + (0.094 * (_e366 - 0.5))) + ((0.092 * (_e374 - 0.5)) * detail_5)));
    metal::float3 _e599 = skyBase(r_16, g, noise_tex, repeat_samp, twilight_map);
    env = metal::mix(metal::float3(0.032, 0.081, 0.103), _e599, metal::smoothstep(-0.22, 0.103, r_16.y));
    metal::float2 _e606 = marine_drift(g);
    metal::float2 drift_1 = _e606 * 0.00038;
    float _e613 = noise((r_16.xz * 4.12) - drift_1, noise_tex, repeat_samp);
    float _e622 = noise((r_16.xz * 11.4) - (drift_1 * 2.76), noise_tex, repeat_samp);
    float distant_1 = (0.39 * _e613) + (0.14 * _e622);
    float _e632 = sat(r_16.y * 12.0);
    metal::float3 _e636 = env;
    env = _e636 + metal::float3((metal::smoothstep(0.21, 0.464, distant_1) * _e632) * 0.39);
    metal::float3 _e652 = env;
    env = _e652 + (metal::float3(0.43, 0.482, 0.53) * metal::exp(-(metal::abs(r_16.y - 0.044)) * 18.0));
    metal::float3 _e656 = c_1;
    metal::float3 f0_1 = metal::mix(metal::float3(0.044), _e656, _e568);
    metal::float3 fs = f0_1 + ((metal::float3(1.0) - f0_1) * metal::pow(1.0 - _e114, 5.0));
    float _e672 = sat((n_36.y * 0.57) + 0.5);
    float _e673 = sunMask;
    float occluded_1 = (1.0 - _e673) * metal::smoothstep(0.018, 0.161, nl_3);
    metal::float3 _e680 = late_fill(g);
    metal::float3 fill_5 = (((_e680 * (0.087 + (0.246 * _e672))) * metal::float3(0.76, 0.88, 1.0)) * (1.0 - (0.31 * evening))) * (1.0 - (0.29 * occluded_1));
    metal::float3 _e701 = sunColor(g);
    float _e703 = vis;
    metal::float3 key_3 = ((_e701 * nl_3) * _e703) * (1.04 + (1.12 * evening));
    float _e711 = sat(metal::dot(r_16, l_6));
    float _e712 = vis;
    float blocked_2 = 1.0 - _e712;
    metal::float3 _e717 = env;
    metal::float3 _e718 = sunColor(g);
    env = metal::max(metal::float3(0.0), _e717 - ((_e718 * blocked_2) * (((0.454 * metal::pow(_e711, 23.0)) + (0.81 * metal::pow(_e711, 162.0))) + (1.02 * metal::pow(_e711, 920.0)))));
    metal::float3 _e746 = env;
    env = _e746 * ((1.0 - (0.38 * occluded_1)) * (1.0 - (0.27 * evening)));
    metal::float3 _e748 = c_1;
    color = (_e748 * (fill_5 + key_3)) * (1.0 - (_e568 * 0.69));
    metal::float3 _e757 = env;
    metal::float3 _e764 = color;
    color = _e764 + ((_e757 * fs) * (0.94 - (0.36 * rough_3)));
    metal::float3 _e766 = brdf(n_36, v_38, l_6, rough_3, f0_1);
    metal::float3 _e770 = sunColor(g);
    float _e773 = vis;
    metal::float3 _e777 = color;
    color = _e777 + ((((metal::min(_e766, metal::float3(3.8)) * _e770) * nl_3) * _e773) * 1.71);
    if (enamel || alloy) {
        float coat_2 = 0.048 + (0.332 * metal::pow(1.0 - _e114, 3.0));
        float _e789 = sat(metal::dot(r_16, l_6));
        float clear_5 = metal::pow(_e789, 249.0);
        metal::float3 _e792 = env;
        metal::float3 _e795 = sunColor(g);
        float _e796 = vis;
        metal::float3 _e803 = color;
        color = _e803 + (coat_2 * ((_e792 * 0.78) + (((_e795 * _e796) * clear_5) * 4.1)));
    }
    if (aft && enamel) {
        metal::float3 _e807 = arcSocket(1.0, g);
        float fold_4 = metal::abs(x_9 - _e807.x);
        float joint_7 = (z_4 + (0.722 * fold_4)) - (0.278 * metal::smoothstep(0.398, 0.493, fold_4));
        float contact_3 = metal::smoothstep(5.85, 6.34, joint_7);
        metal::float3 _e827 = color;
        color = _e827 * (1.0 - (0.42 * contact_3));
        float jointMark = 1.0 - metal::smoothstep(0.001, 0.008 + aa_7.x, metal::abs(joint_7 - 6.177));
        float hardware = 1.0 - metal::smoothstep(0.005, 0.015 + aa_7.x, metal::length(metal::float2(joint_7 - 6.137, (metal::fract((fold_4 * 8.45) + 0.28) * 0.119) - 0.06)));
        metal::float3 _e871 = color;
        color = _e871 * (1.0 - ((((0.24 * jointMark) + (0.32 * hardware)) * detail_5) * metal::smoothstep(0.17, 0.28, x_9)));
        float _e877 = band(z_4 * 0.938, 0.0038, aa_7.y);
        float _e885 = band((x_9 - (0.16 * z_4)) * 1.13, 0.003, aa_7.x);
        metal::float3 _e892 = color;
        color = _e892 * (1.0 - ((0.27 * metal::max(_e877, _e885)) * detail_5));
    }
    if (aft && alloy) {
        float grainMask = 1.0 - metal::smoothstep(0.006, 0.037, aa_7.x + aa_7.y);
        float _e908 = noise(metal::float2(x_9 * 81.0, z_4 * 8.0), noise_tex, repeat_samp);
        float _e918 = noise(metal::float2(x_9 * 33.0, z_4 * 19.0), noise_tex, repeat_samp);
        float brush_1 = 1.0 + (grainMask * ((0.37 * (_e908 - 0.5)) + (0.134 * (_e918 - 0.5))));
        float _e932 = sat(r_16.y);
        float broad = ((0.16 + (0.37 * _e672)) + (0.23 * _e932)) + (0.11 * metal::pow(1.0 - _e114, 2.0));
        float _e949 = sat(1.0 - metal::abs(r_16.y - 0.15));
        float bandSky = metal::pow(_e949, 8.0);
        float brushedLight = (0.027 + (0.21 * bandSky)) * (0.18 + (0.82 * _e672));
        metal::float3 _e964 = arcSocket(1.0, g);
        float seamShade = 1.0 - (0.24 * (1.0 - metal::smoothstep(0.017, 0.093, metal::abs(x_9 - _e964.x))));
        float _e980 = noise(metal::float2(x_9 * 5.0, z_4 * 11.0), noise_tex, repeat_samp);
        float brushedWear = 0.83 + (0.17 * _e980);
        float soot = 1.0 - (0.31 * metal::smoothstep(6.21, 7.09, z_4));
        metal::float3 skyLight = metal::mix(metal::float3(0.79, 0.84, 0.94), metal::float3(1.0, 0.97, 0.89), _e672);
        metal::float3 _e1001 = c_1;
        metal::float3 satinMetal = (((_e1001 * brush_1) * soot) * brushedWear) * ((broad * skyLight) + (key_3 * 0.38));
        metal::float3 _e1013 = color;
        float _e1021 = c_1.y;
        color = satinMetal + (((brushedLight * skyLight) + (metal::min(metal::float3(0.42), _e1013) * 0.16)) * metal::smoothstep(0.03, 0.19, _e1021));
        metal::float3 _e1025 = color;
        color = _e1025 * seamShade;
        if (s_2.part == 9.0) {
            metal::float3 _e1031 = arcSocket(1.0, g);
            float folded = metal::abs(x_9 - _e1031.x);
            float border = metal::abs((z_4 + (0.46 * folded)) - 7.161);
            float wear_1 = 1.0 - metal::smoothstep(0.01, 0.13, border);
            metal::float3 darken = metal::mix(metal::float3(0.75, 0.69, 0.63), metal::float3(1.0), metal::smoothstep(0.08, 0.28, border));
            metal::float3 _e1056 = color;
            float _e1062 = sat(nl_3 + 0.18);
            float _e1067 = c_1.y;
            color = (_e1056 * darken) + metal::float3(((0.105 * wear_1) * _e1062) * metal::smoothstep(0.052, 0.14, _e1067));
        }
        if (s_2.local[1] < 0.0) {
            metal::float3 _e1076 = color;
            color = _e1076 * 0.49;
        }
        if ((s_2.part == 14.0) && (x_9 < 0.23)) {
            float groove = 1.0 - metal::smoothstep(0.004, 0.016 + aa_7.x, metal::abs(x_9 - 0.059));
            metal::float3 _e1099 = color;
            color = _e1099 * (1.0 - ((0.49 * groove) * detail_5));
        }
    }
    if (glass_5) {
        metal::float3 tint_9 = metal::mix(metal::float3(0.009, 0.026, 0.045), metal::float3(0.126, 0.086, 0.044), metal::pow(1.0 - _e114, 1.6));
        metal::float3 _e1114 = env;
        float _e1129 = vis;
        float _e1132 = sat(metal::dot(r_16, l_6));
        color = (tint_9 + (_e1114 * (0.13 + (0.26 * metal::pow(1.0 - _e114, 2.0))))) + ((metal::float3(0.95, 0.56, 0.22) * _e1129) * metal::pow(_e1132, 356.0));
    }
    bool _e1137 = at_night(g);
    if (_e1137) {
        float coat_3 = (0.024 + (0.033 * _e568)) + (0.084 * metal::pow(1.0 - _e114, 3.0));
        metal::float4 _e1152 = g.origin;
        metal::float3 _e1159 = night_air_reflection(s_2.p + _e1152.xyz, n_36, r_16, metal::min(0.94, rough_3 + 0.27), g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float horizonBand = (metal::exp(-(metal::abs(r_16.y - 0.14)) * 22.0) * _e568) * _e672;
        float _e1176 = sat(metal::dot(n_36, metal::normalize(metal::float3(-0.68, 0.76, 0.14))));
        float diffuse_1 = (0.042 + (0.33 * metal::pow(_e672, 4.0))) + (0.67 * metal::pow(_e1176, 3.0));
        metal::float3 _e1188 = c_1;
        metal::float3 _e1189 = c_1;
        metal::float3 finish_3 = metal::mix(_e1188, metal::float3(metal::dot(_e1189, metal::float3(0.21, 0.72, 0.07))), 0.38);
        color = (((finish_3 * metal::float3(0.021, 0.026, 0.034)) * diffuse_1) + ((coat_3 * _e1159) / (metal::float3(1.0) + (5.0 * _e1159)))) + (metal::float3(0.025, 0.028, 0.034) * horizonBand);
        if ((x_9 > 3.8) && (s_2.occlusion.x < 0.5)) {
            metal::float3 tip_1 = metal::float3(x_9 - 7.956, s_2.local[1] + 0.105, z_4 - 1.94);
            metal::float3 nav = (s_2.local[0] > 0.0) ? metal::float3(0.002, 1.0, 0.19) : metal::float3(1.0, 0.007, 0.002);
            metal::float3 strip_1 = metal::float3(metal::max(0.0, metal::abs(x_9 - 5.805) - 1.355), (s_2.local[1] - 0.08) + (0.051 * (x_9 - 4.5)), z_4 - 1.7);
            metal::float3 _e1282 = color;
            color = _e1282 + (((nav * 0.115) * metal::exp(-(metal::dot(tip_1, tip_1)) * 5.0)) + (metal::float3(0.001, 0.012, 0.014) * metal::exp(-(metal::dot(strip_1, strip_1)) * 12.0)));
        }
        if ((z_4 > 5.8) && (x_9 < 2.4)) {
            metal::float3 hot = metal::float3(x_9, s_2.local[1], z_4) - (metal::float3(0.925, 0.0, 7.09));
            float _e1320 = g.power.z;
            metal::float3 _e1322 = color;
            color = _e1322 + ((metal::float3(0.055, 0.012, 0.002) * metal::exp(-(metal::dot(hot, hot)) * 1.63)) * _e1320);
        }
        if (metal::abs(s_2.paint.w - 10.0) < 0.2) {
            color = s_2.paint.xyz * 0.21;
        }
        if (metal::abs(s_2.paint.w - 11.0) < 0.2) {
            color = s_2.paint.xyz * 2.3;
        }
        if (metal::abs(s_2.paint.w - 4.0) < 0.2) {
            metal::float3 _e1353 = c_1;
            color = 3.7 * _e1353;
        }
    }
    bool _e1356 = at_night(g);
    if ((!(_e1356) && (metal::abs(s_2.paint.w - 4.0) < 0.2)) || (metal::abs(s_2.paint.w - 6.0) < 0.2)) {
        metal::float3 _e1374 = c_1;
        float _e1379 = g.eye.w;
        metal::float3 _e1391 = color;
        color = _e1391 + (_e1374 * (2.0 + (3.0 * metal::pow(metal::max(0.0, metal::sin(_e1379 * 6.28)), 20.0))));
    }
    if ((s_2.part == 9.0) && ((s_2.paint.w == 9.0) || (s_2.paint.w == 12.0))) {
        float heat = g.power.z;
        metal::float3 _e1413 = arcSocket(1.0, g);
        metal::float2 local_10 = metal::float2(x_9, s_2.local[1]) - _e1413.xy;
        float _e1423 = g.eye.w;
        float bar = metal::abs(local_10.y + (0.019 * metal::sin((local_10.x * 6.0) + (_e1423 * 4.0))));
        float hot_1 = (1.0 - metal::smoothstep(0.02, 0.26, bar)) * (1.0 - (0.56 * metal::smoothstep(0.32, 0.65, metal::abs(local_10.x))));
        float _e1454 = g.eye.w;
        float _e1460 = noise((local_10 * metal::float2(17.0, 4.0)) + (_e1454 * metal::float2(0.7, 8.0)), noise_tex, repeat_samp);
        bool inner_2 = s_2.paint.w == 9.0;
        metal::float3 ramp = metal::mix(metal::float3(1.0, 0.05, 0.008), metal::float3(1.0, 0.42, 0.081), hot_1);
        float sideFade = 1.0 - (0.9 * metal::smoothstep(0.49, 0.706, metal::abs(local_10.x)));
        float gain = (inner_2 ? (0.036 + ((2.16 * hot_1) * hot_1)) : (0.01 + (0.058 * hot_1))) * (0.56 + (0.65 * _e1460));
        float glint_2 = 1.0 - metal::smoothstep(0.13, 0.225, bar);
        metal::float3 _e1503 = c_1;
        metal::float3 reflected_1 = (_e1503 * ((fill_5 + (key_3 * 0.07)) + metal::float3(0.09))) * (inner_2 ? 0.28 : (0.47 + (glint_2 * 0.85)));
        float ember = metal::smoothstep(0.1, 0.32, bar) * (0.69 + (0.31 * _e1460));
        float line_3 = 1.0 - metal::smoothstep(0.19, 0.46, metal::abs(local_10.x));
        metal::float3 _e1533 = color;
        bool _e1536 = at_night(g);
        color = (_e1536 ? (_e1533 * 0.14) : reflected_1) + (((ramp * heat) * gain) * sideFade);
        if (!(inner_2)) {
            float depth_6 = (z_4 + (0.17 * metal::abs(local_10.x))) + (0.032 * (_e1460 - 0.5));
            float recess = 1.0 - metal::smoothstep(0.49, 0.73, metal::abs(local_10.x));
            float rail = 1.0 - metal::smoothstep(0.18, 0.23, bar);
            float hotEdge = 1.0 - metal::smoothstep(6.51, 6.96, depth_6);
            float _e1574 = sq((depth_6 - 6.65) * 10.1);
            float thinCore = metal::exp(-(_e1574)) * recess;
            metal::float3 coreColor = metal::mix(metal::float3(0.74, 0.026, 0.005), metal::float3(1.0, 0.243, 0.014), thinCore);
            bool _e1593 = at_night(g);
            metal::float3 _e1603 = color;
            color = _e1603 + ((((heat * coreColor) * ember) * ((hotEdge * 0.33) + (thinCore * (_e1593 ? 0.62 : 1.63)))) * (0.76 + (line_3 * 0.5)));
            metal::float3 _e1616 = color;
            color = _e1616 + (((((heat * rail) * hotEdge) * metal::float3(0.51, 0.097, 0.008)) * (0.54 + _e1460)) * sideFade);
        }
    }
    float _e1621 = g.aero.x;
    float _e1625 = g.pulse.x;
    float _e1629 = g.pulse.y;
    if (metal::max(_e1621, metal::max(_e1625, _e1629)) > 0.007) {
        metal::float4 _e1637 = g.eye;
        MistPixel _e1644 = mist_volume(-(v_38), metal::length(_e1637.xyz - s_2.p), s_2.clip.xy, g, noise_tex, repeat_samp);
        metal::float3 _e1645 = color;
        color = metal::mix(_e1645, _e1644.color.xyz, _e1644.color.w);
    }
    bool _e1651 = at_night(g);
    if (!(_e1651) && ((metal::abs(s_2.paint.w - 10.0) < 0.2) || (metal::abs(s_2.paint.w - 11.0) < 0.2))) {
        metal::discard_fragment();
    }
    float _e1672 = g.seat.w;
    float _e1678 = g.origin.w;
    if (((_e1672 > 0.5) && (_e1678 < 0.5)) && (glass_5 || (((x_9 < 1.12) && (z_4 > -5.73)) && (z_4 < -1.43)))) {
        metal::discard_fragment();
    }
    metal::float3 _e1692 = color;
    metal::float4 _e1693 = tonemap(_e1692);
    return air_fsOutput { _e1693 };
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
, device const metal::float4* surfaceColors [[buffer(3)]]
, device const metal::float4* blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_3 = { clip_10, varyings_14.p, varyings_14.n, varyings_14.paint, varyings_14.local, varyings_14.part, varyings_14.occlusion };
    metal::float4 _e3 = g.eye;
    metal::float3 v_39 = metal::normalize(_e3.xyz - s_3.p);
    metal::float3 n_37 = metal::normalize(s_3.n);
    float nv_2 = metal::dot(n_37, v_39);
    if (nv_2 <= 0.0) {
        metal::discard_fragment();
    }
    float grazing_2 = metal::pow(1.0 - nv_2, 3.0);
    metal::float3 r_17 = metal::reflect(-(v_39), n_37);
    bool _e19 = at_night(g);
    if (_e19) {
        metal::float4 _e23 = g.origin;
        metal::float3 _e27 = night_air_reflection(s_3.p + _e23.xyz, n_37, r_17, 0.0, g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        metal::float3 _e28 = skyBase(r_17, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sky_4 = _e28 * metal::smoothstep(-0.09, 0.2, r_17.y);
        float _e36 = sat(metal::dot(r_17, MOON));
        float _e39 = moon_strength(g);
        float moon = metal::pow(_e36, 510.0) * _e39;
        float _e55 = sat(n_37.y);
        metal::float3 sheen_1 = (metal::float3(0.042, 0.052, 0.069) * metal::exp(-(metal::abs(r_17.y - 0.18)) * 32.0)) * _e55;
        metal::float3 coat_4 = ((_e27 + sky_4) + sheen_1) + (metal::float3(0.54, 0.74, 1.0) * moon);
        float highlight = metal::smoothstep(0.027, 0.41, metal::max(coat_4.x, metal::max(coat_4.y, coat_4.z)));
        metal::float4 _e73 = tonemap(coat_4);
        return canopy_fsOutput { metal::float4(_e73.xyz, (0.37 + (0.42 * grazing_2)) + (0.18 * highlight)) };
    }
    metal::float3 land = metal::float3(0.042, 0.086, 0.101);
    metal::float3 _e87 = skyBase(r_17, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 sky_5 = metal::mix(land, _e87, metal::smoothstep(-0.12, 0.09, r_17.y));
    metal::float4 _e95 = g.sun;
    float _e98 = sat(metal::dot(r_17, _e95.xyz));
    bool _e100 = at_night(g);
    bool _e101 = no_direct_sun(g);
    float light_9 = (_e100 || _e101) ? 0.0 : _e98;
    float haze_6 = (metal::pow(light_9, 37.0) * 0.076) + (metal::pow(light_9, 470.0) * 1.83);
    bool _e135 = at_night(g);
    metal::float3 coat_5 = metal::mix(metal::float3(0.011, 0.041, 0.065), metal::float3(0.21, 0.108, 0.045), grazing_2) * (_e135 ? 0.076 : 1.0);
    metal::float3 through_1 = metal::refract(-(v_39), n_37, 0.667);
    metal::float3 _e145 = horizon(g);
    metal::float3 _e146 = skyBase(through_1, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 tint_10 = metal::float3(0.49, 0.81, 0.913) * metal::mix(_e145, _e146, metal::smoothstep(0.02, 0.6, through_1.y));
    float edge_15 = metal::pow(1.0 - nv_2, 5.0);
    metal::float3 film = metal::mix(metal::float3(0.79, 0.963, 1.08), metal::float3(1.09, 0.886, 0.715), metal::smoothstep(0.24, 0.86, 1.0 - nv_2));
    metal::float2 _e179 = marine_drift(g);
    float _e183 = fbm(((r_17.xz * 2.8) + metal::float2(r_17.y * 4.0)) - (_e179 * 0.00038), noise_tex, repeat_samp);
    metal::float3 _e192 = sunColor(g);
    float _e201 = sat(r_17.y * 4.0);
    metal::float3 polish = (sky_5 * ((0.14 + (0.31 * grazing_2)) + (0.24 * edge_15))) + (_e192 * (haze_6 + ((0.089 * metal::smoothstep(0.42, 0.78, _e183)) * _e201)));
    float sheen_2 = ((0.212 + (0.426 * grazing_2)) + (0.284 * edge_15)) + (0.293 * metal::smoothstep(0.82, 0.999, light_9));
    metal::float4 _e227 = tonemap((coat_5 + (polish * film)) + ((tint_10 * 0.052) * (1.0 - edge_15)));
    float _e229 = sat(sheen_2);
    return canopy_fsOutput { metal::float4(_e227.xyz, _e229) };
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
    metal::float2 corner_3 = metal::sign(metal::float3(s_4.local).xz);
    metal::float2 q_33 = metal::float3(s_4.local).xz - (corner_3 * metal::float2(1.88, 1.52));
    float r_18 = metal::length(q_33);
    float _e13 = metal::fwidth(r_18);
    float edge_16 = metal::max(0.006, _e13);
    float disk = metal::smoothstep(0.08, 0.12, r_18) * (1.0 - metal::smoothstep(1.21 - edge_16, 1.21 + edge_16, r_18));
    float _e32 = g.eye.w;
    float phase_5 = (((corner_3.x * corner_3.y) * ((_e32 * 28.0) + 0.48)) + (corner_3.x * 0.71)) + (corner_3.y * 0.32);
    metal::float2 _e51 = rotate(q_33, -(phase_5) - ((0.12 * r_18) * r_18));
    float blade = metal::abs(_e51.y);
    float width_3 = 0.078 + (0.32 * r_18);
    float sweep_1 = 1.0 - metal::smoothstep(0.06, width_3, blade);
    float paint_2 = metal::smoothstep(1.09, 1.115, r_18) * (1.0 - metal::smoothstep(1.15, 1.18, r_18));
    metal::float3 col_3 = metal::mix(metal::float3(0.018, 0.024, 0.031), metal::float3(0.87, 0.34, 0.027), paint_2);
    float alpha_7 = disk * ((0.058 + (0.34 * sweep_1)) + (0.11 * (1.0 - metal::smoothstep(0.12, 0.38, r_18))));
    float _e97 = g.sun.w;
    bool _e102 = at_night(g);
    metal::float4 _e106 = tonemap(col_3 * (!(_e102) ? (0.52 + (0.45 * _e97)) : 0.04));
    return rotor_fsOutput { metal::float4(_e106.xyz, alpha_7) };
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
) {
    const Survey input_1 = { varyings_17.p, varyings_17.type_normal, varyings_17.u, {}, varyings_17.vw, varyings_17.info };
    MeshIn _e1 = unpack_survey(input_1);
    metal::float4 _e5 = g.origin;
    metal::float3 p_89 = _e1.p - _e5.xyz;
    float _e16 = g.sun.w;
    float _e20 = periodShade(_e1.p, (_e16 > 0.5) ? _e1.c.x : _e1.c.y, g);
    bool _e22 = no_direct_sun(g);
    metal::float4 painted = metal::float4(0.0, 0.0, 0.0, _e22 ? 0.0 : _e20);
    metal::float4x4 _e30 = g.vp;
    const auto _tmp = Surface {_e30 * metal::float4(p_89, 1.0), p_89, _e1.n, painted, _e1.p, 0.0, metal::float2(0.0)};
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
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::depth2d<float, metal::access::sample> vessel_depth [[texture(13)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, device const metal::float4* blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_5 = { clip_12, varyings_18.p, varyings_18.n, varyings_18.paint, varyings_18.local, varyings_18.part, varyings_18.occlusion };
    metal::float4 _e1 = hills(s_5, g, noise_tex, repeat_samp, grove_atlas, twilight_map, shadow_sampler, sky_volume, district_depth, vessel_depth, ridge_mask, nativeScene, surfaceColors, blocks, _buffer_sizes);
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
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::depth2d<float, metal::access::sample> vessel_depth [[texture(13)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, device const metal::float4* blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_6 = { clip_13, varyings_19.p, varyings_19.n, varyings_19.paint, varyings_19.local, varyings_19.part, varyings_19.occlusion };
    if (s_6.local[1] < 0.0) {
        metal::discard_fragment();
    }
    metal::float4 _e5 = hills(s_6, g, noise_tex, repeat_samp, grove_atlas, twilight_map, shadow_sampler, sky_volume, district_depth, vessel_depth, ridge_mask, nativeScene, surfaceColors, blocks, _buffer_sizes);
    return mirror_ridge_fsOutput { _e5 };
}


struct vessel_vsInput {
    metal::float3 p [[attribute(0)]];
    metal::int4 type_normal [[attribute(1)]];
    float u [[attribute(2)]];
    metal::int2 vw [[attribute(3)]];
    float info [[attribute(4)]];
};
struct vessel_vsOutput {
    metal::float4 member_20 [[position]];
};
vertex vessel_vsOutput vessel_vs(
  vessel_vsInput varyings_20 [[stage_in]]
, uint slot [[instance_id]]
, constant Globals& g [[buffer(1)]]
, device const metal::float4* blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Survey input_2 = { varyings_20.p, varyings_20.type_normal, varyings_20.u, {}, varyings_20.vw, varyings_20.info };
    MeshIn _e2 = unpack_survey(input_2);
    metal::float3 _e3 = vessel_position(_e2, g);
    metal::float3 _e4 = vessel_light(_e3, slot, g, blocks, _buffer_sizes);
    float _e8 = blocks[589824].y;
    metal::float2 _e10 = vessel_uv(_e4, slot, static_cast<uint>(_e8));
    return vessel_vsOutput { metal::float4((_e10 * metal::float2(2.0, -2.0)) + metal::float2(-1.0, 1.0), 0.5 - (0.5 * _e4.z), 1.0) };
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
  settlement_vsInput varyings_21 [[stage_in]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
) {
    const Survey input_3 = { varyings_21.p, varyings_21.type_normal, varyings_21.u, {}, varyings_21.vw, varyings_21.info };
    MeshIn _e1 = unpack_survey(input_3);
    Surface _e2 = place(_e1, g, ridge_mask);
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
  land_vsInput varyings_22 [[stage_in]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
) {
    const MeshIn v_5 = { varyings_22.p, varyings_22.n, varyings_22.c, varyings_22.part };
    metal::float4 _e4 = g.origin;
    metal::float3 p_90 = v_5.p - _e4.xyz;
    metal::float3 _e9 = terrain_irradiance(v_5.p, v_5.n, g, noise_tex, repeat_samp, height_tex);
    float _e12 = grove_occlusion(v_5.c, v_5.p, g);
    metal::float4 payload_1 = metal::float4(_e9, _e12);
    metal::float4x4 _e16 = g.vp;
    const auto _tmp = Surface {_e16 * metal::float4(p_90, 1.0), p_90, v_5.n, payload_1, v_5.p, 0.0, metal::float2(0.0)};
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
    metal::float4 member_23 [[color(0)]];
};
fragment mirror_land_fsOutput mirror_land_fs(
  mirror_land_fsInput varyings_23 [[stage_in]]
, metal::float4 clip_14 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::depth2d<float, metal::access::sample> vessel_depth [[texture(13)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device const metal::float4* vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, device const metal::float4* blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_7 = { clip_14, varyings_23.p, varyings_23.n, varyings_23.paint, varyings_23.local, varyings_23.part, varyings_23.occlusion };
    float _e6 = g.origin.y;
    float _e13 = g.optics.x;
    if (((s_7.p.y + _e6) < 0.0) || ((_e13 > 0.5) && (s_7.part >= 91.0))) {
        metal::discard_fragment();
    }
    metal::float4 _e21 = landscape(s_7, s_7.part, g, noise_tex, repeat_samp, height_tex, grove_atlas, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vessel_depth, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, blocks, leafDepth, _buffer_sizes);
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
    metal::float4 member_24 [[color(0)]];
};
fragment land_fsOutput land_fs(
  land_fsInput varyings_24 [[stage_in]]
, metal::float4 clip_15 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::depth2d<float, metal::access::sample> vessel_depth [[texture(13)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device const metal::float4* vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, device const metal::float4* blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_8 = { clip_15, varyings_24.p, varyings_24.n, varyings_24.paint, varyings_24.local, varyings_24.part, varyings_24.occlusion };
    metal::float4 _e1 = landscape(s_8, s_8.part, g, noise_tex, repeat_samp, height_tex, grove_atlas, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vessel_depth, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, blocks, leafDepth, _buffer_sizes);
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
) {
    metal::float2 uv_31 = (metal::float2(static_cast<float>(i_3 % 385u), static_cast<float>(i_3 / 385u)) / metal::float2(192.0)) - metal::float2(1.0);
    float _e15 = grid_axis(uv_31.x);
    float _e17 = grid_axis(uv_31.y);
    metal::float4 _e21 = g.eye;
    metal::float2 xz_8 = metal::float2(_e15, _e17) + _e21.xz;
    metal::float4 _e26 = g.origin;
    metal::float2 xy_2 = xz_8 + _e26.xz;
    metal::float4 _e31 = g.eye;
    float d_21 = metal::length(xz_8 - _e31.xz);
    metal::float3 _e35 = ocean(xy_2, d_21, g);
    float _e36 = bed(xy_2, height_tex);
    float depth_7 = -(_e36);
    float _e40 = swell_depth(depth_7, g);
    float _e45 = g.origin.y;
    metal::float3 p_91 = metal::float3(xz_8.x, (_e35.x * _e40) - _e45, xz_8.y);
    metal::float3 norm_1 = metal::float3(-(_e35.y), 1.0, -(_e35.z));
    metal::float4x4 _e57 = g.vp;
    float _e71 = sun_visibility(metal::float3(xy_2.x, 0.0, xy_2.y), g, noise_tex, repeat_samp);
    const auto _tmp = Surface {_e57 * metal::float4(p_91, 1.0), p_91, norm_1, metal::float4(depth_7, 0.0, 0.0, 0.0), metal::float3(xy_2, _e35.x), 0.0, metal::float2(0.0, _e71)};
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
    metal::float4 member_26 [[color(0)]];
};
fragment sea_fsOutput sea_fs(
  sea_fsInput varyings_26 [[stage_in]]
, metal::float4 clip_16 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::depth2d<float, metal::access::sample> vessel_depth [[texture(13)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device const metal::float4* vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, device const metal::float4* blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, metal::texture2d<float, metal::access::sample> reflected [[texture(8)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_9 = { clip_16, varyings_26.p, varyings_26.n, varyings_26.paint, varyings_26.local, varyings_26.part, varyings_26.occlusion };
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
    metal::float3 v_40 = metal::normalize(_e5.xyz - s_9.p);
    metal::float4 _e12 = g.eye;
    metal::float3 ray_15 = _e12.xyz - s_9.p;
    float dist_20 = metal::length(ray_15);
    float aerial = metal::smoothstep(0.14, 0.42, v_40.y) * metal::smoothstep(150.0, 430.0, dist_20);
    float steady = 1.0 - (0.55 * metal::smoothstep(1200.0, 5200.0, dist_20));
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
    if (dist_20 < 760.0) {
        metal::float2 _e85 = gradient(w_4 / metal::float2(410.0), noise_tex, repeat_samp);
        metal::float2 _e91 = gradient(u_17 / metal::float2(173.0), noise_tex, repeat_samp);
        rough = (_e85 * 0.19) + (_e91 * 0.14);
    }
    if (dist_20 < 154.0) {
        metal::float2 _e100 = gradient(w_4 / metal::float2(62.0), noise_tex, repeat_samp);
        metal::float2 _e109 = gradient((u_17 + (drift_2 * 0.71)) / metal::float2(23.0), noise_tex, repeat_samp);
        shortwave = (_e100 * 0.091) + (_e109 * 0.054);
    }
    metal::float2 _e113 = rough;
    metal::float2 _e120 = shortwave;
    metal::float2 slope_6 = (_e113 * (1.0 - metal::smoothstep(145.0, 760.0, dist_20))) + (_e120 * (1.0 - metal::smoothstep(16.0, 154.0, dist_20)));
    if (dist_20 > 90.0) {
        metal::float3 _e133 = ocean(xz_9, dist_20, g);
        distant = _e133;
    }
    metal::float3 _e136 = distant;
    metal::float2 _e160 = gradient((xz_9 / metal::float2(3300.0)) + (drift_2 * 0.00023), noise_tex, repeat_samp);
    metal::float2 delta_5 = ((metal::mix(s_9.n.xz, -(_e136.yz), metal::smoothstep(90.0, 190.0, dist_20)) * (1.0 - metal::smoothstep(370.0, 2300.0, dist_20))) * (1.0 - (0.85 * aerial))) + ((_e160 * metal::smoothstep(150.0, 1200.0, dist_20)) * 0.055);
    metal::float2 _e169 = rotate(xz_9, 0.63);
    metal::float2 wind_2 = (_e169 * metal::float2(1.0, 3.1)) + drift_2;
    if ((dist_20 > 160.0) && (dist_20 < 8400.0)) {
        metal::float2 _e186 = gradient(wind_2 / metal::float2(2360.0), noise_tex, repeat_samp);
        metal::float2 _e192 = gradient(wind_2 / metal::float2(7400.0), noise_tex, repeat_samp);
        catspaw = (_e186 * 0.044) + (_e192 * 0.029);
    }
    float glint_3 = metal::smoothstep(160.0, 563.0, dist_20) * (1.0 - metal::smoothstep(2100.0, 8400.0, dist_20));
    metal::float2 slopes_1 = (delta_5 + (slope_6 * (0.61 + (0.23 * _e62)))) * (1.0 - (0.83 * metal::smoothstep(55.0, 690.0, dist_20)));
    metal::float2 _e220 = rotate(xz_9, 0.42);
    float _e228 = noise((_e220 * metal::float2(0.004, 0.022)) + (drift_2 * 0.003), noise_tex, repeat_samp);
    metal::float2 _e229 = catspaw;
    bool _e243 = period_has(PERIOD_STRONG_WAVES, g);
    metal::float2 chop = (slopes_1 + ((glint_3 * _e229) * ((0.37 + (1.47 * _e228)) + (0.45 * _e62)))) * (_e243 ? 1.22 : 1.0);
    metal::float3 n_38 = metal::normalize(metal::float3(chop.x, 1.0, chop.y));
    float _e252 = sat(metal::dot(n_38, v_40));
    metal::float3 r_19 = metal::reflect(-(v_40), n_38);
    metal::float4 _e257 = g.origin;
    metal::float3 _e267 = sky_from(_e257.xyz + s_9.p, metal::float3(r_19.x, metal::max(0.018, r_19.y), r_19.z), g, noise_tex, repeat_samp, twilight_map);
    metal::float4 _e270 = g.sun;
    metal::float3 light_10 = _e270.xyz;
    float _e274 = fbm(w_4 * 0.52, noise_tex, repeat_samp);
    bool _e275 = at_night(g);
    if (_e275) {
        metal::float4 _e280 = g.size;
        metal::float2 uv_32 = metal::clamp((s_9.clip.xy / _e280.xy) + ((chop * 0.065) * steady), metal::float2(0.002), metal::float2(0.998));
        float shimmer = (glint_3 * metal::pow(_e228, 4.0)) * (0.3 + _e62);
        metal::float3 _e298 = moon_water(r_19, _e252, g, noise_tex, repeat_samp, twilight_map);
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
        float f_12 = (_e333 * ((0.088 + (0.22 * metal::pow(1.0 - _e252, 3.0))) + (0.29 * highlights))) * _e347;
        return sea_fsOutput { metal::float4(surface_2 + ((mirror * metal::float3(0.66, 0.75, 0.82)) * f_12), 1.0) };
    }
    depth = s_9.paint.x;
    bool _e362 = period_has(PERIOD_COAST_SPRAY, g);
    float _e363 = depth;
    if ((_e362 && (_e363 < 26.0)) && (dist_20 < 1960.0)) {
        float _e370 = bed(xz_9, height_tex);
        float _e372 = depth;
        depth = metal::mix(-(_e370), _e372, metal::smoothstep(950.0, 1960.0, dist_20));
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
    if ((((_e430 > 0.5) && (_e433 < 6.0)) && (dist_20 < 360.0)) && (_e440 > 0.05)) {
        float _e445 = depth;
        metal::float3 floor_1 = metal::float3(xz_9.x, -(_e445), xz_9.y);
        bool _e451 = no_direct_sun(g);
        if (!(_e451)) {
            float _e453 = detail_sun(floor_1, dist_20, g, nativeScene);
            reef = _e453;
        }
        float _e456 = reef;
        metal::float3 _e458 = bottom;
        bottom = _e458 * metal::mix(0.32, 1.0, _e456);
        if (metal::all(metal::abs(xz_9 - metal::float2(3690.0, 21584.0)) < metal::float2(44.0, 65.0))) {
            metal::float3 rayIn = metal::refract(-(v_40), n_38, 0.751);
            metal::float4 _e475 = g.origin;
            float _e479 = depth;
            Bounce _e487 = reefHit(_e475.xyz + s_9.p, rayIn, (_e479 / metal::max(0.42, -(rayIn.y))) + 0.24, g, nativeScene, surfaceColors, _buffer_sizes);
            metal::float3 waterTint = metal::exp(metal::float3(-0.48, -0.18, -0.13) * _e487.d);
            metal::float3 _e495 = bottom;
            bottom = metal::mix(_e495, _e487.rgb * waterTint, _e487.weight * (1.0 - metal::smoothstep(165.0, 360.0, dist_20)));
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
    float _e562 = sat(metal::dot(v_40, -(light_10)));
    metal::float3 scattering = (metal::float3(0.005, 0.087, 0.066) * crest_1) * (0.38 + (_e554 ? 0.0 : _e562));
    if (!(_e554)) {
        float _e572 = flight_sun(s_9.p, g, shadow_tex, shadow_sampler);
        metal::float4 _e575 = g.origin;
        float _e579 = water_shadow(_e575.xyz + s_9.p, g, height_tex, ridge_mask);
        vis_1 = _e572 * (1.0 - (0.97 * _e579));
        float _e588 = g.optics.x;
        if (_e588 > 0.5) {
            metal::float4 _e593 = g.origin;
            float _e597 = town_sun(_e593.xyz + s_9.p, dist_20, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e598 = vis_1;
            vis_1 = _e598 * _e597;
        } else {
            float _e601 = district_shadow(s_9.p, g, shadow_sampler, district_depth);
            float _e602 = vis_1;
            vis_1 = _e602 * _e601;
        }
        metal::float4 _e606 = g.origin;
        metal::float3 water_world = _e606.xyz + s_9.p;
        float _e611 = vessel_sun(water_world, 0.0, g, shadow_sampler, vessel_depth, blocks, _buffer_sizes);
        float _e612 = vis_1;
        vis_1 = _e612 * _e611;
        float _e614 = detail_sun(water_world, dist_20, g, nativeScene);
        float _e615 = crown_sun(water_world, dist_20, g, repeat_samp, grove_atlas, shadow_sampler, blocks, leafDepth, _buffer_sizes);
        float _e617 = vis_1;
        vis_1 = _e617 * (_e614 * _e615);
    }
    float _e619 = vis_1;
    float direct_3 = _e619 * s_9.occlusion.y;
    float _e624 = water_light(direct_3);
    bool _e626 = period_has(PERIOD_LIT_WATER, g);
    float exposure_5 = _e554 ? 1.0 : (_e626 ? _e624 : 1.0);
    float _e634 = vis_1;
    float sky_light = _e554 ? 1.0 : metal::mix(0.55, 1.0, metal::smoothstep(0.02, 0.96, _e634));
    float swellTone = metal::mix(_e62, 0.5, 0.55 * aerial);
    body = ((absorb * (0.54 + (0.48 * swellTone))) + (scattering * 0.74)) * metal::mix(metal::float3(0.135, 0.176, 0.24), metal::float3(1.0), direct_3);
    whitecap = metal::float3(0.784, 0.895, 0.859) * metal::mix(0.23, 1.0, direct_3);
    specular = fres;
    bool _e676 = period_has(PERIOD_LIT_WATER, g);
    if (_e676) {
        metal::float3 deep = metal::mix(metal::float3(0.016, 0.011, 0.031), metal::float3(0.037, 0.021, 0.045), shelf_2);
        float _e694 = kelp;
        float _e697 = sand;
        metal::float3 sandGlow = metal::mix(metal::float3(0.041, 0.023, 0.049), metal::float3(0.113, 0.064, 0.078), (_e694 * 0.72) + (_e697 * 0.28));
        metal::float3 through_2 = metal::float3(0.047, 0.016, 0.025) * metal::mix(metal::smoothstep(0.26, 1.95, s_9.local[2]), 0.093 * swellSq, aerial);
        body = ((metal::mix(deep, sandGlow, shallows) * (0.76 + (0.43 * swellTone))) + through_2) * metal::mix(0.34, 1.0, direct_3);
        whitecap = metal::mix(metal::float3(0.05, 0.034, 0.076), metal::float3(0.63, 0.43, 0.5), direct_3);
        specular = 0.104 + (0.855 * metal::pow(1.0 - _e252, 3.6));
        mirrorTint = metal::float3(0.92, 0.83, 0.89);
    }
    metal::float3 _e747 = body;
    float _e755 = specular;
    c_2 = metal::mix(_e747, ((_e267 * (0.36 + (0.177 * swellTone))) * exposure_5) * sky_light, _e755);
    metal::float4 _e762 = g.size;
    metal::float2 uv_33 = s_9.clip.xy / _e762.xy;
    float _e769 = g.vp[0].x;
    float _e774 = g.vp[2].x;
    float _e781 = g.vp[0].y;
    float _e786 = g.vp[2].y;
    metal::float2 warp_1 = metal::float2(metal::dot(chop, metal::float2(_e769, _e774)), metal::dot(chop, metal::float2(_e781, _e786)));
    metal::float2 lookup = metal::clamp((uv_33 + ((warp_1 * metal::float2(0.079, 0.134)) * steady)) + metal::float2(0.0, (s_9.local[2] * 0.009) * (1.0 - aerial)), metal::float2(0.002), metal::float2(0.998));
    float _e815 = sat(metal::dot(r_19, light_10));
    float shine = _e554 ? 0.0 : _e815;
    float _e823 = g.atmosphere.w;
    if (_e823 > 0.0) {
        metal::float4 mirror_1 = reflected.sample(repeat_samp, lookup, metal::level(0.0));
        metal::float2 smudge = metal::float2(0.0005, 0.0018 + (0.0017 * _e62));
        metal::float4 _e840 = reflected.sample(repeat_samp, lookup + smudge, metal::level(0.0));
        metal::float4 _e845 = reflected.sample(repeat_samp, lookup - smudge, metal::level(0.0));
        metal::float4 blur_3 = 0.5 * (_e840 + _e845);
        metal::float4 mixed = metal::mix(mirror_1, blur_3, 0.61 * glint_3);
        reflection = mixed.xyz;
        float _e856 = g.atmosphere.w;
        float _e858 = sat(mixed.w);
        blocked = _e856 * _e858;
    }
    float sunpath = (glint_3 * (0.12 + (0.88 * _e228))) * (0.38 + (0.62 * _e62));
    metal::float3 _e870 = sunColor(g);
    float _e872 = blocked;
    float _e879 = vis_1;
    bool _e882 = period_has(PERIOD_LIT_WATER, g);
    metal::float3 _e906 = c_2;
    c_2 = _e906 + ((((_e870 * direct_3) * (1.0 - _e872)) * (_e882 ? metal::smoothstep(0.04, 0.46, _e879) : 1.0)) * (((((metal::pow(shine, 41.0) * 0.22) * sunpath) + (metal::pow(shine, 210.0) * 0.63)) + (metal::pow(shine, 950.0) * 4.78)) + (metal::pow(shine, 5500.0) * 14.0)));
    float _e908 = depth;
    float _e914 = g.eye.w;
    float _e918 = kelp;
    float phase_6 = (((_e908 * 0.57) + (_e914 * 0.315)) + (_e918 * 0.44)) + (0.74 * _e62);
    float front_1 = metal::fract(phase_6);
    float _e928 = depth;
    if (_e928 < 4.33) {
        float _e936 = noise((xz_9 + (drift_2 * 0.46)) * 0.62, noise_tex, repeat_samp);
        lace = _e936;
    }
    float _e941 = lace;
    float foamline = 1.0 - metal::smoothstep(0.045, 0.165, metal::abs((front_1 - 0.58) + (0.134 * (_e941 - 0.5))));
    float sheet = metal::smoothstep(0.12, 0.49, front_1) * (1.0 - metal::smoothstep(0.52, 0.76, front_1));
    float _e962 = depth;
    float _e972 = lace;
    float surf = (1.0 - metal::smoothstep(0.88, 4.33, _e962)) * ((0.065 + (foamline * 0.89)) + ((sheet * 0.54) * _e972));
    float _e978 = sand;
    float swash = ((shallows * metal::smoothstep(0.54, 0.92, _e978)) * metal::smoothstep(0.21, 0.62, _e274)) * 0.22;
    float breaking_1 = (metal::smoothstep(0.88, 1.55, s_9.local[2] + (0.136 * _e62)) * metal::smoothstep(0.54, 0.85, _e274)) * 0.62;
    float _e1015 = sat(swash + (((surf + (breaking_1 * (1.0 - metal::smoothstep(56.0, 206.0, dist_20)))) * metal::smoothstep(0.26, 0.66, _e274)) * 1.23));
    foam = _e1015;
    bool _e1018 = period_has(PERIOD_COAST_SPRAY, g);
    if (_e1018) {
        foam = ((metal::smoothstep(1.28, 2.25, s_9.local[2] + (0.17 * _e62)) * metal::smoothstep(0.38, 0.79, _e274)) * 0.55) * (1.0 - metal::smoothstep(150.0, 620.0, dist_20));
        float _e1039 = depth;
        if ((_e1039 < 7.6) && (dist_20 < 1960.0)) {
            float _e1045 = foam;
            float _e1046 = depth;
            float _e1048 = shore_wash(xz_9, _e1046, dist_20, 0.0, _e274, g, noise_tex, repeat_samp);
            foam = metal::max(_e1045, _e1048);
        }
    }
    metal::float3 _e1050 = c_2;
    metal::float3 _e1051 = whitecap;
    float _e1052 = foam;
    c_2 = metal::mix(_e1050, _e1051, _e1052);
    float _e1059 = g.optics.x;
    if ((_e1059 > 0.5) && (dist_20 < 3900.0)) {
        metal::float2 slopeRT = metal::mix((delta_5 * 0.44) + (chop * 0.16), chop, metal::smoothstep(62.0, 240.0, dist_20));
        metal::float3 rayRT = metal::reflect(-(v_40), metal::normalize(metal::float3(slopeRT.x, 1.0, slopeRT.y)));
        metal::float4 _e1083 = g.origin;
        Bounce _e1095 = scene_ray((_e1083.xyz + s_9.p) + metal::float3(0.0, 0.035, 0.0), rayRT, dist_20 * 0.001, dist_20, true, g, noise_tex, repeat_samp, height_tex, twilight_map, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, _buffer_sizes);
        coverage = _e1095.weight * (1.0 - metal::smoothstep(2350.0, 3900.0, dist_20));
        float _e1109 = sat(metal::dot(v_40, metal::normalize(metal::float3(slopeRT.x, 1.0, slopeRT.y))));
        float spec_2 = 0.042 + (0.91 * metal::pow(1.0 - _e1109, 3.8));
        metal::float3 _e1118 = body;
        metal::float3 _e1125 = mirrorTint;
        bool _e1127 = period_has(PERIOD_LIT_WATER, g);
        float _e1130 = specular;
        bool _e1132 = period_has(PERIOD_LIT_WATER, g);
        metal::float3 bounce_1 = metal::mix(_e1118, (_e1095.rgb * exposure_5) * (_e1127 ? _e1125 : metal::float3(0.77, 0.88, 0.94)), _e1132 ? _e1130 : spec_2);
        metal::float3 _e1135 = c_2;
        metal::float3 _e1136 = whitecap;
        float _e1137 = foam;
        float _e1139 = coverage;
        c_2 = metal::mix(_e1135, metal::mix(bounce_1, _e1136, _e1137), _e1139);
    }
    metal::float3 _e1141 = c_2;
    metal::float3 _e1143 = fog(_e1141, s_9.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e1144 = tonemap(_e1143);
    value = _e1144.xyz;
    float off_1 = metal::length(ray_15.xz);
    bool _e1149 = afterglow(g);
    if (_e1149 && (off_1 > 23500.0)) {
        metal::float3 rd_13 = -(v_40);
        float _e1157 = g.atmosphere.x;
        float _e1163 = g.climate.x;
        if ((_e1157 <= 0.0) && (_e1163 == 0.0)) {
            metal::float4 _e1169 = g.origin;
            metal::float4 _e1173 = g.eye;
            metal::float3 eye_12 = _e1169.xyz + _e1173.xyz;
            float veil_1 = (1.0 - metal::smoothstep(0.0, 0.046, metal::abs(rd_13.y))) * metal::exp(-(metal::max(0.0, eye_12.y)) * 0.00144);
            metal::float3 _e1191 = twilight_distance(rd_13, eye_12, g, noise_tex, repeat_samp, twilight_map);
            metal::float3 _e1192 = marine_scatter(rd_13, g);
            metal::float3 far_3 = metal::mix(_e1191, _e1192, 0.24 * veil_1);
            metal::float3 _e1196 = value;
            metal::float4 _e1197 = tonemap(far_3);
            value = metal::mix(_e1196, _e1197.xyz, metal::smoothstep(23500.0, 34500.0, off_1));
        }
    }
    float _e1215 = g.optics.x;
    float baseReflect = (_e1215 > 0.5) ? metal::mix(0.062, 0.19, metal::smoothstep(0.18, 0.84, 1.0 - _e252)) : 0.163;
    float _e1219 = coverage;
    float _e1223 = water_reflection_visibility(s_9.p, g);
    float _e1228 = g.atmosphere.w;
    float _e1233 = foam;
    float _e1242 = blocked;
    float _e1249 = sat(((baseReflect + (0.72 * fres)) * (1.0 - _e1233)) * (1.0 - ((0.75 * metal::smoothstep(0.967, 0.999, shine)) * (1.0 - _e1242))));
    float factor = (((1.0 - _e1219) * _e1223) * _e1228) * _e1249;
    metal::float3 _e1251 = value;
    metal::float3 _e1252 = reflection;
    metal::float3 _e1253 = mirrorTint;
    float _e1259 = blocked;
    return sea_fsOutput { metal::float4(metal::mix(_e1251, ((_e1252 * _e1253) * metal::sqrt(exposure_5)) * metal::mix(metal::sqrt(sky_light), 1.0, _e1259), factor), 1.0) };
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
  traffic_vsInput varyings_27 [[stage_in]]
, constant Globals& g [[buffer(1)]]
) {
    const auto xyz = varyings_27.xyz;
    const auto normal = varyings_27.normal;
    const auto coat = varyings_27.coat;
    const auto center = varyings_27.center;
    const auto q_1 = varyings_27.q_1;
    const auto tint = varyings_27.tint;
    metal::float4 _e8 = g.origin;
    metal::float3 anchor = center - _e8.xyz;
    metal::float4 _e15 = g.eye;
    float scale_4 = 1.0 - metal::smoothstep(1100.0, 1350.0, metal::distance(anchor, _e15.xyz));
    metal::float3 _e21 = car_rot(q_1, xyz);
    metal::float3 p_92 = anchor + (_e21 * scale_4);
    metal::float3 paint_3 = (coat.w > 0.5) ? coat.xyz : (coat.xyz * tint);
    metal::float4x4 _e33 = g.vp;
    metal::float3 _e37 = car_rot(q_1, normal);
    const auto _tmp = Surface {_e33 * metal::float4(p_92, 1.0), p_92, _e37, metal::float4(paint_3, coat.w), xyz, 0.0, metal::float2(0.0)};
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
    metal::float4 member_28 [[color(0)]];
};
fragment traffic_fsOutput traffic_fs(
  traffic_fsInput varyings_28 [[stage_in]]
, metal::float4 clip_17 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, device const metal::float4* blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_10 = { clip_17, varyings_28.p, varyings_28.n, varyings_28.paint, varyings_28.local, varyings_28.part, varyings_28.occlusion };
    float direct = 0.0;
    metal::float3 c_3 = {};
    metal::float3 n_39 = metal::normalize(s_10.n);
    bool _e5 = no_direct_sun(g);
    if (!(_e5)) {
        float _e8 = flight_sun(s_10.p, g, shadow_tex, shadow_sampler);
        metal::float4 _e11 = g.origin;
        metal::float4 _e18 = g.eye;
        float _e22 = crown_sun(_e11.xyz + s_10.p, metal::length(s_10.p - _e18.xyz), g, repeat_samp, grove_atlas, shadow_sampler, blocks, leafDepth, _buffer_sizes);
        direct = _e8 * _e22;
        metal::float4 _e26 = g.origin;
        float _e30 = horizon_shadow(_e26.xyz + s_10.p, g, ridge_mask);
        float _e35 = direct;
        direct = _e35 * (1.0 - (0.97 * _e30));
        float _e40 = g.optics.x;
        if (_e40 > 0.5) {
            metal::float4 _e45 = g.origin;
            metal::float4 _e52 = g.eye;
            float _e56 = town_sun(_e45.xyz + s_10.p, metal::length(s_10.p - _e52.xyz), g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e57 = direct;
            direct = _e57 * _e56;
        } else {
            float _e60 = district_shadow(s_10.p, g, shadow_sampler, district_depth);
            float _e61 = direct;
            direct = _e61 * _e60;
        }
    }
    metal::float4 _e65 = g.sun;
    float _e68 = sat(metal::dot(n_39, _e65.xyz));
    float _e69 = direct;
    float sun_12 = _e68 * _e69;
    float kind = s_10.paint.w;
    metal::float4 _e76 = g.eye;
    metal::float3 view_4 = metal::normalize(s_10.p - _e76.xyz);
    metal::float3 ray_16 = metal::reflect(view_4, n_39);
    metal::float3 _e92 = sunColor(g);
    c_3 = s_10.paint.xyz * ((metal::float3(0.34, 0.39, 0.45) + metal::float3(0.14 * n_39.y)) + ((_e92 * 0.86) * sun_12));
    if ((kind < 0.5) || (metal::abs(kind - 2.0) < 0.5)) {
        float gloss_2 = (kind > 1.0) ? 0.29 : 0.052;
        float _e125 = sat(0.45 + (0.72 * ray_16.y));
        metal::float3 _e128 = c_3;
        c_3 = _e128 + (metal::mix(metal::float3(0.12, 0.16, 0.21), metal::float3(0.51, 0.69, 0.89), _e125) * gloss_2);
        metal::float3 _e130 = sunColor(g);
        float _e131 = direct;
        metal::float4 _e137 = g.sun;
        float _e140 = sat(metal::dot(ray_16, _e137.xyz));
        metal::float3 _e144 = c_3;
        c_3 = _e144 + (((_e130 * _e131) * 0.67) * metal::pow(_e140, 48.0));
    }
    bool _e146 = at_night(g);
    if (_e146) {
        metal::float4 _e156 = g.origin;
        metal::float3 _e159 = street_lux(s_10.p + _e156.xyz, n_39, blocks, _buffer_sizes);
        c_3 = s_10.paint.xyz * (metal::float3(0.003, 0.005, 0.009) + _e159);
        if (kind > 2.5) {
            c_3 = (s_10.local[2] > 0.0) ? metal::float3(3.6, 3.15, 2.28) : metal::float3(3.8, 0.013, 0.003);
        }
    } else {
        if (kind > 2.5) {
            float _e186 = g.sun.w;
            metal::float3 _e189 = c_3;
            c_3 = _e189 + (s_10.paint.xyz * metal::mix(2.4, 0.37, _e186));
        }
    }
    metal::float3 _e191 = c_3;
    metal::float3 _e193 = fog(_e191, s_10.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e194 = tonemap(_e193);
    return traffic_fsOutput { _e194 };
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
  headlights_vsInput varyings_29 [[stage_in]]
, uint vid [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    const auto center_1 = varyings_29.center_1;
    const auto q_2 = varyings_29.q_2;
    const auto tint_1 = varyings_29.tint_1;
    const auto nose = varyings_29.nose;
    metal::float3 local = {};
    type_17 corner_4 = type_17 {metal::float2(-1.0, 0.0), metal::float2(1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 0.0), metal::float2(1.0, 1.0), metal::float2(-1.0, 1.0)};
    uint i_26 = vid / 6u;
    metal::float2 uv_34 = corner_4.inner[vid % 6u];
    metal::float4 _e31 = g.origin;
    metal::float3 anchor_1 = center_1 - _e31.xyz;
    metal::float4 _e36 = g.eye;
    float dist_21 = metal::distance(anchor_1, _e36.xyz);
    bool front_2 = i_26 < 3u;
    float side_13 = ((i_26 % 2u) == 0u) ? 1.0 : -1.0;
    float sign_z = front_2 ? 1.0 : -1.0;
    float scale_5 = 1.0 - metal::smoothstep(1100.0, 1350.0, dist_21);
    float width_4 = (nose > 2.64) ? 0.94 : 0.73;
    float height_3 = (nose > 2.64) ? 0.9 : 0.65;
    float radius_6 = metal::clamp(0.32 + (dist_21 * 0.0016), 0.32, 0.66);
    local = metal::float3((side_13 * width_4) + (corner_4.inner[vid % 6u].x * radius_6), height_3 + (((corner_4.inner[vid % 6u].y - 0.5) * radius_6) * 1.58), sign_z * (nose + 0.055));
    if (i_26 == 0u) {
        local = metal::float3((1.25 + (corner_4.inner[vid % 6u].y * 2.6)) * corner_4.inner[vid % 6u].x, 0.11, nose + (corner_4.inner[vid % 6u].y * 16.0));
    }
    metal::float3 _e104 = local;
    metal::float3 _e105 = car_rot(q_2, _e104);
    metal::float3 p_93 = anchor_1 + (_e105 * scale_5);
    metal::float3 _e111 = car_rot(q_2, metal::float3(0.0, 0.0, sign_z));
    metal::float4 _e114 = g.eye;
    float facing_2 = metal::dot(_e111, metal::normalize(_e114.xyz - anchor_1));
    metal::float3 glow_2 = front_2 ? metal::float3(1.0, 0.928, 0.767) : metal::float3(1.0, 0.025, 0.008);
    metal::float4x4 _e130 = g.vp;
    const auto _tmp = Surface {_e130 * metal::float4(p_93, 1.0), p_93, metal::float3(0.0, 1.0, 0.0), metal::float4(glow_2, scale_5), metal::float3(uv_34, facing_2), static_cast<float>(i_26), metal::float2(dist_21, width_4)};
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
    metal::float4 member_30 [[color(0)]];
};
fragment headlights_fsOutput headlights_fs(
  headlights_fsInput varyings_30 [[stage_in]]
, metal::float4 clip_18 [[position]]
) {
    const Surface s_11 = { clip_18, varyings_30.p, varyings_30.n, varyings_30.paint, varyings_30.local, varyings_30.part, varyings_30.occlusion };
    float a_1 = 0.0;
    metal::float2 uv_35 = metal::float3(s_11.local).xy;
    if (s_11.part < 0.5) {
        float spread_1 = 0.34 + (1.56 * uv_35.y);
        float x_10 = (1.25 + (uv_35.y * 2.6)) * metal::abs(uv_35.x);
        float _e25 = sq((x_10 - s_11.occlusion.y) / spread_1);
        float lobes = metal::exp(-(_e25));
        a_1 = ((0.52 * lobes) * (1.0 - metal::smoothstep(0.02, 1.0, uv_35.y))) * metal::smoothstep(0.0, 0.08, uv_35.y);
        float _e49 = a_1;
        a_1 = _e49 * (1.0 - metal::smoothstep(500.0, 950.0, s_11.occlusion.x));
    } else {
        float d_22 = metal::length(metal::float2(uv_35.x, (uv_35.y * 2.0) - 1.0));
        a_1 = (1.0 - metal::smoothstep(0.41, 1.0, d_22)) * metal::smoothstep(-0.02, 0.24, s_11.local[2]);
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
  spray_vsInput varyings_31 [[stage_in]]
, uint vid_1 [[vertex_id]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const TrailIn v_6 = { varyings_31.anchor, varyings_31.track, varyings_31.flow };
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
    uint id_8 = vid_1 / 6u;
    float sign_x_1 = ((id_8 % 2u) == 1u) ? 1.0 : -1.0;
    float k_16 = (sign_x_1 > 0.0) ? v_6.flow.y : v_6.flow.x;
    uint j_5 = id_8 / 2u;
    float seed_4 = static_cast<float>(((static_cast<uint>(v_6.anchor.w) * 73u) + (id_8 * 179u)) % 1021u);
    float _e36 = hash(seed_4);
    float _e39 = hash(seed_4 + 1.3);
    float _e42 = hash(seed_4 + 3.7);
    float _e45 = hash(seed_4 + 7.0);
    float _e50 = g.eye.w;
    float time = metal::max(0.0, _e50 - v_6.track.w);
    metal::float2 u_18 = metal::float2(-(v_6.track.y), v_6.track.x);
    float _e63 = sat(k_16 * 1.38);
    float power_2 = metal::sqrt(_e63);
    float fade_5 = metal::smoothstep(0.0, 0.026, time);
    float speed_1 = metal::clamp(v_6.track.z / 250.0, 0.55, 1.47);
    float age = time * (0.91 + (0.21 * _e36));
    float phase_7 = v_6.anchor.w;
    float burst = (0.84 + (0.32 * metal::sin((phase_7 * 0.373) + (sign_x_1 * 2.4)))) + (0.22 * metal::cos((phase_7 * 0.807) - (sign_x_1 * 0.5)));
    float radius_7 = ((1.46 + (2.6 * burst)) + (0.89 * metal::sin(phase_7 * 2.81))) + ((((4.0 + (39.0 * power_2)) * speed_1) * age) / (1.0 + (age * 1.56)));
    float peak = ((metal::pow(age, 0.78) * metal::exp(-(age) * 3.94)) * power_2) * burst;
    height = (peak * (16.0 + (13.0 * _e36))) * v_6.flow.w;
    side = ((radius_7 * (0.67 + (0.56 * _e42))) + (0.9 * _e39)) + ((metal::sin((11.0 * age) + (2.7 * _e42)) * peak) * 10.0);
    alpha = (fade_5 * k_16) * 1.26;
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
            float t_13 = age * (0.8 + (0.42 * _e42));
            side = ((1.6 + (burst * 2.28)) + (_e42 * 2.11)) + (((t_13 * (12.0 + (53.0 * _e39))) * power_2) / (1.0 + (t_13 * 1.04)));
            height = ((((t_13 * (6.0 + (_e36 * 42.0))) * power_2) * v_6.flow.w) - ((8.5 * t_13) * t_13)) / (1.0 + (t_13 * 2.2));
            float _e274 = sat(t_13);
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
    metal::float2 local_11 = drift_3 + breeze;
    float _e395 = height;
    metal::float3 p_94 = v_6.anchor.xyz + metal::float3(local_11.x, _e395 + ((_e36 - 0.5) * 0.63), local_11.y);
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
    Particle _e446 = billboard(p_94, _e419, _e420, _e421, metal::float4(metal::mix(metal::float3(0.633, 0.77, 0.89), metal::float3(0.99, 0.933, 0.806), _e433) * (_e437 ? 0.073 : 1.0), _e440), metal::float2(_e442, _e42 * 27.0), g);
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
    float side_14 = (vid_2 >= 36u) ? 1.0 : -1.0;
    uint face_1 = (vid_2 / 6u) % 6u;
    uint axis_5 = face_1 / 2u;
    float sign_dir = ((face_1 % 2u) == 1u) ? 1.0 : -1.0;
    metal::float3 _e19 = flame_extent(g);
    metal::float3 center_10 = metal::float3(0.0, 0.0, _e19.z);
    metal::float3 _e29 = arcJetTurn(metal::float3(1.0, 0.0, 0.0), side_14, 1.0, g);
    metal::float3 _e35 = arcJetTurn(metal::float3(0.0, 1.0, 0.0), side_14, 1.0, g);
    metal::float3 _e41 = arcJetTurn(metal::float3(0.0, 0.0, 1.0), side_14, 1.0, g);
    metal::float3x3 basis_3 = metal::float3x3(_e29, _e35, _e41);
    metal::float3 _e43 = arcSocket(side_14, g);
    metal::float3 pin_2 = _e43 + (basis_3 * metal::float3(0.0, 0.0, 0.6));
    metal::float4x4 _e53 = g.body;
    metal::float4 _e57 = g.eye;
    metal::float3 eye_13 = metal::transpose(basis_3) * ((metal::transpose(_e53) * metal::float4(_e57.xyz, 0.0)).xyz - pin_2);
    metal::float2 _e67 = corner(vid_2 % 6u);
    q_3 = center_10;
    float _e72 = q_3[axis_5];
    q_3[axis_5] = _e72 + (sign_dir * _e19[axis_5]);
    float _e86 = q_3[(axis_5 + 1u) % 3u];
    q_3[(axis_5 + 1u) % 3u] = _e86 + (_e67.x * _e19[(axis_5 + 1u) % 3u]);
    float _e100 = q_3[(axis_5 + 2u) % 3u];
    q_3[(axis_5 + 2u) % 3u] = _e100 + (_e67.y * _e19[(axis_5 + 2u) % 3u]);
    metal::float4x4 _e104 = g.body;
    metal::float3 _e105 = q_3;
    metal::float4 world_3 = _e104 * metal::float4(pin_2 + (basis_3 * _e105), 1.0);
    metal::float4x4 _e113 = g.vp;
    clip = _e113 * metal::float4(world_3.xyz, 1.0);
    if (((eye_13[axis_5] - center_10[axis_5]) * sign_dir) <= _e19[axis_5]) {
        clip = metal::float4(0.0, 0.0, -1.0, 1.0);
    }
    metal::float4 _e130 = clip;
    metal::float3 _e131 = q_3;
    const auto _tmp = Flame {_e130, _e131, eye_13, side_14};
    return plume_vsOutput { _tmp.clip, _tmp.q, _tmp.eye, _tmp.side };
}


struct plume_fsInput {
    metal::float3 q [[user(loc0), center_perspective]];
    metal::float3 eye [[user(loc1), center_perspective]];
    float side [[user(loc2), center_perspective]];
};
struct plume_fsOutput {
    metal::float4 member_33 [[color(0)]];
};
fragment plume_fsOutput plume_fs(
  plume_fsInput varyings_33 [[stage_in]]
, metal::float4 clip_19 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const Flame f_1 = { clip_19, varyings_33.q, varyings_33.eye, varyings_33.side };
    metal::float3 color_1 = metal::float3(0.0);
    int i_4 = 0;
    metal::float3 v_41 = metal::normalize(f_1.q - f_1.eye);
    metal::float3 _e5 = flame_extent(g);
    metal::float3 end_5 = (_e5 * metal::sign(v_41)) + metal::float3(0.0, 0.0, _e5.z);
    metal::float3 far_4 = metal::select(metal::float3(10000.0), (end_5 - f_1.q) / metal::select(metal::float3(1.0), v_41, metal::abs(v_41) > metal::float3(0.00001)), metal::abs(v_41) > metal::float3(0.00001));
    float segment = metal::max(0.0, metal::min(far_4.x, metal::min(far_4.y, far_4.z)));
    int samples = static_cast<int>(metal::clamp(metal::ceil(segment * 4.0), 9.0, 24.0));
    float dt_1 = segment / static_cast<float>(samples);
    float b_12 = g.power.z;
    float time_1 = g.eye.w;
    float phase_8 = (f_1.side * 2.41) + (time_1 * 8.1);
    bool loop_init_18 = true;
    while(true) {
        if (!loop_init_18) {
            int _e244 = i_4;
            i_4 = _e244 + 1;
        }
        loop_init_18 = false;
        int _e65 = i_4;
        if (_e65 < samples) {
        } else {
            break;
        }
        {
            int _e68 = i_4;
            metal::float3 p_95 = f_1.q + ((v_41 * (static_cast<float>(_e68) + 0.5)) * dt_1);
            float u_19 = p_95.z / (2.0 * _e5.z);
            float phase_z = (p_95.z * 4.3) - phase_8;
            metal::float2 bend_3 = ((metal::float2(metal::sin(phase_z * 0.53), metal::cos(phase_z * 0.77)) * u_19) * u_19) * 0.115;
            float baseRadius_1 = metal::length(p_95.xy);
            if (baseRadius_1 > 0.99) {
                continue;
            }
            float _e114 = noise3_(metal::float3(p_95.xy * 6.4, (p_95.z * 1.96) - (time_1 * 8.0)) + metal::float3(f_1.side * 6.0), noise_tex, repeat_samp);
            metal::float2 rad = (p_95.xy + bend_3) / metal::float2(0.65 - (0.225 * u_19), 0.197 + (0.2 * u_19));
            float r_20 = metal::mix(metal::max(metal::abs(rad.x), metal::abs(rad.y)), metal::length(rad), metal::smoothstep(0.0, 0.48, u_19));
            float pulse_1 = 0.72 + (0.28 * metal::cos(((p_95.z * 5.1) + (0.22 * metal::sin(phase_8))) + ((p_95.z * p_95.z) * 0.32)));
            float d_23 = r_20 + ((0.11 + (0.43 * u_19)) * (_e114 - 0.5));
            float core_1 = 1.0 - metal::smoothstep(0.07, 0.72 * pulse_1, d_23);
            float fringe_1 = 1.0 - metal::smoothstep(0.53, 1.18, d_23);
            float _e188 = noise(metal::float2((p_95.x * 14.0) + (p_95.z * 0.21), (p_95.y * 16.0) + (phase_8 * 0.41)), noise_tex, repeat_samp);
            float decay = ((1.0 - metal::smoothstep(0.04, 1.0, u_19)) * (0.39 + (0.91 * _e114))) * (0.59 + (0.82 * _e188));
            metal::float3 fire = metal::mix(metal::float3(1.0, 0.182, 0.026), metal::float3(0.59, 0.18, 0.27), metal::smoothstep(0.09, 0.72, u_19));
            float glints = 1.0 - metal::smoothstep(0.032, 0.24, metal::abs(d_23 - (0.71 * pulse_1)));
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
    metal::float4 member_34 [[color(0)]];
};
fragment spray_fsOutput spray_fs(
  spray_fsInput varyings_34 [[stage_in]]
, metal::float4 pos_8 [[position]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const Particle v_7 = { pos_8, varyings_34.uv, {}, varyings_34.tint, varyings_34.brush };
    float density = {};
    float r_21 = metal::dot(v_7.uv, v_7.uv);
    if (r_21 >= 1.0) {
        metal::discard_fragment();
    }
    density = (1.0 - r_21) * (1.0 - r_21);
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
  crest_vsInput varyings_35 [[stage_in]]
, uint vid_3 [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    const TrailIn prev = { varyings_35.anchor, varyings_35.track, varyings_35.flow };
    const auto next_anchor = varyings_35.next_anchor;
    const auto next_track = varyings_35.next_track;
    const auto next_flow = varyings_35.next_flow;
    metal::float2 _e7 = corner(vid_3 % 6u);
    metal::float2 uv_36 = (_e7 * 0.5) + metal::float2(0.5);
    if ((next_anchor.w - prev.anchor.w) != 1.0) {
        const auto _tmp = Crest {metal::float4(0.0, 0.0, -1.0, 1.0), metal::float3(0.0), metal::float2(0.0)};
        return crest_vsOutput { _tmp.pos, _tmp.st, _tmp.amp };
    }
    TrailIn v_42 = TrailIn {(uv_36.y > 0.5) ? next_anchor : prev.anchor, (uv_36.y > 0.5) ? next_track : prev.track, (uv_36.y > 0.5) ? next_flow : prev.flow};
    float sign_x_2 = (vid_3 >= 72u) ? 1.0 : -1.0;
    float force = (sign_x_2 > 0.0) ? v_42.flow.y : v_42.flow.x;
    float t_14 = (static_cast<float>((vid_3 / 6u) % 12u) + uv_36.x) / 12.0;
    float _e69 = g.eye.w;
    float age_1 = _e69 - v_42.track.w;
    float ph = v_42.anchor.w;
    float pulse_2 = (0.88 + (0.189 * metal::sin((ph * 0.62) + (sign_x_2 * 1.4)))) + (0.096 * metal::cos((ph * 1.7) + sign_x_2));
    float _e94 = sat(force * 1.35);
    float K = metal::sqrt(_e94) * pulse_2;
    float lift_1 = (metal::smoothstep(0.0, 0.106, age_1) * (1.0 - metal::smoothstep(0.21, 0.63, age_1))) * K;
    float curve_2 = (t_14 * 2.47) + (age_1 * 1.5);
    float r_22 = ((3.4 + ((age_1 * 30.0) * K)) + (metal::sin(ph * 0.41) * 0.47)) + (lift_1 * ((2.08 * metal::sin(curve_2 * 1.65)) + (1.62 * t_14)));
    metal::float2 right_7 = metal::float2(-(v_42.track.y), v_42.track.x);
    metal::float2 xz_10 = v_42.anchor.xz + (right_7 * ((sign_x_2 * r_22) + ((v_42.flow.z * age_1) * 9.0)));
    metal::float4 _e152 = g.origin;
    metal::float3 _e156 = ocean(xz_10 + _e152.xz, 0.0, g);
    float level_2 = _e156.x;
    float y_13 = (level_2 - 0.3) + (((lift_1 * 2.28) * (1.0 - metal::cos(curve_2))) * v_42.flow.w);
    metal::float4x4 _e172 = g.vp;
    metal::float4 pos_9 = _e172 * metal::float4(xz_10.x, v_42.anchor.y + y_13, xz_10.y, 1.0);
    const auto _tmp = Crest {pos_9, metal::float3(ph * 0.48, t_14, age_1), metal::float2(lift_1, force)};
    return crest_vsOutput { _tmp.pos, _tmp.st, _tmp.amp };
}


struct crest_fsInput {
    metal::float3 st [[user(loc0), center_perspective]];
    metal::float2 amp [[user(loc1), center_perspective]];
};
struct crest_fsOutput {
    metal::float4 member_36 [[color(0)]];
};
fragment crest_fsOutput crest_fs(
  crest_fsInput varyings_36 [[stage_in]]
, metal::float4 pos_10 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const Crest v_8 = { pos_10, varyings_36.st, varyings_36.amp };
    float _e7 = fbm(v_8.st.xy * metal::float2(0.81, 5.71), noise_tex, repeat_samp);
    float t_15 = v_8.st.y;
    float k_17 = 1.0 - metal::smoothstep(0.72, 1.15, t_15 + (0.38 * (0.48 - _e7)));
    float white_1 = metal::smoothstep(0.1, 0.78, t_15) * (0.28 + (0.8 * _e7));
    metal::float4 _e36 = g.sun;
    float _e39 = sat(metal::dot(metal::normalize(metal::float3(0.23, 1.0, t_15 - 0.4)), _e36.xyz));
    bool _e41 = no_direct_sun(g);
    bool _e42 = at_night(g);
    float sunlight = (_e41 && !(_e42)) ? 0.0 : _e39;
    float thin_1 = metal::smoothstep(0.53, 0.99, t_15);
    metal::float3 _e57 = sunColor(g);
    metal::float3 backlit = metal::mix(metal::float3(0.263, 0.418, 0.476), metal::float3(0.84, 0.897, 0.916) * _e57, 0.45 + (0.51 * sunlight));
    metal::float3 c_29 = metal::mix(metal::float3(0.022, 0.167, 0.232), backlit, white_1) + (thin_1 * metal::float3(0.049, 0.068, 0.076));
    float a_28 = ((v_8.amp.x * (0.075 + (0.59 * metal::smoothstep(0.37, 0.75, _e7)))) * k_17) * metal::smoothstep(0.0, 0.19, t_15);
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
  obstruction_vsInput varyings_37 [[stage_in]]
, uint vid_4 [[vertex_id]]
, constant Globals& g [[buffer(1)]]
) {
    const auto lamp = varyings_37.lamp;
    metal::float4 _e10 = g.origin;
    metal::float3 centre_2 = (lamp.xyz + metal::float3(0.0, 1.07, 0.0)) - _e10.xyz;
    metal::float4 _e15 = g.eye;
    float d_24 = metal::length(centre_2 - _e15.xyz);
    float _e22 = g.eye.w;
    float phase_9 = metal::fract((_e22 * 0.72) + lamp.w);
    float flash_2 = 1.0 - metal::smoothstep(0.055, 0.17, metal::abs(phase_9 - 0.5));
    float _e41 = g.sun.w;
    bool _e48 = at_night(g);
    float energy = _e48 ? (0.114 + (0.66 * flash_2)) : (metal::mix(0.39, 0.085, _e41) + flash_2);
    float fade_6 = 1.0 - metal::smoothstep(2100.0, 4350.0, d_24);
    metal::float4x4 _e57 = g.vp;
    metal::float4 clip_20 = _e57 * metal::float4(centre_2, 1.0);
    float _e65 = g.vp[0].y;
    float _e70 = g.vp[1].y;
    float _e75 = g.vp[2].y;
    float f_13 = metal::length(metal::float3(_e65, _e70, _e75));
    float _e85 = g.sun.w;
    bool _e88 = at_night(g);
    float _e94 = g.size.y;
    float radius_8 = metal::max(0.54, (clip_20.w * (_e88 ? 8.0 : metal::mix(15.0, 10.0, _e85))) / (f_13 * _e94));
    metal::float2 _e98 = corner(vid_4);
    Particle _e108 = billboard(centre_2, _e98, metal::float2(radius_8), 0.0, metal::float4(1.0, 0.016, 0.004, energy * fade_6), metal::float2(flash_2, 0.0), g);
    const auto _tmp = _e108;
    return obstruction_vsOutput { _tmp.pos, _tmp.uv, _tmp.tint, _tmp.brush };
}


struct obstruction_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float4 tint [[user(loc1), center_perspective]];
    metal::float2 brush [[user(loc2), center_perspective]];
};
struct obstruction_fsOutput {
    metal::float4 member_38 [[color(0)]];
};
fragment obstruction_fsOutput obstruction_fs(
  obstruction_fsInput varyings_38 [[stage_in]]
, metal::float4 pos_11 [[position]]
) {
    const Particle v_9 = { pos_11, varyings_38.uv, {}, varyings_38.tint, varyings_38.brush };
    float r_23 = metal::dot(v_9.uv, v_9.uv);
    float core_2 = metal::exp(-19.0 * r_23);
    float halo = metal::exp(-5.3 * r_23);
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
  deck_vsInput varyings_39 [[stage_in]]
, constant Globals& g [[buffer(1)]]
) {
    const MeshIn v_10 = { varyings_39.p, varyings_39.n, varyings_39.c, varyings_39.part };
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
    metal::float4 member_40 [[color(0)]];
};
fragment deck_fsOutput deck_fs(
  deck_fsInput varyings_40 [[stage_in]]
, metal::float4 clip_21 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> letters [[texture(2)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, device const metal::float4* blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_12 = { clip_21, varyings_40.p, varyings_40.n, varyings_40.paint, varyings_40.local, varyings_40.part, varyings_40.occlusion };
    float reach = 0.0;
    metal::float3 c_4 = {};
    metal::float3 env_1 = {};
    float id_9 = s_12.part;
    metal::float3 p_96 = s_12.local;
    metal::float3 n_40 = metal::normalize(s_12.n);
    metal::float4 _e7 = g.eye;
    metal::float3 eye_14 = metal::normalize(_e7.xyz - s_12.p);
    metal::float4 _e14 = g.sun;
    float _e19 = sat(metal::dot(n_40, metal::normalize(_e14.xyz + eye_14)));
    metal::float4 _e23 = g.body[1];
    float _e26 = sat(metal::dot(n_40, _e23.xyz));
    if (((id_9 >= 11.0) && (id_9 <= 13.0)) && ((s_12.local[2] > -0.613))) {
        metal::float2 u_20 = ((metal::float3(p_96).xy - metal::float2((id_9 - 12.0) * 0.338, -0.297)) / metal::float2(0.125));
        float bezel = metal::smoothstep(0.82, 1.0, metal::max(metal::abs(u_20.x), metal::abs(u_20.y)));
        float _e84 = sat(metal::dot(n_40, eye_14));
        float coat_6 = (0.12 + bezel) * (0.06 + (0.84 * metal::pow(1.0 - _e84, 3.0)));
        metal::float3 _e96 = skyBase(metal::reflect(-(eye_14), n_40), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 sky_6 = metal::min(_e96, metal::float3(1.0));
        metal::float3 _e100 = display(u_20, id_9, g, repeat_samp, height_tex, letters);
        float lens_1 = (1.0 - (0.14 * bezel)) - (0.06 * metal::dot(u_20, u_20));
        float _e116 = g.page.w;
        metal::float3 edgeLight = ((metal::float3(0.014, 0.074, 0.077) * _e116) * bezel) * (0.43 + (0.49 * u_20.y));
        float _e130 = g.page.w;
        metal::float4 _e138 = tonemap(((((_e100 * 1.32) * _e130) * lens_1) + ((coat_6 * sky_6) * 0.53)) + edgeLight);
        return deck_fsOutput { _e138 };
    }
    if ((id_9 == 25.0) || (id_9 == 26.0)) {
        metal::float2 uv_37 = (metal::float3(p_96).xy - metal::float2((id_9 == 26.0) ? 0.224 : -0.224, -0.548)) / metal::float2(0.052);
        metal::float3 _e158 = skyBase(metal::reflect(-(eye_14), n_40), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 coat_7 = (_e158 * 0.053) * (1.0 + (0.42 * uv_37.y));
        metal::float3 _e169 = standby(uv_37, id_9 == 26.0, g, repeat_samp, letters);
        metal::float4 _e171 = tonemap(_e169 + coat_7);
        return deck_fsOutput { _e171 };
    }
    if (id_9 == 15.0) {
        float _e181 = g.page.w;
        metal::float4 _e183 = tonemap((s_12.paint.xyz * 1.53) * _e181);
        return deck_fsOutput { _e183 };
    }
    if ((id_9 >= 19.0) && (id_9 <= 21.0)) {
        float _e192 = g.controls.w;
        float _e198 = g.controls.w;
        bool moving = (_e192 > 0.016) && (_e198 < 0.985);
        float _e205 = g.flap.z;
        metal::float4 _e208 = g.system;
        float wheel_1 = metal::float3(_e205, _e208.xz)[static_cast<uint>(id_9 - 19.0)];
        float _e222 = sat(wheel_1 * 7.0);
        float _e231 = g.controls.w;
        metal::float3 state_1 = (_e231 >= 0.985) ? (mint * (0.77 + (0.76 * _e222))) : metal::float3(0.034, 0.07, 0.072);
        float _e239 = g.eye.w;
        float _e252 = g.page.w;
        metal::float4 _e254 = tonemap((moving ? (amber * (0.62 + (0.42 * metal::sin(_e239 * 15.0)))) : state_1) * _e252);
        return deck_fsOutput { _e254 };
    }
    if (id_9 == 22.0) {
        float _e268 = g.panel.w;
        float _e275 = g.page.w;
        metal::float4 _e277 = tonemap(((_e268 > 1.0) ? metal::float3(1.52, 0.68704, 0.05624) : metal::float3(0.08, 0.05, 0.025)) * _e275);
        return deck_fsOutput { _e277 };
    }
    float rough_4 = s_12.paint.w;
    metal::float2 brush_2 = metal::float2(s_12.local[0] + (s_12.local[2] * 0.44), s_12.local[1] + (s_12.local[2] * 0.76));
    metal::float2 _e293 = metal::fwidth(brush_2);
    float grain_5 = 1.0 - metal::smoothstep(0.0005, 0.0032, metal::length(_e293));
    metal::float2 _e299 = rotate(brush_2, 0.72);
    metal::float2 wave_2 = _e299 * 1580.0;
    float threads = metal::cos(wave_2.x) * metal::sin(wave_2.y);
    float weave = 1.0 - metal::smoothstep(0.064, 0.19, metal::abs(rough_4 - 0.56));
    float metal_3 = 0.67 + (0.32 * (1.0 - metal::smoothstep(0.24, 0.63, rough_4)));
    float _e326 = noise(brush_2 * 422.0, noise_tex, repeat_samp);
    float fibre_1 = (0.91 + (0.17 * _e326)) + (((weave * threads) * 0.185) * grain_5);
    float _e343 = noise(brush_2 * metal::float2(23.0, 700.0), noise_tex, repeat_samp);
    float linear = 1.0 + (((grain_5 * 0.23) * metal_3) * (_e343 - 0.5));
    bool _e349 = no_direct_sun(g);
    if (!(_e349)) {
        float _e353 = deck_light(p_96, g);
        reach = _e353;
    }
    metal::float4 _e356 = g.sun;
    float _e359 = sat(metal::dot(n_40, _e356.xyz));
    float _e360 = reach;
    float sun_13 = _e359 * _e360;
    float _e363 = sat(metal::dot(n_40, eye_14));
    float rim_9 = metal::pow(1.0 - _e363, 3.0);
    metal::float3 environment_1 = metal::reflect(-(eye_14), n_40);
    metal::float3 _e370 = skyBase(environment_1, g, noise_tex, repeat_samp, twilight_map);
    float lacquer = metal_3 * (0.31 + (0.69 * rim_9));
    metal::float3 steel = metal::mix(metal::float3(metal::dot(s_12.paint.xyz, metal::float3(0.21, 0.72, 0.07))), s_12.paint.xyz, 0.17);
    metal::float3 _e399 = sunColor(g);
    c_4 = ((steel * fibre_1) * linear) * ((metal::float3(0.168, 0.212, 0.25) * (0.74 + (0.76 * _e26))) + ((_e399 * (0.4 + (0.54 * _e26))) * sun_13));
    metal::float3 _e414 = sunColor(g);
    float _e415 = reach;
    metal::float3 _e428 = c_4;
    c_4 = _e428 + ((metal::float3(0.016, 0.026, 0.033) * rim_9) + (((_e414 * _e415) * metal::pow(_e19, metal::mix(36.0, 192.0, metal_3))) * (0.038 + (0.29 * metal_3))));
    env_1 = _e370;
    float _e434 = g.optics.x;
    metal::float4 _e443 = g.body[1];
    if ((((_e434 > 0.5) && (rough_4 < 0.51)) && (metal::dot(environment_1, _e443.xyz) > 0.14)) && ((rim_9 > 0.08) || (rough_4 < 0.34))) {
        metal::float4 _e457 = g.origin;
        metal::float3 origin_1 = (_e457.xyz + s_12.p) + (0.12 * n_40);
        bool _e464 = at_night(g);
        if (_e464) {
            metal::float3 _e466 = night_air_reflection(origin_1, n_40, environment_1, 0.34, g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
            metal::float3 _e469 = env_1;
            env_1 = _e469 + (_e466 * 0.85);
        } else {
            CityHit _e472 = city_ray(origin_1, environment_1, 620.0, g, nativeScene, surfaceColors, _buffer_sizes);
            if (_e472.d < 620.0) {
                metal::float4 _e479 = g.sun;
                float _e482 = sat(metal::dot(_e472.face, _e479.xyz));
                float incident = 0.16 + (_e349 ? 0.0 : (0.69 * _e482));
                env_1 = metal::mix(_e370, _e472.color.xyz * incident, 1.0 - metal::smoothstep(410.0, 620.0, _e472.d));
            }
        }
    }
    metal::float3 _e499 = env_1;
    metal::float3 _e506 = env_1;
    metal::float3 brushed = metal::mix(metal::float3(metal::dot(_e499, metal::float3(0.21, 0.72, 0.07))), _e506, 0.34);
    metal::float3 _e524 = c_4;
    c_4 = _e524 + (((metal::min(brushed, metal::float3(1.4)) * ((lacquer * 0.48) + (0.009 * weave))) * (1.0 - (0.85 * rough_4))) * linear);
    float _e533 = g.page.w;
    float _e543 = sat(1.0 - (metal::abs(s_12.local[2] + 0.56) * 5.0));
    float _e549 = sat(-(s_12.local[1]) * 4.0);
    metal::float3 _e551 = c_4;
    c_4 = _e551 + (((metal::float3(0.009, 0.021, 0.019) * _e533) * _e543) * _e549);
    metal::float3 _e553 = c_4;
    bool _e560 = at_night(g);
    metal::float4 _e563 = tonemap(_e553 * (_e560 ? metal::float3(0.21, 0.31, 0.49) : metal::float3(1.0)));
    return deck_fsOutput { _e563 };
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
    metal::float3 p_97 = metal::float3(_e3.x * (0.158 + (_e3.y * 0.009)), (_e3.y * 0.106) + 0.012, -0.767 - (_e3.y * 0.016));
    Surface _e51 = deck_vertex(p_97, metal::float3(0.0, 0.0, 1.0), metal::float4(_e3, 0.0, 1.0), 18.0, g);
    const auto _tmp = _e51;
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
    metal::float4 member_42 [[color(0)]];
};
fragment glass_fsOutput glass_fs(
  glass_fsInput varyings_42 [[stage_in]]
, metal::float4 clip_22 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> letters [[texture(2)]]
) {
    const Surface s_13 = { clip_22, varyings_42.p, varyings_42.n, varyings_42.paint, varyings_42.local, varyings_42.part, varyings_42.occlusion };
    metal::float4x4 _e3 = g.body;
    metal::float4 _e8 = g.eye;
    metal::float3 ray_17 = (metal::transpose(_e3) * metal::float4(s_13.p - _e8.xyz, 0.0)).xyz;
    metal::float2 plane_1 = ray_17.xy * (0.767 / metal::max(0.0001, -(ray_17.z)));
    metal::float2 q_34 = (plane_1 / metal::float2(0.158, 0.106));
    float _e46 = g.body[0].y;
    float _e51 = g.body[1].y;
    metal::float2 up_4 = metal::float2(_e46, _e51);
    float across = (metal::dot(plane_1, metal::float2(up_4.y, -(up_4.x))) / metal::max(0.0001, metal::length(up_4))) / 0.158;
    metal::float4 _e67 = g.eye;
    float elevation_1 = metal::asin(metal::clamp(metal::normalize(s_13.p - _e67.xyz).y, -1.0, 1.0));
    float stripe_4 = metal::abs(metal::fract((elevation_1 / 0.08726646) + 0.5) - 0.5);
    float bars_2 = ((metal::abs(across) > 0.14) && (metal::abs(across) < 0.32)) ? (0.86 * (1.0 - metal::smoothstep(0.009, 0.035, stripe_4))) : 0.0;
    float _e107 = line2_(q_34, metal::float2(-0.046, 0.0), metal::float2(0.046, 0.0), 0.012);
    float _e115 = line2_(q_34, metal::float2(0.0, -0.056), metal::float2(0.0, 0.056), 0.014);
    float crosshair = metal::max(_e107, _e115);
    metal::float4x4 _e119 = g.body;
    metal::float4 _e123 = g.direction;
    metal::float3 speed_2 = (metal::transpose(_e119) * metal::float4(_e123.xyz, 0.0)).xyz;
    metal::float2 fpv = (plane_1 - (speed_2.xy * (0.767 / metal::max(0.05, -(speed_2.z))))) / metal::float2(0.106);
    float _e149 = line2_(metal::abs(fpv), metal::float2(0.061, 0.0), metal::float2(0.174, 0.0), 0.017);
    float _e157 = line2_(fpv, metal::float2(0.0, 0.06), metal::float2(0.0, 0.115), 0.017);
    float wings = metal::max(_e149, _e157);
    float path_2 = metal::max(wings, 1.0 - metal::smoothstep(0.008, 0.019, metal::abs(metal::length(fpv) - 0.069)));
    float _e176 = g.panel.x;
    float sym = metal::max(crosshair, ((speed_2.z < -0.25) && (_e176 > 4.0)) ? path_2 : 0.0);
    float _e193 = g.panel.x;
    float _e195 = readout((q_34 - metal::float2(-0.647, 0.3)) / metal::float2(0.098, 0.149), _e193, 3);
    float _e207 = g.flight.y;
    float _e209 = readout((q_34 - metal::float2(0.647, 0.3)) / metal::float2(0.085, 0.116), _e207, 4);
    float _e221 = g.panel.y;
    float _e223 = readout((q_34 - metal::float2(0.0, 0.76)) / metal::float2(0.087, 0.124), _e221, 3);
    float tick = ((((metal::abs(q_34.x) > 0.83) && (metal::abs(q_34.x) < 0.91)) && (metal::abs(q_34.y) < 0.57)) && (metal::abs(metal::fract(q_34.y * 7.0) - 0.5) < 0.086)) ? 0.79 : 0.0;
    float _e262 = g.aero.y;
    float _e265 = readout((q_34 - metal::float2(-0.648, -0.335)) / metal::float2(0.082, 0.106), ((_e262) * 57.295779513082322865), 2);
    float _e277 = g.engine.w;
    float _e281 = readout((q_34 - metal::float2(0.646, -0.335)) / metal::float2(0.082, 0.106), _e277 * 10.0, 2);
    float _e287 = g.aero.y;
    float _e307 = g.engine.w;
    float signs = ((((_e287 < 0.0) && (metal::abs(q_34.x + 0.771) < 0.029)) && (metal::abs(q_34.y + 0.335) < 0.009)) || (((_e307 < 0.0) && (metal::abs(q_34.x - 0.52) < 0.029)) && (metal::abs(q_34.y + 0.335) < 0.009))) ? 0.8 : 0.0;
    float _e338 = label4_((q_34 - metal::float2(-0.64, -0.495)) / metal::float2(0.551), metal::uint4(32u, 65u, 79u, 65u), repeat_samp, letters);
    float _e351 = label4_((q_34 - metal::float2(0.64, -0.495)) / metal::float2(0.551), metal::uint4(32u, 71u, 32u, 32u), repeat_samp, letters);
    float label = metal::max(_e338, _e351);
    float decimal = 1.0 - metal::smoothstep(0.012, 0.022, metal::length((q_34 - metal::float2(0.646, -0.39)) * metal::float2(1.46, 1.0)));
    float telemetry = metal::max(metal::max(_e265, _e281), metal::max(signs, metal::max(label, decimal)));
    float d_25 = metal::max(telemetry, metal::max(tick, metal::max(metal::max(metal::max(bars_2, sym), metal::max(_e195, _e209)), _e223)));
    float _e389 = sat(0.6 - metal::abs((s_13.paint.x + (s_13.paint.y * 0.36)) + 0.53));
    float shade_8 = metal::max((metal::smoothstep(0.18, 0.28, metal::abs(q_34.x)) * metal::smoothstep(0.17, 0.25, q_34.y)) * (1.0 - metal::smoothstep(0.39, 0.49, q_34.y)), metal::smoothstep(0.54, 0.65, q_34.y) * (1.0 - metal::smoothstep(0.86, 0.946, q_34.y)));
    float edge_17 = metal::smoothstep(0.957, 0.997, metal::max(metal::abs(s_13.paint.x), metal::abs(s_13.paint.y)));
    metal::float3 tint_11 = metal::mix(metal::float3(0.005, 0.041, 0.061), metal::float3(0.216, 0.486, 0.513), edge_17 * 0.49);
    metal::float4 _e443 = g.eye;
    metal::float3 outlook = metal::normalize(s_13.p - _e443.xyz);
    float _e452 = sat(0.83 + (outlook.y * 0.74));
    float _e456 = g.sun.w;
    float sky_7 = _e452 * (0.37 + (0.63 * _e456));
    float surround_1 = metal::abs(metal::abs(q_34.x) - 0.637);
    float field_4 = (1.0 - metal::smoothstep(0.147, 0.207, surround_1)) * (1.0 - metal::smoothstep(0.122, 0.19, metal::abs(q_34.y + 0.343)));
    float opacity = ((0.112 + (0.078 * _e389)) + (metal::max(field_4 * 0.76, shade_8) * (0.27 + (0.26 * sky_7)))) + (edge_17 * 0.18);
    float _e505 = g.page.w;
    metal::float3 projector = (metal::float3(0.055, 1.0, 0.39) * _e505) * (1.0 + (0.115 * sky_7));
    return glass_fsOutput { metal::float4((tint_11 * opacity) + (projector * d_25), opacity + (((1.0 - opacity) * d_25) * 0.94)) };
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
    uint cell_9 = index / 6u;
    metal::float2 _e15 = corner(index % 6u);
    metal::float2 grid_3 = (metal::float2(static_cast<float>(cell_9 % 56u), static_cast<float>(cell_9 / 56u)) + metal::float2(0.5)) + (0.5 * _e15);
    float phi = (((grid_3.x / 56.0) - 0.5) * 2.0) * PI;
    float theta_3 = (grid_3.y * PI) / 40.0;
    metal::float3 radius_9 = metal::float3(0.655, 0.666, 1.311);
    metal::float3 v_43 = metal::float3(metal::sin(phi) * metal::cos(theta_3), metal::sin(theta_3), -(metal::cos(phi)) * metal::cos(theta_3));
    metal::float3 p_98 = metal::float3(0.0, -0.149, -0.29) + (radius_9 * v_43);
    Surface _e58 = deck_vertex(p_98, metal::normalize(v_43 / radius_9), metal::float4(phi, theta_3, 0.0, 0.0), 24.0, g);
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
    metal::float4 member_44 [[color(0)]];
};
fragment windscreen_fsOutput windscreen_fs(
  windscreen_fsInput varyings_44 [[stage_in]]
, metal::float4 clip_23 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
) {
    const Surface s_14 = { clip_23, varyings_44.p, varyings_44.n, varyings_44.paint, varyings_44.local, varyings_44.part, varyings_44.occlusion };
    float wet = {};
    metal::float3 c_5 = {};
    float alpha_1 = {};
    metal::float4 _e4 = g.eye;
    metal::float3 ray_18 = metal::normalize(s_14.p - _e4.xyz);
    metal::float3 n_41 = metal::normalize(s_14.n);
    float _e11 = sat(metal::dot(n_41, ray_18));
    float rim_10 = metal::pow(1.0 - _e11, 3.0);
    metal::float4 _e19 = g.sun;
    float _e23 = sat(metal::dot(metal::reflect(ray_18, n_41), -(_e19.xyz)));
    metal::float3 _e26 = skyBase(metal::reflect(-(ray_18), n_41), g, noise_tex, repeat_samp, twilight_map);
    metal::float2 uv_38 = s_14.paint.xy;
    float _e43 = noise((uv_38 * metal::float2(18.0, 410.0)) + (metal::float2(uv_38.y, uv_38.x * 0.56) * 91.0), noise_tex, repeat_samp);
    float scuff = metal::smoothstep(0.76, 0.99, _e43);
    float sun_14 = (metal::pow(_e23, 92.0) * (0.024 + (0.25 * scuff))) + (0.1 * metal::pow(_e23, 650.0));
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
    c_5 = fresnel_5 + (sun_14 * _e132);
    alpha_1 = 0.021 + (0.077 * rim_10);
    float _e141 = wet;
    if (_e141 > 0.002) {
        float angle_5 = metal::abs(uv_38.x);
        float slope_7 = uv_38.y - (0.36 * angle_5);
        metal::float2 cell_10 = metal::float2(angle_5 * 21.0, slope_7 * 35.0);
        float lane_3 = metal::floor(cell_10.y);
        float _e159 = hash(lane_3 + 37.0);
        float _e165 = g.panel.x;
        float speed_3 = (0.73 + _e159) * (0.64 + (_e165 * 0.004));
        float _e174 = g.eye.w;
        float _e176 = hash(lane_3);
        metal::float2 grid_4 = cell_10 - metal::float2((_e174 * speed_3) + (23.0 * _e176), 0.0);
        metal::float2 id_10 = metal::floor(grid_4);
        float _e186 = noise(id_10 * 3.27, noise_tex, repeat_samp);
        float _e193 = hash(id_10.x + (id_10.y * 36.0));
        metal::float2 bead = (metal::fract(grid_4) - metal::float2(0.53, 0.29 + (0.4 * _e193))) * metal::float2(0.73, 1.1);
        float r_24 = metal::length(bead) / (0.038 + (0.102 * _e186));
        float _e211 = wet;
        float k_18 = (metal::smoothstep(0.82 - (0.48 * _e211), 1.0, _e186) * metal::smoothstep(0.17, 0.86, angle_5)) * (1.0 - metal::smoothstep(1.12, 1.48, angle_5));
        float spark = (metal::smoothstep(-0.08, 0.05, bead.y) * metal::exp(-9.0 * metal::abs(r_24 - 0.78))) + (0.7 * metal::exp(-69.0 * metal::dot(bead - metal::float2(0.023), bead - metal::float2(0.023))));
        float streak_1 = (metal::exp(-89.0 * metal::abs(bead.y)) * metal::smoothstep(-0.35, -0.18, bead.x)) * (1.0 - metal::smoothstep(-0.17, 0.04, bead.x));
        float _e272 = g.eye.w;
        float spread_2 = 0.66 + (0.34 * metal::sin((_e272 * 2.1) + (_e186 * 9.0)));
        metal::float3 _e296 = c_5;
        c_5 = _e296 + ((k_18 * metal::float3(0.65, 0.84, 1.0)) * ((spark * 0.43) + (((0.16 * drizzle) * streak_1) * spread_2)));
        float _e306 = alpha_1;
        alpha_1 = _e306 + ((k_18 * 0.295) * (1.0 - metal::smoothstep(0.68, 1.21, r_24)));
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
  facade_vsInput varyings_45 [[stage_in]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
) {
    const Facade a_2 = { varyings_45.p, varyings_45.normal_material, varyings_45.u, {}, varyings_45.vw };
    Survey packed_3 = Survey {a_2.p, metal::int4(a_2.normal_material.xyz, 127), a_2.u, {}, a_2.vw, static_cast<float>(a_2.normal_material.w)};
    MeshIn _e12 = unpack_survey(packed_3);
    Surface _e13 = place(_e12, g, ridge_mask);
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
    metal::float4 member_46 [[position]];
};
vertex facade_depth_vsOutput facade_depth_vs(
  facade_depth_vsInput varyings_46 [[stage_in]]
, constant Globals& g [[buffer(1)]]
) {
    const Facade a_3 = { varyings_46.p, varyings_46.normal_material, varyings_46.u, {}, varyings_46.vw };
    metal::float4x4 _e3 = g.district;
    metal::float4 _e7 = g.origin;
    return facade_depth_vsOutput { _e3 * metal::float4(a_3.p - _e7.xyz, 1.0) };
}


struct shock_fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct shock_fsOutput {
    metal::float4 member_47 [[color(0)]];
};
fragment shock_fsOutput shock_fs(
  shock_fsInput varyings_47 [[stage_in]]
, metal::float4 clip_24 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
) {
    const Quad input_4 = { clip_24, varyings_47.uv };
    metal::float4 _e11 = g.size;
    metal::float2 px_1 = ((input_4.uv * metal::float2(0.5, -0.5)) + metal::float2(0.5)) * _e11.xy;
    metal::float3 _e15 = ray_direction(input_4.uv, g);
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
    metal::float4 member_48 [[color(0)]];
};
fragment skin_fsOutput skin_fs(
  skin_fsInput varyings_48 [[stage_in]]
, metal::float4 clip_25 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, device const metal::float4* blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_15 = { clip_25, varyings_48.p, varyings_48.n, varyings_48.paint, varyings_48.local, varyings_48.part, varyings_48.occlusion };
    float sunMask_1 = 1.0;
    float vis_2 = 0.0;
    metal::float3 c_6 = {};
    metal::float3 c_7 = {};
    float chrome_1 = 0.0;
    metal::float3 env_2 = {};
    metal::float3 color_2 = {};
    metal::float3 p_99 = s_15.local;
    float x_11 = metal::abs(s_15.local[0]);
    float z_5 = s_15.local[2];
    metal::float4 _e7 = g.eye;
    metal::float3 v_44 = metal::normalize(_e7.xyz - s_15.p);
    metal::float3 _e13 = metal::dfdx(s_15.p);
    metal::float3 _e15 = metal::dfdy(s_15.p);
    metal::float3 normal_7 = (metal::length(s_15.n) > 0.1) ? metal::normalize(s_15.n) : metal::normalize(metal::cross(_e13, _e15));
    metal::float3 n_42 = (metal::dot(normal_7, v_44) > 0.0) ? normal_7 : -(normal_7);
    bool _e30 = no_direct_sun(g);
    metal::float4 _e33 = g.sun;
    metal::float3 l_7 = _e33.xyz;
    float _e36 = sat(metal::dot(n_42, l_7));
    bool _e38 = at_night(g);
    float nl_4 = (_e30 && !(_e38)) ? 0.0 : _e36;
    if (!(_e30)) {
        float _e48 = fuselage_sun(s_15.p, n_42, nl_4, g, shadow_tex, shadow_sampler);
        sunMask_1 = _e48;
        float _e49 = sunMask_1;
        float _e53 = g.atmosphere.z;
        metal::float4 _e56 = g.origin;
        float _e60 = horizon_shadow(_e56.xyz + s_15.p, g, ridge_mask);
        metal::float4 _e69 = g.origin;
        float _e73 = sun_visibility(_e69.xyz + s_15.p, g, noise_tex, repeat_samp);
        vis_2 = (_e49 * (1.0 - (0.96 * metal::max(_e53, _e60)))) * _e73;
        float _e78 = g.optics.x;
        if (_e78 > 0.5) {
            metal::float4 _e84 = g.origin;
            float _e88 = town_sun(s_15.p + _e84.xyz, 0.0, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            float _e89 = vis_2;
            vis_2 = _e89 * _e88;
        } else {
            float _e92 = district_shadow(s_15.p, g, shadow_sampler, district_depth);
            float _e93 = vis_2;
            vis_2 = _e93 * _e92;
        }
    }
    float _e104 = g.climate.x;
    float _e105 = sat(_e104);
    float evening_1 = (1.0 - metal::smoothstep(0.16, 0.58, l_7.y)) * (1.0 - (0.74 * _e105));
    metal::float3 r_25 = metal::reflect(-(v_44), n_42);
    float _e114 = sat(metal::dot(n_42, v_44));
    if (s_15.part >= 20.0) {
        metal::float3 base_7 = s_15.paint.xyz * s_15.paint.xyz;
        if (s_15.paint.w > 2.5) {
            metal::float4 _e131 = tonemap(s_15.paint.xyz * 1.6);
            return skin_fsOutput { _e131 };
        }
        bool metal_4 = s_15.paint.w > 0.5;
        bool lens_2 = s_15.paint.w > 1.5;
        float hemi_1 = 0.32 + (0.2 * n_42.y);
        float _e156 = g.sun.w;
        metal::float3 key_4 = metal::mix(metal::float3(1.1, 0.61, 0.32), metal::float3(1.19, 1.11, 1.0), _e156);
        float fresnel_6 = metal::pow(1.0 - _e114, 4.0);
        float _e163 = sat(metal::dot(r_25, l_7));
        float _e168 = vis_2;
        float spec_3 = metal::pow(_e163, metal_4 ? 95.0 : 28.0) * _e168;
        metal::float3 _e170 = late_fill(g);
        float _e178 = vis_2;
        c_6 = (base_7 * (((_e170 * metal::float3(0.76, 0.88, 1.0)) * hemi_1) + ((key_4 * nl_4) * _e178))) + ((key_4 * spec_3) * (metal_4 ? 0.5 : 0.11));
        float _e196 = sat(r_25.y + 0.2);
        metal::float3 _e205 = c_6;
        c_6 = _e205 + ((metal::float3(0.53, 0.72, 0.94) * _e196) * ((fresnel_6 * 0.14) + (lens_2 ? 0.071 : 0.008)));
        bool _e207 = at_night(g);
        if (_e207) {
            c_6 = ((base_7 * metal::float3(0.022, 0.034, 0.065)) * hemi_1) + (metal::float3(0.01, 0.019, 0.032) * fresnel_6);
        }
        metal::float3 _e220 = c_6;
        metal::float4 _e221 = tonemap(_e220);
        return skin_fsOutput { _e221 };
    }
    bool alloy_1 = metal::abs(s_15.paint.w - 2.0) < 0.35;
    bool glass_6 = s_15.part == 2.0;
    bool panel_1 = (s_15.part == 0.0) && (s_15.paint.w < 2.5);
    bool enamel_1 = s_15.paint.w < 1.5;
    bool rubber_2 = metal::abs(s_15.paint.w - 7.0) < 0.35;
    bool aft_1 = (s_15.part == 9.0) || (s_15.part == 14.0);
    float metal_5 = alloy_1 ? 0.865 : (enamel_1 ? 0.33 : 0.0);
    c_7 = metal::pow(metal::max(s_15.paint.xyz, metal::float3(0.001)), metal::float3(1.78));
    bool fin_1 = (s_15.local[1] > 0.84) && (x_11 > 1.6);
    bool wing_1 = (s_15.local[1] < 0.44) && (x_11 > 2.15);
    float u_21 = x_11 - 1.33;
    float chord_2 = (4.52 - (u_21 * 0.17)) - z_5;
    float port_2 = fin_1 ? s_15.local[1] : (x_11 + (s_15.local[1] * 0.36));
    metal::float2 uv_39 = wing_1 ? metal::float2((u_21 + (0.17 * z_5)) * 1.046, chord_2 * 1.03) : metal::float2(port_2 * 1.56, (z_5 * 0.761) - (0.17 * port_2));
    metal::float2 _e316 = metal::fwidth(uv_39);
    metal::float2 aa_8 = metal::max(metal::float2(0.001), _e316);
    float detail_6 = 1.0 - metal::smoothstep(0.042, 0.178, metal::max(aa_8.x, aa_8.y));
    float _e329 = band(uv_39.x, 0.0027, aa_8.x);
    float _e333 = band(uv_39.y, 0.0033, aa_8.y);
    float seam_5 = metal::max(_e329, _e333);
    float _e340 = band(uv_39.x - 0.005, 0.0025, aa_8.x);
    float _e346 = band(uv_39.y - 0.006, 0.0035, aa_8.y);
    float bevel_2 = metal::max(_e340, _e346);
    float pitch_8 = uv_39.y * 10.0;
    float _e356 = band(uv_39.x - 0.024, 0.007, aa_8.x);
    float _e361 = band(pitch_8, 0.064, aa_8.y * 10.0);
    float rivets_1 = _e356 * _e361;
    float _e366 = noise(metal::floor(uv_39) * 0.41, noise_tex, repeat_samp);
    float _e374 = noise(metal::float2(uv_39.x * 96.0, uv_39.y * 13.0), noise_tex, repeat_samp);
    if (panel_1) {
        float _e378 = c_7.x;
        float _e382 = c_7.z;
        bool bright_1 = (_e378 > 0.25) && (_e382 > 0.2);
        if (bright_1 && wing_1) {
            float stripe_5 = (z_5 - 1.62) - ((x_11 - 4.0) * 0.635);
            if (metal::abs(stripe_5) < 0.47) {
                c_7 = metal::float3(0.012, 0.041, 0.085);
            }
            if (((metal::abs(stripe_5 - 0.065) < 0.085) || (metal::abs(stripe_5 - 0.68) < 0.048)) || (x_11 > 7.63)) {
                c_7 = metal::float3(0.973, 0.236, 0.015);
            }
            if ((metal::abs(stripe_5 + 0.527) < 0.016) || (metal::abs(x_11 - 7.449) < 0.027)) {
                chrome_1 = 0.72;
            }
        }
        if (fin_1) {
            float stripe_6 = s_15.local[1] + (0.206 * z_5);
            if (stripe_6 > 2.48) {
                c_7 = metal::float3(0.012, 0.032, 0.069);
            }
            if ((metal::abs(stripe_6 - 3.74) < 0.163) || (s_15.local[1] > 3.13)) {
                c_7 = metal::float3(1.0, 0.28, 0.018);
            }
            if (metal::abs(stripe_6 - 3.48) < 0.044) {
                c_7 = metal::float3(0.92, 0.89, 0.84);
            }
            float hinge_4 = metal::abs((z_5 - 4.59) - (0.317 * s_15.local[1]));
            metal::float3 _e482 = c_7;
            c_7 = _e482 * (1.0 - ((0.68 * (1.0 - metal::smoothstep(0.006, 0.012 + aa_8.y, hinge_4))) * detail_6));
        }
        if ((bright_1 && !(wing_1)) && !(fin_1)) {
            metal::float3 _e492 = c_7;
            c_7 = _e492 * metal::float3(0.845, 0.923, 0.972);
            float copper_1 = 1.0 - metal::smoothstep(0.026, 0.032 + aa_8.y, metal::abs((x_11 - 0.812) + (0.073 * z_5)));
            float enamel_arc_1 = metal::smoothstep(2.32, 3.25, z_5) * (1.0 - metal::smoothstep(5.3, 6.09, z_5));
            metal::float3 _e516 = c_7;
            c_7 = metal::mix(_e516, metal::float3(0.836, 0.231, 0.055), copper_1 * enamel_arc_1);
        }
        metal::float3 _e523 = c_7;
        float _e528 = chrome_1;
        c_7 = metal::mix(_e523, metal::float3(0.31, 0.36, 0.408), _e528);
        metal::float3 _e546 = c_7;
        c_7 = _e546 * ((1.0 + (0.105 * (_e366 - 0.5))) + ((((0.156 * bevel_2) - (0.474 * seam_5)) - (0.504 * rivets_1)) * detail_6));
    }
    bool silver_2 = (alloy_1 && (s_15.part == 1.0)) && (z_5 < 6.51);
    if (silver_2) {
        metal::float3 _e564 = c_7;
        c_7 = _e564 * metal::mix(metal::float3(0.893, 0.957, 1.08), metal::float3(1.047, 0.98, 0.919), _e366);
    }
    float _e566 = chrome_1;
    float _e568 = sat(metal_5 + _e566);
    float _e571 = c_7.y;
    float _e572 = sat(_e571);
    float satin_1 = silver_2 ? (0.309 - (0.081 * _e572)) : 0.362;
    float rough_5 = glass_6 ? 0.143 : (rubber_2 ? 0.812 : (((alloy_1 ? satin_1 : 0.31) + (0.094 * (_e366 - 0.5))) + ((0.092 * (_e374 - 0.5)) * detail_6)));
    metal::float3 _e599 = skyBase(r_25, g, noise_tex, repeat_samp, twilight_map);
    env_2 = metal::mix(metal::float3(0.032, 0.081, 0.103), _e599, metal::smoothstep(-0.22, 0.103, r_25.y));
    metal::float2 _e606 = marine_drift(g);
    metal::float2 drift_4 = _e606 * 0.00038;
    float _e613 = noise((r_25.xz * 4.12) - drift_4, noise_tex, repeat_samp);
    float _e622 = noise((r_25.xz * 11.4) - (drift_4 * 2.76), noise_tex, repeat_samp);
    float distant_2 = (0.39 * _e613) + (0.14 * _e622);
    float _e632 = sat(r_25.y * 12.0);
    metal::float3 _e636 = env_2;
    env_2 = _e636 + metal::float3((metal::smoothstep(0.21, 0.464, distant_2) * _e632) * 0.39);
    metal::float3 _e652 = env_2;
    env_2 = _e652 + (metal::float3(0.43, 0.482, 0.53) * metal::exp(-(metal::abs(r_25.y - 0.044)) * 18.0));
    metal::float3 _e656 = c_7;
    metal::float3 f0_2 = metal::mix(metal::float3(0.044), _e656, _e568);
    metal::float3 fs_1 = f0_2 + ((metal::float3(1.0) - f0_2) * metal::pow(1.0 - _e114, 5.0));
    float _e672 = sat((n_42.y * 0.57) + 0.5);
    float _e673 = sunMask_1;
    float occluded_2 = (1.0 - _e673) * metal::smoothstep(0.018, 0.161, nl_4);
    metal::float3 _e680 = late_fill(g);
    metal::float3 fill_6 = (((_e680 * (0.087 + (0.246 * _e672))) * metal::float3(0.76, 0.88, 1.0)) * (1.0 - (0.31 * evening_1))) * (1.0 - (0.29 * occluded_2));
    metal::float3 _e701 = sunColor(g);
    float _e703 = vis_2;
    metal::float3 key_5 = ((_e701 * nl_4) * _e703) * (1.04 + (1.12 * evening_1));
    float _e711 = sat(metal::dot(r_25, l_7));
    float _e712 = vis_2;
    float blocked_3 = 1.0 - _e712;
    metal::float3 _e717 = env_2;
    metal::float3 _e718 = sunColor(g);
    env_2 = metal::max(metal::float3(0.0), _e717 - ((_e718 * blocked_3) * (((0.454 * metal::pow(_e711, 23.0)) + (0.81 * metal::pow(_e711, 162.0))) + (1.02 * metal::pow(_e711, 920.0)))));
    metal::float3 _e746 = env_2;
    env_2 = _e746 * ((1.0 - (0.38 * occluded_2)) * (1.0 - (0.27 * evening_1)));
    metal::float3 _e748 = c_7;
    color_2 = (_e748 * (fill_6 + key_5)) * (1.0 - (_e568 * 0.69));
    metal::float3 _e757 = env_2;
    metal::float3 _e764 = color_2;
    color_2 = _e764 + ((_e757 * fs_1) * (0.94 - (0.36 * rough_5)));
    metal::float3 _e766 = brdf(n_42, v_44, l_7, rough_5, f0_2);
    metal::float3 _e770 = sunColor(g);
    float _e773 = vis_2;
    metal::float3 _e777 = color_2;
    color_2 = _e777 + ((((metal::min(_e766, metal::float3(3.8)) * _e770) * nl_4) * _e773) * 1.71);
    if (enamel_1 || alloy_1) {
        float coat_8 = 0.048 + (0.332 * metal::pow(1.0 - _e114, 3.0));
        float _e789 = sat(metal::dot(r_25, l_7));
        float clear_6 = metal::pow(_e789, 249.0);
        metal::float3 _e792 = env_2;
        metal::float3 _e795 = sunColor(g);
        float _e796 = vis_2;
        metal::float3 _e803 = color_2;
        color_2 = _e803 + (coat_8 * ((_e792 * 0.78) + (((_e795 * _e796) * clear_6) * 4.1)));
    }
    if (aft_1 && enamel_1) {
        metal::float3 _e807 = arcSocket(1.0, g);
        float fold_5 = metal::abs(x_11 - _e807.x);
        float joint_8 = (z_5 + (0.722 * fold_5)) - (0.278 * metal::smoothstep(0.398, 0.493, fold_5));
        float contact_4 = metal::smoothstep(5.85, 6.34, joint_8);
        metal::float3 _e827 = color_2;
        color_2 = _e827 * (1.0 - (0.42 * contact_4));
        float jointMark_1 = 1.0 - metal::smoothstep(0.001, 0.008 + aa_8.x, metal::abs(joint_8 - 6.177));
        float hardware_1 = 1.0 - metal::smoothstep(0.005, 0.015 + aa_8.x, metal::length(metal::float2(joint_8 - 6.137, (metal::fract((fold_5 * 8.45) + 0.28) * 0.119) - 0.06)));
        metal::float3 _e871 = color_2;
        color_2 = _e871 * (1.0 - ((((0.24 * jointMark_1) + (0.32 * hardware_1)) * detail_6) * metal::smoothstep(0.17, 0.28, x_11)));
        float _e877 = band(z_5 * 0.938, 0.0038, aa_8.y);
        float _e885 = band((x_11 - (0.16 * z_5)) * 1.13, 0.003, aa_8.x);
        metal::float3 _e892 = color_2;
        color_2 = _e892 * (1.0 - ((0.27 * metal::max(_e877, _e885)) * detail_6));
    }
    if (aft_1 && alloy_1) {
        float grainMask_1 = 1.0 - metal::smoothstep(0.006, 0.037, aa_8.x + aa_8.y);
        float _e908 = noise(metal::float2(x_11 * 81.0, z_5 * 8.0), noise_tex, repeat_samp);
        float _e918 = noise(metal::float2(x_11 * 33.0, z_5 * 19.0), noise_tex, repeat_samp);
        float brush_3 = 1.0 + (grainMask_1 * ((0.37 * (_e908 - 0.5)) + (0.134 * (_e918 - 0.5))));
        float _e932 = sat(r_25.y);
        float broad_1 = ((0.16 + (0.37 * _e672)) + (0.23 * _e932)) + (0.11 * metal::pow(1.0 - _e114, 2.0));
        float _e949 = sat(1.0 - metal::abs(r_25.y - 0.15));
        float bandSky_1 = metal::pow(_e949, 8.0);
        float brushedLight_1 = (0.027 + (0.21 * bandSky_1)) * (0.18 + (0.82 * _e672));
        metal::float3 _e964 = arcSocket(1.0, g);
        float seamShade_1 = 1.0 - (0.24 * (1.0 - metal::smoothstep(0.017, 0.093, metal::abs(x_11 - _e964.x))));
        float _e980 = noise(metal::float2(x_11 * 5.0, z_5 * 11.0), noise_tex, repeat_samp);
        float brushedWear_1 = 0.83 + (0.17 * _e980);
        float soot_1 = 1.0 - (0.31 * metal::smoothstep(6.21, 7.09, z_5));
        metal::float3 skyLight_1 = metal::mix(metal::float3(0.79, 0.84, 0.94), metal::float3(1.0, 0.97, 0.89), _e672);
        metal::float3 _e1001 = c_7;
        metal::float3 satinMetal_1 = (((_e1001 * brush_3) * soot_1) * brushedWear_1) * ((broad_1 * skyLight_1) + (key_5 * 0.38));
        metal::float3 _e1013 = color_2;
        float _e1021 = c_7.y;
        color_2 = satinMetal_1 + (((brushedLight_1 * skyLight_1) + (metal::min(metal::float3(0.42), _e1013) * 0.16)) * metal::smoothstep(0.03, 0.19, _e1021));
        metal::float3 _e1025 = color_2;
        color_2 = _e1025 * seamShade_1;
        if (s_15.part == 9.0) {
            metal::float3 _e1031 = arcSocket(1.0, g);
            float folded_1 = metal::abs(x_11 - _e1031.x);
            float border_1 = metal::abs((z_5 + (0.46 * folded_1)) - 7.161);
            float wear_2 = 1.0 - metal::smoothstep(0.01, 0.13, border_1);
            metal::float3 darken_1 = metal::mix(metal::float3(0.75, 0.69, 0.63), metal::float3(1.0), metal::smoothstep(0.08, 0.28, border_1));
            metal::float3 _e1056 = color_2;
            float _e1062 = sat(nl_4 + 0.18);
            float _e1067 = c_7.y;
            color_2 = (_e1056 * darken_1) + metal::float3(((0.105 * wear_2) * _e1062) * metal::smoothstep(0.052, 0.14, _e1067));
        }
        if (s_15.local[1] < 0.0) {
            metal::float3 _e1076 = color_2;
            color_2 = _e1076 * 0.49;
        }
        if ((s_15.part == 14.0) && (x_11 < 0.23)) {
            float groove_1 = 1.0 - metal::smoothstep(0.004, 0.016 + aa_8.x, metal::abs(x_11 - 0.059));
            metal::float3 _e1099 = color_2;
            color_2 = _e1099 * (1.0 - ((0.49 * groove_1) * detail_6));
        }
    }
    if (glass_6) {
        metal::float3 tint_12 = metal::mix(metal::float3(0.009, 0.026, 0.045), metal::float3(0.126, 0.086, 0.044), metal::pow(1.0 - _e114, 1.6));
        metal::float3 _e1114 = env_2;
        float _e1129 = vis_2;
        float _e1132 = sat(metal::dot(r_25, l_7));
        color_2 = (tint_12 + (_e1114 * (0.13 + (0.26 * metal::pow(1.0 - _e114, 2.0))))) + ((metal::float3(0.95, 0.56, 0.22) * _e1129) * metal::pow(_e1132, 356.0));
    }
    bool _e1137 = at_night(g);
    if (_e1137) {
        float coat_9 = (0.024 + (0.033 * _e568)) + (0.084 * metal::pow(1.0 - _e114, 3.0));
        metal::float4 _e1152 = g.origin;
        metal::float3 _e1159 = night_air_reflection(s_15.p + _e1152.xyz, n_42, r_25, metal::min(0.94, rough_5 + 0.27), g, noise_tex, repeat_samp, height_tex, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float horizonBand_1 = (metal::exp(-(metal::abs(r_25.y - 0.14)) * 22.0) * _e568) * _e672;
        float _e1176 = sat(metal::dot(n_42, metal::normalize(metal::float3(-0.68, 0.76, 0.14))));
        float diffuse_2 = (0.042 + (0.33 * metal::pow(_e672, 4.0))) + (0.67 * metal::pow(_e1176, 3.0));
        metal::float3 _e1188 = c_7;
        metal::float3 _e1189 = c_7;
        metal::float3 finish_4 = metal::mix(_e1188, metal::float3(metal::dot(_e1189, metal::float3(0.21, 0.72, 0.07))), 0.38);
        color_2 = (((finish_4 * metal::float3(0.021, 0.026, 0.034)) * diffuse_2) + ((coat_9 * _e1159) / (metal::float3(1.0) + (5.0 * _e1159)))) + (metal::float3(0.025, 0.028, 0.034) * horizonBand_1);
        if ((x_11 > 3.8) && (s_15.occlusion.x < 0.5)) {
            metal::float3 tip_2 = metal::float3(x_11 - 7.956, s_15.local[1] + 0.105, z_5 - 1.94);
            metal::float3 nav_1 = (s_15.local[0] > 0.0) ? metal::float3(0.002, 1.0, 0.19) : metal::float3(1.0, 0.007, 0.002);
            metal::float3 strip_2 = metal::float3(metal::max(0.0, metal::abs(x_11 - 5.805) - 1.355), (s_15.local[1] - 0.08) + (0.051 * (x_11 - 4.5)), z_5 - 1.7);
            metal::float3 _e1282 = color_2;
            color_2 = _e1282 + (((nav_1 * 0.115) * metal::exp(-(metal::dot(tip_2, tip_2)) * 5.0)) + (metal::float3(0.001, 0.012, 0.014) * metal::exp(-(metal::dot(strip_2, strip_2)) * 12.0)));
        }
        if ((z_5 > 5.8) && (x_11 < 2.4)) {
            metal::float3 hot_2 = metal::float3(x_11, s_15.local[1], z_5) - (metal::float3(0.925, 0.0, 7.09));
            float _e1320 = g.power.z;
            metal::float3 _e1322 = color_2;
            color_2 = _e1322 + ((metal::float3(0.055, 0.012, 0.002) * metal::exp(-(metal::dot(hot_2, hot_2)) * 1.63)) * _e1320);
        }
        if (metal::abs(s_15.paint.w - 10.0) < 0.2) {
            color_2 = s_15.paint.xyz * 0.21;
        }
        if (metal::abs(s_15.paint.w - 11.0) < 0.2) {
            color_2 = s_15.paint.xyz * 2.3;
        }
        if (metal::abs(s_15.paint.w - 4.0) < 0.2) {
            metal::float3 _e1353 = c_7;
            color_2 = 3.7 * _e1353;
        }
    }
    bool _e1356 = at_night(g);
    if ((!(_e1356) && (metal::abs(s_15.paint.w - 4.0) < 0.2)) || (metal::abs(s_15.paint.w - 6.0) < 0.2)) {
        metal::float3 _e1374 = c_7;
        float _e1379 = g.eye.w;
        metal::float3 _e1391 = color_2;
        color_2 = _e1391 + (_e1374 * (2.0 + (3.0 * metal::pow(metal::max(0.0, metal::sin(_e1379 * 6.28)), 20.0))));
    }
    if ((s_15.part == 9.0) && ((s_15.paint.w == 9.0) || (s_15.paint.w == 12.0))) {
        float heat_1 = g.power.z;
        metal::float3 _e1413 = arcSocket(1.0, g);
        metal::float2 local_12 = metal::float2(x_11, s_15.local[1]) - _e1413.xy;
        float _e1423 = g.eye.w;
        float bar_1 = metal::abs(local_12.y + (0.019 * metal::sin((local_12.x * 6.0) + (_e1423 * 4.0))));
        float hot_3 = (1.0 - metal::smoothstep(0.02, 0.26, bar_1)) * (1.0 - (0.56 * metal::smoothstep(0.32, 0.65, metal::abs(local_12.x))));
        float _e1454 = g.eye.w;
        float _e1460 = noise((local_12 * metal::float2(17.0, 4.0)) + (_e1454 * metal::float2(0.7, 8.0)), noise_tex, repeat_samp);
        bool inner_3 = s_15.paint.w == 9.0;
        metal::float3 ramp_1 = metal::mix(metal::float3(1.0, 0.05, 0.008), metal::float3(1.0, 0.42, 0.081), hot_3);
        float sideFade_1 = 1.0 - (0.9 * metal::smoothstep(0.49, 0.706, metal::abs(local_12.x)));
        float gain_1 = (inner_3 ? (0.036 + ((2.16 * hot_3) * hot_3)) : (0.01 + (0.058 * hot_3))) * (0.56 + (0.65 * _e1460));
        float glint_4 = 1.0 - metal::smoothstep(0.13, 0.225, bar_1);
        metal::float3 _e1503 = c_7;
        metal::float3 reflected_2 = (_e1503 * ((fill_6 + (key_5 * 0.07)) + metal::float3(0.09))) * (inner_3 ? 0.28 : (0.47 + (glint_4 * 0.85)));
        float ember_1 = metal::smoothstep(0.1, 0.32, bar_1) * (0.69 + (0.31 * _e1460));
        float line_4 = 1.0 - metal::smoothstep(0.19, 0.46, metal::abs(local_12.x));
        metal::float3 _e1533 = color_2;
        bool _e1536 = at_night(g);
        color_2 = (_e1536 ? (_e1533 * 0.14) : reflected_2) + (((ramp_1 * heat_1) * gain_1) * sideFade_1);
        if (!(inner_3)) {
            float depth_8 = (z_5 + (0.17 * metal::abs(local_12.x))) + (0.032 * (_e1460 - 0.5));
            float recess_1 = 1.0 - metal::smoothstep(0.49, 0.73, metal::abs(local_12.x));
            float rail_1 = 1.0 - metal::smoothstep(0.18, 0.23, bar_1);
            float hotEdge_1 = 1.0 - metal::smoothstep(6.51, 6.96, depth_8);
            float _e1574 = sq((depth_8 - 6.65) * 10.1);
            float thinCore_1 = metal::exp(-(_e1574)) * recess_1;
            metal::float3 coreColor_1 = metal::mix(metal::float3(0.74, 0.026, 0.005), metal::float3(1.0, 0.243, 0.014), thinCore_1);
            bool _e1593 = at_night(g);
            metal::float3 _e1603 = color_2;
            color_2 = _e1603 + ((((heat_1 * coreColor_1) * ember_1) * ((hotEdge_1 * 0.33) + (thinCore_1 * (_e1593 ? 0.62 : 1.63)))) * (0.76 + (line_4 * 0.5)));
            metal::float3 _e1616 = color_2;
            color_2 = _e1616 + (((((heat_1 * rail_1) * hotEdge_1) * metal::float3(0.51, 0.097, 0.008)) * (0.54 + _e1460)) * sideFade_1);
        }
    }
    float _e1621 = g.aero.x;
    float _e1625 = g.pulse.x;
    float _e1629 = g.pulse.y;
    if (metal::max(_e1621, metal::max(_e1625, _e1629)) > 0.007) {
        metal::float4 _e1637 = g.eye;
        MistPixel _e1644 = mist_volume(-(v_44), metal::length(_e1637.xyz - s_15.p), s_15.clip.xy, g, noise_tex, repeat_samp);
        metal::float3 _e1645 = color_2;
        color_2 = metal::mix(_e1645, _e1644.color.xyz, _e1644.color.w);
    }
    metal::float3 _e1651 = color_2;
    metal::float4 _e1652 = tonemap(_e1651);
    return skin_fsOutput { _e1652 };
}


struct covered_vsInput {
    metal::float4 rect [[attribute(0)]];
};
struct covered_vsOutput {
    metal::float4 member_49 [[position]];
};
vertex covered_vsOutput covered_vs(
  covered_vsInput varyings_49 [[stage_in]]
, uint i_5 [[vertex_id]]
) {
    const auto rect = varyings_49.rect;
    metal::float2 _e4 = corner(i_5);
    metal::float2 p_100 = metal::select(rect.xy, rect.zw, _e4 > metal::float2(0.0));
    return covered_vsOutput { metal::float4(p_100, 1.0, 1.0) };
}


struct covered_fsOutput {
    metal::float4 member_50 [[color(0)]];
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
    metal::float4 member_51 [[color(0)]];
};
fragment facade_fsOutput facade_fs(
  facade_fsInput varyings_51 [[stage_in]]
, metal::float4 clip_26 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::depth2d<float, metal::access::sample> vessel_depth [[texture(13)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device const metal::float4* vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, device const metal::float4* blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_16 = { clip_26, varyings_51.p, varyings_51.n, varyings_51.paint, varyings_51.local, varyings_51.part, varyings_51.occlusion };
    Surface f_2 = {};
    f_2 = s_16;
    f_2.part = 3.5;
    Surface _e4 = f_2;
    metal::float4 _e5 = landscape(_e4, _e4.part, g, noise_tex, repeat_samp, height_tex, grove_atlas, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vessel_depth, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, blocks, leafDepth, _buffer_sizes);
    return facade_fsOutput { _e5 };
}

// Keep the generic geometry calculation only for settlement_vs.
fragment facade_fsOutput mixed_facade_fs(
  facade_fsInput varyings_51 [[stage_in]]
, metal::float4 clip_26 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::depth2d<float, metal::access::sample> vessel_depth [[texture(13)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device const metal::float4* vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, device const metal::float4* blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_16 = { clip_26, varyings_51.p, varyings_51.n, varyings_51.paint, varyings_51.local, varyings_51.part, varyings_51.occlusion };
    Surface f_2 = {};
    f_2 = s_16;
    f_2.part = 3.5;
    Surface _e4 = f_2;
    metal::float4 _e5 = landscape(_e4, s_16.part, g, noise_tex, repeat_samp, height_tex, grove_atlas, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vessel_depth, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, blocks, leafDepth, _buffer_sizes);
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
    metal::float4 member_52 [[color(0)]];
};
fragment facade_clip_fsOutput facade_clip_fs(
  facade_clip_fsInput varyings_52 [[stage_in]]
, metal::float4 clip_27 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::depth2d<float, metal::access::sample> vessel_depth [[texture(13)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device const metal::float4* vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, device const metal::float4* blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_17 = { clip_27, varyings_52.p, varyings_52.n, varyings_52.paint, varyings_52.local, varyings_52.part, varyings_52.occlusion };
    Surface f_3 = {};
    float _e6 = g.origin.y;
    if ((s_17.p.y + _e6) < 0.0) {
        metal::discard_fragment();
    }
    f_3 = s_17;
    f_3.part = 3.5;
    Surface _e13 = f_3;
    metal::float4 _e14 = landscape(_e13, _e13.part, g, noise_tex, repeat_samp, height_tex, grove_atlas, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vessel_depth, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, blocks, leafDepth, _buffer_sizes);
    return facade_clip_fsOutput { _e14 };
}

// Keep the generic geometry calculation only for settlement_vs.
fragment facade_clip_fsOutput mixed_facade_clip_fs(
  facade_clip_fsInput varyings_52 [[stage_in]]
, metal::float4 clip_27 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::depth2d<float, metal::access::sample> vessel_depth [[texture(13)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device const metal::float4* vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, device const metal::float4* blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_17 = { clip_27, varyings_52.p, varyings_52.n, varyings_52.paint, varyings_52.local, varyings_52.part, varyings_52.occlusion };
    Surface f_3 = {};
    float _e6 = g.origin.y;
    if ((s_17.p.y + _e6) < 0.0) {
        metal::discard_fragment();
    }
    f_3 = s_17;
    f_3.part = 3.5;
    Surface _e13 = f_3;
    metal::float4 _e14 = landscape(_e13, s_17.part, g, noise_tex, repeat_samp, height_tex, grove_atlas, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vessel_depth, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, blocks, leafDepth, _buffer_sizes);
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
    metal::float4 member_53 [[color(0)]];
};
fragment terrain_fsOutput terrain_fs(
  terrain_fsInput varyings_53 [[stage_in]]
, metal::float4 clip_28 [[position]]
, constant Globals& g [[buffer(1)]]
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]]
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]]
, metal::sampler shadow_sampler [[sampler(1)]]
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]]
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]]
, metal::depth2d<float, metal::access::sample> vessel_depth [[texture(13)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device const metal::float4* vehicleColors [[buffer(7)]]
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]]
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]]
, device const metal::float4* surfaceColors [[buffer(3)]]
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]]
, device const metal::float4* blocks [[buffer(4)]]
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
) {
    const Surface s_18 = { clip_28, varyings_53.p, varyings_53.n, varyings_53.paint, varyings_53.local, varyings_53.part, varyings_53.occlusion };
    Surface f_4 = {};
    f_4 = s_18;
    f_4.part = 0.0;
    Surface _e4 = f_4;
    metal::float4 _e5 = landscape(_e4, _e4.part, g, noise_tex, repeat_samp, height_tex, grove_atlas, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vessel_depth, ridge_mask, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, blocks, leafDepth, _buffer_sizes);
    return terrain_fsOutput { _e5 };
}
