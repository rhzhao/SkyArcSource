//! Sparse index in the plane perpendicular to sunlight. A single cell
//! lookup yields the actual stems whose silhouettes a sun ray may hit.
//! No depth map, screen dependencies or off-camera caster culling.
use super::{stream::Stream, world, Mesh, Vec3};
use glam::Vec2;
use std::{
    cell::RefCell,
    collections::HashMap,
    ops::Range,
    sync::atomic::{AtomicU64, Ordering},
};

const SIDE: usize = 256;
const STEP: f32 = 12.;
const HEADERS: usize = SIDE * SIDE;
pub(super) const WORDS: usize = HEADERS * (1 + SHARE);
type Stem = [f32; 4];
// The index serves every eye within SNAP of its centre, in any direction.
const SNAP: f32 = 111.;
// Keep the centre until the eye is this far out, a metre inside the limit.
const HOLD: f32 = 110.;
// Then place the next one ahead of the eye. Straight flight crosses nearly the
// whole ball, and turning back takes 15 m before anything is rebuilt.
const LEAD: f32 = 95.;
// Receivers lie within CROWN_END (grove.wgsl) of the eye, hence of the centre.
const RECEIVERS: f32 = 1240. + SNAP;
// canopy_visibility fades a crown to nothing this far along the sun ray.
const CAST: f32 = 700.;

/// The casters of one uploaded tile. The stamp is unique to this upload, so
/// replacing a tile invalidates the index even when its id stays the same.
#[derive(Default)]
pub(super) struct Stems {
    list: Vec<Stem>,
    stamp: u64,
}
impl From<Vec<Stem>> for Stems {
    fn from(list: Vec<Stem>) -> Self {
        static NEXT: AtomicU64 = AtomicU64::new(1);
        Self { list, stamp: NEXT.fetch_add(1, Ordering::Relaxed) }
    }
}
impl std::ops::Deref for Stems {
    type Target = [Stem];
    fn deref(&self) -> &[Stem] {
        &self.list
    }
}

pub(super) fn stems(m: &Mesh) -> Stems {
    if m.cut as usize != m.indices.len()
        || m.glass_start == 0
        || !m.tiles.is_empty()
        || !m.scenery.is_empty()
    {
        return Stems::default();
    }
    pack(&m.vertices[m.glass_start as usize..]).into()
}
pub(super) fn pack(points: &[world::Vertex]) -> Vec<Stem> {
    points
        .iter()
        .filter(|v| v.part == 2.)
        .map(|v| {
            // All 24 integer bits of the float are in use. The top 6 hold the
            // species. Trees use 9 bits each for height and radius. Plants
            // below 4 m set the sign and need only 6 and 7, which leaves 5 for
            // the thinning variant. Round that down: a shadow may end up to
            // 10 m before its plant, never after it.
            let species = (v.paint[0] as u32) << 18;
            let data = if v.n[0] < 4. {
                let h = (v.n[0] * 14.).round().clamp(1., 55.) as u32;
                let r = (v.n[1] * 16.).round().clamp(1., 127.) as u32;
                let variant = (v.paint[2] * 32.).clamp(0., 31.) as u32;
                -((h + (r << 6) + (variant << 13) + species) as f32)
            } else {
                let h = (v.n[0] * 14.).round().clamp(56., 511.) as u32;
                let r = (v.n[1] * 16.).round().clamp(1., 511.) as u32;
                (h + (r << 9) + species) as f32
            };
            [v.p[0], v.p[1], v.p[2], data]
        })
        .collect()
}

// Height, radius and the distance at which grove_reach drops the plant. Trees
// outlast the shadow range, so theirs is not stored.
fn unpack(data: f32) -> (f32, f32, f32) {
    let bits = data.abs() as u32;
    if data < 0. {
        let variant = ((bits >> 13) & 31) as f32 / 32.;
        let r = ((bits >> 6) & 127) as f32 / 16.;
        ((bits & 63) as f32 / 14., r, 940. * (0.68 + 0.32 * variant))
    } else {
        (
            (bits & 511) as f32 / 14.,
            ((bits >> 9) & 511) as f32 / 16.,
            f32::INFINITY,
        )
    }
}

// Can a tile hold a caster? Measure in plan from the tile's centre to the
// receivers swept towards the sun, plus half a tile diagonal and the largest
// crown. scatter() makes the same test for each stem in three dimensions.
fn feeds(tile: Vec2, sun: Vec3) -> bool {
    let sweep = Vec2::new(sun.x, sun.z) * CAST;
    let t = (tile.dot(sweep) / sweep.length_squared()).clamp(0., 1.);
    (tile - sweep * t).length() < RECEIVERS + 725. + 40.
}

// The tiles that can feed an index, in id order, by upload stamp.
type Sources = Vec<(usize, u64)>;

// Everything an index depends on. It is reused only while all of it holds.
struct Key {
    center: Vec3,
    time: super::TimeOfDay,
    sources: Sources,
}

// Two indices fit in the buffer. The next one is written beside the live one,
// which stays intact until new headers point elsewhere.
const HALF: usize = HEADERS * SHARE / 2;
// Prepare over this much flight before the switch, and be done this far ahead,
// or a step and a quarter ahead when frames are long.
const AHEAD: f32 = 110.;
const SPARE: f32 = 10.;
const STEADY: f32 = 0.1;
// Replace a job after flying this far towards a place where its index would
// last for less than LASTS. An index may start only so many jobs, which bounds
// the work an eye circling inside its ball can waste.
const STRAY: f32 = 15.;
const LASTS: f32 = 100.;
const TRIES: u8 = 3;
// Entries per upload, 1 MiB. Fewer, fuller writes, none above the headers' size.
const BLOCK: usize = HEADERS;

#[derive(Default)]
pub(super) struct Cache(RefCell<State>);

#[derive(Default)]
struct State {
    live: Option<(Key, Range<usize>)>,
    next: Option<Job>,
    // Jobs started since the centre last moved.
    tries: u8,
    build: Build,
    eye: Vec3,
    sources: Sources,
}

fn recentre(center: Vec3, eye: Vec3) -> Vec3 {
    let v = eye - center;
    let d = v.length();
    // A jump, unlike flight, says nothing about where the eye goes next.
    if d < 2. * HOLD {
        eye + v * (LEAD / d.max(1.))
    } else {
        eye
    }
}

// Distance from the eye along a unit heading to the edge of the held ball.
fn exit(center: Vec3, eye: Vec3, heading: Vec3) -> f32 {
    let v = eye - center;
    let b = v.dot(heading);
    (b * b + HOLD * HOLD - v.length_squared()).max(0.).sqrt() - b
}

// Tiles by id. Tests stand in for the streamed geometry.
type Tiles<G> = HashMap<usize, G>;
trait Casters {
    fn casters(&self) -> &Stems;
}
impl Casters for super::Geometry {
    fn casters(&self) -> &Stems {
        &self.stems
    }
}

fn feeding<G: Casters>(tiles: &Tiles<G>, center: Vec3, sun: Vec3, out: &mut Sources) {
    out.clear();
    for (&id, m) in tiles {
        let x = (id % world::SIDE) as f32 * 1024. + 512. - world::SPAN;
        let z = (id / world::SIDE) as f32 * 1024. + 512. - world::SPAN;
        if !m.casters().is_empty() && feeds(Vec2::new(x - center.x, z - center.z), sun) {
            out.push((id, m.casters().stamp));
        }
    }
    out.sort_unstable();
}

impl Cache {
    // Candidate C03, off by default. Read once per renderer.
    pub(super) fn new() -> Self {
        let cache = Self::default();
        if let Some(raw) = std::env::var_os("SKY259_C03") {
            match raw.to_str() {
                Some("1" | "tight" | "on") => {
                    eprintln!("SKY259_C03: tight crown cells");
                    cache.0.borrow_mut().build.margin = TIGHT;
                }
                Some("0" | "off") => {}
                _ => eprintln!("SKY259_C03={raw:?} is unknown, keeping default crown cells"),
            }
        }
        cache
    }
    pub(super) fn update(
        &self,
        terrain: &Stream,
        eye: Vec3,
        time: super::TimeOfDay,
        queue: &wgpu::Queue,
        buffer: &wgpu::Buffer,
    ) -> Vec2 {
        // Queued writes land in order before the next submission. Frames in
        // flight keep reading what was live when they were submitted.
        self.0
            .borrow_mut()
            .update(&terrain.active, eye, time, &mut |at, data: &[Stem]| {
                queue.write_buffer(buffer, (at * STRIDE) as u64, bytemuck::cast_slice(data));
            })
    }
}

impl State {
    // `put` stores entries at an index of the buffer.
    fn update<G: Casters>(
        &mut self,
        tiles: &Tiles<G>,
        eye: Vec3,
        time: super::TimeOfDay,
        put: &mut impl FnMut(usize, &[Stem]),
    ) -> Vec2 {
        let State { live, next, tries, build, eye: last, sources } = self;
        let sun = time.sun();
        // Collect small steps, so that slow flight has a heading too and the
        // offset between two eyes does not pass for one.
        let moved = eye - *last;
        let step = moved.length();
        if step >= STEADY {
            *last = eye;
        }

        // A job whose inputs changed is worthless. Its half was never read.
        if let Some(job) = next {
            feeding(tiles, job.key.center, sun, sources);
            if job.key.time != time || job.key.sources != *sources {
                *next = None;
            }
        }
        let held = live.as_ref().map(|(k, _)| k.center);
        let inside = held.filter(|c| c.distance(eye) <= HOLD);
        if let Some(center) = inside {
            feeding(tiles, center, sun, sources);
            if live
                .as_ref()
                .is_some_and(|(k, _)| k.time == time && k.sources == *sources)
            {
                if (STEADY..HOLD).contains(&step) {
                    let heading = moved / step;
                    let left = exit(center, eye, heading);
                    let edge = eye + heading * left;
                    let spare = SPARE.max(1.25 * step);
                    let may = *tries < TRIES && left < AHEAD && left > 2. * spare;
                    // The flight may turn away for good. Then prepare again for
                    // where it goes now, while there is room for that, instead
                    // of holding on to a centre it misses or merely grazes.
                    if let Some(job) = next {
                        let center = job.key.center;
                        if edge.distance(center) <= HOLD && exit(center, edge, heading) >= LASTS {
                            job.astray = 0.;
                        } else {
                            job.astray += step;
                            if job.astray > STRAY && may {
                                *next = None;
                            }
                        }
                    }
                    let used = &live.as_ref().unwrap().1;
                    if next.is_none() && may {
                        let center = eye + heading * (left + LEAD);
                        feeding(tiles, center, sun, sources);
                        let from = if used.start == HEADERS {
                            HEADERS + HALF
                        } else {
                            HEADERS
                        };
                        let key = Key { center, time, sources: sources.clone() };
                        let mut job = Job::new(key, from, HALF, build);
                        job.dead = used.end > HEADERS + HALF && used.start == HEADERS;
                        job.runway = left;
                        *next = Some(job);
                        *tries += 1;
                    }
                    // Only flight towards the prepared centre moves it on. The
                    // pace runs from where the job began, so that a late start
                    // has nothing to catch up at once.
                    if let Some(job) = next {
                        if edge.distance(job.key.center) <= HOLD {
                            let share = if left <= spare {
                                1.
                            } else {
                                (job.runway - left) / (job.runway - spare).max(1.)
                            };
                            job.advance(build, tiles, share, put);
                        }
                    }
                }
                return View::new(center, sun).origin;
            }
        }

        // The live index no longer serves this eye or this scene.
        let ready = next
            .take()
            .filter(|j| inside.is_none() && !j.dead && j.key.center.distance(eye) <= HOLD);
        // Headers without entries are the same for every centre.
        let blank = live.as_ref().is_some_and(|(_, used)| used.is_empty());
        // Until all writes below are queued the buffer matches no key, even if
        // a device panic is caught in between.
        *live = None;
        let mut job = ready.unwrap_or_else(|| {
            let center = inside.unwrap_or_else(|| held.map_or(eye, |c| recentre(c, eye)));
            feeding(tiles, center, sun, sources);
            let key = Key { center, time, sources: sources.clone() };
            Job::new(key, HEADERS, HEADERS * SHARE, build)
        });
        job.advance(build, tiles, 1., put);
        if job.dead {
            // Prepared for half the buffer but too dense for it.
            job = Job::new(job.key, HEADERS, HEADERS * SHARE, build);
            job.advance(build, tiles, 1., put);
        }
        if !(blank && build.body.is_empty()) {
            put(0, build.headers(job.from));
        }
        if inside.is_none() {
            *tries = 0;
        }
        let origin = job.view.origin;
        *live = Some((job.key, job.from..job.from + build.body.len()));
        origin
    }
}

// One index under construction. Any split into steps gives the same result.
struct Job {
    key: Key,
    view: View,
    from: usize,
    room: usize,
    stems: usize,
    // Progress: stems read, the tile and stem to resume at, casters placed
    // and entries sent.
    read: usize,
    at: (usize, usize),
    placed: Option<usize>,
    sent: usize,
    dead: bool,
    // Distance to the switch at the start, and flown since on another course.
    runway: f32,
    astray: f32,
}

impl Job {
    fn new(key: Key, from: usize, room: usize, build: &mut Build) -> Self {
        build.reset();
        let view = View { margin: build.margin, ..View::new(key.center, key.time.sun()) };
        Self {
            key,
            view,
            from,
            room,
            stems: 0,
            read: 0,
            at: (0, 0),
            placed: None,
            sent: 0,
            dead: false,
            runway: 0.,
            astray: 0.,
        }
    }

    // Bring the work up to `share`. The sources must still match the key.
    fn advance<G: Casters>(
        &mut self,
        build: &mut Build,
        tiles: &Tiles<G>,
        share: f32,
        put: &mut impl FnMut(usize, &[Stem]),
    ) {
        // Rough split of the cost: cull and count, place, upload.
        let part = |from: f32, to: f32, n: usize| {
            let f = (share - from) / (to - from);
            if f >= 1. {
                n
            } else {
                (n as f32 * f.max(0.)) as usize
            }
        };
        if self.dead {
            return;
        }
        // Street trees live in the city buffer. Never include them a second
        // time here.
        let tile = |i: usize| -> &[Stem] { tiles[&self.key.sources[i].0].casters() };
        if self.stems == 0 {
            self.stems = (0..self.key.sources.len()).map(|i| tile(i).len()).sum();
        }
        let goal = part(0., 0.35, self.stems);
        while self.read < goal {
            let (i, k) = self.at;
            let list = &tile(i)[k..];
            let n = list.len().min(goal - self.read);
            build.add(&list[..n], &self.view);
            self.read += n;
            self.at = if n == list.len() {
                (i + 1, 0)
            } else {
                (i, k + n)
            };
        }
        if self.read < self.stems || share < 0.35 {
            return;
        }
        if self.placed.is_none() {
            if build.total() > self.room && self.room < HEADERS * SHARE {
                self.dead = true;
                return;
            }
            build.open();
            self.placed = Some(0);
        }
        let done = self.placed.unwrap();
        let goal = part(0.35, 0.47, build.casters.len()).max(done);
        build.place(done..goal);
        self.placed = Some(goal);
        if goal < build.casters.len() || share < 0.47 {
            return;
        }
        if build.body.len() > self.room {
            build.fit(self.room, self.key.center);
        }
        let all = build.body.len();
        let mut goal = part(0.47, 1., all);
        if share < 1. {
            goal = goal.next_multiple_of(BLOCK).min(self.sent + BLOCK).min(all);
        }
        if goal > self.sent {
            put(self.from + self.sent, &build.body[self.sent..goal]);
            self.sent = goal;
        }
    }
}

// Slack around the exact bounds of both cards, in metres. It covers rounding
// of world coordinates on either processor.
const TIGHT: Option<f32> = Some(0.05);

struct View {
    // None keeps the sum of both half heights as the bound.
    margin: Option<f32>,
    center: Vec3,
    sun: Vec3,
    axis: Vec3,
    up: Vec3,
    origin: Vec2,
}
impl View {
    fn new(center: Vec3, sun: Vec3) -> Self {
        let axis = sun.cross(Vec3::Y).normalize();
        let up = axis.cross(sun);
        let origin = Vec2::new(center.dot(axis), center.dot(up));
        Self { margin: None, center, sun, axis, up, origin }
    }
    // The cells a stem's silhouette may touch, both ends included. None if it
    // reaches no receiver of this index.
    fn cells(&self, stem: Stem) -> Option<[u8; 4]> {
        let [x, y, z, data] = stem;
        let (h, r, reach) = unpack(data);
        let p = Vec3::new(x, y + h * 0.5, z);
        let v = p - self.center;
        // Sweep the receivers towards the sun. A crown outside that capsule
        // casts away from all of them, or from further than the shader's CAST.
        let gap = v - self.sun * v.dot(self.sun).clamp(0., CAST);
        if gap.length_squared() > (RECEIVERS + h * 0.5 + r).powi(2) {
            return None;
        }
        // Low plants vanish within the shadow range. Drop those out of reach of
        // every eye served. The shader fades the rest from the actual eye.
        if v.length_squared() > (reach + SNAP + h * 0.5).powi(2) {
            return None;
        }
        let uv =
            (Vec2::new(p.dot(self.axis), p.dot(self.up)) - self.origin) / STEP + SIDE as f32 * 0.5;
        // Seen from the sun, the upright card spans the full height and the flat
        // one lies a little above the middle. Bound their union, not their sum.
        let (down, rise) = match self.margin {
            None => {
                let e = self.up.y * h * 0.5 + self.sun.y * r;
                (e, e)
            }
            Some(margin) => {
                let tip = if h < 4. { 0.49 } else { 0.625 };
                let mid = self.up.y * h * (tip - 0.5);
                let (card, flat) = (self.up.y * h * 0.5, self.sun.y * r);
                (card.max(flat - mid) + margin, card.max(flat + mid) + margin)
            }
        };
        let e = Vec2::new(r, rise) / STEP;
        let lo = (uv - Vec2::new(r, down) / STEP).floor().as_ivec2().max(glam::IVec2::ZERO);
        let hi = (uv + e)
            .floor()
            .as_ivec2()
            .min(glam::IVec2::splat(SIDE as i32 - 1));
        (lo.x <= hi.x && lo.y <= hi.y).then(|| [lo.x as u8, lo.y as u8, hi.x as u8, hi.y as u8])
    }
}
const _: () = assert!(SIDE == 256);

const STRIDE: usize = std::mem::size_of::<Stem>();
// Buffer size only: 30 MiB in total. A cell may hold more than its share.
const SHARE: usize = 29;
// Headers store offsets as f32.
const _: () = assert!(WORDS < 1 << 24);

const KEEP: usize = 1 << 19;

// A counting sort by cell, without a list per cell to grow, copy or free. The
// order within a cell is the order added. Scratch memory only: 7 MiB for the
// densest forest on the map. Beyond KEEP entries it is returned after use.
#[derive(Default)]
struct Build {
    // Passed on to the view of each job.
    margin: Option<f32>,
    casters: Vec<(Stem, [u8; 4])>,
    counts: Vec<u32>,
    // Where the next entry of each cell goes.
    slots: Vec<u32>,
    body: Vec<Stem>,
    headers: Vec<Stem>,
}

fn visit(c: [u8; 4], mut f: impl FnMut(usize)) {
    let [x0, y0, x1, y1] = c.map(usize::from);
    for j in y0..=y1 {
        for i in x0..=x1 {
            f(j * SIDE + i);
        }
    }
}

// Lengths are still those of the last build. A scene that stays dense keeps its
// memory, one that has thinned out does not.
fn trim<T>(v: &mut Vec<T>, keep: usize) {
    if v.capacity() > keep && v.len() < v.capacity() / 4 {
        v.shrink_to(keep);
    }
}

impl Build {
    fn reset(&mut self) {
        trim(&mut self.body, KEEP);
        trim(&mut self.casters, KEEP / 4);
        self.casters.clear();
        self.counts.clear();
        self.counts.resize(HEADERS, 0);
    }

    fn add(&mut self, stems: &[Stem], view: &View) {
        for &stem in stems {
            if let Some(c) = view.cells(stem) {
                visit(c, |i| self.counts[i] += 1);
                self.casters.push((stem, c));
            }
        }
    }

    fn total(&self) -> usize {
        self.counts.iter().map(|&n| n as usize).sum()
    }

    fn open(&mut self) {
        self.slots.clear();
        let mut at = 0;
        for &n in &self.counts {
            self.slots.push(at);
            at += n;
        }
        self.body.resize(at as usize, [0.; 4]);
    }

    fn place(&mut self, casters: Range<usize>) {
        for (stem, c) in &self.casters[casters] {
            visit(*c, |i| {
                self.body[self.slots[i] as usize] = *stem;
                self.slots[i] += 1;
            });
        }
    }

    // Only when all entries exceed `room`. Find the largest common limit that
    // fits, never below SHARE for the whole buffer, and keep the stems nearest
    // the centre.
    fn fit(&mut self, room: usize, center: Vec3) {
        let total = |cap: usize| {
            self.counts
                .iter()
                .map(|&n| (n as usize).min(cap))
                .sum::<usize>()
        };
        let (mut cap, mut over) = (0, self.counts.iter().max().map_or(0, |&n| n as usize));
        while over - cap > 1 {
            let mid = (cap + over) / 2;
            if total(mid) <= room {
                cap = mid;
            } else {
                over = mid;
            }
        }
        let range = |s: &Stem| (Vec3::new(s[0], s[1], s[2]) - center).length_squared();
        let (mut from, mut to) = (0, 0);
        for n in &mut self.counts {
            let len = *n as usize;
            let keep = len.min(cap);
            if keep < len {
                self.body[from..from + len]
                    .select_nth_unstable_by(keep, |a, b| range(a).total_cmp(&range(b)));
            }
            self.body.copy_within(from..from + keep, to);
            from += len;
            to += keep;
            *n = keep as u32;
        }
        self.body.truncate(to);
    }

    fn headers(&mut self, mut from: usize) -> &[Stem] {
        self.headers.clear();
        for &n in &self.counts {
            self.headers.push([from as f32, n as f32, 0., 0.]);
            from += n as usize;
        }
        &self.headers
    }
}

#[test]
fn all_tree_species_survive_the_float_index() {
    let plant = |species: u32, h: f32, r: f32, variant: f32| {
        let tree = world::Vertex {
            p: [0.; 3],
            n: [h, r, 0.],
            paint: [species as f32, 0., variant, 0.],
            part: 2.,
        };
        pack(&[tree])[0][3]
    };
    for species in 0..36 {
        let data = plant(species, 31.9, 17.2, 1.);
        let bits = data as u32;
        assert!(data > 0. && bits >> 18 == species);
        assert_eq!((bits & 511, (bits >> 9) & 511), (447, 275));
        assert_eq!(unpack(data).2, f32::INFINITY);
        // The largest and smallest low plants of grove.rs, all variants.
        for (h, r) in [(3.35, 5.63), (0.75, 0.13), (3.999, 7.9)] {
            for k in 0..=100 {
                let variant = k as f32 / 100.;
                let data = plant(species, h, r, variant);
                let (height, radius, reach) = unpack(data);
                assert!(data < 0. && (-data) as u32 >> 18 == species);
                assert!(height < 4. && (height - h).abs() < 0.08);
                assert!((radius - r).abs() < 0.04);
                let early = 940. * (0.68 + 0.32 * variant) - reach;
                assert!((-0.001..9.5).contains(&early), "{variant} {early}");
            }
        }
    }
    // The shader picks its card centre by h < 4. Rounding must not cross it.
    assert!(unpack(plant(12, 4., 1., 0.)).0 >= 4.);
}

// The CPU culls with these. Shorter values would drop visible shadows and
// longer ones only waste entries, so a change on either side must show up.
#[test]
fn shader_ranges_match_the_index() {
    let grove = include_str!("../../shaders/grove.wgsl");
    let sun = include_str!("../../shaders/sun.wgsl");
    assert!(grove.contains("const CROWN_END:f32=1240.;"));
    assert!(
        grove.contains("return select(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*variant);")
    );
    assert!(sun.contains("smoothstep(560.,700.,t)"));
    assert!(sun.contains("/12.+128.)") && sun.contains("crowns[bin.x+256*bin.y]"));
    assert_eq!((RECEIVERS, CAST, STEP, SIDE), (1351., 700., 12., 256));
    assert!(HOLD < SNAP && LEAD < HOLD);
}

#[cfg(test)]
mod bounds {
    use super::*;
    use crate::period::TimeOfDay;

    const CENTER: Vec3 = Vec3::new(-1536., 128., -1024.);

    pub(super) fn stem(p: Vec3, h: f32, r: f32, variant: f32) -> Stem {
        pack(&[world::Vertex {
            p: p.to_array(),
            n: [h, r, 0.],
            paint: [if h < 4. { 24. } else { 0. }, 0., variant, 0.],
            part: 2.,
        }])[0]
    }
    // Eyes on the rim of the ball that one index serves.
    fn rim() -> impl Iterator<Item = Vec3> {
        (0..14).map(|k| {
            let v = match k {
                0..=7 => Vec3::new([-1., 1.][k & 1], [-1., 1.][k >> 1 & 1], [-1., 1.][k >> 2]),
                _ => {
                    Vec3::from([[1., 0., 0.], [0., 1., 0.], [0., 0., 1.]][(k - 8) / 2])
                        * [-1., 1.][k % 2]
                }
            };
            CENTER + v.normalize() * (SNAP - 0.1)
        })
    }
    struct Index {
        build: Build,
        view: View,
    }
    impl Index {
        fn new(time: TimeOfDay) -> Self {
            let mut build = Build::default();
            build.reset();
            Self { build, view: View::new(CENTER, time.sun()) }
        }
        fn add(&mut self, stem: Stem) {
            self.build.add(&[stem], &self.view);
        }
        fn close(&mut self) {
            self.build.open();
            self.build.place(0..self.build.casters.len());
        }
        // The lookup of canopy_visibility.
        fn at(&self, p: Vec3) -> &[Stem] {
            let v = &self.view;
            let uv = (Vec2::new(p.dot(v.axis), p.dot(v.up)) - v.origin) / 12. + 128.;
            let bin = uv.floor().as_ivec2();
            assert!(bin.min_element() >= 0 && bin.max_element() < 256, "{bin}");
            let i = bin.x as usize + 256 * bin.y as usize;
            let end = self.build.slots[i] as usize;
            &self.build.body[end - self.build.counts[i] as usize..end]
        }
        fn holds(&self) -> bool {
            self.build.total() > 0
        }
    }

    // Walk from receivers at the edge of the range to crowns up to CAST away.
    // Each must be in the receiver's own cell, and its tile must be resident.
    #[test]
    fn every_reachable_crown_is_in_the_receivers_cell() {
        for time in [TimeOfDay::Day, TimeOfDay::Dusk] {
            let mut index = Index::new(time);
            let (sun, axis) = (index.view.sun, index.view.axis);
            let mut want = vec![];
            for (e, eye) in rim().enumerate() {
                for k in 0..48 {
                    let turn = k as f32 * std::f32::consts::TAU / 48.;
                    for slope in [-0.6f32, 0., 0.6] {
                        let (c, s) = (slope.cos(), slope.sin());
                        let dir = Vec3::new(turn.cos() * c, s, turn.sin() * c);
                        let p = eye + dir * [1239.5, 700.][(k + e) % 2];
                        for (j, t) in [1., 90., 350., 699.].into_iter().enumerate() {
                            let (h, r) = [(4.6, 1.2), (20., 6.), (32., 19.)][(j + k) % 3];
                            let side = [-0.95, 0., 0.95][(k + e + j) % 3] * r;
                            let y = [0.03, 0.5, 0.97][(k / 3 + j) % 3] * h;
                            let root = p + sun * t - axis * side - Vec3::Y * y;
                            let tile = (root / 1024.).floor() * 1024. + 512. - CENTER;
                            assert!(feeds(Vec2::new(tile.x, tile.z), sun));
                            let stem = stem(root, h, r, 0.);
                            index.add(stem);
                            want.push((p, stem));
                        }
                    }
                }
            }
            index.close();
            for (p, stem) in want {
                assert!(index.at(p).contains(&stem), "{time:?} {p} {stem:?}");
            }
        }
    }

    // A low plant that is still drawn casts from any eye served, even the one
    // facing away from it. Cull it once no such eye can see it.
    #[test]
    fn low_plants_last_as_long_as_they_are_drawn() {
        for time in [TimeOfDay::Day, TimeOfDay::Dusk] {
            for variant in [0., 0.5, 31. / 32.] {
                let reach = 940. * (0.68 + 0.32 * variant);
                for eye in rim() {
                    let away = (CENTER - eye).normalize();
                    let mut index = Index::new(time);
                    let near = stem(eye - away * (reach - 0.5), 3., 2., variant);
                    index.add(near);
                    index.close();
                    let root = Vec3::new(near[0], near[1], near[2]);
                    let foot = root + Vec3::Y * 1.5 - index.view.sun * 3.;
                    assert!(index.at(foot).contains(&near), "{time:?} {variant} {eye}");
                }
                let mut index = Index::new(time);
                index.add(stem(
                    CENTER + Vec3::X * (reach + SNAP + 4.),
                    3.,
                    2.,
                    variant,
                ));
                assert!(!index.holds());
            }
        }
    }

    #[test]
    fn only_the_sunward_side_extends_past_the_receivers() {
        for time in [TimeOfDay::Day, TimeOfDay::Dusk] {
            let sun = time.sun();
            for (along, kept) in [
                (-1380., false),
                (-1350., true),
                (1900., true),
                (2080., false),
            ] {
                let mut index = Index::new(time);
                // Bounding sphere of 14 m, centred on the line to the sun.
                index.add(stem(CENTER + sun * along - Vec3::Y * 10., 20., 4., 0.));
                assert_eq!(index.holds(), kept, "{time:?} {along}");
            }
        }
    }

    #[test]
    fn crowded_cells_keep_all_until_the_total_overflows() {
        for (room, want) in [
            (HEADERS * SHARE, [2, 40, 100]),
            (142, [2, 40, 100]),
            (141, [2, 40, 99]),
            (102, [2, 40, 60]),
            (101, [2, 40, 59]),
            (62, [2, 30, 30]),
            (61, [2, 29, 29]),
            (0, [0, 0, 0]),
        ] {
            let mut b = Build::default();
            b.reset();
            for (cell, n) in [(0, 2), (7, 40), (HEADERS - 1, 100)] {
                let [x, y] = [cell % 256, cell / 256].map(|v| v as u8);
                // Farthest first, so that the insertion order does not help.
                for k in (0..n).rev() {
                    let s = stem(CENTER + Vec3::X * k as f32, 20., 4., 0.);
                    b.casters.push((s, [x, y, x, y]));
                    b.counts[cell] += 1;
                }
            }
            b.open();
            b.place(0..b.casters.len());
            if b.total() > room {
                b.fit(room, CENTER);
            }
            let kept = [0, 7, HEADERS - 1].map(|i| b.counts[i] as usize);
            assert_eq!(kept, want, "{room}");
            assert!(b.body.len() == b.total() && b.total() <= room);
            let headers = b.headers(HEADERS).to_vec();
            for i in [0, 7, HEADERS - 1] {
                let [from, n, ..] = headers[i];
                let cell = &b.body[from as usize - HEADERS..][..n as usize];
                assert!(cell.iter().all(|s| s[0] - CENTER.x < n.max(1.)));
            }
        }
        // The equal share always fits, so the common limit never drops below it.
        assert!((HEADERS + HEADERS * SHARE) * STRIDE == 30 << 20);
    }
}

#[cfg(test)]
mod oracle;

// Drive the whole cache without a device and read the buffer like the shader.
#[cfg(test)]
mod flight {
    use super::{bounds::stem, *};
    use crate::period::TimeOfDay::{self, *};

    impl Casters for Stems {
        fn casters(&self) -> &Stems {
            self
        }
    }
    fn hash(n: usize) -> f32 {
        let mut a = (n as u32).wrapping_mul(0x9e3779b1);
        a = (a ^ a >> 15).wrapping_mul(0x85ebca6b);
        ((a ^ a >> 13) >> 8) as f32 / 16777216.
    }
    fn tile(id: usize, seed: usize, n: usize) -> Stems {
        let x = (id % world::SIDE) as f32 * 1024. - world::SPAN;
        let z = (id / world::SIDE) as f32 * 1024. - world::SPAN;
        let list: Vec<_> = (0..n)
            .map(|k| {
                let f = |j| hash(id * 7919 + seed * 104729 + k * 5 + j);
                let h = if k % 3 == 0 {
                    0.8 + 2.6 * f(3)
                } else {
                    5. + 25. * f(3)
                };
                let p = Vec3::new(x + 1024. * f(0), 300. * f(1), z + 1024. * f(2));
                stem(p, h, h * 0.4, f(4))
            })
            .collect();
        list.into()
    }
    fn id(p: Vec3) -> usize {
        let [x, z] = [p.x, p.z].map(|v| ((v + world::SPAN) / 1024.) as usize);
        z * world::SIDE + x
    }
    fn forest(from: Vec3, to: Vec3, n: usize) -> Tiles<Stems> {
        let (a, b) = (from.min(to) - 3600., from.max(to) + 3600.);
        let mut tiles = Tiles::new();
        for z in 0..=((b.z - a.z) / 1024.) as usize {
            for x in 0..=((b.x - a.x) / 1024.) as usize {
                let i = id(a + Vec3::new(x as f32, 0., z as f32) * 1024.);
                tiles.insert(i, tile(i, 0, n));
            }
        }
        tiles
    }

    struct Rig {
        state: State,
        buffer: Vec<Stem>,
        // Entries written by the last frame, and whether it published.
        sent: usize,
        flips: usize,
    }
    impl Rig {
        fn new() -> Self {
            Self {
                state: State::default(),
                buffer: vec![[-1.; 4]; WORDS],
                sent: 0,
                flips: 0,
            }
        }
        fn frame(&mut self, tiles: &Tiles<Stems>, eye: Vec3, time: TimeOfDay) {
            let Self { state, buffer, sent, flips } = self;
            *sent = 0;
            let origin = state.update(tiles, eye, time, &mut |at, data| {
                buffer[at..at + data.len()].copy_from_slice(data);
                *sent += data.len();
                *flips += usize::from(at == 0);
            });
            let (key, _) = state.live.as_ref().unwrap();
            assert!(key.center.distance(eye) <= HOLD + 0.01 && key.time == time);
            assert_eq!(origin, View::new(key.center, time.sun()).origin);
        }
        // Compare the published index with a direct one of the current scene.
        fn check(&self, tiles: &Tiles<Stems>, time: TimeOfDay) {
            let view = View::new(self.state.live.as_ref().unwrap().0.center, time.sun());
            let mut want = vec![vec![]; HEADERS];
            let mut ids: Vec<_> = tiles.keys().collect();
            ids.sort();
            for id in ids {
                for &s in tiles[id].iter() {
                    if let Some(c) = view.cells(s) {
                        visit(c, |i| want[i].push(s));
                    }
                }
            }
            assert!(want.iter().any(|b| !b.is_empty()));
            for (i, want) in want.iter().enumerate() {
                let [from, n, ..] = self.buffer[i];
                assert!(
                    self.buffer[from as usize..][..n as usize] == want[..],
                    "cell {i}"
                );
            }
        }
    }

    const START: Vec3 = Vec3::new(-3000., 400., 2000.);

    #[test]
    fn straight_flight_prepares_every_switch_and_stays_exact() {
        for (time, dir, speed) in [
            (Day, Vec3::X, 5.),
            (Dusk, Vec3::new(0.6, 0.1, -0.8), 5.),
            (Day, Vec3::new(-0.7, 0., 0.7), 2.5),
            (Dusk, Vec3::Z, 10.),
            (Day, Vec3::X, 20.),
        ] {
            let v = dir.normalize() * speed;
            let n = (1300. / speed) as usize;
            let tiles = forest(START, START + v * n as f32, 700);
            let mut rig = Rig::new();
            rig.frame(&tiles, START, time);
            let first = rig.sent;
            for k in 1..n {
                let flips = rig.flips;
                rig.frame(&tiles, START + v * k as f32, time);
                // The body went ahead in blocks. A switch sends headers only.
                assert!(rig.sent <= HEADERS, "{k}: {} of {first}", rig.sent);
                // While a job is under way the live half must stay intact.
                if rig.flips != flips || k % 17 == 0 {
                    rig.check(&tiles, time);
                }
            }
            // One switch per 205 m, after the first index centred on the eye.
            assert_eq!(
                rig.flips,
                1 + 1 + ((1300. - 110.) / 205.) as usize,
                "{time:?} {v}"
            );
        }
    }

    #[test]
    fn hovering_at_the_edge_or_turning_back_never_thrashes() {
        let tiles = forest(START, START, 400);
        let mut rig = Rig::new();
        for k in 0..400 {
            let x = 109. + 6. * (k as f32 * 0.4).sin();
            rig.frame(&tiles, START + Vec3::X * x, Day);
        }
        rig.check(&tiles, Day);
        assert!(rig.flips <= 2, "{}", rig.flips);
        // A tight orbit leaves the heading behind all the time.
        let mut rig = Rig::new();
        for k in 0..600 {
            let a = k as f32 * 0.03;
            rig.frame(
                &tiles,
                START + Vec3::new(a.cos(), 0.2 * a.sin(), a.sin()) * 170.,
                Dusk,
            );
            if k % 23 == 0 {
                rig.check(&tiles, Dusk);
            }
        }
        assert!(rig.flips < 40, "{}", rig.flips);
    }

    // Three quarters along to the switch, turn hard and leave by another side.
    #[test]
    fn a_turn_before_the_switch_prepares_again() {
        let tiles = forest(START, START, 700);
        for (time, turn) in [(Day, 2.4f32), (Dusk, -2.), (Day, 3.1)] {
            let mut rig = Rig::new();
            let (mut eye, mut heading) = (START, 0f32);
            rig.frame(&tiles, eye, time);
            for k in 0..150 {
                // Two metres a frame. The turn has a radius of 20 m.
                if (25..25 + (turn.abs() / 0.1) as usize).contains(&k) {
                    heading += 0.1 * turn.signum();
                }
                eye += Vec3::new(heading.cos(), 0., heading.sin()) * 2.;
                let flips = rig.flips;
                rig.frame(&tiles, eye, time);
                assert!(rig.sent <= HEADERS, "{time:?} {turn} {k}: {}", rig.sent);
                if rig.flips != flips {
                    rig.check(&tiles, time);
                }
            }
            assert!(rig.flips >= 2, "{time:?} {turn}");
        }
    }

    #[test]
    fn circling_inside_the_ball_starts_few_jobs_and_uploads_no_headers() {
        let tiles = forest(START, START, 300);
        for radius in [29., 50.] {
            let mut rig = Rig::new();
            for k in 0..3000 {
                let a = k as f32 * 0.02;
                let v = Vec3::new(a.cos() - 1., 0., a.sin()) * radius;
                rig.frame(&tiles, START + v, Day);
                assert!(rig.state.tries <= TRIES);
            }
            assert_eq!(rig.flips, 1, "{radius}");
            rig.check(&tiles, Day);
        }
    }

    #[test]
    fn open_sea_moves_on_without_uploads_until_trees_return() {
        let shore = START + Vec3::X * 6000.;
        let tiles = forest(shore, shore, 500);
        let mut rig = Rig::new();
        let mut dry = 0;
        for k in 0..900 {
            rig.frame(&tiles, START - Vec3::X * 1000. + Vec3::X * 8. * k as f32, Day);
            if rig.state.live.as_ref().unwrap().1.is_empty() {
                dry += 1;
                assert_eq!(rig.flips, 1, "{k}");
                // The first trees come within reach of a job after this.
                assert!(k == 0 || k > 100 || rig.sent == 0, "{k}");
            }
        }
        assert!(dry > 100 && rig.flips > 5);
        rig.check(&tiles, Day);
        // And back out: the last trees must leave the headers once.
        let flips = rig.flips;
        rig.frame(&tiles, START - Vec3::X * 4000., Day);
        assert!(rig.flips == flips + 1);
        assert!(rig.buffer[..HEADERS].iter().all(|h| h[1] == 0.));
    }

    #[test]
    fn scratch_memory_is_returned_when_the_scene_thins_out() {
        let mut b = Build::default();
        b.body.resize(4 * KEEP, [0.; 4]);
        b.casters.resize(KEEP, ([0.; 4], [0; 4]));
        b.reset();
        // Still dense last time.
        assert!(b.body.capacity() >= 4 * KEEP && b.casters.capacity() >= KEEP);
        b.body.truncate(1000);
        b.reset();
        assert!(b.body.capacity() < 2 * KEEP && b.casters.capacity() < KEEP);
    }

    #[test]
    fn edits_times_and_jumps_take_effect_in_the_same_frame() {
        let mut tiles = forest(START, START + Vec3::X * 900., 500);
        let mut rig = Rig::new();
        let mut time = Day;
        let mut eye = START;
        for k in 0..180 {
            eye += Vec3::X * 5.;
            // Spread over all phases of a job: idle, counting, placing, sending.
            let at = id(eye + Vec3::new(300., 0., 200.));
            match k % 12 {
                3 => drop(tiles.remove(&at)),
                6 => drop(tiles.insert(at, tile(at, k, 500))),
                // Same id and size, new content.
                9 => drop(tiles.insert(at, tile(at, k, 500))),
                11 if k % 5 == 0 => time = if time == Day { Dusk } else { Day },
                _ => {}
            }
            if k == 100 {
                eye += Vec3::new(-400., 90., 250.);
            }
            rig.frame(&tiles, eye, time);
            rig.check(&tiles, time);
        }
    }

    // More casters than half the buffer holds: no preparation, full rebuilds.
    #[test]
    fn dense_scenes_fall_back_to_the_whole_buffer() {
        let sun = Day.sun();
        let mut tiles = Tiles::new();
        let at = id(START);
        let list: Vec<_> = (0..42000)
            .map(|k| {
                let p = Vec3::new(
                    hash(3 * k) * 700.,
                    hash(3 * k + 1) * 300.,
                    hash(3 * k + 2) * 700.,
                );
                stem(START - sun * 100. + p - 350., 30., 31., 0.)
            })
            .collect();
        tiles.insert(at, Stems::from(list));
        let mut rig = Rig::new();
        for k in 0..60 {
            rig.frame(&tiles, START + Vec3::X * 5. * k as f32, Day);
            let (_, used) = rig.state.live.as_ref().unwrap();
            assert!(used.len() > HALF && used.end <= WORDS, "{}", used.len());
            if k % 20 == 0 || rig.sent > 0 {
                rig.check(&tiles, Day);
            }
        }
        assert_eq!(rig.flips, 2);
        // Thinned out, the next one fits half and is prepared again.
        tiles.insert(at, tile(at, 1, 500));
        let flips = rig.flips;
        for k in 60..120 {
            rig.frame(&tiles, START + Vec3::X * 5. * k as f32, Day);
        }
        rig.check(&tiles, Day);
        assert!(rig.flips > flips + 1);
    }

    #[test]
    fn an_interrupted_write_is_never_taken_for_a_valid_index() {
        let tiles = forest(START, START, 300);
        let mut rig = Rig::new();
        rig.frame(&tiles, START, Day);
        let far = START + Vec3::X * 300.;
        let state = std::panic::AssertUnwindSafe(&mut rig.state);
        let caught = std::panic::catch_unwind(move || {
            let state = state;
            state
                .0
                .update(&tiles, far, Day, &mut |_, _| panic!("device lost"));
        });
        assert!(caught.is_err() && rig.state.live.is_none());
        let tiles = forest(START, START, 300);
        rig.frame(&tiles, START, Day);
        rig.check(&tiles, Day);
    }
}

#[test]
#[ignore = "CPU benchmark. Real trees over woodland, no GPU timing."]
#[cfg(not(feature = "survey143"))]
fn crown_rebuild_cpu() {
    use crate::period::TimeOfDay;
    use std::time::Instant;
    let start = Vec3::new(-1536., 300., -1024.);
    let mut tiles = Tiles::new();
    for j in -5..=2 {
        for i in -6..=2 {
            let id = (world::SIDE as i32 / 2 + j) * world::SIDE as i32 + world::SIDE as i32 / 2 + i;
            let m = world::detailed_map(id as usize, TimeOfDay::Day.bake(), Some(127));
            tiles.insert(id as usize, stems(&m));
        }
    }
    for time in [TimeOfDay::Day, TimeOfDay::Dusk] {
        let (mut state, mut full, mut frames, mut most) = (State::default(), vec![], vec![], 0);
        for k in 0..240 {
            let eye = start + Vec3::new(-4., 0., -3.) * k as f32;
            let t = Instant::now();
            State::default().update(&tiles, eye, time, &mut |_, _| {});
            full.push(t.elapsed().as_micros());
            let mut sent = 0;
            let t = Instant::now();
            state.update(&tiles, eye, time, &mut |_, data| {
                sent += data.len() * STRIDE
            });
            if k > 0 {
                frames.push(t.elapsed().as_micros());
                most = most.max(sent);
            }
        }
        full.sort_unstable();
        frames.sort_unstable();
        eprintln!(
            "{time:?} full_us p50={} max={} frame_us p50={} p95={} max={} sent_max_bytes={most}",
            full[120], full[239], frames[119], frames[227], frames[238]
        );
    }
}

#[cfg(all(test, not(feature = "survey143")))]
mod cpu_load;
