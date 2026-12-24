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
            // waves.wgsl bounds eight carriers by 0.97 * 2.49 m. The
            // sunset gain raises this to 3.334 m. Include rounding margin.
            patches.push(Patch {
                center: (hi + lo) * 0.5,
                extent: (hi - lo) * 0.5 + Vec3::new(0.5, 3.5, 0.5),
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

/// Peek at the first run before encoding reflections. Only the sea pass
/// samples that texture. The same iterator then supplies the main draw
/// ranges, so the skip condition exactly matches what would be drawn.
pub fn visible<'a>(
    patches: &'a [Patch],
    center: Vec3,
    planes: &[Vec4; 4],
    cutoff: f32,
) -> impl Iterator<Item = Range<u32>> + 'a {
    let sides = planes.map(|s| (s, s.truncate().abs()));
    let mut patches = patches.iter().enumerate();
    std::iter::from_fn(move || {
        let mut run: Option<Range<u32>> = None;
        for (i, patch) in patches.by_ref() {
            let pos = (patch.center + center).extend(1.);
            let nearest = (patch.center.abs() - patch.extent).max(Vec3::ZERO);
            let inside = nearest.length_squared() <= cutoff * cutoff
                && sides
                    .iter()
                    .all(|(side, n)| side.dot(pos) >= -n.dot(patch.extent));
            if inside {
                let here = i as u32 * COUNT;
                run.get_or_insert(here..here).end = here + COUNT;
            } else if run.is_some() {
                break;
            }
        }
        run
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn peeking_skips_only_empty_views_and_preserves_separate_runs() {
        let points = [-2., 2., 2., -2., 2., -2., -2., 2.].map(|y| Patch {
            center: Vec3::new(0., y, 0.),
            extent: Vec3::ZERO,
        });
        let mut runs = visible(&points, Vec3::ZERO, &[Vec4::Y; 4], 2.).peekable();
        assert_eq!(runs.peek(), Some(&(COUNT..3 * COUNT)));
        assert_eq!(
            runs.collect::<Vec<_>>(),
            [COUNT..3 * COUNT, 4 * COUNT..5 * COUNT, 7 * COUNT..8 * COUNT]
        );
        let (_, patches) = grid();
        assert!(
            visible(&patches, -Vec3::Y * 151., &[Vec4::Y; 4], f32::INFINITY)
                .peekable()
                .peek()
                .is_none()
        );
    }
    #[test]
    fn same_grid_and_all_view_edges_are_conservative() {
        let (indices, patches) = grid();
        assert!(patches.iter().all(|p| p.extent.y > 0.97 * 2.49 * 1.38));
        let mut cells = vec![false; (N * N) as usize];
        let all = visible(&patches, Vec3::ZERO, &[Vec4::W; 4], f32::INFINITY).collect::<Vec<_>>();
        let limited = visible(&patches, Vec3::ZERO, &[Vec4::W; 4], 4725.)
            .map(|r| r.len())
            .sum::<usize>();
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
        for r in visible(&patches, center, &planes, f32::INFINITY) {
            kept[(r.start / COUNT) as usize..(r.end / COUNT) as usize].fill(true);
        }
        assert!(kept.iter().filter(|x| **x).count() < patches.len() / 2);
        for (i, chunk) in indices.chunks_exact(6).enumerate() {
            let a = chunk[0];
            let b = a + N + 1;
            assert_eq!(chunk, [a, b, a + 1, a + 1, b, b + 1]);
            let k = (a / (N + 1) * N + a % (N + 1)) as usize;
            assert!(!cells[k]);
            cells[k] = true;
            for v in [a, b, a + 1, b + 1] {
                for h in [-3.34, -2.5, 2.5, 3.34] {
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
