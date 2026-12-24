#!/bin/bash
# Each stage uses the same attested Build. Stop on any new pixel.
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
B="$D/frames/b221/images"
case "$1" in
fixed)
 python3 -Bu flight.py 221 vFixed photos V:1:1 V:0:1
 python3 -B quality.py 221 vFixed --base fixed01 --compare vFixed --min 1
 python3 -B - <<'PY'
from shotgate import *
from quality import rgb
from numpy import abs as absolute, int16
q=BatchProof(221)
sample=rows(q.image/'vFixed.csv')
boxes=[]
for rec in sample:
 if rec['arm']!='V':continue
 name=rec['image'];p=rec['period']
 original=next(t for t in sample if t['arm']=='A'and t['period']==p and t['image']==name)
 if name in ('01.png','15.png'):
  a=rgb(original['path']).astype(int16)
  b=rgb(rec['path']).astype(int16)
  for label,x,y,w,h in [('M',930,995,12,12),('L',67,724,7,5)]:
   e=absolute(a[y:y+h,x:x+w]-b[y:y+h,x:x+w])
   boxes.append(dict(image=name,label=label,x=x,y=y,w=w,h=h,count=int((e.max(axis=2)>0).sum()),peak=int(e.max()),original=original['sha256'],candidate=rec['sha256']))
require(len(boxes)==4,'old cluster sample')
output(q.image/'vFixed-old.csv',boxes)
print([(i['image'],i['label'],i['count'],i['peak'])for i in boxes])
q.compare('vFixed',['fixed01'],['vFixed'],'V',fixed=True)
PY
;;
nora)
 python3 -B - <<'PY'
from shotgate import *
BatchProof(221).compare('vFixed',['fixed01'],['vFixed'],'V',fixed=True)
PY
 for i in 1 2 3;do
   order=(V:1:1 V:0:1)
   if [[ "$i" == 2 ]];then order=(V:0:1 V:1:1);fi
   python3 -Bu flight.py 221 "v$i" nora-photos "${order[@]}"
   python3 -B quality.py 221 "v$i" --base nora01b nora02 nora03 nora04 --compare "v$i"
   python3 -B - "$i" <<'PY'
from shotgate import *
label='v'+sys.argv[1]
q=BatchProof(221)
q.compare(label,REFERENCES,[label],'V')
PY
 done
 for p in 0 1;do
  python3 -B "$D/jobs/05/R3/V1/edge_counts.py" --i2 "$D/packages/dev221c/proof/src/platform/Apple/duo-nora.py" "$B"/v{1,2,3}/*-V-d${p}q1
 done
 python3 -B quality.py 221 vTriple --base nora01b nora02 nora03 nora04 --compare v1 v2 v3
;;
*) exit 2;;
esac
