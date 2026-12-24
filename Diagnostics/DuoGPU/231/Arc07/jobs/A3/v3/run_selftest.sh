#!/usr/bin/env bash
# Author-only build & freeze script for D/jobs/A3/v3 (old drafts untouched!).
# Reviewers MUST use verify_readonly.sh --out-dir <EXTERNAL_EMPTY_DIR>.
set -euo pipefail

A3_ROOT="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A3"
V2="${A3_ROOT}/reply"
V3="${A3_ROOT}/v3"
export TMPDIR="${V3}/tmp"
mkdir -p "${TMPDIR}"

# 1. Generate minimal unified diffs against untouched v2 (D/jobs/A3/reply/*)
diff -u "${V2}/material_semantics_checker.py" "${V3}/material_semantics_checker.py" > "${V3}/material_semantics_checker.diff" || true
diff -u "${V2}/wall_counterexamples.py" "${V3}/wall_counterexamples.py" > "${V3}/wall_counterexamples.diff" || true
diff -u "${V2}/verify_readonly.sh" "${V3}/verify_readonly.sh" > "${V3}/verify_readonly.diff" || true

# 2. Run v3 offline self-tests
LOG="${V3}/selftest.log"
{
  echo "=== A3 v3 Offline CPU Self-Test ==="
  echo "Timestamp: $(date '+%Y-%m-%d %H:%M:%S %Z')"
  echo "TMPDIR: ${TMPDIR}"
  echo "Python: $(python3 --version)"
  echo ""
  python3 -B "${V3}/wall_counterexamples.py" --out-dir "${V3}"
  echo ""
  python3 -B "${V3}/material_semantics_checker.py" --out-dir "${V3}"
  echo ""
  echo "=== ALL A3 V3 SELF-TESTS PASSED ==="
} | tee "${LOG}"

# 3. Freeze separate input / code / output SHA-256 manifests (now includes A1/B2 routes.csv + semantics2-astra!)
INPUT_LIST=(
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/daylight.metal"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/clear_dusk.metal"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/pages.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/materials.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/parent.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/whole.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/tiles.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply/ulp.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply/samples.csv"
  "/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/wall-guard.md"
  "/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/coverage.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics-first.md"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/gates.py"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/gates.json"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/a3_binding.py"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/a3-binding.json"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/a3-binding-final.json"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/wall-witness.json"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/handoff.json"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/report.md"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/prereg.md"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/pages.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/p1_table.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/n01_required_error.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/summary31.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1/routes.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability/pages.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability/visible31.json"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability/n01-daylight.diff"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability/n01-clear_dusk.diff"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability/routes.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02_hashes.json"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/wall_27_cases.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/reply/wall_27_cases.csv"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02-daylight.diff"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02-clear_dusk.diff"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02_null-daylight.diff"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02_null-clear_dusk.diff"
)
shasum -a 256 "${INPUT_LIST[@]}" > "${V3}/inputs.sha256"

shasum -a 256 \
  "${V3}/wall_counterexamples.py" \
  "${V3}/material_semantics_checker.py" \
  "${V3}/wall_counterexamples.diff" \
  "${V3}/material_semantics_checker.diff" \
  "${V3}/verify_readonly.diff" \
  "${V3}/run_selftest.sh" \
  "${V3}/verify_readonly.sh" \
  > "${V3}/code.sha256"

OUT_FILES=(
  "${V3}/wall27_counterexamples.csv"
  "${V3}/wall27_summary.json"
  "${V3}/page_capabilities.csv"
  "${V3}/checker_selftest.json"
  "${V3}/selftest.log"
)
if [[ -f "${V3}/report.md" ]]; then
  OUT_FILES=("${V3}/report.md" "${OUT_FILES[@]}")
fi
shasum -a 256 "${OUT_FILES[@]}" > "${V3}/outputs.sha256"
echo "Manifests written: inputs.sha256, code.sha256, outputs.sha256"
