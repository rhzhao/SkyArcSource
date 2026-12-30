//! Frozen Dev 294 K14 facade interface (src/gpu/b261/key14.wgsl) for the
//! native libraries. Append k14_vs, k14_fs and k14_clip_fs only. Every
//! original entry and helper stays byte for byte, and the new fragments call
//! the same landscape() with the same textures, buffers and hardware RT.
//! Flat normal and paint come from the first vertex of each triangle, Metal's
//! provoking vertex. Road UV keeps its own perspective interpolation at loc6.

fn section<'a>(src: &'a str, start: &str, end: &str) -> &'a str {
    assert_eq!(src.matches(start).count(), 1, "K14 expected one {start}");
    let (_, body) = src.split_once(start).unwrap();
    let (body, _) = body
        .split_once(end)
        .unwrap_or_else(|| panic!("K14 missing {end}"));
    body
}

fn replace(src: &str, marker: &str, value: &str) -> String {
    assert_eq!(src.matches(marker).count(), 1, "K14 expected one {marker}");
    src.replacen(marker, value, 1)
}

const OCCLUSION: &str = "    metal::float2 occlusion [[user(loc5), center_perspective]];\n";
const ROAD: &str = "    metal::float2 road [[user(loc6), center_perspective]];\n";

fn flat(src: &str) -> String {
    let out = replace(
        src,
        "n [[user(loc1), center_perspective]]",
        "n [[user(loc1), flat]]",
    );
    replace(
        &out,
        "paint [[user(loc2), center_perspective]]",
        "paint [[user(loc2), flat]]",
    )
}

fn vertex(src: &str) -> String {
    // Output struct and entry. facade_vsInput stays shared with facade_vs.
    let body = section(src, "struct facade_vsOutput {", "\n}\n");
    let body = replace(&flat(body), OCCLUSION, &format!("{OCCLUSION}{ROAD}"));
    let body = replace(&body, " facade_vs(", " k14_vs(").replace("facade_vsOutput", "k14_vsOutput");
    let body = replace(&body, "_tmp.occlusion }", "_tmp.occlusion, _tmp.paint.xy }");
    format!("struct k14_vsOutput {{{body}\n}}\n")
}

fn fragment(src: &str, from: &str, to: &str) -> String {
    let body = section(src, &format!("struct {from}Input {{"), "\n}\n");
    // Occlusion is rebuilt from the flat part, exactly as k14_surface().
    let body = replace(&flat(body), OCCLUSION, ROAD);
    let body = replace(&body, &format!(" {from}("), &format!(" {to}("))
        .replace(&format!("{from}Input"), &format!("{to}Input"))
        .replace(&format!("{from}Output"), &format!("{to}Output"));
    let v = section(&body, &format!("{to}Input "), " [[stage_in]]").to_owned();
    let body = replace(
        &body,
        &format!("{v}.paint,"),
        &format!(
            "metal::float4(({v}.paint.w >= 24.0 && {v}.paint.w <= 27.0) ? {v}.road : {v}.paint.xy, {v}.paint.zw),"
        ),
    );
    let body = replace(
        &body,
        &format!("{v}.occlusion }}"),
        &format!("metal::float2({v}.part - 3.5) }}"),
    );
    assert_eq!(body.matches(" = landscape(").count(), 1, "K14 {from} lighting");
    format!("struct {to}Input {{{body}\n}}\n")
}

pub(super) fn apply(src: &str) -> String {
    assert!(!src.contains("k14_"), "K14 already installed");
    format!(
        "{src}\n// K14 (Dev 294), part 3.5 facades only.\n{}{}{}",
        vertex(src),
        fragment(src, "facade_fs", "k14_fs"),
        fragment(src, "facade_clip_fs", "k14_clip_fs"),
    )
}
