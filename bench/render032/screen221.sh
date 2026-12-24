#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
root="$D/frames/b221/images"
case "$1" in
  F) ref=facade; code=F; control=FS; part=splitF; start=251; end=280; n=nora01b;;
  F2) ref=wall; code=F2; control=''; part=''; start=489; end=518; n=nora02;;
  *) exit 2;;
esac
python3 -B - "$ref" "$code" <<'PY'
from shotgate import *
BatchProof(221).compare(sys.argv[1],REFERENCES,[sys.argv[1]],sys.argv[2])
PY
if [[ -n "$part" ]];then
 python3 -Bu flight.py 221 "${part}Fixed" photos "$control:1:1" "$control:0:1"
 python3 -B quality.py 221 "${part}Fixed" --base fixed01 --compare "${part}Fixed" --min 1
 python3 -B - "${part}Fixed" "$control" <<'PY'
from shotgate import *
BatchProof(221).compare(sys.argv[1],['fixed01'],[sys.argv[1]],sys.argv[2],fixed=True)
PY
fi
python3 -Bu flight.py 221 "${ref}Fixed" photos "$code:0:1" "$code:1:1"
python3 -B quality.py 221 "${ref}Fixed" --base fixed01 --compare "${ref}Fixed" --min 1
python3 -B - "${ref}Fixed" "$code" <<'PY'
from shotgate import *
BatchProof(221).compare(sys.argv[1],['fixed01'],[sys.argv[1]],sys.argv[2],fixed=True)
PY
python3 -Bu flight.py 221 "${ref}Motion" nora-photos "$code:0:1" "$code:1:1" --motion "$start-$end"
python3 -B quality.py 221 "${ref}Motion" --base nora01b nora02 nora03 nora04 --compare "${ref}Motion"
