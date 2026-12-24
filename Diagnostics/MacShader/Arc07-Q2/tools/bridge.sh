#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
bash tools/verify-private.sh
zsh jobs/C/r3/run.sh
