"""02/M3 R7 · N02-R6-04 semantic negative controls for the F5 harness copy.

python3 -B semantic_negatives.py OUT.json   (CPU only; writes wrappers to tmp/)

Each mutant is a real semantic change of the M3 core block (not a rounding
change). It is fed to f5_harness/compare_m3.py exactly like a candidate M3;
every mutant must be rejected in BOTH profiles (-O0 -ffp-contract=off and
-O2 -ffp-contract=fast), for both extinction kernels. The unmutated core is the
equivalence control and must pass both. F5's waterfall clock example in
f5_harness/negative-control.txt is a ROUNDING-SENSITIVE control only (it relies
on O2 contraction) and is not counted as semantic detection.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
MUTANTS = {
    "control_unmutated": None,
    "shore_gate_removed": ("(!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))", "(true)"),
    "city_validity_dropped": ("if (!(_e44.w < 0.5) && (_e39.x < limit_6)) {", "if ((_e39.x < limit_6)) {"),
    "water_upward_gate_dropped": ("(!(water_1) || (r_3.y > 0.0))", "(true)"),
    "terrain_6m_gate_inclusive": ("&& (_e65 > 6.0)) {", "&& (_e65 >= 6.0)) {"),
    "z7750_gate_dropped": ("if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {", "if (true) {"),
}
WRAP = '''import sys, importlib.util
sys.dont_write_bytecode = True
_s = importlib.util.spec_from_file_location("m3core_%(name)s", %(core)r)
_P = importlib.util.module_from_spec(_s); _s.loader.exec_module(_P)
BEGIN, END = _P.BEGIN, _P.END
MUT = %(mut)r
def block(src, building_light_fn="building_light"):
    b = _P.block(src, building_light_fn)
    if MUT is not None:
        assert b.count(MUT[0]) == 1, "mutation anchor"
        b = b.replace(MUT[0], MUT[1], 1)
    return b
def inject(src, building_light_fn="building_light"):
    if BEGIN in src:
        return src
    fn = _P.function(src, "Bounce scene_ray"); at = src.index(fn) + len(fn)
    return src[:at + 1] + "\\n" + block(src) + src[at + 1:]
def transform(src, mode="on"):
    out = inject(src)
    return _P._rewire(out, _P._WATER) if mode in ("on", "sea") else out
'''


def main(out):
    d = Path(os.environ["D"])
    tmp = HERE / "tmp" / "mutants"
    tmp.mkdir(parents=True, exist_ok=True)
    res = {}
    for name, mut in MUTANTS.items():
        w = tmp / f"m3_{name}.py"
        w.write_text(WRAP % {"name": name, "core": str(HERE / "patch.py"), "mut": mut})
        r = subprocess.run([sys.executable, "-B", "compare_m3.py", str(d / "baseline/A1"), str(w)],
                           cwd=HERE / "f5_harness", capture_output=True, text=True,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(HERE / "tmp")))
        last = [l for l in r.stdout.splitlines() if l.startswith("M3 comparison blocked profiles:")]
        blocked = eval(last[0].split(":", 1)[1]) if last else None
        o0 = sum(1 for n, fast in (blocked or []) if not fast)
        o2 = sum(1 for n, fast in (blocked or []) if fast)
        summary = [l for l in r.stdout.splitlines() if l.startswith("N=")]
        res[name] = {"rc": r.returncode, "blocked_O0": o0, "blocked_O2": o2, "summaries": summary,
                     "stderr_tail": r.stderr.strip().splitlines()[-2:] if r.returncode not in (0, 1) else []}
    ok = res["control_unmutated"]["rc"] == 0 and res["control_unmutated"]["blocked_O0"] == 0 and \
        res["control_unmutated"]["blocked_O2"] == 0
    for name in MUTANTS:
        if name != "control_unmutated":
            ok &= res[name]["blocked_O0"] >= 1 and res[name]["blocked_O2"] >= 1
    res["ok"] = ok
    res["rounding_sensitive_control"] = "f5_harness/negative-control.txt (O2-only; not semantic detection)"
    Path(out).write_text(json.dumps(res, indent=1, ensure_ascii=False))
    for k, v in res.items():
        if isinstance(v, dict):
            print(k, "rc", v["rc"], "O0", v["blocked_O0"], "O2", v["blocked_O2"], v.get("stderr_tail") or "")
    print("semantic negatives:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else str(HERE / "evidence/semantic_negatives.json")))
