#!/bin/zsh
# CPU and offline compiler only. No GPU, cargo or device. Writes this folder only.
set -euo pipefail
cd "${0:A:h}"; mkdir -p tmp out controls; export TMPDIR="$PWD/tmp"
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
python3 -B gen.py > out/gen.log
pids=()
python3 -B semantics.py daylight > out/semantics-daylight.log 2>&1 & pids+=($!)
python3 -B semantics.py clear_dusk > out/semantics-clear_dusk.log 2>&1 & pids+=($!)
python3 -B native.py > out/native.log 2>&1 & pids+=($!)
{ python3 -B pages.py && $R --edition=2021 -O admit.rs -o tmp/admit && tmp/admit tmp/materials.bin; } > out/admit.log 2>&1 & pids+=($!)
for p in $pids; do wait $p; done
python3 -B -c 'import json;v=json.load(open("variant.json"));assert v=={"entry":"facade_fs","fc":None,"route":"no31"}'
echo "A r1 checks passed"
