"""02/M3 R4msl · JF5-R3-02 (f5_m3_interleaved_preempt) independent CPU slice.

python3 -B jf5_r3_02_model.py     (CPU only; NOT wired into patch.py / M3 interface)

Models the proposal exactly as written in F5/R3/JF5 report (cases A/B/C, tail
query [max(6, d0-0.001), h_air], fallback when d0 <= 6.002 or no city query),
on the same World stand-in as selftest.py (opaque first hit = any coplanar
candidate, +-0.002 m lowest-ID recheck, FP32 gates). Reports:
  * winner (kind, d, id) equality against A,
  * whether the hardware query sequence equals A's (it cannot by design),
  * the interval-invariance assumption the equality rests on.
"""
import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import selftest as T  # noqa: E402  (model only; guarded main)

F32, up32, down32 = T.F32, T.up32, T.down32


class W(T.World):
    def nativeHit(self, bound, bias):
        self.log.append(("nativeHit", bound, bias))
        hi = max(bound, F32(bias + 0.001))
        cand = [(F32(d), i) for d, i in self.c.get("city", []) if bias <= F32(d) <= hi]
        if not cand:
            return None
        d0 = min(d for d, _ in cand)
        tied = sorted(i for d, i in cand if d == d0)
        return (d0, tied[hash((bound, tuple(tied))) % len(tied)])

    def resolve(self, d0, id0, bound, bias):
        self.log.append(("coplanar", d0))
        hi = max(bound, F32(bias + 0.001))
        lo = max(bias, F32(d0 - 0.002))
        top = min(hi, F32(d0 + 0.002))
        cand = [(F32(d), i) for d, i in self.c.get("city", []) if lo <= F32(d) <= top]
        win = min(cand + [(d0, id0)], key=lambda x: (x[0], x[1]))
        return (win[0], float(win[1]))


def jf5(w, p, r, dist, water, g):
    """Returns winner (kind, d, id): 0 sky, 1 air, 4 city, 5 terrain."""
    best = (12600.0, -1.0, 0)
    if g["canopy"] < 0.5:
        for part in range(3):
            a = w.air_test(part, best[0], g["flap"])
            if a is not None:
                best = (a[0], -1.0, 1)
    h_air = best[0]
    reach = T.mix(500.0, 1100.0, 1.0 - T.smoothstep(650.0, 2450.0, dist))
    gate = (r[1] <= 0.78) and ((not water) or r[1] > 0.0)
    if not ((not water) or abs(p[2]) < 7750.0):
        if gate and best[0] > 6.0:          # original relief path
            t = w.reliefHit(best[0], 6.0)
            if t[1] >= 0.0 and T.shore(p, t[0], r, water):
                best = (t[0], t[1], 5)
        return best
    limit = min(reach, h_air)
    first = w.nativeHit(limit, 0.11)
    if first is None:
        if gate and best[0] > 6.0:
            t = w.reliefHit(best[0], 6.0)
            if t[1] >= 0.0 and T.shore(p, t[0], r, water):
                best = (t[0], t[1], 5)
        return best
    d0, id0 = first
    d_lo = max(0.11, F32(d0 - 0.002))
    if not (d0 > 6.002 and gate):           # original order
        dc, ic = w.resolve(d0, id0, limit, 0.11)
        if not (w.material_w(ic) < 0.5) and dc < limit:
            best = (dc, ic, 4)
        if gate and best[0] > 6.0:
            t = w.reliefHit(best[0], 6.0)
            if t[1] >= 0.0 and T.shore(p, t[0], r, water):
                best = (t[0], t[1], 5)
        return best
    t = w.reliefHit(d0, 6.0)
    ok = t[1] >= 0.0 and T.shore(p, t[0], r, water)
    if ok and t[0] < d_lo:                   # case A
        return (t[0], t[1], 5)
    dc, ic = w.resolve(d0, id0, limit, 0.11)
    valid = not (w.material_w(ic) < 0.5)
    if ok:                                   # case B
        if valid and dc < limit and dc < t[0]:
            return (dc, ic, 4)
        return (t[0], t[1], 5)
    if valid and dc < limit:                 # case C, city confirmed
        return (dc, ic, 4)
    if t[1] < 0.0:                           # tail query
        t2 = w.reliefHit(h_air, max(6.0, F32(d0 - 0.001)))
        if t2[1] >= 0.0 and T.shore(p, t2[0], r, water):
            return (t2[0], t2[1], 5)
    return best


def winner_a(case):
    p = case.get("p", (0.0, 10.0, 0.0)); r = case.get("r", (0.6, 0.3, 0.74))
    g = dict(optics=1.0, canopy=case.get("canopy", 0.0), atm=0.0, flap=0.0)
    w = T.World(case)
    h = T.m3_hit(w, p, r, 0.7, case.get("dist", 900.0), case.get("water", False), g)
    return (h[0], h[1] if h[2] in (4, 5) else -1.0, h[2] if h[2] in (0, 4, 5) else 1), w.log


def run(case):
    p = case.get("p", (0.0, 10.0, 0.0)); r = case.get("r", (0.6, 0.3, 0.74))
    g = dict(optics=1.0, canopy=case.get("canopy", 0.0), atm=0.0, flap=0.0)
    w = W(case)
    j = jf5(w, p, r, case.get("dist", 900.0), case.get("water", False), g)
    a, alog = winner_a(case)
    return a, j, alog, w.log


EDGE = [
    dict(name="terrain well before city (case A)", city=[(300.0, 5)], relief=[(120.0, 9)]),
    dict(name="terrain inside 0.002 band, city valid nearer", city=[(70.0, 4), (69.999, 8)], relief=[(69.9995, 1)]),
    dict(name="terrain == d_city (A takes terrain)", city=[(70.0, 4)], relief=[(70.0, 1)]),
    dict(name="terrain just beyond d_city within d0", city=[(70.0, 4), (69.9985, 2)], relief=[(69.999, 1)]),
    dict(name="invalid city, terrain beyond d0 (tail)", city=[(80.0, 3)], mat={3: 0.0}, relief=[(400.0, 2)]),
    dict(name="invalid city, terrain inside [d0-0.001,d0]", city=[(80.0, 3)], mat={3: 0.0}, relief=[(79.9995, 2)]),
    dict(name="d0 in (6, 6.002] fallback", city=[(6.0015, 3)], relief=[(6.0005, 1)]),
    dict(name="water shore-rejected terrain then invalid city", water=True, p=(0.0, 0.0, 0.0), r=(0.0, 0.026, 1.0),
         city=[(50.0, 3)], mat={3: 0.0}, relief=[(10.0, 1), (60.0, 2)]),
    dict(name="air before city", air={0: 20.0}, city=[(40.0, 2)], relief=[(30.0, 4)]),
    dict(name="city at limit (expansion edge), terrain beyond", dist=3000.0, city=[(500.0, 2)], relief=[(600.0, 1)]),
]


def main():
    bad, order_same, n = 0, 0, 0
    cases = list(EDGE)
    rng = random.Random(3202)
    for _ in range(30000):
        base = F32(rng.uniform(6.0, 1300.0))
        cases.append(dict(water=rng.random() < 0.5, dist=rng.uniform(1.0, 3900.0),
                          canopy=1.0 if rng.random() < 0.3 else 0.0,
                          r=(rng.uniform(-1, 1), rng.choice([rng.uniform(-0.3, 0.9), 0.78, 0.0]), rng.uniform(-1, 1)),
                          p=(0.0, rng.uniform(-2, 40), rng.choice([0.0, 7750.0, rng.uniform(-9000, 9000)])),
                          air={0: rng.uniform(0, 60)} if rng.random() < 0.3 else {},
                          city=[(rng.choice([base, F32(base - rng.choice([0.0005, 0.001, 0.0019, 0.0021])), up32(base),
                                             rng.uniform(0, 1300), F32(6.0 + rng.uniform(0, 0.004))]), rng.randrange(40))
                                for _ in range(rng.randrange(0, 4))],
                          mat={i: rng.choice([1.0, 1.0, 0.0]) for i in range(40)},
                          relief=[(rng.choice([rng.uniform(0, 13000), base, F32(base - 0.001), up32(base), 6.0, 6.001]),
                                   rng.randrange(9)) for _ in range(rng.randrange(0, 3))]))
    for c in cases:
        a, j, alog, jlog = run(c)
        n += 1
        if a != j:
            bad += 1
            if bad <= 5:
                print("WINNER DIFF", c.get("name", ""), "A", a, "JF5", j)
        aq = [e[0] for e in alog if e[0] != "material"]
        jq = [("reflectedHit" if e[0] in ("nativeHit",) else e[0]) for e in jlog if e[0] not in ("material", "coplanar")]
        order_same += int(aq == jq)
    print(f"JF5-R3-02 CPU slice: cases={n}, winner diffs={bad}, query sequence equal to A in {order_same}/{n}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
