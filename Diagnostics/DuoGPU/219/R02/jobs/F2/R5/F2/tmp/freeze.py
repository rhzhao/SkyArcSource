from pathlib import Path
import os,json,patch,difflib,verify
r=Path(os.environ['R'])
old=json.loads((r/'groups.json').read_text())
groups={}
for v,(mod,sub,name) in verify.BUILDS.items():
    modes={m:patch.render(patch.baseline(),m,mod.transform) for m in ('split','on')}
    groups[v]={k:patch.fingerprints(b) for k,b in modes.items()}
    if v in ('probe','strict','power'):
        assert groups[v]==old[v]
    else:
        assert all(d['night.metal']==patch._SHA[4] for d in groups[v].values())
    diff=""
    for f,raw in modes['split'].items():
        left=raw.decode().splitlines(True)
        right=modes['on'][f].decode().splitlines(True)
        diff+=''.join(difflib.unified_diff(left,right,'a/'+f,'b/'+f))
    Path(name).write_text(diff)
p=Path("groups.json")
p.write_text(json.dumps(groups,indent=2,sort_keys=True)+"\n")
q=Path("patch.py")
q.write_text(q.read_text().replace(patch.PIN,patch.sha256(p.read_bytes()).hexdigest()))
