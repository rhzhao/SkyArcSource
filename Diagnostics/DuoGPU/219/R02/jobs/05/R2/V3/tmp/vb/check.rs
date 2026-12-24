#![allow(unused)]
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
mod frame {pub struct Uniforms {pub vp:[f32;16],pub origin:[f32;4],pub size:[f32;4],pub flap:[f32;4],pub seat:[f32;4]}}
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
struct Scene {inputs:Inputs,block_count:usize,rt:Option<(Programs,Trace)>,daylight:Option<Programs>,nocturnal:Option<Programs>,clear_dusk:Option<Programs>,experiment218:super::lab218::Stats, city:Vec<Geometry>,alpha:DepthStencilState,v3_probe:Option<Box<super::v3::Probe>>,v3_active:bool }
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
fn hiz_observe219(&self,_:&super::hiz219::Observer,_:&DeviceRef,_:&CommandBufferRef,_:&Targets,_:&Uniforms,_:&Programs,_:(),_:impl Fn(&Tile)->bool,_:[u32;4],_:&[super::hiz219::Query])->Result<super::hiz219::Observation,String>{unimplemented!()}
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
                    probe.issue(d, cmd, t.size, v.period, self.experiment218.library, slots, summary, expected, &parents, &self.city, pipes, &self.alpha, |e| {
                        // Same VS globals, ridge sampler, block table and lengths.
                        // No fragment execution, acceleration structure or RT lookup.
                        send(e,&u);
                        self.inputs.bind(e);
                        let sizes=hardware.unwrap().1.sizes_for(self.block_count,
                            u.flap[3]>0.5,u.seat[2]< -5.0);
                        e.set_vertex_bytes(20,12,sizes.as_ptr().cast());
                    }, |observer, stamp, queries| {
                        self.hiz_observe219(observer, d, cmd, t, &u, pipes, focus,
                            |tile| visible(&clip, tile), stamp, queries)
                    }, )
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
        use geometry::v219::{Mode as CityMode, View as CityView};
        let mode219 = match super::lab218::arm() {
            Arm::VS => Some(CityMode::Split),
            Arm::VO => Some(CityMode::Observe),
            Arm::V => Some(CityMode::Cull),
            _ => None,
        };
        let requested219 = mode219.filter(|_| measured && !v.preview && !v.map && !map);
        // All-or-nothing before the first draw. An invalid late page
        // must not leave an earlier page culled or submitted twice.
        let plan219 = requested219.and_then(|mode| {
            if mode == CityMode::Cull && !geometry::v219::EDGE_ENABLED { return None; }
            let view = CityView::new(&u.vp, &u.origin)?;
            let mut any = false;
            for m in &self.city {
                if m.facade {
                    m.cuts219()?;
                    any = true;
                } else if m.generation219() != 0 {
                    return None;
                }
            }
            any.then_some((mode, view))
        });
        if let Some((mode, view)) = plan219 {
            let mut audit = geometry::v219::Frame::default();
            let stats = &mut self.experiment218;
            for (page, m) in self.city.iter().enumerate() {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                let selected = |t: &Tile| visible(&clip, t) && range(t, detail);
                if let Some(table) = m.cuts219() {
                    let c = table.submit(page, &m.scenery, mode, &view, selected, &mut audit, |ix| m.draw(e, ix));
                    stats.batches += c.batches;
                    stats.rejected += c.rejected;
                    stats.selected += c.selected;
                    stats.triangles += c.triangles;
                    if mode == CityMode::Cull {
                        continue;
                    }
                } else {
                    audit.check(page, m.main_index_bytes219(), 0, &m.scenery, selected, None);
                }
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
            if !audit.finish(mode, stats.batches, stats.rejected, stats.selected, stats.triangles) {
                stats.batches = 0;
                stats.rejected = u32::MAX;
            }
        } else {
            if let Some(mode) = requested219 {
                self.experiment218.rejected = u32::MAX;
                geometry::v219::Frame::default().finish(mode, 0, u32::MAX, 0, 0);
            }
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
        if let Some((p,_))=self.rt.as_mut(){p.v3_depth=None; p.hiz_depth219=None;}
        for p in self.daylight.iter_mut().chain(self.clear_dusk.iter_mut()) {
            p.v3_depth=None; p.hiz_depth219=None;
        }
        #[cfg(any(target_os = "ios", test))]
        if let Some(p)=self.nocturnal.as_mut(){p.v3_depth=None; p.hiz_depth219=None;}
    }
}

struct Renderer {scene:Option<Scene>,d:Device}
struct Trial {diagnostic:bool}
impl Trial {fn interrupt(&mut self){}}
impl Renderer {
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
                if scene.v3_active {
                    scene.v3_close("drawable canceled before submission");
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
                        } else if probe.sealed() {
                            scene.v3_close("sealed");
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
mod hiz219;