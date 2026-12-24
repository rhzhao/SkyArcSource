"""Pin inputs, cut shared code verbatim from ../oracle.rs, compile. Writes only in half/."""
import hashlib, os, re, subprocess
from pathlib import Path
H=Path(__file__).resolve().parent; os.chdir(H); D2=H.parent; J=D2.parent
assert str(H)=='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D2/half'
O=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406'); B=O/'work/f230'
os.environ['TMPDIR']=str(H/'tmp')
src=(D2/'oracle.rs').read_text()
def cut(a,b): i=src.index(a); return src[i:src.index(b,i)]
# Geometry decode, route, tile choice, projection and triangle math. No visibility result is reused.
(H/'shared.rs').write_text((D2/'geom.rs').read_text()+cut('const W: usize','// Sample-position slack')+cut('struct View {','struct Work {')+cut('fn project(','/// Classify every')+cut('fn mirror(','// Conservative box'))
snip=(J/'D3/half.rs.txt').read_text(); s231=(J.parent/'work/f231/graphics/src/apple/scene.rs').read_text()
keep=re.findall(r'let keep231 = (.*);',snip); assert keep==['((t.id ^ (t.id >> 3)) & 1) == 0']==re.findall(r'let keep231 = (.*);',s231)
(H/'mask.rs').write_text('fn keep231(t: &Tile) -> bool { '+keep[0]+' }\n')
norm=lambda s:[l.strip() for l in s.splitlines() if l.strip() and not l.strip().startswith('//')]
body=norm(snip[snip.index('let mut city231'):]); body[2]='';a=norm(s231)
base=norm((B/'graphics/src/apple/scene.rs').read_text())
print('fragment lines absent from f231',[l for l in body if l and l not in a])
pins=[J/'D3/half.rs.txt',D2/'oracle.rs',D2/'geom.rs',O/'jobs/D1/tiles.csv',J/'X1/sample.npz',J/'D3/facade.csv',B/'graphics/src/apple/scene.rs']+[J/f'D1/data/owner-{k}.le.z'for k in(325,565,595,601,610)]
pins+=[Path(x)for x in re.findall(r'"(/Volumes[^"]+\.z)"',(D2/'geom.rs').read_text())]
(H/'inputs.sha256').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p}\n'for p in pins))
tool=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust'); bld=tool/'target/release/build'
a=[tool/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc','--edition=2024','-O','half.rs','-o','half']
for k,h in {'glam':'a9b74585eb23c0a3','flate2':'21e91b89807056fe','bytemuck':'65172d6a0498580e'}.items(): a+=['--extern',f'{k}={bld/k/h/"out"/("lib"+k+"-"+h+".rlib")}']
for n in('bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if'):
    for d in sorted((bld/n).glob('*/out')): a+=['-L','dependency='+str(d)]
subprocess.run(a,check=True)
