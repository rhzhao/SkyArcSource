//! Mark static city receivers *only in the primary flight pass*. The
//! intermediate alpha channel is linear, independent of the sRGB transfer.
//! Do this after K14 / A3T generation, never in a mirror or depth entry.
pub(super) fn mark(mut source: String) -> String {
    assert!(
        !source.contains("g.canopy_origin.y"),
        "native spare lane in use"
    );
    let globals = "\nstruct Surface {";
    let start = source.find(globals).expect("Surface");
    let end = start + source[start..].find("\n};").unwrap() + 3;
    source.insert_str(
        end,
        r#"
inline float city_mask(Surface s, float faceUp, bool packed) {
    // The material comes from paint.w in landscape(). Keep the non-facade
    // marker opaque. Source-over then invalidates zero behind transparency.
    if (s.part != 3.5f) return 1.0f;
    float k = metal::rint(s.paint.w);
    // In the city pack both walls and paving can use material 0 or 48.
    // Include only vertical wall faces in facade draws. The transformed
    // district normal is needed when the original mesh uses a sentinel.
    bool wall = packed && (k == 0.0f || k == 48.0f) && faceUp < 0.3f;
    bool facade = wall || (k >= 1.0f && k <= 5.0f && faceUp < 0.58f) ||
        (k >= 32.0f && k <= 35.0f) || (k >= 37.0f && k <= 45.0f) ||
        k == 49.0f || (k >= 54.0f && k <= 60.0f) || k == 63.0f || k == 64.0f;
    return facade ? 0.0f : 1.0f;
}
"#,
    );
    // Capture the normal that lighting already reconstructed, before any
    // perturbation. All other callers, including the mirror, pass no pointer.
    for light in ["landscape", "a3t_solid_lighting"] {
        let start = format!("metal::float4 {light}(");
        if light.starts_with("a3t") && !source.contains(&start) {
            continue;
        }
        assert_eq!(source.matches(&start).count(), 1);
        let pos = source.find(&start).unwrap();
        let body = source[pos..].split_once("\n}").unwrap().0;
        let args = body.find("\n) {").unwrap();
        let normal = "    n_28 = _e22;";
        assert!(body.contains("metal::float3 _e22 = district_normal("));
        assert_eq!(body.matches(normal).count(), 1);
        let at = pos + body.find(normal).unwrap() + normal.len();
        source.insert_str(
            at,
            "\n    if (cityUp != nullptr) *cityUp = metal::abs(n_28.y);",
        );
        source.insert_str(pos + args, ", thread float* cityUp = nullptr");
    }
    for (entry, surface, color) in [
        ("land_fsOutput land_fs", "s_8", "_e1"),
        ("facade_fsOutput facade_fs", "_e4", "_e5"),
        ("facade_fsOutput mixed_facade_fs", "_e4", "_e5"),
        ("k14_fsOutput k14_fs", "_e4", "_e5"),
        ("facade_fsOutput a3t_solid_fs", "_e4", "_e5"),
    ] {
        let name = format!("fragment {entry}(");
        if !source.contains(&name)
            && (entry.contains("mixed_") || entry.contains("k14_") || entry.contains("a3t_"))
        {
            continue;
        }
        assert_eq!(source.matches(&name).count(), 1, "entry {name}");
        let pos = source.find(&name).unwrap();
        let body = &source[pos..].split_once("\n}").unwrap().0;
        let output = entry.split_once(' ').unwrap().0;
        let target = format!("    return {output} {{ {color} }};");
        assert!(body.contains(&format!("Surface {surface} = ")));
        let at = pos + body.find(&target).unwrap_or_else(|| panic!("exit {entry}"));
        let call = pos + body.find(&format!("    metal::float4 {color} = ")).unwrap();
        let args =
            pos + body.find("_buffer_sizes);").expect("lighting arguments") + "_buffer_sizes".len();
        assert!(call < args && args < at);
        let packed = !entry.contains("land_fs");
        source.insert_str(
            at,
            &format!("    if (g.canopy_origin.y > 0.0f) {color}.w = city_mask({surface}, faceUp, {packed});\n"),
        );
        source.insert_str(args, ", &faceUp");
        source.insert_str(call, "    float faceUp = 1.0f;\n");
    }
    // Exhaust is additive in RGB and normally leaves destination alpha
    // unchanged. Invalidate this draw without changing its RGB factors.
    let plume = source
        .find("    return plume_fsOutput {")
        .expect("plume exit");
    let end = plume + source[plume..].find("), 0.0) };").expect("additive alpha");
    source.replace_range(end + 3..end + 6, "g.canopy_origin.y");
    source
}
