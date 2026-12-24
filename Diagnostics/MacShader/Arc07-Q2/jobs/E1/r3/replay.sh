#!/bin/bash
# For the main thread, in its own compile slot. No GPU. E1 has not run it.
#   bash replay.sh          copy host3 to host5, patch, self test, build archive/native05, tests, refused options
#   bash replay.sh test     only the tests again, on a finished native05
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
J="$M/jobs/E1/r3"
H="$M/work/host5"
B="$M/archive/native05"
/sbin/mount | grep ' on /Volumes/SkyArcStorage (' > /dev/null
cd "$J"
mkdir -p tmp
export TMPDIR="$J/tmp"
shasum -a 256 -c SHA256SUMS > tmp/sums.log || { grep -v ': OK' tmp/sums.log; exit 1; }
if [ "${1:-}" != test ]; then
  test ! -e "$H" && test ! -e "$B" || { echo "host5 or native05 exists already: look at it first, nothing was changed"; exit 1; }
  python3 -B chain.py
  python3 -B selftest.py
  cp -cR "$M/work/host3" "$H"
  python3 -B apply.py "$H" > "$M/logs/e1r3-apply-host5.json"
  bash "$M/tools/build.sh" host5 native05
fi
cd "$H"
L="$J/tmp/tests.log"
"$B" mac_ > "$L" 2>&1 || { tail -60 "$L"; exit 1; }
for t in mac_slot_switches safe_math_is_for_images mac_period_real_sources; do
  grep "$t \.\.\. ok" "$L" || { echo "missing test $t"; exit 1; }
done
grep '^test result' "$L"                       # native03 had 28 passed 1 ignored, two passed and one ignored are new
"$B" strict_labels_5 | grep '^test result: ok. 1 passed'
"$B" sequence_gate | grep '^test result: ok'
for t in mac_lineage_files:MAC_LINEAGE_OK mac_chain_files:MAC_CHAIN_OK; do
  MAC_LINEAGE="$J/chain.tsv" "$B" "${t%%:*}" --ignored --nocapture > "$L" 2>&1 || { tail -40 "$L"; exit 1; }
  grep -o "${t##*:},.*" "$L"
done
python3 -B "$J/negative.py" "$B" "$H"
cat <<EOF
Offline part done. Next, only in the GPU slot, one after the other:
  python3 -B $J/negative.py $B $H --device
  python3 -B $J/drive.py norm51 F a_W1 a_R2W B1 Bm F --period 1 --pts 300,558,590
  python3 -B $J/drive.py safe51 F a_W1 a_R2W B1 Bm F --period 1 --pts 300,558,590 --safe
  python3 -B $J/drive.py norm50 F a_W1 B1 Bm F --pts 300,575,590
  python3 -B $J/drive.py safe50 F a_W1 B1 Bm F --pts 300,575,590 --safe
  (cd $M/tools && python3 -B audit.py norm51 safe51 norm50 safe50)
norm51 must first show the known changes again: a_W1 4 pixels at 558, B1 9/36/153 pixels.
Timing stays on native03.
EOF
