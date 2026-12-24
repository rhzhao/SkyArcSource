#!/bin/bash
# CPU only. Injects one attachment or ray fault at a time into X2's own entry code on round-1 inputs.
set -eu; cd "$(dirname "$0")"; export TMPDIR="$PWD/tmp"
clang++ -std=c++20 -O2 -ffp-contract=off -w -I. faults.cpp -o tmp/faults
for c in x1-day synthetic-day; do tmp/faults ../tmp/$c.bin tmp/$c.out 1 > faults-$c.json & done; wait
python3 -B - <<'P'
import json
for c in ('x1-day','synthetic-day'):
    f = json.load(open(f'faults-{c}.json'))['faults']; assert f['none']['same'] == f['none']['tested']; assert f['all_attachments_zero']['same'] == 0
    for k, v in f.items(): n = v['tested']; print(c, k, {a: round(v[a]/n*100,2) for a in ('same','one','two_to_5','six_to_23','over_23')}, 'max', v['max'])
P
