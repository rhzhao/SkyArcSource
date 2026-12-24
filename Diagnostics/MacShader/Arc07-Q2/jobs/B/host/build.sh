#!/bin/bash
# Makes work/host4 and archive/native04. Only in the main thread's exclusive slot:
#   python3 -Bu tools/slot.py native04 bash jobs/B/host/build.sh
# Needs work/host3 as E1/r2 left it. Refuses to replace an existing host4 or native04.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
H="$M/jobs/B/host"
cd "$M"; export PYTHONDONTWRITEBYTECODE=1
test -d work/host3; test ! -e work/host4; test ! -e archive/native04
bash "$H/verify.sh"
cp -cR work/host3 work/host4
python3 -B "$H/apply.py" "$M/work/host4" > logs/bhost-apply.json
bash tools/build.sh host4 native04
cd work/host4; b="$M/archive/native04"
"$b" mac_ --test-threads 1 | tee "$H/tmp/native04-mac.log" | tail -2
# native03 has 28: 13 belong to the two replaced files, which now hold 15.
grep -q 'test result: ok. 30 passed; 0 failed; 1 ignored' "$H/tmp/native04-mac.log"
"$b" strict_labels_5 --test-threads 1 | tail -2
"$b" sequence_gate --test-threads 1 | tail -2
MAC_LINEAGE="$M/jobs/E1/r2/lineage.tsv" "$b" mac_lineage_files --ignored --nocapture 2>&1 | tail -3
echo "native04 ready"
