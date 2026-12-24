#!/usr/bin/env python3
"""Scope of the gl3d-COPY pixel. Reads archived Mac images and ledgers, runs nothing on a GPU."""
import csv, hashlib, re, sys
from collections import Counter, defaultdict
from pathlib import Path
J = Path(__file__).resolve().parent; D = J.parents[2]; L = D / "maclab"; W, H = 1536, 1081
S = ("211", "325", "490", "565", "610"); ok = True
def want(n, x):
    global ok; ok &= bool(x); print("PASS" if x else "FAIL", n)
sha = lambda b: hashlib.sha256(b).hexdigest()
img = defaultdict(list)                                   # (arm, serial) -> [(process, file, digest)]
def arm(n):
    if re.fullmatch(r"(gl3[a-f]|r3[a-d])-f|r2[bcp]-f\d?|ff8-[ab]|ff123-[abc]", n): return "F"
    m = re.fullmatch(r"gl3[a-f]-(copy|hlp)", n)
    if m: return "A2 " + m[1].upper()
    m = re.fullmatch(r"r3[a-d]-(copy|true)", n)
    return "B2 " + m[1].upper() if m else None
for d in sorted(L.iterdir()):
    a = arm(d.name)
    if a:
        for s in S:
            for p in sorted(d.glob(f"{s}-*.bgra")):
                b = p.read_bytes(); assert len(b) == W * H * 4
                img[a, s].append((d.name, p, sha(b)))
rows = []; ref = {}
for s in S:
    ref[s] = Counter(x[2] for x in img["F", s]).most_common(1)[0][0]
    for a in ("F", "A2 COPY", "A2 HLP", "B2 COPY", "B2 TRUE"):
        v = img[a, s]; off = [x for x in v if x[2] != ref[s]]
        rows.append([a, s, len(v), len({x[0] for x in v}), len(off), " ".join(f"{x[0]}/{x[1].stem}" for x in off)]); print(rows[-1])
gl = [(a, s, x) for (a, s), v in img.items() for x in v if x[0].startswith("gl3")]
want("gl3: 18 processes, 90 images", len(gl) == 90 and len({x[0] for _, _, x in gl}) == 18)
odd = [(a, s, x) for a, s, x in gl if x[2] != ref[s]]
want(f"gl3: only odd image {[(a, s, x[0]) for a, s, x in odd]}", [(a, s, x[0]) for a, s, x in odd] == [("A2 COPY", "565", "gl3d-copy")])
base = next(x[1] for x in img["F", "565"] if x[2] == ref["565"]).read_bytes(); b = odd[0][2][1].read_bytes()
d = [(i // 4 % W, i // 4 // W, "BGRA"[i % 4], base[i], b[i]) for i in range(len(b)) if b[i] != base[i]]
want(f"one channel differs: {d}", d == [(259, 732, "B", 98, 99)])
hits = [[r["serial"], r["page"]] for r in csv.DictReader(open(L / "gl3d-copy/draws.csv")) if r["serial"] == "565"]
same = {n: (L / f"gl3d-copy/{n}").read_bytes() == (L / f"gl3a-copy/{n}").read_bytes() for n in ("draws.csv", "routes.csv", "platform.txt")}
want(f"gl3d-copy ledgers equal gl3a-copy: {same}", all(same.values()))
# how surprising is one odd COPY process, given F at the same pose?
nF = len({x[0] for x in img["F", "565"]}); kF = len({x[0] for x in img["F", "565"] if x[2] != ref["565"]})
p = 6 / (nF + 6) if kF == 0 else None     # given one odd process among nF + 6, chance that it is a COPY one
print(f"pose 565 by process: F {kF}/{nF}, A2 COPY 1/6; one-sided Fisher p = {p:.3f}" if p else "F also odd")
# G4 ledger facts
lock = (D / "analysis/glass1/SHA256SUMS").read_text(); ex = sorted(L.glob("gl3*/EXPERIMENT.txt"))
print("G4: EXPERIMENT.txt files", len(ex), "locked", sum(f"{e.parent.name}/EXPERIMENT.txt" in lock for e in ex))
print("G4: historical.csv locked", "lab2a/historical.csv" in (D / "analysis/history1/inputs.sha256").read_text())
print("G4: platform.txt says actual=F for alternates", sum("actual=F" in (L / f"gl3{c}-{m}/platform.txt").read_text() for c in "abcdef" for m in ("copy", "hlp")), "of 12")
src = {m: sha((D / f"jobs/A2/fix/out/daylight-{m}.metal").read_bytes()) for m in ("COPY", "HLP")}
for m in src:
    want(f"{m}: routes and compiled AIR source use the A2/fix text", all({r["shader"] for r in csv.DictReader(open(L / f"gl3{c}-{m.lower()}/routes.csv"))} == {src[m]} for c in "abcdef") and sha((D / f"tools/hlp/r2/{m}.metal").read_bytes()) == src[m])
print("route modes:", Counter(r["mode"] for c in "abcdef" for m in ("copy", "hlp") for r in csv.DictReader(open(L / f"gl3{c}-{m}/routes.csv"))))
with open(J / "images.csv", "w", newline="") as h:
    w = csv.writer(h); w.writerow("arm serial images processes off_F_majority which".split()); w.writerows(rows)
print("ALL PASS" if ok else "FAILED"); sys.exit(not ok)
