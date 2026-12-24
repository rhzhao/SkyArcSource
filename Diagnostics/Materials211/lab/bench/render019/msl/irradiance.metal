    // Four probes in world space. Sun color is invariant across those probes.
    // The first sample wins exact ties. Keep the original subtraction order.
    if (at_night(g) || g.optics.x < 0.5f || g.origin.w > 0.5f)
        return metal::float3(0.f);
    const bool mobile = g.optics.y > 0.5f;
    const float reach = mobile ? 3080.f : 4850.f;
    const float dist = metal::length((p_12 - g.origin.xyz) - g.eye.xyz);
    if (dist >= reach) return metal::float3(0.f);
    const metal::float3 sun = sunColor(g);
    metal::float2 dir(0.93412f, 0.35696f);
    metal::float3 sum(0.f);
    #pragma clang loop unroll(full)
    for (int k = 0; k < 4; ++k) {
        const float first = bed(p_12.xz + dir * 44.f, height_tex);
        const float second = bed(p_12.xz + dir * 137.f, height_tex);
        float slope = ((first - p_12.y) - 1.2f) / 44.f;
        float hit = first;
        float t = 44.f;
        const float mid = ((second - p_12.y) - 1.2f) / 137.f;
        if (mid > slope) { slope = mid; hit = second; t = 137.f; }
        if (!mobile) {
            const float third = bed(p_12.xz + dir * 384.f, height_tex);
            const float farSlope = ((third - p_12.y) - 1.2f) / 384.f;
            if (farSlope > slope) { slope = farSlope; hit = third; t = 384.f; }
        }
        const float rise = metal::dot(n_2.xz,dir) + n_2.y*slope;
        const float w = sat(rise * metal::rsqrt(1.f + slope*slope));
        const float lit = sat(g.sun.y - 0.86f * metal::dot(g.sun.xz,dir));
        const metal::float3 albedo = slope_albedo(p_12.xz+dir*t,hit,noise_tex,repeat_samp);
        const metal::float3 flux = albedo * (metal::float3(0.09f) + (lit*sun)*0.66f);
        sum += (w*w) * (flux - metal::float3(0.144f,0.194f,0.232f));
        dir = metal::float2(-dir.y,dir.x);
    }
    return (sum*0.25f)*(1.f-metal::smoothstep(reach*0.58f,reach,dist));
