#![allow(unused)]
mod world {
    use super::*;
    use std::ops::Range;
    use bytemuck::{Pod,Zeroable};
    use glam::Vec3;
    pub const TILE_COUNT:usize=48*48;
    #[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/05/R2/V1/tmp/checks-zknpkm0g/types/survey.rs"]
    pub mod survey;
#[repr(C)]
#[derive(Pod, Zeroable, Clone, Copy)]
pub struct Vertex {
    pub p: [f32; 3],
    pub n: [f32; 3],
    pub paint: [f32; 4],
    pub part: f32,
}
pub struct Tile {
    pub center: Vec3,
    pub radius: f32,
    pub reach: f32,
    pub id: usize,
    pub far: Range<u32>,
}

    pub struct Mesh { pub vertices:Vec<Vertex>, pub indices:Vec<u32>, pub scenery:Vec<Tile>,
       pub tiles:Vec<Tile>,pub glass_start:u32,pub cut:u32,pub casters:Range<u32> }
}
mod render {
    use metal::*;
    pub fn buffer(_: &DeviceRef, _: &[u8]) -> Option<Buffer> {unimplemented!()}
    pub fn shared(_: &DeviceRef, _: u64) -> Result<Buffer,String> {unimplemented!()}
}
mod lab218 {
    #[derive(Clone,Copy,PartialEq)]
    pub enum Arm{A,VS,VO,V,G}
    pub fn arm()->Arm{unimplemented!()}
    pub struct Stats { pub batches:u32,pub selected:u64,pub rejected:u32,pub triangles:u64 }
}
mod geometry;
mod scene {
    use super::{geometry::{self, Geometry},world::Tile};
    use std::ops::Range;
    use metal::*;
    use glam::{Mat4,Vec3,Vec4};
    struct Scene{experiment218:super::lab218::Stats,city:Vec<Geometry>}
    struct Pose{p:Vec3}
    struct Uniforms{vp:[f32;16],origin:[f32;4],atmosphere:[f32;4]}
    struct View{preview:bool,map:bool,vp:Mat4}
    struct Pipes{facade:RenderPipelineState}
    type Encoder=RenderCommandEncoderRef;
fn planes(vp: Mat4) -> [Vec4; 4] {
    let m = vp.transpose();
    let w = m.w_axis;
    [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
        .map(|p| p / p.truncate().length().max(1e-5))
}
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
        fn snapshot(&mut self,e:&Encoder,s:&Pose,v:&View,u:&Uniforms,eye:Vec3,
            map:bool,measured:bool,town:&RenderPipelineState,pipes:&Pipes,detail:f32) {
            let absolute=s.p+eye;
        let clip = planes(v.vp);
        let cutoff = if u.atmosphere[0] > 0. {
            u.atmosphere[0] * 1.35
        } else {
            f32::INFINITY
        };
        let visible = |sides: &[Vec4; 4], tile: &Tile| {
            let c = tile.center - s.p;
            (c - eye).length_squared() <= (cutoff + tile.radius).powi(2)
                && sides
                    .iter()
                    .all(|side| side.dot(c.extend(1.)) >= -tile.radius)
        };
        let range = |tile: &Tile, ratio: f32| {
            tile.center.distance_squared(absolute) <= (tile.reach * ratio + tile.radius).powi(2)
        };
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
            }
        } else {
            if let Some(mode) = requested219 {
                geometry::v219::Frame::default().finish(mode, 0, u32::MAX, 0, 0);
            }
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
        }
        if requested219.is_some() && self.experiment218.batches == 0 {
            // Impossible count pair. Empty coverage is not a VO proof.
            self.experiment218.rejected = u32::MAX;
        }

        }
    }
}
