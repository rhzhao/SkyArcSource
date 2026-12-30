// T2b. Opaque PSOs write a signed confidence into the existing alpha.
// The offset is a sampling coordinate, motion is old minus current.
struct T2Frame {
    metal::float4x4 world;
    metal::float4x4 aircraft;
    metal::float4x4 unproject;
    metal::float4 lens;       // near, detailed terrain reach, sample offset
    metal::float4 state;      // reset, control surface motion, motion sign, change bits
    metal::float4 grid;       // aircraft world xz, half span, tile count per side
    uint changed[72];
    metal::float4 skyCuts[8];  // bounds in the previous centered view
    float maxZ[8];             // nearest reverse depth of each dropped tile
};
static_assert(sizeof(T2Frame) == 688, "T2Frame must match t2.rs");
struct T2Pass {
    metal::float4 color [[color(0)]];
    metal::float2 motion [[color(1)]];
    float reactive [[color(2)]];
};

// W4's edge-directed filter in linear light. Keep grading in t2b_compose.
// Read the actual raster sample, never a jitter-corrected reprojection UV.
inline float3 t2_car_aa(float3 c, float2 pos, texture2d<float> scene) {
    constexpr sampler linearFilter(coord::normalized, address::clamp_to_edge, filter::linear);
    float2 d = 1.0f / float2(scene.get_width(), scene.get_height());
    float2 p = pos * d;
    float m = lum(c);
    float a = lum(rgb(p - d, scene, linearFilter));
    float b = lum(rgb(p + float2(d.x,-d.y), scene, linearFilter));
    float f = lum(rgb(p + float2(-d.x,d.y), scene, linearFilter));
    float h = lum(rgb(p + d, scene, linearFilter));
    float lo = min(m, min(min(a,b), min(f,h)));
    float hi = max(m, max(max(a,b), max(f,h)));
    if (hi - lo <= max(0.03125f, hi * 0.121f)) return c;
    float2 grad = float2(f+h-a-b, a+f-b-h);
    float denom = min(abs(grad.x),abs(grad.y)) + max(0.008f, (a+b+f+h) * 0.03125f);
    float2 t = d * clamp(grad / denom, -6.0f, 6.0f);
    float3 narrow = (rgb(p - t/6.0f,scene,linearFilter) + rgb(p + t/6.0f,scene,linearFilter)) * 0.5f;
    float3 broad = narrow * 0.5f +
        (rgb(p - t*0.5f,scene,linearFilter) + rgb(p + t*0.5f,scene,linearFilter)) * 0.25f;
    return mix(c, (lum(broad)<lo || lum(broad)>hi) ? narrow : broad, 0.73f);
}

inline T2Pass t2_input(float4 position, texture2d<float> scene,
                       depth2d<float> depth, constant T2Frame& f, bool carAA) {
    using namespace metal;
    uint2 xy = uint2(position.xy);
    float4 src = scene.read(xy);
    T2Pass out = {float4(src.rgb,1.0f),float2(0.0f),1.0f};
    int signedCode = int(rint(src.a * 255.0f)) - 128;
    // A nearly covered jet can contract to -1. Exclude the entire Arc07
    // rig with margin. Vehicles in this volume keep the original fallback.
    if (carAA && signedCode == -1) {
        float2 dims = float2(scene.get_width(),scene.get_height());
        float2 center = (position.xy + f.lens.zw) / dims;
        float4 local = f.unproject * float4(center * float2(2,-2) + float2(-1,1), depth.read(xy), 1);
        if (local.w > 0.0f && dot(local.xyz,local.xyz) > 576.0f * local.w * local.w)
            out.color.rgb = t2_car_aa(src.rgb, position.xy, scene);
        return out; // Full rejection and zero motion, even on a reset.
    }
    if (f.state.x != 0.0f) return out;
    // The center means no reliable owner. Full coverage, additive lights
    // and unknown velocities never receive a fabricated rigid transform.
    if (abs(signedCode) <= 1) return out;
    bool jet = signedCode < 0;
    float z = depth.read(xy);
    if (jet && z <= 0.0f) return out;
    float2 size = float2(scene.get_width(),scene.get_height());
    float2 uv = (position.xy + f.lens.zw) / size;
    float4 ndc = float4(uv * float2(2,-2) + float2(-1,1), z, 1);
    float4 old = jet ? (f.aircraft * ndc) : (f.world * ndc);
    if (old.w <= 0.05f || !all(isfinite(old))) return out;
    float2 oldUV = old.xy / old.w * float2(0.5f,-0.5f) + 0.5f;
    if (any(oldUV <= 0.0f) || any(oldUV >= 1.0f)) return out;
    float confidence = float(abs(signedCode)) * (jet ? (1.0f / 128.0f) : (1.0f / 127.0f));
    if (jet) {
        confidence *= (1.0f - 0.87f * f.state.y);
    } else if (f.state.w >= 8.0f) {
        // Check disocclusions at the previous sample, including a distant
        // unchanged mountain (old.z > 0) newly visible behind a lost tree.
        // old.w is positive, so the depth test needs no extra division.
        uint count = min(uint(f.state.w) >> 3u, 8u);
        for (uint i=0; i<count; ++i) {
            float4 r = f.skyCuts[i];
            if (old.z <= f.maxZ[i] * old.w && all(oldUV >= r.xy) && all(oldUV <= r.zw)) {
                confidence = 0.0f;
                break;
            }
        }
    }
    if (!jet && z > 0.0f && f.state.w != 0.0f) {
        float d = f.lens.x / z;
        uint change = uint(f.state.w);
        if (change & 4u) confidence *= smoothstep(1240.0f,1340.0f,d);
        // Keep the same estimator on a cache transition. Outside each
        // receiver range the response is exactly unchanged.
        if (change & 1u) confidence *= 1.0f - 0.28f * (1.0f-smoothstep(720.0f,1240.0f,d));
        if ((change & 2u) && d < f.lens.y + 2048.0f) {
            float4 local = f.unproject * ndc;
            float2 cell = floor((local.xz / local.w + f.grid.xy + f.grid.z) * (1.0f/1024.0f));
            if (all(cell >= 0.0f) && all(cell < f.grid.w)) {
                uint id = uint(cell.y)*uint(f.grid.w) + uint(cell.x);
                if (f.changed[id >> 5u] & (1u << (id & 31u))) confidence = 0.0f;
            }
        }
    }
    out.motion = (oldUV - uv) * size * f.state.z;
    out.reactive = saturate(1.0f-confidence);
    return out;
}

fragment T2Pass t2_post(
    fsInput v [[stage_in]], float4 position [[position]],
    texture2d<float> scene [[texture(0)]], depth2d<float> depth [[texture(1)]],
    constant T2Frame& f [[buffer(0)]]
) {
    return t2_input(position, scene, depth, f, false);
}

fragment T2Pass t2_post_car(
    fsInput v [[stage_in]], float4 position [[position]],
    texture2d<float> scene [[texture(0)]], depth2d<float> depth [[texture(1)]],
    constant T2Frame& f [[buffer(0)]]
) {
    return t2_input(position, scene, depth, f, true);
}

// Reuse the existing composition pass, after Temporal and before the HUD.
// RGB stays linear until the sRGB destination. No second full-size pass.
fragment float4 t2b_compose(Cover v [[stage_in]], texture2d<float> scene [[texture(0)]], texture2d<float> hud [[texture(1)]]) {
    constexpr sampler linearFilter(coord::normalized, address::clamp_to_edge, filter::linear);
    float4 ui = hud.sample(linearFilter,v.uv);
    float3 raw = max(scene.sample(linearFilter,v.uv).rgb,0.0f);
    float2 q = v.uv-0.5f;
    float3 background = saturate(mix(float3(lum(raw)),raw,1.12f)*(1.012f-0.29f*dot(q,q)));
    if (ui.a == 0.f) return float4(background,1.f);
    float3 ink = pow(max(ui.rgb/max(ui.a,.001f),0.f),float3(2.2f));
    return float4(mix(background,ink,ui.a),1.f);
}
