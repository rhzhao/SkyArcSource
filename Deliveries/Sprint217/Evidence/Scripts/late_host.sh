#!/bin/bash
# Isolated faster conservative ocean test. No changes in production.
set -euo pipefail
P="$D/stock"
test ! -e "$P/hostsea" && test ! -e "$P/replay4" || exit 70
cp -cR "$P/lab" "$P/hostsea"
cd "$P/hostsea"
python3 -B - <<'PY'
import os,runpy,json,hashlib,pathlib
p=pathlib.Path.cwd()
f=pathlib.Path(os.environ['D'])/'jobs/FX11/patch.py'
m=runpy.run_path(str(f))
manifest=dict(script=hashlib.sha256(f.read_bytes()).hexdigest(),changes={**m['apply'](p),**m['apply_harness'](p)})
(p.parent/'sea-edits.json').write_text(json.dumps(manifest,indent=2))
PY
export CARGO_TARGET_DIR="$P/target"
. tools/rust-env.sh
cargo test -p sky-arc --locked --offline --release --no-default-features --features apple-native --lib --no-run 2>&1 | tee "$P/replay4-build.log"
exe=$(sed -n 's/.*Executable unittests src\/lib.rs (\(.*\))$/\1/p' "$P/replay4-build.log" | tail -1)
test -x "$exe"
cp -c "$exe" "$P/replay4"
