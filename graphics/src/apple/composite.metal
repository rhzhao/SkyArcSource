#include <metal_stdlib>
using namespace metal;
struct Cover { float4 p [[position]]; float2 uv; };
vertex Cover compose_vs(uint i [[vertex_id]]) {
    float2 uv = float2((i<<1)&2,i&2);
    return {float4(uv*float2(2,-2)+float2(-1,1),0,1),uv};
}
fragment float4 compose_fs(Cover v [[stage_in]], texture2d<float> scene [[texture(0)]], texture2d<float> hud [[texture(1)]]) {
    constexpr sampler linearFilter(coord::normalized, address::clamp_to_edge, filter::linear);
    float4 ui = hud.sample(linearFilter,v.uv);
    float3 background = scene.sample(linearFilter,v.uv).rgb;
    if (ui.a == 0.f) return float4(background, 1.f);
    float3 ink = pow(max(ui.rgb/max(ui.a,.001f),0.f),float3(2.2f));
    return float4(mix(background,ink,ui.a),1);
}
