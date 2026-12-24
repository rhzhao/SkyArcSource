#!/bin/bash
set -eu
ver=${1:?}
app=${2:?}
check=${3:?}
[[ $ver == 191 || $ver == 192 ]]
[[ $(date +%s) -lt 1797610200 ]]
bin="$app/SkyArcApple"
sha=$(shasum -a 256 "$bin"|cut -d' ' -f1)
grep -F -x "$ver iPhoneOS $sha $bin" "$check" >/dev/null
if [[ $ver == 191 ]];then
   [[ $(date +%s) -lt 1797606000 ]]
   [[ $(wc -l < "$Y/restore192v3-check.txt") -eq 2 ]]
fi
python3 platform/Apple/install-duo.py --install-only --native-app "$app" --native-sha256 "$sha"
python3 - "$ver" <<'PY'
import runpy,sys
t=runpy.run_path('platform/Apple/install-duo.py')
v=t['device_build'](t['duo']()[0]);assert v==sys.argv[1],v
print('Readback org.skyarc.flightlab',v)
PY
date
