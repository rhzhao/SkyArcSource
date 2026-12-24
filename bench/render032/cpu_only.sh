#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
tag=${1:?}
t=$(sed -n 's/.*Executable unittests src\/lib.rs (\(.*sky_arc-[[:xdigit:]]*\)).*/\1/p' "$D/logs/$tag-cpu.log"|head -1)
test -x "$t"
cd "$D/work/app"
dest="$D/logs/$tag-apple-cpu.log"
test ! -f "$dest"
export SKYARC_NORA_TRACK="$D/logs/$tag-track.csv"
"$t" apple::lab218:: apple::route::nora:: apple::v3::audit:: world::lighting::period::tests:: --test-threads=1 --nocapture > "$dest" 2>&1 || { tail -26 "$dest";exit 1;}
tail -4 "$dest"
python3 -B "$K/track.py" "$tag"
