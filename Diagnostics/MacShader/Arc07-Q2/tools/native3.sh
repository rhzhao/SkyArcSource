#!/bin/bash
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
cd "$M"
name=host3; tag=native03
J=$M/jobs/E1/r2
export TMPDIR="$J/tmp"
(cd "$J" && shasum -a 256 -c SHA256SUMS)
test ! -e "$M/work/$name"
test ! -e "$M/archive/$tag"
python3 -B "$J/selftest.py"
cp -cR "$M/work/host2" "$M/work/$name"
python3 -B "$J/apply.py" "$M/work/$name" > "$M/logs/e1r2-apply-$name.json"
bash "$M/tools/build.sh" "$name" "$tag"
cd "$M/work/$name"
b="$M/archive/$tag"
"$b" mac_ --test-threads 1
"$b" strict_labels_5 --test-threads 1
"$b" sequence_gate --test-threads 1
MAC_LINEAGE="$J/lineage.tsv" "$b" mac_lineage_files --ignored --nocapture
