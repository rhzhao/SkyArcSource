#!/bin/bash
# Independent macOS capture, never enables anything in a customer build.
set -eu -o pipefail
b="$Y/ship5"; dst="$H/conditions/first-pass"
test ! -e "$dst"
mkdir "$dst"
(cd "$b/frozen"; shasum -a256 -c "$b/frozen.sha256" > "$dst/input.log")
cp -cR "$b/frozen" "$dst/src"
cd "$dst/src"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/cold020"
python3 -B - <<'PY'
from pathlib import Path
p=Path("graphics/src/apple/review_conditions.rs")
a=p.read_text()
def edit(old,new):
    global a
    assert a.count(old)==1,old
    a=a.replace(old,new)
edit('let mut prime = View { ..v };','''let mut prime = View { ..v };
                                        if mode.ends_with("-night") { prime.period = 3; }
                                        if mode.starts_with("clip") {
                                            std::env::set_var("SKYARC_PRIME_CLIP", &mode);
                                        }''')
edit('"full" => targets.size,','''"full" | "clip" | "clip-night" | "async" => targets.size,
                                            "tiny" => [16, 12],
                                            "mid" => [768, 541],''')
edit('!mode.starts_with("quick-"),','''mode != "async",''')
edit('eprintln!("PREP {mode} {:?}", start.elapsed());','''std::env::remove_var("SKYARC_PRIME_CLIP");
                                eprintln!("PREP {mode} {:?}", start.elapsed());''')
edit('if repeat == 1 {','if repeat == 1 && env::var_os("SKYARC_KEEP").is_none() {')
edit('for &period in &[0, 1, 2, 3, 2, 0] {','for &period in &[env::var("SKYARC_DIRECT_CASE").unwrap().parse::<u8>().unwrap()] {')
edit('if probe.is_some() {','if true {')
p.write_text(a)
p=Path("graphics/src/apple/scene.rs")
s=p.read_text()
part='let e = pass(cmd, "Survey and flight", Some(&t.image), Some(&t.depth));'
assert s.count(part)==1
s=s.replace(part,part+'''
        if std::env::var_os("SKYARC_PRIME_CLIP").is_some() {
            e.set_scissor_rect(MTLScissorRect { x: 32, y: 32, width: 8, height: 8 });
        }''')
p.write_text(s)
PY
for file in scene.rs review_conditions.rs; do
  diff -u "$b/frozen/graphics/src/apple/$file" "graphics/src/apple/$file" >"$dst/$file.diff" || test $? = 1
done
export SKYARC_CLEAR_ONLY=1 SKYARC_MOBILE_BUDGET=1
unset SKYARC_RASTER SKYARC_FIRST_PROBE SKYARC_FOV_CHECK
for shot in 06 07 20;do
   export SKYARC_DIRECT_CASE=$(((10#$shot-1)/14)) SKYARC_CASES=$(((10#$shot-1)%14+1))
   for case in untouched keep settle async tiny mid clip clip-night full repeat;do
      unset SKYARC_PREFLIGHT SKYARC_KEEP
      case "$case" in
       untouched|repeat) ;;
       keep) export SKYARC_KEEP=1 ;;
       *) export SKYARC_PREFLIGHT="$case" ;;
      esac
      export SKYARC_CONDITIONS="$dst/$shot-$case"
      logfile="$SKYARC_CONDITIONS.log"
      cargo test --locked -p sky-arc --release --lib --no-default-features --features apple-native review_conditions -- --ignored --nocapture --test-threads=1 >"$logfile" 2>&1 || { tail -22 "$logfile";exit 1; }
      grep -qF 'hardware RT • 4947196 triangles' "$logfile"
      grep -qF '1 passed' "$logfile"
      echo "$shot $case $(grep '^PREP ' "$logfile" || true)"
   done
done
