#![allow(unused)]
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
let (measured,map,hardware,focus,clip)=(true,false,Some(()),(),());
let visible=|_:&(),_:&Tile|true;
let range=|_:&Tile,_:f32|true;
        // V3-219 observer: no state from the witness encoder flows into the main pass.
        if measured && self.v3_active && !map && !v.map && !v.preview {
            if let Some(mut probe) = self.v3_probe.take() {
                probe.pending = Some((|| {
                    if !v.vp.is_finite() || !v.rays || hardware.is_none() {
                        return Err("invalid VO camera or missing hardware RT".to_owned());
                    }
                    let mut slots = Vec::new();
                    let mut bad_parent = false;
                    for (page, m) in self.city.iter().enumerate() {
                        m.visit219(page, &u.vp, &u.origin,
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
                            });
                    }
                    if bad_parent { return Err("V3 wrong parent or PSO".to_owned()); }
                    probe.issue(d, cmd, t.size, v.period, slots, &self.city, pipes, &self.alpha, |e| {
                        self.bind(e, &u, t);
                        e.set_fragment_texture(8, Some(&t.mirror));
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
        if v3_tap { geometry::v219::v3_begin(); }
        // V219 city begin
        use super::lab218::Arm;
        use geometry::v219::{Mode as CityMode, View as CityView};
        let mode219 = match super::lab218::arm() {
            Arm::VS => Some(CityMode::Split),
            Arm::VO => Some(CityMode::Observe),
            Arm::V => Some(CityMode::Cull),
            _ => None,
        };
        let plan219 = mode219
            .filter(|_| measured && !v.preview && !v.map && !map)
            .and_then(|mode| CityView::new(&u.vp, &u.origin).map(|view| (mode, view)));
        if let Some((mode, view)) = plan219 {
            let stats = &mut self.experiment218;
            for (page, m) in self.city.iter().enumerate() {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                let selected = |t: &Tile| visible(&clip, t) && range(t, detail);
                if let Some(table) = m.cuts219() {
                    let c = table.submit(page, &m.scenery, mode, &view, selected, |ix| m.draw(e, ix));
                    stats.batches += c.batches;
                    stats.rejected += c.rejected;
                    stats.selected += c.selected;
                    stats.triangles += c.triangles;
                    if mode != CityMode::Observe {
                        continue;
                    }
                }
                subset(m, e, &m.scenery, selected);
            }
        } else {
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
        }
        if v3_tap {
            let observed = geometry::v219::v3_end();
            if let Some(probe) = self.v3_probe.as_mut() {
                probe.check_visit(observed.as_deref());
            }
        }

}
}
struct Renderer {scene:Option<Scene>}
struct Trial {diagnostic:bool}
impl Trial {fn interrupt(&mut self){}}
impl Renderer {
fn diagnostic(&mut self,cmd:&CommandBufferRef,mut trial:Option<&mut Trial>) {
    if let Some(scene)=self.scene.as_mut(){
        scene.v3_active=scene.v3_probe.is_some() && trial.as_ref().is_some_and(|t| t.diagnostic);
                if scene.v3_active {
                    if let Some(mut probe) = scene.v3_probe.take() {
                        probe.fail("drawable canceled before submission");
                        if let Some(t) = trial.as_mut() { t.interrupt(); }
                    }
                }

    }
    if let Some(t)=trial.as_mut().filter(|t| t.diagnostic) {
            // V3-219: include the very last submitted frame. No extra waits.
            if let Some(scene) = &mut self.scene {
                if let Some(probe) = scene.v3_probe.as_mut() {
                    if let Err(why) = probe.finish(cmd, scene.experiment218) {
                        probe.fail(&why);
                        t.interrupt();
                        scene.v3_probe = None;
                    } else if probe.sealed() {
                        scene.v3_probe = None;
                    }
                } else if super::v3::requested() {
                    // Explicit request but setup failed. No partial collection.
                    t.interrupt();
                }
            }

    }
}
}
}
mod hiz219;