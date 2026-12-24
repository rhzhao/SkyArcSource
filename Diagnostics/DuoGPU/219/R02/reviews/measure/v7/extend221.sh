#!/bin/bash
# Extra, single-period evidence against 221's frozen baseline, outside all FPS groups.
set -eu
cd "$(dirname "$0")"
. ./env.sh
case "$1" in
 east) base=nora02; id=fEastMotion; run=489-518;;
 port) base=nora04; id=fPortMotion; run=186-215;;
 lake) base=aLakeMotion; id=fLakeMotion; run=429-458
  python3 -Bu flight.py 221 "$base" nora-photos A:0:1 A:1:1 --motion "$run";;
 *) exit 2;;
esac
python3 -Bu flight.py 221 "$id" nora-photos F:1:1 F:0:1 --motion "$run"
python3 -B motion221.py "$base" "$id" "vs$id"
python3 -B quality.py 221 "$id" --base nora01b nora02 nora03 nora04 --compare "$id"
