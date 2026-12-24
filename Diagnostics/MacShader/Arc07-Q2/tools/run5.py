from pathlib import Path
import quiet5 as qc
import os,sys,subprocess,time,hashlib,json,csv,fcntl,re,statistics as st,datetime as dt,traceback
M=Path(__file__).resolve().parents[1]; D=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rows(p):
 with open(p) as f:return list(csv.DictReader(f))
def mask(items):return sum(1<<k for k in set(items))
allkeys=(1<<128)-1
a1=mask([0,24,25,26,32,33,37,38,39,40,41,42,43,44,45,46,47,48,50,57,59,60,61,62,63,65,66,67])
b1=mask([0,32,33,37,40,43,44,47,48])
points=[211,285,300,313,319,325,332,344,425,490,523,540,550,558,565,575,583,590,610]
frames=[211,300,325,344,425,490,523,540,550,558,565,575,590,610]
def config(tag,period,binary):
 k=['daylight','clear_dusk'][period]; j=M/'jobs'
 entry='facade_fs'; arg='none'; allow=allkeys; anykey=0; rule='set'; path=None
 if binary.startswith('x'):
  assert tag in ('XF','XB','XC','XN','XD','X1','X2')
  return dict(SKYARC_XFULL='D' if tag in ['X1','X2'] else tag[1],SKYARC_X_RESOLVE={'X1':'r1','X2':'r2'}.get(tag,'base'),SKYARC_TAP='no')
 if tag in ('F','e_F'):return {}
 if tag in ['Pcopy','P1B']:
  path=D/'jobs/B2/constants/out'/(k+('-COPY' if tag=='Pcopy' else '-FC')+'.metal')
  entry='n01_facade_fs';allow=allkeys^(1<<31);arg='none' if tag=='Pcopy' else 'true'
 elif tag in ['A1','A0','AW','AP']:
  allow=a1
  path=j/'A/r1'/((k+'.metal') if tag=='A1' else ('controls/'+k+'-'+{'A0':'COPY','AW':'WITNESS','AP':'WITNESS-POS'}[tag]+'.metal'))
 elif tag in ['B0','B1','Bm','Bc','Bcn']:
  if tag!='B1':allow=b1;anykey=1<<37
  if tag in ['Bc','Bcn']:rule='cleanfb';allow=allkeys;anykey=0
  path=j/'B/r1'/('null' if tag in ['B0','Bcn'] else '')/(k+'.metal')
 elif tag in ['C1','CH','D0','D1']:
  path=j/tag[0]/'r1'/({'CH':'hlp','D0':'control'}.get(tag,''))/(k+'.metal')
 else:
  import extra
  return extra.config(tag,period,binary)
 return dict(SKYARC_LAB_GATE='P1B',SKYARC_CONTROL='ALT',MAC_SOURCE=str(path),MAC_DIGEST=sha(path),MAC_ENTRY=entry,MAC_FUNC=arg,MAC_RULE=rule,MAC_ALLOW=f'{allow:x}',MAC_ANY=f'{anykey:x}')
def is_hot(frames,read):
 assert frames
 if not read:assert all('heat_before' in r and min(int(r['heat']),int(r['heat_before']))>=0 for r in frames)
 return max(max(int(r['heat']),int(r.get('heat_before',0))) for r in frames)>=(2 if read else 1)
def launch(batch,i,tag,period,pts,warm,reps,read,binary='native01',taps=False,seq=False):
 name=f'{batch}-{i:02d}-{tag}'
 assert re.fullmatch('[A-Za-z0-9_-]{1,71}',name)
 r=M/'runs'/name; log=M/'logs'/(name+'.log'); file=log.with_suffix('.json')
 assert not r.exists() and not file.exists() and not log.exists()
 cwd=M/'work'/({'native01':'host','x01':'x1','x01fix':'x1fix','x02':'x2','x03':'x3','x04':'x4','x05':'x5','native03':'host3','native04':'host4','native05':'host5'}.get(binary,'host2'))
 exe=M/'archive'/binary
 v=dict(TMPDIR=str(M/'tmp'),SKYARC_EXPERIMENT219='on',SKYARC_TEST_ROOT=str(M/'runs'),SKYARC_TEST_ID=name,SKYARC_POINTS=','.join(map(str,pts)),SKYARC_PERIOD=str(period),SKYARC_READ=str(int(read)),SKYARC_WARM=str(warm),SKYARC_REPS=str(reps),SKYARC_LAB_GATE='F',SKYARC_CONTROL='F')
 v.update(config(tag,period,binary))
 if seq and binary.startswith('x'):assert binary in ('x03','x04','x05') and warm==0 and reps==1 and pts==list(range(pts[0],pts[-1]+1))
 assert tag not in ('Bc','Bcn','Wc','Wcn','e_Bc','e_Bcn','e_Wc','e_Wcn','DW')
 if 'MAC_RULE' in v:assert v['MAC_RULE']=='set'
 def check(p,digest):
  p=Path(p);src=p.read_text()
  assert sha(p)==digest and p.stem.startswith(['daylight','clear_dusk'][period]),str(p)
  import runpy
  chain=runpy.run_path(str(M/'jobs/E1/r3/chain.py'))
  failure=chain['fault'](src,period,chain['L'].load())
  assert not failure,(p,period,failure)
  assert 'fragment facade_fsOutput facade_fs(' in src
 if 'MAC_SOURCE' in v:check(v['MAC_SOURCE'],v['MAC_DIGEST'])
 if 'MAC_MULTI' in v:
  for row in Path(v['MAC_MULTI']).read_text().splitlines():
   nm,a,b,h,entry,p=row.split('\t')
   assert entry=='facade_fs';check(p,h)
 if not seq and not read:assert warm>=2
 lineage=None
 if binary in ('native03','native04','native05'):
  from lineage_ops import seal
  lineage=seal(v,period)
  if tag.startswith('e_'):v['MAC_DEFER']='1'
  if seq:assert warm==0 and reps==1 and pts==list(range(pts[0],pts[-1]+1))
 if taps:v['SKYARC_TAP']='yes'
 if seq:v['MAC_SEQUENCE']='1'
 cmd=[str(exe),'apple::review::arc07_research231','--ignored','--exact','--test-threads','1','--nocapture']
 rec=dict(name=name,tag=tag,period=period,read=bool(read),seq=bool(seq),binary=binary,exe_sha=sha(exe),cwd=str(cwd),cmd=cmd,env=v,lineage=lineage,start=dt.datetime.now().astimezone().isoformat(),driver=sha(__file__))
 def save():file.write_text(json.dumps(rec,indent=2)+'\n')
 if not hasattr(launch,"start"):launch.start=True
 rec['preflight']=qc.preclear(60 if getattr(launch,'cool',False) else 15 if launch.start else 2 if read else 6)
 launch.cool=False
 launch.start=False
 rec['start']=qc.now()
 print(rec['start'][11:19],name,end=' ',flush=True);save()
 with log.open('xb') as f:
  env={k:x for k,x in os.environ.items() if not k.startswith(('SKYARC_','MAC_'))};env.update(v)
  p=qc.guarded(cmd,cwd,env,f,rec,save)
 rec.update(end=dt.datetime.now().astimezone().isoformat(),exit=p.returncode);save()
 z=log.read_text()
 if p.returncode!=0:print(z[-1300:]);raise RuntimeError(name)
 a=rows(r/'observed.csv');b=rows(r/'routes.csv');o=[x for x in a if x['role']!='warm']
 assert len(a)==len(b)==len(pts)*(warm+reps) and len(o)==len(pts)*reps
 assert [(int(x['serial']),int(x['rep'])) for x in a]==[(s,t) for s in pts for t in range(warm+reps)]
 assert 'desktop=true' in z and 'Apple M5 Pro' in z
 assert all(x['rt']=='true' and x['origin']=='F' and int(x['library'])==period+2 and float(x['gpu_ms'])>0 and (x['planar']=='true' or (seq and x['planar']=='false' and not binary.startswith('x'))) for x in a)
 rec['without_planar']=[int(x['serial']) for x in o if x['planar']=='false']
 assert all(x['role']==('read' if read else 'time') for x in o)
 assert len(list(r.glob('*.bgra')))==len(o)*int(read)
 if read:assert all((r/(f"{int(x['serial']):02d}-{int(x['rep']):04d}.bgra")).stat().st_size==1536*1081*4 for x in o)
 if lineage:
  assert sha(v['MAC_LINEAGE'])==lineage
  assert 'MAC_PERIOD,' in z and lineage in z
 if 'MAC_MULTI' in v:
  manifest=Path(v['MAC_MULTI'])
  mm=rows(r/'multi.csv')
  assert len(mm)==22*len(a)
  keys={int(h['slot']) for h in mm if int(h['slot'])}
  active={int(h['slot']) for h in mm if int(h['slot']) and h['role']!='warm' and int(h['indices']) and int(h['draws'])}
  assert keys==set(range(1,1+len(manifest.read_text().splitlines()))) and active==keys,(name,keys,active)
  rec['active_slots']=sorted(active)
  assert manifest.read_bytes()==(r/'multi-plan.tsv').read_bytes()
  assert all(x['shader']==sha(manifest) for x in b) and 'MAC_MULTI_LINK' in z
 if 'MAC_DIGEST' in v and 'MAC_MULTI' not in v:
  assert all(x['shader']==v['MAC_DIGEST'] for x in b) and v['MAC_DIGEST']==sha(v['MAC_SOURCE']) and 'MAC_LINK,' in z
  assert sum(int(x['active_draws']) for x in b if x['role']!='warm')>0,name
 if 'SKYARC_XFULL' in v:
  sw=rows(r/'switch.csv');assert len(sw)==len(a) and all(x['variant']==v['SKYARC_XFULL'] for x in sw)
  if tag in ['X1','X2']:assert 'xresolve kind=D resolve='+v['SKYARC_X_RESOLVE']+' sha=' in z
 rec.update(formal=len(o),peak_heat=max(int(x['heat']) for x in a),uploads=sum(int(x['uploads']) for x in o),alternate=sum(int(x['active_draws']) for x in b if x['role']!='warm'),gpu_mean=round(st.mean(float(x['gpu_ms']) for x in o),4) if not read else None,files={p.name:sha(p) for p in r.iterdir() if p.is_file()})
 if not read and not seq:assert not rec["uploads"] and all(not int(x["charged"]) for x in o)
 if not read:assert not list(r.rglob("*.bgra"))
 if 'heat_before' in a[0]:
  rec['peak_heat']=max(rec['peak_heat'],max(int(x['heat_before']) for x in a))
  assert all(int(x['read_blits'])==(0 if x['role']!='read' else 3 if taps else 1) for x in a)
 rec['taps']={str(s.relative_to(r)):sha(s) for s in r.glob('*/*.bgra')}
 if 'MAC_MULTI' in v:rec['manifest']=sha(v['MAC_MULTI'])
 rec["guard"]=sha(qc.__file__)
 if is_hot(a,read):
  rec.update(complete=False,rejected='thermal');save()
  launch.cool=True
  raise InterruptedError('raised thermal state, discard and cool')
 rec.update(complete=True);save()
 (r/"run_meta.json").write_text(file.read_text())
 print('ok',rec['formal'],'heat',rec['peak_heat'],'alt',rec['alternate'],'uploads',rec['uploads'],'gpu',rec['gpu_mean'],flush=True)

if __name__=='__main__':
 import argparse
 ap=argparse.ArgumentParser()
 ap.add_argument('batch');ap.add_argument('tags',nargs='+');ap.add_argument('--binary',default='native01');ap.add_argument('--period',type=int,default=0)
 ap.add_argument('--read',action='store_true');ap.add_argument('--taps',action='store_true');ap.add_argument('--seq',action='store_true')
 ap.add_argument('--pts',default='');ap.add_argument('--warm',type=int);ap.add_argument('--reps',type=int);ap.add_argument('--start',type=int,default=1)
 args=ap.parse_args()
 pts=list(map(int,args.pts.split(','))) if args.pts else (frames if args.read else points)
 warm=args.warm if args.warm!=None else (1 if args.read else 2)
 reps=args.reps if args.reps!=None else (1 if args.read else 7)
 with open(M/'tmp/gpu.lock','a') as l:
  fcntl.flock(l,fcntl.LOCK_EX | fcntl.LOCK_NB)
  plan=M/'logs'/(args.batch+'-plan.json')
  items=dict(tags=args.tags,binary=args.binary,read=args.read,period=args.period,sequence=args.seq,points=pts,executable=sha(M/'archive'/args.binary),driver=sha(__file__),guard=sha(qc.__file__))
  if not plan.exists():
   assert args.start==1
   with plan.open('x') as f:json.dump(items,f)
  else:
   copy=json.loads(plan.read_text())
   assert copy==dict(items,tags=copy['tags']) and args.tags==copy['tags'][args.start-1:]
  for i,tag in enumerate(args.tags,args.start):
   for trial in range(24):
    try:
     launch(args.batch+(('r'+str(trial)) if trial else ''),i,tag,args.period,pts,warm,reps,args.read,args.binary,args.taps,args.seq)
     break
    except InterruptedError as e:
     print(str(e),flush=True);launch.start=True
   else:raise RuntimeError('could not obtain a clean trial')
