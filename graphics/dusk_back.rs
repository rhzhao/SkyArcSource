//! Build 364, Arc07 A1 clear Dusk T2 primary only. The caller chooses one
//! experiment or a combination at build time. No frame or device state here.
//! Apply after clear305 has folded the globals. Preserve the entire leaf mask,
//! landscape (including blended near-ground visibility), A3T and reflection.
const TREE: &str = "fragment tree_fsOutput t2b_tree_fs(\n";
const LIT: &str = "metal::float4 hills_lit(\n";
const HILLS: &str = "metal::float4 hills(\n";

fn once(text: &str, needle: &str) -> usize {
    assert_eq!(text.matches(needle).count(), 1, "Dusk anchor {needle:?}");
    text.find(needle).unwrap()
}

fn block<'a>(src: &'a str, head: &str) -> &'a str {
    let start = once(src, head);
    let len = src[start..].find("\n}\n").expect("MSL function end") + 3;
    &src[start..start + len]
}

fn edit(src: &mut String, head: &str, old: &str, new: &str) {
    let offset = once(src, head) + once(block(src, head), old);
    src.replace_range(offset..offset + old.len(), new);
}

fn count_tokens(text: &str, word: &str) -> usize {
    text.split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .filter(|t| *t == word)
        .count()
}

fn check(src: &str) {
    let tree = block(src, TREE);
    once(tree, "float _e344 = 0.24f;");
    once(tree, "float _e279 = 1.0f;");
    once(
        tree,
        "if (_e66 < 0.415) {\n        metal::discard_fragment();",
    );
    once(tree, "float _e294 = grove_visibility(pos_6, d_20, s.local,");
    once(tree, "float _e282 = town_sun(pos_6, d_20,");
    once(tree, "float _e273 = flight_sun(pos_6 - _e270.xyz,");
    once(tree, "float _e266 = sun_visibility(pos_6,");
    assert_eq!(tree.matches("t2b_world(0.52f)").count(), 3);
    once(src, "fragment ridge_fsOutput t2b_ridge_fs(\n");
    once(src, "fragment terrain_fsOutput t2b_terrain_fs(\n");
    assert!(!src.contains("g.origin.w") && !src.contains("g.optics.x"));
}

// The baked component, not the final light mask, saturates. horizon_coverage
// is a convex blend of coverages in [0,1]. Use the same saturation test as
// terrain; preserve the existing 4% floor and all later multiplicative terms.
pub(super) fn tree(mut src: String) -> String {
    check(&src);
    assert_eq!(count_tokens(block(&src, TREE), "_e260"), 2);
    let coverage = block(&src, "float horizon_coverage(\n");
    assert_eq!(count_tokens(coverage, "return"), 4);
    once(coverage, "float coverage_1 = metal::mix(metal::mix(o_3.x, o_3.y, f_7.x), metal::mix(o_3.z, o_3.w, f_7.x), f_7.y);");
    once(coverage, "return coverage_1;");
    once(
        block(&src, "float horizon_shadow(\n"),
        "float _e2 = horizon_coverage(p_6, false, g, ridge_mask);\n    return _e2;",
    );
    once(block(&src, "float relief_umbra(\n"),
        "    if (baked >= 1.0) {\n        return baked;\n    }\n    float _e4 = horizon_shadow(p_57, g, ridge_mask);\n    return metal::max(baked, _e4);");
    once(
        block(&src, "float horizon_coverage(\n"),
        "return metal::mix(coverage_1, metal::smoothstep(0.25, 2.25, y_1 - p_5.y), plane_weight);",
    );
    edit(
        &mut src,
        TREE,
        "float _e260 = horizon_shadow(pos_6, g, ridge_mask);",
        "float _e260 = relief_umbra(s.paint.w, pos_6, g, ridge_mask);",
    );
    edit(
        &mut src,
        TREE,
        "mask = ((1.0 - (0.96 * metal::max(s.paint.w, _e260))) * _e266) * _e273;",
        "mask = ((1.0 - (0.96 * _e260)) * _e266) * _e273;",
    );
    src
}

// Only dapple multiplies key_1. Transmission, rim, sky fill and their
// visibility still contribute even when the original wrapped key is zero.
pub(super) fn dapple(mut src: String) -> String {
    check(&src);
    let tree = block(&src, TREE);
    once(tree, "float key_1 = (_e231 * 0.52) + (0.69 * _e234);");
    once(tree, "float light_7 = ((key_1 * ((1.0 + (0.46 * (1.0 - _e344))) + (0.42 * _e340))) * dapple) + ((_e357 * 0.095) * (1.0 - (0.82 * _e340)));");
    once(tree, "float dapple = 0.76 + (0.46 * _e320);");
    assert_eq!(count_tokens(tree, "dapple"), 2);
    assert_eq!(count_tokens(tree, "_e320"), 2);
    let noise = block(&src, "float noise(\n");
    once(noise, "metal::level(0.0)");
    assert_eq!(noise.matches(".sample(").count(), 1);
    edit(&mut src, TREE,
        "float _e320 = noise((pos_6.xz * 0.69) + metal::float2(0.24 * pos_6.y), noise_tex, repeat_samp);",
        "float _e320 = (key_1 == 0.0f) ? 0.0f : noise((pos_6.xz * 0.69) + metal::float2(0.24 * pos_6.y), noise_tex, repeat_samp);");
    src
}

// hills() exclusively supplies the unshared ridge pass. Pass its exact
// saturated incidence through so the city guard and diffuse term agree.
// The detailed terrain path can consume city & open in ground_radiance even
// with a negative dot, so leave all landscape() callers and sharing intact.
pub(super) fn hills(mut src: String) -> String {
    check(&src);
    let lit = block(&src, LIT);
    for line in [
        "float direct_1 = 0.0;",
        "float cloud = 1.0;",
        "metal::float3 n_33 = metal::normalize(s_21.n);",
        "float _e82 = relief_umbra(s_21.paint.w, p_78, g, ridge_mask);",
        "direct_1 = (((_e124 * (1.0 - (0.97 * _e125))) * _e131) * city) * _e134;",
        "float _e166 = ridge_shadow;",
        "(_e165 * (1.0 - (_e166 * 0.2)))",
        "((_e173 * (1.19 + (0.64 * _e164))) * _e179)",
    ] {
        once(lit, line);
    }
    for (word, count) in [
        ("city", 2),
        ("cloud", 3),
        ("open", 6),
        ("hull", 6),
        ("direct_1", 4),
    ] {
        assert_eq!(count_tokens(lit, word), count, "new hill consumer {word}");
    }
    assert!(!lit.contains("dusk_nl"));
    let ridge = block(&src, HILLS);
    once(ridge, "metal::float3 _e13 = metal::fwidth(s_22.local);");
    once(ridge, "metal::float4 _e17 = hills_lit(s_22, _e10,");
    assert_eq!(ridge.matches("_e10").count(), 2);
    once(
        block(&src, "float sat(\n"),
        "return metal::clamp(v_12, 0.0, 1.0);",
    );
    edit(&mut src, HILLS, "    float _e10 = city_shade(s_22.local,",
        "    float dusk_nl = sat(metal::dot(metal::normalize(s_22.n), g.sun.xyz));\n    float _e10 = (dusk_nl == 0.0f) ? 1.0f : city_shade(s_22.local,");
    edit(
        &mut src,
        HILLS,
        "blocks, _buffer_sizes);\n    return _e17;",
        "blocks, _buffer_sizes, dusk_nl);\n    return _e17;",
    );
    edit(
        &mut src,
        LIT,
        "constant _mslBufferSizes& _buffer_sizes\n) {",
        "constant _mslBufferSizes& _buffer_sizes, float dusk_nl = -1.0f\n) {",
    );
    edit(&mut src, LIT, "        metal::float4 _e121 = g.sun;\n        float _e124 = sat(metal::dot(n_33, _e121.xyz));\n", "");
    let lit = block(&src, LIT);
    let a = once(lit, "    if ((!(_e70) && (s_21.local[1] >= -4.0))");
    let z = once(lit, "    float _e164 = twilight(g);");
    let original = lit[a..z].to_owned();
    for word in [
        "return ",
        "discard_fragment",
        "dfdx",
        "dfdy",
        "fwidth",
        "atomic_",
        ".write(",
    ] {
        assert!(!original.contains(word), "unexpected hill operation {word}");
    }
    let mut guarded = String::from("    metal::float4 _e121 = g.sun;\n    float _e124 = (dusk_nl >= 0.0f) ? dusk_nl : sat(metal::dot(n_33, _e121.xyz));\n    if (_e124 != 0.0f) {\n");
    for line in original.split_inclusive('\n') {
        guarded.push_str("    ");
        guarded.push_str(line);
    }
    guarded.push_str("    }\n");
    edit(&mut src, LIT, &original, &guarded);
    src
}

pub(super) fn apply(src: String) -> String {
    hills(dapple(tree(src)))
}
