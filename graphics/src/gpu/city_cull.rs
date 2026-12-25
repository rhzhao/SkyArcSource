//! Adaptive frustum culling of the city, for the main image only (B01 r2).
//!
//! `gpu::runs` and `mixsets::runs` keep deciding which tiles are drawn, how
//! they join and which pipeline a run uses. This module leaves out parts of
//! such a run whose bounding box lies outside the view. Vertices, indices and
//! their order stay as they are. The mirror, the shadow maps and the ray data
//! never come here: a building beside the picture still casts a shadow and
//! still shows in glass and water.
//!
//! Correctness rests on one rule: a range is hidden only if a box around all
//! its stored corners is outside one side plane and the shader does not move
//! any of them. Everything else below only decides what is worth the effort,
//! and every doubt ends in drawing.
//!
//! `SKY259_B01`, read once:
//!   unset          nothing is built, the original commands
//!   0 | off        boxes are built, the original commands
//!   full           the cuts of `cull`, with the hidden ranges drawn too
//!   1 | cull       the hidden ranges are left out
//!   fault          tests only: a view that is too narrow, must be noticed
//! `SKY259_B01_POLICY=arm1` repeats the 258 experiment: every box of 512
//! triangles, no thresholds. The default is `adaptive`.

use crate::world::{survey::SurveyVertex, Mesh, Vertex};
use glam::{Mat4, Vec3, Vec4};
use std::{cell::Cell, ops::Range, sync::OnceLock};

/// Metres. Rounding of positions, planes and rasteriser snapping stays below
/// this for the whole map, see the README.
const MARGIN: f32 = 1.;
/// Gaps remembered per run, on the stack. Further ones replace the smallest.
const GAPS: usize = 64;

/// What is worth a draw call or a box test. Counts are indices.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Policy {
    name: &'static str,
    leaf: u32,
    /// A gap between two visible parts costs one more draw call.
    gap: u32,
    /// Look inside a box only if this much of it is expected to be hidden.
    look: f32,
    /// A run that would lose less keeps its original single command.
    gain: u32,
    /// Tiles closer than this, in metres, are drawn whole.
    near: f32,
    /// So are tiles whose outline takes this share of the picture.
    share: f32,
}
/// Chosen on the 22 district pages, 76 views, see tools/sweep.py.
const ADAPTIVE: Policy = Policy {
    name: "adaptive",
    leaf: 3 * 1024,
    gap: 3 * 4096,
    look: 3. * 1024.,
    gain: 3 * 4096,
    near: 100.,
    share: 0.25,
};
const ARM1: Policy =
    Policy { name: "arm1", leaf: 3 * 512, gap: 1, look: 0., gain: 1, near: 0., share: f32::INFINITY };

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Mode {
    Off,
    Full,
    Cull,
    #[cfg(test)]
    Fault,
}

fn parse(value: &str) -> Option<Mode> {
    match value {
        "0" | "off" => Some(Mode::Off),
        "full" => Some(Mode::Full),
        "1" | "cull" => Some(Mode::Cull),
        #[cfg(test)]
        "fault" => Some(Mode::Fault),
        _ => None,
    }
}

/// `None` without the variable: no boxes, no memory, no log line.
fn setup() -> Option<(Mode, Policy)> {
    static SETUP: OnceLock<Option<(Mode, Policy)>> = OnceLock::new();
    *SETUP.get_or_init(|| {
        let raw = std::env::var_os("SKY259_B01")?;
        let Some(mode) = raw.to_str().and_then(parse) else {
            eprintln!("SKY259_B01={raw:?} is unknown, culling stays off");
            return None;
        };
        let policy = match std::env::var("SKY259_B01_POLICY").as_deref() {
            Err(std::env::VarError::NotPresent) | Ok("adaptive") => ADAPTIVE,
            Ok("arm1") => ARM1,
            other => {
                eprintln!("SKY259_B01_POLICY={other:?} is unknown, culling stays off");
                return None;
            }
        };
        eprintln!("SKY259_B01 {mode:?} {policy:?}");
        Some((mode, policy))
    })
}

/// Families that `place()` in scene.wgsl leaves at their stored position. The
/// list names what is safe, so a family added later is drawn whole. The tag is
/// the packed one, which is what the shader sees.
fn fixed(v: &Vertex) -> bool {
    Vec3::from(v.p).is_finite()
        && matches!(
            SurveyVertex::quantize(v).normal_class[3],
            0 | 1 | 3 | 7 | 8 | 9 | 85 | 86 | 89 | 90 | 127
        )
}

/// A box around part of a tile. Preorder: the first child follows its parent,
/// `skip` leads past the whole subtree. A leaf skips to its neighbour.
struct Node {
    centre: Vec3,
    half: Vec3,
    ix: Range<u32>,
    skip: u32,
    /// Holds a vertex the shader moves. The box says nothing about it.
    moving: bool,
}

#[derive(Clone, Copy)]
struct Corners {
    low: Vec3,
    high: Vec3,
    moving: bool,
}

/// Boxes for the scenery tiles of one page. Built with its buffers and dropped
/// with them, so a rebuilt page can never meet old boxes.
#[derive(Default)]
pub(crate) struct Clusters {
    nodes: Box<[Node]>,
    /// Root of every tile, by rising first index.
    tiles: Box<[u32]>,
}

impl Clusters {
    /// City pages have scenery and no terrain tiles.
    pub(crate) fn for_page(m: &Mesh) -> Self {
        match setup() {
            Some((_, policy)) if !m.scenery.is_empty() && m.tiles.is_empty() => {
                Self::build(m, policy.leaf)
            }
            _ => Self::default(),
        }
    }
    fn build(m: &Mesh, leaf: u32) -> Self {
        let mut spans: Vec<_> =
            m.scenery.iter().map(|t| t.far.clone()).filter(|r| !r.is_empty()).collect();
        spans.sort_unstable_by_key(|r| r.start);
        let shared = spans.windows(2).any(|w| w[0].end > w[1].start);
        let odd = spans
            .iter()
            .any(|r| r.start % 3 != 0 || r.end % 3 != 0 || r.end as usize > m.indices.len());
        if shared || odd {
            eprintln!("SKY259_B01: unexpected tile ranges, page is drawn whole");
            return Self::default();
        }
        let mut nodes = Vec::new();
        let mut tiles = Vec::with_capacity(spans.len());
        for ix in spans {
            tiles.push(nodes.len() as u32);
            Self::grow(m, ix, leaf, &mut nodes);
        }
        Self { nodes: nodes.into(), tiles: tiles.into() }
    }
    /// Halves of whole leaves, so that only the last leaf of a tile is short.
    fn grow(m: &Mesh, ix: Range<u32>, leaf: u32, nodes: &mut Vec<Node>) -> Corners {
        let me = nodes.len();
        nodes.push(Node {
            centre: Vec3::ZERO,
            half: Vec3::ZERO,
            ix: ix.clone(),
            skip: 0,
            moving: true,
        });
        let leaves = (ix.end - ix.start).div_ceil(leaf);
        let corners = if leaves > 1 {
            let middle = ix.start + leaves.div_ceil(2) * leaf;
            let a = Self::grow(m, ix.start..middle, leaf, nodes);
            let b = Self::grow(m, middle..ix.end, leaf, nodes);
            Corners { low: a.low.min(b.low), high: a.high.max(b.high), moving: a.moving | b.moving }
        } else {
            let mut c = Corners {
                low: Vec3::splat(f32::INFINITY),
                high: Vec3::splat(f32::NEG_INFINITY),
                moving: false,
            };
            for &i in &m.indices[ix.start as usize..ix.end as usize] {
                let v = &m.vertices[i as usize];
                c.moving |= !fixed(v);
                c.low = c.low.min(v.p.into());
                c.high = c.high.max(v.p.into());
            }
            c
        };
        let skip = nodes.len() as u32;
        let node = &mut nodes[me];
        node.centre = (corners.low + corners.high) * 0.5;
        node.half = (corners.high - corners.low) * 0.5;
        node.moving = corners.moving;
        node.skip = skip;
        corners
    }

    /// Report the hidden ranges of one run in index order.
    fn walk(&self, run: &Range<u32>, view: &View, frame: &mut Frame, gaps: &mut Gaps) {
        let mut at = run.start;
        let first = self.tiles.partition_point(|&t| self.nodes[t as usize].ix.start < at);
        for &root in &self.tiles[first..] {
            let tile = &self.nodes[root as usize];
            // A run joins whole tiles. Anything else is drawn as it came.
            if at >= run.end || tile.ix.start != at || tile.ix.end > run.end {
                break;
            }
            at = tile.ix.end;
            let mut i = root;
            while i < tile.skip {
                let node = &self.nodes[i as usize];
                let size = node.ix.end - node.ix.start;
                frame.tests += 1;
                i = match view.side(node) {
                    Side::Outside if !node.moving => {
                        gaps.hide(node.ix.clone());
                        node.skip
                    }
                    Side::Inside => node.skip,
                    _ if node.skip == i + 1 => {
                        if node.moving {
                            frame.moving += u64::from(size) / 3;
                        }
                        node.skip
                    }
                    _ if i == root && view.dominates(node) => {
                        frame.large += 1;
                        node.skip
                    }
                    Side::Crossing(outside) if size as f32 * outside < view.policy.look => node.skip,
                    _ => i + 1,
                };
            }
        }
        frame.unboxed += u64::from(run.end - at) / 3;
    }
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum Side {
    Inside,
    Outside,
    /// With the largest part of its depth beyond any one plane. An estimate,
    /// it only steers the search.
    Crossing(f32),
}

struct View {
    planes: [Vec4; 4],
    clip: Mat4,
    /// `s.p`, the origin of planes and clip.
    origin: Vec3,
    eye: Vec3,
    margin: f32,
    policy: Policy,
}
impl View {
    fn side(&self, node: &Node) -> Side {
        let at = (node.centre - self.origin).extend(1.);
        let mut inside = true;
        let mut outside = 0f32;
        for plane in self.planes {
            let distance = plane.dot(at);
            let reach = plane.truncate().abs().dot(node.half);
            if distance + reach < -self.margin {
                return Side::Outside;
            }
            if !(distance >= reach) {
                inside = false;
                outside = outside.max((reach - distance) / (2. * reach));
            }
        }
        if inside { Side::Inside } else { Side::Crossing(outside) }
    }
    /// Close, or large in the picture. A box that reaches behind the eye has no
    /// outline; the distance alone decides, since most of it is hidden.
    fn dominates(&self, node: &Node) -> bool {
        let offset = ((self.eye - node.centre).abs() - node.half).max(Vec3::ZERO);
        if offset.length_squared() < self.policy.near * self.policy.near {
            return true;
        }
        let mut low = glam::Vec2::ONE;
        let mut high = glam::Vec2::NEG_ONE;
        for i in 0..8u32 {
            let sign = |bit: u32| if i & bit == 0 { -1. } else { 1. };
            let corner = node.centre + node.half * Vec3::new(sign(1), sign(2), sign(4));
            let h = self.clip * (corner - self.origin).extend(1.);
            if !(h.w > 0.55) {
                return false;
            }
            let ndc = glam::Vec2::new(h.x, h.y) / h.w;
            low = low.min(ndc);
            high = high.max(ndc);
        }
        let size = (high.min(glam::Vec2::ONE) - low.max(glam::Vec2::NEG_ONE)).max(glam::Vec2::ZERO);
        size.x * size.y * 0.25 >= self.policy.share
    }
}

/// Counts of one main image. Triangles, not indices.
#[derive(Clone, Copy, Default, Debug, PartialEq, Eq)]
pub(crate) struct Frame {
    /// What the original path submits.
    pub(crate) runs: u32,
    pub(crate) offered: u64,
    /// What this path submits.
    pub(crate) draws: u32,
    pub(crate) drawn: u64,
    /// Cut away by `cull`, still drawn by `full`.
    pub(crate) hidden: u64,
    /// Outside the view, but not worth cutting.
    pub(crate) spared: u64,
    /// Kept because the shader may move them.
    pub(crate) moving: u64,
    /// Without boxes, drawn as before.
    pub(crate) unboxed: u64,
    /// Tiles drawn whole because they are close or large.
    pub(crate) large: u32,
    /// Runs that lost gaps because the list was full.
    pub(crate) capped: u32,
    /// Box tests.
    pub(crate) tests: u32,
}

/// Hidden ranges of one run. Those at its ends cost no draw call and are kept
/// apart. Each one in between costs exactly one, so taking every gap above the
/// break-even, largest first, is the best choice for a given number of draws.
struct Gaps {
    run: Range<u32>,
    lead: u32,
    tail: u32,
    open: Range<u32>,
    list: [(u32, u32); GAPS],
    len: usize,
    least: u32,
    found: u64,
    capped: bool,
}
impl Gaps {
    fn new(run: Range<u32>, least: u32) -> Self {
        Self {
            lead: run.start,
            tail: run.end,
            open: run.start..run.start,
            list: [(0, 0); GAPS],
            len: 0,
            least,
            found: 0,
            capped: false,
            run,
        }
    }
    fn hide(&mut self, ix: Range<u32>) {
        self.found += u64::from(ix.end - ix.start);
        if self.open.end == ix.start {
            self.open.end = ix.end;
        } else {
            self.close();
            self.open = ix;
        }
    }
    fn close(&mut self) {
        let (a, b) = (self.open.start, self.open.end);
        if a == self.run.start {
            self.lead = b;
        } else if b == self.run.end {
            self.tail = a;
        } else if b - a >= self.least {
            if self.len == GAPS {
                self.capped = true;
                let (small, &(c, d)) =
                    self.list.iter().enumerate().min_by_key(|(_, g)| g.1 - g.0).unwrap();
                if d - c >= b - a {
                    return;
                }
                self.list.copy_within(small + 1.., small);
                self.len -= 1;
            }
            self.list[self.len] = (a, b);
            self.len += 1;
        }
    }
    /// Close the list. Returns the indices that would be cut.
    fn finish(&mut self) -> u64 {
        self.close();
        let inner: u64 = self.list[..self.len].iter().map(|g| u64::from(g.1 - g.0)).sum();
        // With the whole run hidden, `lead` is its end and `tail` as well.
        u64::from(self.lead - self.run.start) + u64::from(self.run.end - self.tail) + inner
    }
    /// All parts in index order, without a gap or an overlap.
    fn parts(&self, mut put: impl FnMut(bool, Range<u32>)) {
        put(false, self.run.start..self.lead);
        let mut at = self.lead;
        for &(a, b) in &self.list[..self.len] {
            put(true, at..a);
            put(false, a..b);
            at = b;
        }
        put(true, at..self.tail);
        put(false, self.tail..self.run.end);
    }
}

/// State of one renderer.
pub(crate) struct Control {
    mode: Cell<Mode>,
    policy: Policy,
    last: Cell<Frame>,
}
impl Control {
    pub(crate) fn new() -> Self {
        let (mode, policy) = setup().unwrap_or((Mode::Off, ADAPTIVE));
        Self { mode: Cell::new(mode), policy, last: Default::default() }
    }
    /// Alternate between modes in one process. Set `SKY259_B01=0` beforehand,
    /// otherwise there are no boxes and the comparison would be empty.
    #[cfg(test)]
    #[allow(dead_code)]
    pub(crate) fn set(&self, mode: Mode) {
        assert!(setup().is_some(), "SKY259_B01 was not set when the city was built");
        self.mode.set(mode);
        self.last.set(Frame::default());
    }
    #[cfg(test)]
    #[allow(dead_code)]
    pub(crate) fn last(&self) -> Frame {
        self.last.get()
    }
    /// `clip` and `planes` map from `origin`, the eye is `eye` away from it.
    pub(crate) fn begin(&self, clip: Mat4, planes: &[Vec4; 4], origin: Vec3, eye: Vec3) -> Pass {
        let mode = self.mode.get();
        let margin = match mode {
            #[cfg(test)]
            Mode::Fault => -40.,
            _ => MARGIN,
        };
        Pass {
            mode,
            view: View {
                planes: *planes,
                clip,
                origin,
                eye: origin + eye,
                margin,
                policy: self.policy,
            },
            frame: Frame::default(),
        }
    }
    pub(crate) fn finish(&self, pass: Pass) {
        if pass.mode != Mode::Off {
            self.last.set(pass.frame);
        }
    }
    /// Appended to the renderer statistics. Empty while off.
    pub(crate) fn report(&self) -> String {
        let mode = self.mode.get();
        if mode == Mode::Off {
            return String::new();
        }
        format!("\nB01 {mode:?} {} {:?}", self.policy.name, self.last.get())
    }
}

/// One main image. Lives on the stack.
pub(crate) struct Pass {
    mode: Mode,
    view: View,
    frame: Frame,
}
impl Pass {
    /// `run` is a range the original code would draw, with its pipeline bound.
    pub(crate) fn draw(
        &mut self,
        page: &Clusters,
        run: Range<u32>,
        mut emit: impl FnMut(Range<u32>),
    ) {
        if self.mode == Mode::Off || run.is_empty() {
            return emit(run);
        }
        let whole = u64::from(run.end - run.start);
        let frame = &mut self.frame;
        frame.runs += 1;
        frame.offered += whole / 3;
        let mut gaps = Gaps::new(run.clone(), self.view.policy.gap);
        page.walk(&run, &self.view, frame, &mut gaps);
        let cut = gaps.finish();
        frame.capped += u32::from(gaps.capped);
        // Too little to gain: exactly the original command.
        if cut < whole && cut < u64::from(self.view.policy.gain) {
            frame.spared += gaps.found / 3;
            frame.draws += 1;
            frame.drawn += whole / 3;
            return emit(run);
        }
        frame.hidden += cut / 3;
        frame.spared += (gaps.found - cut) / 3;
        let full = self.mode == Mode::Full;
        gaps.parts(|visible, ix| {
            if !ix.is_empty() && (visible || full) {
                frame.draws += 1;
                frame.drawn += u64::from(ix.end - ix.start) / 3;
                emit(ix);
            }
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::Tile;

    /// Looks along -z from the origin with a 90 degree lens.
    fn control(mode: Mode, policy: Policy) -> (Control, Pass) {
        let s = std::f32::consts::FRAC_1_SQRT_2;
        let planes = [
            Vec4::new(s, 0., -s, 0.),
            Vec4::new(-s, 0., -s, 0.),
            Vec4::new(0., s, -s, 0.),
            Vec4::new(0., -s, -s, 0.),
        ];
        let clip = Mat4::perspective_infinite_reverse_rh(std::f32::consts::FRAC_PI_2, 1., 0.15);
        let c = Control { mode: Cell::new(mode), policy, last: Default::default() };
        let pass = c.begin(clip, &planes, Vec3::ZERO, Vec3::ZERO);
        (c, pass)
    }
    const C: u32 = ARM1.leaf;
    const IN: (f32, f32) = (0., 3.5);
    const OUT: (f32, f32) = (9000., 3.5);
    /// 512 triangles per (x, part), 1 km ahead of the camera.
    fn page(tiles: &[&[(f32, f32)]]) -> Mesh {
        let mut m = Mesh::default();
        for (id, pieces) in tiles.iter().enumerate() {
            let start = m.indices.len() as u32;
            for &(x, part) in *pieces {
                let base = m.vertices.len() as u32;
                for (dx, dy) in [(0., 0.), (1., 0.), (0., 1.)] {
                    m.vertices.push(Vertex {
                        p: [x + dx, dy, -1000.],
                        n: [0., 1., 0.],
                        paint: [0.; 4],
                        part,
                    });
                }
                m.indices.extend((0..C).map(|i| base + i % 3));
            }
            m.scenery.push(Tile {
                id,
                center: Vec3::ZERO,
                radius: 1e6,
                reach: f32::INFINITY,
                far: start..m.indices.len() as u32,
            });
        }
        m
    }
    fn draw(m: &Mesh, run: Range<u32>, mode: Mode, policy: Policy) -> (Vec<Range<u32>>, Frame) {
        let clusters = Clusters::build(m, policy.leaf);
        let (_, mut pass) = control(mode, policy);
        let mut out = vec![];
        pass.draw(&clusters, run, |r| out.push(r));
        (out, pass.frame)
    }

    #[test]
    fn arm1_joins_across_tiles_and_full_covers_everything() {
        let m = page(&[&[IN, OUT, IN], &[IN, OUT], &[OUT], &[IN]]);
        assert_eq!(draw(&m, 0..7 * C, Mode::Off, ARM1), (vec![0..7 * C], Frame::default()));
        let (cull, f) = draw(&m, 0..7 * C, Mode::Cull, ARM1);
        assert_eq!(cull, [0..C, 2 * C..4 * C, 6 * C..7 * C]);
        assert_eq!((f.runs, f.draws, f.offered, f.drawn, f.hidden), (1, 3, 3584, 2048, 1536));
        let (full, f) = draw(&m, 0..7 * C, Mode::Full, ARM1);
        assert_eq!(full, [0..C, C..2 * C, 2 * C..4 * C, 4 * C..6 * C, 6 * C..7 * C]);
        assert_eq!((f.drawn, f.hidden), (3584, 1536));
    }
    #[test]
    fn adaptive_keeps_small_gaps_and_cuts_large_ones() {
        // 2048 hidden triangles between visible ones are not worth a draw.
        let small = page(&[&[IN; 4], &[OUT; 4], &[IN; 4]]);
        let (out, f) = draw(&small, 0..12 * C, Mode::Cull, ADAPTIVE);
        assert_eq!(out, [0..12 * C]);
        assert_eq!((f.spared, f.hidden, f.draws), (2048, 0, 1));
        let large = page(&[&[IN; 4], &[OUT; 8], &[IN; 4], &[OUT; 10]]);
        let (out, f) = draw(&large, 0..26 * C, Mode::Cull, ADAPTIVE);
        assert_eq!(out, [0..4 * C, 12 * C..16 * C]);
        assert_eq!((f.spared, f.hidden, f.draws), (0, 9216, 2));
        // A small run that is hidden as a whole costs nothing to drop.
        let (out, f) = draw(&page(&[&[OUT]]), 0..C, Mode::Cull, ADAPTIVE);
        assert!(out.is_empty());
        assert_eq!((f.hidden, f.draws), (512, 0));
    }
    #[test]
    fn a_full_gap_list_keeps_the_largest_in_order() {
        let mut gaps = Gaps::new(0..10_000, 1);
        // Gaps 1..=70 long, the largest first.
        let mut at = 10;
        let mut all = vec![];
        for n in (1..=70).rev() {
            gaps.hide(at..at + n);
            all.push((at, at + n));
            at += n + 10;
        }
        let cut = gaps.finish();
        assert!(gaps.capped);
        assert_eq!(gaps.list[..], all[..GAPS]);
        assert_eq!(cut, (7..=70).sum::<u64>());
        // The smallest first: early ones have to make room.
        let mut gaps = Gaps::new(0..10_000, 1);
        let mut at = 10;
        all.clear();
        for n in 1..=70 {
            gaps.hide(at..at + n);
            all.push((at, at + n));
            at += n + 10;
        }
        gaps.finish();
        assert_eq!(gaps.list[..], all[6..]);
    }
    #[test]
    fn geometry_the_shader_moves_is_always_drawn() {
        for part in [4., 5., 6., 10., 57., 70., 83., 87., 88., 91.] {
            let m = page(&[&[OUT, (9000., part)], &[OUT]]);
            let (cull, f) = draw(&m, 0..3 * C, Mode::Cull, ARM1);
            assert_eq!(cull, [C..2 * C], "part {part}");
            assert_eq!(f.moving, 512);
        }
        let mut m = page(&[&[OUT]]);
        m.vertices[1].p[0] = f32::NAN;
        assert_eq!(draw(&m, 0..C, Mode::Cull, ARM1).0, [0..C]);
    }
    #[test]
    fn close_and_large_tiles_stay_whole() {
        let mut m = page(&[&[IN; 8], &[OUT; 8]]);
        // One tile that spans the right edge, then the same one close by.
        m.scenery.truncate(1);
        m.scenery[0].far = 0..16 * C;
        assert_eq!(draw(&m, 0..16 * C, Mode::Cull, ADAPTIVE).0, [0..8 * C]);
        for v in &mut m.vertices {
            v.p[2] = -99.;
        }
        let (out, f) = draw(&m, 0..16 * C, Mode::Cull, ADAPTIVE);
        assert_eq!((out, f.large), (vec![0..16 * C], 1));
        assert_eq!(draw(&m, 0..16 * C, Mode::Cull, ARM1).0, [0..8 * C]);
        // Far away but across half of the picture.
        for (i, v) in m.vertices.iter_mut().enumerate() {
            v.p[1] = if i % 2 == 0 { -900. } else { 900. };
            v.p[2] = -1000.;
        }
        assert_eq!(draw(&m, 0..16 * C, Mode::Cull, ADAPTIVE).1.large, 1);
    }
    #[test]
    fn the_fault_removes_visible_geometry() {
        // 20 m inside the right edge.
        let m = page(&[&[(980., 3.5)]]);
        assert_eq!(draw(&m, 0..C, Mode::Cull, ADAPTIVE).0, [0..C]);
        assert!(draw(&m, 0..C, Mode::Fault, ADAPTIVE).0.is_empty());
    }
    #[test]
    fn a_page_without_boxes_or_with_shared_ranges_is_drawn_whole() {
        let mut m = page(&[&[OUT], &[OUT]]);
        m.scenery[1].far = 0..2 * C;
        let (out, f) = draw(&m, 0..2 * C, Mode::Cull, ARM1);
        assert_eq!(out, [0..2 * C]);
        assert_eq!(f.unboxed, 1024);
    }
    #[test]
    fn unknown_values_do_not_enable_culling() {
        assert_eq!(parse("1"), Some(Mode::Cull));
        assert_eq!(parse("full"), Some(Mode::Full));
        assert_eq!(parse("0"), Some(Mode::Off));
        assert!(["", "2", "FULL", "yes"].iter().all(|v| parse(v).is_none()));
    }
    /// Every triangle this file cuts from the shipped district pages, at the
    /// second photo, must be outside by itself. Decodes the city: `--ignored`.
    #[cfg(not(feature = "survey143"))]
    #[test]
    #[ignore]
    fn district_pages_cut_only_triangles_outside() {
        let mut city = Mesh::default();
        let (mut pages, mut hidden) = (0, 0);
        let eye = Vec3::new(1683.43, 432.24, -2041.72);
        let turn = glam::Quat::from_rotation_y(-1.961f32.to_radians())
            * glam::Quat::from_rotation_x(-20.43f32.to_radians());
        let clip = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), 1536. / 1081., 0.15)
            * Mat4::from_quat(turn.conjugate());
        let r = clip.transpose();
        let planes = [
            r.w_axis + r.x_axis,
            r.w_axis - r.x_axis,
            r.w_axis + r.y_axis,
            r.w_axis - r.y_axis,
        ]
        .map(|a| a / a.truncate().length());
        crate::world::kovik::districts(&mut city, |m| {
            pages += 1;
            let boxes = Clusters::build(&m, ADAPTIVE.leaf);
            let c = Control { mode: Cell::new(Mode::Cull), policy: ADAPTIVE, last: Default::default() };
            let mut pass = c.begin(clip, &planes, eye, Vec3::ZERO);
            for t in &m.scenery {
                let mut at = t.far.start;
                let check = |gap: Range<u32>| {
                    for tri in m.indices[gap.start as usize..gap.end as usize].chunks_exact(3) {
                        let h = [0, 1, 2].map(|k| {
                            let p = Vec3::from(m.vertices[tri[k] as usize].p);
                            clip * (p - eye).extend(1.)
                        });
                        assert!(
                            h.iter().all(|h| h.x < -h.w)
                                || h.iter().all(|h| h.x > h.w)
                                || h.iter().all(|h| h.y < -h.w)
                                || h.iter().all(|h| h.y > h.w)
                        );
                    }
                };
                pass.draw(&boxes, t.far.clone(), |r| {
                    check(at..r.start);
                    at = r.end;
                });
                check(at..t.far.end);
            }
            let f = pass.frame;
            assert_eq!((f.unboxed, f.moving, f.drawn + f.hidden), (0, 0, f.offered));
            hidden += f.hidden;
        });
        assert_eq!(pages, 22);
        assert!(hidden > 1_000_000, "{hidden}");
    }
    /// `fixed` mirrors these conditions. Review it when this list changes.
    #[test]
    fn the_vertex_shader_still_moves_the_same_families() {
        let shader = include_str!("../../shaders/scene.wgsl");
        let body = shader.split_once("fn place(v:MeshIn)->Surface{").unwrap().1;
        let body = body.split_once("let payload=v.c;").unwrap().0;
        let tests: Vec<_> = body
            .lines()
            .map(str::trim)
            .filter(|l| l.contains("if v.part"))
            .collect();
        assert_eq!(
            tests,
            [
                "if v.part==4. && v.c.w==2. {",
                "if v.part==88.{",
                "}else if v.part==87.{",
                "}else if v.part>=70.&&v.part<84.{",
                "}else if v.part>9.5&&v.part<58.{",
                "}else if v.part==6.{",
            ]
        );
    }
}
