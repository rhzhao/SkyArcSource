//! Studio 04 accepted terrain and the Studio 06 layer above it. Unedited posts
//! are inherited without quantization. Keep each re-bake tool independent of the
//! output it is about to replace (regions.sh: original_survey, studio06.sh: accepted04).
use super::relief::NODES;
const FOOTHILLS: &[u8] = include_bytes!("../../../fixtures/world/foothills.bin");
const STUDIO06: &[u8] = include_bytes!("../../../fixtures/world/studio06.bin");
/// 96 x 96 index of 32 x 32 post tiles, 1/8 m biased by 512 m, 65535 inherits.
#[inline]
fn sparse(bytes: &[u8], x: usize, z: usize) -> Option<f64> {
    let get = |k: usize| u16::from_le_bytes([bytes[2 * k], bytes[2 * k + 1]]);
    let tile = get(z / 32 * 96 + x / 32) as usize;
    if tile == 0 {
        return None;
    }
    let h = get(96 * 96 + (tile - 1) * 1024 + z % 32 * 32 + x % 32);
    (h != 65535).then_some(h as f64 * 0.125 - 512.)
}
#[inline]
pub(crate) fn height(i: usize) -> Option<f64> {
    if cfg!(original_survey) {
        return None;
    }
    let (x, z) = (i % NODES, i / NODES);
    // The western continuation includes the last row of the survey.
    const WEST: &[u8; 440 * NODES * 4] = include_bytes!("../../../fixtures/world/west140.f32");
    if !cfg!(accepted04) && x < 440 {
        let at = 4 * (z * 440 + x);
        return Some(f32::from_le_bytes(WEST[at..at + 4].try_into().unwrap()) as f64);
    }
    if x >= 3072 || z >= 3072 {
        return None;
    }
    if !cfg!(accepted04) {
        if let Some(h) = sparse(STUDIO06, x, z) {
            return Some(h);
        }
    }
    sparse(FOOTHILLS, x, z)
}

pub fn alpine(x: f32, z: f32) -> f32 {
    const MASK: &[u8; 769 * 769] = include_bytes!("../../../fixtures/world/alpine.mask");
    let u = (384. + x / 64.).clamp(0., 768.);
    let v = (384. + z / 64.).clamp(0., 768.);
    let i = (u as usize).min(767);
    let j = (v as usize).min(767);
    let row = |k: usize| {
        let a = MASK[k] as f32;
        a + (MASK[k + 1] as f32 - a) * (u - i as f32)
    };
    let k = i + j * 769;
    (row(k) + (row(k + 769) - row(k)) * (v - j as f32)) / 255.
}

/// Local unit tangent, run speed and toe aeration on the 16 m stage grid.
pub fn flow(x: f32, z: f32) -> Option<[f32; 4]> {
    const DATA: &[u8; 472 * 550 * 4] = include_bytes!("../../../fixtures/world/reaches.bin");
    let i = (x as i32 / 16) - 192;
    let j = (z as i32 / 16) + 566;
    if !(0..472).contains(&i) || !(0..550).contains(&j) {
        return None;
    }
    let k = 4 * (i + 472 * j) as usize;
    if DATA[k] == 0 && DATA[k + 1] == 0 {
        return None;
    }
    Some(std::array::from_fn(|c| DATA[k + c] as i8 as f32 / 127.))
}

pub fn routes() -> impl Iterator<Item = impl Iterator<Item = [f32; 2]>> {
    let mut data = include_bytes!("../../../fixtures/world/river-paths.bin").as_slice();
    std::iter::from_fn(move || {
        if data.is_empty() {
            return None;
        }
        let count = u32::from_le_bytes(data[..4].try_into().unwrap()) as usize;
        let (line, next) = data[4..].split_at(count * 8);
        data = next;
        Some(line.chunks_exact(8).map(|p| {
            [
                f32::from_le_bytes(p[..4].try_into().unwrap()),
                f32::from_le_bytes(p[4..].try_into().unwrap()),
            ]
        }))
    })
}
#[cfg(test)]
mod tests {
    use super::*;
    use crate::{relief, water};
    #[test]
    fn western_mainland_matches_the_modern_survey() {
        for (x, z, y) in [
            (-24576., 0., 666.),
            (-21760., 3200., 178.),
            (-21600., 2000., 157.375),
            (-19456., -6016., 116.632454),
        ] {
            assert_eq!(relief::post(x, z), y);
            assert_eq!(relief::surface(x.into(), z.into()), f64::from(y));
        }
    }

    #[test]
    fn lake_surfaces_share_a_level_across_each_basin() {
        // Include off-grid positions so this checks both water triangles.
        for (x, z, a, b, angle, level) in [
            (5632., -5024., 135., 340., 0.0_f64, 681.),
            (7040., -2480., 341., 125., -0.48, 713.),
            (5250., -1870., 305., 173., 0., 350.),
        ] {
            let (s, c) = angle.sin_cos();
            let mut wet = 0;
            for i in -20..=20 {
                for j in -20..=20 {
                    if i * i + j * j > 400 {
                        continue;
                    }
                    let u = i as f64 * a / 20.;
                    let v = j as f64 * b / 20.;
                    let (x, z) = (x + c * u - s * v, z + s * u + c * v);
                    let y = water(x, z);
                    if relief::surface(x, z) < y {
                        assert!((y - level).abs() < 0.001, "{x} {z} {y} vs {level}");
                        wet += 1;
                    }
                }
            }
            assert!(wet > 950);
        }
    }
    #[test]
    fn tributaries_and_outlet() {
        let lines: Vec<_> = routes().map(|q| q.collect::<Vec<_>>()).collect();
        assert_eq!(lines.len(), 3);
        assert_eq!(lines[0].last(), lines[2].first());
        assert_eq!(lines[1].last(), lines[2].first());
        for (i, line) in lines.iter().enumerate() {
            let mut prev = [1264., 1550., 350.][i];
            for &[u, v] in line {
                let (x, z) = (u as f64, v as f64);
                let y = water(x, z);
                assert!(y <= prev + 0.11, "uphill {x} {z} {prev} {y}");
                assert!(relief::surface(x, z) < y, "dry {x} {z}");
                prev = y;
            }
            assert_eq!(prev, [350., 350., 0.][i]);
        }
        for (x, z, y) in [
            (5632., -5024., 681.),
            (7040., -2480., 713.),
            (5280., -1860., 350.),
        ] {
            assert_eq!(water(x, z), y);
            assert!(relief::surface(x, z) < y - 15.);
        }
        for (x, z) in [
            (3392., -5394.),
            (4688., -1072.),
            (6256., -1312.),
            (8000., -2260.),
        ] {
            assert_eq!(water(x, z), 0.);
        }
    }
    fn post_xz(k: usize) -> (f64, f64) {
        (
            (k % NODES * 16) as f64 - 24576.,
            (k / NODES * 16) as f64 - 24576.,
        )
    }
    #[test]
    fn studio06_brush_posts_are_shared_by_display_and_contact() {
        let json = include_str!("../../../fixtures/world/Studio06.json");
        let start = json.find("\"layer\":[").unwrap() + 9;
        let end = start + json[start..].find(']').unwrap();
        let v: Vec<f64> = json[start..end]
            .split(',')
            .map(|s| s.parse().unwrap())
            .collect();
        assert_eq!((v[0], v[3], v.len()), (49002., 23131., 6 + 2 * 23131));
        let grid = relief::grid();
        let mut exact = 0;
        let mut regraded = 0;
        let mut resort = 0;
        for p in v[6..].chunks_exact(2) {
            let k = p[0] as usize;
            let (x, z) = post_xz(k);
            let y = relief::surface(x, z);
            assert_eq!(y as f32, grid[k], "{x} {z}");
            // The region 6-8 inlet is graded around the remaining foundations
            // and streets (tools/terrain/estuary06.py).
            let inlet = (640. ..=1536.).contains(&x) && (-2432. ..=-1008.).contains(&z);
            if (y - p[1]).abs() <= 0.0625 {
                exact += 1;
            } else if (-784.0..=416.0).contains(&x) && (-2336.0..=-1184.0).contains(&z) {
                // Survey 136 regrades only the island's strand and shallow shelf.
                assert_eq!(water(x, z), 0.);
                resort += 1;
            } else if let Some(grade) = crate::kovik::height(x,z) {
                assert_eq!(grade as f32, grid[k]);
                regraded += 1;
            } else if !inlet {
                // Otherwise only river beds and banks over a hidden stage, or
                // the storefront decks blended by relief::node, may differ.
                assert!(
                    water(x, z) > 0. || crate::plan::in_centre(x as f32, z as f32, 40.),
                    "{x} {z} {y} vs {}",
                    p[1]
                );
            }
        }
        assert_eq!(resort, 1495);
        assert!(exact + resort + regraded > 23131 - 600 - 2800, "{exact}");
    }
    #[test]
    fn resort_beaches_grade_continuously_from_the_sea() {
        // Cross sections spaced at the native 16 m survey interval.
        for (x, z, length) in [(-672., -1600., 6), (-624., -1504., 8), (-368., -2048., 5)] {
            let mut prev = relief::surface(x, z);
            assert!(prev < 0.);
            for i in 1..=length {
                let u = x + i as f64 * 16.;
                let y = relief::surface(u, z);
                assert!(y > prev && y - prev <= 1., "{u} {z} {prev} -> {y}");
                assert_eq!(water(u, z), 0.);
                prev = y;
            }
            assert!(prev > 1.5);
        }
    }
    #[test]
    fn eastern_relief_keeps_five_landmarks_and_softens_secondary_crests() {
        for (x, z, expected) in [
            (6832., -4688., 2602.375),
            (6480., -5520., 2429.),
            (7808., -5824., 2253.75),
            (12736., 19520., 1199.125),
            (8976., 17200., 1347.625),
        ] {
            assert_eq!(relief::surface(x, z), expected);
        }
        for (x, z, original) in [(14528., 8000., 2344.34), (6624., -6368., 2550.875)] {
            let y = relief::surface(x, z);
            assert!((0.81 * original..original - 100.).contains(&y));
            let k = (z as i32 / 16 + 1536) as usize * NODES + (x as i32 / 16 + 1536) as usize;
            assert_eq!(relief::grid()[k] as f64, y);
        }
    }
    #[test]
    fn studio06_ridges_massif_below_1000_m_and_open_sea() {
        // Region 10 posts, 32 m apart, and one of its summits.
        let mut top = f64::MIN;
        for i in (-7968..=1520).step_by(32) {
            for j in (10208..=17104).step_by(32) {
                top = top.max(relief::surface(i as f64, j as f64));
            }
        }
        assert!((900. ..1000.).contains(&top), "{top}");
        // Region 9 ridge crest continuing the eastern ranges.
        assert!(relief::surface(7360., 2048.) > 1100.);
        // Region 11 is open water from the north coast to the central bay.
        for (x, z) in [
            (1938., -15182.),
            (2000., -18000.),
            (500., -10200.),
            (0., -12000.),
            (-1500., -17000.),
        ] {
            assert!(relief::surface(x, z) < -60., "{x} {z}");
            assert_eq!((water(x, z), relief::floor(x, z)), (0., 0.));
        }
    }
}
