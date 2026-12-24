#!/bin/bash
set -euo pipefail
cd "$K"
q=$1
for k in on 64;do
 test -e "$D/survey/A-A-$q-photo-hill$k/ok"
 python3 -B serial.py python3 -B pixel31.py hill${q}_$k A-A-$q-photo-hilloff A-A-$q-photo-hill$k
done
python3 -B serial.py python3 -B pixel31.py switch${q} A-B-$q-photo-vis0 B-A-$q-photo-vis1
