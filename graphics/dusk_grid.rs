//! Opt-in 367 primary library mutation, applied last (after A01 or A11).
//! All potentially nonempty queries still use unchanged hardware rays.
const HELPER: &str = r#"inline bool dusk_grid_empty(metal::float3 o, float reach, constant Globals& g,
                            device const metal::float4* blocks, constant _mslBufferSizes& sizes) {
    // Bit tests stay defined under fast math. Bound both casts before use.
    if (metal::any((as_type<metal::uint3>(o) & 0x7fffffffu) > 0x47800000u) ||
        as_type<uint>(reach) > 0x448fc000u) return false;
    if (as_type<uint>(g.canopy_origin.x) >= 0x4b800000u) return false;
    uint base = uint(g.canopy_origin.x);
    if (base < 606217u || float(base) != g.canopy_origin.x) return false;
    uint prefix = base * 16u;
    uint bytes = sizes.size14;
    if (bytes < prefix + 524288u || bytes > prefix + 8388608u ||
        ((bytes - prefix) & 1023u) != 0u) return false;
    metal::float2 uv = (o.xy + o.z * metal::float2(-0.46f, 0.162f)
                        + metal::float2(16384.0f, 4096.0f)) * 0.5f;
    // Unsigned IEEE bits reject negative, nonfinite and out-of-range UVs.
    if (metal::any(as_type<metal::uint2>(uv) >= metal::uint2(0x46800000u, 0x45800000u))) return false;
    metal::uint2 c = metal::uint2(uv);
    if (c.x >= 16384u || c.y >= 4096u) return false;
    uint k = (c.x >> 4u) + ((c.y >> 4u) << 10u);
    if (k >= 262144u) return false;
    device const uint* grid = reinterpret_cast<device const uint*>(blocks + base);
    uint page = (grid[k >> 1u] >> ((k & 1u) * 16u)) & 65535u;
    if (page == 0u) return true;
    uint i = 131072u + ((page - 1u) << 8u) + ((c.y & 15u) << 4u) + (c.x & 15u);
    if (i >= ((bytes - prefix) >> 2u)) return false;
    uint span = grid[i];
    float lo = float(span >> 16u) - 32768.0f;
    float hi = float(span & 65535u) - 32768.0f;
    return lo > o.z || hi < o.z - reach * 0.899f;
}

"#;

fn change(s: &mut String, old: &str, new: &str, n: usize) {
    assert_eq!(
        s.matches(old).count(),
        n,
        "unexpected 367 grid source: {old}"
    );
    *s = s.replace(old, new);
}

pub(super) fn specialize(mut s: String) -> String {
    assert!(
        !s.contains("dusk_grid_empty")
            && !s.contains("dusk_empty_corridor")
            && !s.contains("dusk_ray_")
    );
    // Naga names the byte lengths by resource index. Only the first word
    // is supplied for blocks. Never guess its name from the product variant.
    let header = "struct _mslBufferSizes {";
    assert_eq!(s.matches(header).count(), 1, "Dusk grid size declaration");
    let fields = s
        .split_once(header)
        .unwrap()
        .1
        .split_once("\n};")
        .unwrap()
        .0;
    let first = match fields {
        "\n    uint size13;\n    uint size16;\n    uint size18;" => "size13",
        "\n    uint size14;\n    uint size17;\n    uint size19;" => "size14",
        _ => panic!("unexpected Dusk grid buffer layout: {fields}"),
    };
    let helper = HELPER.replace("sizes.size14", &format!("sizes.{first}"));
    for key in [
        "float _e39 = 0.24f;\n    uint packed_2 = (_e39 > 0.5) ? (limits & 4095u) : (limits >> 12u);",
        "float _e30 = blocks[cell_2.x + (768u * cell_2.y)].z;",
        "metal::float4 _e57 = g.sun;\n    CityHit _e60 = city_query(p_30 +",
        "metal::float4 _e119 = g.sun;\n    metal::float3 sun_8 = _e119.xyz;",
        "metal::float2 _e16 = nativeAny(p_19, ray_3, limit_2, 0.58, nativeScene);",
        "if (_e16.x <= (0.84 * limit_2))",
        "metal::float2 _e31 = nativeHit(p_19, ray_3, limit_2, 0.58, nativeScene);",
        "metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d)",
    ] {
        assert_eq!(s.matches(key).count(), 1, "Dusk contract changed: {key}");
    }
    for id in [1, 2] {
        for expr in [
            format!("r.origin = rayStart_{id};"),
            format!("r.direction = rayVector_{id};"),
            format!("r.min_distance = rayBias_{id};"),
            format!("r.max_distance = metal::max(rayBound_{id}, rayBias_{id} + 0.001f);"),
        ] {
            assert_eq!(s.matches(&expr).count(), 1, "native ray changed: {expr}");
        }
    }
    change(
        &mut s,
        "float town_sun(\n",
        &format!("{helper}float town_sun(\n"),
        1,
    );
    let town = "    CityHit _e60 = city_query(p_30 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);";
    let test = "    if (dusk_grid_empty(p_30 + metal::float3(0.0, 0.12, 0.0), 1150.0f, g, blocks, _buffer_sizes)) return 1.0f;";
    change(&mut s, town, &format!("{test}\n{town}"), 1);
    let head = "float detail_sun(\n    metal::float3 p_38,\n    float dist_11,\n    constant Globals& g,\n    metal::raytracing::primitive_acceleration_structure nativeScene";
    change(&mut s, head, &format!("{head},\n    device const metal::float4* blocks,\n    constant _mslBufferSizes& _buffer_sizes"), 1);
    let query = "    metal::float2 _e130 = nativeAny(p_38 + (sun_8 * 0.017), sun_8, field_2 ? 495.0 : 190.0, field_2 ? 0.58 : 0.07, nativeScene);";
    let test = "    if (dusk_grid_empty(p_38 + (sun_8 * 0.017), field_2 ? 495.0f : 190.0f, g, blocks, _buffer_sizes)) return 1.0f;";
    change(&mut s, query, &format!("{test}\n{query}"), 1);
    let n = if s.contains("inline metal::float4 o3_landscape(") {
        3
    } else {
        2
    };
    assert_eq!(s.matches("detail_sun(").count(), 3 + n);
    for (args, count) in [
        ("p_80, dist_19", n),
        ("water_world, dist_20", 1),
        ("floor_1, dist_20", 1),
    ] {
        change(
            &mut s,
            &format!("detail_sun({args}, g, nativeScene)"),
            &format!("detail_sun({args}, g, nativeScene, blocks, _buffer_sizes)"),
            count,
        );
    }
    s
}
