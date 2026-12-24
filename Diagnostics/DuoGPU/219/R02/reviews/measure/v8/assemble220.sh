#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
python3 -Bu assemble.py "$1" --build 220 --gi --motion --versions C03=R2 I1=R2 I2=R2 V1=R2 V3=R2 G1=R2 G3=R2 F1=R2 F2=R2 M1=R2
