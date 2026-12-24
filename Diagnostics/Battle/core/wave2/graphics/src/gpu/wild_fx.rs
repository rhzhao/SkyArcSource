//! Forest fire, windblown smoke and the opaque remains of a struck building.
//! The aircraft and both views use the same snapshot. Smoke remembers only
//! the wind and its birth positions for the active match, on simulation time.
use super::battle_fx::{Batch, Sprite};
use crate::world::{Mesh, Vertex};
use glam::Vec3;
use sky_battle::{Snapshot, Ward};
use sky_world::battle::{buildings, rubble::blocks, Block};
use std::{
    cell::RefCell,
    collections::{BTreeMap, VecDeque},
};

const CELL: f32 = 8.;
const PATCH: i32 = 5; // nearby fires share their high column above the canopy
const MASONRY: f32 = 3.; // opaque architecture, including night sky fill, no lit windows

#[derive(Clone, Copy)]
struct Source {
    p: Vec3,
    start: f32,
    heat: f32,
}

fn phase(x: i32, z: i32) -> f32 {
    let hash = (x as u32).wrapping_mul(0x8351_2981) ^ (z as u32).wrapping_mul(0x3724_9f2b);
    (hash >> 16) as f32 * (std::f32::consts::TAU / 65536.)
}

fn puff(out: &mut Batch, p: Vec3, radius: f32, rgb: Vec3, alpha: f32, glow: bool) {
    if alpha > 0.002 {
        out.sprites.push(Sprite {
            p,
            radius,
            color: rgb.extend(alpha.min(1.)),
            glow,
        });
    }
}

/// Flames start at the floor. In a hot cell the upper tongue reaches the
/// trees' crowns. Lean the tips in the wind without moving the ignition site.
fn flames(out: &mut Batch, source: Source, time: f32, wind: Vec3, seed: f32, eye: Vec3) {
    let Source { p, start, heat } = source;
    let fire = heat.sqrt();
    let age = time - start;
    let flicker = (time * 10. + seed).sin();
    let height = (3. + 17. * fire) * (age * 0.7).min(1.);
    let visible = (p.distance(eye) / 14.).clamp(0., 1.);
    let root = p + Vec3::Y * (0.7 + height * 0.23);
    puff(
        out,
        root,
        2. + fire * (5.5 + flicker),
        Vec3::new(2.75, 0.76, 0.075),
        (0.58 + 0.08 * flicker) * fire * visible,
        true,
    );
    let sway = Vec3::new((seed + time * 2.3).sin(), 0., (seed + time * 1.7).cos());
    let tip = p
        + wind * (0.45 * fire)
        + sway * fire * 1.7
        + Vec3::Y * (1. + height * (0.7 + 0.15 * (time * 6. + seed).cos()));
    puff(
        out,
        tip,
        1.4 + 5.5 * fire,
        Vec3::new(2.4, 0.32, 0.026),
        0.51 * heat * visible,
        true,
    );
    puff(
        out,
        tip + Vec3::Y * (2. + fire * 5.) + wind * fire,
        3. + fire * 6.,
        Vec3::new(0.058, 0.047, 0.036),
        0.36 * fire * (age * 0.5).min(1.),
        false,
    );
}

/// Wind is sampled at the aircraft and can change rapidly in a gust. Keep
/// integrated displacement, not the instantaneous wind times the puff's age.
#[derive(Clone, Copy)]
struct WindSample {
    time: f32,
    wind: Vec3,
    distance: glam::DVec3,
}

const INTERVAL: f32 = 1.2;
const LIFE: f32 = 48.;

#[derive(Default)]
struct History {
    generation: u64,
    winds: VecDeque<WindSample>,
    // Birth position, summed heat and cell count of emitted forest puffs.
    origins: BTreeMap<(i32, i32, i32), (Vec3, f32, f32)>,
}

thread_local! {
    static HISTORY: RefCell<History> = RefCell::new(History::default());
}

impl History {
    fn update(&mut self, generation: u64, time: f32, wind: Vec3) {
        if self.generation != generation || self.winds.back().is_some_and(|w| time < w.time) {
            *self = Self {
                generation,
                ..Self::default()
            };
        }
        let distance = if let Some(last) = self.winds.back() {
            if last.time == time {
                return;
            } // paused, mirror or second eye
            let dt = f64::from(time - last.time);
            last.distance + (last.wind + wind).as_dvec3() * (0.5 * dt)
        } else {
            glam::DVec3::ZERO
        };
        self.winds.push_back(WindSample {
            time,
            wind,
            distance,
        });
        while self.winds.len() > 1 && self.winds[1].time <= time - LIFE {
            self.winds.pop_front();
        }
    }

    fn travel(&self, born: f32) -> Vec3 {
        let now = self.winds.back().unwrap();
        let i = self.winds.partition_point(|w| w.time <= born);
        let then = if i == 0 {
            // A capture can first see a developed fire. Before the oldest
            // observation only that first wind is available.
            let first = self.winds[0];
            first.distance + first.wind.as_dvec3() * f64::from(born - first.time)
        } else if i == self.winds.len() {
            now.distance
        } else {
            let (a, b) = (self.winds[i - 1], self.winds[i]);
            a.distance
                .lerp(b.distance, f64::from((born - a.time) / (b.time - a.time)))
        };
        (now.distance - then).as_vec3()
    }
}

/// Stable emission times do not depend on which cell is still burning.
/// Each forest puff keeps its birth centre, width and heat. Cold patches
/// never draw a column, even when the snapshots were restored from disk.
fn column(
    out: &mut Batch,
    roots: &[Source],
    time: f32,
    history: &mut History,
    key: (i32, i32),
    extend: bool,
) {
    let seed = phase(key.0, key.1);
    let offset = seed * (INTERVAL / std::f32::consts::TAU);
    let k = ((time - offset) / INTERVAL).floor() as i32;
    for i in 0..40 {
        let index = k - i;
        let born = index as f32 * INTERVAL + offset;
        let t = time - born;
        // fire_fx already draws the lower part of a wreck / building column.
        let join = if extend { 6. } else { 0. };
        let fade = ((t - join) / 2.5).clamp(0., 1.) * ((LIFE - t) / 19.).clamp(0., 1.);
        if fade <= 0. {
            continue;
        }
        let slot = (key.0, key.1, index);
        let (origin, heat, count) = if extend {
            let fire = roots[0];
            if born < fire.start {
                break;
            }
            (fire.p, fire.heat, 1.)
        } else if let Some(&emitted) = history.origins.get(&slot) {
            emitted
        } else {
            let (mut p, mut heat, mut count) = (Vec3::ZERO, 0., 0_f32);
            for r in roots.iter().filter(|r| r.start <= born) {
                p += r.p;
                heat += r.heat;
                count += 1.;
            }
            if count == 0. {
                continue;
            }
            let emitted = (p / count, heat, count);
            history.origins.insert(slot, emitted);
            emitted
        };
        let (s, c) = (seed + 1.78 * index as f32).sin_cos();
        let u = t / LIFE;
        let drift = history.travel(born) * (0.45 + 0.48 * u);
        let rise = t * (7.2 - 2.5 * u);
        let curl = Vec3::new(s, 0.28 * c, c) * (1.4 + 0.22 * t);
        let radius = (7. + 2.1 * count.sqrt() + 1.12 * t) * (1. + 0.1 * s);
        let alpha = 0.52 * (heat / count).sqrt() * fade;
        let ash = Vec3::new(0.038, 0.034, 0.031).lerp(Vec3::new(0.215, 0.20, 0.19), u);
        puff(
            out,
            origin + Vec3::Y * (8. + rise) + drift + curl,
            radius,
            ash,
            alpha,
            false,
        );
    }
}

pub(super) fn collect(s: &Snapshot, eye: Vec3, out: &mut Batch) {
    if !s.time.is_finite() {
        return;
    }
    let wind = if s.wind.is_finite() {
        s.wind
    } else {
        Vec3::ZERO
    };
    HISTORY.with(|past| {
        let mut history = past.borrow_mut();
        history.update(s.generation, s.time, wind);
        draw_fire(s, eye, wind, &mut history, out);
    });
}

fn draw_fire(s: &Snapshot, eye: Vec3, wind: Vec3, history: &mut History, out: &mut Batch) {
    let mut patches = BTreeMap::<(i32, i32), Vec<Source>>::new();
    for b in &s.burn {
        // Saved cold scars have charred > 0 and flame == 0. Never infer a
        // live fire from the scar or from an old crash / explosion event.
        if !b.flame.is_finite() || b.flame <= 0. || !b.start.is_finite() || b.start > s.time {
            continue;
        }
        let x = (b.x as f32 + 0.5) * CELL;
        let z = (b.z as f32 + 0.5) * CELL;
        if x.abs().max(z.abs()) >= crate::world::SPAN {
            continue;
        }
        let y = sky_world::relief::surface(x.into(), z.into()) as f32;
        if y <= sky_world::water(x.into(), z.into()) as f32 {
            continue;
        }
        let source = Source {
            p: Vec3::new(x, y, z),
            start: b.start,
            heat: b.flame.min(1.),
        };
        flames(out, source, s.time, wind, phase(b.x, b.z), eye);
        patches
            .entry((b.x.div_euclid(PATCH), b.z.div_euclid(PATCH)))
            .or_default()
            .push(source);
    }
    // An extinguished patch stops drawing the whole column. Discard its
    // birth records too, so a later ignition cannot flash old smoke back on.
    history.origins.retain(|&(x, z, index), _| {
        index as f32 * INTERVAL >= s.time - LIFE - INTERVAL && patches.contains_key(&(x, z))
    });
    for (&(x, z), roots) in &patches {
        column(out, roots, s.time, history, (x, z), false);
    }
    for f in &s.fires {
        let age = s.time - f.start;
        if !f.size.is_finite()
            || f.size < 4.
            || !f.p.is_finite()
            || !f.life.is_finite()
            || !(0.0..f.life).contains(&age)
        {
            continue;
        }
        // The forest supplies the column for a concurrent crash ignition.
        // A later front arriving at an old fire must not erase its high smoke.
        if patches
            .values()
            .flatten()
            .any(|r| r.start <= f.start + 5. && r.p.distance_squared(f.p) < 16. * 16.)
        {
            continue;
        }
        let source = Source {
            p: f.p,
            start: f.start,
            heat: (f.size / 10.).min(1.) * ((f.life - age) / 12.).min(1.),
        };
        column(
            out,
            &[source],
            s.time,
            history,
            (f.p.x as i32, f.p.z as i32),
            true,
        );
    }
}

/// Solid, oriented blocks with six outward faces. Exposed undersides matter
/// while floor slabs tumble. Keep the albedo and soot from the ruin generator.
fn solid(m: &mut Mesh, b: Block) {
    let x = b.rotation * Vec3::X * b.half.x;
    let y = b.rotation * Vec3::Y * b.half.y;
    let z = b.rotation * Vec3::Z * b.half.z;
    for (normal, u, v) in [(x, y, z), (y, z, x), (z, x, y)] {
        for sign in [-1., 1.] {
            let p = b.center + normal * sign;
            let a = u * sign;
            m.face(
                [p - a - v, p + a - v, p + a + v, p - a + v],
                b.rgb.extend(0.).to_array(),
                MASONRY,
            );
        }
    }
}

/// One real wall triangle per building side. Each city owns its own set.
/// Geometry and owner IDs are from the same pages that demolition edits.
#[derive(Default)]
pub(super) struct WallMarks(Vec<[Option<Wall>; 4]>);

#[derive(Clone, Copy)]
struct Wall {
    center: Vec3,
    normal: Vec3,
    radius: f32,
    score: f32,
    #[cfg(test)]
    triangle: [Vec3; 3],
}

impl WallMarks {
    /// Keep only the inscribed circle of a representative vertical triangle
    /// that remains visible at every distance. Never use the inventory box
    /// as a surface: stadiums, towers and recessed walls can be metres away.
    pub(super) fn page(&mut self, page: &Mesh, ids: &[u32]) {
        let n = buildings().last().map_or(0, |b| b.id as usize + 1);
        self.0.resize(n, [None; 4]);
        let mut registry = vec![None; n];
        for b in buildings() {
            registry[b.id as usize] = Some(b);
        }
        for tile in page.scenery.iter().filter(|tile| tile.reach.is_infinite()) {
            for i in (tile.far.start as usize..tile.far.end as usize).step_by(3) {
                let id = ids[i / 3] as usize;
                let Some(&Some(b)) = registry.get(id) else {
                    continue;
                };
                let vertex = |j: usize| Vec3::from(page.vertices[page.indices[i + j] as usize].p);
                let (a, q, r) = (vertex(0), vertex(1), vertex(2));
                let cross = (q - a).cross(r - a);
                let Some(mut normal) = cross.try_normalize() else {
                    continue;
                };
                if normal.y.abs() > 0.22 {
                    continue;
                }
                let sides = Vec3::new(q.distance(r), r.distance(a), a.distance(q));
                let perimeter = sides.element_sum();
                let radius = cross.length() / perimeter;
                if radius < 0.16 {
                    continue;
                }
                let center = a + ((q - a) * sides.y + (r - a) * sides.z) / perimeter;
                let delta = center - b.center;
                let x = Vec3::new(b.axis.x, 0., b.axis.y);
                let z = x.cross(Vec3::Y);
                let (basis, half, side) = if normal.dot(z).abs() > normal.dot(x).abs() {
                    (z, b.half.z, 0)
                } else {
                    (x, b.half.x, 1)
                };
                let depth = delta.dot(basis);
                if depth.abs() < 0.24 * half {
                    continue;
                }
                let index = if depth < 0. { side + 2 } else { side };
                let outward = basis * depth.signum();
                if normal.dot(outward) < 0. {
                    normal = -normal;
                }
                // Prefer exposed, broad faces over internal partitions and trim.
                let score = radius.min(4.) * normal.dot(outward) * (depth.abs() / half).min(1.15);
                let best = &mut self.0[id][index];
                if best.as_ref().is_none_or(|old| old.score < score) {
                    *best = Some(Wall {
                        center,
                        normal,
                        radius,
                        score,
                        #[cfg(test)]
                        triangle: [a, q, r],
                    });
                }
            }
        }
    }

    /// Only registered, destructible buildings with a running collapse timeline
    /// lose their original walls. All other damage needs an actual wall anchor.
    pub(super) fn rubble(&self, wards: &[Ward]) -> Mesh {
        let mut m = Mesh::default();
        for w in wards {
            if !w.collapse.is_finite() || !w.damage.is_finite() {
                continue;
            }
            let Some(building) = buildings().iter().find(|b| b.id == w.id) else {
                continue;
            };
            let start = m.indices.len();
            if w.id <= 1571 && w.collapse > 0. {
                for block in blocks(building, w.collapse, w.seed) {
                    solid(&mut m, block);
                }
            } else if w.damage > 0. {
                if let Some(wall) = self
                    .0
                    .get(w.id as usize)
                    .and_then(|s| s[(w.seed & 3) as usize])
                {
                    scar(&mut m, wall, w);
                }
            }
            m.sector(start, None, 0.);
        }
        // A city page has scenery sectors, no terrain tiles, no transparency
        // or tree instances. Shadow, mirror and main view share every index.
        m.cut = m.indices.len() as u32;
        m.glass_start = m.vertices.len() as u32;
        m.casters = 0..m.cut;
        m
    }
}

/// Project the whole fan into the supporting triangle, with just enough
/// offset to avoid fighting the wall in the depth buffer.
fn scar(m: &mut Mesh, wall: Wall, ward: &Ward) {
    let normal = wall.normal;
    let along = Vec3::Y.cross(normal).normalize();
    let up = normal.cross(along);
    let radius = (0.72 + 4.5 * ward.damage.min(1.).sqrt()).min(0.56 * wall.radius);
    let center = wall.center + normal * 0.025;
    let point = |p: Vec3, shade: f32| Vertex {
        p: p.to_array(),
        n: normal.to_array(),
        paint: [shade, shade * 0.85, shade * 0.68, 0.],
        part: MASONRY,
    };
    let base = m.vertices.len() as u32;
    m.vertices.push(point(center, 0.006));
    for i in 0..16 {
        let (s, c) = (std::f32::consts::TAU * i as f32 / 16.).sin_cos();
        let vary = phase(ward.seed as i32, i as i32).cos();
        let offset = along * c + up * (s + 0.7 * s.max(0.).powi(2));
        let p = center + offset * radius * (0.82 + 0.17 * vary);
        m.vertices.push(point(p, 0.058 + 0.027 * vary));
        m.indices
            .extend([base, base + 1 + i, base + 1 + (i + 1) % 16]);
    }
}

/// Standalone entry point for geometry tests without a GPU or a City.
#[cfg(test)]
pub(super) fn rubble(wards: &[Ward]) -> Mesh {
    #[cfg(not(feature = "survey143"))]
    if wards
        .iter()
        .any(|w| w.damage > 0. && (w.id > 1571 || w.collapse <= 0.))
    {
        return test_walls().rubble(wards);
    }
    WallMarks::default().rubble(wards)
}

#[cfg(all(test, not(feature = "survey143")))]
fn test_walls() -> &'static WallMarks {
    static MARKS: std::sync::OnceLock<WallMarks> = std::sync::OnceLock::new();
    MARKS.get_or_init(|| {
        let mut marks = WallMarks::default();
        crate::world::kovik::battle_districts(&mut Mesh::default(), |page, ids| {
            marks.page(&page, &ids);
        });
        marks
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::survey::MirrorFlags;
    use sky_battle::{BurnCell, Fire};

    fn collect_forest(s: &Snapshot) -> Vec<Sprite> {
        let mut batch = Batch::default();
        collect(s, Vec3::new(1500., 250., 550.), &mut batch);
        batch.sprites
    }

    #[test]
    fn wind_carries_smoke_above_the_crowns_then_cold_scars_stay_dark() {
        // Grove beside the demonstration approach. Ground comes from the
        // actual relief, and the shared renderer must consume our batch.
        let y = sky_world::relief::surface(1596., 236.) as f32;
        let mut s = Snapshot {
            generation: 13001,
            time: 5.,
            wind: Vec3::X * 5.,
            burn: vec![BurnCell {
                x: 199,
                z: 29,
                start: 5.,
                flame: 1.,
                charred: 0.,
            }],
            ..Snapshot::default()
        };
        let fresh = collect_forest(&s);
        assert!(fresh
            .iter()
            .any(|v| v.glow && v.p.x == 1596. && v.p.z == 236.));
        assert!(fresh.iter().all(|v| v.p.y < y + 4.));
        s.time = 65.;
        let smoke = collect_forest(&s);
        let top = smoke.iter().max_by(|a, b| a.p.y.total_cmp(&b.p.y)).unwrap();
        assert!(!top.glow && top.p.y > y + 200. && top.p.x > 1596. + 150.);
        assert!(smoke
            .iter()
            .all(|v| v.p.is_finite() && (0.0..=1.0).contains(&v.color.w)));
        assert_eq!(
            super::super::effects::collect(&s, Vec3::ZERO).len(),
            smoke.len()
        );
        // A new ignition in the patch cannot teleport the old plume.
        s.burn.push(BurnCell {
            x: 198,
            z: 28,
            start: 64.,
            flame: 0.6,
            charred: 0.,
        });
        assert!(collect_forest(&s).iter().any(|v| v.p == top.p));
        s.wind = Vec3::NEG_X * 5.;
        // Same clock reading, even after reversing the instantaneous wind.
        assert!(collect_forest(&s).iter().any(|v| v.p == top.p));
        let old = smoke.iter().find(|v| v.p.y > y + 160.).unwrap();
        s.time += 0.01;
        assert!(collect_forest(&s)
            .iter()
            .any(|v| v.p.distance(old.p) < 0.25));
        // A new generation at the same time must not inherit the old wind.
        s.generation += 1;
        assert!(collect_forest(&s)
            .iter()
            .any(|v| v.p.y > y + 190. && v.p.x < 1596. - 120.));
        s.wind = Vec3::X * 5.;
        s.time -= 1.;
        assert!(collect_forest(&s).iter().any(|v| v.p.x > 1596. + 150.));
        for b in &mut s.burn {
            b.flame = 0.;
            b.charred = 1.;
        }
        assert!(collect_forest(&s).is_empty());
        s.burn[0].flame = 1.;
        s.time = 4.;
        assert!(collect_forest(&s).is_empty());
    }

    #[test]
    fn crash_and_forest_share_one_high_column() {
        let p = Vec3::new(1596., sky_world::relief::surface(1596., 236.) as f32, 236.);
        let mut s = Snapshot {
            generation: 13003,
            time: 40.,
            fires: vec![Fire {
                p,
                life: 90.,
                size: 9.,
                ..Fire::default()
            }],
            ..Snapshot::default()
        };
        assert!(collect_forest(&s)
            .iter()
            .any(|v| !v.glow && v.p.y > p.y + 125.));
        s.burn.push(BurnCell {
            x: 199,
            z: 29,
            flame: 0.75,
            ..BurnCell::default()
        });
        let both = collect_forest(&s);
        let mut late = s.clone();
        late.generation += 1;
        late.burn[0].start = 30.;
        assert!(collect_forest(&late).iter().any(|v| v.p.y > p.y + 125.));
        s.fires.clear();
        assert_eq!(both.len(), collect_forest(&s).len());
        s.burn.clear();
        assert!(collect_forest(&s).is_empty());
    }

    #[test]
    fn finishing_the_oldest_cell_does_not_move_earlier_puffs() {
        let mut s = Snapshot {
            generation: 13005,
            time: 200.,
            burn: vec![
                BurnCell {
                    x: 199,
                    z: 29,
                    start: 0.,
                    flame: 0.02,
                    charred: 1.,
                },
                BurnCell {
                    x: 198,
                    z: 28,
                    start: 17.5,
                    flame: 0.4,
                    charred: 1.,
                },
            ],
            ..Snapshot::default()
        };
        let before = collect_forest(&s);
        let high: Vec<_> = before.iter().filter(|v| v.p.y > 100.).collect();
        assert!(high.len() > 10);
        s.burn[0].flame = 0.;
        let after = collect_forest(&s);
        for old in high {
            assert!(after
                .iter()
                .any(|v| v.p == old.p && v.radius == old.radius && v.color == old.color));
        }
        s.burn[1].flame = 0.;
        assert!(collect_forest(&s).is_empty());
        // Re-ignite a different cell of this patch before LIFE elapses.
        s.time += 2.;
        s.burn.push(BurnCell {
            x: 198,
            z: 29,
            start: s.time,
            flame: 0.02,
            charred: 0.,
        });
        let fresh = collect_forest(&s);
        assert!(fresh.iter().any(|v| v.glow));
        assert!(fresh.iter().all(|v| v.p.y < 100.));
    }

    #[test]
    fn registered_workshop_and_lakeside_ruins_fill_the_same_three_passes() {
        let wards = [
            Ward {
                id: 29,
                damage: 1.,
                collapse: 0.53,
                seed: 10,
            },
            Ward {
                id: 74,
                damage: 1.,
                collapse: 1.,
                seed: 5,
            },
        ];
        let mesh = rubble(&wards);
        assert!(mesh.tiles.is_empty());
        assert_eq!(mesh.scenery.len(), 2);
        assert_eq!(mesh.casters, 0..mesh.indices.len() as u32);
        assert_eq!(mesh.cut, mesh.casters.end);
        assert_eq!(mesh.glass_start as usize, mesh.vertices.len());
        assert_eq!(MirrorFlags::new(&mesh, false).scenery.len(), 2);
        let mut cursor = 0;
        for (sector, ward) in mesh.scenery.iter().zip(wards) {
            let building = buildings().iter().find(|b| b.id == ward.id).unwrap();
            let pieces = blocks(building, ward.collapse, ward.seed);
            assert!(!pieces.is_empty());
            assert_eq!(sector.far.start, cursor);
            assert_eq!(sector.far.len(), pieces.len() * 36);
            cursor = sector.far.end;
            for (indices, piece) in mesh.indices[sector.far.start as usize..cursor as usize]
                .chunks_exact(36)
                .zip(pieces)
            {
                for &index in indices {
                    let v = mesh.vertices[index as usize];
                    let p = Vec3::from(v.p);
                    assert!(sector.center.distance(p) <= sector.radius);
                    let local = piece.rotation.inverse() * (p - piece.center);
                    assert!((local.abs() - piece.half).abs().max_element() < 0.003);
                    assert!(Vec3::from(v.n).dot(p - piece.center) > 0.);
                    assert_eq!(v.paint, piece.rgb.extend(0.).to_array());
                }
            }
        }
        assert_eq!(cursor, mesh.cut);
    }

    #[cfg(not(feature = "survey143"))]
    #[test]
    fn scars_fit_inside_the_real_wall_on_all_four_sides() {
        for id in [29, 74, 1572, 1573, 1574] {
            for seed in 0..4 {
                let ward = Ward {
                    id,
                    seed,
                    damage: 0.35,
                    collapse: 0.,
                };
                let mesh = rubble(&[ward]);
                let wall = test_walls().0[id as usize][seed as usize]
                    .unwrap_or_else(|| panic!("no supporting triangle for {id}, side {seed}"));
                let [a, b, c] = wall.triangle;
                assert_eq!(mesh.vertices.len(), 17);
                let n = (b - a).cross(c - a).normalize();
                for vertex in &mesh.vertices {
                    let p = Vec3::from(vertex.p);
                    assert!(((p - a).dot(wall.normal) - 0.025).abs() < 0.002);
                    for (u, v) in [(a, b), (b, c), (c, a)] {
                        assert!(
                            (v - u).cross(p - u).dot(n) >= 0.,
                            "off the wall of {id}, side {seed}"
                        );
                    }
                }
            }
        }
    }

    #[cfg(not(feature = "survey143"))]
    #[test]
    fn light_damage_and_landmarks_only_get_local_marks() {
        let light = Ward {
            id: 29,
            damage: 0.04,
            collapse: 0.,
            seed: 3,
        };
        let mark = rubble(&[light]);
        assert_eq!(mark.indices.len(), 16 * 3);
        assert!(mark.scenery[0].radius < 4.);
        let protected = Ward {
            id: 1572,
            damage: 1.,
            collapse: 1.,
            ..light
        };
        assert_eq!(rubble(&[protected]).indices.len(), mark.indices.len());
        let retired = Ward { id: 58, ..light };
        let intact = Ward {
            damage: 0.,
            ..light
        };
        assert!(rubble(&[retired, intact]).scenery.is_empty());
        assert!(rubble(&[]).indices.is_empty());
    }
}
