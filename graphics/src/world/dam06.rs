//! Studio 06 Region 7: relocate the estuary-crossing carriageway (`w = 11.6 m`)
//! from its high west bridge onto the existing hydroelectric dam crest (`X = 1350`).
//!
//! Removes the old bridge deck, parapets, embankments and 7 piers between the
//! North (`s = 323.67`) and South (`s = 671.31`) splice stations, then builds a
//! continuous C1-smooth highway, concrete box girder, viaduct piers, dam-crest
//! bolsters, parapets and streetlamps across the dam.
use super::{bed, Mesh, Vertex};
use glam::{Vec2, Vec3, Vec3Swizzles};
use std::sync::OnceLock;

const ROAD_WIDTH: f32 = 11.6;
const ROAD_HALF: f32 = ROAD_WIDTH * 0.5;
const DECK_HALF: f32 = 6.7;
const PARAPET_OFFSET: f32 = 6.25;
const PARAPET_HALF: f32 = 0.34;
const PARAPET_TOP: f32 = 0.92;
const DECK_TOP_DROP: f32 = 0.08;
const DECK_DEPTH: f32 = 1.40;
const DAM_X: f32 = 1350.0;
const DAM_Z_NORTH: f32 = -2518.0;
const DAM_Z_SOUTH: f32 = -2436.0;
const DAM_DECK_Y: f32 = 28.45;

// Exact splice stations from district-runtime.bin (w = 11.6 m carriageway).
const NORTH_S: f32 = 323.67;
#[cfg(test)]
const SOUTH_S: f32 = 671.31;
const NORTH_LEFT: Vec3 = Vec3::new(1078.19, 44.66, -2588.71);
const NORTH_RIGHT: Vec3 = Vec3::new(1088.35, 44.66, -2594.31);
const SOUTH_LEFT: Vec3 = Vec3::new(1195.90, 41.92, -2271.13);
const SOUTH_RIGHT: Vec3 = Vec3::new(1207.23, 41.92, -2268.63);

const FACET: [f32; 3] = [0.6, -0.8, 0.0];
// Linearised RGB matching district.rs `(u8 / 255)^2` for structural harmony.
const GIRDER: [f32; 4] = [0.1895, 0.2289, 0.2480, 0.0]; // (111, 122, 127)
const CONCRETE: [f32; 4] = [0.5320, 0.5378, 0.5263, 0.0]; // (186, 187, 185)
const PARAPET: [f32; 4] = [0.8493, 0.8421, 0.7579, 0.0]; // (235, 234, 222)
const DAM_STONE: [f32; 4] = [0.5728, 0.5968, 0.6151, 0.0]; // (193, 197, 200)
const IRON: [f32; 4] = [0.043, 0.061, 0.071, 0.0];
const LAMP_LIT: [f32; 4] = [0.78, 0.51, 0.24, 47.0];

// Compact centerline of the removed estuary-crossing span (s = 323.67..671.31).
#[cfg(test)]
const OLD_BRIDGE: &[[f32; 2]] = &[
    [1083.27, -2591.51],
    [1097.94, -2565.37],
    [1112.61, -2539.24],
    [1126.74, -2512.81],
    [1139.63, -2485.76],
    [1150.65, -2457.90],
    [1162.20, -2430.24],
    [1174.12, -2402.75],
    [1185.53, -2375.03],
    [1195.35, -2346.73],
    [1202.12, -2317.56],
    [1204.03, -2293.68],
    [1201.57, -2269.88],
];

// Clamped cubic spline waypoints (verified clear of all buildings and plan plots).
const NORTH_WAYPOINTS: &[[f32; 2]] = &[
    [1083.27, -2591.51],
    [1126.0, -2566.0],
    [1195.0, -2582.0],
    [1285.0, -2600.0],
    [1344.0, -2576.0],
    [DAM_X, DAM_Z_NORTH],
];
const SOUTH_WAYPOINTS: &[[f32; 2]] = &[
    [DAM_X, DAM_Z_SOUTH],
    [1366.0, -2390.0],
    [1345.0, -2355.0],
    [1308.0, -2348.5],
    [1264.0, -2332.0],
    [1224.0, -2314.0],
    [1201.57, -2269.88],
];

#[derive(Clone, Copy)]
struct Station {
    pos: Vec3,
    /// Unit horizontal tangent pointing south (from north splice to south splice).
    tan: Vec2,
    /// Unit horizontal east-side normal (`+5.8` edge = `pos.xz() + right * 5.8`).
    right: Vec2,
    /// Cumulative arc-length starting from `NORTH_S`.
    s: f32,
    /// True along the straight dam-crest segment.
    on_dam: bool,
}

/// Natural/clamped 1D cubic spline evaluated via Thomas tridiagonal solve.
struct Spline1D {
    u: Vec<f32>,
    a: Vec<f32>,
    b: Vec<f32>,
    c: Vec<f32>,
    d: Vec<f32>,
}

impl Spline1D {
    fn clamped(u: &[f32], y: &[f32], dy0: f32, dy1: f32) -> Self {
        let n = u.len() - 1;
        let h: Vec<f32> = (0..n).map(|i| u[i + 1] - u[i]).collect();
        let mut diag = vec![0.0f32; n + 1];
        let mut lower = vec![0.0f32; n + 1];
        let mut upper = vec![0.0f32; n + 1];
        let mut rhs = vec![0.0f32; n + 1];

        diag[0] = 2.0 * h[0];
        upper[0] = h[0];
        rhs[0] = 3.0 * ((y[1] - y[0]) / h[0] - dy0);

        for i in 1..n {
            lower[i] = h[i - 1];
            diag[i] = 2.0 * (h[i - 1] + h[i]);
            upper[i] = h[i];
            rhs[i] = 3.0 * ((y[i + 1] - y[i]) / h[i] - (y[i] - y[i - 1]) / h[i - 1]);
        }

        lower[n] = h[n - 1];
        diag[n] = 2.0 * h[n - 1];
        rhs[n] = 3.0 * (dy1 - (y[n] - y[n - 1]) / h[n - 1]);

        for i in 1..=n {
            let m = lower[i] / diag[i - 1];
            diag[i] -= m * upper[i - 1];
            rhs[i] -= m * rhs[i - 1];
        }
        let mut c = vec![0.0f32; n + 1];
        c[n] = rhs[n] / diag[n];
        for i in (0..n).rev() {
            c[i] = (rhs[i] - upper[i] * c[i + 1]) / diag[i];
        }
        let mut b = vec![0.0f32; n];
        let mut d = vec![0.0f32; n];
        for i in 0..n {
            b[i] = (y[i + 1] - y[i]) / h[i] - h[i] * (2.0 * c[i] + c[i + 1]) / 3.0;
            d[i] = (c[i + 1] - c[i]) / (3.0 * h[i]);
        }
        Self {
            u: u.to_vec(),
            a: y[..n].to_vec(),
            b,
            c: c[..n].to_vec(),
            d,
        }
    }

    fn eval(&self, x: f32) -> (f32, f32) {
        let n = self.a.len();
        let mut i = self.u.partition_point(|&k| k <= x).saturating_sub(1);
        if i >= n {
            i = n - 1;
        }
        let dx = x - self.u[i];
        let val = self.a[i] + dx * (self.b[i] + dx * (self.c[i] + dx * self.d[i]));
        let der = self.b[i] + dx * (2.0 * self.c[i] + 3.0 * dx * self.d[i]);
        (val, der)
    }
}

pub(super) fn sample_spline_xz(
    pts: &[[f32; 2]],
    t0: Vec2,
    t1: Vec2,
    step: f32,
) -> Vec<(Vec2, Vec2, f32)> {
    let t0 = t0.normalize();
    let t1 = t1.normalize();
    let mut u = Vec::with_capacity(pts.len());
    u.push(0.0);
    for pair in pts.windows(2) {
        let a = Vec2::from(pair[0]);
        let b = Vec2::from(pair[1]);
        u.push(*u.last().unwrap() + a.distance(b));
    }
    let total = *u.last().unwrap();
    let xs: Vec<f32> = pts.iter().map(|p| p[0]).collect();
    let zs: Vec<f32> = pts.iter().map(|p| p[1]).collect();
    let sx = Spline1D::clamped(&u, &xs, t0.x, t1.x);
    let sz = Spline1D::clamped(&u, &zs, t0.y, t1.y);
    let count = (total / step).ceil().max(4.0) as usize;
    (0..=count)
        .map(|k| {
            let param = total * (k as f32 / count as f32);
            let (x, dx) = sx.eval(param);
            let (z, dz) = sz.eval(param);
            (
                Vec2::new(x, z),
                Vec2::new(dx, dz).normalize_or_zero(),
                k as f32 / count as f32,
            )
        })
        .collect()
}

fn smoothstep(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

fn build_alignment() -> Vec<Station> {
    let north_t = Vec2::new(0.484, 0.875).normalize();
    let south_t = Vec2::new(-0.216, 0.976).normalize();
    let north_raw = sample_spline_xz(NORTH_WAYPOINTS, north_t, Vec2::Y, 4.0);
    let south_raw = sample_spline_xz(SOUTH_WAYPOINTS, Vec2::Y, south_t, 4.0);

    let mut stations = Vec::with_capacity(north_raw.len() + 24 + south_raw.len());
    let mut s_acc = NORTH_S;
    let mut prev_xz: Option<Vec2> = None;

    let mut push_station = |xz: Vec2, tan: Vec2, y: f32, on_dam: bool| {
        if let Some(prev) = prev_xz {
            s_acc += prev.distance(xz);
        }
        prev_xz = Some(xz);
        // Matches district-runtime.bin: +5.8 edge lies on the east side (+T.y, -T.x).
        let right = Vec2::new(tan.y, -tan.x).normalize_or_zero();
        stations.push(Station {
            pos: Vec3::new(xz.x, y, xz.y),
            tan,
            right,
            s: s_acc,
            on_dam,
        });
    };

    let y_north = NORTH_LEFT.y;
    for &(xz, tan, t) in &north_raw {
        let mut y = y_north + (DAM_DECK_Y - y_north) * smoothstep(t);
        if t > 0.02 && t < 0.98 {
            let right = Vec2::new(tan.y, -tan.x);
            let hi = [-DECK_HALF, 0.0, DECK_HALF]
                .into_iter()
                .map(|o| {
                    let q = xz + right * o;
                    bed(q.x, q.y)
                })
                .fold(f32::NEG_INFINITY, f32::max);
            y = y.max(hi + 0.45);
        }
        push_station(xz, tan, y, false);
    }

    // Straight dam-crest span (`Z = -2518 .. -2436`, `X = 1350`, `Y = 28.45`).
    let dam_steps = 20usize;
    for k in 1..=dam_steps {
        let t = k as f32 / dam_steps as f32;
        let z = DAM_Z_NORTH + (DAM_Z_SOUTH - DAM_Z_NORTH) * t;
        push_station(Vec2::new(DAM_X, z), Vec2::Y, DAM_DECK_Y, true);
    }

    let y_south = SOUTH_LEFT.y;
    for &(xz, tan, t) in south_raw.iter().skip(1) {
        let mut y = DAM_DECK_Y + (y_south - DAM_DECK_Y) * smoothstep(t);
        if t > 0.02 && t < 0.98 {
            let right = Vec2::new(tan.y, -tan.x);
            let hi = [-DECK_HALF, 0.0, DECK_HALF]
                .into_iter()
                .map(|o| {
                    let q = xz + right * o;
                    bed(q.x, q.y)
                })
                .fold(f32::NEG_INFINITY, f32::max);
            y = y.max(hi + 0.45);
        }
        push_station(xz, tan, y, false);
    }

    // Smooth any local terrain-clamp bumps while preserving exact splice and dam heights.
    let n = stations.len();
    for _ in 0..3 {
        let prev: Vec<f32> = stations.iter().map(|st| st.pos.y).collect();
        for i in 1..n - 1 {
            if stations[i].on_dam
                || (i > 0 && stations[i - 1].on_dam)
                || (i + 1 < n && stations[i + 1].on_dam)
            {
                continue;
            }
            let avg = 0.25 * prev[i - 1] + 0.5 * prev[i] + 0.25 * prev[i + 1];
            stations[i].pos.y = avg.max(prev[i]);
        }
    }

    // Snap splice endpoint normals to the exact district-runtime.bin cross-sections
    // so road surface, box girder and parapets meet without any seam or twist.
    if let Some(first) = stations.first_mut() {
        first.pos = (NORTH_LEFT + NORTH_RIGHT) * 0.5;
        first.right = (NORTH_RIGHT - NORTH_LEFT).xz().normalize();
        first.tan = Vec2::new(-first.right.y, first.right.x);
    }
    if let Some(last) = stations.last_mut() {
        last.pos = (SOUTH_LEFT + SOUTH_RIGHT) * 0.5;
        last.right = (SOUTH_RIGHT - SOUTH_LEFT).xz().normalize();
        last.tan = Vec2::new(-last.right.y, last.right.x);
    }

    stations
}

fn alignment() -> &'static [Station] {
    static ALIGN: OnceLock<Vec<Station>> = OnceLock::new();
    ALIGN.get_or_init(build_alignment)
}

/// Project an XZ point onto a polyline, returning `(lateral_dist, along_s, total_len)`.
#[cfg(test)]
fn project_polyline(p: Vec2, poly: &[[f32; 2]]) -> (f32, f32, f32) {
    let mut best_d2 = f32::INFINITY;
    let mut best_s = 0.0;
    let mut acc = 0.0;
    for pair in poly.windows(2) {
        let a = Vec2::from(pair[0]);
        let b = Vec2::from(pair[1]);
        let ab = b - a;
        let len2 = ab.length_squared();
        let len = len2.sqrt();
        let t = ((p - a).dot(ab) / len2).clamp(0.0, 1.0);
        let q = a + ab * t;
        let d2 = p.distance_squared(q);
        if d2 < best_d2 {
            best_d2 = d2;
            best_s = acc + t * len;
        }
        acc += len;
    }
    (best_d2.sqrt(), best_s, acc)
}

fn distance_to_new_road(p: Vec2) -> (f32, f32, f32) {
    let stations = alignment();
    let mut best_d2 = f32::INFINITY;
    let mut best_y = DAM_DECK_Y;
    let mut best_s = NORTH_S;
    for pair in stations.windows(2) {
        let a = pair[0].pos.xz();
        let b = pair[1].pos.xz();
        let ab = b - a;
        let len2 = ab.length_squared();
        if len2 < 1e-6 {
            continue;
        }
        let t = ((p - a).dot(ab) / len2).clamp(0.0, 1.0);
        let q = a + ab * t;
        let d2 = p.distance_squared(q);
        if d2 < best_d2 {
            best_d2 = d2;
            best_y = pair[0].pos.y + (pair[1].pos.y - pair[0].pos.y) * t;
            best_s = pair[0].s + (pair[1].s - pair[0].s) * t;
        }
    }
    (best_d2.sqrt(), best_y, best_s)
}

/// Returns true if `(x, z)` lies within the relocated dam-road corridor.
pub(super) fn on_new_road(x: f32, z: f32) -> bool {
    if !(1065.0..=1385.0).contains(&x) || !(-2620.0..=-2255.0).contains(&z) {
        return false;
    }
    distance_to_new_road(Vec2::new(x, z)).0 < 7.8
}

/// Returns true if `(x, z)` lies on the removed old estuary bridge corridor.
#[cfg(test)]
fn in_old_bridge(x: f32, z: f32) -> bool {
    if !(1065.0..=1220.0).contains(&x) || !(-2600.0..=-2260.0).contains(&z) {
        return false;
    }
    let (d, s, total) = project_polyline(Vec2::new(x, z), OLD_BRIDGE);
    d < 7.5 && s > 0.25 && s < total - 0.25
}

#[cfg(test)]
fn color_near(a: [f32; 4], b: [f32; 4]) -> bool {
    (a[0] - b[0]).abs() < 0.015
        && (a[1] - b[1]).abs() < 0.015
        && (a[2] - b[2]).abs() < 0.015
        && (a[3] - b[3]).abs() < 0.05
}

// Original survey IDs, before clipping or sorting. Exclude two houses
// and their balconies embedded in the beam batch. Skip at decode time
// to avoid copying the entire city's index buffer on every launch.
pub(super) const DECK: std::ops::Range<u32> = 22626..22742;
pub(super) fn retired(batch: u32, ordinal: u32) -> bool {
    matches!((batch, ordinal),
        (3, 3776..=3933 | 3937..=3955 | 3960..=3963) | (4, 31..=37))
}

fn on_canal_promenade(p: Vec2) -> bool {
    (p.x >= 1353.5 && (-2545.0..=-2510.0).contains(&p.y))
        || (p.x >= 1361.5 && (-2446.0..=-2415.0).contains(&p.y))
}

/// Emit a closed, oriented hexahedron aligned to local `(right, up, forward)`.
fn oriented_box(
    m: &mut Mesh,
    center: Vec3,
    right: Vec3,
    up: Vec3,
    forward: Vec3,
    half: Vec3,
    paint: [f32; 4],
    part: f32,
) {
    let base = m.vertices.len() as u32;
    for i in 0..8 {
        let sx = if i & 1 != 0 { half.x } else { -half.x };
        let sy = if i & 2 != 0 { half.y } else { -half.y };
        let sz = if i & 4 != 0 { half.z } else { -half.z };
        let p = center + right * sx + up * sy + forward * sz;
        m.vertices.push(Vertex {
            p: p.to_array(),
            n: FACET,
            paint,
            part,
        });
    }
    // 6 outward faces (CCW).
    for [a, b, c, d] in [
        [0, 4, 6, 2], // -X
        [1, 3, 7, 5], // +X
        [2, 6, 7, 3], // +Y
        [0, 1, 5, 4], // -Y
        [0, 2, 3, 1], // -Z
        [4, 5, 7, 6], // +Z
    ] {
        m.indices.extend([a, b, c, a, c, d].map(|k| base + k));
    }
}

/// Emit a watertight segment strip between two 2D cross-section profiles `(x_offset, y_offset)`.
fn extrude_strip(
    m: &mut Mesh,
    stations: &[Station],
    profile: &[(f32, f32)],
    paint: [f32; 4],
    part: f32,
) {
    let k = profile.len();
    assert!(k >= 3);
    let mut rings = Vec::with_capacity(stations.len());
    for st in stations {
        let base = m.vertices.len() as u32;
        let r = Vec3::new(st.right.x, 0.0, st.right.y);
        for &(dx, dy) in profile {
            let p = st.pos + r * dx + Vec3::Y * dy;
            m.vertices.push(Vertex {
                p: p.to_array(),
                n: FACET,
                paint,
                part,
            });
        }
        rings.push(base);
    }
    for pair in rings.windows(2) {
        let (a, b) = (pair[0], pair[1]);
        for j in 0..k {
            let jn = (j + 1) % k;
            m.indices.extend([
                a + j as u32,
                b + j as u32,
                b + jn as u32,
                a + j as u32,
                b + jn as u32,
                a + jn as u32,
            ]);
        }
    }
    // Close start and end caps (fan from vertex 0).
    let first = rings[0];
    let last = *rings.last().unwrap();
    for j in 1..k - 1 {
        m.indices
            .extend([first, first + (j + 1) as u32, first + j as u32]);
        m.indices
            .extend([last, last + j as u32, last + (j + 1) as u32]);
    }
}

fn emit_road_surface(m: &mut Mesh, stations: &[Station]) {
    let n = stations.len();
    let base = m.vertices.len() as u32;
    for (i, st) in stations.iter().enumerate() {
        let (l, r) = if i == 0 {
            (NORTH_LEFT, NORTH_RIGHT)
        } else if i + 1 == n {
            (SOUTH_LEFT, SOUTH_RIGHT)
        } else {
            let right = Vec3::new(st.right.x, 0.0, st.right.y);
            (st.pos - right * ROAD_HALF, st.pos + right * ROAD_HALF)
        };
        m.vertices.push(Vertex {
            p: l.to_array(),
            n: [0.0, 1.0, 0.0],
            paint: [st.s, -ROAD_HALF, ROAD_WIDTH, 25.0],
            part: 3.5,
        });
        m.vertices.push(Vertex {
            p: r.to_array(),
            n: [0.0, 1.0, 0.0],
            paint: [st.s, ROAD_HALF, ROAD_WIDTH, 25.0],
            part: 3.5,
        });
    }
    for i in 0..n - 1 {
        let a = base + (2 * i) as u32;
        // [L0, L1, R1, R0] -> (+tangent) x (+east) = +Y upward normal.
        m.indices.extend([a, a + 2, a + 3, a, a + 3, a + 1]);
    }
}

fn emit_embankments_and_piers(m: &mut Mesh, stations: &[Station]) {
    // 1. Continuous solid embankment where the approach sits low against the hillside.
    let mut seg_start: Option<usize> = None;
    for i in 0..stations.len() {
        let st = stations[i];
        let clearance = st.pos.y - bed(st.pos.x, st.pos.z);
        let low_bank = !st.on_dam && clearance <= 5.5 && !on_canal_promenade(st.pos.xz());
        if low_bank && seg_start.is_none() {
            seg_start = Some(i);
        }
        if (!low_bank || i + 1 == stations.len()) && seg_start.is_some() {
            let a = seg_start.take().unwrap();
            let b = if low_bank { i } else { i - 1 };
            if b > a {
                let mut rings = Vec::with_capacity(b - a + 1);
                for st in &stations[a..=b] {
                    let r = Vec3::new(st.right.x, 0.0, st.right.y);
                    let g_l = bed(st.pos.x - r.x * DECK_HALF, st.pos.z - r.z * DECK_HALF);
                    let g_r = bed(st.pos.x + r.x * DECK_HALF, st.pos.z + r.z * DECK_HALF);
                    let bottom = g_l.min(g_r) - 2.6;
                    let top = st.pos.y - DECK_TOP_DROP - 0.15;
                    let base = m.vertices.len() as u32;
                    for p in [
                        Vec3::new(
                            st.pos.x - r.x * (DECK_HALF - 0.15),
                            top,
                            st.pos.z - r.z * (DECK_HALF - 0.15),
                        ),
                        Vec3::new(
                            st.pos.x + r.x * (DECK_HALF - 0.15),
                            top,
                            st.pos.z + r.z * (DECK_HALF - 0.15),
                        ),
                        Vec3::new(
                            st.pos.x + r.x * (DECK_HALF + 0.55),
                            bottom,
                            st.pos.z + r.z * (DECK_HALF + 0.55),
                        ),
                        Vec3::new(
                            st.pos.x - r.x * (DECK_HALF + 0.55),
                            bottom,
                            st.pos.z - r.z * (DECK_HALF + 0.55),
                        ),
                    ] {
                        m.vertices.push(Vertex {
                            p: p.to_array(),
                            n: FACET,
                            paint: CONCRETE,
                            part: 3.5,
                        });
                    }
                    rings.push(base);
                }
                for pair in rings.windows(2) {
                    let (u, v) = (pair[0], pair[1]);
                    for j in 0..4u32 {
                        let jn = (j + 1) % 4;
                        m.indices
                            .extend([u + j, v + j, v + jn, u + j, v + jn, u + jn]);
                    }
                }
            }
        }
    }

    // 2. Concrete viaduct piers along elevated North & South approaches.
    let mut last_pier_s = NORTH_S;
    for st in stations {
        if st.on_dam {
            last_pier_s = st.s;
            continue;
        }
        let ground = bed(st.pos.x, st.pos.z);
        let clearance = st.pos.y - ground;
        if clearance <= 4.2 || st.s - last_pier_s < 32.0 {
            continue;
        }
        if on_canal_promenade(st.pos.xz()) {
            continue;
        }
        // Avoid placing a pier right against the dam abutment heads.
        if (st.pos.x - DAM_X).abs() < 12.0
            && (st.pos.z - DAM_Z_NORTH)
                .abs()
                .min((st.pos.z - DAM_Z_SOUTH).abs())
                < 16.0
        {
            continue;
        }
        let right = Vec3::new(st.right.x, 0.0, st.right.y);
        let forward = Vec3::new(st.tan.x, 0.0, st.tan.y);
        let soffit = st.pos.y - DECK_TOP_DROP - DECK_DEPTH;
        let foot = ground.min(soffit - 3.0) - 4.5;
        let col_top = soffit - 0.85;
        let col_h = (col_top - foot).max(1.0);
        // Pier cap beam supporting the box girder.
        oriented_box(
            m,
            Vec3::new(st.pos.x, soffit - 0.45, st.pos.z),
            right,
            Vec3::Y,
            forward,
            Vec3::new(5.1, 0.55, 1.55),
            CONCRETE,
            3.5,
        );
        // Twin-column pier shaft anchored well below bed / riverbed.
        for side in [-2.85f32, 2.85] {
            let p = Vec3::new(
                st.pos.x + right.x * side,
                foot + col_h * 0.5,
                st.pos.z + right.z * side,
            );
            oriented_box(
                m,
                p,
                right,
                Vec3::Y,
                forward,
                Vec3::new(1.15, col_h * 0.5, 1.25),
                CONCRETE,
                3.5,
            );
        }
        last_pier_s = st.s;
    }

    // 3. Structural bolsters seating the roadway deck onto every existing dam pier & abutment.
    let soffit = DAM_DECK_Y - DECK_TOP_DROP - DECK_DEPTH; // 26.97 m
    for z in [
        -2515.0f32, -2503.0, -2493.0, -2483.0, -2473.0, -2463.0, -2453.0, -2443.0,
    ] {
        let base_y = 25.1;
        let h = (soffit + 0.15 - base_y).max(0.5);
        oriented_box(
            m,
            Vec3::new(DAM_X, base_y + h * 0.5, z),
            Vec3::X,
            Vec3::Y,
            Vec3::Z,
            Vec3::new(6.3, h * 0.5, 1.35),
            DAM_STONE,
            3.5,
        );
    }
    // North and South dam-head abutment piers bridging into the stepped wing-wall shoulders.
    for z in [DAM_Z_NORTH - 2.0, DAM_Z_SOUTH + 2.0] {
        let base_y = 22.0;
        let h = soffit + 0.15 - base_y;
        oriented_box(
            m,
            Vec3::new(DAM_X, base_y + h * 0.5, z),
            Vec3::X,
            Vec3::Y,
            Vec3::Z,
            Vec3::new(6.5, h * 0.5, 2.4),
            DAM_STONE,
            3.5,
        );
    }
}

fn emit_lamp(m: &mut Mesh, st: Station, side: f32) {
    let right = Vec3::new(st.right.x, 0.0, st.right.y);
    let forward = Vec3::new(st.tan.x, 0.0, st.tan.y);
    let pole_base = st.pos + right * (side * PARAPET_OFFSET) + Vec3::Y * (PARAPET_TOP - 0.12);
    let pole_h = 4.95;
    let arm_y = pole_base.y + pole_h;
    // Vertical pole seated on the concrete parapet coping.
    oriented_box(
        m,
        pole_base + Vec3::Y * (pole_h * 0.5),
        right,
        Vec3::Y,
        forward,
        Vec3::new(0.11, pole_h * 0.5, 0.11),
        IRON,
        3.52,
    );
    // Cantilever arm reaching inward over the carriageway.
    oriented_box(
        m,
        Vec3::new(pole_base.x, arm_y, pole_base.z) - right * (side * 0.68),
        right,
        Vec3::Y,
        forward,
        Vec3::new(0.76, 0.08, 0.10),
        IRON,
        3.52,
    );
    // Warm sodium/LED luminaire (material 47) + matching reflection-grid lamp record.
    let lamp_center = Vec3::new(pole_base.x, arm_y - 0.12, pole_base.z) - right * (side * 1.18);
    oriented_box(
        m,
        lamp_center,
        right,
        Vec3::Y,
        forward,
        Vec3::new(0.30, 0.07, 0.16),
        LAMP_LIT,
        3.52,
    );
    m.lamps.push(lamp_center.extend(st.pos.y));
}

fn emit_streetlamps(m: &mut Mesh, stations: &[Station]) {
    // 1. Paired luminaires on both parapets of the dam crest.
    for target_z in [-2508.0f32, -2477.0, -2446.0] {
        if let Some(&st) = stations.iter().filter(|st| st.on_dam).min_by(|a, b| {
            (a.pos.z - target_z)
                .abs()
                .total_cmp(&(b.pos.z - target_z).abs())
        }) {
            emit_lamp(m, st, -1.0);
            emit_lamp(m, st, 1.0);
        }
    }
    // 2. Alternating lamps every ~36 m along both approach viaducts.
    let mut last_s = NORTH_S + 10.0;
    let mut side = 1.0f32;
    let total_end = stations.last().unwrap().s - 14.0;
    for &st in stations {
        if st.on_dam || st.s < NORTH_S + 18.0 || st.s > total_end {
            continue;
        }
        // Leave spacing around the dam-head paired lamps.
        if (st.pos.x - DAM_X).abs() < 14.0
            && (st.pos.z - DAM_Z_NORTH)
                .abs()
                .min((st.pos.z - DAM_Z_SOUTH).abs())
                < 22.0
        {
            continue;
        }
        if st.s - last_s >= 36.0 {
            emit_lamp(m, st, side);
            side = -side;
            last_s = st.s;
        }
    }
}

/// Remove the old Region 7 estuary bridge from `m` and build the relocated
/// dam-crest highway, viaduct approaches, piers, parapets and streetlamps.
pub(super) fn apply(m: &mut Mesh) {
    let stations = alignment();
    emit_road_surface(m, stations);

    let girder_profile = [
        (-DECK_HALF, -DECK_TOP_DROP),
        (DECK_HALF, -DECK_TOP_DROP),
        (DECK_HALF - 0.55, -DECK_TOP_DROP - DECK_DEPTH),
        (-(DECK_HALF - 0.55), -DECK_TOP_DROP - DECK_DEPTH),
    ];
    extrude_strip(m, stations, &girder_profile, GIRDER, 3.5);

    for side in [-1.0f32, 1.0] {
        let c = side * PARAPET_OFFSET;
        let parapet_profile = [
            (c - PARAPET_HALF, PARAPET_TOP),
            (c + PARAPET_HALF, PARAPET_TOP),
            (c + PARAPET_HALF, -0.14),
            (c - PARAPET_HALF, -0.14),
        ];
        extrude_strip(m, stations, &parapet_profile, PARAPET, 3.5);
    }

    emit_embankments_and_piers(m, stations);
    emit_streetlamps(m, stations);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn alignment_connects_splices_crosses_dam_and_clears_terrain() {
        let stations = alignment();
        assert!(stations.len() > 140);
        let first = stations.first().unwrap();
        let last = stations.last().unwrap();
        assert!(first.pos.distance((NORTH_LEFT + NORTH_RIGHT) * 0.5) < 0.05);
        assert!(last.pos.distance((SOUTH_LEFT + SOUTH_RIGHT) * 0.5) < 0.05);
        assert!((first.s - NORTH_S).abs() < 0.01);

        let dam_count = stations.iter().filter(|st| st.on_dam).count();
        assert!(dam_count >= 20);
        for st in stations {
            assert!(st.pos.is_finite() && st.tan.is_normalized() && st.right.is_normalized());
            if st.on_dam {
                assert!((st.pos.x - DAM_X).abs() < 0.01);
                assert!((st.pos.y - DAM_DECK_Y).abs() < 0.01);
            }
            for off in [-ROAD_HALF, 0.0, ROAD_HALF] {
                let q = st.pos.xz() + st.right * off;
                assert!(
                    st.pos.y > bed(q.x, q.y) + 0.15,
                    "road clipped ground at ({:.1}, {:.1}): y={:.2} bed={:.2}",
                    q.x,
                    q.y,
                    st.pos.y,
                    bed(q.x, q.y)
                );
            }
        }
        // Check max longitudinal grade stays realistic (<= 11%).
        for pair in stations.windows(2) {
            let ds = pair[0].pos.xz().distance(pair[1].pos.xz());
            let dy = (pair[1].pos.y - pair[0].pos.y).abs();
            assert!(
                dy / ds.max(0.1) < 0.11,
                "steep grade {:.1}% at {:?}",
                100.0 * dy / ds,
                pair[0].pos
            );
        }
    }

    #[test]
    fn old_bridge_is_removed_dam_road_built_and_lamps_traffic_consistent() {
        for instanced_trees in [false, true] {
            let mut m = Mesh::default();
            m.district(instanced_trees);
            apply(&mut m);
            m.cluster(0);

            assert!(m.vertices.iter().all(|v| v
                .p
                .iter()
                .chain(&v.n)
                .chain(&v.paint)
                .all(|x| x.is_finite())));
            assert!(m
                .vertices
                .iter()
                .all(|v| Vec3::from_array(v.n).is_normalized()));
            assert!(m.vertices.iter().all(|v| !(3.5 < v.part && v.part < 3.54)));

            // 1. Verify NO old w = 11.6 m road surface, box girders, or piers remain in the removed span,
            //    while surviving north/south road ends, dam structures, and nearby balconies stay intact.
            let mut old_road_tris = 0usize;
            let mut old_girder_tris = 0usize;
            let mut old_pier_tris = 0usize;
            let mut dam_road_tris = 0usize;
            let mut north_old_hit = false;
            let mut north_new_hit = false;
            let mut south_old_hit = false;
            let mut south_new_hit = false;
            let mut dam_gate_tris = 0usize;
            for tri in m.indices.chunks_exact(3) {
                let v0 = m.vertices[tri[0] as usize];
                let v1 = m.vertices[tri[1] as usize];
                let v2 = m.vertices[tri[2] as usize];
                let c = (Vec3::from(v0.p) + Vec3::from(v1.p) + Vec3::from(v2.p)) * (1.0 / 3.0);
                if (v0.paint[3] - 25.0).abs() < 0.05 && (v0.paint[2] - ROAD_WIDTH).abs() < 0.1 {
                    let s_avg = (v0.paint[0] + v1.paint[0] + v2.paint[0]) * (1.0 / 3.0);
                    if in_old_bridge(c.x, c.z) && !on_new_road(c.x, c.z) {
                        old_road_tris += 1;
                    }
                    if (c.x - DAM_X).abs() < ROAD_HALF + 0.5
                        && (DAM_Z_NORTH..=DAM_Z_SOUTH).contains(&c.z)
                        && (c.y - DAM_DECK_Y).abs() < 0.25
                    {
                        dam_road_tris += 1;
                    }
                    for v in [v0, v1, v2] {
                        let p = Vec3::from(v.p);
                        if p.distance(NORTH_LEFT) < 0.05 {
                            if s_avg < NORTH_S {
                                north_old_hit = true;
                            } else {
                                north_new_hit = true;
                            }
                        }
                        if p.distance(SOUTH_LEFT) < 0.05 {
                            if s_avg < SOUTH_S + 20.0 {
                                south_old_hit = true;
                            } else {
                                south_new_hit = true;
                            }
                        }
                    }
                }
                if in_old_bridge(c.x, c.z) && !on_new_road(c.x, c.z) && c.y < 46.5 {
                    if color_near(v0.paint, GIRDER) {
                        old_girder_tris += 1;
                    }
                    if color_near(v0.paint, CONCRETE) && c.y < 30.0 {
                        old_pier_tris += 1;
                    }
                }
                if (v0.paint[3] - 14.0).abs() < 0.05
                    && (1348.0..=1363.0).contains(&c.x)
                    && (-2515.0..=-2441.0).contains(&c.z)
                {
                    dam_gate_tris += 1;
                }
            }
            assert_eq!(old_road_tris, 0, "old bridge road triangles survived");
            assert_eq!(
                old_girder_tris, 0,
                "old bridge box girder triangles survived"
            );
            assert_eq!(old_pier_tris, 0, "old bridge pier triangles survived");
            assert!(
                dam_road_tris >= 40,
                "expected dam crest road tris, got {dam_road_tris}"
            );
            assert!(north_old_hit && north_new_hit, "north splice mismatch");
            assert!(south_old_hit && south_new_hit, "south splice mismatch");
            assert!(
                dam_gate_tris > 20,
                "existing dam sluice gates must remain intact"
            );

            // 2. Verify no instanced street trees stand inside the relocated road corridor.
            if instanced_trees {
                for tree in &m.street_trees {
                    let p = Vec2::new(tree.p[0], tree.p[2]);
                    if (1065.0..=1385.0).contains(&p.x) && (-2620.0..=-2255.0).contains(&p.y) {
                        let (d, _, s) = distance_to_new_road(p);
                        assert!(
                            !(d < 7.5 && s > NORTH_S + 3.0),
                            "street tree on new road at {p:?} (d={d:.2})"
                        );
                    }
                }
            }

            // 3. Verify streetlamps on the dam crest and approaches follow the height invariant.
            let dam_lamps: Vec<_> = m
                .lamps
                .iter()
                .filter(|l| (l.x - DAM_X).abs() < 8.0 && (DAM_Z_NORTH..=DAM_Z_SOUTH).contains(&l.z))
                .collect();
            assert_eq!(dam_lamps.len(), 6, "expected 3 paired dam-crest lamps");
            assert!(
                m.lamps.len() >= 18,
                "expected dam + approach lamps, got {}",
                m.lamps.len()
            );
            for l in &m.lamps {
                assert!(
                    (3.5..7.0).contains(&(l.y - l.w)),
                    "lamp height out of range: {l:?}"
                );
            }
        }

        // 4. Verify traffic consistency: no active route enters the removed estuary bridge.
        let fleet = crate::traffic::fleet();
        for (id, road) in fleet.roads.iter().enumerate() {
            for p in road {
                assert!(
                    !in_old_bridge(p.x, p.z),
                    "traffic route {id} crosses removed bridge at {p:?}"
                );
            }
        }
    }
}
