#!/usr/bin/env bash
# Strictly READ-ONLY independent verification script for E2 / F reviewers (AC-4).
# NEVER writes to D/jobs/A3 or D/jobs/A3/reply! Requires an external empty --out-dir.
set -euo pipefail

REPLY="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/tmp/handoff-dqurh4dd/A3/reply"
A3_ROOT="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/tmp/handoff-dqurh4dd/A3"

if [[ $# -ne 2 || "$1" != "--out-dir" ]]; then
  echo "Usage: $0 --out-dir <EXTERNAL_EMPTY_DIR>" >&2
  exit 2
fi

OUT_DIR="$2"
mkdir -p "${OUT_DIR}"
REAL_OUT="$(cd "${OUT_DIR}" && pwd -P)"
REAL_A3="$(cd "${A3_ROOT}" && pwd -P)"

case "${REAL_OUT}" in
  "${REAL_A3}"|"${REAL_A3}"/*)
    echo "ERROR: --out-dir must be OUTSIDE ${REAL_A3} (read-only audit guarantee)" >&2
    exit 2
    ;;
esac

if [[ -n "$(ls -A "${REAL_OUT}")" ]]; then
  echo "ERROR: --out-dir must be an EMPTY directory: ${REAL_OUT}" >&2
  exit 2
fi

echo "=== Step 1: Verify frozen author manifests (read-only) ==="
shasum -a 256 -c "${REPLY}/inputs.sha256"
shasum -a 256 -c "${REPLY}/code.sha256"
shasum -a 256 -c "${REPLY}/outputs.sha256"

echo ""
echo "=== Step 2: Re-run scripts into reviewer empty dir: ${REAL_OUT} ==="
export TMPDIR="${REAL_OUT}/tmp"
mkdir -p "${TMPDIR}"
python3 -B "${REPLY}/wall_counterexamples.py" --out-dir "${REAL_OUT}"
python3 -B "${REPLY}/material_semantics_checker.py" --out-dir "${REAL_OUT}"

echo ""
echo "=== Step 3: Byte-compare regenerated outputs against frozen author originals ==="
for f in wall27_counterexamples.csv wall27_summary.json page_capabilities.csv checker_selftest.json; do
  if [[ "${f}" == "checker_selftest.json" ]]; then
    # Normalize only the output path field page_capabilities_csv when comparing across dirs
    python3 -B - "${REPLY}/${f}" "${REAL_OUT}/${f}" <<'PY'
import json, sys
a = json.loads(open(sys.argv[1]).read())
b = json.loads(open(sys.argv[2]).read())
a["d1_and_a1_b2_first_draft_analysis"].pop("page_capabilities_csv", None)
b["d1_and_a1_b2_first_draft_analysis"].pop("page_capabilities_csv", None)
assert a == b, "checker_selftest.json semantic mismatch!"
print("  [MATCH] checker_selftest.json (exact modulo --out-dir path)")
PY
  else
    cmp -s "${REPLY}/${f}" "${REAL_OUT}/${f}"
    echo "  [MATCH] ${f} (byte-identical)"
  fi
done

echo ""
echo "=== READ-ONLY VERIFICATION PASSED (ZERO WRITES TO D/jobs/A3) ==="
