"""Build 219 R02 / F1 R3 JF1-R2-02 wall. One frozen 218 A1 source in, one MSL source out.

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


def _guard(body, begin, end, condition, targets):
    """Guard assignments only. Leave the multiply, mix and add trees intact."""
    first = re.findall(r"(?m)^( +)float " + begin + r" = ", body)
    _check(len(first) == 1, "guard site " + begin)
    pad = first[0]
    head = pad + "float " + begin + " = "
    left, rest = _cut(body, head)
    tail = pad + end
    mid, right = _cut(rest, tail)
    chunk = head + mid
    init = ""
    for name, fallback in targets:
        init += pad + "float " + name + " = " + fallback + ";\n"
        chunk = _once(chunk, "float " + name + " = ", name + " = ")
    return (left + init + pad + "if (!(" + condition + ")) {\n" +
            textwrap.indent(chunk, "    ") + pad + "}\n" + tail + right)


def _wall(src, fs, common):
    t = _function(src, "metal::float3 wall_finish")
    t = _once(t, " wall_finish(", " f1_wall_finish(")
    # k=43,44: the low-frequency wear term is not faded.
    t = _guard(t, "gap_4", "float _e79 =", "fade_2 == 0.0",
               [(x,"0.0") for x in ("gap_4","bevel","fibre","board")])
    # k=45: test the actual rounded weight, never infer it from a distance.
    w = "1.0 - metal::smoothstep(0.04, 0.275, fp_7)"
    t = _once(t, "(" + w + ")", "f1_rib_weight")
    t = _once(t, "        float fold =", "        float f1_rib_weight = " + w + ";\n        float fold =")
    t = _guard(t, "fold", "float _e136 =", "f1_rib_weight == 0.0",
               [("fold","0.0"),("gleam","0.0")])
    # k=38..41 and 64 via k=39. Do not move either sample across _e287.
    t = _guard(t, "_e269", "float lime =", "clarity == 0.0",
               [("joint_2","0.0"),("_e275","0.5")])
    t = _guard(t, "_e290", "float variation_2 =", "clarity == 0.0", [("_e290","0.5")])
    return t, _once(fs, "= wall_finish(", "= f1_wall_finish("), common


def _literal(src: str, mode="on") -> str:
    """Preserve FS bytes or apply the isolated wall edit."""
    if mode == "off":
        return src
    _check(mode in ("split", "on"), "unknown mode")
    _check("f1_forward(" not in src and "// duo219 " not in src, "already patched")
    _check(hashlib.sha256(src.encode("utf-8")).hexdigest() in _A1, "wrong A1 input")
    original = _function(src, "metal::float4 landscape")
    forward, common = _split(original)
    helper = ""
    if mode == "on":
        helper, forward, common = _wall(src, forward, common)
        helper += "\n\n"
    functions = _RESULT + helper + forward
    _check("[[" not in functions and "metal::fwidth(" not in functions and
           "metal::dfd" not in functions, "new binding or derivative")
    out = _once(src, original, functions + "\n" + common + "\n\n" + original)
    entry = _function(out, "fragment facade_fsOutput facade_fs")
    _check(entry.count("f_2.part = 3.5;") == 1, "packed facade tag")
    out = _once(out, entry, _once(entry, "= landscape(", "= f1_landscape("))
    _check(out.count("= landscape(") == 4 and out.count("= f1_landscape(") == 1,
           "view isolation")
    lang = "// language: metal2.4\n"
    return _once(out, lang, lang + "// duo219 F1 " + ("R3 JF1-02 wall " if mode == "on" else "") + mode + "\n")


# The original night library alone takes no Globals argument. Use the
# complete hardware A1 predicate at the same position, including sunset.
# Daylight has positive gain, nocturnal has zero gain and zero period bits.
# The generic library remains valid for continuous time and weather.
_PREDICATE = """bool f1_at_night(
    constant Globals& g
) {
    float _e3 = g.sun.w;
    bool _e6 = sunset(g);
    return (_e3 == 0.0) && !(_e6);
}"""


def transform(src: str, mode="on") -> str:
    out = _literal(src, mode)
    if mode == "off":
        return out
    predicate = _PREDICATE
    if hashlib.sha256(src.encode("utf-8")).hexdigest() == "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877":
        predicate = _once(predicate, "g.sun.w", "0.24f")
    clone = _function(out, "inline metal::float4 f1_landscape")
    step = re.findall(r"(?m)^    bool _e60 = at_night\((?:g)?\);$", clone)
    _check(len(step) == 1, "period call")
    new = _once(clone, step[0], "    bool _e60 = f1_at_night(g);")
    return _once(out, clone, predicate + "\n\n" + new)
