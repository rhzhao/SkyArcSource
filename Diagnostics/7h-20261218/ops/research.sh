#!/bin/bash
set -eu
cd "$SSD/Workspace/SkyArcEngine"
bash "$H/ops/phase.sh" 1797594180 1797597180 sh1 afterFly3 > "$H/ops/sh1.log" 2>&1 
bash "$H/ops/phase.sh" 1797597180 1797600180 sh2 slopeFly3 > "$H/ops/sh2.log" 2>&1
bash "$H/ops/phase.sh" 1797600180 1797603180 sh3 riseFly3 > "$H/ops/sh3.log" 2>&1
