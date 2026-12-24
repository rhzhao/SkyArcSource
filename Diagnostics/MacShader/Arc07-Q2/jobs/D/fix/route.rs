//! D/fix page selector, replaces r2/route.rs. No host uses it. Std only.
//! r2 gave zero-normal glass no credit. The city decoder stores a real normal only
//! for 54..=60, so every page read 0. Zero normals now use the triangle's winding.
//! Input: the exact bytes of one upload (24-byte FacadeVertex rows and indices)
//! and the current sun. It takes no page id, place, camera, time or frame.
//!
//! "Has glass" is a weak filter: 21 of the 22 uploads in the 2026-12-22 log hold
//! tag 32. This measures how much of the page area is glass facing away from the
//! sun. F and r2 give the same colour, so a poor choice costs time only.
//!
//! Rebuild `Glass` with every upload, next to the buffers it was read from.
//! Ask `idle_share` again whenever the sun changes. None means draw with F.
use std::collections::BTreeMap;

pub const STRIDE: usize = 24;

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Glass {
    total: f64,
    /// Glass area by packed normal.
    faces: BTreeMap<[i8; 3], f64>,
}

impl Glass {
    pub fn read(vertices: &[u8], indices: &[u8], width: usize) -> Option<Self> {
        if vertices.is_empty() || vertices.len() % STRIDE != 0 { return None; }
        if !matches!(width, 2 | 4) || indices.is_empty() || indices.len() % (3 * width) != 0 { return None; }
        let row = |b: &[u8]| {
            let i = b.iter().rev().fold(0usize, |a, &x| a << 8 | usize::from(x));
            vertices.get(i.checked_mul(STRIDE)?..)?.get(..STRIDE)
        };
        let point = |r: &[u8]| [0, 4, 8].map(|k| f64::from(f32::from_le_bytes([r[k], r[k + 1], r[k + 2], r[k + 3]])));
        let mut out = Self::default();
        for t in indices.chunks_exact(3 * width) {
            let (a, b, c) = (row(&t[..width])?, row(&t[width..2 * width])?, row(&t[2 * width..])?);
            let tag = a[15];
            if tag >= 68 || b[15] != tag || c[15] != tag { return None; }
            let (p, q, r) = (point(a), point(b), point(c));
            let (u, v) = ([0, 1, 2].map(|k| q[k] - p[k]), [0, 1, 2].map(|k| r[k] - p[k]));
            let x = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
            let area = 0.5 * (x[0] * x[0] + x[1] * x[1] + x[2] * x[2]).sqrt();
            if !area.is_finite() { return None; }
            out.total += area;
            // The shader turns zero normals towards the viewer. Outer walls are seen from their
            // wound side (most, not all), which is enough to choose a page and never affects colour.
            // 59 is two-sided and earns no credit.
            let mut n = [a[12] as i8, a[13] as i8, a[14] as i8];
            if n == [0; 3] && area > 0. { n = x.map(|k| (k / (2. * area) * 127.).round() as i8); }
            if matches!(tag, 32 | 37 | 63) && area > 0. { *out.faces.entry(n).or_default() += area; }
        }
        (out.total > 0.).then_some(out)
    }

    /// Share of the page area that is glass facing away from `sun`, 0 to 1.
    pub fn idle_share(&self, sun: [f32; 3]) -> f64 {
        let dark = |n: &[i8; 3]| (0..3).map(|k| f64::from(n[k]) * f64::from(sun[k])).sum::<f64>() < 0.;
        self.faces.iter().filter(|(n, _)| dark(n)).map(|(_, a)| a).sum::<f64>() / self.total
    }
}

/// `least` must be calibrated with null and variant timings. It is a share of page area, which
/// in the 2026-12-22 pool ran three to four times below the visible share on glass-rich pages, so cost per
/// pixel / saving per skipped pixel is not a usable value as it stands. There is no default.
pub fn choose(glass: Option<&Glass>, sun: [f32; 3], least: f64) -> bool {
    least.is_finite() && least >= 0. && glass.is_some_and(|g| g.idle_share(sun) > least)
}

#[cfg(test)]
mod tests {
    use super::*;
    /// One right triangle per entry: tag, packed normal, leg length.
    fn page(t: &[(u8, [i8; 3], f32)]) -> (Vec<u8>, Vec<u8>) {
        let mut v = vec![];
        for &(tag, n, leg) in t {
            for p in [[0., 0., 0.], [leg, 0., 0.], [0., leg, 0.]] {
                for x in p { v.extend_from_slice(&f32::to_le_bytes(x)); }
                v.extend(n.map(|x| x as u8));
                v.push(tag);
                v.extend([0; 8]);
            }
        }
        (v, (0..t.len() as u32 * 3).flat_map(u32::to_le_bytes).collect())
    }
    const E: [i8; 3] = [127, 0, 0];
    const W: [i8; 3] = [-127, 0, 0];
    const SUN: [f32; 3] = [0.8, 0.6, 0.];

    #[test]
    fn share_is_area_and_follows_the_sun() {
        let (v, i) = page(&[(0, E, 2.), (32, W, 2.), (37, E, 2.), (63, W, 2.)]);
        let g = Glass::read(&v, &i, 4).unwrap();
        assert!((g.idle_share(SUN) - 0.5).abs() < 1e-12);
        assert!((g.idle_share([-0.8, 0.6, 0.]) - 0.25).abs() < 1e-12);
        let (v, i) = page(&[(0, E, 3.), (32, W, 1.)]);
        assert!((Glass::read(&v, &i, 4).unwrap().idle_share(SUN) - 0.1).abs() < 1e-12);
    }
    #[test]
    fn flat_normals_use_the_winding() {
        // page() winds its triangles towards +z.
        let (v, i) = page(&[(32, [0; 3], 1.), (0, [0; 3], 1.)]);
        let g = Glass::read(&v, &i, 4).unwrap();
        assert!((g.idle_share([0., 0.6, -0.8]) - 0.5).abs() < 1e-12);
        assert_eq!(g.idle_share([0., 0.6, 0.8]), 0.);
        let turned: Vec<u8> = [0u32, 2, 1, 3, 4, 5].iter().flat_map(|k| k.to_le_bytes()).collect();
        assert!((Glass::read(&v, &turned, 4).unwrap().idle_share([0., 0.6, 0.8]) - 0.5).abs() < 1e-12);
    }
    #[test]
    fn walls_two_sided_and_empty_triangles_earn_nothing() {
        let (v, i) = page(&[(33, W, 1.), (40, W, 1.), (59, W, 1.), (32, [0; 3], 0.)]);
        assert_eq!(Glass::read(&v, &i, 4).unwrap().idle_share(SUN), 0.);
    }
    #[test]
    fn edit_and_undo_follow_the_bytes() {
        let (old, i) = page(&[(32, W, 1.), (0, E, 1.)]);
        let (new, _) = page(&[(40, W, 1.), (0, E, 1.)]);
        let g = Glass::read(&old, &i, 4);
        assert!(choose(g.as_ref(), SUN, 0.2));
        assert!(!choose(Glass::read(&new, &i, 4).as_ref(), SUN, 0.2));
        assert_eq!(Glass::read(&old, &i, 4), g);
    }
    #[test]
    fn both_index_widths_agree() {
        let (v, i) = page(&[(32, W, 1.), (0, E, 1.)]);
        let short: Vec<u8> = (0..6u16).flat_map(u16::to_le_bytes).collect();
        assert_eq!(Glass::read(&v, &short, 2), Glass::read(&v, &i, 4));
    }
    #[test]
    fn unknown_uploads_are_f() {
        let (v, i) = page(&[(32, W, 1.), (0, E, 1.)]);
        assert!(Glass::read(&[], &i, 4).is_none() && Glass::read(&v[1..], &i, 4).is_none());
        assert!(Glass::read(&v, &[], 4).is_none() && Glass::read(&v, &i[1..], 4).is_none() && Glass::read(&v, &i, 3).is_none());
        let mut far = i.clone();
        far[0..4].fill(255);
        assert!(Glass::read(&v, &far, 4).is_none());
        for (at, tag) in [(15, 0), (15, 68), (15, 255)] {
            let mut bad = v.clone();
            bad[at] = tag;
            assert!(Glass::read(&bad, &i, 4).is_none());
        }
        assert!(!choose(None, SUN, 0.) && !choose(Glass::read(&v, &i, 4).as_ref(), SUN, f64::NAN));
    }
}
