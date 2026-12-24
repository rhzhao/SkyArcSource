#!/usr/bin/env python3
"""T6: file-by-file list of the old F images that existed when jobs/A2/final/images.py was frozen. Counts only, no statistics.

Every maclab directory that existed at the cut-off and holds an image of one of the five poses must be named in GROUPS or OUT;
an unnamed one is an error (it stopped the first run, images-first.log). Directories created later are skipped by date.
Runs of a separate prototype with its own host and protocol are exceptions even when their route is F.
Membership is then checked against the records: platform.txt, observed.csv, routes.csv, draws.csv, log, file times, and the
hash lists written before the cut-off. A directory name alone never makes an image an F image."""
import csv, hashlib, re, sys, time
from collections import Counter
from pathlib import Path
J = Path(__file__).resolve().parent; D = J.parents[2]; L = D / "maclab"; S = ("211", "325", "490", "565", "610")
SIZE = 1536 * 1081 * 4; SHA_F = "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest(); hm = lambda t: time.strftime("%H:%M:%S", time.localtime(t))
old = D / "jobs/A2/final/images.py"; CUT = old.stat().st_mtime
assert sha(old) in (D / "jobs/A2/final/handoff.sha256").read_text() and hm(CUT) == "04:09:49"
names = lambda s: s.split()
GROUPS = {
    "F plain": names("r2b-f r2b-f2 r2b-f3 r2c-f r2c-f2 r2p-f r2p-f2 ff8-a ff8-b ff123-a ff123-b ff123-c r3a-f r3b-f r3c-f r3d-f gl3a-f gl3b-f gl3c-f gl3d-f gl3e-f gl3f-f"),
    "F plain, missed before": names("fmobile01 stage1-ref1 stage1-ref2"),
    "F with stage read-back, missed before": names("stage1-a stage1-b stage1-c"),
}
OUT = {
    "other route": names("r2b-hlp r2b-tile r2c-hlp r2p-p1a r2p-p1b") + [f"r3{b}-{a}" for b in "abcd" for a in ("copy", "true", "fc")] + [f"gl3{b}-{a}" for b in "abcdef" for a in ("copy", "hlp")],
    "desktop face budget, entry test": ["test01"],
    "exception: full-scene prototype": [f"xfull0{i}-{x}" for i in "12" for x in names("F1 F2 B C D N")],
    "exception: scene-identity prototype": names("xscene-01 xscene-02 xscene-03"),
    "exception: geometry-split prototype": names("d3cut01-f1 d3cut01-f2 d3cut01-split"),
    "renamed copies for the blind review": ["blind"],
}
have = {d.name for d in L.iterdir() if d.is_dir() and d.stat().st_birthtime < CUT and any(True for s in S for _ in d.glob(f"{s}-*.bgra"))}
named = [n for g in (GROUPS, OUT) for v in g.values() for n in v]
unknown, absent = sorted(have - set(named)), sorted(set(named) - have)
if unknown or absent or len(named) != len(set(named)): sys.exit(f"UNRECOGNISED directories {unknown}, absent {absent}, named twice {sorted(n for n, k in Counter(named).items() if k > 1)}")
locks = {}
for m in sorted([*D.glob("analysis/*.sha256"), *D.glob("analysis/*/*.sha256"), *D.glob("analysis/*/SHA256SUMS"), *D.glob("maclab/*.sha256"), *D.glob("jobs/*/*/*.sha256")], key=lambda p: p.stat().st_mtime):
    if m.stat().st_mtime > CUT: continue
    for l in m.read_text().splitlines():
        k = re.match(r"([0-9a-f]{64})  (?:.*?/)?maclab/([\w-]+/\d+-\d+\.bgra)$", l)
        if k: locks.setdefault(k[2], []).append((k[1], m.relative_to(D)))
plat = sha(L / "r2p-f/platform.txt"); pose = {}; files, runs, bad = [], [], []
def check(x, why):
    if not x: bad.append(why)
for group, dirs in GROUPS.items():
    for n in dirs:
        d = L / n; obs = list(csv.DictReader(open(d / "observed.csv"))); log = (D / "logs" / f"{n}.log").read_text(errors="replace")
        check(sha(d / "platform.txt") == plat, f"{n}: platform"); check("LAB_LINK" not in log, f"{n}: another library linked"); check("test result: ok. 1 passed; 0 failed" in log, f"{n}: run did not finish")
        for k, t in (("routes.csv", lambda r: r["mode"] == "F" and r["shader"] == SHA_F), ("draws.csv", lambda r: r["alternate"] == "0")):
            if (d / k).exists(): check(all(map(t, csv.DictReader(open(d / k)))), f"{n}: {k}")
            else: check(n == "fmobile01", f"{n}: {k} absent")
        t = [(float(r["gpu_start"]), float(r["gpu_end"])) for r in obs]
        check(all(a < b for a, b in t) and all(t[i][1] <= t[i + 1][0] for i in range(len(t) - 1)), f"{n}: GPU times not increasing"); runs.append((t[0][0], t[-1][1], n))
        for s in S:
            for p in sorted(d.glob(f"{s}-*.bgra")):
                rep = str(int(p.stem.split("-")[1])); r = [r for r in obs if r["serial"] == s and r["rep"] == rep]; st = p.stat(); rel = f"{n}/{p.name}"
                check(len(r) == 1 and r[0]["role"] == "read" and r[0]["library"] == "2" and r[0]["origin"] == "F" and r[0]["sha"] == SHA_F and r[0]["rt"] == r[0]["planar"] == "true", f"{rel}: record")
                key = tuple(r[0][k] for k in ("t", "eye_x", "eye_y", "eye_z", "px", "py", "pz")); check(pose.setdefault(s, key) == key, f"{rel}: camera"); check(st.st_size == SIZE, f"{rel}: size")
                check(max(st.st_mtime, st.st_birthtime) < CUT, f"{rel}: later than the cut-off"); h = sha(p); k = locks.get(rel, []); check(all(a == h for a, _ in k), f"{rel}: differs from an earlier hash list")
                files.append([group, n, s, rep, hm(st.st_birthtime), hm(st.st_mtime), r[0]["uploads"], r[0]["charged"], h, str(k[0][1]) if k else "none: file time and run record only"])
runs.sort(); check(all(runs[i][1] < runs[i + 1][0] for i in range(len(runs) - 1)), "two runs overlap or repeat")
ref = {s: sha(L / f"r2p-f/{s}-0001.bgra") for s in S}
for f in files: f.append("equal" if f[8] == ref[f[2]] else "DIFFERENT")
if bad: print("\n".join(bad)); sys.exit("CHECK FAILED")
print(f"cut-off {hm(CUT)}; {len(have)} directories named one by one, {len(runs)} F runs, separate and in time order; {len(files)} F images checked")
for s in S:
    v = [f for f in files if f[2] == s]; print(f"pose {s}: {len({f[1] for f in v})} runs, {len(v)} images, different from r2p-f: {[f'{f[1]}/{f[2]}-{int(f[3]):04d}' for f in v if f[-1] != 'equal']}")
v = [f for f in files if f[2] == "565"]
for g in GROUPS:
    w = [f for f in v if f[0] == g]; print(f"  565 {g}: {len({f[1] for f in w})} runs, {len(w)} images; static {sum(f[6] == '0' for f in w)}, during upload {[f[1] + '/' + f[3] for f in w if f[6] != '0']}; no earlier hash list {[f[1] + '/' + f[3] for f in w if f[9].startswith('none')]}")
print("  left out:", {k: len(x) for k, x in OUT.items()})
c = [L / f"gl3{b}-copy/565-0001.bgra" for b in "abcdef"]; print("  A2 COPY at 565, listed separately:", [p.parent.name for p in c if sha(p) != ref["565"]], "of 6 runs different")
with open(J / "old_f_files.csv", "w", newline="") as h:
    w = csv.writer(h); w.writerow("group run serial rep born modified uploads upload_bytes sha256 first_hash_list_before_cutoff versus_r2p_f".split()); w.writerows(files)
with open(J / "left_out.csv", "w", newline="") as h:
    w = csv.writer(h); w.writerow(["run", "reason", "images_at_565", "born"]); w.writerows([n, k, len(list((L / n).glob("565-*.bgra"))), hm((L / n).stat().st_birthtime)] for k, x in OUT.items() for n in x)
print("LIST CLOSED")
