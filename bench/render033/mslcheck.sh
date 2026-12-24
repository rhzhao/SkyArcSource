#!/bin/bash
set -euo pipefail
cd "$W"
. tools/rust-env.sh
dep=$(echo "$H"/target/native-*/release/build)
lib=$(ls "$dep"/metal/*/out/libmetal-*.rlib|head -1)
search=()
for d in "$dep"/*/*/out;do search+=(-L "dependency=$d");done
rustc --edition=2021 -C lto=thin -C opt-level=2 "$Z/mslcheck.rs" "${search[@]}" --extern "metal=$lib" -o "$T/mslcheck"
"$T/mslcheck" "$@"
