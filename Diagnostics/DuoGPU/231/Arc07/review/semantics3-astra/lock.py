"""Check all frozen inputs, verify manifest path sets, and pin any extra source used for the replay."""
import hashlib,pathlib,sys
P=pathlib.Path
R=P(__file__).resolve().parent
D=R.parents[1]; J=D/'jobs'; O=D.parents[1]/'228/F406'; B=O/'work/f230/graphics/src/apple'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
pins={}
def remember(p,exp=None):
    p=p.absolute()
    assert p.is_file(),p
    h=sha(p)
    if exp is not None: assert h==exp,(p,exp,h)
    if p in pins:assert pins[p]==h
    pins[p]=h
for name,expected in [('A3',[38,7,6]),('C1',[35,3,17])]:
    source=J/name/'v3'
    clone=R/'frozen'/name
    claimed=set(); counts=[]
    for mf in ['inputs.sha256','code.sha256','outputs.sha256']:
        m=source/mf
        remember(m)
        claimed.add(m)
        seen=set()
        for line in m.read_text().splitlines():
            h,rel=line.split('  ',1); p=source/rel
            assert p not in seen
            seen.add(p)
            remember(p,h)
            if mf!='inputs.sha256':
                assert p.is_relative_to(source) and p not in claimed
                claimed.add(p)
        counts.append(len(seen))
    assert counts==expected
    disk={x for x in source.rglob('*') if x.is_file()}
    assert claimed==disk,(claimed^disk)
    assert {x.relative_to(clone) for x in clone.rglob('*') if x.is_file()}=={p.relative_to(source) for p in claimed}
    for p in sorted(claimed): remember(clone/p.relative_to(source),pins[p])
    print(name,counts,'local files',len(claimed),'all exact')
for p in [D/'BRIEF.md',D/'plan.md',B/'scene.rs',B/'trace.rs',J/'E2/routes/wall.py',J/'E2/routes/wall.json',J/'A3/reply/verify_readonly.sh',J/'A3/reply/material_semantics_checker.py',J/'A3/reply/wall_counterexamples.py',J/'A3/reply/report.md']:
    remember(p)
for suffix in ('wall_witness.py','handoff.py','all81.csv','input-lock.sha256'):
    remember(D/'review/semantics2-astra'/suffix)
for pattern in ('tmp/*.metal','n02*.diff','n02_hashes.json','wall_27_cases.csv'):
    for folder in [J/'C1',J/'C1/reply']:
        for p in folder.glob(pattern):
            remember(p)
            if p.name!='wall_27_cases.csv' or folder.name=='reply':
                assert pins[p]==pins[J/'C1/v3'/p.relative_to(folder)]
for h,p in (line.split('  ',1) for line in (D/'review/semantics2-astra/input-lock.sha256').read_text().splitlines()):
    if P(p) in pins: assert pins[P(p)]==h,p
data=''.join(f'{pins[p]}  {p}\n' for p in sorted(pins))
lock=R/'input-lock.sha256'
if sys.argv[1:]==['--initialize']:
    with lock.open('x') as f:f.write(data)
assert lock.read_text()==data
print('locked files',len(pins),'sha256 of combined lock',sha(lock))
