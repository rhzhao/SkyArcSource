#!/bin/bash
set -eu
cd "$E/coldProbe"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/cold188" SKYARC_MOBILE_BUDGET=1 BEFORE_STEP=plain
for key in "$E"/coldProbeData/material/*.metal; do
  if [[ -n "${ONLY:-}" && "${key##*/}" != "$ONLY.metal" ]]; then continue; fi
  export PROBE_SOURCE="$key" SKYARC_DUO_REVIEW="${key%.metal}"
  mkdir -p "$SKYARC_DUO_REVIEW"
  cargo test -p sky-arc --locked --release --no-default-features --features apple-native --lib receiver_diff -- --ignored --nocapture > "$SKYARC_DUO_REVIEW/log" 2>&1 || { tail -14 "$SKYARC_DUO_REVIEW/log"; exit 1; }
  python3 - "$SKYARC_DUO_REVIEW" <<'PY'
import numpy as np,sys
from pathlib import Path
d=Path(sys.argv[1])
frames=[np.fromfile(d/(str(i)+'-A')/'48-0000.bgra','u1').astype('i2').reshape(-1,4) for i in range(4)]
print(d.name,[(int(np.count_nonzero(abs(j-frames[-1]).max(axis=1))),int(abs(j-frames[-1]).max())) for j in frames[:-1]])
PY
done
