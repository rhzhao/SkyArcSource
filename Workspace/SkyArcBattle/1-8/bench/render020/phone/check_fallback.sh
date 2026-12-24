#!/bin/bash
# Work in a disposable, independent source clone. Exclude simulated failures
# from both human builds and the same-host interleaving performance runs.
set -euo pipefail
dst="$H/conditions/fallback-proof"
base="$Y/ship5"
test ! -e "$dst"
mkdir "$dst"
(cd "$base/frozen" && shasum -a256 -c "$base/frozen.sha256" > "$dst/sources.log")
cp -cR "$base/frozen" "$dst/src"
cd "$dst/src"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/fallback020"
python3 - <<'PY'
from pathlib import Path
p=Path('graphics/src/apple/pipeline.rs')
s=p.read_text()
for name,n in [('nocturnal',1),('night_town',2)]:
    start='    pub(super) fn '+name+'(d: &DeviceRef)'
    assert s.count(start)==1
    idx=s.index('{',s.index(start))+1
    s=s[:idx]+'''
        #[cfg(test)]
        if std::env::var("SKYARC_FAIL_TEST").unwrap().parse::<u8>().unwrap()>='''+str(n)+''' {
            return Err("expected fault in private test".into());
        }
'''+s[idx:]
p.write_text(s)
PY
target="$dst/src/graphics/src/apple/pipeline.rs"
diff -u "$base/frozen/graphics/src/apple/pipeline.rs" "$target" > "$dst/test.diff" || test $? = 1
export SKYARC_CASES=06,07,10,11,12,14 SKYARC_MOBILE_BUDGET=1
for n in 2 1 0; do
   export SKYARC_CONDITIONS="$dst/test$n" SKYARC_FAIL_TEST="$n"
   cargo test --locked -p sky-arc --release --lib --no-default-features --features apple-native review_conditions -- --ignored --nocapture >"$dst/test$n.log" 2>&1 || { tail -30 "$dst/test$n.log";exit 1; }
   grep -F '1 passed' "$dst/test$n.log"
   grep 'SkyArc night' "$dst/test$n.log"
   grep -F 'SkyArc A1 Metal hardware RT' "$dst/test$n.log"
   case $n in
     2) grep -qF 'night town using regular hardware RT' "$dst/test$n.log";;
     1) grep -qF 'night N unavailable' "$dst/test$n.log"; ! grep -qF 'night town using' "$dst/test$n.log";;
     0) grep -qF 'night N ready' "$dst/test$n.log";;
   esac
   "$PY" "$SSD/Workspace/SkyArcEngine/bench/render020/conditions.py" "$dst/test$n" -o "$dst/test$n-review"
done
