#!/bin/bash
# Complete only local evidence checks unless caller explicitly requests another private fixture replay.
set -euo pipefail
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0
[[ -d "$TMPDIR" && ! -L "$TMPDIR" ]]
shasum -a 256 -c artifacts.sha256
python3 -B check_inputs.py | cmp - before.log
python3 -B summary.py | cmp - summary.json
if [[ "${1-}" == "--cases" ]]; then
    # These scripts create unused paths under TMPDIR. Any pre-existing results stay intact.
    for spec in gate:gate binding:binding paths:paths path_delta:path-delta interpreter:interpreter env_extra:env-extra; do
        python3 -B "${spec%%:*}.py" | cmp - "${spec##*:}.json"
        printf 'Regenerated fixture results match %s\n' "${spec##*:}.json"
    done
elif [[ "$#" -gt 0 ]]; then
    exit 2
fi
python3 -B check_inputs.py | cmp - before.log
printf 'Verified 278 locked paths, source and evidence unchanged. Expected negative results are included.\n'
