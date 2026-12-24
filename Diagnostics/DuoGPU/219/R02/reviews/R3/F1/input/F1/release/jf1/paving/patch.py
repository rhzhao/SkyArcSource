"""Build 219 R02 / F1 R3 JF1-R2-02 paving. One frozen 218 A1 source in, one MSL source out.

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


def _paving(src, fs, common):
    t = _function(src, "metal::float3 district_paving")
    t = _once(t, " district_paving(", " f1_paving(")
    # Match the entire weight in the original return expression. No shorter
    # fade range, no changes to reflection, window, park, joint or lamp math.
    rows = [
        ("_e34", "metal::float3 _e35 =", "1.0 - metal::smoothstep(0.15, 1.6, fp_6)"),
        ("_e100", "return _e88", "1.0 - metal::smoothstep(0.1, 0.65, fp_6)"),
        ("_e116", "float grain_2 =", "metal::smoothstep(0.026, 0.15, fp_6)"),
        ("_e157", "float _e161 =", "1.0 - metal::smoothstep(0.25, 1.0, fp_6)"),
        ("_e1137", "float _e1141 =", "1.0 - metal::abs(n_12.y)"),
    ]
    for variable, end, expression in rows:
        name = "f1_weight" + variable
        grain = variable == "_e116"
        t = _once(t, expression if grain else "("+expression+")", name)
        pos = "float " + variable + " ="
        pad = re.findall(r"(?m)^( +)" + pos, t)[0]
        t = _once(t, pos, "float " + name + " = " + expression + ";\n" + pad + pos)
        test = name + (" == 1.0" if grain else " == 0.0")
        t = _guard(t, variable, end, test, [(variable, "0.5" if grain else "0.0")])
    return t, _once(fs, "= district_paving(", "= f1_paving("), common


def _literal(src: str, mode="on") -> str:
    """Preserve FS bytes or apply the isolated paving edit."""
    if mode == "off":
        return src
    _check(mode in ("split", "on"), "unknown mode")
    _check("f1_forward(" not in src and "// duo219 " not in src, "already patched")
    _check(hashlib.sha256(src.encode("utf-8")).hexdigest() in _A1, "wrong A1 input")
    original = _function(src, "metal::float4 landscape")
    forward, common = _split(original)
    helper = ""
    if mode == "on":
        helper, forward, common = _paving(src, forward, common)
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
    return _once(out, lang, lang + "// duo219 F1 " + ("R3 JF1-02 paving " if mode == "on" else "") + mode + "\n")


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
