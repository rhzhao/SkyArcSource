"""Explicit, single-process-at-a-time phone batches. No install, no change to preferences."""
from trial218 import *
from collections import Counter
from contextlib import contextmanager
import hashlib
def seal(label,mode,p,k,q,shot=None):
 path=P/'runs'/label
 meta=json.loads((path/'run.json').read_text())
 receipt=sha(P/'receipt.json')
 assert (meta['container'],meta['mode'],meta['period'],meta['arm'],meta['quality'],meta['model'],meta['receipt'],meta['build'])==(label,mode,p,k,q,'Arc07',receipt,218)
 ids=nora['LABELS'] if mode.startswith('nora')else old['expected'](mode,p,shot)
 assert meta['ids']==ids
 assert (P/'receipt.json').is_file()and json.loads((P/'receipt.json').read_text())['verified']
 summary=json.loads((path/'complete.json').read_text())
 files={str(f.relative_to(path))for f in path.rglob('*')if f.is_file()and f!=path/'complete.json'}
 assert set(summary['hashes'])==files and all(sha(path/n)==v for n,v in summary['hashes'].items())
 obs=view(path/'data',k,q,690 if mode in ['nora-photos','nora-stages']else None,p,mode)
 assert all((list(v) if isinstance(v,tuple) else v)==summary[t] for t,v in obs.items())
 assert summary['size']==([1536,1081,2853,2007] if q==1 else [2853,2007,2853,2007])
 return summary
def collectone(label,mode,p,k,q,shot=None):
 if (P/'runs'/label).exists():
  raise RuntimeError('Submitted labels are immutable. Use a fresh block.')
 a=run(label,mode,p,k,q,shot)
 assert json.loads(json.dumps(a))==seal(label,mode,p,k,q,shot)
 return a

def oldphoto(mode,p):
 refs=Path(os.environ['O'])/'phone217'
 refs=[d for d in refs.glob(mode+'-217-*') if int(table(d/'data/flight.csv')[0]['period'])==p]
 assert len(refs)==1
 return refs[0]/'data'

def compare(label,reference,check):
 me=P/'runs'/label/'data'
 a=table(reference/'flight.csv');b=table(me/'flight.csv')
 assert len(a)==len(b)>0
 fields='id period t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather'.split()
 for x,y in zip(a,b):assert all(x[k]==y[k] for k in fields),(x['id'],y['id'])
 rows=[]
 for png in sorted(me.glob('*.png')):
  r=images(reference,me,png.stem); r.update(before=sha(reference/png.name),after=sha(png))
  print('pixels',label,check,r['id'],r['pixels'],r['over8'],r['max'],flush=True)
  rows.append(r)
 assert rows
 (P/'compare').mkdir(exist_ok=True)
 write(P/'compare'/(label+'-'+check+'.json'),dict(label=label,reference=str(reference),data=rows))
 return rows

def quarantine(tag,txt):
 f=P/('NO_'+tag)
 if not f.exists():f.write_text(txt+'\n')
 raise RuntimeError(txt)
def countstats(label,k,mode,p):
 d=P/'runs'/label/'data'
 f=table(d/'flight.csv')
 a=table(d/'route218.csv')
 active=[i for i,x in enumerate(a) if int(x['hidden_sea'])]
 if k in ('B','SEA','BC'):
  if mode in ('nora-photos','nora-stages'):
   if active!=list(range(617,690)):quarantine('SEA','Unexpected fixed hidden flags in '+label)
  if mode in ('photos','stages'):
   # All four calibrated shots are over high lakes. No lake Fresnel is touched.
   ids={int(f[i]['id']) for i in active}
   should={10+14*p} & {int(r['id']) for r in f}
   if ids!=should:quarantine('SEA','Unexpected still hidden flags in '+label+str(ids))
 if k in ('C','BC') and 'candidates' not in a[0]:quarantine('C','Unknown observation version')
 return len(active)
def schedule(name,series,period,q,arm,shot=None):
 normal=series.startswith('nora')
 if series=='photos' and shot is None:
  group=['A','SEA','A']
 elif series=='nora-photos':group=['A',arm,'A']
 elif series in ('nora','nora-stages','stages','timing','city','shock'):
  group=[arm]
 else:group=['A',arm,'A']
 return [(name+str(i+1),series,period,k,q,shot)for i,k in enumerate(group)]
def block(name,mode,p,q,arm,order,shot=None):
 assert order in ('AA','AAA','ABBA','BAAB','A','B','ABA','BA','AB','AAAA','ABAB','ABBAAB','BABA','ABAABA','AAABBB')
 return [(name+str(i+1),mode,p,arm if y=='B' else 'A',q,shot) for i,y in enumerate(order)]
def execute(token):
 check_temperature()
 name,mode,p,q,arm,order,*ids=token.split(':')
 q=int(q);p=int(p);shot=int(ids[0]) if ids else None
 cases=block(name,mode,p,q,arm,order,shot)
 groups=P/'batches';groups.mkdir(exist_ok=True)
 assert name.isalnum() and all(not (P/'runs'/c[0]).exists()for c in cases)
 write(groups/(name+'.start.json'),dict(id=name,cases=cases,receipt=sha(P/'receipt.json'),driver=sha(Path(__file__)),order=order))
 refs={};rows={};counts=[]
 for case in cases:
  label,m,per,k,quality,idx=case
  a=collectone(*case)
  counts.append(countstats(label,k,m,per))
  rows[label]=sha(P/'runs'/label/'complete.json')
  if 'photos' in mode:
   path=P/'runs'/label/'data'
   if k=='A'and q==1 and p<2 and shot is None and k not in refs:
    compare(label,oldphoto(mode,p),'build217')
   if 'A'in refs:
    r=compare(label,refs['A'],'control')
    if k in ('B','M03') and any(x['pixels']>0 for x in r):
     print('NOT identical. Attribution images only.',label,flush=True)
    if k in ('B','M03') and k in refs:compare(label,refs[k],'repeat')
    if k=='SEA' and any(x['pixels']>0 and int(x['id'])%14==10 for x in r):
     quarantine('SEA','Lake still deviated from reference: '+label)
    if k in ('M03','B','BC') and any(x['over8']>0 for x in r):
     quarantine('M03','Large candidate delta at fixed pose: '+label)
   if k not in refs:refs[k]=path
  if max(a['thermal'])>=2:
   print('warm process, pause before next run',label,flush=True)
   if 3 in a['thermal']:raise RuntimeError('Critical thermal state, halt batch')
   time.sleep(75)
 write(groups/(name+'.ok.json'),dict(results=rows,proofs=counts,source=sha(groups/(name+'.start.json'))))
def main():
 assert os.environ.get('SERIAL_DUO218')=='1' and (P/'receipt.json').exists()
 with (P/'phone.lock').open('a')as fp:
  fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
  try:
   for s in sys.argv[1:]:
    execute(s)
  finally:park()
if __name__=='__main__':main()
