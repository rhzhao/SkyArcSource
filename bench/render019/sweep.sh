#!/bin/bash
set -eu
tag=$1
bash "$Z/run.sh" "$@"
if [[ "$2" == time ]]; then
  python3 "$R/analyze.py" "$X/$tag/raw.csv" "$X/$tag"
elif [[ "$2" != stages ]]; then
  python3 "$Z/diff.py" "$X/$tag"
fi
