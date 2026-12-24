"""Local release checks. No capture or installation. Run inside the serial lock."""
from package_217 import D,K,R,digest
from pathlib import Path
import csv,sys,json,subprocess,re,hashlib,zipfile
def check_archive():
    p=R/'Nora-217.zip'
    with zipfile.ZipFile(p) as z:
        names=[n for n in z.namelist() if not n.endswith('/')]
        assert len(names)==len(set(names))
        for name in names:
            assert not name.startswith('/') and '..' not in Path(name).parts
            origin=R/'Nora'/name.removeprefix('Nora/')
            assert origin.exists() and hashlib.sha256(z.read(name)).hexdigest()==digest(origin),name
        assert len(names)==len([p for p in (R/'Nora').rglob('*') if p.is_file() and p.name!='.DS_Store'])
        print('Nora ZIP',len(names))
    with zipfile.ZipFile(R/'SkyArc-Mac-217.zip') as z:
        assert z.testzip() is None
        print('Mac ZIP CRC',len(z.namelist()))
def check_core():
    for name in ('verify_removals','mirror_strata'):
        before={f:digest(f) for f in (R/'Evidence/Track').glob('*.csv')}
        subprocess.run([sys.executable,'-B',K/(name+'.py')],check=True,stdout=subprocess.DEVNULL)
        assert before=={f:digest(f) for f in before},name
        print(name,'identical')
    subprocess.run([sys.executable,'-B',R/'Nora/check_bundle.py'],check=True)
    files=0
    for row in (R/'Build/src.sha256').read_text().splitlines():
        key,path=row.split(maxsplit=1)
        assert digest(D/'phone217/src217'/path)==key,path
        files+=1
    assert files==742
    print(files,'frozen source files')
    check_archive()
def check_delivery():
    e=R/'Evidence'
    for name in ('window_check','holdout_latency','flight_check'):
        subprocess.run([sys.executable,'-B',e/'Scripts'/(name+'.py')],check=True,stdout=subprocess.DEVNULL)
        print(name,'OK')
    for p in ('Report.md','Nora/Report.md'):
        src=R/p
        links=re.findall(r'\]\(([^)\s]+)\)',src.read_text())
        for key in links:
            if key=='SHA256SUMS':continue
            assert (src.parent/key.split('#')[0]).exists(),(src,key)
        print(p,len(links),'references')
    for p,root,field in [('Data.csv',e,'copy'),('Images.csv',e,'file'),('Index.csv',R/'Duo/Photos','file')]:
        with ((e if p!='Index.csv' else root)/p).open() as f: rows=list(csv.DictReader(f))
        assert len(rows)==len({r[field] for r in rows})
        for r in rows:
            path=root/r[field]
            assert digest(path)==r['sha256'],path
        print(p,len(rows),'unique files')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('asserts required')
    for cmd in sys.argv[1:]:{'core':check_core,'delivery':check_delivery}[cmd]()
