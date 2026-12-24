"""Light CPU and static checks only. No cargo, Metal build, GPU or device."""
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
    v1 = load('v1_patch', J.parent / 'V1')
    v3 = load('v3_patch', J.parent / 'V3')
    c03 = load('c03_patch', D / 'jobs/01/R1/C03')
    i2 = load('i2_patch', D / 'jobs/01/R1/I2')
    files = ['mod.rs','geometry.rs','scene.rs','pipeline.rs','render.rs']
    src = {n: (A/n).read_text() for n in files}
    src['render.rs'] = i2.render(src['render.rs'])
    src['geometry.rs'], src['scene.rs'] = v1.transform(src['geometry.rs'],src['scene.rs'])
    for file, a, b in c03._edits():
        n = Path(file).name
        if n in src:
            src[n] = patch._one(src[n], a, b)
    def adapter(s):
        return patch._adapter(*(s[n] for n in files))
    edits = adapter(src)
    assert edits['scene.rs'].endswith(src['scene.rs'].split('impl Scene {\n',1)[1])
    reject(lambda: adapter({**src, **edits}))
    reject(lambda: adapter({**src, 'geometry.rs':src['geometry.rs'].replace('pub facade: bool,','')}))
    reject(lambda: adapter({**src, 'scene.rs':src['scene.rs'].replace('0..m.cut','1..m.cut')}))
    reject(lambda: adapter({**src, 'scene.rs':src['scene.rs'].replace('GreaterEqual','Greater')}))
    reject(lambda: patch._target(B))
    reject(lambda: patch._target(J))
    src.update(edits)
    merged = v3.hooks(src['mod.rs'],src['scene.rs'],src['render.rs'],True)
    assert merged['scene.rs'].count('self.hiz_observe219(')==1
    assert merged['scene.rs'].count('let e = pass("Survey and flight"')==1
    v3geo, addons = v3.vb_sources(src['geometry.rs'],
        {n: (J.parent/'V3'/n).read_text() for n in ('v3.rs','v3_core.rs')})
    assert 'fn hiz_query219' in v3geo and 'fn v3_indirect' in v3geo
    assert 'hiz219::Observer' in addons['v3.rs']
    print('in-memory I2.render, V1.transform, C03 edits, V2, V3.hooks(vb=True), V3.vb_sources OK')
    for name, data in {**src,**merged}.items():
        (out/name).write_text(data)
        subprocess.run([RUST/'rustfmt','--edition','2021','--config','skip_children=true',
                        '--emit','stdout',out/name],check=True,stdout=subprocess.DEVNULL)
    shader = (J/'hiz219.metal').read_text()
    assert shader.count('kernel void ') == 2
    assert shader.count('{') == shader.count('}') and shader.count('(') == shader.count(')')
    assert 'blocker > target + vh_bias(blocker)' in shader and 'access::read' in shader
    assert not any(s in shader for s in ['indirect','discard_fragment','access::write','atomic_'])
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
mod lab218 {#[derive(PartialEq)] pub enum Arm{VO} pub fn arm()->Arm{Arm::VO}}
mod frame {pub struct Uniforms {pub vp:[f32;16],pub origin:[f32;4],pub size:[f32;4]}}
mod pipeline {
    use metal::*;
    pub const COLOR:MTLPixelFormat=MTLPixelFormat::BGRA8Unorm_sRGB;
    pub const DEPTH:MTLPixelFormat=MTLPixelFormat::Depth32Float;
    pub struct Programs {pub ridge:RenderPipelineState,pub land:RenderPipelineState}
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
    pub struct Geometry {pub facade:bool,pub scenery:Vec<Tile>,pub tiles:Vec<Tile>,pub cut:u32,hiz_solid219:Vec<bool>}
    impl Geometry {
        pub fn draw(&self,e:&RenderCommandEncoderRef, ix:Range<u32>) {}
        fn mask(m: &Mesh, facade: bool)->Vec<bool> {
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
    struct Scene {stream:Stream,land:Geometry,opaque:DepthStencilState}
''' + subset + '''
    impl Scene {
        fn bind(&self,e:&Encoder,u:&Uniforms,t:&Targets){}
''' + method + '''
    }
}
'''
    (out/'static.rs').write_text(check)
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
    packet=B/'graphics/assets/atlas154/08.z'
    digest=hashlib.sha256(packet.read_bytes()).hexdigest()
    assert digest+'  graphics/assets/atlas154/08.z' in (D/'baseline/218.sha256').read_text()
    (out/'08.bin').write_bytes(zlib.decompress(packet.read_bytes()))
    (out/'v219.rs').write_bytes((J.parent/'V1/v219.rs').read_bytes())
    (out/'indirect.rs').write_bytes((J.parent/'V3/indirect.rs').read_bytes())
    fixture=(J/'fixture.rs').read_text()
    fixture=patch._one(fixture,'// MASK_BODY',patch.MASK)
    fixture=patch._one(fixture,'// QUERY_METHOD',patch.QUERY)
    (out/'fixture.rs').write_text(fixture)
    subprocess.run([RUST/'rustc','--edition=2021',out/'fixture.rs','-o',out/'fixture'],check=True)
    subprocess.run([out/'fixture'],cwd=out,check=True)


if __name__ == '__main__':
    verify()
