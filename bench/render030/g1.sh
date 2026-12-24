#!/bin/bash
set -euo pipefail
cd "$K"
export SKYARC_STOCK=1 EXE=replay
python3 -B sky_reuse.py
for q in 1 2; do
 python3 -B run.py "BBXvsXMixG1reuse:photo:$q:27,20,21,13,06,07,35,49:g1" "BBXvsXMixG1split:photo:$q:27,20,21,07:g1"
done
for j in 0 1 2 3 4 5;do
 arms=(B MixG1split MixG1reuse MixG1reuse MixG1split B)
 python3 -B nora.py "${arms[$j]}:1:1:stages:dup$j"
done
for p in BBXvsXMixG1reuse MixG1reuseXvsXBB MixG1splitXvsXMixG1reuse MixG1reuseXvsXMixG1split;do
 python3 -B run.py "$p:time:2:27,20,21,13,07:g1"
done
