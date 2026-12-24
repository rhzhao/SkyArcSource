#!/bin/sh
# R8 offline controls only. Every process/copy in the collectors is mocked.
set -eu
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
mkdir -p tmp motion/tmp evidence
python3 -B snapshot.py
for test in ledger_test map_test map_cpu r5_test transfer_test tail_test cause_test cause_cpu use_cpu compose_test clone_test evidence_build
do
    python3 -B "$test.py" > "evidence/$test.log" 2>&1 || { cat "evidence/$test.log" >&2; exit 1; }
    cat "evidence/$test.log"
done
