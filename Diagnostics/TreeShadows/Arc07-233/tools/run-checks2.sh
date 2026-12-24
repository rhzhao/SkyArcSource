#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
tools/compile-check >logs/tests-build.log 2>&1 || { tail -36 logs/tests-build.log; exit 1; }
tools/test-mac >logs/check3.log 2>&1 || { tail -21 logs/check3.log; exit 1; }
tail -4 logs/check3.log
TREE_RETURN=1 python3 tools/run_mac.py Dev-day-m2 A1-day-m2 A1-dusk-m2 Dev-dusk-m2
CONTROL=1 python3 tools/run_mac.py Dev-dusk-b2 A1-dusk-b2 A1-day-b2 Dev-day-b2
