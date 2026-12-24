"""02/M3 R5 · J02-R4-01 offline derivation (water rise bound). CPU only.

python3 -B j02_r4_01.py [OUT.json]    exit 0 = no counterexample to the criterion

Criterion under test (proposal J02-R4-01, NOT implemented in MSL, frozen query
order untouched): for a WATER ray, after A's own gates (r.y <= 0.78, r.y > 0,
d > 6), with d = the bound about to be passed to reliefHit, skip that one
reliefHit iff
    |p.y| <= 1024, d and r.y finite normal positive FP32, and
    biased_exp(d) + biased_exp(r.y) <= 250      (unbiased e(d) + e(r.y) <= -4)
Claim: then A's shore gate  p.y + t*r.y > p.y + 0.26  is false for every
terrain distance t <= max(d, 6.001f), so the skipped query could never win.

Proof obligations checked here:
  P1 exact-rational margin: t*r.y < 2^(e(d)+e(r.y)+2) <= 0.25, and for
     |p.y| <= 1024 every FP32 rounding of either side moves it by <= 2^-14,
     so  py + t*ry + 2*2^-14 < py + 0.26f - 2*2^-14  (false under separate ops,
     single FMA, or fast-math reassociation to t*ry > 0.26f).
  P2 boundary sweep: all exponent pairs on the e(d)+e(r.y) = -4 boundary with
     the largest mantissas, t = max(d, 6.001f) and its FP32 successor,
     p.y in {-1024, -1023.999, -0.0, +0.0, 1e-3, 1023.999, 1024}.
  P3 random sweep (numpy float32), three evaluation forms.
  P4 counterexamples that MUST NOT be skipped (proposal's own, loosened
     threshold -3, |p.y| > 1024, d used as the rise bound) and inputs the
     criterion MUST refuse to mark (signed zero, subnormal, Inf/NaN).
  P5 shadow model: mark only, query still issued; every marked query's
     original result must be "no winner" (miss or shore-rejected).
Assumptions NOT provable here: the hardware never returns t > max(d, 6.001)
(API interval contract), the generated code compares the same FP32 inputs,
and no consumer uses the rejected relief observation.
"""
import json
import random
import struct
import sys
from fractions import Fraction as Fr
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
f32 = np.float32


def bits(x):
    return struct.unpack("<I", struct.pack("<f", float(x)))[0]


def fbits(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


def bexp(x):
    return (bits(x) >> 23) & 0xFF


def marked(py, d, ry):
    if not (abs(float(py)) <= 1024.0):
        return False
    for v in (d, ry):
        e = bexp(v)
        if e == 0 or e == 255 or float(v) <= 0.0 or bits(v) >> 31:
            return False
    return bexp(d) + bexp(ry) <= 250


def tmax(d):
    return max(float(d), float(f32(6.001)))


def shore_forms(py, t, ry):
    """A's gate evaluated three ways: separate FP32 ops, single FMA, reassociated."""
    py, t, ry = f32(py), f32(t), f32(ry)
    c = f32(0.26)
    sep = f32(py + f32(t * ry)) > f32(py + c)
    exact = Fr(float(py)) + Fr(float(t)) * Fr(float(ry))
    fma = f32(float(exact)) > f32(py + c)          # one rounding of the exact sum (double then f32)
    reassoc = f32(t * ry) > c
    return bool(sep), bool(fma), bool(reassoc)


def margin_ok(py, t, ry):
    eps = Fr(1, 2 ** 14)
    lhs = Fr(float(py)) + Fr(float(t)) * Fr(float(ry))
    rhs = Fr(float(py)) + Fr(float(f32(0.26)))
    return lhs + 2 * eps < rhs - 2 * eps


def p2_boundary():
    bad, n = [], 0
    pys = [-1024.0, -1023.999, -0.0, 0.0, 1e-3, 1023.999, 1024.0]
    for ed in range(2, 14):                       # d in (6, 12600]
        er = -4 - ed
        if er < -126:
            continue
        d = fbits(((ed + 127) << 23) | 0x7FFFFF)  # largest mantissa
        ry = fbits(((er + 127) << 23) | 0x7FFFFF)
        if not (6.0 < d <= 12600.0 and 0.0 < ry <= 0.78):
            continue
        assert bexp(d) + bexp(ry) == 250
        for py in pys:
            for t in (tmax(d), fbits(bits(f32(tmax(d))) + 1)):
                n += 1
                ok_margin = margin_ok(py, t, ry) if t <= tmax(d) else True
                if marked(py, d, ry) and (any(shore_forms(py, t, ry)) or not ok_margin):
                    bad.append((py, d, ry, t))
    return n, bad


def p3_random(samples=300000, seed=2204):
    rng = np.random.default_rng(seed)
    py = rng.uniform(-1024, 1024, samples).astype(f32)
    d = np.exp(rng.uniform(np.log(6.0), np.log(12600.0), samples)).astype(f32)
    ry = np.exp(rng.uniform(np.log(1e-30), np.log(0.78), samples)).astype(f32)
    eb = ((d.view(np.uint32) >> 23) & 0xFF).astype(np.int32) + ((ry.view(np.uint32) >> 23) & 0xFF).astype(np.int32)
    m = (eb <= 250) & (d > 6) & (ry > 0)
    tm = np.maximum(d, f32(6.001))
    t = (tm * rng.uniform(0.0, 1.0, samples).astype(f32)).astype(f32)
    t = np.where(rng.uniform(size=samples) < 0.3, tm, t).astype(f32)
    c = f32(0.26)
    sep = (py + t * ry).astype(f32) > (py + c).astype(f32)
    fma = (py.astype(np.float64) + t.astype(np.float64) * ry.astype(np.float64)).astype(f32) > (py + c).astype(f32)
    rea = (t * ry).astype(f32) > c
    viol = m & (sep | fma | rea)
    return int(m.sum()), int(viol.sum())


def p4_counterexamples():
    rows = []
    # (a) proposal's own: d*r.y < 0.26 yet terrain wins -> criterion must not mark
    py, d, ry, t = 0.0, f32(6.0002), f32(0.26 / 6.0005), f32(6.0008)
    rows.append(("proposal: d-bound rise < 0.26 but terrain wins", marked(py, d, ry), shore_forms(py, t, ry)[0], False))
    # (b) loosened threshold -3 (biased <= 251) is unsound
    d, ry = f32(7.99), f32(0.0624)
    t = f32(7.99)
    loose = bexp(d) + bexp(ry) <= 251
    rows.append(("threshold -3 would mark a passing terrain", loose and shore_forms(0.0, t, ry)[0], marked(0.0, d, ry), False))
    # (c) |p.y| > 1024 is refused
    rows.append(("|p.y| = 1024 + ulp refused", marked(fbits(bits(f32(1024.0)) + 1), f32(7.0), f32(1 / 64)), None, False))
    # (d) signed zero / subnormal / inf / nan refused
    for label, ry in (("r.y = +0.0", 0.0), ("r.y = -0.0", -0.0), ("r.y subnormal", fbits(1)),
                      ("r.y = inf", float("inf")), ("r.y = nan", float("nan"))):
        rows.append((label + " refused", marked(0.0, f32(7.0), ry), None, False))
    rows.append(("d = inf refused", marked(0.0, float("inf"), f32(1 / 64)), None, False))
    rows.append(("p.y = nan refused", marked(float("nan"), f32(7.0), f32(1 / 64)), None, False))
    # (e) grazing ray: tiny normal r.y is marked and the gate is false
    rows.append(("grazing r.y = 1e-30 marked, gate false", marked(0.0, f32(500.0), f32(1e-30)),
                 any(shore_forms(0.0, f32(500.0), f32(1e-30))), True))
    # (f) proposal example d = 7, r.y = 1/64 marked
    rows.append(("d=7, r.y=1/64 marked, gate false", marked(0.0, f32(7.0), f32(1 / 64)),
                 any(shore_forms(0.0, f32(7.0), f32(1 / 64))), True))
    ok = True
    for label, mk, gate, expect_mark in rows:
        if label.startswith("threshold -3"):
            ok &= mk is True and gate is False      # loose rule unsound, real rule refuses
        elif expect_mark:
            ok &= mk is True and gate is False
        elif label.startswith("proposal"):
            ok &= mk is False and gate is True
        else:
            ok &= mk is False
    return rows, ok


def p5_shadow(n=40000, seed=2205):
    """Mark-only on the selftest World stand-in: query still issued."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import selftest as T
    rng = random.Random(seed)
    marked_n, bad, issued = 0, 0, 0
    for _ in range(n):
        p = (0.0, rng.choice([rng.uniform(-3, 40), 1024.0, 1100.0]), 0.0)
        ry = rng.choice([rng.uniform(1e-6, 0.78), 2 ** rng.randint(-20, -2) * rng.uniform(1, 1.999)])
        r = (0.5, T.F32(ry), 0.5)
        bound = T.F32(rng.choice([rng.uniform(6.0, 12600.0), 6.0005, 7.999, 8.0]))
        relief = [(T.F32(rng.uniform(6.0, max(bound, 6.001))), 1)] if rng.random() < 0.7 else []
        w = T.World({"relief": relief})
        if not (r[1] <= 0.78 and r[1] > 0.0 and bound > 6.0):
            continue
        mk = marked(p[1], f32(bound), f32(r[1]))
        t = w.reliefHit(bound, 6.0)          # always issued (shadow)
        issued += 1
        wins = t[1] >= 0.0 and T.shore(p, t[0], r, True)
        if mk:
            marked_n += 1
            bad += int(wins)
    return issued, marked_n, bad


def main(out=None):
    n2, bad2 = p2_boundary()
    m3, v3 = p3_random()
    rows, ok4 = p4_counterexamples()
    issued, mk5, bad5 = p5_shadow()
    res = {"P2_boundary": {"cases": n2, "violations": bad2},
           "P3_random": {"marked": m3, "violations": v3},
           "P4_counterexamples": [{"case": r[0], "marked": r[1], "gate": r[2]} for r in rows],
           "P4_ok": ok4,
           "P5_shadow": {"issued": issued, "marked": mk5, "marked_but_original_won": bad5,
                         "note": "synthetic distribution; NOT a real coverage estimate"}}
    print(f"P2 boundary cases={n2} violations={len(bad2)} | P3 marked={m3} violations={v3} | "
          f"P4 ok={ok4} | P5 issued={issued} marked={mk5} marked_but_won={bad5}")
    if out:
        Path(out).write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    return 0 if (not bad2 and v3 == 0 and ok4 and bad5 == 0) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
