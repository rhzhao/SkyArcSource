#!/usr/bin/env python3
"""Supplemental read-only checks for Lab5 independent review (no writes outside review/lab5-neon)."""
import contextlib, csv, io, json, os, re, sys
from decimal import Decimal
from pathlib import Path

assert sys.dont_write_bytecode
D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
OUT = D / "review/lab5-neon"
assert os.environ.get("TMPDIR", "").startswith(str(OUT))

# 1. Check maclab/r2a-f and other pre-cutoff non-5-pose dirs
print("=== 1. PRE-CUTOFF DIRS WITHOUT 5-POSE .bgra ===")
for name in ["archive", "private", "r2a-f", "x1r2-01", "x2-check-01", "x2-exact-01", "x2-exact-02", "x3r2-01", "x3r3-01", "x3r3-02"]:
    d = D / "maclab" / name
    bgras = sorted(p.name for p in d.glob("*.bgra"))
    print(f"  {name:14s}: total_bgra={len(bgras)} sample={bgras[:4]}")

# 2. Sample raw gpu_start/gpu_end/gpu_ms rounding check across all 340 rows
print("\n=== 2. GPU_MS EXACT DIFF DISTRIBUTION (340 ROWS) ===")
diffs = []
for grp, folder in [("r3", "fc"), ("gl3", "glass")]:
    for d in sorted((D / "maclab").glob(f"{grp}[a-f]-*")):
        for r in csv.DictReader((d / "observed.csv").open()):
            a, b, ms = Decimal(r["gpu_start"]), Decimal(r["gpu_end"]), Decimal(r["gpu_ms"])
            diffs.append(abs((b - a) * Decimal(1000) - ms))
assert len(diffs) == 340
nonzero = [x for x in diffs if x != 0]
print(f"  total_rows={len(diffs)}, nonzero_diffs={len(nonzero)}, max_diff={max(diffs)} ms")
if nonzero:
    print(f"  nonzero values (top 5): {sorted(nonzero, reverse=True)[:5]}")

# 3. Re-run reply4/test_air.py (36 cases) in memory, redirecting write to review/lab5-neon/tmp/
print("\n=== 3. IN-MEMORY REPLAY OF reply4/test_air.py (36 CASES) ===")
R4 = D / "jobs/A2/reply4"
src_ta = (R4 / "test_air.py").read_text()
# Redirect test_air.json write to OUT/tmp/test_air_replay.json
patched_ta = src_ta.replace(
    '(J / "test_air.json").write_text(',
    f'Path("{OUT}/tmp/test_air_replay.json").write_text(',
)
buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf):
        exec(compile(patched_ta, str(R4 / "test_air.py"), "exec"), {"__name__": "__main__", "__file__": str(R4 / "test_air.py")})
    rc = 0
except SystemExit as e:
    rc = e.code
print(f"  test_air.py in-memory exit={rc}")
assert rc in (0, False)
orig_json = json.loads((R4 / "test_air.json").read_text())
rep_json = json.loads((OUT / "tmp/test_air_replay.json").read_text())
assert orig_json == rep_json and len(rep_json) == 36
print(f"  test_air.json exact match: 36/36 cases identical")

# 4. Re-run reply4/negative.py (real + images, 7 cases) in memory, redirecting tmp/neg- writes to OUT/tmp/
print("\n=== 4. IN-MEMORY REPLAY OF reply4/negative.py (7 CASES) ===")
src_neg = (R4 / "negative.py").read_text()
patched_neg = src_neg.replace(
    'open(J / "tmp/neg-',
    f'open(Path("{OUT}/tmp") / "neg-',
)
for arg in ("real", "images"):
    old_argv = sys.argv[:]
    sys.argv = [str(R4 / "negative.py"), arg]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(patched_neg, str(R4 / "negative.py"), "exec"), {"__name__": "__main__", "__file__": str(R4 / "negative.py")})
        rc = 0
    except SystemExit as e:
        rc = e.code
    finally:
        sys.argv = old_argv
    out_txt = buf.getvalue().strip()
    print(f"  negative.py {arg}: exit={rc}")
    for ln in out_txt.splitlines():
        print("   ", ln[:150])
    assert rc in (0, False)

# 5. ADV-2b: Original function entry record change caught by lib()
print("\n=== 5. ADV-2b ORIGINAL ENTRY RECORD CHANGE IN airstrict.py ===")
sys.path.insert(0, str(R4))
import airstrict as S
F_txt = (D / "tools/hlp/r2/F.ll").read_text()
C_txt = (D / "tools/hlp/r2/COPY.ll").read_text()
CP = ["facade_fs", "f1_landscape", "f1_forward", "kovik_surface", "district_paving", "facade_glass"]
MAP = {"hlp_" + n: n for n in CP}
mF = S.Module(text=F_txt)
mC = S.Module(text=C_txt)
sea_rec = mC.entry["sea_fs"][1]
sea_line = f"!{sea_rec} = " + mC.node[sea_rec]
c_sea_mod = C_txt.replace(sea_line, sea_line[:-1] + ", i32 999}", 1)
mC_mod = S.Module(text=c_sea_mod)
lp = S.problems(S.lib(mF, mC_mod, list(MAP), ["hlp_facade_fs"]))
print(f"  ADV-2b original sea_fs entry metadata changed -> lib problems={lp}")
assert "changed" in lp and "sea_fs" in lp["changed"]

# 6. Check review4.sha256 & lab4a/inputs.sha256 still untouched
print("\n=== 6. CHECK EXISTING FROZEN ARTIFACTS UNTOUCHED ===")
for p in [
    D / "analysis/review4.sha256",
    D / "analysis/lab4a/inputs.sha256",
    D / "jobs/A2/final/handoff.sha256",
]:
    import hashlib
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    print(f"  {p.relative_to(D)}: {h}")

print("\nEXTRA CHECKS COMPLETED.")
