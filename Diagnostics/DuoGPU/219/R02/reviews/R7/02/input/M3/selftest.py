"""02/M3 R7 CPU self-test. python3 -B selftest.py  (exit 0 = all pass)

1. Reference model A (scene_ray shade-in-place, aircraft shaded per improving
   part) vs M3 R2 (pick {d,id,kind}, shade once). All distances, gates and
   bounds go through FP32 rounding (N02-R1-15). Aircraft: 3 parts, later part
   wins ties, flap gate. reflectedHit: opaque first hit is an arbitrary
   coplanar candidate (deterministic per ray), then the +-0.002 m refinement.
   Compares final Bounce, the full ordered resolve-query log and arguments,
   shading count (<= 1) and winner identity, record fields.
2. Transform guards: off verifies, idempotent inject, F5/G3 composition,
   apply never writes.
3. Checker negatives incl. N02-R1-01 bypasses.
4. diag adapter: G3 lib, G1 lib (A only), field mapping, compare CLI.
No GPU, no compiler. GPU fast-math contraction is NOT modelled.
"""
import importlib.util
import json
import math
import os
import random
import struct
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import patch as P  # noqa: E402
import check_msl as C  # noqa: E402
import diag as DG  # noqa: E402

D = Path(os.environ["D"])
A1 = D / "baseline" / "A1"


def F32(x):
    return struct.unpack("f", struct.pack("f", x))[0]


def up32(x):
    b = struct.unpack("I", struct.pack("f", x))[0]
    return struct.unpack("f", struct.pack("I", b + 1))[0]


def down32(x):
    b = struct.unpack("I", struct.pack("f", x))[0]
    return struct.unpack("f", struct.pack("I", b - 1))[0]


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return F32(t * t * (3.0 - 2.0 * t))


def mix(a, b, t):
    return F32(a * (1.0 - t) + b * t)


class World:
    def __init__(self, case):
        self.c, self.log, self.shades = case, [], []

    def air_test(self, part, best_d, flap):
        self.log.append(("airHit", part, best_d))
        if flap > 0.5 and part > 0:
            return None
        d = self.c.get("air", {}).get(part)
        if d is None or not (d <= best_d):
            return None
        return (F32(d), float(100 + part))

    def reflectedHit(self, bound, bias):
        self.log.append(("reflectedHit", bound, bias))
        bias = F32(bias)  # N02-R5-01: MSL 0.11f literal, FP32 interval arithmetic
        hi = max(bound, F32(bias + F32(0.001)))
        cand = [(F32(d), i) for d, i in self.c.get("city", []) if bias <= F32(d) <= hi]
        if not cand:
            return (bound, -1.0)
        d0 = min(d for d, _ in cand)
        tied = sorted(i for d, i in cand if d == d0)
        first = (d0, tied[hash((bound, tuple(tied))) % len(tied)])  # opaque: any coplanar face
        win = min(((d, i) for d, i in cand if F32(first[0] - F32(0.002)) <= d <= F32(first[0] + F32(0.002))),
                  key=lambda x: (x[0], x[1]))
        return (win[0], float(win[1]))

    def material_w(self, idx):
        self.log.append(("material", idx))
        return self.c.get("mat", {}).get(int(idx), 1.0)

    def reliefHit(self, bound, bias):
        self.log.append(("reliefHit", bound, bias))
        bias = F32(bias)
        hi = max(bound, F32(bias + F32(0.001)))
        cand = [(F32(d), float(i)) for d, i in self.c.get("relief", []) if bias <= F32(d) <= hi]
        return min(cand) if cand else (bound, -1.0)

    def shade(self, what, *key):
        self.shades.append((what,) + key)
        return (what,) + key


def ext_of(atm):
    return F32(3.912 / max(1.0, atm)) if atm > 0.0 else 0.000035


def shore(p, t, r, water):
    # FP32 inputs and the MSL 0.26f literal (N02-R5-05 / J02-R5-02 item 3).
    py = F32(p[1])
    return (not water) or F32(py + F32(F32(t) * F32(r[1]))) > F32(py + F32(0.26))


def scene_ray_A(w, p, r, fp, dist, water, g):
    hit = (12600.0, None, 0.0)
    if g["optics"] < 0.5:
        return hit
    if g["canopy"] < 0.5 and not g.get("far_plane"):
        for part in range(3):
            a = w.air_test(part, hit[0], g["flap"])
            if a is not None:
                hit = (a[0], w.shade("air", part, a[0], a[1]), 1.0)
    reach = mix(500.0, 1100.0, 1.0 - smoothstep(650.0, 2450.0, dist))
    if (not water) or abs(p[2]) < 7750.0:
        limit = min(reach, hit[0])
        q = w.reflectedHit(limit, 0.11)
        c = (limit, None)
        if not (q[1] < 0.0):
            if not (w.material_w(q[1]) < 0.5):
                c = (q[0], q[1])
        if c[0] < limit:
            hit = (c[0], w.shade("city", c[0], c[1]), 1.0 - smoothstep(F32(0.8 * reach), reach, c[0]))
    if (r[1] <= 0.78) and ((not water) or r[1] > 0.0) and hit[0] > 6.0:
        t = w.reliefHit(hit[0], 6.0)
        if t[1] >= 0.0 and shore(p, t[0], r, water):
            hit = (t[0], w.shade("terrain", t[0], t[1]), 1.0 - smoothstep(8200.0, 12600.0, t[0]))
    return (hit[0], hit[1], F32(hit[2] * math.exp(-hit[0] * ext_of(g["atm"]))))


def m3_hit(w, p, r, fp, dist, water, g, defer_air=False):
    """Default: A's flying() untouched (shades in place). defer_air: R2 draft."""
    h = (12600.0, -1.0, 0, 0.0, None)
    if g["optics"] < 0.5:
        return (12600.0, -1.0, 6, 0.0, None)
    if g["canopy"] < 0.5 and not g.get("far_plane"):
        for part in range(3):
            a = w.air_test(part, h[0], g["flap"])
            if a is not None:
                if defer_air:
                    h = (a[0], a[1], part + 1, 1.0, None)
                else:
                    h = (a[0], -1.0, 1, 1.0, w.shade("air", part, a[0], a[1]))
    reach = mix(500.0, 1100.0, 1.0 - smoothstep(650.0, 2450.0, dist))
    if (not water) or abs(p[2]) < 7750.0:
        limit = min(reach, h[0])
        q = w.reflectedHit(limit, 0.11)
        if not (q[1] < 0.0):
            if not (w.material_w(q[1]) < 0.5) and q[0] < limit:
                h = (q[0], q[1], 4, 1.0 - smoothstep(F32(0.8 * reach), reach, q[0]), None)
    if (r[1] <= 0.78) and ((not water) or r[1] > 0.0) and h[0] > 6.0:
        t = w.reliefHit(h[0], 6.0)
        if t[1] >= 0.0 and shore(p, t[0], r, water):
            h = (t[0], t[1], 5, h[3], None)
    return h


def m3_shade(w, p, r, fp, dist, water, g, h, defer_air=False):
    d, idx, kind, weight, air = h
    hit = (12600.0, None, 0.0)
    if kind == 6:
        return hit
    if kind == 5:
        hit = (d, w.shade("terrain", d, idx), 1.0 - smoothstep(8200.0, 12600.0, d))
    elif kind == 4:
        w.log.append(("@shade",))
        w.material_w(idx)
        hit = (d, w.shade("city", d, idx), weight)
    elif kind >= 1 and defer_air:
        hit = (d, w.shade("air", kind - 1, d, idx), 1.0)
    elif kind == 1:
        hit = (d, air, weight)
    return (hit[0], hit[1], F32(hit[2] * math.exp(-hit[0] * ext_of(g["atm"]))))


def run_case(case, defer_air=False):
    p = case.get("p", (0.0, 10.0, 0.0))
    r = case.get("r", (0.6, 0.3, 0.74))
    fp, dist, water = case.get("fp", 0.7), case.get("dist", 900.0), case.get("water", False)
    g = dict(optics=case.get("optics", 1.0), canopy=case.get("canopy", 0.0),
             atm=case.get("atm", 0.0), flap=case.get("flap", 0.0))
    wa, wm = World(case), World(case)
    a = scene_ray_A(wa, p, r, fp, dist, water, g)
    h = m3_hit(wm, p, r, fp, dist, water, g, defer_air)
    m = m3_shade(wm, p, r, fp, dist, water, g, h, defer_air)
    errs = []
    if a != m:
        errs.append(f"result A={a} M3={m}")
    cut = wm.log.index(("@shade",)) if ("@shade",) in wm.log else len(wm.log)
    if wa.log != wm.log[:cut]:
        errs.append(f"resolve log A={wa.log} M3={wm.log[:cut]}")
    if wm.log[cut + 1:] not in ([], [("material", h[1])]):
        errs.append(f"shade-stage reads {wm.log[cut + 1:]}")
    deferred = [x for x in wm.shades if defer_air or x[0] != "air"]
    if len(deferred) > 1:
        errs.append(f"M3 shaded {len(deferred)} deferred winners")
    if wa.shades and (not wm.shades or wm.shades[-1] != wa.shades[-1]):
        errs.append("M3 shaded a different winner")
    if h[2] in ((1, 2, 3, 4, 5) if defer_air else (4, 5)) and h[1] < 0:
        errs.append("winner without primitive ID")
    return errs, max(0, len(wa.shades) - len(wm.shades)), h


EDGE = [
    dict(name="sky"),
    dict(name="optics off", optics=0.0, city=[(50.0, 3)]),
    dict(name="canopy set skips aircraft", canopy=1.0, air={0: 10.0}),
    dict(name="aircraft part 0 only", air={0: 12.0}),
    dict(name="aircraft parts tie: later part wins", air={0: 9.0, 1: 9.0, 2: 9.0}),
    dict(name="aircraft parts improve 2>1>0", air={0: 11.0, 1: 10.0, 2: 9.5}),
    dict(name="flap gate drops parts 1,2", flap=1.0, air={0: 11.0, 1: 3.0, 2: 2.0}),
    dict(name="aircraft behind city", air={0: 80.0}, city=[(40.0, 2)]),
    dict(name="aircraft in front of city", air={1: 20.0}, city=[(40.0, 2)]),
    dict(name="city then terrain wins", city=[(300.0, 5)], relief=[(120.0, 9)]),
    dict(name="terrain behind city", city=[(100.0, 5)], relief=[(400.0, 9)]),
    dict(name="coplanar equal distance lowest ID, opaque picks any", city=[(70.0, 8), (70.0, 4), (70.0, 6)]),
    dict(name="coplanar +0.0015 nearer wins", city=[(70.0015, 1), (70.0, 8)]),
    dict(name="nearest invalid material -> miss", city=[(60.0, 3), (90.0, 4)], mat={3: 0.0}),
    dict(name="city d == limit is a miss", dist=3000.0, city=[(500.0, 2)]),
    dict(name="city just below limit", dist=3000.0, city=[(down32(500.0), 2)]),
    dict(name="limit < bias+0.001", air={0: 0.105}, city=[(0.1105, 1)]),
    dict(name="terrain exactly 6.0", air={0: 6.0}, relief=[(6.0, 1)]),
    dict(name="terrain bound just above 6", air={0: up32(6.0)}, relief=[(6.0005, 1)]),
    dict(name="6.001 near object", city=[(6.001, 3)], relief=[(6.0005, 1)]),
    dict(name="r.y = 0.78 boundary", r=(0.3, 0.78, 0.55), relief=[(30.0, 1)]),
    dict(name="r.y just above 0.78", r=(0.3, up32(0.78), 0.55), relief=[(30.0, 1)]),
    dict(name="water r.y = 0", water=True, r=(0.8, 0.0, 0.6), relief=[(30.0, 1)]),
    dict(name="water shore exactly 0.26", water=True, p=(0.0, 0.0, 0.0), r=(0.0, 0.026, 1.0), relief=[(10.0, 1)]),
    dict(name="water shore large y FP32", water=True, p=(0.0, 1800.0, 0.0), r=(0.0, 0.026, 1.0), relief=[(10.0, 1)]),
    dict(name="water |z| = 7750", water=True, p=(0.0, 1.0, 7750.0), city=[(40.0, 2)]),
    dict(name="water |z| < 7750", water=True, p=(0.0, 1.0, -7749.9), r=(0.1, 0.2, 0.97), city=[(40.0, 2)], relief=[(20.0, 4)]),
    dict(name="extinction", atm=900.0, city=[(200.0, 3)]),
    dict(name="far terrain fade", r=(0.99, 0.01, 0.1), relief=[(12000.0, 1)]),
    dict(name="removed building -> terrain behind", city=[], relief=[(150.0, 2)]),
]


def model_tests():
    bad, wasted, kinds = 0, 0, {}
    for c in EDGE:
        errs2, _, _ = run_case(c, True)
        for e in errs2:
            bad += 1
            print("FAIL edge (defer_air model)", c["name"], e)
        errs, w, h = run_case(c)
        wasted += w
        kinds[h[2]] = kinds.get(h[2], 0) + 1
        for e in errs:
            bad += 1
            print("FAIL edge", c["name"], e)
    rng = random.Random(219)
    n = 20000
    for _ in range(n):
        base = F32(rng.uniform(0.0, 1300.0))
        c = dict(water=rng.random() < 0.5, optics=0.0 if rng.random() < 0.03 else 1.0,
                 canopy=1.0 if rng.random() < 0.3 else 0.0, flap=1.0 if rng.random() < 0.2 else 0.0,
                 atm=rng.choice([0.0, 0.0, 300.0, 4000.0]), dist=rng.uniform(1.0, 3900.0))
        c["r"] = (rng.uniform(-1, 1), rng.choice([rng.uniform(-0.3, 0.9), 0.0, 0.78, up32(0.78)]), rng.uniform(-1, 1))
        c["p"] = (0.0, rng.choice([rng.uniform(-2, 40), 1800.0]), rng.choice([0.0, 7750.0, -7749.99, rng.uniform(-9000, 9000)]))
        if rng.random() < 0.4:
            c["air"] = {k: rng.choice([rng.uniform(0.0, 60.0), 6.0, 9.0, base]) for k in range(3) if rng.random() < 0.6}
        c["city"] = [(rng.choice([base, F32(base + rng.choice([0.0, 0.001, 0.0019, 0.0021])), up32(base), rng.uniform(0, 1300)]),
                      rng.randrange(0, 40)) for _ in range(rng.randrange(0, 5))]
        c["mat"] = {i: rng.choice([1.0, 1.0, 0.0]) for i in range(40)}
        c["relief"] = [(rng.choice([rng.uniform(0, 13000), 6.0, up32(6.0), 6.001, base]), rng.randrange(0, 9))
                       for _ in range(rng.randrange(0, 3))]
        errs, w, h = run_case(c)
        errs += run_case(c, True)[0]
        wasted += w
        kinds[h[2]] = kinds.get(h[2], 0) + 1
        if errs:
            bad += 1
            if bad < 8:
                print("FAIL fuzz", c, errs[0])
    print(f"model: {len(EDGE)} edge + {n} fuzz (FP32), failures={bad}, discarded A shades avoided={wasted}, kinds={dict(sorted(kinds.items()))}")
    return bad == 0


def raises(fn, what):
    try:
        fn()
    except ValueError:
        return True
    print("FAIL guard did not raise:", what)
    return False


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def guard_tests():
    ok = True
    for name in P.NAMES:
        s = (A1 / name).read_text()
        ok &= P.transform(s, "off") == s
        dirty = s.replace("p_20.y + 0.26", "p_20.y + 0.25", 1)
        ok &= raises(lambda: P.transform(dirty, "off"), f"off dirty {name}")
        ok &= raises(lambda: P.transform(dirty, "on"), f"on dirty {name}")
        ok &= raises(lambda: P.transform(s, "bogus"), f"mode {name}")
        on = P.transform(s, "on")
        ok &= raises(lambda: P.transform(on, "on"), f"re-entry {name}")
        ok &= P.inject(on) == on                              # N02-R1-07 idempotent after on
        sp = P.transform(s, "split")
        ok &= P.inject(sp) == sp
        ok &= raises(lambda: P.inject(sp, "f3_building_light"), f"different block {name}")
        ok &= raises(lambda: P.inject(sp.replace(P.END, "", 1)), f"partial {name}")
        f5 = s.replace("(1.0 - metal::smoothstep(2350.0, 3900.0, dist_4))", "(1.0 - metal::smoothstep(2350.0, 3901.0, dist_4))", 1)
        ok &= P.BEGIN in P.inject(f5)                         # F5 edited water_radiance: still composes
        for mode in ("split", "on", "sea"):
            out = P.transform(s, mode)
            for head in ("metal::float3 city_reflection", "Bounce scene_ray", "Bounce flying"):
                ok &= P.function(out, head) == P.function(s, head)
            ok &= P.block(s) in out
    for name in ("apple.metal", "post.metal"):
        s = (A1 / name).read_text()
        for mode in P.MODES:
            ok &= P.transform(s, mode) == s
    ok &= raises(lambda: P.apply(Path("/tmp")), "apply outside")
    ok &= P.apply(D / "work" / "app") == []
    g3 = D / "jobs/02/R1/G3/patch.py"
    s = (A1 / "hardware.metal").read_text()
    G3 = load("g3patch", g3)
    ok &= P.BEGIN in P.inject(G3.transform(s, "on"))
    print("guards:", "PASS" if ok else "FAIL")
    return ok


def checker_negatives():
    s = (A1 / "hardware.metal").read_text()
    on = P.transform(s, "on")
    ok = True
    evil = "\nvoid evil_write(device float* bad, device type_15 const& ok) { bad[0] = 1.0f; }\n"
    cases = {
        "coplanar window widened": (on.replace("hit.distance - 0.002f", "hit.distance - 0.003f", 1), ("water_radiance",), ()),
        "unallowed glass edit": (on.replace("dist_15 >= 3200.0", "dist_15 >= 3100.0", 1), ("water_radiance",), ()),
        "M3 block tampered": (on.replace("(p_20.y + 0.26)))) {\n            // reliefHit", "(p_20.y + 0.25)))) {\n            // reliefHit", 1), ("water_radiance",), ()),
        "new binding": (on.replace("    M3SceneHit h\n) {", "    M3SceneHit h,\n    device float* spill [[buffer(9)]]\n) {", 1), ("water_radiance",), ()),
        "writable device hidden by later const (N02-R1-01)": (on + evil, ("water_radiance",), ("evil_write",)),
        "const device but writable other": (on + "\nvoid w2(const device float* a, device float& b) { b = a[0]; }\n", ("water_radiance",), ("w2",)),
        "water edit without allow": (on, (), ()),
        "allowed reflectedHit drops lowest-ID tie rule (M4)": (on.replace("(distance == closest && candidate < index)", "(distance == closest && candidate > index)", 1), ("water_radiance", "reflectedHit"), ()),
    }
    cases["device T* const p (N02-R2-02)"] = (on + "\nvoid evil_const_ptr(device float* const p) { p[0] = 1.0f; }\n", ("water_radiance",), ("evil_const_ptr",))
    bad_rh = on
    for rule, repl in zip(C._COPLANAR, ("hit.distance", "hit.distance", "(distance < closest)", ";")):
        bad_rh = bad_rh.replace(rule, repl, 1)
    cases["allowed reflectedHit with all coplanar rules removed (N02-R2-01)"] = (bad_rh, ("water_radiance", "reflectedHit"), ())
    expect = {
        "allowed reflectedHit drops lowest-ID tie rule (M4)": "reflectedHit lost coplanar rule",
        "allowed reflectedHit with all coplanar rules removed (N02-R2-01)": "reflectedHit lost coplanar rule",
        "device T* const p (N02-R2-02)": "writable device",
        "writable device hidden by later const (N02-R1-01)": "writable device",
        "const device but writable other": "writable device",
        "new binding": "[[...]]",
    }
    for label, (txt, allow, add) in cases.items():
        if txt == on and allow:
            print("FAIL negative fixture did not apply:", label)
            ok = False
            continue
        errs, _ = C.check(s, txt, allow, add, True)
        if not errs or (label in expect and not any(expect[label] in e for e in errs)):
            print("FAIL checker accepted or wrong reason:", label, errs)
            ok = False
    names = [k for k, _ in C.items(s)]
    if "reflectedHit" not in names or "__attribute__" in names:
        print("FAIL _name() still mis-parses reflectedHit")
        ok = False
    G1 = load("g1r1", D / "jobs/02/R1/G1/patch.py")
    errs, _ = C.check(s, G1.transform(s, "on"), ("reflectedHit", "city_query", "city_ray", "scene_ray", "water_radiance",
                      "city_reflection", "facade_glass", "district_paving", "kovik_surface", "night_scene", "hills",
                      "landscape", "#", ), ("GP219", "gp219_pack"), False)
    if any("lost coplanar" in e for e in errs):
        print("FAIL legit G1 GP219 counters flagged as coplanar loss", errs)
        ok = False
    errs, _ = C.check(s, on, ("water_radiance",), (), True)
    ok &= not errs
    f3 = P.inject(s, "f3_building_light").replace(P.END, P.END, 1)
    f3 = f3.replace("\nCityHit surface_hit(", "\nmetal::float3 f3_building_light(int x) { return metal::float3(0.0); }\n\nCityHit surface_hit(", 1)
    errs, _ = C.check(s, f3, (), ("f3_building_light",), True)
    if errs:
        print("FAIL --m3 --add f3_building_light rejected:", errs)
        ok = False
    print("checker negatives:", "PASS" if ok else "FAIL")
    return ok


def diag_tests():
    """N02-R3-04: commit replaced (duplicate rule kept), no aircraft re-pick,
    GC3-only, retired parents and their manifests refused."""
    ok = True
    N3 = D / "jobs/02/R3/G3"
    sys.path.insert(0, str(N3))
    PR = load("gc3probe", N3 / "probe.py")
    GI = load("gi_inplace", D / "jobs/02/R2/G3/inplace.py")
    G3 = load("g3r2", D / "jobs/02/R2/G3/patch.py")
    man = json.loads((N3 / "gc3.json").read_text())
    add = ("M3SceneHit", "m3_scene_hit", "m3_scene_shade", "m3_scene_ray", "m3_land", "m3_a_candidate")
    for idx, name in enumerate(P.NAMES, 1):
        src = (A1 / name).read_text()
        for pay, key in (("M5-ID", "A-E"), ("G3-MAT", "A-C")):
            g = PR.diagnostic(src, "A", pay)
            ok &= sha256(g.encode()).hexdigest() == man[key][str(idx)]
            o = DG.m3_plane(g, src, pay, N3 / "gc3.json")
            ok &= not C.check(g, o, ("city_reflection",), add, False)[0]
            entry = P.function(o, "metal::float3 city_reflection")
            ok &= entry.count("g3_commit(") == 1 and "obs = G3Observation" not in entry
            ok &= "g3_commit(obs, m3_a_candidate(winner, " in entry
            ok &= "m3_flying" not in o and "m3_air_test" not in o
            cand = P.function(o, "G3Candidate m3_a_candidate")
            ok &= "vehiclePaint(" not in cand and "inRange ? material(" in cand
            ok &= "as_type<uint>(parent.distance) == as_type<uint>(h.d)" in cand
    s = (A1 / "hardware.metal").read_text()
    gi = GI.diagnostic(s, "A", "M5-ID")
    ok &= raises(lambda: DG.m3_plane(gi, s, "M5-ID", D / "jobs/02/R2/G3/gi.json"), "GI with own manifest (no old entry)")
    ok &= raises(lambda: DG.m3_plane(gi, s, "M5-ID", N3 / "gc3.json"), "GI under GC3")
    ok &= raises(lambda: DG.m3_plane(G3.diagnostic(s, "A", "M5-ID"), s, "M5-ID", D / "jobs/02/R2/G3/g3.json"), "old G")
    g = PR.diagnostic(s, "A", "M5-ID")
    o = DG.m3_plane(g, s, "M5-ID", N3 / "gc3.json")
    ok &= raises(lambda: DG.m3_plane(o, s, "M5-ID", N3 / "gc3.json"), "double apply")
    ok &= raises(lambda: DG.m3_plane(g, s, "G3-MAT", N3 / "gc3.json"), "payload mismatch")
    print("diag:", "PASS" if ok else "FAIL")
    return bool(ok)


def api_tests():
    """Locked public entry points + R2 96e544bd inheritance + valid_fn hook."""
    import inspect
    ok = True
    for name, sig in P.PUBLIC.items():
        got = str(inspect.signature(getattr(P, name)))
        if got != sig:
            print("FAIL API drift", name, got)
            ok = False
    R2 = load("m3r2core", D / "jobs/02/R2/M3/patch.py")
    ok &= sha256((D / "jobs/02/R2/M3/patch.py").read_bytes()).hexdigest().startswith("96e544bd")
    for name in P.NAMES:
        s = (A1 / name).read_text()
        ok &= P.block(s) == R2.block(s)
        for mode in P.MODES:
            ok &= P.transform(s, mode) == R2.transform(s, mode)
    s = (A1 / "hardware.metal").read_text()
    helper = ("\ninline bool m3_test_valid(float id, device type_15 const& surfaceColors, "
              "constant _mslBufferSizes& _buffer_sizes) { return !(material(id, surfaceColors, _buffer_sizes).w < 0.5); }\n")
    t = s.replace("\nBounce scene_ray(\n", helper + "\nBounce scene_ray(\n", 1)
    o = P.inject(t, valid_fn="m3_test_valid")
    ok &= o.count("if (m3_test_valid(_e39.y, surfaceColors, _buffer_sizes) && (_e39.x < limit_6)) {") == 1
    ok &= P.inject(o, valid_fn="m3_test_valid") == o
    ok &= raises(lambda: P.inject(s, valid_fn="m3_test_valid"), "valid_fn missing")
    ok &= raises(lambda: P.inject(o), "default block over valid_fn block")
    ok &= raises(lambda: P.block(s, defer_air=True, valid_fn="m3_test_valid"), "valid_fn with defer_air")
    errs, _ = C.check(s, o, (), ("m3_test_valid",), True, "m3_test_valid")
    ok &= not errs or print("FAIL --m3-valid", errs)
    errs, _ = C.check(s, o, (), ("m3_test_valid",), True)
    ok &= bool(errs)
    print("api:", "PASS" if ok else "FAIL")
    return bool(ok)


def r4_checker_tests():
    """N02-R3-02 / -03 / -06 reviewer counterexamples, exact reasons asserted."""
    ok = True
    hw = (A1 / "hardware.metal").read_text()
    rh = P.function(hw, "__attribute__((noinline)) metal::float2 reflectedHit")
    body = rh
    for rule in ("    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);",
                 "    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);",
                 "    params.force_opacity(forced_opacity::non_opaque);"):
        body = body.replace(rule, "//" + rule, 1)
    body = body.replace("        if (distance < closest || (distance == closest && candidate < index)) {",
                        "        if (true) { // (distance < closest || (distance == closest && candidate < index))", 1)
    body = body.replace("    auto hit = opaque.intersect(r, nativeScene);\n",
                        "    auto hit = opaque.intersect(r, nativeScene);\n    return metal::float2(hit.distance, float(hit.primitive_id));\n", 1)
    disguise = hw.replace(rh, body, 1)
    early = hw.replace(rh, rh.replace("    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);",
                                      "    return metal::float2(hit.distance, float(hit.primitive_id));\n    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);", 1), 1)
    for label, txt in (("comment disguise + early return", disguise), ("early return only", early)):
        errs, _ = C.check(hw, txt, ("reflectedHit",), (), False)
        need = ("returns (expected 2", "verbatim restoration")
        if not all(any(n in e for e in errs) for n in need):
            print("FAIL N02-R3-02", label, errs)
            ok = False
    evil = hw + "\nvoid evil_write(device float const* p) { const auto w = const_cast<device float*>(p); w[0] = 1.0f; }\n"
    errs, _ = C.check(hw, evil, (), ("evil_write",), False)
    ok &= any("writable device" in e for e in errs) or print("FAIL cast new", errs)
    cr = P.function(hw, "metal::float3 city_reflection")
    mod = hw.replace(cr, cr.replace("    metal::float3 o_3 =", "    device float* w = const_cast<device float*>(&surfaceColors[0].x); w[0] = 0.0f;\n    metal::float3 o_3 =", 1), 1)
    errs, _ = C.check(hw, mod, ("city_reflection",), (), False)
    ok &= any("adds writable device" in e for e in errs) or print("FAIL cast allowed", errs)
    reinterp = hw + "\nfloat r4(device float const* p) { return reinterpret_cast<device float*>(const_cast<device float*>(p))[0]; }\n"
    ok &= any("writable device" in e for e in C.check(hw, reinterp, (), ("r4",), False)[0])
    blk = P.block(hw, valid_fn="foo")
    fn = P.function(hw, "Bounce scene_ray")
    at = hw.index(fn) + len(fn) + 1
    hf = hw[:at] + "\n" + blk + hw[at:]
    errs, _ = C.check(hw, hf, (), (), True, "foo")
    ok &= any("not listed in --add" in e for e in errs) and any("not defined exactly once" in e for e in errs)
    # order: block placed after water_radiance is refused
    on = P.transform(hw, "on")
    b0, b1 = on.index(P.BEGIN), on.index(P.END) + len(P.END) + 1
    block_txt = on[b0 - 1:b1]
    moved = on[:b0 - 1] + on[b1:]
    w = moved.index("\nmetal::float3 city_reflection(\n")
    moved = moved[:w] + block_txt + moved[w:]
    errs, _ = C.check(hw, moved, ("water_radiance",), (), True)
    ok &= any("not between scene_ray and water_radiance" in e or "used before the block" in e for e in errs) or print("FAIL order", errs)
    ok &= not C.check(hw, on, ("water_radiance",), (), True)[0]
    print("r4 checker:", "PASS" if ok else "FAIL")
    return bool(ok)


def j02_r3_03_eval():
    """J02-R3-03 (deferred): evaluate only, on the CPU model. Sub-mechanism A
    (d < limit before the validity read) and B (carry the raw material from
    the hit stage, no second read). Not implemented in MSL."""
    rng = random.Random(2203)
    diffs, reads_a, reads_m3, reads_rmd, n = 0, 0, 0, 0, 20000
    for _ in range(n):
        base = F32(rng.uniform(0.0, 1300.0))
        c = dict(water=rng.random() < 0.5, dist=rng.uniform(1.0, 3900.0), canopy=1.0 if rng.random() < 0.3 else 0.0,
                 r=(rng.uniform(-1, 1), rng.uniform(-0.3, 0.9), rng.uniform(-1, 1)),
                 p=(0.0, rng.uniform(-2, 40), rng.uniform(-9000, 9000)),
                 air={0: rng.uniform(0, 60)} if rng.random() < 0.3 else {},
                 city=[(rng.choice([base, up32(base), rng.uniform(0, 1300)]), rng.randrange(40)) for _ in range(rng.randrange(0, 4))],
                 mat={i: rng.choice([1.0, 1.0, 0.0]) for i in range(40)},
                 relief=[(rng.choice([rng.uniform(0, 13000), 6.0, base]), rng.randrange(9)) for _ in range(rng.randrange(0, 3))])
        g = dict(optics=1.0, canopy=c["canopy"], atm=0.0, flap=0.0)
        wa, wm = World(c), World(c)
        a = scene_ray_A(wa, c["p"], c["r"], 0.7, c["dist"], c["water"], g)
        h = m3_hit(wm, c["p"], c["r"], 0.7, c["dist"], c["water"], g)
        m3_shade(wm, c["p"], c["r"], 0.7, c["dist"], c["water"], g, h)
        reads_a += sum(1 for e in wa.log if e[0] == "material")
        reads_m3 += sum(1 for e in wm.log if e[0] == "material")
        # RMD: validity read only when d < limit; winner reuses the carried value.
        wr = World(c)
        hh = (12600.0, -1.0, 0)
        if g["canopy"] < 0.5:
            for part in range(3):
                q = wr.air_test(part, hh[0], 0.0)
                if q is not None:
                    hh = (q[0], -1.0, 1)
        reach = mix(500.0, 1100.0, 1.0 - smoothstep(650.0, 2450.0, c["dist"]))
        if (not c["water"]) or abs(c["p"][2]) < 7750.0:
            limit = min(reach, hh[0])
            q = wr.reflectedHit(limit, 0.11)
            if not (q[1] < 0.0) and q[0] < limit and not (wr.material_w(q[1]) < 0.5):
                hh = (q[0], q[1], 4)
        if (c["r"][1] <= 0.78) and ((not c["water"]) or c["r"][1] > 0.0) and hh[0] > 6.0:
            t = wr.reliefHit(hh[0], 6.0)
            if t[1] >= 0.0 and shore(c["p"], t[0], c["r"], c["water"]):
                hh = (t[0], t[1], 5)
        reads_rmd += sum(1 for e in wr.log if e[0] == "material")
        if (hh[0], hh[1] if hh[2] in (4, 5) else -1.0, hh[2]) != (h[0], h[1] if h[2] in (4, 5) else -1.0, h[2]):
            diffs += 1
        rq = [e for e in wr.log if e[0] != "material"]
        aq = [e for e in wa.log if e[0] != "material"]
        if rq != aq:
            diffs += 1
    print(f"J02-R3-03 eval (CPU model only): winner/order diffs={diffs}/{n}, material reads A={reads_a} M3={reads_m3} RMD={reads_rmd}")
    return diffs == 0


def msl_rule_tests():
    """MSL R2 public rules adapted to M3 (M4-R2-03/04, frozen production, derivatives)."""
    ok = True
    hw = (A1 / "hardware.metal").read_text()
    cd = (A1 / "clear_dusk.metal").read_text()
    on = P.transform(hw, "on")
    # frozen production: every derived library equals the frozen table
    for name in P.NAMES:
        src = (A1 / name).read_text()
        for mode in ("split", "on", "sea"):
            ok &= sha256(P.transform(src, mode).encode()).hexdigest() == P._PRODUCTION[mode][P._h(src)]
    saved = dict(P._PRODUCTION["on"])
    P._PRODUCTION["on"][P._h(hw)] = "0" * 64
    ok &= raises(lambda: P.transform(hw, "on"), "production mismatch")
    P._PRODUCTION["on"].update(saved)
    # period chain: clear_dusk scene_ray pasted into hardware / night is refused
    for name in ("hardware.metal", "night.metal"):
        src = (A1 / name).read_text()
        mixed = src.replace(P.function(src, "Bounce scene_ray"), P.function(cd, "Bounce scene_ray"))
        ok &= raises(lambda: P.inject(mixed), f"period mix {name}")
    hot = cd.replace(P.function(cd, "Bounce scene_ray"), P.function(hw, "Bounce scene_ray"))
    ok &= raises(lambda: P.inject(hot), "unfolded scene_ray in clear_dusk")
    # M4-R2-03 adapted: verbatim restoration of an allowed reflectedHit
    allow = ("water_radiance", "reflectedHit")
    bad = {
        "state update removed": on.replace("            closest = distance;\n            index = candidate;\n", "", 1),
        "early return before recheck": on.replace("    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);",
                                                  "    return metal::float2(hit.distance, float(hit.primitive_id));\n    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);", 1),
        "rule kept only in a comment": on.replace("    // Committing a hit could prune equal-distance candidates.",
                                                  "    // (distance < closest || (distance == closest && candidate < index))", 1)
                                         .replace("        if (distance < closest || (distance == closest && candidate < index)) {", "        if (distance < closest) {", 1),
    }
    for label, txt in bad.items():
        errs, _ = C.check(hw, txt, allow, (), True)
        if not any("verbatim restoration" in e or "lost coplanar" in e for e in errs):
            print("FAIL reflectedHit bypass accepted:", label, errs)
            ok = False
    G1 = load("g1r1b", D / "jobs/02/R1/G1/patch.py")
    g = G1.transform(hw, "on")
    ok &= not [e for e in C.check(hw, g, ("reflectedHit",), (), False)[0] if "reflectedHit" in e]
    evil = g.replace("    if (index != hit.primitive_id) gp.bits |= 1u << 14u;",
                     "    if (index != hit.primitive_id) gp.bits |= 1u << 14u; index = 0u;", 1)
    ok &= any("verbatim restoration" in e for e in C.check(hw, evil, ("reflectedHit",), (), False)[0])
    # derivatives / implicit LOD in added code
    for label, fn in (("dfdx", "metal::float3 m3_bad(metal::float3 p) { return metal::dfdx(p); }"),
                      ("implicit sample", "float m3_bad2(metal::texture2d<float, metal::access::sample> t, metal::sampler s) { return t.sample(s, metal::float2(0.0)).x; }")):
        errs, _ = C.check(hw, on + "\n" + fn + "\n", ("water_radiance",), ("m3_bad", "m3_bad2"), True)
        ok &= any("derivatives" in e or "implicit LOD" in e for e in errs) or print("FAIL", label, errs)
    errs, _ = C.check(hw, on + "\nfloat m3_ok(metal::texture2d<float, metal::access::sample> t, metal::sampler s) { return t.sample(s, metal::float2(0.0), metal::level(0.0)).x; }\n",
                      ("water_radiance",), ("m3_ok",), True)
    ok &= not errs or print("FAIL explicit level rejected", errs)
    print("msl rules:", "PASS" if ok else "FAIL")
    return bool(ok)


def j02_r4_01_tests():
    """J02-R4-01 offline derivation only (no MSL, frozen query order untouched)."""
    import j02_r4_01 as J
    ok = J.main() == 0
    print("j02-r4-01:", "PASS" if ok else "FAIL")
    return ok


def r6_diag_tests():
    """N02-R5-02: only approved diagnostic expressions are stripped."""
    ok = True
    good = ("    gp.bits |= 1u << 11u;", "        gp.candidates = metal::min(15u, gp.candidates + 1u);",
            "    if (index != hit.primitive_id) gp.bits |= 1u << 14u;", "    thread GP219& gp,")
    bad = ("    gp.bits |= ++index;", "        gp.candidates = metal::min(15u, query.next() ? 1u : 0u);",
           "    gp.bits |= index;", "    if (query.next()) gp.bits |= 1u;", "    if ((index = 0u) == 0u) gp.bits |= 1u;",
           "    gp.bits |= closest = 0.0f;", "    obs.tag = hit.distance;")
    ok &= all(C._diag_only(l) for l in good) and not any(C._diag_only(l) for l in bad)
    hw = (A1 / "hardware.metal").read_text()
    G1 = load("g1r1d", D / "jobs/02/R1/G1/patch.py")
    g = G1.transform(hw, "on")
    head = "__attribute__((noinline)) metal::float2 reflectedHit"
    ok &= C._restore(P.function(g, head)) == C._restore(P.function(hw, head))
    for label, inj in (("++index before return", ("    return metal::float2(closest, float(index));", "    gp.bits |= ++index;\n    return metal::float2(closest, float(index));")),
                       ("query.next() in diagnostic rhs", ("        uint candidate = query.get_candidate_primitive_id();", "        uint candidate = query.get_candidate_primitive_id();\n        gp.candidates = metal::min(15u, query.next() ? 1u : 0u);"))):
        evil = g.replace(inj[0], inj[1], 1)
        errs = [e for e in C.check(hw, evil, ("reflectedHit",), (), False)[0] if "verbatim restoration" in e]
        ok &= bool(errs) or print("FAIL", label)
    print("r6 diag strip:", "PASS" if ok else "FAIL")
    return bool(ok)


def bias_endpoint_tests():
    """N02-R5-01: the model's city interval starts at FP32(0.11), not double 0.11."""
    b = F32(0.11)
    ok = True
    for d, expect in ((down32(b), False), (0.0625, False), (b, True), (up32(b), True)):
        w = World({"city": [(d, 3)]})
        got = w.reflectedHit(500.0, 0.11)[1] >= 0.0
        if got != expect:
            print("FAIL bias endpoint", d, got, expect)
            ok = False
    # terrain at exactly 6 m and its successor go through the original gate
    w = World({"relief": [(6.0, 1)]})
    ok &= w.reliefHit(6.0, 6.0)[1] >= 0.0          # interval [6, 6.001]
    w = World({"relief": [(up32(6.0), 1)]})
    ok &= w.reliefHit(6.0, 6.0)[1] >= 0.0
    print("bias endpoints:", "PASS" if ok else "FAIL")
    return ok


def j02_r6_01_tests():
    """J02-R6-01 (M3 downstream): reference rule + model invariant that a terrain
    win after an accepted city has t < 1100 (glass and water both satisfy it in
    the model; the receiver rule is only for trusted glass D)."""
    import receiver_check as RC
    ok = True
    W = RC.terrain_after_city_ok
    p1100 = down32(1100.0)
    cases = [((True, 6, p1100), True), ((True, 6, 1100.0), False), ((True, 6, up32(1100.0)), False),
             ((True, 6, 6.0), True), ((True, 6, F32(6.0008)), True), ((False, 6, 1200.0), True),
             ((True, 5, 1200.0), True), ((True, 6, float("nan")), False), ((True, 6, -7.0), False),
             ((True, 6, down32(6.0)), False)]
    for args, expect in cases:
        if W(*args) != expect:
            print("FAIL receiver rule", args, expect)
            ok = False
    rng = random.Random(2610)
    seen = 0
    for _ in range(20000):
        water = rng.random() < 0.5
        dist = rng.uniform(1.0, 3900.0)
        base = F32(rng.uniform(6.0, 1100.0))
        case = dict(city=[(base, 3)], mat={3: 1.0},
                    relief=[(F32(rng.uniform(6.0, max(base, F32(6.001)))), 1), (F32(rng.uniform(1000.0, 12600.0)), 2)])
        p, r = (0.0, rng.uniform(-2, 40), 0.0), (0.3, rng.uniform(0.001, 0.78), 0.5)
        g = dict(optics=1.0, canopy=1.0, atm=0.0, flap=0.0)
        w = World(case)
        h = m3_hit(w, p, r, 0.7, dist, water, g)
        accepted = any(e[0] == "material" for e in w.log) and \
            any(e[0] == "reflectedHit" for e in w.log) and base < min(mix(500.0, 1100.0, 1.0 - smoothstep(650.0, 2450.0, dist)), 12600.0)
        if accepted and h[2] == 5:
            seen += 1
            if not (h[0] < 1100.0 and W(True, 6, h[0])):
                print("FAIL model invariant", h, base)
                ok = False
    ok &= seen > 0
    print(f"j02-r6-01: {'PASS' if ok else 'FAIL'} (model terrain-after-city samples={seen})")
    return ok


def r7_dangling_tests():
    """N02-R6-03: a diagnostic line may not capture or release a brace-less body."""
    ok = True
    orig = "void f(int c, thread int& x) {\n    if (c)\n        x = 1;\n    x = 2;\n}"
    for label, txt in (("if", orig.replace("    if (c)\n", "    if (c)\n    gp.bits |= 1u;\n", 1)),
                       ("else", "void f(int c, thread int& x) {\n    if (c) { x = 0; }\n    else\n    gp.bits |= 1u;\n        x = 1;\n}"),
                       ("for", "void f(int c, thread int& x) {\n    for (int i = 0; i < c; ++i)\n    obs.kind = 1u;\n        x += 1;\n}"),
                       ("while", "void f(int c, thread int& x) {\n    while (c)\n    gp.bits |= 2u;\n        c = 0;\n}")):
        base = txt.replace("    gp.bits |= 1u;\n", "").replace("    obs.kind = 1u;\n", "").replace("    gp.bits |= 2u;\n", "")
        if C._restore(txt) == C._restore(base):
            print("FAIL dangling accepted:", label)
            ok = False
    hw = (A1 / "hardware.metal").read_text()
    G1 = load("g1r1e", D / "jobs/02/R1/G1/patch.py")
    head = "__attribute__((noinline)) metal::float2 reflectedHit"
    ok &= C._restore(P.function(G1.transform(hw, "on"), head)) == C._restore(P.function(hw, head))
    print("r7 dangling:", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    r = [model_tests(), guard_tests(), checker_negatives(), diag_tests(), api_tests(), msl_rule_tests(),
         r4_checker_tests(), j02_r3_03_eval(), j02_r4_01_tests(), bias_endpoint_tests(), r6_diag_tests(), r7_dangling_tests(), j02_r6_01_tests()]
    print("ALL PASS" if all(r) else "SOME FAIL")
    sys.exit(0 if all(r) else 1)
