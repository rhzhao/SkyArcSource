//! Only the read-only Equal shade after A01. Never mark either depth-writing
//! entry early: a discarded atlas sample must not reserve depth in a hole.
//! Append last, after any A02 specialization of the source tree fragment.
const HEAD: &str = "fragment tree_fsOutput t2b_tree_fs(\n";
const MASK: &str = "fragment void t2b_leaf_mask_fs(\n";
const CUT: &str = "    if (_e66 < 0.415) {\n        metal::discard_fragment();\n    }\n";
const EXIT: &str = "return tree_fsOutput { metal::float4(0.0f) };";

pub(super) fn policy(target: &str, leaf: bool) -> Option<String> {
    println!("cargo:rustc-check-cfg=cfg(skyarc_dusk_settled)");
    println!("cargo:rerun-if-changed=dusk_settled.rs");
    println!("cargo:rerun-if-env-changed=SKYARC_A1_DUSK_SETTLED");
    match std::env::var("SKYARC_A1_DUSK_SETTLED").as_deref() {
        Ok("0") | Err(std::env::VarError::NotPresent) => None,
        Ok(arm @ ("early" | "lod" | "cut" | "live")) => {
            assert!(
                leaf && target == "aarch64-apple-ios",
                "requires device Dusk Leaf"
            );
            Some(arm.to_owned())
        }
        _ => panic!("SKYARC_A1_DUSK_SETTLED expects 0, early, lod, cut or live"),
    }
}

fn once(s: &str, needle: &str) -> usize {
    assert_eq!(s.matches(needle).count(), 1, "settled crown: {needle:?}");
    s.find(needle).unwrap()
}

fn block<'a>(src: &'a str, head: &str) -> &'a str {
    let tail = &src[once(src, head)..];
    &tail[..tail.find("\n}\n").unwrap() + 3]
}

// Match the target's one-level, non-mipmapped linear/linear comparison
// sampler. Keep the original tap positions, bias, comparisons and PCF.
// These private functions avoid changing even one non-tree call site.
fn shadow_copies(src: &str, shade: &mut String) -> String {
    let mut out = String::new();
    for (name, sites) in [
        ("district_shadow", 1),
        ("flight_sun", 2),
        ("canopy_visibility", 1),
        ("grove_visibility", 0),
    ] {
        let tag = format!("{name}(");
        let helper = block(src, &format!("float {tag}\n"));
        assert_eq!(helper.matches(".sample_compare(").count(), sites);
        assert_eq!(
            helper.matches(".sample_compare(shadow_sampler, ").count(),
            sites
        );
        let mut copy = String::new();
        for line in helper.lines() {
            if line.contains(".sample_compare(") {
                copy.push_str(line.strip_suffix(");").unwrap());
                copy.push_str(", metal::level(0.0));");
            } else {
                copy.push_str(line);
            }
            copy.push('\n');
        }
        let new = format!("settled_{tag}");
        once(&copy, &tag);
        if name == "grove_visibility" {
            once(&copy, "canopy_visibility(");
            copy = copy.replacen("canopy_visibility(", "settled_canopy_visibility(", 1);
        }
        if name != "canopy_visibility" {
            once(shade, &tag);
            *shade = shade.replacen(&tag, &new, 1);
        }
        out.push_str(&copy.replacen(&tag, &new, 1));
    }
    out
}

pub(super) fn append(mut src: String, arm: &str) -> String {
    assert!(matches!(arm, "early" | "lod" | "cut" | "live"));
    assert!(!src.contains("t2b_settled_tree_fs"));
    once(
        &src,
        "struct grove_pre_vsOutput {\n    metal::float4 clip [[position, invariant]];",
    );
    once(&src, "vertex grove_pre_vsOutput grove_pre_vs(");
    once(&src, "fragment facade_fsOutput t2b_a3t_solid_fs(");
    once(
        &src,
        "struct tree_fsOutput {\n    metal::float4 member_4 [[color(0)]];\n};",
    );
    let original = block(&src, HEAD);
    once(original, "float _e344 = 0.24f;");
    once(original, "float _e279 = 1.0f;");
    once(original, "float _e282 = town_sun(pos_6, d_20,");
    once(original, "metal::discard_fragment();");
    assert_eq!(original.matches("t2b_world(0.52f)").count(), 3);
    let start = original.find(") {\n").unwrap() + 4;
    let cut = &original[start..once(original, CUT) + CUT.len()];
    let mask = block(&src, MASK);
    assert_eq!(
        cut.replace("    float mask = {};\n", ""),
        mask[mask.find(") {\n").unwrap() + 4..]
            .strip_suffix("}\n")
            .unwrap()
    );
    assert_eq!(cut.matches("grove_atlas.sample(").count(), 2);
    assert_eq!(cut.matches("metal::level(0.0)").count(), 2);
    for op in [
        "dfdx", "dfdy", "fwidth", "simd_", "quad_", "atomic_", ".write(", "[[depth",
    ] {
        assert!(!original.contains(op), "review new crown dependency {op}");
    }
    let mut shade = original.to_owned();
    if arm == "live" {
        shade.insert_str(
            start,
            &format!("    if (metal::simd_is_helper_thread()) {{ {EXIT} }}\n"),
        );
    }
    if matches!(arm, "cut" | "live") {
        let discard = "metal::discard_fragment();";
        shade = shade.replacen(discard, &format!("{discard}\n        {EXIT}"), 1);
    }
    let copies = if arm == "early" {
        String::new()
    } else {
        shadow_copies(&src, &mut shade)
    };
    shade = shade.replacen(
        HEAD,
        "[[early_fragment_tests]] fragment tree_fsOutput t2b_settled_tree_fs(\n",
        1,
    );
    src.push('\n');
    src.push_str(&copies);
    src.push_str(&shade);
    src
}
