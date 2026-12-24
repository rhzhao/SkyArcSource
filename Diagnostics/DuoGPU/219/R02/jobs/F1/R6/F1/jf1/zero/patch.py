"""Build 219 R02 / F1 R6 JF1-R4-03 zero. One frozen 218 A1 source in, one MSL source out.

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
_END = "                                } else {\n"


def _arm(land):
    """Cut at the matching outer else. Never infer the end from a temporary."""
    _, rest = _cut(land, _START)
    depth = 1
    for i, line in enumerate(rest.splitlines(keepends=True)):
        if depth == 1 and line == _END:
            return "".join(rest.splitlines(keepends=True)[:i])
        depth += line.count("{") - line.count("}")
        _check(depth >= 1, "facade block ended without its else")
    raise ValueError("F1: unclosed 3.5 dispatch")


_RESULT = """struct F1Surface {
    metal::float4 color;
    bool complete;
};

"""


def _split(land):
    signature, _ = _cut(land, "\n) {\n")
    params = signature.splitlines()[2:]
    resources = [s.rstrip(",") for s in params if s.rstrip(",").split()[-1] in _RES]
    _check(tuple(s.split()[-1] for s in resources) == _RES, "forward resources")
    branch = _arm(land)
    _check(branch.count("district_paving(") == branch.count("wall_finish(") == 1,
           "material coverage")
    moved, n = re.subn(r"return (_e\d+);", r"return F1Surface { \1, true };", branch)
    _check(n == 9 and moved.count("return") == 9, "facade early exits")
    function = (
        "inline F1Surface f1_forward(\n" + _ARGS + ",\n".join(resources) + "\n) {\n" +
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
    # mirrors. Dry mirrors use the same entry with their own uniforms.
    _check(common.index("district_normal(") < common.index("metal::fwidth(") <
           common.index("night_scene(") < common.index("building_eclipse(") <
           common.index("sun_visibility(") < common.index("f1_forward("), "derivative/light order")
    return function, common


_NIGHT = frozenset((
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
))


# The ray and any-hit/closest retry run first in both modes. A hit distance
# from this very invocation is necessary. Never guess it from an old frame.
# +0 must be present as both flight input and product. Restrict the crown
# factor to [1/8, 1], the receiver to [0,2240], and the actual distance to
# [float(0.58),960]. Both smoothsteps then have strictly negative arguments
# after normalization and return zero. The factor is positive. Only its
# product is used; multiplying that +0 by 1 gives the identical +0.
_ZERO = """    if ((as_type<uint>(f1_vis) == 0u) && (as_type<uint>(f1_plane) == 0u) &&
        (as_type<uint>(f1_crown) >= 0x3e000000u) && (as_type<uint>(f1_crown) <= 0x3f800000u) &&
        (as_type<uint>(dist_5) <= 0x450c0000u) &&
        (as_type<uint>(_e60.d) >= 0x3f147ae1u) && (as_type<uint>(_e60.d) <= 0x44700000u) &&
        (g.origin.w == 0.0) && (g.optics.x == 1.0)) {
        return 1.0;
    }
"""
_FADE = ("    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d)))"
         " * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));")
_TOWN = "town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes)"


def _adapt(src, forward, common, mode):
    base = _function(src, "float town_sun")
    copied = _once(base, "float town_sun(\n", "float f1_town_sun(\n"
                   "    float f1_vis, float f1_plane, float f1_crown,\n")
    _check(copied.index("CityHit _e60 = city_query(") < copied.index(_FADE), "city query order")
    _check(all(len(re.findall(r"\b"+x+r"\b", common)) == 2 for x in ("_e176","_e177")) and
           common.count("float _e176 = " + _TOWN + ";\n"
                        "                float _e177 = vis_3;\n"
                        "                vis_3 = _e177 * _e176;") == 1, "sole factor consumer")
    if mode == "on":
        copied = _once(copied, _FADE, _ZERO + _FADE)
    common = _once(common, _TOWN, "f1_town_sun(vis_3, _e128, _e131, " + _TOWN[len("town_sun("):])
    return copied + "\n\n", common



def transform(src: str, mode="on") -> str:
    """Pure isolated R6 experiment. Both night inputs always resolve to A."""
    if mode == "off":
        return src
    _check(mode in ("split", "on"), "unknown mode")
    _check("f1_forward(" not in src and "// duo219 " not in src, "already patched")
    _check(hashlib.sha256(src.encode("utf-8")).hexdigest() in _A1, "wrong A1 input")
    if hashlib.sha256(src.encode("utf-8")).hexdigest() in _NIGHT:
        return src
    original = _function(src, "metal::float4 landscape")
    forward, common = _split(original)
    extra, common = _adapt(src, forward, common, mode)
    functions = extra + _RESULT + forward
    _check("[[" not in functions and "metal::fwidth(" not in functions and
           "metal::dfd" not in functions, "new binding or derivative")
    out = _once(src, original, functions + "\n" + common + "\n\n" + original)
    entry = _function(out, "fragment facade_fsOutput facade_fs")
    _check(entry.count("f_2.part = 3.5;") == 1, "packed facade tag")
    out = _once(out, entry, _once(entry, "= landscape(", "= f1_landscape("))
    _check(out.count("= landscape(") == 4 and out.count("= f1_landscape(") == 1,
           "view isolation")
    lang = "// language: metal2.4\n"
    marker = "// duo219 F1 R6 zero " + mode
    return _once(out, lang, lang + marker + "\n")
