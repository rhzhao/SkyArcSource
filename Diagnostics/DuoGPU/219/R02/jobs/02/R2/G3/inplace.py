"""G3 GI. Independent from GS/G. Single scene_ray, production callers unchanged.
Uses only the frozen sibling patch.py to reuse the shader/diagnostic templates.
"""
from hashlib import sha256
from pathlib import Path
import runpy
from textwrap import indent
from types import SimpleNamespace

PATCH = "512588b4aed75e7462d78adf339f1eb8fa837fb55f8fd3dd43a3f7e14014eee2"
MARK = "// duo219 R02 G3 in-place "
START = "    float _e21 = g.canopy_origin.z;"
TAIL = "    float _e95 = "
RELIEF = "    float _e65 = hit_3.d;"
GATE = "    const bool g3Glass = !water_1;\n"


def _base():
    path = Path(__file__).with_name("patch.py")
    if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != PATCH:
        raise ValueError("GI sibling patch mismatch")
    return SimpleNamespace(**runpy.run_path(str(path)))


def _scope(src, p):
    # Frozen 218 has just one false (glass) and two literal true (water)
    # callers. There is no general-purpose false path for other consumers.
    callers = [line for line in src.splitlines() if "= scene_ray(" in line]
    if (src.count("scene_ray(") != 4 or len(callers) != 3 or
        sum(", true, g," in line for line in callers) != 2 or
        sum(p._CALL in line for line in callers) != 1 or
        p._CALL not in p._function(src, "metal::float3 city_reflection")):
        raise ValueError("GI caller scope changed")


def transform(src: str, mode="on") -> str:
    p = _base()
    if mode not in ("off", "split", "on"):
        raise ValueError("GI mode")
    p.transform(src, "off")
    if mode == "off" or sha256(src.encode()).hexdigest() in p._PASS:
        return src
    _scope(src, p)
    ray = p._function(src, "Bounce scene_ray")
    if mode == "split":
        if ray.count("!(water_1)") != 3:
            raise ValueError("GI predicate drift")
        control = p._one(ray.replace("!(water_1)", "g3Glass"), START, GATE + START)
        return p._one(src, ray, MARK + "split\n" + control)
    # Extract the R2 winner test and paint expressions. Neither the GS clone,
    # g3_glass_ray nor a second scene_ray exists in the output.
    template = p.transform(src, "on")
    helpers = template.split(p._MARK + " on\n")[1].split("Bounce g3_glass_ray(")[0]
    glass = p._function(template, "Bounce g3_glass_ray")
    init = glass[glass.index("    const uint cityKind"):glass.index("    if (g.canopy_origin.z")]
    air = glass[glass.index("        best = g3_flying("):glass.index("    }\n    float reach_5")]
    city = glass[glass.index("        float limit_6 = "):glass.index("    }\n    if (((r_3.y")]
    shade = glass[glass.index("    } else if (best.kind == cityKind)"):glass.index(TAIL)]
    shade = p._one(shade, "    } else if (best.kind == cityKind)", "    if (best.kind == cityKind)")
    # Keep a single traversal for relief, the original 6..6.001 behaviour
    # and the exact original extinction. Terrain always overrides a pick,
    # even at equal distance, so a comparison of distances is insufficient.
    body = p._one(ray, START, GATE + init + START)
    for begin, end, arm in (
        ("        Bounce _e24 = ", "    }\n    float reach_5", air),
        ("        float _e41 = ", "    }\n" + RELIEF, city),
    ):
        old = ray[ray.index(begin):ray.index(end)]
        body = p._one(body, old, "        if (g3Glass) {\n" + indent(arm, "    ") +
                      "        } else {\n" + indent(old, "    ") + "        }\n")
    body = p._one(body, RELIEF, "    if (g3Glass) { hit_3.d = best.d; }\n" + RELIEF)
    body = p._one(body, "            hit_3 = _e89;", """            hit_3 = _e89;
            if (g3Glass) { best = G3Pick {_e72.x, _e72.y, terrainKind}; }""")
    body = p._one(body, TAIL, "    if (g3Glass) {\n" + indent(shade, "    ") + "    }\n" + TAIL)
    out = p._one(src, ray, MARK + "on\n" + helpers + body)
    _scope(out, p)
    if "g3_glass_ray" in out or out.count("= reliefHit(") != src.count("= reliefHit("):
        raise ValueError("GI unexpected clone")
    return out


def diagnostic(src: str, target_arm: str, payload="M5-ID") -> str:
    """GP-only GI family. Probe the sole scene_ray. Never redirect a production caller."""
    p = _base()
    if target_arm not in ("A", "G") or payload not in ("M5-ID", "G3-MAT"):
        raise ValueError("GI requires A/G and M5-ID/G3-MAT")
    s = transform(src, "off" if target_arm == "A" else "on")
    if sha256(src.encode()).hexdigest() in p._PASS:
        return src
    _scope(s, p)
    # Same observation wire and opaque exits as G3 GP. Diagnostic water
    # calls provide a private unused observation. It never reaches a pixel.
    diag = p.diagnostic(src, target_arm, payload)
    header = diag[diag.index("struct G3Observation {"):diag.index("Bounce g3obs_terrainReturn(")]
    terrain = p._function(diag,"Bounce g3obs_terrainReturn")
    original = p._function(s, "Bounce scene_ray")
    if target_arm == "A":
        extra = diag[diag.index("Bounce g3obs_air_intersection("):diag.index("Bounce g3obs_scene_ray(")]
        body = p._function(diag,"Bounce g3obs_scene_ray").replace("g3obs_scene_ray(", "scene_ray(")
        marker = MARK + "A-GP\n"
    else:
        marker = ""
        extra = p._function(diag,"Bounce g3obs_g3_air_shade") + "\n\n"
        body = p._one(original, "Bounce scene_ray(\n", "Bounce scene_ray(\n    thread G3Observation& obs,\n")
        body = p._one(body, GATE, GATE + """    if (g3Glass) { obs.kind = (obs.kind == 0u) ? 1u : 7u; }
    float g3Land = 0.0f;
""")
        body = p._one(body, "= g3_air_shade(", "= g3obs_g3_air_shade(obs, ")
        body = p._one(body, "            CityHit _e43 = surface_hit(",
                      "            g3_observe(obs, 5u, best.primId, best.d, tint.w);\n            CityHit _e43 = surface_hit(")
        body = p._one(body, "= terrainReturn(", "= g3obs_terrainReturn(g3Land, ")
        body = p._one(body, "            hit_3 = _e89;", """            hit_3 = _e89;
            if (g3Glass) { g3_observe(obs, 6u, _e72.y, _e72.x, g3Land); }""")
        body = p._one(body, "    return _e114;", """    if (g3Glass && ((obs.kind >= 2u && obs.distance != _e114.d) ||
        (obs.kind == 1u && _e114.d != 12600.0f))) obs.kind = 7u;
    return _e114;""")
    s = p._one(s, original, marker + header + terrain + "\n\n" + extra + body)
    # Reuse only the outer observation plumbing. No scene clone in either arm.
    entry = "metal::float3 city_reflection(\n"
    outer = diag[diag.index(entry):]
    callee = "g3obs_scene_ray" if target_arm == "A" else "g3obs_g3_glass_ray"
    s = s[:s.index(entry)] + p._one(outer, "= " + callee + "(obs, ", "= scene_ray(obs, ")
    for callee in ("Bounce _e38 = scene_ray(", "Bounce _e1079 = scene_ray("):
        line = next(line for line in s.splitlines() if callee in line)
        if ", true, g," not in line:
            raise ValueError("GI non-water observer")
        space = line[:len(line)-len(line.lstrip())]
        s = p._one(s, line, space + "G3Observation g3Unused = {};\n" + line.replace(callee, callee + "g3Unused, "))
    if s.count("scene_ray(") != 4 or "g3_glass_ray(" in s or s.count("g3_encode(obs,") != 24:
        raise ValueError("GI probe routing")
    return s
