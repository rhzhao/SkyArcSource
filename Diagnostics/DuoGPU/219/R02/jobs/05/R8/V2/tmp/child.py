from pathlib import Path
from tempfile import mkdtemp
import record_test as t, collector_profile as c
import json
payload=dict(schema=2,valid=True,lock='ok',registered=2,expected=['V1','V3'],missing=[],unexpected=[],duplicate=[],late=[],parts=[dict(name=n,ok=True,artifacts=[]) for n in ['V1','V3']],requested='VO',actual='VO',seal=t.SEAL)
good=b'Duo start mode=nora-stages run=cpu6 legs=1\nDuo done rows=690 interrupted=false\nV219 closed valid=true\nDuo219 closed '+json.dumps(payload).encode()+b'\n'
folder=Path(mkdtemp(dir=t.pins.J/'tmp'))/'C7-G5-registry'
folder.mkdir()
for owner in c.OWNERS:
    _,f,text=c.historical_wiring(owner,c03=6)
    t.exercise(folder,good,6,owner,f,text,t.scope(text))
