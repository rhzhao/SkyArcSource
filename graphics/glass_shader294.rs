//! Frozen Dev 294 A3T Solid. Append the dusk/sunset main-view entries only.
//! Original façade, shadow and mirror entries keep their bindings and code.
//! Each library supplies its own lighting and reflection functions, including
//! the native intersection path for RT and the raster path when RT is off.

fn section<'a>(src: &'a str, start: &str, end: &str) -> &'a str {
    let (_, body) = src
        .split_once(start)
        .unwrap_or_else(|| panic!("A3T missing {start}"));
    let (body, _) = body
        .split_once(end)
        .unwrap_or_else(|| panic!("A3T missing {end}"));
    body
}

fn replace(src: &str, marker: &str, value: &str) -> String {
    assert_eq!(src.matches(marker).count(), 1, "A3T expected one {marker}");
    src.replacen(marker, value, 1)
}

pub(super) fn extend(src: &str) -> String {
    assert!(!src.contains("a3t_"), "A3T already installed");
    let vs = section(src, "struct facade_vsOutput {", "\n}\n");
    let stable = replace(vs, "clip [[position]]", "clip [[position, invariant]]")
        .replace("facade_vsOutput", "A3tStable");
    let stable = replace(
        &stable,
        " A3tStable facade_vs(",
        " A3tStable a3t_stable_vs(",
    );
    // Clone the final K14 Pack entry after key294::apply. Match its flat
    // attributes and interpolated road UV exactly, including location IDs.
    let vs = section(src, "struct k14_vsOutput {", "\n}\n");
    assert!(vs.contains("n [[user(loc1), flat]]") && vs.contains("paint [[user(loc2), flat]]"));
    assert!(vs.contains("road [[user(") && vs.contains("_tmp.paint.xy"));
    let owner = replace(vs, "clip [[position]]", "clip [[position, invariant]]")
        .replace("k14_vsOutput", "A3tOwner");
    let owner = replace(&owner, " k14_vs(", " a3t_owner_vs(");
    let owner = replace(
        &owner,
        ") {\n    const Facade ",
        r#", uint i [[vertex_id]]
, device const uint* a3t_mask [[buffer(9)]]
) {
    const Facade "#,
    );
    let input = section(&owner, "const Facade ", " = {");
    // Mask is [number of payload words, index of first word, payload...].
    // GPU indices are batch-relative after the final K14 remap.
    let owner = replace(
        &owner,
        "    return A3tOwner { _tmp.clip,",
        &format!(
            r#"    metal::float4 a3t_clip = _tmp.clip;
    if ({input}.normal_material.w == 37 && {input}.u > 0.103f) {{
        uint word = i >> 5u;
        uint first = a3t_mask[1];
        if (word >= first && word - first < a3t_mask[0]) {{
            if ((a3t_mask[2u + word - first] & (1u << (i & 31u))) != 0u) {{
                a3t_clip = metal::float4(0.0, 0.0, -1.0, 1.0);
            }}
        }}
    }}
    return A3tOwner {{ a3t_clip,"#
        ),
    );

    // Use only the framed path of the existing pane. Multiply occupied
    // emission before Fresnel, fog and tone mapping, never the reflection.
    let glass = section(
        src,
        "metal::float3 facade_glass(",
        "\n    }\n    metal::float2 cells =",
    );
    let glass = replace(glass, "bool framed,", "float a3t_gain,");
    let glass = replace(&glass, "    if (framed) {", "    {");
    let glass = replace(&glass, " * occupied)", " * (occupied * a3t_gain))");
    assert!(glass.contains("metal::smoothstep(0.103, 0.131, tint_3.x)"));
    assert!(glass.contains("city_reflection("));

    // Dev a3t_solid_fs clones exactly the prefix ending at 'light'. Reuse
    // the matching generated fragment signature and texture/RT arguments.
    let light = section(
        src,
        "metal::float4 landscape(",
        "\n    if (s_23.part == 7.0) {\n        float _e336",
    );
    assert!(light
        .trim_end()
        .ends_with("float light_5 = _e93 ? 1.0 : ((0.9 + (0.1 * _e320)) * _e325);"));
    // Naga puts unused declarations for the water/terrain suffix up front.
    let (head, suffix) = light
        .split_once("    float foam_1 =")
        .expect("A3T water declarations");
    let (_, suffix) = suffix
        .split_once("    float contact_1 = 1.0;")
        .expect("A3T terrain declarations");
    let light = [head.trim_end(), suffix].concat();
    let call = section(src, "metal::float3 _e2470 = n_28;", "return _e2479;");
    let call = replace(call, "facade_glass(", "a3t_solid_glass(");
    let call = replace(&call, "material_1 == 37.0,", "a3t_gain,");
    assert!(call.contains("fog(_e2476, s_23.p,") && call.contains("tonemap(_e2478)"));
    let fs = section(src, "fragment facade_fsOutput facade_fs(", "\n}\n");
    let fs = replace(fs, " = landscape(", " = a3t_solid_lighting(");
    format!(
        r#"{src}

// A3T Solid (Dev 294), opaque main-view glazing only.
struct A3tStable {{{stable}
}}
struct A3tOwner {{{owner}
}}
metal::float3 a3t_solid_glass({glass}
    }}
}}
metal::float4 a3t_solid_lighting({light}
    float a3t_gain = 1.0 - metal::smoothstep(3200.0, 4000.0, dist_19);
    metal::float3 _e2470 = n_28;{call}return _e2479;
}}
fragment facade_fsOutput a3t_solid_fs({fs}
}}
"#
    )
}
