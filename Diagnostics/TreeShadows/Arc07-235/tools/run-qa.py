from pathlib import Path
import os,sys,re,json,hashlib
from quiescent import preclear,guarded,now
D=Path(__file__).resolve().parents[1]
tag,stage,period,label,*v=sys.argv[1:]
exe=D/'packages'/tag
name=stage+'-'+period+'-'+label
assert re.fullmatch(r'[a-zA-Z0-9_-]+',name)
folder=D/'shots'/name
assert not folder.exists()
rec={'tag':tag,'stage':stage,'period':period,'sha':hashlib.sha256(exe.read_bytes()).hexdigest(),'idle':preclear(5),'start':now()}
def save():(D/'logs'/(name+'.json')).write_text(json.dumps(rec,indent=2))
save()
print(name,rec['start'],flush=True)
env=dict(os.environ,SHOT_PLAN=str(D/'checks/photo-plan.csv'),SHOT_ROOT=str(folder),SHOT_STAGE=stage,SHOT_PERIOD=period,SHOT_VIEWS=','.join(v),RUST_BACKTRACE='1')
if stage.startswith("raster"):env['SKYARC_RASTER']='1'
with (D/'logs'/(name+'.log')).open('xb') as f:
 p=guarded([str(exe),'shadow235','--ignored','--nocapture','--test-threads=1'],D/tag,env,f,rec,save)
rec['exit']=p.returncode;rec['end']=now();save()
if p.returncode or not (folder/'complete.txt').is_file():
 print((D/'logs'/(name+'.log')).read_text(errors="replace")[-2100:]);raise SystemExit(1)
print((folder/'complete.txt').read_text(),flush=True)
