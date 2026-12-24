from pathlib import Path
from hashlib import sha256
import csv,sys,json,re
base=Path(sys.argv[1])
report=Path('report.md').read_text()
for name in ('groups.json','evidence/source.sha256'):
    assert sha256(Path(name).read_bytes()).hexdigest() in report
for owner,count in [('NF6',2),('JF6',2)]:
    for i in range(1,count+1):
        assert '### '+owner+'-R6-0'+str(i) in report
rows=list(csv.reader(Path('impact.csv').open()))
assert len(rows)==28 and all(len(row)==8 for row in rows)
for name in re.findall(r'evidence/[\w.-]+',Path('impact.csv').read_text(),re.ASCII):
    assert Path(name).is_file(),name
assert len(list(Path('evidence').glob('*.json')))==9
for p in Path('evidence').glob('*.json'):
    data=json.loads(p.read_bytes())
    assert data['written'] and not data['package'] and data['schema']==5
    assert '合计 FAIL 0' in p.with_suffix('.log').read_text()
assert '14 passed; 0 failed' in Path('evidence/selector.log').read_text()
assert '2 passed; 0 failed' in Path('evidence/layout.log').read_text()
assert '4 passed; 0 failed' in Path('evidence/oracle.log').read_text()
assert Path('evidence/switch.log').read_text().count('matrix ')==96
assert Path('evidence/negative.log').read_text().count('expected differential rejection:')==3
assert sum(map(int,re.findall(r'(\d+) whole-group negatives',Path('evidence/groups.log').read_text())))==384
assert Path('oracle/air_frame.rs').read_bytes()==(base/'oracle/air_frame.rs').read_bytes()
files=sorted(p for p in Path('.').rglob('*') if p.is_file() and p.parts[0]!='tmp' and p.name!='delivery.sha256')
assert all(not p.is_symlink() for p in files)
msl=[p for p in files if p.suffix=='.metal']
assert len(msl)==45 and all(p.read_bytes()==(base/p).read_bytes() for p in msl)
assert not Path('delivery.sha256').exists()
Path('delivery.sha256').write_text(''.join(sha256(p.read_bytes()).hexdigest()+'  '+str(p)+'\n' for p in files))
print(len(files),'delivery entries')
