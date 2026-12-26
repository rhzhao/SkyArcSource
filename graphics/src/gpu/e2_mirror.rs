//! E2. Project envelopes of potential sea readers into the reflected view.
//! The map describes geometry, never texture contents. Rebuild per pass, on the CPU.
//! Open cells are painted by the original sky pipeline, with disjoint scissors.
//! City pages are omitted only as units. Other city pages keep their original runs.
use super::{Mesh, Tile};
use glam::{Mat3, Mat4, Vec2, Vec3};
use std::sync::OnceLock;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Both,
    Sky,
    Geometry,
    OpenWater,
    Audit,
}
fn parse(v: &str) -> Option<Mode> {
    Some(match v {
        "1" | "both" => Mode::Both,
        "sky" => Mode::Sky,
        "geo" => Mode::Geometry,
        "open" => Mode::OpenWater,
        #[cfg(all(test, target_os = "macos"))]
        "audit" => Mode::Audit,
        _ => return None,
    })
}
fn mode() -> Option<Mode> {
    static MODE: OnceLock<Option<Mode>> = OnceLock::new();
    *MODE.get_or_init(|| {
        if !cfg!(target_os = "macos") {
            return None;
        }
        parse(&std::env::var("SKY261_E2").ok()?)
    })
}

const WAVE: f32 = 3.5; // 0.97 * 2.49 * 1.38 = 3.3332 m, plus margin.
const S: usize = 512;
const P: usize = S + 1;
const HALF: f32 = S as f32 * 16.;
const CELL: f32 = 32.;

// Only the fully surveyed inner square can exclude readers. Both terrain LODs
// use this lattice, the streamer's transition fans share its 16 m boundary.
// A square containing a possible 2 m refinement is unknown, even on a lake.
// The peak test keeps the eye and near clipping plane out of the terrain.
struct Banks {
    unknown: Vec<u32>,
    peak: Vec<f32>,
}
impl Banks {
    fn new(h: &[f32]) -> Option<Self> {
        use crate::world::{NODES, SPAN};
        if SPAN != 24576.
            || NODES != 3073
            || h.len() != NODES * NODES
            || !std::ptr::eq(h, sky_world::relief::grid())
        {
            return None;
        }
        let offset = ((SPAN - HALF) / 16.) as usize;
        let mut unknown = vec![0; P * P];
        let mut peak = vec![f32::INFINITY; S * S];
        for z in 0..S {
            let mut sum = 0;
            for x in 0..S {
                let at = (offset + 2 * z) * NODES + offset + 2 * x;
                let mut low = f32::INFINITY;
                let mut high = f32::NEG_INFINITY;
                for j in 0..3 {
                    for i in 0..3 {
                        let v = h[at + j * NODES + i];
                        if !v.is_finite() {
                            return None;
                        }
                        low = low.min(v);
                        high = high.max(v);
                    }
                }
                let refine = (0..2).any(|j| {
                    (0..2).any(|i| {
                        let k = at + j * NODES + i;
                        sky_world::relief::refine(
                            (2 * x + i) as f32 * 16. - HALF,
                            (2 * z + j) as f32 * 16. - HALF,
                            [h[k], h[k + 1], h[k + NODES], h[k + NODES + 1]],
                        )
                    })
                });
                if !refine {
                    peak[z * S + x] = high;
                }
                sum += u32::from(low <= 6. || refine);
                unknown[(z + 1) * P + x + 1] = unknown[z * P + x + 1] + sum;
            }
        }
        Some(Self { unknown, peak })
    }
    fn above(&self, eye: Vec3) -> bool {
        if eye.x.abs().max(eye.z.abs()) > HALF - 68. {
            return false;
        }
        let x = ((eye.x + HALF) / CELL) as usize;
        let z = ((eye.z + HALF) / CELL) as usize;
        (z - 1..=z + 1).all(|j| (x - 1..=x + 1).all(|i| self.peak[j * S + i] < eye.y - 6.))
    }
    fn dry(&self, lo: Vec2, hi: Vec2) -> bool {
        if !(lo.min_element() > -HALF + 1. && hi.max_element() < HALF - 1.)
            || !lo.is_finite()
            || !hi.is_finite()
            || lo.cmpgt(hi).any()
        {
            return false;
        }
        let a = ((lo + HALF) / CELL).as_uvec2();
        let b = ((hi + HALF) / CELL).as_uvec2() + glam::UVec2::ONE;
        let get = |x: u32, z: u32| self.unknown[z as usize * P + x as usize];
        get(a.x, a.y) + get(b.x, b.y) == get(a.x, b.y) + get(b.x, a.y)
    }
}

#[derive(Clone, Copy)]
struct Box3 {
    center: Vec3,
    half: Vec3,
}
impl Box3 {
    fn make(points: impl Iterator<Item = Option<Vec3>>) -> Option<Self> {
        let mut a = Vec3::INFINITY;
        let mut b = Vec3::NEG_INFINITY;
        for p in points {
            let p = p?;
            if !p.is_finite() || p.abs().max_element() > 100000. {
                return None;
            }
            a = a.min(p);
            b = b.max(p);
        }
        if a.cmpgt(b).any() {
            return None;
        }
        Some(Self {
            center: (a + b) * 0.5,
            half: (b - a) * 0.5 + 0.25,
        })
    }
}

#[derive(Default)]
pub(super) struct Bounds {
    facade: Option<Box3>,
    land: Vec<Option<(u32, u32, Box3)>>,
}
impl Bounds {
    pub(super) fn new(m: &Mesh, facade: bool) -> Self {
        if matches!(mode(), None | Some(Mode::Sky)) {
            return Self::default();
        }
        if facade && m.tiles.is_empty() {
            // The packed facade vertex shader keeps these world positions.
            let facade = Box3::make(
                m.vertices
                    .iter()
                    .map(|v| (v.part == 3.5).then(|| Vec3::from_array(v.p))),
            );
            return Self {
                facade,
                land: vec![],
            };
        }
        if m.tiles.is_empty() {
            return Self::default();
        }
        let mut land = vec![None; crate::world::TILE_COUNT];
        for t in &m.tiles {
            let Some(slot) = land.get_mut(t.id) else {
                return Self::default();
            };
            if slot.is_some() {
                return Self::default();
            }
            let Some(ix) = m.indices.get(t.far.start as usize..t.far.end as usize) else {
                return Self::default();
            };
            if let Some(b) = Box3::make(
                ix.iter()
                    .map(|&i| m.vertices.get(i as usize).map(|v| Vec3::from_array(v.p))),
            ) {
                *slot = Some((t.far.start, t.far.end, b));
            }
        }
        Self { facade: None, land }
    }
}

pub(super) struct Filter {
    mode: Mode,
    banks: Option<Banks>,
}
fn supports(scene: &str) -> bool {
    let reads = scene.matches("textureSampleLevel(reflected,").count();
    reads == 4
        && scene.matches("reflected").count() == REFLECTED_NAMES
        && include_str!("e2_facts.txt")
            .split("\n====\n")
            .all(|s| scene.contains(s.trim_end()))
}
include!("e2_count.in");
impl Filter {
    pub(super) fn new(scene: &str, heights: &[f32], samples: u32) -> Option<Self> {
        let mode = mode()?;
        if samples != 1 || !supports(scene) {
            #[cfg(all(test, target_os = "macos"))]
            eprintln!("SKY261_E2 fallback: samples={samples} or incompatible shader");
            return None;
        }
        let banks = if mode == Mode::OpenWater {
            None
        } else {
            Some(Banks::new(heights)?)
        };
        Some(Self { mode, banks })
    }
    pub(super) fn begin(&self, view: View) -> Option<Pass> {
        Pass::make(self.mode, &view, self.banks.as_ref())
    }
}

#[derive(Clone, Copy)]
pub(super) struct View {
    pub vp: Mat4,
    pub reflection: Mat4,
    pub origin: Vec3,
    pub local: Vec3,
    pub size: [u32; 2],
    pub strong: bool,
    pub night: bool,
}
// Ranges of NDC to be returned to world-space direction vectors.
// The inverse is for xyz direction, so no far endpoint or horizon divide.
fn rays(v: &View) -> Option<Mat3> {
    let eye = v.origin + v.local;
    let [w, h] = v.size;
    if !v.vp.is_finite()
        || !v.reflection.is_finite()
        || !eye.is_finite()
        || !(10.0..=1100.).contains(&eye.y)
        || !((768..=16384).contains(&w) && (512..=16384).contains(&h))
        || v.local.length() > 128.
        || eye.abs().max_element() > 40000.
    {
        return None;
    }
    let expected = v.vp
        * (Mat4::from_translation(Vec3::Y * (-2. * v.origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.)));
    if expected != v.reflection
        || v.vp.row(2).truncate() != Vec3::ZERO
        || !(0.5..=0.6).contains(&v.vp.row(2).w)
    {
        return None;
    }
    let center = v.vp * v.local.extend(1.);
    let x = v.vp.row(0).truncate();
    let y = v.vp.row(1).truncate();
    let z = v.vp.row(3).truncate();
    if !(1.0..=5.).contains(&x.length())
        || !(1.0..=5.).contains(&y.length())
        || (z.length() - 1.).abs() > 2e-5
        || x.dot(y).abs().max(x.dot(z).abs()).max(y.dot(z).abs()) > 2e-5
        || center.x.abs().max(center.y.abs()).max(center.w.abs()) > 0.001
    {
        return None;
    }
    Some(Mat3::from_cols(x, y, z).transpose().inverse())
}

fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
// Upper bound on |steady * chop| for all distances >= d, independently
// along X and Z. noise in [0,1], fbm <= 1.027, gradient in [-1,1].
// The phase-independent packet Jacobian bound includes strong-wave gain.
fn ripple(d: f32, strong: bool) -> Vec2 {
    let fade = |a, b| 1. - smooth(a, b, d);
    let fine = 0.33 * fade(145., 760.) + 0.145 * fade(16., 154.);
    let carrier = Vec2::new(0.43, 0.25) * if strong { 1.38 } else { 1. };
    let delta = carrier * fade(370., 2300.) + 0.055;
    let slope = (delta + fine * 0.85) * (1. - 0.83 * smooth(55., 690., d));
    let cats = 0.17 * fade(2100., 8400.);
    (slope + cats) * (1. - 0.55 * smooth(1200., 5200., d)) * if strong { 1.22 } else { 1. }
}
fn reach(v: &View, d: f32, dim: Vec2) -> Vec2 {
    let b = ripple(d, v.strong);
    let drift = if v.night {
        b * 0.065
    } else {
        let x = v.vp.row(0);
        let y = v.vp.row(1);
        let warp = Vec2::new(
            x.x.abs() * b.x + x.z.abs() * b.y,
            y.x.abs() * b.x + y.z.abs() * b.y,
        );
        // Horizontal range >= 1100 m excludes all displaced vertices,
        // including either endpoint of a triangle crossing the swell limit.
        let swell = if d > (v.origin.y + v.local.y + WAVE).hypot(1120.) {
            0.
        } else {
            WAVE
        };
        warp * Vec2::new(0.079, 0.134) + Vec2::new(0., swell * 0.009)
    };
    drift + 0.002 + 0.5 / dim
}

const COLS: usize = 64;
const ROWS: usize = 32;
const SOURCE_X: usize = 32;
const SOURCE_Y: usize = 24;
#[derive(Default, Clone, Debug)]
struct Coverage([u64; ROWS]);

fn bits(x0: usize, x1: usize) -> u64 {
    (!0u64 << x0) & (!0u64 >> (COLS - 1 - x1))
}
fn slot(a: f32, n: usize) -> usize {
    ((a * n as f32) as usize).min(n - 1)
}
impl Coverage {
    // Clamp precedes blur, but the repeated bilinear sampler can cross
    // either edge afterwards. Split both axes, including the opposite corner.
    fn mark(&mut self, from: Vec2, to: Vec2, margin: Vec2) {
        let left = from.clamp(Vec2::splat(0.002), Vec2::splat(0.998)) - margin;
        let right = to.clamp(Vec2::splat(0.002), Vec2::splat(0.998)) + margin;
        let mut run = bits(slot(left.x, COLS), slot(right.x, COLS));
        if left.x <= 0. {
            run |= bits(slot(1. + left.x, COLS), COLS - 1);
        }
        if right.x >= 1. {
            run |= bits(0, slot(right.x - 1., COLS));
        }
        let mut line = |a, b| {
            for r in &mut self.0[slot(a, ROWS)..=slot(b, ROWS)] {
                *r |= run;
            }
        };
        line(left.y, right.y);
        if left.y <= 0. {
            line(1. + left.y, 1.);
        }
        if right.y >= 1. {
            line(0., right.y - 1.);
        }
    }
    fn visible(&self, lo: Vec2, hi: Vec2) -> bool {
        if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() {
            return true;
        }
        if lo.max_element() > 1. || hi.min_element() < 0. {
            return false;
        }
        let run = bits(slot(lo.x, COLS), slot(hi.x, COLS));
        self.0[slot(lo.y, ROWS)..=slot(hi.y, ROWS)]
            .iter()
            .any(|row| row & run != 0)
    }
    // Up to eight groups, no extra texture, depth mask, pipeline or upload.
    // Round scissor edges outward, including odd-sized targets.
    fn scissors(&self, dim: [u32; 2], mut draw: impl FnMut([u32; 4])) {
        const STEP: usize = 4;
        let [w, h] = dim;
        let mut last: Option<[u32; 4]> = None;
        for (i, chunk) in self.0.chunks_exact(STEP).enumerate() {
            let line = chunk.iter().fold(0u64, |r, m| r | *m);
            if line == 0 {
                continue;
            }
            let a = line.trailing_zeros() * w / COLS as u32;
            let b = ((COLS as u32 - line.leading_zeros()) * w).div_ceil(COLS as u32);
            let j = (i * STEP) as u32;
            let y = j * h / ROWS as u32;
            // Adjacent groups overlap by at most one row. sky_vs is a pure
            // overwrite with no alpha blend or depth write.
            let end = ((j + STEP as u32) * h).div_ceil(ROWS as u32);
            if let Some(ref mut prev) = last {
                if prev[0] == a && prev[2] == b - a && prev[1] + prev[3] >= y {
                    prev[3] = end - prev[1];
                    continue;
                }
            }
            if let Some(prev) = last.replace([a, y, b - a, end - y]) {
                draw(prev);
            }
        }
        if let Some(prev) = last {
            draw(prev);
        }
    }
}

pub(super) struct Pass {
    mode: Mode,
    region: Coverage,
    dim: [u32; 2],
    clip: Mat4,
    origin: Vec3,
    #[cfg(all(test, target_os = "macos"))]
    counts: std::cell::Cell<[u32; 4]>,
}
impl Pass {
    fn make(mode: Mode, v: &View, banks: Option<&Banks>) -> Option<Self> {
        let inv = rays(v)?;
        let eye = v.origin + v.local;
        let banks = banks.filter(|g| g.above(eye));
        let dim = v
            .size
            .map(|n| n.div_ceil(if v.size[0] > 2000 { 3 } else { 2 }));
        let size = Vec2::from_array(dim.map(|n| n as f32));
        let mut region = Coverage::default();
        // A source cell is a continuous rectangle in UV. Its ray directions
        // are affine; component extrema are at the four corners. Intersect
        // this interval cone with every height in the wave band. Positive
        // descent over the whole cell is required to certify dry ground.
        let step = Vec2::new(1. / SOURCE_X as f32, 1. / SOURCE_Y as f32);
        let delta = inv.x_axis.abs() * step.x + inv.y_axis.abs() * step.y + 0.0001;
        let offsets = if v.night {
            Vec2::ZERO
        } else {
            Vec2::new(0.00051, 0.0036)
        };
        let margin = offsets + 1.25 / size;
        for j in 0..SOURCE_Y {
            for i in 0..SOURCE_X {
                let uv = (Vec2::new(i as f32, j as f32) + 0.5) * step;
                let d = inv * ((uv * 2. - 1.) * Vec2::new(1., -1.)).extend(1.);
                let down = -d.y + delta.y;
                if down <= 0. {
                    continue;
                }
                let near = (eye.y - WAVE - 0.02) / down;
                let up = -d.y - delta.y;
                if let Some(g) = banks {
                    if up > 0.001 {
                        let far = (eye.y + WAVE + 0.02) / up;
                        let a = Vec2::new(d.x - delta.x, d.z - delta.z);
                        let b = Vec2::new(d.x + delta.x, d.z + delta.z);
                        let e = Vec2::new(eye.x, eye.z);
                        let low = e + (a * near).min(a * far) - 4.;
                        let high = e + (b * near).max(b * far) + 4.;
                        if g.dry(low, high) {
                            continue;
                        }
                    }
                }
                let width = step * 0.5 + reach(v, (near * 0.998 - 0.02).max(0.), size);
                region.mark(uv - width, uv + width, margin);
            }
        }
        Some(Self {
            mode,
            region,
            dim,
            clip: v.reflection,
            origin: v.origin,
            #[cfg(all(test, target_os = "macos"))]
            counts: std::cell::Cell::new([0; 4]),
        })
    }
    fn visible(&self, b: Box3) -> bool {
        let c = self.clip * (b.center - self.origin).extend(1.);
        let h = b.half;
        let r = self.clip.x_axis.abs() * h.x
            + self.clip.y_axis.abs() * h.y
            + self.clip.z_axis.abs() * h.z
            + 0.04;
        if !c.is_finite() || !r.is_finite() || c.w - r.w <= 0.6 {
            return true;
        }
        let a = Vec2::new(c.x, -c.y);
        let q = Vec2::new(r.x, r.y);
        let lo = (a - q) * 0.5;
        let hi = (a + q) * 0.5;
        let guard = 2. / Vec2::from_array(self.dim.map(|n| n as f32));
        self.region.visible(
            0.5 + (lo / (c.w - r.w)).min(lo / (c.w + r.w)) - guard,
            0.5 + (hi / (c.w - r.w)).max(hi / (c.w + r.w)) + guard,
        )
    }
    fn keep(&self, b: Option<Box3>, _family: usize) -> bool {
        if self.mode == Mode::Sky {
            return true;
        }
        let keep = b.is_none_or(|b| self.visible(b));
        #[cfg(all(test, target_os = "macos"))]
        {
            let mut c = self.counts.get();
            c[_family] += 1;
            c[_family + 1] += u32::from(!keep);
            self.counts.set(c);
        }
        keep || self.mode == Mode::Audit
    }
    pub(super) fn city(&self, b: &Bounds) -> bool {
        self.keep(b.facade, 0)
    }
    pub(super) fn land(&self, b: &Bounds, t: &Tile) -> bool {
        let item = b
            .land
            .get(t.id)
            .copied()
            .flatten()
            .filter(|&(a, z, _)| t.far.start == a && t.far.end == z)
            .map(|(_, _, b)| b);
        self.keep(item, 2)
    }
    pub(super) fn sky(&self, mut draw: impl FnMut([u32; 4])) -> bool {
        let crop = !matches!(self.mode, Mode::Geometry | Mode::Audit);
        if crop {
            self.region.scissors(self.dim, &mut draw);
        }
        #[cfg(all(test, target_os = "macos"))]
        {
            static LOG: OnceLock<bool> = OnceLock::new();
            if self.mode == Mode::Audit
                || *LOG.get_or_init(|| std::env::var("SKY261_E2_LOG").as_deref() == Ok("1"))
            {
                let [pages, unused, tiles, culled] = self.counts.get();
                let mut rects = 0;
                let mut units = 0;
                self.region.scissors(self.dim, |r| {
                    rects += 1;
                    units += r[2] * r[3];
                });
                eprintln!("SKY261_E2 active mode={:?} pages={pages} outside={unused} terrain={tiles} omitted={culled} sky_rects={rects} sky_area={units} full_area={}", self.mode, self.dim[0]*self.dim[1]);
            }
        }
        crop
    }
}

#[cfg(all(test, target_os = "macos"))]
#[path = "e2_tests.rs"]
mod tests;
