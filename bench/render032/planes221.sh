#!/bin/bash
# Independent decoders. REVIEW_REQUIRED never grants a performance or visual pass.
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
case "$1" in east) prefix=ep;; fixed) prefix=cp;; *) exit 2;; esac
case "$2" in *[!a-zA-Z0-9_-]*|'') exit 2;; esac
root="$D/frames/b221/images"
out="$D/images/b221/$2"
mkdir "$out"
for ctl in 01-GP-d1q1 02-GP-d0q1; do
  folder="$out/$ctl"
  mkdir "$folder"
  input=()
  for suffix in AE GE AC GC; do
    f="$root/$prefix$suffix"
    test -s "$f/finished.json"
    test -s "$f/$ctl/complete.json"
    input+=("$f/$ctl")
  done
  opt=(--shots 21)
  if [[ "$ctl" == 02* ]]; then opt=(--shots 07); fi
  if [[ "$prefix" == ep ]]; then
    opt=(--east)
    python3 -B "$D/jobs/02/R3/G1/pair.py" --variant GC3 --build 221 --east "${input[@]}" > "$folder/pair-east.json" 2>"$folder/east.log" || echo 'G1 east failed'
  fi
  python3 -B "$D/jobs/02/R3/G1/pair.py" --variant GC3 --build 221 "${input[@]}" > "$folder/pair-fixed.json" 2>"$folder/fixed.log" || echo 'G1 fixed failed'
  rc=0
  python3 -B "$D/jobs/MSL/R3/M5/verify.py" --variant GC3 --build 221 "${opt[@]}" --out "$folder/m5" --pair-dir "$folder" "${input[@]}" > "$folder/m5.log" 2>&1 || rc=$?
  echo "$prefix $ctl code=$rc"
  python3 -B - "$folder" <<'PY'
from common import *
d=Path(sys.argv[1])
f=d/'m5/report.json'
if f.exists():
 x=load(f)
 print(x.get('status'),str(x.get('error',''))[:180],str(x.get('reject'))[:240],str(x.get('review'))[:160],len(x.get('frames',{})))
else:print((d/'m5.log').read_text()[-400:])
put(d/'result.json',dict(at=now(),files=tree(d),pass_authorized=False))
PY
done
