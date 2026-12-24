"""A single day / balanced admission, tied to photos and both A/A orders. Offline only."""
from common import *
from shotgate import BatchProof,REFERENCES
from timed import folder,valid_count
from motion221 import pairs
from block_review import verify,assess,candidate,check_source,by_design,NOISE,DEEP
from quality import check
from collections import Counter

MEAS=D/'reviews/measure'
PRIOR=D/'rolls/deepenRetry0/assessment.json'
BASES=['fixed01','fixed02','fixed03','fixed04','fixed05']
COMP=['vsFixed','vFixed','splitFFixed','facadeFixed']

def as_json(x):return json.loads(json.dumps(x,allow_nan=False))
def source_proof(q):
 doc=SCOPE/'photo-gate-221-F-0-1-deepen.json'
 a=load(doc)
 require([a[k] for k in ('approved','build','arm','period','q','mode','content','lock')]==[True,221,'F',0,1,'deepen',['9000037dfb342b05'],q.receipt['attest']],'not the day F gate')
 for note in (doc,SCOPE/'motion-roof-221.json',q.image/'entryFloor1/audit.json'):
  q.pin(note)
  z=load(note)
  require(z['evidence'],'missing past evidence')
  for path,h in z['evidence'].items():require(q.pin(D/path)==h,'invalid earlier receipt '+path)
 for path,h in z['outputs'].items():require(q.pin(note.parent/path)==h,'changed entry result')
 require(sha(K/'entry_envelope.py')==z['source_sha'],'entry analyzer changed')
 require(z['refs']==['enterA'+str(i)for i in range(1,6)]and z['tests']==[['enterF1','F'],['enterBack','A']],'wrong entry order')
 for tag,arm in [(t,'A')for t in z['refs']]+z['tests']:
  g=q.group(tag,arm)
  require(len(g)==2 and {r['period']for r in g}=={0,1}and all(r['motion']=='0-29' and r['quality']==1 and bool(r.get('blind'))==(tag=='enterBack')for r in g),'extra argument or capture slot')
 data=rows(note.parent/'frames.csv')
 require(len(data)==420 and all(x['beyond_px']=='0'and x['first_same_image']for x in data),'approach changed')
 require(all(x['matching_file_and_state']=='True' and x['A_files']=='1' for x in data if x['period']=='0'),'day approach cannot be matched')
 stats=rows(note.parent/'summary.csv')
 require(len(stats)==14 and all(r['still_excess']=='0' for r in stats),'unexplained fixed image')
 require(len(a['extended'])==8 and all(x['changed']==0==x['files_differ']for x in a['extended']),'other windows')
 roof=pairs(q,'aRoofMotion','fRoofMotion2')
 require([{k:str(v)for k,v in x.items()}for x in roof]==rows(q.image/'vsfRoofMotion2.csv'),'roof evidence drift')
 require(len(roof)==60 and all(r['a']==r['b']and r['upload_match'] and r['stream_match']for r in roof),'roof mismatch')
 for k in BASES:q.group(k,'A')
 for k,v in zip(COMP,['VS','V','FS','F']):q.group(k,v)
 q.pin(q.image/'fixedFive.csv')
 baseline=check([q.frame/k for k in BASES],[q.frame/k for k in COMP],True,5)
 require([{k:str(v)for k,v in x.items()}for x in baseline]==rows(q.image/'fixedFive.csv'),'fixed shots changed')
 require(Counter(x['arm']for x in baseline)==dict(A=140,V=28,VS=28,FS=28,F=28,**{'218':56}),'missing shot')
 require(all(x['base_sha']==x['sha256'] for x in baseline if x['arm']!='V'),'unexplained fixed shot')
 blind=D/'reviews/blind-03.csv'
 q.pin(blind);q.pin(D/'reviews/Q3-disclose.md')
 files=rows(blind)
 require(len(files)==480 and len({(x['label'],x['file'])for x in files})==480,'blind count')
 for x in files:
  require(sha(Path(x['original']))==x['sha256']==sha(D/'images/blind/03'/x['label']/x['file']),'wrong code exposure')
 for who in ('Q1','Q2','Q3'):
  h=q.pin(D/'jobs/Q/R3'/who/'report.md')
  require(h in (D/'reviews/Q3-disclose.md').read_text(),'blind review altered')
 return dict(fixed=len(baseline),roof=len(roof),prior_frames=sum(z['poses']for z in a['extended']),entry=stats)
def previous(q):
 for p in (0,1):
  path=D/f'rolls/deepenReview{p}/assessment.json'
  q.pin(path);doc=load(path)
  recomputed,_=assess(221,p,'deepen',NOISE[p],DEEP[p])
  require(doc==as_json(recomputed),'review mismatch')
  if p==1:require(doc['decision']=='keep_A' and 'adverse all_worst' in doc['trials'][0]['reasons'],'dusk disposition')
  else:orig=doc
 q.pin(PRIOR);a=load(PRIOR)
 require(a['advance_to_balanced']and a['valid_budget']==38 and a['policy']==q.pin(MEAS/'retry-policy-221.md') and a['code']==sha(K/'retry_day.py'),'invalid replacement')
 require(a['prior']==sha(D/'rolls/deepenReview0/assessment.json')and 'thermal change'in a['excluded']['reasons'] and a['excluded']==orig['trials'][0],'original group')
 group=[]
 for tag in ['ns2','ns3','fBr2','fBreve']:
  path=folder(221)/tag
  z=verify(path)
  require(z['digest']==a['hashes'][tag]and not z['issues']and z['plan']['lock']==q.receipt['attest'],'changed block')
  for fn in ['plan.json','block.json','verified.json']:q.pin(path/fn)
  for run in z['records']:check_source(run,z['plan']['stage'])
  group.append(z)
 require(group[2]['plan']['repeat']=='fBr'and group[2]['plan']['order']=='BAAB'and group[3]['plan']['order']=='ABBA','wrong replacement')
 result=[candidate(x,group[:2])for x in group[2:]]
 require(result==a['trials'] and all(x['eligible']for x in result),'retry not eligible')
 return result
def fresh(q,labels):
 controls=[];seen=set()
 for i,name in enumerate(labels):
  path=folder(221)/slug(name);z=verify(path);p=z['plan']
  require((p['build'],p['lock'],p['stage'],p['period'],p['quality'],p['arm'],p['order'])==(221,q.receipt['attest'],'balanced',0,1,'A',('BAAB','ABBA')[i]),'not the locked order')
  require(p['cases']==['A']*4 and not z['issues']and all(x is not None for x in z['results']['dome']['ms']),'invalid controls')
  for r in z['records']:
   require(r['run']not in seen,'duplicate AA')
   seen.add(r['run']);check_source(r,'balanced')
  for fn in ['plan.json','block.json','verified.json']:q.pin(path/fn)
  controls.append(z)
 require(len(seen)==8 and len({by_design(z)for z in controls})==1,'two different sets of controls')
 return [dict(block=z['plan']['block'],order=z['plan']['order'],delta=z['results']['dome']['delta'],drift=z['meter_drift'],heat=z['heat'],power=z['power'],sha=z['digest']) for z in controls]
def main(args):
 q=BatchProof(221)
 require(q.receipt['tag']=='dev221c'and not(SCOPE/'reject-221-F.json').exists(),'F quarantined')
 photos=source_proof(q);assessed=previous(q)
 print('eligibility',q.scene,photos['fixed'],photos['prior_frames'],photos['roof'],[x['metrics']['dome']['net']for x in assessed])
 if not args:return
 require(len(args)==3 and args[0]=='--seal','--seal day_AA_BAAB day_AA_ABBA')
 fresh_pair=fresh(q,args[1:])
 require(valid_count(0)+16<=68,'reserve native controls')
 q.pin(MEAS/'lock-221.md');q.pin(MEAS/'lock-221.json')
 lock=load(MEAS/'lock-221.json')
 require(lock['attest']==q.receipt['attest'] and all(sha(K/k)==v for k,v in lock['tools'].items()),'source drift after lock')
 require(set(args[1:])<=set(lock['day_controls']),'unregistered controls')
 put(SCOPE/'photo-gate-221-F-0-1-balanced.json',dict(build=221,arm='F',period=0,q=1,mode='balanced',approved=True,lock=q.receipt['attest'],created=now(),evidence=q.audit,content=sorted(q.scene),photos=photos,prior=assessed,controls=fresh_pair,tool=sha(Path(__file__)),limitation='New balanced day comparison only. No production, no dusk, no native F, no change to sunlight. Drift must be reported.'))
 print('sealed day only',fresh_pair)
if __name__=='__main__':main(sys.argv[1:])
