"""Build 219 R02 / F1 R3 JF1-R2-02 bed. One frozen 218 A1 source in, one MSL source out.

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


def _bed(src, fs, common):
    eclipse = _function(src, "float building_eclipse")
    ground = _function(src, "metal::float3 ground_radiance")
    land = _function(src, "metal::float3 land_radiance")
    pair = ", f1_height, f1_ready"
    value = ",\n    float f1_height, bool f1_ready\n) {"
    output = ",\n    thread float& f1_height, thread bool& f1_ready\n) {"
    eclipse = _once(eclipse, " building_eclipse(", " f1_building_eclipse(")
    eclipse = _once(eclipse, "\n) {", output)
    sample = "    float _e14 = bed(p_33.xz, height_tex);\n"
    eclipse = _once(eclipse, sample, sample + "    f1_height = _e14;\n    f1_ready = true;\n")
    ground = _once(ground, " ground_radiance(", " f1_ground_radiance(")
    ground = _once(ground, "\n) {", value)
    # A miss reads at the original program point and only in the original
    # branch. The stored scalar belongs exclusively to this invocation.
    read = "bed(p_14.xz, height_tex)"
    ground = _once(ground, read, "f1_ready ? f1_height : " + read)
    land = _once(land, " land_radiance(", " f1_land_radiance(")
    land = _once(land, "\n) {", value)
    land = _once(land, "= ground_radiance(", "= f1_ground_radiance(")
    land = _once(land, "g, height_tex);", "g, height_tex" + pair + ");")
    fs = _once(fs, "\n) {", value)
    fs, n = re.subn(r"= land_radiance\((\w+, p_72, [^;]+, g, height_tex)\);",
                    r"= f1_land_radiance(\1" + pair + ");", fs)
    _check(n == 2, "two p_72 land calls")
    common = _once(common, "    float contact_1 = 1.0;\n",
                   "    float contact_1 = 1.0;\n    float f1_height = 0.0;\n    bool f1_ready = false;\n")
    for name, expected in (("building_eclipse", "(p_72, g, repeat_samp, height_tex,"),
                           ("f1_forward", "(s_22, p_72,"), ("ground_radiance", "(_e3031, p_72,")):
        # Only match the final ground tail. Other geometry positions retain A.
        pre = "= " + name + expected
        other = name if name == "f1_forward" else "f1_" + name
        left, rest = _cut(common, pre)
        args, close, right = rest.partition(");")
        _check(close and "\n" not in args and "height_tex" in expected + args, "same height texture")
        common = left + "= " + other + expected + args + pair + close + right
    return "\n\n".join([eclipse,ground,land]), fs, common


def _literal(src: str, mode="on") -> str:
    """Preserve FS bytes or apply the isolated bed edit."""
    if mode == "off":
        return src
    _check(mode in ("split", "on"), "unknown mode")
    _check("f1_forward(" not in src and "// duo219 " not in src, "already patched")
    _check(hashlib.sha256(src.encode("utf-8")).hexdigest() in _A1, "wrong A1 input")
    original = _function(src, "metal::float4 landscape")
    forward, common = _split(original)
    helper = ""
    if mode == "on":
        helper, forward, common = _bed(src, forward, common)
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
    return _once(out, lang, lang + "// duo219 F1 " + ("R3 JF1-02 bed " if mode == "on" else "") + mode + "\n")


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
