#!/bin/bash
set -euo pipefail
cd "$K"
function survey(){
 local spec="$1" tag="${1##*:}" root="${1%:*}";root="${root%:*}"
 local path="$D/survey/${root//:/-}-$tag"
 [[ -f "$path/ok" ]] || python3 -B serial.py python3 -B survey.py "$spec"
}
python3 -B serial.py "$D/bin/occView" '::occ05::' --test-threads=1 > "$D/logs/occViewCPU"
SKYARC_HILL08_OUT="$D/jobs/HILL08/real" python3 -B serial.py "$D/bin/mountain" hill08_offline --test-threads=1 --nocapture --ignored > "$D/logs/hill08real" 2>&1
for q in 1 2;do
 EXE=occView OCCMODE=observe OCCTERRAIN=observe survey "A:A:$q:photo:all:occreal"
 EXE=sight2 survey "A:B:$q:photo:all:vis0"
 EXE=sight2 survey "B:A:$q:photo:all:vis1"
 EXE=mountain HILL08=0 survey "A:A:$q:photo:all:hilloff"
 EXE=mountain HILL08=1 survey "A:A:$q:photo:all:hillon"
 EXE=mountain HILL08=1 HILL08_BLOCK=64 survey "A:A:$q:photo:all:hill64"
done
