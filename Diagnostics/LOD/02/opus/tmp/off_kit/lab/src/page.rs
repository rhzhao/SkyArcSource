//! Pages dumped by the engine's own loader (lod01.rs), little endian.
use sky_lod::simplify::Face;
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
/// Position, face and welding tables as the hierarchy wants them.
pub struct Input {
    pub positions: Vec<[f32; 3]>,
    pub corners: Vec<u32>,
    pub face: Vec<u32>,
    pub faces: Vec<Face>,
    /// A source vertex carrying the attributes of each face id.
    pub sample: Vec<u32>,
}
fn hugs(v: [&[f32; 11]; 3], height: &dyn Fn(f32, f32) -> Option<f32>) -> bool {
    let e = |a: usize, k: usize| v[a][k] - v[0][k];
    let n = [e(1, 1) * e(2, 2) - e(1, 2) * e(2, 1), e(1, 2) * e(2, 0) - e(1, 0) * e(2, 2), e(1, 0) * e(2, 1) - e(1, 1) * e(2, 0)];
    let l = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
    let m = [0, 1, 2].map(|k| (v[0][k] + v[1][k] + v[2][k]) / 3.);
    n[1].abs() > 0.7 * l && height(m[0], m[2]).is_some_and(|h| (m[1] - h).abs() < HUG)
}
/// Metres above terrain that still count as lying on it.
pub const HUG: f32 = 1.5;
/// Marks a face that keeps its own three source vertices. The rest of the
/// value is the source triangle.
pub const FIXED: u32 = 1 << 31;
/// `ground` gives the terrain height below a point.
pub fn input(r: &Raw, ground: Option<&dyn Fn(f32, f32) -> Option<f32>>) -> Input {
    let p: Vec<[f32; 3]> = r.v.iter().map(|v| [v[0], v[1], v[2]]).collect();
    let (ids, positions) = sky_lod::dag::weld(&p);
    let mut map = std::collections::HashMap::new();
    let (mut faces, mut sample) = (vec![], vec![]);
    let (mut corners, mut face) = (Vec::with_capacity(r.i.len()), Vec::with_capacity(r.i.len() / 3));
    for (n, t) in r.i.chunks_exact(3).enumerate() {
        let v = [0, 1, 2].map(|k| &r.v[t[k] as usize]);
        let (k, part) = (v[0][9], v[0][10]);
        // Only flat, static, opaque architecture may be reduced. Ribbons use
        // road coordinates, other parts are animated, emissive or smooth.
        let flat = v[0][3..] == v[1][3..] && v[0][3..] == v[2][3..];
        let free = flat
            && k.fract() == 0. && (0. ..=127.).contains(&k)
            && matches!(part, 1. | 3. | 3.5 | 8. | 9.)
            && !(part == 3.5 && (24. ..=27.).contains(&k))
            // Paving lies centimetres above terrain that changes its own
            // level of detail while flying. Any reduction lets grass through.
            && !ground.is_some_and(|h| hugs(v, h));
        let f = if free {
            let normal = if v[0][3..6] == [0.6, -0.8, 0.] { [0; 3] } else { [v[0][3], v[0][4], v[0][5]].map(|c| (c * 127.).round() as i8) };
            let key = ([v[0][6], v[0][7], v[0][8]].map(f32::to_bits), k.to_bits(), part.to_bits(), normal);
            *map.entry(key).or_insert_with(|| {
                // Different part families never blend into each other cheaply.
                let material = (k as u8) ^ ((part * 2.) as u8).wrapping_mul(31).wrapping_sub(217);
                // Families that call facade_glass or window_sky in the shaders.
                let gloss = part == 8. || (part == 3.5 && matches!(k as u8, 1..=5 | 32 | 37 | 54..=60 | 63));
                faces.push(Face { rgb: [v[0][6], v[0][7], v[0][8]], material, normal, gloss, fixed: false });
                sample.push(t[0]);
                faces.len() as u32 - 1
            })
        } else {
            faces.push(Face { rgb: [0.1; 3], material: 255, normal: [0; 3], gloss: false, fixed: true });
            sample.push(n as u32 | FIXED);
            faces.len() as u32 - 1
        };
        corners.extend([ids[t[0] as usize], ids[t[1] as usize], ids[t[2] as usize]]);
        face.push(f);
    }
    Input { positions, corners, face, faces, sample }
}
