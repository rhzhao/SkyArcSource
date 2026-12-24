#!/bin/bash
# Run in a complete R7 directory or in a fresh private copy of verified slim input.
set -euo pipefail
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02
export PYTHONPATH="$D/jobs/MSL/R6/M1" PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
# Check the pinned baseline and tool files before importing any module.
inputs="$PWD/evidence/inputs.sha256"
(cd "$D" && shasum -a 256 -c "$inputs")
(cd "$D/baseline/A1" && shasum -a 256 -c ../A1.sha256)
shasum -a 256 -c evidence/registrar.sha256
case "${1:-}" in
  complete)
    test -d generated
    shasum -a 256 -c manifest.sha256
    python3 -B verify.py --baseline "$D/baseline" | cmp - evidence.json
    ;;
  rebuild)
    case "$(pwd -P)" in "$D"/jobs/*) ;; *) echo 'private jobs copy required' >&2; exit 1 ;; esac
    test "$(pwd -P)" = "$PWD"
    test ! -e generated && test ! -L generated || exit 1
    mkdir replay-scratch
    export TMPDIR="$PWD/replay-scratch"
    python3 -B reproduce.py --baseline "$D/baseline" --out "$PWD/generated" | cmp - evidence.json
    shasum -a 256 -c manifest.sha256
    ;;
  *) echo 'use complete or rebuild' >&2; exit 2 ;;
esac
python3 -B registration_cases.py | cmp - evidence/registration.csv
python3 -B receipts.py | cmp - evidence/receipts.log
python3 -B paths.py | cmp - evidence/paths.csv
python3 -B shadow_audit.py | cmp - evidence/shadow.csv
python3 -B mixed_quad.py | cmp - evidence/mixed.csv
echo 'PASS dependencies, manifest, registration, evidence, both receipt sets, paths, shadow, mixed'
