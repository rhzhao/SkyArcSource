#!/bin/bash
# 05/R3F4/C04 · run every negative control. CPU only, no cargo, no device.
# Writes only below this directory (tmp/ as TMPDIR, evidence/ logs).
set -euo pipefail
cd "$(dirname "$0")/.."
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02
S=$D/baseline/src218 A1=$D/baseline/A1 E=$D/jobs/F4/R2/F4/evidence
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust
export CARGO_HOME=$R/cargo RUSTUP_HOME=$R/rustup
RC=$R/cargo/bin/rustc
$RC --edition 2021 --crate-type rlib --crate-name glam nc/glam_shim.rs -o tmp/libglam.rlib
$RC --edition 2021 -O --crate-type rlib --crate-name sky_world nc/sky_world_shim.rs -o tmp/libsky_world.rlib
$RC --edition 2021 -O nc/shore_points.rs --extern sky_world=tmp/libsky_world.rlib -o tmp/shore_points
$RC --edition 2021 --test nc/nc_dispatch.rs --extern glam=tmp/libglam.rlib --extern sky_world=tmp/libsky_world.rlib -o tmp/nc5
echo "== NC1 constants";   python3 -I -B nc/nc_constants.py "$A1" "$E"/F4-on "$E"/F4-split "$E"/Glass-on "$E"/Glass-split | tail -1
echo "== NC2 cross-cell";  python3 -B nc/nc_cross_cell.py "$S" tmp/shore_points | tail -1
echo "== NC3 GH water";    python3 -I -B nc/nc_gh_water.py "$A1"/{hardware,daylight,clear_dusk,nocturnal,night}.metal "$E"/*-on/*.metal "$E"/*-split/*.metal | tail -1
echo "== NC4 bands";       rm -f tmp/nc4.json; python3 -I -B nc/nc_bands.py "$S" tmp/nc4.json | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["verdict"])'
echo "== NC5 dispatch";    tmp/nc5 | grep "test result"
