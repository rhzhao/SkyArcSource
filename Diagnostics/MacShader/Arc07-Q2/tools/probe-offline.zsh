#!/bin/zsh
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/A/probe
B=${1:-q2p1}; M=${PWD:h:h:h}; mkdir -p tmp; export TMPDIR=$PWD/tmp
shasum -a 256 -c SHA256SUMS > tmp/sha.log || { cat tmp/sha.log; exit 1 }
print -l {H,O,G}/clear_dusk-*.metal | xargs -P 6 -I{} zsh -c 'f={}; xcrun -sdk macosx metal -w $f -o tmp/${${f:r}/\//-}.metallib' || exit 1
