//! B03 r2: skip the far walls of plain convex buildings in the main image.
//!
//! Only five consecutive quads that share exact corners are trusted: four
//! walls, a roof and one flat, open base. With the missing base added they
//! form a closed surface S. The rasteriser sees S after rounding its corners
//! to a grid. For any sample, front faces minus back faces of a closed surface
//! is zero, also after rounding, because shared corners round alike. So:
//!
//!   if every skipped wall AND the missing base still face away after
//!   rounding, each sample of a skipped wall is covered by a drawn face of
//!   the same building.
//!
//! A triangle with smallest altitude `a`, whose plane is `d` in front of the
//! eye measured against its normal, at most `D` away, has an image altitude of
//! at least a*d/D^2 (unit focal length). Three corners that each move by r
//! cannot flip it while that altitude exceeds 2r. `View::need` is this limit.
//!
//! `SKY259_B03`, read once:
//!   unset        original indices and commands
//!   order        reordered indices, everything drawn: the control for `cull`
//!   1 | cull     far walls are left out
//!   fault        tests only: drops walls that can face the eye
//! `SKY259_B03_GRID`   assumed snapping steps per pixel, 16 (default) to 256
//! `SKY259_B03_CHUNK`  triangles per reordered part, default 16384
//! `SKY259_B03_GAP`    smallest skipped part worth a draw call, default 512
//!
//! Main view only. The mirror, the sun and the rays need these walls. Nothing
//! is kept between frames.
use crate::world::Mesh;
use glam::{Mat4, Vec3, Vec4};
use std::{cell::Cell, ops::Range, sync::OnceLock};

const DIRECTIONS: usize = 16;
/// Smallest altitude of a building's faces. Small trim must not hold back
/// large walls, so each class has its own clusters. Below the last: rest.
const CLASSES: [f32; 3] = [2., 0.5, 0.1];
const REST: u8 = u8::MAX;
/// Corners sit on their face within this, in metres. One f32 step is 0.5 mm.
const FLAT: f32 = 0.004;
/// All other corners are at least this far behind it.
const DEEP: f32 = 0.02;
/// The eye stays this far behind each plane, whatever the distance.
const MARGIN: f32 = 0.1;
/// Nothing within this of the eye or of the near plane. Main cameras use a
/// near plane of 0.55 m or less.
const CLEARANCE: f32 = 4.;
/// Whole buildings must stay inside this many half pictures, so that no
/// guard-band clipping adds new corners.
const GUARD: f32 = 4.;
/// Grid steps: 2 * (0.71 rounding + about 0.4 f32 transform), rounded up.
const STEPS: f32 = 4.;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Mode {
    Off,
    Order,
    Cull,
    #[cfg(test)]
    Fault,
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Setup {
    mode: Mode,
    grid: f32,
    /// Indices, not triangles.
    chunk: usize,
    gap: u32,
}
const PLAIN: Setup = Setup { mode: Mode::Off, grid: 16., chunk: 3 * 16384, gap: 3 * 512 };

fn number(name: &str, default: u32, allowed: std::ops::RangeInclusive<u32>) -> Option<u32> {
    let Some(raw) = std::env::var_os(name) else {
        return Some(default);
    };
    let value = raw.to_str().and_then(|s| s.parse().ok()).filter(|v| allowed.contains(v));
    if value.is_none() {
        eprintln!("{name}={raw:?} is not within {allowed:?}. Wall culling stays off.");
    }
    value
}

fn setup() -> Setup {
    static SETUP: OnceLock<Setup> = OnceLock::new();
    *SETUP.get_or_init(|| {
        let Some(raw) = std::env::var_os("SKY259_B03") else {
            return PLAIN;
        };
        let mode = match raw.to_str() {
            Some("1" | "cull") => Mode::Cull,
            Some("order") => Mode::Order,
            #[cfg(test)]
            Some("fault") => Mode::Fault,
            _ => {
                eprintln!("SKY259_B03={raw:?} is unknown. Wall culling stays off.");
                return PLAIN;
            }
        };
        let (Some(grid), Some(chunk), Some(gap)) = (
            number("SKY259_B03_GRID", 16, 16..=256),
            number("SKY259_B03_CHUNK", 16384, 1024..=1 << 24),
            number("SKY259_B03_GAP", 512, 0..=1 << 20),
        ) else {
            return PLAIN;
        };
        let setup = Setup { mode, grid: grid as f32, chunk: 3 * chunk as usize, gap: 3 * gap };
        eprintln!("SKY259_B03 {setup:?}");
        setup
    })
}

type Quad = [Vec3; 4];

fn normal(t: [Vec3; 3]) -> Option<Vec3> {
    (t[1] - t[0]).cross(t[2] - t[0]).try_normalize()
}
fn halves(q: &Quad) -> [[Vec3; 3]; 2] {
    [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]
}
/// Smallest altitude of either half.
fn altitude(q: &Quad) -> f32 {
    let mut least = f32::INFINITY;
    for t in halves(q) {
        let sides = [t[1] - t[0], t[2] - t[1], t[0] - t[2]];
        let longest = sides.iter().map(|s| s.length()).fold(0., f32::max);
        least = least.min(sides[0].cross(sides[1]).length() / longest);
    }
    least
}

/// One trusted building.
#[derive(Clone, Copy, Debug)]
struct Solid {
    walls: [usize; 4],
    low: Vec3,
    high: Vec3,
    /// Smallest altitude of the walls, and of the missing base.
    wall: f32,
    cap: f32,
}

fn solid(quads: &[Quad; 5]) -> Option<Solid> {
    let mut corners = [Vec3::ZERO; 8];
    let mut count = 0;
    let mut low = Vec3::splat(f32::INFINITY);
    let mut high = Vec3::splat(f32::NEG_INFINITY);
    for &p in quads.iter().flatten() {
        if !p.is_finite() {
            return None;
        }
        low = low.min(p);
        high = high.max(p);
        if !corners[..count].contains(&p) {
            if count == 8 {
                return None;
            }
            corners[count] = p;
            count += 1;
        }
    }
    if count != 8 {
        return None;
    }
    // Each directed edge occurs once. All but four meet their opposite, and
    // those four form the open base.
    let edge = |i: usize| (quads[i / 4][i % 4], quads[i / 4][(i + 1) % 4]);
    let mut open = [(Vec3::ZERO, Vec3::ZERO); 4];
    let mut opened = 0;
    for i in 0..20 {
        let (a, b) = edge(i);
        if a == b || (0..i).any(|j| edge(j) == (a, b)) {
            return None;
        }
        if !(0..20).any(|j| edge(j) == (b, a)) {
            if opened == 4 || a.y != low.y || b.y != low.y {
                return None;
            }
            open[opened] = (a, b);
            opened += 1;
        }
    }
    if opened != 4 {
        return None;
    }
    // Follow the base once around. Any other shape is refused.
    let mut base: Quad = [open[0].0; 4];
    let mut at = open[0].1;
    for corner in &mut base[1..] {
        *corner = at;
        at = open.iter().find(|e| e.0 == at)?.1;
    }
    if at != base[0] || (0..4).any(|i| base[..i].contains(&base[i])) {
        return None;
    }
    // Convex with outward winding, and never thin enough to turn inside out.
    let mut walls = [0; 4];
    let (mut wall_count, mut roofs) = (0, 0);
    let mut wall = f32::INFINITY;
    for (i, q) in quads.iter().enumerate() {
        for t in halves(q) {
            let n = normal(t)?;
            let fits = corners.iter().all(|p| {
                let height = n.dot(*p - t[0]);
                if q.contains(p) { height.abs() <= FLAT } else { height <= -DEEP }
            });
            if !fits {
                return None;
            }
        }
        let up = normal(halves(q)[0])?.y;
        if up.abs() < 0.5 {
            if wall_count == 4 {
                return None;
            }
            walls[wall_count] = i;
            wall_count += 1;
            wall = wall.min(altitude(q));
        } else if up > 0. {
            roofs += 1;
        } else {
            return None;
        }
    }
    let cap = altitude(&base);
    (wall_count == 4 && roofs == 1).then_some(Solid { walls, low, high, wall, cap })
}

fn five_quads(m: &Mesh, ix: &[u32]) -> Option<[Quad; 5]> {
    let mut quads = [[Vec3::ZERO; 4]; 5];
    for (q, part) in quads.iter_mut().zip(ix.chunks_exact(6)) {
        if part[0] != part[3] || part[2] != part[4] {
            return None;
        }
        for (corner, k) in q.iter_mut().zip([0, 1, 2, 5]) {
            *corner = Vec3::from(m.vertices.get(part[k] as usize)?.p);
        }
    }
    Some(quads)
}

fn key(n: Vec3, size: f32) -> u8 {
    let Some(class) = CLASSES.iter().position(|&least| size >= least) else {
        return REST;
    };
    let turn = (n.z.atan2(n.x) / std::f32::consts::TAU).rem_euclid(1.);
    let direction = ((turn * DIRECTIONS as f32) as usize).min(DIRECTIONS - 1);
    (class * DIRECTIONS + direction) as u8
}

/// Walls of one chunk with a similar direction and size.
struct Cluster {
    indices: Range<u32>,
    axis: Vec3,
    /// Smallest `axis.dot(p)` over the wall corners.
    support: f32,
    /// Largest `|normal - axis|`.
    spread: f32,
    /// Around the whole buildings, not only these walls.
    low: Vec3,
    high: Vec3,
    centre: Vec3,
    radius: f32,
    /// Highest open base.
    base: f32,
    wall: f32,
    cap: f32,
}

#[derive(Default)]
pub(super) struct Walls {
    /// By rising first index.
    clusters: Vec<Cluster>,
    #[cfg(test)]
    solids: usize,
}

impl Walls {
    /// Must be the first statement of `Geometry::page`: B01 builds boxes from
    /// the index order, and older boxes would then hide visible buildings.
    pub(super) fn for_page(m: &mut Mesh, facade: bool) -> Self {
        let setup = setup();
        if setup.mode == Mode::Off || !facade {
            return Self::default();
        }
        Self::build(m, setup.chunk)
    }

    fn build(m: &mut Mesh, chunk: usize) -> Self {
        let mut out = Self::default();
        let mut spans: Vec<_> = m.scenery.iter().map(|t| t.far.clone()).collect();
        spans.sort_unstable_by_key(|r| r.start);
        let odd = spans.windows(2).any(|w| w[0].end > w[1].start)
            || spans.iter().any(|r| {
                r.start > r.end || (r.end - r.start) % 3 != 0 || r.end as usize > m.indices.len()
            });
        if odd {
            eprintln!("SKY259_B03: unexpected tile ranges, page is left as it was");
            return out;
        }
        let mut solids: Vec<Solid> = Vec::new();
        // Per triangle of one tile: cluster key and building.
        let mut tags: Vec<(u8, u32)> = Vec::new();
        let mut order: Vec<usize> = Vec::new();
        let mut sorted: Vec<u32> = Vec::new();
        for far in spans {
            let span = far.start as usize..far.end as usize;
            solids.clear();
            tags.clear();
            tags.resize(span.len() / 3, (REST, 0));
            let mut i = 0;
            // Tiles hold whole faces in file order. A building split between
            // two tiles or detail levels is therefore never recognised.
            while i + 30 <= span.len() {
                let ix = &m.indices[span.start + i..span.start + i + 30];
                let found = five_quads(m, ix).and_then(|q| Some((q, solid(&q)?)));
                let Some((quads, body)) = found else {
                    i += 3;
                    continue;
                };
                for w in body.walls {
                    let direction = halves(&quads[w]).map(|t| normal(t).unwrap_or(Vec3::ZERO));
                    let tag = key(direction[0], body.wall.min(body.cap));
                    let at = i / 3 + 2 * w;
                    tags[at..at + 2].fill((tag, solids.len() as u32));
                }
                solids.push(body);
                i += 30;
            }
            if solids.is_empty() {
                continue;
            }
            #[cfg(test)]
            {
                out.solids += solids.len();
            }
            // Small parts keep neighbours together, which B01 relies on.
            for start in (0..tags.len()).step_by(chunk / 3) {
                let end = (start + chunk / 3).min(tags.len());
                order.clear();
                order.extend(start..end);
                // Stable: the file order remains within each key.
                order.sort_by_key(|&t| tags[t].0);
                sorted.clear();
                for &t in &order {
                    let at = span.start + 3 * t;
                    sorted.extend_from_slice(&m.indices[at..at + 3]);
                }
                let first = span.start + 3 * start;
                m.indices[first..first + sorted.len()].copy_from_slice(&sorted);
                let mut from = 0;
                while from < order.len() && tags[order[from]].0 != REST {
                    let tag = tags[order[from]].0;
                    let count = order[from..].iter().take_while(|&&t| tags[t].0 == tag).count();
                    let members = order[from..from + count].iter().map(|&t| &solids[tags[t].1 as usize]);
                    let begin = first + 3 * from;
                    let made = Cluster::new(m, begin..begin + 3 * count, members);
                    out.clusters.extend(made);
                    from += count;
                }
            }
        }
        out
    }
}

impl Cluster {
    fn new<'a>(m: &Mesh, at: Range<usize>, solids: impl Iterator<Item = &'a Solid>) -> Option<Self> {
        let corners = |t: &[u32]| [0, 1, 2].map(|k| Vec3::from(m.vertices[t[k] as usize].p));
        let ix = &m.indices[at.clone()];
        let mut sum = Vec3::ZERO;
        for t in ix.chunks_exact(3) {
            sum += normal(corners(t))?;
        }
        let axis = sum.try_normalize()?;
        let (mut support, mut spread) = (f32::INFINITY, 0f32);
        for t in ix.chunks_exact(3) {
            let p = corners(t);
            spread = spread.max((normal(p)? - axis).length());
            for q in p {
                support = support.min(axis.dot(q));
            }
        }
        let mut c = Self {
            indices: at.start as u32..at.end as u32,
            axis,
            support,
            spread: spread + 1e-5,
            low: Vec3::splat(f32::INFINITY),
            high: Vec3::splat(f32::NEG_INFINITY),
            centre: Vec3::ZERO,
            radius: 0.,
            base: f32::NEG_INFINITY,
            wall: f32::INFINITY,
            cap: f32::INFINITY,
        };
        for s in solids {
            c.low = c.low.min(s.low);
            c.high = c.high.max(s.high);
            c.base = c.base.max(s.low.y);
            c.wall = c.wall.min(s.wall);
            c.cap = c.cap.min(s.cap);
        }
        c.centre = (c.low + c.high) * 0.5;
        c.radius = (c.high - c.low).length() * 0.5 + 0.05;
        Some(c)
    }

    /// Written so that NaN and infinity end in `false`, which draws.
    fn hidden(&self, view: &View) -> bool {
        let Some(need) = view.need(self) else {
            return false;
        };
        let far = (view.eye - self.centre).length() + self.radius;
        // n.(e-p) <= axis.e - support + spread*|e-p| for every wall here.
        let behind = self.support - self.axis.dot(view.eye) - self.spread * far;
        let above = view.eye.y - self.base;
        behind > MARGIN && above > MARGIN && behind * self.wall >= need && above * self.cap >= need
    }
}

/// One picture. Never reuse it for the mirror or the sun.
struct View {
    eye: Vec3,
    origin: Vec3,
    /// Clip x, y and w as functions of a position relative to `origin`.
    rows: [Vec4; 3],
    /// Grid steps per unit of tangent, the smaller of both axes.
    scale: f32,
}
impl View {
    fn new(clip: Mat4, size: [u32; 2], origin: Vec3, eye: Vec3, grid: f32) -> Self {
        let t = clip.transpose();
        let depth = t.w_axis.truncate().length();
        let across = t.x_axis.truncate().length() * size[0] as f32;
        let down = t.y_axis.truncate().length() * size[1] as f32;
        Self {
            eye: origin + eye,
            origin,
            rows: [t.x_axis, t.y_axis, t.w_axis],
            scale: 0.5 * across.min(down) / depth * grid,
        }
    }
    /// The smallest altitude times plane distance that survives snapping.
    /// None if the cluster is close, behind, or far beside the picture.
    fn need(&self, c: &Cluster) -> Option<f32> {
        let outside = self.eye.cmplt(c.low - Vec3::splat(CLEARANCE)).any()
            || self.eye.cmpgt(c.high + Vec3::splat(CLEARANCE)).any();
        let at = (c.centre - self.origin).extend(1.);
        let reach = self.rows.map(|r| r.truncate().length() * c.radius);
        let nearest = self.rows[2].dot(at) - reach[2];
        let beside = |i: usize| self.rows[i].dot(at).abs() + reach[i];
        let far = (self.eye - c.centre).length() + c.radius;
        let need = STEPS * far * far / self.scale;
        (outside
            && nearest > CLEARANCE
            && beside(0) <= GUARD * nearest
            && beside(1) <= GUARD * nearest
            && need > 0.
            && need.is_finite())
        .then_some(need)
    }
}

/// Triangles and draw calls of one picture.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(super) struct Counts {
    pub(super) offered: u64,
    pub(super) skipped: u64,
    /// Hidden, but not worth a draw call.
    pub(super) spared: u64,
    pub(super) runs: u32,
    pub(super) draws: u32,
    pub(super) tests: u32,
}

pub(super) struct Control {
    mode: Cell<Mode>,
    last: Cell<Counts>,
}
impl Control {
    pub(super) fn new() -> Self {
        Self { mode: Cell::new(setup().mode), last: Cell::default() }
    }
    /// Swap `Order` and `Cull` in one process. Off is fixed at load.
    #[cfg(test)]
    #[allow(dead_code)]
    pub(super) fn set(&self, mode: Mode) {
        assert!(setup().mode != Mode::Off && mode != Mode::Off, "set SKY259_B03 before loading");
        self.mode.set(mode);
        self.last.set(Counts::default());
    }
    #[cfg(test)]
    #[allow(dead_code)]
    pub(super) fn last(&self) -> Counts {
        self.last.get()
    }
    /// `clip` maps positions relative to `origin`; the eye is `eye` from it.
    pub(super) fn begin(&self, clip: Mat4, size: [u32; 2], origin: Vec3, eye: Vec3) -> Pass {
        let setup = setup();
        Pass {
            mode: self.mode.get(),
            gap: setup.gap,
            view: View::new(clip, size, origin, eye, setup.grid),
            counts: Counts::default(),
        }
    }
    pub(super) fn finish(&self, pass: Pass) {
        self.last.set(pass.counts);
    }
    pub(super) fn report(&self) -> String {
        if self.mode.get() == Mode::Off {
            return String::new();
        }
        let n = self.last.get();
        format!(
            "\nB03 {:?}: offered {} skipped {} spared {} triangles, runs {} draws {} tests {}",
            self.mode.get(), n.offered, n.skipped, n.spared, n.runs, n.draws, n.tests
        )
    }
}

pub(super) struct Pass {
    mode: Mode,
    gap: u32,
    view: View,
    counts: Counts,
}
impl Pass {
    /// Forward one accepted range without its hidden walls. The range may begin
    /// or end anywhere, also inside a cluster, so B01 can cut it first.
    pub(super) fn draw(&mut self, walls: &Walls, run: Range<u32>, mut emit: impl FnMut(Range<u32>)) {
        if self.mode == Mode::Off || walls.clusters.is_empty() || run.is_empty() {
            return emit(run);
        }
        self.counts.runs += 1;
        self.counts.offered += u64::from(run.end - run.start) / 3;
        let mut from = run.start;
        let mut open = run.start..run.start;
        if self.mode != Mode::Order {
            let first = walls.clusters.partition_point(|c| c.indices.end <= run.start);
            for c in walls.clusters[first..].iter().take_while(|c| c.indices.start < run.end) {
                self.counts.tests += 1;
                if !self.skips(c) {
                    continue;
                }
                let part = c.indices.start.max(run.start)..c.indices.end.min(run.end);
                if part.start == open.end {
                    open.end = part.end;
                } else {
                    self.cut(&run, &mut from, &open, &mut emit);
                    open = part;
                }
            }
            self.cut(&run, &mut from, &open, &mut emit);
        }
        if from < run.end {
            self.counts.draws += 1;
            emit(from..run.end);
        }
    }
    /// A gap at either end of the run is free. One in between costs a draw.
    fn cut(&mut self, run: &Range<u32>, from: &mut u32, gap: &Range<u32>, emit: &mut impl FnMut(Range<u32>)) {
        let size = gap.end - gap.start;
        if size == 0 {
            return;
        }
        if gap.start != run.start && gap.end != run.end && size < self.gap {
            self.counts.spared += u64::from(size) / 3;
            return;
        }
        if *from < gap.start {
            self.counts.draws += 1;
            emit(*from..gap.start);
        }
        self.counts.skipped += u64::from(size) / 3;
        *from = gap.end;
    }
    fn skips(&self, c: &Cluster) -> bool {
        #[cfg(test)]
        if self.mode == Mode::Fault {
            return !c.hidden(&self.view);
        }
        c.hidden(&self.view)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::Tile;

    const SIZE: [u32; 2] = [1536, 1081];

    /// Half width, height and half depth.
    fn block(at: Vec3, size: Vec3, angle: f32) -> [Quad; 5] {
        let turn = glam::Quat::from_rotation_y(angle);
        let c = [(-1., -1.), (-1., 1.), (1., 1.), (1., -1.)].map(|(x, z)| {
            let p = at + turn * Vec3::new(x * size.x, 0., z * size.z);
            Vec3::new(p.x, at.y, p.z)
        });
        let up = Vec3::Y * size.y;
        let wall = |i: usize| {
            let j = (i + 1) % 4;
            [c[i], c[j], c[j] + up, c[i] + up]
        };
        [wall(0), wall(1), wall(2), wall(3), c.map(|p| p + up)]
    }
    fn mesh(tiles: &[Vec<Quad>]) -> Mesh {
        let mut m = Mesh::default();
        for quads in tiles {
            let start = m.indices.len() as u32;
            for &q in quads {
                m.face(q, [0.; 4], 3.5);
            }
            m.scenery.push(Tile {
                center: Vec3::ZERO,
                radius: 1e4,
                reach: f32::INFINITY,
                id: m.scenery.len(),
                far: start..m.indices.len() as u32,
            });
        }
        m
    }
    fn clip(eye: Vec3, aim: Vec3) -> Mat4 {
        let aspect = SIZE[0] as f32 / SIZE[1] as f32;
        Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), aspect, 0.55)
            * Mat4::look_at_rh(Vec3::ZERO, aim - eye, Vec3::Y)
    }
    /// The origin is the eye itself, as for a camera at the aircraft.
    fn view(eye: Vec3, aim: Vec3, grid: f32) -> View {
        View::new(clip(eye, aim), SIZE, eye, Vec3::ZERO, grid)
    }
    fn pass(mode: Mode, eye: Vec3, aim: Vec3) -> Pass {
        Pass { mode, gap: 0, view: view(eye, aim, 256.), counts: Counts::default() }
    }
    fn drawn(m: &Mesh, walls: &Walls, run: Range<u32>, mut pass: Pass) -> (Vec<u32>, Counts) {
        let mut out = Vec::new();
        let mut last = run.start;
        pass.draw(walls, run.clone(), |r| {
            assert!(!r.is_empty() && r.start >= last && r.end <= run.end);
            last = r.end;
            out.extend_from_slice(&m.indices[r.start as usize..r.end as usize]);
        });
        assert_eq!(out.len() as u64 / 3 + pass.counts.skipped, u64::from(run.end - run.start) / 3);
        (out, pass.counts)
    }
    fn facing(m: &Mesh, tri: &[u32], eye: Vec3) -> f32 {
        let t = [0, 1, 2].map(|k| Vec3::from(m.vertices[tri[k] as usize].p));
        normal(t).unwrap().dot(eye - t[0])
    }
    fn all(m: &Mesh) -> Range<u32> {
        0..m.indices.len() as u32
    }

    #[test]
    fn only_closed_outward_blocks_with_a_flat_base_are_trusted() {
        let good = block(Vec3::new(2000., 20., -3000.), Vec3::new(9., 30., 6.), 0.4);
        assert_eq!(solid(&good).unwrap().walls, [0, 1, 2, 3]);
        let change = |edit: &dyn Fn(&mut [Quad; 5])| {
            let mut q = good;
            edit(&mut q);
            solid(&q).is_none()
        };
        let (corner, across) = (good[4][0], good[4][2]);
        let foot = good[0][0];
        assert!(change(&|q| q.iter_mut().for_each(|f| f.reverse())), "inside out");
        assert!(change(&|q| q[2].reverse()), "one wall flipped");
        assert!(change(&|q| q.iter_mut().flatten().for_each(|p| p.x = -p.x)), "mirrored");
        assert!(change(&|q| q[1][0].x += 0.01), "one-centimetre gap");
        assert!(change(&|q| q[1][0].x = f32::from_bits(q[1][0].x.to_bits() + 1)), "one-bit gap");
        assert!(change(&|q| q[3] = q[1]), "missing wall");
        assert!(change(&|q| q[0][0].y = f32::NAN), "NaN");
        assert!(
            change(&|q| q.iter_mut().flatten().filter(|p| **p == foot).for_each(|p| p.y -= 1.)),
            "sloping base"
        );
        assert!(
            change(&|q| q
                .iter_mut()
                .flatten()
                .filter(|p| **p == corner)
                .for_each(|p| *p = p.lerp(across, 0.7))),
            "dented roof"
        );
        let thin = block(Vec3::new(2000., 20., -3000.), Vec3::new(9., 30., 0.004), 0.);
        assert!(solid(&thin).is_none(), "an 8 mm sheet can turn inside out");
    }

    #[test]
    fn low_close_mirrored_and_invalid_views_keep_everything() {
        let mut m = mesh(&[block(Vec3::new(0., 20., 0.), Vec3::new(10., 30., 10.), 0.).to_vec()]);
        let walls = Walls::build(&mut m, 3 * 16384);
        let aim = Vec3::new(0., 30., 0.);
        let skipped = |eye: Vec3| drawn(&m, &walls, all(&m), pass(Mode::Cull, eye, aim)).1.skipped;
        assert_eq!(skipped(Vec3::new(200., 60., 150.)), 4);
        for eye in [
            Vec3::new(200., 20.05, 150.),   // level with the open base
            Vec3::new(4000., 20.2, 3000.),  // above it by less than a grid step
            Vec3::new(200., -60., 150.),    // the eye of the water mirror
            Vec3::new(13.9, 40., 0.),       // the near plane can cut the front
            Vec3::new(0., 40., 0.),         // inside
            Vec3::splat(f32::NAN),
        ] {
            assert_eq!(skipped(eye), 0, "{eye}");
        }
        // Behind the camera, or far beside the picture.
        let eye = Vec3::new(200., 60., 150.);
        for aim in [eye * 2., eye + Vec3::new(150., 0., -200.)] {
            assert_eq!(drawn(&m, &walls, all(&m), pass(Mode::Cull, eye, aim)).1.skipped, 0);
        }
    }

    #[test]
    fn a_turn_across_a_wall_plane_restores_it_in_the_same_frame() {
        let mut m = mesh(&[block(Vec3::ZERO, Vec3::new(10., 30., 10.), 0.).to_vec()]);
        let walls = Walls::build(&mut m, 3 * 16384);
        for (z, count) in [(5., 6), (9.95, 4), (10., 4), (15., 4)] {
            let eye = Vec3::new(99., 50., z);
            let (out, n) = drawn(&m, &walls, all(&m), pass(Mode::Cull, eye, Vec3::Y * 10.));
            assert_eq!(n.skipped, count, "z = {z}");
            let front = |ix: &[u32]| ix.chunks_exact(3).filter(|t| facing(&m, t, eye) >= 0.).count();
            assert_eq!(front(&out), front(&m.indices), "z = {z}");
        }
    }

    fn town() -> Mesh {
        let sheet = [(40., 0.), (50., 0.), (50., 9.), (40., 9.)].map(|(x, y)| Vec3::new(x, y, 0.));
        let mut quads = vec![sheet];
        for i in 0..60 {
            let at = Vec3::new((i % 10) as f32 * 30., (i % 5) as f32, (i / 10) as f32 * 30.);
            quads.extend(block(at, Vec3::new(8., 12. + i as f32 * 0.3, 5.), i as f32 * 0.37));
            quads.push(sheet.map(|p| p + Vec3::Z * i as f32));
        }
        mesh(&[quads.clone(), quads])
    }

    #[test]
    fn any_range_loses_only_walls_that_face_away() {
        let source = town();
        for chunk in [3 * 64, 3 * 16384] {
            let mut m = town();
            let walls = Walls::build(&mut m, chunk);
            assert_eq!(walls.solids, 120);
            // The same triangles in every part of every tile.
            for t in &m.scenery {
                for a in (t.far.start as usize..t.far.end as usize).step_by(chunk) {
                    let r = a..(a + chunk).min(t.far.end as usize);
                    let set = |ix: &[u32]| {
                        let mut v: Vec<_> = ix.chunks_exact(3).map(|t| [t[0], t[1], t[2]]).collect();
                        v.sort_unstable();
                        v
                    };
                    assert_eq!(set(&source.indices[r.clone()]), set(&m.indices[r]));
                }
            }
            let end = m.indices.len() as u32;
            let (mut skipped, mut fault) = (0, 0);
            for step in 0..90u32 {
                let a = step as f32 * std::f32::consts::TAU / 90.;
                let aim = Vec3::new(135., 10., 75.);
                let eye = aim + Vec3::new(500. * a.cos(), 200., 500. * a.sin());
                // B01 may cut anywhere on a triangle boundary.
                let run = 3 * (step * 7 % 100)..end - 3 * (step * 11 % 100);
                let whole = &m.indices[run.start as usize..run.end as usize];
                let front = |ix: &[u32]| ix.chunks_exact(3).filter(|t| facing(&m, t, eye) >= 0.).count();
                let (out, n) = drawn(&m, &walls, run.clone(), pass(Mode::Cull, eye, aim));
                assert_eq!(front(&out), front(whole), "step {step}");
                // Each tile stores one sheet, then 60 times a block and a sheet.
                let sheets = |ix: &[u32]| ix.chunks_exact(3).filter(|t| t[0] % 1444 % 24 < 4).count();
                assert_eq!(sheets(&out), sheets(whole));
                skipped += n.skipped;
                let (out, _) = drawn(&m, &walls, run.clone(), pass(Mode::Fault, eye, aim));
                fault += front(whole) - front(&out);
                let (out, n) = drawn(&m, &walls, run, pass(Mode::Order, eye, aim));
                assert_eq!((out.as_slice(), n.draws, n.skipped), (whole, 1, 0));
            }
            assert!(skipped > 0 && fault > 0, "skipped {skipped}, fault {fault}");
        }
    }

    /// Integer coverage after snapping, with the top-left rule.
    fn covers(t: [[i64; 2]; 3], x: i64, y: i64) -> bool {
        let area = (t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[1][1] - t[0][1]) * (t[2][0] - t[0][0]);
        if area == 0 {
            return false;
        }
        let t = if area > 0 { t } else { [t[0], t[2], t[1]] };
        (0..3).all(|i| {
            let (p, q) = (t[i], t[(i + 1) % 3]);
            let (dx, dy) = (q[0] - p[0], q[1] - p[1]);
            let side = dx * (y - p[1]) - dy * (x - p[0]);
            side > 0 || side == 0 && (dy < 0 || dy == 0 && dx > 0)
        })
    }

    /// Far, thin and edge-on buildings, sampled at every grid point nearby.
    /// `old` repeats the r1 rule. Its losses are printed, not assumed.
    #[test]
    fn snapped_coverage_is_never_lost() {
        let mut seed = 259u32;
        let mut random = |low: f32, high: f32| {
            seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
            low + (high - low) * (seed >> 8) as f32 / 16777216.
        };
        let grid = 16i64;
        let (mut used, mut old, mut lost, mut old_lost) = (0, 0, 0, 0);
        for n in 0..12_000 {
            let distance = 10f32.powf(random(1.8, 3.8));
            let mut side = || (distance * 10f32.powf(random(-4., -2.))).max(0.02);
            let size = Vec3::new(side(), side(), side());
            let at = Vec3::new(random(500., 3000.), random(5., 60.), random(-5000., -1000.));
            let quads = block(at, size, random(0., 6.28));
            let Some(body) = solid(&quads) else { continue };
            // Cases: beside a wall plane, just above the base, anywhere.
            let n0 = normal(halves(&quads[0])[0]).unwrap();
            let (off, up) = (random(0.11, 0.05 * distance), random(0.11, 0.05 * distance));
            let a = random(0., 6.28);
            let eye = match n % 3 {
                0 => quads[0][0] - n0 * off + n0.cross(Vec3::Y) * distance + Vec3::Y * up,
                1 => at + Vec3::new(a.cos() * distance, up, a.sin() * distance),
                _ => at + Vec3::new(a.cos() * distance, random(0.05, 1.) * distance, a.sin() * distance),
            };
            let aim = at + Vec3::new(random(-0.1, 0.1), 0., random(-0.1, 0.1)) * distance;
            let mut m = mesh(&[quads.to_vec()]);
            let walls = Walls::build(&mut m, 3 * 16384);
            let v = view(eye, aim, grid as f32);
            let new_rule: Vec<Range<u32>> =
                walls.clusters.iter().filter(|c| c.hidden(&v)).map(|c| c.indices.clone()).collect();
            let old_rule = |t: &[u32]| t[0] < 16 && eye.y > body.low.y + 0.1 && facing(&m, t, eye) < -0.1;
            let clip = clip(eye, aim);
            let snap = |i: u32| {
                let h = clip * (Vec3::from(m.vertices[i as usize].p) - eye).extend(1.);
                let x = (h.x / h.w * 0.5 + 0.5) * SIZE[0] as f32;
                let y = (0.5 - h.y / h.w * 0.5) * SIZE[1] as f32;
                [x, y].map(|c| (c * grid as f32).round() as i64)
            };
            let tris: Vec<_> = m
                .indices
                .chunks_exact(3)
                .enumerate()
                .map(|(i, t)| {
                    let at = 3 * i as u32;
                    ([snap(t[0]), snap(t[1]), snap(t[2])], new_rule.iter().any(|r| r.contains(&at)), old_rule(t))
                })
                .collect();
            used += i32::from(tris.iter().any(|t| t.1));
            old += i32::from(tris.iter().any(|t| t.2));
            let all = || tris.iter().flat_map(|t| t.0);
            let (x0, x1) = (all().map(|p| p[0]).min().unwrap(), all().map(|p| p[0]).max().unwrap());
            let (y0, y1) = (all().map(|p| p[1]).min().unwrap(), all().map(|p| p[1]).max().unwrap());
            // Any grid point may be a sample. Large outlines get a coarser net.
            let (sx, sy) = (((x1 - x0) / 48).max(1), ((y1 - y0) / 48).max(1));
            for y in (y0..=y1).step_by(sy as usize) {
                for x in (x0..=x1).step_by(sx as usize) {
                    let hit: Vec<_> = tris.iter().filter(|t| covers(t.0, x, y)).collect();
                    lost += i32::from(!hit.is_empty() && hit.iter().all(|t| t.1));
                    old_lost += i32::from(!hit.is_empty() && hit.iter().all(|t| t.2));
                }
            }
        }
        eprintln!("B03 snapping: r2 used {used}, lost {lost}. r1 used {old}, lost {old_lost}");
        assert!(used > 500, "the rule was hardly exercised: {used}");
        assert_eq!(lost, 0);
    }

    #[test]
    fn small_gaps_inside_a_run_are_not_worth_a_draw() {
        let mut m = mesh(&[block(Vec3::ZERO, Vec3::new(10., 30., 10.), 0.).to_vec()]);
        let walls = Walls::build(&mut m, 3 * 16384);
        let mut p = pass(Mode::Cull, Vec3::new(200., 60., 150.), Vec3::Y * 10.);
        p.gap = 3 * 512;
        let (_, n) = drawn(&m, &walls, all(&m), p);
        assert_eq!(n.skipped + n.spared, 4);
        assert!(n.draws <= 2);
    }

    #[cfg(not(feature = "survey143"))]
    #[test]
    fn real_districts_keep_every_triangle_in_its_tile() {
        let mut base = Mesh::default();
        let (mut solids, mut clusters, mut walls_total, mut triangles) = (0, 0, 0, 0);
        crate::world::kovik::districts(&mut base, |mut page| {
            triangles += page.indices.len() / 3;
            let sums = |m: &Mesh| -> Vec<u64> {
                let part = |t: &Tile| &m.indices[t.far.start as usize..t.far.end as usize];
                m.scenery.iter().map(|t| part(t).iter().map(|&i| u64::from(i)).sum()).collect()
            };
            let before = sums(&page);
            let walls = Walls::build(&mut page, 3 * 16384);
            assert_eq!(before, sums(&page));
            assert!(walls.clusters.windows(2).all(|w| w[0].indices.end <= w[1].indices.start));
            solids += walls.solids;
            clusters += walls.clusters.len();
            walls_total += walls.clusters.iter().map(|c| c.indices.len() / 3).sum::<usize>();
        });
        eprintln!("B03: {solids} blocks, {clusters} clusters, {walls_total} walls of {triangles} triangles");
        // r1 counted 573,971 blocks without the 2 cm depth rule.
        assert!(solids > 0 && solids <= 580_000, "{solids}");
        assert!(walls_total <= 8 * solids);
    }
}
