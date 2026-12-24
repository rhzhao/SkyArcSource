#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
label=$1
case "$label" in
 splitG) arm=GS;;
 splitF) arm=FS;;
 facade) arm=F;;
 wall) arm=F2;;
 glass) arm=G;;
 *) exit 2;;
esac
if [[ $arm == G || $arm == F ]];then
  python3 -B - "$arm" <<'PY'
from shotgate import *
a=sys.argv[1]
name='split'+a
BatchProof(221).compare(name,REFERENCES,[name],a+'S')
PY
fi
if [[ $arm == G || $arm == FS ]];then order=(0 1);else order=(1 0);fi
python3 -Bu flight.py 221 "$label" nora-photos "$arm:${order[0]}:1" "$arm:${order[1]}:1"
python3 -B quality.py 221 "$label" --base nora01b nora02 nora03 nora04 --compare "$label"
python3 -B - "$label" "$arm" <<'PY'
from shotgate import *
q=BatchProof(221)
q.compare(sys.argv[1],REFERENCES,[sys.argv[1]],sys.argv[2])
print(len(q.callback_audit),'x690 callbacks verified')
PY
