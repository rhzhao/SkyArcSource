#!/bin/bash
set -eu
. ./env.sh
python3 -Bu assemble.py "$1" --build 221 --edge --gc3 --motion --map --versions C03=R3 I1=R3 I2=R3 V1=R3 V3=R3 G1=R3 G3=R3 F1=R2 F2=R2 M1=R3
