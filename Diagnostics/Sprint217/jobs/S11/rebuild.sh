#!/bin/sh
# Rebuild orig/ and tree/ copies (read-only from D/proof), then self-test.
set -e; cd "$(dirname "$0")"; P=/Volumes/SkyArcStorage/Diagnostics/Sprint217/proof/M03stable/src
rm -rf tree orig; for d in tree orig; do mkdir -p $d/graphics/src/apple; cp -R $P/graphics/shaders $d/graphics/; cp $P/graphics/src/apple/*.wgsl $d/graphics/src/apple/; done
TMPDIR="$PWD/tmp" python3 -B selftest.py
