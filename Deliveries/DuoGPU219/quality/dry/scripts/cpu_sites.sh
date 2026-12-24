#!/bin/bash
set -eu
set -o pipefail
cd "$(dirname "$0")"
. ./env.sh
src="$D/packages/dry222a/proof/src"
side="$D/rolls/dry-search02"
w="$side/host"
o="$side/proof"
test ! -e "$w" && test ! -e "$o" || exit 2
mkdir "$o"
cp -cR "$src" "$w"
cp "$K/cpu_sites.rs" "$o/"
cd "$w"
. tools/rust-env.sh
unset ATLAS_REFERENCE ATLAS_DISTRICTS
export CARGO_TARGET_DIR="$side/temp-target"
cp -cR "$D/target/native-82777499fe4033d6c6bb" "$CARGO_TARGET_DIR"
patch -s -p1 < "$R/quality/222/terrain/guard.patch"
cmp graphics/src/world/dyn219.rs "$side/src/dyn219.rs"
cmp graphics/src/world/kovik.rs "$R/quality/222/terrain/graphics/src/world/kovik.rs"
patch -s -p1 < "$side/src/alternate.patch"
cmp graphics/src/world/dyn219.rs "$side/src/alternate.rs"
patch -s -R -p1 < "$side/src/alternate.patch"
patch -s -R -p1 < "$R/quality/222/terrain/guard.patch"
cmp graphics/src/world/dyn219.rs "$src/graphics/src/world/dyn219.rs"
cmp graphics/src/world/kovik.rs "$src/graphics/src/world/kovik.rs"
patch -s -p1 < "$R/quality/222/terrain/guard.patch"
patch -s -p1 < "$side/src/alternate.patch"
python3 -B - "$o" <<'PY'
from pathlib import Path
import sys
q=Path("graphics/src/world.rs")
s=q.read_text()
for name in ["lake_mesh","append"]:
 pattern='#[cfg(target_os = "macos")]\n    crate::studio::'+name+'(&mut m);'
 assert s.count(pattern)==1
 s=s.replace(pattern,'// Omit the host-only Studio '+name+' call for offline phone-map reconstruction.')
q.write_text(s+'\n'+(Path(sys.argv[1])/'cpu_sites.rs').read_text())
PY
diff -u "$src/graphics/src/world.rs" graphics/src/world.rs > "$o/host.diff" || test $? -eq 1
shasum -a 256 graphics/src/world.rs graphics/src/world/{dyn219,kovik}.rs Cargo.lock > "$o/code.sha256"
rustc -Vv > "$o/compiler.log"
cargo test --locked --offline --release -p sky-arc --no-default-features --features apple-native --lib world::dry_sites_all_packets_offline -- --exact --nocapture --test-threads=1 > "$o/output.log" 2>&1 || { tail -24 "$o/output.log"; exit 1; }
grep -E 'DEST |COLD |test result:' "$o/output.log"
grep -q '1 passed; 0 failed' "$o/output.log"
