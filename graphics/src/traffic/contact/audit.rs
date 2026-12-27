//! Compare wheel locations against an independent f64 query over the actual
//! rendered mesh, including the triangles submitted in separate district pages.
use super::*;
use crate::traffic::{Car, Fleet};
use crate::world::{self, lighting::Bake};
use glam::DVec3;
use std::collections::{HashMap, HashSet};
use std::io::Write;

#[derive(Default)]
struct Survey {
    cells: HashMap<IVec2, Vec<[DVec3; 3]>>,
    count: usize,
}
fn bin(p: Vec2) -> IVec2 {
    (p / 12.).floor().as_ivec2()
}
impl Survey {
    fn add(&mut self, m: &Mesh) {
        for f in m.indices.chunks_exact(3) {
            let a = m.vertices[f[0] as usize];
            if a.part != 3.5 || !matches!(a.paint[3], 24. | 25. | 26. | 28.) {
                continue;
            }
            let points = [0, 1, 2].map(|j| Vec3::from(m.vertices[f[j] as usize].p));
            let lo = bin(points.into_iter().reduce(Vec3::min).unwrap().xz());
            let hi = bin(points.into_iter().reduce(Vec3::max).unwrap().xz());
            for x in lo.x..=hi.x {
                for z in lo.y..=hi.y {
                    self.cells
                        .entry(IVec2::new(x, z))
                        .or_default()
                        .push(points.map(|p| p.as_dvec3()));
                }
            }
            self.count += 1;
        }
    }
    fn height(&self, p: Vec3) -> Option<f32> {
        self.levels(p).map(|(_, top)| top)
    }

    fn levels(&self, p: Vec3) -> Option<(f32, f32)> {
        let cells = self.cells.get(&bin(p.xz()))?;
        let p = p.as_dvec3();
        cells
            .iter()
            .filter_map(|&[a, b, c]| {
                let n = (b - a).cross(c - a);
                if n.y.abs() <= 1e-9 {
                    return None;
                }
                for (u, v) in [(a, b), (b, c), (c, a)] {
                    if (v - u).cross(p - u).y * n.y < -1e-10 {
                        return None;
                    }
                }
                Some((a.y - ((p.x - a.x) * n.x + (p.z - a.z) * n.z) / n.y) as f32)
            })
            .map(|h| (h, h))
            .reduce(|(a, b), (c, d)| (a.min(c), b.max(d)))
    }
}
fn wheels(c: &Car) -> [Vec3; 4] {
    let w = c.wheels;
    [(-1., -1.), (1., -1.), (-1., 1.), (1., 1.)]
        .map(|(x, z)| Vec3::new(x * w.half_track, w.bottom, z * w.half_base))
}

#[test]
fn tyre_contacts_are_measured_from_the_mesh() {
    let f = for_map(true);
    for model in &f.models {
        let w = Wheels::measure(model.vertices);
        assert!((0.75..1.2).contains(&w.half_track));
        assert!((1.1..3.5).contains(&w.half_base));
        assert!((0.015..0.025).contains(&w.bottom));
        let points = model
            .vertices
            .chunks_exact(40)
            .map(|v| Vec3::from_array(bytemuck::pod_read_unaligned(&v[..12])));
        for ray in wheels(&model.cars[0]) {
            let mut ends = points
                .clone()
                .filter(|v| v.y == ray.y && (v.xz() - ray.xz()).length() < 0.23)
                .collect::<Vec<_>>();
            // Adjacent faces have their own normals at a shared corner.
            ends.sort_by(|a, b| a.x.total_cmp(&b.x).then(a.z.total_cmp(&b.z)));
            ends.dedup();
            assert_eq!(ends.len(), 4);
            assert!((ends.iter().copied().sum::<Vec3>() * 0.25 - ray).length() < 1e-5);
        }
    }
}

#[test]
fn inclined_bridge_and_crossfall_rotate_the_vehicle_without_rescaling() {
    let mut road = RoadDecks::default();
    let grade = |x: f32, z: f32| 120. + 0.16 * x - 0.24 * z;
    let corners = [(-15., -15.), (15., -15.), (15., 15.), (-15., 15.)];
    road.face(&corners.map(|(x, z)| [x, 90., z]));
    road.face(&corners.map(|(x, z)| [x, grade(x, z), z]));
    road.face(&[[0., 900., 0.], [0., 910., 0.], [0., 900., 1.]]);
    road.seal();
    assert_eq!(road.deck(Vec2::new(16., 16.)), None);
    for m in &for_map(true).models {
        let car = &m.cars[0];
        for yaw in [0., 0.73, 1.57, 2.31, 3.14] {
            let (p, q) = road.ground(Vec3::new(0., 123., 0.), yaw, car.wheels);
            assert!(q.is_normalized());
            let (under, q_under) = road.ground(Vec3::new(0., 91., 0.), yaw, car.wheels);
            assert!((under.y + car.wheels.bottom - 90.).abs() < 1e-5);
            assert!((q_under * Vec3::Y - Vec3::Y).length() < 1e-5);
            for w in wheels(car) {
                let spot = p + q * w;
                assert!((spot.y - grade(spot.x, spot.z)).abs() < 0.0001, "{spot:?}");
            }
        }
    }
}

#[test]
fn underpass_preserves_the_approach_when_the_authoring_height_is_wrong() {
    let mut road = RoadDecks::default();
    let mut survey = Survey::default();
    let mut add = |points: [[f32; 3]; 4]| {
        road.face(&points);
        for [i, j, k] in [[0, 1, 2], [0, 2, 3]] {
            let tri = [i, j, k].map(|i| Vec3::from(points[i]).as_dvec3());
            for z in -2..=1 {
                for x in -2..=1 {
                    survey.cells.entry(IVec2::new(x, z)).or_default().push(tri);
                }
            }
        }
    };
    // A lower approach runs along z. Terrain lies above the underpass and
    // the upper deck extends farther to the right than the lower surface.
    let y = sky_world::relief::surface(0., 0.) as f32 - 10.;
    add([
        [-8., y, -12.],
        [0.55, y, -12.],
        [0.55, y, 12.],
        [-8., y, 12.],
    ]);
    add([
        [-8., y + 30., -5.],
        [8., y + 30., -5.],
        [8., y + 30., 5.],
        [-8., y + 30., 5.],
    ]);
    road.seal();
    let path = [-8., 0., 8.].map(|z| Vec3::new(0., y + 30., z));
    let (low, high) = survey.levels(path[1]).unwrap();
    assert!((high - low - 30.).abs() < 1e-4);
    let profile = road.profile(&path);
    assert!((profile[1] - low).abs() < 1e-4);
    let w = for_map(true).models[0].cars[0].wheels;
    let (p, q) = road.ground(Vec3::new(0., profile[1], 0.), 0., w);
    assert!((p.y + w.bottom - low).abs() < 1e-4 && (q * Vec3::Y - Vec3::Y).length() < 1e-4);
    let (top, r) = road.ground(path[1], 0., w);
    assert!((top.y + w.bottom - high).abs() < 1e-4 && (r * Vec3::Y - Vec3::Y).length() < 1e-4);
}

#[test]
#[ignore = "CPU audit over embedded city and all moving vehicle paths"]
fn atlas_road_contact() {
    let f = for_map(true);
    let old = Fleet {
        roads: f.roads.clone(),
        models: vec![],
        count: f.count,
        decks: Default::default(),
    };
    assert_eq!(f.count, 975);
    assert!(RoadDecks::begin(&Mesh::default()).is_none());
    let mut city = world::map_settlements(true, Bake::Night, Some(127));
    let mut survey = Survey::default();
    survey.add(&city);
    let mut pages = 0;
    world::kovik::districts(&mut city, |m| {
        pages += 1;
        survey.add(&m)
    });
    assert!(
        RoadDecks::begin(&city).is_none(),
        "re-entry must reuse the embedded district set"
    );
    drop(city);
    let decks = f.decks.get().unwrap();
    eprintln!(
        "pages={pages} reference={} indexed={} cells={}",
        survey.count,
        decks.faces.len(),
        decks
            .tiles
            .starts
            .windows(2)
            .filter(|v| v[0] != v[1])
            .count()
    );
    eprintln!(
        "page_table={} starts={} references={}",
        decks.tiles.pages.len(),
        decks.tiles.starts.len(),
        decks.tiles.indices.len()
    );
    assert_eq!(pages, 22);
    let (mut stacked, mut in_mask, mut layer_low, mut layer_high) = (0, 0, 0, 0);
    for (route, path) in f.roads.iter().enumerate() {
        for (k, &p) in path.iter().enumerate() {
            if let Some((lo, hi)) = survey.levels(p) {
                if hi - lo >= 4. {
                    stacked += 1;
                    in_mask += usize::from(world::kovik::zone(p.x, p.z) & 127 == 0);
                    let y = decks
                        .select(p.xz(), decks.guides[route][k], &mut false)
                        .unwrap()
                        .y;
                    assert!((lo - 0.001..=hi + 0.001).contains(&y));
                    if y < (lo + hi) * 0.5 {
                        layer_low += 1;
                    } else {
                        layer_high += 1;
                    }
                }
            }
        }
    }
    eprintln!(
        "stacked_stations={stacked} visible_stacked={in_mask} low={layer_low} high={layer_high}"
    );
    // A future atlas with exposed grade-separated roads needs authored
    // layer references at these stations, in addition to the synthetic case.
    assert_eq!(in_mask, 0);
    // The source contains one triangle with zero projected area.
    assert_eq!(survey.count, decks.faces.len() + 1);
    assert!(for_map(false).decks.get().is_none());
    let old_link = &f.roads[PORT_LINK];
    assert_eq!(decks.diverted.len(), 23);
    let land_gap = old_link[178];
    assert!(survey.height(land_gap).is_none());
    assert!(
        land_gap.y - sky_world::relief::surface(land_gap.x.into(), land_gap.z.into()) as f32 > 4.
    );
    for i in [6, 19, 33, 35] {
        eprintln!("turns route {i} {:?}", decks.turns[i]);
    }
    check_host_slots(f, decks);
    check_culling(f);
    let gap = old_link[213];
    assert!(survey.height(gap).is_none());
    assert!(
        sky_world::relief::surface(gap.x.into(), gap.z.into())
            < sky_world::water(gap.x.into(), gap.z.into())
    );
    let mut csv = std::env::var_os("SKYARC_TRAFFIC_AUDIT")
        .map(|p| std::io::BufWriter::new(std::fs::File::create(p).unwrap()));
    if let Some(csv) = &mut csv {
        writeln!(
            csv,
            "model,route,lane,t,x,z,old_y,new_y,surface,old_min,new_min,new_max,step,up,hit,road,car,old_x,old_z,wet,host,source_t"
        )
        .unwrap();
    }
    let mut seen = HashSet::new();
    let mut former = Counts::default();
    let mut current = Counts::default();
    let mut rows = 0;
    let mut cases = [false; 4];
    let mut worst_jump = 0f32;
    let mut worst_clearance = 0f32;
    let mut wheel_gaps = 0u64;
    let mut contacts = 0u64;
    let mut worst_wheel = 0f32;
    let mut worst_sink = 0f32;
    let mut smallest_up = (1f32, 0usize);
    let mut steep_up = [1f32; 2];
    let mut flooded = std::collections::BTreeSet::new();
    let mut turns = 0;
    let mut bridge = 0;
    let mut roads_at_zero = 0;
    let mut old_at_zero = 0;
    let mut old_air_at_zero = 0;
    let mut old_buried_at_zero = 0;
    for (i, model) in f.models.iter().enumerate() {
        let tyres = all_tyres(model);
        for (ordinal, car) in model.cars.iter().enumerate() {
            let route = car.route;
            let active = decks.driver(car);
            let host = active.route;
            let lane = active.lane;
            let segments = f.roads[host].len() - 1;
            let old_segments = f.roads[route].len() - 1;
            let period = (2. * segments as f32 + std::f32::consts::PI) / active.speed;
            let old_period = (2. * old_segments as f32 + std::f32::consts::PI) / car.speed;
            // Same car at a seek, a replayed instant, and after a complete
            // loop. Neither stale frames nor a direction-dependent filter.
            let a = f.pose(car, 0.);
            for t in [-period, 7.916667, period, 0., -0.125] {
                let b = f.pose(car, t);
                assert_eq!(b, f.pose(car, t));
                assert!(b.0.is_finite() && b.1.is_normalized());
                if t.abs() == period {
                    assert!(a.0.distance(b.0) < 0.03, "route {route}");
                }
            }
            let count = if seen.insert((i, route, car.lane.to_bits())) {
                old_segments * 24 + 36
            } else {
                0
            };
            for j in 0..=count {
                let t = if j == 0 {
                    0.
                } else {
                    period * j as f32 / count as f32
                };
                rows += 1;
                // Preserve the baseline sample set. The two approaches have
                // their own clocks, so compare full loops for each fleet.
                let source_t = if j == 0 {
                    0.
                } else {
                    old_period * j as f32 / count as f32
                };
                let (a, r) = old.pose(car, source_t);
                let (p, q) = f.pose(car, t);
                assert!(p.is_finite() && q.is_normalized());
                let mut old_min = f32::NAN;
                // Rerouted link 57 has a different mask. Count each fleet
                // against its own x/z instead of comparing unmatched poses.
                if world::kovik::zone(a.x, a.z) & 127 == 0 {
                    let (lo, hi, hits) = residuals(&survey, a, r, &tyres);
                    former.no_road += usize::from(survey.height(a).is_none());
                    former.partial += usize::from(hits > 0 && hits < tyres.len());
                    if j == 0 {
                        old_at_zero += 1;
                        old_air_at_zero += usize::from(lo > 0.1);
                        old_buried_at_zero += usize::from(hi < -0.1);
                    }
                    old_min = lo;
                    former.record(lo, hi);
                }
                if world::kovik::zone(p.x, p.z) & 127 != 0 {
                    continue;
                }
                let (min, max, hit) = residuals(&survey, p, q, &tyres);
                current.record(min, max);
                worst_clearance = worst_clearance.max(min);
                worst_wheel = worst_wheel.max(max);
                worst_sink = worst_sink.min(min);
                let up = (q * Vec3::Y).y;
                if up < smallest_up.0 {
                    smallest_up = (up, route);
                }
                if matches!(route, 33 | 35) {
                    let k = usize::from(route == 35);
                    steep_up[k] = steep_up[k].min(up);
                }
                contacts += tyres.len() as u64;
                if max > 0.1 {
                    wheel_gaps += 1;
                }
                let centre = survey.height(p);
                let ground = sky_world::relief::surface(p.x.into(), p.z.into()) as f32;
                let surface = centre.unwrap_or(ground);
                if ground < 0. && centre.is_some() {
                    bridge += 1;
                }
                if j == 0 {
                    roads_at_zero += 1;
                }
                let wet = surface < sky_world::water(p.x.into(), p.z.into()) as f32;
                if wet {
                    // Some existing decks dip below the river. A missing
                    // bridge must never put a moving car on the seabed.
                    assert!(
                        centre.is_some(),
                        "no road over water on route {route} at {p:?}"
                    );
                    flooded.insert(route);
                }
                if centre.is_none() {
                    current.no_road += 1;
                }
                if hit != 0 && hit < tyres.len() {
                    current.partial += 1;
                }
                let mut step = 0f32;
                for dt in [-1. / 120., 1. / 120.] {
                    let next = f.pose(car, t + dt).0;
                    if world::kovik::zone(next.x, next.z) & 127 == 0 {
                        step = step.max((next.y - p.y).abs());
                    }
                }
                worst_jump = worst_jump.max(step);
                let progress = (active.offset + t * active.speed)
                    .rem_euclid(segments as f32 + std::f32::consts::FRAC_PI_2);
                if progress > segments as f32 {
                    turns += 1;
                }
                if j == 0 {
                    for (n, (id, x, z)) in [
                        (36, 1606.112, -929.097),
                        (39, 1606.505, -994.928),
                        (50, 2336.506, 1020.412),
                        (54, 1589.313, -621.007),
                    ]
                    .into_iter()
                    .enumerate()
                    {
                        if route == id && p.xz().distance(Vec2::new(x, z)) < 0.02 {
                            assert_eq!(hit, tyres.len());
                            assert!(min.abs() < 0.06 && max.abs() < 0.06);
                            if n < 2 {
                                assert!(old_min > 29.9);
                            }
                            if n == 2 {
                                assert!(surface - ground > 200.);
                            }
                            if n == 3 {
                                assert!(old_min < -4.);
                            }
                            cases[n] = true;
                            eprintln!("t=0 route={id} model={i} ordinal={ordinal} x={:.3} z={:.3} old={:.4} new={:.4} road={surface:.4} terrain={ground:.4} tyres={min:.5}..{max:.5}",p.x,p.z,a.y,p.y);
                        }
                    }
                }
                if let Some(out) = &mut csv {
                    if j == 0
                        || min > 0.05
                        || max < -0.05
                        || step > 0.15
                        || max > 0.25
                        || min < -0.25
                        || centre.is_none()
                        || wet
                    {
                        let up = (q * Vec3::Y).y;
                        writeln!(out,"{i},{route},{lane},{t:.6},{:.4},{:.4},{:.4},{:.4},{surface:.4},{old_min:.4},{min:.4},{max:.4},{step:.4},{up:.4},{hit},{},{ordinal},{:.4},{:.4},{},{host},{source_t:.6}",p.x,p.z,a.y,p.y,centre.is_some() as u8,a.x,a.z,wet as u8).unwrap();
                    }
                }
            }
        }
    }
    eprintln!(
        "cars={} unique={} total={rows} turn_samples={turns} wheel_sites={contacts}",
        f.count,
        seen.len()
    );
    eprintln!("baseline={former:?} corrected={current:?}");
    eprintln!("worst_min={worst_clearance:.5} worst_single={worst_wheel:.5} single_or_more_10cm={wheel_gaps} largest_step={worst_jump:.5} flooded_deck_routes={flooded:?}");
    eprintln!("t=0 former_visible={old_at_zero} former_air={old_air_at_zero} former_buried={old_buried_at_zero} new_visible={roads_at_zero} bridge_above_negative_terrain={bridge}");
    eprintln!(
        "lowest_single={worst_sink:.5} min_up_by_route={smallest_up:?} min_up_33_35={steep_up:?}"
    );
    assert!(steep_up[0] > 0.9 && steep_up[1] > 0.75);
    assert!(worst_wheel < 0.85 && worst_sink > -0.9);
    assert!(!flooded.contains(&PORT_LINK));
    assert_eq!(cases, [true; 4]);
    assert_eq!(seen.len(), 521);
    assert!(turns > 1000 && current.visible > 2_000_000 && former.floating > 1000);
    assert_eq!((current.floating, current.buried), (0, 0));
    assert!(worst_jump < 0.30);
}

#[derive(Debug, Default)]
struct Counts {
    visible: usize,
    floating: usize,
    buried: usize,
    no_road: usize,
    partial: usize,
}
impl Counts {
    fn record(&mut self, lo: f32, hi: f32) {
        self.visible += 1;
        self.floating += usize::from(lo > 0.1);
        self.buried += usize::from(hi < -0.1);
    }
}

fn residuals(survey: &Survey, p: Vec3, q: Quat, tyres: &[Vec3]) -> (f32, f32, usize) {
    let (mut min, mut max, mut hit) = (f32::INFINITY, f32::NEG_INFINITY, 0);
    for w in tyres {
        let point = p + q * *w;
        let road = survey.levels(point).map(|(lo, hi)| {
            // Never silently grade a real underpass against the top deck.
            assert!(hi - lo < 4., "unknown layer at {point:?}");
            hi
        });
        hit += usize::from(road.is_some());
        let terrain = sky_world::relief::surface(point.x.into(), point.z.into()) as f32;
        let gap = point.y - terrain.max(road.unwrap_or(terrain));
        min = min.min(gap);
        max = max.max(gap);
    }
    (min, max, hit)
}

// Derive every footprint directly, including the two inboard truck tyres.
fn all_tyres(model: &crate::traffic::Model) -> Vec<Vec3> {
    let w = Wheels::measure(model.vertices);
    let mut ends = model
        .vertices
        .chunks_exact(40)
        .map(|v| Vec3::from_array(bytemuck::pod_read_unaligned(&v[..12])))
        .filter(|p| p.y == w.bottom)
        .map(|p| p.z)
        .collect::<Vec<_>>();
    ends.sort_by(f32::total_cmp);
    ends.dedup();
    assert!(matches!(ends.len(), 4 | 6));
    ends.chunks_exact(2)
        .flat_map(|pair| {
            [-1., 1.].map(|s| Vec3::new(s * w.half_track, w.bottom, (pair[0] + pair[1]) * 0.5))
        })
        .collect()
}

// Compare the live prefilter to applying the two original renderer predicates
// after computing every grounded pose. Cover moving eyes, masks and clip planes.
fn check_culling(f: &Fleet) {
    use glam::Vec4;
    let (mut total, mut within, mut kept) = (0usize, 0usize, 0usize);
    for i in 0..64 {
        let t = i as f32 * 0.78;
        let eye = Vec3::new(
            1590. + 31. * i as f32,
            30. + (i % 7) as f32 * 70.,
            -966. - 65. * i as f32,
        );
        let look = Quat::from_rotation_y(t) * Quat::from_rotation_x(0.6);
        let planes = [Vec3::X, -Vec3::X, Vec3::Y, -Vec3::Y]
            .map(|v| (look * (v + 0.55 * Vec3::Z).normalize()).extend(0.));
        let mask = [Some(127), Some(4), None, Some(127)][i % 4];
        let limit = [1350f32, 720., 300.][i % 3].powi(2);
        for car in f.models.iter().flat_map(|m| &m.cars) {
            let (p, q) = f.pose(car, t);
            let masked = mask.is_some_and(|m| world::kovik::zone(p.x, p.z) & m != 0);
            let d = p - eye;
            let reject = masked
                || p.distance_squared(eye) > limit
                || planes.iter().any(|plane| plane.truncate().dot(d) < -8.);
            assert_eq!(
                f.visible_pose(car, t, mask, eye, limit, &planes),
                (!reject).then_some((p, q))
            );
            total += 1;
            within += usize::from(!masked && d.x * d.x + d.z * d.z <= limit);
            kept += usize::from(!reject);
            if i == 0 {
                for dx in [1349.999, 1350., 1350.001] {
                    let edge = p + dx * Vec3::X;
                    let expected = p.distance_squared(edge) <= 1350. * 1350.;
                    assert_eq!(
                        f.visible_pose(car, t, None, edge, 1350. * 1350., &[Vec4::ZERO; 4]),
                        expected.then_some((p, q))
                    );
                }
            }
        }
    }
    eprintln!("moving_cameras={total} within_xz={within} submitted={kept}");
    assert!(kept > 0 && kept < within && within < total);
}

fn check_host_slots(f: &Fleet, decks: &RoadDecks) {
    let mut counts = [0u32; 2];
    let mut minimum = f32::INFINITY;
    let cars = || f.models.iter().flat_map(|m| &m.cars);
    for car in cars().filter(|c| c.route == PORT_LINK) {
        let host = decks.driver(car);
        assert!(matches!(host.route, 6 | 19));
        counts[usize::from(host.route == 19)] += 1;
        let road = &f.roads[host.route];
        let spacing = road
            .windows(2)
            .map(|w| w[0].xz().distance(w[1].xz()))
            .sum::<f32>()
            / (road.len() - 1) as f32;
        let period = 2. * (road.len() - 1) as f32 + std::f32::consts::PI;
        assert!((host.lane - 2.44).abs() < 1e-4);
        assert!((host.speed * spacing - 14.).abs() < 0.01);
        for other in cars()
            .map(|c| decks.driver(c))
            .filter(|c| c.route == host.route)
        {
            if std::ptr::eq(other, host) {
                continue;
            }
            assert_eq!(host.speed, other.speed);
            assert_eq!(host.lane, other.lane);
            let separation = (host.offset - other.offset).abs();
            minimum = minimum.min(separation.min(period - separation) * spacing);
        }
    }
    eprintln!("port_approaches={counts:?} minimum_loop_spacing_m={minimum:.3}");
    assert!(minimum > 70. && counts[0] > 0 && counts[1] > 0);
}
