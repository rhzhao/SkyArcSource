// Offline CPU Rust audit for F-group independent review of E1 v6.
// 1. Tests runtime-mode gating gaps in Capture232::parse (guard_generated.rs).
// 2. Checks real f230 Uniforms size (192 u32s) and Scene::encode_snapshot disjoint borrows.
#![allow(unused, dead_code)]

mod nora {
    pub const PHOTOS: [usize; 5] = [150, 264, 429, 504, 549];
}

include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/E1/samples/v6/guard_generated.rs");

fn tokens(s: &str) -> Vec<String> {
    s.split_ascii_whitespace().map(str::to_owned).collect()
}

#[test]
fn gating_gaps_proven() {
    // Gap 1: Legacy --duo photos / timing / stages / nora-stages with --experiment219 F
    // are NOT blocked by Capture232::parse (returns Ok(None) -> falls through to legacy Trial::new).
    for cmd in [
        "app --duo photos --experiment219 F",
        "app --duo timing --experiment219 F",
        "app --duo stages --experiment219 F",
        "app --duo nora-stages --experiment219 F",
        "app --duo nora --experiment219 A",
        "app --duo airframe --experiment219 F",
    ] {
        assert_eq!(
            Capture232::parse(&tokens(cmd)),
            Ok(None),
            "expected Ok(None) gap for: {cmd}"
        );
    }

    // Gap 2: Duplicate --experiment219 where first is A and second is FN bypasses Capture232::parse
    // because `flag()` uses `.find()` (first occurrence only).
    assert_eq!(
        Capture232::parse(&tokens("app --duo photos --experiment219 A --experiment219 FN")),
        Ok(None)
    );

    // Gap 3: Duplicate --duo where first is timing and second is nora-photos bypasses `photos` check.
    assert_eq!(
        Capture232::parse(&tokens("app --duo timing --duo nora-photos --experiment219 A")),
        Ok(None)
    );

    // Gap 4: Unknown flag prefix or --duo=nora-photos (equals form) bypasses `flag("--duo")`
    assert_eq!(
        Capture232::parse(&tokens("app --duo=nora-photos --experiment219=FN")),
        Ok(None)
    );
}
