"""Verify delivery, historical input pins, colocated repetitions, and in-report links."""
from pathlib import Path
import os,hashlib,csv,sys,re,zlib
T=Path(__file__).resolve().parent
assert __debug__ and sys.dont_write_bytecode and Path.cwd()==T
R=T.parents[4]
assert T==R/'231/Arc07/jobs/D1/r3'
assert Path(os.environ['TMPDIR']).resolve()==T/'tmp'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def pins(p):
    with p.open()as f:
        for row in f:
            h,name=row.rstrip('\n').split('  ',1)
            assert re.fullmatch('[0-9a-f]{64}',h)
            yield name,h
def records(name):
    return {p.name:sha(p)for p in (T/name).iterdir()if p.is_file()}
def read(name):
    with (T/'proof'/name).open()as f:return list(csv.DictReader(f))
def main():
    manifest=T/'handoff.sha256'
    assert manifest.is_file()
    if manifest.is_file():
        checks=dict(pins(manifest))
        for name,h in checks.items():
            p=(T/name).resolve();assert p.is_relative_to(T)and p.is_file()and sha(p)==h,name
        print('PASS delivery digest entries',len(checks))
    proof=records('proof')
    assert len(proof)==66
    assert all(records(key)==proof for key in ('repeat','confirm'))
    print('PASS 3 runs matching across',len(proof),'records per run')
    saved={}
    for f in sorted((T/'proof').glob('*.sha256')):
        for name,d in pins(f):
            p=(R/name).resolve()
            assert p.is_relative_to(R)and saved.setdefault(p,d)==d
    for p,d in saved.items():assert sha(p)==d,p.name
    print('PASS historical input file digests',len(saved))
    for doc in ('scope.md','report.md','reproduction.md'):
        s=(T/doc).read_text()
        for name in re.findall(r'\]\(([^)]+)\)',s):
            f=(T/name).resolve();assert f.is_relative_to(T)and f.is_file(),name
    names=sorted([p for p in T.iterdir()if p.is_file()]+list((T/'proof').iterdir()))
    for p in names:
        b=p.read_bytes()
        if p.name.endswith('.z'):b=zlib.decompress(b)
        assert not any(t in b for t in [b'/Us'+b'ers/',b'/pri'+b'vate/var/',str(Path.home()).encode()]),p.name
        if p.suffix=='.csv':
            with p.open()as f:
                records_=csv.reader(f);n=len(next(records_));assert all(len(r)==n for r in records_),p.name
    print('PASS links, UTF-8 CSV widths and no personal filesystem roots in delivery')
    main=[r for r in read('candidates.csv')if r['class']=='main'];fc=[r for r in read('candidates.csv')if r['class']=='fc']
    assert [int(t['front_tag'])for t in main]==[32,32,32,-1]
    assert [int(t['front_tag'])for t in fc]==[0,33,46,65,0,0,46,66]
    assert [int(t['front_gap_ulp'])for t in fc]==[9549,1236,2506,4157,6693,13844,2629,7206]
    assert [int(t['front'].split('/')[-1])for t in fc]==[225975,96531,363,50946,225975,202215,438966,138810]
    assert [round(float(t['front_px2']),2)for t in fc]==[38094.18,14.41,406.61,14.45,38094.18,58.35,211.88,945.92]
    assert [round(float(t['front_px2']),3)for t in main]==[1.229,1.624,1.621,99.463]
    assert [int(t['count'])for t in read('roi_witness.csv')]==[2143,279,374,362,2507,102,10,118]
    print('PASS main and FC identifiers, rounded areas, ULP gaps and ROI counts')
if __name__=='__main__':main()
