#!/usr/bin/env bash
# Author-only build & freeze script for D/jobs/A3/reply (AC-4 compliant).
# E2 / F reviewers MUST use verify_readonly.sh --out-dir <EXTERNAL_EMPTY_DIR> instead!
set -euo pipefail

A3_ORIG="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A3"
REPLY="${A3_ORIG}/reply"
export TMPDIR="${REPLY}/tmp"
mkdir -p "${TMPDIR}"

# 1. Capture BEFORE reproduction against untouched first draft (原件勿动)
python3 -B - <<'PY' > "${REPLY}/before_repro.log"
import sys, csv
from dataclasses import replace
from pathlib import Path
sys.path[:0] = ["/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A3"]
import material_semantics_checker as old_mat
import wall_counterexamples as old_wall

print("=== BEFORE REPRODUCTION ON UNTOUCHED A3 FIRST DRAFT ===")
caps = {"CAP_WATER_31_RINT_2909", "CAP_WATER_31_EXACT_5056"}
with open("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A3/page_capabilities.csv") as f:
    p14_row = next(r for r in csv.DictReader(f) if r["page"] == "14")
p14 = old_mat.PageSpec(14, 6, 499073, 0, set(map(int, p14_row["materials"].split("|"))), 100)
base = dict(page=p14, template=old_mat.TemplateSpec("N01", caps), expected_generation=100,
            shader_sha_ok=True, pso_ready=True, map_or_preview=False, plan_kind="n01")
for name, ov in [
    ("A-1.1 omit bounds & p19", {}),
    ("A-1.2 indirect_caller_audited=False", dict(indirect_caller_audited=False)),
    ("A-1.3 empty materials", dict(page=replace(p14, materials=set()))),
    ("A-1.4 unknown plan", dict(plan_kind="unregistered")),
    ("A-1.5 unknown cap", dict(template=old_mat.TemplateSpec("N01", {"CAP_UNKNOWN"}))),
    ("A-1.6 N01 extra kovik", dict(template=old_mat.TemplateSpec("N01", caps | {"CAP_KOVIK_54_60"}))),
    ("A-1.7 N01 zero excl", dict(template=old_mat.TemplateSpec("N01", set()))),
    ("A-1.8 unready wrong-SHA F on preview", dict(map_or_preview=True, shader_sha_ok=False, pso_ready=False,
        template=old_mat.TemplateSpec("F", set(), is_fallback_f=True))),
]:
    r = old_mat.verify_route_decision(**{**base, **ov})
    print(f"OLD {name}: admitted={r['admitted']} route={r['effective_route']}")

tex, _ = old_wall.build_fixed_noise_tex()
ref = old_wall.build_27_cases(tex)
for name, var in [
    ("A-2.1 empty", []),
    ("A-2.2 missing_last", ref[:-1]),
    ("A-2.3 extra_last", ref + [ref[-1]]),
    ("A-2.4 mirror_flip", [replace(ref[0], enters_wall_landscape=True)] + ref[1:]),
    ("A-2.5 uv_cleared", [replace(ref[0], sample_uvs_json="[]")] + ref[1:]),
]:
    r = old_wall.compare_candidate_against_frozen_f(ref, var)
    print(f"OLD {name}: passed={r['passed']}")
PY

# 2. Generate minimal unified diffs against untouched first draft
diff -u "${A3_ORIG}/wall_counterexamples.py" "${REPLY}/wall_counterexamples.py" > "${REPLY}/wall_counterexamples.diff" || true
diff -u "${A3_ORIG}/material_semantics_checker.py" "${REPLY}/material_semantics_checker.py" > "${REPLY}/material_semantics_checker.diff" || true

# 3. Run v2 self-tests
LOG="${REPLY}/selftest.log"
{
  echo "=== A3 Reply v2 Offline CPU Self-Test ==="
  echo "Timestamp: $(date '+%Y-%m-%d %H:%M:%S %Z')"
  echo "TMPDIR: ${TMPDIR}"
  echo "Python: $(python3 --version)"
  echo ""
  python3 -B "${REPLY}/wall_counterexamples.py" --out-dir "${REPLY}"
  echo ""
  python3 -B "${REPLY}/material_semantics_checker.py" --out-dir "${REPLY}"
  echo ""
  echo "=== ALL A3 REPLY V2 SELF-TESTS PASSED ==="
} | tee "${LOG}"

# 4. Freeze separate input / code / output SHA-256 manifests (AC-4)
shasum -a 256 \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/daylight.metal" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/clear_dusk.metal" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/pages.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/materials.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/parent.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/whole.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/tiles.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply/ulp.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply/samples.csv" \
  "/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/wall-guard.md" \
  "/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/coverage.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics-first.md" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics-astra/audit.py" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/prereg.md" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/pages.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/p1_table.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/n01_required_error.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/summary31.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability/pages.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability/visible31.json" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability/n01-daylight.diff" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability/n01-clear_dusk.diff" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02_hashes.json" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/wall_27_cases.csv" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02-daylight.diff" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02-clear_dusk.diff" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02_null-daylight.diff" \
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02_null-clear_dusk.diff" \
  > "${REPLY}/inputs.sha256"

shasum -a 256 \
  "${REPLY}/wall_counterexamples.py" \
  "${REPLY}/material_semantics_checker.py" \
  "${REPLY}/wall_counterexamples.diff" \
  "${REPLY}/material_semantics_checker.diff" \
  "${REPLY}/run_selftest.sh" \
  "${REPLY}/verify_readonly.sh" \
  > "${REPLY}/code.sha256"

OUT_FILES=(
  "${REPLY}/wall27_counterexamples.csv"
  "${REPLY}/wall27_summary.json"
  "${REPLY}/page_capabilities.csv"
  "${REPLY}/checker_selftest.json"
  "${REPLY}/before_repro.log"
  "${REPLY}/selftest.log"
)
if [[ -f "${REPLY}/report.md" ]]; then
  OUT_FILES=("${REPLY}/report.md" "${OUT_FILES[@]}")
fi
shasum -a 256 "${OUT_FILES[@]}" > "${REPLY}/outputs.sha256"
echo "Manifests written: inputs.sha256, code.sha256, outputs.sha256"
