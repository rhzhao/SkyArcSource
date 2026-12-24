"""F4 R3: independent experiments, each starting from frozen A1."""
from pathlib import Path
from textwrap import dedent, indent
import importlib.util
import re


def _core():
    spec = importlib.util.spec_from_file_location("f4_r3_core", Path(__file__).with_name("core.py"))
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


def _scope(test, body):
    return "    if (" + test + ") {\n" + indent(body, "    ") + "\n    }"


def _line(c, s, start):
    return c._part(s, "    " + start, "\n")


def _zero(c, src, body):
    # Gate only the pure reads. Keep every consumer and the order of crags.
    factor = "(0.84 * rock_3) * (1.0 - metal::smoothstep(890.0, 1270.0, (p_72.y - (400.0 * rock_3)) + ((_e1088 - 0.5) * 262.0)))"
    body = c._edit(body, factor, "f4Weight")
    site = "    metal::float3 _e1315 = crags("
    body = c._edit(body, site, "    float f4Weight = "+factor+";\n"+site)
    body = _guard(c, body, "_e1315", "f4Weight != 0.0", "metal::float3(0.0)")
    body = _guard(c, body, "_e1254", "grove != 0.0")
    body = _guard(c, body, "_e1612",
                  "flats != 0.0 && (1.0 - metal::smoothstep(0.6, 2.2, footprint_1)) != 0.0")
    ridge = c._func(src, "ridge_color")
    return c._edit(src, ridge, _guard(c, ridge, "_e86", "rock_2 != 0.0", "metal::float3(0.0)")), body


def _shore(c, body):
    # Frozen RG8Unorm. Nonnegative noise only increases wetline and h+2n.
    # Do not lose _e1399: street wear has a second consumer outside flats.
    start = "    float _e1395 = noise("
    block = c._part(body, start, "    float _e1589 = n_27.y;")
    n72 = _line(c, block, "float _e1395")
    n121 = _line(c, block, "float _e1399")
    wet = _line(c, block, "float wetline")
    lake = c._part(block, "    if ((p_72.y > 690.0)", "    float tide =")
    rim = lake[lake.index("            float rim_4"):lake.index("\n        }")]
    lake = c._edit(lake, rim, """            if ((h_10 > -1.0) && (h_10 < 6.8)) {
""" + indent(n72+"\n","            ") + indent(rim,"    ")+"\n            }")
    coast = block[block.index("    float tide ="):].rstrip()
    grain = c._part(coast, "        float _e1536 =", "        float line_1 =")
    original = c._edit(grain, "float grain_4 =", "grain_4 =")
    coast = c._edit(coast, grain, """        float grain_4 = 0.0;
        if (footprint_1 < 0.41) {
""" + indent(original,"    ")+"        }\n")
    test = "((p_72.y > -2.5) && (p_72.y < 2.48)) || ((p_72.y < 5.9) && (dist_16 < 740.0))"
    return c._edit(body, block, n121+"\n"+lake+_scope(test,n72+"\n"+wet+"\n"+coast)+"\n")


def _life(c, body):
    # Recreate only the exact coordinates of a second consumer, after the
    # street traversal. Never carry a sample between hits or fragments.
    flats = c._part(body, "    metal::float2 _e1605 =", "    metal::float3 _e1685 =")
    street = _line(c, body, "metal::float3 _e1685")
    mask = _line(c, body, "float _e1692")
    wear = c._part(body, "    metal::float3 _e1699 =", "    if (_e1685.y >")
    cement = c._part(body, "    if (_e1685.y >", "    metal::float3 _e1769")
    uv = _line(c, flats, "metal::float2 _e1605")
    n121 = _line(c, body, "float _e1399")
    skirt = "\n".join([uv,n121,_line(c,flats,"float _e1619"),wear.rstrip()])
    slab = indent(uv+"\n"+_line(c,flats,"float _e1624"),"    ")
    cement_new = c._edit(cement, "if (_e1685.y > 0.0) {",
                          "if ((_e1685.y > 0.0) && (lotMask != 0.0)) {\n"+slab)
    # An inner scope permits a local second _e1399 while the first value's
    # last use is inside flats. street_contact reads only position/distance/blocks.
    body = c._edit(body, flats+street+"\n", _scope("flats != 0.0", flats.rstrip())+"\n")
    body = c._edit(body, mask, street+"\n"+mask)
    return c._edit(body, wear+cement, _scope("(_e1685.z * lotMask) != 0.0",skirt)+"\n"+cement_new)


def _runway(c, src, body):
    runway = c._func(src,"runway")
    p = _line(c,runway,"metal::float2 p_69")
    gate = _line(c,runway,"if ((p_69.x > 550.0)")
    block = c._part(body,"    float _e1787 =", "    if (dist_16 < 380.0)")
    prefix = """    metal::float2 q_7 = p_72.xz - _e1781.xy;
    metal::float4 cs = g.parallel_field;
"""
    return c._edit(body, block, prefix+p+"\n"+_scope("!("+gate.split("if ",1)[1].split(" {",1)[0]+")",block.rstrip())+"\n")


def _city(c, src):
    city = c._func(src,"neighbourhood")
    ops = c._part(city,"    float _e53 =", "    metal::float2 park =")
    mix = _line(c,city,"metal::float3 ground")
    result = "    metal::float3 ground = c_18;\n"+_scope("city != 0.0",ops+mix.replace("metal::float3 ground","ground"))
    return c._edit(src, city, c._edit(c._edit(city,ops,""),mix,result))


def _generate(src, mode, tag):
    c = _core()
    if not c._active(src, mode):
        return src
    if tag == "Blend":
        src = _transition(c,src,mode)
    else:
        old = c._func(src, "landscape")
        branch = c._part(old, "            float _e1088 = fbm(", "\n            if ((dist_16 > 2170.0)")
        call = ("            f4Slopes(s_22, p_72, n_27, c_23, footprint_1, dist_16, vis_3, g, "
                "noise_tex, repeat_samp, blocks, _buffer_sizes);")
        body = _SPLIT + indent(dedent(branch), "    ") + "\n}"
        if mode == "on":
            if tag == "F4":
                src,body = _zero(c,src,body)
            elif tag == "Shore":
                body = _shore(c,body)
            elif tag == "Life":
                body = _life(c,body)
            elif tag == "Runway":
                body = _runway(c,src,body)
            elif tag == "City":
                src = _city(c,src)
            elif tag == "Sand":
                orig = c._func(src,"resort_sand")
                anchor = "    float _e25 = noise("
                src = c._edit(src,orig,c._edit(orig,anchor,"""    if ((n_21.y <= 0.924) || (p_53.y <= -0.42)) {
        return base;
    }
"""+anchor))
            elif tag == "Fine":
                orig = c._func(src,"crags")
                rock = orig
                for key in ("_e82","_e110"):
                    rock = _guard(c, rock, key, "(1.0 - metal::smoothstep(0.7, 6.0, foot)) != 0.0")
                src = c._edit(src,orig,rock)
            else:
                raise ValueError(tag)
        land = c._edit(c._edit(old, branch, call), "    float exposed = 1.0;\n", "")
        src = c._edit(src, old, body+"\n\n"+land)
    return src + f"\n// duo219 F4-R3 {tag} {mode}\n"


def transform(src: str, mode="on") -> str:
    return _generate(src,mode,"F4")


def transform_shore(src: str, mode="on") -> str:
    return _generate(src,mode,"Shore")


def transform_life(src: str, mode="on") -> str:
    return _generate(src,mode,"Life")


def transform_sand(src: str, mode="on") -> str:
    return _generate(src,mode,"Sand")


def transform_city(src: str, mode="on") -> str:
    return _generate(src,mode,"City")


def transform_runway(src: str, mode="on") -> str:
    return _generate(src,mode,"Runway")


def transform_fine(src: str, mode="on") -> str:
    return _generate(src,mode,"Fine")


def transform_blend(src: str, mode="on") -> str:
    return _generate(src,mode,"Blend")


def apply(root: Path):
    return _core().publish(root,"F4-R3",{"F4":transform})
