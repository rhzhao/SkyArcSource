#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
export TMPDIR="$PWD/tmp" VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
case "${1:-}" in
    ''|--full) ;;
    *) echo 'Use bash verify.sh or bash verify.sh --full' >&2; exit 2 ;;
esac
shasum -a 256 -c handoff.sha256
python3 -B verify_examples.py | cmp - selftest.json
echo 'Readback, local grade, historical case and negative controls OK'
if [[ "${1:-}" == --full ]]; then
    python3 -B pages.py --check >/dev/null
    echo '22 source pages OK'
    for batch in smoke formal repeat; do
        python3 -B archive.py "$batch" --check >/dev/null
        echo "$batch byte archive OK"
        if [[ "$batch" != smoke ]]; then
            python3 -B events.py "$batch" --check >/dev/null
            echo "$batch events OK"
        fi
        python3 -B census.py "$batch" --check >/dev/null
        echo "$batch census OK"
    done
    for item in cross receivers relief pilot material_support; do
        python3 -B "$item.py" --check >/dev/null
        echo "$item OK"
    done
fi
