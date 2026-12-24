#!/bin/bash
set -euo pipefail
cd "$K"
work=owned11live
target=hit11live2
if [[ ! -e "$D/$target" ]];then
 if [[ ! -e "$D/$work" ]];then cp -cR "$D/isolateA" "$D/$work"; python3 -B OWN11/patch.py "$D/$work";fi
 cp -cR "$D/$work" "$D/$target"
 python3 -B HIT11/patch.py "$D/$target"
 python3 -B HIT11/bind31.py "$D/$target"
fi
if [[ ! -e "$D/bin/$target" ]];then python3 -B serial.py bash build.sh "$target" "$target" > "$D/logs/build-$target" 2>&1;fi
python3 -B serial.py "$D/bin/$target" world::revision::tests --nocapture --test-threads=1 > "$D/logs/test-$target" 2>&1
grep 'registered_k06_340_matches_its_offline_manifest.*ok\|test result' "$D/logs/test-$target"
export DYN_EXTERNAL_A=1 DYN_SS_SRC="$D/proof/AA" SKYARC_DYN_NOSAVE=1 SS07=1 SKYARC_DYN_OVERLAP=1 SKYARC_DYN_TWICE=1
export SKYARC_DYN_PICK_EAST=1822.2971,-2633.6389 SKYARC_DYN_PICK_DOME=1822.2971,-2633.6389
export SKYARC_DYN_CASES=remove,move
function one {
 local dest="$D/jobs/HIT11/out/$1"
 test ! -e "$dest" || return 0
 mkdir -p "$D/jobs/HIT11/out"
 shift
 SKYARC_DYN_OUT="$dest" env "$@" python3 -B serial.py "$D/bin/$target" apple::scene::dyn_world::rebuild::dyn_world_rebuild --ignored --nocapture --exact --test-threads=1 > "$dest.log" 2>&1 || { test -e "$dest/failures.txt" || { tail -18 "$dest.log";exit 2; }; }
 echo "case $dest"; head -6 "$dest/failures.txt"
 if [[ -e "$dest/hit11-summary.csv" ]];then head -7 "$dest/hit11-summary.csv";fi
}
for budget in reduced desk;do
 unset SKYARC_MOBILE_BUDGET
 if [[ $budget == reduced ]];then export SKYARC_MOBILE_BUDGET=1;fi
 one "${budget}1registered" HIT11=1 SKYARC_DYN_OWN11=1
 one "${budget}1control" SKYARC_DYN_OWN11=1
 one "${budget}1circle" HIT11=1
done
