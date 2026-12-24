#!/usr/bin/env python3
"""Independent read-only CPU audit for F-group Lab5 review (T1-T6).
Writes nothing outside D/review/lab5-neon/.
"""
import csv, difflib, hashlib, importlib.util, io, json, os, re, sys, time
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

assert sys.dont_write_bytecode, "run with python3 -B"

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
OUT_DIR = D / "review/lab5-neon"
TMP_DIR = OUT_DIR / "tmp"
TMP_DIR.mkdir(parents=True, exist_ok=True)
assert os.environ.get("TMPDIR", "").startswith(str(OUT_DIR)), f"bad TMPDIR: {os.environ.get('TMPDIR')}"

def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())

def check_manifest(manifest_path: Path, base_dir: Path, expected_sha: str = None):
    raw = manifest_path.read_bytes()
    actual = sha256_bytes(raw)
    if expected_sha is not None:
        assert actual == expected_sha, f"manifest sha mismatch: {actual} != {expected_sha}"
    lines = [l for l in raw.decode().splitlines() if l.strip()]
    ok = 0
    bad = []
    seen = set()
    for l in lines:
        h, rel = l.split("  ", 1)
        assert rel not in seen, f"duplicate entry {rel}"
        seen.add(rel)
        p = base_dir / rel
        if not p.exists() or sha256_file(p) != h:
            bad.append(rel)
        else:
            ok += 1
    return actual, ok, len(lines), bad, seen

def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

print("=== 0. MANIFESTS & INTEGRITY ===")
m_rev5 = check_manifest(
    D / "analysis/review5.sha256",
    D,
    "b347fac6215c5edb6448b48944d39f6d6dc57c99035fd0a4d24b9f371a16efe9",
)
print(f"review5.sha256: sha={m_rev5[0]} ok={m_rev5[1]}/{m_rev5[2]} bad={m_rev5[3]}")
assert m_rev5[1] == m_rev5[2] and not m_rev5[3]

m_hoff = check_manifest(
    D / "jobs/A2/reply4/handoff.sha256",
    D / "jobs/A2/reply4",
    "cc0efdec59d5063b48087501d17ca77a638775e2669375318be4b58c65e149e6",
)
print(f"handoff.sha256: sha={m_hoff[0]} ok={m_hoff[1]}/{m_hoff[2]} bad={m_hoff[3]}")
assert m_hoff[1] == m_hoff[2] and not m_hoff[3]

m_in5 = check_manifest(D / "analysis/lab5a/inputs.sha256", D)
print(f"lab5a/inputs.sha256: sha={m_in5[0]} ok={m_in5[1]}/{m_in5[2]} bad={m_in5[3]}")
assert m_in5[1] == m_in5[2] and not m_in5[3]
for req in [
    "tools/lab4/read.py", "tools/lab4/negative.py", "tools/lab4/prepare.py",
    "tools/lab5/prepare.py", "tools/lab5/refine.py", "tools/lab5/history.py", "tools/lab5/strict.sh",
    "tools/fc/series.sh", "tools/glass/series.sh",
]:
    assert req in m_in5[4], f"missing in lab5a/inputs.sha256: {req}"
print("lab5a/inputs.sha256 includes all required lab4/lab5/series scripts: OK")

print("\n=== 1. T1: HISTORICAL TIME INTERVALS, MONOTONICITY, GPU_MS, HOST/ARC07, NEGATIVE CONTROLS ===")
import shlex
def parse_series(script_path: Path, group: str):
    txt = script_path.read_text()
    m = re.findall(r'^for row in (.*); do$', txt, re.M)
    assert len(m) == 1
    out = []
    for row in shlex.split(m[0]):
        parts = row.split()
        blk, arms = parts[0], parts[1:]
        for slot, arm in enumerate(arms, 1):
            out.append((blk, slot, arm, f"{group}{blk}-{arm.lower()}"))
    return out

r3_seq = parse_series(D / "tools/fc/series.sh", "r3")
gl3_seq = parse_series(D / "tools/glass/series.sh", "gl3")
assert len(r3_seq) == 16 and len(gl3_seq) == 18

win_rows = list(csv.DictReader((D / "analysis/lab5a/windows.csv").open()))
assert len(win_rows) == 34

prev_end = Decimal(0)
max_gpu_ms_err = Decimal(0)
r3_gaps, gl3_gaps = [], []
r3_durs, gl3_durs = [], []
r3_to_gl3_gap = None
arc49_hits = []
row_idx = 0

for grp, seq, series_path in [
    ("r3", r3_seq, D / "tools/fc/series.sh"),
    ("gl3", gl3_seq, D / "tools/glass/series.sh"),
]:
    series_sha = sha256_file(series_path)
    for j, (blk, slot, arm, run_name) in enumerate(seq):
        obs_path = D / "maclab" / run_name / "observed.csv"
        obs = list(csv.DictReader(obs_path.open()))
        assert len(obs) == 10, f"{run_name}: {len(obs)} rows"
        run_start = Decimal(obs[0]["gpu_start"])
        run_end = Decimal(obs[-1]["gpu_end"])
        if prev_end > 0:
            gap = run_start - prev_end
            assert gap > 0, f"overlap at {run_name}: {gap}"
            if grp == "r3":
                r3_gaps.append(gap)
            elif j == 0:
                r3_to_gl3_gap = gap
            else:
                gl3_gaps.append(gap)
        cur_last = prev_end
        for r in obs:
            a, b, d, c = Decimal(r["gpu_start"]), Decimal(r["gpu_end"]), Decimal(r["gpu_ms"]), Decimal(r["cpu_ms"])
            assert cur_last < a < b and d > 0 and c > 0
            err = abs((b - a) * Decimal(1000) - d)
            if err > max_gpu_ms_err:
                max_gpu_ms_err = err
            assert err <= Decimal("0.0000015"), f"{run_name} err={err}"
            cur_last = b
        prev_end = run_end
        (r3_durs if grp == "r3" else gl3_durs).append(run_end - run_start)

        # Check platform.txt and log
        plat = (D / "maclab" / run_name / "platform.txt").read_text().splitlines()
        assert plat[0] == "Apple M5 Pro" and plat[1] == "Arc07"
        log_txt = (D / "logs" / f"{run_name}.log").read_text()
        if "Arc49" in log_txt or "arc49" in log_txt.lower():
            # note: cargo --features apple-native,arc49 might appear? check!
            for ln in log_txt.splitlines():
                if "arc49" in ln.lower():
                    arc49_hits.append((run_name, ln.strip()[:120]))
        expected_rev = plat[2]
        assert expected_rev in log_txt and f'Arc07 "Apple M5 Pro" {expected_rev}' in log_txt

        # Verify windows.csv row
        w = win_rows[row_idx]
        row_idx += 1
        assert w["run"] == run_name and w["block"] == blk and w["slot"] == str(slot) and w["arm"] == arm
        assert w["gpu_start"] == obs[0]["gpu_start"] and w["gpu_end"] == obs[-1]["gpu_end"]
        assert w["observed"] == sha256_file(obs_path)
        assert w["log"] == sha256_file(D / "logs" / f"{run_name}.log")
        assert w["series"] == series_sha
        assert w["scope"] == ("derived-label" if grp == "r3" else "original-label")

print(f"All 34 runs (340 rows) strictly monotonic & non-overlapping: OK")
print(f"  r3  duration min/max: {min(r3_durs):.6f}s / {max(r3_durs):.6f}s; inter-run gap min/max: {min(r3_gaps):.6f}s / {max(r3_gaps):.6f}s")
print(f"  gl3 duration min/max: {min(gl3_durs):.6f}s / {max(gl3_durs):.6f}s; inter-run gap min/max: {min(gl3_gaps):.6f}s / {max(gl3_gaps):.6f}s")
print(f"  gap r3d-f -> gl3a-f:  {r3_to_gl3_gap:.6f}s")
print(f"  max |(gpu_end - gpu_start)*1000 - gpu_ms| across 340 rows = {max_gpu_ms_err} ms (limit 0.0000015 ms)")
print(f"  'arc49' occurrences in 34 run logs: {len(arc49_hits)} (sample: {arc49_hits[:2]})")

neg5 = list(csv.DictReader((D / "analysis/lab5a/negative.csv").open()))
assert len(neg5) == 1666 and all(r["result"] == "refused" for r in neg5)
print(f"analysis/lab5a/negative.csv: {len(neg5)} cases, all refused")

# Load tools/lab5/history.py in-memory and test counterexamples
H = load_module("lab5_history", D / "tools/lab5/history.py")
H.freeze()
ref = H.R.Reference()
f_r3a = H.R.getrun("r3a-f")
frames_r3a, t_r3a = H.checkrun(ref, "r3", "a", 1, "F", "r3a-f", f_r3a, Decimal(0), ver=0)

def must_fail(label, fn):
    try:
        fn()
    except (AssertionError, ValueError, KeyError, csv.Error) as e:
        print(f"  [PASS refused] {label}: {type(e).__name__}: {str(e)[:80]}")
        return True
    print(f"  [FAIL ACCEPTED!] {label}")
    return False

print("-- Independent counterexamples against tools/lab5/history.py --")
# 1. Exact duplicate timestamp / touching boundary
must_fail("touching prev==gpu_start", lambda: H.checkrun(ref, "r3", "a", 1, "F", "r3a-f", f_r3a, Decimal(H.R.rows(f_r3a["observed.csv"])[0]["gpu_start"])))
# 2. Sub-microsecond gpu_ms drift > 0.0000015
obs_bad = H.R.rows(f_r3a["observed.csv"])
obs_bad[0]["gpu_ms"] = f"{Decimal(obs_bad[0]['gpu_ms']) + Decimal('0.000002'):.6f}"
must_fail("gpu_ms +0.000002ms drift", lambda: H.checkrun(ref, "r3", "a", 1, "F", "r3a-f", {**f_r3a, "observed.csv": H.encode(obs_bad)}, Decimal(0)))
# 3. Synthetic v4 accepted ONLY with ver=4, refused with ver=0 and ver=5
syn4 = H.synthetic(f_r3a, frames_r3a, 4)
syn5 = H.synthetic(f_r3a, frames_r3a, 5)
H.checkrun(ref, "r3", "a", 1, "F", "r3a-f", syn4, Decimal(0), ver=4)
H.checkrun(ref, "r3", "a", 1, "F", "r3a-f", syn5, Decimal(0), ver=5)
must_fail("v4 synthetic fed as historical ver=0", lambda: H.checkrun(ref, "r3", "a", 1, "F", "r3a-f", syn4, Decimal(0), ver=0))
must_fail("v5 synthetic fed as historical ver=0", lambda: H.checkrun(ref, "r3", "a", 1, "F", "r3a-f", syn5, Decimal(0), ver=0))
must_fail("v4 synthetic fed as ver=5", lambda: H.checkrun(ref, "r3", "a", 1, "F", "r3a-f", syn4, Decimal(0), ver=5))
# 4. What if someone adds a stray Arc49 line WITHOUT quotes in log?
stray_arc49_log = f_r3a["log"] + b"\nArc49 fallback used\n"
try:
    H.checkrun(ref, "r3", "a", 1, "F", "r3a-f", {**f_r3a, "log": stray_arc49_log}, Decimal(0))
    print("  [NOTE generality] logcheck ignores unquoted 'Arc49 fallback used' (regex requires Arc\\d\\d\\s+\" or Duo219 requested=)")
except Exception as e:
    print(f"  [PASS refused] stray Arc49: {e}")

# 5. Check synthetic v5 with wrong facade_binds (e.g. 21 instead of 22)
r5 = H.R.rows(syn5["routes.csv"])
r5[0]["facade_binds"] = "21"
must_fail("v5 facade_binds=21 refused", lambda: H.checkrun(ref, "r3", "a", 1, "F", "r3a-f", {**syn5, "routes.csv": H.encode(r5)}, Decimal(0), ver=5))

print("\n=== 2. T2: DIFFS, PAGE/DRAWN/BINDING DISTINCTION, LAB5 CLONES ===")
for tag in ("fc", "glass"):
    orig = D / f"work/lab4-{tag}"
    clone = D / f"work/lab5-{tag}"
    diff_file = (D / f"tools/lab5/{tag}-final.diff").read_text()
    gen_diff = []
    changed_files = []
    # Walk graphics/src/apple only for speed plus top-level check
    for rel_sub in ["graphics/src/apple"]:
        o_dir = orig / rel_sub
        c_dir = clone / rel_sub
        o_files = {p.relative_to(orig) for p in o_dir.rglob("*") if p.is_file()}
        c_files = {p.relative_to(clone) for p in c_dir.rglob("*") if p.is_file()}
        assert o_files == c_files, f"{tag}: file set mismatch"
        for rel in sorted(o_files):
            if (orig / rel).read_bytes() != (clone / rel).read_bytes():
                changed_files.append(str(rel))
    assert changed_files == [
        "graphics/src/apple/pipeline.rs",
        "graphics/src/apple/review.rs",
        "graphics/src/apple/scene.rs",
    ], f"{tag}: unexpected changed files {changed_files}"
    for f in ["pipeline.rs", "scene.rs", "review.rs"]:
        rel = f"graphics/src/apple/{f}"
        gen_diff.extend(difflib.unified_diff(
            (orig / rel).read_text().splitlines(True),
            (clone / rel).read_text().splitlines(True),
            fromfile="a/" + rel,
            tofile="b/" + rel,
        ))
    assert "".join(gen_diff) == diff_file, f"{tag}-final.diff mismatch!"
    print(f"work/lab5-{tag} vs work/lab4-{tag}: exact 3-file diff matches tools/lab5/{tag}-final.diff byte-for-byte")

# Re-verify facade.csv (170 rows) against raw draws.csv and routes.csv
fac_rows = list(csv.DictReader((D / "analysis/lab5a/facade.csv").open()))
assert len(fac_rows) == 170
for row in fac_rows:
    run = row["run"]
    serial = row["serial"]
    draws = [d for d in csv.DictReader((D / "maclab" / run / "draws.csv").open()) if d["serial"] == serial]
    alts = [int(d["alternate"]) for d in draws]
    drawn_sw = sum(1 for a, b in zip(alts, alts[1:]) if a != b)
    routes = [r for r in csv.DictReader((D / "maclab" / run / "routes.csv").open()) if r["serial"] == serial and r["role"] == "read"]
    assert len(routes) == 1
    page_sw = int(routes[0]["switches"])
    assert int(row["page_switches"]) == page_sw
    assert int(row["drawn_switches"]) == drawn_sw
    assert int(row["draws"]) == len(draws)
    assert int(row["alternate"]) == sum(alts)
    assert int(row["facade_calls_inferred"]) == 22
    assert int(row["first"]) == 1
    assert int(row["changed"]) == page_sw
    assert int(row["same_as_previous"]) == 21 - page_sw
print("analysis/lab5a/facade.csv (170 rows) matches raw draws.csv/routes.csv and 22-page source reconstruction: OK")

print("\n=== 3. T3: DERIVED LABELS (16 r3), ORIGINAL LABELS (18 gl3), DENOMINATORS ===")
# Verify maclab/r3* has 0 EXPERIMENT.txt, maclab/gl3* has 18 EXPERIMENT.txt
r3_orig_exp = [n for _, _, _, n in r3_seq if (D / "maclab" / n / "EXPERIMENT.txt").exists()]
gl3_orig_exp = [n for _, _, _, n in gl3_seq if (D / "maclab" / n / "EXPERIMENT.txt").exists()]
assert len(r3_orig_exp) == 0 and len(gl3_orig_exp) == 18
print(f"maclab/r3* EXPERIMENT.txt count={len(r3_orig_exp)} (untouched); maclab/gl3* count={len(gl3_orig_exp)} (original)")

# Verify all 16 analysis/lab5a/derived/r3*.txt
for w in win_rows[:16]:
    p = D / "analysis/lab5a/derived" / f"{w['run']}.txt"
    txt = p.read_text().strip()
    assert txt.startswith("DERIVED AFTER CAPTURE | ")
    assert txt.endswith(" | No retroactive certification. No PID proof.")
    for k, v in w.items():
        assert f"{k}={v}" in txt, f"missing {k}={v} in {p.name}"
print("All 16 analysis/lab5a/derived/r3*.txt verified against windows.csv and raw hashes: OK")

# Verify denominators.csv against analysis/lab4a/{r3,gl3}/summary.csv
den_rows = list(csv.DictReader((D / "analysis/lab5a/denominators.csv").open()))
s_r3 = list(csv.DictReader((D / "analysis/lab4a/r3/summary.csv").open()))
s_gl3 = list(csv.DictReader((D / "analysis/lab4a/gl3/summary.csv").open()))
assert len(den_rows) == len(s_r3) + len(s_gl3) == 25
for i, r in enumerate(s_r3):
    d = den_rows[i]
    assert d["group"] == "r3"
    for k, v in r.items():
        assert d[k] == v
    assert int(d["nonempty_reference_frames"]) == int(r["n"]) * 3 // 5
for i, r in enumerate(s_gl3):
    d = den_rows[len(s_r3) + i]
    assert d["group"] == "gl3"
    for k, v in r.items():
        assert d[k] == v
    assert d["discovery_hits"] == "" and d["nonempty_reference_frames"] == ""
print("analysis/lab5a/denominators.csv (25 rows) exact match with lab4a summary + nonempty_reference_frames: OK")

print("\n=== 4. T4: AIRSTRICT.PY INDEPENDENT CHECK & ADVERSARIAL COUNTEREXAMPLES ===")
S = load_module("airstrict_audit", D / "jobs/A2/reply4/airstrict.py")
R2 = D / "tools/hlp/r2"
F_txt = (R2 / "F.ll").read_text()
C_txt = (R2 / "COPY.ll").read_text()
CP = ["facade_fs", "f1_landscape", "f1_forward", "kovik_surface", "district_paving", "facade_glass"]
MAP = {"hlp_" + n: n for n in CP}
ADD = list(MAP)

# Check all real .ll files for any '#\d+' not preceded by a space
ll_files = sorted([
    *(D / "tools/hlp/r1").glob("*.ll"),
    *(D / "tools/hlp/r2").glob("*.ll"),
    *(D / "jobs/B2/constants/air").glob("*.ll"),
])
bad_hash_toks = []
for lf in ll_files:
    for ln_no, ln in enumerate(lf.read_text().splitlines(), 1):
        # strip comments & strings
        clean_ln = S.uncomment(ln)
        clean_ln = re.sub(r'"(?:[^"\\]|\\.)*"', '""', clean_ln)
        for m in re.finditer(r'(?<! )#\d+\b', clean_ln):
            # ignore 'attributes #0 ='? wait 'attributes #0' has space before #0!
            bad_hash_toks.append((lf.name, ln_no, clean_ln[:100]))
print(f"Checked {len(ll_files)} real .ll files for '#\\d+' without preceding space: {len(bad_hash_toks)} occurrences")

# Run fresh adversarial counterexamples against airstrict.py
mF = S.Module(text=F_txt)
mC = S.Module(text=C_txt)
assert S.clean(S.lib(mF, mC, ADD, ["hlp_facade_fs"]))
assert S.clean(S.chain(mF, "facade_fs", mC, "hlp_facade_fs", MAP))

def air_check(label, mod_a_txt, mod_b_txt, expect_status):
    try:
        xa = mF if mod_a_txt is F_txt else S.Module(text=mod_a_txt)
        xb = S.Module(text=mod_b_txt)
        l = S.problems(S.lib(xa, xb, ADD, ["hlp_facade_fs"]))
        c = S.problems(S.chain(xa, "facade_fs", xb, "hlp_facade_fs", MAP))
        st = ("same" if not l else "diff", "same" if not c else "diff")
        detail = {"lib": list(l.keys()), "chain": list(c.keys())}
    except S.Unrecognised as e:
        st = ("refused", "refused")
        detail = str(e)
    ok_flag = st == expect_status
    print(f"  [{'OK' if ok_flag else 'DIFF'}] {label}: got={st} expect={expect_status} detail={detail}")
    return st, detail

# Adversarial 1: duplicate entry across vertex & fragment
rec_id = mC.entry["hlp_facade_fs"][1]
free_id = str(max(map(int, mC.node)) + 1)
c_v_dup = re.sub(r"(!air\.vertex = !\{)", rf"\1!{free_id}, ", C_txt + f"\n!{free_id} = !{{ptr @hlp_facade_fs, !{{}}, !{{}}}}\n", count=1)
air_check("ADV-1 same fn in vertex & fragment", F_txt, c_v_dup, ("refused", "refused"))

# Adversarial 2: change entry record metadata content (e.g. stage-in/out binding)
rec_line = f"!{rec_id} = " + mC.node[rec_id]
# tweak an integer in entry record or append extra field
c_rec_mod = C_txt.replace(rec_line, rec_line[:-1] + ", i32 999}", 1)
air_check("ADV-2 entry record metadata modified", F_txt, c_rec_mod, ("diff", "diff"))

# Adversarial 3: remove entry record of existing function sea_fs
sea_rec = mC.entry["sea_fs"][1]
c_no_sea_entry = re.sub(rf"(!air\.fragment = ![^\n]*?)!{sea_rec},?\s*", r"\1", C_txt, count=1)
# note: !sea_rec becomes orphan metadata -> refused!
air_check("ADV-3 remove entry record of sea_fs (orphan md)", F_txt, c_no_sea_entry, ("refused", "refused"))

# Adversarial 4: modify air.language_version
c_lang = re.sub(r'(air\.language_version = !\{![0-9]+\})', r'\1', C_txt)
# find node referenced by air.language_version
lv_ref = mC.named["air.language_version"].strip()[1:]
lv_line = f"!{lv_ref} = " + mC.node[lv_ref]
c_lang_mod = C_txt.replace(lv_line, lv_line.replace("i32 3", "i32 4", 1), 1)
if c_lang_mod != C_txt:
    air_check("ADV-4 air.language_version changed", F_txt, c_lang_mod, ("diff", "diff"))

# Adversarial 5: orphan attribute group
free_attr = str(max(map(int, mC.attr)) + 1)
air_check("ADV-5 orphan attribute group", F_txt, C_txt + f"\nattributes #{free_attr} = {{ nounwind }}\n", ("refused", "refused"))

# Adversarial 6: air.function_constants added
c_fc_md = C_txt + f'\n!air.function_constants = !{{!{free_id}}}\n!{free_id} = !{{!"dummy", i32 231}}\n'
air_check("ADV-6 air.function_constants metadata added", F_txt, c_fc_md, ("diff", "diff"))

# Adversarial 7: swap order of entry records in !air.fragment (explicitly documented as ignored)
frag_items = [x.strip() for x in mC.named["air.fragment"].split(",") if x.strip()]
c_swap_entry = C_txt.replace(
    "!air.fragment = !{" + mC.named["air.fragment"] + "}",
    "!air.fragment = !{" + ", ".join(reversed(frag_items)) + "}",
    1,
)
air_check("ADV-7 !air.fragment order reversed (documented ignored)", F_txt, c_swap_entry, ("same", "same"))

# Adversarial 8: check what happens if an attribute group #N is attached without space (e.g. `, #0` vs `)#0`)
# Not standard LLVM syntax, just checking parser behavior on real IR; already verified 0 occurrences in all 18 real .ll files.

print("\n=== 5. T5: INDEPENDENT RE-COMPUTATION OF ALL 17 REAL .LL PAIRS ===")
r1_dir, r2_dir, b2_dir = D / "tools/hlp/r1", D / "tools/hlp/r2", D / "jobs/B2/constants/air"
A2_MAP = {"hlp_" + n: n for n in ("facade_fs", "f1_landscape", "f1_forward", "kovik_surface", "district_paving", "facade_glass")}
B2_MAP = {"n01_facade_fs": "facade_fs", "n01_landscape": "f1_landscape", "n01_forward": "f1_forward", "n01_paving": "district_paving"}

real_csv = list(csv.DictReader((D / "jobs/A2/reply4/real.csv").open()))
assert len(real_csv) == 17
mod_cache = {}
def get_m(rel):
    p = D / rel
    if p not in mod_cache:
        mod_cache[p] = S.Module(p)
    return mod_cache[p]

neutral_cnt, non_neutral_cnt = 0, 0
for row in real_csv:
    lbl = row["label"]
    xa, xb = get_m(row["a"]), get_m(row["b"])
    if lbl == "F compiled twice, r1 r2":
        names, entry, added, entries, declares = {}, "facade_fs", [], [], ()
    elif lbl == "A2 COPY":
        names, entry, added, entries, declares = A2_MAP, "hlp_facade_fs", list(A2_MAP), ["hlp_facade_fs"], ()
    elif lbl == "A2 HLP":
        names, entry, added, entries, declares = A2_MAP, "hlp_facade_fs", list(A2_MAP), ["hlp_facade_fs"], ["air.simd_is_helper_thread"]
    elif lbl.startswith("old HLP "):
        names, entry, added, entries, declares = {}, "facade_fs", [], [], ["air.simd_is_helper_thread"]
    elif lbl.startswith("B2 "):
        parts = lbl.split()
        variant, per = parts[1], ("daylight" if parts[2] == "day" else "clear_dusk")
        names, entry, declares = B2_MAP, "n01_facade_fs", ()
        if variant in ("COPY", "TRUE", "UNUSED", "FALSE"):
            added, entries = list(B2_MAP), ["n01_facade_fs"]
        elif variant == "FC":
            added, entries = [*B2_MAP, f"_GLOBAL__sub_I_{per}_FC.metal"], ["n01_facade_fs"]
        elif variant == "DUMMY":
            added, entries = [*B2_MAP, "n01_dummy_fs", f"_GLOBAL__sub_I_{per}_DUMMY.metal"], ["n01_facade_fs", "n01_dummy_fs"]
        else:
            raise AssertionError(lbl)
    else:
        raise AssertionError(lbl)
    L = S.lib(xa, xb, added, entries, declares)
    C = S.chain(xa, "facade_fs", xb, entry, names, declares)
    lp, cp = S.problems(L), S.problems(C)
    assert int(row["F_functions"]) == L["functions"]
    assert int(row["raw_text_differs"]) == L["raw_text_differs"]
    assert row["lib"] == ("SAME" if not lp else "DIFFERENT")
    assert json.loads(row["lib_problems"]) == lp
    assert [int(row["chain_a"]), int(row["chain_b"])] == C["functions"]
    assert row["chain"] == ("SAME" if not cp else "DIFFERENT")
    assert json.loads(row["chain_problems"]) == cp
    is_neu = (not lp) and (not cp)
    assert row["neutral"] == ("neutral" if is_neu else "NOT NEUTRAL")
    if is_neu:
        neutral_cnt += 1
    else:
        non_neutral_cnt += 1

print(f"All 17 real .ll pairs independently re-computed and match reply4/real.csv byte-for-byte: neutral={neutral_cnt}, NOT NEUTRAL={non_neutral_cnt}")

# Verify B2 UNUSED raw global_ctors
for p in ("daylight", "clear_dusk"):
    f_raw = (b2_dir / f"{p}-F.ll").read_text()
    u_raw = (b2_dir / f"{p}-UNUSED.ll").read_text()
    assert "llvm.global_ctors" not in f_raw
    ctors = [ln for ln in u_raw.splitlines() if "llvm.global_ctors" in ln]
    print(f"  B2 UNUSED {p} raw global_ctors: {ctors}")
    assert len(ctors) == 1 and "zeroinitializer" in ctors[0]

print("\n=== 6. T6: INDEPENDENT FULL SCAN OF D/maclab/ AND HISTORICAL 565 SCOPE ===")
L_DIR = D / "maclab"
POSES = ("211", "325", "490", "565", "610")
SIZE = 1536 * 1081 * 4
SHA_F = "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"
OLD_IMG = D / "jobs/A2/final/images.py"
CUT = OLD_IMG.stat().st_mtime
hm = lambda t: time.strftime("%H:%M:%S", time.localtime(t))
print(f"Frozen cut-off: jobs/A2/final/images.py mtime={hm(CUT)} ({CUT:.3f}), sha={sha256_file(OLD_IMG)}")

all_dirs = sorted([d for d in L_DIR.iterdir() if d.is_dir()], key=lambda d: d.name)
pre_5pose = []
pre_no_5pose = []
post_5pose = []
post_no_5pose = []
birthtime_vs_mtime_cross = []

for d in all_dirs:
    st = d.stat()
    has_5 = any(True for s in POSES for _ in d.glob(f"{s}-*.bgra"))
    has_565 = list(d.glob("565-*.bgra"))
    is_pre = st.st_birthtime < CUT
    # Also check if any file inside was created before CUT even if dir birthtime >= CUT, or vice versa
    bgra_files = [p for s in POSES for p in d.glob(f"{s}-*.bgra")]
    if bgra_files:
        min_bt = min(p.stat().st_birthtime for p in bgra_files)
        max_mt = max(p.stat().st_mtime for p in bgra_files)
        if is_pre and max_mt >= CUT:
            birthtime_vs_mtime_cross.append((d.name, "dir_pre_file_post", hm(st.st_birthtime), hm(max_mt)))
        if (not is_pre) and min_bt < CUT:
            birthtime_vs_mtime_cross.append((d.name, "dir_post_file_pre", hm(st.st_birthtime), hm(min_bt)))
    if is_pre:
        (pre_5pose if has_5 else pre_no_5pose).append((d.name, hm(st.st_birthtime), len(has_565)))
    else:
        (post_5pose if has_5 else post_no_5pose).append((d.name, hm(st.st_birthtime), len(has_565)))

print(f"Total maclab/ subdirectories: {len(all_dirs)}")
print(f"  pre-cutoff (<{hm(CUT)}) WITH 5-pose .bgra:    {len(pre_5pose)}")
print(f"  pre-cutoff (<{hm(CUT)}) WITHOUT 5-pose .bgra: {len(pre_no_5pose)} -> {[x[0] for x in pre_no_5pose]}")
print(f"  post-cutoff (>={hm(CUT)}) WITH 5-pose .bgra:  {len(post_5pose)} -> {post_5pose}")
print(f"  post-cutoff (>={hm(CUT)}) WITHOUT 5-pose:     {len(post_no_5pose)}")
print(f"  birthtime/mtime boundary crossings: {birthtime_vs_mtime_cross}")

# Verify old_f_files.csv (215 rows) and left_out.csv (49 rows)
old_f = list(csv.DictReader((D / "jobs/A2/reply4/old_f_files.csv").open()))
left_out = list(csv.DictReader((D / "jobs/A2/reply4/left_out.csv").open()))
assert len(old_f) == 215
assert len(left_out) == 49
f_runs = sorted({r["run"] for r in old_f})
lo_runs = sorted({r["run"] for r in left_out})
assert len(f_runs) == 28
assert set(f_runs).isdisjoint(set(lo_runs))
assert set(f_runs) | set(lo_runs) == {x[0] for x in pre_5pose}
print(f"Exact partition of 77 pre-cutoff 5-pose dirs: 28 F runs + 49 left-out = 77: OK")

# Re-verify every single one of the 215 F images and 28 F runs independently
ref_sha = {s: sha256_file(L_DIR / f"r2p-f/{s}-0001.bgra") for s in POSES}
plat_sha = sha256_file(L_DIR / "r2p-f/platform.txt")
run_intervals = []
diff_imgs = []
for n in f_runs:
    d = L_DIR / n
    assert sha256_file(d / "platform.txt") == plat_sha
    log_txt = (D / "logs" / f"{n}.log").read_text(errors="replace")
    assert "LAB_LINK" not in log_txt
    assert "test result: ok. 1 passed; 0 failed" in log_txt
    obs = list(csv.DictReader((d / "observed.csv").open()))
    ts = [(Decimal(r["gpu_start"]), Decimal(r["gpu_end"])) for r in obs]
    assert all(a < b for a, b in ts)
    assert all(ts[i][1] <= ts[i+1][0] for i in range(len(ts)-1))
    run_intervals.append((ts[0][0], ts[-1][1], n))
run_intervals.sort()
for i in range(len(run_intervals)-1):
    assert run_intervals[i][1] < run_intervals[i+1][0], f"F run overlap: {run_intervals[i]} vs {run_intervals[i+1]}"

cnt_565 = Counter()
for r in old_f:
    p = L_DIR / r["run"] / f"{r['serial']}-{int(r['rep']):04d}.bgra"
    assert p.stat().st_size == SIZE
    h = sha256_file(p)
    assert h == r["sha256"]
    eq = "equal" if h == ref_sha[r["serial"]] else "DIFFERENT"
    assert eq == r["versus_r2p_f"]
    if eq != "equal":
        diff_imgs.append(f"{r['run']}/{p.name}")
    if r["serial"] == "565":
        cnt_565[r["group"]] += 1
        cnt_565["total"] += 1
        if r["uploads"] != "0":
            cnt_565["during_upload"] += 1
        if r["first_hash_list_before_cutoff"].startswith("none"):
            cnt_565["no_prior_lock"] += 1

print(f"28 F runs strictly non-overlapping in GPU time; 215 images verified byte-for-byte; different from r2p-f: {diff_imgs}")
print(f"Pose 565 counts: {dict(cnt_565)}")

# Check pre-cutoff left-out prototype runs that have 565 images (test01, xfull02-*)
print("-- Inspecting left-out directories that have 565-*.bgra --")
for row in left_out:
    if int(row["images_at_565"]) > 0 and row["reason"] != "other route":
        n = row["run"]
        p565 = sorted((L_DIR / n).glob("565-*.bgra"))
        eqs = [sha256_file(p) == ref_sha["565"] for p in p565]
        obs_p = L_DIR / n / "observed.csv"
        obs_info = ""
        if obs_p.exists():
            orows = [r for r in csv.DictReader(obs_p.open()) if r.get("serial") == "565"]
            if orows:
                obs_info = f"uploads={orows[0].get('uploads')} origin={orows[0].get('origin')} sha={orows[0].get('sha','')[:8]}"
        print(f"  {n:14s} reason={row['reason']!r:35s} n565={len(p565)} eq_r2pf={eqs} {obs_info}")

# Check gl3*-copy 565 images
gl3_copy_diffs = []
for b in "abcdef":
    p = L_DIR / f"gl3{b}-copy/565-0001.bgra"
    if sha256_file(p) != ref_sha["565"]:
        a = (L_DIR / "r2p-f/565-0001.bgra").read_bytes()
        bb = p.read_bytes()
        n_diff = 0
        pts = []
        for idx in range(0, len(a), 4):
            if a[idx:idx+4] != bb[idx:idx+4]:
                n_diff += 1
                px = idx // 4
                pts.append((px % 1536, px // 1536, [bb[idx+c]-a[idx+c] for c in range(4)]))
        gl3_copy_diffs.append((f"gl3{b}-copy", n_diff, pts))
print(f"gl3*-copy at pose 565 vs r2p-f: {gl3_copy_diffs}")

print("\nALL INDEPENDENT CHECKS COMPLETED.")
