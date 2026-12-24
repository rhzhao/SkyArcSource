#!/bin/bash
set -eu
cd "$K"
for spec in "$@";do
 python3 -B serial.py env EXCLUSIVE217=1 python3 -B DUO218/exit31.py "${spec:0:1}" "${spec:1:1}" "${spec:2:1}" "${spec:3:1}" "${spec:4:4}"
done
