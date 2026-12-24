#!/bin/bash
set -uo pipefail
. tools/rust-env.sh
export CARGO_TARGET_DIR=/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/JET05/target
export TMPDIR=/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/JET05
export CARGO_NET_OFFLINE=true
rc=0
echo "== default"; cargo test --locked --offline -p sky-sim -p sky-replay -p sky-aero 2>&1 | grep -E "^test |test result|error|warning: unused|panicked|FAILED" ; r=${PIPESTATUS[0]}; echo "rc_default=$r"; [ $r -ne 0 ] && rc=1
echo "== arc49"; cargo test --locked --offline -p sky-sim -p sky-replay -p sky-aero --features sky-sim/arc49 2>&1 | grep -E "^test |test result|error|warning: unused|panicked|FAILED" ; r=${PIPESTATUS[0]}; echo "rc_arc49=$r"; [ $r -ne 0 ] && rc=1
exit $rc
