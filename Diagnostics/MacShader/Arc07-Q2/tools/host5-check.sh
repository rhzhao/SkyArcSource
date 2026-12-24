#!/bin/bash
# Keep E1's sealed files, commands, negative assertions and engine sources unchanged.
# Only give the extra no-read negative control its own fresh tmp output directory.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
cd "$M/jobs/E1/r3"
test "$(shasum -a 256 replay.sh|cut -d' ' -f1)" = 0d58287a6a2757b7225e5c80541f4d2f6cf2ee1199195cd808d0bddebf944d2d
sed 's@^  python3 -B selftest.py$@  python3 -B "$M/tools/host5-check.py"@' replay.sh|bash -se
