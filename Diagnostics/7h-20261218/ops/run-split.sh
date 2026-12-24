#!/bin/bash
set -eu
[[ -s "$H/msl/cost4/out/summary.csv" ]]
bash "$B/recheck.sh" split split1 motion ARLSHOZ 17,20,21
