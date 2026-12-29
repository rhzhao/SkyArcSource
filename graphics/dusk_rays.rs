//! Optional ordinary iOS A1 experiments. Run after clear305 specialization.
//! No new PSO or buffer. The CPU scene publishes blocks and nativeScene together.
use std::env;

#[derive(Clone, Copy, PartialEq)]
pub(super) enum Mode { Off, Detail, Tail, Both, Closest }

pub(super) fn requested(target: &str, temporal: bool) -> Mode {
    const KEY: &str = "SKYARC_A1_DUSK_RAYS";
    println!("cargo:rerun-if-env-changed={KEY}");
    let mode = match env::var(KEY).as_deref() {
        Err(env::VarError::NotPresent) | Ok("0") => return Mode::Off,
        Ok("detail") => Mode::Detail,
        Ok("tail") => Mode::Tail,
        Ok("both") => Mode::Both,
        Ok("closest") => Mode::Closest,
        _ => panic!("{KEY} expects 0, detail, tail, both or closest"),
    };
    assert!(temporal && target == "aarch64-apple-ios"
        && cfg!(all(feature = "apple-native", feature = "a1-flight",
            not(any(feature = "jitter-lab", feature = "a1-bake", feature = "moire-dev", feature = "dev")))),
        "{KEY} requires ordinary iOS A1");
    mode
}

fn swap(src: &mut String, from: &str, to: &str) {
    assert_eq!(src.matches(from).count(), 1, "dusk ray source drift: {from}");
    let i = src.find(from).unwrap();
    src.replace_range(i..i + from.len(), to);
}

// The high 12 bits bound every triangle hit at q + t * sun, 0.58..1150 m.
// The 20-cell guard ring, clamped off-map probes and saturated heights
// always take the original ray. Keep an additional metre of height margin.
const EMPTY: &str = r#"inline bool dusk_empty_corridor(metal::float3 q, device const metal::float4* blocks) {
    metal::float2 uv = (q.xz + metal::float2(24576.0f)) / 64.0f;
    metal::uint2 c = metal::uint2(metal::clamp(uv, metal::float2(0.0f), metal::float2(767.0f)));
    uint bound = static_cast<uint>(blocks[c.x + 768u * c.y].z) >> 12u;
    return bound < 4095u && q.y >= float(bound) - 7.0f;
}

"#;

pub(super) fn specialize(mut src: String, mode: Mode) -> String {
    if mode == Mode::Off { return src; }
    assert!(!src.contains("dusk_empty_corridor") && !src.contains("dusk_ray_"));
    for token in [
        "float _e39 = 0.24f;\n    uint packed_2 = (_e39 > 0.5) ? (limits & 4095u) : (limits >> 12u);",
        "float _e30 = blocks[cell_2.x + (768u * cell_2.y)].z;",
        "metal::float2 _e16 = nativeAny(p_19, ray_3, limit_2, 0.58, nativeScene);",
        "if (_e16.x <= (0.84 * limit_2))",
        "metal::float2 _e31 = nativeHit(p_19, ray_3, limit_2, 0.58, nativeScene);",
        "if (hit.type == intersection_type::none) return metal::float2(rayBound_2, -1.0f);",
        "tracer.accept_any_intersection(true);",
    ] {
        assert_eq!(src.matches(token).count(), 1, "unexpected Dusk contract: {token}");
    }
    if mode != Mode::Closest {
        swap(&mut src, "float town_sun(\n", &format!("{EMPTY}float town_sun(\n"));
    }
    if matches!(mode, Mode::Detail | Mode::Both) {
        // The extra metre goes into the proof only. Both actual ray origins
        // and biases remain untouched. Proof intervals start at 1.087 or
        // 1.597 m and end at 191.017 or 496.017 m, inside the covered span.
        let head = "float detail_sun(\n    metal::float3 p_38,\n    float dist_11,\n    constant Globals& g,\n    metal::raytracing::primitive_acceleration_structure nativeScene";
        swap(&mut src, head, &format!("{head},\n    device const metal::float4* blocks"));
        let query = "    metal::float2 _e130 = nativeAny(p_38 + (sun_8 * 0.017), sun_8, field_2 ? 495.0 : 190.0, field_2 ? 0.58 : 0.07, nativeScene);";
        swap(&mut src, query, &format!("    if (dusk_empty_corridor(p_38 - sun_8, blocks)) return 1.0f;\n{query}"));
        let n = if src.contains("inline metal::float4 o3_landscape(") {3} else {2};
        assert_eq!(src.matches("detail_sun(").count(), 3 + n);
        for (args, count) in [("p_80, dist_19", n), ("water_world, dist_20", 1), ("floor_1, dist_20", 1)] {
            let call = format!("detail_sun({args}, g, nativeScene)");
            assert_eq!(src.matches(&call).count(), count, "unexpected detail receiver");
            src = src.replace(&call, &format!("detail_sun({args}, g, nativeScene, blocks)"));
        }
    }
    if matches!(mode, Mode::Tail | Mode::Both | Mode::Closest) {
        let town = "    CityHit _e60 = city_query(p_30 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);";
        let closest = "    float dusk_ray_distance = nativeHit(p_30 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, 0.58, nativeScene).x;";
        // Offset the certificate, never the actual ray. Any omitted point
        // is at least 1 m past the proof point. Miss still maps to 1150 m.
        let tail = r#"    float dusk_ray_limit = dusk_empty_corridor(p_30 + _e57.xyz * 384.0f, blocks) ? 385.0f : 1150.0f;
    metal::float3 dusk_ray_origin = p_30 + metal::float3(0.0, 0.12, 0.0);
    metal::float2 dusk_ray_any = nativeAny(dusk_ray_origin, _e57.xyz, dusk_ray_limit, 0.58, nativeScene);
    float dusk_ray_distance = 1150.0f;
    if (dusk_ray_any.y >= 0.0f) {
        dusk_ray_distance = dusk_ray_any.x;
        if (dusk_ray_distance > (0.84 * 1150.0)) {
            dusk_ray_distance = nativeHit(dusk_ray_origin, _e57.xyz, 1150.0, 0.58, nativeScene).x;
        }
    }"#;
        swap(&mut src, town, if mode == Mode::Closest { closest } else { tail });
        swap(&mut src, "metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d)",
            "metal::smoothstep(0.84 * 1150.0, 1150.0, dusk_ray_distance)");
    }
    src
}
