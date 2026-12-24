"""Only local read of pinned labcut and D3/R3 records. All new files under this job."""
import os,sys,csv,struct,json,hashlib,io,re,zlib
from pathlib import Path
from collections import Counter,defaultdict
J=Path(__file__).resolve().parent
if not __debug__ or str(J)!='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D3/r4':
    raise SystemExit("wrong root or disabled checks")
R=J.parent/'r3';R2=J.parent/'r2';D=J.parents[2];M=D/'maclab'
L=D/'work/labcut';A=L/'graphics/src/apple'
TR=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust')
T=TR/'rustup/toolchains/stable-aarch64-apple-darwin/bin'
MTL=TR/'cargo/registry/src/index.crates.io-1949cf8c6b5b557f/metal-0.31.0/src'
DEP=D/'target/native-023b99303e7219b9c894/release/build'
SDK=Path('/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk/System/Library/Frameworks/Metal.framework/Headers')
os.environ.update(TMPDIR=str(J),PYTHONDONTWRITEBYTECODE='1',CARGO_NET_OFFLINE='true')
PIN={'scene.rs':'89b9415cac93ea8994ce8a1132498a83f4a33c283cf23984ce623aadaa9d78e4',
     'review.rs':'4d94ed271e042e09f68fa19d21cca1a9b748f74184397b0395b17ce829f2f466',
     'pipeline.rs':'34f6ef79a82f4db22696fc9fc2c57b7ec72a9dc648fa0d25fee163b65091c873',
     'geometry.rs':'f7f42a2071d7574ecc823dbbbc2f8bc456231610118cd7bf47a84d9bccdf5922',
     'render.rs':'4f44b02bc398f720b3a1c6c6680bb35c5a0f198fb4ab518aad5196d46793208f',
     'v3.rs':'dccc0428c82f11d9677938f9031bf043d262256bd5ca7ed0feee1df6317e9093',
     'bench219/F/daylight.metal':'d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'}
F=PIN['bench219/F/daylight.metal']
W,H=1536,1081
FIRST,END=379401,1497126
OFFSET,N=FIRST*4,END*4
BODY=N-OFFSET
ARMS='OSZZSO'
V=24000048
IV,VC=749304532,4167147352
def sha(b):return hashlib.sha256(b).hexdigest()
def rows(p):
    r=csv.DictReader(io.StringIO(p.read_text()))
    assert r.fieldnames and len(set(r.fieldnames))==len(r.fieldnames)
    ys=list(r)
    assert ys and all(None not in a and None not in a.values() for a in ys)
    return ys
def save(name,s):
    p=J/name
    assert p.resolve().parent==J and not p.is_symlink()
    if isinstance(s,str):s=s.encode()
    if p.exists():assert p.read_bytes()==s,('differs',name)
    else:
        with p.open('xb') as f:f.write(s)
def listed(paths,name):
    save(name,''.join(f'{sha(p.read_bytes())}  {os.path.relpath(p,J)}\n' for p in sorted(set(paths))))
def manifest(m,base):
    out={}
    for line in m.read_text().splitlines():
        h,s=line.split('  ',1);assert len(h)==64
        p=(base/s).resolve();assert p not in out
        out[p]=h
    return out
def table(name,head,data):
    f=io.StringIO();w=csv.writer(f,lineterminator='\n')
    head=head.split(',');w.writerow(head)
    for row in data:
        assert len(row)==len(head)
        w.writerow(row)
    save(name,f.getvalue())
def readback(path):
    q=path.read_bytes();assert len(q)==W*H*4
    return q
def check_inputs():
    for s,h in PIN.items():assert sha((A/s).read_bytes())==h,s
    assert sha((R/'handoff.sha256').read_bytes())=='f7cfe2c74c3c97b08b8ffe877804fbdde33bbd437ad145c9d19d4108597f95c7'
    seen=[]
    for mr,root in [(M/'cut1-lock.sha256',D),(R/'handoff.sha256',R),(J/'scope.sha256',J)]:
        seen.append(mr)
        for p,h in manifest(mr,root).items():
            assert sha(p.read_bytes())==h,p.name
    return [*seen,*[A/n for n in PIN]]
def cmds(path):
    a=[r for r in rows(path) if r['serial']=='490']
    assert all(r['index_bytes']=='4' and r['alternate']=='0' and r['rep']=='1' for r in a)
    return [tuple(int(r[k]) for k in ('page','first_index','end_index')) for r in a]
