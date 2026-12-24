#!/bin/bash
# Four independently sealed blocks. Unattended retries or alternate arm selection are not allowed here.
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
python3 -Bu timed.py 221 fBr deepen 0 1 F BAAB --repeat fB
python3 -Bu timed.py 221 fDr deepen 1 1 F ABBA --repeat fD
python3 -Bu timed.py 221 fDreverse deepen 1 1 F BAAB
python3 -Bu timed.py 221 fBreve deepen 0 1 F ABBA
python3 -Bu aggregate.py deeper1
