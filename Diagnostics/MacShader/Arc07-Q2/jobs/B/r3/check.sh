#!/bin/bash
# Self-check, main thread's slot only:
#   python3 -Bu tools/slot.py br3check bash jobs/B/r3/check.sh
# CPU only: no compiler, GPU, cargo or host process. Writes only jobs/B/r3/tmp.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
H="$M/jobs/B/r3"
cd "$H"; mkdir -p tmp; export TMPDIR="$H/tmp" PYTHONDONTWRITEBYTECODE=1
shasum -a 256 -c SHA256SUMS
python3 -B test_guard.py
# Dry run only. A failure means the target moved on since this patch was written.
patch --dry-run -p1 -d "$M" < extra.patch
patch --dry-run -p1 -d "$M" < inspect3.patch
t=$(mktemp -d "$TMPDIR/host.XXXXXX"); mkdir -p "$t/graphics/src/apple"
cp "$M/jobs/B/host/src/mac_clean.rs" "$M/work/host3/graphics/src/apple/pipeline.rs" "$t/graphics/src/apple/"
patch --dry-run -p1 -d "$t" < host.patch
echo "B/r3 self-check passed"
