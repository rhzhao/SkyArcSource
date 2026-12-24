"""02/M3 R1 CPU self-test. python3 -B selftest.py  (exit 0 = all pass)

1. Reference model: A (scene_ray, shade-in-place) vs M3 (m3_scene_hit then
   m3_scene_shade) on hand-picked counterexamples plus a seeded fuzz.
   Compares the final Bounce bit-for-bit (Python float, same operation order),
   the full ordered log of hardware queries and their arguments, and checks
   that M3 shades at most once and only the final winner.
2. Transform guards on the frozen five libraries and apple/post.
3. Checker negatives: the static checker must reject real drifts.
No GPU, no compilation, no device. Mocks only model control flow and the
query/validity contract; GPU float contraction is NOT modelled (see report).
"""
import math
import os
import random
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import patch as P  # noqa: E402
import check_msl as C  # noqa: E402

F32 = lambda x: struct.unpack("f", struct.pack("f", x))[0]


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def mix(a, b, t):
    return a * (1.0 - t) + b * t


class World:
    """One snapshot: aircraft, city triangles, relief triangles, material table."""

    def __init__(self, case):
        self.c = case
        self.log = []
        self.shades = []

    # hardware wrappers -------------------------------------------------
    def flying(self, p, r, best):
        self.log.append(("flying", best[0]))
        a = self.c.get("air")
        if a is not None and a < best[0]:
            return (a, ("air", a), 1.0)
        return best

    def reflectedHit(self, p, r, bound, bias):
        self.log.append(("reflectedHit", bound, bias))
        hi = max(bound, bias + 0.001)
        cand = [(d, i) for d, i in self.c.get("city", []) if bias <= d <= hi]
        if not cand:
            return (bound, -1.0)
        d0 = min(d for d, _ in cand)
        # +-0.002 refinement: nearest, equal distance lowest ID
        win = min(((d, i) for d, i in cand if d0 - 0.002 <= d <= d0 + 0.002), key=lambda x: (x[0], x[1]))
        return (win[0], float(win[1]))

    def material(self, idx):
        self.log.append(("material", idx))
        return self.c.get("mat", {}).get(int(idx), 1.0)

    def reliefHit(self, p, r, bound, bias):
        self.log.append(("reliefHit", bound, bias))
        hi = max(bound, bias + 0.001)
        cand = [(d, i) for d, i in self.c.get("relief", []) if bias <= d <= hi]
        if not cand:
            return (bound, -1.0)
        return min(cand)

    # shading -------------------------------------------------------------
    def building_light(self, p, r, city, fp, dist):
        self.shades.append(("city", city[0]))
        return ("bl", city, fp, dist)

    def terrainReturn(self, p, r, hi, water):
        self.shades.append(("terrain", hi))
        return (hi, ("tr", hi, water), 1.0 - smoothstep(8200.0, 12600.0, hi))

    def surface_hit(self, d, r, w):
        return (d, ("face", r), w)

    # city_query(shadow=false) as in A
    def city_ray(self, p, r, limit, optics):
        miss = (limit, None, None)
        if optics < 0.5:
            return miss
        h = self.reflectedHit(p, r, limit, 0.11)
        if h[1] < 0.0:
            return miss
        m = self.material(h[1])
        if m < 0.5:
            return miss
        return self.surface_hit(h[0], r, m)


def ext_of(atm):
    return (3.912 / max(1.0, atm)) if atm > 0.0 else 0.000035


def scene_ray_A(w, p, r, fp, dist, water, g):
    hit = (12600.0, (0, 0, 0), 0.0)
    if g["optics"] < 0.5:
        return hit
    if g["canopy"] < 0.5:
        hit = w.flying(p, r, hit)
    reach = mix(500.0, 1100.0, 1.0 - smoothstep(650.0, 2450.0, dist))
    if (not water) or abs(p[2]) < 7750.0:
        limit = min(reach, hit[0])
        c = w.city_ray(p, r, limit, g["optics"])
        if c[0] < limit:
            rgb = w.building_light(p, r, c, fp, dist)
            hit = (c[0], rgb, 1.0 - smoothstep(0.8 * reach, reach, c[0]))
    if (r[1] <= 0.78) and ((not water) or r[1] > 0.0) and hit[0] > 6.0:
        t = w.reliefHit(p, r, hit[0], 6.0)
        if t[1] >= 0.0 and ((not water) or (p[1] + t[0] * r[1]) > (p[1] + 0.26)):
            hit = w.terrainReturn(p, r, t[0], water)
    e = ext_of(g["atm"])
    return (hit[0], hit[1], hit[2] * math.exp(-hit[0] * e))


def m3_hit(w, p, r, fp, dist, water, g):
    h = dict(d=12600.0, id=-1.0, kind=0, weight=0.0, air=(0, 0, 0))
    if g["optics"] < 0.5:
        h["kind"] = 4
        return h
    if g["canopy"] < 0.5:
        b = w.flying(p, r, (12600.0, (0, 0, 0), 0.0))
        h.update(d=b[0], air=b[1], weight=b[2], kind=1 if b[2] != 0.0 else 0)
    reach = mix(500.0, 1100.0, 1.0 - smoothstep(650.0, 2450.0, dist))
    if (not water) or abs(p[2]) < 7750.0:
        limit = min(reach, h["d"])
        c, cid = (limit, None, None), -1.0
        if not (g["optics"] < 0.5):
            q = w.reflectedHit(p, r, limit, 0.11)
            if not (q[1] < 0.0):
                m = w.material(q[1])
                if not (m < 0.5):
                    c, cid = w.surface_hit(q[0], r, m), q[1]
        if c[0] < limit:
            h.update(d=c[0], id=cid, kind=2, weight=1.0 - smoothstep(0.8 * reach, reach, c[0]))
    if (r[1] <= 0.78) and ((not water) or r[1] > 0.0) and h["d"] > 6.0:
        t = w.reliefHit(p, r, h["d"], 6.0)
        if t[1] >= 0.0 and ((not water) or (p[1] + t[0] * r[1]) > (p[1] + 0.26)):
            h.update(d=t[0], id=t[1], kind=3, weight=1.0 - smoothstep(8200.0, 12600.0, t[0]))
    return h


def m3_shade(w, p, r, fp, dist, water, g, h):
    if h["kind"] == 4:
        return (12600.0, (0, 0, 0), 0.0)
    hit = (h["d"], h["air"], h["weight"])
    if h["kind"] == 2:
        w.log.append(("@shade",))  # shade-stage reads are not resolve queries
        city = w.surface_hit(h["d"], r, w.material(h["id"]))
        hit = (city[0], w.building_light(p, r, city, fp, dist), h["weight"])
    elif h["kind"] == 3:
        hit = w.terrainReturn(p, r, h["d"], water)
    return (hit[0], hit[1], hit[2] * math.exp(-hit[0] * ext_of(g["atm"])))


def run_case(case):
    p = case.get("p", (0.0, 10.0, 0.0))
    r = case.get("r", (0.6, 0.3, 0.74))
    fp, dist, water = case.get("fp", 0.7), case.get("dist", 900.0), case.get("water", False)
    g = dict(optics=case.get("optics", 1.0), canopy=case.get("canopy", 0.0), atm=case.get("atm", 0.0))
    wa, wm = World(case), World(case)
    a = scene_ray_A(wa, p, r, fp, dist, water, g)
    h = m3_hit(wm, p, r, fp, dist, water, g)
    m = m3_shade(wm, p, r, fp, dist, water, g, h)
    errs = []
    if a != m:
        errs.append(f"result A={a} M3={m}")
    qa = [e for e in wa.log]
    cut = wm.log.index(("@shade",)) if ("@shade",) in wm.log else len(wm.log)
    qm = wm.log[:cut]
    if wm.log[cut + 1:] not in ([], [("material", h["id"])]):
        errs.append(f"shade-stage reads {wm.log[cut + 1:]}")
    if qa != qm:
        errs.append(f"query log A={qa} M3={qm}")
    if len(wm.shades) > 1:
        errs.append(f"M3 shaded {len(wm.shades)} times")
    if wm.shades and wa.shades and wm.shades[-1] != wa.shades[-1]:
        errs.append("M3 shaded a different winner")
    if h["kind"] == 2 and h["id"] < 0:
        # primitive ID carried for F3/G1/M5 (same colour, different ID).
        errs.append("city winner without primitive ID")
    wasted = max(0, len(wa.shades) - len(wm.shades))
    return errs, wasted, h


EDGE = [
    dict(name="sky"),
    dict(name="optics off", optics=0.0, city=[(50.0, 3)]),
    dict(name="canopy set skips aircraft", canopy=1.0, air=10.0),
    dict(name="aircraft only", air=12.0),
    dict(name="aircraft behind city", air=80.0, city=[(40.0, 2)]),
    dict(name="aircraft in front of city (飞机越窗)", air=20.0, city=[(40.0, 2)]),
    dict(name="city then terrain wins", city=[(300.0, 5)], relief=[(120.0, 9)]),
    dict(name="terrain behind city", city=[(100.0, 5)], relief=[(400.0, 9)]),
    dict(name="coplanar equal distance lowest ID", city=[(70.0, 8), (70.0, 4), (70.001, 1)]),
    dict(name="coplanar +0.0015 nearer wins", city=[(70.0015, 1), (70.0, 8)]),
    dict(name="nearest invalid material -> miss", city=[(60.0, 3), (90.0, 4)], mat={3: 0.0}),
    dict(name="city d == limit is a miss", dist=3000.0, city=[(500.0, 2)]),
    dict(name="city at reach fade", dist=600.0, city=[(1099.0, 2)]),
    dict(name="limit < bias+0.001", air=0.105, city=[(0.1105, 1)]),
    dict(name="terrain exactly 6.0 m", air=6.0, relief=[(6.0, 1)]),
    dict(name="terrain 6.001 m near object", city=[(6.001, 3)], relief=[(6.0005, 1)]),
    dict(name="r.y = 0.78 boundary", r=(0.3, 0.78, 0.55), relief=[(30.0, 1)]),
    dict(name="r.y > 0.78 no terrain", r=(0.3, 0.781, 0.55), relief=[(30.0, 1)]),
    dict(name="water r.y = 0 no terrain", water=True, r=(0.8, 0.0, 0.6), relief=[(30.0, 1)]),
    dict(name="water shore exactly 0.26 m rejected", water=True, p=(0.0, 0.0, 0.0), r=(0.0, 0.026, 1.0), relief=[(10.0, 1)]),
    dict(name="water shore 0.2601 accepted", water=True, p=(0.0, 0.0, 0.0), r=(0.0, 0.02601, 1.0), relief=[(10.0, 1)]),
    dict(name="water |z| = 7750 skips city", water=True, p=(0.0, 1.0, 7750.0), city=[(40.0, 2)]),
    dict(name="water |z| < 7750 city", water=True, p=(0.0, 1.0, -7749.9), r=(0.1, 0.2, 0.97), city=[(40.0, 2)], relief=[(20.0, 4)]),
    dict(name="glass atmosphere extinction", atm=900.0, city=[(200.0, 3)]),
    dict(name="clear_dusk folded atm 0", atm=0.0, relief=[(5000.0, 1)]),
    dict(name="far terrain fade", r=(0.99, 0.01, 0.1), relief=[(12000.0, 1)]),
    dict(name="removed building: snapshot without it shows terrain behind", city=[], relief=[(150.0, 2)]),
]


def model_tests():
    bad, wasted, kinds = 0, 0, {}
    for c in EDGE:
        errs, w, h = run_case(c)
        wasted += w
        kinds[h["kind"]] = kinds.get(h["kind"], 0) + 1
        for e in errs:
            bad += 1
            print("FAIL edge", c["name"], e)
    rng = random.Random(219)
    n = 20000
    for _ in range(n):
        c = {}
        c["water"] = rng.random() < 0.5
        c["optics"] = 0.0 if rng.random() < 0.03 else 1.0
        c["canopy"] = 1.0 if rng.random() < 0.3 else 0.0
        c["atm"] = rng.choice([0.0, 0.0, 300.0, 4000.0])
        c["dist"] = rng.uniform(1.0, 3900.0)
        y = rng.choice([rng.uniform(-0.3, 0.9), 0.0, 0.78])
        c["r"] = (rng.uniform(-1, 1), y, rng.uniform(-1, 1))
        c["p"] = (0.0, rng.uniform(-2, 40), rng.choice([0.0, 7750.0, -7749.99, rng.uniform(-9000, 9000)]))
        if rng.random() < 0.3:
            c["air"] = rng.choice([rng.uniform(0.0, 60.0), 6.0, 0.105])
        base = rng.uniform(0.0, 1300.0)
        c["city"] = [(rng.choice([base, base + rng.choice([0.0, 0.001, 0.0019, 0.0021]), rng.uniform(0, 1300)]),
                      rng.randrange(0, 40)) for _ in range(rng.randrange(0, 5))]
        c["mat"] = {i: rng.choice([1.0, 1.0, 0.0]) for i in range(40)}
        c["relief"] = [(rng.choice([rng.uniform(0, 13000), 6.0, 6.001, base]), rng.randrange(0, 9)) for _ in range(rng.randrange(0, 3))]
        errs, w, h = run_case(c)
        wasted += w
        kinds[h["kind"]] = kinds.get(h["kind"], 0) + 1
        for e in errs[:1]:
            bad += 1
            if bad < 10:
                print("FAIL fuzz", c, e)
    print(f"model: {len(EDGE)} edge + {n} fuzz, failures={bad}, A discarded shades avoided by M3={wasted}, winner kinds={dict(sorted(kinds.items()))}")
    return bad == 0


def expect_error(fn, what):
    try:
        fn()
    except ValueError:
        return True
    print("FAIL guard did not raise:", what)
    return False


def guard_tests():
    A = Path(os.environ["D"]) / "baseline" / "A1"
    ok = True
    for name in P._NAMES:
        s = (A / name).read_text()
        ok &= P.transform(s, "off") == s
        on = P.transform(s, "on")
        ok &= on.count(P.BEGIN) == 1 and on.count("m3_scene_ray(p_21") == 1
        ok &= expect_error(lambda: P.transform(on, "on"), f"re-entry {name}")
        ok &= expect_error(lambda: P.transform(s, "bogus"), f"mode {name}")
        drift = s.replace("p_20.y + 0.26", "p_20.y + 0.25", 1)
        ok &= expect_error(lambda: P.transform(drift, "on"), f"drift {name}")
        ok &= expect_error(lambda: P.inject(drift), f"inject drift {name}")
        sp = P.transform(s, "split")
        ok &= P.inject(sp) == sp  # identical block: no-op
        ok &= expect_error(lambda: P.inject(sp, "f3_building_light"), f"different block {name}")
        half = sp.replace(P.END, "", 1)
        ok &= expect_error(lambda: P.inject(half), f"partial block {name}")
        # glass entry untouched in every mode
        for mode in ("split", "on", "sea"):
            out = P.transform(s, mode)
            ok &= P._function(out, "metal::float3 city_reflection") == P._function(s, "metal::float3 city_reflection")
            ok &= P._function(out, "Bounce scene_ray") == P._function(s, "Bounce scene_ray")
    for name in ("apple.metal", "post.metal"):
        s = (A / name).read_text()
        for mode in P.MODES:
            ok &= P.transform(s, mode) == s
    # composition with G3 (glass) if its patch is present: G3 first, then inject.
    g3 = Path(os.environ["D"]) / "jobs/02/R1/G3/patch.py"
    if g3.exists():
        import importlib.util
        spec = importlib.util.spec_from_file_location("g3patch", g3)
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
            s = (A / "hardware.metal").read_text()
            gs = mod.transform(s, "on")
            both = P.inject(gs)
            ok &= both.count(P.BEGIN) == 1
            print("compose: G3(on) then M3.inject -> ok")
        except ValueError as e:
            print("compose: G3 then M3.inject refused:", e)
        except Exception as e:  # G3 is another author's work in progress
            print("compose: G3 patch not usable now:", type(e).__name__, e)
    print("guards:", "PASS" if ok else "FAIL")
    return ok


def checker_negatives():
    A = Path(os.environ["D"]) / "baseline" / "A1"
    s = (A / "hardware.metal").read_text()
    on = P.transform(s, "on")
    ok = True
    cases = {
        "coplanar window widened": (on.replace("hit.distance - 0.002f", "hit.distance - 0.003f", 1), ("water_radiance",)),
        "unallowed glass edit": (on.replace("dist_15 >= 3200.0", "dist_15 >= 3100.0", 1), ("water_radiance",)),
        "M3 block tampered": (on.replace("(p_20.y + 0.26)))) {\n            h.d", "(p_20.y + 0.25)))) {\n            h.d", 1), ("water_radiance",)),
        "new binding": (on.replace("M3SceneHit h\n) {", "M3SceneHit h,\n    device float* spill [[buffer(9)]]\n) {", 1), ("water_radiance",)),
        "water edit without allow": (on, ()),
    }
    for label, (txt, allow) in cases.items():
        if txt == on and allow:
            print("FAIL negative fixture did not apply:", label)
            ok = False
            continue
        errs, _ = C.check(s, txt, allow, (), True)
        if not errs:
            print("FAIL checker accepted:", label)
            ok = False
    errs, _ = C.check(s, on, ("water_radiance",), (), True)
    ok &= not errs
    print("checker negatives:", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    r = [model_tests(), guard_tests(), checker_negatives()]
    print("ALL PASS" if all(r) else "SOME FAIL")
    sys.exit(0 if all(r) else 1)
