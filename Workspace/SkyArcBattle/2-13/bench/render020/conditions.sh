#!/bin/bash
set -eu
# Test-only entry. Distinct directory for each replay, no changes to the phone.
: "${H:?}" "${B:?}" "${PY:?}"
dst="$H/conditions/$1"
test ! -e "$dst"
export SKYARC_CONDITIONS="$dst" SKYARC_MOBILE_BUDGET=1 SKYARC_CASES=$2
[[ " $* " != *" zoom "* ]] || export SKYARC_FOV_CHECK=1
[[ " $* " != *" raster "* ]] || export SKYARC_RASTER=1
[[ " $* " != *" clear "* ]] || export SKYARC_CLEAR_ONLY=1
cargo test --locked -p sky-arc --release --lib --no-default-features --features apple-native review_conditions -- --ignored --nocapture >"$H/ops/$1.log" 2>&1 || { tail -25 "$H/ops/$1.log"; exit 1; }
"$PY" "$B/conditions.py" "$dst" -o "$dst-review"
