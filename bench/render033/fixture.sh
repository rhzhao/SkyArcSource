#!/bin/bash
set -euo pipefail
export W="$H/work/replay"
test ! -e "$W"
cp -cR "$H/assembled" "$W"
cd "$W"
id=$(pwd -P | shasum -a 256 | cut -c1-20)
main=$(cd "$H/work/solar";pwd -P | shasum -a 256|cut -c1-20)
cp -cR "$H/target/native-$main" "$H/target/native-$id"
unset ATLAS_DISTRICTS ATLAS_REFERENCE SKYARC_FINE_CASTERS
python3 -B - <<'PY'
from pathlib import Path
p=Path("graphics/src/world.rs"); s=p.read_text()
for f in ["lake_mesh","append"]:
    old=f'#[cfg(target_os = "macos")]\n    crate::studio::{f}(&mut m);'
    assert s.count(old)==1
    s=s.replace(old,"// Test-only: no macOS Studio geometry on the phone.")
p.write_text(s)
PY
cat "$Z/fixture.rs" >> graphics/src/apple/trace.rs
export S07_POINTS="$H/tests/mobile-f32x3.bin"
bash "$Z/build.sh" cpu fixture export_solar_city_223 -- --ignored --nocapture --test-threads=1
shasum -a256 "$S07_POINTS" > "$H/tests/points.sha256"
