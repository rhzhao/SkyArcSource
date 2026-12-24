#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x ./SkyArc.app/Contents/MacOS/sky-arc ]; then ./build-mac.sh; fi
open "$PWD/SkyArc.app"
