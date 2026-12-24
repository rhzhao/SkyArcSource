#include "shim.h"
using metal::operator*;

struct Globals{metal::float4 eye,sun,origin,optics,climate;};struct type_15{int x;};struct _mslBufferSizes{int x;};
extern unsigned long hit;
enum{WATER=1,GLASS=2,KOVIK=4,WALL=8,STREET=16,ROAD=32,TURF=64,WSKY=128,SITE1=256,SITE2=512,LAND=1024};
const unsigned PERIOD_LIT_WATER=1;
typedef metal::float3 v3;typedef metal::float2 v2;
inline float sat(float a){return metal::clamp(a,0.f,1.f);}
template<class...A>float noise(v2 p,A...){return .5f+.5f*sinf(p.x*1.7f+p.y*3.1f);}
template<class...A>float noise3_(v3 p,A...){return .5f+.5f*sinf(p.x+p.y+p.z);}
inline v2 rotate(v2 p,float a){v2 r={p.x*cosf(a)-p.y*sinf(a),p.x*sinf(a)+p.y*cosf(a)};return r;}
inline float curb_line(float d,float w,float f){return 1.f-metal::smoothstep(w,w+f,fabsf(d));}
template<class...A>v3 fog(v3 c,A...){return c;}
inline metal::float4 tonemap(v3 c){return metal::mk_float4(c,1.f);}
template<class...A>v3 sky_from(v3 p,v3 d,A...){return d*.3f+.4f;}
template<class...A>v3 land_radiance(v3 c,A...){hit|=LAND;return c*.7f;}
template<class...A>v3 wall_finish(float k,v3 c,A...){hit|=WALL;return c*(k*.01f);}
template<class...A>v3 kovik_surface(float k,v3 c,A...){hit|=KOVIK;return c*(k*.02f);}
template<class...A>v3 facade_glass(v3 p,v3 n,v3 c,float l,float f,bool b,A...){hit|=GLASS;return c+(b?.1f:.2f);}
template<class...A>v3 water_radiance(v3 p,v3 d,A...){hit|=WATER;return d*.5f+.5f;}
template<class...A>v3 street_contact(v3 p,A...){hit|=STREET;return metal::mk_float3(.8f);}
template<class...A>v3 park_turf(v2 p,A...){hit|=TURF;return metal::mk_float3(.2f);}
template<class...A>v3 window_sky(v3 p,v3 d,A...){hit|=WSKY;return d*.2f+.3f;}
inline v3 sunColor(const Globals&){return metal::mk_float3(1.f);}inline bool no_direct_sun(const Globals&){return false;}
inline bool period_has(unsigned,const Globals&){return false;}inline float water_light(float e){return e;}
namespace REF{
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

}
namespace CUT{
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
    float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
    float _e1141 = noise(p_42.xz * 0.23f, noise_tex, repeat_samp);
    metal::float3 _e1154 = c_19;
    c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y))));
    metal::float3 _e1156 = c_19;
    return _e1156;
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
    metal::float3 _e2529 = district_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    c_23 = _e2529;
    if ((((s_22.paint.w >= 24.0f) && (s_22.paint.w <= 28.0f)) || (s_22.paint.w == 46.0f)) || (s_22.paint.w == 48.0f)) {
        metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
        metal::float3 _e2551 = c_23;
        c_23 = _e2551 * _e2549.x;
    }
    return F1Surface { metal::mk_float4(c_23, 0.0f), false };
}

}
namespace COPY{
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

}
namespace BAD48{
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
        return _e122 * ((0.78f + (0.24f * _e126)) + (0.19f * grain_2));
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
    float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
    float _e1141 = noise(p_42.xz * 0.23f, noise_tex, repeat_samp);
    metal::float3 _e1154 = c_19;
    c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y))));
    metal::float3 _e1156 = c_19;
    return _e1156;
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
    metal::float3 _e2529 = district_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    c_23 = _e2529;
    if ((((s_22.paint.w >= 24.0f) && (s_22.paint.w <= 28.0f)) || (s_22.paint.w == 46.0f)) || (s_22.paint.w == 48.0f)) {
        metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
        metal::float3 _e2551 = c_23;
        c_23 = _e2551 * _e2549.x;
    }
    return F1Surface { metal::mk_float4(c_23, 0.0f), false };
}

}
namespace BAD26{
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
    float half_road = metal::max(1.0f, a_7.z * 0.5f) - 0.57f;
    bool minor = tag == 25.0f;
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
    float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
    float _e1141 = noise(p_42.xz * 0.23f, noise_tex, repeat_samp);
    metal::float3 _e1154 = c_19;
    c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y))));
    metal::float3 _e1156 = c_19;
    return _e1156;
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
    metal::float3 _e2529 = district_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    c_23 = _e2529;
    if ((((s_22.paint.w >= 24.0f) && (s_22.paint.w <= 28.0f)) || (s_22.paint.w == 46.0f)) || (s_22.paint.w == 48.0f)) {
        metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
        metal::float3 _e2551 = c_23;
        c_23 = _e2551 * _e2549.x;
    }
    return F1Surface { metal::mk_float4(c_23, 0.0f), false };
}

}

unsigned long hit;namespace metal{float3 ddx,ddy;}Tally tally;float g_salt;
#include <vector>
#include <random>
struct In{v3 p,n,c;float fp,d,l,v;};
#define RUN(NS) template<> R run<NS::Surface>(float w,const In&i,const Globals&g){metal::texture2d<float>t;metal::sampler s;type_15 b[1];_mslBufferSizes z;hit=0;\
 NS::Surface q={};q.p=i.p;q.n=i.n;q.paint=metal::float4{i.c.x,i.c.y,i.c.z,w};q.local=i.p;q.part=3.5f;q.occlusion=v2{.1f,.4f};\
 auto r=NS::f1_forward(q,i.p,i.n,i.d,i.fp,i.l,i.v,i.c,g,t,s,t,t,t,*b,0,0,*b,0,t,*b,z);return {r.color,r.complete,hit};}
struct R{metal::float4 c;bool done;unsigned long h;};
template<class S>R run(float,const In&,const Globals&);
RUN(REF) RUN(CUT) RUN(COPY) RUN(BAD48) RUN(BAD26)
static bool same(const R&a,const R&b){return !memcmp(&a.c,&b.c,16)&&a.done==b.done&&a.h==b.h;}
int main(){const int keep[]={0,24,25,26,32,33,37,38,39,40,41,42,43,44,45,46,47,48,50,57,59,60,61,62,63,65,66,67};bool in[256]={};for(int k:keep)in[k]=1;std::mt19937 r(7);auto U=[&](float a,float b){return a+(b-a)*(r()/4294967296.f);};
 std::vector<In> cs;for(int i=0;i<160;i++){In x;float up=(i%5==0)?1.f:(i%5==1)?-.3f:U(-1,1),a=U(0,6.2831f),h=sqrtf(fmaxf(0.f,1-up*up));
  x.n=v3{h*cosf(a),up,h*sinf(a)};x.p=v3{U(-200,5000),U(-1,260),U(-7000,800)};
  float wd[]={2.f,2.5f,4.5f,6.f,8.5f,11.f,12.f,13.5f,14.f,15.f,19.f,20.f,24.f};
  x.c=i%2?v3{U(-90,90),U(-12,12),wd[(i/2)%13]}:v3{U(0,1),U(0,1),U(0,1)};
  float f[]={.01f,.04f,.12f,.4f,.9f,1.7f,4.f,9.f};x.fp=f[i%8];x.d=U(20,6000);x.l=U(0,1);x.v=(i%7)?U(0,1):0.f;cs.push_back(x);}
 long n=0,bad=0,cbad=0,m48=0,m26=0,h48=0;int ulp=0;
 auto each=[&](float w,auto f){for(auto&x:cs){Globals g={};g.sun=metal::float4{.45f,.72f,-.52f,1.f};g.optics.x=1;g.eye=metal::float4{3,40,5,7.5f};f(run<REF::Surface>(w,x,g),x,g);}};
 for(int k:keep){std::vector<float>ws={(float)k};float a=k,b=k;for(int i=0;i<6;i++){a=nextafterf(a,1e9f);b=nextafterf(b,-1e9f);ws.push_back(a);ws.push_back(b);}
  for(int i=0;i<24;i++)ws.push_back(k+U(-.499f,.499f));for(float e:{k-.5f,k+.5f,k+.3125f})if(rintf(e)>=0&&in[(int)rintf(e)])ws.push_back(e);
  for(float w:ws)each(w,[&](const R&x,const In&i,const Globals&g){n++;bad+=!same(x,run<CUT::Surface>(w,i,g));cbad+=!same(x,run<COPY::Surface>(w,i,g));
   m48+=!same(x,run<BAD48::Surface>(w,i,g));m26+=!same(x,run<BAD26::Surface>(w,i,g));});}
 printf("{\"in_set_cases\":%ld,\"cut_diff\":%ld,\"copy_diff\":%ld,\"mutant48_caught\":%ld,\"mutant26_caught\":%ld,\"outside_changed_keys\":[",n,bad,cbad,m48,m26);
 bool first=1;long same_out=0;for(int k=-4;k<72;k++){if(k>=0&&in[k])continue;long d=0;each(k,[&](const R&x,const In&i,const Globals&g){d+=!same(x,run<CUT::Surface>(k,i,g));});
  if(d){printf("%s%d",first?"":",",k);first=0;}else same_out++;}
 printf("],\"outside_same_keys\":%ld}\n",same_out);}
