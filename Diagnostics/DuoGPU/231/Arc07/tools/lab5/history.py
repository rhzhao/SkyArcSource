"""Offline frozen data. Validate history first. No new-run or elapsed-time authorization.
For T2 format contracts synthetic v4/v5 rows must select a version explicitly.
No historical output is upgraded to a prospective observation.
"""
import csv,io,re,sys,hashlib,shlex,importlib.util
from decimal import Decimal
from pathlib import Path
if not __debug__ or not sys.dont_write_bytecode: raise RuntimeError("python3 -B required")
D=Path(__file__).resolve().parents[2]
def load():
 p=D/'tools/lab4/read.py'
 assert p.resolve(strict=True)==p and p.stat().st_nlink==1
 b=p.read_bytes()
 assert hashlib.sha256(b).hexdigest()=='91f0a319a0c70ac65611c2c97fa747a4168424a9633afe705df1a38cfb1fbf33'
 spec=importlib.util.spec_from_file_location('sealed4',p)
 obj=importlib.util.module_from_spec(spec)
 exec(compile(b,str(p),'exec'),vars(obj))
 return obj
R=load()
def lock(f,h,n):
 seen=set()
 for ln in R.raw(f,h).decode().splitlines():
  sha,name=ln.split('  ',1)
  assert re.fullmatch('[0-9a-f]{64}',sha) and name not in seen
  assert '..'not in Path(name).parts and Path(name).as_posix()==name
  seen.add(name);R.raw(name,sha)
 assert len(seen)==n
def freeze():
 lock('analysis/review4.sha256','520db97bb0f16016beb56141ff48a706cdb801dab697ada818a4c3a79fceccd4',43)
 lock('analysis/lab4a/inputs.sha256','9e7f04a3e7aa0afbe5d9c1cae3f2be12c8a4c9d20338678ac206d8ae004138f3',1546)
 R.inventory()
 assert all(x in R.pins for x in ('tools/lab4/negative.py','tools/lab4/prepare.py','tools/lab4/read.py'))
def order(g,s):
 arms,perm=R.rect[g]
 found=re.findall(r'^for row in (.*); do$',s,re.M)
 assert len(found)==1
 rows=[r.split()for r in shlex.split(found[0])]
 assert rows==[[chr(97+i),*[arms[ord(c)-65]for c in line]]for i,line in enumerate(perm)]
 return [(blk,k,a,g+blk+'-'+a.lower()) for blk,*aa in rows for k,a in enumerate(aa,1)]
def windows(obs,last):
 for r in obs:
  vals=[r[k]for k in ('gpu_start','gpu_end','gpu_ms','cpu_ms')]
  for u,n in zip(vals,(9,9,6,6)):
   assert re.fullmatch(r'(?:[1-9][0-9]{0,8}|0)\.[0-9]{%d}'%n,u),u
  a,b,d,c=map(Decimal,vals)
  assert last<a<b and c>0 and d>0 and abs((b-a)*1000-d)<=Decimal('0.0000015')
  last=b
 return last
def logcheck(host,b):
 gpu,air,rev,*_=host.decode().splitlines()
 assert air=='Arc07' and gpu=='Apple M5 Pro'
 lines=[x for x in b.decode().splitlines() if re.search(r'Arc\d\d\s+"|Duo219 requested=',x)]
 assert lines==[rev,f'{air} "{gpu}" {rev}']
def encode(rows):
 stream=io.StringIO()
 writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
 writer.writeheader();writer.writerows(rows)
 return stream.getvalue().encode()
def prospect(group,arm,fs,frames,ver):
 # Synthetic v4 and v5 contracts only. The base evidence remains historical.
 assert ver in (4,5)
 a=frames[0];mode=a['mode']
 assert all(z['mode']==mode and z['control']==arm for z in frames)
 assert group in R.rect and arm in R.rect[group][0]
 assert fs['EXPERIMENT.txt'].decode()==f'macOS daytime only; host library F, route {mode}/{arm}. Read routes.csv, draws.csv and log together.'
 header='serial,rep,role,mode,library,shader,pages,active_draws,page_switches,drawn_switches,control'+(',facade_binds'if ver==5 else'')
 meta=R.rows(fs['routes.csv'],header)
 assert len(meta)==10
 for i,row in enumerate(meta):
  x=frames[i//2];rep=i%2
  assert list(row.values())==[str(x['serial']),str(rep),'read'if rep else'warm',mode,'2',x['src'],'22',str(x['alternate']),str(x['page_switches']),str(x['drawn_switches']),arm]+(['22']if ver==5 else[])
def synthetic(fs,frames,ver):
 a=frames[0];meta=R.rows(fs['routes.csv'])
 for i,r in enumerate(meta):
  r['page_switches']=r.pop('switches')
  r['drawn_switches']=str(frames[i//2]['drawn_switches'])
  r['control']=a['control']
  if ver==5:r['facade_binds']='22'
 return {**fs,'EXPERIMENT.txt':f'macOS daytime only; host library F, route {a["mode"]}/{a["control"]}. Read routes.csv, draws.csv and log together.'.encode(),'routes.csv':encode(meta)}
def checkrun(ref,group,block,slot,arm,name,fs,last,ver=0):
 assert len(block)==1 and 'a'<=block<chr(97+len(R.rect[group][1]))
 assert type(slot)is int and 1<=slot<=len(R.rect[group][0])
 assert arm==R.rect[group][0][ord(R.rect[group][1][ord(block)-97][slot-1])-65]and name==group+block+'-'+arm.lower()
 assert type(ver)is int and ver in (0,4,5)
 logcheck(ref.host,fs['log'])
 obs=R.rows(fs['observed.csv'])
 t=windows(obs,last)
 if ver:
  # Separate schema contract, never used on a historical submission.
  original=R.getrun(name)
  assert set(fs)==set(original)|{'EXPERIMENT.txt'}
  assert all(fs[k]==b for k,b in original.items() if k not in ('EXPERIMENT.txt','routes.csv'))
  frames,_=R.parse(ref,group,name,arm,slot,original)
  prospect(group,arm,fs,frames,ver)
 else:
  frames,_=R.parse(ref,group,name,arm,slot,fs)
 return frames,t
def main(out):
 assert re.fullmatch('[a-z0-9_-]{3,36}',out)
 dest=D/'analysis'/out
 assert not dest.exists() and dest.parent.resolve(strict=True)==dest.parent
 freeze();ref=R.Reference()
 records=[];negative=[];pages=[];den=[];last=Decimal(0);labels={};seen=set()
 def reject(key,fn):
  try:fn()
  except (AssertionError,ValueError,KeyError,csv.Error):negative.append(dict(case=key,result='refused'));return
  raise RuntimeError(key)
 for g,folder,pin in [('r3','fc','9b79ab34d4e6d640ebd69854f5c542ea5458eeead240d4a60e18d90bfe85726e'),('gl3','glass','1113c30193e08fd168d2d34c3cac7f2294a35019fa6c3782138031ff6959a7a2')]:
  script=R.raw(f'tools/{folder}/series.sh',pin).decode()
  seq=order(g,script)
  reject(g+'-permutation',lambda:order(g,script.replace('a F COPY','a COPY F')))
  prior=R.rows(R.raw(f'analysis/lab4a/{g}/frames.csv'))
  for j,(blk,slot,arm,n)in enumerate(seq):
   f=R.getrun(n);obs=R.rows(f['observed.csv'])
   def run(fs=f,prev=last,v=0,s=slot):return checkrun(ref,g,blk,s,arm,n,fs,prev,v)
   frames,end=run()
   assert [dict((k,str(v))for k,v in a.items())for a in frames]==prior[j*5:j*5+5]
   obs_sha=R.sha(f['observed.csv']);assert obs_sha not in seen;seen.add(obs_sha)
   record=dict(run=n,block=blk,slot=slot,arm=arm,mode=frames[0]['mode'],host='F',gpu_start=obs[0]['gpu_start'],gpu_end=obs[-1]['gpu_end'],shader=frames[0]['src'],observed=obs_sha,log=R.sha(f['log']),series=pin,scope=frames[0]['acquisition'])
   records.append(record)
   if g=='r3':
    labels[n]='DERIVED AFTER CAPTURE | '+' | '.join(f'{k}={v}'for k,v in record.items())+' | No retroactive certification. No PID proof.\n'
   for a in frames:
    flips=a['page_switches'];pages.append(dict(block=blk,**a,facade_calls_inferred=22,first=1,same_as_previous=21-flips,changed=flips,scope='source reconstruction; excludes page 0'))
   reject(n+'-repeat-whole',lambda:run(prev=end))
   reject(n+'-window-equality',lambda:run(prev=Decimal(record['gpu_start'])))
   reject(n+'-wrong-slot',lambda:run(s=1+slot%len(R.rect[g][0])))
   reject(n+'-wrong-plane',lambda:run({**f,'log':f['log'].replace(b'Arc07',b'Arc49')}))
   for index in (0,4,9):
    for k,v in [('gpu_start','0.000000000'),('gpu_ms','999999.000000'),('cpu_ms','1e-10'),('gpu_end',obs[index]['gpu_start'])]:
     bad=[dict(r) for r in obs];bad[index][k]=v
     reject(n+f'-{index}-{k}',lambda:run({**f,'observed.csv':encode(bad)}))
   for key,i,jj in [('reverse',0,1),('reused',4,3),('swap-end',8,9)]:
    bad=[dict(r)for r in obs]
    for k in ('gpu_start','gpu_end','gpu_ms'):
     bad[i][k]=obs[jj][k]
     if key!='reused':bad[jj][k]=obs[i][k]
    reject(n+key,lambda:run({**f,'observed.csv':encode(bad)}))
   if j:
    prev=R.rows(R.raw('maclab/'+seq[j-1][3]+'/observed.csv'))
    drift=[dict(r)for r in obs]
    for x,y in zip(drift,prev):
     for k in ('gpu_start','gpu_end','gpu_ms'):x[k]=y[k]
    reject(n+'-interchange',lambda:run({**f,'observed.csv':encode(drift)}))
   for v in (4,5):
    dummy=synthetic(f,frames,v);run(dummy,v=v)
    reject(n+f'-v{v}-mix',lambda:run(dummy,v=9-v))
    reject(n+f'-v{v}-history',lambda:run(dummy))
    reject(n+f'-v{v}-missing',lambda:run(f,v=v))
    mods=R.rows(dummy['routes.csv'])
    for k in mods[0]:
     mod=[dict(r)for r in mods];mod[2][k]='?'
     reject(n+f'-v{v}-{k}',lambda:run({**dummy,'routes.csv':encode(mod)},v=v))
   last=end
  for a in R.rows(R.raw(f'analysis/lab4a/{g}/summary.csv')):
   if g=='r3':a['nonempty_reference_frames']=int(a['n'])*3//5
   else:a.update(discovery_hits='',nonempty_reference_frames='')
   den.append(dict(group=g,**a))
 assert len(records)==34 and len(labels)==16 and len(pages)==170
 dest.mkdir();sub=dest/'derived';sub.mkdir()
 for n,txt in labels.items():(sub/(n+'.txt')).write_text(txt)
 for name,table in [('windows',records),('facade',pages),('negative',negative),('denominators',den)]:R.store(dest/(name+'.csv'),table)
 for name in ('prepare.py','refine.py','history.py','strict.sh'):R.raw('tools/lab5/'+name)
 (dest/'inputs.sha256').write_text(''.join(f'{h}  {s}\n'for s,h in sorted(R.pins.items())))
 print(len(records),'runs',len(labels),'derived',len(pages),'frames',len(negative),'refused',len(R.pins),'pins')
if __name__=='__main__':main(sys.argv[1])
