from pathlib import Path
import os,json,patch,difflib,verify
r=Path(os.environ['R'])
old=json.loads((r/'groups.json').read_text())
groups={}
for v,(mod,sub,name) in verify.BUILDS.items():
    modes={m:patch.render(patch.baseline(),m,mod.transform) for m in ('split','on')}
    groups[v]={k:patch.fingerprints(b) for k,b in modes.items()}
    if v!='entry':
        assert groups[v]==old[v]
    else:
        assert groups[v]['split']==old[v]['split']
        assert groups[v]['on']['night.metal']==patch._SHA[4]
        assert all(groups[v]['on'][f]!=old[v]['on'][f] for f in groups[v]['on'] if f!='night.metal')
    diff=""
    for f,raw in modes['split'].items():
        diff+=''.join(difflib.unified_diff(raw.decode().splitlines(True),modes['on'][f].decode().splitlines(True),'a/'+f,'b/'+f))
    if v!='entry': assert diff==(r/name).read_text()
    Path(name).write_text(diff)
p=Path("groups.json")
p.write_text(json.dumps(groups,indent=2,sort_keys=True)+"\n")
q=Path("patch.py")
q.write_text(q.read_text().replace(patch.PIN,patch.sha256(p.read_bytes()).hexdigest()))
