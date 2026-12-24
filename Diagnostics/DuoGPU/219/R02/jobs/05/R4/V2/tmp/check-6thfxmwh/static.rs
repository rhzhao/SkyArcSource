#![allow(dead_code,unused)]
use metal::*;
extern crate self as sky_world;
#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/src218/crates/sky-world/src/kovik.rs"] pub mod kovik;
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
            hiz_depth219: (rt && super::hiz219::enabled()).then(||
                pipe("ridge_vs", "").and_then(|ridge|
                    pipe("land_vs", "").map(|land| (ridge, land)))),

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
mod geo_stub {
    mod v219 {pub fn shore(x:f32,z:f32)->f32 {crate::kovik::stage(x.into(),z.into()).unwrap_or(0.).max(0.) as f32+1.}}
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

        let hiz_solid219 = if let Some(page) = cuts219.as_ref().filter(|_| facade && super::hiz219::enabled()) {
            // C04 can split a long structure into smaller pieces, all
            // carrying the original water/ribbon/ground veto. Never promote
            // a locally dry piece of a wet structure. Linear ordered scan.
            let mut vetoes = page.hiz_veto219().peekable();
            let odd_short = m.vertices.len() <= 65536 && m.scenery.iter().any(|t| t.far.start % 2 != 0);
            super::hiz219::Targets219::build(generation219, m.indices.len(), odd_short, |tri| {
                let first = (tri*3) as u32;
                while vetoes.peek().is_some_and(|r| r.end <= first) { vetoes.next(); }
                if vetoes.peek().is_some_and(|r| r.contains(&first)) { return false; }
                m.indices[tri*3..tri*3+3].iter().all(|&i| m.vertices.get(i as usize).is_some_and(|v| {
                    if !super::hiz219::target(v.part, v.paint[3]) || !v.p.iter().all(|x| x.is_finite()) {
                        return false;
                    }
                    let level = sky_world::kovik::stage(v.p[0] as f64, v.p[2] as f64)
                        .unwrap_or(0.).max(0.);
                    // Preserve both exact and V1-rounded waterline vetoes.
                    v.p[1] > v219::shore(v.p[0], v.p[2]) && (v.p[1] as f64) > level + 1.
                }))
            })
        } else {
            Default::default()
        };

          hiz_solid219
        }

    pub(super) fn hiz_ready219(&self) -> bool {
        self.facade && self.cuts219().is_some()
            && self.hiz_solid219.widths_valid([self.main_index_bytes219(), self.index_bytes219()])
            && self.hiz_solid219.matches(self.generation219(), self.len)
    }

    pub(super) fn hiz_query219(&self, first: u32, count: u32, bounds: [f32;6])
        -> super::hiz219::Query {
        self.hiz_solid219.query(if self.facade { self.generation219() } else { 0 },
            self.len, [self.main_index_bytes219(), self.index_bytes219()], first, count, bounds)
    }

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
        fn bind(&self,e:&Encoder,u:&Uniforms,t:&Targets){}
    #[allow(clippy::too_many_arguments)]
    fn hiz_observe219(
        &self,
        observer: &super::hiz219::Observer, d: &DeviceRef, cmd: &CommandBufferRef,
        t: &Targets, u: &Uniforms, pipes: &Programs, focus: Vec3,
        in_view: impl Fn(&Tile) -> bool, stamp: [u32; 4], queries: &[super::hiz219::Query],
    ) -> Result<super::hiz219::Observation, String> {
        let lib = self.experiment218.library;
        let sha = match lib {
            1 => "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
            2 => "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
            3 => "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
            _ => return Err("V2 unknown library".into()),
        };
        if super::lab218::lib_origin(lib) != "A" || super::lab218::lib_sha(lib) != sha
            || !super::lab218::lib_note(lib).is_empty() || !super::lab218::partial().is_empty() {
            return Err("V2 unverified coverage".into());
        }
        let mut pages = [0u64; 22];
        if self.city.len() != 23 || self.city.first().is_none_or(|m| m.facade) {
            return Err("V2 missing base survey".into());
        }
        for (page,m) in self.city.iter().enumerate().skip(1) {
            if !m.hiz_ready219() || pages[..page-1].contains(&m.generation219())
                || (m.main_index_bytes219(),m.index_bytes219()) != (if page == 3 {2} else {4}, 4) {
                return Err("V2 stale or unbound compact page".into());
            }
            pages[page-1] = m.generation219();
        }
        pages.sort_unstable();
        let no_proposals = self.city[3].generation219();
        if queries.iter().any(|q| pages.binary_search(&q.generation).is_err()
            || (q.generation == no_proposals && q.opaque_static)) {
            return Err("V2 missing compact coverage".into());
        }
        let (ridge_depth, land_depth) = pipes.hiz_depth219.as_ref()
            .ok_or("V2 depth disabled")?.as_ref().map_err(|e| e.clone())?;
        observer.encode(d, cmd, t.size, u, stamp, queries, |e| {
            send(e, u);
            self.inputs.bind(e);
            e.set_depth_stencil_state(&self.opaque);
            e.set_render_pipeline_state(ridge_depth);
            subset(&self.land, e, &self.land.scenery, |t| in_view(t));
            let mut fine = Vec::with_capacity(geometry::SLOTS);
            subset(&self.land, e, &self.land.tiles, |t| {
                if !in_view(t) {
                    return false;
                }
                if t.center.distance_squared(focus) < geometry::DETAIL.powi(2) {
                    if let Some(m) = self.stream.active.get(&t.id) {
                        fine.push((t, m));
                        return false;
                    }
                }
                true
            });
            e.set_render_pipeline_state(land_depth);
            for (_, m) in &fine {
                m.draw(e, 0..m.cut);
            }
        })
    }

    }
}
