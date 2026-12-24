"""A predeclared screen can permit more evidence collection, never a release."""
from shotgate import *
from motion221 import pairs
from aggregate import verify,summarize
from stage_join import LABELS
CANDIDATE='F'
COMPARISONS=[('nora01b','facadeMotion','vsMotionF',251),('nora02','fEastMotion','vsfEastMotion',489),('nora04','fPortMotion','vsfPortMotion',186),('aLakeMotion','fLakeMotion','vsfLakeMotion',429)]
def read_screen(q):
 scope=D/'rolls/screen1'
 hashes=load(scope/'verify.json')
 q.pin(scope/'verify.json')
 for f,h in hashes['results'].items():require(q.pin(scope/f)==h,'changed screen file')
 blocks=[]
 for label in ('ns1','ns2','ns3','ns4','fD','fB'):
  folder=q.frame.parent/'timed'/label
  b=verify(folder)
  require(b['digest']==dict(hashes['blocks'])[label],'screen replay drift')
  require(b['plan']['lock']==q.receipt['attest'] and not b['issues'],'screen block ineligible')
  for f in ['block.json','verified.json','plan.json']:q.pin(folder/f)
  blocks.append(b)
 _,grid,outcomes,_=summarize(blocks)
 details={}
 for p,blk,order in ((0,'fB','BAAB'),(1,'fD','ABBA')):
  r,=[r for r in grid if r['block']==blk and r['primary']]
  require(r['build']==221 and r['stage']=='screen' and r['q']==1 and r['window']=='dome' and r['candidate']==CANDIDATE and r['net']>0 and r['over_T'] and not r['missing_bins'],'no primary benefit')
  require(r['order']==order and p==r['p'] and len(r['controls'].split('|'))==2,'period, order or controls')
  e={x['field']:x for x in outcomes if x['block']==blk}
  require(e['all_fps']['beyond_aa'] and e['oldtown_fps']['gain']>0,'nonpositive full flight')
  details[p]=dict(target=r,display=e,adverse=[k for k,v in e.items() if v['N'] not in (None,'') and v['gain'] not in (None,'') and v['gain'] < -v['N']])
  approved=load(SCOPE/f'photo-gate-221-F-{p}-1-screen.json')
  require(approved['lock']==q.receipt['attest']and approved['approved'] and approved['evidence'],'wrong approval')
  for path,h in approved['evidence'].items():require(q.pin(D/path)==h,'broken input')
 return details
def observations(q):
 j=q.image/'stage1'
 doc=load(j/'audit.json')
 q.pin(j/'audit.json')
 require(set(doc['inputs'])==set(LABELS) and doc['source']==sha(K/'stage_join.py'),'stage join changed')
 for f,h in doc['out'].items():require(q.pin(j/f)==h,'stage result mismatch')
 for group,h in doc['inputs'].items():
  p=q.image/(group+('-diagnostic'if group=='fStageNoise'else'-diag2'))/'audit.json'
  require(q.pin(p)==h,'group changed')
  for f,v in load(p)['evidence'].items():require(q.pin(D/f)==v,'stage evidence changed')
 return [x for x in rows(j/'contrasts.csv')if x['window']=='dome' and x['stratum']=='all']
def motion(q):
 summary=[]
 for ref,test,report,idx in COMPARISONS:
  q.compare(test,REFERENCES,[test],CANDIDATE)
  data=pairs(q,ref,test)
  require(len(data)==60 and {(r['period'],r['index']) for r in data}=={(p,i)for p in (0,1)for i in range(idx,idx+30)},'motion coverage')
  recorded=q.image/(report+'.csv')
  require([{k:str(v)for k,v in r.items()}for r in data]==rows(recorded),'motion record')
  q.pin(recorded)
  for p in [0,1]:
   records=[v for v in data if v['period']==p]
   require(all(v['arm']==CANDIDATE for v in records),'wrong motion subject')
   summary.append(dict(label=test,period=p,poses=len(records),changed=sum(v['changed'] for v in records),files_differ=sum(v['a']!=v['b'] for v in records),max_channel=max(v['peak']for v in records),upload_diff=sum(not v['upload_match']for v in records),stream_diff=sum(not v['stream_match']for v in records)))
 return summary
def intake(seal=False):
 q=BatchProof(221)
 require(not (SCOPE/'reject-221-F.json').exists(),'disabled F')
 details=read_screen(q)
 print('Screen nets',[(p,r['target']['net'],r['adverse'])for p,r in details.items()])
 q.compare('splitF',REFERENCES,['splitF'],'FS')
 q.compare('splitFFixed',['fixed01'],['splitFFixed'],'FS',fixed=True)
 q.compare('facade',REFERENCES,['facade'],'F')
 q.compare('facadeFixed',['fixed01'],['facadeFixed'],'F',fixed=True)
 for f in ('noraBase.csv','first.csv'):q.pin(q.image/f)
 for f in ['Q2-disclose.md','measure/screen-init.md','measure/stage-attribution.md','measure/221-baseline.md','measure/deeper-design.md']:
  q.pin(D/'reviews'/f)
 diagnostic=observations(q)
 summary=motion(q)
 for r in summary:print(r)
 require(all(v['changed']==0 and v['files_differ']==0 for v in summary),'additional motion not identical')
 require(len(q.scene)==1,'content')
 if not seal:return
 for p in (0,1):
  put(SCOPE/f'photo-gate-221-F-{p}-1-deepen.json',dict(build=221,arm='F',period=p,q=1,mode='deepen',approved=True,lock=q.receipt['attest'],created=now(),
   evidence=q.audit,content=sorted(q.scene),callbacks=q.callback_audit,extended=summary,pilot=details[p],stages=diagnostic,tool=sha(Path(__file__)),
   limitation='Only permits a same-build repeat and counterbalanced second measurement. Tail and drift must be adjudicated separately. No release or 07.'))
if __name__=='__main__':intake(sys.argv[1:]==['--seal'])
