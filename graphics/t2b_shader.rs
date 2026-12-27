//! Generate additional primary fragments from the original RT library.
//! Never replace the source entry, which is still used by mirrors and W4.
const COMMON: &str = r#"
// The sign of alpha relative to 128 identifies the visible opaque owner.
// Distance from 128 encodes temporal confidence, not an object class.
inline float t2b_world(float reactive) {
    return (128.0f + 127.0f * (1.0f - metal::saturate(reactive))) / 255.0f;
}
inline metal::float4 t2b_store(metal::float4 c, float a) {
    return metal::float4(c.rgb, a);
}
inline metal::float4 t2b_exhaust(metal::float4 c) {
    float energy = metal::max(c.x,metal::max(c.y,c.z));
    return metal::float4(c.rgb, metal::saturate(energy * 4.0f));
}
inline float t2b_city(Surface s, constant Globals& g) {
    // Mixed pages contain traffic-independent vertex animation. Use the
    // actual authoring part, even when pure35 coalesces with another run.
    float part = s.part;
    // Inland water and spray carry moving normals and reflections.
    if (part == 7.0f) return t2b_world(0.94f);
    if (part != 3.5f && part != 8.0f) {
        bool animated = (part == 4.0f && s.paint.w == 2.0f) || part == 5.0f || part == 6.0f ||
            (part > 9.5f && part < 58.0f) || (part >= 70.0f && part < 84.0f) ||
            part == 87.0f || part == 88.0f || part >= 91.0f;
        return t2b_world(animated ? 1.0f : 0.72f);
    }
    float k = metal::rint(s.paint.w);
    bool glazing = part == 8.0f || (k >= 32.0f && k <= 35.0f) || k == 37.0f ||
                   k == 49.0f || (k >= 54.0f && k <= 60.0f) || k == 63.0f;
    float d = metal::length(s.p - g.eye.xyz);
    float nearBias = 1.0f - metal::smoothstep(300.0f,1350.0f,d);
    float base = (glazing ? 0.16f : 0.055f) + 0.16f * nearBias;
    // A tile gated at center distance reach + radius spans
    // [reach,reach+2*radius]. Include the entire 350 m audit envelope.
    // Rim extra gates can retire before 5 km. These are soft responses,
    // independent of phase. The actual geometry cuts remain in 294.
    float inner = metal::max(2500.0f-d, d-3200.0f);
    float outer = metal::max(4000.0f-d, d-5000.0f);
    float transition = 1.0f-metal::smoothstep(40.0f,220.0f,metal::min(inner,outer));
    return t2b_world(metal::mix(base,metal::max(base,0.31f),transition));
}
inline float t2b_sky(float transmittance,constant Globals& g) {
    float h = g.origin.y+g.eye.y;
    float cloud = metal::saturate(1.0f-transmittance);
    float nearCloud = metal::smoothstep(650.0f,1660.0f,h) *
                      (1.0f-metal::smoothstep(3760.0f,5200.0f,h));
    return t2b_world(0.42f + cloud*(0.24f+0.24f*nearCloud));
}
// Two blend sources, one existing BGRA8 attachment. Keep source-one opacity
// for RGB, including thin layers. Never manufacture rigid depth for glass.
struct T2cLayer {
    metal::float4 signal [[color(0), index(0)]];
    metal::float4 original [[color(0), index(1)]];
};
struct T2cMist {
    metal::float4 signal [[color(0), index(0)]];
    metal::float4 original [[color(0), index(1)]];
    float z [[depth(any)]];
};
inline T2cLayer t2c_layer(metal::float4 c, bool canopy) {
    float a = metal::saturate(c.a);
    float t = 1.0f - a;
    float response = canopy && a > 0.0f ? 1.0f : 1.0f - (t*t)*(t*t);
    return {metal::float4(c.rgb,response), metal::float4(0.0f,0.0f,0.0f,a)};
}
inline T2cMist t2c_mist(metal::float4 c, float z) {
    T2cLayer pair = t2c_layer(c,false);
    return {pair.signal,pair.original,z};
}
"#;
pub(super) fn entries(src: &str) -> String {
    let mut dest = String::from(COMMON);
    for (fs, alpha) in [
        ("air_fs", "31.0f / 255.0f"),
        ("skin_fs", "31.0f / 255.0f"),
        ("land_fs", "t2b_city(s_8,g)"),
        ("facade_fs", "t2b_city(_e4,g)"),
        ("mixed_facade_fs", "t2b_city(_e4,g)"),
        ("k14_fs", "t2b_city(_e4,g)"),
        ("a3t_solid_fs", "t2b_city(_e4,g)"),
        ("terrain_fs", "t2b_world(0.17f)"),
        ("ridge_fs", "t2b_world(0.17f)"),
        ("tree_fs", "t2b_world(0.52f)"),
        ("sea_fs", "t2b_world(0.94f)"),
        ("sky_fs", "t2b_sky(layer.w,g)"),
        // The negative edge of the existing +/-1 rejection band. Blending
        // towards 128 can erase the marker but cannot invent a velocity.
        ("traffic_fs", "127.0f / 255.0f"),
        ("plume_fs", ""),
    ] {
        let signature = format!(" {fs}(");
        let mut headers = src
            .lines()
            .filter(|line| line.starts_with("fragment ") && line.ends_with(&signature));
        let Some(header) = headers.next() else {
            assert_eq!(fs, "mixed_facade_fs", "missing T2b fragment {fs}");
            continue;
        };
        assert!(headers.next().is_none(), "multiple {fs} fragments");
        let output = header.split_whitespace().nth(1).unwrap();
        let prefix = format!("return {output} {{ ");
        let start = src.find(header).unwrap();
        let fragment = src[start..].split_once("\n}").unwrap().0;
        let mut exits = 0usize;
        for line in fragment.lines() {
            if line == header {
                dest.push_str(&line.replace(&signature, &format!(" t2b_{fs}(")));
            } else if let Some((indent, rest)) = line.split_once(&prefix) {
                assert!(indent.trim().is_empty(), "unexpected output shape in {fs}");
                let expression = rest.strip_suffix(" };").unwrap();
                let projected = if fs == "plume_fs" {
                    format!("t2b_exhaust({expression})")
                } else {
                    format!("t2b_store({expression}, {alpha})")
                };
                dest.push_str(&format!("{indent}{prefix}{projected} }};"));
                exits += 1;
            } else {
                assert!(!line.contains("return "), "unhandled output in {fs}");
                dest.push_str(line);
            }
            dest.push('\n');
        }
        assert!(exits > 0);
        dest.push_str("}\n");
    }
    for fs in [
        "canopy_fs",
        "headlights_fs",
        "mist_fs",
        "eddy_fs",
        "obstruction_fs",
    ] {
        transparent(src, fs, &mut dest);
    }
    dest
}

// Use the original shading, clipping and (for mist) depth. Reject a new
// generated return shape at build time rather than changing RGB semantics.
fn transparent(src: &str, fs: &str, dest: &mut String) {
    let header = format!("fragment {fs}Output {fs}(");
    assert_eq!(src.matches(&header).count(), 1, "missing or duplicate {fs}");
    let (_, body) = src.split_once(&header).unwrap();
    let body = body.split_once("\n}").unwrap().0;
    let output = if fs == "mist_fs" {
        "T2cMist"
    } else {
        "T2cLayer"
    };
    dest.push_str(&format!("fragment {output} t2b_{fs}("));
    let mut rest = body;
    let mut exits = 0;
    while let Some((prefix, line)) = rest.split_once("return ") {
        dest.push_str(prefix);
        let (ret, tail) = line.split_once(';').unwrap();
        let val = if fs == "eddy_fs" {
            ret.strip_prefix('{').unwrap().strip_suffix('}').unwrap()
        } else {
            ret.strip_prefix(&format!("{fs}Output {{ "))
                .unwrap()
                .strip_suffix(" }")
                .unwrap()
        };
        if fs == "mist_fs" {
            assert_eq!(val, "_tmp.color, _tmp.z");
            dest.push_str("return t2c_mist(_tmp.color, _tmp.z);");
        } else {
            assert!(val.starts_with("metal::float4(") || val.starts_with("float4("));
            dest.push_str(&format!("return t2c_layer({val},{});", fs == "canopy_fs"));
        }
        exits += 1;
        rest = tail;
    }
    assert!(exits > 0);
    dest.push_str(rest);
    dest.push_str("\n}\n");
}
