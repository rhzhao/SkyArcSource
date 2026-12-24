set -e
stage="$E/$1"
mkdir -p "$stage"
cargo test --locked -p sky-arc --release --no-default-features --features apple-native --lib --no-run --message-format=json >"$stage/build.jsonl"
python3 - "$stage" <<'PY'
import json,sys,pathlib,shutil
d=pathlib.Path(sys.argv[1])
events=list(map(json.loads,(d/'build.jsonl').read_text().splitlines()))
exe,=[r['executable'] for r in events if r.get('executable') and r['target']['name']=='sky_arc']
src,=[pathlib.Path(r['out_dir']) for r in events if r['reason']=='build-script-executed' and (pathlib.Path(r['out_dir'])/'hardware.metal').exists()]
shutil.copyfile(src/'hardware.metal',d/'A.metal')
shutil.copyfile(src/'city.metal',d/'city.metal')
shutil.copy(exe,d/'trial')
PY
cmp "$stage/A.metal" "$D/A.metal"
"$stage/trial" > "$stage/tests.log"
tail -3 "$stage/tests.log"
