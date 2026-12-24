"""02/M3 R2 CPU self-test. python3 -B selftest.py  (exit 0 = all pass)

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
        hi = max(bound, F32(bias + 0.001))
        cand = [(F32(d), i) for d, i in self.c.get("city", []) if bias <= F32(d) <= hi]
        if not cand:
            return (bound, -1.0)
        d0 = min(d for d, _ in cand)
        tied = sorted(i for d, i in cand if d == d0)
        first = (d0, tied[hash((bound, tuple(tied))) % len(tied)])  # opaque: any coplanar face
        win = min(((d, i) for d, i in cand if F32(first[0] - 0.002) <= d <= F32(first[0] + 0.002)),
                  key=lambda x: (x[0], x[1]))
        return (win[0], float(win[1]))

    def material_w(self, idx):
        self.log.append(("material", idx))
        return self.c.get("mat", {}).get(int(idx), 1.0)

    def reliefHit(self, bound, bias):
        self.log.append(("reliefHit", bound, bias))
        hi = max(bound, F32(bias + 0.001))
        cand = [(F32(d), float(i)) for d, i in self.c.get("relief", []) if bias <= F32(d) <= hi]
        return min(cand) if cand else (bound, -1.0)

    def shade(self, what, *key):
        self.shades.append((what,) + key)
        return (what,) + key


def ext_of(atm):
    return F32(3.912 / max(1.0, atm)) if atm > 0.0 else 0.000035


def shore(p, t, r, water):
    return (not water) or F32(p[1] + F32(t * r[1])) > F32(p[1] + 0.26)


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
    for label, (txt, allow, add) in cases.items():
        if txt == on and allow:
            print("FAIL negative fixture did not apply:", label)
            ok = False
            continue
        errs, _ = C.check(s, txt, allow, add, True)
        if not errs:
            print("FAIL checker accepted:", label)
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
    ok = True
    s = (A1 / "hardware.metal").read_text()
    G3 = load("g3patch2", D / "jobs/02/R1/G3/patch.py")
    G1 = load("g1patch", D / "jobs/02/R1/G1/patch.py")
    # G arm (G3 on) + adapter, no G1.
    g = DG.inject(G3.transform(s, "on"))
    ok &= g.count("M3DiagPair m3_diag_glass_pair(") == 1 and "m3_diag_g_pick(" in g
    errs, _ = C.check(s, g, ("city_reflection",), ("g3_glass_ray", "G3Pick", "G3Frame", "g3_frame", "g3_air_test",
                                                    "g3_flying", "g3_air_shade", "M3DiagHit", "M3DiagPair",
                                                    "m3_diag_word", "m3_diag_record", "m3_diag_a_pick",
                                                    "m3_diag_g_pick", "m3_diag_glass_pair"), True)
    ok &= not errs or print("FAIL diag G arm check:", errs)
    for need in ("const uint cityKind = 3u", "g3_flying(", "case 5u:" if False else "default: return metal::float2(p.ad, p.gd);"):
        ok &= need in g
    # A arm with G1 GP219 (no G3): hook composes, glass call fills gp.m3.
    a = DG.hook_gp219(G1.transform(s, "on"), s)
    entry = P.function(a, "metal::float3 city_reflection")
    ok &= entry.index("gp.m3 = m3_diag_glass_pair(") < entry.index("Bounce _e41 = scene_ray(")
    ok &= "M3DiagPair m3; };" in a and "mode >= 219.5f && mode <= 224.5f" in a
    ok &= "reflectedHit(gpScratch, p_20," in a and "p.g = M3DiagHit {-1.0, -1.0, -1.0, -1.0};" in a
    ok &= raises(lambda: DG.hook_gp219(G1.transform(s, "on"), s.replace("0.11, nativeScene", "0.12, nativeScene")), "base drift")
    ok &= raises(lambda: DG.inject(g), "double diag")
    drift = G3.transform(s, "on").replace("const uint cityKind = 3u, terrainKind = 4u, missKind = 5u;", "const uint cityKind = 3u, terrainKind = 4u, missKind = 6u;")
    ok &= raises(lambda: DG.inject(drift), "G3 pick drift")
    # compare CLI on a 2x1 synthetic replay: pixel 0 equal, pixel 1 id differs.
    tmp = HERE / "tmp" / "diagcli"
    tmp.mkdir(parents=True, exist_ok=True)
    px = [  # (A, G) per sel for 2 pixels
        {1: (5.0, 5.0), 2: (70.0, 70.0), 3: (1234.0, 1234.0), 4: (4.0, 4.0), 5: (70.0, 70.0)},
        {1: (4.0, 8.0), 2: (70.0, 70.0), 3: (1234.0, 1234.0), 4: (4.0, 4.0), 5: (70.0, 70.0)},
    ]
    files = []
    for sel in range(1, 6):
        f = tmp / f"w{sel}.bin"
        f.write_bytes(b"".join(struct.pack("<ff", *p[sel]) for p in px))
        files.append(str(f))
    r = subprocess.run([sys.executable, "-B", str(HERE / "diag.py"), "compare", *files, "--size", "2x1"],
                       capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    ok &= r.returncode == 1 and "'id': 1" in r.stdout and "x=1 y=0 id" in r.stdout
    print("diag:", "PASS" if ok else "FAIL")
    return bool(ok)


if __name__ == "__main__":
    r = [model_tests(), guard_tests(), checker_negatives(), diag_tests()]
    print("ALL PASS" if all(r) else "SOME FAIL")
    sys.exit(0 if all(r) else 1)
