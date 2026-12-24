import json,os,re,sys,quiescent as q
from pathlib import Path
D=Path(__file__).resolve().parents[1]
exe=re.findall('Executable unittests .*?\\((.*)\\)',(D/'logs/motion-build.log').read_text())[0]
assert exe.startswith(str(D/'target/motion'))
for i in range(1,8):
 dst=D/f'motion-{i}'
 if dst.exists():continue
 dst.mkdir()
 rec={'pre':q.preclear(5)}
 def save(): (dst/'run.json').write_text(json.dumps(rec,indent=2))
 with (dst/'motion.log').open('xb') as f:
  try:p=q.guarded([exe,'--ignored','--exact','apple::review::park_motion','--nocapture','--test-threads=1'],D/'sweep',dict(os.environ,TREE_MOTION_DIR=str(dst),SKYARC_MOBILE_BUDGET='1'),f,rec,save)
  except InterruptedError:continue
 rec['exit']=p.returncode;save();print(dst,rec['samples'],rec['overlap']);print((dst/'motion.log').read_text()[-1150:])
 sys.exit(p.returncode)
raise RuntimeError('Busy')
