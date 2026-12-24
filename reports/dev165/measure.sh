#!/bin/bash
# Pass two prebuilt Rust test executables and an empty output directory.
# This script runs a desktop GPU workload and never connects to a phone.
set -eu
if [ "$#" -ne 3 ] || [ ! -x "$1" ] || [ ! -x "$2" ]; then
  echo "usage: bash measure.sh BEFORE AFTER FRESH_DIRECTORY" >&2
  exit 2
fi
out=$3
mkdir "$out"
unset SKYARC_DEV_PROFILE SKYARC_DEV_MSAA SKYARC_DEV_MOVE SKYARC_DEV_SAMPLES MTL_DEBUG_LAYER
for slot in A B C D; do
  case "$slot" in
    A|D) bin=$1; label=before ;;
    B|C) bin=$2; label=after ;;
  esac
  for mode in fixed motion; do
    name="$mode-$slot"
    export SKYARC_DEV_OUT="$out/$name"
    if [ "$mode" = motion ]; then
      export SKYARC_DEV_MOVE=1 SKYARC_DEV_FRAMES=180 SKYARC_VIEWS=03,33,34
    else
      unset SKYARC_DEV_MOVE
      export SKYARC_DEV_FRAMES=120 SKYARC_VIEWS=03,15,20,25,33,34,49
    fi
    echo "$name $label"
    /usr/bin/time -l "$bin" gpu::benchmark::dev_render_review --exact --ignored --nocapture > "$out/$name.log" 2>&1
    grep -q 'test result: ok. 1 passed' "$out/$name.log"
    cp "$out/$name/frames.csv" "$out/$name.csv"
    grep -E 'test result:|maximum resident|peak memory' "$out/$name.log"
  done
done
