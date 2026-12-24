"""Keep the original 217 program, disambiguate std::env! and observe late Nora frames."""
from pathlib import Path
import json,hashlib,os
p=Path(os.environ['D'])/'stock/hostbound'
snap=json.loads((p.parent/'bound-edits.json').read_text())
def edit(name,old,new,n,expected):
 f=p/'bench/render025'/name
 s=f.read_bytes()
 assert hashlib.sha256(s).hexdigest()==expected
 assert s.count(old)==n
 updated=s.replace(old,new)
 f.write_bytes(updated)
 print(name,expected,hashlib.sha256(updated).hexdigest(),flush=True)
edit('replay.rs',b'env!("OUT_DIR")',b'std::env!("OUT_DIR")',4,snap['FX08']['changes']['bench/render025/replay.rs'][1])
edit('nora.rs',b'(424..=559)',b'(424..=629)',1,hashlib.sha256((Path(__file__).parent/'nora.rs').read_bytes()).hexdigest())
