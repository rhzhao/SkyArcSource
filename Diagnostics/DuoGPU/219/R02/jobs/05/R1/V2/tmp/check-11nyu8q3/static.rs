#![allow(dead_code,unused)]
use metal::*;
mod lab218 {#[derive(PartialEq)] pub enum Arm{VO} pub fn arm()->Arm{Arm::VO}}
mod frame {pub struct Uniforms {pub vp:[f32;16],pub origin:[f32;4],pub size:[f32;4]}}
mod pipeline {
    use metal::*;
    pub const COLOR:MTLPixelFormat=MTLPixelFormat::BGRA8Unorm_sRGB;
    pub const DEPTH:MTLPixelFormat=MTLPixelFormat::Depth32Float;
    pub struct Programs {pub ridge:RenderPipelineState,pub land:RenderPipelineState}
}
mod render {
    use metal::*;
    pub fn shared(_: &DeviceRef,_:u64)->Result<Buffer,String>{unimplemented!()}
    pub fn buffer(_: &DeviceRef,_:&[u8])->Option<Buffer>{unimplemented!()}
    pub fn texture(_: &DeviceRef,_:[u32;2],_:MTLPixelFormat,_:bool)->Option<Texture>{unimplemented!()}
}
mod hiz219;
mod geo_stub {
    use metal::*; use std::ops::Range;
    use glam::Vec3;
    pub const DETAIL:f32=6400.;
    pub const SLOTS:usize=168;
    pub struct Tile {pub center:Vec3, pub id:usize, pub far:Range<u32>}
    pub struct Vertex {pub p:[f32;3],pub part:f32,pub paint:[f32;4]}
    pub struct Mesh {pub indices:Vec<u32>,pub vertices:Vec<Vertex>}
    pub struct Geometry {pub facade:bool,pub scenery:Vec<Tile>,pub tiles:Vec<Tile>,pub cut:u32,hiz_solid219:Vec<bool>}
    impl Geometry {
        pub fn draw(&self,e:&RenderCommandEncoderRef, ix:Range<u32>) {}
        fn mask(m: &Mesh, facade: bool)->Vec<bool> {

        let hiz_solid219 = if facade && super::hiz219::enabled() && m.indices.len() % 3 == 0 {
            m.indices.chunks_exact(3).map(|tri| {
                let Some(a) = m.vertices.get(tri[0] as usize) else { return false };
                let k = a.paint[3];
                tri.iter().all(|&i| m.vertices.get(i as usize).is_some_and(|v| {
                    super::hiz219::solid(v.part, v.paint[3]) && v.paint[3] == k
                        && v.p.iter().all(|x| x.is_finite())
                }))
            }).collect::<Vec<bool>>()
        } else {
            Vec::new()
        };

          hiz_solid219
        }

    pub(super) fn hiz_query219(&self, first: u32, count: u32, bounds: [f32;6])
        -> super::hiz219::Query {
        super::hiz219::Query {
            bounds,
            opaque_static: self.facade && super::hiz219::trusted(&self.hiz_solid219, first, count),
        }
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
    struct Scene {stream:Stream,land:Geometry,opaque:DepthStencilState}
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
        observer.encode(d, cmd, t.size, u, stamp, queries, |e| {
            self.bind(e, u, t);
            e.set_fragment_texture(8, Some(&t.mirror));
            e.set_depth_stencil_state(&self.opaque);
            e.set_render_pipeline_state(&pipes.ridge);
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
            e.set_render_pipeline_state(&pipes.land);
            for (_, m) in &fine {
                m.draw(e, 0..m.cut);
            }
        })
    }

    }
}
