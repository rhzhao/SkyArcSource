// Reuse read-only, SHA-pinned geometry decode, pose and original subset oracle.
include!("../frozen.rs");
include!("gate.rs");
use std::{fs::File, hint::black_box, io::Write, time::Instant};
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Identity {
    page: usize,
    n: u32,
    w: u32,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Span {
    lo: u32,
    hi: u32,
    k: u8,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Parent {
    id: Identity,
    ix: Span,
}
struct View {
    p: Vec3,
    eye: Vec3,
    clip: [Vec4; 4],
}
struct Page {
    id: Identity,
    tiles: Vec<Tile>,
    ends: Vec<u32>,
    mats: Box<[i8]>,
}
impl Page {
    fn new(page: usize, w: u32, tiles: Vec<Tile>, mats: Vec<i8>) -> Option<Self> {
        if page == 0 || !matches!(w, 2 | 4) || mats.is_empty() {
            return None;
        }
        let n = u32::try_from(mats.len()).ok()?;
        let end = n.checked_mul(3)?;
        let mut last = 0;
        let mut ends = vec![];
        for (j, t) in tiles.iter().enumerate() {
            if t.id != j
                || t.far.start != last
                || t.far.start >= t.far.end
                || t.far.end % 3 != 0
                || t.far.end > end
            {
                return None;
            }
            // Parent ranges are untouched. No stricter alignment check.
            last = t.far.end;
            ends.push(last / 3);
        }
        if last != end {
            return None;
        }
        Some(Self {
            id: Identity { page, n, w },
            tiles,
            ends,
            mats: mats.into_boxed_slice(),
        })
    }
    fn classify(&self) -> Key {
        if self
            .mats
            .iter()
            .all(|x| matches!(x, 0 | 32 | 33 | 37 | 46 | 48))
        {
            Key::Six
        } else if self
            .mats
            .iter()
            .all(|x| matches!(x, 0 | 32 | 33 | 37 | 40 | 43 | 44 | 47 | 48))
        {
            Key::Nine
        } else {
            Key::F
        }
    }
}
fn tiny(page: usize, values: &[i8]) -> Arc<Page> {
    let tiles = values
        .iter()
        .enumerate()
        .map(|(j, _)| Tile {
            center: Vec3::ZERO,
            radius: 1.,
            id: j,
            reach: f32::INFINITY,
            far: j as u32 * 3..(j as u32 + 1) * 3,
        })
        .collect();
    Arc::new(Page::new(page, 2, tiles, values.to_vec()).unwrap())
}
fn poses(j: usize) -> (View, Mat4) {
    let ticks = ((frame_time(j) + LEAD) * 120.).round() as u32;
    let s = at(ticks as f32 / 120. - LEAD);
    let (eye, vp) = camera(s, 2853. / 2007.);
    (
        View {
            p: s.p,
            eye,
            clip: planes(vp),
        },
        vp,
    )
}
// A reproducible CPU counterexample. Sample an interior pixel of a projected
// uploaded triangle. No assumption that a GPU implements these operations or
// that the selected triangle survives depth testing is made.
fn witness(
    mesh: &Mesh,
    page: usize,
    samples: &mut std::collections::BTreeMap<i8, String>,
    stats: &mut File,
) {
    let mut counts = std::collections::BTreeMap::<i8, [u64; 4]>::new();
    let (view, vp) = poses(324);
    let mut draws = vec![];
    for line in include_str!("../parent.csv").lines().skip(1) {
        let a: Vec<_> = line.split(',').collect();
        if a[0] == "325" && a[2].parse::<usize>().unwrap() == page {
            draws.push(a[3].parse::<usize>().unwrap()..a[4].parse::<usize>().unwrap())
        }
    }
    for r in draws {
        for j in (r.start..r.end).step_by(3) {
            let ids = [mesh.indices[j], mesh.indices[j + 1], mesh.indices[j + 2]];
            let m = ids.map(|i| &mesh.vertices[i as usize]);
            let tag = m[0].paint[3] as i8;
            if m.iter().any(|v| v.paint[3] != tag as f32) {
                continue;
            }
            let v = m.map(|p| vp * (Vec3::from(p.p) - view.p).extend(1.));
            if v.iter().any(|q| {
                q.w <= 0. || q.x.abs() >= q.w || q.y.abs() >= q.w || q.z <= 0. || q.z >= q.w
            }) {
                continue;
            }
            let s = v.map(|p| glam::Vec2::new((1. + p.x / p.w) * 768., (1. - p.y / p.w) * 540.5));
            let [a, b, c] = s;
            let area = (b - a).perp_dot(c - a);
            if area.abs() < 1. {
                continue;
            }
            let p = ((a + b + c) / 3.).floor() + glam::Vec2::splat(0.5);
            let x = (b - p).perp_dot(c - p) / area;
            let y = (c - p).perp_dot(a - p) / area;
            let z = 1. - x - y;
            if x.min(y).min(z) < 0.01 {
                continue;
            }
            let k = tag as f32;
            let q = [x / v[0].w, y / v[1].w, z / v[2].w];
            let f = (q[0] * k + q[1] * k + q[2] * k) / (q[0] + q[1] + q[2]);
            let key = if page <= 9 { Key::Six } else { Key::Nine };
            assert_eq!(original(f, 0.), guarded(key, f, 0.));
            let e = counts.entry(tag).or_default();
            e[0] += 1;
            e[1] += u64::from(f == k);
            e[2] += u64::from(original(f, 0.) != original(k, 0.));
            e[3] += u64::from(
                matches!(key, Key::Six) && f == 33. || matches!(key, Key::Nine) && f == 0.,
            );
            if matches!(tag, 33 | 48 | 47 | 46 | 37)
                && !samples.contains_key(&tag)
                && k.to_bits().abs_diff(f.to_bits()) == 1
            {
                samples.insert(tag,format!("serial=325 page={page} first_index={j} vertex_ids={ids:?} raw={k} pixel_center={p:?} clip={v:?} projected={s:?} barycentric={:?} q_bits={:?} output={f:?} input_bits={:08x} output_bits={:08x} rint={}",[x,y,z],q.map(f32::to_bits),k.to_bits(),f.to_bits(),f.round_ties_even()));
            }
        }
    }
    for (k, [total, exact, changed, fast]) in counts {
        writeln!(stats, "{page},{k},{total},{exact},{changed},{fast}").unwrap()
    }
}
fn load() -> Vec<Page> {
    let mut pages = vec![];
    let mut samples = std::collections::BTreeMap::<i8, String>::new();
    let mut stats = File::create("samples.csv").unwrap();
    writeln!(
        stats,
        "page,material,interior_samples,identical_input,unsafe_path_changes,guard_hits"
    )
    .unwrap();
    for pack in PACKS {
        let bytes = std::fs::read(pack).unwrap();
        append_city(
            &mut Mesh::default(),
            true,
            &bytes,
            Some(&mut |m| {
                assert!(FacadeVertex::supports(&m));
                let page = pages.len() + 1;
                let w = if m.vertices.len() <= 65536 { 2 } else { 4 };
                let packed: Vec<_> = m
                    .vertices
                    .iter()
                    .map(|v| FacadeVertex::encode(v).normal_material[3])
                    .collect();
                assert_eq!(m.indices.len() % 3, 0);
                let mats = m
                    .indices
                    .chunks_exact(3)
                    .map(|t| {
                        let k = packed[t[0] as usize];
                        if t.iter().all(|&i| packed[i as usize] == k) {
                            k
                        } else {
                            -1
                        }
                    })
                    .collect();
                if (7..=9).contains(&page) || (12..=17).contains(&page) {
                    witness(&m, page, &mut samples, &mut stats);
                }
                pages.push(Page::new(page, w, m.scenery, mats).unwrap());
            }),
        )
    }
    let mut f = File::create("interpolation.txt").unwrap();
    for s in samples.values() {
        writeln!(f, "{s}").unwrap()
    }
    assert!(samples.contains_key(&33));
    pages
}
fn capture(pages: &[Page]) -> Vec<Vec<Parent>> {
    let mut frames = vec![vec![]; 691];
    for line in include_str!("../parent.csv").lines().skip(1) {
        let f: Vec<_> = line.split(',').collect();
        let num = |j: usize| f[j].parse::<usize>().unwrap();
        let p = &pages[num(2) - 1];
        assert_eq!(num(3) % 3 + num(4) % 3, 0);
        let ix = Span {
            lo: (num(3) / 3) as u32,
            hi: (num(4) / 3) as u32,
            k: 0,
        };
        frames[num(0)].push(Parent { id: p.id, ix });
    }
    for (j, pp) in frames.iter().enumerate().skip(1) {
        reference::check(&poses(j - 1).0, pages, pp)
    }
    frames
}
fn changes<K: Copy + Eq>(v: impl Iterator<Item = K>) -> usize {
    let mut last = None;
    v.filter(|&x| {
        let changed = last.is_some_and(|s| s != x);
        last = Some(x);
        changed
    })
    .count()
}
fn active() -> Frame {
    Frame {
        enabled: true,
        ..Frame::default()
    }
}
fn replay(pages: &[Arc<Page>], frames: &[Vec<Parent>]) {
    let mut out = File::create("replay.csv").unwrap();
    writeln!(out,"serial,t,shot,triangles,six,nine,fallback,draws,visible_pages,binding_calls_static,changes_all_pages,changes_drawn_pages,six_exact33,nine_exact0,six_misses,nine_misses").unwrap();
    let mut issuer = Issuer::default();
    let mut retired = None;
    for serial in 1..=2 {
        let pending = issuer.begin(pages).unwrap();
        let live = (*pending.0).clone();
        let now = Instant::now();
        let ready = pending.build().unwrap();
        let build = now.elapsed().as_nanos();
        let now = Instant::now();
        assert!(issuer.commit(ready, &live));
        println!(
            "gen={serial} keys build ns={build} commit+revalidation ns={}",
            now.elapsed().as_nanos()
        );
        let frame = Frame {
            period: serial - 1,
            ..active()
        };
        let mut selected = vec![];
        let lease = issuer
            .issue(&live, frame, |v| selected.extend_from_slice(v))
            .unwrap();
        if let Some(last) = retired.take() {
            assert!(!Arc::ptr_eq(&lease, &last));
            assert_eq!(last.epoch.get(), 1)
        }
        retired = Some(lease);
        let mut prefix = vec![];
        for (g, &k) in pages.iter().zip(&selected) {
            let mut cumulative = vec![0u32];
            for &m in &g.mats {
                let yes = matches!((k, m), (Key::Six, 33) | (Key::Nine, 0));
                cumulative.push(cumulative.last().unwrap() + u32::from(yes))
            }
            prefix.push(cumulative)
        }
        for (j, line) in include_str!("../whole.csv").lines().skip(1).enumerate() {
            let row: Vec<_> = line.split(',').collect();
            assert_eq!(row[0].parse::<usize>().unwrap(), j);
            let ds = &frames[j];
            let mut counts = [0u64; 3];
            let mut hits = [0u64; 3];
            let mut draw_pages = vec![];
            let mut issued = vec![];
            issuer
                .dispatch(
                    &live,
                    frame,
                    |keys| {
                        for p in ds {
                            let idx = p.id.page - 1;
                            let key = keys[idx];
                            if draw_pages.last() != Some(&idx) {
                                draw_pages.push(idx)
                            }
                            counts[key as usize] += (p.ix.hi - p.ix.lo) as u64;
                            hits[key as usize] += (prefix[idx][p.ix.hi as usize]
                                - prefix[idx][p.ix.lo as usize])
                                as u64;
                            issued.push((
                                p.id,
                                p.ix.lo * 3,
                                (p.ix.hi - p.ix.lo) * 3,
                                p.id.w as u64 * p.ix.lo as u64 * 3,
                            ));
                        }
                    },
                    || panic!("unexpected baseline in verified replay"),
                )
                .unwrap();
            assert_eq!(issued.len(), ds.len());
            for (p, &(id, start, n, offset)) in ds.iter().zip(&issued) {
                assert_eq!(id, p.id);
                assert_eq!(start, p.ix.lo * 3);
                assert_eq!(n, (p.ix.hi - p.ix.lo) * 3);
                assert_eq!(offset, start as u64 * p.id.w as u64);
            }
            let [f, s, n] = counts;
            for (x, v) in [f + s + n, s, n, f, issued.len() as u64]
                .iter()
                .zip(&row[3..8])
            {
                assert_eq!(*x, v.parse::<u64>().unwrap())
            }
            let static_changes = changes(selected.iter().copied());
            assert_eq!(static_changes, row[10].parse::<usize>().unwrap());
            let switches = changes(draw_pages.iter().map(|&j| selected[j]));
            if ds.is_empty() {
                assert_eq!(switches, 0)
            }
            if serial == 1 {
                writeln!(
                    out,
                    "{},{},{},{},{s},{n},{f},{},{},{},{static_changes},{switches},{},{},{},{}",
                    j,
                    row[1],
                    row[2],
                    s + n + f,
                    ds.len(),
                    draw_pages.len(),
                    selected.len(),
                    hits[1],
                    hits[2],
                    s - hits[1],
                    n - hits[2]
                )
                .unwrap()
            }
        }
        println!(
            "{} intervals including static, library period {}, classes={selected:?}",
            frames.len(),
            frame.period
        );
        if serial == 2 {
            let mut timings = File::create("preflight-cpu.csv").unwrap();
            writeln!(timings, "block,ns_per_frame").unwrap();
            for j in 0..40 {
                let start = Instant::now();
                for _ in 0..1024 {
                    black_box(&issuer)
                        .issue(black_box(&live), black_box(frame), |k| {
                            black_box(k);
                        })
                        .unwrap();
                }
                writeln!(timings, "{j},{}", start.elapsed().as_nanos() as f64 / 1024.).unwrap()
            }
        }
    }
}
fn main() {
    let pages = load();
    let frames = capture(&pages);
    let pages: Vec<_> = pages.into_iter().map(Arc::new).collect();
    replay(&pages, &frames);
    tests(&pages);
    check_branches();
}
include!("tests.rs");
