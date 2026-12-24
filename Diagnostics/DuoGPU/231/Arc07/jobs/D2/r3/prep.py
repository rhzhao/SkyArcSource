"""Pin inputs, list device rows, compile. Writes only in r3."""
import csv,hashlib,os,subprocess
from pathlib import Path
H=Path(__file__).resolve().parent;os.chdir(H);D2=H.parent;J=D2.parent;D=J.parent
assert H.parts[-3:]==('jobs','D2','r3')and D.name=='Arc07'
O=D.parents[1]/'228/F406';B=O/'work/f230/graphics'
os.environ['TMPDIR']=str(H/'tmp')
# Frozen readers from earlier rounds, included by relative path and pinned here.
pins=[D2/'half/shared.rs',D2/'half/mask.rs',D2/'r2/w0.rs',D2/'r2/draws.csv',D2/'r2/skip_mask.csv',D2/'r2/views.csv',J/'X1/sample.npz',J/'D1/data/owner-325.le.z',D/'maclab/round3.md',B/'src/apple/scene.rs']
pins+=[D/f'analysis/metal/swept2/{k}.csv'for k in('parts','frames','unknown')]+[D/'analysis/metal/join2/commands.csv',D/'analysis/metal/join2/parts.csv',D/'analysis/metal/join2/encoders.csv']
runs=('02-f','04-half-blocks','09-f','10-trace')
pins+=[D/f'runs/{r}/data/{k}.csv'for r in runs for k in('flight','route218')]
pins+=[Path(x)for x in __import__('re').findall(r'"(/Volumes[^"]+\.z)"',(D2/'half/shared.rs').read_text())]
def tag(p):
    p=str(p)
    for a,b in((str(D),'D'),(str(O),'O')):p=p.replace(a,b)
    return p
(H/'inputs.sha256').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {tag(p)}\n'for p in pins))
with open('device_rows.txt','w')as f:
    for r in runs:
        for i,x in enumerate(csv.DictReader(open(D/f'runs/{r}/data/flight.csv')),1):
            if 7.37<=float(x['t'])<9.7 or 15.2<=float(x['t'])<17.4 or any(abs(float(x['t'])-q)<.05 for q in(5.,14.3,18.3)):f.write(f"{r} {i} {x['t']} {x['x']} {x['y']} {x['z']}\n")
tool=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust');bld=tool/'target/release/build'
a=[tool/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc','--edition=2024','-O','probe.rs','-o','probe']
for x,h in {'glam':'a9b74585eb23c0a3','flate2':'21e91b89807056fe','bytemuck':'65172d6a0498580e'}.items():a+=['--extern',f'{x}={bld/x/h/"out"/("lib"+x+"-"+h+".rlib")}']
for x in('bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if'):
    for d in sorted((bld/x).glob('*/out')):a+=['-L','dependency='+str(d)]
subprocess.run(a,check=True)
