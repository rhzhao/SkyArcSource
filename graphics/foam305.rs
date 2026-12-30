// AG8 build-only derivative for the exact Day T2 ocean program of 5506851.
// Pass the complete, unedited day_primary. Never call from
// conventional builds or from another diagnostic derivative.
fn reviewed<'a>(src: &'a str, header: &str, expected: u64) -> &'a str {
    assert_eq!(src.matches(header).count(), 1, "missing or duplicate {header}");
    let tail = &src[src.find(header).unwrap()..];
    let body = &tail[..tail.find("\n}\n").expect("AG8 function end") + 2];
    // Lock only reviewed MSL bodies, including every use of the moved
    // value, its transitive sampling helpers and the unchanged seabed.
    let stamp = body.bytes().fold(0xcbf29ce484222325_u64, |h, b| {
        (h ^ u64::from(b)).wrapping_mul(0x100000001b3)
    });
    assert_eq!(stamp, expected, "AG8 source changed, review {header}");
    body
}

fn once(src: &str, from: &str, to: &str) -> String {
    assert_eq!(src.matches(from).count(), 1, "AG8 ambiguous edit {from}");
    src.replace(from, to)
}

pub(super) fn twin(day: &str) -> String {
    // retain_entries discards a duplicate after its first hit. Validate
    // the unfiltered Day inventory before selecting any entry.
    let symbols: Vec<_> = day.lines().filter_map(|line| {
        if !(line.starts_with("vertex ") || line.starts_with("fragment ")) { return None; }
        Some(line.strip_suffix('(').unwrap().split_whitespace().last().unwrap())
    }).collect();
    assert_eq!(symbols, [
        "sky_vs", "grove_vs", "air_vs", "ridge_vs", "settlement_vs", "land_vs",
        "sea_vs", "traffic_vs", "k14_vs", "t2b_air_fs", "t2b_skin_fs", "t2b_land_fs",
        "t2b_mixed_facade_fs", "t2b_k14_fs", "t2b_terrain_fs", "t2b_ridge_fs",
        "t2b_tree_fs", "t2b_sea_fs", "t2b_sky_fs", "t2b_traffic_fs",
    ]);
    let src = super::retain_entries(day, vec!["sea_vs", "t2b_sea_fs"]);
    assert_eq!(src.matches("\nvertex ").count(), 1);
    assert_eq!(src.matches("\nfragment ").count(), 1);
    for other in ["ap5_", "ag8_", "o3_", "simd_is_helper_thread", "t2b_leaf_mask_fs("] {
        assert!(!day.contains(other), "AG8 mixed program {other}");
    }
    for (name, stamp) in [
        ("float noise(\n", 0x3cf1bcb5c5b6d6a8),
        ("float fbm(\n", 0x54721b86aa9baf12),
        ("float sat(\n", 0xaf11f892fc79dd27),
        ("bool period_has(\n", 0x7a2027e63f17ce40),
        ("bool at_night(\n", 0xb6039596d15de5b1),
        ("float bed(\n", 0xb65a6634789b0d5c),
        ("float water_shadow(\n", 0x87caf6a2a1510813),
        ("vertex sea_vsOutput sea_vs(\n", 0x9b8c4b013ead5b02),
    ] {
        reviewed(&src, name, stamp);
    }
    let fs = reviewed(&src, "fragment sea_fsOutput t2b_sea_fs(\n", 0xd581ba6f2dbfb155);
    let moved = "    float _e274 = fbm(w_4 * 0.52, noise_tex, repeat_samp);\n";
    let shallows = "    float shallows = 1.0 - metal::smoothstep(2.0, 17.0, _e379);\n";
    // _e379 and _e962 both copy the same resolved depth. Reuse these exact
    // two envelopes in the original formula. Preserve the coastal override.
    let mut alt = once(fs, moved, "");
    alt = once(&alt, "    float _e962 = depth;\n", "");
    alt = once(&alt, "(1.0 - metal::smoothstep(0.88, 4.33, _e962))", "ag8_surf");
    alt = once(&alt, "(1.0 - metal::smoothstep(56.0, 206.0, dist_20))", "ag8_break");
    let gate = r#"    float ag8_surf = 1.0 - metal::smoothstep(0.88, 4.33, _e379);
    float ag8_break = 1.0 - metal::smoothstep(56.0, 206.0, dist_20);
    float _e274 = 0.0f;
    if (_e362 || shallows != 0.0f || ag8_surf != 0.0f || ag8_break != 0.0f) {
        _e274 = fbm(w_4 * 0.52, noise_tex, repeat_samp);
    }
"#;
    alt = once(&alt, shallows, &format!("{shallows}{gate}"));
    alt = once(&alt, " t2b_sea_fs(\n", " t2b_ag8_foam_fs(\n");
    once(&src, fs, &alt)
}
