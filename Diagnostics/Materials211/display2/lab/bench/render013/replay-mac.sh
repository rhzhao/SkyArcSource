#!/bin/bash
# Run from repo root with an unused diagnostics folder. Never connects to a phone.
set -euo pipefail
: "${D:?Set D to a new render013 diagnostics folder on SkyArcStorage}"
[[ "$D" == /Volumes/SkyArcStorage/Diagnostics/* && -d /Volumes/SkyArcStorage/Workspace && ! -e "$D" ]]
mkdir "$D"
export D
. tools/rust-env.sh
export TMPDIR=/Volumes/SkyArcStorage/Temp/render013
mkdir -p "$TMPDIR"
lab=bench/render013
cargo test --locked -p sky-arc --release --no-default-features --features apple-native --lib --no-run --message-format=json > "$D/build.jsonl"
bin=$(python3 - "$D" <<'PY'
import json,sys,pathlib,shutil
d=pathlib.Path(sys.argv[1])
events=list(map(json.loads,(d/'build.jsonl').read_text().splitlines()))
exe,=[r['executable'] for r in events if r.get('executable') and r['target']['name']=='sky_arc']
src,=[pathlib.Path(r['out_dir'])/'hardware.metal' for r in events if r['reason']=='build-script-executed' and (pathlib.Path(r['out_dir'])/'hardware.metal').exists()]
shutil.copyfile(src,d/'A.metal')
print(exe)
PY
)
cp "$bin" "$D/trial"
(cd "$lab/rust-gpu"; MSL_VERSION=20400 METAL_COMPILE=runtime scripts/build-shader.sh shader "$D/rust")
python3 "$lab/adapt.py" "$D/rust/macos/pane_mask_fs.metal" "$D/pane.metal"
python3 "$lab/adapt.py" "$D/rust/macos/kovik_mask_fs.metal" "$D/kovik.metal"
python3 "$lab/variants.py" "$D" --rust "$D/pane.metal" --kovik "$D/kovik.metal" >"$D/hashesFinal"
export SKYARC_MOBILE_BUDGET=1 SKYARC_VARIANTS="$D" SKYARC_DUO_VIEWS=6,7,21,35,41,49
run_shader_cycle() {
    export SKYARC_TRIAL_MODE="$2" SKYARC_CANDIDATES="$3" SKYARC_TRIAL_DIR="$D/$1"
    unset SKYARC_STAGE_TIMES
    if [[ $2 == stages ]]; then export SKYARC_STAGE_TIMES="$D/$1.csv"; fi
    "$D/trial" shader_cycle --ignored --nocapture >"$D/$1.log" 2>&1
    if [[ $2 == time ]]; then python3 "$lab/analyze.py" "$D/$1/raw.csv" "$D/$1"; fi
}
run_shader_cycle round1 time ANCB
run_shader_cycle split time ATXHN
run_shader_cycle kovik time AZY
for v in A N T B C Z Y; do run_shader_cycle "still$v" image "$v"; done
for v in A T N; do run_shader_cycle "profile$v" stages "$v"; done
export SKYARC_DUO_VIEWS=7,35
for v in A N T Z; do run_shader_cycle "move$v" motion "$v"; done
export SKYARC_DUO_VIEWS=$(python3 -c "print(','.join(map(str,range(1,57))))")
for v in A N T; do run_shader_cycle "full$v" image "$v"; done
run_shader_cycle recover image A
for mode in still move full; do
    for folder in "$D/$mode"?; do
        v=${folder: -1}
        if [[ $v != A ]]; then python3 "$lab/compare.py" "$D/${mode}A/A" "$folder/$v" "$folder.csv"; fi
    done
done
python3 "$lab/compare.py" "$D/fullA/A" "$D/recover/A" "$D/recover.csv"
