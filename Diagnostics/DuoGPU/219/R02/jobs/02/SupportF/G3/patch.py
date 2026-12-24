# G3Scalar: standalone. Frozen F1 R2 builder below, with only its entry renamed.
"""Build 219 R02 / F1 R2 in-place correction. One frozen 218 A1 source in, one MSL source out.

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
    """Only group existing mutually exclusive tests. Never duplicate a leaf.

    All four literal exits (51, 52, 47/53 and 49) need raw in [47,53].
    The next four exits imply rint(raw) >= 32, including wall's raw 38..45,
    metal's raw 33/34/35 and rounded 63/64. The dominant 0 falls straight
    through. Preserve the rint and all raw comparisons at their old precision.
    """
    number = "    float material_1 = metal::rint(s_22.paint.w);\n"
    first = "    if (s_22.paint.w == 51.0) {\n"
    end = "    metal::float3 _e2526 = n_27;\n"
    before, tail = _cut(fs, first)
    literals, tail = _cut(first + tail, number)
    materials, after = _cut(tail, end)
    arms = re.findall(r"(?ms)^    if \([^\n]+\) \{\n.*?^    \}\n", materials)
    _check(len(arms) == 4 and "".join(arms) == materials, "four disjoint exits")
    _check(all(token in arm for arm, token in zip(arms, (
        "kovik_surface(", "facade_glass(", "wall_finish(", "bool metal_ ="))), "material order")
    _check(literals.count("return F1Surface") == 4, "literal exits")
    literal_guard = "    if ((s_22.paint.w >= 47.0) && (s_22.paint.w <= 53.0)) {\n"
    material_guard = "    if (material_1 >= 32.0) {\n"
    # Metal first, then wall. No new illumination, fog or texture call.
    ordered = "".join(arms[i] for i in (3, 2, 0, 1))
    result = (before + literal_guard + textwrap.indent(literals, "    ") + "    }\n" +
              number + material_guard + textwrap.indent(ordered, "    ") + "    }\n" + end + after)
    _check(result.count("return F1Surface") == 10 and
           result.count("fog(") == result.count("tonemap(") == 9, "identical exits")
    return result


def _f1(src: str, mode="on") -> str:
    """Build R1 FS exactly or reschedule its branch tests in place."""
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
    return _once(out, lang, lang + "// duo219 F1 " + mode + "\n")


# G3Scalar support begins here.
_F = frozenset((
    "761ddc9430bfc54c686267ec08c2d3546d291ebd7c34c0a34a989a57ceabca78",
    "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
    "c0a675eabd0afd2493ab098552b57ca7dda7328387a92529e30f953131075ebb",
    "968d560064f89653526574a6e6bf98d425830bbf649b28a72f9b94d797d1aca4",
))
_COMPLETE = ('_e2250', '_e2276', '_e2300', '_e2334', '_e2524',
             '_e2405', '_e2350', '_e2368', '_e2572')
_SCALARS = """struct F1Surface {
    float red;
    float green;
    float blue;
    bool complete;
};

"""
_CHANNELS = "valueF1.red, valueF1.green, valueF1.blue"


def _edits():
    yield "// duo219 F1 on\n", "// duo219 G3Scalar on\n"
    yield _RESULT, _SCALARS
    # The tonemapped vector already exists. Read it once per lane. Never
    # duplicate the expression, move a call, or infer the tag from a float.
    for color in _COMPLETE:
        yield ("return F1Surface { " + color + ", true };",
               "return F1Surface { " + color + ".x, " + color + ".y, " + color + ".z, true };")
    yield ("return F1Surface { metal::float4(c_23, 0.0), false };",
           "return F1Surface { c_23.x, c_23.y, c_23.z, false };")
    yield ("if (valueF1.complete) { return valueF1.color; }",
           "if (valueF1.complete) { return metal::float4(" + _CHANNELS + ", 1.0); }")
    yield ("c_23 = valueF1.color.xyz;",
           "c_23 = metal::float3(" + _CHANNELS + ");")


def _require_f(src):
    _check(isinstance(src, str) and hashlib.sha256(src.encode()).hexdigest() in _F,
           "G3Scalar requires the unmodified F1 R2 on library")


def _check_exits(src):
    # Check the proof obligations even if a future port updates the hashes.
    mapper = _function(src, "metal::float4 tonemap")
    _check(mapper.count("return ") == 1 and
           mapper.endswith("metal::float3(1.0)), 1.0);\n}"), "alpha must be literal one")
    body = _function(src, "inline F1Surface f1_forward")
    results = re.findall(r"metal::float4 (_e\d+) = tonemap\(_e\d+\);\n"
                         r" +return F1Surface \{ \1, true \};", body)
    _check(tuple(results) == _COMPLETE and body.count("return ") == 10 and
           body.endswith("return F1Surface { metal::float4(c_23, 0.0), false };\n}"),
           "unknown complete exit or albedo")
    _check(src.count("F1Surface") == 13 and src.count("valueF1") == 4 and
           src.count("f1_forward(") == 2, "additional consumer")


def rewrite_f(src: str, *, enabled=False) -> str:
    """Enable the isolated rewrite on exact F text. Disabled keeps F."""
    _check(type(enabled) is bool, "G3Scalar requires a boolean")
    _require_f(src)
    if not enabled:
        return src
    _check_exits(src)
    for before, after in _edits():
        src = _once(src, before, after)
    return src


def restore_f(src: str) -> str:
    """Reverse only the G3Scalar delta. Reject any additional edit."""
    _check(isinstance(src, str), "expected MSL text")
    for before, after in _edits():
        src = _once(src, after, before)
    _require_f(src)
    return src


def transform(src: str, mode="on") -> str:
    """Assemble from raw A1. off=A, split=FS, parent=F, on=G3Scalar."""
    _check(mode in ("off", "split", "parent", "on"), "unknown G3Scalar mode")
    _check(isinstance(src, str) and hashlib.sha256(src.encode()).hexdigest() in _A1,
           "expected a frozen 218 A1 scene library")
    if mode in ("off", "split"):
        return _f1(src, mode)
    return rewrite_f(_f1(src, "on"), enabled=(mode == "on"))
