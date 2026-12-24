#!/bin/bash
set -eu
cd "$K"
if ! [[ -e "$D/bin/dynid1" ]];then
 if ! [[ -d "$D/dynlightid1" ]];then
  cp -cR "$D/dynlight3" "$D/dynlightid1"
  python3 -B DYN/identity31.py "$D/dynlightid1"
 fi
 python3 -B serial.py bash build.sh dynid1 dynlightid1 > "$D/logs/build-dynid1" 2>&1
fi
for opt in 'AA probe' 'Ss2gate probeext' 'Ss2audit probeext' 'Ssaudit probeext' 'Ss2audit probe';do
 bash DYN/idcheck.sh 1 restricted $opt s1 fwd
done
for b in restricted desk;do
 bash DYN/idcheck.sh 1 $b Ss2gate fullext s1 fwd
 SKYARC_DYN_PICK_EAST=1656.8,-2813.0 bash DYN/idcheck.sh 1 $b Ss2gate fullext m2 rev
done
