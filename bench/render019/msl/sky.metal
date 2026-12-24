// 0.10.19 · 02 · hand-written MSL for the sky cloud volume and its scattering.
// Replaces cloud_density, density_color and volume of the frozen 188 base
// (Diagnostics/0.10.15/solar/A.metal). cloud_density and volume keep their
// signatures, so cloud_fs, sky_fs (reflection mode), aerial_clouds/fog and the
// field caller are unchanged; density_color had a single caller (volume).
//
// Kept exactly: step count, budget, the non-uniform step lattice, the jitter
// seed, sample positions, the 0.0005 density gate, the 0.009 early exit, every
// noise tap that can affect the result, and all shading expressions in the
// same operand order.
// Changed:
//   1. Per-ray scattering terms (phase lobes, sunset rim tint, sun * warm tint,
//      haze, skylight dim, period flags) are evaluated once per ray (CloudK)
//      instead of once per lit sample. ds = b - a is computed once per step.
//   2. Empty-sample culling in cloud_density, all bounds conservative.
//      RG8Unorm noise with linear filtering gives noise3_ in [0, 1]; the bounds
//      allow 1.004 per tap plus the remaining fast-math slack, so a culled
//      sample is one the base returns exactly 0 for:
//      a. h <= 0 or h >= 1.001: the height envelope is exactly 0
//         (smoothstep clamps to 0, or 1 - smoothstep(0.69, 1, h) is exactly 0).
//      b. before any tap: bulk can not reach -0.174 even with mass = 0.98.
//      c. after the first mass tap: 0.26 n1 + 0.125 n2 <= 0.3875.
//      d. after the detail tap: details + padding terms <= 0.085 n + 0.09,
//         so d <= 0 and sat(d * 7.8) = 0. This skips the dependent curl and
//         grit taps on samples that would be zero anyway.

struct CloudK {
    metal::float3 off_near;
    metal::float3 off_far;
    metal::float3 rim_c;
    metal::float3 warm_sun;
    float haze;
    float sky_dim;
    float forward;
    float glint;
    bool night;
    bool purple;
    bool full_far;
};

CloudK cloud_k(
    float sun,
    constant Globals& g
) {
    CloudK k;
    k.night = at_night(g);
    k.purple = sunset(g);
    k.full_far = g.origin.w < 0.5;
    k.off_near = g.sun.xyz * 107.0;
    k.off_far = g.sun.xyz * 415.0;
    k.haze = sat(0.5 * g.climate.x);
    k.sky_dim = 1.0 - (0.19 * k.haze);
    k.forward = (0.56 + (metal::pow(sun, 7.0) * 0.93)) + (metal::pow(sun, 32.0) * 1.76);
    k.glint = metal::pow(sun, 28.0);
    k.rim_c = metal::mix(metal::float3(0.66, 0.221, 0.243), metal::float3(1.19, 0.515, 0.223), sq(sq(sun)));
    k.warm_sun = sunColor(g) * metal::mix(metal::float3(1.26, 0.71, 0.4), metal::float3(1.0), g.sun.w);
    return k;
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
    float h_1 = (pos.y - LOW) / 2100.0;
    if ((h_1 <= 0.0) || (h_1 >= 1.001)) {
        return 0.0;
    }
    float floor_k = at_night(g) ? 0.536 : 0.576;
    float bell = 0.285 * sq((pos.y - 2660.0) / 958.0);
    float wet = 0.052 * g.climate.x;
    if ((((0.98 - floor_k) - bell) + wet) < -0.174) {
        return 0.0;
    }
    metal::float3 q = wind_coord(pos, g);
    float m0 = noise3_(q, noise_tex, repeat_samp);
    float lead = 0.59 * m0;
    if ((((lead + 0.3875) - floor_k) - bell) + wet < -0.174) {
        return 0.0;
    }
    float m1 = noise3_(q * 2.16, noise_tex, repeat_samp);
    float m2 = noise3_(q * 4.48, noise_tex, repeat_samp);
    float bulk = (((((lead + (0.26 * m1)) + (0.125 * m2)) - floor_k) - bell) + wet);
    if (bulk < -0.174) {
        return 0.0;
    }
    float swirl = noise3_((q * 10.1) + metal::float3(0.0, -(g.eye.w) * 0.009, 0.0), noise_tex, repeat_samp);
    float lean = 0.085 * swirl;
    if (((bulk + lean) + 0.09) < 0.0) {
        return 0.0;
    }
    if (ds < 360.0) {
        float c0 = noise3_((q * 23.0) + metal::float3(swirl), noise_tex, repeat_samp);
        curl = metal::mix(c0, 0.5, metal::smoothstep(96.0, 360.0, ds));
    }
    if (ds < 172.0) {
        float g0 = noise3_((q * 53.0) - metal::float3(curl), noise_tex, repeat_samp);
        grit = metal::mix(g0, 0.5, metal::smoothstep(48.0, 172.0, ds));
    }
    float details = (lean + (0.051 * curl)) + (0.027 * grit);
    float padding = metal::smoothstep(0.27, 0.68, h_1) * (1.0 - metal::smoothstep(0.74, 0.98, h_1));
    float d_6 = ((bulk + details) - (((1.0 - padding) * 0.031) * (1.0 - swirl))) + ((0.021 * padding) * (curl - 0.5));
    return (sat(d_6 * 7.8) * metal::smoothstep(0.0, 0.21, h_1)) * (1.0 - metal::smoothstep(0.69, 1.0, h_1));
}

metal::float3 cloud_shade(
    metal::float3 pl,
    float den,
    float ds_1,
    thread const CloudK& k,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float alt = sat((pl.y - 1770.0) * 0.00056);
    if (k.night) {
        float halo = city_halo(pl.xz);
        float lower = (1.0 - metal::smoothstep(0.14, 0.78, alt)) * (0.54 + (0.46 * den));
        return (NIGHT_CLOUD * (0.75 + (0.54 * alt))) + ((CITY_UPLIGHT * halo) * lower);
    }
    metal::float3 qn = wind_coord(pl + k.off_near, g);
    metal::float3 qf = wind_coord(pl + k.off_far, g);
    float n0 = noise3_(qn, noise_tex, repeat_samp);
    float n1 = noise3_(qn * 2.16, noise_tex, repeat_samp);
    float near_mass = ((0.59 * n0) + (0.26 * n1)) + 0.0625;
    if (ds_1 < 205.0) {
        float n2 = noise3_(qn * 4.48, noise_tex, repeat_samp);
        near_mass = near_mass + ((0.125 * (n2 - 0.5)) * (1.0 - metal::smoothstep(85.0, 205.0, ds_1)));
    }
    float occl = sat((((near_mass - 0.483) + (0.102 * k.haze)) - (0.285 * sq((pl.y - 2660.0) / 958.0))) * 7.4);
    float f0 = noise3_(qf, noise_tex, repeat_samp);
    float far_mass = (0.59 * f0) + 0.1925;
    if (k.full_far && (ds_1 < 520.0)) {
        float f1 = noise3_(qf * 2.16, noise_tex, repeat_samp);
        float f2 = noise3_(qf * 4.48, noise_tex, repeat_samp);
        far_mass = far_mass + ((1.0 - metal::smoothstep(180.0, 520.0, ds_1)) * (((0.26 * f1) + (0.125 * f2)) - 0.1925));
    }
    float deep = sat(((far_mass - 0.466) + (0.102 * k.haze)) * 5.0);
    float direct_1 = metal::exp((-1.84 * occl) - (1.06 * deep));
    float edge = sat(0.49 + ((den - occl) * 0.67));
    metal::float3 skylight = metal::mix(metal::float3(0.067, 0.094, 0.145), metal::float3(0.37, 0.469, 0.575), alt) * k.sky_dim;
    float multiple = metal::exp((-0.46 * occl) - (0.26 * deep));
    float silver = (k.glint * edge) * (1.0 - metal::smoothstep(0.19, 0.91, den));
    float under = 1.0 - metal::smoothstep(0.05, 0.53, alt);
    metal::float3 scattered = (skylight * (0.81 + (0.19 * multiple))) + (metal::float3(0.026, 0.037, 0.049) * under);
    if (k.purple) {
        metal::float3 base_2 = metal::mix(metal::float3(0.058, 0.038, 0.098), metal::float3(0.209, 0.141, 0.261), alt);
        metal::float3 shade_1 = (base_2 * (0.65 + (0.35 * multiple))) + (metal::float3(0.038, 0.012, 0.03) * under);
        float lit_2 = (((direct_1 * (0.36 + (0.6 * edge))) * k.forward) + (0.092 * edge)) + (0.36 * silver);
        return metal::mix(shade_1 + (k.rim_c * lit_2), (scattered * metal::float3(0.83, 0.75, 0.9)) + ((k.rim_c * lit_2) * 0.35), k.haze);
    }
    return scattered + (k.warm_sun * ((((0.169 * multiple) + ((direct_1 * (0.56 + (0.63 * edge))) * k.forward)) + (0.142 * edge)) + (0.48 * silver)));
}

metal::float4 volume(
    metal::float3 p_8,
    metal::float3 rd_3,
    metal::float2 span,
    float seed,
    float n_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if (span.y <= span.x) {
        return metal::float4(0.0, 0.0, 0.0, 1.0);
    }
    float sun = sat(metal::dot(rd_3, g.sun.xyz));
    metal::float3 sky_c = skyBase(rd_3, g);
    CloudK k = cloud_k(sun, g);
    float trans = 1.0;
    metal::float3 inscatter = metal::float3(0.0);
    float a_5 = span.x;
    float budget = 1.0 - (0.21 * metal::smoothstep(1800.0, 6200.0, span.y - span.x));
    int count_1 = static_cast<int>(metal::ceil(n_1 * budget));
    for (int i_7 = 1; i_7 <= count_1; i_7 += 1) {
        float t0_ = metal::min(static_cast<float>(i_7) / n_1, budget);
        float bend = sq(metal::max(0.0, t0_ - 0.38) / (budget - 0.38));
        float u_5 = metal::min(1.0, t0_ + ((1.0 - budget) * bend));
        float b_5 = metal::mix(span.x, span.y, u_5 * (0.18 + (u_5 * 0.82)));
        float t_5 = metal::mix(a_5, b_5, seed);
        metal::float3 pl_1 = p_8 + (rd_3 * t_5);
        float ds = b_5 - a_5;
        float den = cloud_density(pl_1, ds, g, noise_tex, repeat_samp);
        if (den > 0.0005) {
            metal::float3 shade = cloud_shade(pl_1, den, ds, k, g, noise_tex, repeat_samp);
            float alpha_2 = 1.0 - metal::exp((-(den) * ds) * 0.00425);
            inscatter = inscatter + ((metal::mix(shade, sky_c, metal::smoothstep(3700.0, 23800.0, t_5) * 0.91) * trans) * alpha_2);
            trans = trans * (1.0 - alpha_2);
            if (trans < 0.009) {
                break;
            }
        }
        a_5 = b_5;
    }
    return metal::float4(inscatter, trans);
}

