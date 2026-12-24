// Standalone offline CPU test of E1 v7 guard232.rs and sha232.rs
// Compiled directly against D/jobs/E1/v7/{guard232.rs,sha232.rs} with zero project builds.
mod nora {
    pub const PHOTOS: [usize; 5] = [150, 264, 429, 504, 549];
}

// Include generated guard232 (with FN substituted) and sha232 via include!
include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/e1-v7-neon/tmp/guard_fn.rs");

mod sha232 {
    include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/E1/v7/sha232.rs");
}

fn s(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| x.to_string()).collect()
}

fn main() {
    // 1. Empty args (ordinary launch) -> Ok(None)
    assert_eq!(Capture232::parse(&s(&["SkyArcApple"])), Ok(None));

    // 2. Valid 232 vectors
    assert_eq!(
        Capture232::parse(&s(&[
            "SkyArcApple", "--quality", "1", "--duo", "nora-photos",
            "--run", "ArcF232-F-day1", "--only-period", "0", "--experiment219", "F",
            "--settle-photos225", "--capture232", "two60"
        ])),
        Ok(Some(Capture232::Two60))
    );
    assert_eq!(
        Capture232::parse(&s(&[
            "SkyArcApple", "--quality", "1", "--duo", "nora-photos",
            "--run", "ArcF232-FN-dusk1", "--only-period", "1", "--experiment219", "FN",
            "--settle-photos225", "--capture232", "fixed"
        ])),
        Ok(Some(Capture232::Fixed))
    );
    assert_eq!(
        Capture232::parse(&s(&[
            "SkyArcApple", "--quality", "1", "--duo", "nora",
            "--run", "ArcF232-F-t1", "--only-period", "0", "--experiment219", "F"
        ])),
        Ok(None)
    );

    // 3. All 9 v6 Neon FA-9 bypass cases MUST now return Err(())
    let bypasses: &[&[&str]] = &[
        &["app", "--duo", "photos", "--experiment219", "F"],
        &["app", "--duo", "timing", "--experiment219", "F"],
        &["app", "--duo", "stages", "--experiment219", "F"],
        &["app", "--duo", "nora-stages", "--experiment219", "F"],
        &["app", "--duo", "airframe", "--experiment219", "F"],
        &["app", "--duo", "nora", "--experiment219", "A"],
        &["app", "--duo", "photos", "--experiment219", "A", "--experiment219", "FN"],
        &["app", "--duo", "timing", "--duo", "nora-photos", "--experiment219", "A"],
        &["app", "--duo=nora-photos", "--experiment219=FN"],
        // Extra edge cases
        &["app", "--quality", "1", "--duo", "nora", "--run", "ArcF232-F-t1", "--only-period", "1", "--experiment219", "F"],
        &["app", "--quality", "1", "--duo", "nora-photos", "--run", "ArcF232-F-d1", "--only-period", "0", "--experiment219", "F", "--settle-photos225", "--capture232", "fixed"],
        &["app", "--quality", "1", "--duo", "nora-photos", "--run", "ArcF232-F-", "--only-period", "0", "--experiment219", "F", "--settle-photos225", "--capture232", "two60"],
        &["app", "--quality", "1", "--duo", "nora-photos", "--run", "ArcF232-F-bad_char", "--only-period", "0", "--experiment219", "F", "--settle-photos225", "--capture232", "two60"],
        &["app", "--experiment219", "FN"],
    ];
    for (i, case) in bypasses.iter().enumerate() {
        assert_eq!(Capture232::parse(&s(case)), Err(()), "bypass case {i} was not rejected");
    }

    // 4. Streaming SHA-256 boundary lengths (print for Python hashlib cross-check)
    let lengths = [0usize, 1, 55, 56, 63, 64, 65, 127, 128, 65535, 65536, 65537, 131072];
    for len in lengths {
        let data: Vec<u8> = (0..len).map(|i| ((i * 31 + 7) & 0xff) as u8).collect();
        let mut seen = 0usize;
        let d = sha232::digest_reader(&data[..], |chunk| seen += chunk.len()).unwrap();
        assert_eq!(seen, len);
        assert_eq!(d, sha232::sha256_hex(&data));
        println!("SHA {len} {d}");
    }
    println!("RUST_GUARD_AND_SHA_OK");
}
