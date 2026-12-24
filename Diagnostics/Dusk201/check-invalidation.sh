set -eu
. tools/rust-env.sh
cd "$D/control210"
python3 -B - <<'PY'
from pathlib import Path
q=Path('graphics/src/apple/review.rs')
s=q.read_text()
line='include!("../../../bench/render024/edges.rs");'
assert s.count(line)==1
q.write_text(s.replace(line,Path('bench/render024/edges.rs').read_text().replace('let mut prev = None;', 'eprintln!("Force both {id}"); let mut prev = None;')))
PY
bash "$D/compile" invalidate210
! cmp -s "$D/fit210.test" "$D/invalidate210.test"
grep -F 'control210/graphics' "$D/invalidate210.lib"
export SKYARC_MOBILE_BUDGET=1
for tag in rebuilt210a rebuilt210b rebuilt210c; do
 SKYARC_CANOPY_TRANSITIONS="$D/edges$tag" "$D/invalidate210.test" review_canopy_transitions --ignored --nocapture > "$D/edges$tag.log" 2>&1
 test "$(grep -c 'Force both' "$D/edges$tag.log")" = "6"
 python3 -B bench/render024/edges.py "$D/edges$tag" > "$D/edges$tag.audit"
 cat "$D/edges$tag.audit"
done
