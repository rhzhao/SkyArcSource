#!/bin/bash
set -euo pipefail
cd "$K"
python3 -B serial.py bash build.sh marker2 mark06A app
python3 -B - <<'PY'
import mmap,os
from pathlib import Path
p=Path(os.environ['D'])/'bin'/'marker2'
with p.open('rb')as h,mmap.mmap(h.fileno(),0,access=mmap.ACCESS_READ) as m:
 assert m.find(b'event_origin_s,event_delivered_s,marker,missed')>0
PY
python3 -B serial.py env EXCLUSIVE217=1 caffeinate -di python3 -B show31.py marktwo:a:1:1:mark:A:45:24
bash PACE06/real31.sh marker
