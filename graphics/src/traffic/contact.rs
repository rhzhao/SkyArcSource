//! Contact in the embedded, fused flight map. The authoring route is an
//! itinerary and a clock, not an elevation survey of the current road.
use super::{for_map, Car, Fleet};
use crate::world::Mesh;
use glam::{IVec2, Quat, Vec2, Vec3, Vec3Swizzles};

#[derive(Clone, Copy, Debug)]
pub(super) struct Wheels {
    half_track: f32,
    half_base: f32,
    bottom: f32,
    patch: Vec2,
}

impl Wheels {
    pub(super) fn measure(vertices: &[u8]) -> Self {
        let points = vertices
            .chunks_exact(40)
            .map(|v| Vec3::from_array(bytemuck::pod_read_unaligned(&v[..12])));
        let bottom = points.clone().map(|v| v.y).fold(f32::INFINITY, f32::min);
        let mut lo = Vec2::splat(f32::INFINITY);
        let mut hi = Vec2::ZERO;
        // The two ends of the tyre's flat contact patch straddle its axle.
        // Use the outer axles for three-axle trucks as well.
        for v in points.filter(|v| v.y == bottom && v.x > 0. && v.z > 0.) {
            lo = lo.min(v.xz());
            hi = hi.max(v.xz());
        }
        let centre = (lo + hi) * 0.5;
        assert!(centre.is_finite() && centre.min_element() > 0.);
        assert!((hi - lo).length() * 0.5 <= PATCH_RADIUS);
        Self {
            half_track: centre.x,
            half_base: centre.y,
            bottom,
            patch: (hi - lo) * 0.5,
        }
    }
}

// Circumradius of the largest measured flat tyre patch, rounded up.
const PATCH_RADIUS: f32 = 0.21;
const PORT_LINK: usize = 57;
// Overlapping ribbons with less clearance cannot form two drivable levels.
const CLEARANCE: f32 = 4.;

#[derive(Clone, Copy)]
struct Layer {
    y: f32,
    low: f32,
    high: f32,
}
impl Layer {
    fn stacked(self) -> bool {
        self.high - self.low >= CLEARANCE
    }

    fn underneath(self) -> bool {
        self.high - self.y >= CLEARANCE
    }
}

struct Triangle {
    a: Vec3,
    u: Vec2,
    v: Vec2,
    dy: Vec2,
    margin: Vec3,
}

impl Triangle {
    fn height(&self, p: Vec2, edge: &mut bool) -> Option<f32> {
        let d = p - self.a.xz();
        let u = self.u.dot(d);
        let v = self.v.dot(d);
        let sides = Vec3::new(u, v, 1. - u - v);
        // Only a footprint straddling an edge needs corner samples. An
        // entire patch on one affine face averages to the centre height.
        *edge |= sides.cmpge(-self.margin).all() && sides.cmple(self.margin).any();
        // Include shared edges in both faces despite f32 roundoff.
        (u >= -1e-5 && v >= -1e-5 && u + v <= 1.00001)
            .then(|| self.a.y + self.dy.dot(Vec2::new(u, v)))
    }
}

fn cell(p: Vec2) -> IVec2 {
    (p * 0.125).floor().as_ivec2()
}

fn distance(p: Vec3, road: &[Vec3]) -> f32 {
    road.windows(2)
        .map(|v| {
            let d = v[1].xz() - v[0].xz();
            let t = ((p.xz() - v[0].xz()).dot(d) / d.length_squared().max(1e-6)).clamp(0., 1.);
            p.xz().distance(v[0].xz() + t * d)
        })
        .fold(f32::INFINITY, f32::min)
}

// A 64 m page holds 8 × 8 road cells. Empty pages have no cell arrays,
// and each occupied cell addresses a slice of the same triangle ID buffer.
#[derive(Default)]
struct Grid {
    origin: IVec2,
    size: IVec2,
    pages: Vec<u32>,
    starts: Vec<u32>,
    indices: Vec<u32>,
}

impl Grid {
    fn index(&self, p: IVec2) -> Option<usize> {
        let q = (p >> 3i32) - self.origin;
        if q.min_element() < 0 || q.cmpge(self.size).any() {
            return None;
        }
        let page = self.pages[(q.y * self.size.x + q.x) as usize];
        (page != u32::MAX).then(|| page as usize + ((p.y & 7) * 8 + (p.x & 7)) as usize)
    }

    fn get(&self, p: IVec2) -> Option<&[u32]> {
        let i = self.index(p)?;
        Some(&self.indices[self.starts[i] as usize..self.starts[i + 1] as usize])
    }

    fn build(bounds: &[[IVec2; 2]]) -> Self {
        let Some(lo) = bounds.iter().map(|b| b[0]).reduce(IVec2::min) else {
            return Self::default();
        };
        let origin = lo >> 3i32;
        let hi = bounds.iter().fold(lo, |a, b| a.max(b[1]));
        let size = (hi >> 3i32) - origin + IVec2::ONE;
        let mut grid = Self {
            origin,
            size,
            pages: vec![u32::MAX; (size.x * size.y) as usize],
            ..Default::default()
        };
        let cells = |[a, b]: [IVec2; 2]| {
            (a.y..=b.y).flat_map(move |z| (a.x..=b.x).map(move |x| IVec2::new(x, z)))
        };
        for p in bounds.iter().copied().flat_map(cells) {
            let q = (p >> 3i32) - origin;
            let base = &mut grid.pages[(q.y * size.x + q.x) as usize];
            if *base == u32::MAX {
                *base = grid.starts.len() as u32;
                grid.starts.resize(grid.starts.len() + 64, 0);
            }
            grid.starts[*base as usize + ((p.y & 7) * 8 + (p.x & 7)) as usize] += 1;
        }
        let mut total = 0;
        for n in &mut grid.starts {
            total += *n;
            *n = total;
        }
        grid.starts.push(total);
        grid.indices.resize(total as usize, 0);
        // Walk backwards so each cell retains the mesh submission order.
        for (id, b) in bounds.iter().enumerate().rev() {
            for p in cells(*b) {
                let i = grid.index(p).expect("cell counted during first pass");
                grid.starts[i] -= 1;
                grid.indices[grid.starts[i] as usize] = id as u32;
            }
        }
        grid
    }
}

#[derive(Default)]
pub(crate) struct RoadDecks {
    faces: Vec<Triangle>,
    tiles: Grid,
    bounds: Vec<[IVec2; 2]>,
    turns: Vec<[f32; 2]>,
    diverted: Vec<Car>,
    guides: Vec<Vec<f32>>,
}

impl RoadDecks {
    // Called only for the compiled eight districts, never the survey,
    // alternate city or test packets. A time-of-day or renderer rebuild
    // reads the same immutable roads. Terrain is sampled separately.
    pub(crate) fn begin(m: &Mesh) -> Option<Self> {
        if m.atlas != Some(127) || for_map(true).decks.get().is_some() {
            return None;
        }
        let mut decks = Self::default();
        for row in m.indices.chunks_exact(3) {
            let a = &m.vertices[row[0] as usize];
            if !matches!(a.paint[3], 24. | 25. | 26. | 28.) || a.part != 3.5 {
                continue;
            }
            decks.face(&[
                a.p,
                m.vertices[row[1] as usize].p,
                m.vertices[row[2] as usize].p,
            ]);
        }
        (!decks.faces.is_empty()).then_some(decks)
    }

    pub(crate) fn face(&mut self, points: &[[f32; 3]]) {
        let a = Vec3::from(points[0]);
        for edge in points[1..].windows(2) {
            let b = Vec3::from(edge[0]);
            let c = Vec3::from(edge[1]);
            let ab = b - a;
            let ac = c - a;
            let det = ab.xz().perp_dot(ac.xz());
            if det.abs() <= 1e-6 {
                continue;
            }
            let u = -ac.xz().perp() / det;
            let v = ab.xz().perp() / det;
            self.faces.push(Triangle {
                a,
                u,
                v,
                margin: Vec3::new(u.length(), v.length(), (u + v).length()) * PATCH_RADIUS,
                dy: Vec2::new(ab.y, ac.y),
            });
            let lo = cell(a.min(b).min(c).xz() - Vec2::splat(PATCH_RADIUS));
            let hi = cell(a.max(b).max(c).xz() + Vec2::splat(PATCH_RADIUS));
            self.bounds.push([lo, hi]);
        }
    }

    fn seal(&mut self) {
        self.tiles = Grid::build(&std::mem::take(&mut self.bounds));
    }

    pub(crate) fn publish(mut self) {
        self.seal();
        let fleet = for_map(true);
        let roads = &fleet.roads;
        self.divert_closed_link(fleet);
        self.guides = roads.iter().map(|path| self.profile(path)).collect();

        // The authoring loop turns around the endpoint. Measure the wheel
        // sweep against the pavement, and body sweep against crossing roads.
        let mut sweep = vec![0f32; roads.len()];
        let mut bodies = vec![0f32; roads.len()];
        let mut lanes = vec![0f32; roads.len()];
        for model in &fleet.models {
            let radius = model
                .vertices
                .chunks_exact(40)
                .map(|v| {
                    Vec3::from_array(bytemuck::pod_read_unaligned(&v[..12]))
                        .xz()
                        .length()
                })
                .fold(0., f32::max);
            for car in &model.cars {
                let car = self.driver(car);
                let id = car.route;
                let w = car.wheels;
                sweep[id] = sweep[id].max(car.lane + w.half_track.hypot(w.half_base));
                bodies[id] = bodies[id].max(car.lane + radius);
                lanes[id] = lanes[id].max(car.lane);
            }
        }
        self.turns = roads
            .iter()
            .enumerate()
            .map(|(id, path)| {
                if path.len() < 6 || sweep[id] == 0. {
                    return [0.; 2];
                }
                let open = |centre: Vec3| {
                    (0..20)
                        .filter(|i| {
                            let offset = Vec2::from_angle(*i as f32 * std::f32::consts::TAU / 20.)
                                * sweep[id];
                            self.deck(centre.xz() + offset).is_none()
                        })
                        .count()
                };
                let end = path.len() - 1;
                [0, end].map(|a| {
                    let point = |k| path[a.abs_diff(k)];
                    let mut offset = usize::from(open(point(0)) > open(point(1)));
                    // Only the short, damaged approach of these two routes
                    // has a near-vertical break across the traffic lanes.
                    if matches!(id, 33 | 35) && a == 0 && end >= 12 {
                        for k in 0..5 {
                            let p = point(k).xz();
                            let d = point(k + 1).xz() - p;
                            let side = d.normalize_or_zero().perp() * lanes[id];
                            let Some(y) = self.deck(p) else { continue };
                            if [d, side, -side].iter().any(|&v| {
                                self.deck(p + v)
                                    .is_some_and(|h| (h - y).abs() > 0.75 * v.length())
                            }) && open(point(k + 2)) == 0
                            {
                                offset = k + 2;
                            }
                        }
                    }
                    // Keep the two busier port approaches out of terminal
                    // junctions. Leave the other streets' clocks untouched.
                    if matches!(id, 6 | 19) && !self.diverted.is_empty() && end >= 32 {
                        let crosses = roads
                            .iter()
                            .enumerate()
                            .filter(|(j, r)| {
                                *j != id && bodies[*j] > 0. && distance(point(0), r) < 0.5
                            })
                            .collect::<Vec<_>>();
                        if let Some(k) = (offset..=8).find(|&k| {
                            open(point(k)) == 0
                                && crosses
                                    .iter()
                                    .all(|(j, r)| distance(point(k), r) > bodies[*j] + bodies[id])
                        }) {
                            offset = k;
                        }
                    }
                    offset as f32
                })
            })
            .collect();
        // Concurrent loads can only publish a complete index of this same
        // embedded geometry. Never make partially decoded pages visible.
        let _ = fleet.decks.set(self);
    }

    // The port replacement removed parts of link 57 over land and water.
    // Transfer its cars to the two surviving approaches at the old terminals.
    // Each joins the host loop at the midpoint of its largest remaining gap,
    // with exactly its lane, speed and period. No seam crossing or overtaking.
    fn divert_closed_link(&mut self, fleet: &Fleet) {
        let roads = &fleet.roads;
        let Some(link) = roads.get(PORT_LINK).filter(|p| p.len() > 1) else {
            return;
        };
        if !link.iter().any(|p| {
            let (x, z) = (f64::from(p.x), f64::from(p.z));
            if crate::world::kovik::zone(p.x, p.z) & 127 != 0 || self.deck(p.xz()).is_some() {
                return false;
            }
            let floor = sky_world::relief::surface(x, z);
            floor < sky_world::water(x, z) || p.y - floor as f32 > 4.
        }) {
            return;
        }
        let drivers = || fleet.models.iter().flat_map(|m| &m.cars);
        let mut hosts = [(6, link[0]), (19, link[link.len() - 1])]
            .into_iter()
            .filter_map(|(id, terminal)| {
                let path = roads.get(id).filter(|p| p.len() > 1)?;
                if terminal.xz().distance(path[0].xz()) > 0.5 {
                    return None;
                }
                let host = drivers().find(|c| c.route == id)?;
                let period = 2. * (path.len() - 1) as f32 + std::f32::consts::PI;
                let slots = drivers()
                    .filter(|c| c.route == id)
                    .map(|c| c.offset)
                    .collect::<Vec<_>>();
                Some((host, period, slots))
            })
            .collect::<Vec<_>>();
        for car in drivers().filter(|c| c.route == PORT_LINK) {
            let mut best = None;
            for (i, (_, period, slots)) in hosts.iter_mut().enumerate() {
                slots.sort_by(f32::total_cmp);
                for (k, &a) in slots.iter().enumerate() {
                    let b = slots.get(k + 1).copied().unwrap_or(slots[0] + *period);
                    if best.is_none_or(|(gap, _, _)| b - a > gap) {
                        best = Some((b - a, i, (a + b) * 0.5 % *period));
                    }
                }
            }
            let Some((_, i, offset)) = best else { break };
            let (host, _, slots) = &mut hosts[i];
            slots.push(offset);
            self.diverted.push(Car {
                route: host.route,
                lane: host.lane,
                speed: host.speed,
                offset,
                ..*car
            });
        }
    }

    pub(super) fn driver<'a>(&'a self, car: &'a Car) -> &'a Car {
        if car.route == PORT_LINK {
            return self.diverted.get(car.ordinal).unwrap_or(car);
        }
        car
    }

    pub(super) fn at(&self, id: usize, end: f32, t: f32) -> f32 {
        let [a, b] = self.turns[id];
        // Ease into the earlier turn at unchanged period and direction.
        // Four stations per station of inset keeps dt'/dt >= 0.5.
        let ease = |u: f32, inset: f32| (1. - u * (0.25 / inset.max(1.))).max(0.).powi(2);
        t + a * ease(t, a) - b * ease(end - t, b)
    }

    // Bridge crossings can differ markedly from the old route elevation.
    // Interpolate a guide from unambiguous neighbouring road surfaces.
    // Only use the authored height if the whole road lacks an anchor.
    fn profile(&self, path: &[Vec3]) -> Vec<f32> {
        let mut profile: Vec<_> = path
            .iter()
            .map(|p| {
                self.select(p.xz(), p.y, &mut false)
                    .filter(|s| !s.stacked())
                    .map_or(f32::NAN, |s| s.y)
            })
            .collect();
        let mut i = 0;
        while i < profile.len() {
            if profile[i].is_finite() {
                i += 1;
                continue;
            }
            let start = i;
            while i < profile.len() && !profile[i].is_finite() {
                i += 1;
            }
            let before = start.checked_sub(1).map(|k| profile[k]);
            let after = profile.get(i).copied();
            for k in start..i {
                profile[k] = match (before, after) {
                    (Some(a), Some(b)) => {
                        a + (b - a) * (k - start + 1) as f32 / (i - start + 1) as f32
                    }
                    (Some(y), _) | (_, Some(y)) => y,
                    _ => path[k].y,
                };
            }
        }
        profile
    }

    pub(super) fn hint(&self, id: usize, j: usize, f: f32) -> f32 {
        let h = &self.guides[id];
        h[j] + (h[j + 1] - h[j]) * f
    }

    fn deck(&self, p: Vec2) -> Option<f32> {
        self.select(p, f32::INFINITY, &mut false).map(|s| s.y)
    }

    fn select(&self, p: Vec2, hint: f32, edge: &mut bool) -> Option<Layer> {
        let mut low = f32::INFINITY;
        let mut high = f32::NEG_INFINITY;
        let mut closest = f32::NEG_INFINITY;
        for &index in self.tiles.get(cell(p))? {
            if let Some(y) = self.faces[index as usize].height(p, edge) {
                low = low.min(y);
                high = high.max(y);
                if (y - hint).abs() < (closest - hint).abs() {
                    closest = y;
                }
            }
        }
        // Intersecting paint and ribbons share the upper surface. Where a
        // full 4 m vehicle clearance separates levels, keep the route's
        // own deck rather than jumping from an underpass onto a bridge.
        let y = if high - low >= CLEARANCE && hint.is_finite() {
            closest
        } else {
            high
        };
        high.is_finite().then_some(Layer { y, low, high })
    }

    fn support(&self, p: Vec2, centre: Layer, edge: &mut bool) -> f32 {
        let terrain = || sky_world::relief::surface(f64::from(p.x), f64::from(p.y)) as f32;
        let Some(s) = self.select(p, centre.y, edge) else {
            return terrain();
        };
        if centre.stacked() {
            // When a triangle ends inside the wheelbase, a wheel may only
            // see the opposite deck. Do not split axles across the crossing.
            let below = centre.y - centre.low >= CLEARANCE && s.y < (centre.low + centre.y) * 0.5;
            let above = centre.underneath() && s.y > (centre.high + centre.y) * 0.5;
            if below || above {
                return centre.y;
            }
        }
        if s.underneath() || centre.underneath() {
            s.y
        } else {
            s.y.max(terrain())
        }
    }

    pub(super) fn ground(&self, mut pos: Vec3, yaw: f32, wheels: Wheels) -> (Vec3, Quat) {
        let heading = Quat::from_rotation_y(yaw);
        let right = (heading * Vec3::X).xz();
        let forward = (heading * Vec3::Z).xz();
        let lateral = right * wheels.half_track;
        let longitudinal = forward * wheels.half_base;
        let p = pos.xz();
        let hint = self.select(p, pos.y, &mut false).unwrap_or(Layer {
            y: pos.y,
            low: pos.y,
            high: pos.y,
        });
        // Sample the actual four corners of a tyre only at a triangle
        // boundary. A centre-only query can pop by a whole kerb height.
        let patch = |q: Vec2| {
            let mut edge = false;
            let c = self.support(q, hint, &mut edge);
            if !edge {
                return (c, 0.);
            }
            let corner = right * wheels.patch.x + forward * wheels.patch.y;
            let other = right * wheels.patch.x - forward * wheels.patch.y;
            let corner_y = |p| self.support(p, hint, &mut false);
            let y = 0.2
                * (c + (corner_y(q + corner) + corner_y(q - corner))
                    + (corner_y(q + other) + corner_y(q - other)));
            (y, y - c)
        };
        let sample = |l: Vec2, f: Vec2| {
            let contacts = [
                patch(p - l - f),
                patch(p + l - f),
                patch(p - l + f),
                patch(p + l + f),
            ];
            let mut low = f32::INFINITY;
            let mut high = f32::NEG_INFINITY;
            for (_, d) in contacts {
                low = low.min(d);
                high = high.max(d);
            }
            // If every tyre overlaps the lip of a cut, corner averaging
            // must not lift all four centres clear of their supports.
            let common = low.max(0.) + high.min(0.);
            contacts.map(|(y, _)| y - common)
        };
        let [a, b, c, d] = sample(lateral, longitudinal);
        let grade = ((c + d) - (a + b)) / (4. * wheels.half_base);
        let crossfall = ((b + d) - (a + c)) / (4. * wheels.half_track);
        // Least-squares plane through the four contact centres. Preserve
        // heading and rigid wheelbase, including through the U-turns.
        let pitch = -grade.atan();
        let roll = (crossfall * pitch.cos()).atan();
        let mut rot = heading * Quat::from_rotation_x(pitch) * Quat::from_rotation_z(roll);
        pos.y = (a + b + c + d) * 0.25
            - wheels.bottom * (1. + grade * grade + crossfall * crossfall).sqrt();
        if grade.abs().max(crossfall.abs()) > 0.2 {
            // Re-evaluate the compressed horizontal footprint on steep
            // changes of grade instead of stretching the wheelbase.
            for _ in 0..4 {
                let l = (rot * Vec3::X).xz() * wheels.half_track;
                let f = (rot * Vec3::Z).xz() * wheels.half_base;
                let [a, b, c, d] = sample(l, f);
                let slope = ((c + d) - (a + b)) / (4. * f.length());
                let camber = (((b + d) - (a + c)) * 0.25 - slope * l.dot(forward)) / l.dot(right);
                let pitch = -slope.atan();
                let roll = (camber * pitch.cos()).atan();
                let next = heading * Quat::from_rotation_x(pitch) * Quat::from_rotation_z(roll);
                pos.y = (a + b + c + d) * 0.25
                    - wheels.bottom * (1. + slope * slope + camber * camber).sqrt();
                let close = next.dot(rot).abs() > 0.9999999;
                rot = next;
                if close {
                    break;
                }
            }
        }
        (pos, rot)
    }
}

#[cfg(test)]
mod audit;
