"""F4 R4: independent experiments, each starting from frozen A1."""
from pathlib import Path
from textwrap import dedent, indent
import importlib.util
import re


def _core():
    spec = importlib.util.spec_from_file_location("f4_r4_core", Path(__file__).with_name("core.py"))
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
    # Test the already evaluated factor. Leave mix and snow attenuation in place.
    body = _guard(c, body, "_e1315", "rock_3 != 0.0", "metal::float3(0.0)")
    ridge = c._func(src, "ridge_color")
    return c._edit(src, ridge, _guard(c, ridge, "_e86", "rock_2 != 0.0", "metal::float3(0.0)")), body


def _shore(c, body):
    # RG8Unorm is nonnegative. For both possible lake levels retain the
    # exact subtraction and a superset of the original spatial predicate.
    # Leave wetline, west-first selection, tide, gravel and beach mixing intact.
    test = """((p_72.y > -2.5) && (p_72.y < 2.48)) || ((p_72.y < 5.9) && (dist_16 < 740.0)) ||
        ((p_72.y > 690.0) && (p_72.y < 1292.0) &&
         ((((p_72.y - 738.0) > -1.0) && ((p_72.y - 738.0) < 6.8)) ||
          (((p_72.y - 1264.0) > -1.0) && ((p_72.y - 1264.0) < 6.8))))"""
    body = _guard(c, body, "_e1395", test)
    return _guard(c, body, "_e1536", "(1.0 - metal::smoothstep(0.08, 0.41, footprint_1)) != 0.0")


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
    # Turf remains independent. 246 > 205*1.19 and 174 > 145*1.19.
    # Only cull the joint zero domain outside a conservative park rectangle.
    city = c._func(src, "neighbourhood")
    head = "    metal::float2 edge_4 ="
    guard = """    if (p_38.z >= 463.0) {
        return c_18;
    }
    if (((p_38.y <= 7.0) || (p_38.y >= 78.0)) &&
        ((metal::abs(p_38.x - 2390.0) > 246.0) || (metal::abs(p_38.z + 3220.0) > 174.0))) {
        return c_18;
    }
"""
    return c._edit(src, city, c._edit(city, head, guard+head))


def _paving(c, src):
    # Extract the exact frozen grid lookup and finish, including both 18-bit halves.
    # On a miss the output is untouched. No sentinel color or bound inference.
    orig = c._func(src, "city_floor")
    helper = c._edit(orig, "metal::float3 city_floor(\n    metal::float3 base_1,",
                     "inline bool f4Paving(\n    thread metal::float3& paved,")
    helper = c._edit(helper, "return base_1;", "return false;", 2)
    helper = c._edit(helper, "return metal::float3(0.29, 0.28, 0.26) * _e75;",
                     "paved = metal::float3(0.29, 0.28, 0.26) * _e75;\n    return true;")
    return c._edit(src, orig, orig + "\n\n" + helper)


def _pave(c, body):
    # Only a final, exact overwrite may discard color. Keep the actual rock
    # factor, exclude snow/normal updates, and preserve both visibility terms.
    colors = c._part(body, "    float _e1102 = fbm(", "    metal::float3 _e1773 = c_23;")
    vis = c._part(colors, "    float _e1382 = vis_3;", "    metal::float3 _e1390 =")
    street = _line(c, colors, "metal::float3 _e1685")
    # If the first lookup missed, city_floor is exactly the identity. Avoid
    # a second mask fetch. Ineligible fragments keep the untouched A1 call.
    fallback = c._edit(colors, "float3 _e1770 = city_floor(",
                       "float3 _e1770 = f4Checked ? _e1769 : city_floor(")
    gate = """    bool f4Checked = (p_72.y <= SNOW_START) && (rock_3 == 0.0);
    if (f4Checked &&
        f4Paving(c_23, p_72, footprint_1, g, noise_tex, repeat_samp, blocks, _buffer_sizes)) {
"""
    covered = vis + street + "\n    c_23 = c_23 * _e1685.x;\n"
    return c._edit(body, colors, gate + indent(covered, "    ") + "    } else {\n" +
                   indent(fallback, "    ") + "    }\n")


def _far(c, src):
    # fwidth and night routing have already run in hills. The night airport
    # path never consulted city_floor, so keep that bypass even for a moved field.
    hills = c._func(src, "hills")
    old = c._part(hills, "    metal::float3 _e59 = ridge_color(", "    if (airport_1) {")
    new = """    if (!f4Paving(rock, p_70, footprint, g, noise_tex, repeat_samp, blocks, _buffer_sizes)) {
        rock = ridge_color(p_70, n_32, g, noise_tex, repeat_samp);
    }
"""
    src = c._edit(src, hills, c._edit(hills, old, new))
    night = c._func(src, "night_scene")
    old = c._part(night, "        metal::float3 _e60 = ridge_color(", "        return _e76 *")
    runway = c._part(old, "        if (airport && (p_59.y > 20.0)) {", "        metal::float3 _e76 =")
    new = """        metal::float3 _e76 = {};
        if ((airport && (p_59.y > 20.0)) ||
            !f4Paving(_e76, p_59, fp_16, g, noise_tex, repeat_samp, blocks, _buffer_sizes)) {
            metal::float3 _e60 = ridge_color(p_59, n_26, g, noise_tex, repeat_samp);
""" + indent(runway,"    ") + """            _e76 = _e60;
        }
"""
    return c._edit(src, night, c._edit(night, old, new))


def _direct(c, src, tag):
    if tag == "City":
        return _city(c, src)
    if tag == "Far":
        return _far(c, _paving(c, src))
    if tag == "Sand":
        orig = c._func(src,"resort_sand")
        anchor = "    float _e25 = noise("
        return c._edit(src,orig,c._edit(orig,anchor,"""    if ((n_21.y <= 0.924) || (p_53.y <= -0.42)) {
        return base;
    }
"""+anchor))
    if tag == "Fine":
        orig = c._func(src,"crags")
        rock = orig
        for key in ("_e82","_e110"):
            rock = _guard(c, rock, key, "(1.0 - metal::smoothstep(0.7, 6.0, foot)) != 0.0")
        return c._edit(src,orig,rock)
    raise ValueError(tag)


def _generate(src, mode, tag):
    c = _core()
    if not c._active(src, mode):
        return src
    if tag == "Blend":
        src = _transition(c,src,mode)
    elif tag in ("Sand","City","Fine","Far"):
        if mode == "on":
            src = _direct(c,src,tag)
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
            elif tag == "Runway":
                body = _runway(c,src,body)
            elif tag == "Pave":
                src,body = _paving(c,src),_pave(c,body)
            else:
                raise ValueError(tag)
        land = c._edit(c._edit(old, branch, call), "    float exposed = 1.0;\n", "")
        src = c._edit(src, old, body+"\n\n"+land)
    return src + f"\n// duo219 F4-R4 {tag} {mode}\n"


def transform(src: str, mode="on") -> str:
    return _generate(src,mode,"F4")


def transform_shore(src: str, mode="on") -> str:
    return _generate(src,mode,"Shore")


def transform_pave(src: str, mode="on") -> str:
    return _generate(src,mode,"Pave")


def transform_far(src: str, mode="on") -> str:
    return _generate(src,mode,"Far")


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
    return _core().publish(root,"F4-R4",{"F4":transform})
