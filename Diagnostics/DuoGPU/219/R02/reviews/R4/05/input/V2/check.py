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
import chain
import rollback_test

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
        app=private/'work'/'app'
        app.mkdir()
        reject(lambda:patch._target(app))
        rollback_test.exercise(demo,patch.apply_bundle,(*patch.SOURCES,*edits))
        rollback_test.exercise(demo,patch.apply,patch.SOURCES)
        patch.apply(demo)
        reject(lambda:patch.apply(demo))
        core=apple/'v219.rs'
        core.write_text(patch._one(src['v219.rs'],'EDGE_ENABLED: bool = false','EDGE_ENABLED: bool = true'))
        reject(lambda:patch.plan_adapter(demo))
        core.write_text(src['v219.rs'])
        assert patch.plan_adapter(demo)==edits
        assert all((apple/name).read_text()==src[name] for name in edits)
        rollback_test.exercise(demo,patch.apply_adapter,edits)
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
    (J/'tmp').mkdir(exist_ok=True)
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
    reject(lambda:patch._coverage(hardware.replace('return sky_fsOutput','metal::discard_fragment(); return sky_fsOutput',1)))
    reject(lambda:patch._coverage(hardware.replace('struct land_vsOutput {','struct land_vsOutput { float d [[clip_distance]];',1)))
    manifest=(D/'baseline/218.sha256').read_text()
    for file in [A/n for n in ('geometry.rs','inputs.rs','scene.rs','pipeline.rs','render.rs')]+[
        B/'crates/sky-world/src/kovik.rs',B/'graphics/assets/atlas148/grade.f32',
        B/'graphics/src/world.rs',B/'graphics/src/world/kovik.rs',B/'graphics/src/world/survey.rs']:
        assert hashlib.sha256(file.read_bytes()).hexdigest()+'  '+str(file.relative_to(B)) in manifest
    print('218 touched source/fixture hashes OK')
    chain.verify()
    partners=[J.parent/'V1/patch.py',J.parent/'V1/v219.rs',J.parent/'V1/c04b219.rs',
              J.parent/'C04/src/c04b219.rs',J.parent/'V3/patch.py',J.parent/'V3/indirect.rs',
              J.parent/'V3/v3.rs',J.parent/'V3/v3_vb.rs',J.parent/'V3/v3_core.rs',
              D/'jobs/02/R3/G1/patch.py',*(D/('jobs/01/R3/'+x+'/patch.py') for x in ('I1','I2','C03'))]
    partners += [J.parent/'V3/indirect.metal',D/'jobs/01/R3/I2/map_patch.py',
                 D/'jobs/01/R3/I2/motion_patch.py',J/'patch.py',*(J/n for n in patch.SOURCES)]
    partners += [J.parent/'V3/v3_close.rs',D/'jobs/01/R3/I2/map_cut219.rs',D/'jobs/02/R3/G1/gp219.rs']
    partners += [p for p in [J.parent/'V3/minimal-vb.patch'] if p.is_file()]
    partners += [D/'jobs/05/R3'/n for n in ['V1/patch.py','V1/v219.rs','V1/c04b219.rs','V3/patch.py','V3/v3.rs','V3/v3_core.rs']]
    for line in (J/'interface.sha256').read_text().splitlines():
        h,n=line.split()
        assert hashlib.sha256((J/n).read_bytes()).hexdigest()==h
    inputs={f:hashlib.sha256(f.read_bytes()).hexdigest() for f in partners}
    assert inputs[partners[2]]==inputs[partners[3]]
    v3 = load('v3_patch', J.parent / 'V3')
    files = ['mod.rs','geometry.rs','scene.rs','pipeline.rs','render.rs']
    def adapter(s):
        return patch._adapter(*(s[n] for n in files),s['v219.rs'])
    src=chain.before(J.parent)
    original = src.copy()
    default_add,default_changes=v3.prepare(original.__getitem__,False)
    default=chain.finish({**original,**default_add,**default_changes})
    assert 'EDGE_ENABLED: bool = false' in default['v219.rs']
    assert not any('hiz219' in s for s in default.values())
    assert 'self.ends = [0; PAGES]' in default['v219.rs']
    assert 'Ok(None) => return valid' in default['v219.rs']
    assert 'scene.experiment218.rejected == u32::MAX' in default['render.rs']
    assert default['mod.rs'].index('if t.finished(now) {') < default['mod.rs'].index('let v1_ok = geometry::v219::finish();') < default['mod.rs'].index('self.gpu.finalize_v3(v1_ok);')
    assert '8192 - 3' in default['v3_core.rs'] and 'words[len + 1..] != [1, 2]' in default['v3_core.rs']
    print('R4 default A static check: edge disabled, no V2, tentative receipts, V1 before V3, three controls')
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
    assert 'gp.fine(' not in edits['scene.rs'].split('fn hiz_observe219')[1].split('    #[cfg(target_os = "ios")]')[0]
    reject(lambda:adapter({**src,'scene.rs':src['scene.rs'].replace('gp.fine(', 'gp.drift(')}))
    reject(lambda:adapter({**src,'v219.rs':src['v219.rs'].replace('use c04b219::shore;', '')}))
    verify_staging(out,src,edits)
    src.update(edits)
    additions,combined=v3.prepare(src.__getitem__,True)
    merged=combined
    merged_pipeline=combined['pipeline.rs']
    v3geo=combined['geometry.rs']
    assert 'hiz_depth219' in merged_pipeline and 'v3_depth' in merged_pipeline
    assert merged['scene.rs'].count('self.hiz_observe219(')==1
    assert 'fn hiz_query219' in v3geo and 'fn v3_indirect' in v3geo
    assert 'hiz219::Observer' in additions['v3.rs']
    assert 'hiz_veto219' in merged['v219.rs']
    assert 'v219::shore(' in v3geo
    clone=out/'replay'
    apple=clone/patch.APPLE
    apple.mkdir(parents=True)
    for name,data in original.items():
        (apple/name).write_text(data)
    deltas=[(out/'minimal.patch',{**edits, **{n:(J/n).read_text() for n in patch.SOURCES}})]
    extra=J.parent/'V3/minimal-vb.patch'
    if extra.is_file():
        deltas.append((extra,{**additions,**combined}))
    for delta,expect in deltas:
        permitted={f'{prefix}/{patch.APPLE}/{n}' for n in expect for prefix in ('a','b')}
        for line in delta.read_text().splitlines():
            if line.startswith(('--- ','+++ ')):
                assert line[4:] in permitted or line[4:]=='/dev/null'
        subprocess.run(['/usr/bin/patch','-p1','-F','0','-f','-i',delta],cwd=clone,check=True)
        assert all((apple/n).read_bytes()==data.encode() for n,data in expect.items())
        print('delta matches script exactly',delta.name)
    final=chain.finish({**src,**combined,**additions})
    print('R3 I2/I1 private, V1.plan, C03 I2/I1 delayed hooks, G1 GC3, V2, V3.prepare(vb=True), motion, map OK')
    for name,data in final.items():
        if not name.endswith('.rs'):
            continue
        (out/name).write_text(data)
        subprocess.run([RUST/'rustfmt','--edition','2021','--config','skip_children=true',
                        '--emit','stdout',out/name],check=True,stdout=subprocess.DEVNULL)
    shader = (J/'hiz219.metal').read_text()
    assert shader.count('kernel void ') == 2
    assert shader.count('{') == shader.count('}') and shader.count('(') == shader.count(')')
    assert 'blocker > target + vh_bias(blocker)' in shader and 'access::read' in shader
    assert not any(s in shader for s in ['indirect','discard_fragment','access::write','atomic_'])
    assert 'r.w < layer.y' in shader and 'r.z < layer.x' in shader
    assert 'bool previous = good == 0.75f && bad == 0.0f' in shader
    assert 'ptr.add(lane).write_unaligned(-1.)' in (J/'hiz219.rs').read_text()
    assert shader.count(' : -1.0f;') == 2 and shader.count('= previous ? vh_min(')==2
    assert 'control[0] = valid ? frame.stamp : uint4(0)' in shader
    assert '&& !vh_behind(good, good) && !vh_behind(0.5f, bad)' in shader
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
mod geo_stub {\n    mod v219 {pub fn shore(x:f32,z:f32)->f32 {crate::kovik::stage(x.into(),z.into()).unwrap_or(0.).max(0.) as f32+1.}}
    use metal::*; use std::ops::Range;
    use glam::Vec3;
    pub const DETAIL:f32=6400.;
    pub const SLOTS:usize=168;
    pub struct Tile {pub center:Vec3, pub id:usize, pub far:Range<u32>}
    pub struct Vertex {pub p:[f32;3],pub part:f32,pub paint:[f32;4]}
    pub struct Mesh {pub indices:Vec<u32>,pub vertices:Vec<Vertex>,pub scenery:Vec<Tile>}
    struct Page;
    impl Page {fn hiz_veto219(&self)->impl Iterator<Item=Range<u32>>{std::iter::empty()}}
    pub struct Geometry {pub facade:bool,pub scenery:Vec<Tile>,pub tiles:Vec<Tile>,pub cut:u32,pub len:u32,hiz_solid219:super::hiz219::Targets219}
    impl Geometry {
        pub fn draw(&self,e:&RenderCommandEncoderRef, ix:Range<u32>) {}
        pub(super) fn generation219(&self)->u64{7}
        pub(super) fn index_bytes219(&self)->u32{4}
        pub(super) fn main_index_bytes219(&self)->u32{4}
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
    subprocess.run([RUST/'rustc','--edition=2021','--test',J/'block_test.rs','-o',out/'block_tests'],check=True)
    subprocess.run([out/'block_tests','--test-threads=1'],check=True)
    subprocess.run([RUST/'rustc','--edition=2021','--test',J/'batch_test.rs','-o',out/'batch_tests'],check=True)
    subprocess.run([out/'batch_tests','--test-threads=1'],check=True)
    (out/'side219.rs').write_bytes((J/'side219.rs').read_bytes())
    (out/'blocks219.rs').write_bytes((J/'blocks219.rs').read_bytes())
    packets=['atlas150/01','atlas150/02','atlas154/08']
    for name in packets:
        packet=B/'graphics/assets'/(name+'.z')
        digest=hashlib.sha256(packet.read_bytes()).hexdigest()
        assert digest+'  graphics/assets/'+name+'.z' in (D/'baseline/218.sha256').read_text()
        data=zlib.decompress(packet.read_bytes())
        if name=='atlas150/02':
            # Mesh::append_city flushes BEFORE a face when nv>=1_000_000.
            import struct
            faces,nv,ni=struct.unpack_from('<III',data,8)
            start,points,indices,consumed=20,0,0,0
            while points<1_000_000:
                count,detail,mat=data[start:start+3]
                assert count in (3,4) and detail<=3
                start+=6+count*12+(12 if 24<=mat<=27 else 0)
                points+=count
                indices+=3*(count-2)
                consumed+=1
            assert (points,indices)==(1_000_000,1492548)
            data=data[:8]+struct.pack('<III',faces-consumed,nv-points,ni-indices)+data[start:]
        (out/(packet.stem+'.bin')).write_bytes(data)
    (out/'v219.rs').write_text(src['v219.rs'])
    (out/'c04b219.rs').write_bytes((J.parent/'V1/c04b219.rs').read_bytes())
    (out/'indirect.rs').write_bytes((J.parent/'V3/indirect.rs').read_bytes())
    fixture=(J/'fixture.rs').read_text().replace('__KOVIK__',kovik)
    fixture=patch._one(fixture,'// MASK_BODY',patch.MASK)
    fixture=patch._one(fixture,'// QUERY_METHOD',patch.QUERY)
    (out/'fixture.rs').write_text(fixture)
    import archive
    (out/'archive.rs').write_bytes((J/'archive.rs').read_bytes())
    nora=(A/'route/nora.rs').read_text()
    assert hashlib.sha256(nora.encode()).hexdigest()+'  graphics/src/apple/route/nora.rs\n' in manifest
    scene=(A/'scene.rs').read_text()
    (out/'flight.rs').write_text('pub const DURATION:f32=21.;\n'+nora[nora.index('type Knot ='):nora.index('pub fn fly(')]+scene[scene.index('fn planes('):scene.index('fn send(')])
    real=(chain.APPLE/'route/nora.rs').read_text()
    assert real[real.index('type Knot ='):real.index('pub fn fly(')]==nora[nora.index('type Knot ='):nora.index('pub fn fly(')]
    live=(chain.APPLE/'scene.rs').read_text()
    assert live[live.index('fn planes('):live.index('fn send(')]==scene[scene.index('fn planes('):scene.index('fn send(')]
    import survey
    survey.run(out,RUST,dep)
    lib=next((dep/'glam').glob('*/out/libglam-*.rlib'))
    cmd=[RUST/'rustc','--edition=2021',out/'fixture.rs','-o',out/'fixture','--extern',f'glam={lib}']
    for name in ['serde_json','flate2']:
        lib=next((dep/name).glob('*/out/lib'+name+'-*.rlib'))
        cmd.extend(['--extern',f'{name}={lib}'])
    for path in dep.glob('*/*/out'):
        cmd.extend(['-L','dependency='+str(path)])
    subprocess.run(cmd,check=True)
    archive.extract(D,out)
    for name in packets:
        subprocess.run([out/'fixture',Path(name).name+'.bin'],cwd=out,check=True)
    assert all(digest==hashlib.sha256(f.read_bytes()).hexdigest() for f,digest in inputs.items())
    (out/'partners.sha256').write_text(''.join(f'{h}  {p.relative_to(D)}\n' for p,h in inputs.items()))
    print('PASS (CPU only)')


if __name__ == '__main__':
    verify()
