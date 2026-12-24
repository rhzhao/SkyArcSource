#!/bin/bash
# C05 R10 · joint test with a hash-closure header (JC-R7-01). CPU only.
# Usage: bash static/run_joint.sh > evidence/joint-test.log
set -euo pipefail
cd "$(dirname "$0")/.."
R=./.local/rust
export PATH=$R/cargo/bin:$PATH CARGO_HOME=$R/cargo RUSTUP_HOME=$R/rustup TMPDIR=$PWD/tmp
C01=../../R10/C01/budget219.rs
FX=static/evidence/k06-340.bin
CMD="rustc --edition 2021 --test -D warnings static/joint_test.rs -o tmp/joint"
printf '# closure {"static/joint_test.rs":"%s","static/src/c05_world.rs":"%s","%s":"%s","%s":"%s"} cmd="%s" toolchain="%s" at=%s\n' \
  "$(shasum -a 256 static/joint_test.rs | cut -c1-64)" "$(shasum -a 256 static/src/c05_world.rs | cut -c1-64)" \
  "$C01" "$(shasum -a 256 $C01 | cut -c1-64)" "$FX" "$(shasum -a 256 $FX | cut -c1-64)" "$CMD" "$(rustc --version)" "$(date +%T)"
$CMD
for t in publish_confirm r4_01_forfeited_commit_fails r5_01_two r6_01_rollback r6_05_rebuild r8_ r9_ r10_; do
  ./tmp/joint --nocapture --test-threads 1 "$t" 2>&1 | grep -v '^test c0[15]::'
done
