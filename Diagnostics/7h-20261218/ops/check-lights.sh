#!/bin/bash
set -eu
for k in old8 new8;do
    unset SKYARC_LEGACY_NIGHT
    if [[ "$k" == old8 ]];then export SKYARC_LEGACY_NIGHT=1; fi
    bash "$B/conditions.sh" "$k" 06,07,10,01,11,12 >"$H/release/$k.log" 2>&1
done
unset SKYARC_LEGACY_NIGHT
"$PY" "$B/conditions.py" "$H/conditions/new8" --before "$H/conditions/old8" -o "$H/conditions/new8-history"
bash "$B/conditions.sh" fallback8 06,07,10 raster >"$H/release/fallback8.log" 2>&1
"$PY" "$B/conditions.py" "$H/conditions/fallback8" --before "$H/conditions/weather6" -o "$H/conditions/fallback8-history"
