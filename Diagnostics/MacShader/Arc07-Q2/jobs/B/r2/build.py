"""B/r2 source generator. python3 -B build.py [--check]
One change to the frozen F: a facade wall returns its finished base colour and
lets the ordinary tail of f1_landscape light, fog and tone-map it.
Text only: no compiler, test or device. --check compares instead of writing."""
import sys, re, json, hashlib, difflib
from pathlib import Path
H = Path(__file__).resolve().parent
F = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F")
PIN = {"daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
       "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc"}
GATE = "        if (((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) || (material_1 == 64.0)) {\n"
KEEP = GATE + """            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = wall_finish((material_1 == 64.0) ? 39.0 : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
"""
CUT = """            metal::float3 _e2390 = n_27;
            float _e2391 = vis_3;
            metal::float3 _e2394 = c_23;
            metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
            metal::float3 _e2404 = fog(_e2395 * (1.0 - (0.18 * s_22.occlusion.y)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2405 = tonemap(_e2404);
            return F1Surface { _e2405, true };
"""
RET = "            return F1Surface { metal::float4(_e2389, 0.0), false };\n"
END = "        }\n"
OLD, NEW = KEEP + CUT + END, KEEP + RET + END
EXIT = """                                    if (valueF1.complete) { return valueF1.color; }
                                    c_23 = valueF1.color.xyz;
"""
TAIL = """    if (landing_1) {
        float _e3030 = gear_contact(s_22.p, g);
        contact_1 = _e3030;
    }
    metal::float3 _e3031 = c_23;
    metal::float3 _e3032 = n_27;
    float _e3033 = vis_3;
    float _e3038 = jet_1;
    float _e3039 = contact_1;
    metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);
    metal::float3 lit_9 = _e3040 * (1.0 - (0.18 * (base_5 ? 0.0 : s_22.occlusion.y)));
    metal::float3 _e3051 = fog(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap(_e3051);
    return _e3052;
}
"""
NULL = "\n// B/r2 null control: F text, separate library and PSO, same route as R2.\n"
sha = lambda b: hashlib.sha256(b).hexdigest()

def once(s, a):
    assert s.count(a) == 1, (s.count(a), a[:90]); return s.index(a)

def body(s, head):
    a = once(s, head); return a, s.index("\n}\n", a) + 3

def leave(s, i):
    """Walk out of nested if/else blocks. Only braces and skipped else arms may follow."""
    levels = 0
    while True:
        while s[i].isspace(): i += 1
        if s[i] != "}": return i, levels
        i += 1; levels += 1
        while (m := re.compile(r"\s*else\s*(if\s*\([^\n]*\)\s*)?\{").match(s, i)):
            d, i = 1, m.end()
            while d: d += (s[i] == "{") - (s[i] == "}"); i += 1

def contract(f):
    """Everything the shared tail relies on, read from the pinned text."""
    a, b = body(f, "inline metal::float4 f1_landscape(\n"); q = f[a:b]
    at = once(q, EXIT) + len(EXIT); end, levels = leave(q, at)
    assert q[end:] == TAIL.lstrip(), "something runs between the F1 exit and the tail"
    assert f.count("= f1_forward(") == 1 and "if (s_22.part == 3.5) {\n" in q[:at]
    # part 3.5: base_5 and landing_1 are false, so jet_1 and contact_1 stay 1.
    assert "bool base_5 = s_22.part < 0.5;" in q
    assert "bool landing_1 = (((airport_2 && (base_5 || ((s_22.part == 1.0) && (_e99 > 0.9)))) && (_e108 < 0.5)) && (_e115 > 0.9)) && (_e122 < 12.0);" in q
    assert re.findall(r"\bjet_1 = ([^;]+);", q) == ["1.0", "_e128"] and "if (landing_1) {\n            jet_1 = _e128;" in q
    assert re.findall(r"\bcontact_1 = ([^;]+);", q) == ["1.0", "_e3030"]
    a, b = body(f, "metal::float3 land_radiance(\n")
    assert "ground_radiance(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0, 1.0, g, height_tex);" in f[a:b]
    a, b = body(f, "metal::float3 ground_radiance(\n"); r = f[a:b]
    assert len(re.findall(r"\btransfer\b", r)) == 2 and "if (part_1 == 0.0) {\n        metal::float3 _e47 = ambient;\n        ambient = _e47 + transfer;" in r
    # Moving light, fog and tone mapping across a branch is safe for derivatives:
    # nothing they call takes a screen derivative or an implicit mip level.
    seen, todo = set(), ["ground_radiance", "fog", "tonemap"]
    while todo:
        k = todo.pop()
        if k in seen: continue
        seen.add(k); m = re.search(r"(?m)^[\w:]+ %s\(\n" % k, f); r = f[m.start():f.index("\n}\n", m.start())]
        assert not re.search(r"dfd[xy]|fwidth|sample_compare|gather", r), k
        assert all("metal::level(" in x for x in r.split("\n") if ".sample(" in x), k
        todo += [c for c in set(re.findall(r"(?<![:.\w])(\w+)\(", r)) if re.search(r"(?m)^[\w:]+ %s\(\n" % c, f)]
    assert "    f_2.part = 3.5;\n    Surface _e4 = f_2;\n    metal::float4 _e5 = f1_landscape(_e4," in f
    return levels

def transform(f, lib):
    assert sha(f.encode()) == PIN[lib], lib
    contract(f); once(f, OLD)
    a, b = body(f, "inline F1Surface f1_forward(\n"); old = f[a:b]; once(old, OLD)
    new = old.replace(OLD, NEW); g = f[:a] + new + f[b:]
    assert g.replace(NEW, OLD) == f and g[:a] == f[:a] and g[a + len(new):] == f[b:]
    for call, n in {"land_radiance(": -1, "fog(": -1, "tonemap(": -1, "wall_finish(": 0, "facade_glass(": 0,
                    "kovik_surface(": 0, "district_paving(": 0, "street_contact(": 0}.items():
        assert new.count(call) - old.count(call) == n, call
    contract(g)
    return g

def main():
    check, rep = "--check" in sys.argv, {}
    def put(rel, text):
        p, b = H / rel, text.encode()
        if check: assert p.read_bytes() == b, rel
        else: p.parent.mkdir(exist_ok=True); p.write_bytes(b)
        return sha(b)
    for lib, want in PIN.items():
        f = (F / f"{lib}.metal").read_text(); g = transform(f, lib)
        d = "".join(difflib.unified_diff(f.splitlines(1), g.splitlines(1), f"F/{lib}.metal", f"R2/{lib}.metal"))
        rep[lib] = dict(F=want, R2=put(f"{lib}.metal", g), diff=put(f"{lib}.diff", d), null=put(f"null/{lib}.metal", f + NULL))
    put("variant.json", json.dumps({"entry": "facade_fs", "fc": None, "route": "all"}) + "\n")
    put("hashes.json", json.dumps(rep, indent=1) + "\n")
    print("checked" if check else "written", json.dumps(rep, indent=1))

if __name__ == "__main__": main()
