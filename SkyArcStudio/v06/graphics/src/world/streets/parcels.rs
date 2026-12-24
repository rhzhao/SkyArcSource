//! Front steps in both housing generators are centered on local +Z.
//! Populate access first so neither parcel fences nor street furniture block it.
use super::*;
use std::collections::HashSet;

#[derive(Clone, Copy)]
pub(in crate::world) struct Entry {
    pub(super) house: Rect,
    source: &'static str,
}
impl Entry {
    pub(in crate::world) fn adjust(&mut self,c:crate::world::buildings::Change){
        self.house.p+=c.delta.xz();self.house.r*=c.scale;
        self.house.x=Vec2::from_angle(c.angle).rotate(self.house.x);
    }
    pub(in crate::world) fn new(p: Vec3, x: Vec3, w: f32, d: f32, source: &'static str) -> Self {
        Self {
            house: Rect {
                p: p.xz(),
                x: x.xz(),
                r: Vec2::new(w, d) * 0.5,
            },
            source,
        }
    }
}
pub(super) fn segment(a: Vec2, b: Vec2, width: f32) -> Rect {
    let dir = (b - a).try_normalize().unwrap_or(Vec2::X);
    Rect {
        p: (a + b) * 0.5,
        x: -dir.perp(),
        r: Vec2::new(width, a.distance(b) * 0.5),
    }
}
fn blockers(m: &Mesh) -> Lots {
    let mut obstacles = Lots::default();
    for s in &m.shells {
        obstacles.insert(Rect {
            p: s.center.xz(),
            x: s.axis,
            r: s.extent.xz(),
        });
    }
    for tree in &m.street_trees {
        obstacles.insert(Rect {
            p: Vec3::from(tree.p).xz(),
            x: Vec2::X,
            r: Vec2::splat(0.33),
        });
    }
    super::plaza::reserve(&mut obstacles);
    obstacles
}
// Orient the *whole* house before creating the foundation, windows, door,
// shell and yard. Keep the previous orientation if the rotated parcel
// would cross a street, another house, or the waterline.
pub(super) fn face_streets(m: &mut Mesh, edges: &[Edge], lots: &mut Lots) {
    use sky_world::plan::{plots, Plot};
    let footprint = |o: Plot| Rect {
        p: Vec2::new(o.x, o.z),
        r: Vec2::new(o.width, o.depth) * 0.5,
        x: Vec2::from_angle(o.yaw),
    };
    let mut neighbours = blockers(m);
    for o in plots() {
        neighbours.insert(footprint(o));
    }
    super::plaza::reserve(lots);
    let mut aligned = 0;
    for mut o in plots().filter(|o| o.kind != 3) {
        let mut b = footprint(o);
        let mut best = 180.;
        let mut found = false;
        if matches!(o.kind, 0 | 1 | 4 | 7 | 8) {
            // Release only the current lot. Other sites keep their previous
            // footprint until assigned, so placement is deterministic.
            let (lo, hi) = b.bounds();
            for i in lo.x..=hi.x {
                for j in lo.y..=hi.y {
                    if let Some(cell) = neighbours.0.get_mut(&(i, j)) {
                        cell.retain(|v| v.p != b.p);
                    }
                }
            }
            for edge in edges {
                let delta = edge.foot(b.p) - b.p;
                let dist = delta.length();
                if dist < b.r.y + 1.35 || dist >= best {
                    continue;
                }
                let facing = -edge.out;
                let cos = delta.dot(facing) / dist;
                if cos < 0.75 {
                    continue;
                }
                let cost = dist * (2. - cos);
                if cost >= best {
                    continue;
                }
                let next = Rect {
                    x: edge.out.perp(),
                    ..b
                };
                let buffer = Rect {
                    r: next.r + 0.35,
                    ..next
                };
                if !neighbours.free(buffer) || !lots.free(buffer) {
                    continue;
                }
                let mut dry = true;
                for dx in [-1., 0., 1.] {
                    for dz in [-1., 0., 1.] {
                        let pt = next.ground(dx * b.r.x, dz * b.r.y);
                        dry &= pt.y > sky_world::water(pt.x.into(), pt.z.into()) as f32 + 1.;
                    }
                }
                if !dry {
                    continue;
                }
                let approach = segment(next.at(0., b.r.y + 1.03), b.p + delta, 0.83);
                let open = neighbours.free(approach) && terrain_clear(approach, 1.2);
                if open {
                    best = cost;
                    b = next;
                    found = true;
                }
            }
            if found {
                o.yaw = b.x.y.atan2(b.x.x);
                aligned += 1;
            }
            neighbours.insert(b);
        }
        lots.insert(Rect { r: b.r + 0.32, ..b });
        if found {
            m.build_plot(o, true);
        } else {
            m.planned_building(o);
        }
    }
    #[cfg(test)]
    eprintln!("Residential frontage: {aligned} aligned planned homes");
    let _ = aligned;
}

static DRIVEWAYS: std::sync::OnceLock<Lots> = std::sync::OnceLock::new();
pub(super) fn on_drive(x: f32, z: f32) -> bool {
    DRIVEWAYS.get().is_some_and(|d| {
        !d.free(Rect {
            p: Vec2::new(x, z),
            x: Vec2::X,
            r: Vec2::splat(2.5),
        })
    })
}
fn clear(path: Rect, obstacles: &Lots, max_rise: f32) -> bool {
    if !obstacles.free(path) {
        return false;
    }
    terrain_clear(path, max_rise)
}
pub(super) fn terrain_clear(path: Rect, max_rise: f32) -> bool {
    let steps = (path.r.y / 1.45).ceil().max(1.) as i32;
    for side in [-path.r.x, path.r.x] {
        let mut prev = None;
        for i in 0..=steps {
            let p = path.ground(side, path.r.y * (2. * i as f32 / steps as f32 - 1.));
            if p.y < sky_world::water(p.x.into(), p.z.into()) as f32 + 0.45
                || sky_world::pavement(p.x, p.z) != sky_world::Pavement::Outside
                || sky_world::plan::studio_cleared(p.x, p.z)
                || prev.is_some_and(|y: f32| (y - p.y).abs() > max_rise)
            {
                return false;
            }
            prev = Some(p.y);
        }
    }
    true
}
// Tight compounds sometimes need a return around the side of the house.
// Test short direct routes first, then either side, with the same clearance.
fn access(home: Rect, edges: &[Edge], obstacles: &Lots, max_rise: f32) -> Option<Vec<Vec2>> {
    let door = home.at(0., home.r.y + 1.03);
    let front = home.x.perp();
    let mut candidates = Vec::new();
    for &edge in edges {
        let q = edge.foot(door);
        let d = door.distance_squared(q);
        if d < 210. * 210. && (door - q).dot(edge.out) > -0.15 {
            candidates.push((d, q));
        }
    }
    candidates.sort_by(|a, b| a.0.total_cmp(&b.0));
    let mut best = None;
    let mut limit = 242.;
    for (dd, q) in candidates.into_iter().take(28) {
        if dd > limit * limit {
            break;
        }
        if dd < 0.64 && clear(segment(door, q, 0.76), obstacles, max_rise) {
            return Some(vec![door, q]);
        }
        let mut consider = |points: &[Vec2]| {
            let alignment = (points[1] - door).normalize_or_zero().dot(front);
            let cost = 10. * (1. - alignment)
                + points
                    .windows(2)
                    .map(|ab| ab[0].distance(ab[1]))
                    .sum::<f32>()
                + 1.2 * (points.len() - 2) as f32;
            if cost < limit
                && points
                    .windows(2)
                    .all(|ab| clear(segment(ab[0], ab[1], 0.76), obstacles, max_rise))
            {
                best = Some(points.to_vec());
                limit = cost;
            }
        };
        consider(&[door, q]);
        if dd > 0.1 {
            for side in [-1., 1.] {
                let corner = home.at(side * (home.r.x + 1.76), home.r.y + 1.63);
                let back = corner - front * (2. * home.r.y + 3.26);
                consider(&[door, corner, q]);
                consider(&[door, corner, back, q]);
            }
        }
    }
    best
}
// Walk on the actual bed rather than spanning a hollow with a flat slab.
fn pave(
    m: &mut Mesh,
    points: &[Vec2],
    lots: &mut Lots,
    drives: &mut Lots,
    obstacles: &Lots,
    home: Rect,
) {
    for (j, pair) in points.windows(2).enumerate() {
        let mut r = segment(pair[0], pair[1], 0.76);
        if r.r.y < 0.05 {
            continue;
        }
        let candidate = Rect {
            r: Vec2::new(1.69, r.r.y),
            ..r
        };
        let broad =
            points.len() == 2 && r.x.dot(home.x) > 0.94 && clear(candidate, obstacles, 0.42);
        if broad {
            r = candidate;
        }
        drives.insert(r);
        lots.insert(r);
        let n = (r.r.y / 1.26).ceil() as usize;
        let row = |i: usize| {
            let t = i as f32 / n as f32;
            [-r.r.x, r.r.x].map(|x| {
                r.ground(x, (2. * t - 1.) * (r.r.y + 0.18)) + Vec3::Y * (0.125 + j as f32 * 0.012)
            })
        };
        for i in 0..n {
            let [a, b] = row(i);
            let [d, e] = row(i + 1);
            let rise = (d.y - a.y).abs().max((e.y - b.y).abs());
            if rise < 0.62 {
                let seed = seed_at(home.p);
                let color = if broad {
                    [
                        [0.118, 0.121, 0.119, 48.],
                        [0.179, 0.153, 0.128, 46.],
                        [0.12, 0.144, 0.166, 48.],
                    ][seed % 3]
                } else {
                    [0.255, 0.225, 0.193, 46.]
                };
                m.face([a, d, e, b], color, 3.51);
                // Flank the driveway with contrasting cast kerbs. Keep
                // occasional short approaches clear for the porch itself.
                if broad && r.r.y > 3.3 {
                    for (u, v, s, t) in [(a, d, b, e), (e, b, d, a)] {
                        let lift = Vec3::Y * 0.055;
                        m.face(
                            [
                                u + lift,
                                v + lift,
                                v.lerp(t, 0.065) + lift,
                                u.lerp(s, 0.065) + lift,
                            ],
                            STONE,
                            3.51,
                        );
                    }
                }
            } else {
                // Stair flight on steep peninsula approaches. Treads meet at
                // a shared riser; don't carry a ramp over the cliff face.
                let steps = (rise / 0.21).ceil().min(19.) as usize;
                let mut last = a.y.min(b.y);
                for k in 0..steps {
                    let u = k as f32 / steps as f32;
                    let v = (k + 1) as f32 / steps as f32;
                    let p = a.lerp(d, u);
                    let q = b.lerp(e, u);
                    let r = a.lerp(d, v);
                    let s = b.lerp(e, v);
                    let y = p.y.max(q.y).max(r.y).max(s.y);
                    let left = p.with_y(y);
                    let right = q.with_y(y);
                    m.face([left, r.with_y(y), s.with_y(y), right], STONE, 3.51);
                    if (last - y).abs() > 0.001 {
                        m.face([p.with_y(last), left, right, q.with_y(last)], BRICK, 3.51);
                    }
                    if k + 1 == steps && y > d.y.min(e.y) + 0.001 {
                        m.face(
                            [
                                r.with_y(y),
                                r.with_y(d.y.min(e.y)),
                                s.with_y(d.y.min(e.y)),
                                s.with_y(y),
                            ],
                            BRICK,
                            3.51,
                        );
                    }
                    last = y;
                }
            }
        }
    }
}
fn fence(m: &mut Mesh, home: Rect, lots: &mut Lots) -> usize {
    let seed = seed_at(home.p);
    let color = [TIMBER, SAND, IRON, STONE][seed % 4];
    let half = home.r + Vec2::new(2.05, 2.78);
    let mut count = 0;
    for side in [-1., 1.] {
        for (a, b) in [
            (
                home.at(side * half.x, -half.y),
                home.at(side * half.x, half.y),
            ),
            (home.at(side * half.x, half.y), home.at(side * 1.55, half.y)),
            (home.at(side * half.x, -half.y), home.at(0., -half.y)),
        ] {
            let n = (a.distance(b) / 5.).ceil() as usize;
            for i in 0..n {
                let r = segment(
                    a.lerp(b, i as f32 / n as f32),
                    a.lerp(b, (i + 1) as f32 / n as f32),
                    0.15,
                );
                let inner = Rect {
                    r: r.r - Vec2::new(0., 0.27),
                    ..r
                };
                if !lots.free(inner) || !terrain_clear(r, 2.6) {
                    continue;
                }
                lots.insert(inner);
                let a = r.ground(0., -r.r.y);
                let b = r.ground(0., r.r.y);
                for y in [0.4, 0.88] {
                    let h = Vec3::Y * y;
                    let top = h + Vec3::Y * 0.15;
                    m.face([a + h, b + h, b + top, a + top], color, 3.51);
                }
                super::super::expansion::trim(
                    m,
                    a + Vec3::Y * 0.47,
                    Vec3::new(0.17, 1.23, 0.17),
                    color,
                );
                count += 1;
            }
        }
    }
    count
}
pub(super) fn connect(m: &mut Mesh, edges: &[Edge], lots: &mut Lots) -> HashSet<[u32; 2]> {
    let homes = std::mem::take(&mut m.entries);
    let obstacles = blockers(m);
    let mut drives = Lots::default();
    let mut rows = Vec::with_capacity(homes.len());
    for entry in &homes {
        let home = entry.house;
        let route = access(home, edges, &obstacles, 1.2);
        if let Some(ref path) = route {
            pave(m, path, lots, &mut drives, &obstacles, home);
        }
        rows.push((entry.source, home, route));
    }
    // Extend only from paths already connected to a kerb. Never allow
    // two disconnected houses to certify one another as street access.
    let mut exits: Vec<Option<Vec2>> = rows
        .iter()
        .map(|(_, _, r)| r.as_ref().map(|v| *v.last().unwrap()))
        .collect();
    for pass in 0..8 {
        if rows.iter().all(|r| r.2.is_some()) {
            break;
        }
        let mut shared = Vec::new();
        for (i, (_, _, route)) in rows.iter().enumerate() {
            if let Some(path) = route {
                for ab in path.windows(2) {
                    if ab[0].distance(ab[1]) > 0.2 {
                        shared.push((
                            Edge {
                                a: ab[0],
                                b: ab[1],
                                out: Vec2::ZERO,
                                width: 1.52,
                            },
                            exits[i],
                        ));
                    }
                }
            }
        }
        let links: Vec<_> = shared.iter().map(|x| x.0).collect();
        let mut progress = false;
        for (i, (_, home, route)) in rows.iter_mut().enumerate() {
            if route.is_some() {
                continue;
            }
            if pass == 4 {
                if let Some(path) = access(*home, edges, &obstacles, 4.6) {
                    exits[i] = path.last().copied();
                    pave(m, &path, lots, &mut drives, &obstacles, *home);
                    *route = Some(path);
                    progress = true;
                    continue;
                }
            }
            if let Some(path) = access(*home, &links, &obstacles, if pass < 4 { 1.2 } else { 4.6 })
            {
                let q = *path.last().unwrap();
                let Some((_, exit)) = shared.iter().find(|(e, _)| e.foot(q).distance(q) < 0.005)
                else {
                    continue;
                };
                exits[i] = *exit;
                pave(m, &path, lots, &mut drives, &obstacles, *home);
                *route = Some(path);
                progress = true;
            }
        }
        if !progress && pass >= 5 {
            break;
        }
    }
    #[cfg(test)]
    let mut report = String::from(
        "source,x,z,door_x,door_z,route_points,join_x,join_z,fence_sections,curb_x,curb_z\n",
    );
    for (_i, (_source, home, _route)) in rows.iter().enumerate() {
        let _sections = fence(m, *home, lots);
        #[cfg(test)]
        {
            use std::fmt::Write;
            assert!(_sections > 0, "missing fence at {:?}", home.p);
            let door = home.at(0., home.r.y + 1.03);
            let q = _route
                .as_ref()
                .map(|r| *r.last().unwrap())
                .unwrap_or(Vec2::NAN);
            let end = exits[_i].unwrap_or(Vec2::NAN);
            writeln!(
                report,
                "{},{:.2},{:.2},{:.2},{:.2},{},{:.2},{:.2},{},{:.2},{:.2}",
                _source,
                home.p.x,
                home.p.y,
                door.x,
                door.y,
                _route.as_ref().map_or(0, Vec::len),
                q.x,
                q.y,
                _sections,
                end.x,
                end.y
            )
            .unwrap();
        }
    }
    #[cfg(test)]
    if !rows.is_empty() {
        assert_eq!(rows.len(), 2637);
        // The two houses alongside the corner store face different arms
        // of the junction. Their front steps must reach their own kerbs.
        for (p, lane) in [
            (Vec2::new(1305., -2155.), Vec2::new(-30., -100.)),
            (Vec2::new(1342.51, -2107.28), Vec2::new(105., 30.)),
        ] {
            let (_, home, route) = rows
                .iter()
                .find(|(_, b, _)| b.p.distance(p) < 0.05)
                .expect("corner house");
            let path = route.as_ref().expect("corner driveway");
            assert_eq!(path.len(), 2);
            assert!(home.x.dot(lane.normalize()).abs() > 0.999);
            assert!(home.x.perp().dot((path[1] - path[0]).normalize()) > 0.999);
        }
        let missing: Vec<_> = rows
            .iter()
            .zip(&exits)
            .filter(|(_, e)| {
                !e.is_some_and(|q| edges.iter().any(|edge| edge.foot(q).distance(q) < 0.01))
            })
            .map(|(row, _)| row.1)
            .collect();
        assert!(missing.is_empty(), "disconnected residences {missing:?}");
        eprintln!(
            "{} direct and {} shared walks",
            rows.iter()
                .enumerate()
                .filter(|(i, r)| r.2.as_ref().unwrap().last() == exits[*i].as_ref())
                .count(),
            rows.iter()
                .enumerate()
                .filter(|(i, r)| r.2.as_ref().unwrap().last() != exits[*i].as_ref())
                .count()
        );
    }
    #[cfg(test)]
    if let Ok(path) = std::env::var("SKYARC_PARCEL_REPORT") {
        std::fs::write(path, report).unwrap();
    }
    m.street_trees.retain(|tree| {
        drives.free(Rect {
            p: Vec3::from(tree.p).xz(),
            x: Vec2::X,
            r: Vec2::splat(1.6),
        })
    });
    if !homes.is_empty() {
        let _ = DRIVEWAYS.set(drives);
    }
    homes
        .iter()
        .map(|e| e.house.p.to_array().map(f32::to_bits))
        .collect()
}
