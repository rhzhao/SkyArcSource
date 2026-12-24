"""SupportF V1 / alternate in-place F1 dispatch for the next batch. One frozen 218 A1 source in, one MSL source out.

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


def _split(land):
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


def _schedule(fs):
    """Use exclusions to route common labels to the first possible A test.

    All non-hits run the full original ladder. A 33 or 40 must still reach
    the wall and metal tests in that order. Keep the one rint after the
    literal exits, and the contact, window and river tests in the shared tail.
    """
    first = "    if (s_22.paint.w == 51.0) {\n"
    number = "    float material_1 = metal::rint(s_22.paint.w);\n"
    wall = "    if (((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) || (material_1 == 64.0)) {\n"
    paving = "    metal::float3 _e2526 = n_27;\n"
    before, rest = _cut(fs, first)
    literals, rest = _cut(first + rest, number)
    kovik_glass, rest = _cut(rest, wall)
    wall_metal, tail = _cut(wall + rest, paving)
    _check([part.count("return F1Surface") for part in (literals, kovik_glass, wall_metal, tail)]
           == [4, 2, 2, 2], "dispatch boundaries")
    # The dome inventory favors 0, 48, 61, 40, 33 and 46. At 47 the
    # literal exit wins. Strict half-integer gaps send ties to the full
    # ladder. No classification decides a shading result or street contact.
    return (
        before +
        "    const bool v1Paving = (s_22.paint.w == 0.0) ||\n"
        "        ((s_22.paint.w > 45.0) && (s_22.paint.w < 49.0) && (s_22.paint.w != 47.0)) ||\n"
        "        ((s_22.paint.w > 60.5) && (s_22.paint.w < 62.5));\n"
        "    const bool v1Full = !(v1Paving ||\n"
        "        ((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) ||\n"
        "        ((s_22.paint.w > 32.5) && (s_22.paint.w < 36.5)));\n"
        "    if (v1Full) {\n" + textwrap.indent(literals, "    ") + "    }\n" +
        number +
        "    if (!v1Paving) {\n"
        "        if (v1Full) {\n" + textwrap.indent(kovik_glass, "        ") + "        }\n" +
        textwrap.indent(wall_metal, "    ") + "    }\n" +
        paving + tail
    )


def transform(src: str, mode="on") -> str:
    """Build exact FS or the independent SupportF V1 variant from A1."""
    if mode == "off":
        return src
    _check(mode in ("split", "on"), "unknown mode")
    _check("f1_forward(" not in src and "// duo219 " not in src, "already patched")
    _check(hashlib.sha256(src.encode("utf-8")).hexdigest() in _A1, "wrong A1 input")
    original = _function(src, "metal::float4 landscape")
    forward, common = _split(original)
    if mode == "on":
        forward = _schedule(forward)
    functions = _RESULT + forward
    _check("[[" not in functions and "metal::fwidth(" not in functions and
           "metal::dfd" not in functions, "new binding or derivative")
    out = _once(src, original, functions + "\n" + common + "\n\n" + original)
    entry = _function(out, "fragment facade_fsOutput facade_fs")
    _check(entry.count("f_2.part = 3.5;") == 1, "packed facade tag")
    out = _once(out, entry, _once(entry, "= landscape(", "= f1_landscape("))
    _check(out.count("= landscape(") == 4 and out.count("= f1_landscape(") == 1,
           "view isolation")
    lang = "// language: metal2.4\n"
    mark = "F1 split" if mode == "split" else "F1 SupportF V1 dispatch on"
    return _once(out, lang, lang + "// duo219 " + mark + "\n")


# A1 -> F1 R2 as pinned in assist-221.csv (dev221c).
_F221 = {
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877":
        "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d":
        "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9":
        "761ddc9430bfc54c686267ec08c2d3546d291ebd7c34c0a34a989a57ceabca78",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6":
        "968d560064f89653526574a6e6bf98d425830bbf649b28a72f9b94d797d1aca4",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896":
        "c0a675eabd0afd2493ab098552b57ca7dda7328387a92529e30f953131075ebb",
}


def choose(src: str, frozen_f: str, *, enabled=False) -> str:
    """Opt-in build choice. Never edit an assembled library or stack patches."""
    _check(type(enabled) is bool, "expected a boolean switch")
    _check(isinstance(src, str) and isinstance(frozen_f, str), "expected MSL strings")
    a = hashlib.sha256(src.encode("utf-8")).hexdigest()
    _check(a in _A1 and _F221[a] == hashlib.sha256(frozen_f.encode("utf-8")).hexdigest(),
           "A1 and frozen F221 do not match")
    return transform(src, "on") if enabled else frozen_f
