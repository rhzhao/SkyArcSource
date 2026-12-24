#!/bin/sh
set -eu
cd "$(dirname "$0")"
./run.sh
open "$PWD/reports/index.html"
