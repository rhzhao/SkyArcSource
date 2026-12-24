// Replay just the detector on original .lod records. No disk IO in measured scope.
// All non-fixed faces are keyed by page sample index, including tinted variants.
#[path = "kit/lab/src/page.rs"]
mod page;
#[path = "kit/lab/src/receiver.rs"]
mod receiver;
use sky_lod::{
    dag::*,
    simplify::{Face, Tri},
};
fn main() {
    let mut total = 0.;
    for i in 0..23 {
        let b = std::fs::read(format!("data/orig/page{i:02}.lod")).unwrap();
        let u = |o: usize| u32::from_le_bytes(b[o..o + 4].try_into().unwrap());
        let f = |o| f32::from_bits(u(o));
        let [m, n, k, l] = [8, 12, 16, 20].map(|x| u(x) as usize);
        let mut d = Dag::default();
        let mut ids = std::collections::HashMap::new();
        for j in 0..m {
            let o = 40 + j * 72;
            let id = |o: usize, s: usize, e: usize| {
                [o + s, o + s + 4, o + s + 8, o + s + 12, o + e].map(u)
            };
            let mut key = |k| {
                let q = ids.len() as u32;
                *ids.entry(k).or_insert(q)
            };
            let level = u(o + 64);
            d.clusters.push(Cluster {
                level,
                first: u(o + 56),
                count: u(o + 60),
                error: f(o + 48),
                parent_error: f(o + 52),
                down: if level == 0 {
                    u32::MAX
                } else {
                    key(id(o, 16, 48))
                },
                up: if f(o + 52).is_infinite() {
                    u32::MAX
                } else {
                    key(id(o, 32, 52))
                },
                ..Cluster::default()
            });
        }
        d.groups = ids.len() as u32;
        let o = 40 + m * 72;
        let mut faces = vec![
            Face {
                fixed: false,
                material: 0,
                rgb: [0.; 3],
                normal: [0; 3],
                gloss: false
            };
            l + 1
        ];
        faces[l].fixed = true;
        let samples = o + 16 * n + 12 * k;
        let mut index = std::collections::HashMap::new();
        for j in 0..l {
            index.insert(u(samples + 4 * j), j as u32);
        }
        for j in 0..n {
            let h = o + 16 * j;
            let a = u(h + 12) as usize;
            let face = if a == u32::MAX as usize {
                l as u32
            } else if a < l {
                a as u32
            } else {
                index[&u(samples + 4 * l + 16 * (a - l))]
            };
            d.tris.push(Tri {
                v: [h, h + 4, h + 8].map(u),
                face,
            });
        }
        let positions = (0..k)
            .map(|j| [0, 4, 8].map(|v| f(o + 16 * n + 12 * j + v)))
            .collect();
        let page = page::Input {
            positions,
            faces,
            corners: vec![],
            face: vec![],
            sample: vec![],
        };
        let start = std::time::Instant::now();
        receiver::protect(&mut d, &page);
        let t = start.elapsed().as_secs_f64();
        total += t;
        let check = std::fs::read(format!("data/dense/page{i:02}.lod")).unwrap();
        for (j, c) in d.clusters.iter().enumerate() {
            assert_eq!(
                &check[40 + j * 72 + 48..40 + j * 72 + 52],
                &c.error.to_le_bytes()
            );
            assert_eq!(
                &check[40 + j * 72 + 52..40 + j * 72 + 56],
                &c.parent_error.to_le_bytes()
            );
        }
        println!("{i} {t:.5}");
    }
    println!("total {total:.5}");
}
