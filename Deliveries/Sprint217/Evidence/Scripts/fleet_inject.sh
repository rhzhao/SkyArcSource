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
  unset M217_FAIL49
  if [[ "$mode" = missing ]];then export M217_FAIL49=1;fi
  export SKYARC_LANDING="$p/switch-$mode"
  cargo test --offline --locked -p sky-arc --release --lib --no-default-features --features apple-native apple::review::review_airport -- --ignored --exact --nocapture --test-threads=1 > "$p/switch-$mode.log" 2>&1
  grep 'test result:' "$p/switch-$mode.log"
  python3 -B - "$p/switch-$mode.log" "$mode" <<'PY2'
import sys,re
data=open(sys.argv[1]).read()
sample=frames=warm=0
for kind,row in re.findall(r'217 (frame|warm|sample) (.*)',data):
    if kind=='sample':
        assert sample==frames and row==f'L{sample//3+1:02}-{sample%3}'
        sample+=1
        continue
    assert frames==sample-1 and frames<24
    jet=['07','49','49','quad','07','49','quad','07'][frames//3]
    exp=f"quad={jet=='quad'} arc49={jet=='49'} hardware={sys.argv[2]!='missing' or jet!='49'}".lower()
    assert row==exp,(frames,row,exp)
    if kind=='warm':
        assert frames==0
        warm+=1
    else: frames+=1
assert warm==2 and sample==frames==24,(sample,frames,warm)
print(sys.argv[2],'measured',frames,'warm',warm)
PY2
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
