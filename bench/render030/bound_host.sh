#!/bin/bash
# Invoke via lock.py. Immutable source and private host bindings for paired LBND.
set -euo pipefail
P="$D/stock"
test ! -e "$P/hostbound" && test ! -e "$P/replay3" || exit 70
cp -cR "$P/lab" "$P/hostbound"
cd "$P/hostbound"
python3 -B - <<'PY'
import os,runpy,json,hashlib,pathlib
p=pathlib.Path.cwd()
manifest={}
for key in ['FX02','FX08']:
 f=pathlib.Path(os.environ['D'])/'jobs'/key/'patch.py'
 manifest[key]=dict(script=hashlib.sha256(f.read_bytes()).hexdigest(),changes=runpy.run_path(str(f))['apply'](p))
(p.parent/'bound-edits.json').write_text(json.dumps(manifest,indent=2))
PY
export CARGO_TARGET_DIR="$P/target"
. tools/rust-env.sh
cargo test -p sky-arc --locked --offline --release --no-default-features --features apple-native --lib --no-run 2>&1 | tee "$P/replay3-build.log"
exe=$(sed -n 's/.*Executable unittests src\/lib.rs (\(.*\))$/\1/p' "$P/replay3-build.log" | tail -1)
test -x "$exe"
cp -c "$exe" "$P/replay3"
