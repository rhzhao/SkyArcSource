from pathlib import Path
from quiescent import *
import hashlib
D=Path(__file__).resolve().parents[1]
bin=Path((D/'targetpath').read_text().strip())/'release/sky-apple'
control=os.environ.get("CONTROL")=="1"
if control:bin=D/"target/control/release/sky-apple"
tags=sys.argv[1:]
for tag in tags:
 assert re.fullmatch(r'(Dev|A1)-(day|dusk)-[a-zA-Z0-9]{2,18}',tag),tag
 folder=D/'shots'/tag
 assert not folder.exists()
 rec={'tag':tag,'sha':hashlib.sha256(bin.read_bytes()).hexdigest(),'idle':preclear(5),'start':now()}
 def save():
  (D/'logs'/(tag+'.json')).write_text(json.dumps(rec,indent=2))
 save()
 print(tag,rec['start'],flush=True)
 with (D/'logs'/(tag+'.log')).open('xb') as f:
  p=guarded([str(bin),'--tree-review',tag],D/("control" if control else "work"),dict(os.environ,TREE_OUT=str(folder.parent),RUST_BACKTRACE='1'),f,rec,save)
 rec['exit']=p.returncode;rec['end']=now();save()
 if p.returncode or not (folder/'complete.txt').is_file():
  print((D/'logs'/(tag+'.log')).read_text(errors="replace")[-1800:]);raise SystemExit(1)
 print((folder/'complete.txt').read_text(),flush=True)
