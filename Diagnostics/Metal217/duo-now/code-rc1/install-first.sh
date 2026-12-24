#!/bin/bash
set -euo pipefail
cd "$K"; export SERIAL_DUO218=1
k=$1; DEST="$D/duo-now"
test -s "$DEST/$k.valid"
test ! -e "$DEST/installed.json"
python3 -Bu DUO218/device.py update "$k"
python3 -Bu DUO218/trial218.py start01:nora-photos:1:A:1 start02:nora:1:A:1
