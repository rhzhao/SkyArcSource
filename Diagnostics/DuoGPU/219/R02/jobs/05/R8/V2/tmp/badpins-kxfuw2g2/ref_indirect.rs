//! Metal DrawIndexedPrimitivesIndirectArguments: indexStart is in elements,
//! indexBufferOffset is always zero. One argument per original, unsorted slot.
pub type Args = [u32; 5];
pub const STRIDE: u64 = std::mem::size_of::<Args>() as u64;
const _: () = assert!(STRIDE == 20);

pub fn full(first: u32, count: u32) -> Args {
    [count, 1, first, 0, 0]
}

// Only index width in the original draw governs eligibility. A u32 copy
// fixes the proof draw's alignment but cannot legalize an original u16 draw.
pub const SHORT_PAGE: usize = 3;
pub fn protected_slots(
    pages: impl Iterator<Item = (usize, u32, u32, bool)>,
) -> Result<[u32; 2], String> {
    let mut interval = [0, 0];
    let mut previous = 0;
    for (i, (page, main, witness, target)) in pages.enumerate() {
        let short = page == SHORT_PAGE;
        if page == 0
            || page < previous
            || main != if short { 2 } else { 4 }
            || witness != 4
            || short && target
        {
            return Err(format!("V-B page, width or short target at slot {i}"));
        }
        if short {
            let index = u32::try_from(i).map_err(|_| "slot overflow")?;
            if previous != page {
                interval[0] = index;
            }
            interval[1] = index.checked_add(1).ok_or("slot overflow")?;
        }
        previous = page;
    }
    Ok(interval)
}

pub fn verify_short(
    page: usize,
    target: bool,
    meta: [u32; 4],
    z: [f32; 4],
    expected: Args,
    proposal: Args,
) -> Result<(), String> {
    if page == SHORT_PAGE
        && (target || meta[1..] != [0, 2, 0] || z != [0.; 4] || proposal != expected)
    {
        return Err("V-B short page must be exempt and unchanged".into());
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
pub fn verify(
    stamp: [u32; 4],
    row_stamp: [u32; 4],
    slot: u32,
    meta: [u32; 4],
    z: [f32; 4],
    solid: bool,
    expected: Args,
    submitted: Args,
    proposal: Args,
    direct: u64,
    indirect: u64,
) -> Result<(), String> {
    let [id, bit, reason, level] = meta;
    let [near, far, bias, pad] = z;
    if stamp.contains(&0)
        || stamp != row_stamp
        || slot != id
        || bit > 1
        || !(1..=6).contains(&reason)
        || (bit == 1) != (reason == 1)
        || submitted != expected
        || expected[0] == 0
        || direct != indirect
    {
        return Err(format!("slot={slot} stale, wrong command or divergent replay {meta:?} {submitted:?} {expected:?} {direct} vs {indirect}"));
    }
    let mut predicted = expected;
    if bit != 0 {
        if !solid
            || !(1..=13).contains(&level)
            || !(near > 0.
                && near < 1.
                && far <= 1.
                && far > near + bias
                && bias == (far / 32768.).max(1e-9)
                && pad == 0.)
            || direct != 0
        {
            return Err(format!(
                "V-B unsafe slot={slot} depth={z:?} passed={direct}"
            ));
        }
        predicted[0] = 0;
    }
    if proposal != predicted {
        return Err(format!(
            "slot={slot} corrupt proposal {proposal:?} vs {predicted:?}"
        ));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn short_page_keeps_all_even_and_odd_ranges() {
        let short = (3, 2, 4, false);
        let long = (2, 4, 4, true);
        let after = (4, 4, 4, true);
        assert_eq!(
            protected_slots([long, short, short, after].into_iter()).unwrap(),
            [1, 3]
        );
        assert_eq!(protected_slots([short].into_iter()).unwrap(), [0, 1]);
        assert_eq!(protected_slots([long, after].into_iter()).unwrap(), [0, 0]);
        assert!(protected_slots([short, after, short].into_iter()).is_err());
        for malformed in [
            (3, 2, 4, true),
            (3, 4, 4, false),
            (3, 2, 2, false),
            (2, 2, 4, false),
        ] {
            assert!(protected_slots([malformed].into_iter()).is_err());
        }
        for first in [0, 44313, 48639] {
            let args = full(first, 6);
            let exempt = [1, 0, 2, 0];
            assert!(verify_short(3, false, exempt, [0.; 4], args, args).is_ok());
            assert!(verify_short(3, true, exempt, [0.; 4], args, args).is_err());
            assert!(verify_short(3, false, C, Z, args, args).is_err());
            assert!(verify_short(3, false, exempt, [0.; 4], args, full(first, 0)).is_err());
            assert!(verify_short(3, false, [1, 0, 4, 0], [0.; 4], args, args).is_err());
        }
    }
    const STAMP: [u32; 4] = [1, 2, 3, 4];
    const Z: [f32; 4] = [0.25, 0.5, 0.5 / 32768., 0.];
    const C: [u32; 4] = [3, 1, 1, 3];
    const F: Args = [12, 1, 6, 0, 0];
    const P: Args = [0, 1, 6, 0, 0];
    #[test]
    fn frozen_offsets_and_every_field() {
        assert_eq!(full(6, 12), F);
        assert_eq!(STRIDE * 3, 60);
        assert!(verify(STAMP, STAMP, 3, C, Z, true, F, F, P, 0, 0).is_ok());
        for k in 0..5 {
            let mut f = F;
            f[k] += 1;
            let mut p = P;
            p[k] += 1;
            assert!(verify(STAMP, STAMP, 3, C, Z, true, F, f, P, 0, 0).is_err());
            assert!(verify(STAMP, STAMP, 3, C, Z, true, F, F, p, 0, 0).is_err());
        }
    }
    #[test]
    fn stale_partial_and_reordered_rows() {
        for k in 0..4 {
            let mut stamp = STAMP;
            stamp[k] += 1;
            assert!(verify(STAMP, stamp, 3, C, Z, true, F, F, P, 0, 0).is_err());
        }
        for m in [
            [4, 1, 1, 3],
            [3, 0, 1, 3],
            [3, 1, 6, 3],
            [3, 1, 1, 0],
            [3, 2, 1, 3],
        ] {
            assert!(verify(STAMP, STAMP, 3, m, Z, true, F, F, P, 0, 0).is_err());
        }
    }
    #[test]
    fn slit_tie_behind_camera_glass_and_unmatched_samples() {
        for far in [0., 0.25, 0.25 + 1e-7, f32::NAN, 1.1] {
            assert!(verify(
                STAMP,
                STAMP,
                3,
                C,
                [0.25, far, (far / 32768.).max(1e-9), 0.],
                true,
                F,
                F,
                P,
                0,
                0
            )
            .is_err());
        }
        assert!(verify(
            STAMP,
            STAMP,
            3,
            C,
            [-0.01, 0.5, Z[2], 0.],
            true,
            F,
            F,
            P,
            0,
            0
        )
        .is_err());
        assert!(verify(STAMP, STAMP, 3, C, Z, false, F, F, P, 0, 0).is_err());
        assert!(verify(STAMP, STAMP, 3, C, Z, true, F, F, P, 1, 1).is_err());
        let keep = [3, 0, 2, 0];
        assert!(verify(STAMP, STAMP, 3, keep, [0.; 4], false, F, F, F, 12, 12).is_ok());
        assert!(verify(STAMP, STAMP, 3, keep, [0.; 4], false, F, F, F, 12, 0).is_err());
    }
}
