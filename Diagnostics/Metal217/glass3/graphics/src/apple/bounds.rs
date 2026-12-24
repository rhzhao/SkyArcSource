//! BOUND · conservative "city segment is empty" table for the 02 glass bypass.
//!
//! Insert as a child module of `trace.rs` (`mod bounds;`). The parent builds
//! the table from the SAME packed triangle soup that `TraceBuilder::finish_fleet`
//! hands to `Rays::build_buffer` (every 3 points = 1 triangle, whole city incl.
//! off-screen objects), and publishes / rebuilds it together with that city
//! acceleration structure. A table that does not belong to the live city AS
//! snapshot must not be bound.
//!
//! Layout (u32 words, little endian, f32 stored as bits):
//!   header[16]: 0 magic 'BND1', 1 state (1 valid / 0 disabled), 2 ncx, 3 ncz,
//!     4 origin x, 5 origin z, 6 fine cell size f (power of two, metres),
//!     7 R (fine cells per coarse edge), 8 coarse word offset, 9 fine word
//!     offset, 10 stored blocks, 11 XZ pad g, 12 triangles, 13 global ymin,
//!     14 global ymax, 15 format version.
//!   coarse[ncx*ncz] x 4: block index (u32::MAX empty), ymin, ymax, 0.
//!   fine[blocks*R*R] x 8: n.x, n.y, n.z, lo, hi, ymin, ymax, 0.
//! A fine record bounds every triangle part whose XZ lies inside the cell
//! rectangle grown by `g`: y in [ymin, ymax] and dot(n, p - c) in [lo, hi],
//! c = (cell centre x, 0, cell centre z). n is the triangle normal (rounded to
//! f32, used exactly) that gives the thinnest slab, so a ray leaving a flat
//! facade is separated from its own wall. Bounds are computed in f64 from
//! the exact f32 inputs and rounded outward. A degenerate cell stores n = 0,
//! [-1, 1] (never separates). The GPU adds its own float / hardware margin.
//!
//! Failure is never an error: any unsupported input yields a disabled table
//! (state 0) and `city_empty` then always answers "unknown" (false).

use metal::*;

pub(super) const TABLE_MAGIC: u32 = 0x3144_4E42; // "BND1"
pub(super) const TABLE_VERSION: u32 = 1;
const HEADER_WORDS: usize = 16;
const COARSE_WORDS: usize = 4;
const FINE_WORDS: usize = 8;
/// Fine cells per coarse edge.
const RES: usize = 16;
const EMPTY: u32 = u32::MAX;
/// XZ growth of every cell when collecting geometry. The shader samples
/// cells grown by 0.4 g, the rest absorbs DDA rounding and edge tolerance.
const PAD: f64 = 0.05;
/// Outward margin on stored bounds (f64 clipping / rounding slack).
const CPU_MARGIN: f64 = 0.002;
/// Total table bytes. The coarsest fine size that fits is not taken: the
/// finest one that fits is.
const BUDGET_BYTES: usize = 96 << 20;
const FINE_SIZES: [f64; 4] = [2.0, 4.0, 8.0, 16.0];
const MAX_CANDIDATES: usize = 8;
const MAX_DISTINCT: usize = 32;
/// Index slack for binning so that boundary-touching cells are kept.
const INDEX_EPS: f64 = 1e-7;
/// Any coordinate beyond this disables the table (f32 grid exactness).
const COORD_LIMIT: f64 = 1.0e6;

/// Builds the table and uploads it as a Shared buffer.
pub(super) fn build(d: &DeviceRef, points: &[[f32; 3]]) -> Buffer {
    let words = table(points);
    d.new_buffer_with_data(
        words.as_ptr().cast::<std::ffi::c_void>(),
        (words.len() * std::mem::size_of::<u32>()) as u64,
        MTLResourceOptions::StorageModeShared,
    )
}

/// CPU-only table construction (testable without a device).
pub(super) fn table(points: &[[f32; 3]]) -> Vec<u32> {
    plan(points).map_or_else(disabled, |p| assemble(points, &p))
}

fn disabled() -> Vec<u32> {
    let mut w = vec![0u32; HEADER_WORDS];
    w[0] = TABLE_MAGIC;
    w[1] = 0;
    w[15] = TABLE_VERSION;
    w
}

struct Plan {
    fine: f64,
    coarse: f64,
    org: [f64; 2],
    n: [usize; 2],
}

fn p64(p: [f32; 3]) -> [f64; 3] {
    [p[0] as f64, p[1] as f64, p[2] as f64]
}

/// Inclusive coarse/fine index range of the [lo, hi] interval grown by PAD.
fn span(lo: f64, hi: f64, org: f64, size: f64) -> (i64, i64) {
    let a = ((lo - PAD - org) / size - INDEX_EPS).floor() as i64;
    let b = ((hi + PAD - org) / size + INDEX_EPS).floor() as i64;
    (a, b)
}

fn tri_box(points: &[[f32; 3]], t: usize) -> [f64; 4] {
    let mut b = [f64::MAX, f64::MIN, f64::MAX, f64::MIN];
    for p in &points[3 * t..3 * t + 3] {
        b[0] = b[0].min(p[0] as f64);
        b[1] = b[1].max(p[0] as f64);
        b[2] = b[2].min(p[2] as f64);
        b[3] = b[3].max(p[2] as f64);
    }
    b
}

fn plan(points: &[[f32; 3]]) -> Option<Plan> {
    if points.len() < 3 || points.len() % 3 != 0 || points.len() / 3 > u32::MAX as usize {
        return None;
    }
    let mut lo = [f64::MAX; 3];
    let mut hi = [f64::MIN; 3];
    for p in points {
        for k in 0..3 {
            let v = p[k] as f64;
            if !v.is_finite() || v.abs() > COORD_LIMIT {
                return None;
            }
            lo[k] = lo[k].min(v);
            hi[k] = hi[k].max(v);
        }
    }
    let tris = points.len() / 3;
    for &fine in &FINE_SIZES {
        let coarse = fine * RES as f64;
        let org = [
            ((lo[0] - PAD) / coarse).floor() * coarse - coarse,
            ((lo[2] - PAD) / coarse).floor() * coarse - coarse,
        ];
        let n = [
            ((hi[0] + PAD - org[0]) / coarse).floor() as usize + 2,
            ((hi[2] + PAD - org[1]) / coarse).floor() as usize + 2,
        ];
        let cells = n[0].checked_mul(n[1])?;
        // Exact f32 cell corners/centres need |x| < f * 2^23.
        let reach = org[0].abs().max(org[1].abs()) + coarse * n[0].max(n[1]) as f64;
        if cells > (1 << 24) || reach >= fine * (1u64 << 23) as f64 {
            continue;
        }
        let mut used = vec![false; cells];
        for t in 0..tris {
            let b = tri_box(points, t);
            let (x0, x1) = span(b[0], b[1], org[0], coarse);
            let (z0, z1) = span(b[2], b[3], org[1], coarse);
            for z in z0.max(0)..=z1.min(n[1] as i64 - 1) {
                for x in x0.max(0)..=x1.min(n[0] as i64 - 1) {
                    used[z as usize * n[0] + x as usize] = true;
                }
            }
        }
        let blocks = used.iter().filter(|&&u| u).count();
        let bytes = 4 * (HEADER_WORDS + cells * COARSE_WORDS + blocks * RES * RES * FINE_WORDS);
        if bytes <= BUDGET_BYTES {
            return Some(Plan { fine, coarse, org, n });
        }
    }
    None
}

fn assemble(points: &[[f32; 3]], p: &Plan) -> Vec<u32> {
    let tris = points.len() / 3;
    let cells = p.n[0] * p.n[1];
    // CSR: triangle ids per coarse cell (bounding-box superset).
    let mut count = vec![0u32; cells + 1];
    let each = |t: usize, f: &mut dyn FnMut(usize)| {
        let b = tri_box(points, t);
        let (x0, x1) = span(b[0], b[1], p.org[0], p.coarse);
        let (z0, z1) = span(b[2], b[3], p.org[1], p.coarse);
        for z in z0.max(0)..=z1.min(p.n[1] as i64 - 1) {
            for x in x0.max(0)..=x1.min(p.n[0] as i64 - 1) {
                f(z as usize * p.n[0] + x as usize);
            }
        }
    };
    let mut total = 0usize;
    for t in 0..tris {
        each(t, &mut |c| {
            count[c + 1] += 1;
            total += 1;
        });
    }
    if total > u32::MAX as usize {
        return disabled();
    }
    for c in 0..cells {
        count[c + 1] += count[c];
    }
    let mut fill = count.clone();
    let mut refs = vec![0u32; total];
    for t in 0..tris {
        each(t, &mut |c| {
            refs[fill[c] as usize] = t as u32;
            fill[c] += 1;
        });
    }
    drop(fill);
    let occupied: Vec<usize> = (0..cells).filter(|&c| count[c + 1] > count[c]).collect();

    // Per occupied coarse cell: RES x RES fine records, in parallel.
    let threads = std::thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(4)
        .clamp(1, 8);
    let mut done: Vec<Option<Vec<[u32; FINE_WORDS]>>> = vec![None; occupied.len()];
    std::thread::scope(|s| {
        let jobs: Vec<_> = (0..threads)
            .map(|k| {
                let (occupied, count, refs) = (&occupied, &count, &refs);
                s.spawn(move || {
                    let mut out = Vec::new();
                    for i in (k..occupied.len()).step_by(threads) {
                        let c = occupied[i];
                        let x0 = p.org[0] + (c % p.n[0]) as f64 * p.coarse;
                        let z0 = p.org[1] + (c / p.n[0]) as f64 * p.coarse;
                        let list = &refs[count[c] as usize..count[c + 1] as usize];
                        out.push((i, block(points, list, x0, z0, p.fine)));
                    }
                    out
                })
            })
            .collect();
        for j in jobs {
            for (i, recs) in j.join().expect("bounds worker") {
                done[i] = Some(recs);
            }
        }
    });

    let mut coarse = vec![[EMPTY, f32::MAX.to_bits(), (-f32::MAX).to_bits(), 0]; cells];
    let mut fine: Vec<u32> = Vec::new();
    let mut stored = 0u32;
    let (mut gy0, mut gy1) = (f32::MAX, -f32::MAX);
    for (i, recs) in done.into_iter().enumerate() {
        let recs = recs.expect("bounds block");
        let (mut y0, mut y1) = (f32::MAX, -f32::MAX);
        for r in &recs {
            let (a, b) = (f32::from_bits(r[5]), f32::from_bits(r[6]));
            if a <= b {
                y0 = y0.min(a);
                y1 = y1.max(b);
            }
        }
        if y0 > y1 {
            continue; // bounding-box false positive: no geometry in block
        }
        coarse[occupied[i]] = [stored, y0.to_bits(), y1.to_bits(), 0];
        stored += 1;
        gy0 = gy0.min(y0);
        gy1 = gy1.max(y1);
        for r in &recs {
            fine.extend_from_slice(r);
        }
    }
    let coarse_off = HEADER_WORDS;
    let fine_off = coarse_off + cells * COARSE_WORDS;
    let mut w = Vec::with_capacity(fine_off + fine.len());
    w.extend_from_slice(&[
        TABLE_MAGIC,
        1,
        p.n[0] as u32,
        p.n[1] as u32,
        (p.org[0] as f32).to_bits(),
        (p.org[1] as f32).to_bits(),
        (p.fine as f32).to_bits(),
        RES as u32,
        coarse_off as u32,
        fine_off as u32,
        stored,
        (PAD as f32).to_bits(),
        tris as u32,
        gy0.to_bits(),
        gy1.to_bits(),
        TABLE_VERSION,
    ]);
    for c in &coarse {
        w.extend_from_slice(c);
    }
    w.extend_from_slice(&fine);
    debug_assert_eq!(w.len(), fine_off + stored as usize * RES * RES * FINE_WORDS);
    w
}

fn sub(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

/// Sutherland-Hodgman clip of a triangle to x in [r0, r1], z in [r2, r3].
/// Closed half-planes: touching geometry is kept.
fn clip(tri: [[f64; 3]; 3], r: [f64; 4]) -> ([[f64; 3]; 10], usize) {
    let mut a = [[0.0; 3]; 10];
    a[..3].copy_from_slice(&tri);
    let mut n = 3;
    for k in 0..4 {
        let (axis, bound, ge) = match k {
            0 => (0, r[0], true),
            1 => (0, r[1], false),
            2 => (2, r[2], true),
            _ => (2, r[3], false),
        };
        let inside = |q: &[f64; 3]| if ge { q[axis] >= bound } else { q[axis] <= bound };
        let mut b = [[0.0; 3]; 10];
        let mut m = 0;
        for i in 0..n {
            let cur = a[i];
            let prev = a[(i + n - 1) % n];
            let (ci, pi) = (inside(&cur), inside(&prev));
            if ci != pi {
                let t = (bound - prev[axis]) / (cur[axis] - prev[axis]);
                let mut q = [
                    prev[0] + t * (cur[0] - prev[0]),
                    prev[1] + t * (cur[1] - prev[1]),
                    prev[2] + t * (cur[2] - prev[2]),
                ];
                q[axis] = bound;
                b[m] = q;
                m += 1;
            }
            if ci {
                b[m] = cur;
                m += 1;
            }
        }
        a = b;
        n = m;
        if n == 0 {
            break;
        }
    }
    (a, n)
}

fn f32_down(x: f64) -> f32 {
    let y = x as f32;
    if (y as f64) <= x {
        y
    } else if y == 0.0 {
        -f32::from_bits(1)
    } else if y > 0.0 {
        f32::from_bits(y.to_bits() - 1)
    } else {
        f32::from_bits(y.to_bits() + 1)
    }
}
fn f32_up(x: f64) -> f32 {
    -f32_down(-x)
}

fn empty_record() -> [u32; FINE_WORDS] {
    [
        0,
        0,
        0,
        1f32.to_bits(),
        (-1f32).to_bits(),
        f32::MAX.to_bits(),
        (-f32::MAX).to_bits(),
        0,
    ]
}

/// Fine records of one coarse block with corner (x0, z0).
fn block(points: &[[f32; 3]], list: &[u32], x0: f64, z0: f64, f: f64) -> Vec<[u32; FINE_WORDS]> {
    let mut verts: Vec<Vec<[f64; 3]>> = vec![Vec::new(); RES * RES];
    let mut cands: Vec<Vec<([f64; 3], f64)>> = vec![Vec::new(); RES * RES];
    for &t in list {
        let t = t as usize;
        let tri = [p64(points[3 * t]), p64(points[3 * t + 1]), p64(points[3 * t + 2])];
        let b = tri_box(points, t);
        let (ix0, ix1) = span(b[0], b[1], x0, f);
        let (iz0, iz1) = span(b[2], b[3], z0, f);
        let nrm = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0]));
        let len = dot(nrm, nrm).sqrt();
        let unit = (len > 0.0 && len.is_finite()).then(|| [nrm[0] / len, nrm[1] / len, nrm[2] / len]);
        for iz in iz0.max(0)..=iz1.min(RES as i64 - 1) {
            for ix in ix0.max(0)..=ix1.min(RES as i64 - 1) {
                let cx = x0 + ix as f64 * f;
                let cz = z0 + iz as f64 * f;
                let (poly, n) = clip(tri, [cx - PAD, cx + f + PAD, cz - PAD, cz + f + PAD]);
                if n == 0 {
                    continue;
                }
                let cell = iz as usize * RES + ix as usize;
                verts[cell].extend_from_slice(&poly[..n]);
                if let Some(u) = unit {
                    let mut s = [0.0; 3];
                    for i in 1..n.saturating_sub(1) {
                        let c = cross(sub(poly[i], poly[0]), sub(poly[i + 1], poly[0]));
                        s = [s[0] + c[0], s[1] + c[1], s[2] + c[2]];
                    }
                    let area = 0.5 * dot(s, s).sqrt();
                    cands[cell].push((u, area));
                }
            }
        }
    }
    (0..RES * RES)
        .map(|cell| {
            let v = &verts[cell];
            if v.is_empty() {
                return empty_record();
            }
            let c = [
                x0 + ((cell % RES) as f64 + 0.5) * f,
                0.0,
                z0 + ((cell / RES) as f64 + 0.5) * f,
            ];
            record(v, &mut cands[cell], c)
        })
        .collect()
}

fn record(v: &[[f64; 3]], cands: &mut [([f64; 3], f64)], c: [f64; 3]) -> [u32; FINE_WORDS] {
    let (mut y0, mut y1) = (f64::MAX, f64::MIN);
    for q in v {
        y0 = y0.min(q[1]);
        y1 = y1.max(q[1]);
    }
    cands.sort_by(|a, b| b.1.total_cmp(&a.1));
    let mut distinct: Vec<([f64; 3], f64)> = Vec::new();
    for &(u, a) in cands.iter() {
        if let Some(d) = distinct.iter_mut().find(|d| dot(d.0, u).abs() > 0.9999) {
            d.1 += a;
        } else if distinct.len() < MAX_DISTINCT {
            distinct.push((u, a));
        }
    }
    distinct.sort_by(|a, b| b.1.total_cmp(&a.1));
    // Thinnest slab among the strongest normals, using the stored f32 n.
    let mut best: Option<([f32; 3], f64, f64)> = None;
    for &(u, _) in distinct.iter().take(MAX_CANDIDATES) {
        let n32 = [u[0] as f32, u[1] as f32, u[2] as f32];
        let n = p64(n32);
        let (mut lo, mut hi) = (f64::MAX, f64::MIN);
        for q in v {
            let s = dot(n, sub(*q, c));
            lo = lo.min(s);
            hi = hi.max(s);
        }
        if best.map_or(true, |b| hi - lo < b.2 - b.1) {
            best = Some((n32, lo, hi));
        }
    }
    let (n, lo, hi) = match best {
        Some((n, lo, hi)) => (n, f32_down(lo - CPU_MARGIN), f32_up(hi + CPU_MARGIN)),
        None => ([0.0; 3], -1.0, 1.0),
    };
    [
        n[0].to_bits(),
        n[1].to_bits(),
        n[2].to_bits(),
        lo.to_bits(),
        hi.to_bits(),
        f32_down(y0 - CPU_MARGIN).to_bits(),
        f32_up(y1 + CPU_MARGIN).to_bits(),
        0,
    ]
}

// ---------------------------------------------------------------------------
// CPU reference of bounds.metal `city_empty` (same algorithm, IEEE f32
// without fast-math). Diagnostics and tests only; the GPU is authoritative
// for timing, this mirror for logic. Keep both in step.

const G_FRACTION: f32 = 0.4;
const M_ABS: f32 = 0.02;
const M_REL: f32 = 1.0e-6;
const MAX_STEPS: u32 = 2048;
const BIG: f32 = 1.0e30;

fn fw(t: &[u32], i: usize) -> f32 {
    f32::from_bits(t[i])
}

fn axis(o: f32, d: f32, a: f32, b: f32) -> (f32, f32) {
    if d == 0.0 {
        if o >= a && o <= b {
            (-BIG, BIG)
        } else {
            (BIG, -BIG)
        }
    } else {
        let (t1, t2) = ((a - o) / d, (b - o) / d);
        (t1.min(t2), t1.max(t2))
    }
}

#[allow(clippy::too_many_arguments)]
fn rect(o: [f32; 3], d: [f32; 3], x0: f32, x1: f32, z0: f32, z1: f32, lo: f32, hi: f32) -> (f32, f32) {
    let a = axis(o[0], d[0], x0, x1);
    let b = axis(o[2], d[2], z0, z1);
    (a.0.max(b.0).max(lo), a.1.min(b.1).min(hi))
}

fn overlap(va: f32, vb: f32, lo: f32, hi: f32, m: f32) -> bool {
    va.max(vb) >= lo - m && va.min(vb) <= hi + m
}

fn dot32(a: [f32; 3], b: [f32; 3]) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

fn sign(x: f32) -> i32 {
    if x > 0.0 {
        1
    } else if x < 0.0 {
        -1
    } else {
        0
    }
}

#[allow(clippy::too_many_arguments)]
fn fine_clear(
    t: &[u32],
    o: [f32; 3],
    d: [f32; 3],
    (a, b): (f32, f32),
    (tlo, thi): (f32, f32),
    (x0, z0, f, res): (f32, f32, f32, i32),
    base: usize,
    m: f32,
    g2: f32,
    steps: &mut u32,
) -> bool {
    let p = [o[0] + d[0] * a, o[2] + d[2] * a];
    let mut fx = ((p[0] - x0) / f).floor().clamp(0.0, (res - 1) as f32) as i32;
    let mut fz = ((p[1] - z0) / f).floor().clamp(0.0, (res - 1) as f32) as i32;
    let (sx, sz) = (sign(d[0]), sign(d[2]));
    loop {
        *steps += 1;
        if *steps > MAX_STEPS {
            return false;
        }
        let cx0 = x0 + fx as f32 * f;
        let cz0 = z0 + fz as f32 * f;
        let iv = rect(o, d, cx0 - g2, cx0 + f + g2, cz0 - g2, cz0 + f + g2, tlo, thi);
        if iv.0 <= iv.1 {
            let r = base + (fz as usize * res as usize + fx as usize) * FINE_WORDS;
            let (ya, yb) = (o[1] + iv.0 * d[1], o[1] + iv.1 * d[1]);
            if overlap(ya, yb, fw(t, r + 5), fw(t, r + 6), m) {
                let n = [fw(t, r), fw(t, r + 1), fw(t, r + 2)];
                let oc = [o[0] - (cx0 + 0.5 * f), o[1], o[2] - (cz0 + 0.5 * f)];
                let (s0, sd) = (dot32(n, oc), dot32(n, d));
                if overlap(s0 + iv.0 * sd, s0 + iv.1 * sd, fw(t, r + 3), fw(t, r + 4), m) {
                    return false;
                }
            }
        }
        let tx = match sx {
            1 => (cx0 + f - o[0]) / d[0],
            -1 => (cx0 - o[0]) / d[0],
            _ => BIG,
        };
        let tz = match sz {
            1 => (cz0 + f - o[2]) / d[2],
            -1 => (cz0 - o[2]) / d[2],
            _ => BIG,
        };
        if tx.min(tz) > b {
            return true;
        }
        if tx <= tz {
            fx += sx;
        } else {
            fz += sz;
        }
        if fx < 0 || fx >= res || fz < 0 || fz >= res {
            return true;
        }
    }
}

/// True only if no city triangle can be hit on [0.11, max(cap, 0.111)].
#[allow(dead_code)]
pub(super) fn city_empty_ref(t: &[u32], start: [f32; 3], dir: [f32; 3], cap: f32) -> bool {
    if t.len() < HEADER_WORDS || t[0] != TABLE_MAGIC || t[1] != 1 || t[15] != TABLE_VERSION {
        return false;
    }
    if !start.iter().chain(dir.iter()).all(|v| v.is_finite()) || !cap.is_finite() {
        return false;
    }
    let o = start;
    let d = dir.map(|v| if v.abs() < 1e-20 { 0.0 } else { v });
    let dm = d[0].abs().max(d[1].abs()).max(d[2].abs());
    let om = o[0].abs().max(o[1].abs()).max(o[2].abs());
    let pad = fw(t, 11);
    if !(dm > 0.0) || dm > 1e18 || om > 1e7 || cap > 1e8 || !(pad >= 0.01) {
        return false;
    }
    let g2 = G_FRACTION * pad;
    let len = dot32(d, d).sqrt();
    let tmax = cap.max(0.111);
    let m = M_ABS + M_REL * (om + tmax * len);
    let tm = m / len;
    let (tlo, thi) = (0.11 - tm, tmax + tm);
    if !overlap(o[1] + tlo * d[1], o[1] + thi * d[1], fw(t, 13), fw(t, 14), m) {
        return true;
    }
    let (ncx, ncz) = (t[2] as i32, t[3] as i32);
    let (ox, oz, f, res) = (fw(t, 4), fw(t, 5), fw(t, 6), t[7] as i32);
    let (coff, foff) = (t[8] as usize, t[9] as usize);
    let c = f * res as f32;
    let g = rect(o, d, ox - g2, ox + ncx as f32 * c + g2, oz - g2, oz + ncz as f32 * c + g2, tlo, thi);
    if g.0 > g.1 {
        return true;
    }
    let p = [o[0] + d[0] * g.0, o[2] + d[2] * g.0];
    let mut cx = ((p[0] - ox) / c).floor().clamp(0.0, (ncx - 1) as f32) as i32;
    let mut cz = ((p[1] - oz) / c).floor().clamp(0.0, (ncz - 1) as f32) as i32;
    let (sx, sz) = (sign(d[0]), sign(d[2]));
    let mut steps = 0u32;
    loop {
        steps += 1;
        if steps > MAX_STEPS {
            return false;
        }
        let x0 = ox + cx as f32 * c;
        let z0 = oz + cz as f32 * c;
        let iv = rect(o, d, x0 - g2, x0 + c + g2, z0 - g2, z0 + c + g2, tlo, thi);
        if iv.0 <= iv.1 {
            let ci = coff + (cz as usize * ncx as usize + cx as usize) * COARSE_WORDS;
            let blk = t[ci];
            if blk != EMPTY
                && overlap(o[1] + iv.0 * d[1], o[1] + iv.1 * d[1], fw(t, ci + 1), fw(t, ci + 2), m)
            {
                let base = foff + blk as usize * (res * res) as usize * FINE_WORDS;
                if !fine_clear(t, o, d, iv, (tlo, thi), (x0, z0, f, res), base, m, g2, &mut steps) {
                    return false;
                }
            }
        }
        let tx = match sx {
            1 => (x0 + c - o[0]) / d[0],
            -1 => (x0 - o[0]) / d[0],
            _ => BIG,
        };
        let tz = match sz {
            1 => (z0 + c - o[2]) / d[2],
            -1 => (z0 - o[2]) / d[2],
            _ => BIG,
        };
        if tx.min(tz) > thi {
            return true;
        }
        if tx <= tz {
            cx += sx;
        } else {
            cz += sz;
        }
        if cx < 0 || cx >= ncx || cz < 0 || cz >= ncz {
            return true;
        }
    }
}

#[cfg(test)]
mod tests {
    //! Adversarial CPU checks: any segment that an inflated exact test says
    //! may touch a triangle must never be reported empty.
    use super::*;

    struct Rng(u64);
    impl Rng {
        fn next(&mut self) -> f64 {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            (self.0 >> 11) as f64 / (1u64 << 53) as f64
        }
        fn range(&mut self, a: f64, b: f64) -> f64 {
            a + (b - a) * self.next()
        }
    }

    /// Inflated Moller-Trumbore in f64: true when the segment passes within
    /// a tiny tolerance of a triangle (superset of a hardware hit).
    fn may_hit(points: &[[f32; 3]], o: [f32; 3], d: [f32; 3], cap: f32) -> bool {
        let (o, d) = (p64(o), p64(d));
        let lo = 0.11 - 1e-4;
        let hi = (cap as f64).max(0.111) + 1e-4;
        let eps = 1e-6;
        points.chunks_exact(3).any(|t| {
            let (a, b, c) = (p64(t[0]), p64(t[1]), p64(t[2]));
            let (e1, e2) = (sub(b, a), sub(c, a));
            let pv = cross(d, e2);
            let det = dot(e1, pv);
            let scale = dot(e1, e1).sqrt() * dot(e2, e2).sqrt() * dot(d, d).sqrt();
            if det.abs() <= 1e-12 * scale.max(1e-30) {
                // Parallel / degenerate: test the edges as thin segments.
                return [(a, b), (b, c), (c, a)].iter().any(|&(p, q)| {
                    segment_distance(o, d, lo, hi, p, q) < 1e-3
                });
            }
            let inv = 1.0 / det;
            let s = sub(o, a);
            let u = dot(s, pv) * inv;
            let qv = cross(s, e1);
            let v = dot(d, qv) * inv;
            let tt = dot(e2, qv) * inv;
            u >= -eps && v >= -eps && u + v <= 1.0 + eps && tt >= lo && tt <= hi
        })
    }

    fn segment_distance(o: [f64; 3], d: [f64; 3], lo: f64, hi: f64, p: [f64; 3], q: [f64; 3]) -> f64 {
        let mut best = f64::MAX;
        for i in 0..=64 {
            let s = i as f64 / 64.0;
            let x = [p[0] + s * (q[0] - p[0]), p[1] + s * (q[1] - p[1]), p[2] + s * (q[2] - p[2])];
            let w = sub(x, o);
            let t = (dot(w, d) / dot(d, d)).clamp(lo, hi);
            let y = sub(x, [o[0] + t * d[0], o[1] + t * d[1], o[2] + t * d[2]]);
            best = best.min(dot(y, y).sqrt());
        }
        best
    }

    fn quad(out: &mut Vec<[f32; 3]>, a: [f64; 3], b: [f64; 3], c: [f64; 3], d: [f64; 3]) {
        for p in [a, b, c, a, c, d] {
            out.push([p[0] as f32, p[1] as f32, p[2] as f32]);
        }
    }

    /// Box rotated by `yaw` around its base centre.
    fn tower(out: &mut Vec<[f32; 3]>, cx: f64, cz: f64, w: f64, l: f64, y0: f64, h: f64, yaw: f64) {
        let (s, c) = yaw.sin_cos();
        let at = |x: f64, z: f64, y: f64| [cx + c * x - s * z, y, cz + s * x + c * z];
        let (hw, hl) = (w / 2.0, l / 2.0);
        let corners = [(-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl)];
        for i in 0..4 {
            let (p, q) = (corners[i], corners[(i + 1) % 4]);
            quad(out, at(p.0, p.1, y0), at(q.0, q.1, y0), at(q.0, q.1, y0 + h), at(p.0, p.1, y0 + h));
        }
        let top: Vec<_> = corners.iter().map(|p| at(p.0, p.1, y0 + h)).collect();
        quad(out, top[0], top[1], top[2], top[3]);
    }

    fn city(rng: &mut Rng) -> Vec<[f32; 3]> {
        let mut pts = Vec::new();
        for _ in 0..40 {
            let yaw = if rng.next() < 0.5 { 0.0 } else { rng.range(0.0, 6.3) };
            tower(
                &mut pts,
                rng.range(1000.0, 1400.0),
                rng.range(-3000.0, -2600.0),
                rng.range(6.0, 40.0),
                rng.range(6.0, 40.0),
                rng.range(-2.0, 3.0),
                rng.range(8.0, 160.0),
                yaw,
            );
        }
        // Grid-aligned wall exactly on fine / coarse boundaries.
        quad(&mut pts, [1024.0, 0.0, -2816.0], [1088.0, 0.0, -2816.0], [1088.0, 50.0, -2816.0], [1024.0, 50.0, -2816.0]);
        // Thin sliver and degenerate triangles.
        pts.extend_from_slice(&[[1100.0, 5.0, -2700.0], [1300.0, 5.001, -2700.0], [1300.0, 5.0, -2700.0005]]);
        pts.extend_from_slice(&[[1150.0, 9.0, -2750.0], [1150.0, 9.0, -2750.0], [1170.0, 12.0, -2740.0]]);
        // A huge flat plate high above everything.
        pts.extend_from_slice(&[[900.0, 300.0, -3100.0], [1500.0, 300.0, -3100.0], [1200.0, 300.0, -2500.0]]);
        pts
    }

    fn facade_ray(pts: &[[f32; 3]], rng: &mut Rng) -> ([f32; 3], [f32; 3], f32) {
        // Point on a random triangle, pushed 0.11 m along the face normal, and
        // a direction in the open half-space (reflection-like).
        let t = (rng.next() * (pts.len() / 3) as f64) as usize % (pts.len() / 3);
        let (a, b, c) = (p64(pts[3 * t]), p64(pts[3 * t + 1]), p64(pts[3 * t + 2]));
        let n = cross(sub(b, a), sub(c, a));
        let l = dot(n, n).sqrt();
        let n = if l > 0.0 { [n[0] / l, n[1] / l, n[2] / l] } else { [0.0, 1.0, 0.0] };
        let (mut u, mut v) = (rng.next(), rng.next());
        if u + v > 1.0 {
            u = 1.0 - u;
            v = 1.0 - v;
        }
        let side = if rng.next() < 0.5 { 1.0 } else { -1.0 };
        let p = [
            a[0] + u * (b[0] - a[0]) + v * (c[0] - a[0]) + side * n[0] * 0.11,
            a[1] + u * (b[1] - a[1]) + v * (c[1] - a[1]) + side * n[1] * 0.11,
            a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2]) + side * n[2] * 0.11,
        ];
        let mut d = [rng.range(-1.0, 1.0), rng.range(-1.0, 0.6), rng.range(-1.0, 1.0)];
        if dot(d, n) * side < 0.0 {
            d = sub(d, [2.0 * dot(d, n) * n[0], 2.0 * dot(d, n) * n[1], 2.0 * dot(d, n) * n[2]]);
        }
        let l = dot(d, d).sqrt().max(1e-9);
        let cap = [0.0, 30.0, 400.0, 1100.0][(rng.next() * 4.0) as usize % 4];
        (
            [p[0] as f32, p[1] as f32, p[2] as f32],
            [(d[0] / l) as f32, (d[1] / l) as f32, (d[2] / l) as f32],
            cap,
        )
    }

    /// Aim exactly at a vertex or edge point; cap at, just short of or past it.
    fn aimed_ray(pts: &[[f32; 3]], rng: &mut Rng) -> ([f32; 3], [f32; 3], f32) {
        let n = pts.len() / 3;
        let t = (rng.next() * n as f64) as usize % n;
        let a = p64(pts[3 * t + (rng.next() * 3.0) as usize % 3]);
        let b = p64(pts[3 * t + (rng.next() * 3.0) as usize % 3]);
        let s = [0.0, 0.5, 1.0, rng.next()][(rng.next() * 4.0) as usize % 4];
        let tgt = [a[0] + s * (b[0] - a[0]), a[1] + s * (b[1] - a[1]), a[2] + s * (b[2] - a[2])];
        let mut o = [tgt[0] + rng.range(-80.0, 80.0), tgt[1] + rng.range(-20.0, 80.0), tgt[2] + rng.range(-80.0, 80.0)];
        if rng.next() < 0.2 {
            o[0] = 2.0 * (o[0] / 2.0).round(); // start on a cell boundary
        }
        let d = sub(tgt, o);
        let dist = dot(d, d).sqrt();
        let cap = match (rng.next() * 6.0) as usize % 6 {
            0 => dist,
            1 => dist * 0.999,
            2 => dist * 1.001,
            3 => dist * 3.0,
            4 => dist - 0.01,
            _ => dist + 0.01,
        };
        (o.map(|v| v as f32), d.map(|v| (v / dist) as f32), cap as f32)
    }

    #[test]
    fn never_reports_empty_when_a_triangle_is_reachable() {
        let mut rng = Rng(0x5eed_217b);
        let pts = city(&mut rng);
        let t = table(&pts);
        assert_eq!(t[1], 1, "table must be valid");
        let (mut proved, mut hits) = (0, 0);
        for i in 0..40_000 {
            let (o, d, cap) = if i % 3 == 0 {
                facade_ray(&pts, &mut rng)
            } else if i % 3 == 1 {
                aimed_ray(&pts, &mut rng)
            } else {
                // Random and axis / boundary-aligned segments.
                let mut o = [rng.range(950.0, 1450.0), rng.range(-5.0, 320.0), rng.range(-3050.0, -2550.0)];
                if i % 7 == 1 {
                    o[0] = 1024.0 + 2.0 * (rng.next() * 100.0).floor(); // fine boundary
                }
                if i % 11 == 1 {
                    o[2] = -2816.0; // coarse boundary
                }
                let mut d = [rng.range(-1.0, 1.0), rng.range(-1.0, 1.0), rng.range(-1.0, 1.0)];
                match i % 13 {
                    1 => d = [1.0, 0.0, 0.0],
                    3 => d = [0.0, -1.0, 0.0],
                    5 => d = [0.0, 0.0, -1.0],
                    7 => d = [1.0, 0.0, 1.0],
                    9 => d = [-1.0, 1e-25, 1.0], // tiny component
                    11 => d = [d[0] * 37.0, d[1] * 37.0, d[2] * 37.0], // unnormalised
                    _ => {}
                }
                let cap = [0.0, 0.05, 25.0, 300.0, 1100.0, 5000.0][(rng.next() * 6.0) as usize % 6];
                (o.map(|v| v as f32), d.map(|v| v as f32), cap)
            };
            let empty = city_empty_ref(&t, o, d, cap);
            let hit = may_hit(&pts, o, d, cap);
            hits += hit as usize;
            assert!(!(empty && hit), "false skip #{i}: o={o:?} d={d:?} cap={cap}");
            proved += empty as usize;
        }
        assert!(hits > 1000, "test must contain many reachable segments");
        assert!(proved > 100, "conservative test should still prove some segments empty");
    }

    #[test]
    fn leaves_its_own_flat_wall() {
        let mut pts = Vec::new();
        quad(&mut pts, [0.0, 0.0, 0.0], [200.0, 0.0, 0.0], [200.0, 120.0, 0.0], [0.0, 120.0, 0.0]);
        let t = table(&pts);
        // From the glass 0.11 m in front, reflected away and downwards.
        assert!(city_empty_ref(&t, [57.3, 60.0, -0.11], [0.3, -0.4, -0.866], 1100.0));
        // Grazing away from the wall is still provable; grazing into it
        // (meets z = 0 at x ~ 112) never is.
        assert!(city_empty_ref(&t, [57.3, 60.0, -0.11], [1.0, 0.0, -0.0005], 1100.0));
        assert!(!city_empty_ref(&t, [57.3, 60.0, -0.11], [1.0, 0.0, 0.002], 1100.0));
        // Back through its own wall: never empty.
        assert!(!city_empty_ref(&t, [57.3, 60.0, -0.11], [0.0, 0.0, 1.0], 5.0));
        // Hit just past the bias window, and exactly at the far cap.
        assert!(!city_empty_ref(&t, [57.3, 60.0, -0.2], [0.0, 0.0, 1.0], 0.2));
        assert!(!city_empty_ref(&t, [57.3, 60.0, -50.0], [0.0, 0.0, 1.0], 50.0));
    }

    #[test]
    fn unsupported_input_disables() {
        assert_eq!(table(&[])[1], 0);
        assert_eq!(table(&[[0.0; 3]; 4])[1], 0);
        assert_eq!(table(&[[f32::NAN, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])[1], 0);
        let off = table(&[]);
        assert!(!city_empty_ref(&off, [0.0; 3], [0.0, 1.0, 0.0], 10.0));
        let t = table(&[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]);
        assert!(!city_empty_ref(&t, [f32::NAN, 0.0, 0.0], [0.0, 1.0, 0.0], 10.0));
        assert!(!city_empty_ref(&t, [0.0; 3], [0.0; 3], 10.0));
        assert!(!city_empty_ref(&t, [0.0; 3], [0.0, 1.0, 0.0], f32::INFINITY));
    }
}
