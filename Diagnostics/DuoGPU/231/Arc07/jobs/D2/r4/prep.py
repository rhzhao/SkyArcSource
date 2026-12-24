"""Pin inputs and compile track.rs. Writes only in r4."""
import hashlib,os,re,subprocess
from pathlib import Path
H=Path(__file__).resolve().parent;os.chdir(H);D2=H.parent;D=H.parents[2];os.environ['TMPDIR']=str(H/'tmp')
assert H.parts[-3:]==('jobs','D2','r4')
pins=[D/'maclab/round4.md',D2/'half/shared.rs',D2/'r2/views.csv',D/'jobs/D3/r2/expected_f.csv',D/'jobs/D1/r3/proof/layers.csv',D/'jobs/D1/r3/proof/old_events.csv']
pins+=[Path(x)for x in re.findall(r'"(/Volumes[^"]+\.z)"',(D2/'half/shared.rs').read_text())]
tag=lambda p:str(p).replace(str(D),'D').replace(str(D.parents[1]),'DuoGPU')
(H/'inputs.sha256').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {tag(p)}\n'for p in pins))
tool=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust');bld=tool/'target/release/build'
a=[tool/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc','--edition=2024','-O','track.rs','-o','track']
for x,h in {'glam':'a9b74585eb23c0a3','flate2':'21e91b89807056fe','bytemuck':'65172d6a0498580e'}.items():a+=['--extern',f'{x}={bld/x/h/"out"/("lib"+x+"-"+h+".rlib")}']
for x in('bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if'):
    for d in sorted((bld/x).glob('*/out')):a+=['-L','dependency='+str(d)]
subprocess.run(a,check=True)
