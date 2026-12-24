//! Pages dumped by the engine's own loader (lod01.rs), little endian.
use std::path::Path;

#[derive(Clone, Copy)]
pub struct Tile {
    pub c: [f32; 3],
    pub r: f32,
    pub reach: f32,
    pub range: [u32; 2],
}
pub struct Raw {
    pub id: usize,
    /// p, n, paint, part
    pub v: Vec<[f32; 11]>,
    pub i: Vec<u32>,
    pub tiles: Vec<Tile>,
}
pub fn load(dir: &Path, id: usize) -> Raw {
    let b = std::fs::read(dir.join(format!("page{id:02}.bin"))).unwrap();
    assert_eq!(&b[..8], b"SKYPAGE1");
    let u = |o: usize| u32::from_le_bytes(b[o..o + 4].try_into().unwrap());
    let f = |o: usize| f32::from_le_bytes(b[o..o + 4].try_into().unwrap());
    let (nv, ni, nt) = (u(8) as usize, u(12) as usize, u(16) as usize);
    let mut o = 20;
    let v = (0..nv)
        .map(|k| std::array::from_fn(|j| f(o + k * 44 + j * 4)))
        .collect();
    o += nv * 44;
    let i = (0..ni).map(|k| u(o + k * 4)).collect();
    o += ni * 4;
    let tiles = (0..nt)
        .map(|k| {
            let q = o + k * 28;
            Tile { c: [f(q), f(q + 4), f(q + 8)], r: f(q + 12), reach: f(q + 16), range: [u(q + 20), u(q + 24)] }
        })
        .collect();
    assert_eq!(b.len(), o + nt * 28);
    Raw { id, v, i, tiles }
}
