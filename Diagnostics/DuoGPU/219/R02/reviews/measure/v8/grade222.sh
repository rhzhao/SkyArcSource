#!/bin/bash
# Private package only. Separate opt-in step for any on-device update.
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
tag="${1:?}"
python3 -B - "$tag" <<'PY'
from dyn222 import *
check_parent()
mix=D/'work'/('mix-'+slug(sys.argv[1]))
require(load(mix/'mix.json')['args']['dynamic'] and sha(mix/'src.sha256')==digest(manifest(WORK).encode()),'not the intended source')
PY
for fam in check cpu ios mac; do bash build.sh "$fam" "$tag"; done
bash cpu_only.sh "$tag"
python3 -B release.py audit "$tag"
