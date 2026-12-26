//! Fit small public spaces to the actual outer kerbs. A temporary 32 m index
//! excludes carriageways, water, buildings and previously accepted sites.
//! All dimensions are metres. Only ordinary clustered geometry survives.
use super::{bed, Mesh, Vec3, Vertex};
use glam::{Vec2, Vec3Swizzles};
use std::collections::HashMap;
mod parcels;
mod parking;
mod plaza;
pub(super) use parcels::Entry;
pub(super) fn on_drive(x: f32, z: f32) -> bool {
    parking::on_drive(x, z) || parcels::on_drive(x, z)
}

#[derive(Clone, Copy, Debug)]
struct Rect {
    p: Vec2,
    x: Vec2,
    r: Vec2,
}
impl Rect {
    fn span(self, a: Vec2) -> f32 {
        self.r
            .dot(Vec2::new(self.x.dot(a), self.x.perp_dot(a)).abs())
    }
    fn hits(self, b: Self) -> bool {
        [self.x, self.x.perp(), b.x, b.x.perp()]
            .iter()
            .all(|&a| (self.p - b.p).dot(a).abs() < self.span(a) + b.span(a) + 0.12)
    }
    fn bounds(self) -> (glam::IVec2, glam::IVec2) {
        let h = Vec2::new(self.span(Vec2::X), self.span(Vec2::Y)) + 0.2;
        let key = |a: Vec2| (a / 32.).floor().as_ivec2();
        (key(self.p - h), key(self.p + h))
    }
    fn at(self, x: f32, z: f32) -> Vec2 {
        self.p + self.x * x + self.x.perp() * z
    }
    fn ground(self, x: f32, z: f32) -> Vec3 {
        let q = self.at(x, z);
        Vec3::new(q.x, bed(q.x, q.y), q.y)
    }
    // Rigid street furniture and its slab share a tangent plane. This keeps
    // wheels, shelter rails and paint on the slab even at a change of grade.
    fn grade(self) -> Vec3 {
        let dx = self.r.x;
        let dz = self.r.y;
        let sx = (self.ground(dx, 0.).y - self.ground(-dx, 0.).y) / (2. * dx);
        let sz = (self.ground(0., dz).y - self.ground(0., -dz).y) / (2. * dz);
        Vec3::new(sx, self.ground(0., 0.).y, sz)
    }
    fn buildable(self) -> bool {
        let grade = self.grade();
        let mut low = f32::MAX;
        let mut high = f32::MIN;
        let steps = (self.r / 1.5).ceil().as_ivec2().max(glam::IVec2::ONE);
        for i in -steps.x..=steps.x {
            for j in -steps.y..=steps.y {
                let x = self.r.x * i as f32 / steps.x as f32;
                let z = self.r.y * j as f32 / steps.y as f32;
                let p = self.ground(x, z);
                if (grade.dot(Vec3::new(x, 1., z)) - p.y).abs() > 0.083
                    || p.y < sky_world::water(p.x.into(), p.z.into()) as f32 + 0.7
                    || sky_world::pavement(p.x, p.z) != sky_world::Pavement::Outside
                    || sky_world::plan::studio_cleared(p.x, p.z)
                {
                    return false;
                }
                low = low.min(p.y);
                high = high.max(p.y);
                if high - low > 0.52 {
                    return false;
                }
            }
        }
        true
    }
}
#[derive(Default)]
struct Lots(HashMap<(i32, i32), Vec<Rect>>);
impl Lots {
    fn insert(&mut self, b: Rect) {
        let (lo, hi) = b.bounds();
        for i in lo.x..=hi.x {
            for j in lo.y..=hi.y {
                self.0.entry((i, j)).or_default().push(b);
            }
        }
    }
    fn free(&self, b: Rect) -> bool {
        let (lo, hi) = b.bounds();
        for i in lo.x..=hi.x {
            for j in lo.y..=hi.y {
                if self
                    .0
                    .get(&(i, j))
                    .is_some_and(|list| list.iter().any(|&a| a.hits(b)))
                {
                    return false;
                }
            }
        }
        true
    }
}
#[derive(Clone, Copy)]
struct Edge {
    a: Vec2,
    b: Vec2,
    out: Vec2,
    width: f32,
}
impl Edge {
    fn foot(self, p: Vec2) -> Vec2 {
        let d = self.b - self.a;
        self.a + d * ((p - self.a).dot(d) / d.length_squared()).clamp(0., 1.)
    }
}
type Pigment = [f32; 4];
// Dark mineral paint stays legible on sunlit apron concrete.
const BAY_LINE: Pigment = [0.048, 0.064, 0.082, 0.];
const BRICK: Pigment = [0.43, 0.296, 0.192, 46.];
const STONE: Pigment = [0.37, 0.361, 0.31, 46.];
const TIMBER: Pigment = [0.316, 0.143, 0.054, 0.];
const IRON: Pigment = [0.043, 0.061, 0.071, 0.];
const HEDGE: Pigment = [0.042, 0.116, 0.033, 30.];
const SAND: Pigment = [0.75, 0.69, 0.53, 0.];
const RED: Pigment = [0.56, 0.062, 0.032, 0.];
const BLUE: Pigment = [0.037, 0.16, 0.18, 0.];
impl Rect {
    // Subdivide longer strips to keep lighting samples close to the ground.
    fn pad(self, m: &mut Mesh, c: Pigment) {
        let n = (self.r.y / 1.45).ceil() as usize;
        let grade = self.grade();
        let row = |i| {
            let z = self.r.y * (2. * i as f32 / n as f32 - 1.);
            [-self.r.x, self.r.x].map(|x| {
                let q = self.at(x, z);
                Vec3::new(q.x, grade.dot(Vec3::new(x, 1., z)) + 0.094, q.y)
            })
        };
        for i in 0..n {
            let [a, b] = row(i);
            let [d, e] = row(i + 1);
            m.face([a, d, e, b], c, 3.51);
        }
    }
    fn part(self, m: &mut Mesh, offset: [f32; 3], size: [f32; 3], c: Pigment) {
        let [x, y, z] = offset;
        let dir = Vec3::new(self.x.x, 0., self.x.y);
        let pos = self.at(x, z);
        let grade = self.grade();
        let pos = Vec3::new(
            pos.x,
            grade.dot(Vec3::new(x, 1., z)) + 0.094 + y + size[1] * 0.5,
            pos.y,
        );
        let dx = grade.x;
        let dz = grade.z;
        let start = m.vertices.len();
        super::expansion::trim(m, Vec3::ZERO, size.into(), c);
        for v in &mut m.vertices[start..] {
            let [u, h, w] = v.p;
            v.p = (pos + dir * u + Vec3::Y * (h + u * dx + w * dz) + dir.cross(Vec3::Y) * w)
                .to_array();
        }
    }
    fn seat(self, m: &mut Mesh, x: f32, z: f32) {
        for k in [-0.84, 0.84] {
            self.part(m, [x + k, -0.08, z], [0.14, 0.51, 0.53], IRON)
        }
        self.part(m, [x, 0.43, z], [2.15, 0.09, 0.58], TIMBER);
        self.part(m, [x, 0.49, z + 0.25], [2.15, 0.46, 0.09], TIMBER);
    }
    fn garden(self, m: &mut Mesh, x: f32, z: f32, w: f32) {
        self.part(m, [x, -0.13, z], [w, 0.48, 0.88], STONE);
        self.part(m, [x, 0.35, z], [w - 0.14, 0.52, 0.77], HEDGE);
    }
    fn car(self, m: &mut Mesh, x: f32, z: f32, seed: usize) {
        let body = [SAND, BLUE, RED, IRON, [0.37, 0.414, 0.46, 0.]][seed % 5];
        self.part(m, [x, 0., z], [1.69, 0.28, 3.67], IRON);
        self.part(m, [x, 0.25, z], [1.86, 0.63, 4.28], body);
        self.part(
            m,
            [x, 0.88, z + 0.08],
            [1.68, 0.48, 2.62],
            [0.025, 0.05, 0.067, 0.],
        );
        self.part(m, [x, 1.36, z + 0.08], [1.64, 0.10, 2.36], body);
    }
    fn furnish(self, m: &mut Mesh, kind: usize, seed: usize) {
        let accent = [RED, BLUE, SAND, [0.672, 0.339, 0.076, 0.]][seed % 4];
        match kind {
            0 => {
                // Parking forecourt, with an empty space and a planted buffer.
                self.pad(m, crate::world::APRON_CONCRETE);
                for i in -2..=2 {
                    self.part(m, [i as f32 * 2.63, 0.014, 0.], [0.115, 0.018, 5.1], SAND);
                }
                for i in 0..4 {
                    if (seed >> i) & 1 == 1 {
                        self.car(m, (i as f32 - 1.5) * 2.63, 0., seed + i);
                    }
                }
                self.garden(m, 0., 3.08, 10.6);
            }
            1 => {
                // Kerbside shelter facing the carriageway.
                self.pad(m, STONE);
                self.seat(m, -0.5, 0.29);
                for x in [-2.03, 2.03] {
                    self.part(m, [x, -0.06, 0.67], [0.12, 2.69, 0.12], IRON);
                }
                self.part(m, [0., 2.59, 0.03], [4.62, 0.18, 1.94], accent);
                self.part(m, [1.61, 0., 0.69], [0.68, 2.38, 0.10], BLUE);
                self.part(m, [1.61, 0.86, 0.61], [0.57, 0.92, 0.046], SAND);
                self.part(m, [-2.52, 0., -0.69], [0.13, 2.92, 0.13], IRON);
                self.part(m, [-2.52, 2.39, -0.69], [0.57, 0.58, 0.16], accent);
            }
            2 => {
                // Promenade kiosk, counter, striped awning, two cafe tables.
                self.pad(m, BRICK);
                self.part(m, [0., -0.1, 0.77], [3.66, 2.64, 2.61], TIMBER);
                self.part(m, [0., 1., -0.55], [3.28, 1.18, 0.09], IRON);
                self.part(m, [0., 0.9, -0.72], [3.67, 0.13, 0.53], SAND);
                for i in -3..=3 {
                    self.part(
                        m,
                        [i as f32 * 0.62, 2.55, 0.35],
                        [0.62, 0.21, 3.75],
                        if i % 2 == 0 { accent } else { SAND },
                    )
                }
                for x in [-3.52, 3.52] {
                    self.part(m, [x, 0., 0.], [0.12, 2.47, 0.12], IRON);
                    self.part(m, [x, 0.76, 0.], [1.24, 0.07, 1.24], TIMBER);
                    self.part(m, [x, 2.43, 0.], [2.36, 0.18, 2.36], accent);
                    for z in [-1.11, 1.11] {
                        self.part(m, [x, -0.03, z], [0.52, 0.49, 0.5], SAND)
                    }
                }
            }
            5 => {
                // Bike racks under a cantilevered canopy.
                self.pad(m, STONE);
                for x in [-2.25, 2.25] {
                    self.part(m, [x, -0.09, 0.92], [0.14, 2.55, 0.17], IRON);
                }
                self.part(m, [0., 2.43, 0.], [5.12, 0.16, 2.38], BLUE);
                for i in -2..=2 {
                    let x = i as f32 * 0.93;
                    for z in [-0.64, 0.44] {
                        self.part(m, [x, 0., z], [0.073, 0.78, 0.073], IRON);
                    }
                    self.part(m, [x, 0.76, -0.1], [0.073, 0.076, 1.16], IRON);
                }
            }
            6 => {
                // Communal allotment on a quiet side street.
                self.pad(m, [0.195, 0.122, 0.062, 46.]);
                for j in -1..=1 {
                    let z = j as f32 * 1.86;
                    self.part(m, [0., 0., z], [6.34, 0.28, 1.37], TIMBER);
                    for k in -2..=2 {
                        let leaves = [
                            [0.083, 0.209, 0.028, 30.],
                            HEDGE,
                            [0.193, 0.232, 0.047, 30.],
                        ][(seed + (k + 2) as usize + (j + 1) as usize) % 3];
                        self.part(m, [k as f32 * 1.19, 0.28, z], [1.06, 0.26, 1.1], leaves);
                    }
                }
            }
            _ => {
                // Pocket garden with a hedge behind the seating.
                self.pad(m, STONE);
                self.seat(m, 0., 0.);
                self.garden(m, 0., 0.97, 5.35);
                for x in [-2.12, 2.12] {
                    self.garden(m, x, -0.57, 1.05)
                }
            }
        }
    }
}

fn frontage(edges: &mut Vec<Edge>, lots: &mut Lots, v: [Vertex; 3]) {
    let q = v.map(|a| Vec3::from(a.p).xz());
    let tag = v[0].paint[3];
    // Bound the strip in its own frame. World-axis boxes overreserve both
    // sides of a diagonal footpath and leave entire streets without entrances.
    let mut x = Vec2::X;
    for i in 0..3 {
        let j = (i + 1) % 3;
        if v[i].paint[1] * v[j].paint[1] > 0. {
            if let Some(axis) = (q[j] - q[i]).try_normalize() {
                x = axis;
                break;
            }
        }
    }
    let u = q.map(|p| Vec2::new(p.dot(x), p.dot(x.perp())));
    let lo = u[0].min(u[1]).min(u[2]);
    let hi = u[0].max(u[1]).max(u[2]);
    let c = (hi + lo) * 0.5;
    lots.insert(Rect {
        p: x * c.x + x.perp() * c.y,
        x,
        r: (hi - lo) * 0.5,
    });
    if tag != 27. {
        return;
    }
    for i in 0..3 {
        let j = (i + 1) % 3;
        let a = q[i];
        let b = q[j];
        if v[i].paint[1] * v[j].paint[1] <= 0. || a.distance(b) < 1.5 {
            continue;
        }
        let axis = (b - a).normalize();
        let n = axis.perp();
        if (a - q[(i + 2) % 3]).dot(n).abs() < 0.01 {
            continue;
        }
        let out = n * (a - q[(i + 2) % 3]).dot(n).signum();
        edges.push(Edge {
            a,
            b,
            out,
            width: v[i].paint[2],
        });
    }
}
fn sidewalk(m: &Mesh) -> (Vec<Edge>, Lots) {
    let mut edges = Vec::new();
    let mut lots = Lots::default();
    for s in &m.shells {
        lots.insert(Rect {
            p: s.center.xz(),
            x: s.axis,
            r: s.extent.xz() + 0.32,
        });
    }
    for tree in &m.street_trees {
        lots.insert(Rect {
            p: Vec3::from(tree.p).xz(),
            x: Vec2::X,
            r: Vec2::splat(0.78),
        });
    }
    for tri in m.indices.chunks_exact(3) {
        let v = m.vertices[tri[0] as usize];
        if (3.5..3.54).contains(&v.part)
            && matches!(v.paint[3] as i32, 7 | 9 | 16 | 18 | 19 | 24..=29 | 31)
        {
            frontage(
                &mut edges,
                &mut lots,
                [v, m.vertices[tri[1] as usize], m.vertices[tri[2] as usize]],
            );
        }
    }
    for path in sky_world::plan::lanes() {
        for seg in path.windows(2) {
            let [a, b] = [seg[0], seg[1]].map(Vec2::from);
            let Some(x) = (b - a).try_normalize() else {
                continue;
            };
            lots.insert(Rect {
                p: (a + b) * 0.5,
                x,
                r: Vec2::new(a.distance(b) * 0.5, 4.05),
            });
            for out in [-x.perp(), x.perp()] {
                edges.push(Edge {
                    a: a + out * 4.,
                    b: b + out * 4.,
                    out,
                    width: 1.,
                });
            }
        }
    }
    (edges, lots)
}
pub(super) fn place_plots(m: &mut Mesh) {
    let (edges, mut lots) = sidewalk(m);
    parcels::face_streets(m, &edges, &mut lots);
    let sites = sky_world::plan::plots()
        .filter(|p| p.kind == 3 && !sky_world::plan::in_centre(p.x, p.z, 17.));
    let mut aligned = 0;
    for mut o in sites {
        let p = Vec2::new(o.x, o.z);
        let mut best = f32::INFINITY;
        let mut axis = Vec2::from_angle(o.yaw);
        for e in &edges {
            let q = e.foot(p);
            if (p - q).dot(e.out) < 0. {
                continue;
            }
            let cost = (p - q).length() / (1. + 0.12 * e.width.min(6.));
            if cost < best
                && lots.free(Rect {
                    p,
                    x: e.out.perp(),
                    r: Vec2::new(o.width, o.depth) * 0.5,
                })
            {
                best = cost;
                axis = e.out.perp();
            }
        }
        if best.is_finite() {
            o.yaw = axis.y.atan2(axis.x);
            aligned += 1;
        }
        lots.insert(Rect {
            p,
            x: axis,
            r: Vec2::new(o.width, o.depth) * 0.5,
        });
        m.planned_building(o);
    }
    #[cfg(test)]
    eprintln!("Plaza aligned {aligned}/{}", m.shops.len());
    let _ = aligned;
}

fn seed_at(p: Vec2) -> usize {
    let a = (p.x as i32 as u32).wrapping_mul(0x9e3779b1);
    let b = (p.y as i32 as u32).wrapping_mul(0x27d4eb2f);
    (a ^ b.rotate_left(13)) as usize
}
fn walks(
    m: &mut Mesh,
    edges: &[Edge],
    lots: &mut Lots,
    homes: &std::collections::HashSet<[u32; 2]>,
) -> usize {
    // Find the closest open path outward from a facade to the paved verge.
    let mut cells: HashMap<_, Vec<Edge>> = HashMap::new();
    let key = |p: Vec2| (p / 48.).floor().as_ivec2();
    for &edge in edges {
        let steps = (edge.a.distance(edge.b) / 36.).ceil() as i32;
        for i in 0..steps {
            cells
                .entry(key(edge.a.lerp(edge.b, (i as f32 + 0.5) / steps as f32)))
                .or_default()
                .push(edge);
        }
    }
    let mut total = 0;
    let mut borders = 0;
    for i in 0..m.shells.len() {
        let shell = m.shells[i];
        let p = shell.center.xz();
        if homes.contains(&p.to_array().map(f32::to_bits))
            || p.y > 4200.
            || shell.extent.y < 1.49
            || shell.extent.x.min(shell.extent.z) < 3.2
        {
            continue;
        }
        let mut best = None;
        let mut limit = 33.;
        for x in -1..=1 {
            for z in -1..=1 {
                let Some(group) = cells.get(&(key(p) + glam::ivec2(x, z))) else {
                    continue;
                };
                for edge in group {
                    let q = edge.foot(p);
                    let Some(t) = (q - p).try_normalize() else {
                        continue;
                    };
                    if t.dot(edge.out) > -0.79 {
                        continue;
                    }
                    let axes = Vec2::new(t.dot(shell.axis), shell.axis.perp_dot(t)).abs();
                    let extent = shell.extent.xz() / axes.max(Vec2::splat(0.001));
                    let wall = extent.min_element();
                    let gap = q.distance(p) - wall;
                    if gap > limit || gap < 2.3 || axes.max_element() < 0.87 {
                        continue;
                    }
                    let wide = if shell.extent.y > 8. { 1.36 } else { 0.89 };
                    let start = p + t * wall;
                    let path = Rect {
                        p: (q + start) * 0.5,
                        x: -t.perp(),
                        r: Vec2::new(wide, gap * 0.5),
                    };
                    // The first metre belongs to the doorstep, the last to the curb.
                    let inner = Rect {
                        r: path.r - Vec2::new(0., 1.06),
                        ..path
                    };
                    if lots.free(inner) && path.buildable() {
                        limit = gap;
                        best = Some(path);
                    }
                }
            }
        }
        if let Some(path) = best {
            lots.insert(path);
            path.pad(m, if seed_at(p) % 3 == 0 { BRICK } else { STONE });
            // A planted edge, a garden wall or a small paved driveway.
            // Leave a gap for the front step, never place a hedge across a path.
            let seed = seed_at(p);
            for side in [-1., 1.] {
                let depth = (path.r.y - 1.).min(6.6);
                if depth < 1.1 {
                    continue;
                }
                let drive = side > 0. && depth > 2.66 && seed % 3 != 0;
                let w = if drive { 1.56 } else { 0.56 };
                let strip = Rect {
                    p: path.at(side * (path.r.x + w + 0.34), path.r.y - depth - 0.31),
                    r: Vec2::new(w, depth),
                    ..path
                };
                if !lots.free(strip) || !strip.buildable() {
                    continue;
                }
                lots.insert(strip);
                if drive {
                    strip.pad(m, [0.164, 0.159, 0.146, 46.]);
                    if seed % 4 != 0 {
                        strip.car(m, 0., 0., seed)
                    }
                } else {
                    let hedge = seed % 5 != 0;
                    let n = depth.ceil() as usize;
                    for i in 0..n {
                        let len = 2. * depth / n as f32;
                        let z = (i as f32 + 0.5) * len - depth;
                        let h = 0.63 + 0.39 * ((seed + i) % 7) as f32 / 7.;
                        strip.part(
                            m,
                            [0., -0.2, z],
                            [if hedge { 0.82 } else { 0.29 }, h, len + 0.03],
                            if hedge { HEDGE } else { STONE },
                        );
                    }
                }
                borders += 1;
            }
            total += 1;
        }
    }
    #[cfg(test)]
    eprintln!("{borders} garden strips/driveways");
    let _ = borders;
    total
}
pub(super) fn populate(m: &mut Mesh) {
    let start = m.vertices.len();
    let (edges, mut lots) = sidewalk(m);
    plaza::build(m, &mut lots);
    let homes = parcels::connect(m, &edges, &mut lots);
    parking::populate(m, &edges, &mut lots);
    let paths = walks(m, &edges, &mut lots, &homes);
    let mut count = [0; 7];
    let mut spacing = Lots::default();
    for e in &edges {
        let q = (e.a + e.b) * 0.5;
        if e.width == 8.5
            || super::district::downtown(q.x, q.y)
            || q.y > 4320.
            || q.x < 820.
            || e.width < 0.9
        {
            continue;
        }
        let seed = seed_at(q);
        let waterfront = e.width > 4.
            && [22., 54., 95., 141.].iter().any(|&d| {
                let w = q + e.out * d;
                bed(w.x, w.y) < sky_world::water(w.x as f64, w.y as f64) as f32
            });
        let kind = if waterfront && seed % 3 != 0 {
            2
        } else if e.width >= 2.6 && seed % 6 == 0 {
            1
        } else if e.width < 2.6 && seed % 4 == 0 {
            6
        } else if seed % 3 == 0 && e.width < 5. {
            0
        } else if e.width >= 2. && seed % 5 == 1 {
            5
        } else {
            3
        };
        let r = [
            Vec2::new(5.72, 3.68),
            Vec2::new(2.92, 1.27),
            Vec2::new(5.14, 2.61),
            Vec2::new(2.95, 1.57),
            Vec2::ZERO,
            Vec2::new(2.85, 1.38),
            Vec2::new(3.51, 2.93),
        ][kind];
        let patch = Rect {
            p: q + e.out * (r.y + 0.24),
            x: -e.out.perp(),
            r,
        };
        let gap = Rect {
            r: Vec2::splat([14., 43., 19., 14., 0., 21., 16.][kind]),
            ..patch
        };
        if super::district::downtown(patch.p.x, patch.p.y)
            || !spacing.free(gap)
            || !lots.free(patch)
            || !patch.buildable()
        {
            continue;
        }
        spacing.insert(gap);
        lots.insert(patch);
        patch.furnish(m, kind, seed);
        count[kind] += 1;
    }
    // Use the service strip outside the kerb, never the carriageway.
    let mut poles = Lots::default();
    let mut minor = 0usize;
    let mut trunks = 0usize;
    for e in &edges {
        let q = (e.a + e.b) * 0.5;
        if e.width == 8.5 || super::district::downtown(q.x, q.y) || q.y > 4300. || e.width < 1.6 {
            continue;
        }
        let lamp = Rect {
            p: q + e.out * 0.72,
            x: -e.out.perp(),
            r: Vec2::splat(0.42),
        };
        let zone = Rect {
            r: Vec2::splat(if e.width > 3. { 12. } else { 18. }),
            ..lamp
        };
        if super::district::downtown(lamp.p.x, lamp.p.y)
            || !poles.free(zone)
            || !lots.free(lamp)
            || !lamp.buildable()
            || super::dam06::on_new_road(lamp.p.x, lamp.p.y)
        {
            continue;
        }
        poles.insert(zone);
        lots.insert(lamp);
        let h = if e.width > 3. { 4.3 } else { 6.1 };
        lamp.part(m, [0., -0.19, 0.], [0.22, h + 0.19, 0.22], IRON);
        lamp.part(m, [0., h, -0.62], [0.19, 0.16, 1.48], IRON);
        // The 19.6 m boulevards use a 4.6 m footway. Keep every
        // pole there and light one in three elsewhere, even after a seek.
        let on = if e.width >= 4.5 {
            trunks += 1;
            true
        } else {
            minor += 1;
            minor % 3 == 1
        };
        lamp.part(
            m,
            [0., h - 0.12, -1.11],
            [0.32, 0.13, 0.61],
            [0.78, 0.51, 0.24, if on { 47. } else { 53. }],
        );
        // The last eight vertices are the luminaire itself, after grade
        // and orientation have been applied.
        if on {
            let lens = &m.vertices[m.vertices.len() - 8..];
            let center = (Vec3::from(lens[0].p) + Vec3::from(lens[7].p)) * 0.5;
            m.lamps.push(center.extend(lamp.ground(0., 0.).y));
        }
        count[4] += 1;
    }
    let _ = trunks;
    #[cfg(test)]
    {
        eprintln!(
            "Street lights: {trunks} arterial, {} of {minor} local",
            minor.div_ceil(3)
        );
        assert_eq!(m.lamps.len(), trunks + minor.div_ceil(3));
        assert!(m.lamps.iter().all(|l| (3.5..7.).contains(&(l.y - l.w))));
        eprintln!("Street sites: {paths} walks, {count:?} parking, shelters, kiosks, gardens, lights, cycle stands, allotments, {} vertices",m.vertices.len()-start);
        assert!(m.vertices[start..]
            .iter()
            .all(|v| Vec3::from(v.p).is_finite()));
    }
    let _ = (start, count, paths);
}
#[test]
fn rotated_site_clearance() {
    let mut lots = Lots::default();
    let a = Rect {
        p: Vec2::new(31., -1.),
        x: Vec2::new(0.6, 0.8),
        r: Vec2::new(10., 2.),
    };
    lots.insert(a);
    assert!(!lots.free(Rect {
        p: a.at(8., 3.),
        x: a.x.perp(),
        ..a
    }));
    assert!(lots.free(Rect {
        p: a.at(2., 5.),
        ..a
    }));
}
