//! Module 1 · how much geometry does this part of the picture deserve?
//!
//! Input: camera lens, render and output resolution, distance and size.
//! Output: the world-space error that stays below one tolerance on screen,
//! the share of the picture the object covers, and how many triangles that
//! share can still show. Main view, planar mirror, shadow and ray tracing
//! are judged separately because they are seen through different lenses.
//!
//! Units are metres and pixels. No engine types, no allocation.

/// Perspective lens of one view. `pixels` is the height actually shaded,
/// `output` the height finally shown after spatial upscaling.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Lens {
    /// cot(fov_y / 2), i.e. element [1][1] of the projection matrix.
    pub cot: f32,
    pub width: f32,
    pub pixels: f32,
    pub output: f32,
}

impl Lens {
    pub fn new(fov_y: f32, width: f32, pixels: f32, output: f32) -> Self {
        Self { cot: 1. / (fov_y * 0.5).tan(), width, pixels, output }
    }
    /// Pixels covered by one metre at one metre. Divide by distance.
    pub fn scale(&self) -> f32 {
        // An upscaled picture can reveal an error at output resolution, but
        // never more detail than was shaded. Use the geometric mean, which
        // is the shaded height itself when nothing is upscaled.
        0.5 * self.cot * (self.pixels * self.output.max(self.pixels)).sqrt()
    }
    /// A flat picture stretches towards its corners. An error facing the
    /// eye covers up to this many times more pixels there than in the centre.
    /// Divide the tolerance by it where the bound must hold everywhere.
    pub fn corner_stretch(&self) -> f32 {
        let y = 1. / self.cot;
        let x = y * self.width / self.pixels;
        1. + x * x + y * y
    }
    /// World size of one judged pixel at `distance`.
    pub fn metres_per_pixel(&self, distance: f32) -> f32 {
        distance.max(0.) / self.scale()
    }
}

/// Which picture the geometry is for.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Effect {
    /// Main camera.
    Main,
    /// Planar water mirror. Rendered smaller, then distorted by waves.
    Mirror,
    /// Occluders of sunlight, seen on a receiver.
    Shadow,
    /// Triangles hit by reflection rays.
    Ray,
}

/// Tolerances in judged pixels. These are the quality knobs to be graded by
/// eye, not constants of nature.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Tolerance {
    pub main: f32,
    pub mirror: f32,
    pub shadow: f32,
    pub ray: f32,
}
impl Default for Tolerance {
    fn default() -> Self {
        Self { main: 1.0, mirror: 1.0, shadow: 1.0, ray: 1.5 }
    }
}
impl Tolerance {
    pub fn of(&self, e: Effect) -> f32 {
        match e {
            Effect::Main => self.main,
            Effect::Mirror => self.mirror,
            Effect::Shadow => self.shadow,
            Effect::Ray => self.ray,
        }
    }
}

/// Bounding sphere relative to the eye.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Bounds {
    /// Distance from the eye to the centre.
    pub distance: f32,
    pub radius: f32,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Need {
    /// Largest geometric error that stays inside the tolerance, metres.
    pub error_m: f32,
    /// Projected diameter in judged pixels.
    pub diameter_px: f32,
    /// Fraction of the picture covered by the projected sphere, 0..=1.
    pub share: f32,
    /// Triangles worth submitting: about one per two covered pixels.
    pub triangles: f32,
}

/// Distance to the nearest point of the sphere, never below `near`.
pub fn nearest(b: Bounds, near: f32) -> f32 {
    (b.distance - b.radius).max(near)
}

pub fn need(lens: &Lens, b: Bounds, near: f32, tolerance_px: f32) -> Need {
    let d = nearest(b, near);
    let px = lens.scale() / d;
    let diameter = 2. * b.radius * px;
    let judged = lens.scale() * 2. / lens.cot; // judged picture height
    let area = std::f32::consts::FRAC_PI_4 * diameter * diameter;
    let picture = judged * judged * lens.width / lens.pixels;
    let covered = area.min(picture);
    Need {
        error_m: tolerance_px / px,
        diameter_px: diameter,
        share: covered / picture,
        triangles: covered * 0.5,
    }
}

/// Sunlight is judged where the shadow lands, not where the caster stands.
/// A silhouette error `e` moves the shadow edge by up to e / sin(altitude).
pub fn shadow_error(lens: &Lens, receiver: f32, sun_y: f32, tolerance_px: f32) -> f32 {
    // Below the horizon there is no direct sun: nothing to simplify for.
    if !(sun_y > 0.) || !receiver.is_finite() {
        return 0.;
    }
    lens.metres_per_pixel(receiver) * tolerance_px * sun_y.min(1.)
}

/// A mirrored or ray-traced object is judged at the full optical path.
pub fn reflected_error(lens: &Lens, to_surface: f32, onward: f32, tolerance_px: f32) -> f32 {
    lens.metres_per_pixel(to_surface + onward) * tolerance_px
}

/// Keeps an *object level* choice stable. Refine at once, coarsen only after
/// the coarser level has been acceptable for `hold` frames in a row. The
/// cluster hierarchy does not need this: its steps are below one pixel.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub struct Hysteresis {
    pub level: u8,
    calm: u8,
}
impl Hysteresis {
    pub fn update(&mut self, wanted: u8, hold: u8) -> u8 {
        if wanted <= self.level {
            self.level = wanted;
            self.calm = 0;
        } else {
            self.calm = self.calm.saturating_add(1);
            if self.calm >= hold {
                self.level += 1;
                self.calm = 0;
            }
        }
        self.level
    }
}

/// Chooses the tolerance itself so that the drawn triangles stay near a
/// target: sharper in an empty sky, coarser above the densest streets. Any
/// value is allowed and it moves by at most two percent per frame, so
/// together with gradual changes of shape no step is ever visible.
#[derive(Clone, Copy, Debug)]
pub struct Governor {
    pub target: f32,
    /// Finest and coarsest tolerance in pixels.
    pub range: [f32; 2],
    pub tolerance: f32,
    /// 1 on the way to the target, half as much each time it was overshot.
    /// Below `REST` it stands still.
    ease: f32,
    above: bool,
    /// Frames since the target was last crossed, or since standing still.
    calm: u32,
    /// How far off it was when it came to rest.
    held: f32,
}
const REST: f32 = 0.05;
impl Governor {
    pub fn new(target: f32, range: [f32; 2]) -> Self {
        Self { target, range, tolerance: 1f32.clamp(range[0], range[1]), ease: 1., above: false, calm: 0, held: 0. }
    }
    /// Call once per frame with the triangles of the last finished frame.
    pub fn update(&mut self, triangles: u64) -> f32 {
        if self.target <= 0. || !self.target.is_finite() {
            return self.tolerance;
        }
        // Twice the tolerance is a little less than half the triangles.
        let off = (triangles.max(1) as f32 / self.target).ln();
        // The count answers late and in steps. Going back and forth over the
        // target means there is nothing in between: come to rest.
        if self.ease >= REST && off.abs() > 0.03 && (off > 0.) != self.above {
            self.above = off > 0.;
            self.ease = if off > 0. { (self.ease * 0.5).max(REST) } else { self.ease * 0.5 };
            self.calm = 0;
        }
        self.calm = self.calm.saturating_add(1);
        if self.ease >= REST {
            // No turn for a second: the way is clear.
            if self.calm > 60 {
                self.ease = 1.;
            }
        } else if self.calm <= 4 {
            self.held = off; // the last steps are still on their way
        } else if (off - self.held).abs() > 0.05 {
            (self.ease, self.calm) = (1., 0); // the world has changed
        } else if off.abs() > 0.1 && self.calm > 300 {
            (self.ease, self.calm) = (0.25, 0); // perhaps there is a way now
        }
        // Leave small differences alone, or it would never come to rest.
        let step = if off.abs() < 0.03 || self.ease < REST { 0. } else { (off * 0.15).clamp(-0.02, 0.02) * self.ease };
        self.tolerance = (self.tolerance * step.exp()).clamp(self.range[0], self.range[1]);
        self.tolerance
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_governor_settles_without_jumps() {
        // Three frames of delay, a load that doubles, then a quiet stretch.
        let mut g = Governor::new(2e6, [0.5, 3.]);
        let mut late = [g.tolerance; 3];
        let mut last = g.tolerance;
        let mut seen = vec![];
        for k in 0..900 {
            let load = match k { 0..300 => 2.4e6, 300..600 => 4.8e6, _ => 3e5 };
            let t = g.update((load * late[0].powf(-0.85)) as u64);
            assert!((t / last).ln().abs() <= 0.02 + 1e-6);
            last = t;
            late = [late[1], late[2], t];
            seen.push(t);
        }
        let there = |t: f32, load: f32| (load * t.powf(-0.85) / 2e6).ln().abs() < 0.04;
        assert!(there(seen[299], 2.4e6) && there(seen[599], 4.8e6), "{} {}", seen[299], seen[599]);
        assert_eq!(seen[298], seen[299]);
        assert_eq!(seen[899], 0.5, "nothing to save: finest");
    }

    #[test]
    fn the_governor_rests_when_nothing_fits() {
        // Around the target the load only knows two values.
        for (low, high) in [(0.93, 1.08), (0.85, 1.2), (0.7, 1.4)] {
            let mut g = Governor::new(1e6, [0.5, 2.]);
            let mut late = [1f32; 3];
            let mut seen = vec![];
            for _ in 0..3600 {
                let load = 1e6 * if late[0] > 1.1 { low } else { high };
                late = [late[1], late[2], g.update(load as u64)];
                seen.push(late[2]);
            }
            // Close enough stays for good. Otherwise a short try now and then.
            let turns = seen[600..].windows(2).filter(|t| (t[0] > 1.1) != (t[1] > 1.1)).count();
            assert!(turns <= if high < 1.1 { 0 } else { 40 }, "{low} {high}: {turns} turns");
            // And it wakes up when the world changes.
            for _ in 0..400 {
                late = [late[1], late[2], g.update((3e6 * late[0].powf(-0.85)) as u64)];
            }
            assert_eq!(late[2], 2.);
        }
        // Shaken for a long time, then a load that can be met. (Found by the
        // closing review: it never moved again.)
        for shake in [1, 2, 3, 5, 100, 1001] {
            for load in [1.8e6, 1.4e6, 0.7e6] {
                let mut g = Governor::new(1e6, [0.5, 2.]);
                for k in 0..shake { g.update(if k % 2 == 0 { 1_080_000 } else { 930_000 }); }
                let mut late = [g.tolerance; 3];
                for _ in 0..900 { late = [late[1], late[2], g.update((load / late[0]) as u64)]; }
                assert!((load / late[2] / 1e6).ln().abs() < 0.04, "{shake} {load}: {}", late[2]);
            }
        }
        for bad in [0., -1., f32::NAN] {
            let mut g = Governor::new(bad, [0.5, 2.]);
            assert_eq!(g.update(1_000_000), 1.);
        }
    }

    fn duo() -> Lens {
        Lens::new(39f32.to_radians(), 1536., 1081., 1081.)
    }

    #[test]
    fn one_pixel_grows_with_distance_and_shrinks_with_resolution() {
        let l = duo();
        // 39° over 1081 rows: 0.655 mm per metre.
        assert!((l.metres_per_pixel(1000.) - 0.6552).abs() < 0.001);
        let fine = Lens::new(39f32.to_radians(), 3072., 2162., 2162.);
        assert!((l.metres_per_pixel(500.) / fine.metres_per_pixel(500.) - 2.).abs() < 1e-3);
        // Upscaling asks for more geometry than the shaded size alone, less
        // than native output would.
        let up = Lens::new(39f32.to_radians(), 1536., 1081., 2007.);
        assert!(up.scale() > l.scale() && up.scale() < l.scale() * 2007. / 1081.);
    }

    #[test]
    fn a_distant_building_only_deserves_the_triangles_it_can_show() {
        let l = duo();
        let near = need(&l, Bounds { distance: 150., radius: 40. }, 0.55, 1.);
        let far = need(&l, Bounds { distance: 6000., radius: 40. }, 0.55, 1.);
        assert!(near.triangles > 50_000. && far.triangles < 200.);
        assert!(far.share < 1e-3 && near.share > 0.1);
        assert!(far.error_m > 3. && near.error_m < 0.1);
        // Standing inside the sphere never divides by zero.
        let inside = need(&l, Bounds { distance: 1., radius: 40. }, 0.55, 1.);
        assert!(inside.share <= 1. && inside.error_m.is_finite());
    }

    #[test]
    fn corners_stretch_little_in_flight_and_a_lot_in_a_wide_lens() {
        let flight = Lens::new(39f32.to_radians(), 1536., 1081., 1081.).corner_stretch();
        assert!((flight - 1.38).abs() < 0.01, "{flight}");
        assert!(Lens::new(100f32.to_radians(), 1536., 1081., 1081.).corner_stretch() > 5.);
    }
    #[test]
    fn low_sun_and_reflections_are_stricter_or_farther_than_the_main_view() {
        let l = duo();
        assert!(shadow_error(&l, 800., 0.1, 1.) < shadow_error(&l, 800., 0.9, 1.));
        assert_eq!(shadow_error(&l, 800., -0.2, 1.), 0.);
        assert_eq!(shadow_error(&l, 800., f32::NAN, 1.), 0.);
        assert!(reflected_error(&l, 500., 700., 1.) > l.metres_per_pixel(500.));
    }

    #[test]
    fn coarsening_waits_and_refining_does_not() {
        let mut h = Hysteresis::default();
        for _ in 0..7 {
            assert_eq!(h.update(3, 8), 0);
        }
        assert_eq!(h.update(3, 8), 1); // one level at a time
        assert_eq!(h.update(0, 8), 0);
    }
}
// Appended to footprint.rs of the private copy.
#[cfg(test)]
mod attack {
    use super::*;
    /// Runs `load(frame, tolerance)` (share of the target) with 3 frames of delay.
    /// Prints: share of late frames off by >10 %, longest run off by >10 % while a
    /// tolerance in range would meet the target, turns, largest step.
    fn fly(name: &str, frames: usize, warm: usize, load: impl Fn(usize, f32) -> f32) -> (usize, usize) {
        let range = [0.5f32, 2.];
        let mut g = Governor::new(1e6, range);
        let mut late = [g.tolerance; 3];
        let (mut run, mut worst, mut at, mut turns, mut bad, mut over) = (0usize, 0usize, 0usize, 0usize, 0usize, 0usize);
        let (mut last, mut dir, mut most) = (g.tolerance, 0f32, 0f32);
        for k in 0..frames {
            let l = load(k, late[0]);
            let t = g.update((l * 1e6) as u64);
            most = most.max((t / last).ln().abs());
            if k >= warm {
                let d = (t / last).ln();
                if d != 0. { if d.signum() != dir && dir != 0. { turns += 1; } dir = d.signum(); }
                let can = load(k, range[1]) <= 1.1 && load(k, range[0]) >= 0.9;
                if l.ln().abs() > 0.1 { bad += 1; }
                if l > 1.1 { over += 1; }
                if l.ln().abs() > 0.1 && can { run += 1; if run > worst { worst = run; at = k; } } else { run = 0; }
            }
            last = t;
            late = [late[1], late[2], t];
        }
        println!("GOV {name:44} off>10% {:5.1}%  over>10% {:5.1}%  longest {worst:5} frames (ends {at})  turns {turns:4}  step {most:.4}  tau {last:.3}", 100. * bad as f32 / (frames - warm) as f32, 100. * over as f32 / (frames - warm) as f32);
        assert!(most <= 0.02 + 1e-6, "{name}: step {most}");
        (worst, turns)
    }
    #[test]
    fn sequences() {
        let e = 0.85f32;
        let cont = move |k: f32, t: f32| k * t.powf(-e);
        // Rest first: a step load around tau 1.1, then the world changes.
        for (lo, hi, after) in [(0.93, 1.08, 1.8), (0.93, 1.08, 1.4), (0.93, 1.08, 0.6), (0.85, 1.2, 1.6), (0.85, 1.2, 0.6)] {
            for wait in [600usize, 700, 777] {
                fly(&format!("rest {lo}/{hi} {wait}, then {after}/tau^e"), wait + 900, wait, move |k, t| if k < wait { if t > 1.1 { lo } else { hi } } else { cont(after, t) });
            }
        }
        // The same after a load that was simply met.
        for (a, b) in [(1.2, 1.9), (1.5, 0.7), (0.7, 1.5)] {
            fly(&format!("met {a}, then {b}"), 1500, 600, move |k, t| cont(if k < 600 { a } else { b }, t));
        }
        // Cuts: two places, each held for a while.
        for half in [30usize, 60, 120, 180, 240, 290, 400] {
            for (a, b) in [(1.5, 0.67), (1.25, 0.8)] {
                fly(&format!("cuts {a}/{b} every {half}"), 6000, 600, move |k, t| cont(if k / half % 2 == 0 { a } else { b }, t));
            }
        }
        // Waves and drift.
        for period in [60f32, 180., 600., 1800., 6000.] {
            fly(&format!("wave 40 % over {period}"), 12000, 600, move |k, t| cont((0.34 * (k as f32 / period * std::f32::consts::TAU).sin()).exp(), t));
        }
        fly("drift 1 -> 1.6 in 20000", 20000, 600, move |k, t| cont(1. + 0.6 * k as f32 / 20000., t));
        fly("drift 1.6 -> 0.7 in 20000", 20000, 600, move |k, t| cont(1.6 - 0.9 * k as f32 / 20000., t));
        // Noise from frame to frame, repeatable.
        let noise = |k: usize, a: f32| { let x = (k as u32).wrapping_mul(2654435761) ^ 0x9e3779b9; let x = (x ^ x >> 15).wrapping_mul(0x85ebca6b); ((x >> 8) as f32 / 16777216. * 2. - 1.) * a };
        for a in [0.04, 0.08, 0.15, 0.3] {
            fly(&format!("noise {a} at 1.3"), 12000, 600, move |k, t| cont(1.3, t) * noise(k, a).exp());
        }
        // Alternating for long, then still.
        for (hi, lo) in [(1.08, 0.93), (1.3, 0.75), (1.05, 0.96)] {
            for n in [101usize, 1000, 5001] {
                for after in [1.8f32, 1.09, 0.6] {
                    fly(&format!("shake {hi}/{lo} {n}, then {after}"), n + 1200, n + 60, move |k, t| if k < n { if k % 2 == 0 { hi } else { lo } } else { cont(after, t) });
                }
            }
        }
        // Slow shake for ever, load that follows tau otherwise.
        // Step loads with a little noise, as in flight.
        for a in [0., 0.02, 0.04, 0.06] {
            for (lo, hi) in [(0.93, 1.08), (0.85, 1.2), (0.7, 1.4)] {
                fly(&format!("jump {lo}/{hi} noise {a}"), 12000, 600, move |k, t| (if t > 1.1 { lo } else { hi }) * noise(k, a).exp());
            }
        }
        // Steep but continuous: a solution always exists.
        for p in [2f32, 3., 4., 6., 12., 24.] {
            fly(&format!("steep tau^-{p}"), 12000, 600, move |_, t| (t / 1.1).powf(-p).clamp(0.2, 5.));
        }
    }
    /// Many random worlds made of holds, ramps and cuts. Every place can be met.
    #[test]
    fn random_worlds() {
        let mut seed = 0x1234_5678_9abc_def1u64;
        let mut dice = move || { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; (seed >> 11) as f32 / (1u64 << 53) as f32 };
        let mut longest = vec![];
        for _ in 0..400 {
            let mut w: Vec<f32> = vec![];
            let mut x = 0f32;
            while w.len() < 6000 {
                let n = 20 + (dice() * 500.) as usize;
                let y = (dice() - 0.5) * 1.0;
                let ramp = dice() < 0.5;
                for k in 0..n { w.push(if ramp { x + (y - x) * k as f32 / n as f32 } else { y }); }
                x = y;
            }
            let mut g = Governor::new(1e6, [0.5, 2.]);
            let mut late = [1f32; 3];
            let (mut run, mut worst) = (0, 0);
            for &w in &w[..6000] {
                let l = w.exp() * late[0].powf(-0.85);
                late = [late[1], late[2], g.update((l * 1e6) as u64)];
                if l.ln().abs() > 0.1 { run += 1; worst = worst.max(run); } else { run = 0; }
            }
            longest.push(worst);
        }
        longest.sort_unstable();
        println!("GOV random worlds: longest time off by >10 %: median {} p90 {} max {}", longest[200], longest[360], longest[399]);
    }
}
