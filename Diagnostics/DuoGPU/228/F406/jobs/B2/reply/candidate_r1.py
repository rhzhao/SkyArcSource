"""B2, coarse-to-fine facade dispatch. Default off: only transform() applies it.

transform(src, lib) is pure. src must be the frozen 227 F text. Only daylight
and clear_dusk change; any other library name is returned untouched. A frozen F
target passed under any other name is refused, so a misspelt name cannot pass as B2.
"""
import hashlib

_PIN = {
    'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}
_SUN = {'daylight': 'g.sun.w', 'clear_dusk': '0.24f'}
_OPEN = 'inline F1Surface f1_forward(\n'
_BODY = '    metal::float3 finish = {};\n'
_CLOSE = '    return F1Surface { metal::float4(c_23, 0.0), false };\n}\n'
_EXIT = '                                    if (valueF1.complete) { return valueF1.color; }\n'
_NEW_EXIT = '''                                    if (valueF1.complete) {
                                        metal::float3 b2_air = fog(valueF1.color.xyz, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                        return tonemap(b2_air);
                                    }
'''

# color is now linear radiance before air and tone mapping. complete is true
# on every path. One facade_glass, one land_radiance and one fog call site.
_NEW = '''    // B2 coarse class. paint.w is interpolated, so raw and rounded tests differ.
    const float raw = s_22.paint.w;
    const float material_1 = metal::rint(raw);
    const float sun_b2 = light_5 * vis_3;
    metal::float3 finish = metal::float3(0.0);
    const bool emissive = ((((raw == 51.0) || (raw == 52.0)) || (raw == 47.0)) || (raw == 53.0)) || (raw == 49.0);
    const bool curtain = material_1 == 59.0;
    const bool glazed = ((curtain || (material_1 == 32.0)) || (material_1 == 37.0)) || (material_1 == 63.0);
    if (emissive) {
        if (raw == 51.0) {
            float d_17 = metal::length(p_72.xz - metal::float2(2462.0, -3302.0));
            float _e2222 = g.eye.w;
            float _e2229 = noise(p_72.xz * 0.77, noise_tex, repeat_samp);
            float ripple_2 = metal::sin(((d_17 * 3.1) - (_e2222 * 3.8)) + (_e2229 * 5.0));
            finish = (c_23 * (0.86 + (0.18 * ripple_2))) + (metal::float3(0.11) * metal::pow(metal::max(0.0, ripple_2), 9.0));
        } else if (raw == 52.0) {
            float _e2260 = g.eye.w;
            float _e2267 = noise3_((p_72 * 0.93) - metal::float3(0.0, 4.1 * _e2260, 0.0), noise_tex, repeat_samp);
            finish = c_23 * (0.55 + (1.1 * _e2267));
        } else if (raw == 49.0) {
            metal::float4 _e2308 = g.eye;
            metal::float3 ray_12 = metal::reflect(metal::normalize(s_22.p - _e2308.xyz), n_27);
            metal::float3 _e2314 = sky_from(p_72, ray_12, g, noise_tex, repeat_samp, twilight_map);
            metal::float3 soft = (_e2314 * 0.092) + metal::float3(0.008, 0.012, 0.018);
            float _e2325 = sat(n_27.y);
            finish = soft + (c_23 * (0.34 + (0.12 * _e2325)));
        } else {
            float _e2294 = @SUN@;
            finish = c_23 * metal::mix(4.2, 0.79, metal::smoothstep(0.24, 0.79, _e2294));
        }
        return F1Surface { metal::float4(finish, 0.0), true };
    }
    if (glazed) {
        // The curtain wall shares the ray query with plain panes, then adds its grid.
        finish = facade_glass(p_72, n_27, c_23, sun_b2, footprint_1, curtain || (material_1 == 37.0), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        if (curtain) {
            metal::float2 tangent_1 = metal::normalize(metal::float2(n_27.z, -(n_27.x)) + metal::float2(0.00001));
            float u_9 = metal::dot(p_72.xz, tangent_1);
            metal::float2 uv_21 = metal::float2(u_9 / 1.62, (p_72.y - 42.69) / 4.06);
            metal::float2 cell_4 = metal::abs(metal::fract(uv_21) - metal::float2(0.5));
            float _e89 = curb_line(0.5 - cell_4.x, 0.029, footprint_1 * 0.58);
            float apron_1 = metal::smoothstep(0.36 - metal::min(0.15, footprint_1 * 0.21), 0.41 + metal::min(0.15, footprint_1 * 0.21), cell_4.y);
            float _e109 = noise(metal::floor(uv_21) * 0.47, noise_tex, repeat_samp);
            metal::float3 glass_3 = finish * (0.93 + (0.15 * _e109));
            float band_3 = metal::mix(metal::max(_e89, apron_1), 0.25, metal::smoothstep(0.32, 2.1, footprint_1));
            finish = metal::mix(glass_3, (glass_3 * 0.46) + (c_23 * 0.12), band_3);
        }
        return F1Surface { metal::float4(finish, 0.0), true };
    }
    // Opaque: fine class prepares albedo, all fragments meet at one light call.
    const bool fitting = ((raw == 33.0) || (raw == 34.0)) || (raw == 35.0);
    const bool wall = ((raw >= 38.0) && (raw <= 45.0)) || (material_1 == 64.0);
    const bool kovik = (material_1 >= 54.0) && (material_1 <= 60.0);
    const bool windows = kovik && (material_1 != 60.0);
    metal::float3 albedo = c_23;
    metal::float2 uv_22 = metal::float2(0.0);
    metal::float3 frames = metal::float3(0.0);
    float mask_3 = 0.0;
    float wood_1 = 0.0;
    float blur_1 = 0.0;
    if (wall) {
        albedo = wall_finish((material_1 == 64.0) ? 39.0 : raw, c_23, p_72, n_27, footprint_1, noise_tex, repeat_samp);
    } else if (kovik) {
        metal::float2 tangent_1 = metal::normalize(metal::float2(n_27.z, -(n_27.x)) + metal::float2(0.00001));
        float u_9 = metal::dot(p_72.xz, tangent_1);
        if (windows) {
            metal::float4 _e127 = kovik_pane(material_1);
            metal::float2 pitch_3 = _e127.xy;
            metal::float2 halfPane_1 = _e127.zw;
            uv_22 = metal::float2(u_9, p_72.y - 22.25) / pitch_3;
            metal::float2 f_8 = metal::abs(metal::fract(uv_22) - metal::float2(0.5));
            metal::float2 aa_3 = metal::clamp(metal::float2(0.47 * footprint_1) / pitch_3, metal::float2(0.002), metal::float2(0.39));
            metal::float2 cover_2 = metal::float2(1.0) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);
            metal::float2 surround = metal::float2(1.0) - metal::smoothstep((halfPane_1 + metal::float2(0.038)) - aa_3, (halfPane_1 + metal::float2(0.038)) + aa_3, f_8);
            float avg = (4.0 * halfPane_1.x) * halfPane_1.y;
            blur_1 = metal::smoothstep(0.49, 2.44, footprint_1);
            mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
            float casing = metal::mix(surround.x * surround.y, avg + 0.074, blur_1);
            frames = (material_1 >= 57.0) ? metal::float3(0.075, 0.084, 0.085) : metal::float3(0.64, 0.605, 0.518);
            metal::float2 bars = metal::float2(1.0) - metal::smoothstep(metal::float2(0.009) - aa_3, metal::float2(0.017) + aa_3, f_8);
            wood_1 = metal::max(bars.x, bars.y) * (1.0 - metal::smoothstep(0.07, 0.48, footprint_1));
            float lintel = 1.0 - metal::smoothstep(0.01, 0.043 + metal::min(0.2, footprint_1 * 0.25), metal::abs(metal::fract(uv_22.y) - 0.168));
            float _e234 = noise(metal::float2(u_9, p_72.y) * 0.28, noise_tex, repeat_samp);
            metal::float3 finish_2 = (c_23 * (0.92 + (0.16 * _e234))) * (1.0 - ((0.24 * lintel) * (1.0 - blur_1)));
            albedo = metal::mix(finish_2, frames, casing);
        } else {
            float rib_1 = metal::abs(metal::fract(u_9 * 2.9) - 0.5);
            float seam_2 = metal::abs(metal::fract(p_72.y * 4.6) - 0.5);
            float detail_1 = 1.0 - metal::smoothstep(0.07, 0.38, footprint_1);
            float _e45 = noise(metal::floor(metal::float2(u_9 * 2.9, p_72.y * 4.6)), noise_tex, repeat_samp);
            float tile_3 = metal::mix(1.0, ((0.88 + (0.23 * _e45)) - (0.16 * (1.0 - metal::smoothstep(0.02, 0.13, seam_2)))) + (0.1 * metal::smoothstep(0.3, 0.5, rib_1)), detail_1);
            albedo = c_23 * tile_3;
        }
    } else if (!(fitting)) {
        albedo = district_paving(s_22.paint, p_72, footprint_1, n_27, sun_b2, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        if ((((raw >= 24.0) && (raw <= 28.0)) || (raw == 46.0)) || (raw == 48.0)) {
            metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
            albedo = albedo * _e2549.x;
        }
        // Windowed fronts and canal water return radiance, not albedo.
        if ((((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(n_27.y) < 0.58)) || (raw == 31.0)) {
            return F1Surface { metal::float4(albedo, 0.0), true };
        }
    }
    finish = land_radiance(albedo, p_72, n_27, dist_16, sun_b2, s_22.part, c_23, g, height_tex);
    if (windows) {
        float _e257 = noise(metal::floor(uv_22) + metal::floor(p_72.xz * 0.021), noise_tex, repeat_samp);
        float cell_5 = metal::mix(_e257, 0.5, blur_1);
        metal::float4 _e262 = g.sun;
        float _e265 = sat(metal::dot(n_27, _e262.xyz));
        bool _e268 = no_direct_sun(g);
        float facing = _e268 ? 0.0 : (_e265 * sun_b2);
        metal::float3 aperture = (metal::float3(0.02, 0.044, 0.066) * (0.56 + cell_5)) * (1.0 + (facing * 0.35));
        metal::float3 sash = frames * (0.135 + (0.68 * facing));
        finish = metal::mix(finish, metal::mix(aperture, sash, wood_1), mask_3);
    } else if (fitting) {
        if (raw == 33.0) {
            metal::float4 _e2427 = g.eye;
            metal::float3 view_1 = metal::normalize(s_22.p - _e2427.xyz);
            metal::float3 ray_13 = metal::reflect(view_1, n_27);
            float _e2436 = sat(metal::abs(metal::dot(view_1, n_27)));
            metal::float4 _e2439 = g.sun;
            float _e2442 = sat(metal::dot(ray_13, _e2439.xyz));
            float _e2451 = sat(metal::dot(n_27, _e2439.xyz));
            float glint_1 = metal::pow(_e2442, 68.0) * _e2451;
            float rim_6 = 0.046 + (0.34 * metal::pow(1.0 - _e2436, 4.0));
            float _e2480 = sat(ray_13.y + 0.28);
            float _e2486 = @SUN@;
            finish = finish + ((metal::mix(metal::float3(0.076, 0.066, 0.054), metal::float3(0.38, 0.46, 0.52), _e2480) * rim_6) * _e2486);
            metal::float3 _e2490 = sunColor(g);
            finish = finish + ((((_e2490 * glint_1) * light_5) * vis_3) * 0.44);
        } else if (raw == 35.0) {
            float _e2511 = noise((p_72.xz * 2.4) + metal::float2(p_72.y * 1.8), noise_tex, repeat_samp);
            finish = finish * (0.71 + (0.48 * _e2511));
        } else {
            finish = finish * 0.78;
        }
    } else if (!(kovik)) {
        finish = finish * (1.0 - (0.18 * s_22.occlusion.y));
    }
    return F1Surface { metal::float4(finish, 0.0), true };
}
'''


def _need(ok, why):
    if not ok:
        raise ValueError('B2: ' + why)


def transform(src: str, lib: str) -> str:
    _need(isinstance(src, str) and isinstance(lib, str), 'src and lib must be text')
    digest = hashlib.sha256(src.encode()).hexdigest()
    if lib not in _PIN:
        _need(digest not in _PIN.values(), 'frozen F target under wrong name ' + repr(lib))
        return src
    _need(digest == _PIN[lib], 'input is not frozen F ' + lib)
    # Structural anchors restate the assumptions, should the pin ever be renewed.
    _need(src.count(_OPEN) == src.count(_EXIT) == src.count(_CLOSE) == 1, 'anchor')
    _need(src.count('f1_forward(') == 2, 'other callers')
    head, rest = src.split(_OPEN)
    old, tail = rest.split(_CLOSE)
    _need(old.count(_BODY) == 1, 'body')
    args = old.split(_BODY)[0]
    _need(old.count('= ' + _SUN[lib] + ';') == 2, 'sun gain')
    _need(tail.count(_EXIT) == 1, 'exit order')
    return head + _OPEN + args + _NEW.replace('@SUN@', _SUN[lib]) + tail.replace(_EXIT, _NEW_EXIT)
