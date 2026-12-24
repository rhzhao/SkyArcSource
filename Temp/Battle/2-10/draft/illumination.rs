//! Light of explosions, fireballs, burning wrecks and forest fires, and the
//! burn map of the ground. Both follow from the snapshot of the current view.
//! There is no private history, so a restart or a seek leaves nothing behind.
use super::array;
use glam::{Vec2, Vec3};
use sky_battle::{Event, EventKind, Fire, Part, Snapshot, Status, Ward};
use sky_world::battle::{buildings, Building};
use std::cell::RefCell;
use std::collections::BTreeMap;
use wgpu as w;

/// Same sizes as in shaders/illumination.wgsl.
const LAMPS: usize = 8;
const SHADOWS: usize = 2;
const PAGES: i32 = 192;
const DIRECTORY: usize = (PAGES * PAGES) as usize;
const PAGE: usize = 32 * 32;
const CAPACITY: usize = 1024;
const CELL: f32 = 8.;
/// Below this energy a hit is a gun round: sparks, no light on the scenery.
const SMALL: f32 = 0.15;
/// The last buildings of the registry are landmarks. They never fall.
const LAST_DESTRUCTIBLE: u32 = 1571;
/// Distance kept from walls and ground. Shadow rays ignore the first 0.58 m.
const CLEARANCE: f32 = 2.5;
/// The same in a narrow alley.
const TIGHT: f32 = 1.;

#[derive(Clone, Copy, Debug, PartialEq)]
struct Lamp {
    p: Vec3,
    radius: f32,
    rgb: Vec3,
    intensity: f32,
    flicker: f32,
    shadow: bool,
}

#[repr(C)]
#[derive(Clone, Copy, bytemuck::Pod, bytemuck::Zeroable)]
struct Field {
    head: [f32; 4],
    bounds: [f32; 4],
    lamps: [[[f32; 4]; 2]; LAMPS],
}

fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
fn floor(p: Vec3) -> f32 {
    sky_world::relief::floor(p.x.into(), p.z.into()) as f32
}

/// Move a flame out of the ground and of any standing building. fire_shadow
/// starts at the light, inside a wall it would see nothing but that wall.
/// Take the nearest free spot beside or above the walls in question.
fn clear(mut p: Vec3, wards: &[Ward]) -> Vec3 {
    p.y = p.y.max(floor(p) + 2.);
    let near: Vec<(&Building, f32)> = buildings()
        .iter()
        .filter(|b| {
            let reach = b.half.x.hypot(b.half.z) + 6. * CLEARANCE;
            Vec2::new(p.x - b.center.x, p.z - b.center.z).length_squared() < reach * reach
        })
        .map(|b| {
            // Rubble is about a sixth of the height.
            let fallen = wards
                .iter()
                .find(|w| w.id == b.id && b.id <= LAST_DESTRUCTIBLE)
                .map_or(0., |w| w.collapse.clamp(0., 1.));
            (
                b,
                b.center.y - b.half.y + 2. * b.half.y * (1. - 0.84 * fallen),
            )
        })
        .collect();
    let side = |b: &Building| Vec2::new(-b.axis.y, b.axis.x);
    let local = |q: Vec3, b: &Building| {
        let flat = Vec2::new(q.x - b.center.x, q.z - b.center.z);
        Vec2::new(flat.dot(b.axis), flat.dot(side(b)))
    };
    let within = |q: Vec3, b: &Building, top: f32, margin: f32| {
        let l = local(q, b).abs();
        l.x < b.half.x + margin && l.y < b.half.z + margin && q.y < top + margin
    };
    let free = |q: Vec3, margin: f32| near.iter().all(|&(b, top)| !within(q, b, top, margin));
    if free(p, CLEARANCE) {
        return p;
    }
    // An alley leaves less room. Prefer a wider place that is almost as near.
    let mut best = free(p, 0.9 * TIGHT).then_some((3., p));
    let mut offer = |q: Vec3, gap: f32| {
        let q = q.with_y(q.y.max(floor(q) + 2.));
        let cost = q.distance(p) + if gap < CLEARANCE { 3. } else { 0. };
        if free(q, 0.9 * gap) && best.map_or(true, |(c, _)| cost < c) {
            best = Some((cost, q));
        }
    };
    let mut roof = p.y;
    for &(b, top) in near
        .iter()
        .filter(|&&(b, top)| within(p, b, top, CLEARANCE))
    {
        let l = local(p, b);
        for gap in [CLEARANCE, TIGHT] {
            for sign in [-1., 1.] {
                let x = b.axis * (sign * (b.half.x + gap) - l.x);
                let z = side(b) * (sign * (b.half.z + gap) - l.y);
                offer(p + Vec3::new(x.x, 0., x.y), gap);
                offer(p + Vec3::new(z.x, 0., z.y), gap);
            }
            offer(p.with_y(top + gap), gap);
        }
        roof = roof.max(top + CLEARANCE);
    }
    best.map_or(p.with_y(roof), |(_, q)| q)
}

/// The engine and the weapons report one strike up to three times.
fn same_strike(a: &Event, b: &Event) -> bool {
    a.source == b.source
        && a.building == b.building
        && (a.time - b.time).abs() < 0.02
        && a.p.distance_squared(b.p) < 1.
}

/// One lamp for the flash and the fireball that follows it.
fn blast(e: &Event, s: &Snapshot) -> Option<Lamp> {
    let t = s.time - e.time;
    let mut energy = if e.energy > 0. { e.energy } else { 1. };
    if energy < SMALL || !e.p.is_finite() {
        return None;
    }
    // A whole aircraft burns bigger than a warhead, as in fire_fx.
    let crash = e.source == e.target
        && e.part == Part::Body
        && s.plane(e.source).is_some_and(|p| p.status == Status::Gone);
    if crash {
        energy = energy.max(4.);
    }
    let scale = energy.cbrt().clamp(0.55, 2.2);
    let life = (2. * scale.sqrt()).clamp(1.4, 3.);
    if !(0. ..life).contains(&t) {
        return None;
    }
    let flash = 1. - smooth(0.05, 0.24, t);
    let ball = smooth(-0.05, 0.12, t) * (1. - t / life).powf(1.4);
    let fireball = (135. * scale).clamp(80., 200.);
    let near = 14. * flash + 7. * ball;
    let hot = 14. * flash / near.max(1e-4);
    Some(Lamp {
        p: e.p + Vec3::Y * scale * (3. + 4.5 * t),
        radius: fireball + ((260. * scale).clamp(150., 400.) - fireball) * flash,
        rgb: Vec3::new(1., 0.44, 0.13).lerp(Vec3::new(1., 0.84, 0.60), hot),
        intensity: near,
        flicker: 1.,
        shadow: true,
    })
}

/// Same rise and decay as the flames drawn by fire_fx.
fn standing(f: &Fire, time: f32) -> Option<Lamp> {
    let age = time - f.start;
    if !(0. ..f.life).contains(&age) || !f.p.is_finite() || !f.size.is_finite() {
        return None;
    }
    let burning = smooth(-0.1, 0.8, age) * (1. - smooth(0.75 * f.life, f.life, age));
    let seed = f.p.x * 0.7 + f.p.z * 1.3;
    Some(Lamp {
        p: f.p + Vec3::Y * (1.5 + 0.45 * f.size.clamp(0., 14.)),
        radius: (16. + 4.7 * f.size).clamp(20., 60.),
        rgb: Vec3::new(1., 0.41, 0.11),
        intensity: 4.4 * burning * (f.size / 5.).clamp(0.2, 1.),
        flicker: 1. + 0.10 * (time * 11. + seed).sin() + 0.06 * (time * 23. + 2. * seed).sin(),
        shadow: true,
    })
}

/// Neighbouring cells of a forest fire share one lamp per 64 m square.
fn forest(s: &Snapshot, out: &mut Vec<Lamp>) {
    let mut groups = BTreeMap::<(i32, i32), (f32, Vec2)>::new();
    for c in &s.burn {
        if !(c.flame > 0.02 && c.flame.is_finite()) || c.start > s.time {
            continue;
        }
        let flame = c.flame.min(1.);
        let g = groups
            .entry((c.x.div_euclid(8), c.z.div_euclid(8)))
            .or_default();
        g.0 += flame;
        g.1 += Vec2::new(c.x as f32 + 0.5, c.z as f32 + 0.5) * (CELL * flame);
    }
    for ((x, z), (sum, at)) in groups {
        let at = at / sum;
        let mut p = Vec3::new(at.x, 0., at.y);
        p.y = floor(p) + 7.;
        let seed = (x * 5 + z * 11) as f32;
        out.push(Lamp {
            p,
            radius: (26. + 6. * sum.sqrt()).min(60.),
            rgb: Vec3::new(1., 0.38, 0.09),
            intensity: (4.5 * (sum / 8.).sqrt()).min(8.),
            flicker: 1. + 0.09 * (s.time * 7. + seed).sin() + 0.05 * (s.time * 17. + seed).sin(),
            shadow: true,
        });
    }
}

/// The brightest lamps for this eye, brightest first. Only the first two may
/// cast shadows.
fn select(s: &Snapshot, eye: Vec3) -> Vec<Lamp> {
    let mut all = Vec::new();
    let mut struck: Vec<&Event> = Vec::new();
    for e in &s.events {
        if !matches!(
            e.kind,
            EventKind::Explosion | EventKind::Impact | EventKind::BuildingHit
        ) || struck.iter().any(|x| same_strike(x, e))
        {
            continue;
        }
        if let Some(lamp) = blast(e, s) {
            struck.push(e);
            all.push(lamp);
        }
    }
    all.extend(s.fires.iter().filter_map(|f| standing(f, s.time)));
    forest(s, &mut all);
    // Other parts of the game may publish ready lights.
    all.extend(s.lights.iter().map(|l| Lamp {
        p: l.p,
        radius: l.radius.min(400.),
        rgb: l.rgb,
        intensity: l.intensity,
        flicker: 1.,
        shadow: l.shadow,
    }));
    // Flicker stays out of the ranking, or two fires would swap every frame.
    let score = |l: &Lamp| {
        l.intensity * l.radius * l.radius / (l.p.distance_squared(eye) + 9. * l.radius * l.radius)
    };
    all.retain(|l| {
        l.p.is_finite()
            && l.rgb.is_finite()
            && l.radius > 0.
            && l.intensity > 0.01
            && l.intensity.is_finite()
    });
    all.sort_by(|a, b| score(b).total_cmp(&score(a)));
    all.truncate(LAMPS);
    for (i, lamp) in all.iter_mut().enumerate() {
        lamp.p = clear(lamp.p, &s.wards);
        lamp.shadow &= i < SHADOWS;
    }
    all
}

/// Directory and pages for the shader, and the world bounds of the burnt area.
/// No words at all when nothing ever burnt.
fn pack(s: &Snapshot) -> (Vec<u32>, [f32; 4]) {
    const NOTHING: [f32; 4] = [1., 1., -1., -1.];
    let half = PAGES * 16;
    let unorm = |v: f32| (v.clamp(0., 1.) * 65535.).round() as u32;
    let mut words = Vec::new();
    let mut lo = [i32::MAX; 2];
    let mut hi = [i32::MIN; 2];
    for c in &s.burn {
        let inside = (-half..half).contains(&c.x) && (-half..half).contains(&c.z);
        // A cell that has yet to ignite has no flame, but may keep old char.
        let flame = if c.flame.is_finite() && c.start <= s.time {
            unorm(c.flame)
        } else {
            0
        };
        let char = if c.charred.is_finite() {
            unorm(c.charred)
        } else {
            0
        };
        if !inside || (flame | char) == 0 {
            continue;
        }
        if words.is_empty() {
            words.resize(DIRECTORY, 0u32);
        }
        let (x, z) = (c.x + half, c.z + half);
        let entry = (x / 32 + PAGES * (z / 32)) as usize;
        if words[entry] == 0 {
            if words.len() >= DIRECTORY + CAPACITY * PAGE {
                continue;
            }
            words[entry] = words.len() as u32;
            words.resize(words.len() + PAGE, 0);
        }
        let at = words[entry] as usize + (x % 32 + 32 * (z % 32)) as usize;
        let old = words[at];
        words[at] = char.max(old & 0xffff) | flame.max(old >> 16) << 16;
        lo = [lo[0].min(c.x), lo[1].min(c.z)];
        hi = [hi[0].max(c.x), hi[1].max(c.z)];
    }
    if words.is_empty() {
        return (words, NOTHING);
    }
    // The shader blends cell centres, so a cell reaches half a cell further.
    let edge = |cell: i32, by: f32| (cell as f32 + by) * CELL;
    let bounds = [
        edge(lo[0], -0.5),
        edge(lo[1], -0.5),
        edge(hi[0], 1.5),
        edge(hi[1], 1.5),
    ];
    (words, bounds)
}

pub(super) struct Illumination {
    pub(super) field: w::Buffer,
    pub(super) burn: w::Buffer,
    /// Words in `burn`, to upload only when a cell has changed.
    past: RefCell<Vec<u32>>,
}
impl Illumination {
    pub(super) fn new(d: &w::Device) -> Self {
        Self {
            field: array(
                d,
                "Fire light",
                &[<Field as bytemuck::Zeroable>::zeroed()],
                w::BufferUsages::UNIFORM | w::BufferUsages::COPY_DST,
            ),
            // wgpu clears it. Page 0 of the directory means untouched land.
            burn: d.create_buffer(&w::BufferDescriptor {
                label: Some("Burn map"),
                size: ((DIRECTORY + CAPACITY * PAGE) * 4) as u64,
                usage: w::BufferUsages::STORAGE | w::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            }),
            past: RefCell::default(),
        }
    }

    /// Call for every view, also without a battle. That clears the last one.
    pub(super) fn update(&self, queue: &w::Queue, snap: Option<&Snapshot>, eye: Vec3) {
        let (lamps, (words, bounds)) = match snap {
            Some(s) => (select(s, eye), pack(s)),
            None => (Vec::new(), pack(&Snapshot::default())),
        };
        let mut field = Field {
            head: [lamps.len() as f32, 0., 0., 0.],
            bounds,
            lamps: [[[0.; 4]; 2]; LAMPS],
        };
        for (slot, l) in field.lamps.iter_mut().zip(&lamps) {
            let rgb = l.rgb * (l.intensity * l.flicker);
            *slot = [
                l.p.extend(l.radius).to_array(),
                rgb.extend(u8::from(l.shadow).into()).to_array(),
            ];
        }
        queue.write_buffer(&self.field, 0, bytemuck::bytes_of(&field));
        let mut past = self.past.borrow_mut();
        if *past != words {
            if words.is_empty() {
                queue.write_buffer(&self.burn, 0, bytemuck::cast_slice(&vec![0u32; DIRECTORY]));
            } else {
                queue.write_buffer(&self.burn, 0, bytemuck::cast_slice(&words));
            }
            *past = words;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sky_battle::{BurnCell, Light};

    /// The lookup of shaders/illumination.wgsl for one cell.
    fn cell(words: &[u32], x: i32, z: i32) -> (f32, f32) {
        let (x, z) = (x + PAGES * 16, z + PAGES * 16);
        let page = words[((x >> 5) + PAGES * (z >> 5)) as usize] as usize;
        if page == 0 {
            return (0., 0.);
        }
        let v = words[page + ((x & 31) + 32 * (z & 31)) as usize];
        ((v & 0xffff) as f32 / 65535., (v >> 16) as f32 / 65535.)
    }

    #[test]
    fn burn_map_finds_each_cell_and_clears() {
        let burn = |x, z, flame, charred| BurnCell {
            x,
            z,
            start: 2.,
            flame,
            charred,
        };
        let mut s = Snapshot {
            time: 9.,
            burn: vec![
                burn(-1, -1, 0.5, 0.25),
                burn(0, 0, 0., 1.),
                burn(199, 29, 1., 0.),
                burn(199, 29, 0.2, 0.6),
                burn(3071, -3072, 0., 0.5),
                burn(3072, 0, 1., 1.),
            ],
            ..Snapshot::default()
        };
        let (words, bounds) = pack(&s);
        assert_eq!(words.len(), DIRECTORY + 4 * PAGE);
        let near =
            |a: (f32, f32), b: (f32, f32)| (a.0 - b.0).abs() < 1e-4 && (a.1 - b.1).abs() < 1e-4;
        assert!(near(cell(&words, -1, -1), (0.25, 0.5)));
        assert!(near(cell(&words, 0, 0), (1., 0.)));
        assert!(near(cell(&words, 199, 29), (0.6, 1.)));
        assert!(near(cell(&words, 3071, -3072), (0.5, 0.)));
        assert_eq!(cell(&words, 1, 0), (0., 0.));
        assert_eq!(bounds, [-12., -24580., 24580., 244.]);
        // Before ignition there is only the old scar.
        s.time = 1.;
        assert!(near(cell(&pack(&s).0, 199, 29), (0.6, 0.)));
        s.burn.clear();
        let (words, bounds) = pack(&s);
        assert!(words.is_empty() && bounds[0] > bounds[2] && bounds[1] > bounds[3]);
    }

    #[test]
    fn eight_brightest_flames_and_two_shadows() {
        let eye = Vec3::new(-9000., 300., 9000.);
        let mut s = Snapshot {
            time: 10.,
            ..Snapshot::default()
        };
        for i in 0..12 {
            s.fires.push(Fire {
                p: eye + Vec3::new(60. * (i + 1) as f32, 0., 0.),
                start: 0.,
                life: 90.,
                size: 8.,
                building: 0,
            });
        }
        // Two reports of one missile, and a gun round.
        let hit = Event {
            p: eye + Vec3::Z * -300.,
            energy: 1.,
            time: 9.95,
            ..Event::default()
        };
        for kind in [EventKind::Impact, EventKind::Explosion] {
            s.events.push(Event { kind, ..hit });
        }
        s.events.push(Event {
            kind: EventKind::Impact,
            energy: 0.05,
            p: eye,
            ..hit
        });
        let lamps = select(&s, eye);
        assert_eq!(lamps.len(), 8);
        assert!((150. ..=400.).contains(&lamps[0].radius) && lamps[0].p.z < eye.z - 290.);
        assert_eq!(lamps.iter().filter(|l| l.radius > 60.).count(), 1);
        assert!(lamps.iter().enumerate().all(|(i, l)| l.shadow == (i < 2)));
        // A second later the fireball remains, then only the fires do.
        s.time = 11.;
        let ball = select(&s, eye)
            .into_iter()
            .find(|l| l.radius > 60.)
            .unwrap();
        assert!((80. ..=200.).contains(&ball.radius) && ball.intensity < lamps[0].intensity);
        s.time = 14.;
        assert!(select(&s, eye)
            .iter()
            .all(|l| (20. ..=60.).contains(&l.radius)));
        s.time = 91.;
        assert!(select(&s, eye).is_empty());
        s.lights.push(Light {
            p: eye,
            rgb: Vec3::ONE,
            radius: 50.,
            intensity: 2.,
            shadow: false,
        });
        assert!(!select(&s, eye)[0].shadow);
    }

    #[test]
    fn forest_cells_share_a_lamp_above_the_ground() {
        let mut s = Snapshot {
            time: 20.,
            ..Snapshot::default()
        };
        for x in 192..200 {
            s.burn.push(BurnCell {
                x,
                z: 29,
                start: 5.,
                flame: 1.,
                charred: 0.2,
            });
        }
        let lamps = select(&s, Vec3::new(1500., 200., 300.));
        assert_eq!(lamps.len(), 1);
        assert!((lamps[0].p.x - 1568.).abs() < 0.1 && lamps[0].p.y > floor(lamps[0].p));
        assert!((20. ..=60.).contains(&lamps[0].radius));
        for c in &mut s.burn {
            (c.flame, c.charred) = (0., 1.);
        }
        assert!(select(&s, Vec3::ZERO).is_empty() && !pack(&s).0.is_empty());
    }

    #[test]
    fn flames_leave_walls_and_ground() {
        for id in [29, 74] {
            let b = buildings().iter().find(|b| b.id == id).unwrap();
            let wall = b.center + Vec3::new(b.axis.x, 0., b.axis.y) * (b.half.x - 0.5);
            for p in [wall, b.center - Vec3::Y * 500.] {
                let q = clear(p, &[]);
                assert!(q.y >= floor(q) + 1.99);
                for b in buildings() {
                    let flat = Vec2::new(q.x - b.center.x, q.z - b.center.z);
                    let x = flat.dot(b.axis).abs();
                    let z = flat.dot(Vec2::new(-b.axis.y, b.axis.x)).abs();
                    let inside = x < b.half.x + 0.6
                        && z < b.half.z + 0.6
                        && (b.center.y - b.half.y..b.center.y + b.half.y + 0.6).contains(&q.y);
                    assert!(!inside, "{p} moved to {q}, inside building {}", b.id);
                }
            }
            // Once the building is down, a fire in its middle stays there.
            let ward = Ward {
                id,
                damage: 1.,
                collapse: 1.,
                seed: 0,
            };
            assert_eq!(clear(b.center, &[ward]), b.center);
        }
    }
}

/// SKYARC_BATTLE_OUT=<dir> cargo test --release -p sky-arc --lib \
///   --no-default-features --features dev firelight -- --ignored --nocapture
#[cfg(all(test, target_os = "macos", not(feature = "survey143")))]
#[test]
#[ignore = "Requires a desktop GPU. Set SKYARC_BATTLE_OUT to the output directory."]
fn firelight_at_night_and_its_removal() {
    use super::{Settings, TimeOfDay};
    use crate::{capture::Capture, session::Session};
    use sky_battle::{Battle, BurnCell, Pose};

    let dir = std::path::PathBuf::from(std::env::var_os("SKYARC_BATTLE_OUT").unwrap());
    std::fs::create_dir_all(&dir).unwrap();
    let cap = Capture::new([1280, 720], 1);
    let mut session = Session::new(0, false);
    session.seek(200);
    let site = |id| buildings().iter().find(|b| b.id == id).unwrap();
    let grove = Vec3::new(1596., floor(Vec3::new(1596., 0., 236.)), 236.);
    let lake = site(74).center;
    let factory = site(29).center;
    let on_ground = |p: Vec3| Vec3::new(p.x, floor(p) + 2., p.z);
    for (name, target, eye) in [
        (
            "factory",
            on_ground(factory + Vec3::new(0., 0., 45.)),
            factory + Vec3::new(70., 45., 190.),
        ),
        (
            "lakeside",
            on_ground(lake + Vec3::new(-28., 0., 0.)),
            lake + Vec3::new(-190., 20., 90.),
        ),
        ("grove", grove, grove + Vec3::new(-60., 75., 230.)),
    ] {
        let eye = eye.with_y(eye.y.max(floor(eye) + 12.));
        // A cockpit view of a pilot who is gone is a free camera.
        let q = glam::Quat::from_mat4(&glam::Mat4::look_at_rh(eye, target, Vec3::Y).inverse());
        for f in &mut session.frames {
            f.state[..3].copy_from_slice(&eye.to_array());
            f.state[3..6].copy_from_slice(&[0.; 3]);
            f.state[9..13].copy_from_slice(&q.to_array());
        }
        let shot = |session: &mut Session, change: &dyn Fn(&mut Snapshot), time, file: &str| {
            let mut battle = Battle::new(Pose {
                p: eye,
                q,
                v: Vec3::ZERO,
            });
            for p in &mut battle.snap.planes {
                p.status = Status::Gone;
            }
            battle.snap.time = 30.;
            change(&mut battle.snap);
            session.battle = Some(battle);
            let opt = Settings {
                camera: 7,
                time_of_day: time,
                ..Default::default()
            };
            let image = cap.render(session, opt);
            cap.shot(session, opt, &dir.join(format!("{name}-{file}.png")));
            image
        };
        let mean = |a: &[u8]| {
            a.chunks_exact(4).map(|c| f32::from(c[0])).sum::<f32>() / (a.len() / 4) as f32
        };
        let quiet = |_: &mut Snapshot| {};
        // Light alone. No flames or smoke in the picture can pass for it.
        let lamp = |s: &mut Snapshot| {
            s.lights.push(sky_battle::Light {
                p: target + Vec3::Y * 6.,
                rgb: Vec3::new(1., 0.44, 0.13),
                radius: 150.,
                intensity: 7.,
                shadow: true,
            });
        };
        let burning = |s: &mut Snapshot| {
            if name == "grove" {
                for (x, z) in (-6..6).flat_map(|x| (-6..6).map(move |z| (x, z))) {
                    s.burn.push(BurnCell {
                        x: 199 + x,
                        z: 29 + z,
                        start: 4.,
                        flame: 0.8,
                        charred: 0.4,
                    });
                }
            } else {
                s.events.push(Event {
                    kind: EventKind::Explosion,
                    p: target,
                    energy: 1.5,
                    time: 29.6,
                    ..Event::default()
                });
                s.fires.push(Fire {
                    p: target,
                    start: 10.,
                    life: 90.,
                    size: 9.,
                    building: 0,
                });
            }
        };
        let burnt = |s: &mut Snapshot| {
            for (x, z) in (-6..6).flat_map(|x| (-6..6).map(move |z| (x, z))) {
                s.burn.push(BurnCell {
                    x: 199 + x,
                    z: 29 + z,
                    start: 4.,
                    flame: 0.,
                    charred: 1.,
                });
            }
        };
        for (rays, night) in [(true, true), (false, true), (true, false)] {
            session.rays = rays;
            let time = if night {
                TimeOfDay::Night
            } else {
                TimeOfDay::Day
            };
            let tag = format!(
                "{}-{}",
                if night { "night" } else { "day" },
                if rays { "rays" } else { "raster" }
            );
            let before = shot(&mut session, &quiet, time, &format!("{tag}-0-quiet"));
            let lit = shot(&mut session, &lamp, time, &format!("{tag}-1-lamp"));
            shot(&mut session, &burning, time, &format!("{tag}-2-fire"));
            eprintln!(
                "{name} {tag}: mean red {:.2} -> {:.2}",
                mean(&before),
                mean(&lit)
            );
            if night {
                assert!(
                    mean(&lit) > mean(&before) + 0.5,
                    "{name} {tag}: no firelight"
                );
            }
            if name == "grove" {
                let scar = shot(&mut session, &burnt, time, &format!("{tag}-3-burnt"));
                eprintln!("{name} {tag}: burnt {:.2}", mean(&scar));
                if !night {
                    assert!(
                        mean(&scar) < mean(&before) - 0.5,
                        "{name}: no scorched ground"
                    );
                }
            }
            let after = shot(&mut session, &quiet, time, &format!("{tag}-4-cleared"));
            let left = before
                .iter()
                .zip(&after)
                .filter(|(a, b)| a.abs_diff(**b) > 2)
                .count();
            assert!(
                left < before.len() / 2000,
                "{name} {tag}: {left} values differ after clearing"
            );
        }
    }
}
