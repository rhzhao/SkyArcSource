#!/bin/zsh
# Main thread only (compiler + GPU). Optional: it does not block timing.
#   ./replay.sh [batch]      default q2p1, 8 launches x 4 clear_dusk frames
cd "${0:A:h}" || exit 1
B=${1:-q2p1}; M=${PWD:h:h:h}; mkdir -p tmp; export TMPDIR=$PWD/tmp
shasum -a 256 -c SHA256SUMS > tmp/sha.log || { cat tmp/sha.log; exit 1 }
print -l {H,O,G}/clear_dusk-*.metal | xargs -P 6 -I{} zsh -c 'f={}; xcrun -sdk macosx metal -w $f -o tmp/${${f:r}/\//-}.metallib' || exit 1
python3 -B run_probe.py $B F ap_FF ap_CC ap_FC ap_CF ap_GAP ap_GAPneg F --binary native03 --period 1 --read --pts 211,325,558,575 || exit 1
(cd $M/tools && python3 -B audit.py $B) || exit 1
python3 -B count.py $B
