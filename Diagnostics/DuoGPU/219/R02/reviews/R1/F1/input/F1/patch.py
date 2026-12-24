"""Build 219 R02 / F1. One frozen 218 A1 source in, one MSL source out.

No reads or writes on import or transform. The host owns packaging and fallback.
"""
import hashlib
import re
import textwrap


_A1 = frozenset((
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
))


def _check(ok, reason):
    if not ok:
        raise ValueError("F1: " + reason)


def _cut(s, anchor):
    _check(s.count(anchor) == 1, "missing/ambiguous anchor " + repr(anchor[:76]))
    return s.split(anchor, 1)


def _once(s, anchor, replacement):
    left, right = _cut(s, anchor)
    return left + replacement + right


def _function(src, signature):
    _, rest = _cut(src, "\n" + signature + "(\n")
    body, end, _ = rest.partition("\n}")
    _check(end and body.count("{") == 1 + body.count("}"), "body of " + signature)
    return signature + "(\n" + body + end


# Keep the two original exits distinct. Explicitly tagged color is either an
# already tonemapped RGBA or albedo for the unchanged ground-radiance tail.
_ARGS = """    Surface s_22,
    metal::float3 p_72, metal::float3 n_27, float dist_16, float footprint_1,
    float light_5, float vis_3, metal::float3 c_23,
"""
_VALUES = "s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, "
# Resources used by the forward material and end of landscape. Shadow maps
# and leaf depth are consumed earlier by the original common prologue.
_RES = ("g", "noise_tex", "repeat_samp", "height_tex", "twilight_map", "sky_volume",
        "vehicleColors", "nativeVehicle", "nativeScene", "surfaceColors", "nativeRelief",
        "ridge_mask", "blocks", "_buffer_sizes")
_START = "                                if (s_22.part == 3.5) {\n"
_END = "                                } else {\n                                    float _e2577 = n_27.y;"
_RESULT = """struct F1Surface {
    metal::float4 color;
    bool complete;
};

"""


def _split(land, specialization):
    signature, _ = _cut(land, "\n) {\n")
    params = signature.splitlines()[2:]
    resources = [s.rstrip(",") for s in params if s.rstrip(",").split()[-1] in _RES]
    _check(tuple(s.split()[-1] for s in resources) == _RES, "forward resources")
    _, rest = _cut(land, _START)
    branch, _ = _cut(rest, _END)
    _check(branch.count("district_paving(") == branch.count("wall_finish(") == 1,
           "material coverage")
    moved, n = re.subn(r"return (_e\d+);", r"return F1Surface { \1, true };", branch)
    _check(n == 9 and moved.count("return") == 9, "facade early exits")
    function = (
        "inline F1Surface f1_forward(\n" + _ARGS + ",\n".join(resources) + "\n) {\n" +
        specialization +
        "    metal::float3 finish = {};\n" +
        textwrap.indent(textwrap.dedent(moved), "    ") +
        "    return F1Surface { metal::float4(c_23, 0.0), false };\n}\n"
    )
    # The fall-through albedo still reaches landscape's sole lighting tail.
    invoke = (
        "const F1Surface valueF1 = f1_forward(" + _VALUES + ", ".join(_RES) + ");\n"
        "if (valueF1.complete) { return valueF1.color; }\n"
        "c_23 = valueF1.color.xyz;\n"
    )
    common = _once(land, "metal::float4 landscape(\n", "inline metal::float4 f1_landscape(\n")
    common = _once(common, "    metal::float3 finish = {};\n", "")
    common = _once(common, branch, textwrap.indent(invoke, " " * 36))
    # Leave the original untouched for terrain, mixed pages and clipped
    # mirrors. facade_fs also serves *dry* mirrors, so check origin.w too.
    _check(common.index("district_normal(") < common.index("metal::fwidth(") <
           common.index("night_scene(") < common.index("building_eclipse(") <
           common.index("sun_visibility(") < common.index("f1_forward("), "derivative/light order")
    return function, common


def transform(src: str, mode="on") -> str:
    """off is identity, split is FS, on is the F-A main-view specialization."""
    if mode == "off":
        return src
    _check(mode in ("split", "on"), "unknown mode")
    _check("f1_forward(" not in src and "// duo219 " not in src, "already patched")
    _check(hashlib.sha256(src.encode("utf-8")).hexdigest() in _A1, "wrong A1 input")
    original = _function(src, "metal::float4 landscape")
    helpers, main = _specialize(src) if mode == "on" else ("", "")
    forward, common = _split(original, main)
    functions = _RESULT + helpers + forward
    _check("[[" not in functions and "metal::fwidth(" not in functions and
           "metal::dfd" not in functions, "new binding or derivative")
    out = _once(src, original, functions + "\n" + common + "\n\n" + original)
    entry = _function(out, "fragment facade_fsOutput facade_fs")
    _check(entry.count("f_2.part = 3.5;") == 1, "packed facade tag")
    out = _once(out, entry, _once(entry, "= landscape(", "= f1_landscape("))
    _check(out.count("= landscape(") == 4 and out.count("= f1_landscape(") == 1,
           "view isolation")
    lang = "// language: metal2.4\n"
    return _once(out, lang, lang + "// duo219 F1 " + mode + "\n")


def _lighting(src):
    """Fixed receiver variant. Preserve every FP operation of A1's live arms.

    Compact 3.5 is architectural and never 'base' or 'landing'. The same
    ground_radiance is used through land_radiance, with both factors 1.
    Keep the period's actual literals, sky/color terms, weather and samples.
    """
    original = _function(src, "metal::float3 ground_radiance")
    before, rest = _cut(original, "    if (part_1 == 0.0) {\n")
    _, rest = _cut(rest, "    } else {\n        float _e52 = g.optics.x;\n")
    bounce, rest = _cut(rest, "    }\n    metal::float4 _e136 = g.sun;\n")
    incidence, rest = _cut(rest, "    bool _e142 = architectural_surface(part_1);\n    if (_e142) {\n")
    side, end = _cut(rest, "    }\n    float _e177 = g.sun.y;\n")
    signature = _once(before, "metal::float3 ground_radiance(",
                      "inline metal::float3 f1_illumination(")
    signature = _once(signature, "    float part_1,\n    metal::float3 transfer,\n"
                      "    float jet,\n    float contact,\n", "")
    signature = _once(signature, ") {\n", ") {\n    const float jet = 1.0;\n    const float contact = 1.0;\n")
    _check("(part == 3.5)" in _function(src, "bool architectural_surface"), "receiver class")
    _check("part_2, transfer_1, 1.0, 1.0, g, height_tex);" in
           _function(src, "metal::float3 land_radiance"), "radiance factors")
    return (signature + "    {\n        float _e52 = g.optics.x;\n" + bounce +
            "    }\n    metal::float4 _e136 = g.sun;\n" + incidence +
            "    {\n" + side + "    }\n    float _e177 = g.sun.y;\n" + end + "\n")


def _specialize(src):
    # No filename or persistent period selection. In particular, clear_dusk
    # already uses literal 0.24f here while daylight also serves cloudy dusk.
    lamp = re.findall(r"float _e2294 = (0\.24f|g\.sun\.w);", _function(src, "metal::float4 landscape"))
    _check(len(lamp) == 1, "lamp gain")
    dispatch = _once(_MAIN, "@GAIN@", lamp[0])
    return _lighting(src) + _FINISH + _ROOFS + _KOVIK + "\n", (
        "    if (g.origin.w == 0.0) {\n" +
        textwrap.indent(dispatch, "    ") + "    }\n"
    )


_FINISH = r"""
// The default bond also shades the copper drum (61) during the day.
// Its grazing lamps are in night_scene, upstream of this dispatcher.
inline metal::float3 f1_bond(
    metal::float3 base, metal::float3 p, metal::float3 n, float fp,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    const float mortar = curb_line(metal::fract(p.y * 0.193) - 0.5, 0.036, fp * 0.193);
    const float grain = noise(p.xz * 0.23, tex, smp);
    return base * ((0.85 + (0.16 * grain)) - ((0.21 * mortar) * (1.0 - metal::abs(n.y))));
}

// Only exact 40 uses brick dimensions. Interpolants such as 39.999996
// enter wall_finish with the unrounded tag, exactly as in landscape.
inline metal::float3 f1_brick(
    metal::float3 base, metal::float3 p, metal::float3 n, float fp,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    const float horizontal = (metal::abs(n.x) > metal::abs(n.z)) ? p.z : p.x;
    const metal::float2 q = (metal::abs(n.y) > 0.71) ? p.xz : metal::float2(horizontal, p.y);
    const metal::float2 span = metal::float2(0.356, 0.132);
    const float y = q.y / span.y;
    const float stagger = (0.5 * metal::fract(metal::floor(y) * 0.5)) * 2.0;
    const metal::float2 cell = metal::float2((q.x / span.x) + stagger, y);
    const metal::float2 offset = metal::abs(metal::fract(cell) - metal::float2(0.5));
    const float seam = metal::min((0.5 - offset.x) * span.x, (0.5 - offset.y) * span.y);
    const float clarity = 1.0 - metal::smoothstep(0.23, 0.98, fp / span.y);
    const float joint = curb_line(seam, 0.008, fp) * clarity;
    const float vein = noise(metal::floor(cell) + metal::float2(0.23), tex, smp);
    const float wear = noise(metal::float2(horizontal * 1.31, q.y * 0.078), tex, smp);
    const float grain = noise(q * 11.0, tex, smp);
    const float variation = (1.0 + (((0.31 * (vein - 0.5)) + (0.084 * (grain - 0.5))) * clarity))
                            + (0.12 * (wear - 0.5));
    return base * (variation + (0.44 * joint));
}

inline metal::float3 f1_paving(
    float k, metal::float3 base, metal::float3 p, float fp,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    if (k == 48.0) {
        const float fine = noise(p.xz * 13.0, tex, smp);
        const float grain = metal::mix(fine, 0.5, metal::smoothstep(0.026, 0.15, fp));
        const float coarse = noise(p.xz * 0.36, tex, smp);
        return base * ((0.79 + (0.24 * coarse)) + (0.19 * grain));
    }
    if (k == 46.0) {
        const metal::float2 uv = rotate(p.xz, 0.25) * metal::float2(0.74, 1.57);
        const metal::float2 gap = metal::abs(metal::fract(uv) - metal::float2(0.5));
        const float grain = noise(p.xz * 1.46, tex, smp);
        const float seam = curb_line(metal::min(gap.x, gap.y), 0.036, fp);
        const float patchNoise = noise(metal::floor(uv) * 0.28, tex, smp);
        return base * (((0.84 + (0.28 * patchNoise)) + (0.19 * (grain - 0.5)))
                       - ((0.28 * seam) * (1.0 - metal::smoothstep(0.25, 1.0, fp))));
    }
    if (k == 67.0) {
        metal::float2 uv = rotate(p.xz, 0.06) * metal::float2(1.14, 2.6);
        uv.x = uv.x + (0.5 * metal::fmod(metal::floor(uv.y), 2.0));
        const metal::float2 gap = metal::abs(metal::fract(uv + metal::float2(0.5)) - metal::float2(0.5));
        const float grain = noise(metal::floor(uv), tex, smp);
        const float seam = curb_line(metal::min(gap.x, gap.y), 0.042, fp);
        return base * ((0.83 + (0.27 * grain)) - ((0.28 * seam) * (1.0 - metal::smoothstep(0.1, 0.65, fp))));
    }
    // 65 and 66 share a slab grid.
    const metal::float2 uv = rotate(p.xz, 0.13) * 0.24;
    const metal::float2 gap = metal::abs(metal::fract(uv) - metal::float2(0.5));
    const float seam = curb_line(metal::min(gap.x, gap.y), 0.009, fp * 0.24);
    const float patchNoise = noise(metal::floor(uv), tex, smp);
    const float grain = noise(p.xz * 1.35, tex, smp);
    return base * (((0.93 + (0.09 * patchNoise)) + (0.05 * grain))
                   - ((0.23 * seam) * (1.0 - metal::smoothstep(0.15, 1.6, fp))));
}
"""


_ROOFS = r"""
inline metal::float3 f1_roof(
    float k, metal::float3 base, metal::float3 p, metal::float3 n, float fp,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    const float proximity = 1.0 - metal::smoothstep(0.35, 1.8, fp);
    const float grain = noise(p.xz * 0.43, tex, smp);
    const metal::float2 scale = (k == 12.0) ? metal::float2(2.82, 3.21) : metal::float2(0.72, 1.35);
    const metal::float2 gap = metal::abs(metal::fract(p.xz * scale) - metal::float2(0.5));
    const float line = curb_line(metal::min(gap.x, gap.y), 0.038, fp);
    metal::float3 color = base * ((0.86 + (0.19 * grain)) - ((0.25 * proximity) * line));
    if ((k == 6.0) && (n.y > 0.85)) {
        const metal::float2 uv = (p.xz + metal::float2(p.y, 0.0)) / metal::float2(3.77, 7.55);
        const metal::float2 edges = metal::abs(metal::fract(uv) - metal::float2(0.5));
        const float joint = curb_line(metal::min(edges.x, edges.y), 0.052, fp * 0.23);
        const float repair = noise(metal::floor(uv) + metal::float2(0.13), tex, smp);
        const float a = noise(p.xz * 0.23, tex, smp);
        const float b = noise(p.xz * 0.064, tex, smp);
        const float stain = metal::smoothstep(0.54, 0.86, (a * 0.54) + (b * 0.46));
        const float patina = noise(p.xz * 0.069, tex, smp);
        color = color * (((((0.67 + (0.26 * patina)) + (0.17 * grain))
                           - (0.29 * joint)) + (0.28 * (repair - 0.5))) - (0.27 * stain));
        const float variation = noise(metal::float2(metal::floor(p.y * 0.51), 0.2), tex, smp);
        color = metal::mix(color, color.zyx * metal::float3(1.26, 1.09, 0.81), 0.53 * variation);
    }
    if (k == 19.0) {
        const metal::float2 uv = metal::abs(metal::fract(p.xz / metal::float2(2.96, 12.8)) - metal::float2(0.5));
        const float stripe = curb_line(uv.x, 0.028, fp / 3.0);
        color = color + ((metal::float3(0.63) * stripe) * metal::smoothstep(0.15, 0.21, uv.y));
    }
    if (k == 11.0) {
        color = color + metal::float3(0.021, 0.052, 0.085);
    }
    return color;
}
"""

_KOVIK = r"""
// Opaque tiled ridges and plaster. 59 is glass and stays with the original
// traced path. These faces return a lit value before the generic AO suffix.
inline metal::float3 f1_kovik(
    float k, metal::float3 base, metal::float3 p, metal::float3 n,
    float dist, float fp, float sun, constant Globals& g,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    const metal::float2 tangent = metal::normalize(metal::float2(n.z, -(n.x)) + metal::float2(0.00001));
    const float u = metal::dot(p.xz, tangent);
    if (k == 60.0) {
        const float rib = metal::abs(metal::fract(u * 2.9) - 0.5);
        const float seam = metal::abs(metal::fract(p.y * 4.6) - 0.5);
        const float detail = 1.0 - metal::smoothstep(0.07, 0.38, fp);
        const float grain = noise(metal::floor(metal::float2(u * 2.9, p.y * 4.6)), tex, smp);
        const float tile = metal::mix(1.0, ((0.88 + (0.23 * grain))
            - (0.16 * (1.0 - metal::smoothstep(0.02, 0.13, seam))))
            + (0.1 * metal::smoothstep(0.3, 0.5, rib)), detail);
        return f1_illumination(base * tile, p, n, dist, sun, g, height_tex);
    }
    const metal::float4 pane = kovik_pane(k);
    const metal::float2 pitch = pane.xy;
    const metal::float2 opening = pane.zw;
    const metal::float2 uv = metal::float2(u, p.y - 22.25) / pitch;
    const metal::float2 f = metal::abs(metal::fract(uv) - metal::float2(0.5));
    const metal::float2 aa = metal::clamp(metal::float2(0.47 * fp) / pitch, metal::float2(0.002), metal::float2(0.39));
    const metal::float2 cover = metal::float2(1.0) - metal::smoothstep(opening - aa, opening + aa, f);
    const metal::float2 surround = metal::float2(1.0) - metal::smoothstep(
        (opening + metal::float2(0.038)) - aa, (opening + metal::float2(0.038)) + aa, f);
    const float mean = (4.0 * opening.x) * opening.y;
    const float blur = metal::smoothstep(0.49, 2.44, fp);
    const float mask = metal::mix(cover.x * cover.y, mean, blur);
    const float casing = metal::mix(surround.x * surround.y, mean + 0.074, blur);
    const metal::float3 frames = (k >= 57.0) ? metal::float3(0.075, 0.084, 0.085) : metal::float3(0.64, 0.605, 0.518);
    const metal::float2 bars = metal::float2(1.0) - metal::smoothstep(
        metal::float2(0.009) - aa, metal::float2(0.017) + aa, f);
    const float wood = metal::max(bars.x, bars.y) * (1.0 - metal::smoothstep(0.07, 0.48, fp));
    const float lintel = 1.0 - metal::smoothstep(0.01, 0.043 + metal::min(0.2, fp * 0.25),
        metal::abs(metal::fract(uv.y) - 0.168));
    const float patina = noise(metal::float2(u, p.y) * 0.28, tex, smp);
    const metal::float3 plaster = (base * (0.92 + (0.16 * patina))) * (1.0 - ((0.24 * lintel) * (1.0 - blur)));
    const metal::float3 lit = f1_illumination(metal::mix(plaster, frames, casing), p, n, dist, sun, g, height_tex);
    const float rooms = noise(metal::floor(uv) + metal::floor(p.xz * 0.021), tex, smp);
    const float cell = metal::mix(rooms, 0.5, blur);
    const float incidence = sat(metal::dot(n, g.sun.xyz));
    const float facing = no_direct_sun(g) ? 0.0 : (incidence * sun);
    const metal::float3 aperture = (metal::float3(0.02, 0.044, 0.066) * (0.56 + cell)) * (1.0 + (facing * 0.35));
    const metal::float3 sash = frames * (0.135 + (0.68 * facing));
    return metal::mix(lit, metal::mix(aperture, sash, wood), mask);
}
"""

_MAIN = r"""    const float raw = s_22.paint.w;
    const float k = metal::rint(raw);
    metal::float3 color = c_23;
    bool opaque = true;
    bool needsLighting = true;
    if ((k == 0.0) || (k == 61.0)) {
        color = f1_bond(c_23, p_72, n_27, footprint_1, noise_tex, repeat_samp);
    } else if (raw == 40.0) {
        color = f1_brick(c_23, p_72, n_27, footprint_1, noise_tex, repeat_samp);
    } else if ((k == 48.0) || (k == 46.0) || ((k >= 65.0) && (k <= 67.0))) {
        color = f1_paving(k, c_23, p_72, footprint_1, noise_tex, repeat_samp);
        // Geometry contact uses the raw tag, not the rounded paving tag.
        if ((raw == 46.0) || (raw == 48.0)) {
            const metal::float3 contact = street_contact(p_72, dist_16, blocks, _buffer_sizes);
            color = color * contact.x;
        }
    } else if (((raw >= 38.0) && (raw <= 45.0)) || (k == 64.0)) {
        color = wall_finish((k == 64.0) ? 39.0 : raw, c_23, p_72, n_27, footprint_1, noise_tex, repeat_samp);
    } else if ((k == 6.0) || (k == 12.0) || (k == 11.0) || (k == 7.0) || (k == 19.0)) {
        color = f1_roof(k, c_23, p_72, n_27, footprint_1, noise_tex, repeat_samp);
    } else if (((k >= 54.0) && (k <= 58.0)) || (k == 60.0)) {
        color = f1_kovik(k, c_23, p_72, n_27, dist_16, footprint_1, light_5 * vis_3,
                           g, noise_tex, repeat_samp, height_tex);
        needsLighting = false;
    } else if ((raw == 47.0) || (raw == 53.0)) {
        color = c_23 * metal::mix(4.2, 0.79, metal::smoothstep(0.24, 0.79, @GAIN@));
        needsLighting = false;
    } else {
        opaque = false;
    }
    if (opaque) {
        if (needsLighting) {
            const metal::float3 lit = f1_illumination(color, p_72, n_27, dist_16, light_5 * vis_3, g, height_tex);
            color = lit * (1.0 - (0.18 * s_22.occlusion.y));
        }
        return F1Surface { tonemap(fog(color, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume)), true };
    }
"""
