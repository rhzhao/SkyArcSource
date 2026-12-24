#!/bin/bash
set -eu
cd "$K"
for z in ABBA BAAB;do
 for v in frustum frustum_null zpre_null zpre zpyr zcul zind zrun zchain hill64 hill;do
  [[ -e $D/nora/A-1-1-time-test05${v}${z}4/ok && -e "$D/cal/isotest05${v}${z}hi/ok" ]] && continue
  if [[ $v = z* ]];then test ! -e "$D/NO_DEPTH_SKIP";fi
  python3 -B serial.py env EXCLUSIVE217=1 python3 -B choose.py "test05$v:$v:1:1:time:$z"
  if [[ $v = z* ]];then
   for j in 1 2 3 4; do
    x=$D/nora/A-1-1-time-test05${v}${z}$j
    m=$(python3 -B -c 'import json,sys;print(json.load(open(sys.argv[1]))["options"]["SKYARC_DEPTH05"])' "$x/run.json")
    python3 -B DEPTH05/check31.py "$x" "$m"
   done
  fi
 done
done
