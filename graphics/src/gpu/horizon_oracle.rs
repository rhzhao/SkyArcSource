//! Dynamic-world oracle for the mountain-shadow exits (C05 r1, C05P). Test builds
//! only, it adds nothing to a frame. The world changes between two steps: relief,
//! sun, receiver or view. The truth is always a new sun sweep of the new world by
//! the real `horizon::sweep`. The candidate reads data published by its own real
//! `extend` and `refresh`, or data with one injected fault.
//!
//! Two questions are kept apart:
//!   self   does the exit agree with the original formula on the SAME held data?
//!   world  does the value agree with a sweep of the CURRENT world?
//! A mask and an envelope that are both old pass `self`. No image comparison
//! inside one build, and no audit colour, can see that. Only `world` does.
//!
//! `coverage` is a hand-written port of common.wgsl in f32. `gpu` runs the real
//! WGSL of both paths on the device and checks the port at the same time.
use super::*;
use crate::world::lighting::{heights, horizon::sweep_into};
use std::ops::RangeInclusive;

pub(super) type Pixel = [u8; 4];
pub(super) type Span = RangeInclusive<usize>;
type Rect = [Span; 2];

pub(super) trait Scheme {
    const NAME: &'static str;
    /// The production text rewrite. Panics if the scene no longer fits the proof.
    fn text(scene: &str) -> String;
    /// The production build from a bare mask.
    fn attach(mask: Vec<Pixel>, n: usize, day: bool) -> Vec<Pixel>;
    /// The production partial rebuild. The mask channel in the rectangle is new.
    fn refresh(data: &mut [Pixel], n: usize, day: bool, xs: Span, zs: Span);
    /// Port of the exit. `day` is the live sun, not the stored one.
    fn settle(data: &[Pixel], n: usize, day: bool, q: [usize; 2], y: f32) -> Option<f32>;
    /// Overwrite everything but the live mask channel. Lengths are equal.
    fn copy_envelope(to: &mut [Pixel], from: &[Pixel], n: usize, day: bool);
    /// Texel rectangles [x, y, width, height] to upload after `refresh`.
    fn rects(n: usize, xs: Span, zs: Span) -> Vec<[usize; 4]>;
}

// ---- world -------------------------------------------------------------------

const DUSK: Vec3 = Vec3::new(-0.46, 0.162, -1.);
const DAY: Vec3 = Vec3::new(0.63, 0.92, 0.42);
const SIDE: Vec3 = Vec3::new(-1., 0.162, -0.3);
/// Neighbours cross the sweep axis (|x| = |z|), the sign of a component, a zero
/// component and the channel switch at y = 0.5 after normalisation.
const SUNS: [Vec3; 8] = [
    DUSK,
    Vec3::new(-0.999, 0.162, -1.),
    Vec3::new(-1., 0.162, -0.999),
    Vec3::new(0.3, 0.162, -1.),
    Vec3::new(0., 0.162, 1.),
    Vec3::new(0.63, 0.42, 0.42),
    Vec3::new(0.63, 0.5, 0.42),
    DAY,
];

#[derive(Clone)]
struct Land {
    n: usize,
    h: Vec<f32>,
    sun: Vec3,
}
impl Land {
    /// Sea to the west, a cliff, rolling hills and one narrow ridge. 8 km.
    fn small() -> Self {
        let n = 513;
        let h = (0..n * n)
            .map(|k| {
                let (x, z) = ((k % n) as f32, (k / n) as f32);
                if x < 90. + 12. * (z * 0.05).sin() {
                    return -20. + 3. * (z * 0.21).sin();
                }
                let ridge = (90. - 30. * (z - 300. - 0.3 * x).abs()).max(0.);
                45. + 38. * (x * 0.043).sin() * (z * 0.031).cos() + 4. * (x * 0.9 + z * 0.7).sin() + ridge
            })
            .collect();
        Self { n, h, sun: DUSK }
    }
    fn real() -> Self {
        Self { n: world::NODES, h: heights().to_vec(), sun: DUSK }
    }
    fn lit_by(&self, sun: Vec3) -> Self {
        Self { sun, ..self.clone() }
    }
    fn day(&self) -> bool {
        self.sun.normalize().y > 0.5
    }
    fn span(&self, at: i32, radius: i32) -> Option<Span> {
        let last = self.n as i32 - 1;
        let (a, b) = ((at - radius).max(0), (at + radius).min(last));
        (a <= b).then(|| a as usize..=b as usize)
    }
    /// A cone. Its centre may lie off the map. None: it does not touch the map.
    fn peak(&self, at: [i32; 2], radius: i32, top: f32) -> (Self, Option<Rect>) {
        let mut out = self.clone();
        let (Some(xs), Some(zs)) = (self.span(at[0], radius), self.span(at[1], radius)) else {
            return (out, None);
        };
        for z in zs.clone() {
            for x in xs.clone() {
                let d = ((x as f32 - at[0] as f32).powi(2) + (z as f32 - at[1] as f32).powi(2)).sqrt();
                let v = &mut out.h[z * self.n + x];
                *v = v.max(top * (1. - d / radius as f32));
            }
        }
        (out, Some([xs, zs]))
    }
    fn pit(&self, at: [i32; 2], radius: i32) -> (Self, Option<Rect>) {
        let mut out = self.clone();
        let (xs, zs) = (self.span(at[0], radius).unwrap(), self.span(at[1], radius).unwrap());
        for z in zs.clone() {
            out.h[z * self.n + xs.start()..=z * self.n + xs.end()].fill(-60.);
        }
        (out, Some([xs, zs]))
    }
    /// The truth: a sweep into an empty mask. Only the live channel is filled.
    fn mask(&self) -> Vec<Pixel> {
        let mut out = vec![[0; 4]; self.n * self.n];
        sweep_into(&self.h, self.n, self.sun.normalize(), &mut out, own(self.day()));
        out
    }
    fn ground(&self, q: [usize; 2], f: [f32; 2]) -> f32 {
        let k = q[1] * self.n + q[0];
        let (a, b, c, d) = (self.h[k], self.h[k + 1], self.h[k + self.n], self.h[k + self.n + 1]);
        if f[0] + f[1] > 1. {
            d + (c - d) * (1. - f[0]) + (b - d) * (1. - f[1])
        } else {
            a + (b - a) * f[0] + (c - a) * f[1]
        }
    }
}
fn own(day: bool) -> usize {
    if day { 0 } else { 2 }
}

/// One published world. `data` is what the renderer would hold.
struct Step {
    land: Land,
    mask: Vec<Pixel>,
    data: Vec<Pixel>,
}
impl Step {
    fn new<S: Scheme>(land: Land) -> Self {
        let mask = land.mask();
        let data = S::attach(mask.clone(), land.n, land.day());
        Self { land, mask, data }
    }
}

struct Event {
    name: String,
    old: Land,
    new: Land,
    /// The terrain an editor touched. None for a sun change.
    edit: Option<Rect>,
}
fn union(a: Option<Rect>, b: Option<Rect>) -> Option<Rect> {
    let (Some([ax, az]), Some([bx, bz])) = (a, b) else { panic!("both edits touch the map") };
    let join = |a: Span, b: Span| *a.start().min(b.start())..=*a.end().max(b.end());
    Some([join(ax, bx), join(az, bz)])
}
/// One at a time, because a full map step holds about 120 MB.
fn events(base: &Land, at: [i32; 2], short: bool, run: &mut dyn FnMut(Event)) {
    // Always 900 m above the ground, wherever `at` is.
    let top = base.h[at[1] as usize * base.n + at[0] as usize].max(0.) + 900.;
    let suns: &[Vec3] = if short { &[DUSK] } else { &[DUSK, DAY, SIDE] };
    for &sun in suns {
        let flat = base.lit_by(sun);
        let mut send = |name: &str, old: &Land, new: &Land, edit: Option<Rect>| {
            run(Event { name: format!("{name}, sun {sun}"), old: old.clone(), new: new.clone(), edit });
        };
        let (hill, a) = flat.peak(at, 40, top);
        send("raise 900 m", &flat, &hill, a);
        let (high, b) = flat.peak(at, 150, 4900.);
        send("raise 4900 m", &flat, &high, b.clone());
        send("remove 4900 m", &high, &flat, b.clone());
        let (edge, d) = flat.peak([-40, at[1]], 150, 4900.);
        send("move 4900 m across the map edge", &high, &edge, union(b.clone(), d));
        let (pit, e) = flat.pit([at[0] + 60, at[1] + 60], 40);
        send("dig below the sea", &flat, &pit, e);
        if !short {
            // The mask stores at most 4949.25 m. Both paths see the same clipped height.
            let (over, _) = flat.peak(at, 150, 6200.);
            send("raise 4900 m to 6200 m", &high, &over, b);
            let (gone, none) = flat.peak([-400, at[1]], 150, 4900.);
            assert!(none.is_none() && gone.h == flat.h, "a mountain off the map must not touch it");
        }
    }
    let (hill, _) = base.peak(at, 40, top);
    let list: &[Vec3] = if short { &[DUSK, SIDE, DAY] } else { &SUNS };
    for pair in list.windows(2) {
        run(Event {
            name: format!("sun {} to {}", pair[0], pair[1]),
            old: hill.lit_by(pair[0]),
            new: hill.lit_by(pair[1]),
            edit: None,
        });
    }
}

// ---- port of horizon_coverage() ------------------------------------------------

pub(super) fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
/// The three forms a shader compiler can choose for mix().
fn mix(form: usize, a: f32, b: f32, t: f32) -> f32 {
    match form {
        0 => a * (1. - t) + b * t,
        1 => a + (b - a) * t,
        _ => b.mul_add(t, a * (1. - t)),
    }
}
/// None: outside the map, where the shader returns 0 before any lookup.
fn locate(n: usize, p: Vec3) -> Option<([usize; 2], [f32; 2])> {
    let edge = (n - 1) as f32;
    if p.x.abs() > 8. * edge || p.z.abs() > 8. * edge {
        return None;
    }
    let uv = [p.x, p.z].map(|v| (v * (edge / (16. * edge)) + 0.5 * edge).clamp(0., edge - 0.001));
    Some((uv.map(|v| v as usize), uv.map(f32::fract)))
}
fn stored(p: Pixel, slot: usize) -> f32 {
    f32::from(u16::from_be_bytes([p[slot], p[slot + 1]]))
}
fn coverage(data: &[Pixel], n: usize, day: bool, p: Vec3, water: bool, form: usize) -> f32 {
    let Some((q, f)) = locate(n, p) else { return 0. };
    let k = q[1] * n + q[0];
    let h = [k, k + 1, k + n, k + n + 1].map(|k| stored(data[k], own(day)) / 12. - 512.);
    let quad = |c: [f32; 4]| mix(form, mix(form, c[0], c[1], f[0]), mix(form, c[2], c[3], f[0]), f[1]);
    let coverage = quad(h.map(|h| smooth(0.25, 2.25, h - p.y)));
    let low = h.into_iter().fold(f32::INFINITY, f32::min);
    if water || p.y <= 1.5 || low <= -511.9 || low <= p.y - 16. {
        return coverage;
    }
    let near = |x: f32, z: f32, rx: f32, rz: f32| (p.x - x).abs() < rx && (p.z - z).abs() < rz;
    let mut bank = p.y;
    if (p.y - 738.).abs() < 5. && near(-6800., 4340., 3150., 2110.) {
        bank = (p.y - 738.).abs();
    } else if (p.y - 1264.).abs() < 5. && near(8920., -7930., 2230., 2940.) {
        bank = (p.y - 1264.).abs();
    } else if (p.y - 20.2).abs() < 5.7 && near(2392., -2968., 2360., 2600.) {
        bank = (p.y - 19.6).abs().min((p.y - 20.8).abs());
    }
    let weight = smooth(1.5, 5., bank) * (1. - smooth(8., 16., p.y - low));
    mix(form, coverage, smooth(0.25, 2.25, quad(h) - p.y), weight)
}
fn decide<S: Scheme>(data: &[Pixel], n: usize, day: bool, p: Vec3) -> Option<f32> {
    locate(n, p).and_then(|(q, _)| S::settle(data, n, day, q, p.y))
}

// ---- receivers -------------------------------------------------------------------

struct Random(u32);
impl Random {
    fn next(&mut self) -> u32 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 17;
        self.0 ^= self.0 << 5;
        self.0
    }
    fn below(&mut self, n: usize) -> usize {
        self.next() as usize % n
    }
    fn within(&mut self, a: f32, b: f32) -> f32 {
        a + (b - a) * (self.next() >> 8) as f32 / 16777216.
    }
}
/// x, y, z and 1 for water. Three quarters lie where the mask changed.
fn receivers(old: &Step, new: &Step, focus: &Option<Rect>, count: usize, r: &mut Random) -> Vec<[f32; 4]> {
    let n = new.land.n;
    let half = 8. * (n - 1) as f32;
    (0..count)
        .map(|i| {
            let mut q = [r.below(n - 1), r.below(n - 1)];
            if let (Some(rect), true) = (focus, i % 4 != 0) {
                for (q, s) in q.iter_mut().zip(rect) {
                    *q = (s.start() + r.below(s.end() - s.start() + 1)).min(n - 2);
                }
            }
            let f = [0, 1].map(|_| match r.below(5) {
                0 => 0.,
                1 => 1. / 4096.,
                2 => 4095. / 4096.,
                _ => r.next() as f32 / u32::MAX as f32 * 0.999,
            });
            let ground = new.land.ground(q, f).max(0.);
            let k = [0, 1, n, n + 1][r.below(4)] + q[1] * n + q[0];
            let mut near = |step: &Step| {
                let h = stored(step.mask[k], own(step.land.day())) / 12. - 512.;
                h - [0.25, 2.25, 0.2, 2.3, 1.25, 0., -15.99, 30.][r.below(8)] + r.within(-0.002, 0.002)
            };
            let y = match i % 8 {
                0 | 1 => ground,
                2 => near(new),
                3 => near(old),
                4 => ground + r.within(0., 320.),
                5 => r.within(-0.8, 1.6),
                6 => ground + r.within(0., 2500.),
                _ => r.within(4900., 6300.),
            };
            let mut at = [0, 1].map(|a| (q[a] as f32 + f[a]) * 16. - half);
            if i % 64 == 0 {
                at[r.below(2)] = [half, -half, half + 0.01, -half - 0.01, half - 0.01][r.below(5)];
            }
            [at[0], y, at[1], (y < 1.6 && r.below(2) == 0) as u32 as f32]
        })
        .collect()
}
fn position(p: &[f32; 4]) -> Vec3 {
    Vec3::new(p[0], p[1], p[2])
}

// ---- faults ----------------------------------------------------------------------

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Fault {
    /// The whole update was lost, or an expired task wrote everything back.
    StaleAll,
    /// New mask, old envelope: the two were not published together.
    StaleEnvelope,
    /// Mask and envelope updated inside the edited terrain only.
    EditBox,
    /// New mask everywhere, envelope updated inside the edited terrain only.
    EnvelopeEditBox,
    /// An expired task put one consistent tile of the old world back.
    LateTile,
}
const FAULTS: [Fault; 5] = [Fault::StaleAll, Fault::StaleEnvelope, Fault::EditBox, Fault::EnvelopeEditBox, Fault::LateTile];
impl Fault {
    /// Exit and original formula agree with each other on the wrong world.
    fn hidden(self) -> bool {
        matches!(self, Fault::StaleAll | Fault::EditBox | Fault::LateTile)
    }
}
fn changed(old: &Step, new: &Step) -> Option<Rect> {
    let n = new.land.n;
    let (mut lo, mut hi) = ([usize::MAX; 2], [0; 2]);
    for k in (0..n * n).filter(|&k| old.mask[k] != new.mask[k]) {
        for (a, v) in [k % n, k / n].into_iter().enumerate() {
            lo[a] = lo[a].min(v);
            hi[a] = hi[a].max(v);
        }
    }
    (lo[0] <= hi[0]).then(|| [lo[0]..=hi[0], lo[1]..=hi[1]])
}
/// Copy the live channel of a rectangle, then call the production `refresh`.
fn update<S: Scheme>(data: &mut [Pixel], from: &Step, rect: &Rect) {
    let (n, day) = (from.land.n, from.land.day());
    let slot = own(day);
    for z in rect[1].clone() {
        for k in z * n + rect[0].start()..=z * n + rect[0].end() {
            data[k][slot..slot + 2].copy_from_slice(&from.mask[k][slot..slot + 2]);
        }
    }
    S::refresh(data, n, day, rect[0].clone(), rect[1].clone());
}
/// Data a broken publisher would leave behind. None: cannot happen in this event.
fn publish<S: Scheme>(fault: Fault, old: &Step, new: &Step, edit: &Option<Rect>) -> Option<Vec<Pixel>> {
    let (n, day) = (new.land.n, new.land.day());
    let same = old.land.day() == day;
    let area = changed(old, new)?;
    match fault {
        Fault::StaleAll => Some(old.data.clone()),
        Fault::StaleEnvelope | Fault::EnvelopeEditBox => {
            if old.data.len() != new.data.len() {
                return None;
            }
            let mut data = new.data.clone();
            S::copy_envelope(&mut data, &old.data, n, day);
            if fault == Fault::EnvelopeEditBox {
                let [xs, zs] = edit.clone()?;
                S::refresh(&mut data, n, day, xs, zs);
            }
            Some(data)
        }
        Fault::EditBox => {
            let mut data = old.data.clone();
            update::<S>(&mut data, new, edit.as_ref()?);
            Some(data)
        }
        Fault::LateTile if same => {
            let slot = own(day);
            let gap = |k: usize| (stored(old.mask[k], slot) - stored(new.mask[k], slot)).abs() as u32;
            let worst = (0..n * n).max_by_key(|&k| gap(k)).unwrap();
            let tile = [worst % n, worst / n].map(|v| v.saturating_sub(32)..=(v + 32).min(n - 1));
            debug_assert!(area[0].contains(&(worst % n)));
            let mut data = new.data.clone();
            update::<S>(&mut data, old, &tile);
            Some(data)
        }
        Fault::LateTile => None,
    }
}

#[derive(Default, Clone, Copy, Debug)]
struct Score {
    lit: usize,
    dark: usize,
    original: usize,
    outside: usize,
    /// Exit differs from the original formula on the held data, bit for bit.
    own: usize,
    /// Value differs from the truth, bit for bit.
    bits: usize,
    /// Value differs from the truth by more than 0.02.
    world: usize,
}
impl std::ops::AddAssign for Score {
    fn add_assign(&mut self, o: Self) {
        self.lit += o.lit;
        self.dark += o.dark;
        self.original += o.original;
        self.outside += o.outside;
        self.own += o.own;
        self.bits += o.bits;
        self.world += o.world;
    }
}
impl Score {
    fn add<S: Scheme>(&mut self, data: &[Pixel], new: &Step, p: &[f32; 4], decision: Option<f32>, form: usize) {
        let (n, day, at, water) = (new.land.n, new.land.day(), position(p), p[3] > 0.5);
        if locate(n, at).is_none() {
            self.outside += 1;
            return;
        }
        let held = coverage(data, n, day, at, water, form);
        let truth = coverage(&new.mask, n, day, at, water, form);
        let got = decision.unwrap_or(held);
        match decision {
            None => self.original += 1,
            Some(v) if v < 0.5 => self.lit += 1,
            Some(_) => self.dark += 1,
        }
        self.own += (got.to_bits() != held.to_bits()) as usize;
        self.bits += (got.to_bits() != truth.to_bits()) as usize;
        self.world += ((got - truth).abs() > 0.02) as usize;
    }
}
fn score<S: Scheme>(data: &[Pixel], new: &Step, points: &[[f32; 4]]) -> Score {
    let mut out = Score::default();
    for (i, p) in points.iter().enumerate() {
        let decision = decide::<S>(data, new.land.n, new.land.day(), position(p));
        out.add::<S>(data, new, p, decision, i % 3);
    }
    out
}

// ---- checks, called by c05_probe.rs and c05p_probe.rs ------------------------------

fn run_events<S: Scheme>(base: &Land, at: [i32; 2], short: bool, count: usize) {
    let mut good = Score::default();
    let mut caught = FAULTS.map(|f| (f, 0usize, Score::default()));
    let mut r = Random(0x2590_c054);
    events(base, at, short, &mut |e| {
        let (old, new) = (Step::new::<S>(e.old), Step::new::<S>(e.new));
        let area = changed(&old, &new);
        assert!(area.is_some(), "{}: the event changes no shadow and tests nothing", e.name);
        let same = old.land.day() == new.land.day();
        if same {
            // The production partial rebuild must give the bytes of a full one.
            let mut data = old.data.clone();
            update::<S>(&mut data, &new, area.as_ref().unwrap());
            assert!(data == new.data, "{} {}: partial refresh differs from a rebuild", S::NAME, e.name);
        }
        let points = receivers(&old, &new, &area, count, &mut r);
        let s = score::<S>(&new.data, &new, &points);
        assert_eq!((s.own, s.bits), (0, 0), "{} {}: {s:?}", S::NAME, e.name);
        good += s;
        let mut line = String::new();
        for (fault, tried, total) in &mut caught {
            let Some(data) = publish::<S>(*fault, &old, &new, &e.edit) else { continue };
            let s = score::<S>(&data, &new, &points);
            // Across the channel switch C05P refuses the texture instead, by its row
            // count, so exit and original formula need not agree there.
            if fault.hidden() && same {
                assert_eq!(s.own, 0, "{} {} {fault:?}: expected a consistent old world", S::NAME, e.name);
            }
            line += &format!(" {fault:?} {}/{}", s.own, s.world);
            *tried += 1;
            *total += s;
        }
        eprintln!("{} {}: lit {} dark {} original {} |{line}", S::NAME, e.name, s.lit, s.dark, s.original);
    });
    eprintln!("{} correct publisher: {good:?}", S::NAME);
    assert!(good.lit > count && good.dark > count / 4 && good.original > count / 4 && good.outside > 0);
    for (fault, tried, s) in caught {
        eprintln!("{} {fault:?}: {tried} events, self {} world {}", S::NAME, s.own, s.world);
        assert!(tried > 0 && s.world > 100, "{fault:?} was not detected");
        assert!(fault.hidden() || s.own > 100, "{fault:?} was not detected by the self check");
    }
}
/// Relief and sun changes on an 8 km map.
pub(super) fn world_events<S: Scheme>() {
    run_events::<S>(&Land::small(), [200, 180], false, 16000);
}
/// The same on the full relief, with the mountain near x 1280 m, z -5056 m.
pub(super) fn world_events_real<S: Scheme>() {
    run_events::<S>(&Land::real(), [1616, 1220], true, 200000);
}

/// One changed post at each position inside a 64 m cell. A publisher that forgets
/// the texel before the changed post leaves an old bound beside it.
pub(super) fn refresh_margin<S: Scheme>() {
    let n = 65;
    let mut missed = 0;
    for day in [true, false] {
        for (i, height) in (0..16).flat_map(|i| [(i, 12000u16), (i, 100)]) {
            let (x, z) = (24 + i % 4, 24 + i / 4);
            let mut mask = vec![[0; 4]; n * n];
            for p in &mut mask {
                p[own(day)..][..2].copy_from_slice(&7000u16.to_be_bytes());
            }
            let old = S::attach(mask.clone(), n, day);
            mask[z * n + x][own(day)..][..2].copy_from_slice(&height.to_be_bytes());
            let fresh = S::attach(mask.clone(), n, day);
            let edit = |shift: usize| {
                let mut data = old.clone();
                data[z * n + x][own(day)..][..2].copy_from_slice(&height.to_be_bytes());
                S::refresh(&mut data, n, day, x + shift..=x + shift, z + shift..=z + shift);
                data
            };
            assert!(edit(0) == fresh, "{}: refresh is too small at {x},{z}", S::NAME);
            let wrong = edit(1);
            // The quad up-left of the post, at a height only the old bound calls lit
            // (raised post) or dark (lowered post).
            let y = 7000. / 12. - 512. + if height > 7000 { 5. } else { -5. };
            let at = [x - 1, z - 1].map(|q| (q as f32 + 0.5) * 16. - 8. * (n - 1) as f32);
            let p = Vec3::new(at[0], y, at[1]);
            let truth = coverage(&fresh, n, day, p, true, 0);
            assert!(truth > 0. && truth < 1.);
            assert_eq!(decide::<S>(&fresh, n, day, p), None);
            missed += decide::<S>(&wrong, n, day, p).is_some() as usize;
        }
    }
    eprintln!("{}: margin fault gave {missed} wrong exits in 64 edits", S::NAME);
    assert!(missed > 0);
}

fn rank(decision: Option<f32>) -> u8 {
    match decision {
        Some(v) if v > 0.5 => 0,
        None => 1,
        Some(_) => 2,
    }
}
/// A 600 m long, 320 m high block across the edge of a moving mountain shadow.
/// The block is a receiver. It is not in this mask, so moving it needs no refresh.
pub(super) fn tall_building<S: Scheme>() {
    let (hill, _) = Land::small().peak([200, 180], 40, 900.);
    let (mut good, mut wrong, mut crossing) = (Score::default(), Score::default(), 0);
    for sun in [DUSK, SIDE, Vec3::new(-0.46, 0.21, -1.)] {
        let step = Step::new::<S>(hill.lit_by(sun));
        let (n, day) = (step.land.n, step.land.day());
        let above = |k: usize| stored(step.mask[k], own(day)) / 12. - 512. - step.land.h[k].max(0.);
        let sites: Vec<usize> = (0..n * n)
            .filter(|k| (1..n - 41).contains(&(k % n)) && k / n < n - 2 && (80. ..240.).contains(&above(*k)))
            .collect();
        assert!(!sites.is_empty(), "no shadow edge above ground for sun {sun}");
        for site in sites.iter().step_by((sites.len() / 40).max(1)) {
            let start = [site % n, site / n].map(|v| v as f32 * 16. - 8. * (n - 1) as f32);
            let base = step.land.h[*site].max(0.);
            for column in 0..75 {
                let p = |up: f32| [start[0] + 8. * column as f32, base + up, start[1] + 5., 0.];
                let at_foot = decide::<S>(&step.data, n, day, position(&p(0.)));
                let (mut last, mut seen) = (0, [false; 3]);
                for floor in 0..=100 {
                    let p = p(3.2 * floor as f32);
                    let decision = decide::<S>(&step.data, n, day, position(&p));
                    good.add::<S>(&step.data, &step, &p, decision, floor % 3);
                    // Fault: one decision per footprint, taken at the ground.
                    wrong.add::<S>(&step.data, &step, &p, at_foot, floor % 3);
                    let now = rank(decision);
                    assert!(now >= last, "{}: shadow above light in one column at {p:?}", S::NAME);
                    last = now;
                    seen[now as usize] = true;
                }
                crossing += seen.iter().all(|v| *v) as usize;
            }
        }
    }
    eprintln!("{} tall building: {good:?}, {crossing} columns cross shadow, edge and light", S::NAME);
    eprintln!("{} fault, decision from the ground floor: {wrong:?}", S::NAME);
    assert_eq!((good.own, good.bits), (0, 0));
    assert!(crossing > 100 && wrong.world > 1000);
}

/// Camera cuts and vertical flight. The exits keep no state, so any order must
/// give the truth. The fault reuses last frame's decision for the same pixel.
pub(super) fn view_cuts<S: Scheme>() {
    let (hill, area) = Land::small().peak([200, 180], 40, 900.);
    let step = Step::new::<S>(hill);
    let (n, day) = (step.land.n, step.land.day());
    let mut r = Random(4004);
    let check = |name: &str, frames: &[Vec<[f32; 4]>], need: usize| {
        let (mut good, mut sticky) = (Score::default(), Score::default());
        let mut last: Vec<Option<f32>> = vec![None; frames[0].len()];
        for (t, points) in frames.iter().enumerate() {
            for (i, p) in points.iter().enumerate() {
                let decision = decide::<S>(&step.data, n, day, position(p));
                good.add::<S>(&step.data, &step, p, decision, i % 3);
                if t > 0 {
                    sticky.add::<S>(&step.data, &step, p, last[i], i % 3);
                }
                last[i] = decision;
            }
        }
        eprintln!("{} {name}: {good:?}\n  fault, last frame's decision: {sticky:?}", S::NAME);
        assert_eq!((good.own, good.bits), (0, 0));
        assert!(good.lit > need && good.dark > need && good.original > need && sticky.world > need);
    };
    let cuts: Vec<_> = (0..8).map(|_| receivers(&step, &step, &area, 4000, &mut r)).collect();
    check("camera cuts", &cuts, 100);
    // 2000 columns in the shadow. Down through its edge at 2 m a frame, then back up.
    let slot = own(day);
    let shaded: Vec<usize> = (0..n * n)
        .filter(|k| k % n < n - 1 && k / n < n - 1)
        .filter(|&k| stored(step.mask[k], slot) / 12. - 512. > step.land.h[k].max(0.) + 60.)
        .collect();
    assert!(shaded.len() > 400);
    let columns: Vec<(usize, f32)> = (0..2000)
        .map(|_| shaded[r.below(shaded.len())])
        .map(|k| (k, stored(step.mask[k], slot) / 12. - 512.))
        .collect();
    let dive: Vec<Vec<[f32; 4]>> = (0..121)
        .map(|t| {
            let offset = (t as f32 - 60.).abs() * 2. - 50.;
            let half = 8. * (n - 1) as f32;
            columns.iter().map(|&(k, h)| [(k % n) as f32 * 16. - half + 3., h + offset, (k / n) as f32 * 16. - half + 7., 0.]).collect()
        })
        .collect();
    check("vertical flight", &dive, 100);
}

/// `sweep` returns at once for a sun at or below the horizon and does not clear its
/// target. A renderer that reuses the array keeps the old shadow. Today every
/// build starts empty, and `no_direct_sun()` guards the shader by intensity only.
pub(super) fn sun_below_horizon<S: Scheme>() {
    let (hill, area) = Land::small().peak([200, 180], 40, 900.);
    let before = Step::new::<S>(hill.clone());
    let after = Step::new::<S>(hill.lit_by(Vec3::new(-0.285, -0.038, -1.)));
    assert!(after.mask.iter().all(|p| *p == [0; 4]));
    let points = receivers(&before, &after, &area, 8000, &mut Random(91));
    let s = score::<S>(&after.data, &after, &points);
    assert_eq!((s.own, s.bits), (0, 0), "{s:?}");
    let mut reused = before.mask.clone();
    sweep_into(&after.land.h, after.land.n, after.land.sun.normalize(), &mut reused, 2);
    let s = score::<S>(&S::attach(reused, after.land.n, false), &after, &points);
    eprintln!("{} fault, reused array below the horizon: {s:?}", S::NAME);
    assert!(s.own == 0 && s.world > 100);
}

// ---- the real shader on the device ---------------------------------------------------

const PROBE: &str = "
@group(0) @binding(20) var<storage,read> oracle_in:array<vec4f>;
@group(0) @binding(21) var<storage,read_write> oracle_out:array<vec4f>;
@compute @workgroup_size(64) fn oracle_cs(@builtin(global_invocation_id) id:vec3u){
 let v=oracle_in[id.x];
 oracle_out[id.x]=vec4f(horizon_coverage(v.xyz,v.w>.5),oracle_full(v.xyz,v.w>.5),0.,1.);
}
";
/// The candidate scene, a renamed copy of the original function and one entry.
fn probe_text<S: Scheme>() -> String {
    const HEAD: &str = "fn horizon_coverage(";
    let start = SCENE.find(HEAD).unwrap();
    let end = start + SCENE[start..].find("\n}\n").unwrap() + 3;
    S::text(SCENE) + "\n" + &SCENE[start..end].replacen(HEAD, "fn oracle_full(", 1) + PROBE
}
pub(super) fn probe_shader_is_valid<S: Scheme>() {
    let text = probe_text::<S>();
    let module = naga::front::wgsl::parse_str(&text).unwrap_or_else(|e| panic!("{}", e.emit_to_string(&text)));
    naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
        .validate(&module)
        .unwrap();
}
struct Bench {
    gpu: Gpu,
    pipeline: w::ComputePipeline,
}
impl Bench {
    fn new<S: Scheme>() -> Self {
        let gpu = pollster::block_on(Gpu::open(None, [64, 64]));
        let module = gpu.device.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("horizon oracle"),
            source: w::ShaderSource::Wgsl(probe_text::<S>().into()),
        });
        let pipeline = gpu.device.create_compute_pipeline(&w::ComputePipelineDescriptor {
            label: Some("horizon oracle"),
            layout: None,
            module: &module,
            entry_point: Some("oracle_cs"),
            compilation_options: Default::default(),
            cache: None,
        });
        Self { gpu, pipeline }
    }
    fn texture(&self, data: &[Pixel], n: usize) -> w::Texture {
        // The descriptor of rect_map(), which also gets COPY_DST from this call.
        self.gpu.device.create_texture_with_data(
            &self.gpu.queue,
            &w::TextureDescriptor {
                label: Some("horizon oracle"),
                size: w::Extent3d { width: n as u32, height: (data.len() / n) as u32, depth_or_array_layers: 1 },
                mip_level_count: 1,
                sample_count: 1,
                dimension: w::TextureDimension::D2,
                format: w::TextureFormat::Rgba8Unorm,
                usage: w::TextureUsages::TEXTURE_BINDING,
                view_formats: &[],
            },
            w::util::TextureDataOrder::LayerMajor,
            bytemuck::cast_slice(data),
        )
    }
    fn upload(&self, texture: &w::Texture, data: &[Pixel], n: usize, rects: &[[usize; 4]]) {
        for &[x, y, width, height] in rects {
            let block: Vec<Pixel> = (y..y + height).flat_map(|row| data[row * n + x..][..width].iter().copied()).collect();
            self.gpu.queue.write_texture(
                w::TexelCopyTextureInfo {
                    texture,
                    mip_level: 0,
                    origin: w::Origin3d { x: x as u32, y: y as u32, z: 0 },
                    aspect: w::TextureAspect::All,
                },
                bytemuck::cast_slice(&block),
                w::TexelCopyBufferLayout { offset: 0, bytes_per_row: Some(4 * width as u32), rows_per_image: None },
                w::Extent3d { width: width as u32, height: height as u32, depth_or_array_layers: 1 },
            );
        }
    }
    /// Submits and returns at once, so later uploads overlap frames in flight.
    fn submit(&self, texture: &w::Texture, sun: Vec3, points: &[[f32; 4]]) -> w::Buffer {
        let d = &self.gpu.device;
        assert_eq!(points.len() % 64, 0);
        let mut frame = Uniforms::zeroed();
        frame.sun = sun.normalize().extend(1.).to_array();
        let uniform = array(d, "oracle frame", &[frame], w::BufferUsages::UNIFORM);
        let input = array(d, "oracle points", points, w::BufferUsages::STORAGE);
        let size = std::mem::size_of_val(points) as u64;
        let buffer = |usage| d.create_buffer(&w::BufferDescriptor { label: None, size, usage, mapped_at_creation: false });
        let output = buffer(w::BufferUsages::STORAGE | w::BufferUsages::COPY_SRC);
        let read = buffer(w::BufferUsages::MAP_READ | w::BufferUsages::COPY_DST);
        let mask = view(texture);
        let entry = |binding, resource| w::BindGroupEntry { binding, resource };
        let group = d.create_bind_group(&w::BindGroupDescriptor {
            label: None,
            layout: &self.pipeline.get_bind_group_layout(0),
            entries: &[
                entry(0, uniform.as_entire_binding()),
                entry(9, w::BindingResource::TextureView(&mask)),
                entry(20, input.as_entire_binding()),
                entry(21, output.as_entire_binding()),
            ],
        });
        let mut encoder = d.create_command_encoder(&Default::default());
        {
            let mut pass = encoder.begin_compute_pass(&Default::default());
            pass.set_pipeline(&self.pipeline);
            pass.set_bind_group(0, &group, &[]);
            pass.dispatch_workgroups(points.len() as u32 / 64, 1, 1);
        }
        encoder.copy_buffer_to_buffer(&output, 0, &read, 0, size);
        self.gpu.queue.submit(Some(encoder.finish()));
        read
    }
    fn read(&self, buffer: &w::Buffer) -> Vec<[f32; 4]> {
        let slice = buffer.slice(..);
        let (tx, rx) = std::sync::mpsc::channel();
        slice.map_async(w::MapMode::Read, move |x| tx.send(x).unwrap());
        self.gpu.device.poll(w::Maintain::Wait);
        rx.recv().unwrap().unwrap();
        let out = bytemuck::cast_slice(&slice.get_mapped_range()).to_vec();
        out
    }
}
/// (exit differs from the original on the device, value differs from the truth)
fn judge(out: &[[f32; 4]], step: &Step, points: &[[f32; 4]], limit: f32) -> (usize, usize) {
    let (n, day) = (step.land.n, step.land.day());
    let mut wrong = (0, 0);
    for (v, p) in out.iter().zip(points) {
        assert_eq!(v[3], 1., "the probe did not write this point");
        let truth = coverage(&step.mask, n, day, position(p), p[3] > 0.5, 0);
        wrong.0 += (v[0].to_bits() != v[1].to_bits()) as usize;
        // A NaN counts as wrong.
        wrong.1 += !((v[0] - truth).abs() <= limit) as usize;
    }
    wrong
}
/// Full relief. The texture is updated in place by the rectangles of `refresh`
/// while the previous frame may still run, as a dynamic renderer would.
pub(super) fn gpu<S: Scheme>() {
    let bench = Bench::new::<S>();
    let mut r = Random(0x6750);
    let mut caught = FAULTS.map(|f| (f, 0usize, (0usize, 0usize)));
    let mut frames = 0;
    events(&Land::real(), [1616, 1220], true, &mut |e| {
        let (old, new) = (Step::new::<S>(e.old), Step::new::<S>(e.new));
        let (n, area) = (new.land.n, changed(&old, &new).expect("the event changes no shadow"));
        let points = receivers(&old, &new, &Some(area.clone()), 65536, &mut r);
        let mut texture = bench.texture(&old.data, n);
        let first = bench.submit(&texture, old.land.sun, &points);
        if old.land.day() == new.land.day() {
            let [xs, zs] = area;
            bench.upload(&texture, &new.data, n, &S::rects(n, xs, zs));
        } else {
            texture = bench.texture(&new.data, n);
        }
        let second = bench.submit(&texture, new.land.sun, &points);
        let broken = FAULTS.map(|fault| {
            publish::<S>(fault, &old, &new, &e.edit).map(|data| bench.submit(&bench.texture(&data, n), new.land.sun, &points))
        });
        for (buffer, step) in [(&first, &old), (&second, &new)] {
            // 0.01 allows for the device's own rounding against the CPU port.
            let wrong = judge(&bench.read(buffer), step, &points, 0.01);
            assert_eq!(wrong, (0, 0), "{} {}: exit differs, truth differs", S::NAME, e.name);
            frames += 1;
        }
        let mut line = String::new();
        for (buffer, (fault, tried, total)) in broken.iter().zip(&mut caught) {
            let Some(buffer) = buffer else { continue };
            let wrong = judge(&bench.read(buffer), &new, &points, 0.05);
            line += &format!(" {fault:?} {}/{}", wrong.0, wrong.1);
            *tried += 1;
            total.0 += wrong.0;
            total.1 += wrong.1;
        }
        eprintln!("{} device, {}: correct |{line}", S::NAME, e.name);
    });
    eprintln!("{} device: {frames} frames of 65536 points correct", S::NAME);
    for (fault, tried, wrong) in caught {
        eprintln!("{} device {fault:?}: {tried} events, self {} world {}", S::NAME, wrong.0, wrong.1);
        assert!(tried > 0 && wrong.1 > 100 && (fault.hidden() || wrong.0 > 100), "{fault:?} was not detected");
    }
}

/// The text that this process would really compile, for any set of switches. A
/// switch that is set but has no effect fails here.
#[test]
fn installed_text_matches_the_switches() {
    let value = |k: &str| std::env::var(k).ok();
    let (r1, compact, zero) = (value("SKY259_C05"), value("SKY259_C05P"), value("SKY259_C06"));
    let text = scene_source();
    assert_eq!(text.contains("fn c05_settled("), r1.is_some(), "SKY259_C05={r1:?}");
    let rewritten = compact.as_deref().is_some_and(|v| v != "data");
    assert_eq!(text.contains("fn c05p_settled("), rewritten, "SKY259_C05P={compact:?}");
    assert_eq!(text.contains("fn c06_on("), zero.is_some(), "SKY259_C06={zero:?}");
    for text in [pages::source(&text), text.into_owned()] {
        let module = naga::front::wgsl::parse_str(&text).unwrap_or_else(|e| panic!("{}", e.emit_to_string(&text)));
        naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
            .validate(&module)
            .unwrap();
    }
    eprintln!("compiled text: C05={r1:?} C05P={compact:?} C06={zero:?}");
}
