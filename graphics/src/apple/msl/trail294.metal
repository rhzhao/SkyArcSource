// D7_TRAIL_7 — graphics/shaders/d7_wake.wgsl. Keep the existing 48-byte input.
struct eddy_vsOutput {
    metal::float4 pos [[position]];
    metal::float2 uv [[user(loc0), center_perspective]];
    metal::float3 gain [[user(loc1), center_perspective]];
    metal::float3 support [[user(loc2), flat]];
};

vertex eddy_vsOutput eddy_vs(
    eddy_vsInput t [[stage_in]], uint idx [[vertex_id]], constant Globals& g [[buffer(1)]]
) {
    using namespace metal;
    float2 uv = corner(idx);
    float u = .5 + .5 * uv.x;
    float3 a = t.anchor.xyz, b = t.track.xyz;
    float3 dir = normalize(b - a);
    float3 center = mix(a, b, u);
    float3 side = normalize(cross(dir, g.eye.xyz - center) + float3(1e-6));
    float width = mix(t.anchor.w, t.track.w, u);
    float span = length(b - a);
    float3 p = center + side * uv.y * width + dir * uv.x * min(width * .46, span * .21);
    float3 support = float3(0.);
    float source_w = 0.;
    if (g.seat.z >= -5.) {
        float3 mid = .5 * (a + b);
        float3 view = g.eye.xyz - mid;
        float range2 = dot(view, view);
        float local = 1. - smoothstep(576., 1600., range2);
        if (local > 0.) {
            float radius = .5 * (t.anchor.w + t.track.w);
            float2 ext = min(.46 * float2(t.anchor.w, t.track.w), float2(.21 * span));
            // Both original knots stay within the flat part of the seal.
            float joint = 1. - 2. * min(ext.x, ext.y) / (span + ext.x + ext.y);
            support = float3(local, joint, 0.);
            float step_m = t.flow.z - t.flow.w;
            float flare = abs(t.track.w - t.anchor.w) / max(.01, step_m);
            float thin = smoothstep(.08, .24, step_m) * (1. - smoothstep(.010, .019, flare))
                       * (1. - smoothstep(.30, .50, radius));
            if (thin > 0. && range2 > 1e-8) {
                // Keep the first knot attached to the actual emitter.
                float3 body = (transpose(g.body) * float4(a, 0.)).xyz;
                float gap = length(float3(abs(body.x) - 7.38, body.y + .25, body.z - 3.49));
                float attach = smoothstep(.10, .10 + max(4.3, 12.5 * step_m), gap);
                float3 ray = view * rsqrt(range2);
                float3 raw = cross(dir, ray);
                float sine = length(raw);
                float mean = mix(sine, length(cross(g.direction.xyz, ray)), .55);
                float facing = (1. - smoothstep(.23, .75, mean)) * (1. - smoothstep(.62, .92, sine));
                float aspect = span * sine / (2. * radius);
                float weight = local * thin * attach * facing * (1. - smoothstep(.10, 1., aspect));
                if (weight > 0.) {
                    float3 ref_axis = abs(ray.y) > .9 ? float3(1., 0., 0.) : float3(0., 1., 0.);
                    float3 normal = normalize(dot(raw, raw) > 1e-10 ? raw : cross(ref_axis, ray));
                    float3 across = cross(ray, normal);
                    float range_m = dot(view, ray);
                    float front = max(g.vp[3].z, range_m - .5 * span * abs(dot(dir, ray)));
                    float stretch = clamp(aspect * range_m / (front * joint), 1., 1.4);
                    float3 disc = mid + radius * (across * (uv.x * stretch) + normal * uv.y);
                    source_w = (g.vp * float4(p, 1.)).w;
                    p = mix(p, disc, weight);
                    support.z = weight;
                }
            }
        }
    }
    float gain = mix(t.flow.x, t.flow.y, mix(u, .5, support.z));
    return {g.vp * float4(p, 1.), uv, float3(gain, mix(t.flow.z, t.flow.w, u), source_w), support};
}

struct eddy_fsOutput {
    metal::float4 color [[color(0)]];
};

fragment eddy_fsOutput eddy_fs(
    eddy_vsOutput s [[stage_in]], constant Globals& g [[buffer(1)]],
    metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]],
    metal::sampler repeat_samp [[sampler(0)]]
) {
    using namespace metal;
    float n = noise(float2(s.gain.y * .72, s.uv.y * 1.3 + g.eye.w), noise_tex, repeat_samp);
    float edge = abs(s.uv.y + .21 * (n - .5));
    float roll = s.gain.y * 1.17 - g.eye.w * 3.2;
    float curl = .49 * sin(roll + 2.68 * n);
    float braid = exp(-31. * sq(s.uv.y - curl));
    float shear = exp(-16. * sq(s.uv.y + .64 * curl));
    float depth = (.70 * exp(-4.3 * edge * edge) + .27 * braid + .16 * shear)
                * (1. - smoothstep(.57, 1., abs(s.uv.x)) * .58);
    float reverse_z = s.pos.z;
    if (s.support.x > 0.) {
        float seal = (1. - smoothstep(s.support.y, 1., abs(s.uv.x)))
                   * (1. - smoothstep(.62, 1., abs(s.uv.y)));
        depth *= mix(1., seal, s.support.x);
        if (s.support.z > 0.) {
            float rr = dot(s.uv, s.uv);
            float core = .70 + .27 * sqrt(4.3 / 31.) + .16 * sqrt(4.3 / 16.);
            depth = mix(depth, core * exp(-4.3 * rr) * (1. - smoothstep(.49, 1., rr)), s.support.z);
            n = mix(n, .5, s.support.z);
            // Both the original and displaced strip must survive the near fade.
            reverse_z = max(reverse_z, g.vp[3].z / max(s.gain.z, 1e-5));
        }
    }
    if (g.seat.z >= -5.) {
        depth *= 1. - smoothstep(.25, .98, reverse_z);
    }
    bool night = at_night(g);
    float3 sun = no_direct_sun(g) && !night ? horizon(g) * 2. : sunColor(g) * 1.18;
    float3 light = mix(float3(.66, .78, .86), sun, .5 + .35 * n);
    return {float4(night ? tonemap(NIGHT_CLOUD * (1. + .5 * n)).rgb : light,
                   sat(s.gain.x * depth * (.62 + .59 * n)))};
}
