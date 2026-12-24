"""Mask only the known panic source-path prefixes from these job-local CPU scratch files.
Use the Rust inputs for a new run. The scrubbed files are non-executable archival bytes.
"""
from pathlib import Path
import os,re,stat
J=Path(__file__).resolve().parent
def mask(d):
    assert __debug__ and J.as_posix()=='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D3/r3'
    assert re.fullmatch('(?:cut)?cpu[a-z0-9_]{0,24}',d)
    root=J/d
    assert root.resolve()==root and (root/'model.rs').read_bytes()==(J/('cutcpu' if d.startswith('cut') else 'cpu')/'model.rs').read_bytes()
    p=root/'model'
    assert p.resolve()==p and p.is_file() and p.stat().st_nlink==1
    data=p.read_bytes()
    assert data[:4]==bytes.fromhex('cffaedfe') and len(data)<4000000
    home=os.fsencode(Path.home())
    stamp=b'@RUST_CACHE@'.ljust(len(home),b'_')
    assert len(stamp)==len(home) and len(home)>=12
    if home in data:
        assert data.count(home)==data.count(home+b'/Library/Developer/SkyArc/Rust/cargo/registry/src/')==4
        revised=data.replace(home,stamp)
        assert len(revised)==len(data) and revised.replace(stamp,home)==data
        p.chmod(stat.S_IMODE(p.stat().st_mode)&0o666)
        with p.open('r+b') as f:
            for i in (x.start() for x in re.finditer(re.escape(home),data)):
                f.seek(i)
                assert f.write(stamp)==len(stamp)
        assert p.read_bytes()==revised
    final=p.read_bytes()
    assert not (p.stat().st_mode&0o111) and home not in final and final.count(stamp)==4
if __name__=='__main__':
    for p in sorted(J.glob('*cpu*/model')):
        mask(p.parent.name)
        print(p.relative_to(J),'archival bytes only')
    for p in J.rglob('*'):
        if p.is_file(): assert os.fsencode(Path.home()) not in p.read_bytes(),p.name
