#!/bin/bash
set -eu
dest="$H/cache/metal$1"
[[ ! -e "$dest" ]];mkdir "$dest"
SKYARC_PROXY_METAL_OUT="$dest/rays.csv" cargo test --locked -p sky-arc --release --lib --no-default-features --features apple-native proxy_metal -- --ignored --nocapture >"$dest/check.log" 2>&1 || { tail -25 "$dest/check.log";exit 1; }
tail -6 "$dest/check.log"
python3 - "$dest/rays.csv" <<'PY'
import sys,csv
r=list(csv.reader(open(sys.argv[1])))
print(len(r),len(r[0]),set(len(s) for s in r))
assert all(len(s)==len(r[0]) for s in r)
PY
