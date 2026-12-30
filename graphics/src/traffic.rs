//! Authored vehicle order, lane offsets and clock, grounded on the flight map.
//! Positions are a pure function of the replay clock, including pause and seek.
use glam::{Quat, Vec3, Vec4};
use std::sync::OnceLock;
#[cfg(not(feature = "survey143"))]
mod contact;
#[cfg(not(feature = "survey143"))]
pub(crate) use contact::RoadDecks;
const DATA: &[u8] = include_bytes!("../assets/traffic.bin");
#[derive(Clone, Copy)]
pub struct Car {
    route: usize,
    #[cfg(not(feature = "survey143"))]
    wheels: contact::Wheels,
    #[cfg(not(feature = "survey143"))]
    ordinal: usize,
    offset: f32,
    speed: f32,
    lane: f32,
    pub tint: [f32; 3],
}
pub struct Model {
    #[cfg_attr(not(feature = "survey143"), allow(dead_code))]
    pub batch: u32,
    #[cfg_attr(not(any(feature = "survey143", test)), allow(dead_code))]
    pub total: u32,
    pub source_moving: u32,
    pub cars: Vec<Car>,
    pub vertices: &'static [u8],
    pub triangles: &'static [u8],
}
pub struct Fleet {
    pub(crate) roads: Vec<Vec<Vec3>>,
    pub models: Vec<Model>,
    pub count: usize,
    #[cfg(not(feature = "survey143"))]
    decks: OnceLock<RoadDecks>,
}
struct Cursor(&'static [u8]);
impl Cursor {
    fn take(&mut self, n: usize) -> &'static [u8] {
        let (head, rest) = self.0.split_at(n);
        self.0 = rest;
        head
    }
    fn word(&mut self) -> u32 {
        u32::from_le_bytes(self.take(4).try_into().unwrap())
    }
    fn real(&mut self) -> f32 {
        f32::from_bits(self.word())
    }
    fn vec(&mut self) -> [f32; 3] {
        [self.real(), self.real(), self.real()]
    }
}
pub fn fleet() -> &'static Fleet {
    for_map(false)
}
pub(crate) fn for_map(atlas:bool)->&'static Fleet {
    static F: OnceLock<Fleet> = OnceLock::new();
    static BASE: OnceLock<Fleet> = OnceLock::new();
    let store=if atlas{&BASE}else{&F};
    store.get_or_init(|| {
        let mut src = Cursor(DATA);
        assert_eq!(src.word(), 0x31524143);
        let (nr, nm, count) = (src.word(), src.word(), src.word() as usize);
        let mut roads: Vec<Vec<Vec3>> = (0..nr)
            .map(|_| (0..src.word()).map(|_| Vec3::from(src.vec())).collect())
            .collect();
        #[cfg(not(feature = "survey143"))]
        if !atlas{crate::world::kovik::traffic(&mut roads);}
        if atlas || cfg!(feature="survey143"){
            // Keep the two approach streets up to the next surviving junction.
            // Divert vehicles from the three closed links onto the perimeter.
            roads[17].truncate(80);
            roads[26].drain(..45);
            for id in [113, 114, 134] {
                roads[id].clear();
            }
            // Keep the longest surviving approach of a severed two-way route.
            // The turnaround needs space for the lane offset and the car nose.
            for path in &mut roads {
                if !path.iter().any(|p| crate::world::downtown(p.x, p.z)) {
                    continue;
                }
                let mut best = 0..0;
                let mut start = 0;
                for end in 0..=path.len() {
                    if end < path.len() && !crate::world::downtown(path[end].x, path[end].z) {
                        continue;
                    }
                    let segment = start..end;
                    if segment.len() > best.len() {
                        best = segment;
                    }
                    start = end + 1;
                }
                if best.len() < 32 {
                    path.clear();
                    continue;
                }
                if best.start != 0 {
                    best.start += 7;
                }
                if best.end != path.len() {
                    best.end -= 7;
                }
                *path = path[best].to_vec();
            }
        }
        #[cfg(not(feature = "survey143"))]
        let mut next_on_route = vec![0; roads.len()];
        let models: Vec<_> = (0..nm)
            .map(|_| {
                let (batch, total, moving) = (src.word(), src.word(), src.word());
                let (v, i) = (src.word() as usize, src.word() as usize);
                let vertices = src.take(v * 40);
                let triangles = src.take(i * 4);
                #[cfg(not(feature = "survey143"))]
                let wheels = contact::Wheels::measure(vertices);
                let cars = (0..moving)
                    .map(|_| {
                        let route = match src.word() {
                            113 => 10,
                            114 => 8,
                            134 => 12,
                            id => id as usize,
                        };
                        Car {
                            route,
                            #[cfg(not(feature = "survey143"))]
                            ordinal: {
                                let slot = &mut next_on_route[route];
                                *slot += 1;
                                *slot - 1
                            },
                            #[cfg(not(feature = "survey143"))]
                            wheels,
                            offset: src.real(),
                            speed: src.real(),
                            lane: src.real(),
                            tint: src.vec(),
                        }
                    })
                    .filter(|car| !roads[car.route].is_empty())
                    .collect();
                Model {
                    source_moving: moving,
                    batch,
                    total,
                    cars,
                    vertices,
                    triangles,
                }
            })
            .collect();
        assert!(src.0.is_empty());
        assert_eq!(
            count,
            models
                .iter()
                .map(|m| m.source_moving as usize)
                .sum::<usize>()
        );
        let count = models.iter().map(|m| m.cars.len()).sum();
        Fleet {
            #[cfg(not(feature = "survey143"))]
            decks: OnceLock::new(),
            roads,
            models,
            count,
        }
    })
}
impl Fleet {
    // The support query cannot move x or z. Reject out-of-range centres
    // before querying the road, but retain the final 3D test and all four
    // clip planes using the actual grounded height, even at steep bridges.
    pub(crate) fn visible_pose(
        &self,
        car: &Car,
        time: f32,
        mask: Option<u8>,
        eye: Vec3,
        limit_squared: f32,
        planes: &[Vec4; 4],
    ) -> Option<(Vec3, Quat)> {
        let (pos, rot) = self.pose_if(car, time, |p| {
            #[cfg(not(feature = "survey143"))]
            if mask.is_some_and(|bits| crate::world::kovik::zone(p.x, p.z) & bits != 0) {
                return false;
            }
            #[cfg(feature = "survey143")]
            let _ = mask;
            let d = p - eye;
            d.x * d.x + d.z * d.z <= limit_squared
        })?;
        if pos.distance_squared(eye) > limit_squared
            || planes.iter().any(|plane| plane.truncate().dot(pos - eye) < -8.)
        {
            return None;
        }
        Some((pos, rot))
    }

    #[cfg_attr(not(test), allow(dead_code))]
    pub fn pose(&self, car: &Car, time: f32) -> (Vec3, Quat) {
        self.pose_if(car, time, |_| true).expect("unfiltered pose")
    }

    // Each open road is a two-lane loop with semicircular ends. Smooth the
    // tangent across sample boundaries so the lane offset never snaps sideways.
    fn pose_if(
        &self,
        car: &Car,
        time: f32,
        accept: impl FnOnce(Vec3) -> bool,
    ) -> Option<(Vec3, Quat)> {
        use std::f32::consts::PI;
        #[cfg(not(feature = "survey143"))]
        let decks = self.decks.get();
        #[cfg(not(feature = "survey143"))]
        let car = decks.map_or(car, |d| d.driver(car));
        let path = &self.roads[car.route];
        let length = (path.len() - 1) as f32;
        let half = length + PI * 0.5;
        let d = (car.offset + time * car.speed).rem_euclid(half * 2.);
        let (leg, sign) = if d < half { (d, 1.) } else { (d - half, -1.) };
        let t = if sign > 0. {
            leg.min(length)
        } else {
            (length - leg).max(0.)
        };
        #[cfg(not(feature = "survey143"))]
        let t = decks.map_or(t, |d| d.at(car.route, length, t));
        let end = path.len() - 1;
        let j = (t as usize).min(end - 1);
        let f = t - j as f32;
        let dir =
            |k: usize| (path[(k + 1).min(end)] - path[k.saturating_sub(1)]).normalize_or_zero();
        let tangent = dir(j).lerp(dir(j + 1), f) * sign;
        let forward = Vec3::new(tangent.x, 0., tangent.z).normalize_or_zero();
        let turn = (leg - length).max(0.) * 2.;
        let (sin, cos) = turn.sin_cos();
        let offset = car.lane * (sin * forward + cos * forward.cross(Vec3::Y));
        let pivot = path[j].lerp(path[j + 1], f) + offset;
        if !accept(pivot) {
            return None;
        }
        let yaw = forward.x.atan2(forward.z) + turn;
        #[cfg(not(feature = "survey143"))]
        if let Some(decks) = decks {
            let mut guided = pivot;
            guided.y = decks.hint(car.route, j, f);
            return Some(decks.ground(guided, yaw, car.wheels));
        }
        let pitch = -tangent.y.atan2(tangent.x.hypot(tangent.z)) * cos;
        Some((
            pivot,
            Quat::from_rotation_y(yaw) * Quat::from_rotation_x(pitch),
        ))
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn vehicles_follow_the_clock_and_close_their_loops() {
        let f = fleet();
        assert_eq!(f.models.len(), 12);
        assert!([113, 114, 134].into_iter().all(|i| f.roads[i].is_empty()));
        #[cfg(feature = "survey143")]
        {
            assert!(f.roads[17].iter().all(|v| v.x < 2280.));
            assert!(f.roads[26].iter().all(|v| v.z < -3430.));
            assert!(f.count > 0 && f.count < 1123);
            assert!(f
                .roads
                .iter()
                .flatten()
                .all(|p| !crate::world::downtown(p.x, p.z)));
        }
        #[cfg(not(feature = "survey143"))]
        {
            assert!(f.count > 100 && f.count <= 1123);
            assert!(f
                .roads
                .iter()
                .flatten()
                .any(|v| (1700. ..2900.).contains(&v.x) && (-3900. ..-2900.).contains(&v.z)));
        }
        assert_eq!(
            f.models
                .iter()
                .map(|m| (m.total - m.source_moving) as usize)
                .sum::<usize>(),
            659
        );
        for m in &f.models {
            for c in &m.cars {
                let path = &f.roads[c.route];
                assert!(path.len() > 1 && c.speed > 0.);
                let period = (2. * (path.len() - 1) as f32 + std::f32::consts::PI) / c.speed;
                let (p, q) = f.pose(c, 0.);
                assert_eq!((p, q), f.pose(c, 0.));
                assert!(p.distance(f.pose(c, period).0) < 0.02);
                assert!(p.distance(f.pose(c, 1.).0) > 0.35);
                for t in [
                    0.,
                    7.916667,
                    12.,
                    24.,
                    30.,
                    (path.len() as f32 - 1. - c.offset) / c.speed,
                ] {
                    let (a, b) = f.pose(c, t);
                    assert!(a.is_finite() && b.is_normalized());
                    assert!(a.distance(f.pose(c, t + 1. / 120.).0) < 1.);
                }
            }
        }
    }
}
