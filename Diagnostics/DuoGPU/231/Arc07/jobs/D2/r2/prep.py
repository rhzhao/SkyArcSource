"""Independent cut from the frozen 230 sources (not D1's 225 copy), pin inputs, compile. Writes only in r2."""
import hashlib, json, os, re, subprocess
from pathlib import Path
H=Path(__file__).resolve().parent; os.chdir(H)
assert str(H)=='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D2/r2'
O=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406'); G=O/'work/f230/graphics'; os.environ['TMPDIR']=str(H/'tmp')
def sl(s,a,b): i=s.index(a); return s[i:s.index(b,i)]
rel=['world/kovik','world','apple/scene','world/survey','apple/route','apple/route/nora']
k,w,s,u,r,n=[(G/'src'/(p+'.rs')).read_text()for p in rel]
layers=re.findall(r'district!\("(atlas\d+)", "(\d+)"\)',k); assert len(layers)==8
packs=[G/'assets'/a/(b+'.z')for a,b in layers]
code='use std::{io::{BufRead,BufReader,Read},ops::Range};\nuse bytemuck::{Pod,Zeroable};\nuse glam::{Vec3,Vec4,Quat,Mat4};\nuse flate2::read::ZlibDecoder;\n'
code+=sl(w,'#[repr(C)]\n#[derive(Pod, Zeroable, Clone, Copy)]\npub struct Vertex','#[derive(Default)]\npub struct Mesh')
code+='#[derive(Default)]\npub struct Mesh {vertices: Vec<Vertex>, indices: Vec<u32>, tiles: Vec<Tile>, scenery:Vec<Tile>, casters:Range<u32>}\nimpl Mesh {\n'
code+=sl(w,'    fn cluster(&mut self, first: usize)','    fn landmarks(')+'}\n'+sl(u,'#[repr(C)]','fn static_dry(')+sl(k,"struct Pack<'a>",'pub(super) fn port_clear')+sl(k,'fn flush(batch:','    let m = scene;')
code+='''    let _=city.slab::<[f32;12]>();
    let _=city.slab::<[f32;4]>();
    let _=city.slab::<[f32;9]>();
    assert!(city.done());
}
'''+sl(r,'#[derive(Clone, Copy)]\npub struct Pose','fn smooth(')+sl(n,'pub const LEAD:','#[test]')+sl(n,'type Knot =','pub fn fly(')+sl(s,'fn planes(','fn send(')
code+='const PACKS: [&str;8] = '+json.dumps([str(p)for p in packs])+';\n'
(H/'src230.rs').write_text(code)
# The original main-view statements and helper, compiled against a recording encoder.
sub=sl(s,"fn subset<'a>(",'// Same uniforms, material functions')
tests=sl(s,'        let visible = |sides:','        let proxy = if quad')
(H/'scene230.rs').write_text(sub+'''
/// A main-view district selection, original closures, returns emitted ranges per page.
fn original(s:&PoseView,pages:&[Geometry],e:&Encoder){
    let clip=s.clip; let eye=s.eye; let absolute=s.p+eye; let cutoff=f32::INFINITY; let detail=1.0;
'''+tests+'''
    for m in pages { subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail)); }
}
''')
prior=H.parent/'draws-all.csv'
pins=[G/'src'/(p+'.rs')for p in rel]+[G/'src/apple/geometry.rs',G/'src/apple/bench219/F/daylight.metal',G/'src/apple/bench219/F/clear_dusk.metal']+packs+[prior,O/'jobs/D1/parent.csv',H.parents[2]/'maclab/round2.md',H.parents[2]/'maclab/fmobile01/observed.csv',H.parents[2]/'tools/metalhost/test.rs']
(H/'inputs.sha256').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p}\n'for p in pins))
tool=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust'); bld=tool/'target/release/build'
a=[tool/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc','--edition=2021','-O','oracle.rs','-o','oracle']
for x,h in {'glam':'a9b74585eb23c0a3','flate2':'21e91b89807056fe','bytemuck':'65172d6a0498580e'}.items(): a+=['--extern',f'{x}={bld/x/h/"out"/("lib"+x+"-"+h+".rlib")}']
for x in('bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if'):
    for d in sorted((bld/x).glob('*/out')): a+=['-L','dependency='+str(d)]
subprocess.run(a,check=True)
