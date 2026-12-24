"""Read existing Rust metadata only. Never builds SkyArc or creates a Metal device."""
import importlib.util
import os
import subprocess
from pathlib import Path
import patch
import merge_probe
import runpy

D=patch.WORK.parent
BASE=D/'baseline/src218/graphics/src/apple'
J=patch.HERE.parent
PEER=D/"reviews/R7/05/input"
OPS=D/"reviews/R6/01/input"
OPS7=D/'reviews/R7/01/input'
C03_5=D/'reviews/R5/01/input/C03'
G1=D/'reviews/R3/02/input/G1'
G1_5=D/'reviews/R5/02/input/G1'
OUT=patch.HERE/'tmp'
def module(p):
    spec=importlib.util.spec_from_file_location(p.name,p/'patch.py')
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

REAL=D/'packages/dev221c/proof/src'
def before(vb,edge=False,peers=PEER,c03_path=C03_5,gp=True,ops=OPS,g1_path=G1):
    import hashlib
    i2=module(ops/'I2')
    files={n:(BASE/n).read_text() for n in ('scene.rs','geometry.rs','render.rs','pipeline.rs','mod.rs','trial.rs','host.rs','lab218.rs','inputs.rs','notes.rs')}
    files['trial.rs']=i2.transform(i2.TRIAL,files['trial.rs'])
    files['ui.rs']=module(ops/'I1').transform('ui.rs',(BASE/'ui.rs').read_text())
    assert 'graphics/src/apple/render.rs' not in i2.FILES
    i1=module(ops/'I1')
    v1=module(peers/'V1')
    for name,sha in v1.INPUTS.items():
        assert hashlib.sha256((D/'baseline/src218'/name).read_bytes()).hexdigest()==sha,name
    assert hashlib.sha256(files['render.rs'].encode()).hexdigest()==v1.INPUTS[v1.RENDER]
    files.update({path.name:src for path,src in v1.plan(D/'baseline/src218').items()})
    if edge: raise ValueError('V sealed')
    # C03.apply first preflights then invokes I2.apply_hooks and I1.apply_hooks,
    # only then writes C03's own shared edits. No hook touched render before V1.
    files['render.rs']=i2.render(files['render.rs'])
    for f in ('render.rs','mod.rs','host.rs'):
        files[f]=i1.hooks_source(f,files[f],False)
    c03=module(c03_path)
    for f,a,b in c03._edits():
        if Path(f).name in files:
            files[Path(f).name]=patch.one(files[Path(f).name],a,b)
    for f,tail in c03._appends():
        files[Path(f).name]+=tail
    assert 'pub(super) fn close_part(' in files['lab218.rs']
    assert 'pub(super) fn trial_closed(' in files['lab218.rs']
    g1=module(g1_path)
    for name,_,_ in g1.host_edits()+g1.installed_edits():
        if name not in files: files[name]=(BASE/name).read_text()
    if gp: files=g1.host_sources(files,g3=True,gc3=True)
    if vb:
        for line in (peers/'V2/interface.sha256').read_text().splitlines():
            sha,name=line.split()
            assert (peers/'V2'/name).read_bytes()==(PEER/'V2'/name).read_bytes()
            assert hashlib.sha256((peers/'V2'/name).read_bytes()).hexdigest()==sha
        v2=module(peers/'V2')
        files.update(v2._adapter(*(files[n] for n in ['mod.rs','geometry.rs','scene.rs','pipeline.rs','render.rs','v219.rs'])))
        files.update({n:(peers/'V2'/n).read_text() for n in v2.SOURCES})
    return files


def r7_base(vb,*,gp=True,g1_path=G1):
    # Original input strings only. No edited anchors or shadow replacements.
    return before(vb,c03_path=OPS7/'C03',ops=OPS7,peers=PEER,gp=gp,g1_path=g1_path)


def plan(vb,merge=False,edge=False,*,r7=False):
    assert sum((vb,merge,edge))<=1
    if edge: raise ValueError('V sealed')
    files=r7_base(vb) if r7 else before(vb,edge)
    original=files['scene.rs']
    geom=files['geometry.rs']
    additions,changed=(merge_probe.prepare(files.__getitem__) if merge else patch.prepare(files.__getitem__,vb))
    files.update(changed)
    if not vb:
        recovered=files['geometry.rs'].replace(patch.EMIT.replace('// VB indirect',patch.DIRECT),'').replace(patch.V3_DRAW,patch.V1_DRAW)
        assert recovered.replace('\n        super::v3::observe_draw(self,width,&ix);','')==geom
    else:
        assert 'fn v3_indirect(' in files['geometry.rs']
    assert original[original.index('// V219 city begin'):original.index('// V219 city end')] in files['scene.rs']
    assert files['scene.rs'].count(patch.MAIN)==1
    assert files['render.rs'].count('t.diagnostic_finished(cmd);')==1
    assert 'V3-219' in files['render.rs']
    try: patch.hooks(files['mod.rs'],files['scene.rs'],files['render.rs'])
    except ValueError: pass
    else: raise AssertionError('duplicate hook')
    files.update(additions)
    motion=runpy.run_path(str(OPS/'I2/motion_patch.py'))['transform']
    expanded=motion(files['trial.rs'])
    assert motion(expanded,undo=True)==files['trial.rs']
    assert patch.check_grace(expanded)==800
    assert ('v3_merge.rs' in files)==merge
    assert ('v3_vb.rs' in files)==vb
    assert ('EDGE_ENABLED: bool = true' in files['v219.rs'])==edge
    for token in ['color_attachments','pipes.sky','pipes.facade','probe color','COLOR','bind_rays']:
        assert token not in files['v3.rs']+files.get('v3_vb.rs','')+patch.BEFORE,token
    for token in ['pipe("sky_vs","")','pipe("facade_vs","")','v3_depth: if rt && super::v3::requested()']:
        assert token in files['pipeline.rs']
    assert 'if !m.visit219' in files['scene.rs'] and files['mod.rs'].count('self.gpu.abort_v3(')==2
    assert 'pub fn diagnostic_finished(&mut self, cmd: &CommandBufferRef) {\n        cmd.wait_until_completed();' in files['trial.rs']
    return files

def typecheck(vb,files):
    path=OUT/('vb' if vb else 'merge' if 'v3_merge.rs' in files else 'va')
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
extern crate self as sky_world;
pub mod kovik {pub fn stage(_:f64,_:f64)->Option<f64>{None}}
mod world {pub struct Tile{pub far:std::ops::Range<u32>,pub id:usize,pub center:glam::Vec3,pub reach:f32,pub radius:f32} pub struct Vertex {pub paint:[f32;4],pub part:f32,pub p:[f32;3]}}
mod lab218 {#[derive(PartialEq)]pub enum Arm{A,VO,VS,V} pub fn arm()->Arm{Arm::VO}
pub fn lib_origin(_:u8)->&'static str{unimplemented!()}
pub fn lib_sha(_:u8)->&'static str{unimplemented!()}
pub fn lib_note(_:u8)->&'static str{unimplemented!()}
pub fn close_part(_:&'static str,_:bool){}
pub fn partial()->&'static str{unimplemented!()}
pub fn seal()->String{unimplemented!()}
#[derive(Copy,Clone)]pub struct Stats{pub library:u8,pub batches:u32,pub rejected:u32,pub triangles:u64,pub selected:u64}}
mod pipeline {use metal::*;pub const COLOR:MTLPixelFormat=MTLPixelFormat::BGRA8Unorm_sRGB;
pub const DEPTH:MTLPixelFormat=MTLPixelFormat::Depth32Float;pub struct Programs {pub v3_depth:Option<(RenderPipelineState,RenderPipelineState)>,pub hiz_depth219:Option<Result<(RenderPipelineState,RenderPipelineState),String>>,pub sky:RenderPipelineState,pub facade:RenderPipelineState}}
mod render{use metal::*;pub fn buffer(_:&DeviceRef,_:&[u8])->Option<Buffer>{unimplemented!()}
pub fn shared(_:&DeviceRef,_:u64)->Result<Buffer,String>{unimplemented!()}
pub fn texture(_:&DeviceRef,_:[u32;2],_:MTLPixelFormat,_:bool)->Option<Texture>{unimplemented!()}}
mod frame {#[repr(C)]#[derive(Clone,Copy)]pub struct Uniforms {pub vp:[f32;16],pub origin:[f32;4],pub size:[f32;4],pub flap:[f32;4],pub seat:[f32;4]} unsafe impl bytemuck::Pod for Uniforms{} unsafe impl bytemuck::Zeroable for Uniforms{}}
mod v3;
mod geometry;
mod scene_stub {
use super::{world::Tile,pipeline::Programs,geometry::{self,Geometry},frame::Uniforms};
use metal::*;
struct Trace;
impl Trace{fn sizes_for(&self,_:usize,_:bool,_:bool)->[u32;3]{unimplemented!()}}
struct Inputs;
impl Inputs {fn bind(&self,_:&Encoder){}}
fn send(_:&Encoder,_:&Uniforms){}
struct Scene {receipt219:Option<geometry::v219::Receipt>,edges219:geometry::v219::Edges,inputs:Inputs,block_count:usize,rt:Option<(Programs,Trace)>,daylight:Option<Programs>,nocturnal:Option<Programs>,clear_dusk:Option<Programs>,experiment218:super::lab218::Stats, city:Vec<Geometry>,alpha:DepthStencilState,v3_probe:Option<Box<super::v3::Probe>>,v3_active:bool }
struct View {map:bool,preview:bool,vp:f32,rays:bool,period:u8}
struct Targets {size:[u32;2],mirror:Texture}
type Encoder=RenderCommandEncoderRef;
use std::ops::Range;
'''+subset+'''
impl Scene {
fn bind(&self,_:&RenderCommandEncoderRef,_:&Uniforms,_:&Targets){}
'''+v2hook+'''
fn snapshot(&mut self,d:&DeviceRef,cmd:&CommandBufferRef,t:&Targets,v:&View,u:Uniforms,pipes:&Programs) {
let (measured,map,hardware,focus,clip)=(true,false,self.rt.as_ref(),(),());
let visible=|_:&(),_:&Tile|true;
let range=|_:&Tile,_:f32|true;
'''+hook+'''
let detail=1.;
let e:&Encoder=cmd.new_render_command_encoder(RenderPassDescriptor::new());
let town=&pipes.facade;
'''+actual+'''
}
}
'''+scene[scene.index('impl Scene {\n    pub(super) fn v3_city'):]+'''
struct Renderer {scene:Option<Scene>,d:Device}
struct Trial {diagnostic:bool}
impl Trial {fn interrupt(&mut self){}}
impl Renderer {
'''+patch.ABORT+'''
fn diagnostic(&mut self,cmd:&CommandBufferRef,mut trial:Option<&mut Trial>) {
    if let Some(scene)=self.scene.as_mut(){
'''+patch.ENTRY+patch.CANCEL+'''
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
    for name in ('metal','bytemuck','glam','serde_json','flate2'):
        cmd+=['--extern',name+'='+str(sorted((build/name).glob('*/out/lib*.rmeta'))[0])]
    for dep in build.glob('*/*/out'):
        cmd+=['-L','dependency='+str(dep)]
    subprocess.run(cmd,cwd=path,check=True)
    # E0283 is visible only with serde_json's PartialEq implementations loaded.
    (path/'proof_test.rs').write_text('extern crate serde_json;\nmod v3_core;\n')
    subprocess.run(['rustc','--edition','2021','--test','--emit=metadata','proof_test.rs']+cmd[6:],cwd=path,check=True)

if __name__=='__main__':
    for r7 in (False,True):
        for vb,merge in [(False,False),(False,True),(True,False)]:
            files=plan(vb,merge,r7=r7)
            assert 'verify_final219(' in files['v3.rs']
            assert 'self.abort_v3("render target allocation failed")' in files['render.rs']
            assert 'self.abort_v3("drawable canceled before submission")' in files['render.rs']
            assert 'fn verify_final219(' in files['v219.rs']
            assert 'EDGE_ENABLED: bool = false' in files['v219.rs']
            typecheck(vb,files)
            print('isolated metadata only', 'C03 R7' if r7 else 'C03 R5', 'VB' if vb else 'VM' if merge else 'VA')
