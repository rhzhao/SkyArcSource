#!/bin/bash
# Deliberate substitutions, never eligible for promotion.
set -u
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
p=()
for key in "$@"; do
  p+=("BBXvsX${key}:stages:${Q:-2}:${IDS:-27,20,21,28}:${TAG:-probe}")
done
if [[ "${REV:-yes}" == yes ]];then
  for ((i=$#;i>=1;--i));do
    p+=("${!i}XvsXBB:stages:${Q:-2}:${IDS:-27,20,21,28}:${TAG:-probe}")
  done
fi
python3 -B run.py "${p[@]}"
