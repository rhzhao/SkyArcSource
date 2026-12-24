#!/usr/bin/env bash
set -euo pipefail

A3_DIR="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A3"
export TMPDIR="${A3_DIR}/tmp"
mkdir -p "${TMPDIR}"

LOG="${A3_DIR}/selftest.log"
{
  echo "=== A3 Offline CPU Self-Test ==="
  echo "Timestamp: $(date '+%Y-%m-%d %H:%M:%S %Z')"
  echo "TMPDIR: ${TMPDIR}"
  echo "Python: $(python3 --version)"
  echo ""
  python3 -B "${A3_DIR}/wall_counterexamples.py" --out-dir "${A3_DIR}"
  echo ""
  python3 -B "${A3_DIR}/material_semantics_checker.py" --out-dir "${A3_DIR}"
  echo ""
  echo "=== Verifying SHA-256 manifest ==="
  shasum -a 256 \
    "${A3_DIR}/report.md" \
    "${A3_DIR}/wall_counterexamples.py" \
    "${A3_DIR}/material_semantics_checker.py" \
    "${A3_DIR}/run_selftest.sh" \
    "${A3_DIR}/wall27_counterexamples.csv" \
    "${A3_DIR}/wall27_summary.json" \
    "${A3_DIR}/page_capabilities.csv" \
    "${A3_DIR}/checker_selftest.json" \
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/daylight.metal" \
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/clear_dusk.metal" \
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply/ulp.csv" \
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply/samples.csv" \
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/pages.csv" \
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/materials.csv" \
    "/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/wall-guard.md" \
    "/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/coverage.csv" \
    > "${A3_DIR}/sha256.txt"
  cat "${A3_DIR}/sha256.txt"
  echo ""
  echo "=== ALL A3 SELF-TESTS PASSED ==="
} | tee "${LOG}"
