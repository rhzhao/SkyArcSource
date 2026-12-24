#![allow(dead_code)]
pub mod world {
    use glam::Vec3;
    use std::ops::Range;
    pub const SIDE: usize = 24;
    pub const TILE_COUNT: usize = SIDE * SIDE;
    pub const SPAN: f32 = 12. * 1024.;
    #[repr(C)] #[derive(Clone, Copy, Default)] pub struct Vertex { pub p: [f32; 11] }
    unsafe impl bytemuck::Pod for Vertex {}
    pub struct Tile { pub id: usize, pub center: Vec3, pub radius: f32, pub reach: f32, pub far: Range<u32> }
    #[derive(Default)]
    pub struct Mesh { pub vertices: Vec<Vertex>, pub indices: Vec<u32>, pub cut: u32, pub glass_start: u32,
        pub casters: Range<u32>, pub tiles: Vec<Tile>, pub scenery: Vec<Tile>, pub bake: lighting::Bake, pub atlas: Option<u8> }
    pub mod lighting { #[derive(Clone, Copy, Default)] pub struct Bake; }
    pub mod grove { pub fn ranges(t: u32, _: std::ops::Range<u32>, _: glam::Vec3, _: f32) -> (std::ops::Range<u32>, std::ops::Range<u32>) { (0..12, 0..t) } }
    pub mod survey {
        use super::{Mesh, Vertex};
        pub const FACADE_STRIDE: u64 = 16; pub const SURVEY_STRIDE: u64 = 16;
        #[derive(Clone, Copy)] #[repr(C)] pub struct FacadeVertex([u32; 4]); unsafe impl bytemuck::Pod for FacadeVertex {}
        #[derive(Clone, Copy)] #[repr(C)] pub struct SurveyVertex([u32; 4]); unsafe impl bytemuck::Pod for SurveyVertex {}
        impl FacadeVertex { pub fn supports(_: &Mesh) -> bool { false } pub fn encode(_: &Vertex) -> Self { FacadeVertex([0; 4]) } }
        impl SurveyVertex { pub fn quantize(_: &Vertex) -> Self { SurveyVertex([0; 4]) } }
        pub struct MirrorFlags; impl MirrorFlags { pub fn new(_: &Mesh, _: bool) -> Self { MirrorFlags } }
    }
    // Deterministic per id; some tiles are big enough that the 112 MiB budget binds.
    pub fn detailed_map(id: usize, bake: lighting::Bake, atlas: Option<u8>) -> Mesh {
        let n = if id % 29 == 0 { 0 } else { 8_000 + (id * 7919) % 190_000 };
        let trees = (id % 5) as u32 * 40;
        let n = n + trees as usize * (n > 0) as usize;
        let k = n / 2 * 3;
        std::thread::sleep(std::time::Duration::from_micros(200));
        Mesh { vertices: vec![Vertex::default(); n], indices: (0..k as u32).map(|i| i % n.max(1) as u32).collect(),
            glass_start: n.saturating_sub(trees as usize) as u32, bake, atlas, ..Default::default() }
    }
}
pub mod apple {
    pub mod render {
        use metal::{Buffer, DeviceRef};
        pub fn buffer(_: &DeviceRef, b: &[u8]) -> Option<Buffer> {
            let buf = Buffer::new(b.len() as u64);
            unsafe { std::ptr::copy_nonoverlapping(b.as_ptr(), buf.contents().cast(), b.len()) };
            Some(buf)
        }
        pub fn shared(_: &DeviceRef, n: u64) -> Result<Buffer, String> { Ok(Buffer::new(n)) }
    }
    #[cfg(patched)] #[path = "/Volumes/SkyArcStorage/Diagnostics/Materials211/jobs/STREAM/test/graphics/src/apple/geometry.rs"] pub mod geometry;
    #[cfg(not(patched))] #[path = "/Volumes/SkyArcStorage/Diagnostics/Materials211/frozen/graphics/src/apple/geometry.rs"] pub mod geometry;
    pub fn run() {
        use crate::world::*;
        use glam::Vec3;
        let d = metal::DeviceRef;
        let tiles: Vec<_> = (0..TILE_COUNT).map(|id| Tile { id, center: Vec3::new((id % SIDE) as f32 * 1024. + 512. - SPAN, 0., (id / SIDE) as f32 * 1024. + 512. - SPAN), radius: 760., reach: 0., far: 0..0 }).collect();
        let mut s = geometry::Stream::new(Default::default());
        let mut snap = |s: &geometry::Stream, tag: &str| {
            let mut k: Vec<_> = s.active.iter().map(|(id, g)| (*id, g.len, g.v.length())).collect();
            k.sort();
            let bytes: u64 = k.iter().map(|x| x.2).sum();
            println!("{tag} active={} vbytes={bytes} ids={:?}", k.len(), k.iter().map(|x| x.0).collect::<Vec<_>>());
        };
        s.advance(&d, &tiles, Vec3::ZERO, Vec3::ZERO, true); snap(&s, "settle0");
        let v = Vec3::new(240., 0., 60.);
        for f in 0..400 { let p = v * (f as f32 / 30.); s.advance(&d, &tiles, p, v, false); std::thread::sleep(std::time::Duration::from_micros(300)); }
        s.advance(&d, &tiles, v * (400. / 30.), v, true); snap(&s, "settle1");
        s.advance(&d, &tiles, Vec3::new(-9000., 0., 4000.), Vec3::ZERO, true); snap(&s, "settle2");
        s.advance(&d, &tiles, Vec3::X * 9000., Vec3::ZERO, true); snap(&s, "settle3");
        println!("pending={}", s.pending());
    }
}
fn main() { apple::run(); }
