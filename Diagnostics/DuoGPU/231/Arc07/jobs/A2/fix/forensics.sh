#!/bin/zsh
# NOT RUN by A2. For the integrator, only after a compile is separately allowed. CPU compile to AIR, no GPU.
# Usage: ./forensics.sh NEW_EMPTY_DIR     Same flags as tools/hlp/r1/compile.csv.
set -euo pipefail
here=${0:A:h}; out=${1:?new directory}; mkdir "$out"; out=${out:A}; export TMPDIR=$out/tmp; mkdir $TMPDIR
F=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F
cp $F/daylight.metal $out/F.metal
for m in COPY HLP; do cp $here/out/daylight-$m.metal $out/$m.metal; done
for m in F COPY HLP; do
  xcrun --sdk iphoneos metal -mios-version-min=17.0 -fmodules-cache-path=$TMPDIR/modules -c $out/$m.metal -o $out/$m.air
  xcrun --sdk iphoneos metal-objdump --disassemble $out/$m.air > $out/$m.ll
done
map=hlp_facade_fs=facade_fs,hlp_f1_landscape=f1_landscape,hlp_f1_forward=f1_forward,hlp_kovik_surface=kovik_surface,hlp_district_paving=district_paving,hlp_facade_glass=facade_glass
a=(python3 -B $here/airgraph.py)
echo "1 F functions untouched in COPY and HLP (must pass)";  $a all $out/F.ll $out/COPY.ll; $a all $out/F.ll $out/HLP.ll
echo "2 COPY chain equals F chain (must pass)";              $a same $out/F.ll facade_fs $out/COPY.ll hlp_facade_fs $map
echo "3 HLP vs COPY, expect hlp_facade_glass only";          $a same $out/COPY.ll hlp_facade_fs $out/HLP.ll hlp_facade_fs || true
echo "4 call graphs";                                        for m in COPY HLP; do $a graph $out/$m.ll hlp_facade_fs $out/rt-$m.csv; done
