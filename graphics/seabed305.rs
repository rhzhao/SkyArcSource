// Build-only diagnostic derivative. Keep the shared bed, water_shadow,
// reflected-hit path and every dynamic binding exactly as in this Day file.
fn one<'a>(src: &'a str, start: &str) -> &'a str {
    assert_eq!(src.matches(start).count(), 1, "missing/ambiguous {start}");
    let body = &src[src.find(start).unwrap()..];
    &body[..body.find("\n}\n").expect("AP5 function end") + 2]
}

pub(super) fn twin(mut src: String) -> String {
    assert!(!src.contains("ap5_"));
    assert_eq!(src.matches("\nvertex ").count(), 1);
    assert_eq!(src.matches("\nfragment ").count(), 1);
    let bed = one(&src, "float bed(\n");
    let shadow = one(&src, "float water_shadow(\n");
    let vs = one(&src, "vertex sea_vsOutput sea_vs(\n");
    let fs = one(&src, "fragment sea_fsOutput t2b_sea_fs(\n");
    assert_eq!(bed.matches("height_tex.read(").count(), 4);
    assert_eq!(shadow.matches("bed(").count(), 2);
    assert_eq!(vs.matches("bed(").count(), 1);
    assert_eq!(fs.matches("water_shadow(").count(), 1);
    assert!(vs.contains("bed(xy_2, height_tex)"));
    assert!(fs.contains("water_shadow(_e575.xyz + s_9.p, g, height_tex, ridge_mask)"));
    assert!(src.find(shadow).unwrap() < src.find(vs).unwrap());
    let (prefix, tail) = bed.split_once("    metal::float4 _e25 = ").expect("AP5 height tap");
    // Fail closed on a different diagonal, coordinate or expression order.
    assert_eq!(tail, r#"height_tex.read(metal::uint2(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::uint2(m + metal::int2(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::uint2(m + metal::int2(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::uint2(m + metal::int2(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0) ? ((e + ((c_25 - e) * (1.0 - d_6.x))) + ((b_3 - e) * (1.0 - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}"#);
    let mut local = prefix.replace("float bed(", "float ap5_bed(");
    local.push_str(r#"    bool upper = ((d_6.x + d_6.y) > 1.0);
    metal::int2 corner = upper ? (m + metal::int2(1)) : m;
    float anchor = height_tex.read(metal::uint2(corner), 0).x;
    metal::float4 _e33 = height_tex.read(metal::uint2(m + metal::int2(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::uint2(m + metal::int2(0, 1)), 0);
    float c_25 = _e41.x;
    return upper ? ((anchor + ((c_25 - anchor) * (1.0 - d_6.x))) + ((b_3 - anchor) * (1.0 - d_6.y))) : ((anchor + ((b_3 - anchor) * d_6.x)) + ((c_25 - anchor) * d_6.y));
}

"#);
    local.push_str(&shadow.replace("water_shadow(", "ap5_shadow(").replace("bed(", "ap5_bed("));
    local.push_str("\n\n");
    local.push_str(&vs.replace("bed(", "ap5_bed("));
    let fs2 = fs.replace("water_shadow(", "ap5_shadow(");
    src = src.replace(vs, &local).replace(fs, &fs2);
    assert_eq!(src.matches("ap5_bed(").count(), 4);
    assert_eq!(src.matches("ap5_shadow(").count(), 2);
    src
}
