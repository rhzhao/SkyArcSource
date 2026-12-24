"""CPU standalone, real 221c source text, no application, device, client or measurement."""
import hashlib, os, sys, struct, subprocess, tempfile,zlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import costs, patch
D=patch.D
SRC=D/'packages/dev221c/proof/src'
A=SRC/patch.APPLE
B=D/'baseline/src218'
rust=Path((B/'.local/rust-home').read_text().strip())/'rustup/toolchains/stable-aarch64-apple-darwin/bin'
folder=Path(tempfile.mkdtemp(prefix='mirror-',dir=HERE.parent/'tmp'))
os.environ.update(TMPDIR=str(folder),CLANG_MODULE_CACHE_PATH=str(folder/'clang'))
print('private mirror unit',folder,flush=True)
def read(path):
    data=path.read_bytes()
    print('input',path.name,hashlib.sha256(data).hexdigest())
    return data.decode()
def body(s,a,b):
    x=s.index(a)
    return s[x:s.index(b,x)]
s=read(A/'scene.rs')
f=read(A/'frame.rs')
w=read(SRC/'graphics/src/world.rs')
n=read(A/'route/nora.rs')
p=read(SRC/'graphics/src/world/survey.rs')
assert 'visible(&sides, t) && range(t, 0.18)' in s
assert 'let rev = u.mirror();' in s and 'let sides = planes(Mat4::from_cols_array(&rev.vp));' in s
assert 'DepthCompareFunction' not in s and 'MTLCompareFunction::GreaterEqual' in s
assert 'sky_world::relief::grid()' in read(SRC/'graphics/src/world/lighting.rs')
for name in ('world.rs','world/survey.rs','apple/frame.rs','apple/mirror_crop.rs'):
    assert (B/'graphics/src'/name).read_bytes()==(SRC/'graphics/src'/name).read_bytes()
for lib in ('hardware','daylight','clear_dusk','nocturnal','night'):
    text=read(D/'baseline/A1'/(lib+'.metal'))
    covered=body(text,'vertex covered_vsOutput covered_vs(', 'struct covered_fsOutput')
    assert '1.0, 1.0)' in covered and 'metal::select(rect.xy, rect.zw' in covered
src=read(HERE.parent/'census.rs')
header=src[:src.index('struct District {')]
header=header.replace('mod v3_core;\n#[path = "v219.rs"]\nmod va;', 'mod mirror_parent; mod mirror_crop; mod v3 { pub mod audit; pub mod v1; } use v3::audit;')
header=header.replace('mod world {','''mod world {
    pub const SPAN:f32=sky_world::HALF_EXTENT as f32;
    pub const NODES:usize=sky_world::relief::NODES;
    pub mod survey {
        use super::{Tile,Mesh,Vertex,Range};
'''+body(p,'fn static_dry(', '#[cfg(test)]')+'}\n')
header=header.replace('include!("cluster.rs");',body(w,'    fn cluster(','    fn landmarks(').replace('fn cluster(', 'pub fn cluster('))
header=header.replace("pub struct Mesh {", "pub struct Mesh { pub tiles:Vec<Tile>,")
fixture=read(HERE/'fixture.rs').replace('// ASSEMBLED_MIRROR',body(f,'    pub fn mirror(&self)','\n}\n\n#[cfg(test)]'))
fixture=fixture.replace('// SELECTION',body(s,'        let visible = |sides:','        let proxy = if quad'))
(folder/'flight.rs').write_text('pub const DURATION:f32=21.;\n'+body(n,'type Knot =','pub fn fly(')+body(s,'fn planes(','fn send(')+body(s,'fn mirror_size(','impl Targets {'))
(folder/'fixture.rs').write_text(header+fixture+src[src.index('fn main() {'):])
assert (HERE/'c04mirror219.rs').read_bytes()==(HERE.parent.parent/'C04/src/c04mirror219.rs').read_bytes()
for path in [HERE/'mirror_parent.rs',HERE/'c04mirror219.rs',A/'mirror_crop.rs']:
    (folder/path.name).write_text(read(path))
with (folder/'mirror_parent.rs').open('a') as dst:
    dst.write(read(HERE/'adversarial.rs'))
(folder/'v3').mkdir()
for n in ('audit.rs','v1.rs'):
    (folder/'v3'/n).write_text(read(HERE.parent.parent/'V3/mirror'/n))
build=next((D/'target').glob('native-*/release/build'))
cmd=[rust/'rustc','--edition=2021','-C','opt-level=1','fixture.rs','-o','fixture']
for name in ('glam','sky_world'):
    lib=next((build/name.replace('_','-')).glob('*/out/lib'+name+'-*.rlib'))
    print('host object',lib.name,hashlib.sha256(lib.read_bytes()).hexdigest())
    cmd+=['--extern',f'{name}={lib}']
for directory in build.glob('*/*/out'): cmd+=['-L','dependency='+str(directory)]
if subprocess.run(cmd,cwd=folder).returncode: sys.exit('fixture compile failed')
with subprocess.Popen([folder/'fixture'],cwd=folder,stdin=subprocess.PIPE) as proc:
    try:
        for a,num in costs.LAYERS:
            rel=f'graphics/assets/atlas{a}/{num:02}.z'
            data=(SRC/rel).read_bytes()
            assert data==(B/rel).read_bytes()
            raw=zlib.decompress(data)
            proc.stdin.write(struct.pack('<Q',len(raw)))
            proc.stdin.write(raw)
    finally:proc.stdin.close()
    if proc.wait():sys.exit('fixture failed')
print('CPU mirror-only, no GPU witness, no image or performance conclusion')
