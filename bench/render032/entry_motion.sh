#!/bin/bash
# Complete the day/dusk original envelope before evaluating the candidate.
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
python3 -Bu flight.py 221 enterA2 nora-photos A:1:1 A:0:1 --motion 0-29
python3 -Bu flight.py 221 enterA3 nora-photos A:1:1 A:0:1 --motion 0-29
python3 -Bu flight.py 221 enterA4 nora-photos A:0:1 A:1:1 --motion 0-29
python3 -Bu flight.py 221 enterA5 nora-photos A:1:1 A:0:1 --motion 0-29
python3 -Bu flight.py 221 enterF1 nora-photos F:0:1 F:1:1 --motion 0-29
python3 -Bu flight.py 221 enterBack nora-photos A:1:1 A:0:1 --motion 0-29 --default
