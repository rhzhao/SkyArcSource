#!/usr/bin/env bash
# Author-only build & freeze script for D/jobs/A3/v4 (old drafts A3/, reply/, v3/ untouched!).
# Reviewers MUST use verify_readonly.sh --out-dir <EXTERNAL_NEW_NONEXISTENT_DIR>.
set -euo pipefail

A3_ROOT="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A3"
V3="${A3_ROOT}/v3"
V4="${A3_ROOT}/v4"
export TMPDIR="${V4}/tmp"
mkdir -p "${TMPDIR}"

# 1. Generate minimal unified diffs against untouched v3 (D/jobs/A3/v3/*)
diff -u "${V3}/material_semantics_checker.py" "${V4}/material_semantics_checker.py" > "${V4}/material_semantics_checker.diff" || true
diff -u "${V3}/wall_counterexamples.py" "${V4}/wall_counterexamples.py" > "${V4}/wall_counterexamples.diff" || true
diff -u "${V3}/verify_readonly.sh" "${V4}/verify_readonly.sh" > "${V4}/verify_readonly.diff" || true

# 2. Run v4 offline self-tests (author-build mode inside v4)
LOG="${V4}/selftest.log"
{
  echo "=== A3 v4 Offline CPU Self-Test ==="
  echo "Timestamp: $(date '+%Y-%m-%d %H:%M:%S %Z')"
  echo "TMPDIR: ${TMPDIR}"
  echo "Python: $(python3 --version)"
  echo ""
  python3 -B "${V4}/wall_counterexamples.py" --out-dir "${V4}" --author-build-in-v4
  echo ""
  python3 -B "${V4}/material_semantics_checker.py" --out-dir "${V4}" --author-build-in-v4
  echo ""
  echo "=== ALL A3 V4 SELF-TESTS PASSED ==="
} | tee "${LOG}"

# 3. Freeze separate input / code / output SHA-256 manifests (includes semantics3-astra inputs)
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
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/gate_replay.py"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/gate-results.json"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/wall_replay.py"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/wall-results.json"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/handoff_replay.py"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/handoff-results.json"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/binding_replay.py"
  "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/binding-results.json"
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
if [[ -f "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/report.md" ]]; then
  INPUT_LIST+=("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/report.md")
fi
shasum -a 256 "${INPUT_LIST[@]}" > "${V4}/inputs.sha256"

shasum -a 256 \
  "${V4}/wall_counterexamples.py" \
  "${V4}/material_semantics_checker.py" \
  "${V4}/wall_counterexamples.diff" \
  "${V4}/material_semantics_checker.diff" \
  "${V4}/verify_readonly.diff" \
  "${V4}/run_selftest.sh" \
  "${V4}/verify_readonly.sh" \
  > "${V4}/code.sha256"

OUT_FILES=(
  "${V4}/wall27_counterexamples.csv"
  "${V4}/wall27_summary.json"
  "${V4}/page_capabilities.csv"
  "${V4}/checker_selftest.json"
  "${V4}/selftest.log"
)
if [[ -f "${V4}/report.md" ]]; then
  OUT_FILES=("${V4}/report.md" "${OUT_FILES[@]}")
fi
shasum -a 256 "${OUT_FILES[@]}" > "${V4}/outputs.sha256"
echo "Manifests written: inputs.sha256, code.sha256, outputs.sha256"
