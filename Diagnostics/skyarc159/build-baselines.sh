#!/bin/bash
set -e
p=/tmp/skyarc159
for root in restore ref160; do
 python3 - "$p/$root" <<'PY'
from pathlib import Path
import sys
s=Path('apps/sky-replay/examples/flow_audit.rs').read_text()
s=s.replace('Aerodynamics, ','').replace('for i in 0..2 {','{').replace('f.set_aerodynamics(variant);','')
s=s[:s.index('let variant =')]+'let variant = 0;\n                    '+s[s.index('f.set_profile(Profile::Sim);'):]
(Path(sys.argv[1])/'apps/sky-replay/examples/flow_audit.rs').write_text(s)
PY
 (cd "$p/$root"; CARGO_TARGET_DIR="$p/results-$root" cargo build --locked --offline --release -p sky-replay --example flow_audit > "$p/bmark-$root.log" 2>&1)
 cp "$p/results-$root/release/examples/flow_audit" "$p/$root-bench"
 echo "$root compiled"
done
