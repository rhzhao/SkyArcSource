"""Single-variable DYN comparisons. Does not enable a real solar early out."""
from pathlib import Path
import sys,os,json,hashlib,subprocess,time,re,csv,collections,ast
K=Path(os.environ['K']);D=Path(os.environ['D'])
sys.path.insert(0,str(K))
from run import digest
O=D/'jobs/DYN'; C=D/'jobs/O10/libs'
MATS={p.name for p in (D/'proof/AA').glob('*.metal')}
def group(name):
 p=D/'proof'/name if name in ('AA','Ss2gate','Ss2audit','Vs2audit','VisAAaudit') else C/name
 assert p.parent in (D/'proof',C) and {f.name for f in p.glob('*.metal')}==MATS
 assert name in ('AA','Ss2gate','Ss2audit','Vs2audit','VisAAaudit') or name in ('plumb','eval','atom1','audit','AA_dfirst','eval_dfirst','plumb_dfirst','atom1_dfirst','audit_dfirst','full_dfirst')
 return p
def verify(path,info):
 label=path.name;log=(O/(label+'.log')).read_text()
 assert 'SS07 bypass' not in log
 obj={}; counts={};tc=collections.Counter();extra=False;loaded={};grid={};z={};vs={};issued=None
 vis='SS07_WINNERS'in info['env']; quick=info['quick'];dep=info['depth']
 seen=dict();r=info['arm'];want=info['q'];lev=info['budget']
 libs=('hardware',) if want==2 else ('clear_dusk','daylight')
 for line in log.splitlines():
  if 'DYN31 snapshot 'in line:
   key,*m=line.split('DYN31 snapshot ')[1].split(); assert key not in obj
   obj[key]=dict(x.split('=')for x in m)
  if 'SS07 snapshot 'in line:
   key,case,stamp,g,ready=line.split('SS07 snapshot ')[1].split()
   assert ready=='true' and g!='-' and key in obj
   grid[key]=[stamp,g]
  if 'ID31 'in line:
   role,key,lib,h,*ok=line.split('ID31 ')[1].split()
   assert role in ('base','alt')and lib in libs and (not ok or ok==['true'])
   assert (role,key,lib) not in loaded
   loaded[role,key,lib]=h
  if 'SS07 slot 'in line:
   k,slot,exper=line.split('SS07 slot ')[1].split()
   assert k==key;slot=int(slot); assert (exper=='true')==(info['order'][slot]=='B')
   extra=False;idx=0;sel=exper=='true';issued=None
  if 'SS07 extra 'in line:extra=True
  if extra:continue
  if 'V31 issued 'in line:
   issued=int(line.split('V31 issued ')[1]);assert vis;assert (issued>0)==sel and issued<=2
  if 'V31 pass 'in line:
   mark,n=line.split('V31 pass ')[1].split(' ',1);assert vis
   n=ast.literal_eval(n)
   if mark=='1':assert sum(n)==0,('mirror is not a sun probe',idx,n)
   else:vs[k,slot,idx]=n
  if 'Z31 'in line:
   i,a,b,c,d=line.split('Z31 ')[1].split(); assert int(i)==idx and int(b)>0
   z[k,slot,idx]=(a,b,c,d)
  if 'SS07 frame 'in line:
   i,lib,*vals=line.split('SS07 frame ')[1].split()
   a,b,c,x,y,occ,out,fade=map(int,vals)
   if x+y:
    (D/'NO_SUN_SKIP').touch();raise ValueError('invalid solar certificate')
   assert int(i)==idx<12 and lib==('hardware'if want==2 else 'daylight'if idx in(1,6,8)else 'clear_dusk')
   if vis:assert issued is not None and list(map(int,vals))==vs[k,slot,idx]
   assert (k,slot,idx) not in seen
   seen[k,slot,idx]=1
   certify=vis or r in ('audit','audit_dfirst','full_dfirst','Ss2audit')
   if sel and certify:
    assert b+occ<=a and c<=occ and a>0 and (b+c>0 or idx==3),(idx,a,b,c)
    counts.setdefault(k,collections.Counter()).update(total=a,lit=b,dark=c,other=out)
   elif sel and r.startswith('atom1'):assert a>0 and sum(map(int,vals[1:]))==0
   else:assert sum(map(int,vals))==0
   idx+=1;issued=None
 assert (path/'failures.txt').is_file() and 'test result:'in log and '0 passed; 0 failed'not in log
 assert len(obj)==(1 if quick else 8)and set(obj)==set(grid)
 deltas={}
 for k in obj:
  for lib in libs:
   a=loaded['base',k,lib];b=loaded['alt',k,lib]
   assert (a==b)==(r==info['base']), (r,lib,a,b)
  assert all((k,j,i)in seen for j in range(4)for i in range(12))
  if dep:
   assert len(z)==len(seen)
   for j in range(1,4):
    for i in range(12):
     a=z[k,0,i];b=z[k,j,i]
     if a!=b:deltas[k+'_'+str(j)+'_'+str(i)]=[a,b]
 if not quick:
  for k,j in [('A','A2'),('A','S0'),('B','B2')]:assert obj[k]==obj[j] and grid[k]==grid[j]
  for k in 'BCDE':
   assert grid[k][0]!=grid['A'][0]
   if obj[k]['points']==obj['A']['points']:
    assert grid[k][1]==grid['A'][1]
   if info.get('use340'):
    assert obj[k]['points']!=obj['A']['points'] and grid[k][1]!=grid['A'][1]
  if info.get('use340'):
   ledger=list(csv.DictReader((path/'ledger.csv').open()))
   a,b=[row for row in ledger if row['op'] in ('remove','move')]
   assert a['object']==b['object'] and int(a['triangles'])==int(b['triangles'])==3051,(a,b)
 rows=list(csv.DictReader((path/'pairs.csv').open()))
 assert len([x for x in rows if x['check'].endswith(':cross')])==12*len(obj)
 for a in rows:
  if a['expect']!='equal':continue
  check=a['check'].split(':')[-1]
  if check not in ('cross','same-alt','same-orig'):check='rebuild'
  tc[check+'_max']=max(tc[check+'_max'],int(a['diff_px']))
  tc[check+'_mir']=max(tc[check+'_mir'],int(a['mirror_px'])if a['mirror_px']!='-'else 0)
  if a['pass']!='true':tc[check+'_bad']+=1
 info.update(counts=counts,results=tc,z_mismatch=deltas,obj=obj,grid=grid,loaded={':'.join(k):v for k,v in loaded.items()},
     pairs=digest(path/'pairs.csv'),log=digest(O/(label+'.log')),passed='1 passed; 0 failed' in log and not deltas and not any(tc[k] for k in tc if k.endswith('_bad')))
 (path/'reconciled.json').write_text(json.dumps(info,indent=2))
 print(label,tc['cross_bad'],tc['cross_max'],tc['cross_mir'],len(deltas),info['passed'],flush=True)
 return info
def run(r,tag='c1',q=1,budget='restricted',mode='probe',order='ABBA',depth=False):
 base='AA_dfirst' if r.endswith('_dfirst')else 'AA'
 quick=mode=='probe'
 label=f'q{q}-{budget}-{r}-{mode}-{tag}-{order}'
 path=O/'out'/label;log=O/(label+'.log')
 a=group(base);b=group(r);exe=D/'bin'/os.environ.get('ISO_EXE','dynisoA')
 assert q in [1,2] and budget in ('desk','restricted')and order in ('ABBA','BAAB') and mode in ('probe','full','e340')and exe.is_file()
 env={k:v for k,v in os.environ.items() if not k.startswith(('SKYARC_','DYN_','SS07','MAC_FULL','G02_','DIAG_','NORA_'))}
 opt=dict(SS07='1',SKYARC_DYN_NOSAVE='1',DYN_SS_SRC=str(b),DYN_BASE31=str(a),DYN_EXTERNAL_A='1',SKYARC_DYN_OUT=str(path))
 if q==2:opt['SKYARC_DYN_SIZE']='q2'
 if budget=='desk':opt['MAC_FULL']='1'
 else:opt['SKYARC_MOBILE_BUDGET']='1'
 if quick:opt['DYN_SS_QUICK']='1'
 else:opt.update(SKYARC_DYN_OVERLAP='1',SKYARC_DYN_TWICE='1')
 if mode=='e340':opt.update(SKYARC_DYN_PICK_EAST='1822.2971,-2633.6389',SKYARC_DYN_PICK_DOME='1822.2971,-2633.6389')
 if order=='BAAB':opt['DYN_REVERSE']='1'
 if depth:opt['DYN_DEPTH31']='1'
 if 'ssCount' in (b/'hardware.metal').read_text():opt['SS07_AUDIT']='1'
 if 'uint visible31' in (b/'hardware.metal').read_text():opt['SS07_WINNERS']='1'
 job=dict(label=label,exe=digest(exe),base=base,arm=r,q=q,budget=budget,order=order,quick=quick,use340=(mode=='e340'),env=opt,depth=depth,libraries={})
 job['libraries']={n.name:{f:digest(n/f) for f in MATS}for n in (a,b)}
 meta=O/(label+'.json')
 if path.exists()and meta.exists():
  assert json.loads(meta.read_text())==job
  return verify(path,job)
 assert not path.exists() and not log.exists()
 meta.write_text(json.dumps(job,indent=2))
 cmd=[sys.executable,'-B',K/'serial.py',exe,'apple::scene::dyn_world::rebuild::dyn_world_rebuild','--ignored','--nocapture','--exact','--test-threads=1']
 with log.open('xb')as fp:
  code=subprocess.call(cmd,env={**env,**opt},stdout=fp,stderr=subprocess.STDOUT)
 if 'invalid certificate'in log.read_text():(D/'NO_SUN_SKIP').touch()
 assert code==0 or (path/'failures.txt').exists(),label
 return verify(path,job)
if __name__=='__main__':
 for arg in sys.argv[1:]:
  if arg=='causes':
   for r in ['AA','Ss2audit','plumb','eval','atom1','audit','AA_dfirst','atom1_dfirst','audit_dfirst','full_dfirst','VisAAaudit','Vs2audit']:
    x=run(r)
    if r=='AA':assert x['results']['cross_max']<100
  elif arg=='depth':
   for r in ('AA','Ss2audit','atom1','Vs2audit','full_dfirst'):run(r,'z01',depth=True)
  elif arg=='tower':
   for budget in ['restricted','desk']:
    for name in ['AA','Ss2gate','Vs2audit']:
     run(name,'c1',1,budget,'e340')
  elif arg=='verify':
   for p in sorted(O.glob('q*-*-*-*-*-*A*.json')):
    job=json.loads(p.read_text())
    verify(O/'out'/job['label'],job)
  else:
   r,tag,q,budget,mode,order,depth=arg.split(':')
   run(r,tag,int(q),budget,mode,order,int(depth)==1)
