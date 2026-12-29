//! Approved input domain: the completed Arc07 iOS A1 367 ds_sun source.
//! No time selection, filesystem, build variables, resource changes or side effects.
//! Apply after clear305::append_dusk. This is a build-time MSL experiment.
const CALL: &str = "    CityHit _e60 = city_query(p_30 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);";
const DISTANCE: &str = "    float town_distance = dusk_shadow_distance(p_30 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, nativeScene);";
const FADE: &str = "metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d)";
const HELPER: &str = r#"static __attribute__((noinline)) float dusk_shadow_distance(
    metal::float3 origin,
    metal::float3 sun,
    metal::raytracing::primitive_acceleration_structure scene
) {
    using namespace metal::raytracing;
    ray r;
    r.origin = origin;
    r.direction = sun;
    r.min_distance = 0.58f;
    r.max_distance = 1150.0f;
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(true);
    auto first = tracer.intersect(r, scene);
    if (first.type == intersection_type::none) return 1150.0f;
    if (first.distance <= (0.84 * 1150.0)) return first.distance;
    tracer.accept_any_intersection(false);
    auto nearest = tracer.intersect(r, scene);
    if (nearest.type == intersection_type::none) return 1150.0f;
    return nearest.distance;
}

"#;

pub fn transform(base: &str, mode: &str) -> String {
    let helper = match mode {
        "scalar" => HELPER.to_owned(),
        // nativeScene is a primitive AS with one opaque triangle descriptor.
        // Preserve the default opacity and two-sided intersection settings.
        "tri" => HELPER.replace(
            "    intersector<triangle_data> tracer;",
            "    intersector<> tracer;\n    tracer.assume_geometry_type(geometry_type::triangle);",
        ),
        _ => panic!("dusk boundary mode must be scalar or tri"),
    };
    assert!(!base.contains("dusk_shadow_distance"));
    for (token, count) in [
        ("float town_sun(\n", 1),
        (CALL, 1),
        (FADE, 1),
        ("    float _e39 = 0.24f;\n    uint packed_2 = (_e39 > 0.5) ? (limits & 4095u) : (limits >> 12u);", 1),
        ("    float _e12 = 1.0f;\n    if (_e12 < 0.5) {\n        return miss;\n    }\n    if (shadow) {", 1),
        ("metal::float2 _e16 = nativeAny(p_19, ray_3, limit_2, 0.58, nativeScene);", 1),
        ("if (_e16.x <= (0.84 * limit_2))", 1),
        ("metal::float2 _e31 = nativeHit(p_19, ray_3, limit_2, 0.58, nativeScene);", 1),
        ("tracer.accept_any_intersection(true);", 1),
        ("if (hit.type == intersection_type::none) return metal::float2(rayBound_1, -1.0f);", 1),
        ("if (hit.type == intersection_type::none) return metal::float2(rayBound_2, -1.0f);", 1),
        ("= o3_landscape(", 3),
        ("&& !o3_unread)", 2),
        ("vertex grove_pre_vsOutput grove_pre_vs(", 1),
        ("fragment void t2b_leaf_mask_fs(", 1),
    ] {
        assert_eq!(base.matches(token).count(), count, "unexpected ds_sun anchor {token}");
    }
    let mut out = base.replace(CALL, DISTANCE).replace(FADE, "metal::smoothstep(0.84 * 1150.0, 1150.0, town_distance)");
    out.insert_str(out.find("float town_sun(\n").unwrap(), &helper);
    out
}
