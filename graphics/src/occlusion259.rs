//! B03 diag4: how much of the old town (district pages 12 to 18) is hidden in the
//! main view, and how much of that a conservative CPU test can prove. Test builds
//! only. No GPU, nothing is drawn, and no draw list changes.
mod cases;
mod guard;
mod reference;
use crate::world::{self, lighting::Bake, Mesh};
use guard::{wide, Depth, Fault, Ground, Pose, Seen, Tri, View, V3};
use reference::{Raster, Ray};
use std::{
    collections::HashMap,
    env, fs,
    io::{BufWriter, Write},
    ops::Range,
    path::PathBuf,
    time::Instant,
};

const OLD_TOWN: std::ops::RangeInclusive<usize> = 12..=18;
const SPAN: f64 = 1024.;

struct Part {
    center: V3,
    radius: f64,
    reach: f64,
    ix: Range<usize>,
}
/// Positions only. The renderer's own vertices would take four times the memory.
struct Page {
    at: Vec<[f32; 3]>,
    ix: Vec<u32>,
    parts: Vec<Part>,
}
impl Page {
    fn new(m: &Mesh, tiles: &[world::Tile]) -> Self {
        // place() in scene.wgsl moves these. They stay out of every occluder list.
        let moves = |i: u32| {
            let k = m.vertices[i as usize].part;
            k == 4. || k == 6. || (k > 9.5 && k < 58.) || (70. ..84.).contains(&k) || k == 87. || k == 88.
        };
        let mut ix = m.indices.clone();
        for t in ix.chunks_exact_mut(3) {
            if t.iter().any(|&i| moves(i)) {
                t.fill(t[0]);
            }
        }
        let parts = tiles
            .iter()
            .map(|t| Part {
                center: t.center.to_array().map(f64::from),
                radius: t.radius.into(),
                reach: t.reach.into(),
                ix: t.far.start as usize..t.far.end as usize,
            })
            .collect();
        Self { at: m.vertices.iter().map(|v| v.p).collect(), ix, parts }
    }
    fn tris(&self, ix: Range<usize>) -> impl Iterator<Item = Tri> + '_ {
        self.ix[ix].chunks_exact(3).map(move |t| [0, 1, 2].map(|k| self.at[t[k] as usize]))
    }
    /// Tiles submitted for this camera in clear weather: in_view and near_enough.
    fn drawn<'a>(&'a self, v: &'a View) -> impl Iterator<Item = &'a Part> + 'a {
        self.parts.iter().filter(move |p| {
            let d = guard::sub(p.center, v.eye);
            v.sphere(p.center, p.radius) && guard::dot(d, d) <= (p.reach + p.radius).powi(2)
        })
    }
}
fn var(k: &str, default: &str) -> String {
    env::var(k).unwrap_or_else(|_| default.into())
}
fn whole(k: &str, default: usize) -> usize {
    var(k, &default.to_string()).parse().unwrap()
}

/// One piece of the old town that is submitted for this camera.
struct Chunk {
    page: usize,
    ix: Range<usize>,
    lo: V3,
    hi: V3,
    /// Per terrain state: samples covered, and samples left by terrain, by terrain
    /// and districts, and by those and the fixed base page.
    n: [[u32; 4]; 2],
    guard: [Seen; 3],
}
impl Chunk {
    fn count(&self) -> usize {
        self.ix.len() / 3
    }
}

#[test]
#[ignore = "offline occlusion study, several minutes of CPU, run outside GPU timing"]
fn survey() {
    let out = PathBuf::from(env::var_os("S259_OUT").expect("S259_OUT"));
    fs::create_dir_all(&out).unwrap();
    let ids: Vec<usize> = var("S259_IDS", "7,5").split(',').map(|v| v.parse().unwrap()).collect();
    let size = whole("S259_OCC_CHUNK", 128) * 3;
    let shifts = [[0., 0.], [0.25, -0.375], [-0.375, 0.125], [0.375, 0.375]];
    let shifts = &shifts[..whole("S259_OCC_SAMPLES", 1).clamp(1, 4)];
    let count = whole("S259_OCC_RAYS", 24);
    let fault = Fault::named(&var("S259_OCC_FAULT", ""));
    assert!(size > 0);
    let poses: Vec<Vec<f64>> = fs::read_to_string(env::var_os("S259_PATH").expect("S259_PATH"))
        .unwrap()
        .lines()
        .map(|s| s.split_whitespace().map(|v| v.parse().unwrap()).collect())
        .collect();

    let mut city = world::map_settlements(true, Bake::Survey, Some(127));
    let mut pages = Vec::new();
    world::kovik::districts(&mut city, |m| pages.push(Page::new(&m, &m.scenery)));
    // Page 0 is the mixed base page, as in gpu.rs.
    pages.insert(0, Page::new(&city, &city.scenery));
    drop(city);
    assert!(pages.len() > *OLD_TOWN.end());
    let (mut lo, mut hi) = ([f64::INFINITY; 3], [f64::NEG_INFINITY; 3]);
    for p in pages[OLD_TOWN].iter().flat_map(|p| &p.at) {
        for a in 0..3 {
            lo[a] = lo[a].min(p[a].into());
            hi[a] = hi[a].max(p[a].into());
        }
    }
    // The dome of the old town. Guards against a changed page order.
    assert!(lo[0] < 1484. && hi[0] > 1484. && lo[2] < -2975. && hi[2] > -2975., "{lo:?} {hi:?}");
    let (land, heights) = world::terrain_for(Bake::Survey);
    let far = Page::new(&land, &land.tiles);
    let far_id: HashMap<usize, usize> = land.tiles.iter().enumerate().map(|(k, t)| (t.id, k)).collect();
    drop(land);
    let edge = f64::from(world::SPAN);
    let post = |x: f32, z: f32| {
        heights[((z + world::SPAN) / 16.) as usize * world::NODES + ((x + world::SPAN) / 16.) as usize]
    };
    let mut fine: HashMap<usize, Vec<Tri>> = HashMap::new();
    let mut table = BufWriter::new(fs::File::create(out.join("summary.csv")).unwrap());
    writeln!(table, "id,fault,chunk,submitted,outside,near,on_screen,unsampled,terrain_state,hidden_by_terrain,hidden_strict,ceiling,guard_terrain,guard_faces,guard_both,false_terrain,false_both,rays,rays_missed,terrain_defects,cells_terrain,cells_faces,guard_ms").unwrap();
    let mut bad = BufWriter::new(fs::File::create(out.join("false.csv")).unwrap());
    writeln!(bad, "id,page,first_index,triangles,by,lo,hi").unwrap();
    let mut wrong = 0;

    for id in ids {
        let x = poses.iter().find(|x| x[0] as usize == id).expect("pose id");
        let pose = Pose {
            eye: [x[1], x[2], x[3]],
            yaw: x[4],
            pitch: x[5],
            roll: x[7],
            fov: x[6],
            near: 0.55,
            size: [1536, 1081],
        };
        let view = View::new(&pose);

        // Every tile a segment from the eye to the old town can cross.
        let cell = |v: f64| ((v + edge) / SPAN).floor().clamp(0., world::SIDE as f64 - 1.) as usize;
        let a = [0, 2].map(|k| cell(lo[k].min(pose.eye[k]) - 64.));
        let b = [0, 2].map(|k| cell(hi[k].max(pose.eye[k]) + 64.));
        let tiles = [b[0] - a[0] + 1, b[1] - a[1] + 1];
        let mut ground = Ground::new([a[0], a[1]].map(|v| v as f64 * SPAN - edge), tiles, 2);
        let mut corridor = Vec::new();
        for j in 0..tiles[1] {
            for i in 0..tiles[0] {
                let t = (a[1] + j) * world::SIDE + a[0] + i;
                let Some(&k) = far_id.get(&t) else { continue };
                let near = fine.entry(t).or_insert_with(|| {
                    let m = world::detailed_map(t, Bake::Survey, Some(127));
                    let at = |i: u32| m.vertices[i as usize].p;
                    m.indices[..m.cut as usize].chunks_exact(3).map(|t| [at(t[0]), at(t[1]), at(t[2])]).collect()
                });
                ground.add([i, j], far.tris(far.parts[k].ix.clone()), post);
                ground.add([i, j], near.iter().copied(), post);
                corridor.push(t);
            }
        }
        // Tile states: 0 only the far mesh, 1 the near mesh wherever it may be streamed.
        let terrain = |state: usize, f: &mut dyn FnMut(&Tri)| {
            for t in &corridor {
                let part = &far.parts[far_id[t]];
                let d = guard::sub(part.center, pose.eye);
                if state == 1 && guard::dot(d, d) < 6400f64.powi(2) {
                    fine[t].iter().for_each(&mut *f);
                } else {
                    far.tris(part.ix.clone()).for_each(|t| f(&t));
                }
            }
        };
        let district = |f: &mut dyn FnMut(&Tri)| {
            for page in &pages[1..] {
                for part in page.drawn(&view) {
                    page.tris(part.ix.clone()).for_each(|t| f(&t));
                }
            }
        };

        let mut chunks = Vec::new();
        for (n, page) in pages.iter().enumerate().filter(|(n, _)| OLD_TOWN.contains(n)) {
            for part in page.drawn(&view) {
                for from in part.ix.clone().step_by(size) {
                    let ix = from..(from + size).min(part.ix.end);
                    let (mut lo, mut hi) = ([f64::INFINITY; 3], [f64::NEG_INFINITY; 3]);
                    for p in page.tris(ix.clone()).flatten() {
                        for a in 0..3 {
                            lo[a] = lo[a].min(p[a].into());
                            hi[a] = hi[a].max(p[a].into());
                        }
                    }
                    chunks.push(Chunk { page: n, ix, lo, hi, n: [[0; 4]; 2], guard: [Seen::Open; 3] });
                }
            }
        }

        // The ceiling first: what the picture really loses to occlusion.
        for state in 0..2 {
            for &shift in shifts {
                let mut r = Raster::new(pose, shift);
                let mut look = |r: &Raster, slot: usize| {
                    for c in &mut chunks {
                        for t in pages[c.page].tris(c.ix.clone()) {
                            let [all, open] = r.sees(&t);
                            if slot == 1 {
                                c.n[state][0] += all;
                            }
                            c.n[state][slot] += open;
                        }
                    }
                };
                terrain(state, &mut |t| r.fill(t));
                look(&r, 1);
                district(&mut |t| r.fill(t));
                look(&r, 2);
                for part in pages[0].drawn(&view) {
                    pages[0].tris(part.ix.clone()).for_each(|t| r.fill(&t));
                }
                look(&r, 3);
            }
        }

        // Then what can be proven. This time is not comparable with a frame budget.
        let begun = Instant::now();
        let mut by_ground = Depth::new(view, fault);
        by_ground.ground(&ground, chunks.iter().fold(0f64, |m, c| {
            (0..8).fold(m, |m, k| {
                let p: V3 = std::array::from_fn(|a| if k >> a & 1 == 0 { c.lo[a] } else { c.hi[a] });
                m.max(view.place(p)[2])
            })
        }));
        let mut by_face = Depth::new(view, fault);
        for page in &pages[1..] {
            // Distance-limited detail may be gone a frame later, so it proves nothing.
            for part in page.drawn(&view).filter(|p| p.reach == f64::INFINITY) {
                let ix = &page.ix[part.ix.clone()];
                let p = |i: u32| wide(page.at[i as usize]);
                let mut k = 0;
                while k + 3 <= ix.len() {
                    let t = &ix[k..k + 3];
                    // Quads come as (i, i+1, i+2), (i, i+2, i+3) and share two vertices.
                    if k + 6 <= ix.len() && ix[k + 3] == t[0] && ix[k + 4] == t[2] {
                        by_face.face(&[p(t[0]), p(t[1]), p(t[2]), p(ix[k + 5])]);
                        k += 6;
                    } else {
                        by_face.face(&[p(t[0]), p(t[1]), p(t[2])]);
                        k += 3;
                    }
                }
            }
        }
        let mut both = by_ground.clone();
        both.join(&by_face);
        for c in &mut chunks {
            c.guard = [&by_ground, &by_face, &both].map(|d| d.test(c.lo, c.hi));
        }
        let guard_ms = begun.elapsed().as_secs_f64() * 1e3;

        // Points between the samples: rays to triangle centres of proven chunks.
        let mut points: Vec<V3> = Vec::new();
        for c in chunks.iter().filter(|c| c.guard[2] == Seen::Hidden) {
            for t in pages[c.page].tris(c.ix.clone()) {
                let t = t.map(wide);
                points.push(std::array::from_fn(|a| (t[0][a] + t[1][a] + t[2][a]) / 3.));
            }
        }
        let (mut rays, mut missed) = (0, 0);
        if count > 0 && !points.is_empty() {
            for state in 0..2 {
                let mut set: Vec<Ray> = points
                    .iter()
                    .step_by(points.len().div_ceil(count))
                    .filter_map(|&p| Ray::new(&pose, p))
                    .collect();
                terrain(state, &mut |t| set.iter_mut().for_each(|r| r.meet(pose.eye, t)));
                district(&mut |t| set.iter_mut().for_each(|r| r.meet(pose.eye, t)));
                rays += set.len();
                for r in set.iter().filter(|r| !r.blocked) {
                    missed += 1;
                    eprintln!("pose {id} state {state}: ray reaches {:?}", r.to);
                }
            }
        }

        let sum = |f: &dyn Fn(&Chunk) -> bool| chunks.iter().filter(|c| f(c)).map(Chunk::count).sum::<usize>();
        let off = |c: &Chunk| c.guard[2] == Seen::Outside;
        let proven = |c: &Chunk, k: usize| c.guard[k] == Seen::Hidden;
        // Seen in either terrain state is seen.
        let shown = |c: &Chunk, slot: usize| c.n[0][slot] + c.n[1][slot] > 0;
        let false_ground = sum(&|c| proven(c, 0) && shown(c, 1));
        let false_both = sum(&|c| proven(c, 2) && shown(c, 2));
        for c in chunks.iter().filter(|c| (proven(c, 0) && shown(c, 1)) || (proven(c, 2) && shown(c, 2))) {
            let by = if proven(c, 0) && shown(c, 1) { "terrain" } else { "faces" };
            writeln!(bad, "{id},{},{},{},{by},\"{:?}\",\"{:?}\"", c.page, c.ix.start, c.count(), c.lo, c.hi).unwrap();
        }
        wrong += false_ground + false_both + missed;
        for state in 0..2 {
            let gone = |slot: usize| sum(&|c| !off(c) && c.n[state][slot] == 0);
            let line = format!(
                "{id},{fault:?},{},{},{},{},{},{},{},{},{},{},{},{},{},{false_ground},{false_both},{rays},{missed},{},{},{},{guard_ms:.1}",
                size / 3,
                sum(&|_| true),
                sum(&off),
                sum(&|c| c.guard[2] == Seen::Near),
                sum(&|c| !off(c)),
                gone(0),
                ["far", "settled"][state],
                gone(1),
                gone(2),
                gone(3),
                sum(&|c| proven(c, 0)),
                sum(&|c| proven(c, 1)),
                sum(&|c| proven(c, 2)),
                ground.defects,
                by_ground.filled(),
                by_face.filled(),
            );
            writeln!(table, "{line}").unwrap();
            println!("{line}");
        }
        table.flush().unwrap();
        bad.flush().unwrap();
    }
    if fault == Fault::None {
        assert_eq!(wrong, 0, "false culls or open rays, see false.csv");
    } else {
        println!("fault {fault:?}: {}", if wrong > 0 { "noticed" } else { "not noticed by these poses" });
    }
}
