"""Quarantined R4 negative controls, CPU-only, no assembly or apply entry points."""
from textwrap import indent
from patch import _guard, _scope, _line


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


def _city(c, src):
    city = c._func(src,"neighbourhood")
    ops = c._part(city,"    float _e53 =", "    metal::float2 park =")
    mix = _line(c,city,"metal::float3 ground")
    result = "    metal::float3 ground = c_18;\n"+_scope("city != 0.0",ops+mix.replace("metal::float3 ground","ground"))
    return c._edit(src, city, c._edit(c._edit(city,ops,""),mix,result))




def overrides():
    # The retired recomputation variant only occupies the Runway CPU slot.
    return dict(_zero=_zero, _shore=_shore, _city=_city,
                _runway=lambda c,src,body: _life(c,body))
