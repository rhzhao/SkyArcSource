from pathlib import Path
from quiescent import preclear,guarded
import tempfile,sys,json,os
D=Path(__file__).resolve().parents[1]
tag=sys.argv[1]; check='a_resize_drops_touches_and_old_buttons_at_once'
for n in range(1,14):
 key=tag+'-resize-'+str(n)
 log=D/'logs'/(key+'.log')
 if log.exists():continue
 home=tempfile.mkdtemp(prefix='ui-fit-',dir=os.environ['TMPDIR'])
 rec={'test':check,'start':preclear(5),'scratch':home}
 def save():(D/'logs'/(key+'.json')).write_text(json.dumps(rec,indent=2))
 try:
  with log.open('xb') as f:
   p=guarded([str(D/'packages'/tag),check,'--ignored','--nocapture','--test-threads=1'],D/tag,dict(os.environ,HOME=home),f,rec,save)
 except InterruptedError: continue
 rec['exit']=p.returncode;save()
 print(log.read_text()[-1100:]);assert p.returncode==0 and '1 passed;' in log.read_text();break
else:raise RuntimeError('compiler overlap')
