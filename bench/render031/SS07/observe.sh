#!/bin/bash
set -euo pipefail
cd "$K"
export EXE=$1 SS07=$2 SS07_AUDIT=1
tag=$3
key=$4
for x in 11 01 12 02;do
 p=${x:0:1}; q=${x:1}
 target=$D/nora/$key-$p-$q-time-$tag
 if [[ ! -e $target/ok ]]; then python3 -B serial.py python3 -B nora.py "$key:$p:$q:time:$tag" || { grep -q 'invalid certificate' "$target/log" && touch "$D/NO_SUN_SKIP"; exit 1; };fi
 python3 -B SS07/audit.py "$target" "$SS07"
done
for q in 1 2;do
 target=$D/survey/$key-$key-$q-photo-$tag
 if [[ ! -e $target/ok ]]; then python3 -B serial.py python3 -B survey.py "$key:$key:$q:photo:all:$tag" || { grep -q 'invalid certificate' "$target/log" && touch "$D/NO_SUN_SKIP"; exit 1; };fi
 python3 -B SS07/audit.py "$target" "$SS07"
done
