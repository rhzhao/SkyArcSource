"""Sprint217 local audit. Never exports credentials, a development profile or a device ID."""
from package_217 import *
import zipfile,subprocess
A=D/'stock'
J=D/'jobs'
dest=R/'Evidence'
def add(file,name):
 if not file.is_file():raise FileNotFoundError(file)
 cp(file,dest/name)
def subset(root,target,names):
 for n in names.split():add(root/n,Path(target)/n)
def tables():
 subset(D,'Baseline','T0.json Contract.md final_core.log')
 subset(A,'Baseline','A1.sha256')
 for path in sorted((D/'arch').glob('*/plan.md')):
  if path.parent.name in ('C0','F0','C1','F1','C2','F2'):add(path,'Architecture/'+path.parent.name+'.md')
 for path in sorted((D/'jobs').glob('*/report.md')):
  code=path.parent.name
  if re.fullmatch(r'ON\d+|AN\d+|V[BC]?\d+|FX\d+|JN|JET\w+|NN\d*|MF|RF|MN|RN|FGL|FleetFix|RQR|M2|RA|RB|MA|MB|LGL|S\d+',code):
   add(path,'Review/'+code+'.md')
 for label,where in [('FX06','pair04'),('FX06','pair06'),('FX16','results/next02'),('FX18','review02'),('FX19','real01'),('FX20','seq4'),('FX21',''),('FX17','next04'),('FX03','reports/Nora3'),('FX03','reports/removed'),('FX03','reports/removed4'),('FX03','reports/fogfly2'),('FX03','reports/fogflight_final')]:
  folder=J/label/where
  if folder.is_dir():
   for src in sorted(folder.iterdir()):
    if src.is_file() and src.suffix in ('.csv','.md','.json'):add(src,src.relative_to(J))
 for label in ['FX03','FX04','FX06','FX09','FX12','FX16','FX17','FX18','FX19','FX20','FX21']:
  for src in sorted((J/label).glob('*.py')):add(src,src.relative_to(J))
 subset(J/'FX04','FX04','timing.json evidence/events.json evidence/faults.json evidence/ledger.csv evidence/source.json evidence/summary.json')
 subset(J/'ON10','ON10','arms.csv vs210B.csv')
 subset(J/'FX09','FX09','result.json')
 subset(J/'FX16','FX16','verified-next02.log')
 subset(J/'FX17','FX17','next04.log')
 for sub in ['candidate','roofB','roofM03stable','lakeexit']:
  subset(J/'FX12'/sub,'FX12/'+sub,'frames.csv')
 for kind in ['gate','grid']:
  subset(A/'quad-check'/kind,'Shadows/'+kind,'scores.csv blocks.csv')
 subset(A,'Track','hills.csv pulse-summary.csv cbd-mask.csv cbd-sky.csv cbd-flags.csv')
 for name in ('cbd-total.csv','cbd-delta.csv'):
  if (A/name).exists():add(A/name,'Track/'+name)
 for p in sorted((A/'coupling').glob('*/*.csv')):add(p,p.relative_to(A))
 for s in ['runtime217','final']:
  p=A/'modules'/s
  if p.exists():subset(p,'Modules/'+s,'Processes.csv Photos.csv Summary.csv')
 for src in (A/'fleetfix').glob('secondc-*.log'):
  assert 'test result: ok. 165 passed' in src.read_text()
  add(src,'Fleet/'+src.name)
 subset(A/'fleetfix','Fleet','switch-normal.log switch-missing.log')
 for root in (A/'fleetfix'/'switch-normal',A/'fleetfix'/'switch-missing'):
  save_csv(dest/'Fleet'/(root.name+'.csv'),[dict(frame=f.name,size=f.stat().st_size,sha256=digest(f)) for f in sorted(root.glob('*.bgra'))])
 print('Review and tables:',sum(f.is_file() for f in dest.rglob('*')))
def raw():
 index=[]
 for group,root in [('Run',A/'run'),('Nora',A/'nora'),('Flight',J/'FX03'/'runs')]:
  for ok in sorted(root.glob('*/ok')):
   folder=ok.parent
   inputs=folder/('run.json' if group=='Nora' else 'inputs.json')
   assert inputs.is_file()
   files=[f for f in sorted(folder.rglob('*.csv')) if f.is_file()]
   assert files
   if group=='Flight' or (group=='Nora' and '-time-nf' in folder.name):
    files.extend(sorted(folder.rglob('log')))
   for f in [inputs,ok]+files:
    key=Path('Raw')/group/f.relative_to(root)
    add(f,key)
    index.append(dict(source=str(f.relative_to(D)),copy=str(key),bytes=f.stat().st_size,sha256=digest(f)))
 save_csv(dest/'Data.csv',index)
 print('Telemetry',len(index))
def source():
 for f in sorted(K.rglob('*')):
  if f.is_file() and f.suffix in ('.py','.sh','.rs','.toml','.lock','.md','.wgsl','.diff','.metal','.spv') and not any(k in f.parts for k in ('target','.git','__pycache__')):
   add(f,'Scripts/'+str(f.relative_to(K)))
 for exp in sorted((A/'proof').glob('*/patch.diff')):
  add(exp,'Changes/'+exp.parent.name+'.diff')
 for variant in ('AA','M03stable','MixS11','MixRB','MixRA','MixMB','MixMA','MixMAsky','MixG1split','MixG1reuse','MixFGLlazy','MixM2'):
  for metal in sorted((A/'proof'/variant).glob('*.metal')):add(metal,'Programs/'+variant+'/'+metal.name)
 add(K.parents[1]/'Architecture/RenderOptimizations.md','Baseline/RenderOptimizations.md')
 for sub in ['shaders','src/apple']:
  p=Path('graphics')/sub
  old=P/'src217'/p
  middle=A/'proof/M03stable/src'/p
  newer=A/'proof/MixS11/src'/p
  delta=[]
  for f in sorted(middle.rglob('*')):
   if f.is_file():
    k=f.relative_to(middle)
    assert digest(old/k)==digest(A/'frozen'/p/k),k
    if digest(f)!=digest(old/k):delta.append(str(k))
    if sub=='shaders':
     add(old/k,'Source217/graphics/shaders/'+str(k))
     if str(k) in delta:add(f,'WGSL/M03stable/'+str(k))
     if digest(f)!=digest(newer/k):add(newer/k,'WGSL/MixS11/'+str(k))
  assert delta==(['scene.wgsl'] if sub=='shaders' else []),delta
 for f in sorted((A/'lab/graphics/src/apple').rglob('*')):
  if f.is_file() and f.suffix in ('.rs','.wgsl','.metal'):
   key=f.relative_to(A/'lab')
   orig=P/'src217'/key
   if not orig.exists() or digest(orig)!=digest(f):add(f,Path('HostLab')/key)
 for f in sorted((A/'fleetfix/secondc/graphics/src/apple').rglob('*.rs')):
  key=f.relative_to(A/'fleetfix/secondc')
  if not (P/'src217'/key).exists() or digest(P/'src217'/key)!=digest(f):add(f,Path('Fleet/secondc')/key)
 for key in ['graphics/src/apple/route/nora.rs','graphics/src/apple/route.rs','graphics/src/apple/trial.rs','graphics/src/apple/render.rs','graphics/src/apple/frame.rs','graphics/src/world/lighting/period.rs','graphics/src/apple/scene.rs','graphics/src/apple/trace.rs','graphics/src/apple/mod.rs','platform/Apple/duo-nora.py','graphics/src/world.rs','graphics/external_aircraft.rs','graphics/src/session.rs','crates/sky-aero/src/propulsion.rs']:
  add(P/'src217'/key,'Source217/'+key)
 rows=[]
 for path in sorted((A/'proof').glob('*/*.metal')):
  rows.append(dict(program=path.parent.name,library=path.name,sha256=digest(path),file=str(path.relative_to(D))))
 save_csv(dest/'Libraries.csv',rows)
 for drv in ('replay','replay3','replay4','replay5','replay6'):
  assert (A/drv).is_file()
 save_csv(dest/'Runners.csv',[dict(exe=f.name,bytes=f.stat().st_size,sha256=digest(f)) for f in sorted(A.glob('replay*')) if f.is_file() and f.suffix==''])
 print('Source and candidate fingerprints',len(rows))
def seal():
 assert all((R/n).is_file() for n in ('Report.md','Windows.html','Nora-217.zip','SkyArc-Mac-217.zip','Build/Readback.csv','Evidence/Data.csv','Evidence/Libraries.csv','Evidence/Dispatch.csv','Duo/Holdout/Windows.csv'))
 for text in (R/'Release-217.sha256').read_text().splitlines():
  h,name=text.split(maxsplit=1)
  assert digest(R/name)==h
 for f in sorted(R.rglob('*')):
  if f.is_file() and f.suffix in ('.txt','.md','.csv','.json','.log','.py','.rs','.sh','.diff','.wgsl','.metal'):
   private=r'-----BEGIN '+r'(?:[A-Z0-9]+ )*'+r'PRIVATE KEY-----'
   assert not re.search((r'00008160-[A-Fa-f0-9]{16}|'+private).encode(),f.read_bytes()),f
 paths=sorted(f for f in R.rglob('*') if f.is_file() and f!=R/'SHA256SUMS' and f.name!='.DS_Store')
 assert not any(f.is_symlink() for f in paths)
 (R/'SHA256SUMS').write_text(''.join(digest(f)+'  '+str(f.relative_to(R))+'\n' for f in paths))
 for line in (R/'SHA256SUMS').read_text().splitlines():
  h,s=line.split('  ',1)
  assert digest(R/s)==h,s
 print(len(paths),'verified',digest(R/'SHA256SUMS'))
if __name__=='__main__':
 for job in sys.argv[1:]:{'tables':tables,'raw':raw,'source':source,'seal':seal}[job]()
