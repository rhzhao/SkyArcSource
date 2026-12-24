//! SkyArc city pages as the hierarchy wants them: which triangles may be
//! reduced, which faces look the same, and where the terrain is.
use crate::simplify::{Face, Glow};
use crate::vec::V3;
use std::collections::HashMap;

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
pub fn input(v: &[[f32; 11]], i: &[u32], ground: Option<&dyn Fn(f32, f32) -> Option<f32>>) -> Input {
    let p: Vec<[f32; 3]> = v.iter().map(|v| [v[0], v[1], v[2]]).collect();
    let (ids, positions) = crate::dag::weld(&p);
    let mut map = HashMap::new();
    let (mut faces, mut sample) = (vec![], vec![]);
    let (mut corners, mut face) = (Vec::with_capacity(i.len()), Vec::with_capacity(i.len() / 3));
    for (n, t) in i.chunks_exact(3).enumerate() {
        let v = [0, 1, 2].map(|k| &v[t[k] as usize]);
        let (k, part) = (v[0][9], v[0][10]);
        // Only flat, static, opaque architecture may be reduced. Ribbons use
        // road coordinates, other parts are animated, emissive or smooth.
        let flat = v[0][3..] == v[1][3..] && v[0][3..] == v[2][3..];
        let free = flat
            && (k * 4.).fract() == 0. && (0. ..=127.).contains(&k)
            && matches!(part, 1. | 3. | 3.5 | 8. | 9.)
            // 51 and 52 are the running water of the fountains.
            && !(part == 3.5 && ((24. ..=27.).contains(&k) || k == 51. || k == 52.))
            // Paving lies centimetres above terrain that changes its own
            // level of detail while flying. Any reduction lets grass through.
            && !ground.is_some_and(|h| hugs(v, h));
        let f = if free {
            let normal = if v[0][3..6] == [0.6, -0.8, 0.] { [0; 3] } else { [v[0][3], v[0][4], v[0][5]].map(|c| (c * 127.).round() as i8) };
            let key = ([v[0][6], v[0][7], v[0][8]].map(f32::to_bits), k.to_bits(), part.to_bits(), normal);
            *map.entry(key).or_insert_with(|| {
                // Different part families never blend into each other cheaply.
                let material = (k * 4.) as u16 | ((part * 2.) as u16) << 9;
                // Families that call facade_glass or window_sky in the shaders.
                let gloss = part == 8. || (part == 3.5 && matches!(k as u8, 1..=5 | 32 | 37 | 54..=60 | 63));
                let glow = match k as u8 {
                    37 | 59 if part == 3.5 => Glow::Rooms,
                    47 | 53 if part == 3.5 => Glow::Lamp,
                    32 | 49 if part == 3.5 => Glow::Place,
                    _ => Glow::None,
                };
                faces.push(Face { rgb: [v[0][6], v[0][7], v[0][8]], material, normal, gloss, glow, fixed: false });
                sample.push(t[0]);
                faces.len() as u32 - 1
            })
        } else {
            faces.push(Face { rgb: [0.1; 3], material: 255, normal: [0; 3], gloss: false, glow: Glow::None, fixed: true });
            sample.push(n as u32 | FIXED);
            faces.len() as u32 - 1
        };
        corners.extend([ids[t[0] as usize], ids[t[1] as usize], ids[t[2] as usize]]);
        face.push(f);
    }
    Input { positions, corners, face, faces, sample }
}

/// Terrain triangles by 64 m column.
pub struct Ground {
    p: Vec<V3>,
    tris: Vec<[u32; 3]>,
    cells: HashMap<(i32, i32), Vec<u32>>,
}
impl Ground {
    const CELL: f64 = 64.;
    /// Terrain vertices start with their position.
    pub fn new(v: &[[f32; 11]], i: &[u32]) -> Self {
        let p: Vec<V3> = v.iter().map(|v| V3(v[0] as f64, v[1] as f64, v[2] as f64)).collect();
        let tris: Vec<[u32; 3]> = i.chunks_exact(3).map(|t| [t[0], t[1], t[2]]).collect();
        let mut cells = HashMap::<_, Vec<u32>>::new();
        for (i, t) in tris.iter().enumerate() {
            let [a, b, c] = t.map(|v| p[v as usize]);
            let (lo, hi) = (a.min(b).min(c), a.max(b).max(c));
            for x in Self::cell(lo.0)..=Self::cell(hi.0) {
                for z in Self::cell(lo.2)..=Self::cell(hi.2) { cells.entry((x, z)).or_default().push(i as u32); }
            }
        }
        Self { p, tris, cells }
    }
    pub fn height(&self, x: f32, z: f32) -> Option<f32> {
        let (x, z) = (x as f64, z as f64);
        let mut top: Option<f64> = None;
        for &i in self.cells.get(&(Self::cell(x), Self::cell(z)))? {
            let [a, b, c] = self.tris[i as usize].map(|v| self.p[v as usize]);
            let (e, f) = (b - a, c - a);
            let det = e.0 * f.2 - e.2 * f.0;
            if det.abs() < 1e-9 { continue; }
            let (dx, dz) = (x - a.0, z - a.2);
            let (u, v) = ((dx * f.2 - dz * f.0) / det, (e.0 * dz - e.2 * dx) / det);
            if u >= -1e-6 && v >= -1e-6 && u + v <= 1. + 1e-6 {
                let y = a.1 + e.1 * u + f.1 * v;
                top = Some(top.map_or(y, |t| t.max(y)));
            }
        }
        top.map(|t| t as f32)
    }
    fn cell(x: f64) -> i32 { (x / Self::CELL).floor() as i32 }
    pub fn near(&self, lo: V3, hi: V3, out: &mut Vec<[V3; 3]>) {
        let mut ids: Vec<u32> = vec![];
        for x in Self::cell(lo.0)..=Self::cell(hi.0) {
            for z in Self::cell(lo.2)..=Self::cell(hi.2) { ids.extend(self.cells.get(&(x, z)).into_iter().flatten()); }
        }
        ids.sort_unstable();
        ids.dedup();
        for i in ids {
            let t = self.tris[i as usize].map(|v| self.p[v as usize]);
            let (a, b) = (t[0].min(t[1]).min(t[2]), t[0].max(t[1]).max(t[2]));
            if (0..3).all(|k| a.axis(k) <= hi.axis(k) && b.axis(k) >= lo.axis(k)) { out.push(t); }
        }
    }
}

