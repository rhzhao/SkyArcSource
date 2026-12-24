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
        // At rest only `held` and the clock count, and it rests below the target.
        if self.ease >= REST && off.abs() > 0.03 && (off > 0.) != self.above {
            self.above = off > 0.;
            self.ease *= 0.5;
            if self.above {
                self.ease = self.ease.max(REST);
            }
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
        } else if off > 0.03 || (off - self.held).abs() > 0.05 {
            // The world has changed, or it stopped on the wrong side.
            (self.ease, self.calm, self.above) = (1., 0, off > 0.);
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
        // Eight percent too many, and there is a way. (Found by the last
        // review: that much was held for good.)
        let mut g = Governor::new(1e6, [0.5, 2.]);
        for k in 0..6 { g.update(if k % 2 == 0 { 1_080_000 } else { 930_000 }); }
        let mut late = [g.tolerance; 3];
        let from = late[2];
        let load = |t: f32| 1.08e6 * (t / from).powf(-0.85);
        for _ in 0..600 { late = [late[1], late[2], g.update(load(late[0]) as u64)]; }
        assert!(load(late[2]) < 1.04e6, "{}", late[2]);
        for bad in [0., -1., f32::NAN] {
            let mut g = Governor::new(bad, [0.5, 2.]);
            assert_eq!(g.update(1_000_000), 1.);
        }
    }

    /// At rest, then a world that jumps to the other side of the target.
    #[test]
    fn the_governor_does_not_sleep_through_a_cut() {
        for half in [30usize, 60, 120, 240, 290] {
            let mut g = Governor::new(1e6, [0.5, 2.]);
            for k in 0..101 { g.update(if k % 2 == 0 { 1_080_000 } else { 930_000 }); }
            let mut late = [g.tolerance; 3];
            let (mut still, mut most, mut last) = (0, 0, g.tolerance);
            for k in 0..6000 {
                let load = if k / half % 2 == 0 { 1.5e6 } else { 0.67e6 } * late[0].powf(-0.85);
                let t = g.update(load as u64);
                assert!((t / last).ln().abs() <= 0.02 + 1e-6);
                still = if t == last && (load / 1e6f32).ln().abs() > 0.1 { still + 1 } else { 0 };
                most = most.max(still);
                last = t;
                late = [late[1], late[2], t];
            }
            println!("STILL cut every {half}: {most} frames");
            assert!(most <= 310, "cut every {half}: stood still for {most} frames, far off");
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
