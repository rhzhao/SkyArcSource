//! 07 C02 light semantics. Pure, std only, no GPU. Shared boundary set for S1 S2 S5.
//! Every certified state yields the bit-identical value of the original town_sun()
//! expression; everything else must run the original city_query.
//! Mirror of light07.metal. Keep the two in lock step.
#![allow(dead_code)]

pub const ORIGIN_LIFT: f32 = 0.12;
pub const T_MIN: f32 = 0.58;
pub const LIMIT: f32 = 1150.0;
/// 0.84 * 1150 exactly as the shader evaluates it (f32 product).
pub const FADE_NEAR: f32 = 0.84 * 1150.0;
pub const VIEW_FADE: (f32, f32) = (2250.0, 3250.0);
pub const OCCLUSION: f32 = 0.94;
/// range.x < z + LIT_MARGIN certifies "no caster at t >= T_MIN".
pub const LIT_MARGIN: f32 = 0.49;
/// range.y > z + DARK_NEAR certifies a full-cover caster beyond T_MIN.
pub const DARK_NEAR: f32 = 0.67;
/// range.x < z + DARK_FAR keeps every possible any-hit distance below FADE_NEAR.
pub const DARK_FAR: f32 = 965.85;
pub const PAD: f64 = 0.050;
pub const DOMAIN: f32 = 32768.0;
pub const DIR_UNIT_EPS: f32 = 4e-6;
/// |z| bound implied by DOMAIN and a unit sun (32768*sqrt(3) < 65536); also rejects Inf/NaN z.
pub const Z_LIMIT: f32 = 65536.0;
/// Unbuilt, missing page, dirty: neither comparison can succeed.
pub const UNKNOWN: [f32; 2] = [f32::INFINITY, f32::NEG_INFINITY];
/// Built and provably no caster in the column.
pub const EMPTY: [f32; 2] = [-100000.0, -100000.0];

#[repr(i32)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Cert {
    Outside = -1,
    Ambig = 0,
    Lit = 1,
    Dark = 2,
}

/// Identity of the light and scene snapshot a table was built for.
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct LightKey {
    pub sun: [u32; 3],
    pub snapshot: u32,
}

#[inline]
fn bits(v: [f32; 3]) -> [u32; 3] {
    [v[0].to_bits(), v[1].to_bits(), v[2].to_bits()]
}

/// Build-side guard: finite, above the horizon, unit within DIR_UNIT_EPS so that the
/// ray parameter t equals the projection difference (t = dz / |s|^2).
pub fn guard_build(sun: [f32; 3]) -> Result<(), &'static str> {
    if !sun.iter().all(|x| x.is_finite()) {
        return Err("sun not finite");
    }
    let n2 = (sun[0] as f64).powi(2) + (sun[1] as f64).powi(2) + (sun[2] as f64).powi(2);
    if ((n2 - 1.0).abs() as f32) > DIR_UNIT_EPS {
        return Err("sun not unit");
    }
    if sun[1] <= 0.0 {
        return Err("sun at or below horizon: no_direct_sun or degenerate grid");
    }
    Ok(())
}

impl LightKey {
    pub fn of(sun: [f32; 3], snapshot: u32) -> Option<Self> {
        guard_build(sun).ok()?;
        Some(Self {
            sun: bits(sun),
            snapshot,
        })
    }
    /// Bitwise direction equality plus same AS / scene snapshot. No tolerance:
    /// any interpolated or drifting direction falls back to the original query.
    pub fn matches(&self, sun: [f32; 3], snapshot: u32) -> bool {
        self.snapshot == snapshot && self.sun == bits(sun)
    }
}

#[inline]
pub fn origin(p: [f32; 3]) -> [f32; 3] {
    [p[0], p[1] + ORIGIN_LIFT, p[2]]
}

/// Same evaluation order as metal::dot in the shader (x*x' + y*y' + z*z', f32).
/// fma contraction on GPU may differ by <1 ulp; margins absorb it.
#[inline]
pub fn proj(o: [f32; 3], s: [f32; 3]) -> f32 {
    o[0] * s[0] + o[1] * s[1] + o[2] * s[2]
}

/// The three-state test only. Written so that any NaN or equality fails both proofs.
#[inline]
pub fn classify(range: [f32; 2], z: f32) -> Cert {
    if !(z.abs() < Z_LIMIT) {
        return Cert::Ambig;
    }
    if range[0] < z + LIT_MARGIN {
        return Cert::Lit;
    }
    if range[1] > z + DARK_NEAR && range[0] < z + DARK_FAR {
        return Cert::Dark;
    }
    Cert::Ambig
}

/// Full gate. `range` is None when the cell lies outside the table domain or the page
/// is absent / generation-mismatched (layout owner P1/S3 decides; semantics: Outside).
pub fn certify(key: &LightKey, sun: [f32; 3], snapshot: u32, p: [f32; 3], range: Option<[f32; 2]>) -> Cert {
    if !key.matches(sun, snapshot) {
        return Cert::Outside;
    }
    let o = origin(p);
    if !o.iter().all(|x| x.abs() < DOMAIN) {
        return Cert::Outside; // also rejects NaN
    }
    match range {
        None => Cert::Outside,
        Some(r) => classify(r, proj(o, sun)),
    }
}

/// MSL smoothstep: t = clamp((x-e0)/(e1-e0),0,1); t*t*(3-2t).
#[inline]
pub fn smoothstep(e0: f32, e1: f32, x: f32) -> f32 {
    let t = ((x - e0) / (e1 - e0)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// The original return expression of town_sun() after city_query, for reference.
pub fn original_factor(hit_d: f32, dist: f32) -> f32 {
    1.0 - (OCCLUSION * (1.0 - smoothstep(FADE_NEAR, LIMIT, hit_d))) * (1.0 - smoothstep(VIEW_FADE.0, VIEW_FADE.1, dist))
}

/// Direct coefficient for certified states; None means run the original query.
/// Lit: original with d = LIMIT (miss). Dark: original with any d < FADE_NEAR.
pub fn direct_factor(c: Cert, dist: f32) -> Option<f32> {
    match c {
        Cert::Lit => Some(1.0),
        Cert::Dark => Some(1.0 - (OCCLUSION * (1.0 - 0.0)) * (1.0 - smoothstep(VIEW_FADE.0, VIEW_FADE.1, dist))),
        _ => None,
    }
}

/// Conservative quantisation for table writers. Upper bounds round up, lower bounds down.
/// Non-finite input yields the UNKNOWN component (never certifies).
pub fn conservative_up(x: f64) -> f32 {
    if !x.is_finite() {
        return UNKNOWN[0];
    }
    let f = x as f32;
    if (f as f64) < x {
        f32_next_up(f)
    } else {
        f
    }
}
pub fn conservative_down(x: f64) -> f32 {
    if !x.is_finite() {
        return UNKNOWN[1];
    }
    let f = x as f32;
    if (f as f64) > x {
        -f32_next_up(-f)
    } else {
        f
    }
}
fn f32_next_up(f: f32) -> f32 {
    if f.is_nan() || f == f32::INFINITY {
        return f;
    }
    if f == 0.0 {
        return f32::from_bits(1);
    }
    let b = f.to_bits();
    f32::from_bits(if f > 0.0 { b + 1 } else { b - 1 })
}

/// Merge two cell certificates for the same column (e.g. coarse and fine, or two
/// shards). Upper bound = max, cover lower bound = max (either full-cover caster
/// suffices). UNKNOWN in either input poisons the upper bound -> never Lit.
pub fn merge(a: [f32; 2], b: [f32; 2]) -> [f32; 2] {
    let x = if a[0].is_nan() || b[0].is_nan() {
        f32::INFINITY
    } else {
        a[0].max(b[0])
    };
    let y = if a[1].is_nan() || b[1].is_nan() {
        f32::NEG_INFINITY
    } else {
        a[1].max(b[1])
    };
    [x, y]
}

/// Per-object invalidation contract (S6 implements): every cell in old ∪ new ∪ swept
/// footprint is reset to UNKNOWN before the snapshot is published. Returns how many
/// cells were poisoned. Out-of-range indices are ignored but reported via Err.
pub fn invalidate(cells: &mut [[f32; 2]], dirty: &[usize]) -> Result<usize, usize> {
    let mut bad = 0;
    let mut n = 0;
    for &i in dirty {
        match cells.get_mut(i) {
            Some(c) => {
                *c = UNKNOWN;
                n += 1
            }
            None => bad += 1,
        }
    }
    if bad == 0 {
        Ok(n)
    } else {
        Err(bad)
    }
}

/// Mirrors city_query: `optics.x < 0.5` means RT off and the original returns a miss.
/// Certificates are only consulted when this is true (NaN keeps the original RT path).
#[inline]
pub fn rt_gate(optics_x: f32) -> bool {
    !(optics_x < 0.5)
}

/// Snapshot gate for late build results: only a result built for the live key may land.
pub fn accept_result(live: &LightKey, built: &LightKey) -> bool {
    live == built
}

#[cfg(test)]
mod tests {
    use super::*;
    const SUN: [f32; 3] = [0.0, 0.6, 0.8];

    #[test]
    fn lit_matches_original_miss() {
        for dist in [0.0, 100.0, 2250.0, 2600.0, 3250.0] {
            assert_eq!(
                direct_factor(Cert::Lit, dist).unwrap().to_bits(),
                original_factor(LIMIT, dist).to_bits()
            );
        }
    }
    #[test]
    fn dark_matches_original_any_near_hit() {
        for d in [0.58, 1.0, 500.0, 965.84, FADE_NEAR] {
            for dist in [0.0, 1000.0, 2250.0, 2700.5, 3250.0] {
                assert_eq!(
                    direct_factor(Cert::Dark, dist).unwrap().to_bits(),
                    original_factor(d, dist).to_bits(),
                    "{d} {dist}"
                );
            }
        }
        // inside the 966..1150 band the original differs -> must never certify there
        assert_ne!(original_factor(1000.0, 0.0), direct_factor(Cert::Dark, 0.0).unwrap());
    }
    #[test]
    fn three_state_and_boundaries() {
        let z = 100.0;
        assert_eq!(classify([z + 0.48, EMPTY[1]], z), Cert::Lit);
        assert_eq!(classify([z + LIT_MARGIN, EMPTY[1]], z), Cert::Ambig); // equality
        assert_eq!(classify([z + 50.0, z + 0.68], z), Cert::Dark);
        assert_eq!(classify([z + 50.0, z + DARK_NEAR], z), Cert::Ambig);
        assert_eq!(classify([z + DARK_FAR, z + 5.0], z), Cert::Ambig);
        assert_eq!(classify([z + 1000.0, z + 5.0], z), Cert::Ambig); // fade band
        assert_eq!(classify(EMPTY, z), Cert::Lit);
        assert_eq!(classify(UNKNOWN, z), Cert::Ambig);
        assert_eq!(classify([f32::NAN, f32::NAN], z), Cert::Ambig);
        assert_eq!(classify([z + 5.0, z + 1.0], f32::NAN), Cert::Ambig);
        assert_eq!(classify([z + 5.0, z + 1.0], f32::INFINITY), Cert::Ambig);
    }
    #[test]
    fn light_match_and_snapshot() {
        let k = LightKey::of(SUN, 7).unwrap();
        let p = [10.0, 20.0, 30.0];
        let z = proj(origin(p), SUN);
        let r = Some([z + 0.1, EMPTY[1]]);
        assert_eq!(certify(&k, SUN, 7, p, r), Cert::Lit);
        assert_eq!(certify(&k, SUN, 8, p, r), Cert::Outside); // stale snapshot
        let drift = [0.0, f32::from_bits(0.6f32.to_bits() + 1), 0.8];
        assert_eq!(certify(&k, drift, 7, p, r), Cert::Outside); // 1-ulp turn
        assert_eq!(certify(&k, SUN, 7, p, None), Cert::Outside);
        assert_eq!(certify(&k, SUN, 7, [40000.0, 0.0, 0.0], r), Cert::Outside);
        assert_eq!(certify(&k, SUN, 7, [f32::NAN, 0.0, 0.0], r), Cert::Outside);
        assert!(LightKey::of([0.0, 0.0, 1.0], 1).is_none()); // horizon
        assert!(LightKey::of([0.0, -0.6, 0.8], 1).is_none());
        assert!(LightKey::of([0.0, 0.7, 0.8], 1).is_none()); // not unit
        assert!(LightKey::of([f32::NAN, 0.6, 0.8], 1).is_none());
        assert!(rt_gate(1.0) && !rt_gate(0.0) && rt_gate(f32::NAN));
        assert!(accept_result(&k, &k) && !accept_result(&k, &LightKey::of(SUN, 6).unwrap()));
    }
    #[test]
    fn quantise_conservative() {
        let x = 1234.567_890_123_f64;
        assert!(conservative_up(x) as f64 >= x && conservative_down(x) as f64 <= x);
        let y = -9876.543_21_f64;
        assert!(conservative_up(y) as f64 >= y && conservative_down(y) as f64 <= y);
        assert_eq!(conservative_up(f64::NAN), UNKNOWN[0]);
        assert_eq!(conservative_down(f64::INFINITY), UNKNOWN[1]);
        assert_eq!(conservative_up(2.0), 2.0);
    }
    #[test]
    fn merge_and_invalidate() {
        assert_eq!(merge([1.0, -5.0], [3.0, -9.0]), [3.0, -5.0]);
        assert_eq!(merge(UNKNOWN, [1.0, 0.0])[0], f32::INFINITY);
        assert_eq!(classify(merge(UNKNOWN, EMPTY), 0.0), Cert::Ambig);
        let mut cells = vec![EMPTY; 4];
        assert_eq!(invalidate(&mut cells, &[1, 2]), Ok(2));
        assert_eq!(classify(cells[1], 0.0), Cert::Ambig);
        assert_eq!(classify(cells[0], 0.0), Cert::Lit); // untouched cells reused
        assert_eq!(invalidate(&mut cells, &[9]), Err(1));
    }
    #[test]
    fn fp32_projection_margin() {
        // worst-case magnitude inside DOMAIN: f32 vs f64 projection stays far inside 0.09
        let s = [0.0f32, 0.6, 0.8];
        for o in [
            [32767.0f32, 32767.0, 32767.0],
            [-32767.0, 1.0, 32767.0],
            [12345.678, 900.12, -31000.5],
        ] {
            let a = proj(o, s) as f64;
            let b = o[0] as f64 * s[0] as f64 + o[1] as f64 * s[1] as f64 + o[2] as f64 * s[2] as f64;
            assert!((a - b).abs() < 0.02, "{a} {b}");
        }
    }
}
