#!/usr/bin/env bash
# Strictly READ-ONLY independent verification script for E2 / F reviewers (v4).
# NEVER writes to D/jobs/A3, rejects case-insensitive/symlink aliases via samefile
# ancestor traversal BEFORE mkdir, and ONLY accepts a brand-new non-existent --out-dir!
set -euo pipefail

A3_ROOT="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics4-astra/tmp/cli-verify_readonly-existing_empty-z2bdtvif/A3"
V4="${A3_ROOT}/v4"

if [[ $# -ne 2 || "$1" != "--out-dir" ]]; then
  echo "Usage: $0 --out-dir <EXTERNAL_NEW_NONEXISTENT_DIR>" >&2
  exit 2
fi

OUT_DIR="$2"

# Resolve and reject BEFORE any mkdir (closes AC-4 inside, symlink, nonempty, AND APFS case-insensitive alias!)
REAL_OUT="$(python3 -B - "${A3_ROOT}" "${OUT_DIR}" <<'PY'
import os, sys

a3_raw = os.path.abspath(sys.argv[1])
a3_real = os.path.realpath(a3_raw)
out_raw = os.path.abspath(sys.argv[2])
out_real = os.path.realpath(out_raw)

def _is_same_or_under_a3(candidate: str) -> bool:
    # 1. Walk EVERY existing ancestor and test os.path.samefile (handles case-insensitive APFS, bind/symlink aliases)
    cur = candidate
    seen = set()
    while cur and cur not in seen:
        seen.add(cur)
        if os.path.exists(cur):
            try:
                if os.path.samefile(cur, a3_real):
                    return True
            except OSError:
                pass
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    # 2. Defense-in-depth case-folded prefix check
    c_cf = candidate.casefold()
    a_cf = a3_real.casefold()
    if c_cf == a_cf or c_cf.startswith(a_cf + os.sep):
        return True
    return False

if _is_same_or_under_a3(out_raw) or _is_same_or_under_a3(out_real):
    sys.stderr.write(f"ERROR: --out-dir must be OUTSIDE {a3_real} (case/symlink/ancestor rejected before mkdir)\n")
    sys.exit(2)

# External output path MUST be brand-new and non-existent (never overwrite or write into pre-existing dir!)
if os.path.lexists(out_raw) or os.path.lexists(out_real):
    sys.stderr.write(f"ERROR: --out-dir must be a BRAND-NEW non-existent path: {out_raw}\n")
    sys.exit(2)

print(out_real)
PY
)"

mkdir -p "${REAL_OUT}"

echo "=== Step 1: Verify frozen v4 manifests (read-only) ==="
shasum -a 256 -c "${V4}/inputs.sha256"
shasum -a 256 -c "${V4}/code.sha256"
shasum -a 256 -c "${V4}/outputs.sha256"

echo ""
echo "=== Step 2: Re-run v4 scripts into brand-new external dir: ${REAL_OUT} ==="
export TMPDIR="${REAL_OUT}/tmp"
mkdir -p "${TMPDIR}"
python3 -B "${V4}/wall_counterexamples.py" --out-dir "${REAL_OUT}"
python3 -B "${V4}/material_semantics_checker.py" --out-dir "${REAL_OUT}"

echo ""
echo "=== Step 3: Byte-compare all 4 regenerated outputs against frozen v4 originals ==="
for f in wall27_counterexamples.csv wall27_summary.json page_capabilities.csv checker_selftest.json; do
  cmp -s "${V4}/${f}" "${REAL_OUT}/${f}"
  echo "  [MATCH] ${f} (byte-identical)"
done

echo ""
echo "=== READ-ONLY V4 VERIFICATION PASSED (ZERO WRITES TO D/jobs/A3) ==="
