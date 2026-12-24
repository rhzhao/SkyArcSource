#!/bin/bash
set -eu
cd "$K"
export SKYARC_STOCK=1
for Q in 2 1; do
  export Q TAG=daydusk IDS=27,13,20,06,21,07,28,14
  for key in AA BBXvsXBB Checked; do python3 -B run.py "$key:stages:$Q:$IDS:$TAG"; done
  bash probes.sh MixPH1building MixPH2glass MixPH3all_shadow MixPH3city_rt
done
