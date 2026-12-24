pub mod world {
    use glam::Vec3; use std::ops::Range;
    #[derive(Clone, Copy)] pub struct Vertex { pub p:[f32;3], pub n:[f32;3], pub paint:[f32;4], pub part:f32 }
    pub struct Tile { pub center:Vec3, pub radius:f32, pub reach:f32, pub id:usize, pub far:Range<u32> }
    #[derive(Default)] pub struct Mesh { pub vertices:Vec<Vertex>, pub indices:Vec<u32>, pub tiles:Vec<Tile>, pub scenery:Vec<Tile> }
    pub mod survey { use super::*; pub struct FacadeVertex;
      impl FacadeVertex { // verbatim from graphics/src/world/survey.rs:60-69
        pub(crate) fn supports(m:&Mesh)->bool{ !m.scenery.is_empty() && m.tiles.is_empty() && !m.vertices.is_empty() && m.vertices.iter().all(Self::eligible) }
        fn eligible(v:&Vertex)->bool{ let k=v.paint[3]; v.part==3.5 && (k as i8 as f32).to_bits()==k.to_bits() } } }
}
pub mod apple { pub mod frustum; }
