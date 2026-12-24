"""Build 219 R02 / F1 R6 JF1-R4-01 material. One frozen 218 A1 source in, one MSL source out.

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


# These four returns are reached by exact, interpolated paint.w values.
# Classification has no branch carrying derivatives or RT. It is consumed
# *after* all shadow comparisons and intersections, never before them.
_CLASS = """    bool f1_terminal = (s_22.part == 3.5) && (g.origin.w == 0.0) && (g.optics.x == 1.0) &&
        ((s_22.paint.w == 51.0) || (s_22.paint.w == 52.0) ||
         (s_22.paint.w == 47.0) || (s_22.paint.w == 53.0) || (s_22.paint.w == 49.0));
"""
_LIGHT = """    float _e226 = fbm(p_72.xz * 0.00073, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0 : ((0.9 + (0.1 * _e226)) * _e231);
"""


def _adapt(src, forward, common, mode):
    exits = forward.split(") {\n", 1)[1].split("    float material_1 =", 1)[0]
    _check(re.findall(r"s_22\.paint\.w == (\d+)\.0", exits) == ["51", "52", "47", "53", "49"],
           "terminal material predicates")
    _check(exits.count("return F1Surface {") == exits.count(", true };") == 4 and
           not re.search(r"\b(?:vis_3|light_5|jet_1)\b", exits), "live terminal light")
    if mode == "split":
        return "", common
    anchor = "    bool _e90 = no_direct_sun(g);\n"
    _check(common.index("metal::fwidth(") < common.index("night_scene(") < common.index(anchor)
           < common.index("flight_sun(") < common.index("town_sun(")
           < common.index("building_eclipse(") < common.index(_LIGHT)
           < common.index("f1_forward("), "light order")
    common = _once(common, anchor, _CLASS + anchor)
    # Only this first fbm and this first sun_visibility are dead. Fog,
    # reflections, material-specific noise and the final tonemap stay live.
    live = _LIGHT.replace("float light_5 =", "light_5 =")
    guarded = ("    float light_5 = 1.0;\n"
               "    if (!f1_terminal || _e90) {\n" +
               textwrap.indent(live, "    ") + "    }\n")
    return "", _once(common, _LIGHT, guarded)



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
    marker = ("// duo219 F1 split" if mode == "split" else "// duo219 F1 R6 material on")
    return _once(out, lang, lang + marker + "\n")
