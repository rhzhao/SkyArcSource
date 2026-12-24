"""Fresh processes and exchanged source sides to separate source changes from slot bias."""
from pathlib import Path
from run import ROOT,D
import subprocess,sys,time
assert D==ROOT/'stock'
water='24,23,10,09'
city='27,20,21,28'
def run(pair,q,ids,tag):
    spec=f'{pair}:time:{q}:{ids}:{tag}'
    folder=D/f'run/{pair}-time-{q}-{tag}'
    if (folder/'ok').is_file(): return
    assert not folder.exists()
    if (D/'halt').exists():sys.exit('halt')
    print(time.strftime('%T'),spec,flush=True)
    subprocess.run([sys.executable,'-B','run.py',spec],check=True)
for todo in sys.argv[1:]:
    if todo=='mirror':
        for pair in ('BBXvsXAA','BBXvsXBB','AA','Checked'):
            run(pair,2,city+','+water,'x3')
        for pair in ('BBXvsXAA','AA','Checked','BBXvsXBB'):
            run(pair,1,city+','+water,'x3')
    elif todo=='reverse':
        for pair in ('M03stableXvsXAA','SEAXvsXAA','BBXvsXM03stable','M03stableXvsXBB','BBXvsXSEA','SEAXvsXBB'):
            run(pair,2,water,'delta')
    elif todo=='repeat':
        for j in (4,5):
            for pair in ('AA','BBXvsXAA','Checked','BBXvsXBB'):
                run(pair,2,water,'x'+str(j))
    else: raise ValueError(todo)
