#!/bin/bash
. tools/rust-env.sh
export CARGO_TARGET_DIR=/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/JET05/target TMPDIR=/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/JET05 CARGO_NET_OFFLINE=true
cargo test --locked --offline -p sky-sim --features sky-sim/arc49 --test arc49 2>&1 | tail -15
