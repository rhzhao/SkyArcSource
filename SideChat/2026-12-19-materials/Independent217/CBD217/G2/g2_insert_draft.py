#!/usr/bin/env python3
"""CBD217/G2 insertion draft. STATIC DRAFT: never executed by G2.

Derives g2_facade_glass_nested from each library's OWN facade_glass text
(so clear_dusk literal folds and Naga type names follow automatically) and
rewrites only the district_paving -> facade_glass call. Every anchor is
asserted; any mismatch rejects the library instead of guessing.

Usage idea for the main thread (not done here):
    patched = patch(open(lib).read(), enabled=True)
Libraries: hardware, daylight, clear_dusk, night, nocturnal (217 B).
apple.metal (no RT) is out of scope: different facade signature.
"""
import re

MARK = "/*G2NESTED*/"
FOLDED = ("g.sun.w", "g.climate.x", "g.atmosphere.x")


def body(src, head):
    """Return (start, end) of the function whose definition line is `head`."""
    key = "\n" + head + "\n"
    assert src.count(key) == 1, head
    start = src.index(key) + 1
    end = src.index("\n}\n", start) + 3
    return start, end


def make_entry(fg):
    e = fg
    assert e.startswith("metal::float3 facade_glass(\n")
    e = e.replace("metal::float3 facade_glass(\n", "metal::float3 g2_facade_glass_nested(\n", 1)
    sig = "    constant _mslBufferSizes& _buffer_sizes\n) {\n"
    assert e.count(sig) == 1
    e = e.replace(sig, "    constant _mslBufferSizes& _buffer_sizes,\n"
                       "    float g2_exposure,\n    metal::float3 g2_sky\n) {\n    " + MARK + "\n", 1)
    # exposure: "float exposure_N = _eA ? 0.0 : (light * _eB);"
    m = re.findall(r"\n    float (exposure_\d+) = (_e\d+) \? 0\.0 : \(light \* (_e\d+)\);\n", e)
    assert len(m) == 1, m
    exp_name, nds, dot = m[0]
    assert re.search(r"\n    bool %s = no_direct_sun\(g\);\n" % nds, e)
    assert re.search(r"\n    float %s = sat\(metal::dot\((n_\d+), (_e\d+)\.xyz\)\);\n" % dot, e)
    e = re.sub(r"\n    float %s = %s \? 0\.0 : \(light \* %s\);\n" % (exp_name, nds, dot),
               "\n    float %s = g2_exposure;\n" % exp_name, e, count=1)
    # window_sky: exactly one, fed by the facade's own reflect ray and exposure
    w = re.findall(r"\n    metal::float3 (_e\d+) = window_sky\((p_\d+), (ray_\d+), %s, g, "
                   r"noise_tex, repeat_samp, twilight_map\);\n" % exp_name, e)
    assert len(w) == 1 and e.count("window_sky(") == 1, w
    e = re.sub(r"\n    metal::float3 %s = window_sky\([^\n]*\);\n" % w[0][0],
               "\n    metal::float3 %s = g2_sky;\n" % w[0][0], e, count=1)
    # the facade ray must be reflect(normalize((p - origin) - eye), n)
    assert re.search(r"metal::float3 %s = metal::reflect\((\w+), (n_\d+)\);" % w[0][2], e)
    # nothing that would change the static RT / derivative / sample gates
    for bad in ("intersect(", "dfdx", "dfdy", "fwidth", ".sample("):
        assert bad not in e, bad
    return e


def patch(src, enabled=True):
    assert "g2_" not in src and "G2_NESTED" not in src, "already patched"
    fs, fe = body(src, "metal::float3 facade_glass(")
    ds, de = body(src, "metal::float3 district_paving(")
    assert fe <= ds, "facade_glass must precede district_paving"
    entry = make_entry(src[fs:fe])
    dp = src[ds:de]

    # producer in district_paving
    sky = re.findall(r"\n        metal::float3 (_e\d+) = window_sky\((p_\d+), (dir_\d+), "
                     r"(exposure_\d+), g, noise_tex, repeat_samp, twilight_map\);\n", dp)
    assert len(sky) == 1 and dp.count("window_sky(") == 1, sky
    sky_v, p_v, dir_v, exp_v = sky[0]
    d = re.findall(r"metal::float3 %s = metal::reflect\(metal::normalize\(\(%s - (_e\d+)\.xyz\) - "
                   r"(_e\d+)\.xyz\), (n_\d+)\);" % (dir_v, p_v), dp)
    assert len(d) == 1, d
    org, eye, n_v = d[0]
    assert re.search(r"metal::float4 %s = g\.origin;" % org, dp)
    assert re.search(r"metal::float4 %s = g\.eye;" % eye, dp)
    x = re.findall(r"float %s = (_e\d+) \? 0\.0 : \((_e\d+) \* (light_\d+)\);" % exp_v, dp)
    assert len(x) == 1, x
    nds, dot, light_v = x[0]
    assert re.search(r"bool %s = no_direct_sun\(g\);" % nds, dp)
    assert re.search(r"float %s = sat\(metal::dot\(%s, (_e\d+)\.xyz\)\);" % (dot, n_v), dp)
    # single-assignment: neither shared value nor its inputs is rewritten later
    for v in (sky_v, exp_v, p_v, n_v, light_v):
        assert len(re.findall(r"(?<![\w.])%s = " % v, dp)) <= 1, v

    # consumer: the nested facade call, same p / n / light, framed literal false
    call = re.findall(r"\n(                metal::float3 (_e\d+) = )facade_glass\(%s, %s, (\w+), %s, "
                      r"(fp_\d+), false, ([^\n]*_buffer_sizes)\);\n" % (p_v, n_v, light_v), dp)
    assert len(call) == 1 and dp.count("facade_glass(") == 1, call
    lhs, _, tint_v, fp_v, rest = call[0]
    assert dp.index("window_sky(") < dp.index("facade_glass("), "producer must dominate"
    old = "%sfacade_glass(%s, %s, %s, %s, %s, false, %s);\n" % (lhs, p_v, n_v, tint_v, light_v, fp_v, rest)
    new = ("#if G2_NESTED_SKY\n%sg2_facade_glass_nested(%s, %s, %s, %s, %s, false, %s, %s, %s);\n#else\n%s#endif\n"
           % (lhs, p_v, n_v, tint_v, light_v, fp_v, rest, exp_v, sky_v, old))
    assert dp.count(old) == 1
    dp2 = dp.replace(old, new, 1)

    guard = "#ifndef G2_NESTED_SKY\n#define G2_NESTED_SKY %d\n#endif\n" % (1 if enabled else 0)
    insert = guard + "#if G2_NESTED_SKY\n" + entry + "#endif\n\n"
    out = src[:fe] + "\n" + insert + src[fe:ds] + dp2 + src[de:]

    # post gates (pipeline.rs native_programs_never_trace_in_software + MA gates)
    for tok in ("tracer.intersect(", "opaque.intersect(", "intersection_query<triangle_data>",
                "accept_any_intersection(true)", "commit_triangle_intersection(",
                "dfdx", "dfdy", "fwidth", ".sample(", "window_sky("):
        assert out.count(tok) == src.count(tok), tok
    assert out.count("facade_glass(") == src.count("facade_glass(") + 1  # +1 in #else
    assert out.count("LOOP_IS_BOUNDED") == src.count("LOOP_IS_BOUNDED") + 1  # copied loop
    return out


def check_clear_identity(daylight_patched, clear_patched):
    """pipeline.rs: clear == daylight.replace(...). Must still hold."""
    t = daylight_patched
    for tok, lit in zip(FOLDED, ("0.24f", "0.0f", "0.0f")):
        t = t.replace(tok, lit)
    assert t == clear_patched
