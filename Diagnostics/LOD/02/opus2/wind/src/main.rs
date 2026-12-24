//! opus2 · how are the reducible faces of the city wound, and which store a normal?
mod page;
use page::load;
use sky_lod::{city::{input, Ground}, dag::parallel, simplify::{parts, Tri}, vec::V3};
fn main() {
    let dir = std::path::Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/data/pages");
    let g = load(dir, 99);
    let ground = Ground::new(&g.v, &g.i);
    let height = |x: f32, z: f32| ground.height(x, z);
    println!("page,free_tris,marker,stored,gloss_marker,gloss_stored,m2_outward,m2_inward,m2_sheet,tris_outward,tris_inward,tris_sheet,stored_agrees,stored_against");
    for l in parallel(&(0..=22usize).collect::<Vec<_>>(), 4, |&id| {
        let r = load(dir, id);
        let n = input(&r.v, &r.i, Some(&height));
        let p = |v: u32| V3::of(n.positions[v as usize]);
        let t: Vec<Tri> = n.corners.chunks_exact(3).zip(&n.face).map(|(c, &face)| Tri { v: [c[0], c[1], c[2]], face }).collect();
        let part = parts(n.positions.len(), &t);
        let mut mid = vec![(V3::default(), 0.); n.positions.len()];
        for t in &t { let m = &mut mid[part[t.v[0] as usize] as usize]; let [a, b, c] = t.v.map(p); *m = (m.0 + a + b + c, m.1 + 3.); }
        let mut vol = vec![(0f64, 0f64); n.positions.len()];
        for t in &t { let k = part[t.v[0] as usize] as usize; let [a, b, c] = t.v.map(p); let m = (b - a).cross(c - a); vol[k].0 += (a - mid[k].0 * (1. / mid[k].1)).dot(m) / 6.; vol[k].1 += m.len() * 0.5; }
        let (mut k, mut m2, mut nt) = ([0u64; 4], [0f64; 3], [0u64; 3]);
        let mut agree = [0u64; 2];
        for t in t.iter().filter(|t| !n.faces[t.face as usize].fixed) {
            let f = &n.faces[t.face as usize];
            k[usize::from(f.normal != [0; 3]) + 2 * usize::from(f.gloss)] += 1;
            let [a, b, c] = t.v.map(p); let m = (b - a).cross(c - a);
            let (v, s) = vol[part[t.v[0] as usize] as usize];
            let w = if v.abs() < 1e-3 * s.powf(1.5) { 2 } else if v > 0. { 0 } else { 1 };
            m2[w] += m.len() * 0.5; nt[w] += 1;
            if f.normal != [0; 3] { agree[usize::from(m.dot(V3(f.normal[0] as f64, f.normal[1] as f64, f.normal[2] as f64)) < 0.)] += 1 }
        }
        format!("{id},{},{},{},{},{},{:.0},{:.0},{:.0},{},{},{},{},{}", k.iter().sum::<u64>(), k[0] + k[2], k[1] + k[3], k[2], k[3], m2[0], m2[1], m2[2], nt[0], nt[1], nt[2], agree[0], agree[1])
    }) { println!("{l}") }
}
