"""SupportF / F1. Offline single-factor controls for the next batch. One frozen 218 A1 source in, one MSL source out.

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



def _schedule(fs, key):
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
    if key in ("OR", "F"):
        materials = "".join(arms[i] for i in (3, 2, 0, 1))
    if key in ("GR", "GB", "F"):
        literals = literal_guard + textwrap.indent(literals, "    ") + "    }\n"
    if key in ("GM", "GB", "F"):
        materials = material_guard + textwrap.indent(materials, "    ") + "    }\n"
    result = before + literals + number + materials + end + after
    _check(result.count("return F1Surface") == 10 and
           result.count("fog(") == result.count("tonemap(") == 9, "identical exits")
    return result


KEYS = ("A", "UC", "CO", "CL", "UF", "FS", "GR", "GM", "GB", "OR", "F")
PAIR = ("CO", "CL")


def _clone(original, local_finish):
    clone = _once(original, "metal::float4 landscape(\n", "inline metal::float4 f1_landscape(\n")
    if local_finish:
        decl = "    metal::float3 finish = {};\n"
        clone = _once(clone, decl, "")
        clone = _once(clone, _START, _START + " " * 32 + decl)
    return clone


def select(src: str, key="A") -> str:
    """Pure source selection. Never infer a key from the library or time of day."""
    _check(key in KEYS, "unknown key")
    if key == "A":
        return src
    _check("// duo219 " not in src and "f1_landscape(" not in src, "already patched")
    _check(hashlib.sha256(src.encode("utf-8")).hexdigest() in _A1, "wrong A1 input")
    original = _function(src, "metal::float4 landscape")
    functions = ""
    if key in ("UC", "CO", "CL", "UF"):
        common = _clone(original, key in ("CL", "UF"))
        # UF declares the exact FS helper but still executes CL inline.
        if key == "UF":
            functions = _RESULT + _split(original)[0] + "\n"
    else:
        forward, common = _split(original)
        if key != "FS":
            forward = _schedule(forward, key)
        functions = _RESULT + forward + "\n"
    _check("[[" not in functions and "metal::fwidth(" not in functions and
           "metal::dfd" not in functions, "new binding or derivative")
    out = _once(src, original, functions + common + "\n\n" + original)
    entry = _function(out, "fragment facade_fsOutput facade_fs")
    _check(entry.count("f_2.part = 3.5;") == 1, "packed facade tag")
    # UC leaves every stage and call site at A. Compare UC to CO to
    # isolate redirection with the same clone present in both sources.
    routed = int(key != "UC")
    if routed:
        out = _once(out, entry, _once(entry, "= landscape(", "= f1_landscape("))
    _check(out.count("= landscape(") == 5 - routed and out.count("= f1_landscape(") == routed,
           "view isolation")
    lang = "// language: metal2.4\n"
    marker = {"FS": "split", "F": "on"}.get(key, "SupportF-" + key)
    return _once(out, lang, lang + "// duo219 F1 " + marker + "\n")


def transform(src: str, mode="on") -> str:
    """CONTRACT builder only. Runtime default remains A outside this file."""
    _check(mode in ("off", "split", "on"), "unknown mode")
    return select(src, {"off": "A", "split": PAIR[0], "on": PAIR[1]}[mode])

