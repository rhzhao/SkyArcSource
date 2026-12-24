//! HILL08 · optional ridge-preserving relief proxy for the mobile-budget
//! hardware relief structure (`nativeRelief`, fragment buffer 5).
//!
//! Consumers in every Metal library: `scene_ray` → `reliefHit` (closest hit
//! for water, glass and city reflections, shaded afterwards from
//! `height_tex` by `terrainReturn`) and `building_eclipse` → `reliefAny`
//! (relief sun shadow on raised building points). Raster terrain,
//! `height_tex`, the baked ridge mask, the building/rock classes, aircraft
//! and drone structures and all MSL are untouched. This is not the rejected
//! T12 terrain-ray subsampling: shading taps stay exactly as they are.
//!
//! Off unless `SKYARC_HILL08=1`; any failure falls back to the original
//! `mobile_relief`. The proxy is a pure function of the same height snapshot
//! that `mobile_relief` reads, emitted into the same soup and built into the
//! same structure inside the same `Scene::build`, so main view, ray tracing
//! and shadows keep one snapshot. There is no cache or persistence. With
//! `SKYARC_HILL08_BLOCK=64` the soup is bit-identical to `mobile_relief`.
//!
//! Only dry, gentle, crest-free 64 m cells may merge into aligned 128–512 m
//! blocks. Shores (local water plus margin, dilated by one cell), steep
//! faces and cliffs, and sharp crests keep the original cells. Each block
//! fans from its centre to every vertex that it or the leaf across an edge
//! places on that edge, so both sides share one vertex sequence and no
//! T-junction or crack appears. The maximum vertical deviation from the
//! original relief surface is evaluated exactly (every 32 m lattice node
//! plus every crossing of a proxy edge with an original edge family); any
//! leaf above tolerance splits until all leaves comply.

use crate::world::{NODES, SPAN};
use std::collections::HashMap;

/// 64 m cells per side, as in `TraceBuilder::mobile_relief`.
const W: usize = (NODES - 1) / 4;
/// Same map-space disk as `mobile_relief` (not a camera rule).
const DISK: f32 = 10240.;
const MAX_ROUNDS: usize = 256;

pub(super) const FREE: u8 = 0;
pub(super) const SHORE: u8 = 1;
pub(super) const STEEP: u8 = 2;
pub(super) const CREST: u8 = 3;
pub(super) const UNTESTED: u8 = 255;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Config {
    /// Maximum vertical deviation from the original relief, metres.
    pub tol: f32,
    /// Maximum rise per run between adjacent 16 m survey nodes.
    pub slope: f32,
    /// Maximum second difference along x or z at 16 m, metres.
    pub crest: f32,
    /// Minimum height above the dilated local water level, metres.
    pub shore: f32,
    /// Largest block level: 0 = 64 m (identity), 1 = 128, 2 = 256, 3 = 512.
    pub top: u32,
}

impl Config {
    pub(super) const DEFAULT: Self = Self {
        tol: 0.5,
        slope: 0.25,
        crest: 1.5,
        shore: 8.,
        top: 2,
    };

    pub(super) fn block(&self) -> u32 {
        64 << self.top
    }

    /// `Ok(None)` when the switch is absent or `0`.
    pub(super) fn from_env() -> Result<Option<Self>, String> {
        match std::env::var("SKYARC_HILL08").ok().as_deref() {
            None | Some("") | Some("0") => Ok(None),
            Some("1") => Self::tunables().map(Some),
            Some(other) => Err(format!("SKYARC_HILL08={other:?}, expected 0 or 1")),
        }
    }

    pub(super) fn tunables() -> Result<Self, String> {
        fn num(name: &str, default: f32, lo: f32, hi: f32) -> Result<f32, String> {
            match std::env::var(name) {
                Err(_) => Ok(default),
                Ok(s) => s
                    .trim()
                    .parse::<f32>()
                    .ok()
                    .filter(|v| v.is_finite() && *v >= lo && *v <= hi)
                    .ok_or_else(|| format!("{name}={s:?} outside {lo}..={hi}")),
            }
        }
        let d = Self::DEFAULT;
        let block = num("SKYARC_HILL08_BLOCK", d.block() as f32, 64., 512.)?;
        let top = match block {
            b if b == 64. => 0,
            b if b == 128. => 1,
            b if b == 256. => 2,
            b if b == 512. => 3,
            b => return Err(format!("SKYARC_HILL08_BLOCK={b}, expected 64, 128, 256 or 512")),
        };
        Ok(Self {
            tol: num("SKYARC_HILL08_TOL", d.tol, 0., 8.)?,
            slope: num("SKYARC_HILL08_SLOPE", d.slope, 0., 4.)?,
            crest: num("SKYARC_HILL08_CREST", d.crest, 0., 64.)?,
            shore: num("SKYARC_HILL08_SHORE", d.shore, 0., 400.)?,
            top,
        })
    }
}

/// One leaf that differs from the original relief and its exact deviation.
#[derive(Clone, Copy, Debug)]
#[allow(dead_code)] // fields are read by the offline report
pub(super) struct Leaf {
    pub bx: usize,
    pub bz: usize,
    pub n: usize,
    pub dev: f32,
}

#[allow(dead_code)] // lvl, reason and leaves feed the offline report
pub(super) struct Proxy {
    /// Triangle soup in the `mobile_relief` layout (3 points per triangle).
    pub soup: Vec<[f32; 3]>,
    /// Triangles `mobile_relief` emits for the same heights.
    pub baseline: usize,
    /// Leaf level per 64 m cell (row-major, z outer).
    pub lvl: Vec<u8>,
    /// Coarsening eligibility per 64 m cell (FREE, SHORE, STEEP, CREST, UNTESTED).
    pub reason: Vec<u8>,
    pub leaves: Vec<Leaf>,
    /// Leaf origins per level (level 0 counts 64 m cells).
    pub counts: [usize; 4],
    pub max_dev: f32,
    pub rounds: usize,
    pub millis: u128,
}

/// Runtime entry. `None` keeps the original `mobile_relief` path.
pub(super) fn relief(h: &[f32]) -> Option<Proxy> {
    let cfg = match Config::from_env() {
        Ok(Some(cfg)) => cfg,
        Ok(None) => return None,
        Err(e) => {
            eprintln!("HILL08 relief proxy OFF • {e}");
            return None;
        }
    };
    match build(h, &cfg) {
        Ok(p) => {
            eprintln!(
                "HILL08 relief proxy ON • tol {} m slope {} crest {} m shore {} m block {} m • relief {} -> {} triangles • leaves {:?} • max dev {:.3} m • {} rounds • {} ms",
                cfg.tol,
                cfg.slope,
                cfg.crest,
                cfg.shore,
                cfg.block(),
                p.baseline,
                p.soup.len() / 3,
                p.counts,
                p.max_dev,
                p.rounds,
                p.millis
            );
            Some(p)
        }
        Err(e) => {
            eprintln!("HILL08 relief proxy OFF • {e}");
            None
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct N {
    /// Survey node units (16 m), exact integers.
    u: f32,
    v: f32,
    /// Metres.
    y: f32,
}

fn world(p: N) -> [f32; 3] {
    [p.u * 16. - SPAN, p.y, p.v * 16. - SPAN]
}

#[derive(Default)]
struct Scratch {
    tris: Vec<[N; 3]>,
    ring: Vec<(usize, usize)>,
}

struct Plan<'a> {
    h: &'a [f32],
    fine: &'a [bool],
    lvl: Vec<u8>,
}

impl Plan<'_> {
    fn node(&self, u: usize, v: usize) -> N {
        N {
            u: u as f32,
            v: v as f32,
            y: self.h[v * NODES + u],
        }
    }

    /// (origin x, origin z, size in cells) of the leaf covering cell (x, z).
    fn leaf_of(&self, x: usize, z: usize) -> (usize, usize, usize) {
        let n = 1usize << self.lvl[z * W + x];
        (x & !(n - 1), z & !(n - 1), n)
    }

    /// Does the leaf covering cell (cx, cz) place a vertex at node (u, v)?
    /// (u, v) is on that leaf's boundary and on the 32 m lattice.
    fn native(&self, cx: usize, cz: usize, u: usize, v: usize) -> bool {
        let k = cz * W + cx;
        if self.lvl[k] == 0 && self.fine[k] {
            return true;
        }
        let (bx, bz, n) = self.leaf_of(cx, cz);
        (u == 4 * bx || u == 4 * (bx + n)) && (v == 4 * bz || v == 4 * (bz + n))
    }

    /// Node `t` (even, strictly inside an edge) on the line `line`. `far` is
    /// the cell row (along u) or column (along v) across that edge.
    fn edge_native(&self, along_u: bool, t: usize, far: usize, line: usize) -> bool {
        let first = if t % 4 == 0 { t / 4 - 1 } else { t / 4 };
        (first..=t / 4).any(|c| {
            if along_u {
                self.native(c, far, t, line)
            } else {
                self.native(far, c, line, t)
            }
        })
    }

    /// Perimeter in `mobile_relief` corner order: up the u0 edge, along v1,
    /// down u1, back along v0. True when it holds more than the 4 corners.
    fn ring(&self, bx: usize, bz: usize, n: usize, ring: &mut Vec<(usize, usize)>) -> bool {
        let (u0, v0, u1, v1) = (4 * bx, 4 * bz, 4 * (bx + n), 4 * (bz + n));
        ring.clear();
        ring.push((u0, v0));
        if bx > 0 {
            for v in (v0 + 2..v1).step_by(2) {
                if self.edge_native(false, v, bx - 1, u0) {
                    ring.push((u0, v));
                }
            }
        }
        ring.push((u0, v1));
        if bz + n < W {
            for u in (u0 + 2..u1).step_by(2) {
                if self.edge_native(true, u, bz + n, v1) {
                    ring.push((u, v1));
                }
            }
        }
        ring.push((u1, v1));
        if bx + n < W {
            for v in (v0 + 2..v1).step_by(2).rev() {
                if self.edge_native(false, v, bx + n, u1) {
                    ring.push((u1, v));
                }
            }
        }
        ring.push((u1, v0));
        if bz > 0 {
            for u in (u0 + 2..u1).step_by(2).rev() {
                if self.edge_native(true, u, bz - 1, v0) {
                    ring.push((u, v0));
                }
            }
        }
        ring.len() > 4
    }

    /// Triangles of one leaf. With every level at 0 this reproduces
    /// `mobile_relief` cell by cell, in the same order.
    fn leaf(&self, bx: usize, bz: usize, n: usize, out: &mut Vec<[N; 3]>, ring: &mut Vec<(usize, usize)>) {
        let k = bz * W + bx;
        let (u0, v0, u1, v1) = (4 * bx, 4 * bz, 4 * (bx + n), 4 * (bz + n));
        if n == 1 && self.lvl[k] == 0 && self.fine[k] {
            for (a, b) in [(u0, v0), (u0 + 2, v0), (u0, v0 + 2), (u0 + 2, v0 + 2)] {
                let (l, r) = (self.node(a, b + 2), self.node(a + 2, b));
                out.push([self.node(a, b), l, r]);
                out.push([r, l, self.node(a + 2, b + 2)]);
            }
            return;
        }
        if !self.ring(bx, bz, n, ring) {
            let (a, b, c, d) = (
                self.node(u0, v0),
                self.node(u0, v1),
                self.node(u1, v1),
                self.node(u1, v0),
            );
            out.push([a, b, d]);
            out.push([d, b, c]);
            return;
        }
        let centre = self.node((u0 + u1) / 2, (v0 + v1) / 2);
        for i in 0..ring.len() {
            let (p, q) = (ring[i], ring[(i + 1) % ring.len()]);
            out.push([self.node(p.0, p.1), self.node(q.0, q.1), centre]);
        }
    }

    /// Same traversal and seabed filter as `mobile_relief`.
    fn emit(&self, mut sink: impl FnMut([N; 3])) {
        let mut s = Scratch::default();
        for z in 0..W {
            for x in 0..W {
                let (bx, bz, n) = self.leaf_of(x, z);
                if (bx, bz) != (x, z) {
                    continue;
                }
                s.tris.clear();
                self.leaf(bx, bz, n, &mut s.tris, &mut s.ring);
                for &t in &s.tris {
                    if t[0].y.max(t[1].y).max(t[2].y) >= -9. {
                        sink(t);
                    }
                }
            }
        }
    }
}

/// Exact copy of the `fine` rule in `mobile_relief`.
fn fine_map(h: &[f32]) -> Vec<bool> {
    let mut fine = vec![false; W * W];
    for z in 0..W {
        for x in 0..W {
            let dx = x as f32 * 64. + 32. - SPAN;
            let dz = z as f32 * 64. + 32. - SPAN;
            let mut min = f32::INFINITY;
            let mut max = f32::NEG_INFINITY;
            for j in 0..=2 {
                for i in 0..=2 {
                    let y = h[(4 * z + 2 * j) * NODES + 4 * x + 2 * i];
                    min = min.min(y);
                    max = max.max(y);
                }
            }
            fine[z * W + x] = dx * dx + dz * dz < DISK * DISK || (min < 3. && max >= -9.);
        }
    }
    fine
}

fn threads() -> usize {
    std::thread::available_parallelism()
        .map_or(2, usize::from)
        .clamp(1, 6)
}

/// Eligibility per 64 m cell from the 16 m survey and the water level.
fn free_map(h: &[f32], cfg: &Config) -> Vec<u8> {
    let m = 2 * W + 1;
    let mut wn = vec![0f32; m * m];
    let rows = m.div_ceil(threads());
    std::thread::scope(|s| {
        for (c, chunk) in wn.chunks_mut(rows * m).enumerate() {
            s.spawn(move || {
                for (r, line) in chunk.chunks_mut(m).enumerate() {
                    let z = ((c * rows + r) * 32) as f64 - f64::from(SPAN);
                    for (i, w) in line.iter_mut().enumerate() {
                        *w = sky_world::water((i * 32) as f64 - f64::from(SPAN), z) as f32;
                    }
                }
            });
        }
    });
    let mut wcell = vec![f32::NEG_INFINITY; W * W];
    for z in 0..W {
        for x in 0..W {
            let mut w = f32::NEG_INFINITY;
            for j in 0..=2 {
                for i in 0..=2 {
                    w = w.max(wn[(2 * z + j) * m + 2 * x + i]);
                }
            }
            wcell[z * W + x] = w;
        }
    }
    drop(wn);
    let at = |u: usize, v: usize| h[v * NODES + u];
    let mut reason = vec![FREE; W * W];
    for z in 0..W {
        for x in 0..W {
            let mut w = f32::NEG_INFINITY;
            for j in z.saturating_sub(1)..=(z + 1).min(W - 1) {
                for i in x.saturating_sub(1)..=(x + 1).min(W - 1) {
                    w = w.max(wcell[j * W + i]);
                }
            }
            let (u0, v0) = (4 * x, 4 * z);
            let (mut lo, mut steep, mut bend, mut finite) = (f32::INFINITY, 0f32, 0f32, w.is_finite());
            for v in v0..=v0 + 4 {
                for u in u0..=u0 + 4 {
                    let y = at(u, v);
                    finite &= y.is_finite();
                    lo = lo.min(y);
                    if u < u0 + 4 {
                        steep = steep.max((at(u + 1, v) - y).abs());
                    }
                    if v < v0 + 4 {
                        steep = steep.max((at(u, v + 1) - y).abs());
                    }
                    if u > 0 && u + 1 < NODES {
                        bend = bend.max((at(u - 1, v) - 2. * y + at(u + 1, v)).abs());
                    }
                    if v > 0 && v + 1 < NODES {
                        bend = bend.max((at(u, v - 1) - 2. * y + at(u, v + 1)).abs());
                    }
                }
            }
            reason[z * W + x] = if !finite {
                STEEP
            } else if !(lo - w >= cfg.shore) {
                SHORE
            } else if !(steep <= cfg.slope * 16.) {
                STEEP
            } else if !(bend <= cfg.crest) {
                CREST
            } else {
                FREE
            };
        }
    }
    reason
}

fn interpolate(tris: &[[N; 3]], u: f32, v: f32) -> f32 {
    let mut best = (f32::NEG_INFINITY, f32::NAN);
    for t in tris {
        let [a, b, c] = *t;
        let det = (b.u - a.u) * (c.v - a.v) - (c.u - a.u) * (b.v - a.v);
        if det.abs() < 1e-9 {
            continue;
        }
        let l1 = ((u - a.u) * (c.v - a.v) - (c.u - a.u) * (v - a.v)) / det;
        let l2 = ((b.u - a.u) * (v - a.v) - (u - a.u) * (b.v - a.v)) / det;
        let l0 = 1. - l1 - l2;
        let y = l0 * a.y + l1 * b.y + l2 * c.y;
        let m = l0.min(l1).min(l2);
        if m >= -1e-5 {
            return y;
        }
        if m > best.0 {
            best = (m, y);
        }
    }
    best.1
}

/// Original relief height at node coordinates (u, v), read from the cell
/// that lies a hair towards `centre` so edge points use the region's cells.
fn base_eval(base: &Plan, u: f32, v: f32, centre: (f32, f32), s: &mut Scratch) -> f32 {
    let (du, dv) = (centre.0 - u, centre.1 - v);
    let len = (du * du + dv * dv).sqrt();
    let (pu, pv) = if len > 1e-6 {
        (u + du / len * 1e-2, v + dv / len * 1e-2)
    } else {
        (u, v)
    };
    let cell = |p: f32| ((p * 0.25).floor().max(0.) as usize).min(W - 1);
    s.tris.clear();
    base.leaf(cell(pu), cell(pv), 1, &mut s.tris, &mut s.ring);
    interpolate(&s.tris, u, v)
}

fn worse(worst: f32, d: f32) -> f32 {
    if d.is_nan() {
        f32::INFINITY
    } else {
        worst.max(d.abs())
    }
}

/// Exact max |proxy - original| over the closed node region. Both surfaces
/// are piecewise linear; the original's edges lie on u = 2k, v = 2k,
/// u + v = 2k and u - v = 2k, so the overlay vertices are the 32 m lattice
/// nodes plus the crossings of each proxy edge with those families.
fn deviation(base: &Plan, tris: &[[N; 3]], u0: usize, v0: usize, u1: usize, v1: usize, s: &mut Scratch) -> f32 {
    let centre = ((u0 + u1) as f32 * 0.5, (v0 + v1) as f32 * 0.5);
    let mut worst = 0f32;
    for v in (v0..=v1).step_by(2) {
        for u in (u0..=u1).step_by(2) {
            let (pu, pv) = (u as f32, v as f32);
            let f = base_eval(base, pu, pv, centre, s);
            worst = worse(worst, f - interpolate(tris, pu, pv));
        }
    }
    for t in tris {
        for (a, b) in [(t[0], t[1]), (t[1], t[2]), (t[2], t[0])] {
            for family in 0..4 {
                let key = |p: N| match family {
                    0 => p.u,
                    1 => p.v,
                    2 => p.u + p.v,
                    _ => p.u - p.v,
                };
                let (ka, kb) = (key(a), key(b));
                if (kb - ka).abs() < 1e-3 {
                    continue;
                }
                let hi = ka.max(kb);
                let mut k = (ka.min(kb) * 0.5).floor() * 2. + 2.;
                while k < hi - 1e-4 {
                    let r = (k - ka) / (kb - ka);
                    let (pu, pv) = (a.u + r * (b.u - a.u), a.v + r * (b.v - a.v));
                    let g = a.y + r * (b.y - a.y);
                    worst = worse(worst, base_eval(base, pu, pv, centre, s) - g);
                    k += 2.;
                }
            }
        }
    }
    worst
}

/// Largest corner-only block that fits the tolerance, recursively.
#[allow(clippy::too_many_arguments)]
fn settle(
    base: &Plan,
    reason: &[u8],
    cfg: &Config,
    l: u32,
    bx: usize,
    bz: usize,
    z0: usize,
    band: &mut [u8],
    devs: &mut [f32],
    quad: &mut Vec<[N; 3]>,
    s: &mut Scratch,
) {
    if l == 0 {
        return;
    }
    let n = 1usize << l;
    let free = (bz..bz + n).all(|z| reason[z * W + bx..z * W + bx + n].iter().all(|&r| r == FREE));
    if free {
        let (u0, v0, u1, v1) = (4 * bx, 4 * bz, 4 * (bx + n), 4 * (bz + n));
        let (a, b, c, d) = (
            base.node(u0, v0),
            base.node(u0, v1),
            base.node(u1, v1),
            base.node(u1, v0),
        );
        quad.clear();
        quad.push([a, b, d]);
        quad.push([d, b, c]);
        let dev = deviation(base, &quad[..], u0, v0, u1, v1, s);
        if dev <= cfg.tol {
            for z in bz..bz + n {
                let row = (z - z0) * W;
                band[row + bx..row + bx + n].fill(l as u8);
            }
            devs[(bz - z0) * W + bx] = dev;
            return;
        }
    }
    let half = n / 2;
    for (dx, dz) in [(0, 0), (half, 0), (0, half), (half, half)] {
        settle(base, reason, cfg, l - 1, bx + dx, bz + dz, z0, band, devs, quad, s);
    }
}

/// Parallel seed over bands of top-level blocks (independent: corner-only).
/// `devs` receives each accepted block's deviation at its origin cell.
fn seed(base: &Plan, reason: &[u8], cfg: &Config, lvl: &mut [u8], devs: &mut [f32]) {
    let nt = 1usize << cfg.top;
    let count = threads();
    let mut groups: Vec<Vec<(usize, &mut [u8], &mut [f32])>> = (0..count).map(|_| Vec::new()).collect();
    for (i, (band, dband)) in lvl.chunks_mut(nt * W).zip(devs.chunks_mut(nt * W)).enumerate() {
        groups[i % count].push((i * nt, band, dband));
    }
    std::thread::scope(|scope| {
        for group in groups {
            scope.spawn(move || {
                let mut quad = Vec::with_capacity(2);
                let mut s = Scratch::default();
                for (z0, band, dband) in group {
                    for bx in (0..W).step_by(nt) {
                        settle(base, reason, cfg, cfg.top, bx, z0, z0, band, dband, &mut quad, &mut s);
                    }
                }
            });
        }
    });
}

pub(super) fn build(h: &[f32], cfg: &Config) -> Result<Proxy, String> {
    let start = std::time::Instant::now();
    if h.len() != NODES * NODES {
        return Err(format!("height grid has {} nodes, expected {}", h.len(), NODES * NODES));
    }
    if W % 8 != 0 || cfg.top > 3 || !(cfg.tol >= 0.) {
        return Err(format!("unsupported HILL08 configuration {cfg:?}"));
    }
    let fine = fine_map(h);
    let base = Plan {
        h,
        fine: &fine,
        lvl: vec![0; W * W],
    };
    let mut baseline = 0usize;
    base.emit(|_| baseline += 1);
    let reason = if cfg.top == 0 {
        vec![UNTESTED; W * W]
    } else {
        free_map(h, cfg)
    };
    let mut lvl = vec![0u8; W * W];
    let mut devs = vec![0f32; W * W];
    if cfg.top > 0 {
        seed(&base, &reason, cfg, &mut lvl, &mut devs);
    }
    let mut plan = Plan {
        h,
        fine: &fine,
        lvl,
    };
    // Seeded blocks were verified as corner-only quads; keep that result
    // until a neighbour adds a perimeter vertex.
    let mut memo: HashMap<(usize, usize, usize), (Vec<(usize, usize)>, f32)> = HashMap::new();
    for z in 0..W {
        for x in 0..W {
            let (bx, bz, n) = plan.leaf_of(x, z);
            if n > 1 && (bx, bz) == (x, z) {
                let (u0, v0, u1, v1) = (4 * x, 4 * z, 4 * (x + n), 4 * (z + n));
                memo.insert((x, z, n), (vec![(u0, v0), (u0, v1), (u1, v1), (u1, v0)], devs[z * W + x]));
            }
        }
    }
    drop(devs);
    let mut s = Scratch::default();
    let mut tris = Vec::with_capacity(64);
    let mut ring = Vec::with_capacity(64);
    let mut original = Vec::with_capacity(8);
    let mut rounds = 0;
    while cfg.top > 0 {
        rounds += 1;
        if rounds > MAX_ROUNDS {
            return Err(format!("no convergence after {MAX_ROUNDS} rounds"));
        }
        let mut split = Vec::new();
        for z in 0..W {
            for x in 0..W {
                let (bx, bz, n) = plan.leaf_of(x, z);
                if (bx, bz) != (x, z) || (n == 1 && fine[z * W + x]) {
                    continue;
                }
                plan.ring(x, z, n, &mut ring);
                if n == 1 {
                    base.ring(x, z, 1, &mut original);
                    if ring == original {
                        continue;
                    }
                }
                if matches!(memo.get(&(x, z, n)), Some(m) if m.0 == ring) {
                    continue;
                }
                tris.clear();
                plan.leaf(x, z, n, &mut tris, &mut ring);
                let dev = deviation(&base, &tris, 4 * x, 4 * z, 4 * (x + n), 4 * (z + n), &mut s);
                if dev <= cfg.tol {
                    // `leaf` refilled `ring` with the same perimeter.
                    memo.insert((x, z, n), (ring.clone(), dev));
                } else if n > 1 {
                    split.push((x, z, n));
                } else {
                    // A coarse 64 m cell lost the midpoint that a merged fine
                    // neighbour used to provide: refine those neighbours.
                    for (cx, cz) in [(x.wrapping_sub(1), z), (x + 1, z), (x, z.wrapping_sub(1)), (x, z + 1)] {
                        if cx < W && cz < W && plan.lvl[cz * W + cx] > 0 {
                            split.push(plan.leaf_of(cx, cz));
                        }
                    }
                }
            }
        }
        if split.is_empty() {
            break;
        }
        split.sort_unstable();
        split.dedup();
        for (bx, bz, n) in split {
            if plan.leaf_of(bx, bz) != (bx, bz, n) {
                continue;
            }
            let l = plan.lvl[bz * W + bx] - 1;
            for z in bz..bz + n {
                plan.lvl[z * W + bx..z * W + bx + n].fill(l);
            }
        }
    }
    let mut leaves = Vec::new();
    let mut counts = [0usize; 4];
    let mut max_dev = 0f32;
    for z in 0..W {
        for x in 0..W {
            let (bx, bz, n) = plan.leaf_of(x, z);
            if (bx, bz) != (x, z) {
                continue;
            }
            counts[plan.lvl[z * W + x] as usize] += 1;
            if n == 1 {
                if fine[z * W + x] {
                    continue;
                }
                plan.ring(x, z, 1, &mut ring);
                base.ring(x, z, 1, &mut original);
                if ring == original {
                    continue;
                }
            }
            let dev = match memo.get(&(x, z, n)) {
                Some(m) => m.1,
                None => return Err(format!("leaf ({x}, {z}, {n}) was never verified")),
            };
            max_dev = max_dev.max(dev);
            leaves.push(Leaf { bx, bz, n, dev });
        }
    }
    let mut soup = Vec::with_capacity(baseline * 3);
    plan.emit(|t| soup.extend(t.map(world)));
    if soup.iter().flatten().any(|v| !v.is_finite()) {
        return Err("non-finite proxy vertex".into());
    }
    if soup.is_empty() || soup.len() / 3 > baseline {
        return Err(format!("proxy has {} triangles, original {baseline}", soup.len() / 3));
    }
    Ok(Proxy {
        soup,
        baseline,
        lvl: plan.lvl,
        reason,
        leaves,
        counts,
        max_dev,
        rounds,
        millis: start.elapsed().as_millis(),
    })
}

/// Offline review data (CPU only). Writes into a new directory and returns
/// the open-edge length (metres, map border excluded) of (original, proxy).
#[cfg(all(test, target_os = "macos"))]
pub(super) fn report(
    out: &std::path::Path,
    h: &[f32],
    cfg: &Config,
    p: &Proxy,
    original: &[[f32; 3]],
) -> Result<(f64, f64), String> {
    use std::fmt::Write as _;
    let io = |e: std::io::Error| e.to_string();
    let fine = fine_map(h);
    let plan = Plan {
        h,
        fine: &fine,
        lvl: p.lvl.clone(),
    };
    let base = Plan {
        h,
        fine: &fine,
        lvl: vec![0; W * W],
    };
    // Deviation from the 16 m survey nodes, proxy and original, per leaf.
    let mut s = Scratch::default();
    let mut tris = Vec::new();
    let mut rows = Vec::with_capacity(p.leaves.len());
    let (mut survey_proxy, mut survey_base) = (0f32, 0f32);
    for leaf in &p.leaves {
        tris.clear();
        plan.leaf(leaf.bx, leaf.bz, leaf.n, &mut tris, &mut s.ring);
        let (u0, v0) = (4 * leaf.bx, 4 * leaf.bz);
        let (u1, v1) = (u0 + 4 * leaf.n, v0 + 4 * leaf.n);
        let centre = ((u0 + u1) as f32 * 0.5, (v0 + v1) as f32 * 0.5);
        let (mut sp, mut sb) = (0f32, 0f32);
        for v in v0..=v1 {
            for u in u0..=u1 {
                let (pu, pv) = (u as f32, v as f32);
                let y = h[v * NODES + u];
                sp = worse(sp, interpolate(&tris, pu, pv) - y);
                sb = worse(sb, base_eval(&base, pu, pv, centre, &mut s) - y);
            }
        }
        survey_proxy = survey_proxy.max(sp);
        survey_base = survey_base.max(sb);
        rows.push((leaf, sp, sb));
    }
    rows.sort_by(|a, b| b.0.dev.total_cmp(&a.0.dev));
    let mut worst = String::from("rank,x_m,z_m,size_m,dev_vs_relief_m,dev_proxy_vs_survey_m,dev_original_vs_survey_m\n");
    for (rank, (leaf, sp, sb)) in rows.iter().take(64).enumerate() {
        let x = (leaf.bx as f32 + leaf.n as f32 * 0.5) * 64. - SPAN;
        let z = (leaf.bz as f32 + leaf.n as f32 * 0.5) * 64. - SPAN;
        writeln!(worst, "{},{x},{z},{},{:.4},{sp:.4},{sb:.4}", rank + 1, leaf.n * 64, leaf.dev).unwrap();
    }
    std::fs::write(out.join("worst.csv"), worst).map_err(io)?;
    let pgm = |name: &str, f: &dyn Fn(usize) -> u8| -> Result<(), String> {
        let mut bytes = format!("P5\n{W} {W}\n255\n").into_bytes();
        bytes.extend((0..W * W).map(f));
        std::fs::write(out.join(name), bytes).map_err(io)
    };
    pgm("levels.pgm", &|k| p.lvl[k].saturating_mul(85))?;
    pgm("reasons.pgm", &|k| match p.reason[k] {
        FREE => 255,
        SHORE => 0,
        STEEP => 90,
        CREST => 170,
        _ => 40,
    })?;
    pgm("fine.pgm", &|k| if fine[k] { 255 } else { 0 })?;
    let (open_base_n, open_base) = open_edges(original);
    let (open_proxy_n, open_proxy) = open_edges(&p.soup);
    let mut tally = [0usize; 5];
    for &r in &p.reason {
        tally[(r as usize).min(4)] += 1;
    }
    let tan = |sun: glam::Vec3| sun.y / (1. - sun.y * sun.y).max(1e-9).sqrt();
    let day = tan(crate::period::TimeOfDay::Day.sun());
    let dusk = tan(crate::period::TimeOfDay::Dusk.sun());
    let mut summary = String::from("key,value\n");
    for (k, v) in [
        ("tol_m", cfg.tol.to_string()),
        ("slope", cfg.slope.to_string()),
        ("crest_m", cfg.crest.to_string()),
        ("shore_m", cfg.shore.to_string()),
        ("block_m", cfg.block().to_string()),
        ("original_triangles", p.baseline.to_string()),
        ("proxy_triangles", (p.soup.len() / 3).to_string()),
        ("proxy_over_original", format!("{:.4}", (p.soup.len() / 3) as f64 / p.baseline as f64)),
        ("leaves_64", p.counts[0].to_string()),
        ("leaves_128", p.counts[1].to_string()),
        ("leaves_256", p.counts[2].to_string()),
        ("leaves_512", p.counts[3].to_string()),
        ("changed_leaves", p.leaves.len().to_string()),
        ("cells_free", tally[0].to_string()),
        ("cells_shore", tally[1].to_string()),
        ("cells_steep", tally[2].to_string()),
        ("cells_crest", tally[3].to_string()),
        ("max_dev_vs_relief_m", format!("{:.4}", p.max_dev)),
        ("max_dev_proxy_vs_survey_m", format!("{survey_proxy:.4}")),
        ("max_dev_original_vs_survey_same_leaves_m", format!("{survey_base:.4}")),
        ("shadow_shift_bound_day_m", format!("{:.3}", p.max_dev / day)),
        ("shadow_shift_bound_dusk_m", format!("{:.3}", p.max_dev / dusk)),
        ("rounds", p.rounds.to_string()),
        ("build_ms", p.millis.to_string()),
        ("open_edges_original", open_base_n.to_string()),
        ("open_length_original_m", format!("{open_base:.3}")),
        ("open_edges_proxy", open_proxy_n.to_string()),
        ("open_length_proxy_m", format!("{open_proxy:.3}")),
    ] {
        writeln!(summary, "{k},{v}").unwrap();
    }
    std::fs::write(out.join("summary.csv"), summary).map_err(io)?;
    Ok((open_base, open_proxy))
}

/// Edges used by exactly one triangle, excluding edges on the map border.
/// Cracks and T-junctions add such edges; the seabed cut is shared with the
/// original. Vertices of both soups lie on the 16 m node lattice.
#[cfg(all(test, target_os = "macos"))]
fn open_edges(soup: &[[f32; 3]]) -> (usize, f64) {
    let id = |p: &[f32; 3]| -> u64 {
        let u = ((p[0] + SPAN) / 16.).round() as u64;
        let v = ((p[2] + SPAN) / 16.).round() as u64;
        v * NODES as u64 + u
    };
    let mut edges: HashMap<(u64, u64), u32> = HashMap::with_capacity(soup.len() * 2);
    for t in soup.chunks_exact(3) {
        for (a, b) in [(0, 1), (1, 2), (2, 0)] {
            let (x, y) = (id(&t[a]), id(&t[b]));
            *edges.entry((x.min(y), x.max(y))).or_default() += 1;
        }
    }
    let last = NODES as u64 - 1;
    let border = |i: u64| {
        let (u, v) = (i % NODES as u64, i / NODES as u64);
        u == 0 || v == 0 || u == last || v == last
    };
    let (mut n, mut len) = (0usize, 0f64);
    for (&(a, b), &c) in &edges {
        if c != 1 || (border(a) && border(b)) {
            continue;
        }
        let du = (a % NODES as u64) as f64 - (b % NODES as u64) as f64;
        let dv = (a / NODES as u64) as f64 - (b / NODES as u64) as f64;
        n += 1;
        len += (du * du + dv * dv).sqrt() * 16.;
    }
    (n, len)
}
