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
#[path = "v219.rs"]
mod v219;
#[test]
fn c04_build_matches_parent_layout() {
    use glam::Vec3;
    use world::{Tile, Vertex};
    let mut vs = vec![];
    let mut ix = vec![];
    for b in 0..200u32 {
        let x = (b % 20) as f32 * 11.;
        let z = (b / 20) as f32 * 11.;
        for (dx, dz) in [(0., 0.), (8., 0.), (8., 8.), (0., 8.)] {
            let i = vs.len() as u32;
            for (u, y) in [(0., 5.), (1., 5.), (1., 15.), (0., 15.)] {
                let _ = u;
                vs.push(Vertex { p: [x + dx, y, z + dz], n: [0.6, -0.8, 0.], paint: [0.5, 0.5, 0.5, 1.], part: 3.5 });
            }
            vs.last_mut().unwrap().p[0] += 0.;
            ix.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
        }
    }
    let n = ix.len() as u32;
    let tiles = vec![Tile { center: Vec3::ZERO, radius: 1., reach: f32::INFINITY, id: 0, far: 0..n }];
    let page = v219::Page::build_c04(&vs, &ix, &tiles).expect("c04 page");
    assert!(page.matches(&tiles, n));
}
