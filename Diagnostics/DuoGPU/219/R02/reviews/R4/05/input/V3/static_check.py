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
OUT=patch.HERE/'tmp'
def module(p):
    spec=importlib.util.spec_from_file_location(p.name,p/'patch.py')
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

REAL=D/'packages/dev221c/proof/src'
def before(vb,edge=False,peers=J):
    import hashlib
    i2=module(D/'jobs/01/R3/I2')
    files={n:(BASE/n).read_text() for n in ('scene.rs','geometry.rs','render.rs','pipeline.rs','mod.rs','trial.rs')}
    files['trial.rs']=i2.trial(files['trial.rs'])
    files['ui.rs']=module(D/'jobs/01/R3/I1').transform('ui.rs',(BASE/'ui.rs').read_text())
    assert 'graphics/src/apple/render.rs' not in i2.FILES
    i1=module(D/'jobs/01/R3/I1')
    v1=module(peers/'V1')
    for name,sha in v1.INPUTS.items():
        assert hashlib.sha256((D/'baseline/src218'/name).read_bytes()).hexdigest()==sha,name
    assert hashlib.sha256(files['render.rs'].encode()).hexdigest()==v1.INPUTS[v1.RENDER]
    files.update({path.name:src for path,src in v1.plan(D/'baseline/src218').items()})
    if edge:
        files['v219.rs']=v1._edges(files['v219.rs'])
    # C03.apply first preflights then invokes I2.apply_hooks and I1.apply_hooks,
    # only then writes C03's own shared edits. No hook touched render before V1.
    files['render.rs']=i2.render(files['render.rs'])
    for f in ('render.rs','mod.rs'):
        files[f]=i1.hooks_source(f,files[f],False)
    for f,a,b in module(D/'jobs/01/R3/C03')._edits():
        if Path(f).name in files:
            files[Path(f).name]=patch.one(files[Path(f).name],a,b)
    g1=module(D/'jobs/02/R3/G1')
    for name,_,_ in g1.host_edits()+g1.installed_edits():
        if name not in files: files[name]=(BASE/name).read_text()
    files=g1.host_sources(files,g3=True,gc3=True)
    if vb:
        v2=module(J/'V2')
        files.update(v2._adapter(*(files[n] for n in ['mod.rs','geometry.rs','scene.rs','pipeline.rs','render.rs','v219.rs'])))
        files.update({n:(J/'V2'/n).read_text() for n in v2.SOURCES})
    return files


def plan(vb,merge=False,edge=False):
    assert sum((vb,merge,edge))<=1
    files=before(vb,edge)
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
    motion=runpy.run_path(str(D/'jobs/01/R3/I2/motion_patch.py'))['transform']
    expanded=motion(files['trial.rs'])
    assert motion(expanded,undo=True)==files['trial.rs']
    assert ('v3_merge.rs' in files)==merge
    assert ('v3_vb.rs' in files)==vb
    assert ('EDGE_ENABLED: bool = true' in files['v219.rs'])==edge
    if edge:
        try: merge_probe.prepare(before(False,True).__getitem__)
        except ValueError as e: assert 'edge' in str(e)
        else: raise AssertionError('merge on edge')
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
    # Negative control, an ambiguous empty array must fail in this context.
    if path.name=='va':
        fail=(path/'v3_core.rs').read_text().replace('assert!(controls(&[1, 1, 2], 0).unwrap().is_empty());','assert_eq!(controls(&[1, 1, 2], 0).unwrap(), &[]);')
        (path/'old_core.rs').write_text(fail)
        (path/'old_test.rs').write_text('extern crate serde_json;\nmod old_core;\n')
        old=subprocess.run(['rustc','--edition','2021','--test','--emit=metadata','old_test.rs']+cmd[6:],cwd=path,capture_output=True,text=True)
        (path/'E0283.expected.txt').write_text(old.stderr)
        assert old.returncode!=0 and 'E0283' in old.stderr and 'serde_json' in old.stderr
        print('E0283 negative control reproduced, corrected test metadata passed')
    print(path.name,'anchor + rustfmt + isolated Metal Rust metadata OK')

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
    i2=module(D/'jobs/01/R3/I2')
    app=i2.trial((BASE/'trial.rs').read_text())
    assert 'pub fn diagnostic_finished(&mut self, cmd: &CommandBufferRef) {\n        cmd.wait_until_completed();' in app
    flight=i2.flight((D/'baseline/src218/platform/Apple/duo-flight.py').read_text())
    nora=(D/'jobs/01/R3/I2/duo-nora.py').read_text()
    if '--gp219-plane' not in nora:
        import runpy
        nora,flight=runpy.run_path(str(D/'jobs/02/R3/G1/host_hooks.py'))['forward'](nora,flight)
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
    edge=plan(False,edge=True)
    plain=plan(False)
    assert (edge.keys()==plain.keys() and
        [name for name in edge if edge[name]!=plain[name]]==['v219.rs'])
    assert edge['v219.rs'].replace('EDGE_ENABLED: bool = true','EDGE_ENABLED: bool = false')==plain['v219.rs']
    print('R4 apply/edge variants differ by V1 flag only, motion replay reversible')
    typecheck(False,plan(False,merge=True))
    for vb in ([False,True] if '--vb' in sys.argv else [False]):
        typecheck(vb,plan(vb))
