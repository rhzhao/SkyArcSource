import os,sys
from pathlib import Path
k=Path(os.environ['K']);sys.path.insert(0,str(k))
from prep_host import once
p=Path(sys.argv[1]).resolve()
assert p.parent==Path(os.environ['D']) and p.name.startswith('offpace')
a=p/'graphics/src/apple'
once(a/'pace.rs','fn footprint() ->','pub(super) fn footprint() ->')
once(a/'pace.rs','&& std::env::args().any(|a| a == "--duo")','&& (std::env::args().any(|a| a == "--duo") || cfg!(test) && std::env::var_os("PACE_OFF_DIR").is_some())')
f=a/'trial.rs';s=f.read_text()
assert 'pace_submission31'not in s
f.write_text(s+'\n'+(k/'PACE06/offscreen.rs').read_text())
