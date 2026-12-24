#!/bin/bash
# Four independent original, no-argument-selector replications of the locked 28 views.
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
python3 -Bu flight.py 221 fixed02 photos A:0:1 A:1:1 --default
python3 -Bu flight.py 221 fixed03 photos A:1:1 A:0:1 --default
python3 -Bu flight.py 221 fixed04 photos A:1:1 A:0:1 --default
python3 -Bu flight.py 221 fixed05 photos A:0:1 A:1:1 --default
python3 -B quality.py 221 fixedFive --base fixed01 fixed02 fixed03 fixed04 fixed05 --previous --compare vsFixed vFixed splitFFixed facadeFixed
