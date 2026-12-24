//! Shop forecourts. Work in the actual facade frame, after all residential
//! accesses are reserved but before placing incidental street furniture.
use super::*;

const PITCH: f32 = 2.85;
const CONCRETE: Pigment = [0.42, 0.399, 0.35, 46.];
use crate::world::APRON_CONCRETE;
const PAINT: Pigment = [0.94, 0.93, 0.84, 0.];
const YELLOW: Pigment = [0.93, 0.56, 0.046, 0.];

fn site(shop: Rect, lots: &Lots) -> Option<(Rect, usize, f32)> {
    for count in [6, 4, 3, 2] {
        for axis in [shop.x, shop.x.perp(), -shop.x.perp(), -shop.x] {
            let normal = axis.perp();
            for shift in [0., -3., 3., -6., 6.] {
                let r = Rect {
                    p: shop.p + normal * (shop.span(normal) + 7.95) + axis * shift,
                    x: axis,
                    r: Vec2::new(PITCH * count as f32 * 0.5 + 0.62, 6.25),
                };
                if !lots.free(r) {
                    continue;
                }
                let mut lift = 0.14f32;
                let grade = r.grade();
                if grade.x.hypot(grade.z) > 0.165 || !parcels::terrain_clear(r, 0.48) {
                    continue;
                }
                for i in -4..=4 {
                    for j in -3..=3 {
                        let x = i as f32 * r.r.x / 4.;
                        let z = j as f32 * r.r.y / 3.;
                        let p = r.ground(x, z);
                        lift = lift.max(p.y - grade.dot(Vec3::new(x, 1., z)) + 0.14);
                    }
                }
                if lift < 0.75 {
                    return Some((r, count, lift));
                }
            }
        }
    }
    None
}

fn furnish(m: &mut Mesh, r: Rect, n: usize, lift: f32, gate: i32) -> usize {
    let start = m.vertices.len();
    let seed = seed_at(r.p);
    let w = r.r.x;
    // A pale raised walk backs each row. Leave the street edge open for
    // two-way circulation and keep a pedestrian opening in the shop rail.
    r.part(m, [0., -1., 0.], [2. * w, 1., 12.5], CONCRETE);
    r.part(
        m,
        [0., 0., 0.71],
        [2. * w - 0.44, 0.034, 10.99],
        APRON_CONCRETE,
    );
    r.part(m, [0., 0., -5.5], [w * 2., 0.15, 1.5], CONCRETE);
    for s in [-1., 1.] {
        let x = s * (w - 0.13);
        let open = s as i32 == gate;
        let (mid, len) = if open { (-2.5, 7.5) } else { (0., 12.5) };
        r.part(m, [x, 0., mid], [0.26, 0.19, len], STONE);
        for z in [-6., -3., 0., 3., 6.] {
            if open && z > 0. {
                continue;
            }
            r.part(m, [x, 0.16, z], [0.13, 1.08, 0.13], IRON);
        }
        for y in [0.54, 1.08] {
            r.part(m, [x, y, mid], [0.086, 0.092, len - 0.38], IRON);
            r.part(
                m,
                [s * (w + 1.) * 0.5, y, -6.],
                [w - 1., 0.092, 0.086],
                IRON,
            );
        }
        for a in [1., w * 0.55] {
            r.part(m, [s * a, 0.14, -6.], [0.13, 1.1, 0.13], IRON);
        }
        r.part(
            m,
            [x, 0.88, if open { 0. } else { 6. }],
            [0.15, 0.24, 0.15],
            YELLOW,
        );
        if open {
            continue;
        }
        r.part(m, [s * (w - 1.5), 0.04, 5.83], [2.38, 0.018, 0.15], YELLOW);
    }
    // Fill the full storefront return underneath the pedestrian gate.
    r.part(m, [0., -0.72, -7.1], [2. * w, 0.715, 1.75], CONCRETE);
    // A concrete strip between the pedestrian gate and the shop step.
    r.part(m, [0., -0.56, -7.1], [2.22, 0.71, 1.74], CONCRETE);
    let mut parked = 0;
    for j in 0..=n {
        let x = (j as f32 - n as f32 * 0.5) * PITCH;
        r.part(m, [x, 0.036, -2.05], [0.17, 0.015, 5.29], BAY_LINE);
        if j == n {
            break;
        }
        let x = x + PITCH * 0.5;
        r.part(m, [x, 0.036, -4.36], [1.64, 0.13, 0.23], CONCRETE);
        r.part(m, [x, 0.036, 0.52], [1.12, 0.016, 0.13], PAINT);
        if (j + seed) % 4 == 0 {
            continue;
        }
        let car = m.vertices.len();
        r.car(m, x, -2., seed + j * 3);
        let trim = [0.018, 0.024, 0.028, 0.];
        // Axles share their inboard faces under the car.
        for wheel in [-1.34, 1.34] {
            r.part(m, [x, 0., wheel - 2.], [1.95, 0.49, 0.57], trim);
        }
        r.part(m, [x, 0.44, 0.16], [0.51, 0.15, 0.05], PAINT);
        r.part(m, [x, 0.47, -4.16], [0.79, 0.23, 0.06], IRON);
        for v in &mut m.vertices[car..] {
            v.p[1] += 0.034;
        }
        for s in [-1., 1.] {
            r.part(m, [x + s * 0.63, 0.63, 0.15], [0.39, 0.16, 0.045], RED);
            r.part(m, [x + s * 0.63, 0.63, -4.15], [0.39, 0.16, 0.045], PAINT);
        }
        parked += 1;
    }
    for k in -1..=1 {
        r.part(
            m,
            [k as f32 * 1.64, 0.038, 3.46],
            [0.98, 0.015, 0.145],
            YELLOW,
        );
    }
    for v in &mut m.vertices[start..] {
        v.p[1] += lift - 0.094;
    }
    parked
}

// City construction precedes streamed terrain. Share a narrow clearance mask
// with the forest workers so a late tile cannot regrow through a driveway.
static DRIVES: std::sync::OnceLock<Lots> = std::sync::OnceLock::new();
pub(in crate::world) fn on_drive(x: f32, z: f32) -> bool {
    DRIVES.get().is_some_and(|mask| {
        !mask.free(Rect {
            p: Vec2::new(x, z),
            x: Vec2::X,
            r: Vec2::splat(3.5),
        })
    })
}

// Limit candidate turns to the service aisle or an open outer edge.
// Once a link is proven it can serve as the access for a neighbouring lot.
fn approach(r: Rect, edges: &[Edge], obstacles: &Lots) -> Option<(i32, Vec<Rect>)> {
    let mut best = 175.;
    let mut choice = None;
    for gate in [0, 1, -1] {
        let forward = if gate == 0 {
            r.x.perp()
        } else {
            r.x * gate as f32
        };
        let start = if gate == 0 {
            r.at(0., r.r.y)
        } else {
            r.at(r.r.x * gate as f32, 3.5)
        };
        let mut candidates = Vec::new();
        for &edge in edges {
            let end = edge.foot(start);
            let dist = start.distance(end);
            if dist >= best || dist < 0.1 || (end - start).dot(edge.out) > 0.1 {
                continue;
            }
            candidates.push((dist, edge));
        }
        candidates.sort_by(|a, b| a.0.total_cmp(&b.0));
        for (dist, edge) in candidates.into_iter().take(18) {
            if dist >= best {
                break;
            }
            for advance in [0., 5., 12., 24., 38., 52., 65., 95.] {
                let pivot = start + forward * advance;
                let foot = edge.foot(pivot);
                for delta in [0., -9., 9., -21., 21., -35., 35., -54., 54.] {
                    let end = edge.foot(foot + edge.out.perp() * delta);
                    let dir = end - pivot;
                    let len = dir.length();
                    let cost = advance + len + if advance > 0. { 3. } else { 0. };
                    if cost >= best
                        || len < 0.1
                        || dir.dot(forward) < len * (if advance > 0. { -0.19 } else { 0.65 })
                    {
                        continue;
                    }
                    let mut path = vec![parcels::segment(
                        start,
                        if advance > 0. { pivot } else { end },
                        1.92,
                    )];
                    if advance > 0. {
                        path.push(parcels::segment(pivot, end, 1.92));
                    }
                    // Join flush to the surveyed kerb. Its proxy extends beyond
                    // the road edge, so stop the clearance box before the lip.
                    if path.iter().enumerate().any(|(i, &s)| {
                        let inset = if i + 1 == path.len() {
                            0.36f32.min(s.r.y * 0.48)
                        } else {
                            0.
                        };
                        let check = Rect {
                            p: s.at(0., -inset),
                            r: s.r - Vec2::Y * inset,
                            ..s
                        };
                        !obstacles.free(check) || !parcels::terrain_clear(s, 0.58)
                    }) {
                        continue;
                    }
                    best = cost;
                    choice = Some((gate, path));
                }
            }
        }
    }
    choice
}

fn drive(m: &mut Mesh, path: Rect, r: Rect, lift: f32, gate: Option<i32>) {
    let grade = r.grade();
    let steps = (path.r.y / 1.4).ceil().max(1.) as i32;
    let row = |i: i32| {
        let t = i as f32 / steps as f32;
        [-1.92, -1.72, 1.72, 1.92].map(|x| {
            // Align the driveway mouth with the lot edge. A rotated road
            // cross-section would otherwise leave a pointed concrete overlap.
            let mut p = path.ground(x, (2. * t - 1.) * path.r.y + 0.1 * t - 0.4 * (1. - t));
            if i == 0 {
                if let Some(side) = gate {
                    p = if side == 0 {
                        r.ground(x, r.r.y - 0.08)
                    } else {
                        r.ground((r.r.x - 0.24) * side as f32, 3.5 - x * side as f32)
                    };
                }
            }
            let u = p.xz() - r.p;
            let y = grade.dot(Vec3::new(u.dot(r.x), 1., u.dot(r.x.perp()))) + lift + 0.04;
            let join = (1. - t * path.r.y * 0.55).max(0.);
            p.with_y((p.y + 0.108).max(y * join + (p.y + 0.108) * (1. - join)))
        })
    };
    let mut a = row(0);
    for i in 1..=steps {
        let b = row(i);
        for k in 0..3 {
            m.face(
                [a[k], b[k], b[k + 1], a[k + 1]],
                if k == 1 { APRON_CONCRETE } else { STONE },
                3.51,
            );
        }
        a = b;
    }
}

// Infill a shop's street frontage up to the kerb rather than leaving a
// grass verge on either side of the access. Only widen direct entrances;
// stop at an occupied strip to protect neighbours' fences and paths.
fn forecourt(
    m: &mut Mesh,
    r: Rect,
    path: Rect,
    lift: f32,
    side: i32,
    lots: &mut Lots,
    drives: &mut Lots,
) {
    let (forward, start, limits) = if side == 0 {
        (r.x.perp(), r.at(0., r.r.y), [-r.r.x, r.r.x])
    } else {
        let dir = r.x * side as f32;
        let ends = if side > 0 {
            [-2.75, 9.75]
        } else {
            [-9.75, 2.75]
        };
        (dir, r.at(r.r.x * side as f32, 3.5), ends)
    };
    let across = -forward.perp();
    let distance = path.r.y * 2.;
    let dir = path.x.perp();
    if distance > 29. || dir.dot(forward) < 0.9 {
        return;
    }
    let g = r.grade();
    let n = (distance / 3.5).ceil().max(1.) as i32;
    for extent in limits {
        let sign = extent.signum();
        let mut outer = extent.abs();
        while outer > 2.35 {
            let strip = parcels::segment(
                start + across * sign * outer,
                start + dir * distance + path.x * sign * outer,
                0.15,
            );
            // Leave generous space for buildings at either end of the block.
            let mid = strip.p;
            let probe = Rect {
                p: mid,
                x: strip.x,
                r: Vec2::new((outer - 2.) * 0.5, (strip.r.y - 0.6).max(0.1)),
            };
            let probe = Rect {
                p: probe.p - strip.x * sign * probe.r.x,
                ..probe
            };
            if lots.free(probe) && parcels::terrain_clear(strip, 0.6) {
                let row = |i: i32| {
                    let t = i as f32 / n as f32;
                    [1.88, outer].map(|a| {
                        let left = start + across * sign * a;
                        let end = start + dir * (distance + 0.32) + path.x * sign * a;
                        let p = left.lerp(end, t);
                        let u = left - r.p;
                        let top = g.dot(Vec3::new(u.dot(r.x), 1., u.dot(r.x.perp()))) + lift;
                        let h = bed(p.x, p.y) + 0.088;
                        Vec3::new(
                            p.x,
                            h + (top - h) * (1. - t) * (1. - t * distance / 4.).max(0.),
                            p.y,
                        )
                    })
                };
                for i in 0..n {
                    let [a, b] = row(i);
                    let [c, d] = row(i + 1);
                    let mut corners = [a, c, d, b];
                    if sign < 0. {
                        corners.reverse();
                    }
                    m.face(corners, APRON_CONCRETE, 3.51);
                }
                lots.insert(probe);
                drives.insert(probe);
                break;
            }
            outer -= 1.4;
        }
    }
}

pub(super) fn populate(m: &mut Mesh, edges: &[Edge], lots: &mut Lots) {
    let shops = std::mem::take(&mut m.shops);
    let mut stats = [0; 4];
    let mut obstacles = Lots::default();
    for s in &m.shells {
        obstacles.insert(Rect {
            p: s.center.xz(),
            x: s.axis,
            r: s.extent.xz() + 0.22,
        });
    }
    super::plaza::reserve(&mut obstacles);
    let mut sites = Vec::new();
    for entry in &shops {
        if let Some(site) = site(entry.house, lots) {
            lots.insert(site.0);
            sites.push((site, entry.house));
        }
    }
    let mut drives = Lots::default();
    let mut links = Vec::new();
    for &((r, _, _), _) in &sites {
        // Block the parked cars and the back rail, not the open aisle.
        obstacles.insert(Rect {
            p: r.at(0., -2.65),
            r: Vec2::new(r.r.x, 3.5),
            ..r
        });
    }
    // Establish direct connections first. A second pass can use a proven
    // neighbouring access regardless of plot enumeration order.
    let mut pending = sites;
    for pass in 0..3 {
        for ((mut r, mut n, mut lift), shop) in std::mem::take(&mut pending) {
            let mut gate = 0;
            let mut access = approach(r, if pass == 0 { edges } else { &links }, &obstacles);
            // If the frontage is boxed in, move the entire lot to an open side.
            if access.is_none() && pass == 2 {
                for axis in [shop.x.perp(), -shop.x.perp(), -shop.x] {
                    let rotated = Rect {
                        p: shop.p,
                        x: axis,
                        r: Vec2::new(shop.span(axis), shop.span(axis.perp())),
                    };
                    if let Some(other) = site(rotated, lots) {
                        access = approach(other.0, edges, &obstacles)
                            .or_else(|| approach(other.0, &links, &obstacles));
                        if access.is_some() {
                            (r, n, lift) = other;
                            lots.insert(r);
                            break;
                        }
                    }
                }
            }
            if let Some((side, paths)) = access {
                gate = side;
                if paths.len() == 1 {
                    forecourt(m, r, paths[0], lift, side, lots, &mut drives);
                }
                for (j, path) in paths.into_iter().enumerate() {
                    drive(
                        m,
                        path,
                        if j == 0 { r } else { path },
                        if j == 0 { lift } else { 0.084 },
                        (j == 0).then_some(side),
                    );
                    drives.insert(path);
                    lots.insert(path);
                    for sign in [-1., 1.] {
                        links.push(Edge {
                            a: path.at(0., -path.r.y),
                            b: path.at(0., path.r.y),
                            out: path.x * sign,
                            width: 1.92,
                        });
                    }
                }
                stats[3] += 1;
            } else if pass < 2 {
                pending.push(((r, n, lift), shop));
                continue;
            }
            let cars = furnish(m, r, n, lift, gate);
            stats[0] += 1;
            stats[1] += n;
            stats[2] += cars;
        }
    }
    m.street_trees.retain(|v| {
        drives.free(Rect {
            p: Vec3::from(v.p).xz(),
            x: Vec2::X,
            r: Vec2::splat(2.),
        })
    });
    let _ = DRIVES.set(drives);
    #[cfg(test)]
    {
        eprintln!("Parking {:?} for {} shops", stats, shops.len());
        if !shops.is_empty() {
            let merged = sky_world::plan::plots()
                .filter(|p| p.kind == 3 && sky_world::plan::in_centre(p.x, p.z, 17.))
                .count();
            assert_eq!(shops.len() + merged, 180);
            assert_eq!(stats[0], shops.len());
            assert_eq!(stats[3], shops.len());
            assert!(
                stats[1] >= 5 * shops.len() && stats[2] >= 3 * shops.len() && stats[2] < stats[1]
            );
        }
    }
    let _ = stats;
}
