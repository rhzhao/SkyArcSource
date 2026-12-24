#!/bin/bash
# C05 R10 · static self-test with a hash-closure header (JC-R7-01). CPU only.
set -euo pipefail
cd "$(dirname "$0")/.."
R=./.local/rust
export PATH=$R/cargo/bin:$PATH CARGO_HOME=$R/cargo RUSTUP_HOME=$R/rustup TMPDIR=$PWD/tmp
CMD="rustc --edition 2021 --test -D warnings -O --crate-name c05_world static/src/c05_world.rs -o tmp/st"
printf '# closure {"static/src/c05_world.rs":"%s","static/evidence/k06-340.bin":"%s"} cmd="%s" toolchain="%s" at=%s\n' \
  "$(shasum -a 256 static/src/c05_world.rs | cut -c1-64)" "$(shasum -a 256 static/evidence/k06-340.bin | cut -c1-64)" "$CMD" "$(rustc --version)" "$(date +%T)"
$CMD
C05_FIXTURE=$PWD/static/evidence/k06-340.bin ./tmp/st --include-ignored --test-threads 1 --nocapture
