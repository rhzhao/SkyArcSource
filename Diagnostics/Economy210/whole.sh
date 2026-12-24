set -eu
cd "$D/bench210"
export CARGO_TARGET_DIR="$D/target" SKYARC_MOBILE_BUDGET=1
python3 "$D/inject.py"
python3 - <<'PY'
from pathlib import Path
p=Path('graphics/src/apple/review.rs')
s=p.read_text().replace('let moving=mode=="move";','let moving=true;')
s=s.replace('for (rep,seq) in order.iter().enumerate(){','let pair=["ERB","RBE","BER"][(id-1)%3]; let inv=pair.chars().rev().collect::<String>(); for (rep,seq) in [pair,inv.as_str()].iter().enumerate(){')
s=s.replace('let n=if moving{48}', 'let n=if moving{(l.seconds*30.) as i32}')
s=s.replace('l.photo-0.8+(k.max(0) as f32)/30.', '(k.max(0) as f32)/30.')
p.write_text(s)
PY
bash "$D/compile" whole
MODE=whole ECO="$D/whole" "$D/whole.test" eco210_profile --ignored --nocapture >"$D/whole.log" 2>&1 || { tail -15 "$D/whole.log"; exit 2; }
tail -5 "$D/whole.log"
