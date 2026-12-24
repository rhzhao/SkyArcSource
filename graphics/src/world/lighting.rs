//! Ground masks for the two fixed sun positions. Terrain and the plane do
//! not move relative to the survey when the eye rotates. Compute once
//! per vertex, reusing the exact triangular sampling rule from common.wgsl.
use glam::Vec3;
use std::sync::OnceLock;

pub fn light(day: bool) -> Vec3 {
    if day {
        Vec3::new(0.63, 0.92, 0.42)
    } else {
        Vec3::new(-0.46, 0.162, -1.)
    }
    .normalize()
}

pub fn heights() -> &'static [f32] {
    static GRID: OnceLock<Vec<f32>> = OnceLock::new();
    GRID.get_or_init(|| {
        (0..1025 * 1025)
            .map(|q| {
                super::bed(
                    (q % 1025) as f32 * 32. - 16384.,
                    (q / 1025) as f32 * 32. - 16384.,
                )
            })
            .collect()
    })
}

fn sample(h: &[f32], x: f32, z: f32) -> f32 {
    let u = (x * (1. / 32.) + 512.).clamp(0., 1023.999);
    let v = (z * (1. / 32.) + 512.).clamp(0., 1023.999);
    let i = (v as usize) * 1025 + u as usize;
    let (a, b, c, d) = (h[i], h[i + 1], h[i + 1025], h[i + 1026]);
    let (dx, dz) = (u.fract(), v.fract());
    if dx + dz > 1. {
        d + (c - d) * (1. - dx) + (b - d) * (1. - dz)
    } else {
        a + (b - a) * dx + (c - a) * dz
    }
}

pub(super) fn mask(p: Vec3) -> [f32; 4] {
    let h = heights();
    let ray = |sun: Vec3| {
        let mut t = 46.;
        let mut occ = 0f32;
        for _ in 0..9 {
            let v = p + sun * t;
            let slope = (sample(h, v.x, v.z) - v.y - 1.2) / t;
            occ = occ.max((slope + 0.025) / 0.08);
            if occ >= 1. {
                return 1.;
            }
            t *= 1.745;
        }
        occ * occ * (3. - 2. * occ)
    };
    [ray(light(true)), ray(light(false)), 0., 0.]
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn baked_masks_keep_the_survey_and_both_suns() {
        let h = heights();
        let mut changes = 0;
        for i in (0..1024).step_by(15) {
            for j in (0..1024).step_by(15) {
                let p = Vec3::new(
                    i as f32 * 32. - 16384.,
                    h[j * 1025 + i],
                    j as f32 * 32. - 16384.,
                );
                assert_eq!(sample(h, p.x, p.z), p.y);
                let m = mask(p);
                assert!(m.into_iter().all(|x| (0.0..=1.).contains(&x)));
                changes += usize::from((m[0] - m[1]).abs() > 0.01);
            }
        }
        assert!(changes > 10);
    }
}
