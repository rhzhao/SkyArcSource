#![allow(unused)]
extern crate self as sky_world;
pub mod kovik {pub fn stage(_:f64,_:f64)->Option<f64>{None}}
mod world {pub mod survey {use super::Tile;use std::ops::Range;pub(crate) fn mirror_runs(
    tiles: &[Tile],
    flags: &[bool],
    mut visible: impl FnMut(&Tile) -> bool,
    mut draw: impl FnMut(bool, Range<u32>),
) {
    assert_eq!(tiles.len(), flags.len());
    let mut pending: Option<(bool, Range<u32>)> = None;
    for (tile, &dry) in tiles.iter().zip(flags) {
        if tile.far.is_empty() || !visible(tile) {
            continue;
        }
        if let Some((mode, ix)) = &mut pending {
            if *mode == dry && ix.end == tile.far.start {
                ix.end = tile.far.end;
                continue;
            }
        }
        if let Some((prev, ix)) = pending.replace((dry, tile.far.clone())) {
            draw(prev, ix);
        }
    }
    if let Some((mode, ix)) = pending {
        draw(mode, ix);
    }
}}pub struct Tile{pub far:std::ops::Range<u32>,pub id:usize,pub center:glam::Vec3,pub reach:f32,pub radius:f32} pub struct Vertex {pub paint:[f32;4],pub part:f32,pub p:[f32;3]}}
mod lab218 {#[derive(PartialEq)]pub enum Arm{A,VO,VS,V} pub fn arm()->Arm{Arm::VO}
pub fn lib_origin(_:u8)->&'static str{unimplemented!()}
pub fn lib_sha(_:u8)->&'static str{unimplemented!()}
pub fn lib_note(_:u8)->&'static str{unimplemented!()}
pub fn close_part(_:&'static str,_:bool){}
pub fn partial()->&'static str{unimplemented!()}
pub fn seal()->String{unimplemented!()}
#[derive(Copy,Clone)]pub struct Stats{pub library:u8,pub batches:u32,pub rejected:u32,pub triangles:u64,pub selected:u64}}
mod pipeline {use metal::*;pub const COLOR:MTLPixelFormat=MTLPixelFormat::BGRA8Unorm_sRGB;
pub const DEPTH:MTLPixelFormat=MTLPixelFormat::Depth32Float;pub struct Programs {pub v3_depth:Option<(RenderPipelineState,RenderPipelineState)>,pub hiz_depth219:Option<Result<(RenderPipelineState,RenderPipelineState),String>>,pub covered:RenderPipelineState,pub facade_mirror:RenderPipelineState,pub sky:RenderPipelineState,pub facade:RenderPipelineState}}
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
fn subset<'a>(
    m: &Geometry,
    e: &Encoder,
    tiles: &'a [Tile],
    mut visible: impl FnMut(&'a Tile) -> bool,
) {
    let mut ix: Range<u32> = 0..0;
    for t in tiles.iter().filter(|t| visible(t)) {
        if ix.end != t.far.start {
            m.draw(e, ix);
            ix = t.far.clone()
        } else {
            ix.end = t.far.end;
        }
    }
    m.draw(e, ix);
}

impl Scene {
fn bind(&self,_:&RenderCommandEncoderRef,_:&Uniforms,_:&Targets){}

fn snapshot(&mut self,d:&DeviceRef,cmd:&CommandBufferRef,t:&Targets,v:&View,u:Uniforms,pipes:&Programs) {
let (measured,map,hardware,focus,clip)=(true,false,self.rt.as_ref(),(),());
let visible=|_:&(),_:&Tile|true;
let range=|_:&Tile,_:f32|true;
        // V3-219 observer: no state from the witness encoder flows into the main pass.
        if measured && self.v3_active && !map && !v.map && !v.preview {
            if let Some(mut probe) = self.v3_probe.take() {
                probe.pending = Some((|| {
                    if !v.vp.is_finite() || !v.rays || hardware.is_none() ||
                        geometry::v219::View::new(&u.vp,&u.origin).is_none() {
                        return Err("invalid VO camera or missing hardware RT".to_owned());
                    }
                    let mut slots = Vec::new();
                    let mut parents=Vec::new();
                    let mut expected=Vec::new();
                    let mut summary=super::v3::Summary::default();
                    let mut bad_parent = false;
                    for (page, m) in self.city.iter().enumerate() {
                        let runs=summary.page(page,m.generation219(),m.main_index_bytes219(),
                            m.scenery.iter().enumerate().filter_map(|(i,tile)| {
                                if !visible(&clip,tile) || !range(tile,1.) {return None;}
                                if page!=0 {parents.push((page,i,tile.far.clone()));}
                                Some((i,tile.far.clone(),tile.reach.to_bits()))
                            }))?;
                        expected.extend(runs.into_iter().map(|ix|super::v3::Draw {
                            object:m as *const Geometry as usize, generation:m.generation219(),
                            width:u64::from(m.main_index_bytes219()), range:ix,
                        }));
                        if page==0 && !m.facade {continue;}
                        if !m.facade || m.cuts219().is_none() {
                            return Err(format!("V3 missing cuts on page {page}"));
                        }
                        if !m.visit219(page, &u.vp, &u.origin,
                            |tile| visible(&clip, tile) && range(tile, 1.),
                            |parent, r| {
                                if page != r.page || !m.facade || parent.end > m.len ||
                                    m.scenery.get(r.tile).is_none_or(|t| t.far != parent) {
                                    bad_parent = true;
                                    return;
                                }
                                slots.push(super::v3::Slot {
                                    page, tile:r.tile, parent, first:r.first, count:r.count,
                                    bounds:r.bounds, plane:r.plane,
                                });
                            }) {
                            return Err(format!("V3 invalid visit page {page}"));
                        }
                    }
                    if bad_parent { return Err("V3 wrong parent or PSO".to_owned()); }
                    probe.issue(d, cmd, &u, t.size, v.period, self.experiment218.library, slots, summary, expected, &parents, &self.city, pipes, &self.alpha, |e| {
                        // Same VS globals, ridge sampler, block table and lengths.
                        // No fragment execution, acceleration structure or RT lookup.
                        send(e,&u);
                        self.inputs.bind(e);
                        let sizes=hardware.unwrap().1.sizes_for(self.block_count,
                            u.flap[3]>0.5,u.seat[2]< -5.0);
                        e.set_vertex_bytes(20,12,sizes.as_ptr().cast());
                    },  )
                })());
                self.v3_probe = Some(probe);
            }
        }

let detail=1.;
let e:&Encoder=cmd.new_render_command_encoder(RenderPassDescriptor::new());
let town=&pipes.facade;
        let v3_tap = measured && self.v3_active && self.v3_probe.as_ref().is_some_and(|p| p.pending.is_some());
        if v3_tap { geometry::v219::v3_begin(); super::v3::begin_calls(); }
        // V219 city begin
        use super::lab218::Arm;
        use geometry::v219::{self, Mode as CityMode};
        let mode219 = match super::lab218::arm() {
            Arm::VS => Some(CityMode::Split),
            Arm::VO => Some(CityMode::Observe),
            Arm::V => Some(CityMode::Cull),
            _ => None,
        };
        let mut edges219 = false;
        if let Some(mode) = mode219.filter(|_| measured && !v.preview && !v.map && !map) {
            let cull = mode == CityMode::Cull;
            let mut audit = v219::Frame::default();
            let plan219 = (|| {
                if cull { self.edges219.begin()?; }
                if self.city.len() != v219::PAGES { return None; }
                let view = v219::View::new(&u.vp, &u.origin)?;
                let selected = |t: &Tile| visible(&clip, t) && range(t, detail);
                let mut counts = v219::Counts::default();
                let mut generations = [0u64; v219::PAGES];
                for (page, m) in self.city.iter().enumerate() {
                    let width = m.main_index_bytes219();
                    if !v219::layout(page, m.scenery.len(), m.len, width, m.index_bytes219(), mode)
                        || m.facade != (page != 0) { return None; }
                    let generation = m.generation219();
                    if page == 0 {
                        if generation != 0 { return None; }
                        if !cull { audit.check(0, width, 0, &m.scenery, selected, None)?; }
                        continue;
                    }
                    let table = m.cuts219()?;
                    if generations[..page].contains(&generation) { return None; }
                    generations[page] = generation;
                    let c = if cull {
                        self.edges219.plan(page, table, &m.scenery, &view, selected)?
                    } else {
                        table.audit(page, &m.scenery, mode, &view, selected, &mut audit)?
                    };
                    counts.add(c)?;
                }
                let ok = if cull { self.edges219.complete(&counts) } else { audit.valid(&counts) };
                ok.then_some(counts)
            })();
            edges219 = cull && plan219.is_some();
            let counts = plan219.unwrap_or(v219::Counts { rejected: u32::MAX, ..Default::default() });
            let stats = &mut self.experiment218;
            stats.batches = counts.batches;
            stats.rejected = counts.rejected;
            stats.selected = counts.selected;
            stats.triangles = counts.triangles;
            if plan219.is_none() {
                if cull { self.edges219.reset(); }
                eprintln!("V1 plan rejected {mode:?}, original city retained, trial invalid");
            }
            if !cull && plan219.is_some() {
                self.receipt219 = Some(v219::Receipt::new(audit, counts, mode));
            }
        }
        // All pages, even the last one, must pass before the first city draw.
        // The original base survey always uses its own LOD and source buffer.
        if edges219 {
            let base = &self.city[0];
            e.set_render_pipeline_state(town);
            subset(base, e, &base.scenery, |t| visible(&clip, t) && range(t, detail));
            for (m, draws) in self.city[1..].iter().zip(self.edges219.pages()) {
                e.set_render_pipeline_state(&pipes.facade);
                for ix in draws { m.draw(e, ix.clone()); }
            }
        } else {
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
        }
        if v3_tap {
            let observed = geometry::v219::v3_end();
            let calls=super::v3::end_calls();
            if let Some(probe) = self.v3_probe.as_mut() {
                probe.check_visit(observed.as_deref(),calls.as_deref());
            }
        }

}
}
impl Scene {
    pub(super) fn v3_city(&self)->&[Geometry]{ &self.city }
    pub(super) fn v3_close(&mut self,why:&str) {
        self.v3_active=false;
        if let Some(mut probe)=self.v3_probe.take() {probe.fail(why);}
        super::v3::abort(why);
        if let Some((p,_))=self.rt.as_mut(){p.v3_depth=None; }
        for p in self.daylight.iter_mut().chain(self.clear_dusk.iter_mut()) {
            p.v3_depth=None; 
        }
        #[cfg(any(target_os = "ios", test))]
        if let Some(p)=self.nocturnal.as_mut(){p.v3_depth=None; }
    }
}

struct Renderer {scene:Option<Scene>,d:Device}
struct Trial {diagnostic:bool}
impl Trial {fn interrupt(&mut self){}}
impl Renderer {
    pub(super) fn finalize_v3(&mut self,v1_ok:bool) {
        use super::lab218::{arm, Arm};
        if !matches!(arm(),Arm::VO|Arm::VS){return;}
        let mut valid=v1_ok && !super::v3::launched();
        if super::v3::requested() {
            if let Some(scene)=self.scene.as_mut() {
                if let Some(mut probe)=scene.v3_probe.take() {
                    match probe.publish(v1_ok) {
                        Ok(())=>valid=true,
                        Err(why)=>probe.fail(&why),
                    }
                }
                scene.v3_close("missing final proof");
            }else{super::v3::abort("no scene at finalization");}
        }
        eprintln!("V219 closed valid={valid}");
        if super::v3::launched() {
            super::lab218::close_part("V3", valid);
        }
    }
    pub(super) fn abort_v3(&mut self,why:&str) {
        if super::v3::launched() {
            if let Some(scene)=self.scene.as_mut(){scene.v3_close(why);}
            else {super::v3::abort(why);}
        }
    }

fn diagnostic(&mut self,cmd:&CommandBufferRef,mut trial:Option<&mut Trial>) {
    if let Some(scene)=self.scene.as_mut(){
            scene.v3_active = super::v3::requested() && trial.as_ref().is_some_and(|t| t.diagnostic);
            if scene.v3_active && scene.v3_probe.is_none() {
                scene.v3_probe = super::v3::Probe::open(&self.d).map(Box::new);
            }
            if super::v3::launched() {
                self.abort_v3("drawable canceled before submission");
                if let Some(t) = trial.as_mut() { t.interrupt(); }
            }

    }
    if let Some(t)=trial.as_mut().filter(|t| t.diagnostic) {
            // V3-219: include the very last submitted frame. No extra waits.
            if super::v3::launched() {
                if let Some(scene) = &mut self.scene {
                    if let Some(mut probe) = scene.v3_probe.take() {
                        if let Err(why) = probe.finish(cmd, scene.experiment218, scene.v3_city()) {
                            probe.fail(&why);
                            scene.v3_close(&why);
                            t.interrupt();
                        } else {
                            scene.v3_probe=Some(probe);
                        }
                    } else {
                        scene.v3_close("missing probe or interrupted setup");
                        t.interrupt();
                    }
                } else {
                    super::v3::abort("missing scene");
                    t.interrupt();
                }
            }

    }
}
}
}

#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/05/R7/V3/mirror/mod.rs"] mod mirror;

#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/reviews/R6/05/input/V1/mirror/mirror_parent.rs"] mod mirror_parent;
