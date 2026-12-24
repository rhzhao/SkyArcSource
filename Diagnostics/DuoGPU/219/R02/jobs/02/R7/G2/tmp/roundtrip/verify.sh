#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p tmp
. ./env.sh
python3 -B assemble.py > assembly.log
python3 -B check.py > static.log
python3 -B regression.py > regression.log
python3 -B distance_cases.py > distance.log
python3 -B bounds_cases.py > bounds.log
python3 -B bounds_cases.py --vectors > vectors.json
rustfmt --edition 2021 --check cases.rs replay_cases.rs sve_cases.rs rce_cases.rs vpi_cases.rs
: > cases.log
: > counts.log
for unit in cases replay_cases sve_cases rce_cases vpi_cases; do
    if [ "$unit" = cases ]; then set -- --cfg g2_fixture; else set --; fi
    rustc --edition 2021 -D warnings "$@" "$unit.rs" -o "tmp/$unit"
    "tmp/$unit" >> cases.log 2>> counts.log
done
cat static.log regression.log distance.log bounds.log cases.log
