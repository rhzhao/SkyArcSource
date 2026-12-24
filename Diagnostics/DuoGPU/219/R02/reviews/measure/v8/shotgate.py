"""Bind visual, visibility, route and install evidence. Diagnostic attestations grant no timing approval."""
from verify_run import *
from quality import check
from capture_audit import audit
from collections import defaultdict
class BatchProof:
 def __init__(self,b):
  self.b=b
  self.receipt,self.m=release(b)
  self.frame=D/'frames'/f'b{b}'/'images'
  self.image=D/'images'/f'b{b}'
  self.audit={}
  self.scene=set()
  self.runs={}
  self.callback_audit={}
  self.pin(SCOPE/f'build-{b}/receipt.json')
  self.pin(D/'packages'/self.receipt['tag']/'proof/valid.json')
 def pin(self,path):
  require(path.is_file() and path.resolve().is_relative_to(D) and not path.is_symlink(),'untrusted evidence')
  h=sha(path)
  require(self.audit.setdefault(str(path.relative_to(D)),h)==h,'changed evidence')
  return h
 def group(self,label,expected=None):
  p=self.frame/slug(label)
  if label not in self.runs:
   for f in ['park','finished','plan','before']:self.pin(p/(f+'.json'))
   g,plan=load(p/'park.json'),load(p/'plan.json')
   require(g['same_usb'] and g['arguments']==[] and g['build']==self.b,'no state restoration')
   same_device(p/'before.json',self.b)
   roots=[f.parent for f in sorted(p.glob('*/complete.json'))]
   require(len(roots)==len(plan['cases']) and plan['build']==self.b and plan['sha']==self.receipt['attest'] and
           [self.pin(d/'complete.json')for d in roots]==load(p/'finished.json')['runs'],'group changed')
   ms=[]
   for dst,details in zip(roots,plan['cases']):
    rec=receipt(dst,self.b);r=load(dst/'run.json')
    require(rec['run']==r['run'] and r['lock']==self.receipt['attest'] and r['model']=='Arc07' and r['weather']==0,'wrong receipt')
    require(all(r[k]==details[j]for j,k in zip(('arm','period','q','mode'),('arm','period','quality','mode'))),'slot mismatch')
    if r['mode'].startswith('nora'):
     z=lab(dst,self.b,r); self.scene.add(z.get('content',''))
     require(z.get('seal_version')==2 and z['content'] and len(self.scene)==1,'unmatched scene contents')
     self.callback_audit[r['run']]=audit(dst)
     require(self.scene=={'9000037dfb342b05'} if self.b==221 else len(self.scene)==1,'non-reference scene')
     if r.get('motion'):
      self.pin(dst/'motion-verdict.json')
      mv=load(dst/'motion-verdict.json')
      require(mv['run']==r['run'] and mv['full_nora_checked'] and mv['receipt_checked'] and mv['window']==r['motion']==r['motion219'],'unattested motion')
    else:
     route=rows(dst/'data/route218.csv')
     require(len(route)==len(r['ids'])==len(list((dst/'data').glob('*.png'))),'fixed coverage')
     want=source_sha(self.m,r['quality'],r['period'],r['arm']) if not r.get('plane_sha') else r['plane_sha']
     require(all(a['actual']==a['requested']==a['arm']==r['arm'] and a['library_sha256']==want and a['resources']==load(SCOPE/'resources.json')['resources'] for a in route),'wrong fixed pipeline')
    ms.append(r)
   self.runs[label]=ms
  ms=self.runs[label]
  if expected:require(all(m['arm']==expected for m in ms),'unexpected arm '+label)
  return ms
 def compare(self,csvname,bases,subjects,arm,required=5,repeat=1,fixed=False,exact=False):
  for label in bases:self.group(label,'A')
  for label in subjects:self.group(label)
  path=self.image/(slug(csvname)+'.csv')
  self.pin(path)
  truth=check([self.frame/n for n in bases],[self.frame/n for n in subjects],False,1 if fixed else required)
  stored=rows(path)
  require([{k:str(v) for k,v in row.items()}for row in truth]==stored,'altered visual report')
  count=defaultdict(int)
  for r in truth:
   if r['arm']!=arm:continue
   require(not r['beyond'] and (not (fixed or exact) or r['base_sha']==r['sha256']),'unexplained image difference '+str(r['path']))
   count[r['period'],r['image']]+=1
  expected={(p,f'{i:02}.png' if fixed else f'Nora-{i:02}.png')for p in (1,0) for i in (range(1+p*14,15+p*14) if fixed else range(1,6))}
  require(set(count)==expected and set(count.values())=={repeat},'missing pose / repeated exposure '+str(list(count)[:3]))
  return truth
 def full_v(self):
  self.compare('vsFixed',['fixed01'],['vsFixed'],'VS',fixed=True)
  self.compare('VS01',REFERENCES,['VS01'],'VS')
 def vproof(self):
  self.full_v()
  name=self.image/'evV1'
  self.pin(name/'verify.json')
  result=load(name/'verify.json')
  require(result['build']==self.b and result['lock']==self.receipt['attest'] and result['stats']==self.pin(name/'stats.csv') and result['source']==self.m['source'],'wrong visibility proof')
  require(result['VS']=='identical or within reference' and result['VO']=='no winning samples among proposed edges','no VO VS result')
  self.group('voProof','VO')
  self.pin(D/'jobs/05/R3/V1/evidence/cpu-690.csv')
  self.pin(D/'jobs/05/R3/V3/verify.py')
  self.pin(D/'jobs/05/R3/V1/frames.py')
  mix=load(D/'work'/('mix-'+self.receipt['tag'])/'mix.json')
  require(mix['args']['edge'] and mix['args']['novo']==False,'V omitted or missing proof')
  for p in (0,1):
   d=next((self.frame/'voProof').glob(f'*-d{p}q1'))
   self.pin(d/'vo-verdict.json')
   v=load(d/'vo-verdict.json')
   require(v['frames']==690 and v['slots']>v['va_candidates']>=v['va_port']>0 and v['va_visible']>0,'VO coverage')
   require(any(t['scope']=='port' and int(t['period'])==p and int(t['candidates'])==v['va_port'] and int(t['frames'])==30 for t in rows(name/'stats.csv')),'port profile')
  for p in (0,1):
   put(SCOPE/f'v-allowed-{self.b}-{p}-1.json',dict(build=self.b,period=p,q=1,lock=self.receipt['attest'],created=now(),for_photos_only=True,evidence=self.audit,callback_audit=self.callback_audit,content=sorted(self.scene)))
REFERENCES=['nora01b','nora02','nora03','nora04']
if __name__=='__main__':
 gate=BatchProof(int(sys.argv[1]))
 name=sys.argv[2]
 if name=='full-v':gate.full_v()
 elif name=='vproof':gate.vproof()
 else:raise ValueError(name)
 print(name,'verified',len(gate.audit),'files')
