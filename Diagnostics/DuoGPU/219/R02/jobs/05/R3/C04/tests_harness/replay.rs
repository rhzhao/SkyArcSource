// rustc-only replay of src/c04b219.rs (R3, wet line = shore()) on a real page dumped by
// tools/dump_page.py. Checks every invariant (concatenation, exact boxes,
// 16-bit alignment, key, sample order, VS byte identity) and prints run
// counts and the J05-01 bypass occluder census. Usage: replay page.bin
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
    let short = vs.len() <= 65536;
    let exact = Params { min_tris: 1, max_extent: -1., hard_extent: f32::INFINITY, max_tris: 0 };
    for (name, p) in [("exact", exact), ("default", DEFAULT), ("r1", R1), ("coarse", COARSE)] {
        let Some(t) = table(&vs, &ix, &tiles, p, 1, shore) else {
            println!("rust {name}: table=None (short={short}) -> page stays on A");
            continue;
        };
        assert!(t.matches(&tiles, ni as u32, 1) && !t.matches(&tiles, ni as u32, 2));
        assert!(vs_draws(&t, &tiles, &[tiles.len()]).is_err());
        let mut diag = 0f64;
        let mut drawn: Vec<u32> = Vec::with_capacity(ni);
        let mut last = 0;
        for (id, r) in t.samples() {
            assert_eq!(r.ix.start, last);
            last = r.ix.end;
            assert_eq!(t.sample(id), Some(r));
            assert!(!short || r.ix.start % 2 == 0);
            let mut bb = [f32::INFINITY, f32::INFINITY, f32::INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY];
            for &k in &ix[r.ix.start as usize..r.ix.end as usize] {
                let q = vs[k as usize].p;
                for j in 0..3 { bb[j] = bb[j].min(q[j]); bb[j + 3] = bb[j + 3].max(q[j]); }
            }
            assert_eq!(bb, r.bounds);
            diag += (r.ix.len() / 3) as f64 * ((bb[3] - bb[0]) as f64).hypot((bb[5] - bb[2]) as f64);
            drawn.extend_from_slice(&ix[r.ix.start as usize..r.ix.end as usize]);
        }
        assert_eq!(drawn, ix, "VS split full draw must equal the page bytes");
        for (i, tile) in tiles.iter().enumerate() {
            assert!(check(t.get(i).unwrap(), &tile.far));
        }
        // R2 logical cuts: VS must rebuild A exactly for several selections.
        let all_p: Vec<usize> = (0..tiles.len()).collect();
        let odd: Vec<usize> = (0..tiles.len()).filter(|i| i % 2 == 1).collect();
        let thirds: Vec<usize> = (0..tiles.len()).filter(|i| i % 3 != 1).collect();
        for sel in [&all_p, &odd, &thirds] {
            let a = a_draws(sel.iter().map(|&i| &tiles[i]));
            let v = vs_draws(&t, &tiles, sel).expect("vs");
            assert_eq!(v, a);
            assert_eq!(digest(&v), digest(&a));
            let tr = trim_draws(&t, &tiles, sel, |p, k, _| (p + k) % 5 == 0).expect("trim");
            assert!(trimmed_from(&a, &tr) && tr.len() <= a.len());
            assert!(trimmed_from_aligned(&a, &tr, false));
        }
        let n = |f: fn(&Class) -> bool| t.samples().filter(|(_, r)| f(&r.class)).count();
        let (mut with_q, mut quads, mut area) = (0usize, 0usize, 0f64);
        if name == "default" {
            for (_, r) in t.samples() {
                let q = occluders(&vs, &ix, r, 3);
                with_q += usize::from(!q.is_empty());
                quads += q.len();
                area += q.iter().map(|q| f64::from(q.area)).sum::<f64>();
            }
        }
        println!(
            "rust {name}: runs={} wet={} water={} ribbon={} ground={} keep_r2={} may_occlude={} diag_m_trimean={:.1} occ_runs={with_q} occ_quads={quads} occ_area_m2={area:.0}",
            t.len(), n(|c| c.wet), n(|c| c.water), n(|c| c.ribbon), n(|c| c.ground), n(|c| c.keep_r2()), n(|c| c.may_occlude()), diag / (ni / 3) as f64
        );
    }
}
