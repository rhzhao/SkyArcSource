//! Parcel groups served by one shared circulation aisle. Local +Z meets
//! the surveyed road. Parking geometry, paint and cars use the same grade.
use super::*;
use crate::world::APRON_CONCRETE;
use sky_world::plan::{front_kerb, side_kerb, Centre, CENTRES, CORNER_SHOP};
const WALK: Pigment = [0.46, 0.432, 0.39, 46.];
const WHITE: Pigment = [0.93, 0.92, 0.86, 0.];
const YELLOW: Pigment = [0.93, 0.53, 0.055, 0.];
const GLASS: Pigment = [0.034, 0.081, 0.11, 32.];

fn floor(s: Centre) -> Rect {
    Rect {
        p: s.pos.into(),
        r: s.half.into(),
        x: Vec2::from_array(s.axis).normalize(),
    }
}
pub(super) fn reserve(lots: &mut Lots) {
    for s in CENTRES {
        lots.insert(floor(s));
    }
    lots.insert(junction());
}

// Rigid, flat roofs. The concrete foundation sinks below the uphill edge.
fn shop(m: &mut Mesh, b: Rect, height: f32, paint: Pigment) {
    let first_index = m.indices.len();
    let w = b.r.x;
    let d = b.r.y;
    let g = b.grade();
    let y = g.y + 0.34 + w * g.x.abs() + d * g.z.abs();
    let axis = Vec3::new(b.x.x, 0., b.x.y);
    let origin = Vec3::new(b.p.x, y, b.p.y);
    let color = [0.43, 0.36, 0.305, 0.];
    m.reflector(
        origin + Vec3::Y * (height * 0.5),
        Vec3::new(2. * w, height, 2. * d),
        axis,
        color,
    );
    let first = m.vertices.len();
    let mut piece = |x, y, z, a, h, l, t| {
        super::super::expansion::trim(m, Vec3::new(x, y, z), Vec3::new(a, h, l), t)
    };
    piece(
        0.,
        height * 0.5 - 5.,
        0.,
        2. * w,
        height + 10.,
        2. * d,
        color,
    );
    piece(0., height, 0., w * 2. + 0.58, 0.42, 2. * d + 0.54, WALK);
    for side in [-1., 1.] {
        piece(0., height + 0.46, d * side, w * 2., 0.55, 0.26, STONE);
        piece(side * w, height + 0.46, 0., 0.27, 0.55, d * 2., STONE);
        piece(side * (w + 0.06), 2., 0., 0.16, 4., d * 1.7, GLASS);
    }
    let n = (2. * w / 10.).round().max(1.) as i32;
    let pitch = 2. * w / n as f32;
    for i in 0..n {
        let u = -w + pitch * (i as f32 + 0.5);
        let sign = if i % 3 == 1 { BRICK } else { paint };
        let ground = g.x * u + g.z * d + g.y - y;
        piece(u, ground + 2.1, d + 0.1, pitch - 0.3, 4.1, 0.23, GLASS);
        piece(u, ground + 4.8, d + 0.38, pitch - 0.12, 1.46, 0.85, sign);
        piece(u, ground + 4., d + 1.17, pitch, 0.25, 2.45, sign);
        piece(u, ground + 4.85, d + 0.832, pitch * 0.44, 0.51, 0.14, WHITE);
        for k in -2..=2 {
            piece(
                u + k as f32 * pitch * 0.206,
                ground + 2.,
                d + 0.245,
                0.12,
                4.,
                0.12,
                STONE,
            );
        }
        piece(u - pitch * 0.5, ground + 2., d + 2., 0.32, 4.2, 0.32, STONE);
        piece(u, height + 0.63, -1., 3.5, 0.8, 2.55, IRON);
        for k in [-1., 1.] {
            piece(u + k * 0.8, height + 1.1, -1., 1.28, 0.16, 1.75, STONE);
        }
        piece(u, height + 0.31, d * 0.55, pitch * 0.7, 0.16, 1.27, GLASS);
        piece(u, height + 0.34, -d * 0.55, 0.25, 0.2, d * 0.84, IRON);
    }
    for v in &mut m.vertices[first..] {
        let [x, y, z] = v.p;
        v.p = (origin + axis * x + Vec3::Y * y + axis.cross(Vec3::Y) * z).to_array();
        v.part = 3.52;
    }
    m.day_site(first_index, "plaza", origin, 0);
}

// Frontage on the east arm of the T where Cape Lane meets Stadium Street.
fn junction() -> Rect {
    floor(CORNER_SHOP)
}

#[cfg(test)]
fn street_end(p: Vec2) -> Vec2 {
    let mut best = f32::INFINITY;
    let mut target = p;
    for seg in sky_world::plan::lanes()
        .iter()
        .flat_map(|path| path.windows(2))
    {
        let [a, b] = [seg[0], seg[1]].map(Vec2::from);
        let d = b - a;
        if d.length_squared() < 0.01 {
            continue;
        }
        let q = a + d * ((p - a).dot(d) / d.length_squared()).clamp(0., 1.);
        let dist = q.distance(p);
        if dist < best {
            best = dist;
            target = q;
        }
    }
    target
}

// Follow the road boundary instead of drawing a driveway across leftover
// grass. The road deck starts 16 cm above the survey. Tuck the last half
// metre of pavement under it, keeping the continuous pale public kerb.
fn extensions(m: &mut Mesh, lots: &mut Lots, b: Rect, id: usize) -> (usize, usize) {
    let (w, d) = (b.r.x, b.r.y);
    let side = if id == 3 { -1. } else { 1. };
    let g = b.grade();
    let point = |x: f32, z: f32| {
        let p = b.ground(x, z);
        let deck = if id == 3 {
            g.y + x * g.x + z * g.z + 0.334
        } else {
            let s = CENTRES[id];
            s.elevation + x * s.slope[0] + z * s.slope[1] + 0.314
        };
        let run = (x.abs() - w).max(z - d).max(0.);
        let margin = (front_kerb(id, x) - z).min(if id == 2 {
            100.
        } else {
            (side_kerb(id, z) - x) * side
        });
        let t = (run / (run + margin.max(0.)).max(0.01)).min(1.);
        let ground = p.y + 0.105 + 0.089 * (margin * 0.5).clamp(0., 1.);
        p.with_y(ground + (deck - ground) * (1. - t) * (1. - run / 4.).max(0.))
    };
    // Sweep parallel to each exposed edge, sharing the sloping seam at the corner.
    let far = front_kerb(id, side * w);
    let side_steps = (((side * side_kerb(id, far) - w).max(side * side_kerb(id, -d) - w) / 3.)
        .ceil() as i32)
        .max(6);
    let front_steps = [10, 2, 18, 2][id];
    for front in [true, false] {
        if !front && id == 2 {
            continue;
        }
        let (start, end, bands) = if front {
            (-w, w, front_steps)
        } else {
            (-d, d, side_steps)
        };
        let steps = ((end - start) / 3.).ceil() as i32;
        let section = |i: i32, j: i32| {
            let a = start + (end - start) * i as f32 / steps as f32;
            let t = j as f32 / bands as f32;
            if front {
                let x = side * a;
                point(x, d + t * (front_kerb(id, x) - d))
            } else {
                point(side * w + t * (side_kerb(id, a) - side * w), a)
            }
        };
        for i in 0..steps {
            let a = section(i, 0).xz();
            let c = section(i, bands).xz();
            lots.insert(parcels::segment(a, c, 1.7));
            for j in 0..bands {
                let mut quad = [
                    section(i, j),
                    section(i, j + 1),
                    section(i + 1, j + 1),
                    section(i + 1, j),
                ];
                if front == (side < 0.) {
                    quad.reverse();
                }
                m.face(quad, APRON_CONCRETE, 3.53);
            }
        }
    }
    if id != 2 {
        // Extend the side strip to the miter where it meets the front strip.
        let n = side_steps;
        let h = front_steps;
        let q = |i: i32, j: i32| {
            let z = d + (far - d) * j as f32 / h as f32;
            point(
                side * w + (side_kerb(id, z) - side * w) * i as f32 / n as f32,
                z,
            )
        };
        for i in 0..n {
            for j in 0..h {
                let mut quad = [q(i, j), q(i, j + 1), q(i + 1, j + 1), q(i + 1, j)];
                if side < 0. {
                    quad.reverse();
                }
                m.face(quad, APRON_CONCRETE, 3.53);
            }
        }
    }
    // Service-side short-stay spaces. Locally conform the bay markings and
    // undercarriages to the same elevation profile as the sloped apron.
    let (mut extra, mut parked) = (0, 0);
    let mut row = |x: f32, z: f32, count: usize| {
        extra += count;
        let start = m.vertices.len();
        for i in 0..=count {
            let u = x + 2.84 * i as f32;
            b.part(m, [u, 0.062, z], [0.17, 0.026, 5.2], BAY_LINE);
            if i < count && i % 4 != 1 {
                b.car(m, u + 1.42, z, i + id);
                parked += 1;
            }
        }
        for v in &mut m.vertices[start..] {
            let q = Vec3::from(v.p).xz() - b.p;
            let (u, t) = (q.dot(b.x), q.dot(b.x.perp()));
            v.p[1] += point(u, t).y - g.y - g.x * u - g.z * t - 0.094;
        }
    };
    if id == 0 {
        row(81., -11., 5);
        row(81., 6., 6);
        row(81., 22., 8);
        row(81., 39., 9);
        row(-62., 60., 8);
    }
    if id == 3 {
        row(-30., -9., 5);
    }
    (extra, parked)
}

fn corner_store(m: &mut Mesh, lots: &mut Lots) {
    let b = junction();
    let first = m.vertices.len();
    b.part(m, [0., -1.1, 0.], [30., 1.1, 28.], APRON_CONCRETE);
    b.part(m, [0., 0., -6.], [28.5, 0.14, 15.], WALK);
    for i in 0..=6 {
        let x = -13. + 2.74 * i as f32;
        b.part(m, [x, 0.02, 4.6], [0.17, 0.02, 5.1], BAY_LINE);
        if i < 6 && i != 2 {
            b.car(m, x + 1.37, 4.6, i as usize);
        }
    }
    // Keep the street edge paved, with inset concrete wheel stops.
    for i in 0..6 {
        b.part(
            m,
            [-11.63 + 2.74 * i as f32, 0.02, 2.46],
            [1.56, 0.16, 0.18],
            WALK,
        );
    }
    for i in 0..6 {
        b.part(
            m,
            [6. + i as f32 * 1.2, 0.02, 1.6],
            [0.63, 0.022, 2.38],
            WHITE,
        );
    }
    for v in &mut m.vertices[first..] {
        v.p[1] += 0.24;
        v.part = 3.52;
    }
    let (extra, parked) = extensions(m, lots, b, 3);
    #[cfg(test)]
    eprintln!("Corner {} bays {} cars", 6 + extra, 5 + parked);
    let _ = (extra, parked);
    shop(
        m,
        Rect {
            p: b.at(0., -7.7),
            x: b.x,
            r: Vec2::new(13., 5.),
        },
        6.6,
        RED,
    );
}

pub(super) fn build(m: &mut Mesh, lots: &mut Lots) {
    reserve(lots);
    corner_store(m, lots);
    for (id, site) in CENTRES.into_iter().enumerate() {
        let b = floor(site);
        let (w, d) = (b.r.x, b.r.y);
        let first = m.vertices.len();
        let block = |x: f32, z: f32, dx: f32, dz: f32| Rect {
            p: b.at(x, z),
            x: b.x,
            r: Vec2::new(dx, dz),
        };
        b.part(m, [0., -1.65, 0.], [2. * w, 1.65, 2. * d], APRON_CONCRETE);
        b.part(m, [0., 0., -d + 14.], [2. * w - 2., 0.15, 26.], WALK);
        b.part(m, [-w + 13., 0., 10.], [24., 0.15, 2. * d - 26.], WALK);
        // Two shared approaches with a centre break for the pedestrian spine.
        for x in [-w + 30., w - 30.] {
            for i in 0..6 {
                b.part(
                    m,
                    [x - 3.8 + i as f32 * 1.49, 0.024, d - 4.],
                    [0.73, 0.018, 2.8],
                    WHITE,
                );
            }
        }
        for (a, c) in [(-w, -w + 25.), (-w + 35., w - 35.), (w - 25., w)] {
            b.part(m, [(a + c) * 0.5, 0., d - 1.5], [c - a, 0.14, 3.], WALK);
            b.part(
                m,
                [(a + c) * 0.5, 0.14, d - 0.45],
                [c - a, 0.72, 0.15],
                IRON,
            );
        }
        let mut bays = 0;
        let mut vehicles = 0;
        let rows = if d > 50. { 4 } else { 3 };
        let base = -d + 36.;
        let spacing = (d - 17. - base) / (rows as f32 - 1.);
        let count = ((w - 29.) / 2.78).floor() as i32;
        for row in 0..rows {
            let z = base + row as f32 * spacing;
            for side in [-1., 1.] {
                let x = 11. + side * (count as f32 * 1.39 + 4.75);
                let lane = block(x, z, count as f32 * 1.39, 5.13);
                for s in [-1., 1.] {
                    let cut = if side > 0. && row == rows - 1 { 4 } else { 0 };
                    for i in 0..=count - cut {
                        let u = (i as f32 - count as f32 * 0.5) * 2.78;
                        b.part(
                            m,
                            [x + u, 0.012, z + s * 2.67],
                            [0.17, 0.022, 5.11],
                            BAY_LINE,
                        );
                        if i == count - cut {
                            break;
                        }
                        bays += 1;
                        let seed = seed_at(lane.at(u, s * 2.7));
                        if seed % 10 < (if row == 0 { 2 } else { 4 }) {
                            continue;
                        }
                        b.car(m, x + u + 1.39, z + s * 2.8, seed / 17);
                        vehicles += 1;
                    }
                }
                let cut = if side > 0. && row == rows - 1 {
                    4. * 2.78
                } else {
                    0.
                };
                b.part(
                    m,
                    [x - 0.5 * cut, 0.01, z],
                    [2. * lane.r.x - cut, 0.033, 0.174],
                    YELLOW,
                );
                for u in [-lane.r.x - 1., lane.r.x + 1. - cut] {
                    b.part(m, [x + u, 0., z], [1.7, 0.19, 10.6], WALK);
                    b.part(m, [x + u, 0.17, z], [1.38, 0.55, 9.6], HEDGE);
                    b.part(m, [x + u, 0., z], [0.19, 7.1, 0.19], IRON);
                    b.part(m, [x + u, 7., z], [2.25, 0.19, 0.45], IRON);
                }
            }
        }
        for k in -7..=7 {
            b.part(
                m,
                [10., 0.012, k as f32 * 4. + 8.],
                [0.19, 0.02, 2.23],
                YELLOW,
            );
        }
        // Keep the entire deck on a single shallow plane, including paint.
        let g = b.grade();
        for v in &mut m.vertices[first..] {
            if v.paint == APRON_CONCRETE || v.paint == WALK {
                v.part = 3.53;
            }
            let [x, z] = site.local(v.p[0], v.p[2]);
            v.p[1] +=
                site.elevation - g.y + 0.22 + (site.slope[0] - g.x) * x + (site.slope[1] - g.z) * z;
        }
        let (extra, parked) = extensions(m, lots, b, id);
        bays += extra;
        vehicles += parked;
        let tint = [RED, BLUE, BRICK][id];
        shop(m, block(0., -d + 12., w - 3., 10.), 9., tint);
        let mut anchor = block(-w + 11., 10., d - 15., 9.);
        anchor.x = -b.x.perp();
        shop(m, anchor, 11., BLUE);
        // Freestanding pad at the street corner, long face parallel to the road.
        let corner = block(w - 13., d - 7.1, 10., 3.85);
        shop(m, corner, 6.2, BRICK);
        #[cfg(test)]
        eprintln!("Plaza {id} {bays} bays {vehicles} cars");
        let _ = (bays, vehicles);
    }
}

#[test]
fn shop_access_meets_frontage() {
    for (id, b) in CENTRES
        .map(floor)
        .into_iter()
        .chain([junction()])
        .enumerate()
    {
        let mut surface = Mesh::default();
        let mut lots = Lots::default();
        let (extra, parked) = extensions(&mut surface, &mut lots, b, id);
        assert!(parked <= extra);
        let mut paved_vertices = 0;
        for v in surface
            .vertices
            .iter()
            .filter(|v| v.paint == APRON_CONCRETE)
        {
            assert!(v.n[1] > 0., "inverted apron at site {id}, {:?}", v.p);
            assert!(
                sky_world::plan::on_plot(v.p[0], v.p[2]),
                "unprotected apron {:?}",
                v.p
            );
            paved_vertices += 1;
        }
        assert!(paved_vertices > 0);
        let front = b.at(0., b.r.y);
        let normal = b.x.perp();
        let foot = street_end(front);
        assert!((foot - front).normalize().dot(normal) > 0.999);
        for x in if b.r.x < 20. {
            vec![8.]
        } else {
            vec![30. - b.r.x, b.r.x - 30.]
        } {
            let p = b.at(x, b.r.y);
            let q = street_end(p);
            assert!((5.0..23.).contains(&q.distance(p)));
            assert!((q - p).dot(normal) > 3.);
            assert!(bed(p.x, p.y) > 1. && bed(q.x, q.y) > 1.);
        }
    }
}
