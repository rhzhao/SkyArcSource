#!/bin/bash
# Explicit fixed-shot stages, four trajectories per time of day and per comparison. Excluded from user FPS.
set -eu
cd "$(dirname "$0")"
. ./env.sh
case "$1" in
 splitStage) cases=(FS:0:1 A:0:1 A:0:1 FS:0:1 A:1:1 FS:1:1 FS:1:1 A:1:1);;
 fSpecific) cases=(FS:1:1 F:1:1 F:1:1 FS:1:1 F:0:1 FS:0:1 FS:0:1 F:0:1);;
 fStageMirror) cases=(A:0:1 F:0:1 F:0:1 A:0:1 F:1:1 A:1:1 A:1:1 F:1:1);;
 *) exit 2;;
esac
python3 -Bu flight.py 221 "$1" nora-stages "${cases[@]}"
python3 -B stage219paired2.py "$1"
