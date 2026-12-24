#!/bin/bash
set -eu
: "${X:?}" "${CARGO_TARGET_DIR:?}" "${Z:?}"
# Preserve a refined Mac checkout on repeat surveys. The frozen source
# has no detail_views test until lab.py has run once.
if ! grep -q 'fn detail_views()' "$X/src189/graphics/src/apple/review.rs"; then
  python3 "$Z/lab.py"
fi
cmp "$Z/detail.rs" "$X/src189/graphics/src/apple/detail.rs"
python3 - "$Z/survey.rs" "$X/src189/graphics/src/apple/review.rs" <<'CHECK'
import sys, pathlib
probe,source=map(pathlib.Path,sys.argv[1:])
if not source.read_bytes().endswith(probe.read_bytes()):
    raise SystemExit("Stale probe. Regenerate the isolated Mac source before surveying.")
CHECK
cd "$X/src189"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/m019" SKYARC_MOBILE_BUDGET=1
cargo test -p sky-arc --locked --release --no-default-features --features apple-native --lib detail_views -- --ignored --nocapture --test-threads=1 > "$X/survey.log" 2>&1 || { tail -60 "$X/survey.log"; exit 1; }
tail -5 "$X/survey.log"
