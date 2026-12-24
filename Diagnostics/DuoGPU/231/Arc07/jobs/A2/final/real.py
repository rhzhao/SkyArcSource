#!/usr/bin/env python3
"""airfull.py on every existing .ll that A2 or B2 relied on. Read only."""
import csv, sys
from pathlib import Path
J = Path(__file__).resolve().parent; sys.path.insert(0, str(J)); import airfull as N
D = J.parents[2]; r1, r2, b2 = D / "tools/hlp/r1", D / "tools/hlp/r2", D / "jobs/B2/constants/air"
A2 = {"hlp_" + n: n for n in ("facade_fs", "f1_landscape", "f1_forward", "kovik_surface", "district_paving", "facade_glass")}
B2 = {"n01_facade_fs": "facade_fs", "n01_landscape": "f1_landscape", "n01_forward": "f1_forward", "n01_paving": "district_paving"}
M = {}; load = lambda p: M.setdefault(p, N.Module(p)); rows = []; ok = True
def go(tag, a, b, names, entry, expect_lib, expect_chain):
    global ok
    x, y = load(a), load(b); L = N.lib(x, y, [n for n in names] if tag != "DUMMY" else [n for n in names] + ["n01_dummy"])
    K = N.chain(x, "facade_fs", y, entry, names)
    good = (expect_lib is None or len(L["changed"]) == expect_lib) and (expect_chain is None or len(K["changed"]) == expect_chain) and not L["missing"] and not K["leak"]
    ok &= good
    rows.append([a.name if a.parent != r1 else "r1/" + a.name, b.name if b.parent != r1 else "r1/" + b.name, L["functions"], L["raw_text_differs"], len(L["changed"]), " ".join(L["added"]), K["functions"][0], K["functions"][1], len(K["changed"]), " ".join(K["changed"]), " ".join(K["only_a"] + K["only_b"]), L["module_differs"]])
    print("PASS" if good else "FAIL", rows[-1])
go("", r1 / "daylight-F.ll", r2 / "F.ll", {}, "facade_fs", 0, 0)
for p in ("daylight", "clear_dusk"): go("", r1 / f"{p}-F.ll", r1 / f"{p}-HLP.ll", {}, "facade_fs", 1, 1)
go("", r2 / "F.ll", r2 / "COPY.ll", A2, "hlp_facade_fs", 0, 0)
go("", r2 / "F.ll", r2 / "HLP.ll", A2, "hlp_facade_fs", 0, 1)
for p in ("daylight", "clear_dusk"):
    for m, e in (("COPY", (0, 0)), ("TRUE", (0, 0)), ("UNUSED", (0, 0)), ("FALSE", (0, None)), ("FC", (None, None)), ("DUMMY", (None, None))):
        go(m, b2 / f"{p}-F.ll", b2 / f"{p}-{m}.ll", B2, "n01_facade_fs", *e)
a, b = load(r2 / "F.ll"), load(b2 / "daylight-F.ll")
x = N.lib(a, b); strip = lambda t: N.re.sub(r"!\d+|(?<= )#\d+", "", t)
decl = lambda m, n: N.re.sub(r"\bmustprogress ", "", m.canon(n))
print(f"same F source, two compiles: r2 vs B2, changed {len(x['changed'])} of 208, of these {sum(decl(a, n) != decl(b, n) for n in a.fn)} remain after ignoring mustprogress, {sum(strip(a.fn[n]) != strip(b.fn[n]) for n in a.fn)} differ in body text; module facts differ {x['module_differs']}")
c = load(b2 / "daylight-FC.ll"); q = [n for n in b.fn if b.canon(n) != c.canon(n)]; print(f"B2 FC, day: {len(q)} differ in full text, {sum(strip(b.fn[n]) != strip(c.fn[n]) for n in q)} of them in body text, {sum(strip(b.fn[n]) == strip(c.fn[n]) for n in q)} only in attributes")
print("  r2:", a.head()[:2], a.named["air.language_version"], a.node[N.MD.findall(a.named["air.language_version"])[0]]); print("  B2:", b.head()[1], b.node[N.MD.findall(b.named["air.language_version"])[0]])
with open(J / "real.csv", "w", newline="") as h:
    w = csv.writer(h); w.writerow("a b F_functions raw_text_differs lib_changed lib_added chain_a chain_b chain_changed chain_changed_names chain_one_side module_differs".split()); w.writerows(rows)
print("ALL PASS" if ok else "FAILED"); sys.exit(not ok)
