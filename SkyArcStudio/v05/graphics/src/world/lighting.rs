//! Ground masks for the two fixed sun positions. Terrain and the plane do
//! not move relative to the survey when the eye rotates. Compute once
//! per vertex, reusing the exact triangular sampling rule from common.wgsl.
use super::NODES;
#[cfg(test)]
use super::SPAN;
use glam::Vec3;
const RADIUS: f32 = (NODES / 2) as f32;

pub fn light(day: bool) -> Vec3 {
    if day {
        Vec3::new(0.63, 0.92, 0.42)
    } else {
        Vec3::new(-0.46, 0.162, -1.)
    }
    .normalize()
}

pub fn heights() -> &'static [f32] {
    sky_world::relief::grid()
}

fn sample(h: &[f32], x: f32, z: f32) -> f32 {
    let u = (x * (1. / 16.) + RADIUS).clamp(0., (NODES - 1) as f32 - 0.001);
    let v = (z * (1. / 16.) + RADIUS).clamp(0., (NODES - 1) as f32 - 0.001);
    let i = (v as usize) * NODES + u as usize;
    let (a, b, c, d) = (h[i], h[i + 1], h[i + NODES], h[i + NODES + 1]);
    let (dx, dz) = (u.fract(), v.fract());
    if dx + dz > 1. {
        d + (c - d) * (1. - dx) + (b - d) * (1. - dz)
    } else {
        a + (b - a) * dx + (c - a) * dz
    }
}

pub fn eclipse(p: Vec3, sun: Vec3) -> f32 {
    let h = heights();
    let mut t = 16.;
    let mut occ = 0f32;
    for _ in 0..20 {
        let v = p + sun * t;
        if v.y > 4150. || v.x.abs().max(v.z.abs()) > super::SPAN {
            break;
        }
        let slope = (sample(h, v.x, v.z) - v.y - 1.55) / (1.6 + 0.013 * t);
        occ = occ.max(0.5 + 0.5 * slope);
        if occ >= 1. {
            return 1.;
        }
        t = 1.37 * t + 6.;
    }
    occ * occ * (3. - 2. * occ)
}
// Immutable per renderer, including all background tile jobs. Only the
// offline comparison renderer and editor need both channels in one survey.
#[derive(Clone, Copy, Default, Debug, PartialEq, Eq)]
pub(crate) enum Bake {
    #[default]
    Survey,
    Sun(bool),
    Night,
}
impl Bake {
    pub fn needs(self, day: bool) -> bool {
        self == Self::Survey || self == Self::Sun(day)
    }
    pub fn mask(self, p: Vec3) -> [f32; 4] {
        let channel = |day| if self.needs(day) { eclipse(p, light(day)) } else { 0. };
        [channel(true), channel(false), 0., 0.]
    }
}
#[test]
fn single_period_has_no_other_horizon() {
    let p = Vec3::new(200., -500., 100.);
    assert_eq!(Bake::Night.mask(p), [0.;4]);
    assert_eq!(Bake::Sun(true).mask(p), [1.,0.,0.,0.]);
    assert_eq!(Bake::Sun(false).mask(p), [0.,1.,0.,0.]);
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn baked_masks_keep_the_survey_and_both_suns() {
        let h = heights();
        let mut changes = 0;
        for i in (0..NODES - 1).step_by(15) {
            for j in (0..NODES - 1).step_by(15) {
                let p = Vec3::new(
                    i as f32 * 16. - SPAN,
                    h[j * NODES + i],
                    j as f32 * 16. - SPAN,
                );
                assert_eq!(sample(h, p.x, p.z), p.y);
                let m = Bake::Survey.mask(p);
                assert!(m.into_iter().all(|x| (0.0..=1.).contains(&x)));
                changes += usize::from((m[0] - m[1]).abs() > 0.01);
            }
        }
        assert!(changes > 10);
    }
}
