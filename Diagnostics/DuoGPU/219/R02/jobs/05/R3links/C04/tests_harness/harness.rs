// rustc-only self-test: C04 R3 table (read-only include) + R3links module.
#![allow(dead_code)]
mod world {
    use std::ops::Range;
    #[repr(C)]
    #[derive(Clone, Copy)]
    pub struct Vertex { pub p: [f32; 3], pub n: [f32; 3], pub paint: [f32; 4], pub part: f32 }
    pub struct Tile { pub center: glam::Vec3, pub radius: f32, pub reach: f32, pub id: usize, pub far: Range<u32> }
}
#[path = "../../../R3/C04/src/c04b219.rs"]
mod c04b219;
#[path = "../src/c04links219.rs"]
mod c04links219;
