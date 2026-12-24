//! Tests of the timing harness itself. No GPU needed.
use super::*;

const ARMS: [u32; 6] = [8, 0, 1, 3, 5, 7];

#[test]
fn every_arm_is_a_different_valid_shader() {
    let texts = ARMS.map(source);
    for (i, text) in texts.iter().enumerate() {
        assert!(!texts[..i].contains(text), "arm {} repeats another arm", ARMS[i]);
        let module = naga::front::wgsl::parse_str(text)
            .unwrap_or_else(|e| panic!("arm {}: {}", ARMS[i], e.emit_to_string(text)));
        naga::valid::Validator::new(
            naga::valid::ValidationFlags::all(),
            naga::valid::Capabilities::empty(),
        )
        .validate(&module)
        .unwrap_or_else(|e| panic!("arm {}: {}", ARMS[i], e.emit_to_string(text)));
    }
}

#[test]
fn arms_carry_exactly_the_named_switches() {
    for arm in ARMS {
        let text = source(arm);
        let on = |bit| arm != BASE_ARM && arm & bit != 0;
        assert_eq!(text.contains("if dist<=3290. {return foreground;}"), on(1), "band {arm}");
        assert_eq!(text.contains("fn relief_umbra("), on(2), "demand {arm}");
        assert_eq!(text.contains("struct TerrainShare{"), on(4), "share {arm}");
        assert_eq!(text.contains("{return hills(s);}\n // Twilight"), arm == BASE_ARM, "fix {arm}");
        assert_eq!(text.matches("smoothstep(3290.,5180.,dist)").count(), 1);
    }
}
