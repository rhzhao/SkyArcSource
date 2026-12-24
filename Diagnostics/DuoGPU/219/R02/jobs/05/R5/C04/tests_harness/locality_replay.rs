// rustc-only replay of src/c04locality219.rs on a real page dumped by
// tools/dump_page.py: first-use reorder with corner-by-corner self-check,
// parent spans before/after, and LRU line fetches (24 B FacadeVertex,
// 128 B lines, 64 and 256 lines). Model upper bound only.
#![allow(dead_code)]
mod world {
    use std::ops::Range;
    #[derive(Clone, Copy)]
    pub struct Vertex { pub p: [f32; 3], pub n: [f32; 3], pub paint: [f32; 4], pub part: f32 }
    pub struct Tile { pub center: glam::Vec3, pub radius: f32, pub reach: f32, pub id: usize, pub far: Range<u32> }
}
#[path = "../src/c04locality219.rs"]
mod c04locality219;
use c04locality219::*;

fn main() {
    let path = std::env::args().nth(1).expect("page.bin");
    let b = std::fs::read(&path).unwrap();
    let mut at = 0usize;
    let mut u = || { let v = u32::from_le_bytes(b[at..at + 4].try_into().unwrap()); at += 4; v };
    let nv = u() as usize;
    let mut vs = Vec::with_capacity(nv);
    for _ in 0..nv {
        let f: Vec<f32> = (0..4).map(|_| f32::from_bits(u())).collect();
        vs.push(world::Vertex { p: [f[0], f[1], f[2]], n: [0.6, -0.8, 0.], paint: [0.5, 0.5, 0.5, f[3]], part: 3.5 });
    }
    let ni = u() as usize;
    let ix: Vec<u32> = (0..ni).map(|_| u()).collect();
    let nt = u() as usize;
    let tiles: Vec<world::Tile> = (0..nt).map(|i| {
        let (a, e, r) = (u(), u(), f32::from_bits(u()));
        world::Tile { center: glam::Vec3::ZERO, radius: 1., reach: r, id: i, far: a..e }
    }).collect();
    let (nv2, ni2) = reorder_first_use(&vs, &ix).expect("self-check");
    assert_eq!(nv2.len(), vs.len());
    let s0 = spans(&ix, &tiles).unwrap();
    let s1 = spans(&ni2, &tiles).unwrap();
    let m0 = (lru_misses(&ix, 24, 128, 64), lru_misses(&ix, 24, 128, 256));
    let m1 = (lru_misses(&ni2, 24, 128, 64), lru_misses(&ni2, 24, 128, 256));
    let ideal = (nv as u64 * 24 + 127) / 128;
    println!("{path} verts={nv} indices={ni} parents={nt} span_max {}->{} u16_parents {}/{}->{}/{} lru64 {}->{} lru256 {}->{} ideal_lines={ideal}",
        s0.max_span, s1.max_span, s0.parents_u16, s0.parents, s1.parents_u16, s1.parents, m0.0, m1.0, m0.1, m1.1);
}
