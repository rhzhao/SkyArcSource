#!/bin/bash
set -e
cd "$(dirname "$0")"
bash build.sh swift >swift.log 2>&1
ulimit -c 0
"./SkyArc Studio 05.app/Contents/MacOS/Studio" --test --buildings >test.log 2>&1
