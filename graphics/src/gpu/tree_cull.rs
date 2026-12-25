//! Finer selection of tree instances, for the main image only (experiment B04 r2).
//!
//! Streets and forest are separate switches with separate counts.
//!
//! Streets: the 5248 trees of the city are stored in an order without spatial
//! coherence. Each frame the visible ones are written, in that order, to a
//! compact instance table. The table is never kept for another frame.
//!
//! Forest: `world::grove::ranges` still decides which tiers of a tile are
//! offered. Chunks of them that `grove_vs` would collapse, or that lie outside
//! the side planes, are left out, and trailing cards likewise.
//!
//! The shader is unchanged. Instance order is unchanged too, so ties under
//! GreaterEqual resolve as before. Only `SORT` changes the order. The sun-ray
//! crown index, the city shadow grid, the mirror and the ray data never come
//! here: they are built from the full lists.
//!
//! Read once. Unset means the original commands and no extra memory.
//!   SKY259_B04_STREET   0 | off, 1 | cull, tests also: fault
//!   SKY259_B04_FOREST   0 | off, 1 | cull, tests also: fault
//!   SKY259_B04_SORT     1: order each tier of a tile by 128 m cells at upload
//!   SKY259_B04_BRIDGE   vertices worth one draw call, default 1536
//! `off` prepares everything and then issues the original commands.

use super::{w, Mesh};
use crate::world::Vertex;
use glam::{Vec3, Vec4};
use std::{
    cell::{Cell, RefCell},
    ops::Range,
    sync::OnceLock,
};

/// Trees per chunk of a stream tile, and per group of street trees.
const FOREST: usize = 128;
const STREET: usize = 32;
/// Metres, for f32 rounding up to 25 km from the origin.
const MARGIN: f32 = 0.5;
const SLACK: f32 = 1.;
/// Wind moves a tip by at most 0.89 m at the highest weather level, 2.
const SWAY: f32 = 1.;
/// Not calibrated on a GPU.
const BRIDGE: u32 = 1536;
const STRIDE: usize = std::mem::size_of::<Vertex>();

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Mode {
    Off,
    Cull,
    /// A view that is 60 m too narrow. An image comparison must notice it.
    #[cfg(test)]
    Fault,
}

fn parse(value: &str) -> Option<Mode> {
    match value {
        "0" | "off" => Some(Mode::Off),
        "1" | "cull" => Some(Mode::Cull),
        #[cfg(test)]
        "fault" => Some(Mode::Fault),
        _ => None,
    }
}

#[derive(Clone, Copy, Debug)]
struct Setup {
    street: Option<Mode>,
    forest: Option<Mode>,
    sort: bool,
    bridge: u32,
}

fn setup() -> Setup {
    static SETUP: OnceLock<Setup> = OnceLock::new();
    *SETUP.get_or_init(|| {
        let mode = |name: &str| {
            let raw = std::env::var_os(name)?;
            let mode = raw.to_str().and_then(parse);
            if mode.is_none() {
                panic!("unknown {name}={raw:?}");
            }
            mode.filter(|m| *m!=Mode::Off)
        };
        let forest=mode("SKY259_B04_FOREST");
        let s = Setup {
            street: mode("SKY259_B04_STREET"),
            forest,
            sort: forest==Some(Mode::Cull) && std::env::var("SKY259_B04_SORT").is_ok_and(|v| v == "1"),
            bridge: std::env::var("SKY259_B04_BRIDGE")
                .ok()
                .and_then(|t| t.parse().ok())
                .unwrap_or(BRIDGE),
        };
        if s.street.is_some() || s.forest.is_some() {
            eprintln!("SKY259_B04 {s:?}");
        }
        s
    })
}

// The two distance rules of grove.wgsl. A test pins the shader text.
fn reach(h: f32, variant: f32) -> f32 {
    let far = if h >= 12. {
        5400.
    } else if h < 4. {
        940.
    } else {
        2300.
    };
    far * (0.68 + 0.32 * variant)
}
fn branch(h: f32, variant: f32) -> f32 {
    (h * 17.).min(282.) * (0.68 + 0.32 * variant)
}

#[derive(Clone, Copy)]
struct Chunk {
    end: u32,
    // Bounds of the roots, then the largest extents and ranges of the trees.
    low: Vec3,
    high: Vec3,
    height: f32,
    side: f32,
    reach: f32,
    branch: f32,
}

impl Chunk {
    fn of(stems: &[Vertex], end: u32) -> Self {
        let mut c = Self {
            end,
            low: Vec3::splat(f32::INFINITY),
            high: Vec3::splat(f32::NEG_INFINITY),
            height: 0.,
            side: 0.,
            reach: 0.,
            branch: 0.,
        };
        for v in stems {
            let [h, r, _] = v.n;
            c.low = c.low.min(v.p.into());
            c.high = c.high.max(v.p.into());
            c.height = c.height.max(h);
            // The overhead card is a rotated square.
            c.side = c.side.max(r * 1.4143 + SWAY);
            c.reach = c.reach.max(reach(h, v.paint[2]));
            c.branch = c.branch.max(branch(h, v.paint[2]));
        }
        c
    }

    /// How many leading vertices any tree of the chunk needs. The cards are in
    /// the order side 0..6, overhead 6..12, boughs 12..24.
    fn cards(&self, view: &View) -> u32 {
        if !view.eye.is_finite() || !view.origin.is_finite() { return 24; }
        let (low, high) = (self.low - view.origin, self.high - view.origin);
        let gap = (low - view.eye).max(view.eye - high).max(Vec3::ZERO);
        let d2 = gap.length_squared();
        if d2 > (self.reach + SLACK).powi(2) {
            return 0;
        }
        let side = Vec3::new(self.side, 0., self.side);
        let (a, b) = (low - side, high + side + Vec3::Y * self.height);
        let (centre, half) = ((a + b) * 0.5, (b - a) * 0.5);
        let hidden = view
            .planes
            .iter()
            .any(|p| p.dot(centre.extend(1.)) + p.truncate().abs().dot(half) < -view.margin);
        if hidden {
            return 0;
        }
        if d2 <= (self.branch + SLACK).powi(2) {
            return 24;
        }
        // The shader drops the overhead card where rise < 0.008 d2.
        let rise = (view.eye.y - low.y).abs().max((view.eye.y - high.y).abs()) + 0.01;
        if rise * rise < 0.0078 * d2 {
            6
        } else {
            12
        }
    }
}

fn sound(stems: &[Vertex]) -> bool {
    stems.iter().all(|v| {
        v.part == 2.
            && Vec3::from(v.p).is_finite()
            && v.n[0] > 0.
            && v.n[0].is_finite()
            && v.n[1] >= 0.
            && v.n[1].is_finite()
            && (0.0..=1.).contains(&v.paint[2])
    })
}

/// Interleave the bits of two cell numbers, so that neighbours stay close.
fn morton(p: [f32; 3], cell: f32) -> u32 {
    let spread = |v: f32| {
        let v = ((v + 32768.) / cell) as u32;
        (0..16).fold(0, |a, k| a | (v >> k & 1) << (2 * k))
    };
    spread(p[0]) | spread(p[2]) << 1
}

/// Leading vertices drawn in each state of a plan.
const CARDS: [u32; 4] = [0, 6, 12, 24];
fn state(cards: u32) -> usize {
    match cards {
        0 => 0,
        1..=6 => 1,
        7..=12 => 2,
        _ => 3,
    }
}

/// Covers a row of items with draws at the least cost, counting each draw as
/// `bridge` vertices. One draw of everything is among the choices, so a plan
/// never asks for more vertices than the original.
#[derive(Default)]
struct Planner {
    back: Vec<[u8; 4]>,
    states: Vec<u8>,
}

impl Planner {
    /// `items` are (cards needed, trees). Cards beyond `cap` were never drawn.
    fn plan(&mut self, cap: u32, bridge: u32, items: impl Iterator<Item = (u32, u32)>) {
        const NEVER: u64 = u64::MAX / 2;
        let top = state(cap);
        let cheapest = |cost: &[u64; 4]| (0..4).min_by_key(|&k| cost[k]).unwrap();
        let mut cost = [0, NEVER, NEVER, NEVER];
        self.back.clear();
        for (need, trees) in items {
            let need = state(need).min(top);
            let best = cheapest(&cost);
            let mut next = [NEVER; 4];
            let mut back = [best as u8; 4];
            if need == 0 {
                next[0] = cost[best];
            }
            for k in need.max(1)..=top {
                let open = cost[best] + u64::from(bridge);
                if cost[k] <= open {
                    back[k] = k as u8;
                }
                next[k] = cost[k].min(open) + u64::from(CARDS[k]) * u64::from(trees);
            }
            cost = next;
            self.back.push(back);
        }
        let mut at = cheapest(&cost) as u8;
        self.states.clear();
        self.states.resize(self.back.len(), 0);
        for (slot, back) in self.states.iter_mut().zip(&self.back).rev() {
            *slot = at;
            at = back[at as usize];
        }
    }

    /// Emit the draws in order. `ends` are the running totals of trees.
    fn runs(&self, ends: impl Iterator<Item = u32>, mut emit: impl FnMut(u32, Range<u32>)) {
        let (mut from, mut start, mut last) = (0u32, 0u32, 0u8);
        for (&state, end) in self.states.iter().zip(ends) {
            if state != last {
                if last != 0 {
                    emit(CARDS[last as usize], start..from);
                }
                (start, last) = (from, state);
            }
            from = end;
        }
        if last != 0 {
            emit(CARDS[last as usize], start..from);
        }
    }
}

/// Bounds of the trees of one streamed tile, created and dropped with their
/// buffer. A replaced tile can therefore never meet old bounds.
#[derive(Default)]
pub(super) struct Clusters(Box<[Chunk]>);

impl Clusters {
    /// Call before the vertices are uploaded and after the crown index has
    /// taken its own copy: `SORT` moves the trees inside their tiers.
    pub(super) fn tile(m: &mut Mesh) -> Self {
        let first = m.glass_start as usize;
        let tiers = [m.casters.start, m.casters.end];
        if setup().forest.is_none() || first == 0 || first >= m.vertices.len() {
            return Self::default();
        }
        // Never move a vertex that a triangle refers to.
        let sort = setup().sort && m.indices.iter().all(|&i| (i as usize) < first);
        Self::build(&mut m.vertices[first..], tiers, sort)
    }

    fn build(stems: &mut [Vertex], [tall, mid]: [u32; 2], sort: bool) -> Self {
        let ends = [tall as usize, mid as usize, stems.len()];
        if ends[0] > ends[1] || ends[1] > ends[2] || !sound(stems) {
            return Self::default();
        }
        let mut list = Vec::with_capacity(stems.len() / FOREST + 3);
        let mut from = 0;
        for end in ends {
            if sort {
                stems[from..end].sort_by_cached_key(|v| morton(v.p, 128.));
            }
            while from < end {
                let to = (from + FOREST).min(end);
                list.push(Chunk::of(&stems[from..to], to as u32));
                from = to;
            }
        }
        Self(list.into())
    }

    /// Emit parts of `0..cards` x `0..trees` in instance order.
    fn walk(
        &self,
        planner: &mut Planner,
        [cards, trees]: [u32; 2],
        view: &View,
        bridge: u32,
        mut emit: impl FnMut(u32, Range<u32>),
    ) {
        let covered = self.0.last().is_some_and(|c| c.end >= trees);
        if !covered || !matches!(cards, 12 | 24) {
            return emit(cards, 0..trees);
        }
        let used = self.0.partition_point(|c| c.end < trees) + 1;
        let list = &self.0[..used];
        let mut from = 0;
        let items = list.iter().map(|c| {
            let n = c.end.min(trees) - from;
            from += n;
            (c.cards(view), n)
        });
        planner.plan(cards, bridge, items);
        planner.runs(list.iter().map(|c| c.end.min(trees)), emit);
    }
}

/// The street trees of one city, in their original order, and an index of them
/// by place. Both live as long as the renderer that built the city.
struct Street {
    stems: Box<[Vertex]>,
    trees: Box<[Chunk]>,
    groups: Box<[Chunk]>,
    // Tree numbers by group. A group ends at its `end`.
    order: Box<[u32]>,
}

/// Memory for one selection. Sized once.
#[derive(Default)]
struct Scratch {
    planner: Planner,
    // Cards needed by each street tree, then those of the visible ones.
    need: Vec<u8>,
    seen: Vec<u8>,
    table: Vec<Vertex>,
}

impl Street {
    fn new(stems: &[Vertex]) -> Option<Self> {
        if stems.is_empty() || !sound(stems) {
            return None;
        }
        let mut order: Vec<u32> = (0..stems.len() as u32).collect();
        order.sort_by_key(|&i| morton(stems[i as usize].p, 64.));
        let mut group = Vec::with_capacity(STREET);
        let groups = order
            .chunks(STREET)
            .enumerate()
            .map(|(k, ids)| {
                group.clear();
                group.extend(ids.iter().map(|&i| stems[i as usize]));
                Chunk::of(&group, (k * STREET + ids.len()) as u32)
            })
            .collect();
        Some(Self {
            stems: stems.into(),
            trees: stems.iter().map(|v| Chunk::of(&[*v], 0)).collect(),
            groups,
            order: order.into(),
        })
    }

    /// Fill `table` and `seen` with the visible trees, in the original order.
    fn select(&self, view: &View, s: &mut Scratch) {
        s.need.clear();
        s.need.resize(self.stems.len(), 0);
        let mut from = 0;
        for g in self.groups.iter() {
            if g.cards(view) > 0 {
                for &i in &self.order[from..g.end as usize] {
                    s.need[i as usize] = self.trees[i as usize].cards(view) as u8;
                }
            }
            from = g.end as usize;
        }
        s.table.clear();
        s.seen.clear();
        for (stem, &need) in self.stems.iter().zip(&s.need) {
            if need > 0 {
                s.table.push(*stem);
                s.seen.push(need);
            }
        }
    }

    fn plan(s: &mut Scratch, bridge: u32, emit: impl FnMut(u32, Range<u32>)) {
        s.planner.plan(24, bridge, s.seen.iter().map(|&n| (u32::from(n), 1)));
        s.planner.runs(1..=s.seen.len() as u32, emit);
    }
}

struct View {
    planes: [Vec4; 4],
    origin: Vec3,
    eye: Vec3,
    margin: f32,
}

/// One group of the main image. Index 0 is the original submission, 1 is ours.
/// Vertices are shader invocations asked for.
#[derive(Clone, Copy, Default, Debug, PartialEq, Eq)]
pub(super) struct Count {
    pub(super) draws: [u64; 2],
    pub(super) vertices: [u64; 2],
    pub(super) upload: u64,
}
impl Count {
    fn offer(&mut self, cards: u32, trees: u32) {
        self.draws[0] += 1;
        self.vertices[0] += u64::from(cards) * u64::from(trees);
    }
    fn send(&mut self, cards: u32, trees: &Range<u32>) {
        self.draws[1] += 1;
        self.vertices[1] += u64::from(cards) * u64::from(trees.end - trees.start);
    }
    fn add(&mut self, o: &Self) {
        for k in 0..2 {
            self.draws[k] += o.draws[k];
            self.vertices[k] += o.vertices[k];
        }
        self.upload += o.upload;
    }
}

/// State of one renderer. Counts are streets, then forest.
pub(super) struct Control {
    modes: Cell<[Mode; 2]>,
    bridge: u32,
    street: Option<(Street, w::Buffer)>,
    scratch: RefCell<Scratch>,
    last: Cell<[Count; 2]>,
    sum: Cell<[Count; 2]>,
    frames: Cell<u64>,
}

impl Control {
    pub(super) fn new(d: &w::Device, trees: &[Vertex]) -> Self {
        let setup = setup();
        let mut scratch = Scratch::default();
        let street = setup.street.and_then(|_| Street::new(trees)).map(|s| {
            let n = trees.len();
            scratch.need.reserve(n);
            scratch.seen.reserve(n);
            scratch.table.reserve(n);
            scratch.planner.back.reserve(n);
            scratch.planner.states.reserve(n);
            let table = d.create_buffer(&w::BufferDescriptor {
                label: Some("Visible street trees"),
                size: (n * STRIDE) as u64,
                usage: w::BufferUsages::VERTEX | w::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            });
            (s, table)
        });
        if setup.street.is_some() && street.is_none() {
            eprintln!("SKY259_B04_STREET: no usable street trees, the original path stays");
        }
        Self {
            modes: Cell::new([setup.street, setup.forest].map(|m| m.unwrap_or(Mode::Off))),
            bridge: setup.bridge,
            street,
            scratch: RefCell::new(scratch),
            last: Default::default(),
            sum: Default::default(),
            frames: Default::default(),
        }
    }

    /// Alternate `[street, forest]` in one process. Start with both variables
    /// at 0, otherwise nothing was prepared.
    #[cfg(test)]
    #[allow(dead_code)]
    pub(super) fn set(&self, modes: [Mode; 2]) {
        let s = setup();
        assert!(s.street.is_some() || modes[0] == Mode::Off, "SKY259_B04_STREET was not set");
        assert!(s.forest.is_some() || modes[1] == Mode::Off, "SKY259_B04_FOREST was not set");
        self.modes.set(modes);
    }
    #[cfg(test)]
    #[allow(dead_code)]
    pub(super) fn last(&self) -> [Count; 2] {
        self.last.get()
    }

    /// `origin` and `eye` as in the frame uniforms, planes relative to `origin`.
    pub(super) fn begin(&self, planes: &[Vec4; 4], origin: Vec3, eye: Vec3) -> Pass<'_> {
        Pass {
            control: self,
            view: View { planes: *planes, origin, eye, margin: MARGIN },
            counts: Default::default(),
        }
    }
}

impl Drop for Control {
    fn drop(&mut self) {
        let n = self.frames.get();
        let s = setup();
        if n == 0 || (s.street.is_none() && s.forest.is_none()) {
            return;
        }
        for (k, name) in ["street", "forest"].into_iter().enumerate() {
            let c = self.sum.get()[k];
            let mean = |v: u64| v as f64 / n as f64;
            eprintln!(
                "SKY259_B04 {name} last mode {:?}: {n} frames, mean draws {:.1} -> {:.1}, vertices {:.0} -> {:.0}, upload {:.0} B",
                self.modes.get()[k],
                mean(c.draws[0]),
                mean(c.draws[1]),
                mean(c.vertices[0]),
                mean(c.vertices[1]),
                mean(c.upload)
            );
        }
    }
}

/// The trees of one main image. Holds nothing that a later frame could reuse.
pub(super) struct Pass<'a> {
    control: &'a Control,
    view: View,
    counts: [Count; 2],
}

fn margin(mode: Mode) -> f32 {
    match mode {
        #[cfg(test)]
        Mode::Fault => -60.,
        _ => MARGIN,
    }
}

impl Pass<'_> {
    /// Draw the visible street trees. False means that nothing was recorded and
    /// the caller has to issue the original draw.
    pub(super) fn street(
        &mut self,
        queue: &w::Queue,
        p: &mut w::RenderPass<'_>,
        trees: u32,
    ) -> bool {
        let mode = self.control.modes.get()[0];
        let count = &mut self.counts[0];
        count.offer(24, trees);
        let ready = self.control.street.as_ref().filter(|(s, _)| s.stems.len() == trees as usize);
        let (Some((street, table)), true) = (ready, mode != Mode::Off) else {
            count.send(24, &(0..trees));
            return false;
        };
        self.view.margin = margin(mode);
        let mut guard = self.control.scratch.borrow_mut();
        let scratch = &mut *guard;
        street.select(&self.view, scratch);
        if scratch.table.is_empty() {
            return true;
        }
        // Lands before the submission of this frame, like the frame uniforms.
        let bytes: &[u8] = bytemuck::cast_slice(&scratch.table);
        queue.write_buffer(table, 0, bytes);
        count.upload = bytes.len() as u64;
        p.set_vertex_buffer(0, table.slice(..));
        Street::plan(scratch, self.control.bridge, |cards, trees| {
            count.send(cards, &trees);
            p.draw(0..cards, trees);
        });
        true
    }

    /// `vertices` and `instances` start at zero, as `grove::ranges` returns them.
    pub(super) fn forest(
        &mut self,
        clusters: &Clusters,
        vertices: Range<u32>,
        instances: Range<u32>,
        mut draw: impl FnMut(Range<u32>, Range<u32>),
    ) {
        let mode = self.control.modes.get()[1];
        let count = &mut self.counts[1];
        count.offer(vertices.end, instances.end);
        let mut emit = |cards: u32, trees: Range<u32>| {
            count.send(cards, &trees);
            draw(0..cards, trees);
        };
        if mode == Mode::Off {
            return emit(vertices.end, instances);
        }
        self.view.margin = margin(mode);
        let mut scratch = self.control.scratch.borrow_mut();
        let whole = [vertices.end, instances.end];
        clusters.walk(&mut scratch.planner, whole, &self.view, self.control.bridge, emit);
    }

    pub(super) fn finish(self) {
        let c = self.control;
        let mut sum = c.sum.get();
        for (a, b) in sum.iter_mut().zip(&self.counts) {
            a.add(b);
        }
        c.sum.set(sum);
        c.last.set(self.counts);
        c.frames.set(c.frames.get() + 1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use glam::{Mat4, Quat, Vec2};

    struct Dice(u32);
    impl Dice {
        fn next(&mut self) -> f32 {
            self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
            (self.0 >> 8) as f32 / 16777216.
        }
        fn span(&mut self, a: f32, b: f32) -> f32 {
            a + (b - a) * self.next()
        }
    }

    fn view(origin: Vec3, eye: Vec3, yaw: f32, pitch: f32, margin: f32) -> (View, Mat4) {
        let turn = Quat::from_rotation_y(yaw) * Quat::from_rotation_x(pitch);
        let vp = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), 2853. / 2007., 0.15)
            * Mat4::from_quat(turn.conjugate())
            * Mat4::from_translation(-eye);
        // The closure in draw_scene.
        let r = vp.transpose();
        let planes =
            [r.w_axis + r.x_axis, r.w_axis - r.x_axis, r.w_axis + r.y_axis, r.w_axis - r.y_axis]
                .map(|a| a / a.truncate().length().max(1e-5));
        (View { planes, origin, eye, margin }, vp)
    }

    /// Cards of one tree that grove_vs keeps and whose corners are not all
    /// beyond one side plane. Returns the vertices needed. `wind` is -1..=1.
    fn needed(v: &Vertex, view: &View, vp: &Mat4, wind: f32) -> u32 {
        let root = Vec3::from(v.p) - view.origin;
        let eye = view.eye - root;
        let d2 = eye.length_squared();
        let [h, radius, _] = v.n;
        let rise = eye.y * eye.y;
        if d2 > reach(h, v.paint[2]).powi(2) {
            return 0;
        }
        let right = Vec2::new(eye.z, -eye.x) / eye.x.hypot(eye.z).max(0.01);
        let angle = std::f32::consts::TAU * (v.p[0] * 0.12371 + v.p[2] * 0.39453).rem_euclid(1.);
        let mut need = 0;
        for card in 0..4u32 {
            let (overhead, close) = (card == 1, card >= 2);
            if (close && d2 > branch(h, v.paint[2]).powi(2))
                || (overhead && rise < d2 * 0.008)
                || (!overhead && rise > d2 * 0.972)
            {
                continue;
            }
            let clip = [(-1., 0.), (1., 0.), (1., 1.), (-1., 1.)].map(|(x, y): (f32, f32)| {
                let (mut offset, mut tip) =
                    (Vec3::new(right.x * x * radius, h * y, right.y * x * radius), y);
                if close {
                    let side = if card == 3 { 1. } else { -1. };
                    let turn = right * 0.5 + side * 0.866 * Vec2::new(-right.y, right.x);
                    tip = 0.21 + 0.79 * y;
                    let bough = turn * x * radius * 0.89 + right * side * tip * radius * 0.14;
                    offset = Vec3::new(bough.x, tip * h * 0.92, bough.y);
                }
                if overhead {
                    let c = Vec2::from_angle(angle).rotate(Vec2::new(x, y * 2. - 1.) * radius);
                    tip = if h < 4. { 0.49 } else { 0.625 };
                    offset = Vec3::new(c.x, h * tip, c.y);
                }
                let flex = wind * 1.37 * (1. + 2. * 0.66) * (h * 0.023).min(0.28) * tip * tip;
                *vp * (root + offset + Vec3::new(flex, 0., flex * 0.34)).extend(1.)
            });
            let gone = clip.iter().all(|c| c.x < -c.w)
                || clip.iter().all(|c| c.x > c.w)
                || clip.iter().all(|c| c.y < -c.w)
                || clip.iter().all(|c| c.y > c.w);
            if !gone {
                need = 6 * (card + 1);
            }
        }
        need
    }

    fn tree(p: Vec3, h: f32, r: f32, variant: f32) -> Vertex {
        Vertex { p: p.to_array(), n: [h, r, 0.5], paint: [3., 0., variant, 0.], part: 2. }
    }

    fn stand(dice: &mut Dice, at: Vec3, n: usize) -> (Vec<Vertex>, [u32; 2]) {
        let mut list: Vec<_> = (0..n)
            .map(|k| {
                let h = [dice.span(12., 32.), dice.span(4., 12.), dice.span(0.75, 3.9)][k * 3 / n];
                let row = (k * 3 % n) as f32 / n as f32;
                let p = at
                    + Vec3::new(
                        dice.next() * 1024.,
                        dice.next() * 200.,
                        (row + dice.next() * 0.05) * 1024.,
                    );
                tree(p, h, h * dice.span(0.1, 1.4), dice.next())
            })
            .collect();
        // Stable tiers by height.
        list.sort_by_key(|v| if v.n[0] >= 12. { 0 } else { 1 + u8::from(v.n[0] < 4.) });
        let tall = list.iter().filter(|v| v.n[0] >= 12.).count() as u32;
        let low = list.iter().filter(|v| v.n[0] < 4.).count() as u32;
        (list, [tall, n as u32 - low])
    }

    fn clusters(stems: &mut [Vertex], tiers: [u32; 2], sort: bool) -> Clusters {
        let c = Clusters::build(stems, tiers, sort);
        assert_eq!(c.0.last().unwrap().end as usize, stems.len());
        c
    }

    /// Trees that would lose a visible card, and the vertices asked for.
    fn lost(
        stems: &[Vertex],
        c: &Clusters,
        whole: [u32; 2],
        view: &View,
        vp: &Mat4,
        wind: f32,
        bridge: u32,
    ) -> (usize, u64) {
        let [cards, trees] = whole;
        let mut given = vec![0; stems.len()];
        let (mut at, mut sent) = (0, 0);
        c.walk(&mut Planner::default(), whole, view, bridge, |n, ix| {
            assert!(ix.start >= at && ix.start < ix.end && ix.end <= trees);
            assert!(CARDS[1..].contains(&n) && n <= cards);
            at = ix.end;
            sent += u64::from(n) * u64::from(ix.end - ix.start);
            given[ix.start as usize..ix.end as usize].fill(n);
        });
        assert!(sent <= u64::from(cards) * u64::from(trees));
        let bad = stems[..trees as usize]
            .iter()
            .zip(&given)
            .filter(|(v, &n)| needed(v, view, vp, wind).min(cards) > n)
            .count();
        (bad, sent)
    }

    #[test]
    fn forest_keeps_every_visible_card_and_a_narrow_view_is_noticed() {
        let mut dice = Dice(259);
        let (mut offered, mut sent, mut wrong) = (0u64, 0, 0);
        for k in 0..240 {
            let at = Vec3::new(dice.span(-20000., 20000.), 40., dice.span(-20000., 20000.));
            let (mut stems, tiers) = stand(&mut dice, at, 1500);
            let c = clusters(&mut stems, tiers, k % 2 == 1);
            let far = [700., 1500., 3000., 6500.][k % 4];
            let origin =
                at + Vec3::new(dice.span(-far, far), dice.span(-20., 900.), dice.span(-far, far));
            let eye = Vec3::new(dice.span(-20., 20.), dice.span(-5., 9.), dice.span(-20., 20.));
            let (yaw, pitch) = (dice.span(-3.1, 3.1), dice.span(-1.5, 0.4));
            let (mut v, vp) = view(origin, eye, yaw, pitch, MARGIN);
            for whole in [[24, 1500], [12, tiers[1]], [12, tiers[0]], [24, 777]] {
                for (wind, bridge) in [(1., BRIDGE), (-1., 0), (1., u32::MAX)] {
                    let (bad, n) = lost(&stems, &c, whole, &v, &vp, wind, bridge);
                    assert_eq!(bad, 0, "case {k}, {whole:?}");
                    offered += u64::from(whole[0]) * u64::from(whole[1]);
                    sent += n;
                }
            }
            // Selected for a view 60 m too narrow, tree by tree.
            v.margin = -60.;
            wrong += stems
                .iter()
                .filter(|s| needed(s, &v, &vp, 1.) > Chunk::of(&[**s], 1).cards(&v))
                .count();
        }
        assert!(wrong > 0, "the wrong view must lose trees");
        assert!(sent > 0 && sent < offered);
    }

    #[test]
    fn sorting_moves_trees_only_inside_their_tier() {
        let (mut stems, tiers) = stand(&mut Dice(5), Vec3::ZERO, 900);
        let before = stems.clone();
        let c = clusters(&mut stems, tiers, true);
        let key = |v: &Vertex| bytemuck::bytes_of(v).to_vec();
        let mut from = 0;
        for end in [tiers[0] as usize, tiers[1] as usize, 900] {
            let [mut a, mut b] =
                [&before, &stems].map(|s| s[from..end].iter().map(key).collect::<Vec<_>>());
            assert_ne!(a, b);
            a.sort();
            b.sort();
            assert_eq!(a, b);
            // No chunk crosses a tier.
            assert!(c.0.iter().any(|c| c.end as usize == end));
            from = end;
        }
        let mut again = before.clone();
        clusters(&mut again, tiers, false);
        assert!(again.iter().map(key).eq(before.iter().map(key)));
    }

    #[test]
    fn plans_are_the_cheapest_of_all_covers() {
        let mut dice = Dice(77);
        let mut planner = Planner::default();
        let mut split = 0;
        for round in 0..600 {
            let len = 1 + round % 6;
            let cap = [12, 24][round % 2];
            let bridge = [0, 7, 60, 400, 1536][round % 5];
            let items: Vec<_> = (0..len)
                .map(|_| (CARDS[(dice.next() * 4.) as usize], 1 + (dice.next() * 40.) as u32))
                .collect();
            let price = |states: &[u8]| {
                let mut last = 0;
                let mut sum = 0u64;
                for (&s, &(need, n)) in states.iter().zip(&items) {
                    if CARDS[s as usize] < need.min(cap) || CARDS[s as usize] > cap {
                        return None;
                    }
                    sum += u64::from(CARDS[s as usize] * n)
                        + u64::from(bridge) * u64::from(s != 0 && s != last);
                    last = s;
                }
                Some(sum)
            };
            planner.plan(cap, bridge, items.iter().copied());
            let got = price(&planner.states).unwrap();
            let best = (0..4usize.pow(len as u32))
                .filter_map(|code| {
                    let states: Vec<_> = (0..len).map(|k| (code >> (2 * k) & 3) as u8).collect();
                    price(&states)
                })
                .min();
            assert_eq!(Some(got), best, "{items:?} {cap} {bridge}");
            let mut draws = vec![];
            let mut end = 0;
            planner.runs(
                items.iter().map(|i| {
                    end += i.1;
                    end
                }),
                |n, ix| draws.push((n, ix)),
            );
            let cost: u64 = draws
                .iter()
                .map(|(n, ix)| u64::from(n * (ix.end - ix.start)) + u64::from(bridge))
                .sum();
            assert_eq!(cost, got);
            split += usize::from(draws.len() > 1);
        }
        assert!(split > 50);
        // One near chunk must not drag a long row of far ones along.
        planner.plan(24, 1536, (0..40).map(|k| (if k == 0 { 24 } else { 6 }, 128)));
        assert_eq!(planner.states[..3], [3, 1, 1]);
    }

    /// Like the city: consecutive trees are far apart.
    fn town(dice: &mut Dice, n: usize) -> Vec<Vertex> {
        (0..n)
            .map(|_| {
                let p = Vec3::new(
                    dice.span(-500., 3800.),
                    dice.span(4., 53.),
                    dice.span(-5200., 7000.),
                );
                let h = dice.span(4.8, 26.5);
                tree(p, h, h * dice.span(0.2, 0.37), dice.span(0.65, 1.))
            })
            .collect()
    }

    #[test]
    fn the_street_table_is_exact_ordered_and_only_good_for_its_own_view() {
        let mut dice = Dice(41);
        let stems = town(&mut dice, 3000);
        let street = Street::new(&stems).unwrap();
        let mut s = Scratch::default();
        let (mut seen, mut stale, mut wrong) = (0, 0, 0);
        let mut before: Vec<u8> = vec![];
        for k in 0..120 {
            let origin =
                Vec3::new(dice.span(-1500., 5000.), dice.span(8., 900.), dice.span(-6000., 7500.));
            let (yaw, pitch) = (dice.span(-3.1, 3.1), dice.span(-1.5, 0.3));
            let (mut v, vp) = view(origin, Vec3::new(3., 4., -9.), yaw, pitch, MARGIN);
            let wind = if k % 2 == 0 { 1. } else { -1. };
            street.select(&v, &mut s);
            // The groups must not hide anything a single test would keep.
            let direct: Vec<_> =
                stems.iter().map(|t| Chunk::of(&[*t], 1).cards(&v) as u8).collect();
            assert_eq!(s.need, direct);
            let kept = stems.iter().zip(&direct).filter(|(_, &n)| n > 0).map(|(t, _)| *t);
            let kept: Vec<Vertex> = kept.collect();
            assert_eq!(
                bytemuck::cast_slice::<_, u8>(&s.table),
                bytemuck::cast_slice::<_, u8>(&kept)
            );
            let mut given = vec![0; s.table.len()];
            let mut at = 0;
            Street::plan(&mut s, BRIDGE, |cards, ix| {
                assert!(ix.start >= at && ix.end as usize <= given.len());
                at = ix.end;
                given[ix.start as usize..ix.end as usize].fill(cards);
            });
            for (t, &n) in s.table.iter().zip(&given) {
                assert!(needed(t, &v, &vp, wind) <= n);
            }
            let must: Vec<_> = stems.iter().map(|t| needed(t, &v, &vp, wind)).collect();
            assert!(must.iter().zip(&s.need).all(|(&m, &n)| m <= u32::from(n)));
            seen += must.iter().filter(|&&m| m > 0).count();
            // Faults: the table of the previous frame, and a narrow view.
            if !before.is_empty() {
                stale += must.iter().zip(&before).filter(|(&m, &n)| m > u32::from(n)).count();
            }
            before.clone_from(&s.need);
            v.margin = -60.;
            street.select(&v, &mut s);
            wrong += must.iter().zip(&s.need).filter(|(&m, &n)| m > u32::from(n)).count();
        }
        assert!(seen > 1000 && stale > 0 && wrong > 0, "{seen} {stale} {wrong}");
    }

    #[test]
    fn selections_reuse_their_memory() {
        let stems = town(&mut Dice(9), 2000);
        let street = Street::new(&stems).unwrap();
        let mut s = Scratch::default();
        s.table.reserve(2000);
        s.seen.reserve(2000);
        s.need.reserve(2000);
        s.planner.back.reserve(2000);
        s.planner.states.reserve(2000);
        let room = |s: &Scratch| {
            [
                s.table.capacity(),
                s.seen.capacity(),
                s.need.capacity(),
                s.planner.back.capacity(),
                s.planner.states.capacity(),
            ]
        };
        let first = room(&s);
        for k in 0..40 {
            let (v, _) = view(Vec3::new(1600., 700., 900.), Vec3::ZERO, k as f32, -0.6, MARGIN);
            street.select(&v, &mut s);
            Street::plan(&mut s, 0, |_, _| {});
        }
        assert_eq!(room(&s), first);
    }

    #[test]
    fn distances_take_away_cards_one_after_the_other() {
        let c = Chunk::of(&[tree(Vec3::ZERO, 20., 6., 1.)], 1);
        let cards = |far: f32, up: f32| {
            let (v, _) = view(Vec3::ZERO, Vec3::new(0., up, far), 0., 0., MARGIN);
            c.cards(&v)
        };
        assert_eq!([cards(281., 5.), cards(290., 5.), cards(290., 60.)], [24, 6, 12]);
        assert_eq!([cards(5400., 5.), cards(5402., 5.), cards(-50., 5.)], [6, 0, 0]);
    }

    #[test]
    fn unknown_contents_are_drawn_whole() {
        let (v, _) = view(Vec3::ZERO, Vec3::ZERO, 0., 0., MARGIN);
        let good = tree(Vec3::Z * 900., 20., 6., 1.);
        let glass = Vertex { part: 3., ..good };
        let broken = Vertex { p: [f32::NAN, 0., 0.], ..good };
        let mut out = vec![];
        for (mut stems, tiers) in [
            ([good, glass], [2, 2]),
            ([good, broken], [2, 2]),
            ([good, good], [2, 1]),
            ([good, good], [3, 3]),
        ] {
            let c = Clusters::build(&mut stems, tiers, false);
            out.clear();
            c.walk(&mut Planner::default(), [12, 2], &v, BRIDGE, |n, ix| out.push((n, ix)));
            assert_eq!(out, [(12, 0..2)]);
        }
        // Fewer bounds than instances.
        let c = clusters(&mut [good, good], [2, 2], false);
        out.clear();
        c.walk(&mut Planner::default(), [12, 3], &v, BRIDGE, |n, ix| out.push((n, ix)));
        assert_eq!(out, [(12, 0..3)]);
        assert!(Street::new(&[good, glass]).is_none() && Street::new(&[]).is_none());
        // Behind the camera, with bounds: nothing at all.
        out.clear();
        c.walk(&mut Planner::default(), [12, 2], &v, BRIDGE, |n, ix| out.push((n, ix)));
        assert!(out.is_empty());
    }

    #[test]
    fn shader_rules_match_the_bounds() {
        let grove = include_str!("../../shaders/grove.wgsl");
        for text in [
            "select(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*variant)",
            "let branch_range=min(282.,h*17.)*(.68+.32*v.c.z);",
            "(overhead && rise<d2*.008)",
            "(!overhead && rise>d2*.972)",
            "let wind=(sin(phase)+.37*wave)*(1.+g.climate.x*.66);",
            "let flex=wind*min(.28,h*.023)*tip*tip;",
        ] {
            assert_eq!(grove.matches(text).count(), 1, "{text}");
        }
        assert!(include_str!("../session.rs").contains("self.weather = level.min(2);"));
        assert!(1.37 * (1. + 2. * 0.66) * 0.28 < SWAY);
    }

    /// Counts on the real map, with every tree checked against the shader rules.
    #[test]
    #[ignore = "CPU census of the real trees. No GPU timing."]
    #[cfg(not(feature = "survey143"))]
    fn real_trees_census() {
        use crate::{period::TimeOfDay, world};
        let bake = TimeOfDay::Dusk.bake();
        // The same two steps as Renderer::build_with.
        let mut city = world::map_settlements(true, bake, Some(127));
        world::kovik::districts(&mut city, drop);
        let trees = city.street_trees;
        let street = Street::new(&trees).unwrap();
        println!("street trees {}, groups {}", trees.len(), street.groups.len());
        let mut s = Scratch::default();
        for (name, p) in [
            ("01", Vec3::new(304.84, 918.59, -5464.04)),
            ("02", Vec3::new(1683.43, 432.24, -2041.72)),
            ("09", Vec3::new(834.27, 520., -4573.18)),
            ("low", Vec3::new(1500., 60., -3000.)),
        ] {
            let mut tiles = vec![];
            let mut sorting = 0.;
            for id in 0..world::TILE_COUNT {
                let x = (id % world::SIDE) as f32 * 1024. - world::SPAN;
                let z = (id / world::SIDE) as f32 * 1024. - world::SPAN;
                if Vec2::new(x + 512. - p.x, z + 512. - p.z).length() >= 6400. {
                    continue;
                }
                let m = world::detailed_map(id, bake, Some(127));
                let stems = m.vertices[m.glass_start as usize..].to_vec();
                if m.glass_start == 0 || stems.is_empty() {
                    continue;
                }
                let ys = m.vertices.iter().map(|v| v.p[1]);
                let (low, high) = ys.fold((f32::MAX, f32::MIN), |(a, b), y| (a.min(y), b.max(y)));
                let tiers = [m.casters.start, m.casters.end];
                let sets = [false, true].map(|sort| {
                    let mut stems = stems.clone();
                    let t = std::time::Instant::now();
                    let c = clusters(&mut stems, tiers, sort);
                    sorting += t.elapsed().as_secs_f64() * 1e3 * f64::from(u8::from(sort));
                    (stems, c)
                });
                let centre = Vec3::new(x + 512., (low + high) * 0.5, z + 512.);
                tiles.push((centre, 790. + (high - low) * 0.5, m.casters.clone(), sets));
            }
            println!("{name}: {} tiles, sorting them took {sorting:.1} ms", tiles.len());
            for pitch in [-0.21f32, -1.4] {
                let mut town = [0u64; 5];
                let mut wood = [[0u64; 2]; 3];
                let mut micros = [0f64; 3];
                for k in 0..8 {
                    let (v, vp) =
                        view(p, Vec3::ZERO, k as f32 * std::f32::consts::FRAC_PI_4, pitch, MARGIN);
                    let t = std::time::Instant::now();
                    street.select(&v, &mut s);
                    let (mut draws, mut sent) = (0, 0);
                    Street::plan(&mut s, BRIDGE, |n, ix| {
                        draws += 1;
                        sent += u64::from(n * (ix.end - ix.start));
                    });
                    micros[0] += t.elapsed().as_secs_f64() * 1e6;
                    for (t, &n) in trees.iter().zip(&s.need) {
                        assert!(needed(t, &v, &vp, 1.) <= u32::from(n));
                    }
                    town[0] += 24 * trees.len() as u64;
                    town[1] += sent;
                    town[2] += draws;
                    town[3] += s.table.len() as u64;
                    town[4] += (s.table.len() * STRIDE) as u64;
                    let mut planner = Planner::default();
                    planner.back.reserve(1024);
                    planner.states.reserve(1024);
                    let mut seen = vec![];
                    for (centre, radius, tiers, sets) in &tiles {
                        let local = (*centre - p).extend(1.);
                        if v.planes.iter().any(|q| q.dot(local) < -radius) {
                            continue;
                        }
                        let n = sets[0].0.len() as u32;
                        let (cards, ix) =
                            world::grove::ranges(n, tiers.clone(), *centre - p, *radius);
                        if ix.is_empty() {
                            continue;
                        }
                        let whole = [cards.end, ix.end];
                        wood[0][0] += u64::from(whole[0]) * u64::from(whole[1]);
                        wood[0][1] += 1;
                        for (stems, c) in sets {
                            assert_eq!(lost(stems, c, whole, &v, &vp, 1., BRIDGE).0, 0);
                        }
                        seen.push((sets, whole));
                    }
                    for i in 0..2 {
                        let t = std::time::Instant::now();
                        for (sets, whole) in &seen {
                            sets[i].1.walk(&mut planner, *whole, &v, BRIDGE, |n, ix| {
                                wood[i + 1][0] += u64::from(n) * u64::from(ix.end - ix.start);
                                wood[i + 1][1] += 1;
                            });
                        }
                        micros[i + 1] += t.elapsed().as_secs_f64() * 1e6;
                    }
                }
                println!(
                    "{name} pitch {pitch}, means of 8 headings\n  street vertices {} -> {}, draws 1 -> {:.1}, trees {}, upload {} B, {:.1} us",
                    town[0] / 8, town[1] / 8, town[2] as f64 / 8., town[3] / 8, town[4] / 8, micros[0] / 8.
                );
                for (i, order) in ["original order", "sorted"].into_iter().enumerate() {
                    println!(
                        "  forest {order}: vertices {} -> {}, draws {:.1} -> {:.1}, {:.1} us",
                        wood[0][0] / 8,
                        wood[i + 1][0] / 8,
                        wood[0][1] as f64 / 8.,
                        wood[i + 1][1] as f64 / 8.,
                        micros[i + 1] / 8.
                    );
                }
            }
        }
    }
}
