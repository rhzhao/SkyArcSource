#!/bin/bash
set -euo pipefail
p="$D/stock/fleetfix"
base="${FLEET_BASE:-first}"
test -d "$p/$base" && test ! -e "$p/inject" || exit 70
cp -cR "$p/$base" "$p/inject"
cd "$p/inject"
python3 -B "$K/fleet_inject.py"
. tools/rust-env.sh
export CARGO_NET_OFFLINE=true CARGO_TARGET_DIR="$D/target" SKYARC_MOBILE_BUDGET=1
for mode in normal missing; do
  if [[ "$mode" = missing ]];then export M217_FAIL49=1;fi
  export SKYARC_LANDING="$p/switch-$mode"
  cargo test --offline --locked -p sky-arc --release --lib --no-default-features --features apple-native apple::review::review_airport -- --ignored --exact --nocapture --test-threads=1 > "$p/switch-$mode.log" 2>&1
  grep 'test result:' "$p/switch-$mode.log"
  test "$(grep -c '217 frame' "$p/switch-$mode.log")" -eq 24
done
python3 -B - "$p" <<'PY'
import sys
from pathlib import Path
p=Path(sys.argv[1])
assert '217 injected failure' in (p/'switch-missing.log').read_text()
for i,k in enumerate(['07','49','49','quad','07','49','quad','07'],1):
    def read(m,j):
        x=(p/f'switch-{m}/L{i:02}-{j}.bgra').read_bytes()
        assert len(x)==1536*1081*4
        return x
    a,b=read('normal',2),read('missing',2)
    print(i,k, 'normal-vs-injected',sum(x!=y for x,y in zip(a,b)), 'normal 1vs2',read('normal',1)==a, 'fail 1vs2',read('missing',1)==b)
PY
