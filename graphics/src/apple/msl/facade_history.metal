// Optional post step. The previous buffer contains ungraded static facade
// colour and a visibility tag. The main depth buffer is never interpolated.
struct CityReprojection {
    metal::float4x4 previous_from_current;
    metal::float4 params; // influence at this step, near, focal length, reserved
};
struct CityResolved {
    metal::float4 display [[color(0)]];
    metal::float4 history [[color(1)]];
};
fragment CityResolved facade_history_fs(
    fsInput ip [[stage_in]], metal::float4 clip [[position]],
    metal::texture2d<float> scene [[texture(0)]],
    metal::texture2d<float> previous [[texture(1)]],
    metal::depth2d<float> depthBuffer [[texture(2)]],
    metal::sampler linearFilter [[sampler(0)]],
    constant CityReprojection& frame [[buffer(0)]]
) {
    using namespace metal;
    float2 uv = ip.uv;
    float4 display = finish_color(Screen {clip, uv}, true, scene, linearFilter);
    uint2 xy = uint2(clip.xy);
    float4 now = scene.read(xy);
    float3 resolved = now.xyz;
    float tag = 1.0f;
    // Only opaque facade materials write zero. Foreground transparency,
    // moving traffic, the aircraft, trees and the sky reject accumulation.
    if (now.w == 0.0f) {
        float z = depthBuffer.read(xy);
        float depth = frame.params.y / max(z, 1e-9f);
        if (depth >= 256.0f && depth < 16384.0f) {
            tag = (log2(depth) - 7.0f) * 0.125f;
            float4 ndc = float4(uv * float2(2,-2) + float2(-1,1), z, 1.0f);
            float4 old = frame.previous_from_current * ndc;
            float2 coord = old.xy / max(old.w, 1e-4f) * float2(0.5f, -0.5f) + 0.5f;
            float2 dims = float2(scene.get_width(),scene.get_height());
            float2 edge = min(coord, 1.0f-coord) * dims;
            float footprint = depth / frame.params.z;
            float fade = smoothstep(0.34f,0.86f,footprint);
            if (frame.params.x * fade > 0.0f && old.w > 0.25f && min(edge.x,edge.y) > 0.5f) {
                float expect = tag + log2(old.w) * 0.125f;
                // Test each surface independently. Two different depths
                // must not filter into an apparently matching third one.
                float2 pos = coord*dims - 0.5f;
                uint2 at = min(uint2(pos),uint2(dims)-2u);
                float2 f = fract(pos);
                f = mix(f, f*f*(3.0f-2.0f*f), 0.28f);
                float3 sum = 0.0f;
                float total = 0.0f;
                for (uint n=0; n<4; ++n) {
                    uint2 off = uint2(n&1u, n>>1u);
                    float4 h = previous.read(at+off);
                    float2 w = select(1.0f-f, f, off != 0u);
                    float visibility = 1.0f-smoothstep(0.0024f,0.0058f,abs(h.w-expect));
                    float a = (h.w >= 0.12f && h.w < 0.89f) ? visibility*w.x*w.y : 0.0f;
                    sum += h.rgb*a;
                    total += a;
                }
                float trust = fade * smoothstep(0.33f,0.92f,total);
                resolved = mix(now.rgb, sum/max(total,1e-5f), frame.params.x*trust);
                // Retain the normal edge treatment at silhouettes. The
                // original grade is linear, applied once in current UVs.
                float2 q = uv-0.5f;
                float3 graded = mix(float3(lum(resolved)),resolved,1.12f)*(1.012f-0.29f*dot(q,q));
                display.rgb = mix(display.rgb, graded, 0.88f*trust);
            }
        }
    }
    return CityResolved { display, float4(resolved,tag) };
}
