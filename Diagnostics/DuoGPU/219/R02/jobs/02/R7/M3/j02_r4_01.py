"""02/M3 R6 · J02-R4-01 offline derivation (water rise bound) + J02-R5 items.

python3 -B j02_r4_01.py [OUT.json]    CPU only; no MSL; frozen query order untouched

Criterion (J02-R4-01, NOT implemented): WATER ray, after A's gates (r.y <= 0.78,
r.y > 0, d > 6), d = bound passed to reliefHit; mark iff |p.y| <= 1024, d and
r.y finite normal positive FP32, biased_exp(d) + biased_exp(r.y) <= 250.

What each part proves (scope labels are explicit, J02-R5-02):
  P1/P2  ARITHMETIC ONLY: for t <= max(d, 6.001f) the shore gate is false
         (exact-rational margin, every exponent band incl. [8192, 12600]).
  P2s    STRESS (outside the interval contract): t = FP32 successor of the max.
  P3     ARITHMETIC ONLY, stratified; t is drawn inside the interval by
         construction, so it cannot test the hardware interval premise.
  P4     counterexamples with separate marked / loose_marked / gate fields.
  P5     shadow model, ARITHMETIC ONLY (interval satisfied by construction).
  P6     out-of-interval adversary: shows J02-R4-01 is UNSAFE if the hardware
         ever returns t > max(d, 6.001f) (expected non-zero).
  FMA    exact rational -> correctly rounded FP32 (RNE), with the N02-R5-05
         witness; the binary64 path is labelled as an approximation.
  R5-01  J02-R5-01 (any-hit, then reissue) independent CPU model only, with
         adversarial any-hit worlds; premise t_closest <= t_any is shown to be
         load-bearing (a phantom-nearer world mis-excludes).
Unverified hardware premises are listed in report.md.
"""
import hashlib
import json
import platform
import random
import struct
import sys
from fractions import Fraction as Fr
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
f32 = np.float32
SEEDS = {"P3": 2206, "P5": 2207, "P6": 2208, "R5-01": 2209}


def bits(x):
    return struct.unpack("<I", struct.pack("<f", float(x)))[0]


def fbits(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


def bexp(x):
    return (bits(x) >> 23) & 0xFF


def succ(x):
    return fbits(bits(f32(x)) + 1)


def pred(x):
    return fbits(bits(f32(x)) - 1)


C026 = float(f32(0.26))
C6001 = float(f32(6.001))


def marked(py, d, ry):
    if not (abs(float(py)) <= 1024.0):
        return False
    for v in (d, ry):
        e = bexp(v)
        if e == 0 or e == 255 or not (float(v) > 0.0) or bits(v) >> 31:
            return False
    return bexp(d) + bexp(ry) <= 250


def loose_marked(py, d, ry):
    return marked(py, d, ry) or (abs(float(py)) <= 1024.0 and 0 < bexp(d) < 255 and 0 < bexp(ry) < 255
                                 and float(d) > 0 and float(ry) > 0 and bexp(d) + bexp(ry) <= 251)


def tmax(d):
    return max(float(f32(d)), C6001)


def rne32(x: Fr) -> float:
    """Exact rational -> nearest FP32, ties to even (normal range)."""
    if x == 0:
        return 0.0
    s = -1 if x < 0 else 1
    x = abs(x)
    e = x.numerator.bit_length() - x.denominator.bit_length()
    if Fr(2) ** e > x:
        e -= 1
    scale = Fr(2) ** (e - 23)
    m = x / scale
    n = m.numerator // m.denominator
    rem = m - n
    if rem > Fr(1, 2) or (rem == Fr(1, 2) and n % 2 == 1):
        n += 1
    v = float(Fr(n) * scale) * s
    assert float(f32(v)) == v
    return v


def gate_forms(py, t, ry):
    """A's gate: separate FP32 ops, single-rounding FMA (exact), reassociated, and
    the binary64 approximation (labelled, not a hardware reference)."""
    py, t, ry = float(f32(py)), float(f32(t)), float(f32(ry))
    rhs = float(f32(f32(py) + f32(C026)))
    sep = float(f32(f32(py) + f32(f32(t) * f32(ry)))) > rhs
    fma = rne32(Fr(py) + Fr(t) * Fr(ry)) > rhs
    rea = float(f32(f32(t) * f32(ry))) > C026
    approx64 = float(f32(py + t * ry)) > rhs
    return {"sep": sep, "fma_exact": fma, "reassoc": rea, "binary64_approx": approx64}


def margin(py, t, ry):
    """Exact gap (positive = safe) after charging two 2^-14 roundings per side."""
    eps = Fr(1, 2 ** 14)
    lhs = Fr(float(f32(py))) + Fr(float(f32(t))) * Fr(float(f32(ry)))
    rhs = Fr(float(f32(py))) + Fr(C026)
    return (rhs - 2 * eps) - (lhs + 2 * eps)


def band_max(e, cap):
    v = fbits(((e + 127) << 23) | 0x7FFFFF)
    return float(min(f32(v), f32(cap)))


def p2():
    pys = [-1024.0, -1023.999, -0.0, 0.0, 1e-3, 1023.999, 1024.0]
    pairs, inrange, stress, viol = [], [], [], []
    for ed in range(2, 14):
        er = -4 - ed
        d = band_max(ed, 12600.0)              # clamp the farthest band to 12600
        ry = band_max(er, 0.78)
        assert bexp(d) - 127 == ed and bexp(ry) - 127 == er and 6.0 < d <= 12600.0
        pairs.append((ed, er, d, ry))
        for py in pys:
            assert marked(py, d, ry)
            t = tmax(d)
            g = gate_forms(py, t, ry)
            m = margin(py, t, ry)
            inrange.append({"py": py, "d": d, "ry": ry, "t": t, "margin": float(m)})
            if any(g.values()) or m <= 0:
                viol.append(inrange[-1])
            ts = succ(t)
            stress.append({"py": py, "d": d, "ry": ry, "t": ts, "gate": any(gate_forms(py, ts, ry).values())})
    assert len(pairs) == 12 and len(inrange) == 84 and len(stress) == 84
    return {"pairs": len(pairs), "matrix": len(inrange) + len(stress), "in_range": len(inrange),
            "in_range_violations": viol, "min_margin": min(x["margin"] for x in inrange),
            "stress_successor_gate_true": sum(x["gate"] for x in stress),
            "stress_note": "outside the interval contract; informational"}


def p3():
    rng = np.random.default_rng(SEEDS["P3"])
    strata = {"trivial e<=-10": (-30, -10), "mid -9..-5": (-9, -5), "boundary -4": (-4, -4)}
    out = {}
    for name, (lo, hi) in strata.items():
        n, viol, best = 0, 0, None
        for _ in range(20000):
            ed = int(rng.integers(2, 14))
            es = int(rng.integers(lo, hi + 1))
            er = es - ed
            if er < -126 or er > -1:
                continue
            d = float(f32((1 + rng.random()) * 2.0 ** ed))
            ry = float(f32((1 + rng.random()) * 2.0 ** er))
            if not (6.0 < d <= 12600.0 and ry <= 0.78):
                continue
            py = float(f32(rng.uniform(-1024, 1024)))
            t = tmax(d) if rng.random() < 0.5 else float(f32(rng.uniform(6.0, tmax(d))))
            if not marked(py, d, ry):
                continue
            n += 1
            m = margin(py, t, ry)
            if any(gate_forms(py, t, ry).values()) or m <= 0:
                viol += 1
            if best is None or m < best[0]:
                best = (m, {"py": py, "d": d, "ry": ry, "t": t})
        out[name] = {"marked": n, "violations": viol, "min_margin": float(best[0]) if best else None,
                     "witness": best[1] if best else None}
    out["scope"] = "ARITHMETIC ONLY: t drawn inside [6, max(d,6.001f)] by construction"
    return out


def p4():
    rows = []

    def row(name, py, d, ry, t, expect):
        g = None if t is None else any(gate_forms(py, t, ry).values())
        r = {"case": name, "marked": marked(py, d, ry), "loose_marked": loose_marked(py, d, ry), "gate": g}
        r["ok"] = all(r[k] == v for k, v in expect.items())
        rows.append(r)

    row("proposal: d-bound rise < 0.26 but terrain wins", 0.0, f32(6.0002), f32(0.26 / 6.0005), f32(6.0008),
        {"marked": False, "gate": True})
    row("threshold -3 unsound: d=t=7.99, ry=0.0624", 0.0, f32(7.99), f32(0.0624), f32(7.99),
        {"marked": False, "loose_marked": True, "gate": True})
    row("|p.y| = 1024 + ulp refused", succ(1024.0), f32(7.0), f32(1 / 64), None, {"marked": False})
    for name, ry in (("r.y = +0.0", 0.0), ("r.y = -0.0", -0.0), ("r.y subnormal", fbits(1)),
                     ("r.y = inf", float("inf")), ("r.y = nan", float("nan"))):
        row(name + " refused", 0.0, f32(7.0), ry, None, {"marked": False})
    row("d = inf refused", 0.0, float("inf"), f32(1 / 64), None, {"marked": False})
    row("p.y = nan refused", float("nan"), f32(7.0), f32(1 / 64), None, {"marked": False})
    row("grazing r.y = 1e-30", 0.0, f32(500.0), f32(1e-30), f32(500.0), {"marked": True, "gate": False})
    row("d=7, r.y=1/64", 0.0, f32(7.0), f32(1 / 64), f32(7.0), {"marked": True, "gate": False})
    row("farthest band d=12600, er=-17", 0.0, f32(12600.0), band_max(-17, 0.78), f32(12600.0),
        {"marked": True, "gate": False})
    return rows, all(r["ok"] for r in rows)


def fma_witness():
    """N02-R5-05 witness: d=7, t=6, ry=2^-6+3*2^-29, py in {0, +2^-70, -2^-70}."""
    t, ry = 6.0, float(Fr(1, 64) + 3 * Fr(1, 2 ** 29))
    assert float(f32(ry)) == ry
    prod = Fr(t) * Fr(ry)
    base = rne32(prod)                         # tie case for py = 0
    res = {}
    for name, py in (("midpoint py=0", Fr(0)), ("above py=+2^-70", Fr(1, 2 ** 70)), ("below py=-2^-70", -Fr(1, 2 ** 70))):
        exact = rne32(prod + py)
        approx = float(f32(float(py) + t * ry))
        res[name] = {"fma_exact_rne": exact, "binary64_then_f32": approx, "equal": exact == approx}
    sep = float(f32(f32(float(Fr(1, 2 ** 70))) + f32(f32(t) * f32(ry))))
    res["separate_steps"] = sep
    up, down = res["above py=+2^-70"]["fma_exact_rne"], res["below py=-2^-70"]["fma_exact_rne"]
    ok = up > down and res["above py=+2^-70"]["fma_exact_rne"] != res["above py=+2^-70"]["binary64_then_f32"]
    res["ok"] = ok
    res["gate_false_all"] = not any(gate_forms(0.0, t, ry).values())
    res["midpoint_value"] = base
    return res


def p5():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import selftest as T
    rng = random.Random(SEEDS["P5"])
    issued, mk, bad = 0, 0, 0
    for _ in range(40000):
        p = (0.0, T.F32(rng.choice([rng.uniform(-3, 40), 1024.0, 1100.0])), 0.0)
        ry = T.F32(rng.choice([rng.uniform(1e-6, 0.78), 2 ** rng.randint(-20, -2) * rng.uniform(1, 1.999)]))
        r = (0.5, ry, 0.5)
        bound = T.F32(rng.choice([rng.uniform(6.0, 12600.0), 6.0005, 7.999, 8.0, 12600.0]))
        relief = [(T.F32(rng.uniform(6.0, tmax(bound))), 1)] if rng.random() < 0.7 else []
        if not (r[1] <= 0.78 and r[1] > 0.0 and bound > 6.0):
            continue
        w = T.World({"relief": relief})
        m = marked(p[1], f32(bound), f32(ry))
        t = w.reliefHit(bound, 6.0)
        issued += 1
        wins = t[1] >= 0.0 and T.shore(p, t[0], r, True)
        mk += int(m)
        bad += int(m and wins)
    return {"issued": issued, "marked": mk, "marked_but_original_won": bad,
            "scope": "ARITHMETIC ONLY: relief inside the interval by construction; synthetic, not coverage"}


def p6():
    """Out-of-interval adversary for marked inputs (expected non-zero)."""
    rng = random.Random(SEEDS["P6"])
    counts = {"succ(max)": 0, "2*max": 0, "12600": 0}
    n = 0
    for _ in range(20000):
        ed = rng.randint(2, 13)
        er = -4 - ed
        d = float(f32(min((1 + rng.random()) * 2.0 ** ed, 12600.0)))
        ry = float(f32(min((1 + rng.random()) * 2.0 ** er, 0.78)))
        py = float(f32(rng.uniform(-50, 50)))
        if not (d > 6.0 and marked(py, d, ry)):
            continue
        n += 1
        tm = tmax(d)
        for key, t in (("succ(max)", succ(tm)), ("2*max", float(f32(2 * tm))), ("12600", 12600.0)):
            counts[key] += int(any(gate_forms(py, t, ry).values()))
    return {"marked_inputs": n, "gate_true_if_hardware_exceeds_interval": counts,
            "conclusion": "J02-R4-01 is safe only under the hardware interval contract"}


def r5_01_model():
    """J02-R5-01: any-hit first, exclude only on the RETURNED t_any, else reissue
    the original closest query. Worlds: any-hit returns nearest / farthest /
    an out-of-interval farther hit (all respect t_closest <= t_any) and a
    'phantom nearer' world violating that premise."""
    rng = random.Random(SEEDS["R5-01"])
    stats = {w: {"excluded": 0, "reissued": 0, "mis_excluded": 0, "kept_none": 0}
             for w in ("nearest", "farthest", "out_of_interval_farther", "phantom_nearer")}
    for _ in range(20000):
        py = float(f32(rng.uniform(-50, 50)))
        ry = float(f32(rng.uniform(1e-4, 0.3)))
        d = float(f32(rng.uniform(6.0, 3000.0)))
        hi = tmax(d)
        hits = sorted(float(f32(rng.uniform(6.0, hi))) for _ in range(rng.randint(0, 3)))
        t_c = hits[0] if hits else None
        a_wins = t_c is not None and any([gate_forms(py, t_c, ry)["sep"]])
        for world in stats:
            if world == "nearest":
                t_any = t_c
            elif world == "farthest":
                t_any = hits[-1] if hits else None
            elif world == "out_of_interval_farther":
                t_any = float(f32(hi * 1.5)) if hits else None
            else:
                t_any = float(f32(max(6.0, (t_c or hi) * 0.5))) if hits or rng.random() < 0.2 else None
            if t_any is None:
                stats[world]["kept_none"] += 1
                if a_wins:
                    stats[world]["mis_excluded"] += 1
                continue
            safe = abs(py) <= 1024 and float(f32(f32(t_any) * f32(ry))) < 0.25
            if safe:
                stats[world]["excluded"] += 1
                if a_wins:
                    stats[world]["mis_excluded"] += 1
            else:
                stats[world]["reissued"] += 1      # original closest query decides
    ok = all(stats[w]["mis_excluded"] == 0 for w in ("nearest", "farthest", "out_of_interval_farther"))
    return {"stats": stats, "premise_free_worlds_ok": ok,
            "phantom_nearer_mis_excluded": stats["phantom_nearer"]["mis_excluded"],
            "scope": "independent CPU model only; premise t_closest <= t_any (watertight, opaque AS) unverified"}


def main(out=None):
    res = {"meta": {"seeds": SEEDS, "python": platform.python_version(), "numpy": np.__version__,
                    "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    "constants": {"0.26f": C026, "6.001f": C6001, "0.11f": float(f32(0.11))}}}
    res["P2"] = p2()
    res["P3"] = p3()
    rows, ok4 = p4()
    res["P4"] = {"rows": rows, "ok": ok4}
    res["FMA"] = fma_witness()
    res["P5"] = p5()
    res["P6"] = p6()
    res["R5_01"] = r5_01_model()
    ok = (not res["P2"]["in_range_violations"] and all(v["violations"] == 0 for k, v in res["P3"].items() if k != "scope")
          and ok4 and res["FMA"]["ok"] and res["FMA"]["gate_false_all"] and res["P5"]["marked_but_original_won"] == 0
          and sum(res["P6"]["gate_true_if_hardware_exceeds_interval"].values()) > 0 and res["R5_01"]["premise_free_worlds_ok"]
          and res["R5_01"]["phantom_nearer_mis_excluded"] > 0)
    res["ok"] = ok
    print(f"P2 pairs={res['P2']['pairs']} matrix={res['P2']['matrix']} in-range viol={len(res['P2']['in_range_violations'])} "
          f"min_margin={res['P2']['min_margin']:.6f} stress_gate_true={res['P2']['stress_successor_gate_true']} | "
          f"P3 {[(k, v['marked'], v['violations']) for k, v in res['P3'].items() if k != 'scope']} | P4 ok={ok4} | "
          f"FMA ok={res['FMA']['ok']} | P5 bad={res['P5']['marked_but_original_won']} | "
          f"P6 {res['P6']['gate_true_if_hardware_exceeds_interval']} | R5-01 ok={res['R5_01']['premise_free_worlds_ok']} "
          f"phantom_mis={res['R5_01']['phantom_nearer_mis_excluded']} | ALL {'OK' if ok else 'FAIL'}")
    if out:
        Path(out).write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
