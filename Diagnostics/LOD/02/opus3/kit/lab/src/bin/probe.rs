#[path = "../page.rs"]
mod page;
use page::load;
use sky_lod::{city::*, dag::*, simplify::{Options, CHECK, FIX, LOG}, vec::V3};
use std::{path::Path, sync::atomic::Ordering::Relaxed, time::Instant};
fn main() {
    let dir = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/data/pages");
    let g = load(dir, 99);
    let ground = Ground::new(&g.v, &g.i);
    let around = |lo, hi, out: &mut Vec<[V3; 3]>| ground.near(lo, hi, out);
    let height = |x: f32, z: f32| ground.height(x, z);
    let mut a = std::env::args().skip(1);
    let modes: Vec<u32> = a.next().unwrap().split(',').map(|x| x.parse().unwrap()).collect();
    let check = a.next().unwrap() == "log";
    let ids: Vec<usize> = a.map(|x| x.parse().unwrap()).collect();
    for id in ids {
        let r = load(dir, id);
        let n = input(&r.v, &r.i, Some(&height));
        for &m in &modes {
            FIX.store(m, Relaxed);
            CHECK.store(check, Relaxed);
            LOG.lock().unwrap().clear();
            let now = Instant::now();
            let page = Page { positions: &n.positions, corners: &n.corners, face: &n.face, faces: &n.faces, around: Some(&around) };
            let d = build(&page, std::env::var("THREADS").map_or(4, |t| t.parse().unwrap()), Options::default());
            d.check().unwrap();
            let t: Vec<String> = [0.1f32, 0.25, 0.5, 1., 2.].iter().map(|&e| d.level(e).map(|c| c.count as u64).sum::<u64>().to_string()).collect();
            println!("PAGE {id} mode {m}: {:.1} s, level-1 median {:.3}, triangles at 0.1/0.25/0.5/1/2 m: {}", now.elapsed().as_secs_f64(), d.levels[0].error_median, t.join(" "));
            if check {
                let l = LOG.lock().unwrap();
                let show = |name: &str, kind: f32, k: usize, lo: f32| {
                    let all: Vec<_> = l.iter().filter(|r| r[0] == kind && r[1] <= 1.).collect();
                    let mut bad: Vec<_> = all.iter().filter(|r| r[k] > r[1] * 1.2 + 0.02 && r[k] > lo).collect();
                    bad.sort_by(|a, b| (b[k] - b[1]).total_cmp(&(a[k] - a[1])));
                    let twice = bad.iter().filter(|r| r[k] > r[1] * 2.).count();
                    println!("  {name}: {} steps up to 1 m, {} too cheap by >20 %, {twice} by >2x, worst {:?}", all.len(), bad.len(), bad.iter().take(4).map(|r| (r[1], r[k])).collect::<Vec<_>>());
                };
                show("drop, dead hits counted", 0., 2, 0.);
                show("drop, EXACT with present shapes", 0., 6, 0.);
                show("collapse, EXACT with present shapes", 1., 6, 0.);
                let pane = l.iter().filter(|r| r[0] == 1. && r[1] <= 0.5 && r[5] == 1. && r[6] > r[1] * 2. + 0.02).count();
                println!("  collapse of panes paid up to 0.5 m, exact price over 2x: {pane}");
                show("drop, plus misses of the main faces", 0., 4, 0.);
                show("collapse, dead hits counted in crossing", 1., 3, 0.);
                let all: Vec<_> = l.iter().filter(|r| r[0] == 0. && r[1] <= 1.).collect();
                let dear = all.iter().filter(|r| r[1] > r[5] * 1.2 + 0.02).count();
                println!("  drop, dearer only because the neighbour group counts as contrast 1: {dear} of {}", all.len());
            }
        }
    }
}
