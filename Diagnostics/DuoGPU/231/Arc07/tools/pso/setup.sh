#!/bin/bash
set -eu
D="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07"
cd "$D/work/f231"
. tools/rust-env.sh
export TMPDIR="$D/tmp" CARGO_NET_OFFLINE=true
dep=$(echo "$D"/target/native-2719205686843913b65b/release/build)
lib=$(ls "$dep"/metal/*/out/libmetal-*.rlib|head -1)
search=()
for d in "$dep"/*/*/out;do search+=(-L "dependency=$d");done
cd "$D"
rustc --edition=2021 -D warnings -C lto=thin -C opt-level=2 "$@" "${search[@]}" --extern "metal=$lib"
