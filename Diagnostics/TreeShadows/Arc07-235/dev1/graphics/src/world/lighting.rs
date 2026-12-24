//! Ground masks for the fixed sun positions. Terrain and the plane do
//! not move relative to the survey when the eye rotates. Compute once
//! per vertex, reusing the exact triangular sampling rule from common.wgsl.
use super::NODES;
#[cfg(test)]
use super::SPAN;
use glam::Vec3;
/// Build157 per-period look table (sun vectors, late-light switches, mirror fades).
pub(crate) mod period;
pub(crate) mod horizon;
const RADIUS: f32 = (NODES / 2) as f32;

pub fn light(day: bool) -> Vec3 {
    Vec3::from_array(if day { period::DAY_SUN } else { period::LOW_SUN }).normalize()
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
    // Also applies to coastal spray. A below-horizon direction describes
    // the sky only and must never be marched into the ground.
    if sun.y <= 0. { return 0.; }
    let h = heights();
    let mut t = 5.;
    let mut occ = 0f32;
    for _ in 0..36 {
        let v = p + sun * t;
        if v.y > 4150. || v.x.abs().max(v.z.abs()) > super::SPAN {
            break;
        }
        let slope = (sample(h, v.x, v.z) - v.y - 0.85) / (0.74 + 0.0075 * t);
        occ = occ.max(0.5 + 0.5 * slope);
        if occ >= 1. {
            return 1.;
        }
        t = 1.24 * t + 4.;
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
    Sunset,
    Night,
}
impl Bake {
    pub fn needs(self, day: bool) -> bool {
        self == Self::Survey || self == Self::Sun(day) || (self == Self::Sunset && !day)
    }
    // Sunset reuses the low-sun channel in its own renderer. The same
    // vector drives terrain, skyline bounds, canopy bins and visible sun.
    pub fn direction(self, day: bool) -> Vec3 {
        if self == Self::Sunset && !day {
            Vec3::from_array(period::SUNSET_SUN).normalize()
        } else {
            light(day)
        }
    }
    pub fn mask(self, p: Vec3) -> [f32; 4] {
        let channel = |day| if self.needs(day) { eclipse(p, self.direction(day)) } else { 0. };
        [channel(true), channel(false), 0., 0.]
    }
}
// Every second 16 m post belongs to the coarse 32 m survey. Reject
// intermediate seam vertices and the visual continuation outside the map.
#[cfg(test)]
pub(crate) const RIDGE_SIDE: usize = (NODES - 1) / 2 + 1;
#[cfg(test)]
pub(crate) fn reflected_ridges(vertices: &[super::Vertex]) -> Vec<u8> {
    let mut data = vec![0; RIDGE_SIDE * RIDGE_SIDE];
    for v in vertices {
        let [x, _, z] = v.p;
        let col = x as i32 + super::SPAN as i32;
        let row = z as i32 + super::SPAN as i32;
        if col < 0 || row < 0 || (col | row) & 31 != 0 {
            continue;
        }
        let (u, w) = (col as usize / 32, row as usize / 32);
        if u < RIDGE_SIDE && w < RIDGE_SIDE {
            data[w * RIDGE_SIDE + u] = (v.paint[1] * 255.).round() as u8;
        }
    }
    data
}

#[test]
fn reflection_mask_matches_survey_and_rejects_seam_vertices() {
    let vertex = |x, z, shadow| super::Vertex {
        p: [x, 800., z],
        paint: [0., shadow, 0., 0.],
        n: [0., 1., 0.],
        part: 0.,
    };
    let mask = reflected_ridges(&[
        vertex(-super::SPAN, -super::SPAN, 1.),
        vertex(-super::SPAN + 16., -super::SPAN, 0.),
        vertex(-super::SPAN - 32., -super::SPAN, 0.),
        vertex(super::SPAN, super::SPAN, 0.5),
        vertex(-32., 64., 0.75),
    ]);
    assert_eq!(mask[0], 255);
    assert_eq!(mask[mask.len() - 1], 128);
    let center = RIDGE_SIDE / 2;
    assert_eq!(mask[(center + 2) * RIDGE_SIDE + center - 1], 191);
    assert_eq!(mask.iter().filter(|&&v| v != 0).count(), 3);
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

/// Baked scalar cover, never directional illumination. Both shaders sample the
/// same world texels. The descriptor list and map revision are in OUT_DIR.
pub(crate) const CLOUD_SIDE: u32 = 3072;
pub(crate) const CLOUDS: &[u8; CLOUD_SIDE as usize * CLOUD_SIDE as usize * 2] =
    include_bytes!(concat!(env!("OUT_DIR"), "/twilight.rg8"));
#[test]
fn sky_catalog_and_shader_agree() {
    let table = include_str!(concat!(env!("OUT_DIR"), "/twilight.csv"));
    let mut seen = std::collections::HashSet::new();
    let mut counts = [0; 2];
    for row in table.lines().skip(1) {
        let cell: Vec<_> = row.split(',').collect();
        let high = cell[3] == "1";
        assert_eq!(cell[2], "2");
        assert!(seen.insert(cell[4]));
        assert_eq!(cell[6], if high {"8500"} else {"3000"});
        counts[usize::from(!high)]+=1;
    }
    assert!(counts.iter().all(|&n| n > 200));
    for channel in 0..2 {
        let n = CLOUDS.iter().skip(channel).step_by(2).filter(|v| **v>0).count();
        assert!((10000..3000000).contains(&n));
    }
    assert!(include_str!("../../shaders/common.wgsl").contains("w/245760."));
}
