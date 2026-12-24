#!/bin/bash
# For the main thread, in its own compile slot. Not run by E1.
# replay.sh [host name] [binary tag]    default: host3 native03, the names tools/run.py already knows
# Copies the frozen host2, patches, builds, then runs the tests that need no GPU.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
J="$M/jobs/E1/r2"
name=${1:-host3}
tag=${2:-native03}
export TMPDIR="$J/tmp"
(cd "$J" && shasum -a 256 -c SHA256SUMS)
test ! -e "$M/work/$name"
test ! -e "$M/archive/$tag"
python3 -B "$J/selftest.py"
cp -cR "$M/work/host2" "$M/work/$name"
python3 -B "$J/apply.py" "$M/work/$name" > "$M/logs/e1r2-apply-$name.json"
"$M/tools/build.sh" "$name" "$tag"
cd "$M/work/$name"
b="$M/archive/$tag"
"$b" mac_                                   # expect 28 passed, 1 ignored
"$b" strict_labels_5                        # now with P1B/ALT and F/ALT
"$b" sequence_gate
MAC_LINEAGE="$J/lineage.tsv" "$b" mac_lineage_files --ignored --nocapture
python3 -B "$J/negative.py" "$b" "$M/work/$name"
echo "Next, in the GPU slot: python3 -B $J/negative.py $b $M/work/$name --device"
