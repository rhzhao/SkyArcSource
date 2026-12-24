#![allow(unused)]
mod world {
    use super::*;
    use std::ops::Range;
    use bytemuck::{Pod,Zeroable};
    use glam::Vec3;
    pub const TILE_COUNT:usize=48*48;
    #[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/05/R4/V1/tmp/checks-49x_uo70/types/survey.rs"]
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
    struct Scene{experiment218:super::lab218::Stats,city:Vec<Geometry>,receipt219:Option<geometry::v219::Receipt>,edges219:geometry::v219::Edges}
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

        }
    }
}
