#!/bin/bash
set -eu
. ./env.sh
tag="$1"
bash assemble221.sh "$tag"
for kind in check cpu ios mac; do bash build.sh "$kind" "$tag"; done
bash cpu_only.sh "$tag"
python3 -B release.py audit "$tag"
