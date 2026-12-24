set -eu
cd "$E/macProbe"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/endurance-host" SKYARC_MOBILE_BUDGET=1
for key in NO_REFLECT NO_SEA NO_GROVE NO_CITY NO_FACADE NO_TOWN NO_LAND REFRESH; do
  export SKYARC_DUO_REVIEW="$E/first/$key"
  mkdir -p "$SKYARC_DUO_REVIEW"
  env "$key=1" cargo test -p sky-arc --locked --release --no-default-features --features apple-native --lib receiver_diff -- --ignored --nocapture > "$SKYARC_DUO_REVIEW/log" 2>&1 || { tail -18 "$SKYARC_DUO_REVIEW/log"; exit 1; }
  python3 - "$SKYARC_DUO_REVIEW" <<'PY'
import numpy as np,sys
from pathlib import Path
d=Path(sys.argv[1])
a,b,c=[np.fromfile(d/(str(i)+'-A')/'48-0000.bgra','u1').astype('i2').reshape(-1,4) for i in range(3)]
print(d.name,[(np.count_nonzero(abs(j-b).max(axis=1)),int(abs(j-b).max())) for j in (a,c)])
for prefix in ('ids','globals'):print(prefix,len(set(r for r in (d/'log').read_text().splitlines() if r.startswith(prefix))))
PY
done
