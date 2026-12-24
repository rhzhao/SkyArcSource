//! B/r1 page selector for the FB facade shader. Std only, no GPU, no page id,
//! no place name, camera, time or frame input. Feed it the bytes that were
//! actually uploaded: 24-byte FacadeVertex rows and the index buffer.
//!
//! Model. A SIMD group is 32 fragments = 8 quads. Quads are filled in index
//! order. In F every material family owns its own light and fog call, so one
//! mixed group executes several. FB executes one light and one fog call.
//! `clean` counts calls saved between families that keep nothing across the
//! light call. `held` counts the remaining savings: those that need material 33
//! or 54..58, whose finishing terms still read values after the light call.
//! FB is selected only when clean > held at every spacing and is not trivial.
//! The packing order is a model, not documented hardware behaviour. The choice
//! affects speed only: F and FB implement the same material rules.

pub const STRIDE: usize = 24;
pub const SPACING_M: [f64; 3] = [0.5, 1.0, 2.0];
const QUADS: u64 = 8;
/// clean savings must also exceed this share of F's light and fog calls.
pub const FLOOR: f64 = 0.05;

/// (light site in F, fog site in F, keeps values across the light call)
fn family(m: i8) -> Option<(u16, u16, bool)> {
    const T: (u16, u16, bool) = (1, 1, false); // shared landscape tail
    Some(match m {
        47 | 53 => (0, 2, false),
        49 => (0, 4, false),
        51 => (0, 8, false),
        52 => (0, 16, false),
        33 => (2, 32, true),
        34 | 35 => (2, 32, false),
        38..=45 | 64 => (4, 64, false),
        60 => (8, 128, false),
        54..=58 => (16, 128, true),
        59 => (0, 128, false),
        32 | 37 | 63 => (0, 256, false),
        // 1..=5 depends on the interpolated normal. Vertical is the usual case.
        1..=5 | 31 => (0, 512, false),
        0..=67 => T,
        _ => return None,
    })
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Calls {
    pub groups: u64,
    /// light + fog executions, counted once per family present in a group
    pub f: u64,
    pub fb: u64,
    pub clean: u64,
    pub held: u64,
}
impl Calls {
    fn add(&mut self, all: (u16, u16), still: (u16, u16), n: u64) {
        let saved = |(l, g): (u16, u16)| {
            u64::from(l.count_ones().saturating_sub(1) + g.count_ones().saturating_sub(1))
        };
        let (a, c) = (saved(all), saved(still));
        self.groups += n;
        self.f += n * u64::from(all.0.count_ones() + all.1.count_ones());
        self.fb += n * u64::from(u32::from(all.0 != 0) + u32::from(all.1 != 0));
        self.clean += n * c;
        self.held += n * (a - c);
    }
    pub fn takes_fb(&self) -> bool {
        self.clean > self.held && self.clean as f64 >= FLOOR * self.f as f64
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Decision {
    pub fb: bool,
    pub calls: [Calls; 3],
}

/// None means the upload is not understood. The caller must then draw with F.
pub fn select(vertices: &[u8], indices: &[u32]) -> Option<Decision> {
    if vertices.is_empty() || vertices.len() % STRIDE != 0 { return None; }
    if indices.is_empty() || indices.len() % 3 != 0 { return None; }
    let row = |i: u32| {
        let at = (i as usize).checked_mul(STRIDE)?;
        let v = vertices.get(at..at + STRIDE)?;
        let f = |k: usize| f64::from(f32::from_le_bytes(v[k..k + 4].try_into().unwrap()));
        let p = [f(0), f(4), f(8)];
        p.iter().all(|x| x.is_finite()).then_some((p, v[15] as i8))
    };
    let mut calls = [Calls::default(); 3];
    let mut fill = [0u64; 3];
    let mut all = [(0u16, 0u16); 3];
    let mut still = [(0u16, 0u16); 3];
    for t in indices.chunks_exact(3) {
        let (a, b, c) = (row(t[0])?, row(t[1])?, row(t[2])?);
        if a.1 != b.1 || a.1 != c.1 { return None; }
        let (l, g, keeps) = family(a.1)?;
        let (own, calm) = ((l, g), if keeps { (0, 0) } else { (l, g) });
        let e = |q: [f64; 3]| [q[0] - a.0[0], q[1] - a.0[1], q[2] - a.0[2]];
        let (u, v) = (e(b.0), e(c.0));
        let n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
        let area = 0.5 * (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
        for k in 0..3 {
            let mut left = (area / (4.0 * SPACING_M[k] * SPACING_M[k])).round().max(1.0) as u64;
            while left > 0 {
                if fill[k] == 0 && left >= QUADS {
                    calls[k].add(own, calm, left / QUADS);
                    left %= QUADS;
                    continue;
                }
                let n = left.min(QUADS - fill[k]);
                all[k] = (all[k].0 | own.0, all[k].1 | own.1);
                still[k] = (still[k].0 | calm.0, still[k].1 | calm.1);
                fill[k] += n;
                left -= n;
                if fill[k] == QUADS {
                    calls[k].add(all[k], still[k], 1);
                    (fill[k], all[k], still[k]) = (0, (0, 0), (0, 0));
                }
            }
        }
    }
    for k in 0..3 {
        if fill[k] > 0 { calls[k].add(all[k], still[k], 1); }
    }
    Some(Decision { fb: calls.iter().all(Calls::takes_fb), calls })
}

/// Same rule for a 16-bit index upload.
pub fn select16(vertices: &[u8], indices: &[u16]) -> Option<Decision> {
    select(vertices, &indices.iter().map(|&i| u32::from(i)).collect::<Vec<_>>())
}

#[cfg(test)]
mod tests {
    use super::*;
    /// Separate right triangles with the given material and area.
    fn mesh(parts: &[(i8, f32)]) -> (Vec<u8>, Vec<u32>) {
        let (mut v, mut i) = (vec![], vec![]);
        for (k, &(m, area)) in parts.iter().enumerate() {
            for p in [[0., 0., 0.], [2.0 * area, 0., 0.], [0., 1., 0.]] {
                let mut r = [0u8; STRIDE];
                for j in 0..3 { r[4 * j..4 * j + 4].copy_from_slice(&f32::to_le_bytes(p[j])); }
                r[15] = m as u8;
                v.extend(r);
            }
            i.extend([3 * k as u32, 3 * k as u32 + 1, 3 * k as u32 + 2]);
        }
        (v, i)
    }
    fn run(parts: &[(i8, f32)]) -> Decision { let (v, i) = mesh(parts); select(&v, &i).unwrap() }
    fn alt(a: i8, b: i8) -> Vec<(i8, f32)> { (0..800).map(|k| (if k % 2 == 0 { a } else { b }, 0.1)).collect() }

    #[test] fn wall_and_plain_select_fb() {
        let d = run(&alt(0, 40));
        assert!(d.fb && d.calls[0] == Calls { groups: 100, f: 400, fb: 200, clean: 200, held: 0 });
    }
    #[test] fn metal_or_panes_keep_f() {
        for m in [33, 54, 58] { let d = run(&alt(0, m)); assert!(!d.fb && d.calls[1].held == 200 && d.calls[1].clean == 0); }
    }
    #[test] fn pure_material_keeps_f() { for m in 0..=67 { assert!(!run(&alt(m, m)).fb, "{m}"); } }
    #[test] fn same_site_is_no_saving() { let d = run(&alt(0, 48)); assert_eq!((d.calls[0].clean, d.fb), (0, false)); }
    #[test] fn large_faces_dilute_mixing() {
        let p: Vec<_> = (0..800).map(|k| (if k % 2 == 0 { 0 } else { 40 }, 9000.)).collect();
        assert!(!run(&p).fb);
    }
    #[test] fn curtain_shares_fog_site_with_panes() { let d = run(&alt(59, 57)); assert_eq!(d.calls[0].f, 200); }
    #[test] fn every_call_is_accounted() {
        let p: Vec<_> = (0..5000).map(|k| ((k * 37 % 68) as i8, 0.05 + (k % 91) as f32)).collect();
        for c in run(&p).calls { assert_eq!(c.f - c.fb, c.clean + c.held); }
    }
    #[test] fn material_edit_changes_choice() {
        let mut p = alt(0, 40);
        assert!(run(&p).fb);
        p.iter_mut().filter(|x| x.0 == 40).for_each(|x| x.0 = 33);
        assert!(!run(&p).fb);
    }
    #[test] fn width16_matches() {
        let (v, i) = mesh(&alt(0, 40));
        assert_eq!(select(&v, &i), select16(&v, &i.iter().map(|&x| x as u16).collect::<Vec<_>>()));
    }
    #[test] fn bad_uploads_fall_back() {
        let (v, i) = mesh(&alt(0, 40));
        assert!(select(&[], &i).is_none() && select(&v, &[]).is_none());
        assert!(select(&v[1..], &i).is_none() && select(&v, &i[1..]).is_none());
        assert!(select(&v, &[0, 1, u32::MAX]).is_none());
        let mut w = v.clone(); w[15] = 33; assert!(select(&w, &i).is_none()); // mixed triangle
        for m in [68u8, 0xff] { let mut w = v.clone(); for k in 0..3 { w[24 * k + 15] = m; } assert!(select(&w, &i).is_none()); }
        let mut w = v; w[..4].copy_from_slice(&f32::NAN.to_le_bytes()); assert!(select(&w, &i).is_none());
    }
}
