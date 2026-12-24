#!/bin/bash
set -euo pipefail
cd "$K"
export SERIAL_DUO218=1
caffeinate -di python3 -Bu DUO218/trial218.py "$@"
