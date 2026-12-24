//! Light of explosions, fireballs, burning wrecks and forest fires, and the
//! burn map of the ground. Both follow from the snapshot of the current view.
//! There is no private history, so a restart or a seek leaves nothing behind.
use super::array;
use glam::{Vec2, Vec3};
use sky_battle::{BurnCell, Event, EventKind, Fire, Part, Role, Snapshot, Status, Ward};
use sky_world::battle::{buildings, Building};
use std::cell::RefCell;
use std::collections::BTreeMap;
use wgpu as w;

/// Same sizes as in shaders/illumination.wgsl.
const LAMPS: usize = 8;
const SHADOWS: usize = 2;
/// Half the map in burn cells.
const HALF: i32 = 3072;
/// Cells in the largest saved game, MAX_CELLS of battle/save.rs. The table
/// never gets more than half full.
const CELLS: usize = 262_144;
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

/// Height of a building in the ray grid while it falls. The same curve as
/// stump() in demolition.rs: full until the frame gives way at 0.48, then the
/// roof plate drops onto a low heap. A half-ruined tower still blocks light.
fn crown(b: &Building, collapse: f32) -> f32 {
    let height = 2. * b.half.y;
    let base = b.center.y - b.half.y;
    let rest = base + 0.5 * (0.16 * height).clamp(0.5, 13.);
    let fall = ((collapse - 0.48) / 0.38).clamp(0., 1.);
    rest + (base + height - rest) * (1. - fall * fall)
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
            let collapse = wards
                .iter()
                .find(|w| w.id == b.id && b.id <= LAST_DESTRUCTIBLE && w.collapse.is_finite())
                .map_or(0., |w| w.collapse);
            (b, crown(b, collapse))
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
    // The last gun round of a kill says nothing about the aircraft's fireball.
    let mut energy = if e.kind == EventKind::Destroyed {
        1.5
    } else if e.energy > 0. {
        e.energy
    } else {
        1.
    };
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
    // In the air flight_fx carries the fireball along with the target and the
    // wind. Near the ground and on buildings fire_fx keeps it where it struck.
    let airborne = e.building == 0 && e.p.y > floor(e.p) + 6.;
    let (start, center) = if airborne {
        let v = if e.v.is_finite() { e.v } else { Vec3::ZERO };
        let drift = s.wind * t + v * ((1. - (-4. * t).exp()) * 0.25);
        (e.p, e.p + drift + Vec3::Y * (4. * scale * t))
    } else {
        let p = e.p + Vec3::Y * scale * (3. + 4.5 * t);
        (p, p)
    };
    let near = 14. * flash + 7. * ball;
    let hot = 14. * flash / near.max(1e-4);
    Some(Lamp {
        // The flash itself stays at the point of impact.
        p: center.lerp(start, hot),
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
        let shines = match e.kind {
            EventKind::Explosion | EventKind::Impact | EventKind::BuildingHit => true,
            // The only kill that flight_fx draws as an explosion of its own.
            EventKind::Destroyed => {
                s.plane(e.target).is_some_and(|p| p.role == Role::Awacs)
                    && !s.events.iter().any(|x| {
                        x.time == e.time
                            && x.target == e.target
                            && matches!(x.kind, EventKind::Explosion | EventKind::Breakup)
                    })
            }
            _ => false,
        };
        if !shines || struck.iter().any(|x| same_strike(x, e)) {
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

/// The burnt land for the shader: pairs of key and value in a hash table.
#[derive(Default)]
struct Scars {
    words: Vec<u32>,
    bits: u32,
    /// Most slots any key needs to be found.
    probes: u32,
    /// World x and z, low then high.
    bounds: [f32; 4],
}

/// Every cell of the snapshot that burns or is charred. A cell far from all
/// others costs no more than its neighbour, so old scars never push out a new
/// fire. No words at all when nothing ever burnt.
fn pack(s: &Snapshot) -> Scars {
    let unorm = |v: f32| {
        if v.is_finite() {
            (v.clamp(0., 1.) * 65535.).round() as u32
        } else {
            0
        }
    };
    // A cell that has yet to ignite has no flame, but may keep old char.
    let value = |c: &BurnCell| {
        let flame = if c.start <= s.time { unorm(c.flame) } else { 0 };
        unorm(c.charred) | flame << 16
    };
    let shown = |c: &&BurnCell| {
        (-HALF..HALF).contains(&c.x) && (-HALF..HALF).contains(&c.z) && value(*c) != 0
    };
    let count = s.burn.iter().filter(shown).count().min(CELLS);
    if count == 0 {
        return Scars {
            bounds: [1., 1., -1., -1.],
            ..Scars::default()
        };
    }
    let slots = (2 * count).next_power_of_two().max(256);
    let (bits, mask) = (slots.trailing_zeros(), slots - 1);
    let mut words = vec![0u32; 2 * slots];
    let mut probes = 0;
    let mut lo = [i32::MAX; 2];
    let mut hi = [i32::MIN; 2];
    // Flames first. A list beyond any saved game may only lose cold scars.
    let burning = |c: &&BurnCell| value(*c) >> 16 != 0;
    let cells = s.burn.iter().filter(shown);
    let ordered = cells
        .clone()
        .filter(burning)
        .chain(cells.filter(|c| !burning(c)));
    for c in ordered.take(CELLS) {
        let key = (c.x + HALF) as u32 | ((c.z + HALF) as u32) << 13 | 1 << 31;
        let first = (key.wrapping_mul(2_654_435_769) >> (32 - bits)) as usize;
        for n in 0..slots {
            let at = 2 * ((first + n) & mask);
            if words[at] != 0 && words[at] != key {
                continue;
            }
            let (old, new) = (words[at + 1], value(c));
            words[at] = key;
            words[at + 1] = (old & 0xffff).max(new & 0xffff) | (old >> 16).max(new >> 16) << 16;
            probes = probes.max(n as u32 + 1);
            break;
        }
        lo = [lo[0].min(c.x), lo[1].min(c.z)];
        hi = [hi[0].max(c.x), hi[1].max(c.z)];
    }
    // The shader blends cell centres, so a cell reaches half a cell further.
    let edge = |cell: i32, by: f32| (cell as f32 + by) * CELL;
    let bounds = [
        edge(lo[0], -0.5),
        edge(lo[1], -0.5),
        edge(hi[0], 1.5),
        edge(hi[1], 1.5),
    ];
    Scars {
        words,
        bits,
        probes,
        bounds,
    }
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
            // Read only while head.y of the field is above 0.
            burn: d.create_buffer(&w::BufferDescriptor {
                label: Some("Burn map"),
                size: (2 * (2 * CELLS).next_power_of_two() * 4) as u64,
                usage: w::BufferUsages::STORAGE | w::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            }),
            past: RefCell::default(),
        }
    }

    /// Call for every view, also without a battle. That clears the last one.
    pub(super) fn update(&self, queue: &w::Queue, snap: Option<&Snapshot>, eye: Vec3) {
        let (lamps, scars) = match snap {
            Some(s) => (select(s, eye), pack(s)),
            None => (Vec::new(), pack(&Snapshot::default())),
        };
        let mut field = Field {
            head: [
                lamps.len() as f32,
                scars.bits as f32,
                scars.probes as f32,
                0.,
            ],
            bounds: scars.bounds,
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
        if *past != scars.words {
            if !scars.words.is_empty() {
                queue.write_buffer(&self.burn, 0, bytemuck::cast_slice(&scars.words));
            }
            *past = scars.words;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sky_battle::Light;

    /// The lookup of shaders/illumination.wgsl for one cell.
    fn cell(s: &Scars, x: i32, z: i32) -> (f32, f32) {
        if s.bits == 0 {
            return (0., 0.);
        }
        let key = (x + HALF) as u32 | ((z + HALF) as u32) << 13 | 1 << 31;
        let first = key.wrapping_mul(2_654_435_769) >> (32 - s.bits);
        for n in 0..s.probes {
            let at = 2 * ((first + n) & ((1 << s.bits) - 1)) as usize;
            if s.words[at] == key {
                let v = s.words[at + 1];
                return ((v & 0xffff) as f32 / 65535., (v >> 16) as f32 / 65535.);
            }
            if s.words[at] == 0 {
                break;
            }
        }
        (0., 0.)
    }
    fn near(a: (f32, f32), b: (f32, f32)) -> bool {
        (a.0 - b.0).abs() < 1e-4 && (a.1 - b.1).abs() < 1e-4
    }
    fn burn(x: i32, z: i32, flame: f32, charred: f32) -> BurnCell {
        BurnCell {
            x,
            z,
            start: 2.,
            flame,
            charred,
        }
    }

    #[test]
    fn burn_map_finds_each_cell_and_clears() {
        let mut s = Snapshot {
            time: 9.,
            burn: vec![
                burn(-1, -1, 0.5, 0.25),
                burn(0, 0, 0., 1.),
                burn(199, 29, 1., 0.),
                burn(199, 29, 0.2, 0.6),
                burn(3071, -3072, 0., 0.5),
                burn(3072, 0, 1., 1.),
                burn(5, 5, f32::NAN, f32::NAN),
            ],
            ..Snapshot::default()
        };
        let map = pack(&s);
        assert!(near(cell(&map, -1, -1), (0.25, 0.5)));
        assert!(near(cell(&map, 0, 0), (1., 0.)));
        assert!(near(cell(&map, 199, 29), (0.6, 1.)));
        assert!(near(cell(&map, 3071, -3072), (0.5, 0.)));
        assert_eq!(cell(&map, 1, 0), (0., 0.));
        assert_eq!(cell(&map, 5, 5), (0., 0.));
        assert_eq!(map.bounds, [-12., -24580., 24580., 244.]);
        // Before ignition there is only the old scar.
        s.time = 1.;
        assert!(near(cell(&pack(&s), 199, 29), (0.6, 0.)));
        s.burn.clear();
        let Scars {
            words,
            bits,
            bounds,
            ..
        } = pack(&s);
        assert!(words.is_empty() && bits == 0);
        assert!(bounds[0] > bounds[2] && bounds[1] > bounds[3]);
    }

    #[test]
    fn old_scars_never_push_out_a_new_fire() {
        let mut s = Snapshot {
            time: 9.,
            ..Snapshot::default()
        };
        // One scar in each of 9216 squares of 512 m, then a fire elsewhere.
        for (x, z) in (0..96).flat_map(|x| (0..96).map(move |z| (x, z))) {
            s.burn.push(burn(64 * x - 3072, 64 * z - 3072, 0., 0.7));
        }
        s.burn.push(burn(199, 29, 1., 0.1));
        let map = pack(&s);
        assert!(near(cell(&map, 199, 29), (0.1, 1.)));
        assert!(s.burn[..9216]
            .iter()
            .all(|c| near(cell(&map, c.x, c.z), (0.7, 0.))));
        // The largest saved game, and more than it can hold.
        s.burn.clear();
        for i in 0..CELLS as i32 + 100 {
            s.burn.push(burn(i % 6144 - 3072, i / 6144 - 3072, 0., 0.7));
        }
        s.burn.push(burn(199, 29, 1., 0.1));
        let map = pack(&s);
        assert!(map.words.len() <= 2 * (2 * CELLS).next_power_of_two());
        assert!(near(cell(&map, 199, 29), (0.1, 1.)));
        assert!(s.burn[..CELLS - 1]
            .iter()
            .all(|c| near(cell(&map, c.x, c.z), (0.7, 0.))));
        eprintln!("full table: {} bits, {} probes", map.bits, map.probes);
        assert!(map.probes < 64);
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
    fn an_airburst_takes_its_light_along() {
        let mut s = Snapshot {
            time: 5.,
            ..Snapshot::default()
        };
        // The hill itself is about 1440 m high here.
        let mut p = Vec3::new(-9000., 0., 9000.);
        p.y = floor(p) + 900.;
        assert!(p.y > floor(p) + 6., "not in the air");
        s.events.push(Event {
            kind: EventKind::Explosion,
            p,
            v: Vec3::X * 250.,
            energy: 1.,
            time: 5.,
            ..Event::default()
        });
        assert!(select(&s, p)[0].p.distance(p) < 1.);
        // Same place as the fireball of flight_fx::airburst after half a second.
        s.time = 5.5;
        let q = select(&s, p)[0].p;
        assert!(
            (q.x - p.x - 54.04).abs() < 0.1 && (q.y - p.y - 2.).abs() < 0.1,
            "{q}"
        );
        s.wind = Vec3::Z * 10.;
        assert!((select(&s, p)[0].p.z - p.z - 5.).abs() < 0.1);
        // A bomb brings its own speed into the ground. Its fire stays there.
        p.y = floor(p) + 1.;
        assert!(p.y < floor(p) + 6., "not on the ground");
        s.events[0].p = p;
        let q = select(&s, p)[0].p;
        assert!(
            q.x == p.x && q.z == p.z && (q.y - p.y - 5.25).abs() < 0.1,
            "{q}"
        );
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
        assert!(select(&s, Vec3::ZERO).is_empty() && !pack(&s).words.is_empty());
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
            let ward = |collapse| Ward {
                id,
                damage: 1.,
                collapse,
                seed: 0,
            };
            assert_eq!(clear(b.center, &[ward(1.)]), b.center);
            let base = b.center.y - b.half.y;
            assert_eq!(crown(b, 0.48), base + 2. * b.half.y);
            assert!(crown(b, 0.7) < crown(b, 0.6) && crown(b, 1.) > base);
        }
        // Damaged by one missile, 74 stands at 0.30 for good. Its upper ray
        // box, 51.8 to 81.3 m, still surrounds this point.
        let hit = Vec3::new(2226.02, 72., -3566.518);
        let ward = |collapse| Ward {
            id: 74,
            damage: 0.6,
            collapse,
            seed: 0,
        };
        let q = clear(hit, &[ward(0.30)]);
        assert!(q.y > 83.9 || Vec2::new(q.x - hit.x, q.z - hit.z).length() > 10.5);
        assert_eq!(q, clear(hit, &[]));
        assert_eq!(clear(hit, &[ward(1.)]), hit);
    }
}

/// Runs the functions of the scene shader on the scene's own bindings.
#[cfg(all(test, target_os = "macos", not(feature = "survey143")))]
const PROBE: &str = r#"
@fragment fn firelight_probe(@builtin(position) at:vec4f)->@location(0) vec4f{
 // Both sides of factory 29, as in fire_shadow.rs. The lamp is 8 m in front.
 let axis=normalize(vec3f(73.0889,0.,11.5762));
 let rear=vec3f(994.8045,29.886,-4048.7952);
 let front=vec3f(1059.5475,29.886,-4038.5408);
 // Tower 74 and the paved ground west of it.
 let tower=vec3f(2226.02,0.,-3566.518);
 let u=vec3f(.8062406,0.,.5915878);
 let up=vec3f(0.,1.,0.);
 var out=vec4f(0.);
 switch i32(at.x) {
  case 0: {
   out=vec4f(flame_spread(rear,axis).r,flame_lighting(rear,axis,axis,1.).diffuse.r,
             flame_spread(front,axis).r,flame_lighting(front,axis,axis,1.).diffuse.r);
  }
  case 1: {
   let x=vec2f(2198.02,-3566.518);
   let hit=relief_hit(vec3f(x.x,bed(x)+30.,x.y),normalize(vec3f(.05,-1.,.05)),Bounce(1000.,vec3f(0.),0.),false);
   out=vec4f(hit.rgb,hit.d);
  }
  case 2: {
   let p=vec3f(1596.,14.5,236.);
   out=vec4f(battle_char(p),burn_cell(vec2i(199,29)).y,battle_scorch(p,vec3f(.3)).g,battle_char(p+vec3f(48.,0.,0.)));
  }
  case 3: {
   out=vec4f(street_contact(tower+u*12.5+up*22.,10.).y,city_ray(tower-u*18.+up*23.3,u,36.).color.w,
             flame_visibility(tower-u*18.+up*60.,tower+u*18.+up*60.),0.);
  }
  default: {
   // Open sea under a lamp. Towards the mirror direction, then away from it.
   let p=vec3f(1596.,0.,372.);
   out=vec4f(flame_lighting(p,up,normalize(vec3f(0.,1.,1.)),.085).gloss.r,
             flame_lighting(p,up,normalize(vec3f(0.,1.,-1.)),.085).gloss.r,0.,0.);
  }
 }
 return out;
}
"#;

/// cargo test --release -p sky-arc --lib --no-default-features --features dev \
///   firelight_at_night -- --ignored --nocapture
/// Checks numbers only. SKYARC_FIRE_SHOT=<file.png> also saves the lit frame.
#[cfg(all(test, target_os = "macos", not(feature = "survey143")))]
#[test]
#[ignore = "Mac desktop GPU. Run with --ignored --nocapture"]
fn firelight_at_night_and_its_removal() {
    use super::{attachment, scene_source, Settings, TimeOfDay};
    use crate::{capture::Capture, session::Session};
    use sky_battle::{Battle, Light, Pose};

    const SIZE: [u32; 2] = [1280, 720];
    const ROWS: u32 = 5;
    let cap = Capture::for_period(SIZE, 1, TimeOfDay::Night);
    let (gpu, scene) = (&cap.gpu, &cap.renderer);
    let d = &gpu.device;

    // One picture of the lakeside tower: quiet, lit, quiet again. The lamp has
    // no flames or smoke of its own that could pass for its light.
    let tower = Vec3::new(2226.02, 52.868, -3566.518);
    let ground = |x: f32, z: f32| floor(Vec3::new(x, 0., z));
    let target = Vec3::new(tower.x - 28., ground(tower.x - 28., tower.z) + 8., tower.z);
    let mut eye = tower + Vec3::new(-190., 20., 90.);
    eye.y = eye.y.max(floor(eye) + 12.);
    // The cockpit view of a pilot who is gone is a free camera.
    let q = glam::Quat::from_mat4(&glam::Mat4::look_at_rh(eye, target, Vec3::Y).inverse());
    let mut session = Session::new(0, false);
    session.seek(200);
    session.rays = true;
    for f in &mut session.frames {
        f.state[..3].copy_from_slice(&eye.to_array());
        f.state[3..6].copy_from_slice(&[0.; 3]);
        f.state[9..13].copy_from_slice(&q.to_array());
    }
    let lamp = |p, shadow| Light {
        p,
        rgb: Vec3::new(1., 0.44, 0.13),
        radius: 150.,
        intensity: 7.,
        shadow,
    };
    let mut render = |lights: Vec<Light>| {
        let v = Vec3::ZERO;
        let mut battle = Battle::new(Pose { p: eye, q, v });
        for p in &mut battle.snap.planes {
            p.status = Status::Gone;
        }
        battle.snap.lights = lights;
        session.battle = Some(battle);
        let settings = Settings {
            camera: 7,
            time_of_day: TimeOfDay::Night,
            ..Default::default()
        };
        cap.render(&session, settings)
    };
    let before = render(vec![]);
    let lit = render(vec![lamp(target, true)]);
    let after = render(vec![]);
    let mean =
        |a: &[u8]| a.chunks_exact(4).map(|c| f32::from(c[0])).sum::<f32>() / (a.len() / 4) as f32;
    let differ = |a: &[u8], b: &[u8], limit: u8| {
        a.iter()
            .zip(b)
            .filter(|(a, b)| a.abs_diff(**b) > limit)
            .count()
    };
    eprintln!(
        "lakeside: mean red {:.2} -> {:.2}, {} values changed, {} left after clearing",
        mean(&before),
        mean(&lit),
        differ(&before, &lit, 8),
        differ(&before, &after, 2)
    );
    if let Some(path) = std::env::var_os("SKYARC_FIRE_SHOT") {
        let file = std::io::BufWriter::new(std::fs::File::create(path).unwrap());
        let mut png = png::Encoder::new(file, SIZE[0], SIZE[1]);
        png.set_color(png::ColorType::Rgba);
        png.set_depth(png::BitDepth::Eight);
        png.write_header().unwrap().write_image_data(&lit).unwrap();
    }
    assert!(mean(&lit) > mean(&before) + 0.5, "no firelight");
    assert!(
        differ(&before, &after, 2) < before.len() / 2000,
        "light left behind"
    );

    let mut source = scene_source().into_owned();
    source.push_str(PROBE);
    let shader = d.create_shader_module(w::ShaderModuleDescriptor {
        label: Some("Firelight probe"),
        source: w::ShaderSource::Wgsl(source.into()),
    });
    let format = w::TextureFormat::Rgba32Float;
    let layout = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
        label: None,
        bind_group_layouts: &[
            &scene.land_pipe.get_bind_group_layout(0),
            &scene.shadow_layout,
        ],
        push_constant_ranges: &[],
    });
    let pipe = d.create_render_pipeline(&w::RenderPipelineDescriptor {
        label: Some("Firelight probe"),
        layout: Some(&layout),
        vertex: w::VertexState {
            module: &shader,
            entry_point: Some("sky_vs"),
            buffers: &[],
            compilation_options: Default::default(),
        },
        fragment: Some(w::FragmentState {
            module: &shader,
            entry_point: Some("firelight_probe"),
            targets: &[Some(format.into())],
            compilation_options: Default::default(),
        }),
        primitive: Default::default(),
        depth_stencil: None,
        multisample: Default::default(),
        multiview: None,
        cache: None,
    });
    let target_tex = attachment(d, [ROWS, 1], format, 1, w::TextureUsages::COPY_SRC);
    let probe = |name: &str, snap: Snapshot| -> Vec<[f32; 4]> {
        scene.illumination.update(&gpu.queue, Some(&snap), eye);
        let _ = scene
            .demolition
            .sync(gpu, &scene.places, &scene.blocks_copy, Some(&snap));
        let readback = d.create_buffer(&w::BufferDescriptor {
            label: None,
            size: 256,
            usage: w::BufferUsages::MAP_READ | w::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let view = target_tex.create_view(&Default::default());
        let mut enc = d.create_command_encoder(&Default::default());
        {
            let mut pass = enc.begin_render_pass(&w::RenderPassDescriptor {
                color_attachments: &[Some(w::RenderPassColorAttachment {
                    view: &view,
                    resolve_target: None,
                    ops: Default::default(),
                })],
                ..Default::default()
            });
            pass.set_pipeline(&pipe);
            pass.set_bind_group(0, &scene.vehicles[0].group, &[]);
            pass.set_bind_group(1, &scene.shadow_group, &[]);
            pass.draw(0..3, 0..1);
        }
        enc.copy_texture_to_buffer(
            target_tex.as_image_copy(),
            w::TexelCopyBufferInfo {
                buffer: &readback,
                layout: w::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(256),
                    rows_per_image: None,
                },
            },
            target_tex.size(),
        );
        gpu.queue.submit(Some(enc.finish()));
        let slice = readback.slice(..u64::from(ROWS) * 16);
        slice.map_async(w::MapMode::Read, |ok| ok.unwrap());
        let _ = d.poll(w::Maintain::Wait);
        let out: Vec<[f32; 4]> = bytemuck::cast_slice(&slice.get_mapped_range()).to_vec();
        eprintln!("{name}: {out:?}");
        out
    };
    let still = || Snapshot {
        time: 30.,
        ..Snapshot::default()
    };
    let with = |light| Snapshot {
        lights: vec![light],
        ..still()
    };
    let quiet = probe("quiet", still());
    assert_eq!(quiet[0], [0.; 4]);
    assert_eq!([quiet[2][0], quiet[2][1], quiet[2][3]], [0.; 3]);

    // The same wall is dark in a reflection when it is dark in the view.
    let front = Vec3::new(1067.8934, 29.886, -4037.219);
    let shaded = probe("factory", with(lamp(front, true)))[0];
    assert_eq!(shaded[..2], [0., 0.], "light through the factory");
    assert!(shaded[2] > 0.1 && shaded[3] > 0.1, "the lit face is dark");
    let open = probe("factory, no shadow", with(lamp(front, false)))[0];
    assert!(open[0] > 0.01 && open[1] > 0.01);

    // Paved ground hit by a reflection ray shows the light and the burn.
    let (x, z) = (2201.02, -3566.518);
    let above = Vec3::new(x, ground(x, z) + 8., z);
    let warm = probe("reflected ground", with(lamp(above, true)))[1];
    assert!((quiet[1][3] - 30.).abs() < 2., "the ray missed the ground");
    assert!(warm[0] > quiet[1][0] + 0.05, "no light on reflected ground");
    let mut scarred = still();
    for (x, z) in (-1..=1).flat_map(|x| (-1..=1).map(move |z| (x, z))) {
        scarred.burn.push(BurnCell {
            x: 274 + x,
            z: -446 + z,
            start: 0.,
            flame: 0.,
            charred: 1.,
        });
    }
    // Old scars all over the map come first in a saved game.
    for (x, z) in (0..40).flat_map(|x| (0..40).map(move |z| (x, z))) {
        scarred.burn.push(BurnCell {
            x: 128 * x - 3072,
            z: 128 * z - 3072,
            start: 0.,
            flame: 0.,
            charred: 0.7,
        });
    }
    scarred.burn.push(BurnCell {
        x: 199,
        z: 29,
        start: 20.,
        flame: 1.,
        charred: 0.5,
    });
    let burnt = probe("burnt", scarred);
    assert!(
        burnt[1][1] < 0.85 * quiet[1][1],
        "no burn on reflected ground"
    );
    assert!((burnt[2][0] - 0.5).abs() < 0.001 && (burnt[2][1] - 1.).abs() < 0.001);
    assert!(burnt[2][2] < 0.95 * quiet[2][2] && burnt[2][3] == 0.);

    // A ruin keeps its paving, has no windows and lets light pass overhead.
    assert!(quiet[3][0] > 0.9 && quiet[3][1] >= 0. && quiet[3][2] == 0.);
    let mut ruined = still();
    ruined.wards.push(Ward {
        id: 74,
        damage: 1.,
        collapse: 1.,
        seed: 1,
    });
    let ruin = probe("ruin", ruined)[3];
    assert!(ruin[0] > 0.9 && ruin[1] == -9. && ruin[2] == 1.);

    let sea = probe("sea", with(lamp(Vec3::new(1596., 8., 364.), true)))[4];
    assert!(sea[0] > 0.03 && sea[1] < 0.1 * sea[0], "no streak on water");

    // Nothing of all this may stay.
    for (a, b) in quiet.iter().zip(probe("cleared", still())) {
        assert!(a.iter().zip(b).all(|(a, b)| (a - b).abs() < 1e-4));
    }
}
