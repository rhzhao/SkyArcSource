#!/bin/sh
set -eu
cd "$(dirname "$0")"
. ./tools/rust-env.sh
cargo fmt --all -- --check
cargo clippy --locked --offline --workspace --all-targets -- -D warnings
cargo test --locked --offline --workspace --release
python3 -m unittest discover -s tests
./run.sh --source
second=$(mktemp -d "${TMPDIR:-/tmp}/skyarc-repeat.XXXXXXXX")
"$CARGO_TARGET_DIR/release/sky-replay" fixtures/inputs "$second" >/dev/null
for f in out/*.bin; do
    cmp "$f" "$second/${f##*/}"
done
python3 - "$second" <<'PY'
import shutil, sys
shutil.rmtree(sys.argv[1])
PY
echo '全部场景的两次原生输出逐字节一致。'
if [ "${1:-}" = "--browser" ]; then
    node tools/reference.mjs --chrome
    node tools/check-dashboard.mjs
fi
