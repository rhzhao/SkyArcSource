#!/usr/bin/env python3
"""T5: every archived .ll pair, each with a verdict of its own. SAME and DIFFERENT are results, not passes.
A pair may only be called neutral if both checks are SAME. Every problem field is compared with what was declared
in the go() call; anything else is UNEXPECTED and the exit code is 1."""
import csv, json, sys
from pathlib import Path
J = Path(__file__).resolve().parent; sys.path.insert(0, str(J)); import airstrict as S
D = J.parents[2]; r1, r2, b2 = D / "tools/hlp/r1", D / "tools/hlp/r2", D / "jobs/B2/constants/air"
A2 = {"hlp_" + n: n for n in ("facade_fs", "f1_landscape", "f1_forward", "kovik_surface", "district_paving", "facade_glass")}
B2 = {"n01_facade_fs": "facade_fs", "n01_landscape": "f1_landscape", "n01_forward": "f1_forward", "n01_paving": "district_paving"}
M = {}; load = lambda p: M.setdefault(p, S.Module(p)); rows = []; bad = 0
def go(label, a, b, names, entry, lib_want, chain_want, added=None, entries=None, declares=()):
    """lib_want / chain_want: the exact set of non-empty problem fields, {} for SAME."""
    global bad
    x, y = load(a), load(b); added = list(names) if added is None else added; entries = ([entry] if names else []) if entries is None else entries
    L, C = S.lib(x, y, added, entries, declares), S.chain(x, "facade_fs", y, entry, names, declares); l, c = S.problems(L), S.problems(C)
    good = {k: len(v) for k, v in l.items()} == lib_want and {k: len(v) for k, v in c.items()} == chain_want; bad += not good
    v = lambda p: "SAME" if not p else "DIFFERENT"
    rows.append([label, a.relative_to(D), b.relative_to(D), L["functions"], L["raw_text_differs"], v(l), json.dumps(l), *C["functions"], v(c), json.dumps(c), "neutral" if not l and not c else "NOT NEUTRAL", "as declared" if good else "UNEXPECTED"])
    print(f"{rows[-1][11]:12} {label:26} functions {v(l):9} {({k: len(q) for k, q in l.items()})}  chain {'/'.join(map(str, C['functions']))} {v(c):9} {({k: len(q) if len(q) > 3 else q for k, q in c.items()})}" + ("" if good else "   <-- UNEXPECTED"))
go("F compiled twice, r1 r2", r1 / "daylight-F.ll", r2 / "F.ll", {}, "facade_fs", {}, {})
go("A2 COPY", r2 / "F.ll", r2 / "COPY.ll", A2, "hlp_facade_fs", {}, {})
go("A2 HLP", r2 / "F.ll", r2 / "HLP.ll", A2, "hlp_facade_fs", {}, {"changed": 1}, declares=["air.simd_is_helper_thread"])
for p, n in (("daylight", 60), ("clear_dusk", 59)):
    q = {"daylight": "day", "clear_dusk": "dusk"}[p]; f = b2 / f"{p}-F.ll"
    go(f"old HLP {q}", r1 / f"{p}-F.ll", r1 / f"{p}-HLP.ll", {}, "facade_fs", {"changed": 1}, {"changed": 1}, declares=["air.simd_is_helper_thread"])
    for m in ("COPY", "TRUE"): go(f"B2 {m} {q}", f, b2 / f"{p}-{m}.ll", B2, "n01_facade_fs", {}, {})
    # First run declared SAME and was refuted: this library holds an extra @llvm.global_ctors (real-first.log). Changed afterwards.
    go(f"B2 UNUSED {q}", f, b2 / f"{p}-UNUSED.ll", B2, "n01_facade_fs", {"module_differs": 1}, {"module_differs": 1})
    go(f"B2 FALSE {q}", f, b2 / f"{p}-FALSE.ll", B2, "n01_facade_fs", {}, {"changed": 2, "only_a": 1})
    c = {"daylight": (85, 18, 18), "clear_dusk": (75, 11, 10)}[p]
    for m, k, extra, ent in (("FC", c[1], [], []), ("DUMMY", c[2], ["n01_dummy_fs"], ["n01_dummy_fs"])):
        # module: function-constant list, three globals
        go(f"B2 {m} {q}", f, b2 / f"{p}-{m}.ll", B2, "n01_facade_fs", {"changed": c[0], "module_differs": 4}, {"changed": k, "module_differs": 4},
           added=[*B2, *extra, f"_GLOBAL__sub_I_{p}_{m}.metal"], entries=["n01_facade_fs", *ent])
with open(J / "real.csv", "w", newline="") as h:
    w = csv.writer(h); w.writerow("label a b F_functions raw_text_differs lib lib_problems chain_a chain_b chain chain_problems neutral declared".split()); w.writerows(rows)
n = [r[0] for r in rows if r[11] == "neutral"]; d = [r[0] for r in rows if r[11] != "neutral"]
print(f"neutral {len(n)}: {', '.join(n)}\nNOT neutral {len(d)}: {', '.join(d)}\nunexpected {bad}"); sys.exit(bool(bad))
