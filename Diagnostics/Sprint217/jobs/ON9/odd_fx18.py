"""ON9: FX18 timing() pooled-median vs per-order equal-weight, odd valid blocks. In-memory only."""
import sys, importlib.util
from decimal import Decimal as M
spec=importlib.util.spec_from_file_location('a',sys.argv[1]); a=importlib.util.module_from_spec(spec); spec.loader.exec_module(a)
def blk(mask,rep,gain,cam='27',old_ms='10'):
    o=M(old_ms); return dict(run='grid'+mask+'x',id=cam,mask=mask,rep=rep,order=('ABBA','BAAB')[rep%2],
        heat='1',invalid='',left=o,right=o-M(gain),gain=M(gain),old='A' if mask!='10' else 'B',data=[['']*8+[arm]+['','','1',str(o if arm==('A' if mask!='10' else 'B') else o-M(gain)),'1','1','false','1','0'] for arm in 'AB'])
bs=[]
for m in ('00','11'):
    bs+= [blk(m,r,g) for r,g in enumerate(['0.05','-0.04','0.03','-0.02'])]
# mask 01: 2 ABBA valid (rep0,rep2), 1 BAAB valid (rep1); rep3 drift-rejected
bs+= [blk('01',0,'0.60'),blk('01',1,'0.10'),blk('01',2,'0.70')]
bs+= [blk('10',0,'0.60'),blk('10',1,'0.10'),blk('10',2,'0.70')]
for r in a.timing(bs):
    if r[1]=='27' and r[0]=='x':
        print(r[2],'status=',r[10],'pooled=',r[14],'limit=',r[16],'ABBA=',r[17],'BAAB=',r[18],'equal=',(r[17]+r[18])/2)
