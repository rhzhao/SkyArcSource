"""F4 R2: separate zero-weight sampling and fBm schedule trials."""
from pathlib import Path
from textwrap import dedent, indent
import importlib.util
import re


def _core():
    spec = importlib.util.spec_from_file_location("f4_r2_core", Path(__file__).with_name("core.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_SPLIT = """inline void f4Slopes(
    Surface s_22, metal::float3 p_72, thread metal::float3& n_27, thread metal::float3& c_23,
    float footprint_1, float dist_16, thread float& vis_3, constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex, metal::sampler repeat_samp,
    device type_15 const& blocks, constant _mslBufferSizes& _buffer_sizes
) {
    float exposed = 1.0;
"""


def _guard(c, src, ident, predicate, default="0.0"):
    """Gate a pure RHS only. Preserve original expression and every consumer."""
    lines = [s for s in src.splitlines() if re.match(r"\s*(?:float|metal::float3) " + ident + r" = ", s)]
    if len(lines) != 1:
        raise ValueError("F4 read site drift: " + ident)
    line = lines[0]
    lhs, rhs = line[:-1].split(" = ", 1)
    if not rhs.startswith(("fbm(", "noise(", "noise3_(", "crags(")):
        raise ValueError("F4 unexpected read: " + ident)
    return c._edit(src, line, f"{lhs} = ({predicate}) ? {rhs} : {default};")


def _slope_reads(c, body, extended):
    # All masks are computed in fp32 using the original expression. Keep the
    # underlying mix/product even when the sampled operand contributes zero.
    body = _guard(c, body, "_e1254", "grove != 0.0")
    if extended:
        body = _guard(c, body, "_e1204", "rock_3 != 0.0")
        for ident in ("_e1289", "_e1293"):
            body = _guard(c, body, ident, "grove != 0.0")
    factor = "(0.84 * rock_3) * (1.0 - metal::smoothstep(890.0, 1270.0, (p_72.y - (400.0 * rock_3)) + ((_e1088 - 0.5) * 262.0)))"
    body = c._edit(body, factor, "f4OutcropWeight")
    # Fold the attenuation before crags so the raw striation is no longer live.
    attenuation = "(1.0 - ((0.19 * metal::smoothstep(0.42, 0.76, _e1173)) * rock_3))"
    body = c._edit(body, attenuation, "f4Attenuation")
    start = "    metal::float3 _e1315 = crags("
    body = c._edit(body, start, f"""    float f4Attenuation = {attenuation};
    float f4OutcropWeight = {factor};
""" + start)
    body = _guard(c, body, "_e1315", "f4OutcropWeight != 0.0", "metal::float3(0.0)")

    if not extended:
        # Row detail has only one consumer. Keep both shared street inputs
        # unconditionally in the conservative path.
        return _guard(c, body, "_e1612",
                      "flats != 0.0 && (1.0 - metal::smoothstep(0.6, 2.2, footprint_1)) != 0.0")

    # The street material can still consume wear and turf grain on a slope
    # with zero flats. Resolve both consumers before deciding to omit a read.
    first = "    metal::float2 _e1605 = rotate("
    street = c._part(body, "    metal::float3 _e1685 = street_contact(", "\n")
    lot = c._part(body, "    float _e1692 = n_27.y;", "\n    metal::float3 _e1699")
    body = c._edit(c._edit(body, street+"\n", ""), lot+"\n", "")
    body = c._edit(body, first, street+"\n"+lot+"\n"+first)
    for variable, name, lo, hi in (("_e1612","f4Rows","0.6","2.2"),("_e1624","f4Grain","0.18","0.8")):
        fade = f"(1.0 - metal::smoothstep({lo}, {hi}, footprint_1))"
        body = c._edit(body, fade, name)
        body = c._edit(body, first, f"    float {name} = {fade};\n" + first)
    body = _guard(c, body, "_e1612", "flats != 0.0 && f4Rows != 0.0")
    body = _guard(c, body, "_e1619", "flats != 0.0 || ((_e1685.z * lotMask) * 0.93) != 0.0")
    body = _guard(c, body, "_e1624", "(flats != 0.0 && f4Grain != 0.0) || (_e1685.y > 0.0 && (_e1685.y * lotMask) != 0.0)")
    return body


def _rocks(c, src, extended):
    orig = c._func(src, "crags")
    # Collapse the split term while warp is still hot. Leave the original
    # grouping of the final scalar and the patina/stone/fine product intact.
    splits = c._part(orig, "    float _e164 = noise(", "\n    metal::float3 patina_1")
    term = "(0.72 + (0.33 * metal::smoothstep(0.012, 0.095, splits)))"
    body = c._edit(c._edit(orig, splits+"\n", ""), term, "f4SplitTerm")
    fade = "(1.0 - metal::smoothstep(0.7, 6.0, foot))"
    body = c._edit(body, fade, "f4FineWeight")
    start = "    float _e82 = noise3_("
    body = c._edit(body, start, splits+f"""
    float f4SplitTerm = {term};
    float f4FineWeight = {fade};
""" + start)
    if extended:
        for ident in ("_e82", "_e110"):
            body = _guard(c, body, ident, "f4FineWeight != 0.0")
    src = c._edit(src, orig, body)
    orig = c._func(src, "ridge_color")
    # Never assume mix(x, y, 1) rounds exactly to y under a + (b - a) * t.
    body = _guard(c, orig, "_e86", "rock_2 != 0.0", "metal::float3(0.0)")
    return c._edit(src, orig, body)


def _transition(c, src, mode):
    # Only the 2170..5180 m blend call, never ridge_fs or the 5180 m fast path.
    # Keep fwidth at its inherited point before the additional zero test.
    orig = c._func(src, "hills")
    helper = c._edit(orig, "metal::float4 hills(\n", "inline metal::float4 f4BlendHills(\n    float f4Distance,\n")
    if mode == "on":
        before = "    if (_e31) {"
        helper = c._edit(helper, before, """    if (!_e31 && metal::smoothstep(3290.0, 5180.0, f4Distance) == 0.0) {
        return metal::float4(0.0);
    }
""" + before)
    src = c._edit(src, orig, orig+"\n\n"+helper)
    return c._edit(src, "_e1816 = hills(s_22,", "_e1816 = f4BlendHills(dist_16, s_22,")


def _schedule(c, body, kind, mode):
    # Use the exact six A1 coordinate subexpressions. Neither the global fbm
    # nor the common shadow/noise chain in landscape is modified.
    defs = re.findall(r"^    float (_e\d+) = fbm\((.+), noise_tex, repeat_samp\);$", body, re.M)
    if [i for i, _ in defs] != ["_e1088", "_e1102", "_e1173", "_e1186", "_e1204", "_e1283"]:
        raise ValueError("F4 octave sites drifted")
    if mode == "split":
        return "", body
    for idx in range(0, len(defs), 2):
        (a, u), (b, v) = defs[idx:idx+2]
        pair = f"f4Pair{idx//2}"
        first = f"float {a} = fbm({u}, noise_tex, repeat_samp);"
        second = f"float {b} = fbm({v}, noise_tex, repeat_samp);"
        body = c._edit(body, first, f"metal::float2 {pair} = f4Octaves({u}, {v}, noise_tex, repeat_samp);\n    float {a} = {pair}.x;")
        body = c._edit(body, second, f"float {b} = {pair}.y;")
    helper = c._msl("pair")
    if kind == "serial":
        helper = c._msl("octaves")+"\n\n"+helper.split(") {\n")[0]+""") {
    float a = f4Single(u, tex, smp);
    float b = f4Single(v, tex, smp);
    return metal::float2(a, b);
}"""
    return helper+"\n\n", body


def _generate(src, mode, kind):
    c = _core()
    if not c._active(src, mode):
        return src
    if kind in ("zero", "extended"):
        if kind == "extended":
            src = _transition(c, src, mode)
        if mode == "on":
            src = _rocks(c, src, kind == "extended")
    old = c._func(src, "landscape")
    branch = c._part(old, "            float _e1088 = fbm(", "\n            if ((dist_16 > 2170.0)")
    call = ("            f4Slopes(s_22, p_72, n_27, c_23, footprint_1, dist_16, vis_3, g, "
            "noise_tex, repeat_samp, blocks, _buffer_sizes);")
    body = _SPLIT + indent(dedent(branch), "    ") + "\n}"
    helper = ""
    if kind in ("zero", "extended"):
        if mode == "on":
            body = _slope_reads(c, body, kind == "extended")
    else:
        helper, body = _schedule(c, body, kind, mode)
    land = c._edit(c._edit(old, branch, call), "    float exposed = 1.0;\n", "")
    src = c._edit(src, old, helper+body+"\n\n"+land)
    return src + f"\n// duo219 F4-R2 {kind} {mode}\n"


def transform(src: str, mode="on") -> str:
    return _generate(src, mode, "zero")


def transform_extended(src: str, mode="on") -> str:
    """CPU fast-math differences. For offline research only."""
    return _generate(src, mode, "extended")


def transform_pair(src: str, mode="on") -> str:
    return _generate(src, mode, "pair")


def transform_serial(src: str, mode="on") -> str:
    return _generate(src, mode, "serial")


def apply(root: Path):
    return _core().publish(root, "F4-R2", {"F4": transform})
