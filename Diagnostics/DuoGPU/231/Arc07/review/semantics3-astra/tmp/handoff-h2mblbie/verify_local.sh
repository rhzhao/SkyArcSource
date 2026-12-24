#!/usr/bin/env bash
# Strictly READ-ONLY independent verification script for E2 / F reviewers (v3).
# NEVER writes to D/jobs/A3 or creates any directory inside D/jobs/A3!
set -euo pipefail

A3_ROOT="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/tmp/handoff-h2mblbie/A3"
V3="${A3_ROOT}/v3"

if [[ $# -ne 2 || "$1" != "--out-dir" ]]; then
  echo "Usage: $0 --out-dir <EXTERNAL_EMPTY_DIR>" >&2
  exit 2
fi

OUT_DIR="$2"

# Resolve paths WITHOUT calling mkdir first (closes AC-4 handoff.json directory_created_after_rejection!)
REAL_OUT="$(python3 -B - "${A3_ROOT}" "${OUT_DIR}" <<'PY'
import os, sys
a3_real = os.path.realpath(os.path.abspath(sys.argv[1]))
out_real = os.path.realpath(os.path.abspath(sys.argv[2]))
if out_real == a3_real or out_real.startswith(a3_real + os.sep):
    sys.stderr.write(f"ERROR: --out-dir must be OUTSIDE {a3_real} (rejected before mkdir)\n")
    sys.exit(2)
if os.path.exists(out_real):
    if not os.path.isdir(out_real):
        sys.stderr.write(f"ERROR: --out-dir is not a directory: {out_real}\n")
        sys.exit(2)
    if os.listdir(out_real):
        sys.stderr.write(f"ERROR: --out-dir must be EMPTY: {out_real}\n")
        sys.exit(2)
print(out_real)
PY
)"

mkdir -p "${REAL_OUT}"

echo "=== Step 1: Verify frozen v3 manifests (read-only) ==="
shasum -a 256 -c "${V3}/inputs.sha256"
shasum -a 256 -c "${V3}/code.sha256"
shasum -a 256 -c "${V3}/outputs.sha256"

echo ""
echo "=== Step 2: Re-run v3 scripts into reviewer empty dir: ${REAL_OUT} ==="
export TMPDIR="${REAL_OUT}/tmp"
mkdir -p "${TMPDIR}"
python3 -B "${V3}/wall_counterexamples.py" --out-dir "${REAL_OUT}"
python3 -B "${V3}/material_semantics_checker.py" --out-dir "${REAL_OUT}"

echo ""
echo "=== Step 3: Byte-compare regenerated outputs against frozen v3 originals ==="
for f in wall27_counterexamples.csv wall27_summary.json page_capabilities.csv checker_selftest.json; do
  if [[ "${f}" == "checker_selftest.json" ]]; then
    python3 -B - "${V3}/${f}" "${REAL_OUT}/${f}" <<'PY'
import json, sys
a = json.loads(open(sys.argv[1]).read())
b = json.loads(open(sys.argv[2]).read())
a["d1_and_a1_b2_first_draft_analysis"].pop("page_capabilities_csv", None)
b["d1_and_a1_b2_first_draft_analysis"].pop("page_capabilities_csv", None)
assert a == b, "checker_selftest.json semantic mismatch!"
print("  [MATCH] checker_selftest.json (exact modulo --out-dir path)")
PY
  else
    cmp -s "${V3}/${f}" "${REAL_OUT}/${f}"
    echo "  [MATCH] ${f} (byte-identical)"
  fi
done

echo ""
echo "=== READ-ONLY V3 VERIFICATION PASSED (ZERO WRITES TO D/jobs/A3) ==="
