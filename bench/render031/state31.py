"""Small local checkpoint, independent of slot selection. Does not trigger new runs."""
from pathlib import Path
from collections import Counter
import json,os,sys,time
D=Path(os.environ['D'])
j=[json.loads(s)for s in (D/'timeline.jsonl').read_text().splitlines()if s]
def cmd(c):return ' '.join(c['argv']).replace(str(D),'D').replace('python3 -B ','').replace('env EXCLUSIVE217=1 ','')[:104]
def report():
 print('Jobs',Counter(x['event']for x in j),'recent')
 for x in [x for x in j[-10:]if x['event']!='start' or x==j[-1]]:print(x['local'][11:19],x['event'],cmd(x),('%.1fs'%(time.time()-x['at'])if x['event']=='start'else''))
 for x in [x for x in j if x['event']not in(0,'start')][-7:]:print(x['local'][11:19],x['event'],cmd(x))
 print('nora survey cal blocks',*[len(list((D/n).glob('*/ok')))for n in ('nora','survey','cal')],len(list((D/'blocks').glob('*.json'))))
 print('tickets',','.join(f.name for f in (D/'tickets').iterdir()),'fallback-only',','.join(f.name for f in D.glob('NO_*')))
if __name__=='__main__':report()
