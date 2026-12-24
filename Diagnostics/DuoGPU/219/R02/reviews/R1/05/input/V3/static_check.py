"""Read existing Rust metadata only. Never builds SkyArc or creates a Metal device."""
import importlib.util
import os
import subprocess
from pathlib import Path
import patch

D=patch.WORK.parent
BASE=D/'baseline/src218/graphics/src/apple'
J=patch.HERE.parent
OUT=patch.HERE/'tmp'
def module(p):
    spec=importlib.util.spec_from_file_location(p.name,p/'patch.py')
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def plan(vb):
    files={n:(BASE/n).read_text() for n in ('scene.rs','geometry.rs','render.rs','pipeline.rs','mod.rs')}
    v1=module(J/'V1')
    files['geometry.rs'],files['scene.rs']=v1.transform(files['geometry.rs'],files['scene.rs'])
    files['v219.rs']=(J/'V1/v219.rs').read_text()
    files['render.rs']=module(D/'jobs/01/R1/I2').render(files['render.rs'])
    i1=module(D/'jobs/01/R1/I1')
    for f in ('render.rs','mod.rs'):
        files[f]=i1.transform(f, files[f])
    for f,a,b in module(D/'jobs/01/R1/C03')._edits():
        if Path(f).name in files:
            files[Path(f).name]=patch.one(files[Path(f).name],a,b)
    if vb:
        v2=module(J/'V2')
        files.update(v2._adapter(*(files[n] for n in ['mod.rs','geometry.rs','scene.rs','pipeline.rs','render.rs'])))
        files.update({n:(J/'V2'/n).read_text() for n in v2.SOURCES})
    original=files['scene.rs']
    files.update(patch.hooks(files['mod.rs'],files['scene.rs'],files['render.rs'],vb))
    files['v219.rs'],files['scene.rs']=patch.tap(files['v219.rs'],files['scene.rs'])
    assert original[original.index('// V219 city begin'):original.index('// V219 city end')] in files['scene.rs']
    assert files['scene.rs'].count(patch.MAIN)==1
    assert files['render.rs'].count('t.diagnostic_finished(cmd);')==1
    assert 'V3-219' in files['render.rs']
    try: patch.hooks(files['mod.rs'],files['scene.rs'],files['render.rs'])
    except ValueError: pass
    else: raise AssertionError('duplicate hook')
    additions={n:(patch.HERE/n).read_text() for n in ('v3_core.rs','v3.rs')}
    if vb:
        files['geometry.rs'],additions=patch.vb_sources(files['geometry.rs'],additions)
    files.update(additions)
    return files

def typecheck(vb,files):
    path=OUT/('vb' if vb else 'va')
    path.mkdir(exist_ok=True)
    for n,text in files.items():
        (path/n).write_text(text)
        if n.endswith('.rs'):
            subprocess.run(['rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout',str(path/n)],stdout=subprocess.DEVNULL,check=True)
    # Minimal type context only. V1's pure visit and V3's actual inserted scene body
    # are retained, along with V2's encoder when present.
    geom,scene=files['geometry.rs'],files['scene.rs']
    geom=geom[geom.index('#[path = "v219.rs"]'):geom.index('    pub(super) fn has_trees')]
    geom=geom[:geom.index('    pub fn upload(')]+geom[geom.index('    pub(super) fn cuts219('):]+'}\n'
    geom=geom.replace('    pub above_water: MirrorFlags,','')
    hook=scene[scene.index('        // V3-219 observer'):scene.index(patch.MAIN)]
    v2hook='''fn hiz_observe219(&self,_:&super::hiz219::Observer,_:&DeviceRef,_:&CommandBufferRef,_:&Targets,_:&Uniforms,_:&Programs,_:(),_:impl Fn(&Tile)->bool,_:[u32;4],_:&[super::hiz219::Query])->Result<super::hiz219::Observation,String>{unimplemented!()}''' if vb else ''
    actual=scene[scene.index("        let v3_tap ="):scene.index("        // V219 city end")]
    subset=scene[scene.index("fn subset<'a>("):scene.index("// Same uniforms, material functions")]
    source='''#![allow(unused)]
mod world {pub struct Tile{pub far:std::ops::Range<u32>} pub struct Vertex {pub part:f32,pub p:[f32;3]}}
mod lab218 {#[derive(PartialEq)]pub enum Arm{A,VO,VS,V} pub fn arm()->Arm{Arm::VO}
#[derive(Copy,Clone)]pub struct Stats{pub library:u8,pub batches:u32,pub rejected:u32,pub triangles:u64,pub selected:u64}}
mod pipeline {use metal::*;pub const COLOR:MTLPixelFormat=MTLPixelFormat::BGRA8Unorm_sRGB;
pub const DEPTH:MTLPixelFormat=MTLPixelFormat::Depth32Float;pub struct Programs {pub sky:RenderPipelineState,pub facade:RenderPipelineState}}
mod render{use metal::*;pub fn buffer(_:&DeviceRef,_:&[u8])->Option<Buffer>{unimplemented!()}
pub fn shared(_:&DeviceRef,_:u64)->Result<Buffer,String>{unimplemented!()}
pub fn texture(_:&DeviceRef,_:[u32;2],_:MTLPixelFormat,_:bool)->Option<Texture>{unimplemented!()}}
mod frame {pub struct Uniforms {pub vp:[f32;16],pub origin:[f32;4],pub size:[f32;4]}}
mod v3;
mod geometry;
mod scene_stub {
use super::{world::Tile,pipeline::Programs,geometry::{self,Geometry},frame::Uniforms};
use metal::*;
struct Scene {experiment218:super::lab218::Stats, city:Vec<Geometry>,alpha:DepthStencilState,v3_probe:Option<Box<super::v3::Probe>>,v3_active:bool }
struct View {map:bool,preview:bool,vp:f32,rays:bool,period:u8}
struct Targets {size:[u32;2],mirror:Texture}
type Encoder=RenderCommandEncoderRef;
use std::ops::Range;
'''+subset+'''
impl Scene {
fn bind(&self,_:&RenderCommandEncoderRef,_:&Uniforms,_:&Targets){}
'''+v2hook+'''
fn snapshot(&mut self,d:&DeviceRef,cmd:&CommandBufferRef,t:&Targets,v:&View,u:Uniforms,pipes:&Programs) {
let (measured,map,hardware,focus,clip)=(true,false,Some(()),(),());
let visible=|_:&(),_:&Tile|true;
let range=|_:&Tile,_:f32|true;
'''+hook+'''
let detail=1.;
let e:&Encoder=cmd.new_render_command_encoder(RenderPassDescriptor::new());
let town=&pipes.facade;
'''+actual+'''
}
}
struct Renderer {scene:Option<Scene>}
struct Trial {diagnostic:bool}
impl Trial {fn interrupt(&mut self){}}
impl Renderer {
fn diagnostic(&mut self,cmd:&CommandBufferRef,mut trial:Option<&mut Trial>) {
    if let Some(scene)=self.scene.as_mut(){
        scene.v3_active=scene.v3_probe.is_some() && trial.as_ref().is_some_and(|t| t.diagnostic);
'''+patch.CANCEL+'''
    }
    if let Some(t)=trial.as_mut().filter(|t| t.diagnostic) {
'''+patch.FINISH+'''
    }
}
}
}
''' + ('mod hiz219;' if vb else '')
    (path/'geometry.rs').write_text('use std::ops::Range; use metal::*;use crate::world::Tile;\n'+geom)
    (path/'check.rs').write_text(source)
    build=next((D/'target').glob('native-*/release/build'))
    cmd=['rustc','--edition','2021','--crate-type=lib','--emit=metadata','check.rs']
    for name in ('metal','bytemuck'):
        cmd+=['--extern',name+'='+str(sorted((build/name).glob('*/out/lib*.rmeta'))[0])]
    for dep in build.glob('*/*/out'):
        cmd+=['-L','dependency='+str(dep)]
    subprocess.run(cmd,cwd=path,check=True)
    print('V-B' if vb else 'V-A','anchor + rustfmt + isolated Metal Rust metadata OK')

if __name__=='__main__':
    import sys
    import host_hooks
    import hashlib
    import re
    for p in (D/'baseline/src218',patch.HERE):
        try:
            patch.apply(p)
        except ValueError as e:
            assert "only D/work" in str(e)
        else:
            raise AssertionError('write gate')
    i2=module(D/'jobs/01/R1/I2')
    app=i2.trial((BASE/'trial.rs').read_text())
    assert 'pub fn diagnostic_finished(&mut self, cmd: &CommandBufferRef) {\n        cmd.wait_until_completed();' in app
    flight=i2.flight((D/'baseline/src218/platform/Apple/duo-flight.py').read_text())
    nora=(D/'jobs/01/R1/I2/duo-nora.py').read_text()
    if '--v3-proof' not in nora:
        nora,flight=host_hooks.forward(nora,flight)
    for text in (nora,flight):
        compile(text,'host-adapter','exec')
        assert '--v3-proof' in text and '--v3-hiz' in text
    print('host forwarding syntax, completion anchor, protected roots OK')
    for line in (D/'baseline/A1.sha256').read_text().splitlines():
        sha,name=line.split()
        data=(D/'baseline/A1'/name).read_bytes()
        assert hashlib.sha256(data).hexdigest()==sha
        if name=='post.metal':continue
        sky=data.split(b'vertex sky_vsOutput sky_vs(',1)[1].split(b'\n}',1)[0]
        assert re.search(rb'float4\(xy_\d+, 0.0, 1.0\)',sky)
        assert b'[[primitive_id]]' not in data
        assert b'discard_fragment' not in data.split(b'fragment sky_fsOutput sky_fs(',1)[1].split(b'\n}',1)[0]
    shader=(patch.HERE/'indirect.metal').read_text()
    assert shader.count('proposal[i].')==1 and 'proposal[i].count =' in shader
    assert 'device const V3Args *original' in shader and 'static_assert(sizeof(V3Args) == 20' in shader
    print('frozen seven A1 files, control vertex and PSO path, proposal structure OK (MSL not compiled)')
    for vb in ([False,True] if '--vb' in sys.argv else [False]):
        typecheck(vb,plan(vb))
