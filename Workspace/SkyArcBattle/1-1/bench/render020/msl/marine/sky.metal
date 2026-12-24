// render020 · 手写 MSL 乙第二轮 · marine/sky：云体积积分 volume() 及其散射。
// 由 patch.py sky() 替换冻结候选 D.metal 的 density_color + volume 两段（原段 sha256 见 SKY_SHA）。
// volume 签名不变，cloud_fs、sky_fs（倒影模式）、aerial_clouds 三处调用不变；density_color 原仅
// volume 一处调用。cloud_density、mass、wind_coord 原文保留，field() 与 sun_visibility() 照旧使用。
//
// 保持不变：步数、预算、非均匀步进格点、抖动、采样位置、0.0005 密度门限、0.009 提前退出、
// 每个 noise3_ 采样（坐标式、先后次序、触发条件与次数）、skyBase 位于循环前，以及全部着色算式
// 的运算与操作数次序。period_has / at_night 仍按原样调用（D 的两常量不动）。
// 只改实现：
//   1. 去掉 Naga 循环里的 loop_init 与 LOOP_IS_BOUNDED volatile 栈读写，改为有界 for。
//   2. 逐线程跨步存活的只有 forward、glint、rim_t 三个由 sun 推出的标量；原式每个着色样本
//      重算 3 次 pow。sun 偏移 (sun*107 / sun*415)、rim 颜色等廉价量按样本就地重算，不跨步携带。
//   3. 统一量（夜间/紫霞/余晖/远云开关、底限、湿度、风漂常量、haze、天光衰减、暖日色）每条射线
//      算一次；原式每样本最多 3 次 wind_coord 内的 afterglow/marine_drift、sunColor 分支链。
//   4. 每样本 bell = sq((y-2660)/958) 由密度算出后交给着色复用；ds = b - a 只算一次。
//   5. 循环内去掉每样本的 afterglow && climate == 0 提前返回：volume 入口已按同一条件返回，
//      循环内该条件恒假，结果逐位相同。

struct Sky020Ray {
    float forward;
    float glint;
    float rim_t;
    metal::float3 warm;
    metal::float3 mdk;
    float w;
    float floor_k;
    float wet;
    float swirl_y;
    float haze;
    float sky_dim;
    bool night;
    bool purple;
    bool glow;
    bool full_far;
};

Sky020Ray sky020_ray(
    float sun,
    constant Globals& g
) {
    Sky020Ray k;
    k.night = at_night(g);
    k.purple = sunset(g);
    k.glow = afterglow(g);
    k.full_far = g.origin.w < 0.5;
    k.w = g.eye.w;
    const metal::float2 md = marine_drift(g);
    k.mdk = metal::float3(md.x, 0.0, md.y) * 1.54;
    k.floor_k = k.night ? 0.536 : 0.576;
    k.wet = 0.052 * g.climate.x;
    k.swirl_y = k.glow ? 0.0 : (-(g.eye.w) * 0.009);
    k.haze = sat(0.5 * g.climate.x);
    k.sky_dim = 1.0 - (0.19 * k.haze);
    k.forward = (0.56 + (metal::pow(sun, 7.0) * 0.93)) + (metal::pow(sun, 32.0) * 1.76);
    k.glint = metal::pow(sun, 28.0);
    k.rim_t = sq(sq(sun));
    k.warm = sunColor(g) * metal::mix(metal::float3(1.26, 0.71, 0.4), metal::float3(1.0), g.sun.w);
    return k;
}

metal::float3 sky020_wind(
    metal::float3 p_8,
    thread const Sky020Ray& k
) {
    if (k.glow) {
        return (p_8 * metal::float3(0.00037, 0.00064, 0.00037)) + metal::float3(0.0, 42.0, 3.81);
    }
    const float shear = (p_8.y - 2560.0) * 0.00034;
    const metal::float3 drift = (metal::float3(9.6 + (shear * 5.0), 0.25, -3.2) * k.w) - k.mdk;
    return ((p_8 + drift) * metal::float3(0.00037, 0.00064, 0.00037)) + metal::float3(0.0, 42.0, 3.81);
}

float sky020_density(
    metal::float3 pos,
    float ds,
    thread const Sky020Ray& k,
    thread float& bell,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float curl = 0.5;
    float grit = 0.5;
    bell = sq((pos.y - 2660.0) / 958.0);
    const metal::float3 q = sky020_wind(pos, k);
    const float h_1 = (pos.y - LOW) / 2100.0;
    const float m_1 = mass(q, noise_tex, repeat_samp);
    const float bulk = ((m_1 - k.floor_k) - (0.285 * bell)) + k.wet;
    if (bulk < -0.174) {
        return 0.0;
    }
    const float swirl = noise3_((q * 10.1) + metal::float3(0.0, k.swirl_y, 0.0), noise_tex, repeat_samp);
    if (ds < 360.0) {
        const float c0 = noise3_((q * 23.0) + metal::float3(swirl), noise_tex, repeat_samp);
        curl = metal::mix(c0, 0.5, metal::smoothstep(96.0, 360.0, ds));
    }
    if (ds < 172.0) {
        const float g0 = noise3_((q * 53.0) - metal::float3(curl), noise_tex, repeat_samp);
        grit = metal::mix(g0, 0.5, metal::smoothstep(48.0, 172.0, ds));
    }
    const float details = ((0.085 * swirl) + (0.051 * curl)) + (0.027 * grit);
    const float padding = metal::smoothstep(0.27, 0.68, h_1) * (1.0 - metal::smoothstep(0.74, 0.98, h_1));
    const float d_7 = ((bulk + details) - (((1.0 - padding) * 0.031) * (1.0 - swirl))) + ((0.021 * padding) * (curl - 0.5));
    return (sat(d_7 * 7.8) * metal::smoothstep(0.0, 0.21, h_1)) * (1.0 - metal::smoothstep(0.69, 1.0, h_1));
}

metal::float3 sky020_shade(
    metal::float3 pl,
    float den,
    float ds_1,
    float bell,
    thread const Sky020Ray& k,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    const float alt = sat((pl.y - 1770.0) * 0.00056);
    if (k.night) {
        const float halo = city_halo(pl.xz);
        const float lower = (1.0 - metal::smoothstep(0.14, 0.78, alt)) * (0.54 + (0.46 * den));
        return (NIGHT_CLOUD * (0.75 + (0.54 * alt))) + ((CITY_UPLIGHT * halo) * lower);
    }
    const metal::float3 qn = sky020_wind(pl + (g.sun.xyz * 107.0), k);
    const metal::float3 qf = sky020_wind(pl + (g.sun.xyz * 415.0), k);
    const float n0 = noise3_(qn, noise_tex, repeat_samp);
    const float n1 = noise3_(qn * 2.16, noise_tex, repeat_samp);
    float nearMass = ((0.59 * n0) + (0.26 * n1)) + 0.0625;
    if (ds_1 < 205.0) {
        const float n2 = noise3_(qn * 4.48, noise_tex, repeat_samp);
        nearMass = nearMass + ((0.125 * (n2 - 0.5)) * (1.0 - metal::smoothstep(85.0, 205.0, ds_1)));
    }
    const float occl = sat((((nearMass - 0.483) + (0.102 * k.haze)) - (0.285 * bell)) * 7.4);
    const float f0 = noise3_(qf, noise_tex, repeat_samp);
    float far = (0.59 * f0) + 0.1925;
    if (k.full_far && (ds_1 < 520.0)) {
        const float f1 = noise3_(qf * 2.16, noise_tex, repeat_samp);
        const float f2 = noise3_(qf * 4.48, noise_tex, repeat_samp);
        far = far + ((1.0 - metal::smoothstep(180.0, 520.0, ds_1)) * (((0.26 * f1) + (0.125 * f2)) - 0.1925));
    }
    const float deep = sat(((far - 0.466) + (0.102 * k.haze)) * 5.0);
    const float direct_2 = metal::exp((-1.84 * occl) - (1.06 * deep));
    const float edge = sat(0.49 + ((den - occl) * 0.67));
    const metal::float3 skylight = metal::mix(metal::float3(0.067, 0.094, 0.145), metal::float3(0.37, 0.469, 0.575), alt) * k.sky_dim;
    const float multiple = metal::exp((-0.46 * occl) - (0.26 * deep));
    const float silver = (k.glint * edge) * (1.0 - metal::smoothstep(0.19, 0.91, den));
    const float under = 1.0 - metal::smoothstep(0.05, 0.53, alt);
    const metal::float3 scattered = (skylight * (0.81 + (0.19 * multiple))) + (metal::float3(0.026, 0.037, 0.049) * under);
    if (k.purple) {
        const metal::float3 base_2 = metal::mix(metal::float3(0.058, 0.038, 0.098), metal::float3(0.209, 0.141, 0.261), alt);
        const metal::float3 shade_2 = (base_2 * (0.65 + (0.35 * multiple))) + (metal::float3(0.038, 0.012, 0.03) * under);
        const metal::float3 rim = metal::mix(metal::float3(0.66, 0.221, 0.243), metal::float3(1.19, 0.515, 0.223), k.rim_t);
        const float reach_tw = tw_sun_reach(pl, g);
        const float reach_2 = k.glow ? reach_tw : 1.0;
        const float lit_3 = ((((direct_2 * (0.36 + (0.6 * edge))) * k.forward) + (0.092 * edge)) + (0.36 * silver)) * reach_2;
        return metal::mix(shade_2 + (rim * lit_3), (scattered * metal::float3(0.83, 0.75, 0.9)) + ((rim * lit_3) * 0.35), k.haze);
    }
    return scattered + (k.warm * ((((0.169 * multiple) + ((direct_2 * (0.56 + (0.63 * edge))) * k.forward)) + (0.142 * edge)) + (0.48 * silver)));
}

metal::float4 volume(
    metal::float3 p_9,
    metal::float3 rd_9,
    metal::float2 span,
    float seed,
    float n_1,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    if ((span.y <= span.x) || (afterglow(g) && (g.climate.x == 0.0))) {
        return metal::float4(0.0, 0.0, 0.0, 1.0);
    }
    const float sun = sat(metal::dot(rd_9, g.sun.xyz));
    const metal::float3 sky_c = skyBase(rd_9, g, noise_tex, repeat_samp, twilight_map);
    const Sky020Ray k = sky020_ray(sun, g);
    float trans = 1.0;
    metal::float3 inscatter = metal::float3(0.0);
    float a_5 = span.x;
    const float budget = 1.0 - (0.21 * metal::smoothstep(1800.0, 6200.0, span.y - span.x));
    const int count_1 = static_cast<int>(metal::ceil(n_1 * budget));
    for (int i_7 = 1; i_7 <= count_1; i_7 += 1) {
        const float t0_ = metal::min(static_cast<float>(i_7) / n_1, budget);
        const float bend = sq(metal::max(0.0, t0_ - 0.38) / (budget - 0.38));
        const float u_5 = metal::min(1.0, t0_ + ((1.0 - budget) * bend));
        const float b_5 = metal::mix(span.x, span.y, u_5 * (0.18 + (u_5 * 0.82)));
        const float t_7 = metal::mix(a_5, b_5, seed);
        const metal::float3 pl_1 = p_9 + (rd_9 * t_7);
        const float ds = b_5 - a_5;
        float bell = 0.0;
        const float den = sky020_density(pl_1, ds, k, bell, noise_tex, repeat_samp);
        if (den > 0.0005) {
            const metal::float3 shade = sky020_shade(pl_1, den, ds, bell, k, g, noise_tex, repeat_samp);
            const float alpha_3 = 1.0 - metal::exp((-(den) * ds) * 0.00425);
            inscatter = inscatter + ((metal::mix(shade, sky_c, metal::smoothstep(3700.0, 23800.0, t_7) * 0.91) * trans) * alpha_3);
            trans = trans * (1.0 - alpha_3);
            if (trans < 0.009) {
                break;
            }
        }
        a_5 = b_5;
    }
    return metal::float4(inscatter, trans);
}
