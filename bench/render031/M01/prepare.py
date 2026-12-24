from pathlib import Path
import os,shutil
D=Path(os.environ['D']);k=Path(__file__).resolve().parent
r=D/'meter/graphics/src/apple/ray.rs'
src=(D/'proof/AA/hardware.metal').read_text()
raw=src[src.index('metal::float2 nativeAny('):src.index('metal::float4 material(\n    float index_2,')]
assert raw.count('nativeHit(')==1 and raw.count('reflectedHit(')==1
assert raw in (D/'proof/AA/clear_dusk.metal').read_text()
(r.parent/'meter.metal').write_text((k/'meter.metal').read_text().replace('// NATIVE217',raw))
shutil.copyfile(k/'meter.rs',r.parent/'meter.rs')
anchor='#[cfg(all(test,target_os="macos"))]\n#[path="meter.rs"] mod meter;'
t=(D/'template/graphics/src/apple/ray.rs').read_text()
assert r.read_text() in (t,t+'\n'+anchor+'\n')
r.write_text(t+'\n'+anchor+'\n')
