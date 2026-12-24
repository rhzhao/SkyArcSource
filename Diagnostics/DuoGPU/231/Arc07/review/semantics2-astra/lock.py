from pathlib import Path
import hashlib, json, shutil, subprocess, sys
R=Path(__file__).resolve().parent
D=R.parents[1]
F=D.parents[1]/'228/F406/work/f230/graphics/src/apple'
files={D/p for p in ['BRIEF.md','plan.md','review/semantics-first.md','review/semantics-astra/report.md','review/semantics-astra/audit.py','jobs/E2/routes/report.md','jobs/E2/routes/gate_probe.py','jobs/E2/routes/wall.py','jobs/E2/routes/wall.json','jobs/E2/routes/wall27.csv']}
files.update(F/x for x in ('scene.rs','frame.rs','trace.rs','pipeline.rs','inputs.rs'))
files.update(D/'jobs/A1'/x for x in ('routes.csv','policy.py'))
files.update(D/'jobs/B2/ability'/x for x in ('routes.csv','pages.csv'))
for j in ['A3','C1']:
    base=D/'jobs'/j
    files.update(p for p in base.iterdir() if p.is_file())
    files.update(p for p in (base/'tmp').glob('*.metal'))
    rep=base/'reply'
    files.update(p for p in rep.rglob('*') if p.is_file())
    for manifest in ['inputs.sha256','code.sha256','outputs.sha256']:
        for line in (rep/manifest).read_text().splitlines():
            hs,name=line.split('  ',1)
            path=rep/name
            assert hashlib.sha256(path.read_bytes()).hexdigest()==hs,path
            files.add(path)
f=R/'input-lock.sha256'
data=''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p}\n' for p in sorted(files))
if f.exists():
    assert f.read_text()==data, 'frozen inputs changed'
else:
    f.write_text(data)
    for j in ['A3','C1']:
        shutil.copytree(D/'jobs'/j/'reply',R/'frozen'/j)
print('inputs',len(files),'unique file SHA256',hashlib.sha256(data.encode()).hexdigest())
