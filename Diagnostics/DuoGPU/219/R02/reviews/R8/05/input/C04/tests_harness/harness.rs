// Standalone CPU self-test harness for src/c04b219.rs (rustc only, no cargo,
// no crates). Provides the two world types and a tiny glam::Vec3 shim.
#![allow(dead_code)]
mod world {
    use std::ops::Range;
    #[repr(C)]
    #[derive(Clone, Copy)]
    pub struct Vertex { pub p: [f32; 3], pub n: [f32; 3], pub paint: [f32; 4], pub part: f32 }
    pub struct Tile { pub center: glam::Vec3, pub radius: f32, pub reach: f32, pub id: usize, pub far: Range<u32> }
}
#[path = "../src/c04b219.rs"]
mod c04b219;
#[path = "../src/c04mirror219.rs"]
mod c04mirror219;
#[path = "../src/c04locality219.rs"]
mod c04locality219;
#[path = "../src/c04oblique219.rs"]
mod c04oblique219;
#[path = "../src/c04bind219.rs"]
mod c04bind219;
