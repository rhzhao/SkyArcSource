#!/bin/zsh
set -euo pipefail
cd -- "${0:A:h}"
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR=$PWD/tmp
mkdir -p "$TMPDIR"
export FMT="${FMT:-$(cat /Volumes/SkyArcStorage/Workspace/SkyArcEngine/.local/rust-home)/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustfmt}"
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02
shasum -a 256 "$D"/baseline/{218,A1}.sha256 \
  /Volumes/SkyArcStorage/SideChat/2026-12-20-Duo-GPU/SkyArc-Duo-A20Pro-9h.md \
  "$D"/jobs/02/R1/{N02,J02}/report.md "$D"/jobs/MSL/R1/{M4,JM}/report.md \
  "$D"/reviews/R1/{02,MSL}/decision.md \
  "$D"/jobs/01/R2/{I2,I1,C03}/patch.py "$D"/jobs/05/R2/{V1,V3}/patch.py \
  "$D"/jobs/MSL/R2/M1/{msl219,apply219}.py "$D"/jobs/02/R2/G3/{inplace.py,gi.json,gi_deltas.json}
python3 -B -u verify.py
shasum -a 256 "$D"/jobs/MSL/R2/M5/gi_protocol.py "$D"/jobs/02/R2/G3/wire.py
python3 -B -u interop.py
