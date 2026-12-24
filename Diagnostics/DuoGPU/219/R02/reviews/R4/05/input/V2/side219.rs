//! Current-frame side test shared only by the two independent CPU monitors.
const WORLD: f32 = 32768.;
pub(super) fn view_ok(vp: &[f32; 16], origin: &[f32; 4]) -> bool {
    let norm = |r: usize| (0..3).map(|i| vp[i * 4 + r].powi(2)).sum::<f32>();
    origin[3] == 0.
        && origin.iter().all(|x| x.abs() <= WORLD)
        && vp.iter().all(|x| x.abs() <= 65536.)
        && [vp[2], vp[6], vp[10]] == [0.; 3]
        && (0.01..=16.).contains(&vp[14])
        && (0.99..=1.01).contains(&norm(3))
        && [0, 1]
            .into_iter()
            .all(|r| (0.001..=4096.).contains(&norm(r)))
}

// CPU-only independent verification of the V1 four-side criterion. Require
// *all eight* corners to be safely in front of near, and all to be outside
// one common side. Never classify by depth alone.
pub(super) fn outside(vp: &[f32; 16], origin: &[f32; 4], b: &[f32; 6]) -> bool {
    let m = vp.map(f64::from);
    let o = origin.map(f64::from);
    let err: [f64; 4] = std::array::from_fn(|r| {
        32. * f64::from(f32::EPSILON)
            * (m[12 + r].abs()
                + (0..3)
                    .map(|i| m[i * 4 + r].abs() * (f64::from(WORLD) + o[i].abs()))
                    .sum::<f64>())
    });
    let mut sides = [true; 4];
    for k in 0..8 {
        let c: [f64; 4] = std::array::from_fn(|r| {
            m[12 + r]
                + (0..3)
                    .map(|i: usize| m[i * 4 + r] * (f64::from(b[i + 3 * ((k >> i) & 1)]) - o[i]))
                    .sum::<f64>()
        });
        if c[3] - c[2] <= 1. + err[2] + err[3] {
            return false;
        }
        for (s, side) in sides.iter_mut().enumerate() {
            let a = s / 2;
            *side &= c[3] + if s % 2 == 0 { c[a] } else { -c[a] } < -(1. + err[a] + err[3]);
        }
    }
    sides.contains(&true)
}
