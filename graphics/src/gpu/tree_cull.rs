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
//!   SKY259_B04_FOREST   0 | off, 1 | cull: r2, new: lab9,
//!                       tests also: fault, new-fault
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
const WEATHER: f32 = 2.;
/// Not calibrated on a GPU.
const BRIDGE: u32 = 1536;
const STRIDE: usize = std::mem::size_of::<Vertex>();

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Mode {
    Off,
    /// The plan of r2.
    Cull,
    /// Forest only: the cover of stage8, with the checks of `usual`.
    New,
    /// A view that is 60 m too narrow. An image comparison must notice it.
    #[cfg(test)]
    Fault,
    /// As `Fault`, for the new cover.
    #[cfg(test)]
    NewFault,
}
impl Mode {
    fn is_new(self) -> bool {
        match self {
            Self::New => true,
            #[cfg(test)]
            Self::NewFault => true,
            _ => false,
        }
    }
}

fn parse(value: &str) -> Option<Mode> {
    match value {
        "0" | "off" => Some(Mode::Off),
        "1" | "cull" => Some(Mode::Cull),
        #[cfg(test)]
        "fault" => Some(Mode::Fault),
        "new" => Some(Mode::New),
        #[cfg(test)]
        "new-fault" => Some(Mode::NewFault),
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
        let street = mode("SKY259_B04_STREET");
        let forest = mode("SKY259_B04_FOREST");
        assert!(!street.is_some_and(Mode::is_new), "SKY259_B04_STREET has no new cover");
        let sort = std::env::var("SKY259_B04_SORT").is_ok_and(|v| v == "1");
        assert!(!(sort && forest.is_some_and(Mode::is_new)), "SKY259_B04_SORT is for r2 only");
        let s = Setup {
            street,
            forest,
            sort: sort && forest == Some(Mode::Cull),
            bridge: std::env::var("SKY259_B04_BRIDGE").map_or(BRIDGE, |t| {
                t.parse().unwrap_or_else(|_| panic!("unknown SKY259_B04_BRIDGE={t:?}"))
            }),
        };
        if s.street.is_some() || s.forest.is_some() {
            eprintln!("SKY259_B04 {s:?}");
        }
        s
    })
}

/// Parts of the scene shader that the bounds rest on: from, up to, CRC-32 as in
/// `cksum -o 3`. Compared with the text that is really compiled.
const RULES: [(&str, &str, u32); 3] = [
    ("@vertex fn grove_vs(", "@fragment fn tree_fs(", 3335223263),
    ("fn grove_reach(", "\n// Filter the very same side", 263925096),
    ("fn rotate(", "\n", 1615996131),
];
fn known(scene: &str) -> bool {
    RULES.iter().all(|&(from, to, sum)| {
        let mut found = scene.match_indices(from);
        let (Some((at, _)), None) = (found.next(), found.next()) else {
            return false;
        };
        let text = &scene[at..];
        text.find(to).is_some_and(|end| crc(&text.as_bytes()[..end]) == sum)
    })
}
fn crc(text: &[u8]) -> u32 {
    !text.iter().fold(!0u32, |sum, &byte| {
        (0..8).fold(sum ^ u32::from(byte), |s, _| {
            if s & 1 == 1 {
                (s >> 1) ^ 0xedb88320
            } else {
                s >> 1
            }
        })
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

    /// Bounds that a draw of `cards` x `trees` has to test. 0: they do not cover
    /// it, and it has to stay whole.
    fn used(&self, [cards, trees]: [u32; 2]) -> usize {
        if matches!(cards, 12 | 24) && self.0.last().is_some_and(|c| c.end >= trees) {
            self.0.partition_point(|c| c.end < trees) + 1
        } else {
            0
        }
    }

    /// The new cover: one pass, no memory. A box joins the open draw unless that
    /// draw would then ask for more than `waste` vertices that no box needs.
    ///
    /// Let O be the vertices offered, A those needed by the boxes and k > 0 the
    /// number of draws. Then no more than min(O, A + k * waste) are sent, and
    /// (k - 1) * waste <= 2 * (O - A). Extra draws only come with savings.
    fn stretch(
        &self,
        [cards, trees]: [u32; 2],
        view: &View,
        waste: u32,
        mut emit: impl FnMut(u32, Range<u32>),
    ) {
        let used = self.used([cards, trees]);
        if used == 0 {
            return emit(cards, 0..trees);
        }
        // The open draw: its trees, vertices per tree, and vertices needed.
        let (mut run, mut most, mut asked) = (0..0u32, 0u32, 0u32);
        let mut from = 0u32;
        for c in &self.0[..used] {
            let part = from..c.end.min(trees);
            from = part.end;
            let need = c.cards(view).min(cards);
            if need == 0 {
                continue;
            }
            let own = need * (part.end - part.start);
            let joint = most.max(need) * (part.end - run.start);
            if most > 0 && joint - (asked + own) <= waste {
                (run.end, most, asked) = (part.end, most.max(need), asked + own);
                continue;
            }
            if most > 0 {
                emit(most, run);
            }
            (run, most, asked) = (part, need, own);
        }
        if most > 0 {
            emit(most, run);
        }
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
impl View {
    fn usual(&self, weather: f32) -> bool {
        self.eye.is_finite()
            && self.origin.is_finite()
            && self.planes.iter().all(|p| p.is_finite())
            && (0.0..=WEATHER).contains(&weather)
    }
}

/// One group of the main image. Index 0 is the original submission, 1 is ours.
/// Vertices are shader invocations asked for.
#[derive(Clone, Copy, Default, Debug, PartialEq, Eq)]
pub(super) struct Count {
    pub(super) draws: [u64; 2],
    pub(super) vertices: [u64; 2],
    pub(super) upload: u64,
    /// Bounds tested, and offered tiles that fell back to the original draw.
    pub(super) boxes: u64,
    pub(super) whole: u64,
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
        self.boxes += o.boxes;
        self.whole += o.whole;
    }
}

/// State of one renderer. Counts are streets, then forest.
pub(super) struct Control {
    modes: Cell<[Mode; 2]>,
    bridge: u32,
    /// Whether the bounds fit the shader of this renderer.
    shader: bool,
    street: Option<(Street, w::Buffer)>,
    scratch: RefCell<Scratch>,
    last: Cell<[Count; 2]>,
    sum: Cell<[Count; 2]>,
    frames: Cell<u64>,
}

impl Control {
    /// `scene` is the text that the tree pipeline is compiled from.
    pub(super) fn new(d: &w::Device, trees: &[Vertex], scene: &str) -> Self {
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
        let shader = setup.forest.is_some() && known(scene);
        if setup.forest.is_some_and(Mode::is_new) && !shader {
            eprintln!("SKY259_B04_FOREST: another tree shader, new keeps the original draws");
        }
        Self {
            modes: Cell::new([setup.street, setup.forest].map(|m| m.unwrap_or(Mode::Off))),
            bridge: setup.bridge,
            shader,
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
    /// `weather` is the wind level of the frame uniforms.
    pub(super) fn begin(
        &self,
        planes: &[Vec4; 4],
        origin: Vec3,
        eye: Vec3,
        weather: f32,
    ) -> Pass<'_> {
        let view = View { planes: *planes, origin, eye, margin: MARGIN };
        let usual = self.shader && view.usual(weather);
        Pass { control: self, view, usual, counts: Default::default() }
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
                "SKY259_B04 {name} last mode {:?}: {n} frames, mean draws {:.1} -> {:.1}, vertices {:.0} -> {:.0}, upload {:.0} B, boxes {:.1}, whole tiles {}",
                self.modes.get()[k],
                mean(c.draws[0]),
                mean(c.draws[1]),
                mean(c.vertices[0]),
                mean(c.vertices[1]),
                mean(c.upload),
                mean(c.boxes),
                c.whole
            );
        }
    }
}

/// The trees of one main image. Holds nothing that a later frame could reuse.
pub(super) struct Pass<'a> {
    control: &'a Control,
    view: View,
    /// Shader, wind and camera are those that the bounds were derived for.
    usual: bool,
    counts: [Count; 2],
}

fn margin(mode: Mode) -> f32 {
    match mode {
        #[cfg(test)]
        Mode::Fault | Mode::NewFault => -60.,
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
        let whole = [vertices.end, instances.end];
        let count = &mut self.counts[1];
        count.offer(whole[0], whole[1]);
        let select = mode != Mode::Off && (self.usual || !mode.is_new());
        let boxes = if select { clusters.used(whole) } else { 0 };
        count.boxes += boxes as u64;
        count.whole += u64::from(mode != Mode::Off && boxes == 0);
        let mut emit = |cards: u32, trees: Range<u32>| {
            count.send(cards, &trees);
            draw(0..cards, trees);
        };
        if !select {
            return emit(whole[0], instances);
        }
        self.view.margin = margin(mode);
        let bridge = self.control.bridge;
        if mode.is_new() {
            return clusters.stretch(whole, &self.view, bridge, emit);
        }
        let mut scratch = self.control.scratch.borrow_mut();
        clusters.walk(&mut scratch.planner, whole, &self.view, bridge, emit);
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

    /// lab9: one switch for the original, the r2 plan and the new cover.
    mod lab9 {
        use super::*;
        use crate::world::grove::ranges;

        type Draws = Vec<(u32, Range<u32>)>;
        fn old(c: &Clusters, whole: [u32; 2], view: &View, bridge: u32) -> Draws {
            let mut out = vec![];
            c.walk(&mut Planner::default(), whole, view, bridge, |n, ix| out.push((n, ix)));
            out
        }
        fn new(c: &Clusters, whole: [u32; 2], view: &View, bridge: u32) -> Draws {
            let mut out = vec![];
            c.stretch(whole, view, bridge, |n, ix| out.push((n, ix)));
            out
        }
        fn sent(draws: &Draws) -> u64 {
            draws.iter().map(|(n, ix)| u64::from(*n) * u64::from(ix.end - ix.start)).sum()
        }

        /// Trees that lose a visible card. Checks the order and the limits.
        fn bad(
            stems: &[Vertex],
            draws: &Draws,
            [cards, trees]: [u32; 2],
            (view, vp): (&View, &Mat4),
            wind: f32,
        ) -> usize {
            let mut given = vec![0; trees as usize];
            let mut at = 0;
            for (n, ix) in draws {
                assert!(ix.start >= at && ix.start < ix.end && ix.end <= trees);
                assert!([6, 12, 24].contains(n) && *n <= cards);
                at = ix.end;
                given[ix.start as usize..ix.end as usize].fill(*n);
            }
            stems
                .iter()
                .zip(&given)
                .filter(|(v, &n)| needed(v, view, vp, wind).min(cards) > n)
                .count()
        }

        /// The limits stated at `stretch`, and that r2 never plans a dearer cover.
        fn within_budget(c: &Clusters, whole: [u32; 2], view: &View, waste: u32) {
            let [cards, trees] = whole;
            let offered = u64::from(cards) * u64::from(trees);
            let (mut from, mut asked) = (0, 0);
            for b in &c.0[..c.used(whole)] {
                let end = b.end.min(trees);
                asked += u64::from(b.cards(view).min(cards)) * u64::from(end - from);
                from = end;
            }
            let draws = new(c, whole, view, waste);
            let (n, k, waste) = (sent(&draws), draws.len() as u64, u64::from(waste));
            assert!(asked <= n && n <= offered.min(asked + k * waste));
            assert!(k == 0 || (k - 1) * waste <= 2 * (offered - asked));
            let r2 = old(c, whole, view, waste as u32);
            assert!(sent(&r2) + r2.len() as u64 * waste <= n + k * waste);
        }

        fn tier(v: &Vertex) -> u8 {
            match v.n[0] {
                h if h >= 12. => 0,
                h if h < 4. => 2,
                _ => 1,
            }
        }
        /// Puts the tiers in order again and returns their ends.
        fn retier(stems: &mut [Vertex]) -> [u32; 2] {
            stems.sort_by_key(tier);
            [1, 2].map(|k| stems.iter().filter(|v| tier(v) < k).count() as u32)
        }

        #[test]
        fn three_arms_at_every_distance() {
            let mut dice = Dice(909);
            let (mut offered, mut asked, mut narrow) = (0, [0; 2], 0);
            for k in 0..200 {
                let at = Vec3::new(dice.span(-20000., 20000.), 40., dice.span(-20000., 20000.));
                let (mut stems, tiers) = stand(&mut dice, at, 1500);
                let c = clusters(&mut stems, tiers, false);
                let far = [700., 1500., 3000., 6500.][k % 4];
                let origin = at
                    + Vec3::new(dice.span(-far, far), dice.span(-20., 900.), dice.span(-far, far));
                let eye = Vec3::new(dice.span(-20., 20.), dice.span(-5., 9.), dice.span(-20., 20.));
                let (yaw, pitch) = (dice.span(-3.1, 3.1), dice.span(-1.5, 0.4));
                let (mut v, vp) = view(origin, eye, yaw, pitch, MARGIN);
                let wind = if k % 2 == 0 { 1. } else { -1. };
                for whole in [[24, 1500], [12, tiers[1]], [12, tiers[0]], [24, 777]] {
                    for bridge in [BRIDGE, 0, 90, u32::MAX] {
                        let arms = [old, new].map(|arm| arm(&c, whole, &v, bridge));
                        for (n, draws) in asked.iter_mut().zip(&arms) {
                            assert_eq!(bad(&stems, draws, whole, (&v, &vp), wind), 0, "{k} {whole:?}");
                            *n += sent(draws);
                        }
                        offered += u64::from(whole[0]) * u64::from(whole[1]);
                        within_budget(&c, whole, &v, bridge);
                    }
                }
                v.margin = margin(Mode::NewFault);
                let draws = new(&c, [24, 1500], &v, 0);
                narrow += bad(&stems, &draws, [24, 1500], (&v, &vp), wind);
            }
            assert!(narrow > 0, "the narrow view must lose trees");
            assert!(asked.iter().all(|&n| n > 0 && n < offered), "{asked:?} {offered}");
        }

        /// Nothing to leave out: one draw, the original one.
        #[test]
        fn a_tile_in_full_view_costs_one_draw() {
            let mut stems: Vec<_> = (0..1000)
                .map(|k| tree(Vec3::new((k % 25) as f32, 0., -60. - (k / 25) as f32), 20., 4., 1.))
                .collect();
            let c = clusters(&mut stems, [1000, 1000], false);
            let (v, _) = view(Vec3::new(12., 10., 0.), Vec3::ZERO, 0., 0., MARGIN);
            assert_eq!(new(&c, [24, 1000], &v, 0), [(24, 0..1000)]);
            assert_eq!(new(&c, [12, 1000], &v, 0), [(12, 0..1000)]);
            assert_eq!(c.used([24, 1000]), 8);
            assert_eq!(new(&Clusters::default(), [24, 1000], &v, 0), [(24, 0..1000)]);
        }

        /// Trees grow, are cut and grow again. Bounds made before that lose some,
        /// bounds made with the new shapes do not, and without any the draw is whole.
        #[test]
        fn trees_that_change_shape_need_new_bounds() {
            let mut dice = Dice(31);
            let (mut stale, mut fresh) = (0, 0);
            for _ in 0..25 {
                let at = Vec3::new(dice.span(-9000., 9000.), 40., dice.span(-9000., 9000.));
                let (mut stems, tiers) = stand(&mut dice, at, 900);
                let mut c = clusters(&mut stems, tiers, false);
                for scale in [1.5, 1.7, 0.3, 2.4, 1.3] {
                    for v in &mut stems {
                        let h = (v.n[0] * scale).clamp(0.75, 40.);
                        v.n[1] *= h / v.n[0];
                        v.n[0] = h;
                    }
                    let mut views = vec![];
                    for far in [500., 1200., 2600.] {
                        let place = Vec3::new(dice.span(-far, far), dice.span(0., 500.), dice.span(-far, far));
                        let origin = at + Vec3::new(512., 0., 512.) + place;
                        views.push(view(origin, Vec3::ZERO, dice.span(-3.1, 3.1), dice.span(-0.9, 0.2), MARGIN));
                    }
                    let whole = [24, 900];
                    for (v, vp) in &views {
                        stale += bad(&stems, &new(&c, whole, v, BRIDGE), whole, (v, vp), 1.);
                        assert_eq!(new(&Clusters::default(), whole, v, BRIDGE), [(24, 0..900)]);
                    }
                    let tiers = retier(&mut stems);
                    c = clusters(&mut stems, tiers, false);
                    for (v, vp) in &views {
                        for arm in [old, new] {
                            fresh += bad(&stems, &arm(&c, whole, v, BRIDGE), whole, (v, vp), 1.);
                        }
                    }
                }
            }
            assert!(stale > 0 && fresh == 0, "{stale} {fresh}");
        }

        /// Distances at which `ranges` offers more: tall trees, understorey, low
        /// plants, and boughs.
        const LAYERS: [f32; 4] = [5400., 2300., 940., 330.];
        fn layer(near: f32) -> usize {
            LAYERS.iter().filter(|&&d| near < d).count()
        }

        /// A flight over one tile, in from beyond the last tree and out again, up
        /// and down between tree tops and 1200 m, looking at the tile.
        #[test]
        fn layers_crossed_in_flight_keep_their_trees() {
            let mut dice = Dice(8);
            let at = Vec3::new(3072., 0., -5120.);
            let (mut stems, tiers) = stand(&mut dice, at, 1200);
            let c = clusters(&mut stems, tiers, false);
            let (centre, radius) = (at + Vec3::new(512., 120., 512.), 760.);
            let (mut seen, mut last) = ([[0; 2]; 4], 0);
            let mut cards = [0; 3];
            for k in 0..700 {
                let height = 45. + 1200. * ((k as f32 - 360.) * 0.021).sin().powi(2);
                let origin = Vec3::new(centre.x - 7200. + 20. * k as f32, height, centre.z + 90.);
                let delta = centre - origin;
                let now = layer(delta.length() - radius);
                for i in now.min(last)..now.max(last) {
                    seen[i][usize::from(now < last)] += 1;
                }
                last = now;
                let (v, ix) = ranges(1200, tiers[0]..tiers[1], delta, radius);
                assert_eq!(ix.end, [0, tiers[0], tiers[1], 1200, 1200][now]);
                assert_eq!(v.end, if now == 4 { 24 } else { 12 });
                if ix.is_empty() {
                    continue;
                }
                let whole = [v.end, ix.end];
                let yaw = (-delta.x).atan2(-delta.z);
                let pitch = delta.y.atan2(delta.x.hypot(delta.z));
                let (view, vp) = view(origin, Vec3::ZERO, yaw, pitch, MARGIN);
                let wind = (k as f32 * 0.4).sin();
                for arm in [old, new] {
                    let draws = arm(&c, whole, &view, BRIDGE);
                    assert_eq!(bad(&stems, &draws, whole, (&view, &vp), wind), 0, "step {k}");
                    for (n, _) in draws {
                        cards[n as usize / 12] += 1;
                    }
                }
                within_budget(&c, whole, &view, BRIDGE);
            }
            assert!(seen.iter().flatten().all(|&n| n > 0), "{seen:?}");
            assert!(cards.iter().all(|&n| n > 0), "{cards:?}");
        }

        #[test]
        fn stronger_wind_and_broken_cameras_are_not_usual() {
            let make = || view(Vec3::ZERO, Vec3::ZERO, 0., 0., MARGIN).0;
            for (weather, usual) in
                [(0., true), (1., true), (2., true), (2.1, false), (-1., false), (f32::NAN, false)]
            {
                assert_eq!(make().usual(weather), usual, "{weather}");
            }
            for value in [f32::NAN, f32::INFINITY] {
                assert!(!View { eye: Vec3::splat(value), ..make() }.usual(0.));
                assert!(!View { origin: Vec3::splat(value), ..make() }.usual(0.));
                let mut v = make();
                v.planes[2].w = value;
                assert!(!v.usual(0.));
            }
        }

        #[test]
        fn another_tree_shader_is_noticed() {
            use crate::gpu::{scene_source, SCENE};
            assert_eq!(crc(b"123456789"), 0xcbf43926);
            assert!(known(SCENE) && known(&scene_source()));
            for (old, new) in [
                ("rise<d2*.008)", "rise<d2*.006)"),
                ("5400.,h>=12.", "5900.,h>=12."),
                ("(1.+g.climate.x*.66)", "(1.+g.climate.x*.99)"),
                ("fn rotate(v:vec2f,a:f32)->vec2f{return ", "fn rotate(v:vec2f,a:f32)->vec2f{return 2.*"),
                ("@fragment fn tree_fs(", "@fragment fn leaf_fs("),
            ] {
                assert_eq!(SCENE.matches(old).count(), 1, "{old}");
                assert!(!known(&SCENE.replace(old, new)), "{old}");
            }
            assert!(!known(&format!("{SCENE}{SCENE}")) && !known(""));
            // The colour of a leaf is no reason.
            assert!(known(&SCENE.replace("if leaf.a<.415", "if leaf.a<.5")));
        }

        #[test]
        fn one_switch_has_all_arms() {
            let arms = ["0", "off", "1", "cull", "new", "fault", "new-fault"].map(parse);
            use Mode::*;
            assert_eq!(arms, [Off, Off, Cull, Cull, New, Fault, NewFault].map(Some));
            assert!(["", "2", "New", "old"].iter().all(|t| parse(t).is_none()));
        }

        /// Whole frames of the real renderer with its own shader, and all arms in
        /// one process on the same tiles. Needs SKY259_B04_FOREST=new.
        #[cfg(all(target_os = "macos", feature = "dev", not(feature = "survey143")))]
        mod frames {
            use super::*;
            use crate::{
                devroute::tour258,
                gpu::{
                    attachment, view as whole_view, FlightRenderer, Geometry, Gpu, Renderer,
                    Settings, TimeOfDay,
                },
                session::{Sample, Session},
                world,
            };
            use std::collections::HashMap;

            const DIM: [u32; 2] = [768, 540];
            const ARMS: [Mode; 3] = [Mode::Off, Mode::Cull, Mode::New];
            /// Survey cameras of `Sample::camera_at`, by the mountains.
            const NEAR: [u8; 3] = [53, 58, 56];
            const FAR: u8 = 57;

            struct Shot {
                read: w::Buffer,
                count: Count,
            }
            struct Stage {
                gpu: Gpu,
                renderer: Renderer,
                session: Session,
                period: TimeOfDay,
            }
            impl Stage {
                fn new(period: TimeOfDay) -> Self {
                    assert_eq!(setup().forest, Some(Mode::New), "run with SKY259_B04_FOREST=new");
                    let gpu = pollster::block_on(Gpu::open(None, DIM));
                    let renderer = FlightRenderer::new(&gpu, DIM, 1, period, false).renderer;
                    assert!(renderer.tree_cull.shader, "not the shader of the bounds");
                    let mut session = Session::new(10, true);
                    session.rays = true;
                    assert!(session.live && !session.is_arc49());
                    Self { gpu, renderer, session, period }
                }
                fn focus(&self, camera: u8) -> Vec3 {
                    let s = self.session.sample();
                    s.streaming_focus(camera, s.camera(camera, 0., 1.).0).0
                }
                /// One step of the stream. With `settle`, all that is wanted here.
                fn load(&self, focus: Vec3, settle: bool) {
                    let start = std::time::Instant::now();
                    loop {
                        self.renderer.terrain.borrow_mut().advance(
                            &self.gpu.device,
                            &self.renderer.land.tiles,
                            focus,
                            Vec3::ZERO,
                            settle,
                        );
                        if !settle || !self.renderer.map_pending() {
                            return;
                        }
                        assert!(start.elapsed().as_secs() < 30, "the tiles do not settle");
                        std::thread::sleep(std::time::Duration::from_millis(2));
                    }
                }
                /// One frame with a submission of its own. It neither waits nor
                /// loads tiles, like the second eye of a stereo pair.
                fn draw(&self, mode: Mode, camera: u8, sample: Sample) -> Shot {
                    let d = &self.gpu.device;
                    let copy = w::TextureUsages::COPY_SRC;
                    let texture = attachment(d, DIM, self.gpu.format, 1, copy);
                    let read = d.create_buffer(&w::BufferDescriptor {
                        label: Some("lab9 read"),
                        size: u64::from(DIM[0] * DIM[1] * 4),
                        usage: w::BufferUsages::MAP_READ | w::BufferUsages::COPY_DST,
                        mapped_at_creation: false,
                    });
                    let settings =
                        Settings { camera, time_of_day: self.period, ..Default::default() };
                    let mut encoder = d.create_command_encoder(&Default::default());
                    self.renderer.tree_cull.set([Mode::Off, mode]);
                    self.renderer.draw_scene(
                        &self.gpu,
                        &mut encoder,
                        (&whole_view(&texture), None, false),
                        Some(&self.session),
                        sample,
                        settings,
                        None,
                    );
                    let count = self.renderer.tree_cull.last()[1];
                    encoder.copy_texture_to_buffer(
                        texture.as_image_copy(),
                        w::TexelCopyBufferInfo {
                            buffer: &read,
                            layout: w::TexelCopyBufferLayout {
                                offset: 0,
                                bytes_per_row: Some(DIM[0] * 4),
                                rows_per_image: None,
                            },
                        },
                        texture.size(),
                    );
                    self.gpu.queue.submit([encoder.finish()]);
                    Shot { read, count }
                }
                fn shot(&self, mode: Mode, camera: u8) -> Shot {
                    self.draw(mode, camera, self.session.sample())
                }
                fn arms(&self, camera: u8) -> [Shot; 3] {
                    ARMS.map(|mode| self.shot(mode, camera))
                }
                fn wait(&self) {
                    let _ = self.gpu.device.poll(w::Maintain::Wait);
                }
                fn pixels(&self, shot: &Shot) -> Vec<u32> {
                    let slice = shot.read.slice(..);
                    let (tx, rx) = std::sync::mpsc::channel();
                    slice.map_async(w::MapMode::Read, move |r| tx.send(r).unwrap());
                    self.wait();
                    rx.recv().unwrap().unwrap();
                    let word = |b: &[u8]| u32::from_ne_bytes([b[0], b[1], b[2], b[3]]);
                    let out = slice.get_mapped_range().chunks_exact(4).map(word).collect();
                    shot.read.unmap();
                    out
                }
                fn differ(&self, a: &Shot, b: &Shot) -> usize {
                    self.pixels(a).iter().zip(&self.pixels(b)).filter(|(a, b)| a != b).count()
                }
                fn same(&self, a: &Shot, b: &Shot, what: &str) {
                    let n = self.differ(a, b);
                    assert!(n == 0, "LAB9 mismatch: {what}: {n} pixels");
                }
                /// Both covers against the original, in pixels and in work.
                fn check(&self, arms: &[Shot; 3], what: &str) {
                    let [off, old, new] = arms;
                    assert_eq!((off.count.vertices[0], off.count.boxes), (off.count.vertices[1], 0));
                    for (name, arm) in [("r2", old), ("new", new)] {
                        self.same(arm, off, &format!("{what}, {name}"));
                        assert_eq!(arm.count.vertices[0], off.count.vertices[0], "{what}, {name}");
                        assert!(arm.count.vertices[1] <= arm.count.vertices[0], "{what}, {name}");
                    }
                    assert_eq!(old.count.boxes, new.count.boxes, "{what}");
                }
                fn tiles(&self) -> Vec<usize> {
                    let terrain = self.renderer.terrain.borrow();
                    let mut ids: Vec<_> = terrain.active.keys().copied().collect();
                    ids.sort_unstable();
                    ids
                }
            }

            /// All weather levels, clear air and the shortest visibility. The second
            /// original shows that nothing else changes between the frames.
            #[test]
            #[ignore = "real renderer, needs SKY259_B04_FOREST=new"]
            fn stations_in_every_weather() {
                let mut stage = Stage::new(TimeOfDay::Dusk);
                let mut noticed = [0; 2];
                let mut work = [0; 3];
                for camera in [53, 58, 56, 59, 52, 22, 84, 70, 9, 57] {
                    stage.load(stage.focus(camera), true);
                    for (weather, fog) in [(0, 0), (1, 0), (2, 0), (0, 3), (2, 3)] {
                        stage.session.set_weather(weather);
                        stage.session.visibility = fog;
                        // The index of the crown shadows may need a few frames.
                        for _ in 0..4 {
                            stage.shot(Mode::Off, camera);
                        }
                        let name = format!("camera {camera}, weather {weather}, fog {fog}");
                        let arms = stage.arms(camera);
                        let faults = [Mode::Fault, Mode::NewFault].map(|m| stage.shot(m, camera));
                        let again = stage.shot(Mode::Off, camera);
                        let still = stage.differ(&again, &arms[0]);
                        assert!(still == 0, "unstable original, no verdict: {name}: {still} pixels");
                        stage.check(&arms, &name);
                        assert_eq!(arms[2].count.whole, 0, "{name}");
                        let lost = faults.map(|f| stage.differ(&f, &again));
                        println!("{name}: r2 {:?}, new {:?}, faults {lost:?}", arms[1].count, arms[2].count);
                        for k in 0..2 {
                            noticed[k] += usize::from(lost[k] > 0);
                        }
                        for k in 0..3 {
                            work[k] += arms[k].count.vertices[1];
                        }
                    }
                }
                println!("vertices off, r2, new: {work:?}, faults noticed {noticed:?} of 50");
                assert!(work[1] < work[0] && work[2] < work[0], "nothing was left out");
                assert!(noticed.iter().all(|&n| n >= 5), "too few images can show a loss");
            }

            /// Three cameras and three arms in turn on one renderer. The reference
            /// waits for every frame, the others are all submitted without waiting.
            #[test]
            #[ignore = "real renderer, needs SKY259_B04_FOREST=new"]
            fn views_and_arms_in_flight_together() {
                let stage = Stage::new(TimeOfDay::Sunset);
                stage.load(stage.focus(NEAR[0]), true);
                let truth = NEAR.map(|camera| {
                    stage.shot(Mode::Off, camera);
                    stage.wait();
                    let shot = stage.shot(Mode::Off, camera);
                    stage.wait();
                    shot
                });
                // Every camera meets every arm once.
                let mixed: Vec<_> =
                    (0..9).map(|k| stage.shot(ARMS[(k + k / 3) % 3], NEAR[k % 3])).collect();
                let idle = stage.gpu.device.poll(w::Maintain::Poll).is_queue_empty();
                println!("nine frames submitted, queue already empty: {idle}");
                let faults = NEAR.map(|camera| stage.shot(Mode::NewFault, camera));
                for (k, shot) in mixed.iter().enumerate() {
                    let what = format!("frame {k}, {:?}, camera {}", ARMS[(k + k / 3) % 3], NEAR[k % 3]);
                    stage.same(shot, &truth[k % 3], &what);
                }
                assert!((0..3).any(|k| stage.differ(&faults[k], &truth[k]) > 0), "fault not noticed");
                for (a, b) in [(0, 1), (1, 2), (0, 2)] {
                    assert!(stage.differ(&truth[a], &truth[b]) > 1000);
                }
            }

            /// A jump across the map and back, drawn while tiles come and go.
            #[test]
            #[ignore = "real renderer, needs SKY259_B04_FOREST=new"]
            fn relocation_and_return_with_tiles_in_motion() {
                let stage = Stage::new(TimeOfDay::Sunset);
                let home = NEAR[0];
                // Both visits come from the other side of the map, because the
                // stream keeps some tiles of the place it leaves.
                stage.load(stage.focus(FAR), true);
                stage.load(stage.focus(home), true);
                let first = stage.arms(home);
                let resident = stage.tiles();
                for camera in [FAR, home] {
                    let focus = stage.focus(camera);
                    let (mut last, mut changes, mut frames) = (stage.tiles(), 0, vec![]);
                    for step in 0..120 {
                        stage.load(focus, false);
                        let now = stage.tiles();
                        changes += usize::from(now != last);
                        last = now;
                        if step % 6 == 0 {
                            frames.push((step, stage.arms(camera)));
                        }
                        std::thread::sleep(std::time::Duration::from_millis(4));
                    }
                    for (step, arms) in &frames {
                        stage.check(arms, &format!("on the way to {camera}, step {step}"));
                    }
                    println!("camera {camera}: the tiles changed {changes} times");
                    assert!(changes > 1, "no tile was in motion");
                    stage.load(focus, true);
                    stage.check(&stage.arms(camera), &format!("arrived at {camera}"));
                    if camera == FAR {
                        assert!(stage.tiles().iter().all(|id| !resident.contains(id)));
                    }
                }
                let back = stage.arms(home);
                assert_eq!(stage.tiles(), resident, "other tiles than before, no verdict");
                for (a, b) in back.iter().zip(&first) {
                    stage.same(a, b, "back home");
                    assert_eq!(a.count, b.count);
                }
            }

            /// The forest around the camera is regrown in another shape and place
            /// while frames are in flight. In turn: new trees, forgotten bounds,
            /// bounds marked dirty, rebuilt, one broken record, the old trees again.
            #[test]
            #[ignore = "real renderer, needs SKY259_B04_FOREST=new"]
            fn regrown_trees_and_recovery_from_dirty_bounds() {
                let stage = Stage::new(TimeOfDay::Sunset);
                let (d, camera) = (&stage.gpu.device, NEAR[0]);
                let focus = stage.focus(camera);
                stage.load(focus, true);
                let swap = |id: usize, page: Geometry| -> Geometry {
                    stage.renderer.terrain.borrow_mut().active.insert(id, page).unwrap()
                };
                let bounds = |id: usize, c: Clusters| -> Clusters {
                    let mut terrain = stage.renderer.terrain.borrow_mut();
                    std::mem::replace(&mut terrain.active.get_mut(&id).unwrap().tree_chunks, c)
                };
                let corner = |id: usize| {
                    let at = |k: usize| k as f32 * 1024. - world::SPAN;
                    Vec3::new(at(id % world::SIDE), focus.y, at(id / world::SIDE))
                };
                let far = |id: usize| (corner(id) + Vec3::new(512., 0., 512.) - focus).length();
                let mut ids = stage.tiles();
                ids.retain(|id| {
                    !stage.renderer.terrain.borrow().active[id].tree_chunks.0.is_empty()
                });
                ids.sort_by(|&a, &b| far(a).total_cmp(&far(b)));
                ids.truncate(16);
                assert!(ids.len() >= 8, "too few tiles with trees here");
                let regrown = |id: usize| {
                    let mut m = world::detailed_map(id, stage.period.bake(), Some(127));
                    let (first, at) = (m.glass_start as usize, corner(id));
                    let stems = &mut m.vertices[first..];
                    for v in stems.iter_mut() {
                        v.p[0] = 2. * at.x + 1024. - v.p[0];
                        v.p[2] = 2. * at.z + 1024. - v.p[2];
                        v.n[0] *= 1.35;
                        v.n[1] *= 1.2;
                    }
                    let [tall, mid] = retier(stems);
                    m.casters = tall..mid;
                    m
                };

                let before = stage.arms(camera);
                let mut old = vec![];
                for &id in &ids {
                    old.push((id, swap(id, Geometry::upload(d, regrown(id)))));
                }
                let changed = stage.arms(camera);
                // Fault: new trees, bounds of the old ones.
                let mut fresh = vec![];
                for (id, page) in &mut old {
                    fresh.push((*id, bounds(*id, std::mem::take(&mut page.tree_chunks))));
                }
                let forgotten = stage.shot(Mode::New, camera);
                for (id, page) in &mut old {
                    page.tree_chunks = bounds(*id, Clusters::default());
                }
                let dirty = stage.arms(camera);
                for (id, c) in fresh {
                    bounds(id, c);
                }
                let rebuilt = stage.arms(camera);
                for &id in &ids {
                    let mut m = regrown(id);
                    let last = m.vertices.last_mut().unwrap();
                    assert!(last.part == 2.);
                    last.n[0] = -1.;
                    let page = Geometry::upload(d, m);
                    assert!(page.tree_chunks.0.is_empty());
                    swap(id, page);
                }
                let broken = stage.arms(camera);
                for (id, page) in old {
                    swap(id, page);
                }
                let after = stage.arms(camera);

                for (name, arms) in [
                    ("before", &before),
                    ("regrown", &changed),
                    ("dirty", &dirty),
                    ("rebuilt", &rebuilt),
                    ("broken record", &broken),
                    ("restored", &after),
                ] {
                    println!("{name}: r2 {:?}, new {:?}", arms[1].count, arms[2].count);
                    stage.check(arms, name);
                }
                stage.same(&after[0], &before[0], "old trees again");
                stage.same(&dirty[0], &changed[0], "bounds do not touch the original");
                assert!(stage.differ(&changed[0], &before[0]) > 1000, "the change is not visible");
                let n = stage.differ(&forgotten, &changed[0]);
                println!("forgotten bounds: {n} pixels");
                assert!(n > 0, "forgotten bounds were not noticed");
                assert!(dirty[2].count.whole > 0 && broken[2].count.whole > 0);
                assert!(dirty[2].count.vertices[1] > rebuilt[2].count.vertices[1]);
                assert_eq!(rebuilt[2].count, changed[2].count);
                assert_eq!(after[2].count, before[2].count);
            }

            /// The recorded flight with its own chase camera and clock, while the
            /// weather and the visibility change. Every layer is entered and left.
            #[test]
            #[ignore = "real renderer, needs SKY259_B04_FOREST=new"]
            fn flight_across_layers_in_changing_weather() {
                let mut stage = Stage::new(TimeOfDay::Sunset);
                let aspect = DIM[0] as f32 / DIM[1] as f32;
                let mut layers: HashMap<usize, usize> = HashMap::new();
                let mut seen = [[0; 2]; 4];
                let (mut low, mut high) = (f32::MAX, f32::MIN);
                let mut waiting = vec![];
                let (mut work, mut noticed) = ([0; 3], 0);
                for step in 0..=230 {
                    let t = step as f32 * 0.5 - tour258::LEAD;
                    tour258::fly(&mut stage.session, t);
                    stage.session.set_weather((step / 12 % 3) as u8);
                    stage.session.visibility = if step / 40 % 2 == 1 { 2 } else { 0 };
                    let sample = stage.session.sample();
                    let eye = tour258::camera(&sample, aspect).0;
                    stage.load(sample.streaming_focus(0, eye).0, true);
                    let eye = sample.p + eye;
                    (low, high) = (low.min(eye.y), high.max(eye.y));
                    let resident = stage.tiles();
                    layers.retain(|id, _| resident.binary_search(id).is_ok());
                    for tile in &stage.renderer.land.tiles {
                        if resident.binary_search(&tile.id).is_err() {
                            continue;
                        }
                        let now = layer((tile.center - eye).length() - tile.radius);
                        let last = layers.insert(tile.id, now).unwrap_or(now);
                        for i in now.min(last)..now.max(last) {
                            seen[i][usize::from(now < last)] += 1;
                        }
                    }
                    let arms = ARMS.map(|mode| stage.draw(mode, 0, sample));
                    let fault = (step % 8 == 0).then(|| stage.draw(Mode::NewFault, 0, sample));
                    waiting.push((t, arms, fault));
                    // Up to twelve steps stay in flight before they are read.
                    if waiting.len() == 12 || step == 230 {
                        for (t, arms, fault) in waiting.drain(..) {
                            stage.check(&arms, &format!("tour at {t} s"));
                            assert_eq!(arms[2].count.whole, 0, "tour at {t} s");
                            for k in 0..3 {
                                work[k] += arms[k].count.vertices[1];
                            }
                            if let Some(fault) = fault {
                                noticed += usize::from(stage.differ(&fault, &arms[0]) > 0);
                            }
                        }
                    }
                }
                println!("eye {low} to {high} m, layers entered and left {seen:?}");
                println!("vertices off, r2, new: {work:?}, fault noticed {noticed} times of 29");
                assert!(seen.iter().flatten().all(|&n| n > 0), "a layer was not crossed");
                assert!(work[1] < work[0] && work[2] < work[0] && noticed > 0);
            }
        }
    }
}
