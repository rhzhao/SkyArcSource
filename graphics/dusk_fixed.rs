//! iOS Arc07 A1. Apply to the reviewed Sun city source before leaf append.
//! This offline transform also accepts the exact joined 367 ds_sun.metal.
//! The source check intentionally rejects other periods and other variants.

fn once(s: &str, text: &str) -> usize {
    assert_eq!(s.matches(text).count(), 1, "unexpected MSL anchor {text:?}");
    s.find(text).unwrap()
}

fn reviewed(s: &str) {
    // FNV-1a over Metal source text only. Re-audit callers and the explicit
    // LOD call tree before adding *any* producer to this closed set.
    let stamp = s.bytes().fold(0xcbf29ce484222325_u64, |a, b| {
        (a ^ u64::from(b)).wrapping_mul(0x100000001b3)
    });
    assert!(
        matches!(
            (s.len(), stamp),
            (553_756, 0xea72d424726e8c22) | (560_253, 0xbbbf6a0cd025f264)
        ),
        "expected approved 367 iOS Sun city MSL before or after Leaf"
    );

    // All four write the material before the Surface copy. Only the mixed
    // entry reconstructs position and normals in the incoming geometry frame.
    assert_eq!(s.matches("o3_landscape(").count(), 4);
    assert_eq!(s.matches("a3t_solid_lighting(").count(), 2);
    assert_eq!(s.matches("o3_forward(").count(), 2);
    once(s, "const O3Town o3 = o3_forward(s_23, p_80, n_28,");
    for (entry, call) in [
        ("t2b_facade_fs", "o3_landscape(_e4, _e4.part, g,"),
        ("t2b_k14_fs", "o3_landscape(_e4, _e4.part, g,"),
        ("t2b_mixed_facade_fs", "o3_landscape(_e4, s_16.part, g,"),
        ("t2b_a3t_solid_fs", "a3t_solid_lighting(_e4, _e4.part, g,"),
    ] {
        let start = once(s, &format!(" {entry}(\n"));
        let body = s[start..].split_once("\n}").unwrap().0;
        once(
            body,
            &format!("f_2.part = 3.5;\n    Surface _e4 = f_2;\n    metal::float4 _e5 = {call}"),
        );
        once(body, "t2b_store(_e5, t2b_city(_e4,g))");
    }
}

fn body(s: &str, head: &str) -> usize {
    let i = once(s, head);
    i + s[i..].find(") {\n").unwrap() + 4
}

// O3Town::color.xyz carries pre-fog radiance in both cases. Each early
// material still returns immediately. The complete flag skips the ordinary
// ground term, so only the identical, explicit-LOD fog and tonemap reconverge.
fn common_exit(s: &mut String) {
    let start = body(s, "inline O3Town o3_forward(\n");
    let end = once(s, "return O3Town { metal::float4(c_23, 0.0), false };");
    let mut lines = s[start..end].lines();
    let mut out = String::new();
    let mut n = 0;
    while let Some(line) = lines.next() {
        if let Some((lhs, arg)) = line.split_once(" = fog(") {
            let var = lhs.trim().strip_prefix("metal::float3 ").unwrap();
            let expr = arg
                .strip_suffix(", s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);")
                .unwrap();
            let ret = lines
                .next()
                .unwrap()
                .trim()
                .strip_prefix("metal::float4 ")
                .unwrap()
                .strip_suffix(&format!(" = tonemap({var});"))
                .unwrap();
            assert_eq!(
                lines.next().unwrap().trim(),
                format!("return O3Town {{ {ret}, true }};")
            );
            let pad = &lhs[..lhs.len() - lhs.trim_start().len()];
            out.push_str(&format!(
                "{lhs} = {expr};\n{pad}return O3Town {{ metal::float4({var}, 0.0), true }};\n"
            ));
            n += 1;
        } else {
            out.push_str(line);
            out.push('\n');
        }
    }
    assert_eq!(n, 9);
    assert!(!out.contains("fog(") && !out.contains("tonemap("));
    s.replace_range(start..end, &out);

    let i = body(s, "inline metal::float4 o3_landscape(\n") + "    s_23.part = 3.5f;\n".len();
    s.insert_str(i, "    bool o3_resolved = false;\n");
    let old = "if (o3.complete) { return o3.color; }";
    let j = once(s, old);
    s.replace_range(j..j + old.len(), "o3_resolved = o3.complete;");
    let k = j + once(
        &s[j..],
        "    if (landing_1) {\n        float _e3141 = gear_contact(",
    );
    let l = k + once(&s[k..], "    metal::float3 _e3162 = fog(lit_9, s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);\n    metal::float4 _e3163 = tonemap(_e3162);\n    return _e3163;");
    once(&s[k..l], "metal::float3 lit_9 = _e3151 * ");
    let mut tail = String::from("    metal::float3 lit_9 = c_23;\n    if (!o3_resolved) {\n");
    for line in s[k..l].replace("metal::float3 lit_9 =", "lit_9 =").lines() {
        tail.push_str("    ");
        tail.push_str(line);
        tail.push('\n');
    }
    tail.push_str("    }\n");
    s.replace_range(k..l, &tail);
}

/// `share_fog=false` isolates propagation of existing 3.5 constants for A/B.
/// `true` additionally moves the identical fog+tonemap to one common exit.
pub fn specialize(s: &str, share_fog: bool) -> String {
    reviewed(s);
    let mut out = s.to_owned();
    for head in [
        "inline O3Town o3_forward(\n",
        "inline metal::float4 o3_landscape(\n",
        "metal::float4 a3t_solid_lighting(\n",
    ] {
        let i = body(&out, head);
        if head.contains("a3t_solid_lighting") {
            out.insert_str(i, "    geometry_part = 3.5f;\n");
        }
        out.insert_str(i, "    s_23.part = 3.5f;\n");
    }
    if share_fog {
        common_exit(&mut out);
    }
    out
}
