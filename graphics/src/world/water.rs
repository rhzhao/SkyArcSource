//! Same 384² ocean cells as sea_vs. Index entire rows of small patches so
//! adjacent visible patches can share a draw, including across row boundaries.
use glam::{Vec3, Vec4};
use std::ops::Range;
const N: u32 = 384;
const BLOCK: u32 = 24;
const COUNT: u32 = BLOCK * BLOCK * 6;

pub struct Patch {
    center: Vec3,
    extent: Vec3,
}

fn offset(i: u32) -> f32 {
    // See scene.wgsl::grid_axis. This curve is monotone on [-1,1].
    let x = i as f32 / 192. - 1.;
    x * (65. + x * x * (850. + x * x * x * x * 35000.))
}

pub fn grid() -> (Vec<u32>, Vec<Patch>) {
    let mut indices = Vec::with_capacity((N * N * 6) as usize);
    let mut patches = Vec::new();
    for j in (0..N).step_by(BLOCK as usize) {
        for i in (0..N).step_by(BLOCK as usize) {
            let lo = Vec3::new(offset(i), 0., offset(j));
            let hi = Vec3::new(offset(i + BLOCK), 0., offset(j + BLOCK));
            // Bound all eight carriers (sum A = 0.97 m, peak factor 2.49),
            // the shore fade and rounding in shader-side position arithmetic.
            patches.push(Patch {
                center: (hi + lo) * 0.5,
                extent: (hi - lo) * 0.5 + Vec3::new(0.5, 3., 0.5),
            });
            for z in j..j + BLOCK {
                for x in i..i + BLOCK {
                    let a = z * (N + 1) + x;
                    let b = a + N + 1;
                    indices.extend([a, b, a + 1, a + 1, b, b + 1]);
                }
            }
        }
    }
    (indices, patches)
}

pub fn visible(
    patches: &[Patch],
    center: Vec3,
    planes: &[Vec4; 4],
    cutoff: f32,
    mut draw: impl FnMut(Range<u32>),
) {
    let sides = planes.map(|s| (s, s.truncate().abs()));
    let mut start = None;
    for (i, patch) in patches.iter().enumerate() {
        let pos = (patch.center + center).extend(1.);
        let nearest = (patch.center.abs() - patch.extent).max(Vec3::ZERO);
        let inside = nearest.length_squared() <= cutoff * cutoff
            && sides
                .iter()
                .all(|(side, n)| side.dot(pos) >= -n.dot(patch.extent));
        let here = i as u32 * COUNT;
        if inside {
            start.get_or_insert(here);
        } else if let Some(begin) = start.take() {
            draw(begin..here);
        }
    }
    if let Some(begin) = start {
        draw(begin..patches.len() as u32 * COUNT);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn same_grid_and_all_view_edges_are_conservative() {
        let (indices, patches) = grid();
        let mut cells = vec![false; (N * N) as usize];
        let mut all = Vec::new();
        visible(&patches, Vec3::ZERO, &[Vec4::W; 4], f32::INFINITY, |r| {
            all.push(r)
        });
        let mut limited = 0;
        visible(&patches, Vec3::ZERO, &[Vec4::W; 4], 4725., |r| {
            limited += r.len()
        });
        assert!(limited > 0 && limited < indices.len());
        assert_eq!(all.len(), 1);
        assert_eq!(all[0], 0..N * N * 6);
        let mut kept = vec![false; patches.len()];
        let planes = [
            Vec4::new(1., 0., -0.57, 0.),
            Vec4::new(-1., 0., -0.8, 0.),
            Vec4::new(0., 1., -0.61, 0.),
            Vec4::new(0., -1., -0.35, 0.),
        ];
        let center = Vec3::new(2.3, -6., -1.);
        visible(&patches, center, &planes, f32::INFINITY, |r| {
            kept[(r.start / COUNT) as usize..(r.end / COUNT) as usize].fill(true)
        });
        assert!(kept.iter().filter(|x| **x).count() < patches.len() / 2);
        for (i, chunk) in indices.chunks_exact(6).enumerate() {
            let a = chunk[0];
            let b = a + N + 1;
            assert_eq!(chunk, [a, b, a + 1, a + 1, b, b + 1]);
            let k = (a / (N + 1) * N + a % (N + 1)) as usize;
            assert!(!cells[k]);
            cells[k] = true;
            for v in [a, b, a + 1, b + 1] {
                for h in [-2.5, 2.5] {
                    let p = (Vec3::new(offset(v % (N + 1)), h, offset(v / (N + 1))) + center)
                        .extend(1.);
                    if planes.iter().all(|s| s.dot(p) >= 0.) {
                        assert!(kept[i / (BLOCK * BLOCK) as usize]);
                    }
                }
            }
        }
        assert!(cells.iter().all(|x| *x));
    }
}
