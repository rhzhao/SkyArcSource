set -eu
cd "$E/macProbe"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/endurance-host" SKYARC_MOBILE_BUDGET=1
for key in COLD_TARGETS=1 BEFORE_NO_CITY=1 BEFORE=B BEFORE=T BEFORE=M; do
  export SKYARC_DUO_REVIEW="$E/first/$key"
  mkdir -p "$SKYARC_DUO_REVIEW"
  env "$key" cargo test -p sky-arc --locked --release --no-default-features --features apple-native --lib receiver_diff -- --ignored --nocapture > "$SKYARC_DUO_REVIEW/log" 2>&1 || { tail -18 "$SKYARC_DUO_REVIEW/log"; exit 1; }
  python3 - "$SKYARC_DUO_REVIEW" <<'PY'
import numpy as np,sys
from pathlib import Path
d=Path(sys.argv[1])
frames=[np.fromfile(d/(str(i)+'-A')/'48-0000.bgra','u1').astype('i2').reshape(-1,4) for i in range(4)]
print(d.name,[(np.count_nonzero(abs(j-frames[-1]).max(axis=1)),int(abs(j-frames[-1]).max())) for j in frames[:-1]])
PY
done
