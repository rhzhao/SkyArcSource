//! How many plain draws would a view take, if clusters that always switch
//! together were one range of a fixed index buffer?
#[path = "../view.rs"]
mod view;
use sky_lod::{dag::*, footprint::Lens};
use std::{collections::BTreeMap, path::Path};

fn records(path: &Path) -> Vec<Cluster> {
    let b = std::fs::read(path).unwrap();
    let u = |o: usize| u32::from_le_bytes(b[o..o + 4].try_into().unwrap());
    let f = |o: usize| f32::from_bits(u(o));
    let s = |o: usize| Sphere { c: [f(o), f(o + 4), f(o + 8)], r: f(o + 12) };
    (0..u(8) as usize).map(|k| 44 + k * 76).map(|o| Cluster { bounds: s(o), own: s(o + 16), parent: s(o + 32), error: f(o + 48), parent_error: f(o + 52),
        first: u(o + 56), count: u(o + 60), level: u(o + 64), up: u(o + 68), down: u(o + 72) }).collect()
}
struct Batch { down: u32, up: u32, tris: u32, bounds: Vec<(Sphere, u32)>, c: Cluster }
fn main() {
    let dir = std::env::args().nth(1).unwrap();
    let pages: Vec<Vec<Cluster>> = (0..23).map(|i| records(&Path::new(&dir).join(format!("page{i:02}.lod")))).collect();
    let all: Vec<Vec<Batch>> = pages.iter().map(|p| {
        let mut m = BTreeMap::<(u32, u32, u32), Vec<&Cluster>>::new();
        for c in p { m.entry((c.level, c.up, c.down)).or_default().push(c); }
        m.into_iter().map(|((_, up, down), v)| Batch { down, up, tris: v.iter().map(|c| c.count).sum(), bounds: v.iter().map(|c| (c.bounds, c.count)).collect(), c: *v[0] }).collect()
    }).collect();
    let n: usize = all.iter().map(Vec::len).sum();
    println!("clusters {} batches {n}", pages.iter().map(Vec::len).sum::<usize>());
    for l in 0..12 { let b: Vec<&Batch> = all.iter().flatten().filter(|b| b.c.level == l).collect(); if b.is_empty() { break; }
        println!("level {l}: batches {} clusters {} tris {}", b.len(), b.iter().map(|b| b.bounds.len()).sum::<usize>(), b.iter().map(|b| b.tris as u64).sum::<u64>()); }
    let lens = Lens::new(39f32.to_radians(), view::W as f32, view::H as f32, view::H as f32);
    println!("serial,tau,cluster_culled_tris,clusters,batch_tris,batches,runs,group_tests");
    for v in view::load("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/data/views.csv") {
        let planes = v.planes();
        for tau in [0.5, 1.] {
            let eye = Eye { p: v.eye, gain: lens.scale() / tau, near: 0.55 };
            let (mut ct, mut cn, mut bt, mut bn, mut runs) = (0u64, 0, 0u64, 0, 0);
            for p in &all {
                let mut last = false;
                for b in p {
                    let take = eye.takes(&b.c);
                    let seen: u32 = b.bounds.iter().filter(|s| v.sees(&planes, s.0.c, s.0.r)).map(|s| s.1).sum();
                    let k = b.bounds.iter().filter(|s| v.sees(&planes, s.0.c, s.0.r)).count();
                    let any = take && k > 0;
                    if take { ct += u64::from(seen); cn += k; }
                    if any { bt += u64::from(b.tris); bn += 1; if !last { runs += 1; } }
                    last = any;
                }
            }
            println!("{},{tau},{ct},{cn},{bt},{bn},{runs},", v.serial);
        }
    }
    let _ = all.iter().flatten().map(|b| b.up ^ b.down).max();
}
