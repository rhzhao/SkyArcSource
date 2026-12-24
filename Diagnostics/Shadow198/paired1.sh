set -e
export TMPDIR="$D/tmp" SKYARC_MOBILE_BUDGET=1 SKYARC_TRIAL_MODE=time SKYARC_CANDIDATES=NT SKYARC_DUO_VIEWS=06,07,20,21,27,34,35,48,49 SKYARC_VARIANTS="$D/variants"
python3 - <<'PY'
import os
from pathlib import Path
p=Path(os.environ['P']);t=Path(os.environ['D'])/'variants'
from hashlib import sha256
b=(p/'build197/iPhoneOS/SkyArc Apple.app/SkyArcApple').read_bytes()
for k in '0123':
 data=(t/('N'+k+'.metal')).read_bytes()
 if k in ('0','1'):old=(p/'variants/B.metal').read_bytes()
 elif k=='2':old=(p/'variants/A.metal').read_bytes()
 else:
    import re
    # Recover the unmodified N source using the same WGSL substitutions.
    old=(p/'variants/A.metal').read_bytes()
    k1=data.split(b'bool at_night(\n')[1].split(b'\n}')[0]
    print(k1)
    for key in [b'bool at_night(\n',b'bool period_has(\n']:
        old=old.replace(key+old.split(key)[1].split(b'\n}')[0],key+data.split(key)[1].split(b'\n}')[0])
 assert old in b, k
 (t/('T'+k+'.metal')).write_bytes(old)
 print(k,sha256(old).hexdigest())
PY
SKYARC_REFLECTION_PAIR=1 SKYARC_TRIAL_DIR="$D/paired1" "$D/pair.test" shader_cycle --ignored --nocapture >"$D/paired1.log" 2>&1 || { tail -10 "$D/paired1.log"; exit 1; }
