#!/bin/bash
set -eu
cd "$(dirname "$0")"; . ./env.sh
# Explicit second set. No launch on a different build and no auto-retry.
python3 -Bu timed.py 220 noise2r noise 0 1 A ABBA --repeat noise2
python3 -Bu timed.py 220 noise1r noise 1 1 A ABBA --repeat noise1
python3 -Bu timed.py 220 noise4r noise 1 1 A BAAB --repeat noise4
python3 -Bu timed.py 220 noise3r noise 0 1 A BAAB --repeat noise3
