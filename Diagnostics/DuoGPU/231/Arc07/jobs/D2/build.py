"""Pin inputs, cut the geometry prefix from D1, compile. Writes only here."""
import hashlib, os, subprocess
from pathlib import Path
here=Path(__file__).resolve().parent; os.chdir(here)
assert str(here)=='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D2'
(here/'tmp').mkdir(exist_ok=True); os.environ['TMPDIR']=str(here/'tmp')
O=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406'); B=O/'work/f230'
src=(O/'jobs/D1/frozen.rs').read_text(); cut=src.index('\nmod reference {')
(here/'geom.rs').write_text(src[:cut]+'\n')
pins=[O/'jobs/D1/frozen.rs']+[B/'graphics/src/apple'/n for n in('v219.rs','c04b219.rs','scene.rs')]+[B/'crates/sky-world/src/kovik.rs']
pins+=[Path(x) for x in __import__('re').findall(r'"(/Volumes[^"]+\.z)"',src)]
pins+=[Path(f'/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b221/images/voProof/{k}/data/v1.frames.csv') for k in('01-VO-d0q1','02-VO-d1q1')]
(here/'inputs.sha256').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p}\n' for p in pins))
tool=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust'); rust=tool/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc'; bld=tool/'target/release/build'
(here/'tmp/sky.rs').write_text(f'#[path="{B}/crates/sky-world/src/kovik.rs"] pub mod kovik;\n')
subprocess.run([rust,'--edition=2021','-O','--crate-type=rlib','--crate-name=sky_world','-Aunexpected_cfgs','-Adead_code','tmp/sky.rs','-o','tmp/libsky_world.rlib'],check=True)
a=[rust,'--edition=2024','-O','-Cdebug-assertions=off','oracle.rs','-o','oracle','--extern','sky_world=tmp/libsky_world.rlib']
for k,h in {'glam':'a9b74585eb23c0a3','flate2':'21e91b89807056fe','bytemuck':'65172d6a0498580e'}.items(): a+=['--extern',f'{k}={bld/k/h/"out"/("lib"+k+"-"+h+".rlib")}']
for n in('bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if'):
    for d in sorted((bld/n).glob('*/out')): a+=['-L','dependency='+str(d)]
subprocess.run(a,check=True)
