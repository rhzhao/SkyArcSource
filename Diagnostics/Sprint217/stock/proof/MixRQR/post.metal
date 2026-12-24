// language: metal2.4
#include <metal_stdlib>
#include <simd/simd.h>

using metal::uint;

struct Screen {
    metal::float4 clip;
    metal::float2 uv;
};

float lum(
    metal::float3 c
) {
    return metal::dot(c, metal::float3(0.262, 0.674, 0.064));
}

metal::float3 rgb(
    metal::float2 uv,
    metal::texture2d<float, metal::access::sample> frame_tex,
    metal::sampler linear_sampler
) {
    metal::float4 _e4 = frame_tex.sample(linear_sampler, uv, metal::level(0.0));
    return _e4.xyz;
}

metal::float4 finish_color(
    Screen s_2,
    bool aa,
    metal::texture2d<float, metal::access::sample> frame_tex,
    metal::sampler linear_sampler
) {
    metal::float3 c_1 = {};
    metal::float2 d = metal::float2(1.0) / static_cast<metal::float2>(metal::uint2(frame_tex.get_width(), frame_tex.get_height()));
    metal::float2 p = s_2.uv;
    metal::float3 _e9 = rgb(p, frame_tex, linear_sampler);
    c_1 = _e9;
    if (aa) {
        metal::float3 _e11 = c_1;
        float _e12 = lum(_e11);
        metal::float3 _e14 = rgb(p - d, frame_tex, linear_sampler);
        float _e15 = lum(_e14);
        metal::float3 _e21 = rgb(p + metal::float2(d.x, -(d.y)), frame_tex, linear_sampler);
        float _e22 = lum(_e21);
        metal::float3 _e28 = rgb(p + metal::float2(-(d.x), d.y), frame_tex, linear_sampler);
        float _e29 = lum(_e28);
        metal::float3 _e31 = rgb(p + d, frame_tex, linear_sampler);
        float _e32 = lum(_e31);
        float lo = metal::min(_e12, metal::min(metal::min(_e15, _e22), metal::min(_e29, _e32)));
        float hi = metal::max(_e12, metal::max(metal::max(_e15, _e22), metal::max(_e29, _e32)));
        if ((hi - lo) > metal::max(0.03125, hi * 0.121)) {
            metal::float2 grad = metal::float2(((_e29 + _e32) - _e15) - _e22, ((_e15 + _e29) - _e22) - _e32);
            float denom = metal::min(metal::abs(grad.x), metal::abs(grad.y)) + metal::max(0.008, (((_e15 + _e22) + _e29) + _e32) * 0.03125);
            metal::float2 t = d * metal::clamp(grad / metal::float2(denom), metal::float2(-6.0), metal::float2(6.0));
            metal::float3 _e79 = rgb(p - (t / metal::float2(6.0)), frame_tex, linear_sampler);
            metal::float3 _e84 = rgb(p + (t / metal::float2(6.0)), frame_tex, linear_sampler);
            metal::float3 narrow = (_e79 + _e84) * 0.5;
            metal::float3 _e93 = rgb(p - (t * 0.5), frame_tex, linear_sampler);
            metal::float3 _e97 = rgb(p + (t * 0.5), frame_tex, linear_sampler);
            metal::float3 broad = (narrow * 0.5) + ((_e93 + _e97) * 0.25);
            metal::float3 _e102 = c_1;
            float _e103 = lum(broad);
            float _e105 = lum(broad);
            c_1 = metal::mix(_e102, ((_e103 < lo) || (_e105 > hi)) ? narrow : broad, 0.73);
        }
    }
    float edge = metal::dot(p - metal::float2(0.5), p - metal::float2(0.5));
    metal::float3 _e118 = c_1;
    float _e119 = lum(_e118);
    metal::float3 _e121 = c_1;
    c_1 = metal::mix(metal::float3(_e119), _e121, 1.12);
    metal::float3 _e128 = c_1;
    c_1 = _e128 * (1.012 - (0.29 * edge));
    metal::float3 _e130 = c_1;
    return metal::float4(_e130, 1.0);
}

struct vsInput {
};
struct vsOutput {
    metal::float4 clip [[position]];
    metal::float2 uv [[user(loc0), center_perspective]];
};
vertex vsOutput vs(
  uint id [[vertex_id]]
) {
    metal::float2 p_1 = metal::float2(static_cast<float>((id << 1u) & 2u), static_cast<float>(id & 2u));
    const auto _tmp = Screen {metal::float4((p_1 * 2.0) - metal::float2(1.0), 0.0, 1.0), metal::float2(p_1.x, 1.0 - p_1.y)};
    return vsOutput { _tmp.clip, _tmp.uv };
}


struct fsInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct fsOutput {
    metal::float4 member_1 [[color(0)]];
};
fragment fsOutput fs(
  fsInput varyings_1 [[stage_in]]
, metal::float4 clip [[position]]
, metal::texture2d<float, metal::access::sample> frame_tex [[texture(0)]]
, metal::sampler linear_sampler [[sampler(0)]]
) {
    const Screen s = { clip, varyings_1.uv };
    metal::float4 _e2 = finish_color(s, true, frame_tex, linear_sampler);
    return fsOutput { _e2 };
}


struct color_onlyInput {
    metal::float2 uv [[user(loc0), center_perspective]];
};
struct color_onlyOutput {
    metal::float4 member_2 [[color(0)]];
};
fragment color_onlyOutput color_only(
  color_onlyInput varyings_2 [[stage_in]]
, metal::float4 clip_1 [[position]]
, metal::texture2d<float, metal::access::sample> frame_tex [[texture(0)]]
, metal::sampler linear_sampler [[sampler(0)]]
) {
    const Screen s_1 = { clip_1, varyings_2.uv };
    metal::float4 _e2 = finish_color(s_1, false, frame_tex, linear_sampler);
    return color_onlyOutput { _e2 };
}
