// rustc-only replay of src/c04b219.rs on a real page dumped by tools/dump_page.py.
// Prints run counts for exact (ONE-like), DEFAULT and FINE and checks every
// invariant (concatenation, exact boxes, key). Usage: replay page.bin
#![allow(dead_code)]
mod world {
    use std::ops::Range;
    #[derive(Clone, Copy)]
    pub struct Vertex { pub p: [f32; 3], pub n: [f32; 3], pub paint: [f32; 4], pub part: f32 }
    pub struct Tile { pub center: glam::Vec3, pub radius: f32, pub reach: f32, pub id: usize, pub far: Range<u32> }
}
#[path = "../src/c04b219.rs"]
mod c04b219;
use c04b219::*;

fn main() {
    let path = std::env::args().nth(1).expect("page.bin");
    let b = std::fs::read(path).unwrap();
    let mut at = 0usize;
    let mut u32n = || { let v = u32::from_le_bytes(b[at..at + 4].try_into().unwrap()); at += 4; v };
    let nv = u32n() as usize;
    let mut vs = Vec::with_capacity(nv);
    for _ in 0..nv {
        let f: Vec<f32> = (0..4).map(|_| f32::from_bits(u32n())).collect();
        vs.push(world::Vertex { p: [f[0], f[1], f[2]], n: [0.6, -0.8, 0.], paint: [0.5, 0.5, 0.5, f[3]], part: 3.5 });
    }
    let ni = u32n() as usize;
    let ix: Vec<u32> = (0..ni).map(|_| u32n()).collect();
    let nt = u32n() as usize;
    let tiles: Vec<world::Tile> = (0..nt).map(|i| {
        let (a, e, r) = (u32n(), u32n(), f32::from_bits(u32n()));
        world::Tile { center: glam::Vec3::ZERO, radius: 1., reach: r, id: i, far: a..e }
    }).collect();
    let exact = Params { min_tris: 1, max_extent: -1., max_tris: 0 };
    for (name, p) in [("exact", exact), ("c04", COARSE), ("c04s", DEFAULT)] {
        let t = table(&vs, &ix, &tiles, p).expect("table");
        assert!(t.matches(&tiles, ni as u32));
        let mut diag = 0f64;
        for (i, tile) in tiles.iter().enumerate() {
            let runs = t.of_parent(i);
            assert!(check(runs, &tile.far));
            for r in runs {
                let mut bb = [f32::INFINITY, f32::INFINITY, f32::INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY];
                for &k in &ix[r.ix.start as usize..r.ix.end as usize] {
                    let p = vs[k as usize].p;
                    for j in 0..3 { bb[j] = bb[j].min(p[j]); bb[j + 3] = bb[j + 3].max(p[j]); }
                }
                assert_eq!(bb, r.bounds);
                diag += (r.ix.len() / 3) as f64 * ((bb[3] - bb[0]) as f64).hypot((bb[5] - bb[2]) as f64);
            }
        }
        let wet = t.runs.iter().filter(|r| r.class.wet).count();
        let ribbon = t.runs.iter().filter(|r| r.class.ribbon).count();
        println!("rust {name}: runs={} wet={wet} ribbon={ribbon} diag_m_trimean={:.1}", t.runs.len(), diag / (ni / 3) as f64);
    }
}
