// 0.10.19 · 02 · hand-written MSL for the transonic condensation march.
// Replaces condensate and mist_volume of the frozen 188 base
// (Diagnostics/0.10.15/solar/A.metal). mist_volume keeps its signature, so all
// four callers (mist_fs, air_fs, shock_fs and its mirror) and every binding stay.
//
// Kept exactly: body-space box, step count, dt, per-pixel jitter offset,
// accumulated sample positions p += dt * v, the three chained noise3_ taps and
// their order, every density / lighting expression in the same operand order,
// the 0.003 density gate, the 0.025 early exit and the epilogue.
// Changed:
//   1. Uniform-only terms are evaluated once per pixel (VapourK) instead of per step.
//   2. Empty march: with no shock pulse and sat(aero.x) <= 0.006 every region test
//      in condensate is false, so no step can contribute. The step loop is
//      skipped; remain stays 1, col stays 0 and the epilogue runs unchanged.
//   3. Empty samples: without a shock pulse, wake and cone are false by
//      definition, so a sample outside the wing region returns before r, theta
//      and the noise taps. The shared ring term and sin(phase) are computed once.

struct VapourK {
    metal::float4 pulse;
    float t10;
    float t3;
    float t32;
    float t57;
    float aero;
    float top;
    float tilt;
    float slip;
    float steer;
    float advance;
    float front0;
    float pad;
    float pz3;
    float pz83;
    float swirl;
    float smear;
    float chord_hi;
    float base_lo;
    float base_hi;
    float fan_lo;
    float fan_hi;
    float lift0;
    bool shock;
    bool wing;
    bool wake_on;
    bool cone_on;
};

VapourK vapour_k(
    constant Globals& g
) {
    VapourK k;
    k.pulse = g.pulse;
    float t = g.eye.w;
    k.t10 = t * 10.0;
    k.t3 = t * 3.0;
    k.t32 = t * 3.2;
    k.t57 = t * 5.7;
    k.aero = sat(g.aero.x);
    k.top = (g.engine.w >= 0.0) ? 1.0 : -1.0;
    k.tilt = metal::clamp(g.aero.y, -0.28, 0.28);
    k.slip = metal::clamp(g.aero.z, -0.14, 0.14);
    // side * clamp(...) with side = +-1 is an exact sign flip.
    k.steer = metal::clamp((g.aero.z * 1.4) + (g.controls.y * 0.17), -0.26, 0.26);
    k.shock = (k.pulse.x + k.pulse.y) > 0.005;
    k.wing = k.aero > 0.006;
    k.wake_on = k.shock && (k.pulse.y > 0.0);
    k.cone_on = k.shock && (k.pulse.x > 0.0);
    k.advance = ((1.55 * k.pulse.z) - (0.68 * k.pulse.x)) + (0.38 * metal::sin((t * 9.0) + k.pulse.w));
    k.front0 = -2.94 + k.advance;
    k.pad = (0.64 * (0.48 + k.pulse.z)) + (0.555 * (1.58 + (2.48 * k.pulse.z)));
    k.pz3 = 3.0 * k.pulse.z;
    k.pz83 = 0.83 * k.pulse.z;
    k.swirl = 0.48 + k.pulse.z;
    k.smear = 1.58 + (2.48 * k.pulse.z);
    k.chord_hi = 0.632 + (0.57 * k.aero);
    k.base_lo = -0.59 - (0.81 * k.aero);
    k.base_hi = 0.89 + (2.12 * k.aero);
    k.fan_lo = 0.22 + (0.19 * k.aero);
    k.fan_hi = 0.5 + (0.57 * k.aero);
    k.lift0 = 0.146 + (0.09 * k.aero);
    return k;
}

float vapour_density(
    metal::float3 p,
    thread const VapourK& k,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float z = p.z;
    float x = metal::abs(p.x);
    float reach = sat((x - 1.15) / 6.54);
    float lip = -4.6 + (reach * 6.92);
    float chord = (z - lip) / (7.87 - (6.41 * reach));
    if (!(k.shock) && ((((x <= 0.72) || (x > 8.3)) || (chord < -0.13)) || (chord > 1.31))) {
        return 0.0;
    }
    float base = (p.y - (0.39 - (0.59 * reach))) * k.top;
    bool wing_here = ((((((k.wing && (x > 1.03)) && (x < 8.21)) && (chord > -0.35)) && (chord < k.chord_hi)) && (base > k.base_lo)) && (base < k.base_hi));
    if (!(k.shock) && !(wing_here)) {
        return 0.0;
    }
    float yy = p.y + ((z - 1.0) * k.tilt);
    float r = metal::length(metal::float2(p.x - (z * k.slip), yy * 1.18));
    float plume = (z - 4.5) - k.pz3;
    float ring = ((r - 5.14) - (0.38 * plume)) - k.pz83;
    bool wake = ((k.wake_on && (plume > -2.01)) && (plume < 6.01)) && (metal::abs(ring) < 3.47);
    float dz = (z + 2.94) - k.advance;
    bool cone = (((((k.cone_on && (z < 11.61)) && (r > 0.67)) && (r < 10.4)) && (dz > (((0.94 * r) - k.pad) - 0.22))) && (dz < (((1.32 * r) + k.pad) + 2.42)));
    if ((!(wing_here) && !(wake)) && !(cone)) {
        return 0.0;
    }
    metal::float3 a = metal::float3(p.xy, z - k.t10);
    float n0 = noise3_((a * 0.53) + metal::float3(k.pulse.w), noise_tex, repeat_samp);
    float n1 = noise3_((a * 1.39) + metal::float3(n0), noise_tex, repeat_samp);
    float n2 = noise3_((a * 3.81) + metal::float3(n1), noise_tex, repeat_samp);
    float vapor = (((n0 - 0.5) * 0.61) + ((n1 - 0.5) * 0.32)) + ((n2 - 0.5) * 0.18);
    float d = 0.0;
    if (wake || cone) {
        float theta = metal::atan2(yy, p.x + 0.00001);
        float lobe = (0.41 * metal::cos(((theta * 3.0) + k.pulse.w) + k.t3)) + (0.23 * metal::sin((theta * 7.0) - k.t32));
        if (cone) {
            float sweep = metal::abs(metal::cos(theta));
            float sweep2 = sq(sweep);
            float front = (k.front0 + (r * (1.32 - (0.38 * sweep2)))) + (lobe * k.swirl);
            float delta = (z - front) + (vapor * k.smear);
            float rim_v = 1.0 - metal::smoothstep(5.6, 8.36, (r + (vapor * 2.5)) + lobe);
            float hole = metal::smoothstep(0.68, 1.68, r);
            float inner = metal::smoothstep(-0.21, 0.38, delta) * (1.0 - metal::smoothstep(0.54, 2.96 + vapor, delta));
            float cut = metal::smoothstep(-0.26, 0.085, (vapor + 0.132) - (k.pulse.z * (0.4 + (0.19 * metal::sin((6.0 * theta) + z)))));
            float cap = 1.0 - metal::smoothstep(7.4, 11.6, z);
            d = d + ((((((k.pulse.x * hole) * rim_v) * inner) * cut) * cap) * (0.48 + (vapor * 0.93)));
        }
        if (wake) {
            float shell_v = metal::abs((ring - (1.6 * vapor)) - lobe);
            d = d + (((((k.pulse.y * metal::smoothstep(-2.0, 1.0, plume)) * (1.0 - metal::smoothstep(1.0, 6.0, plume))) * (1.0 - metal::smoothstep(0.14, 1.93, shell_v))) * metal::smoothstep(-0.035, 0.29, vapor)) * 0.35);
        }
    }
    if (wing_here) {
        bool right = p.x > 0.0;
        float side_v = right ? 1.0 : -1.0;
        float phase_v = ((side_v * 1.73) + (z * 1.29)) - k.t57;
        float sp = metal::sin(phase_v);
        float skew = right ? k.steer : -(k.steer);
        float q = (chord + (0.035 * sp)) + (vapor * 0.17);
        float span_w = metal::smoothstep(1.04, 1.97, x) * (1.0 - metal::smoothstep(5.33, 7.73, x + (vapor * 0.84)));
        float fan_v = metal::smoothstep(-0.067, 0.125, q) * (1.0 - metal::smoothstep(k.fan_lo, k.fan_hi, q));
        float rise = metal::smoothstep(-0.03, 0.35, q);
        float dx = x - (((2.12 + (1.55 * rise)) + (0.38 * q)) + skew);
        float arch = metal::exp((-0.43 * dx) * dx);
        float thickness = 0.14 + ((0.33 + (0.57 * arch)) * k.aero);
        float lift_v = k.lift0 + ((rise * k.aero) * (0.29 + (0.84 * arch)));
        float centre = (lift_v + (vapor * (0.21 + (0.69 * rise)))) + ((0.092 * sp) * rise);
        float falloff = 1.0 - metal::smoothstep(0.057, thickness, metal::abs(base - centre));
        float fringe = metal::smoothstep(-0.15, 0.17, (((vapor + 0.19) - (0.42 * q)) + (0.17 * arch)) - (0.095 * reach));
        float striae = 0.5 + (0.5 * metal::cos((((base - lift_v) * 6.0) + (reach * 8.0)) + (vapor * 5.0)));
        float crest = (1.0 - metal::smoothstep(0.045, 0.36, metal::abs((base - 0.22) - (0.19 * rise)))) * (1.0 - metal::smoothstep(0.07, 0.31, metal::abs(q - 0.1)));
        d = d + (((k.aero * span_w) * (1.0 + skew)) * (((fan_v * falloff) * (((0.12 + (1.51 * fringe)) + vapor) + (0.15 * striae))) + (0.53 * crest)));
    }
    return metal::max(0.0, d);
}

MistPixel mist_volume(
    metal::float3 rd_4,
    float stop,
    metal::float2 px,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float4x4 basis = metal::transpose(g.body);
    metal::float3 eye_4 = (basis * metal::float4(g.eye.xyz, 0.0)).xyz;
    metal::float3 v_29 = (basis * metal::float4(rd_4, 0.0)).xyz;
    metal::float3 inv_3 = metal::float3(1.0) / metal::select(metal::float3(0.00001), v_29, metal::abs(v_29) > metal::float3(0.00001));
    VapourK k = vapour_k(g);
    bool wing_only = !(k.shock);
    metal::float3 lower_1 = wing_only ? metal::float3(-8.51, -2.79, -5.65) : metal::float3(-10.0, -8.5, -6.3);
    metal::float3 upper = wing_only ? metal::float3(8.51, 3.17, 5.86) : metal::float3(10.0, 8.5, 15.0);
    metal::float3 a_15 = (lower_1 - eye_4) * inv_3;
    metal::float3 b_8 = (upper - eye_4) * inv_3;
    metal::float3 lo_1 = metal::min(a_15, b_8);
    metal::float3 hi_2 = metal::max(a_15, b_8);
    float start_2 = metal::max(metal::max(lo_1.x, lo_1.y), metal::max(lo_1.z, 0.0));
    float end_1 = metal::min(metal::min(hi_2.x, hi_2.y), metal::min(hi_2.z, stop));
    if (start_2 >= end_1) {
        return MistPixel {metal::float4(0.0), 0.0};
    }
    int steps = wing_only ? static_cast<int>(metal::clamp(metal::ceil((end_1 - start_2) * 2.6), 9.0, 38.0)) : 42;
    float dt = (end_1 - start_2) / static_cast<float>(steps);
    // Empty march: no shock and no wing vapour means every step would return 0.
    int march = (k.shock || k.wing) ? steps : 0;
    bool night = at_night(g);
    float remain = 1.0;
    metal::float3 col_1 = metal::float3(0.0);
    if (march > 0) {
        metal::float4 jitter = noise_tex.sample(repeat_samp, (metal::floor(px) + metal::float2(0.5)) / metal::float2(256.0), metal::level(0.0));
        float offset_4 = 0.18 + (0.64 * jitter.x);
        metal::float3 p_44 = eye_4 + (v_29 * (start_2 + (dt * offset_4)));
        metal::float3 to_sun = (basis * metal::float4(g.sun.xyz, 0.0)).xyz;
        float glare = metal::pow(sat(metal::dot(rd_4, g.sun.xyz)), 5.0);
        float moist = 1.0 + (0.127 * g.climate.x);
        metal::float3 sun_c = sunColor(g);
        metal::float3 lit = metal::float3(1.37, 1.45, 1.52) * sun_c;
        metal::float3 edge_c = sun_c * (0.24 + (0.37 * glare));
        float glare42 = 0.42 * glare;
        for (int i_12 = 0; i_12 < march; i_12 += 1) {
            float den = vapour_density(p_44, k, noise_tex, repeat_samp);
            if (den > 0.003) {
                float extinction_2 = 1.0 - metal::exp(((-(den) * dt) * 1.15) * moist);
                if (!(night)) {
                    float face = metal::dot(metal::normalize(metal::float3(p_44.xy, 0.34)), to_sun);
                    float silhouette = metal::smoothstep(0.04, 0.31, den) * (1.0 - metal::smoothstep(0.32, 0.79, den));
                    float selfShade = wing_only ? ((0.105 * sat(den)) * sat(1.2 - (p_44.y * 0.53))) : 0.0;
                    float tone = sat(((((0.36 + (p_44.y * 0.043)) + glare42) + (0.197 * (1.0 - den))) + (0.162 * face)) - selfShade);
                    metal::float3 c_23 = metal::mix(metal::float3(0.261, 0.343, 0.46), lit, tone) + ((edge_c * silhouette) * sat(face));
                    col_1 = col_1 + ((c_23 * remain) * extinction_2);
                }
                remain = remain * (1.0 - extinction_2);
            }
            p_44 = p_44 + (dt * v_29);
            if (remain < 0.025) {
                break;
            }
        }
    }
    metal::float4 clip_2 = g.vp * metal::float4(g.eye.xyz + (rd_4 * end_1), 1.0);
    return MistPixel {metal::float4(night ? (NIGHT_CLOUD * (0.85 + (0.45 * remain))) : (col_1 / metal::float3(metal::max(0.00001, 1.0 - remain))), 1.0 - remain), sat(clip_2.z / clip_2.w)};
}

