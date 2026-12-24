#!/bin/zsh
set -euo pipefail
cd -- "${0:A:h}"
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR=$PWD/tmp
mkdir -p "$TMPDIR"
export FMT="${FMT:-$(cat /Volumes/SkyArcStorage/Workspace/SkyArcEngine/.local/rust-home)/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustfmt}"
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02
shasum -a 256 -c wiring.sha256
shasum -a 256 "$D"/reviews/R2/02/input.sha256 "$D"/jobs/01/R3/C03/{src/lab218_tail.rs,tests/seal_ref.py,check.py} \
  "$D"/jobs/01/R3/I2/duo-nora.py "$D"/jobs/05/R3/{V1/v219.rs,V3/host_hooks.py} \
  "$D"/baseline/{218,A1}.sha256 \
  /Volumes/SkyArcStorage/SideChat/2026-12-20-Duo-GPU/SkyArc-Duo-A20Pro-9h.md \
  "$D"/jobs/02/R2/{N02,J02}/report.md "$D"/jobs/MSL/R2/{M4,JM}/report.md \
  "$D"/reviews/R2/{02,MSL}/decision.md \
  "$D"/jobs/01/R3/{I2,I1,C03}/patch.py "$D"/jobs/05/R3/{V1,V3}/patch.py \
  "$D"/jobs/MSL/R3/M1/{msl219,apply219}.py "$D"/jobs/02/R3/G3/{probe.py,patch.py,gc3.json,gc3_deltas.json,gc3_production.json}
python3 -B -u verify.py
shasum -a 256 "$D"/jobs/MSL/R3/M5/{gi_protocol.py,gc3_sources.py,audit.py} "$D"/jobs/02/R3/G3/wire.py
python3 -B -u interop.py
