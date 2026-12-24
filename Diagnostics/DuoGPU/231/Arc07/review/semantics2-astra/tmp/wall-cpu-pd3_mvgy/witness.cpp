
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <vector>
namespace metal { struct float2{float x,y; float2(){x=y=0;} float2(float a):x(a),y(a){} float2(float a,float b):x(a),y(b){} float2 yx_()const{return {y,x};}};
struct float3{float x,y,z; float3(){x=y=z=0;} float3(float a):x(a),y(a),z(a){} float3(float a,float b,float c):x(a),y(b),z(c){} float2 xz_()const{return {x,z};}}; struct float4{float x,y,z,w;};
#define O2(o) inline float2 operator o(float2 a,float2 b){return {a.x o b.x,a.y o b.y};} inline float3 operator o(float3 a,float3 b){return {a.x o b.x,a.y o b.y,a.z o b.z};}
O2(+) O2(-) O2(*) O2(/)
inline float abs(float a){return fabsf(a);} inline float floor(float a){return floorf(a);} inline float fract(float a){return fminf(a-floorf(a),0x1.fffffep-1f);} inline float cos(float a){return cosf(a);} inline float rint(float a){return rintf(a);}
inline float min(float a,float b){return fminf(a,b);} inline float max(float a,float b){return fmaxf(a,b);} inline float clamp(float a,float l,float h){return fminf(fmaxf(a,l),h);}
inline float2 abs(float2 a){return {fabsf(a.x),fabsf(a.y)};} inline float2 floor(float2 a){return {floorf(a.x),floorf(a.y)};} inline float2 fract(float2 a){return {fract(a.x),fract(a.y)};}
inline float smoothstep(float a,float b,float x){float t=clamp((x-a)/(b-a),0.f,1.f);return t*t*(3.f-2.f*t);} inline float3 mix(float3 a,float3 b,float t){return {a.x+(b.x-a.x)*t,a.y+(b.y-a.y)*t,a.z+(b.z-a.z)*t};} inline float mix(float a,float b,float t){return a+(b-a)*t;}
struct lod{float v;}; inline lod level(float v){return {v};} struct sampler{}; namespace access{struct sample;}
extern std::vector<float> tex; extern int reads; extern std::vector<float2> at;
template<class A,class B> struct texture2d{ float4 sample(sampler,float2 u,lod) const{ ++reads; at.push_back(u); float x=u.x*256.f-.5f,y=u.y*256.f-.5f; int a=(int)floorf(x),b=(int)floorf(y); float f=x-floorf(x),g=y-floorf(y);
 auto T=[&](int i,int j){return tex[(j&255)*256+(i&255)];}; return {mix(mix(T(a,b),T(a+1,b),f),mix(T(a,b+1),T(a+1,b+1),f),g),0,0,0}; } }; }
namespace clear_dusk { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace day { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_span39_x { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(1.35f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_span39_y { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 0.825f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_span40_x { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.178f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_span41_x { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.42f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_span40 { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.133f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_span41 { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.85f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_span_default { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.45f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_stagger38 { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_stagger40 { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_mortar40 { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.019f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_lime40 { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? -0.39f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_wood44_axis { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_wood44_pitch { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.169f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_wood43_rounded { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((metal::rint(k_2) == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_metal45_rounded { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (metal::rint(k_2) == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_louver_rounded { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (metal::rint(k_2) == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_louver_freq { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.5f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_read_e275 { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.73f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_read_e290_scale { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.5f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_read_e287 { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.32f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_floor_projection { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 9.0f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_x_facing { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_metal_flat_roof { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 9.0f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_fade_brick_far { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.70f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_fade_wood_far { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.60f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_fade_metal_far { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.2f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace m_fade_louver_far { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.15f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace g_gate_64_exact { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (s_22.paint.w == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace g_gate_lo_rounded { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((material_1 >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace g_gate_hi_rounded { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (material_1 <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace g_arg_rounded { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : material_1,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace g_arg_64_unmapped { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish(s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace n02_null_daylight { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace n02_null_clear_dusk { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace n02_daylight { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }
namespace n02_clear_dusk { float sat(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}
float noise(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::float2(3.0f) - (2.0f * v_22)))) + metal::float2(0.5f)) / metal::float2(256.0f), metal::level(0.0f));
    return _e20.x;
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
metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz_() : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx_() : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise(wood * metal::float2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise(wood * metal::float2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise(p_43.xz_() * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise(p_43.xz_() * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    float _e290 = noise(q_18 * 11.0f, noise_tex, repeat_samp);
    if (k_2 == 39.0f) {
        span_1 = metal::float2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::float2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::float2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise(metal::float2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

 struct S { metal::float4 paint; };
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f))) { c = wall_finish((material_1 == 64.0f) ? 39.0f : s_22.paint.w,colour,p,n,fp,noise_tex,repeat_samp); return 1; }
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp;                                 float _e1137 = curb_line(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise(p_42.xz_() * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y)))); c=c_19; return 0; } }

namespace metal { std::vector<float> tex; int reads; std::vector<float2> at; }
using metal::float3; using Fn=int(*)(float,float3,float3,float3,float,float3&);
uint32_t B(float f){uint32_t u; memcpy(&u,&f,4); return u;}
int main(){
    Fn fs[]={clear_dusk::run,day::run,m_span39_x::run,m_span39_y::run,m_span40_x::run,m_span41_x::run,m_span40::run,m_span41::run,m_span_default::run,m_stagger38::run,m_stagger40::run,m_mortar40::run,m_lime40::run,m_wood44_axis::run,m_wood44_pitch::run,m_wood43_rounded::run,m_metal45_rounded::run,m_louver_rounded::run,m_louver_freq::run,m_read_e275::run,m_read_e290_scale::run,m_read_e287::run,m_floor_projection::run,m_x_facing::run,m_metal_flat_roof::run,m_fade_brick_far::run,m_fade_wood_far::run,m_fade_metal_far::run,m_fade_louver_far::run,g_gate_64_exact::run,g_gate_lo_rounded::run,g_gate_hi_rounded::run,g_arg_rounded::run,g_arg_64_unmapped::run,n02_null_daylight::run,n02_null_clear_dusk::run,n02_daylight::run,n02_clear_dusk::run};
    const char*names[]={"clear_dusk","day","m_span39_x","m_span39_y","m_span40_x","m_span41_x","m_span40","m_span41","m_span_default","m_stagger38","m_stagger40","m_mortar40","m_lime40","m_wood44_axis","m_wood44_pitch","m_wood43_rounded","m_metal45_rounded","m_louver_rounded","m_louver_freq","m_read_e275","m_read_e290_scale","m_read_e287","m_floor_projection","m_x_facing","m_metal_flat_roof","m_fade_brick_far","m_fade_wood_far","m_fade_metal_far","m_fade_louver_far","g_gate_64_exact","g_gate_lo_rounded","g_gate_hi_rounded","g_arg_rounded","g_arg_64_unmapped","n02_null_daylight","n02_null_clear_dusk","n02_daylight","n02_clear_dusk"};
    float3 a={137.8f,18.366f,-84.19f}, x={1,0,0}, z={0,0,1}, y={0,1,0}, c={1412.37f,19.74f,-3318.42f};
    struct Set {const char*name; float3 p,n; float fp; bool c1;};
    Set sets[]={
        {"A3",a,z,.04f,false},
        {"x_face",a,x,.04f,false},
        {"flat",a,y,.04f,false},
        {"far",a,z,.12f,false},
        {"farther",a,z,.5f,false},
        {"stagger",{.31328f,.1848f,-84.19f},z,.04f,false},
        {"roof",{.1f,18.366f,.2575f},{.005f,sqrtf(1.f-.005f*.005f-.02f*.02f),.02f},.04f,false},
        {"C1near",c,z,.04f,true},{"C1mid",c,z,.18f,true},{"C1far",c,z,2.f,true}
    };
    for(auto &s:sets){
        uint32_t state=0x20261221U;
        metal::tex.clear();
        for(uint32_t yy=0;yy<256;yy++)for(uint32_t xx=0;xx<256;xx++){
            if(s.c1){state=1664525U*state+1013904223U;metal::tex.push_back((state>>24)/255.f);}
            else {uint32_t z0=(xx*0x9E3779B1u)^(yy*0x85EBCA77u)^0xA3231F07u;
            z0=(z0^(z0>>16))*0x7FEB352Du; z0=(z0^(z0>>15))*0x846CA68Bu; z0^=z0>>16; metal::tex.push_back((z0&0xFFFFFF)/16777216.f);}
        }
        float3 colour=s.c1?float3(.58f,.41f,.32f):float3(.62f,.54f,.46f);
        float ids[]={38,39,40,41,42,43,44,45,64};
        for(size_t i=0;i<sizeof fs/sizeof *fs;i++)for(float id:ids)for(int o=-1;o<=1;o++){
            uint32_t u=B(id)+o; float w; memcpy(&w,&u,4); float3 rgb; metal::reads=0;metal::at.clear();
            int in=fs[i](w,colour,s.p,s.n,s.fp,rgb);
            printf("%s %s %g %d %08x %d %d %08x,%08x,%08x",s.name,names[i],id,o,u,in,metal::reads,B(rgb.x),B(rgb.y),B(rgb.z));
            for(auto &p:metal::at) printf(" %08x:%08x",B(p.x),B(p.y));puts("");
        }
    }
}
