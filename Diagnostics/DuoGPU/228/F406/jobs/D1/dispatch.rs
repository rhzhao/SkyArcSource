// D1. CPU-only, read-only rehearsal of existing subset() draws.
// No Metal, culling path, buffer upload, app entry, or shader substitution.
include!("frozen.rs");
include!("whole.rs");
use std::{
    collections::BTreeMap,
    fs::File,
    hint::black_box,
    io::{BufWriter, Write},
    time::Instant,
};
fn out(p: &str, h: &str) -> BufWriter<File> {
    let mut f = BufWriter::new(File::create(p).unwrap());
    writeln!(f, "{h}").unwrap();
    f
}
type K = u8;
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Span {
    lo: u32,
    hi: u32,
    k: K,
} // units = triangles. 0 means generic F.
impl Span {
    fn count(self) -> u32 {
        self.hi - self.lo
    }
}
#[derive(Clone, Copy, Debug, PartialEq)]
enum Mode {
    Mono,
    Leaf,
    Trio,
    Common,
    NoKovik,
    Plain,
    Frequent,
}
const MODES: [Mode; 7] = [
    Mode::Mono,
    Mode::Leaf,
    Mode::Trio,
    Mode::Common,
    Mode::NoKovik,
    Mode::Plain,
    Mode::Frequent,
];
impl Mode {
    fn class(self, k: i8) -> K {
        // Recognized input bytes only. This is a routing hint, never a promise
        // that perspective interpolation produces an integer material in F.
        if !matches!(k,0|6|14|16|23..=26|30..=33|35|37..=48|50|52|54..=67) {
            return 0;
        }
        match self {
            Mode::Mono => k as K + 1,
            Mode::Leaf => match k {
                0 => 1,
                33..=35 => 2,
                48 => 3,
                32 | 37 | 63 => 4,
                38..=45 | 64 => 5,
                54..=60 => 6,
                _ => 0,
            },
            Mode::Trio => matches!(k, 0 | 33 | 48) as K,
            Mode::Common => matches!(k, 0 | 33 | 48 | 32 | 37 | 63) as K,
            Mode::NoKovik => (!(54..=60).contains(&k)) as K,
            Mode::Frequent => matches!(k, 0 | 32 | 33 | 37 | 40 | 43 | 44 | 46 | 47 | 48) as K,
            Mode::Plain => (!matches!(k, 32 | 37 | 63 | 54..=60)) as K,
        }
    }
}
fn coalesce(v: &mut Vec<Span>, x: Span) {
    if let Some(prev) = v.last_mut() {
        if prev.hi == x.lo && prev.k == x.k {
            prev.hi = x.hi;
            return;
        }
    }
    v.push(x)
}
fn check_parent(x: Span, n: u32, w: u32) -> bool {
    x.lo < x.hi && x.hi <= n && matches!(w, 2 | 4) && x.lo as u64 * 3 * w as u64 % 4 == 0
}
fn classify(id: &[u32], packed: &[i8]) -> Option<i8> {
    let &k = packed.get(*id.first()? as usize)?;
    (id.len() == 3 && id.iter().all(|&i| packed.get(i as usize) == Some(&k))).then_some(k)
}
fn build(materials: &[Option<i8>], mode: Mode, width: u32) -> Vec<Span> {
    // For UInt16 use pairs of triangles so no new 2-byte only boundary
    // is ever introduced. An unpaired final triangle can finish a draw.
    let grain = if width == 2 { 2 } else { 1 };
    let mut result = vec![];
    for (j, chunk) in materials.chunks(grain).enumerate() {
        let class = |k: &Option<i8>| k.map_or(0, |v| mode.class(v));
        let k = class(&chunk[0]);
        let k = if chunk.iter().all(|x| class(x) == k) {
            k
        } else {
            0
        };
        coalesce(
            &mut result,
            Span {
                lo: (j * grain) as u32,
                hi: (j * grain + chunk.len()) as u32,
                k,
            },
        );
    }
    result
}
#[derive(Debug, Clone, Copy, PartialEq)]
struct Identity {
    serial: u64,
    page: usize,
    n: u32,
    w: u32,
}
struct Page {
    id: Identity,
    tiles: Vec<Tile>,
    runs: Vec<Vec<Span>>,
    mats: Vec<Option<i8>>,
}
fn load() -> Vec<Page> {
    let mut pages = vec![];
    let mut f=out("pages.csv","page,layer,width,vertices,triangles,tiles,mixed,unaligned_tile_starts,mode,runs,eligible_runs,eligible_triangles,whole_page_hint,largest_run,ge4096_triangles");
    let mut h = out("materials.csv", "page,layer,material,triangles");
    let mut z = out(
        "tiles.csv",
        "page,tile,first_index,end_index,cx,cy,cz,radius,reach",
    );
    let mut g=out("runs.csv","page,mode,class,run_count,triangles,max_length,ge256_runs,ge256_triangles,ge4096_runs,ge4096_triangles");
    for (layer, pack) in PACKS.iter().enumerate() {
        let bytes = std::fs::read(pack).unwrap();
        append_city(
            &mut Mesh::default(),
            true,
            &bytes,
            Some(&mut |m| {
                let page = pages.len() + 1;
                assert!(FacadeVertex::supports(&m));
                assert!(m.vertices.iter().all(|v| v.p.iter().all(|a| a.is_finite())));
                let packed: Vec<_> = m
                    .vertices
                    .iter()
                    .map(|v| FacadeVertex::encode(v).normal_material[3])
                    .collect();
                assert!(
                    m.indices.len() % 3 == 0
                        && m.indices.iter().all(|&i| (i as usize) < packed.len())
                );
                let n = u32::try_from(m.indices.len() / 3).unwrap();
                let w = if m.vertices.len() <= 65536 { 2 } else { 4 };
                let id = Identity {
                    serial: 1,
                    page,
                    n,
                    w,
                };
                let mut end = 0;
                let mut misaligned = 0;
                for t in &m.scenery {
                    assert_eq!(t.far.start, end);
                    assert!(end % 3 == 0 && t.far.end % 3 == 0 && t.far.start < t.far.end);
                    misaligned += u32::from(end * w % 4 != 0);
                    end = t.far.end;
                    writeln!(
                        z,
                        "{page},{},{},{},{},{},{},{},{}",
                        t.id,
                        t.far.start,
                        end,
                        t.center.x,
                        t.center.y,
                        t.center.z,
                        t.radius,
                        t.reach
                    )
                    .unwrap();
                }
                assert_eq!(end, n * 3);
                let mats: Vec<_> = m
                    .indices
                    .chunks_exact(3)
                    .map(|t| classify(t, &packed))
                    .collect();
                let mut hist = BTreeMap::new();
                for &v in &mats {
                    *hist.entry(v).or_insert(0u32) += 1
                }
                for (k, v) in &hist {
                    writeln!(h, "{page},{},{},{v}", layer + 1, k.unwrap_or(-1)).unwrap()
                }
                let mixed = *hist.get(&None).unwrap_or(&0);
                let runs=MODES.iter().map(|&mode| {
                let runs=build(&mats,mode,w);
                let mut end=0;
                let mut stats=BTreeMap::new();
                for &r in &runs {
                    assert_eq!(r.lo,end);
                    assert!(check_parent(r,n,w));
                    end=r.hi;
                    // Re-read all three indices independently of the planner.
                    if r.k!=0 {
                        assert!(m.indices[3*r.lo as usize..3*r.hi as usize].iter().all(|&i|
                            mode.class(m.vertices[i as usize].paint[3] as i8)==r.k));
                    }
                    let s=stats.entry(r.k).or_insert([0u32;7]);
                    s[0]+=1;s[1]+=r.count();s[2]=s[2].max(r.count());
                    for (a,t) in [(3,256),(5,4096)] {if r.count()>=t {s[a]+=1;s[a+1]+=r.count()}}
                }
                assert_eq!(end,n);
                for (k,[a,b,c,d,e,q,l]) in stats {writeln!(g,"{page},{mode:?},{k},{a},{b},{c},{d},{e},{q},{l}").unwrap()}
                let eligible=||runs.iter().filter(|r|r.k!=0);
                let whole=runs.len()==1&&runs[0].k!=0;
                writeln!(f,"{page},{},{w},{},{n},{},{mixed},{misaligned},{mode:?},{},{},{},{},{},{}",
                    layer+1,packed.len(),m.scenery.len(),runs.len(),eligible().count(),eligible().map(|r|r.count()).sum::<u32>(),whole as u8,
                    eligible().map(|r|r.count()).max().unwrap_or(0),eligible().filter(|r|r.count()>=4096).map(|r|r.count()).sum::<u32>()).unwrap();
                runs
            }).collect();
                pages.push(Page {
                    id,
                    tiles: m.scenery,
                    runs,
                    mats,
                });
            }),
        );
    }
    assert_eq!(pages.len(), 22);
    pages
}
struct View {
    p: Vec3,
    eye: Vec3,
    clip: [Vec4; 4],
    serial: usize,
    t: f32,
    shot: bool,
}
fn views() -> Vec<View> {
    let vs: Vec<_> = include_str!("poses.csv")
        .lines()
        .enumerate()
        .map(|(j, line)| {
            let x: Vec<f32> = line.split(',').map(|a| a.parse().unwrap()).collect();
            let t = frame_time(j);
            let ticks = ((t + LEAD) * 120.).round() as u32;
            let s = at(ticks as f32 / 120. - LEAD);
            let (eye, vp) = camera(s, 2853. / 2007.);
            assert_eq!(j + 1, x[0] as usize);
            assert!((x[1] - t).abs() < 0.000006);
            assert_eq!(PHOTOS.contains(&j.wrapping_sub(60)), x[2] == 1.);
            for (v, &expected) in
                s.p.to_array()
                    .into_iter()
                    .chain((s.p + eye).to_array())
                    .zip(&x[3..])
            {
                assert!((v - expected).abs() <= 0.00075, "{} {} {}", j, v, expected);
            }
            View {
                p: s.p,
                eye,
                clip: planes(vp),
                serial: j + 1,
                t,
                shot: x[2] == 1.,
            }
        })
        .collect();
    assert_eq!(vs.len(), 690);
    vs
}
fn selected(v: &View, t: &Tile) -> bool {
    let c = t.center - v.p;
    let cutoff = f32::INFINITY;
    (c - v.eye).length_squared() <= (cutoff + t.radius).powi(2)
        && v.clip.iter().all(|s| s.dot(c.extend(1.)) >= -t.radius)
        && t.center.distance_squared(v.p + v.eye) <= (t.reach * 1. + t.radius).powi(2)
}
#[derive(Debug, Clone, Copy, PartialEq)]
struct Parent {
    id: Identity,
    ix: Span,
}
fn subset(pages: &[Page], v: Option<&View>, parents: &mut Vec<Parent>) {
    parents.clear();
    for p in pages {
        let mut ix = 0..0;
        let mut emit = |ix: Range<u32>| {
            if !ix.is_empty() {
                parents.push(Parent {
                    id: p.id,
                    ix: Span {
                        lo: ix.start / 3,
                        hi: ix.end / 3,
                        k: 0,
                    },
                });
            }
        };
        for t in p.tiles.iter().filter(|t| v.is_none_or(|a| selected(a, t))) {
            if ix.end != t.far.start {
                emit(ix);
                ix = t.far.clone()
            } else {
                ix.end = t.far.end
            }
        }
        emit(ix);
    }
}
#[derive(Debug, Clone, Copy, PartialEq)]
struct Policy {
    name: &'static str,
    mode: Mode,
    min: u32,
    cap: usize,
}
fn policies() -> Vec<Policy> {
    let mut v = vec![];
    for mode in MODES {
        for (name, min, cap) in [
            ("page", 0, 0),
            ("parent", 0, 0),
            ("bounded", 4096, 32),
            ("large", 4096, usize::MAX),
            ("mid", 256, usize::MAX),
            ("all", 1, usize::MAX),
        ] {
            v.push(Policy {
                name,
                mode,
                min,
                cap,
            });
        }
    }
    v
}
struct Bank {
    policy: Policy,
    data: Vec<(Identity, Vec<Span>)>,
    max: usize,
}
fn bank(pages: &[Page], policy: Policy) -> Bank {
    let idx = MODES.iter().position(|&m| m == policy.mode).unwrap();
    let mut data = vec![];
    for p in pages {
        let mut spans = vec![];
        for &r in &p.runs[idx] {
            if r.k != 0 && r.count() >= policy.min && (policy.name != "page" || r.count() == p.id.n)
            {
                spans.push(r)
            }
        }
        spans.shrink_to_fit();
        data.push((p.id, spans));
    }
    let max = data.iter().map(|(_, v)| v.len()).sum();
    Bank { policy, data, max }
}
#[derive(Default)]
struct Work {
    hints: Vec<(usize, Span)>,
    emitted: Vec<Parent>,
}
fn get_hints(
    bank: &Bank,
    parents: &[Parent],
    policy: Policy,
    hints: &mut Vec<(usize, Span)>,
) -> Option<()> {
    hints.clear();
    if bank.policy != policy {
        return None;
    }
    let mut prev = None;
    for (j, par) in parents.iter().enumerate() {
        let id = par.id;
        let (live, runs) = bank.data.get(id.page.checked_sub(1)?)?;
        if *live != id
            || id.serial == 0
            || par.ix.lo >= par.ix.hi
            || par.ix.hi > id.n
            || !matches!(id.w, 2 | 4)
            || par.ix.k != 0
        {
            return None;
        }
        if prev.is_some_and(|(p, e)| p > id.page || (p == id.page && e > par.ix.lo)) {
            return None;
        }
        prev = Some((id.page, par.ix.hi));
        // Existing UInt16 parent offsets may be odd. Keep the complete
        // original draw byte-for-byte. Never create a new odd offset.
        if !check_parent(par.ix, id.n, id.w) {
            continue;
        }
        let i = runs.partition_point(|r| r.hi <= par.ix.lo);
        if policy.cap == 0 {
            if let Some(r) = runs
                .get(i)
                .filter(|r| r.lo <= par.ix.lo && r.hi >= par.ix.hi)
            {
                hints.push((j, Span { k: r.k, ..par.ix }));
            }
            continue;
        }
        for &r in &runs[i..] {
            if r.lo >= par.ix.hi {
                break;
            }
            let cut = Span {
                lo: r.lo.max(par.ix.lo),
                hi: r.hi.min(par.ix.hi),
                k: r.k,
            };
            if cut.count() >= policy.min {
                hints.push((j, cut))
            }
        }
    }
    if policy.cap > 0 && policy.cap != usize::MAX {
        // Score only metadata. Emit later in original parent/index order.
        // Upper-bound each run's cost by counting both interior boundaries.
        hints.sort_unstable_by_key(|&(j, x)| (std::cmp::Reverse(x.count()), j, x.lo));
        let mut left = policy.cap;
        hints.retain(|&(j, x)| {
            let par = parents[j].ix;
            let cost = usize::from(x.lo != par.lo) + usize::from(x.hi != par.hi);
            if cost > left {
                return false;
            }
            left -= cost;
            true
        });
        hints.sort_unstable_by_key(|&(j, x)| (j, x.lo));
    }
    Some(())
}
// Stage the entire candidate before issuing anything. None means use the exact
// unchanged baseline (no partially emitted fallback, no effect on other passes).
fn plan(bank: &Bank, parents: &[Parent], policy: Policy, w: &mut Work) -> Option<()> {
    w.emitted.clear();
    get_hints(bank, parents, policy, &mut w.hints)?;
    let mut it = w.hints.iter().peekable();
    for (j, &p) in parents.iter().enumerate() {
        let mut pos = p.ix.lo;
        while let Some(&&(slot, x)) = it.peek() {
            if slot != j {
                break;
            }
            if x.k == 0 || x.lo < pos || x.hi > p.ix.hi || !check_parent(x, p.id.n, p.id.w) {
                return None;
            }
            if x.lo > pos {
                w.emitted.push(Parent {
                    id: p.id,
                    ix: Span {
                        lo: pos,
                        hi: x.lo,
                        k: 0,
                    },
                })
            }
            w.emitted.push(Parent { id: p.id, ix: x });
            pos = x.hi;
            it.next();
        }
        if pos < p.ix.hi {
            let y = Span { lo: pos, ..p.ix };
            if y != p.ix && !check_parent(y, p.id.n, p.id.w) {
                return None;
            }
            w.emitted.push(Parent { id: p.id, ix: y });
        }
    }
    (it.next().is_none() && w.emitted.len().checked_sub(parents.len())? <= policy.cap).then_some(())
}
fn audit(parents: &[Parent], output: &[Parent], pages: &[Page], v: Option<&View>) -> bool {
    // Independent tile mask oracle, including fully hidden pages. A skipped,
    // doubled, widened or reordered interval fails, even with equal totals.
    let mut cursor = 0;
    for p in pages {
        let mut at = 0;
        for t in p.tiles.iter().filter(|t| v.is_none_or(|x| selected(x, t))) {
            if at == 0 {
                if cursor >= parents.len() || parents[cursor].ix.lo != t.far.start / 3 {
                    return false;
                }
                at = t.far.start / 3
            }
            if cursor >= parents.len()
                || parents[cursor].id != p.id
                || at != t.far.start / 3
                || at < parents[cursor].ix.lo
                || t.far.end / 3 > parents[cursor].ix.hi
            {
                return false;
            }
            at = t.far.end / 3;
            if at == parents[cursor].ix.hi {
                cursor += 1;
                at = 0
            }
        }
        if at != 0 {
            return false;
        }
    }
    if cursor != parents.len() {
        return false;
    }
    let mut it = output.iter();
    for p in parents {
        let mut pos = p.ix.lo;
        while pos < p.ix.hi {
            let Some(y) = it.next() else { return false };
            if y.id != p.id
                || y.ix.lo != pos
                || y.ix.hi > p.ix.hi
                || (y != p && !check_parent(y.ix, p.id.n, p.id.w))
            {
                return false;
            }
            pos = y.ix.hi;
        }
    }
    it.next().is_none()
}
#[derive(Debug, Default)]
struct Metrics {
    tris: u64,
    hints: u64,
    binds: usize,
    base_binds: usize,
    changes: usize,
}
fn metrics(output: &[Parent]) -> Metrics {
    let mut s = Metrics::default();
    let mut prev = 0;
    let mut k = None;
    for x in output {
        if x.id.page != prev {
            s.base_binds += 1
        }
        if x.id.page != prev || k != Some(x.ix.k) {
            s.binds += 1
        }
        if k.is_some_and(|j| j != x.ix.k) {
            s.changes += 1
        }
        k = Some(x.ix.k);
        prev = x.id.page;
        s.tris += x.ix.count() as u64;
        if x.ix.k != 0 {
            s.hints += x.ix.count() as u64
        }
    }
    s
}
fn negatives(pages: &[Page], views: &[View]) {
    let mut f = out("negative.log", "D1 controls");
    let mut ok = |label: &str, passed: bool| {
        assert!(passed, "{label}");
        writeln!(f, "ok {label}").unwrap()
    };
    ok(
        "heterogeneous triangle fallback",
        classify(&[0, 1, 2], &[33, 33, 32]).is_none(),
    );
    ok(
        "index exceeds vertex array",
        classify(&[0, 1, 3], &[33, 33, 32]).is_none(),
    );
    ok("bad triangle arity", classify(&[0, 1], &[1, 1]).is_none());
    ok(
        "unknown signed material",
        MODES.iter().all(|m| m.class(-1) == 0 && m.class(120) == 0),
    );
    ok(
        "u16 mixed pair preserved in F",
        build(&[Some(0), Some(33), Some(33)], Mode::Mono, 2)
            == [
                Span { lo: 0, hi: 2, k: 0 },
                Span {
                    lo: 2,
                    hi: 3,
                    k: 34,
                },
            ],
    );
    ok(
        "u16 odd interior offset",
        !check_parent(Span { lo: 1, hi: 2, k: 0 }, 3, 2),
    );
    let v = Some(&views[324]);
    let mut parents = vec![];
    subset(pages, v, &mut parents);
    let pol = Policy {
        name: "bounded",
        mode: Mode::Common,
        min: 4096,
        cap: 32,
    };
    let b = bank(pages, pol);
    let mut w = Work::default();
    ok("unchanged baseline", audit(&parents, &parents, pages, v));
    ok(
        "mismatched profile rejected",
        plan(
            &b,
            &parents,
            Policy {
                mode: Mode::Trio,
                ..pol
            },
            &mut w,
        )
        .is_none(),
    );
    let odd: Vec<_> = parents
        .iter()
        .copied()
        .filter(|p| !check_parent(p.ix, p.id.n, p.id.w))
        .collect();
    ok(
        "existing odd-start UInt16 parent retained in original F",
        !odd.is_empty() && plan(&b, &odd, pol, &mut w).is_some() && w.emitted == odd,
    );
    ok(
        "complete same-order coverage",
        plan(&b, &parents, pol, &mut w).is_some() && audit(&parents, &w.emitted, pages, v),
    );
    ok(
        "lost final draw",
        !audit(&parents, &w.emitted[..w.emitted.len() - 1], pages, v),
    );
    let mut bad = w.emitted.clone();
    bad.swap(0, 1);
    ok("reordered draw", !audit(&parents, &bad, pages, v));
    let mut bad = w.emitted.clone();
    bad[0].ix.lo += 1;
    ok("omitted first triangle", !audit(&parents, &bad, pages, v));
    let mut bad = w.emitted.clone();
    bad.insert(1, bad[0]);
    ok("duplicate first draw", !audit(&parents, &bad, pages, v));
    let fail = |mut x: Vec<Parent>, edit: fn(&mut Parent)| {
        edit(x.last_mut().unwrap());
        let mut w = Work::default();
        plan(&b, &x, pol, &mut w).is_none() && w.emitted.is_empty()
    };
    ok(
        "reject late page generation before first emit",
        fail(parents.clone(), |x| x.id.serial += 1),
    );
    ok(
        "zero serial not a generation",
        fail(parents.clone(), |x| x.id.serial = 0),
    );
    ok(
        "keep base town unchanged",
        fail(parents.clone(), |x| x.id.page = 0),
    );
    ok("bad width", fail(parents.clone(), |x| x.id.w = 1));
    ok(
        "out of range",
        fail(parents.clone(), |x| x.ix.hi = x.id.n + 1),
    );
    ok(
        "empty interval",
        fail(parents.clone(), |x| x.ix.hi = x.ix.lo),
    );
    let mut rev = parents.clone();
    rev.swap(0, 1);
    ok(
        "original order enforced",
        plan(&b, &rev, pol, &mut w).is_none(),
    );
    let mut same = parents.clone();
    same.insert(1, same[0]);
    ok("overlap rejected", plan(&b, &same, pol, &mut w).is_none());
    let near = f32::from_bits(33f32.to_bits() + 1);
    ok(
        "one ULP changes F metal predicate despite same rounded key",
        near.round() == 33. && near != 33.,
    );
    let below = f32::from_bits(38f32.to_bits() - 1);
    ok(
        "one ULP changes wall lower bound",
        below.round() == 38. && below < 38.,
    );
    ok(
        "rounding glass threshold differs from raw equality",
        32.49f32.round() == 32. && 32.49f32 != 32.,
    );
    // Exhaust every visibility selection on an adversarial page with
    // disconnected ranges, mixed input, a short tail, and both index widths.
    let mut cases = 0;
    for width in [2, 4] {
        let mats = [
            Some(0),
            Some(33),
            Some(33),
            Some(33),
            None,
            Some(0),
            Some(32),
            Some(37),
            Some(37),
            Some(54),
            Some(40),
        ];
        for pol in policies() {
            let id = Identity {
                page: 1,
                serial: 7,
                n: mats.len() as u32,
                w: width,
            };
            let rs = build(&mats, pol.mode, width);
            let b = Bank {
                policy: pol,
                max: rs.len(),
                data: vec![(
                    id,
                    rs.into_iter()
                        .filter(|s| {
                            s.k != 0
                                && s.count() >= pol.min
                                && (pol.name != "page" || s.count() == id.n)
                        })
                        .collect(),
                )],
            };
            let mut w = Work::default();
            for mask in 0..64 {
                let mut input = vec![];
                for j in 0..6u32 {
                    if mask & (1 << j) != 0 {
                        coalesce(
                            &mut input,
                            Span {
                                lo: 2 * j,
                                hi: (2 * j + 2).min(id.n),
                                k: 0,
                            },
                        )
                    }
                }
                let pp: Vec<_> = input.iter().map(|&ix| Parent { id, ix }).collect();
                plan(&b, &pp, pol, &mut w).unwrap();
                let indices =
                    |x: &[Parent]| x.iter().flat_map(|p| p.ix.lo..p.ix.hi).collect::<Vec<_>>();
                assert_eq!(indices(&pp), indices(&w.emitted));
                for d in &w.emitted {
                    if d.ix.k != 0 {
                        assert!(mats[d.ix.lo as usize..d.ix.hi as usize]
                            .iter()
                            .all(|k| k.is_some_and(|i| pol.mode.class(i) == d.ix.k)));
                    }
                }
                cases += 1;
            }
        }
    }
    writeln!(f, "ok {cases} mask x policy x width counterexample sweeps").unwrap();
}
fn run(pages: &[Page], views: &[View]) {
    let mut f=out("frames.csv","mode,policy,serial,t,shot,triangles,hinted_triangles,parents,draws,extra_draws,extra_pso,boundary_switches,hint_records,bytes");
    let mut trace = out(
        "anchor.csv",
        "mode,policy,serial,page,first_index,count_indices,offset_bytes,index_bytes,class",
    );
    let mut ff = out("parent.csv", "serial,t,page,first_index,end_index");
    let mut parents = vec![];
    let mut verified = 0;
    for pol in policies() {
        let b = bank(pages, pol);
        let mut w = Work::default();
        for v in std::iter::once(None).chain(views.iter().map(Some)) {
            let serial = v.map_or(0, |x| x.serial);
            if matches!(pol.name, "mid" | "all") && !matches!(serial, 0 | 325) {
                continue;
            }
            subset(pages, v, &mut parents);
            if pol.mode == Mode::Mono && pol.name == "page" {
                if let Some(v)=v { reference::check(v,pages,&parents); }
                for p in &parents {
                    writeln!(
                        ff,
                        "{serial},{:.5},{},{},{}",
                        v.map_or(-3., |x| x.t),
                        p.id.page,
                        p.ix.lo * 3,
                        p.ix.hi * 3
                    )
                    .unwrap()
                }
            }
            plan(&b, &parents, pol, &mut w).unwrap();
            assert!(audit(&parents, &w.emitted, pages, v));
            verified += 1;
            let m = metrics(&w.emitted);
            assert_eq!(
                m.tris,
                parents.iter().map(|p| p.ix.count() as u64).sum::<u64>()
            );
            let bytes = std::mem::size_of::<Span>() * b.max;
            writeln!(
                f,
                "{:?},{},{serial},{:.5},{},{},{},{},{},{},{},{},{},{}",
                pol.mode,
                pol.name,
                v.map_or(-3., |x| x.t),
                v.is_some_and(|x| x.shot) as u8,
                m.tris,
                m.hints,
                parents.len(),
                w.emitted.len(),
                w.emitted.len() - parents.len(),
                m.binds - m.base_binds,
                m.changes,
                b.max,
                bytes
            )
            .unwrap();
            if serial == 325 && matches!(pol.name, "parent" | "bounded") {
                for d in &w.emitted {
                    writeln!(
                        trace,
                        "{:?},{},{serial},{},{},{},{},{},{}",
                        pol.mode,
                        pol.name,
                        d.id.page,
                        d.ix.lo * 3,
                        d.ix.count() * 3,
                        d.ix.lo * 3 * d.id.w,
                        d.id.w,
                        d.ix.k
                    )
                    .unwrap()
                }
            }
        }
    }
    println!("{verified} full-page and camera-plan interval proofs, 690 original subset checks");
}
fn main() {
    let a = Instant::now();
    let pages = load();
    println!(
        "loaded {} pages in {:.3} s incl. decode, profiling and independent source-index audit",
        pages.len(),
        a.elapsed().as_secs_f64()
    );
    let views = views();
    println!("{} matched Arc07 camera positions", views.len());
    negatives(&pages, &views);
    run(&pages, &views);
    bench(&pages, &views);
    eval_whole(&pages, &views);
}
// Simulated command stream only. No driver call or Metal timing. Keep one
// set-pipeline per page as in F, then one more for each change within a page.
#[inline(never)]
fn issue(seq: &[Parent]) {
    let mut prev = 0;
    let mut k = None;
    for d in seq {
        if prev != d.id.page || k != Some(d.ix.k) {
            black_box(d.ix.k);
        }
        prev = d.id.page;
        k = Some(d.ix.k);
        black_box(d.id.page);
        black_box((d.id.w, d.ix.count() * 3, d.ix.lo as u64 * 3 * d.id.w as u64));
    }
}
fn bench(pages: &[Page], views: &[View]) {
    let town = views
        .iter()
        .filter(|v| (7.37..9.60).contains(&v.t) && !v.shot)
        .collect::<Vec<_>>();
    assert_eq!(town.len(), 65);
    let mut f=out("cpu.csv","mode,policy,block,order,n_frames,paired_baseline_ns_per_frame,policy_ns_per_frame,extra_ns_per_frame,bank_payload_bytes,bank_headers_bytes,work_scratch_capacity_bytes");
    let mut parents = Vec::with_capacity(512);
    for pol in policies() {
        if !(matches!(pol.name, "page" | "parent" | "bounded" | "large")
            || (pol.name == "all" && pol.mode == Mode::Mono))
        {
            continue;
        }
        let b = bank(pages, pol);
        let mut w = Work::default();
        let mut lap = |on: bool| {
            let start = Instant::now();
            for &v in &town {
                subset(pages, Some(black_box(v)), &mut parents);
                if on {
                    plan(&b, &parents, pol, &mut w).unwrap();
                    issue(&w.emitted)
                } else {
                    issue(&parents)
                }
            }
            start.elapsed().as_nanos() as f64 / town.len() as f64
        };
        let expensive = pol.name == "all";
        lap(false);
        lap(true);
        let mut times = vec![];
        for j in 0..if expensive { 4 } else { 40 } {
            let (a, b) = if j % 2 == 0 {
                (lap(false), lap(true))
            } else {
                let b = lap(true);
                (lap(false), b)
            };
            times.push((j, a, b));
        }
        let scratch = w.hints.capacity() * std::mem::size_of::<(usize, Span)>()
            + w.emitted.capacity() * std::mem::size_of::<Parent>();
        let bytes = b
            .data
            .iter()
            .map(|(_, r)| r.capacity() * std::mem::size_of::<Span>())
            .sum::<usize>();
        let headers = b.data.capacity() * std::mem::size_of::<(Identity, Vec<Span>)>();
        for (j, a, b) in times {
            writeln!(
                f,
                "{:?},{},{j},{},65,{a:.3},{b:.3},{:.3},{bytes},{headers},{scratch}",
                pol.mode,
                pol.name,
                if j % 2 == 0 { "AB" } else { "BA" },
                b - a
            )
            .unwrap()
        }
    }
    println!(
        "CPU-only alternating planning/command sink over {} old-town frames per block",
        town.len()
    );
}
