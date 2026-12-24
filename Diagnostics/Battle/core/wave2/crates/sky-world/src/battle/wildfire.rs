//! Forest fire on the 8 m burn grid. Cell (x, z) covers x*8..x*8+8, centre +4.
//!
//! The caller's burn list is the only record of what has burned. Cells stay in
//! it after the flames are gone, so scorched ground is never lit twice.
//! `flame > 0` means alight. A cell restored from a save has `flame == 0`.
//! Growth runs on a fixed clock and does not depend on how often it is called.
use super::*;
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};

const CELL: f32 = 8.;
const STEP: f64 = 0.25;
/// Longest pause that is simulated. Every fire is out well before this.
const CATCH_UP: i64 = 2400;
/// Furthest cell centre from the point of ignition, in metres.
const REACH: f32 = 200.;
/// Cells alight at the same time. Scorched ground does not count, so old scars
/// never keep a new fire from starting.
const ALIGHT: usize = 8192;
/// Everything on the list, scars included. Same as MAX_CELLS in save.rs: one
/// cell more and the whole damage save would be refused.
const TOTAL: usize = 262_144;
/// Beyond this many seconds an f32 clock no longer resolves a step.
const LATEST: f32 = 4e6;
/// A trace of fuel does not carry a fire.
const LEAST: f32 = 0.04;
/// A cell can light its neighbours up to this age, in seconds.
const CONTAGIOUS: f32 = 60.;
/// Shown from the first instant, and keeps "alight" distinct from "out".
const SPARK: f32 = 0.02;

type Key = (i32, i32);

#[derive(Clone, Debug, Default)]
pub struct Wildfire {
    /// Last completed step.
    clock: Option<i64>,
    /// Averaged horizontal wind. Gusts at the aircraft do not whip the front.
    wind: Vec2,
    /// Burning cell to the point where its fire began. Only these spread.
    origin: HashMap<Key, Vec2>,
}

impl Wildfire {
    /// Light the fuel at a ground contact, or in the closest adjoining cell.
    /// Contacts on open water are ignored.
    pub fn ignite(&mut self, burn: &mut Vec<BurnCell>, point: Vec3, now: f32) {
        if !point.is_finite() {
            return;
        }
        let (x, z) = (point.x as f64, point.z as f64);
        if crate::relief::surface(x, z) < crate::water(x, z) - 0.01 {
            return;
        }
        self.ignite_on(burn, point, now, &fuel::fuel);
    }

    /// Call as often as convenient. `wind` points where the air is going.
    pub fn advance(&mut self, burn: &mut Vec<BurnCell>, now: f32, wind: Vec3) {
        self.advance_on(burn, now, wind, &fuel::fuel);
    }

    fn ignite_on(
        &mut self,
        burn: &mut Vec<BurnCell>,
        point: Vec3,
        now: f32,
        fuel: &impl Fn(i32, i32) -> f32,
    ) {
        let edge = crate::HALF_EXTENT as f32;
        if !point.is_finite() || !usable(now) || point.x.abs().max(point.z.abs()) >= edge {
            return;
        }
        let at = Vec2::new(point.x, point.z);
        let home = cell(at);
        let mut used = HashSet::new();
        let mut alight = 0;
        for c in burn.iter() {
            if c.flame > 0. {
                alight += 1;
                if (c.x, c.z) == home {
                    return; // already alight here
                }
            }
            if (home.0 - 1..=home.0 + 1).contains(&c.x) && (home.1 - 1..=home.1 + 1).contains(&c.z)
            {
                used.insert((c.x, c.z));
            }
        }
        if room(burn.len(), alight) == 0 {
            return;
        }
        let near = std::iter::once((0, 0))
            .chain(AROUND)
            .filter(|&d| {
                let k = (home.0 + d.0, home.1 + d.1);
                !used.contains(&k) && load(fuel, k) > 0. && linked(fuel, home, d)
            })
            .map(|d| (home.0 + d.0, home.1 + d.1))
            .min_by(|a, b| gap(*a, at).total_cmp(&gap(*b, at)));
        let Some(k) = near else { return };
        self.clock.get_or_insert(step(now));
        self.origin.insert(k, at);
        burn.push(spark(k, now));
    }

    fn advance_on(
        &mut self,
        burn: &mut Vec<BurnCell>,
        now: f32,
        wind: Vec3,
        fuel: &impl Fn(i32, i32) -> f32,
    ) {
        if !usable(now) {
            return;
        }
        let wind = if wind.is_finite() {
            Vec2::new(wind.x, wind.z).clamp_length_max(30.)
        } else {
            Vec2::ZERO
        };
        let end = step(now);
        let last = match self.clock {
            // First call, or the clock was wound back.
            None => {
                self.wind = wind;
                end - 1
            }
            Some(t) if t > end => end - 1,
            Some(t) => t.max(end - CATCH_UP),
        };
        self.clock = Some(end);
        for tick in last + 1..=end {
            self.wind += (wind - self.wind) * (STEP as f32 / 6.);
            if !burn.iter().any(|c| c.flame > 0.) {
                self.origin.clear();
                self.wind = wind;
                break;
            }
            self.tick(burn, (tick as f64 * STEP) as f32, fuel);
        }
    }

    fn tick(&mut self, burn: &mut Vec<BurnCell>, t: f32, fuel: &impl Fn(i32, i32) -> f32) {
        // Neighbours share most of their lookups. The map is asked again each
        // step, so ground that floods or is cleared stops burning.
        let memo = RefCell::new(HashMap::new());
        let fuel = &|x: i32, z: i32| {
            *memo
                .borrow_mut()
                .entry((x, z))
                .or_insert_with(|| fuel(x, z))
        };
        let mut alight = HashSet::new();
        for c in burn.iter_mut() {
            let k = (c.x, c.z);
            if !(c.flame > 0.) {
                continue;
            }
            // Flames that came from elsewhere may have an unusable start time.
            let known = self.origin.contains_key(&k);
            if !c.start.is_finite() || (!known && c.start > t + 1.) {
                c.flame = 0.;
                continue;
            }
            let (age, load) = (t - c.start, load(fuel, k));
            if load == 0. {
                c.flame = 0.; // nothing left to burn, the scar stays as it is
                continue;
            }
            c.flame = flame(age, load, life(k));
            c.charred = if c.charred.is_finite() { c.charred } else { 0. }
                .max(charred(age, load))
                .min(1.);
            if c.flame > 0. {
                alight.insert(k);
            }
        }
        self.origin.retain(|k, _| alight.contains(k));
        let mut room = room(burn.len(), alight.len());
        if room == 0 || self.origin.is_empty() {
            return;
        }
        // Only cells next to this fire matter, however many old scars exist.
        let (mut low, mut high) = ((i32::MAX, i32::MAX), (i32::MIN, i32::MIN));
        for k in self.origin.keys() {
            low = (low.0.min(k.0 - 1), low.1.min(k.1 - 1));
            high = (high.0.max(k.0 + 1), high.1.max(k.1 + 1));
        }
        let mut used: HashSet<Key> = burn
            .iter()
            .map(|c| (c.x, c.z))
            .filter(|k| (low.0..=high.0).contains(&k.0) && (low.1..=high.1).contains(&k.1))
            .collect();

        // Earliest arrival wins. The position in the list breaks ties, so the
        // result never depends on hash order.
        let mut next: Vec<(f32, Key, Vec2)> = vec![];
        for c in burn.iter().filter(|c| c.flame > 0.) {
            let from = (c.x, c.z);
            let Some(&origin) = self.origin.get(&from) else {
                continue;
            };
            if t - c.start > CONTAGIOUS + STEP as f32 {
                continue;
            }
            for d in AROUND {
                let k = (from.0 + d.0, from.1 + d.1);
                if used.contains(&k) {
                    continue;
                }
                let food = load(fuel, k);
                if food == 0. || !linked(fuel, from, d) {
                    continue;
                }
                let out = centre(k) - origin;
                if out.length() > reach(self.wind, out) {
                    continue;
                }
                let way = Vec2::new(d.0 as f32, d.1 as f32);
                let pace = speed(self.wind, way) * (0.35 + 0.65 * food);
                let delay = CELL * way.length() / pace * (0.75 + 0.6 * chance(k, 1));
                let due = c.start + delay;
                if delay <= CONTAGIOUS && due <= t {
                    next.push((due, k, origin));
                }
            }
        }
        next.sort_by(|a, b| a.0.total_cmp(&b.0));
        for (due, k, origin) in next {
            if room == 0 {
                break;
            }
            if used.insert(k) {
                room -= 1;
                // A shift of wind can make an old edge due at once. It still
                // starts now, never in the past.
                burn.push(spark(k, due.max(t - STEP as f32)));
                self.origin.insert(k, origin);
            }
        }
    }
}

const AROUND: [Key; 8] = [
    (1, 0),
    (0, 1),
    (-1, 0),
    (0, -1),
    (1, 1),
    (-1, 1),
    (-1, -1),
    (1, -1),
];

fn usable(now: f32) -> bool {
    now.abs() <= LATEST // false for NaN
}
/// How many more cells may be lit.
fn room(total: usize, alight: usize) -> usize {
    TOTAL
        .saturating_sub(total)
        .min(ALIGHT.saturating_sub(alight))
}
fn step(now: f32) -> i64 {
    (now as f64 / STEP).floor() as i64
}
fn cell(p: Vec2) -> Key {
    ((p.x / CELL).floor() as i32, (p.y / CELL).floor() as i32)
}
fn centre(k: Key) -> Vec2 {
    (Vec2::new(k.0 as f32, k.1 as f32) + 0.5) * CELL
}
fn gap(k: Key, p: Vec2) -> f32 {
    centre(k).distance_squared(p)
}
fn spark(k: Key, start: f32) -> BurnCell {
    BurnCell {
        x: k.0,
        z: k.1,
        start,
        flame: SPARK,
        charred: 0.,
    }
}
/// Usable fuel, 0 for water, roads, bad data and anything off the map.
fn load(fuel: &impl Fn(i32, i32) -> f32, k: Key) -> f32 {
    let edge = (crate::HALF_EXTENT / CELL as f64) as i32;
    if !(-edge..edge).contains(&k.0) || !(-edge..edge).contains(&k.1) {
        return 0.;
    }
    let f = fuel(k.0, k.1);
    if f.is_finite() && f >= LEAST {
        f.min(1.)
    } else {
        0.
    }
}
/// A road or stream that runs diagonally leaves two cells of forest touching
/// at a corner. Fire must not slip through that corner.
fn linked(fuel: &impl Fn(i32, i32) -> f32, from: Key, d: Key) -> bool {
    d.0 == 0
        || d.1 == 0
        || load(fuel, (from.0 + d.0, from.1)) > 0.
        || load(fuel, (from.0, from.1 + d.1)) > 0.
}
/// Repeatable 0..1 value for one cell.
fn chance(k: Key, salt: u32) -> f32 {
    let mut h = (k.0 as u32).wrapping_mul(0x9e37_79b1)
        ^ (k.1 as u32).wrapping_mul(0x85eb_ca6b)
        ^ salt.wrapping_mul(0xc2b2_ae35);
    h = (h ^ (h >> 15)).wrapping_mul(0x2c1b_3c6d);
    h = (h ^ (h >> 12)).wrapping_mul(0x297a_2d39);
    ((h ^ (h >> 15)) >> 8) as f32 / 16_777_216.
}
/// Share of the downwind value that applies in a direction, 1 straight
/// downwind. The burned area becomes an ellipse with the origin near its tail.
fn lean(wind: Vec2, way: Vec2) -> f32 {
    let w = wind.length();
    let (Some(a), Some(b)) = (wind.try_normalize(), way.try_normalize()) else {
        return 1.;
    };
    let ratio = (1. + 0.2 * w).min(3.);
    let e = (1. - 1. / (ratio * ratio)).sqrt();
    (1. - e) / (1. - e * a.dot(b))
}
/// Metres a second. Far faster than a real forest fire, to suit a short sortie.
fn speed(wind: Vec2, way: Vec2) -> f32 {
    (1.2 + 0.3 * wind.length()).min(3.6) * lean(wind, way)
}
/// Furthest spread from the origin. Calm air gives a round patch of 120 m,
/// winds from 5 m/s run the full 200 m.
fn reach(wind: Vec2, way: Vec2) -> f32 {
    ((120. + 16. * wind.length()).min(REACH) * lean(wind, way)).max(24.)
}
fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let u = ((x - a) / (b - a)).clamp(0., 1.);
    u * u * (3. - 2. * u)
}
/// Seconds until a cell is completely out.
fn life(k: Key) -> f32 {
    170. + 80. * chance(k, 2)
}
/// Flares up within seconds, dies down after half a minute, then smoulders
/// for minutes so the smoke has a source. Exactly 0 at the end of its life.
fn flame(age: f32, load: f32, life: f32) -> f32 {
    if age >= life {
        return 0.;
    }
    let blaze = smooth(0., 6., age);
    let settle = 1. - 0.65 * smooth(24., 75., age);
    let fade = 1. - smooth(life - 60., life, age);
    ((0.4 + 0.6 * load) * blaze * settle * fade).max(SPARK)
}
fn charred(age: f32, load: f32) -> f32 {
    (0.5 + 0.5 * load) * smooth(3., 40., age)
}

#[cfg(test)]
mod tests {
    use super::*;

    const CALM: Vec3 = Vec3::ZERO;
    fn forest(_: i32, _: i32) -> f32 {
        1.
    }
    fn at(x: i32, z: i32) -> Vec3 {
        Vec3::new(x as f32 * 8. + 4., 0., z as f32 * 8. + 4.)
    }
    fn find(burn: &[BurnCell], x: i32, z: i32) -> Option<BurnCell> {
        burn.iter().copied().find(|c| (c.x, c.z) == (x, z))
    }
    /// One fire in the given forest, stepped at 20 Hz from `from` to `to`.
    fn run(
        fire: &mut Wildfire,
        burn: &mut Vec<BurnCell>,
        from: f32,
        to: f32,
        wind: Vec3,
        fuel: impl Fn(i32, i32) -> f32,
    ) {
        for i in 1..=((to - from) * 20.).round() as i32 {
            fire.advance_on(burn, from + i as f32 / 20., wind, &fuel);
        }
    }
    fn sound(burn: &[BurnCell]) {
        let mut seen = HashSet::new();
        for c in burn {
            assert!(seen.insert((c.x, c.z)), "cell listed twice {c:?}");
            assert!((0. ..=1.).contains(&c.flame) && (0. ..=1.).contains(&c.charred));
            assert!(c.start.is_finite());
        }
    }

    #[test]
    fn one_cell_flares_chars_and_smoulders_for_minutes() {
        let lone = |x, z| if (x, z) == (3, -2) { 1. } else { 0. };
        let (mut fire, mut burn) = (Wildfire::default(), vec![]);
        fire.ignite_on(&mut burn, at(3, -2), 10., &lone);
        assert_eq!((burn[0].x, burn[0].z, burn[0].start), (3, -2, 10.));
        assert!(burn[0].flame > 0. && burn[0].charred == 0.);
        run(&mut fire, &mut burn, 10., 20., CALM, lone);
        assert!(burn[0].flame > 0.95 && burn[0].charred < 0.5);
        run(&mut fire, &mut burn, 20., 55., CALM, lone);
        assert!(burn[0].charred > 0.99);
        run(&mut fire, &mut burn, 55., 110., CALM, lone);
        assert!(burn[0].flame > 0.2, "still smoking after 100 s");
        run(&mut fire, &mut burn, 110., 270., CALM, lone);
        assert!(burn[0].flame == 0. && burn[0].charred > 0.99);
        assert!(burn.len() == 1 && fire.origin.is_empty());
    }

    #[test]
    fn wind_carries_the_front_and_two_hundred_metres_contain_it() {
        let wind = Vec3::new(0., 1., 7.);
        let (mut fire, mut burn) = (Wildfire::default(), vec![]);
        fire.ignite_on(&mut burn, at(0, 0), 0., &forest);
        run(&mut fire, &mut burn, 0., 30., wind, forest);
        let early = burn.len();
        println!("windy cells after 30 s {early}");
        assert!((6..200).contains(&early), "{early} cells after 30 s");
        run(&mut fire, &mut burn, 30., 400., wind, forest);
        sound(&burn);
        let far = |f: fn(&BurnCell) -> i32| burn.iter().map(f).max().unwrap();
        let (down, up, side) = (far(|c| c.z), far(|c| -c.z), far(|c| c.x.abs()));
        println!("cells {} down {down} up {up} side {side}", burn.len());
        assert!((20..=25).contains(&down) && up * 4 < down && side * 2 <= down + 2);
        for c in &burn {
            assert!(centre((c.x, c.z)).distance(Vec2::splat(4.)) <= 200.);
            assert!(c.flame == 0. && c.charred > 0.99, "{c:?}");
        }

        // Calm air makes a smaller, round patch.
        let (mut fire, mut calm) = (Wildfire::default(), vec![]);
        fire.ignite_on(&mut calm, at(0, 0), 0., &forest);
        run(&mut fire, &mut calm, 0., 60., CALM, forest);
        println!("calm cells after 60 s {}", calm.len());
        run(&mut fire, &mut calm, 60., 500., CALM, forest);
        let far = |f: fn(&BurnCell) -> i32| calm.iter().map(f).max().unwrap();
        let ends = [far(|c| c.x), far(|c| -c.x), far(|c| c.z), far(|c| -c.z)];
        println!("calm cells {} ends {ends:?}", calm.len());
        assert!(ends.iter().all(|e| (13..=15).contains(e)));
    }

    #[test]
    fn roads_and_water_stop_it_even_on_the_diagonal() {
        // A straight road at x = 6, a shore at z = 14, and a one-cell lane
        // whose cells only touch at their corners.
        let land = |x: i32, z: i32| {
            if x == 6 || z > 14 || x + z == -9 {
                0.
            } else {
                1.
            }
        };
        for wind in [
            CALM,
            Vec3::new(9., 0., 0.),
            Vec3::new(-6., 0., -6.),
            Vec3::Z * 9.,
        ] {
            let (mut fire, mut burn) = (Wildfire::default(), vec![]);
            fire.ignite_on(&mut burn, at(0, 0), 0., &land);
            run(&mut fire, &mut burn, 0., 300., wind, land);
            sound(&burn);
            assert!(burn.len() > 20);
            for c in &burn {
                assert!(c.x < 6 && c.z <= 14 && c.x + c.z > -9, "{wind} {c:?}");
            }
        }
    }

    #[test]
    fn ignition_needs_fuel_within_one_cell() {
        let shore = |x: i32, _: i32| if x < 0 { 1. } else { 0. };
        let (mut fire, mut burn) = (Wildfire::default(), vec![]);
        fire.ignite_on(&mut burn, at(1, 0), 0., &shore);
        assert!(burn.is_empty());
        fire.ignite_on(&mut burn, at(0, 0), 0., &shore);
        assert_eq!((burn[0].x, burn[0].z), (-1, 0));
        // Repeated hits on a burning cell add nothing.
        fire.ignite_on(&mut burn, at(-1, 0), 1., &shore);
        assert_eq!(burn.len(), 1);
        for bad in [Vec3::NAN, Vec3::splat(f32::INFINITY), Vec3::X * 1e9] {
            fire.ignite(&mut burn, bad, 1.);
        }
        fire.ignite_on(&mut burn, at(-9, 0), f32::NAN, &shore);
        fire.advance_on(&mut burn, f32::NAN, CALM, &shore);
        fire.advance_on(&mut burn, 2., Vec3::NAN, &shore);
        sound(&burn);
        assert_eq!(burn.len(), 1);
        // Broken fuel data does not burn.
        let mut none = vec![];
        for f in [f32::NAN, -1., 0.01, f32::INFINITY] {
            fire.ignite_on(&mut none, at(0, 0), 2., &|_, _| f);
        }
        assert!(none.is_empty());
    }

    #[test]
    fn restored_scars_stay_out_and_block_new_fire() {
        // A save keeps scars only, with a start time before the new clock.
        let scar = |x, charred| BurnCell {
            x,
            z: 0,
            start: -40.,
            flame: 0.,
            charred,
        };
        let row = |_: i32, z: i32| if z == 0 { 1. } else { 0. };
        let mut burn = vec![scar(5, 1.), scar(-5, 0.03)];
        let mut fire = Wildfire::default();
        run(&mut fire, &mut burn, 0., 60., CALM, row);
        assert_eq!(burn.len(), 2);
        fire.ignite_on(&mut burn, at(0, 0), 60., &row);
        run(&mut fire, &mut burn, 60., 400., CALM, row);
        sound(&burn);
        for (x, charred) in [(5, 1.), (-5, 0.03)] {
            let c = find(&burn, x, 0).unwrap();
            assert_eq!((c.start, c.flame, c.charred), (-40., 0., charred));
        }
        assert_eq!(burn.len(), 11, "the fire stays between the two scars");
        // Flames restored without their fire go out and light nothing.
        let mut left = vec![BurnCell {
            flame: 1.,
            ..scar(0, 0.4)
        }];
        let mut fire = Wildfire::default();
        run(&mut fire, &mut left, 0., 250., CALM, forest);
        assert!(left.len() == 1 && left[0].flame == 0. && left[0].charred > 0.9);
    }

    #[test]
    fn frame_rate_does_not_change_the_fire() {
        let wind = Vec3::new(4., 0., -3.);
        let mut results = vec![];
        for rate in [120, 20, 3] {
            let (mut fire, mut burn) = (Wildfire::default(), vec![]);
            fire.ignite_on(&mut burn, at(0, 0), 0., &forest);
            for i in 1..=90 * rate {
                fire.advance_on(&mut burn, i as f32 / rate as f32, wind, &forest);
            }
            results.push(format!("{burn:?}"));
        }
        assert!(results[0] == results[1] && results[1] == results[2]);
        // One late call catches up with the same fire.
        let (mut fire, mut burn) = (Wildfire::default(), vec![]);
        fire.ignite_on(&mut burn, at(0, 0), 0., &forest);
        fire.advance_on(&mut burn, 0., wind, &forest);
        fire.advance_on(&mut burn, 90., wind, &forest);
        assert_eq!(results[0], format!("{burn:?}"));
    }

    fn scars(count: usize) -> Vec<BurnCell> {
        // Far west of every site used below.
        (0..count as i32)
            .map(|i| BurnCell {
                x: -3000 + i % 1024,
                z: -200 + i / 1024,
                start: -(i as f32),
                flame: 0.,
                charred: 0.2 + 0.8 * chance((i, 0), 3),
            })
            .collect()
    }
    fn same(a: &[BurnCell], b: &[BurnCell]) -> bool {
        let bits = |c: &BurnCell| (c.x, c.z, [c.start, c.flame, c.charred].map(f32::to_bits));
        a.len() == b.len() && a.iter().zip(b).all(|(a, b)| bits(a) == bits(b))
    }

    #[test]
    fn flames_and_the_list_are_bounded() {
        let (mut fire, mut burn) = (Wildfire::default(), vec![]);
        for i in 0..40 {
            let p = at(i % 8 * 60, i / 8 * 60);
            fire.ignite_on(&mut burn, p, 0., &forest);
        }
        let mut most = 0;
        for t in 1..=600 {
            fire.advance_on(&mut burn, t as f32, CALM, &forest);
            most = most.max(burn.iter().filter(|c| c.flame > 0.).count());
            assert!(most <= ALIGHT);
        }
        assert_eq!(most, ALIGHT);
        sound(&burn);
        assert!(burn.iter().all(|c| c.flame == 0. && c.charred > 0.99));
        // Scars do not count as flames: the next fire has all the room it needs.
        let before = burn.len();
        fire.ignite_on(&mut burn, at(-300, 0), 600., &forest);
        for t in 601..=1100 {
            fire.advance_on(&mut burn, t as f32, CALM, &forest);
        }
        assert_eq!(burn.len(), before + 709);
        let before = burn.len();
        // A clock that starts over neither panics nor relights anything.
        fire.advance_on(&mut burn, 0., CALM, &forest);
        assert!(burn[..before].iter().all(|c| c.flame == 0.));

        // The list stops where the save file does.
        let old = scars(TOTAL - 5);
        let (mut fire, mut burn) = (Wildfire::default(), old.clone());
        fire.ignite_on(&mut burn, at(0, 0), 0., &forest);
        for t in 1..=60 {
            fire.advance_on(&mut burn, t as f32, CALM, &forest);
        }
        assert!(burn.len() == TOTAL && same(&burn[..old.len()], &old));
        fire.ignite_on(&mut burn, at(900, 0), 60., &forest);
        assert_eq!(burn.len(), TOTAL);
    }

    #[test]
    fn a_long_history_of_scars_does_not_stop_a_new_fire() {
        let old = scars(20_000);
        let (mut fire, mut burn) = (Wildfire::default(), old.clone());
        fire.ignite(&mut burn, Vec3::new(1596., 14.453, 236.), 0.);
        assert_eq!(burn.len(), old.len() + 1);
        let fresh = burn[old.len()];
        assert_eq!((fresh.x, fresh.z), (199, 29));
        for t in 1..=240 {
            fire.advance(&mut burn, t as f32 / 4., Vec3::new(1.2, 0., 4.5));
        }
        assert!(burn.len() > old.len() + 5, "it spreads as well");
        assert!(burn[old.len()].flame > 0.2 && burn[old.len()].charred > 0.9);
        assert!(same(&burn[..old.len()], &old));
    }

    #[test]
    fn a_cell_that_loses_its_fuel_goes_out_and_lights_nothing() {
        let (mut fire, mut burn) = (Wildfire::default(), vec![]);
        fire.ignite_on(&mut burn, at(0, 0), 0., &forest);
        // At once, before anything else has caught.
        let bare = |x: i32, z: i32| if (x, z) == (0, 0) { 0. } else { 1. };
        run(&mut fire, &mut burn, 0., 20., CALM, bare);
        assert!(burn.len() == 1 && burn[0].flame == 0. && burn[0].charred == 0.);
        assert!(fire.origin.is_empty());

        // A flood under a spreading fire keeps the marks made so far.
        let (mut fire, mut burn) = (Wildfire::default(), vec![]);
        fire.ignite_on(&mut burn, at(0, 0), 0., &forest);
        run(&mut fire, &mut burn, 0., 25., CALM, forest);
        let before = burn.clone();
        assert!(before.len() > 5 && before[0].charred > 0.5);
        run(&mut fire, &mut burn, 25., 60., CALM, |_, _| 0.);
        assert_eq!(burn.len(), before.len());
        for (a, b) in burn.iter().zip(&before) {
            assert!(a.flame == 0. && a.charred == b.charred);
        }
    }

    #[test]
    fn absurd_clocks_are_refused() {
        for now in [f32::MAX, f32::MIN, 1e9, -1e9, f32::INFINITY, f32::NAN] {
            let (mut fire, mut burn) = (Wildfire::default(), vec![]);
            fire.ignite_on(&mut burn, at(0, 0), now, &forest);
            assert!(burn.is_empty() && fire.clock.is_none());
            fire.ignite_on(&mut burn, at(0, 0), 5., &forest);
            let before = burn.clone();
            fire.advance_on(&mut burn, now, CALM, &forest);
            assert!(same(&burn, &before));
            // The fire carries on with the next good time.
            run(&mut fire, &mut burn, 5., 25., CALM, forest);
            assert!(burn.len() > 1 && burn[0].flame > 0.9);
        }
        // Both ends of the accepted range, and a jump across all of it.
        let (mut fire, mut burn) = (Wildfire::default(), vec![]);
        fire.ignite_on(&mut burn, at(0, 0), -LATEST, &forest);
        fire.advance_on(&mut burn, -LATEST, CALM, &forest);
        fire.advance_on(&mut burn, LATEST, CALM, &forest);
        assert!(burn.iter().all(|c| c.flame == 0.));
        fire.advance_on(&mut burn, -LATEST, CALM, &forest);
        sound(&burn);
    }

    /// The shipped fuel map through the public calls. Sites from 2-9 sites.md.
    #[test]
    fn the_demo_sites_burn_on_the_shipped_map() {
        let roads = [(193, 21), (160, -210)];
        for (x, z) in [(1596., 236.), (1340., 292.), (1324., 260.), (2100., 116.)] {
            let k = cell(Vec2::new(x, z));
            let (mut fire, mut burn) = (Wildfire::default(), vec![]);
            fire.ignite(&mut burn, Vec3::new(x, crate::query(x, z), z), 0.);
            assert!(burn.len() == 1 && (burn[0].x, burn[0].z) == k, "{x},{z}");
            let (began, mut slowest) = (std::time::Instant::now(), 0f32);
            let mut out = 0;
            for t in 1..=4000 {
                let each = std::time::Instant::now();
                fire.advance(&mut burn, t as f32 / 4., Vec3::new(1.2, 0., 4.5));
                slowest = slowest.max(each.elapsed().as_secs_f32() * 1000.);
                if out == 0 && burn.iter().all(|c| c.flame == 0.) {
                    out = t / 4;
                }
                if t == 240 {
                    let hot = burn.iter().filter(|c| c.flame > 0.3).count();
                    let black = burn.iter().filter(|c| c.charred > 0.5).count();
                    println!("{x},{z}: 60 s cells {} hot {hot} black {black}", burn.len());
                    assert!(burn.len() > 5 && hot > 1 && black > 1);
                }
            }
            sound(&burn);
            let far = |f: fn(&BurnCell) -> i32| burn.iter().map(f).max().unwrap();
            println!(
                "{x},{z}: total {} x {}..{} z {}..{}, out at {out} s, {:.0} ms, slowest step {slowest:.2} ms",
                burn.len(),
                -far(|c| -c.x),
                far(|c| c.x),
                -far(|c| -c.z),
                far(|c| c.z),
                began.elapsed().as_secs_f32() * 1000.
            );
            let home = find(&burn, k.0, k.1).unwrap();
            assert!(home.flame == 0. && home.charred > 0.9);
            for c in &burn {
                assert!(fuel::fuel(c.x, c.z) >= LEAST && c.flame == 0. && c.charred > 0.5);
                assert!(!roads.contains(&(c.x, c.z)));
            }
        }
        // Road cells never catch, even when hit. The sea stays out altogether.
        for road in roads {
            let (mut fire, mut burn) = (Wildfire::default(), vec![]);
            fire.ignite(&mut burn, at(road.0, road.1), 0.);
            for t in 1..=400 {
                fire.advance(&mut burn, t as f32 / 4., Vec3::new(1.2, 0., 4.5));
            }
            assert!(find(&burn, road.0, road.1).is_none());
        }
        let (mut fire, mut burn) = (Wildfire::default(), vec![]);
        fire.ignite(&mut burn, Vec3::new(1596., 0., 364.), 0.);
        assert!(burn.is_empty());
    }
}
