"""Light CPU and static checks only. No cargo, Metal build, GPU or device."""
import difflib
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zlib

import patch

D = patch.BASE
J = patch.HERE.resolve()
B = D / 'baseline/src218'
A = B / patch.APPLE
RUST = Path((B / '.local/rust-home').read_text().strip()) / 'rustup/toolchains/stable-aarch64-apple-darwin/bin'


def load(name, folder):
    spec = importlib.util.spec_from_file_location(name, folder / 'patch.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def reject(fn):
    try:
        fn()
    except ValueError as e:
        print('rejected:', e)
    else:
        raise AssertionError('failed to reject')


def verify_staging(out, src, edits):
    # No writes in the shared D/work. Mirror the path rules under our own
    # temporary directory, using only the files needed for this unit test.
    private = out/'boundary'
    demo = private/'work'/'scratch'
    apple = demo/patch.APPLE
    apple.mkdir(parents=True)
    for name in (*edits, 'render.rs'):
        (apple/name).write_text(src[name])
    for f in [D/'baseline/A1.sha256', *((D/'baseline/A1').glob('*.metal')),
              A/'scene.rs',A/'pipeline.rs']:
        dest = private/f.relative_to(D)
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(f.read_bytes())
    try:
        patch.BASE = private
        link = private/'work'/'linked'
        link.symlink_to(demo, target_is_directory=True)
        reject(lambda:patch.apply(link))
        patch.apply(demo)
        reject(lambda:patch.apply(demo))
        patch.apply_adapter(demo)
        for name, changed in edits.items():
            assert (apple/name).read_text() == changed
        reject(lambda:patch.apply_adapter(demo))
        os.link(apple/'scene.rs', private/'hard')
        reject(lambda:patch._target(demo))
    finally:
        patch.BASE = D
    diff=[]
    for name, data in {**edits, **{n:(J/n).read_text() for n in patch.SOURCES}}.items():
        old=src.get(name,'')
        if not old: assert name in patch.SOURCES
        rel=str(patch.APPLE/name)
        diff.extend(difflib.unified_diff(old.splitlines(True), data.splitlines(True),
                                       fromfile='a/'+rel if old else '/dev/null',tofile='b/'+rel))
    (out/'minimal.patch').write_text(''.join(diff))
    print('private staging, duplicate/link checks, per-file overlay and minimal.patch OK')


def verify():
    assert __debug__ and sys.dont_write_bytecode
    os.environ['TMPDIR'] = str(J / 'tmp')
    out = Path(tempfile.mkdtemp(prefix='check-', dir=J / 'tmp'))
    print('artifacts:', out)
    for label, expected in [('218', '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'),
                            ('A1', '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513')]:
        file = D / 'baseline' / (label + '.sha256')
        assert hashlib.sha256(file.read_bytes()).hexdigest() == expected
        if label == 'A1':
            for line in file.read_text().splitlines():
                sha, name = line.split()
                src = (D / 'baseline/A1' / name).read_bytes()
                assert hashlib.sha256(src).hexdigest() == sha
                if name != 'post.metal':
                    for vs in [b'ridge_vs(', b'land_vs(', b'facade_vs(']:
                        assert vs in src
            print('A1 seven frozen files match')
    print('MSL pinned graph:', patch.audit_shaders())
    hardware = (D/'baseline/A1/hardware.metal').read_text()
    reject(lambda:patch._coverage(hardware.replace('return ridge_fsOutput', 'metal::discard_fragment(); return ridge_fsOutput',1)))
    reject(lambda:patch._coverage(hardware.replace('struct facade_fsOutput {', 'struct facade_fsOutput { float z [[depth(any)]];',1)))
    at=hardware.index(') {',hardware.index('metal::float4 hills('))+3
    reject(lambda:patch._coverage(hardware[:at]+'metal::discard_fragment();'+hardware[at:]))
    manifest=(D/'baseline/218.sha256').read_text()
    for file in [A/n for n in ('geometry.rs','inputs.rs','scene.rs','pipeline.rs','render.rs')]+[
        B/'crates/sky-world/src/kovik.rs',B/'graphics/assets/atlas148/grade.f32',
        B/'graphics/src/world.rs',B/'graphics/src/world/kovik.rs',B/'graphics/src/world/survey.rs']:
        assert hashlib.sha256(file.read_bytes()).hexdigest()+'  '+str(file.relative_to(B)) in manifest
    print('218 touched source/fixture hashes OK')
    partners=[J.parent/'V1/patch.py',J.parent/'V1/v219.rs',J.parent/'V1/c04b219.rs',
              J.parent/'C04/src/c04b219.rs',J.parent/'V3/patch.py',J.parent/'V3/indirect.rs',
              J.parent/'V3/v3.rs',J.parent/'V3/v3_vb.rs',J.parent/'V3/v3_core.rs',
              D/'jobs/02/R2/G1/patch.py',*(D/('jobs/01/R2/'+x+'/patch.py') for x in ('I1','I2','C03'))]
    inputs={f:hashlib.sha256(f.read_bytes()).hexdigest() for f in partners}
    assert inputs[partners[2]]==inputs[partners[3]]
    v1 = load('v1_patch', J.parent / 'V1')
    v3 = load('v3_patch', J.parent / 'V3')
    c03 = load('c03_patch', D / 'jobs/01/R2/C03')
    i2 = load('i2_patch', D / 'jobs/01/R2/I2')
    files = ['mod.rs','geometry.rs','scene.rs','pipeline.rs','render.rs']
    src = {n: (A/n).read_text() for n in files}
    src['render.rs'] = i2.render(src['render.rs'])
    i1=load('i1_patch',D/'jobs/01/R2/I1')
    for name in ('render.rs','mod.rs'):
        src[name]=i1.transform(name,src[name])
    src['geometry.rs'], src['scene.rs'] = v1.transform(src['geometry.rs'],src['scene.rs'])
    for file, a, b in c03._edits():
        n = Path(file).name
        if n in src:
            src[n] = patch._one(src[n], a, b)
    src['v219.rs']=(J.parent/'V1/v219.rs').read_text()
    src['trial.rs']=i2.trial((A/'trial.rs').read_text())
    g1=load('g1_patch',D/'jobs/02/R2/G1')
    for name,_,_ in g1.host_edits():
        if name not in src:
            src[name]=(A/name).read_text()
    def adapter(s):
        return patch._adapter(*(s[n] for n in files),s['v219.rs'])
    assert 'hiz_depth219' in adapter(src)['pipeline.rs']
    src=g1.host_sources(src)
    edits = adapter(src)
    assert edits['scene.rs'].endswith(src['scene.rs'].split('impl Scene {\n',1)[1])
    reject(lambda: adapter({**src, **edits}))
    reject(lambda: adapter({**src, 'geometry.rs':src['geometry.rs'].replace('pub facade: bool,','')}))
    reject(lambda: adapter({**src, 'scene.rs':src['scene.rs'].replace('0..m.cut','1..m.cut')}))
    reject(lambda: adapter({**src, 'scene.rs':src['scene.rs'].replace('GreaterEqual','Greater')}))
    reject(lambda: patch._target(B))
    reject(lambda: patch._target(J))
    reject(lambda: adapter({**src,'pipeline.rs':src['pipeline.rs'].replace('if !fs.is_empty() {','if true {')}))
    assert 'pipe("land_vs", "")' in edits['pipeline.rs']
    assert 'pipe("ridge_vs", "")' in edits['pipeline.rs']
    assert edits['geometry.rs'].index('let generation219') < edits['geometry.rs'].index('let hiz_solid219')
    verify_staging(out,src,edits)
    src.update(edits)
    merged_pipeline=v3.pipeline(src['pipeline.rs'])
    assert 'hiz_depth219' in merged_pipeline and 'v3_depth' in merged_pipeline
    merged = v3.hooks(src['mod.rs'],src['scene.rs'],src['render.rs'],True)
    assert merged['scene.rs'].count('self.hiz_observe219(')==1
    assert merged['scene.rs'].count('let e = pass("Survey and flight"')==1
    merged['v219.rs'],merged['scene.rs']=v3.tap(src['v219.rs'],merged['scene.rs'])
    assert 'hiz_veto219' in merged['v219.rs']
    v3geo, addons = v3.vb_sources(v3.draw_tap(src['geometry.rs']),
        {n: (J.parent/'V3'/n).read_text() for n in ('v3.rs','v3_core.rs')})
    assert 'fn hiz_query219' in v3geo and 'fn v3_indirect' in v3geo
    assert 'hiz219::Observer' in addons['v3.rs']
    print('in-memory I2.render, I1, V1.transform, C03 edits, G1.host_sources, V2, V3.hooks(vb=True), V3.vb_sources OK')
    for name, data in {**src,**merged,'pipeline.rs':merged_pipeline,'geometry.rs':v3geo}.items():
        (out/name).write_text(data)
        subprocess.run([RUST/'rustfmt','--edition','2021','--config','skip_children=true',
                        '--emit','stdout',out/name],check=True,stdout=subprocess.DEVNULL)
    shader = (J/'hiz219.metal').read_text()
    assert shader.count('kernel void ') == 2
    assert shader.count('{') == shader.count('}') and shader.count('(') == shader.count(')')
    assert 'blocker > target + vh_bias(blocker)' in shader and 'access::read' in shader
    assert not any(s in shader for s in ['indirect','discard_fragment','access::write','atomic_'])
    assert 'r.w < layer.y' in shader and 'r.z < layer.x' in shader
    print('MSL structural checks only')
    for name in patch.SOURCES:
        (out/name).write_bytes((J/name).read_bytes())
    rust = src['scene.rs']
    subset = rust[rust.index("fn subset<'a>"):rust.index('// Same uniforms, material functions')]
    method = rust[rust.index('    #[allow(clippy::too_many_arguments)]\n    fn hiz_observe219'):rust.index('    #[cfg(target_os = "ios")]',rust.index('    fn hiz_observe219'))]
    # Type-check the exact injected methods and encoder against already-built
    # dependency metadata. The surrounding app is represented by declarations.
    check = '''#![allow(dead_code,unused)]
use metal::*;
extern crate self as sky_world;
#[path="__KOVIK__"] pub mod kovik;
mod lab218 {#[derive(PartialEq)] pub enum Arm{VO} pub fn arm()->Arm{Arm::VO}
pub fn lib_origin(_:u8)->&'static str{"A"} pub fn lib_sha(_:u8)->&'static str{""}
pub fn lib_note(_:u8)->&'static str{""} pub fn partial()->&'static str{""}
pub struct Stats{pub library:u8}}
mod frame {pub struct Uniforms {pub vp:[f32;16],pub origin:[f32;4],pub size:[f32;4]}}
mod pipeline {
    use metal::*;
    pub const COLOR:MTLPixelFormat=MTLPixelFormat::BGRA8Unorm_sRGB;
    pub const DEPTH:MTLPixelFormat=MTLPixelFormat::Depth32Float;
    type Pipe=RenderPipelineState;
    pub struct Programs {pub(super) hiz_depth219:Option<Result<(Pipe,Pipe),String>>}
    pub fn build(rt:bool,pipe: impl Fn(&str,&str)->Result<Pipe,String>)->Programs {
        Programs{
''' + patch.DEPTH_PSOS + '''
        }
    }
}
mod render {
    use metal::*;
    pub fn shared(_: &DeviceRef,_:u64)->Result<Buffer,String>{unimplemented!()}
    pub fn buffer(_: &DeviceRef,_:&[u8])->Option<Buffer>{unimplemented!()}
    pub fn texture(_: &DeviceRef,_:[u32;2],_:MTLPixelFormat,_:bool)->Option<Texture>{unimplemented!()}
}
mod hiz219;
mod geo_stub {
    use metal::*; use std::ops::Range;
    use glam::Vec3;
    pub const DETAIL:f32=6400.;
    pub const SLOTS:usize=168;
    pub struct Tile {pub center:Vec3, pub id:usize, pub far:Range<u32>}
    pub struct Vertex {pub p:[f32;3],pub part:f32,pub paint:[f32;4]}
    pub struct Mesh {pub indices:Vec<u32>,pub vertices:Vec<Vertex>}
    struct Page;
    impl Page {fn hiz_veto219(&self)->impl Iterator<Item=Range<u32>>{std::iter::empty()}}
    pub struct Geometry {pub facade:bool,pub scenery:Vec<Tile>,pub tiles:Vec<Tile>,pub cut:u32,pub len:u32,hiz_solid219:super::hiz219::Targets219}
    impl Geometry {
        pub fn draw(&self,e:&RenderCommandEncoderRef, ix:Range<u32>) {}
        pub(super) fn generation219(&self)->u64{7}
        pub(super) fn index_bytes219(&self)->u32{4}
        pub(super) fn cuts219(&self)->Option<()>{Some(())}
        fn mask(m: &Mesh, facade: bool,generation219:u64,cuts219:Option<Page>)->super::hiz219::Targets219 {
''' + patch.MASK + '''
          hiz_solid219
        }
''' + patch.QUERY + '''
    }
}
mod scene_stub {
    use super::{*,geo_stub as geometry,geo_stub::{Tile,Geometry},frame::Uniforms,pipeline::Programs};
    use std::ops::Range;
    use glam::Vec3;
    type Encoder = RenderCommandEncoderRef;
    struct Targets {size:[u32;2],mirror:Texture}
    struct Stream {active:std::collections::HashMap<usize,Geometry>}
    struct Inputs;
    impl Inputs {fn bind(&self,e:&Encoder){}}
    fn send(e:&Encoder,u:&Uniforms){}
    struct Scene {stream:Stream,land:Geometry,opaque:DepthStencilState,city:Vec<Geometry>,
                  experiment218:lab218::Stats,inputs:Inputs}
''' + subset + '''
    impl Scene {
        fn bind(&self,e:&Encoder,u:&Uniforms,t:&Targets){}
''' + method + '''
    }
}
'''
    kovik=str(B/'crates/sky-world/src/kovik.rs')
    (out/'static.rs').write_text(check.replace('__KOVIK__',kovik))
    dep = next((D/'target').glob('native-*/release/build'))
    cmd = [RUST/'rustc','--edition=2021','--crate-type=lib','--emit=metadata','static.rs']
    for name in ['metal','bytemuck','glam']:
        cmd.extend(['--extern', name+'='+str(sorted((dep/name).glob('*/out/lib*.rmeta'))[0])])
    for p in dep.glob('*/*/out'):
        cmd.extend(['-L','dependency='+str(p)])
    subprocess.run(cmd,cwd=out,check=True)
    print('Rust metadata: V2 renderer + geometry + scene methods with stubs OK')
    subprocess.run([RUST/'rustc','--edition=2021','--test',J/'cpu_test.rs','-o',out/'cpu'],check=True)
    subprocess.run([out/'cpu','--test-threads=1'],check=True)
    packets=['atlas150/01','atlas154/08']
    for name in packets:
        packet=B/'graphics/assets'/(name+'.z')
        digest=hashlib.sha256(packet.read_bytes()).hexdigest()
        assert digest+'  graphics/assets/'+name+'.z' in (D/'baseline/218.sha256').read_text()
        (out/(packet.stem+'.bin')).write_bytes(zlib.decompress(packet.read_bytes()))
    (out/'v219.rs').write_text(src['v219.rs'])
    (out/'c04b219.rs').write_bytes((J.parent/'V1/c04b219.rs').read_bytes())
    (out/'indirect.rs').write_bytes((J.parent/'V3/indirect.rs').read_bytes())
    fixture=(J/'fixture.rs').read_text().replace('__KOVIK__',kovik)
    fixture=patch._one(fixture,'// MASK_BODY',patch.MASK)
    fixture=patch._one(fixture,'// QUERY_METHOD',patch.QUERY)
    (out/'fixture.rs').write_text(fixture)
    subprocess.run([RUST/'rustc','--edition=2021',out/'fixture.rs','-o',out/'fixture'],check=True)
    for name in packets:
        subprocess.run([out/'fixture',Path(name).name+'.bin'],cwd=out,check=True)
    assert all(digest==hashlib.sha256(f.read_bytes()).hexdigest() for f,digest in inputs.items())
    (out/'partners.sha256').write_text(''.join(f'{h}  {p.relative_to(D)}\n' for p,h in inputs.items()))
    print('PASS (CPU only)')


if __name__ == '__main__':
    verify()
