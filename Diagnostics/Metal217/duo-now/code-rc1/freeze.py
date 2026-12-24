from pathlib import Path
import hashlib,os,sys,collections,subprocess,json
D=Path(os.environ['D']);p=D/'duo-now'; r=p/'src218'
def digest(x):return hashlib.sha256(x.read_bytes()).hexdigest()
def snapshot(r):
 return {str(x.relative_to(r)):digest(x) for x in sorted(r.rglob('*')) if x.is_file()}
m=p/(sys.argv[1]+'.sha256')
src=snapshot(r)
raw=''.join(f'{v}  {k}\n' for k,v in src.items())
if len(sys.argv)==2:
 old={x.split('  ',1)[1]:x[:64] for x in (Path(os.environ['O'])/'phone217/src.sha256').read_text().splitlines()}
 diff={k for k in src.keys()|old.keys() if src.get(k)!=old.get(k)}
 print('changed files',len(diff), sorted(diff))
 allow={'Cargo.lock','graphics/Cargo.toml','platform/Apple/build-native.sh'}
 allow.update('graphics/src/apple/'+x+'.rs' for x in ('lab218','host','geometry','mod','pipeline','render','scene','trial'))
 allow.update('graphics/src/apple/bench218/'+x+'.metal' for x in ('hardware','daylight','clear_dusk','night','nocturnal'))
 assert diff==allow,(diff-allow,allow-diff)
 with m.open('x') as f:f.write(raw)
 with (p/(sys.argv[1]+'.diff')).open('w') as f:
  for x in sorted(diff):
   if x.endswith('.metal'):continue
   subprocess.run(['diff','-u',D/'frozen'/x if x in old else '/dev/null',r/x],stdout=f)
else:
 assert m.read_text()==raw
 for name in ('hardware','daylight','clear_dusk','night','nocturnal'):
  assert digest(r/'graphics/src/apple/bench218'/(name+'.metal'))==digest(D/'proof/M03stable'/(name+'.metal'))
 for target in ('release','aarch64-apple-ios/release'):
  dirs=list((p/'target').glob('native-*/'+target+'/build/sky-arc*/**/out/hardware.metal'))
  assert dirs,target
  for lib in dirs:
   for a in (D/'proof/AA').glob('*.metal'): assert digest(a)==digest(lib.parent/a.name),(lib,a)
 print(len(src),'frozen files plus identical generated Metal source',flush=True)
