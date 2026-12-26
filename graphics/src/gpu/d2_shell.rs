//! Complete proven atomic structures across Dev distance, weather and tile
//! boundaries. The city, shadow atlas and ray grids retain their own inputs.
//! Only missing raster triangles are added, in source order, per view.
use super::mixsets;
use crate::world::{Mesh, Tile};
use glam::Vec3;
use std::ops::Range;

const BOX: [[u32; 3]; 12] = [
    [0, 1, 2],
    [1, 3, 2],
    [4, 5, 6],
    [5, 7, 6],
    [4, 6, 2],
    [6, 0, 2],
    [7, 5, 1],
    [5, 3, 1],
    [6, 7, 0],
    [7, 1, 0],
    [2, 3, 4],
    [3, 5, 4],
];
type Part = (usize, u32); // tile, original index offset
#[derive(Clone, Copy)]
struct Tri {
    ids: [u32; 3],
    at: Part,
}
struct Shell {
    stacked: bool,
    bounds: Tile,
    parts: Vec<Part>,
}
struct Cap {
    top: [Vec3; 4],
    parts: [Part; 2],
    owner: Option<usize>,
    ambiguous: bool,
}

fn exact(list: &[Tri], ids: [u32; 3]) -> Option<Part> {
    let pos = list.partition_point(|t| t.ids < ids);
    let t = list.get(pos)?;
    (t.ids == ids && list.get(pos + 1).is_none_or(|other| other.ids != ids)).then_some(t.at)
}
fn xyz(m: &Mesh, start: u32, count: usize) -> Option<&[crate::world::Vertex]> {
    let vv = m.vertices.get(start as usize..start as usize + count)?;
    vv.iter()
        .all(|v| v.part == 3.5 && v.paint[3].is_finite() && Vec3::from(v.p).is_finite())
        .then_some(vv)
}
fn volume(points: impl Iterator<Item = Vec3>) -> Option<Tile> {
    let (mut lo, mut hi) = (Vec3::splat(f32::MAX), Vec3::splat(f32::MIN));
    for p in points {
        lo = lo.min(p);
        hi = hi.max(p);
    }
    let center = (lo + hi) * 0.5;
    let radius = (hi - lo).length() * 0.5 + 0.05;
    (center.is_finite() && radius.is_finite()).then_some(Tile {
        center,
        radius,
        id: 0,
        far: 0..0,
        reach: f32::INFINITY,
    })
}
// Require both area and perpendicular width. A long, thin veneer may pass
// the area test by itself. The sign check rejects folded footprints.
fn footprint(p: [Vec3; 4], small: bool) -> bool {
    let (area, width) = if small { (1., 0.75) } else { (3., 1.5) };
    let mut sign = 0.;
    (0..4).all(|i| {
        let a = (p[(i + 1) % 4] - p[i]) * Vec3::new(1., 0., 1.);
        let b = (p[(i + 3) % 4] - p[i]) * Vec3::new(1., 0., 1.);
        let cross = a.cross(b).y;
        if i == 0 {
            sign = cross.signum();
        }
        cross.is_finite()
            && sign * cross >= area
            && cross * cross >= width * width * a.length_squared().max(b.length_squared())
    })
}
impl Cap {
    fn read(m: &Mesh, tri: &[Tri], b: u32, eaves: bool) -> Option<Self> {
        let v = xyz(m, b, 4)?;
        if v.iter().any(|v| v.paint[3] != 6.) {
            return None;
        }
        let second = exact(tri, [b + 1, b + 3, b + 2]);
        let alt = if eaves {
            exact(tri, [b, b + 2, b + 3])
        } else {
            None
        };
        let (order, second) = match (second, alt) {
            (Some(t), None) => ([2, 3, 1, 0], t),
            (None, Some(t)) => ([0, 1, 2, 3], t),
            _ => return None,
        };
        let top = order.map(|j| Vec3::from(v[j].p));
        if !footprint(top, false) {
            return None;
        }
        let parts = [exact(tri, [b, b + 1, b + 2])?, second];
        Some(Self {
            top,
            parts,
            owner: None,
            ambiguous: false,
        })
    }
    // Additional measured map templates. Match all four horizontal corners,
    // extrapolate the local incline and limit each residual independently.
    fn extended(p: [Vec3; 4], q: [Vec3; 4], delta: Vec3) -> bool {
        let horizontal = Vec3::new(1., 0., 1.);
        let a = p[1] - p[0];
        let b = p[3] - p[0];
        let u = a / (a * horizontal).length();
        let v = b / (b * horizontal).length();
        if u.y.abs() > 0.15 || v.y.abs() > 0.15 {
            return false;
        }
        [
            (0.44, 0.33, 0.21),
            (0.33, 0.44, 0.21),
            (0.50, 0.70, 0.25),
            (0.70, 0.50, 0.25),
        ]
        .iter()
        .any(|&(du, dv, h)| {
            if (delta.y - h).abs() > 0.009 {
                return false;
            }
            let x = u * du;
            let z = v * dv;
            let offset = [-x - z, x - z, x + z, -x + z];
            [1, 3].iter().any(|stride| {
                (0..4).any(|r| {
                    (0..4).all(|i| {
                        let error = q[(i * stride + r) % 4] - p[i] - offset[i] - Vec3::Y * h;
                        (error * horizontal).length_squared() < 0.003 * 0.003
                            && error.y.abs() < 0.036
                    })
                })
            })
        })
    }
    fn register(caps: &mut [Self], p: [Vec3; 4], idx: usize, eaves: bool) {
        let Some(u) = (p[1] - p[0]).try_normalize() else {
            return;
        };
        let Some(v) = (p[3] - p[0]).try_normalize() else {
            return;
        };
        let center = p.iter().sum::<Vec3>() * 0.25;
        let mut first: Option<usize> = None;
        for j in 0..caps.len() {
            let q = caps[j].top;
            let delta = q.iter().sum::<Vec3>() * 0.25 - center;
            if delta.x.abs() > 0.01 || delta.z.abs() > 0.01 {
                continue;
            }
            // The fitted cap may have a slight pitch, a different first
            // corner or reversed winding. Insist on all four real corners.
            let rise = if delta.y.abs() < 0.01 { 0. } else { 0.21 };
            let standard = (delta.y - rise).abs() <= 0.01
                && [(0.44, 0.33), (0.33, 0.44)].iter().any(|&(a, b)| {
                    let (x, z) = (u * a, v * b);
                    let offset = [-x - z, x - z, x + z, -x + z];
                    let expected: [Vec3; 4] =
                        std::array::from_fn(|i| p[i] + offset[i] + Vec3::Y * rise);
                    [1, 3].iter().any(|stride| {
                        (0..4).any(|r| {
                            (0..4).all(|i| {
                                q[(i * stride + r) % 4].distance_squared(expected[i]) < 0.01 * 0.01
                            })
                        })
                    })
                });
            if !standard && !(eaves && Self::extended(p, q, delta)) {
                continue;
            }
            if let Some(k) = first {
                caps[k].ambiguous = true;
                caps[j].ambiguous = true;
            }
            first = Some(j);
            if caps[j].owner.replace(idx).is_some() {
                caps[j].ambiguous = true;
            }
        }
    }
}
// The fused packet emits podium, middle storey, seam and upper
// storey consecutively. Never connect neighboring lots by proximity alone.
// Fractional tags are the same facade family before A2 remapping. Matching
// the complete tag prevents a non-wall finish from aliasing its integer part.
fn wall(k: f32) -> bool {
    let tag = k.round();
    (1.0..=5.0).contains(&tag) && matches!(k - tag, 0. | 0.25 | 0.375)
}
struct Storey {
    start: u32,
    k: i32,
    finish: bool,
    roof: [Vec3; 4],
    base: [Vec3; 4],
    primary: bool,
    shell: Shell,
}
// Two packet templates skip decoration between complete wall boxes.
// Every upper corner must fit a strictly inset rectangle on the previous
// roof. Dimensions, orientation and four heights are checked independently.
fn stepped(m: &Mesh, lower: u32, next: &Storey) -> bool {
    let Some(step) = next.start.checked_sub(lower) else {
        return false;
    };
    let (trim, slab, overhang, drop) = match step {
        80 => (64, 0.47, 0.425, 0.17),
        24 => (8, 0.87, 0.395, 0.435),
        _ => return false,
    };
    let Some(src) = xyz(m, lower, 16 + trim) else {
        return false;
    };
    let k = src[0].paint[3];
    if !matches!(k, 2.25 | 2.375)
        || m.vertices[next.start as usize].paint[3] != k
        || src[..8].iter().any(|v| v.paint[3] != k)
        || src[8..16].iter().any(|v| v.paint[3] != 6.)
        || src[16..].iter().any(|v| v.paint[3] != 0.)
    {
        return false;
    }
    let flat = Vec3::new(1., 0., 1.);
    // A re-export may choose a different first corner for each box.
    // Try cyclic orders only. Reflections and arbitrary permutations are
    // not accepted. Each fit still needs all four points and the setback.
    let aligned = |origin: usize, cap: usize, upper: usize| {
        let point = |n: usize| {
            let at = if n < 8 {
                (n + 2 * origin) % 8
            } else {
                8 + (n + 2 * cap) % 8
            };
            Vec3::from(src[at].p)
        };
        let mut base = next.base;
        base.rotate_left(upper);
        let x = (point(2) - point(0)) * flat;
        let z = (point(6) - point(0)) * flat;
        let u = x.normalize();
        let v = z.normalize();
        if !u.is_finite()
            || !v.is_finite()
            || u.dot(v).abs() > 0.0001
            || ((point(4) - point(0)) * flat - x - z).length() > 0.003
        {
            return false;
        }
        let mut min_dy = f32::INFINITY;
        let mut max_dy = 0f32;
        for (j, d) in [-u - v, u - v, u + v, -u + v].into_iter().enumerate() {
            let a = point(2 * j);
            let top = point(8 + 2 * j);
            let bottom = point(9 + 2 * j);
            if ((bottom - a) * flat - overhang * d).length() > 0.003
                || ((top - bottom) - Vec3::Y * slab).length() > 0.003
                || (bottom.y - a.y + drop).abs() > 0.022
            {
                return false;
            }
            let delta = (base[j] - point(0)) * flat;
            let (dx, dz) = (u.dot(delta), v.dot(delta));
            if dx.min(x.length() - dx).min(dz).min(z.length() - dz) < 0.30 {
                return false;
            }
            let dy = (base[j].y - a.y).abs();
            min_dy = min_dy.min(dy);
            max_dy = max_dy.max(dy);
        }
        if max_dy > if trim == 64 { 0.02 } else { 0.06 } || min_dy > 0.008 {
            return false;
        }
        // A matching footprint alone admits a translated upper block.
        // Check both setbacks relative to the unused roof width and depth.
        let fit = |a: f32, b: f32| {
            let offset = (base[0] - point(0)) * flat;
            let near = |i: f32, j: f32| {
                (offset - x * ((1. - a) * i) - z * ((1. - b) * j)).length() < 0.005
            };
            let aligned = if trim == 64 {
                near(0.91, 0.50) || near(0.24, 0.15) || near(0.24, 0.85)
            } else {
                near(0.89, 0.50)
            };
            if !aligned {
                return false;
            }
            let points = [Vec3::ZERO, a * x, a * x + b * z, b * z];
            (0..4).all(|j| ((base[j] - base[0]) * flat - points[j]).length() < 0.003)
        };
        if trim == 64 {
            fit(0.54, 0.78)
        } else {
            fit(0.845, 0.938) || fit(0.69 / 0.845, 0.876 / 0.938)
        }
    };
    (0..4).any(|i| (0..4).any(|j| (0..4).any(|k| aligned(i, j, k))))
}

// Four contiguous 8-sided prisms, each with two centre vertices and
// exactly 32 oriented triangles. Retain the authored gap below the
// smaller roof piece. Never synthesize a face or move a vertex.
fn polygon(m: &Mesh, tri: &[Tri], b: u32, roofs: bool) -> Option<Shell> {
    let vv = xyz(m, b, 72)?;
    let kind = vv[0].paint[3];
    if !matches!(kind, 4.25 | 4.375) {
        return None;
    }
    let p = |j: usize| Vec3::from(vv[j].p);
    let flat = Vec3::new(1., 0., 1.);
    let center = p(16) * flat;
    let top = p(16).y;
    let height = top - p(17).y;
    if !(16.0..=45.0).contains(&height) {
        return None;
    }
    let mut parts = Vec::with_capacity(if roofs { 128 } else { 96 });
    for (layer, tag) in [kind, 0., kind - 3., 6.].into_iter().enumerate() {
        let q = layer * 18;
        if vv[q..q + 18].iter().any(|v| v.paint[3] != tag)
            || ((p(q + 16) * flat) - center).length() > 0.003
        {
            return None;
        }
        for corner in 0..9 {
            let j = 2 * corner;
            let a = p(q + j);
            let z = p(q + j + 1);
            if a.x != z.x || a.z != z.z || a.y <= z.y || (a.y - p(q + 16).y).abs() > 0.04 {
                return None;
            }
            let h = a.y - z.y;
            let r = a * flat - center;
            let base = p(j) * flat - center;
            let ok = match layer {
                0 => (h - height).abs() < 0.003,
                1 => {
                    (h - 2.).abs() < 0.003
                        && ((a.y + z.y) * 0.5 - p(j).y).abs() < 0.015
                        && (corner == 8
                            || ((r - base).length() - 1.).abs() < 0.003
                                && (r - base).dot(base) > 0.)
                }
                2 => {
                    (r - base * 0.783).length() < 0.003
                        && (h - height * (0.106 / 0.85)).abs() < 0.003
                        && (z.y - p(j).y - height * (0.003 / 0.85)).abs() < 0.015
                }
                _ => {
                    (r - base * 0.571).length() < 0.003
                        && (h - 1.14).abs() < 0.003
                        && ((a.y + z.y) * 0.5 - p(j).y - height * (0.15 / 0.85) - 0.34).abs() < 0.02
                }
            };
            if !ok {
                return None;
            }
            if corner == 8 {
                continue;
            }
            let next = (j + 2) % 16;
            let u = p(q + next) * flat - center;
            let opposite = p(q + (j + 8) % 16) * flat - center;
            if r.cross(u).y < 1.0 || (r + opposite).length() > 0.003 {
                return None;
            }
            let i = b + q as u32;
            let a = i + j as u32;
            let c = i + next as u32;
            for face in [
                [a, a + 1, c],
                [a + 1, c + 1, c],
                [a, c, i + 16],
                [c + 1, a + 1, i + 17],
            ] {
                let part = exact(tri, face)?;
                if layer < 3 || roofs {
                    parts.push(part);
                }
            }
        }
    }
    Some(Shell {
        stacked: true,
        bounds: bound(m, &parts)?,
        parts,
    })
}

// A sloping podium is sampled farther out than its inset walls.
// Test those walls at their own footprint, on the actual podium patch.
fn sloped_landing(roof: [Vec3; 4], base: [Vec3; 4]) -> bool {
    let flat = Vec3::new(1., 0., 1.);
    let x = (roof[1] - roof[0]) * flat;
    let z = (roof[3] - roof[0]) * flat;
    let mut slope = false;
    for (j, p) in base.into_iter().enumerate() {
        let d = (p - roof[0]) * flat;
        let u = d.dot(x) / x.length_squared();
        let v = d.dot(z) / z.length_squared();
        if !(0.0..1.0).contains(&u) || !(0.0..1.0).contains(&v) {
            return false;
        }
        let h = roof[0].lerp(roof[1], u).lerp(roof[3].lerp(roof[2], u), v).y;
        if (p.y - h).abs() > 0.016 || (p.y - roof[j].y).abs() > 0.06 {
            return false;
        }
        slope |= (roof[j].y - roof[0].y).abs() > 0.02;
    }
    slope
}

impl Storey {
    // A fitted slab must align with each real source corner. Never widen
    // the generic floor-height tolerance to accept a special eave or seam.
    fn fits(&self, next: &Self, du: f32, dv: f32, dy: f32) -> bool {
        let aligned = |roof: [Vec3; 4], base: [Vec3; 4]| {
            let flat = Vec3::new(1., 0., 1.);
            let u = ((roof[1] - roof[0]) * flat).normalize() * du;
            let v = ((roof[3] - roof[0]) * flat).normalize() * dv;
            let offset = [-u - v, u - v, u + v, -u + v];
            let errors =
                std::array::from_fn::<_, 4, _>(|j| base[j] - roof[j] - offset[j] - Vec3::Y * dy);
            if !errors
                .iter()
                .all(|d| d.x.abs() < 0.003 && d.z.abs() < 0.003)
            {
                return false;
            }
            if errors.iter().all(|d| d.y.abs() < 0.012) {
                return true;
            }
            if self.k == 7
                && next.k == 2
                && next.finish
                && next.thickness((next.roof[0] - next.base[0]).y)
                && (du + 2.875).abs() < 0.001
                && (dv + 2.05).abs() < 0.001
                && self.thickness(1.94)
                && sloped_landing(roof, base)
            {
                return true;
            }
            // On sloping ground the sampled surfaces have slightly different
            // pitches. Require actual contact and the same local height trend.
            let spread = |p: [Vec3; 4]| {
                p.iter().map(|v| v.y).fold(f32::NEG_INFINITY, f32::max)
                    - p.iter().map(|v| v.y).fold(f32::INFINITY, f32::min)
            };
            let span = spread(roof).max(spread(base));
            span > 0.015
                && span < 0.25
                && errors.iter().all(|d| d.y.abs() <= 0.061f32.min(span))
                && errors.iter().any(|d| d.y.abs() <= 0.003)
                && errors.iter().map(|d| d.y.abs()).sum::<f32>() < 0.124
                && (0..4).all(|j| {
                    let a = roof[j].y - roof[(j + 1) % 4].y;
                    let b = base[j].y - base[(j + 1) % 4].y;
                    a * b >= -0.0001
                })
        };
        // Asymmetric podium setbacks distinguish which input axis is X.
        (0..if du == dv { 1 } else { 2 }).any(|r| {
            let mut roof = self.roof;
            roof.rotate_left(r);
            (0..4).any(|j| {
                let mut base = next.base;
                base.rotate_left(j);
                aligned(roof, base)
            })
        })
    }
    fn thickness(&self, h: f32) -> bool {
        (0..4).all(|j| (self.roof[j].y - self.base[j].y - h).abs() < 0.012)
    }
    fn supports(&self, next: &Self, from_lobby: bool, m: &Mesh) -> bool {
        let Some(step) = next.start.checked_sub(self.start) else {
            return false;
        };
        if next.finish && next.k == 2 {
            let lower = match (self.k, step) {
                (2, 24 | 80) if self.finish => Some(self.start),
                (6, 16 | 72) if self.shell.parts.len() >= 24 => self.start.checked_sub(8),
                _ => None,
            };
            if lower.is_some_and(|b| stepped(m, b, next)) {
                return true;
            }
        }
        if step == 96 && self.k == 0 && next.finish && from_lobby {
            // Eleven trim pieces intervene in this packet. A different
            // material, box order or offset invalidates the whole shortcut.
            return self.thickness(0.63)
                && self.fits(next, -0.45, -0.45, -0.03)
                && xyz(m, self.start + 8, 88).is_some_and(|v| v.iter().all(|v| v.paint[3] == 0.));
        }
        if step != 8 {
            return false;
        }
        if (1..=5).contains(&self.k) && next.k == 6 {
            return [
                (0.425, 0.47, -0.17),
                (0.50, 0.90, 0.),
                (0.395, 0.87, -0.435),
            ]
            .iter()
            .any(|&(ov, h, dy)| next.thickness(h) && self.fits(next, ov, ov, dy));
        }
        if self.finish || next.finish {
            return match (self.k, next.k) {
                (7, 1..=5) => [(-3.375, -2.55), (-3.275, -2.45), (-2.875, -2.05)]
                    .iter()
                    .any(|&(x, z)| self.fits(next, x, z, 0.)),
                (5, 0) => {
                    self.thickness(5.36)
                        && [(1.05, 0.88, -0.40), (0.85, 0.63, -0.26)]
                            .iter()
                            .any(|&(ov, h, dy)| next.thickness(h) && self.fits(next, ov, ov, dy))
                }
                (0, 1..=5) => {
                    from_lobby && self.thickness(0.88) && self.fits(next, -0.55, -0.55, -0.14)
                }
                _ => false,
            };
        }
        if !matches!((self.k, next.k), (7, 1..=5) | (1..=5, 0..=5) | (0, 1..=5)) {
            return false;
        }
        let center = |p: [Vec3; 4]| p.into_iter().sum::<Vec3>() * 0.25;
        let axis = |p: [Vec3; 4]| ((p[1] - p[0]) * Vec3::new(1., 0., 1.)).normalize();
        let d = center(next.base) - center(self.roof);
        d.x.abs() < 0.02
            && d.z.abs() < 0.02
            && (-0.24..=0.025).contains(&d.y)
            && axis(self.roof).dot(axis(next.roof)).abs() > 0.999
    }
}
fn join(m: &Mesh, storeys: Vec<Storey>) -> Vec<Shell> {
    let mut out = Vec::new();
    let mut it = storeys.into_iter().peekable();
    while let Some(mut s) = it.next() {
        let is_wall = |s: &Storey| s.primary && (1..=5).contains(&s.k);
        let mut walls = usize::from(is_wall(&s));
        let mut podium_wall = false;
        let mut primary = s.primary;
        let mut from_lobby = false;
        while it.peek().is_some_and(|n| s.supports(n, from_lobby, m)) {
            let mut n = it.next().unwrap();
            from_lobby = s.finish && s.k == 5 && n.k == 0;
            // supports() already proved the contact between these two
            // consecutive boxes. A podium and a single load-bearing wall
            // must remain one group even if both range tiers have tiles.
            podium_wall |= s.k == 7
                && !s.finish
                && is_wall(&n)
                && wall(m.vertices[n.start as usize].paint[3]);
            primary |= n.primary;
            walls += usize::from(is_wall(&n));
            n.shell.parts.extend(s.shell.parts);
            s = n;
        }
        if primary {
            s.shell.stacked = walls >= 2 || podium_wall;
            out.push(s.shell);
        }
    }
    out
}
fn fused(m: &Mesh, tri: &[Tri], roofs: bool, small: bool, eaves: bool) -> Vec<Shell> {
    let mut out = Vec::new();
    let mut caps = Vec::new();
    let starts = || {
        tri.iter().filter_map(|t| {
            let b = t.ids[0];
            (b <= u32::MAX - 7 && t.ids == [b, b + 1, b + 2]).then_some(b)
        })
    };
    if roofs {
        caps.extend(starts().filter_map(|b| Cap::read(m, tri, b, eaves)));
    }
    for b in starts() {
        let Some(vv) = xyz(m, b, 8) else {
            continue;
        };
        let k = vv[0].paint[3];
        if vv.iter().any(|v| v.paint[3] != k) {
            continue;
        }
        let p: [Vec3; 4] = std::array::from_fn(|j| Vec3::from(vv[2 * j].p));
        let height = |j: usize| p[j].y - vv[2 * j + 1].p[1];
        let minimum = match k as i32 {
            0 => 0.2,
            6 if roofs => 0.4,
            7 => 0.5,
            _ => 2.,
        };
        if !(0..4).all(|j| {
            let a = p[j];
            let b = Vec3::from(vv[2 * j + 1].p);
            a.x == b.x && a.z == b.z && height(j) >= minimum && (k != 0. || height(j) <= 1.)
        }) || !footprint(p, small)
        {
            continue;
        }
        // The last 0.69 m platform trim immediately before an upper
        // tower can pass the area test. It is not a structural seam.
        if k == 0.
            && b >= 64
            && (0..4).all(|j| (height(j) - 0.69).abs() < 0.003)
            && [1, 3]
                .into_iter()
                .any(|j| (((p[j] - p[0]) * Vec3::new(1., 0., 1.)).length() - 1.70).abs() < 0.003)
            && xyz(m, b - 64, 80).is_some_and(|v| {
                v[..8].iter().all(|x| x.paint[3] == 6.)
                    && v[8..72].iter().all(|x| x.paint[3] == 0.)
                    && v[72..].iter().all(|x| matches!(x.paint[3], 2.25 | 2.375))
            })
        {
            continue;
        }
        // Additional attachment triangles between the sorted faces are
        // permitted. Each requested oriented face must still be unique.
        let Some(parts) = BOX
            .iter()
            .map(|f| exact(tri, f.map(|i| b + i)))
            .collect::<Option<Vec<_>>>()
        else {
            continue;
        };
        let Some(bounds) = volume(vv.iter().map(|v| Vec3::from(v.p))) else {
            continue;
        };
        if roofs && wall(k) {
            Cap::register(&mut caps, p, out.len(), eaves);
        }
        out.push(Storey {
            start: b,
            k: k.round() as i32,
            finish: k.fract() != 0.,
            roof: p,
            base: std::array::from_fn(|j| Vec3::from(vv[2 * j + 1].p)),
            primary: k != 0. && (0..4).all(|j| height(j) >= 2.),
            shell: Shell {
                stacked: false,
                bounds,
                parts,
            },
        });
    }
    for cap in caps {
        if let Some(index) = cap.owner.filter(|_| !cap.ambiguous) {
            let shell = &mut out[index].shell;
            shell.parts.extend(cap.parts);
        }
    }
    let mut groups = join(m, out);
    for b in starts() {
        if matches!(m.vertices[b as usize].paint[3], 4.25 | 4.375) {
            if let Some(shell) = polygon(m, tri, b, roofs) {
                groups.push(shell);
            }
        }
    }
    groups
}
// KOVIK005: each quad uses four unshared vertices and two triangles.
// Recognize four full upright walls and a coincident top quad. This also
// works across tile boundaries, but never guesses across independent pages.
fn districts(m: &Mesh, tri: &[Tri], small: bool) -> Vec<Shell> {
    let mut out = Vec::new();
    for t in tri {
        let b = t.ids[0];
        if b > u32::MAX - 19 || t.ids != [b, b + 1, b + 2] {
            continue;
        }
        let Some(v) = xyz(m, b, 20) else { continue };
        let k = v[0].paint[3];
        if !matches!(k, 33. | 40.)
            || v[..16].iter().any(|a| a.paint[3] != k)
            || v[16..].iter().any(|a| a.paint[3] != 0.)
        {
            continue;
        }
        let q = |i: usize| Vec3::from(v[i].p);
        let p = [1, 5, 9, 13].map(q);
        if !footprint(p, small)
            || !(0..4).all(|i| {
                let a = q(4 * i);
                let c = p[i];
                a.x == c.x
                    && a.z == c.z
                    && c.y - a.y >= 2.
                    && q(4 * i + 2) == p[(i + 1) % 4]
                    && q(4 * i + 3) == q(((i + 1) % 4) * 4)
            })
            || !(0..4).any(|r| (0..4).all(|i| q(16 + i) == p[(r + 4 - i) % 4]))
        {
            continue;
        }
        let Some(parts) = (0..5)
            .flat_map(|i| {
                let a = b + 4 * i;
                [[a, a + 1, a + 2], [a, a + 2, a + 3]]
            })
            .map(|ids| exact(tri, ids))
            .collect::<Option<Vec<_>>>()
        else {
            continue;
        };
        if let Some(bounds) = volume(v.iter().map(|v| Vec3::from(v.p))) {
            out.push(Shell {
                stacked: false,
                bounds,
                parts,
            });
        }
    }
    out
}

#[derive(PartialEq)]
struct Stamp {
    center: Vec3,
    radius: f32,
    reach: f32,
    far: Range<u32>,
    id: usize,
}
impl From<&Tile> for Stamp {
    fn from(t: &Tile) -> Self {
        Self {
            center: t.center,
            radius: t.radius,
            reach: t.reach,
            far: t.far.clone(),
            id: t.id,
        }
    }
}
// One source interval. Side indices always use the final uploaded vertex IDs.
struct Segment {
    id: usize,
    group: usize,
    source: u32,
    side: u32,
    len: u32,
}
struct Layout {
    shells: Vec<Shell>,
    owners: Vec<Vec<usize>>,
    segments: Vec<Segment>,
}
fn bound(m: &Mesh, parts: &[Part]) -> Option<Tile> {
    volume(parts.iter().flat_map(|&(_, i)| {
        m.indices[i as usize..i as usize + 3]
            .iter()
            .map(|&v| Vec3::from(m.vertices[v as usize].p))
    }))
}
fn split_tiers(m: &Mesh, shells: &[Shell], keep_stacks: bool) -> Option<Vec<Shell>> {
    let mut out = Vec::new();
    for shell in shells {
        // Do not split a structurally proven stack. Splitting at a range
        // boundary can turn each half into a one-owner group and drop both.
        if keep_stacks && shell.stacked {
            out.push(Shell {
                stacked: true,
                bounds: bound(m, &shell.parts)?,
                parts: shell.parts.clone(),
            });
            continue;
        }
        let mut tiers: Vec<(f32, Vec<Part>)> = Vec::new();
        for &(id, off) in &shell.parts {
            let reach = m.scenery[id].reach;
            if let Some((_, v)) = tiers.iter_mut().find(|(r, _)| *r == reach) {
                v.push((id, off));
            } else {
                tiers.push((reach, vec![(id, off)]));
            }
        }
        for (_, parts) in tiers {
            if !parts.iter().any(|p| p.0 != parts[0].0) {
                continue;
            }
            out.push(Shell {
                stacked: false,
                bounds: bound(m, &parts)?,
                parts,
            });
        }
    }
    Some(out)
}
impl Layout {
    // The mirror draws a strict subset of the main indices when its short
    // range is split by tier. Use the actual source ranges to address the
    // common side buffer, preserving holes without duplicating the buffer.
    fn map_side(&mut self, main: &Self) -> Option<()> {
        let mut j = 0;
        for r in &mut self.segments {
            while main
                .segments
                .get(j)
                .is_some_and(|b| b.source + b.len <= r.source)
            {
                j += 1;
            }
            let b = main.segments.get(j)?;
            if r.id != b.id
                || r.source < b.source
                || r.source.checked_add(r.len)? > b.source.checked_add(b.len)?
            {
                return None;
            }
            r.side = b.side.checked_add(r.source - b.source)?;
            if r.side.checked_add(r.len)? > b.side.checked_add(b.len)? {
                return None;
            }
        }
        Some(())
    }
    fn new(shells: Vec<Shell>) -> Option<Self> {
        let mut owners = Vec::with_capacity(shells.len());
        let mut slots = Vec::new();
        for (group, s) in shells.iter().enumerate() {
            let mut ids = Vec::new();
            for &(id, source) in &s.parts {
                if !ids.contains(&id) {
                    ids.push(id);
                }
                slots.push((source, id, group));
            }
            if ids.len() < 2 {
                return None;
            }
            owners.push(ids);
        }
        slots.sort_unstable();
        let mut segments: Vec<Segment> = Vec::new();
        let mut side = 0u32;
        for (source, id, group) in slots {
            if let Some(last) = segments.last_mut() {
                let end = last.source.checked_add(last.len)?;
                if end > source {
                    return None;
                }
                if end == source && last.group == group && last.id == id {
                    last.len += 3;
                    side = side.checked_add(3)?;
                    continue;
                }
            }
            segments.push(Segment {
                id,
                group,
                source,
                side,
                len: 3,
            });
            side = side.checked_add(3)?;
        }
        Some(Self {
            shells,
            owners,
            segments,
        })
    }
}
struct State {
    frustum: bool,
    weather: bool,
    range: bool,
    sector: Option<bool>,
}
impl State {
    fn original(&self) -> bool {
        self.frustum && self.weather && self.range
    }
    fn admit(&mut self, t: &Tile, gate: &impl Fn(&Tile) -> bool) -> bool {
        *self.sector.get_or_insert_with(|| gate(t))
    }
}
pub(super) struct Guard {
    layout: Layout,
    mirror_tiers: Option<Layout>,
    stamps: Box<[Stamp]>,
    page: usize,
    indices: usize,
    casters: Range<u32>,
    len: u32,
    pack: bool,
    main_only: bool,
    #[cfg(all(test, target_os = "macos"))]
    trace: bool,
}
#[derive(Debug, PartialEq)]
pub(super) struct Command {
    pub(super) dry: bool,
    pub(super) pure: bool,
    pub(super) side: bool,
    pub(super) ix: Range<u32>,
}
fn append(out: &mut Vec<Command>, next: Command) {
    if let Some(last) = out.last_mut().filter(|q| {
        q.side == next.side && q.pure == next.pure && q.dry == next.dry && q.ix.end == next.ix.start
    }) {
        last.ix.end = next.ix.end;
    } else {
        out.push(next);
    }
}
fn conflict(get: impl Fn(&str) -> Option<String>) -> Option<&'static str> {
    // A2/F1 retag materials but keep the source geometry. C1 supplies final IDs.
    // Do not let a second owner override or crossfade any D2 scatter ranges.
    [
        "SKY261_A",
        "SKY261_A1",
        "SKY261_HOUSE",
        "SKY261_WINDOW",
        "SKY261_A3T",
        "SKY261_A5",
        "SKY261_A6",
        "SKY261_A6R2",
        "SKY261_A6R3",
        "SKY261_A6R4",
        "SKY261_A6R5",
        "SKY261_A6R6",
        "SKY261_A6R7",
        "SKY261_A6R8",
        "SKY261_B_WINDOW",
        "SKY261_B",
        "SKY261_B_BASE",
        "SKY261_B5",
        "SKY261_B6",
        "SKY261_C2",
        "SKY261_C_SURVEY",
        "SKY261_C4",
        "SKY261_C5",
        "SKY261_C6_PAGE",
        "SKY261_C6_KEY",
        "SKY261_C6",
    ]
    .into_iter()
    .find(|k| get(k).is_some_and(|s| !matches!(s.trim(), "" | "0" | "off" | "OFF" | "base")))
}
fn warn(reason: &'static str) {
    static REASONS: std::sync::Mutex<Vec<&'static str>> = std::sync::Mutex::new(Vec::new());
    let mut seen = REASONS.lock().unwrap_or_else(|err| err.into_inner());
    if !seen.contains(&reason) {
        seen.push(reason);
        eprintln!("SKY261_D2 disabled ({reason})");
    }
}
impl Guard {
    pub(super) fn prepare(m: &Mesh, district: bool) -> Option<Self> {
        if !cfg!(all(
            target_os = "macos",
            feature = "dev",
            not(any(feature = "apple-native", feature = "survey143"))
        )) {
            return None;
        }
        let mode = std::env::var("SKY261_D2");
        let mode = mode.as_deref().map(str::trim);
        let eaves = mode == Ok("eaves");
        let (roofs, small) = match mode {
            Ok("1") => (false, false),
            Ok("roof" | "eaves") => (true, false),
            Ok("small") => (false, true),
            Ok("" | "0" | "off" | "OFF" | "base") | Err(std::env::VarError::NotPresent) => {
                return None
            }
            _ => {
                warn("invalid mode");
                return None;
            }
        };
        if let Some(key) = conflict(|k| std::env::var(k).ok()) {
            warn(key);
            return None;
        }
        let scope = std::env::var("SKY261_D2_SCOPE");
        let scope = match scope.as_deref() {
            Ok(s) => s.trim(),
            Err(std::env::VarError::NotPresent) => "",
            _ => {
                warn("invalid SKY261_D2_SCOPE");
                return None;
            }
        };
        if !matches!(scope, "" | "all" | "tier" | "mirror-tier" | "mirror-stack") {
            warn("invalid SKY261_D2_SCOPE");
            return None;
        }
        let option = std::env::var("SKY261_D2_PACK");
        let (pack, main_only) = match option.as_deref().map(str::trim) {
            Ok("1") => (true, false),
            Ok("main") => (true, true),
            Ok("" | "0" | "off" | "OFF" | "base") | Err(std::env::VarError::NotPresent) => {
                (false, false)
            }
            _ => {
                warn("invalid SKY261_D2_PACK");
                return None;
            }
        };
        if m.scenery.iter().enumerate().any(|(i, t)| {
            t.id != i
                || !t.center.is_finite()
                || !t.radius.is_finite()
                || t.radius < 0.
                || t.reach.is_nan()
                || t.reach < 0.
        }) {
            return None;
        }

        let mut previous = 0;
        for t in &m.scenery {
            if t.far.start > t.far.end || t.far.end as usize > m.indices.len() {
                return None;
            }
            if t.far.is_empty() {
                continue;
            }
            if t.far.start < previous || t.far.start % 3 != 0 || t.far.end % 3 != 0 {
                return None;
            }
            previous = t.far.end;
        }
        // Avoid sorting the very large set of unrelated k0 details.
        let mut seam = Vec::new();
        if !district {
            seam.resize(m.vertices.len(), false);
            for (j, v) in m.vertices.iter().enumerate() {
                if v.part == 3.5 && wall(v.paint[3]) {
                    // The 18-vertex separator between polygon walls needs
                    // nine vertices from each end in the candidate list.
                    let r = if matches!(v.paint[3], 1.25 | 1.375 | 4.25 | 4.375) {
                        9
                    } else {
                        8
                    };
                    seam[j.saturating_sub(r)..(j + 1 + r).min(m.vertices.len())].fill(true);
                }
            }
        }
        let mut tri = Vec::new();
        let mut end = m.casters.start;
        for (id, t) in m.scenery.iter().enumerate() {
            let r = &t.far;
            if !m.casters.contains(&r.start) {
                continue;
            }
            if r.start != end || r.end > m.casters.end || r.is_empty() || r.len() % 3 != 0 {
                return None;
            }
            end = r.end;
            let ix = m.indices.get(r.start as usize..r.end as usize)?;
            for (j, item) in ix.chunks_exact(3).enumerate() {
                let v = m.vertices.get(item[0] as usize)?;
                let k = v.paint[3];
                if v.part != 3.5
                    || (k.fract() != 0. && (district || !wall(k)))
                    || !(if district {
                        matches!(k, 0. | 33. | 40.)
                    } else {
                        matches!(k as i32,1..=7|38..=45) || (k == 0. && seam[item[0] as usize])
                    })
                {
                    continue;
                }
                // In these packets small trim vastly outnumbers buildings.
                // Reject non-wall/non-roof quads before sorting their indices.
                if district {
                    let a = Vec3::from(v.p);
                    let c = Vec3::from(m.vertices.get(item[2] as usize)?.p);
                    let h = m.vertices.get(item[1] as usize)?.p[1];
                    if (k == 0. && (a.y - c.y).abs() > 0.05)
                        || (k != 0. && ((a.y - c.y).abs().max((a.y - h).abs()) < 2.))
                    {
                        continue;
                    }
                    if k == 0. && (a - c).length_squared() < 0.5 {
                        continue;
                    }
                }
                tri.push(Tri {
                    ids: [item[0], item[1], item[2]],
                    at: (id, r.start + (j * 3) as u32),
                });
            }
        }
        if end != m.casters.end {
            return None;
        }
        tri.sort_unstable_by_key(|t| t.ids);
        let mut shells = if district {
            districts(m, &tri, small)
        } else {
            fused(m, &tri, roofs, small, eaves)
        };
        shells.retain(|s| s.parts.iter().any(|x| x.0 != s.parts[0].0));
        for s in &mut shells {
            s.bounds = bound(m, &s.parts)?;
        }
        if shells.is_empty() {
            return None;
        }
        let tiers = if matches!(scope, "tier" | "mirror-tier" | "mirror-stack") {
            Some(split_tiers(m, &shells, scope == "mirror-stack")?)
        } else {
            None
        };
        let (layout, mirror_tiers) = match tiers {
            Some(q) if scope == "tier" => (Layout::new(q)?, None),
            Some(q) => {
                let main = Layout::new(shells)?;
                let mut mirror = Layout::new(q)?;
                mirror.map_side(&main)?;
                (main, Some(mirror))
            }
            None => (Layout::new(shells)?, None),
        };
        #[cfg(all(test, target_os = "macos"))]
        let trace = std::env::var("SKY261_D2_TRACE").as_deref().map(str::trim) == Ok("1");
        #[cfg(all(test, target_os = "macos"))]
        if trace {
            eprintln!("D2 district={district} scope={scope:?} objects={} segments={} pack_requested={pack} main_only={main_only}",layout.shells.len(),layout.segments.len());
        }
        if layout.shells.is_empty() {
            return None;
        }
        Some(Self {
            layout,
            mirror_tiers,
            stamps: m.scenery.iter().map(Stamp::from).collect(),
            page: m.scenery.as_ptr() as usize,
            indices: m.indices.as_ptr() as usize,
            casters: m.casters.clone(),
            len: u32::try_from(m.indices.len()).ok()?,
            pack,
            main_only,
            #[cfg(all(test, target_os = "macos"))]
            trace,
        })
    }
    fn consistent(&self, tiles: &[Tile], casters: &Range<u32>, len: u32) -> bool {
        self.page == tiles.as_ptr() as usize
            && &self.casters == casters
            && self.len == len
            && tiles.len() == self.stamps.len()
            && tiles
                .iter()
                .zip(&self.stamps)
                .all(|(t, s)| Stamp::from(t) == *s)
    }
    pub(super) fn accepts(&self, m: &Mesh, draw: &[u32]) -> bool {
        self.indices == m.indices.as_ptr() as usize
            && m.indices.len() == self.len as usize
            && draw.len() == self.len as usize
            && self.consistent(&m.scenery, &m.casters, self.len)
    }
    // Called only after final C1 remapping. Source mesh, page length and all
    // application metadata are immutable. Failure falls back to direct ranges.
    pub(super) fn side_indices(&self, draw: &[u32], limit: u64) -> Option<Vec<u32>> {
        if !self.pack || draw.len() != self.len as usize {
            return None;
        }
        let s = self.layout.segments.last()?;
        let n = s.side.checked_add(s.len)?;
        if n == 0 || u64::from(n) * 4 > limit {
            return None;
        }
        let mut copy = Vec::new();
        copy.try_reserve_exact(n as usize).ok()?;
        for r in &self.layout.segments {
            if copy.len() != r.side as usize {
                return None;
            }
            copy.extend_from_slice(draw.get(r.source as usize..(r.source + r.len) as usize)?);
        }
        #[cfg(all(test, target_os = "macos"))]
        if self.trace {
            eprintln!(
                "D2 side_indices={} original_indices={}",
                copy.len(),
                self.len
            );
        }
        Some(copy)
    }
    fn layout(&self, mirror: bool) -> &Layout {
        if mirror {
            self.mirror_tiers.as_ref().unwrap_or(&self.layout)
        } else {
            &self.layout
        }
    }
    // All progress is local to this frame and view. An E2 rejection is final:
    // neither an ordinary run nor a repair may draw that owner's triangles.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn plan(
        &self,
        tiles: &[Tile],
        casters: &Range<u32>,
        len: u32,
        pure: &[bool],
        fast: bool,
        dry: Option<&[bool]>,
        has_side: bool,
        projected: impl Fn(&Tile) -> bool,
        weather: impl Fn(&Tile) -> bool,
        range: impl Fn(&Tile) -> bool,
        sector: impl Fn(&Tile) -> bool,
    ) -> Option<Vec<Command>> {
        if !self.consistent(tiles, casters, len)
            || (fast && pure.len() != tiles.len())
            || dry.is_some_and(|f| f.len() != tiles.len())
        {
            return None;
        }
        let side = has_side && self.pack && !(self.main_only && dry.is_some());
        let layout = self.layout(dry.is_some());
        if layout.shells.is_empty() {
            return None;
        }
        let mut states: Vec<State> = tiles
            .iter()
            .map(|t| State {
                frustum: projected(t),
                weather: weather(t),
                range: range(t),
                sector: None,
            })
            .collect();
        let mut active = vec![false; layout.shells.len()];
        let mut any = false;
        for (i, (s, owners)) in layout.shells.iter().zip(&layout.owners).enumerate() {
            if owners.len() < 2 || !projected(&s.bounds) {
                continue;
            }
            let mut seen = false;
            let mut missing = false;
            let mut all_weather = true;
            let mut frustum = false;
            let mut distance = false;
            for &id in owners {
                let a = &states[id];
                seen |= a.original();
                missing |= !a.original();
                all_weather &= a.weather;
                frustum |= a.frustum;
                distance |= a.range;
            }
            // Only a pure frustum/range disagreement may bridge zero originals.
            // Never recreate a shell from complementary fog and range rejects.
            if !missing || (!seen && !(all_weather && frustum && distance)) {
                continue;
            }
            let mut in_view = false;
            let mut in_range = false;
            let mut repair = false;
            for &id in owners {
                let a = &mut states[id];
                if !a.original() && a.admit(&tiles[id], &sector) {
                    repair = true;
                    in_view |= a.frustum;
                    in_range |= a.range;
                }
            }
            if !repair {
                continue;
            }
            active[i] = if seen {
                owners.iter().any(|&id| {
                    let a = &mut states[id];
                    a.original() && a.admit(&tiles[id], &sector)
                })
            } else {
                in_view && in_range
            };
            any |= active[i];
        }
        if !any {
            return None;
        }
        let mut extra: Vec<(u32, Command)> = Vec::new();
        let mut previous = None;
        let mut count = 0usize;
        for r in &layout.segments {
            let state = &states[r.id];
            if !active[r.group] || state.original() || state.sector != Some(true) {
                continue;
            }
            let start = if side { r.side } else { r.source };
            let clip = dry.is_some_and(|f| f[r.id]);
            if let Some((end, cmd)) = extra
                .last_mut()
                .filter(|(_, cmd)| previous == Some(r.id) && cmd.ix.end == start)
            {
                *end = r.source + r.len;
                cmd.ix.end = start + r.len;
            } else {
                extra.push((
                    r.source + r.len,
                    Command {
                        dry: clip,
                        pure: fast,
                        side,
                        ix: start..start + r.len,
                    },
                ));
            }
            count += r.len as usize;
            previous = Some(r.id);
        }
        let mut iter = extra.into_iter().peekable();
        let mut commands = Vec::new();
        let visible = |t: &Tile| {
            let s = &mut states[t.id];
            s.original() && s.admit(t, &sector)
        };
        let mut emit = |dry: bool, yes: bool, ix: Range<u32>| {
            while let Some((_, c)) = iter.next_if(|(end, _)| *end <= ix.start) {
                append(&mut commands, c);
            }
            append(
                &mut commands,
                Command {
                    dry,
                    pure: fast && yes,
                    side: false,
                    ix,
                },
            );
        };
        if let Some(flags) = dry {
            mixsets::mirror_runs(
                tiles,
                flags,
                if fast { pure } else { &[] },
                visible,
                &mut emit,
            );
        } else if fast {
            mixsets::runs(tiles, pure, visible, |p, ix| emit(false, p, ix));
        } else {
            super::runs(tiles, visible, |ix| emit(false, false, ix));
        }
        for (_, c) in iter {
            append(&mut commands, c);
        }
        #[cfg(all(test, target_os = "macos"))]
        if self.trace {
            eprintln!(
                "D2 mirror={} side={side} added_triangles={} total_page_draws={} active_stacks={}",
                dry.is_some(),
                count / 3,
                commands.len(),
                layout
                    .shells
                    .iter()
                    .zip(&active)
                    .filter(|(s, a)| s.stacked && **a)
                    .count()
            );
        }
        #[cfg(not(all(test, target_os = "macos")))]
        let _ = count;
        Some(commands)
    }
}

// Only the mirror fallback uses this short-lived list. A missing owner
// is checked first. If a visible owner is then admitted, the plan always
// has a repair, so only rejections can recur on the unmodified draw path.
#[derive(Default)]
pub(super) struct Rejected(std::cell::RefCell<Vec<usize>>);
impl Rejected {
    pub(super) fn record<'a>(
        &'a self,
        test: impl Fn(&Tile) -> bool + 'a,
    ) -> impl Fn(&Tile) -> bool + 'a {
        move |t| {
            let keep = test(t);
            if !keep {
                self.0.borrow_mut().push(t.id);
            }
            keep
        }
    }
    pub(super) fn allows(&self, t: &Tile) -> bool {
        !self.0.borrow().contains(&t.id)
    }
}
// Only the recognized installer order may exclude D2 from a later
// writer's active-reader list. Other readers keep their original gates.
pub(super) fn concurrent_reader(key: &str) -> bool {
    key != "SKY261_D2"
}
