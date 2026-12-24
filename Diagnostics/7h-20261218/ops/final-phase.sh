#!/bin/bash
set -eu
# One run. On failure leave install to the separate recovery interlock.
bash "$H/ops/phase.sh" 1797607380 1797607980 final farFly3
