"""Require the recorded window, both periods, original callbacks and unedited shots before screening."""
from shotgate import *
from motion221 import pairs
def screen(arm):
 require(arm in ('F','F2'),'unregistered candidate')
 q=BatchProof(221)
 if arm=='F':
  q.compare('splitF',REFERENCES,['splitF'],'FS')
  q.compare('splitFFixed',['fixed01'],['splitFFixed'],'FS',fixed=True)
  ref,start,root='nora01b',251,'facade'
 else:
  require((SCOPE/'reject-221-F.json').is_file(),'F2 substitute only after F visual failure')
  q.pin(SCOPE/'reject-221-F.json')
  ref,start,root='nora02',489,'wall'
 for label in (root,root+'Motion'): q.compare(label,REFERENCES,[label],arm)
 q.compare(root+'Fixed',['fixed01'],[root+'Fixed'],arm,fixed=True)
 data=pairs(q,ref,root+'Motion')
 require(len(data)==60 and {(r['period'],r['index']) for r in data}=={(p,i)for p in (0,1)for i in range(start,start+30)},'motion coverage')
 require(all(r['changed']==0 and r['a']==r['b'] and r['arm']==arm for r in data),'motion mismatch')
 report=q.image/('vsMotion'+arm+'.csv')
 require([{k:str(v)for k,v in r.items()}for r in data]==rows(report),'motion record')
 for path in (report,D/'reviews/measure/221-baseline.md',D/'reviews/night221c/index.json',q.image/'first.csv'):q.pin(path)
 for p in (0,1):
  put(SCOPE/f'photo-gate-221-{arm}-{p}-1-screen.json',dict(approved=True,build=221,arm=arm,period=p,q=1,mode='screen',lock=q.receipt['attest'],evidence=q.audit,created=now(),content=sorted(q.scene),callbacks=q.callback_audit,limitation='allows only first timing test, no visual certification or promotion'))
 print('screen',arm,'sha files',len(q.audit),'scene keys',len(q.scene),'motions',len(data))
if __name__=='__main__':screen(sys.argv[1])
