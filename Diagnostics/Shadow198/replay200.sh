set -e
export TMPDIR=$D/tmp SKYARC_MOBILE_BUDGET=1 SKYARC_TRIAL_MODE=motion SKYARC_CANDIDATES=N SKYARC_DUO_VIEWS=06,07,20,21,27,34,35,48,49 SKYARC_VARIANTS="$D/variants"
mkdir -p "$D/replay200"
python3 -B - <<'PY'
import os
from pathlib import Path
d=Path(os.environ['D'])
for bin,prefix in [(d/'dual.test','N'), (d/'build200/iPhoneOS/SkyArc Apple.app/SkyArcApple','N'),(d.parent/'Shadow197/build197/iPhoneOS/SkyArc Apple.app/SkyArcApple','T')]:
 b=bin.read_bytes()
 for k in '0123':
  assert (d/'variants'/f'{prefix}{k}.metal').read_bytes() in b, (bin,k)
 print(bin,'all four sources matched')
PY
for rep in 1 2 3; do
 export SKYARC_TRIAL_DIR="$D/replay200/motion$rep"
 "$D/dual.test" shader_cycle --ignored --nocapture >"$D/replay200/motion$rep.log" 2>&1 || { tail -10 "$D/replay200/motion$rep.log";exit 1; }
done
python3 -B bench/render023/score.py "$D/replay200"
export SKYARC_TRIAL_MODE=time SKYARC_CANDIDATES=NT SKYARC_REFLECTION_PAIR=1 SKYARC_TRIAL_DIR="$D/replay200/ab"
"$D/dual.test" shader_cycle --ignored --nocapture >"$D/replay200/ab.log" 2>&1 || { tail -10 "$D/replay200/ab.log";exit 1; }
python3 -B bench/render023/score.py "$D/replay200" ab
