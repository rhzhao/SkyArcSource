//! Specialize the final primary program for T2 city pages.
//! `town` moves the material block of part 3.5 into one helper and classifies
//! it once. `glass` skips sun visibility that no later term reads. Material
//! expressions are moved, never rewritten. Anchors fail the build on drift.

const HEAD: &str = "metal::float4 landscape(\n";
const GATE: &str = "if (s_23.part == 3.5) {\n";
const RINT: &str = "float material_1 = metal::rint(s_23.paint.w);\n";
const LIVE: &str = "p_80, n_28, dist_19, footprint_1, light_5, vis_3, c_23";
const UNLIT: [&str; 4] = [
    "if (s_23.paint.w == 51.0) {",
    "if (s_23.paint.w == 52.0) {",
    "if ((s_23.paint.w == 47.0) || (s_23.paint.w == 53.0)) {",
    "if (s_23.paint.w == 49.0) {",
];
// Exclusive classes, in test order: metal, wall, kovik, glazing.
const CLASSES: [&str; 4] = [
    "if (((s_23.paint.w == 33.0) || (s_23.paint.w == 34.0)) || (s_23.paint.w == 35.0)) {",
    "if (((s_23.paint.w >= 38.0) && (s_23.paint.w <= 45.0)) || (material_1 == 64.0)) {",
    "if ((material_1 >= 54.0) && (material_1 <= 60.0)) {",
    "if (((material_1 == 32.0) || (material_1 == 37.0)) || (material_1 == 63.0)) {",
];
const SUN: &str = "    if (!(_e93)) {\n        float _e140 = flight_sun(";
// Both uses of light vanish for finite back-facing normals.
const UNREAD: &str = "    float o3_k = metal::rint(s_23.paint.w);
    bool o3_unread = (s_23.part == 3.5) && ((s_23.paint.w == 47.0) || (s_23.paint.w == 49.0)
        || ((s_23.paint.w >= 51.0) && (s_23.paint.w <= 53.0) && (s_23.paint.w == o3_k))
        || (((o3_k == 32.0) || (o3_k == 37.0) || (o3_k == 59.0) || (o3_k == 63.0))
            && (metal::dot(n_28, g.sun.xyz) <= 0.0)));
";

fn once(s: &str, x: &str) -> usize {
    assert_eq!(s.matches(x).count(), 1, "anchor {x:?}");
    s.find(x).unwrap()
}

fn close(s: &str, brace: usize) -> usize {
    assert_eq!(s.as_bytes()[brace], b'{');
    let mut depth = 0;
    for (i, c) in s.as_bytes()[brace..].iter().enumerate() {
        depth += (*c == b'{') as i32 - (*c == b'}') as i32;
        if depth == 0 {
            return brace + i;
        }
    }
    panic!("unclosed Metal block")
}

fn retarget(mut out: String, mixed: bool) -> String {
    let count = 1 + usize::from(mixed);
    for name in ["t2b_k14_fs", "t2b_mixed_facade_fs"].into_iter().take(count) {
        let p = out.find(&format!(" {name}(\n")).expect("city entry");
        let q = p + out[p..].find("\n}\n").unwrap();
        let at = p + once(&out[p..q], "= landscape(") + 2;
        out.insert_str(at, "o3_");
    }
    assert_eq!(out.matches("= o3_landscape(").count(), count);
    out
}

// These are the only statements moved under the [47, 53] range check.
// A fifth statement outside the four leaves would acquire a new predicate.
fn check_lead(mut lead: &str) {
    for head in UNLIT {
        lead = lead.trim_start();
        assert!(lead.starts_with(head), "unexpected pre-classification statement");
        let end = close(lead, head.len() - 1);
        let leaf = &lead[..end];
        assert_eq!(leaf.matches("return ").count(), 1, "unlit exit");
        assert!(leaf.trim_end().lines().last().unwrap().trim_start().starts_with("return "));
        lead = &lead[end + 1..];
    }
    assert!(lead.trim().is_empty(), "text before material classification");
}

// This checks the closed syntax emitted by the 342 generator. Reject new
// captures or effects instead of treating a by-value parameter as writable.
fn check_town_state(prefix: &str, city: &str, suffix: &str) {
    use std::collections::BTreeSet;
    let separator = |c: char| !c.is_ascii_alphanumeric() && c != '_';
    let names: BTreeSet<_> = city.split(separator).filter(|s| !s.is_empty()).collect();
    let mut captures = BTreeSet::new();
    for line in prefix.lines() {
        if let Some((lhs, _)) = line.split_once(" = ") {
            if let Some((_, var)) = lhs.trim().rsplit_once(' ') {
                if names.contains(var) {
                    captures.insert(var);
                }
            }
        }
    }
    let expected: BTreeSet<_> = LIVE.split(", ").chain(["finish"]).collect();
    assert_eq!(captures, expected, "material captures changed");
    assert!(!suffix.split(separator).any(|s| s == "finish"), "finish escapes");
    let mut writes = [0; 2];
    for s in city.lines().map(str::trim).filter(|s| !s.is_empty()) {
        assert!(!s.contains("++") && !s.contains("--"), "increment in material");
        if (s.starts_with("if (") && s.ends_with(") {")) || s == "}" || s == "} else {" {
            continue;
        }
        assert_eq!(s.matches(';').count(), 1, "unexpected statement {s}");
        if s.starts_with("return ") {
            continue;
        }
        let (lhs, _) = s.split_once(" = ").expect("unexpected material statement");
        match lhs {
            "finish" => writes[0] += 1,
            "c_23" => writes[1] += 1,
            _ => {
                let (kind, name) = lhs.split_once(' ').expect("unexpected write to outer state");
                assert!(matches!(kind, "bool" | "float" | "metal::float2" | "metal::float3" | "metal::float4")
                    && !name.contains(separator) && !expected.contains(name), "new write {lhs}");
            }
        }
    }
    assert_eq!(writes, [5, 2], "material writes changed");
}

// This skip is valid only for these consumers of visibility. Stop generation
// on a changed material gate, a new light use or a different shading normal.
fn check_glass(src: &str, f: &str) {
    let block = |head: &str| {
        let a = once(src, head);
        let brace = a + src[a..].find('{').unwrap();
        &src[a..=close(src, brace)]
    };
    let g = once(f, GATE) + GATE.len();
    let city = &f[g..close(f, g - 2)];
    let unlit = &city[..once(city, RINT)];
    check_lead(unlit);
    once(f, "float vis_3 = 0.0;");
    assert_eq!(unlit.matches("return ").count(), UNLIT.len());
    for name in ["vis_3", "city_1", "jet_1", "share_2"] {
        assert!(!unlit.contains(name), "unlit branch now reads {name}");
    }
    for h in [CLASSES[2], CLASSES[3], "_e2455 = n_28;", "_e2470 = n_28;",
        "kovik_surface(material_1, _e2454, p_80, _e2455, dist_19, footprint_1, light_5 * _e2456,",
        "facade_glass(p_80, _e2470, _e2471, light_5 * _e2472,"] {
        once(city, h);
    }
    let kv = block("metal::float3 kovik_surface(\n");
    let start = once(kv, "if (k_5 == 59.0) {");
    let stop = close(kv, start + kv[start..].find('{').unwrap());
    let pane = &kv[start..=stop];
    once(pane, "sun_3");
    once(pane, "facade_glass(p_48, n_15, albedo_2, sun_3,");
    once(pane, "return metal::mix(glass_3,");
    check_glass_light(block("metal::float3 facade_glass(\n"));
    once(block("float sat(\n"), "return metal::clamp(v_12, 0.0, 1.0);");
}

fn check_glass_light(glass: &str) {
    // Parameter, exposure and highlight are the only three occurrences.
    let tokens = glass.split(|c: char| !c.is_ascii_alphanumeric() && c != '_');
    assert_eq!(tokens.filter(|s| *s == "light").count(), 3);
    for h in ["float light,", "_e21 = g.sun;", "_e257 = g.sun;",
        "_e24 = sat(metal::dot(n_11, _e21.xyz));", "(light * _e24)",
        "* light) * metal::smoothstep(0.0, 0.07, metal::dot(n_11, _e257.xyz))"] {
        once(glass, h);
    }
}

// Prove correspondence of the complete function, all resources, the city
// callers and every selected vertex entry against the unfolded Day program.
// The reference is only a guard. Derive from the actual period, never Day.
pub(super) fn check_period(src: &str, reference: &str, base: &str, entries: &[&str]) {
    fn function<'a>(s: &'a str, name: &str) -> &'a str {
        let pos = once(s, &format!(" {name}(\n"));
        let a = s[..pos].rfind('\n').unwrap() + 1;
        let body = pos + s[pos..].find(") {").unwrap() + 2;
        &s[a..=close(s, body)]
    }
    let sun = match base {
        "dusk_primary" => "0.24f",
        "sunset_primary" => "0.0f",
        "nocturnal" => "g.sun.w",
        _ => unreachable!(),
    };
    let original = function(reference, "landscape");
    assert_eq!(original.matches(" = g.sun.w;").count(), 4);
    let mut expected = original.replace(" = g.sun.w;", &format!(" = {sun};"));
    if base != "dusk_primary" {
        once(&expected, "    float geometry_part,\n");
        assert_eq!(expected.matches("geometry_part == 3.5").count(), 2);
        expected = expected.replace("    float geometry_part,\n", "")
            .replace("geometry_part == 3.5", "s_23.part == 3.5");
    }
    assert!(function(src, "landscape") == expected, "{base}: unexpected landscape drift");
    // Verify the entire moved call tree against the unfolded generator.
    // Restrict the syntax to the reviewed emission. Unknown operations,
    // overloads and new effects below a divergent predicate fail closed.
    let sunset = base == "sunset_primary";
    let parked = base == "nocturnal";
    let mut folded = reference.to_owned();
    if !parked {
        for (field, value) in [
            ("origin.w", "0.0f"), ("optics.x", "1.0f"), ("canopy_origin.z", "0.0f"),
            ("canopy_origin.w", if sunset { "23.0f" } else { "0.0f" }),
            ("climate.x", "0.0f"), ("atmosphere.x", "0.0f"),
            ("atmosphere.y", if sunset { "1.0f" } else { "0.0f" }), ("sun.w", sun),
        ] {
            folded = folded.replace(&format!(" = g.{field};"), &format!(" = {value};"));
        }
        if sunset {
            folded = folded.replace(" = g.atmosphere.z;", " = 0.0f;");
        }
    }
    // Night returns before part 3.5 and is retained as an unused lab asset.
    // For Sunset the purple bit in 23 is set. For Dusk at_night is false.
    once(src, "constant uint PERIOD_PURPLE_SKY = 1u;");
    let body = |name| function(src, name).split_once(") {").unwrap().1.trim();
    assert_eq!(body("at_night"), if sunset {
        "float _e3 = 0.0f;\n    bool _e6 = sunset(g);\n    return (_e3 == 0.0) && !(_e6);\n}"
    } else if parked { "return true;\n}" } else { "return false;\n}" });
    if sunset {
        assert_eq!(body("sunset"), "bool _e1 = period_has(PERIOD_PURPLE_SKY, g);\n    return _e1;\n}");
        assert_eq!(body("period_has"), "float _e4 = 23.0f;\n    return (static_cast<uint>(_e4) & bit) != 0u;\n}");
    }
    if sunset || parked {
        assert_eq!(body("no_direct_sun"), format!("float _e3 = {sun};\n    return _e3 <= 0.0;\n}}"));
    }
    let landscape = function(src, "landscape");
    let start = once(landscape, GATE) + GATE.len();
    let mut pending = vec![&landscape[start..close(landscape, start - 2)]];
    let dusk = base == "dusk_primary" && !cfg!(feature = "jitter-lab");
    if dusk {
        // Verify the skipped visibility and cloud call tree as well.
        pending.push(&landscape[once(landscape, SUN)..once(landscape, "    float light_5 = ")]);
    }
    let mut compares = 0;
    let mut seen = std::collections::BTreeSet::new();
    let mut samples = 0;
    while let Some(code) = pending.pop() {
        assert!(!code.contains("/*") && !code.contains('\\'));
        for raw in code.lines() {
            let line = raw.split("//").next().unwrap().trim();
            if dusk && line == "#define LOOP_IS_BOUNDED { volatile bool unpredictable_break_from_loop = false; if (unpredictable_break_from_loop) break; }" {
                continue;
            }
            assert!(!line.contains('#'));
            for prefix in line.match_indices('(').map(|(i, _)| &line[..i]) {
                let name = prefix.trim_end().rsplit(|c: char| !c.is_ascii_alphanumeric() && c != '_').next().unwrap();
                if dusk && matches!(name, "float2x2" | "cross") { continue; }
                if dusk && name == "sample_compare" {
                    once(line, ".sample_compare(shadow_sampler, ");
                    compares += 1;
                    continue;
                }
                if name == "sample" {
                    assert!(line.matches(".sample(").count() == 1 && line.ends_with(", metal::level(0.0));"),
                        "unverified texture LOD");
                    samples += 1;
                    continue;
                }
                if matches!(name, "" | "__attribute__" | "abs" | "accept_any_intersection" | "all" | "any"
                    | "assume_geometry_type" | "ceil" | "clamp" | "cos" | "dot" | "exp" | "exp2" | "float"
                    | "float2" | "float3" | "float3x3" | "float4" | "floor" | "fmod" | "force_opacity" | "fract"
                    | "get_candidate_primitive_id" | "get_candidate_triangle_distance" | "get_height" | "get_width"
                    | "if" | "int2" | "intersect" | "length" | "level" | "max" | "min" | "mix" | "next"
                    | "normalize" | "pow" | "read" | "reflect" | "reset" | "return" | "rint" | "select"
                    | "sin" | "smoothstep" | "sqrt" | "step" | "transpose" | "uint2" | "while" | "for")
                    || !seen.insert(name) { continue; }
                let f = function(src, name);
                if !((sunset && name == "period_has") || name == "at_night"
                    || ((sunset || parked) && name == "no_direct_sun")) {
                    assert!(f == function(&folded, name), "{base}: unexpected change in {name}");
                }
                pending.push(f);
            }
        }
    }
    let shape = if dusk { (98, 7, 5) } else { (76, 4, 0) };
    assert_eq!((seen.len(), samples, compares), shape, "city call graph drift");
    for &name in entries {
        let mut entry = function(reference, name).to_owned();
        if name.starts_with("t2b_") {
            once(&entry, "f_2.part = 3.5;");
            once(&entry, "t2b_store(_e5, t2b_city(_e4,g))");
            if dusk {
                // Mixed geometry can use a distinct coordinate frame even
                // when its material is 3.5. Check both shader inputs.
                once(&entry, match name {
                    "t2b_mixed_facade_fs" => "= landscape(_e4, s_16.part, g,",
                    "t2b_a3t_solid_fs" => "= a3t_solid_lighting(_e4, _e4.part, g,",
                    "t2b_k14_fs" | "t2b_facade_fs" => "= landscape(_e4, _e4.part, g,",
                    _ => panic!("unreviewed Dusk entry {name}"),
                });
            }
            if base != "dusk_primary" {
                once(&entry, "= landscape(_e4, _e4.part, g,");
                entry = entry.replace("= landscape(_e4, _e4.part, g,", "= landscape(_e4, g,");
            }
        }
        assert!(function(src, name) == entry, "{base}: unexpected {name} drift");
    }
}

pub(super) fn twin(src: &str, town: bool) -> String {
    derive(src, town, true)
}

pub(super) fn for_period(src: &str, mixed: bool) -> String {
    let mut code = derive(src, true, mixed);
    // Only the extracted helper still owns finish. Preserve all historical twins.
    let start = once(&code, "inline metal::float4 o3_landscape(");
    let decl = "    metal::float3 finish = {};\n";
    let i = start + once(&code[start..], decl);
    code.replace_range(i..i + decl.len(), "");
    code
}

// The four forward exits and the two glass consumers are checked above.
// Keep ambient occlusion and ground fill on ALL walls, even facing away
// from the sun. Leave near-tangent cases on the ordinary lighting path.
#[cfg(all(feature = "a1-flight", not(any(feature = "jitter-lab", feature = "a1-bake"))))]
pub(super) fn dusk(src: &str, reference: &str, sun: bool) -> String {
    let entries = [
        "k14_vs", "a3t_owner_vs", "settlement_vs", "a3t_stable_vs",
        "t2b_k14_fs", "t2b_mixed_facade_fs", "t2b_facade_fs", "t2b_a3t_solid_fs",
    ];
    check_period(src, reference, "dusk_primary", &entries);
    let mut code = for_period(src, true);
    // The stable near panes and trim use facade_fs rather than k14_fs.
    let start = once(&code, " t2b_facade_fs(\n");
    let end = start + code[start..].find("\n}\n").unwrap();
    let call = start + once(&code[start..end], "= landscape(") + 2;
    code.insert_str(call, "o3_");
    assert_eq!(code.matches("= o3_landscape(").count(), 3);
    if !sun {
        return code;
    }

    let block = |head: &str| {
        let a = once(src, head);
        &src[a..=close(src, a + src[a..].find('{').unwrap())]
    };
    let landscape = block(HEAD);
    check_glass(src, landscape);
    let town = &landscape[once(landscape, GATE)..];
    assert!(!town[..once(town, RINT)].contains("light_5"));
    check_glass_light(block("metal::float3 a3t_solid_glass(\n"));
    let solid = block("metal::float4 a3t_solid_lighting(\n");
    once(solid, "float a3t_gain = 1.0 - metal::smoothstep(3200.0, 4000.0, dist_19);");
    once(solid, "metal::float3 _e2470 = n_28;");
    once(solid, "a3t_solid_glass(p_80, _e2470, _e2471, light_5 * _e2472, footprint_1, a3t_gain,");
    once(solid, "float _e2472 = vis_3;");
    let suffix = &solid[once(solid, "float a3t_gain = ")..];
    for name in ["vis_3", "light_5", "n_28"] {
        once(suffix, name);
    }
    for name in ["share_2", "jet_1", "city_1"] {
        assert!(!suffix.contains(name));
    }
    once(landscape, "float _e2405 = 0.24f;");
    once(landscape, "float _e2597 = 0.24f;");
    let normal = "    metal::float3 _e22 = district_normal(";
    let beam = "    float light_5 = _e93 ? 1.0 : ((0.9 + (0.1 * _e320)) * _e325);";
    let prefix = &landscape[once(landscape, normal)..once(landscape, beam) + beam.len()];
    once(solid, prefix);
    once(prefix, "metal::float3 _e54 = metal::fwidth(s_23.local);");
    // Derivatives and the k=59 normal flip precede this predicate. Shadow
    // samplers are linear, single-level, and noise uses explicit LOD zero.
    let begin = once(prefix, SUN);
    let end = close(prefix, begin + "    if (!(_e93)) ".len());
    let tail = &prefix[end + 1..];
    let paint = "\n    c_23 = s_23.paint.xyz;\n";
    let light = tail.strip_prefix(paint).unwrap().strip_suffix(beam).unwrap();
    let body = &prefix[begin + "    if (!(_e93)) {".len()..end];
    let body = body.trim_end();
    assert!(!body.contains("n_28 =") && !body.contains("return "));
    assert_eq!(light.lines().count(), 2);
    once(light, "    float _e320 = fbm(p_80.xz * 0.00073, noise_tex, repeat_samp);");
    once(light, "    float _e325 = sun_visibility(p_80, g, noise_tex, repeat_samp);");
    let light = light.lines().map(|line| format!("    {line}\n")).collect::<String>();
    let assignment = beam.trim().strip_prefix("float ").unwrap();
    let guarded = |guard: &str| {
        format!("{guard}    float light_5 = 1.0;\n    if (!(_e93) && !o3_unread) {{{body}\n{light}        {assignment}\n    }}{paint}")
    };
    let tangent = "metal::dot(n_28, g.sun.xyz) <= 0.0";
    once(UNREAD, tangent);
    let back = "metal::dot(n_28, g.sun.xyz) < -0.0001f";
    let forward = UNREAD.replace(tangent, back);
    let far = format!("    bool o3_unread = (s_23.part == 3.5) && ({back});\n");
    for (head, guard) in [
        ("inline metal::float4 o3_landscape(\n", &*forward),
        ("metal::float4 a3t_solid_lighting(\n", &*far),
    ] {
        let start = once(&code, head);
        let stop = start + code[start..].find("\n}\n").unwrap();
        let i = start + once(&code[start..stop], &prefix[begin..]);
        code.replace_range(i..i + prefix.len() - begin, guarded(guard).trim_end());
    }
    assert_eq!(code.matches("&& !o3_unread)").count(), 2);
    code
}

fn derive(src: &str, town: bool, mixed: bool) -> String {
    assert!(!src.contains("o3_"), "already transformed");
    let a = once(src, HEAD);
    let body = a + src[a..].find(") {\n").unwrap() + 2;
    let end = close(src, body) + 1;
    let f = &src[a..end];
    if !town {
        check_glass(src, f);
        let i = once(f, SUN);
        let f = format!("{}{UNREAD}{}", &f[..i],
            f[i..].replacen("if (!(_e93)) {", "if (!(_e93) && !(o3_unread)) {", 1))
            .replacen("landscape(", "o3_landscape(", 1);
        return retarget(format!("{}\n\ninline {f}{}", &src[..end], &src[end..]), mixed);
    }
    let g = once(f, GATE) + GATE.len();
    let z = close(f, g - 2);
    assert!(f[z..].starts_with("} else {\n") && !f[z..].contains("finish ="));
    let block = &f[g..z];
    for word in ["dfdx", "dfdy", "fwidth", "discard_fragment", "cityUp", "share_2", "city_1", "jet_1"] {
        assert!(!block.contains(word), "{word} in the material block");
    }
    assert_eq!(block.matches("return ").count(), 9);
    let i = once(block, RINT);
    let (lead, rest) = (&block[..i], &block[i + RINT.len()..]);
    check_lead(lead);
    check_town_state(&f[..g], block, &f[z..]);
    let cuts = CLASSES.map(|h| {
        let p = once(rest, h);
        (p, close(rest, p + h.len() - 1) + 1)
    });
    let lo = cuts.iter().map(|c| c.0).min().unwrap();
    let hi = cuts.iter().map(|c| c.1).max().unwrap();
    let mut left = rest[..hi].to_owned();
    cuts.iter().for_each(|c| left = left.replacen(&rest[c.0..c.1], "", 1));
    assert!(left.trim().is_empty() && rest[..lo].trim().is_empty(), "text between classes");
    let classes = cuts.map(|c| &rest[c.0..c.1]).join("\n");
    let block = format!(
        "if ((s_23.paint.w >= 47.0) && (s_23.paint.w <= 53.0)) {{\n{}\n}}\n{RINT}if (material_1 >= 32.0) {{\n{classes}\n}}\n{}",
        lead.trim_end(), rest[hi..].trim_start_matches('\n'));
    // Only complete colors return from the original block.
    let mut code = String::new();
    for line in block.split_inclusive('\n') {
        match line.trim().strip_prefix("return ").and_then(|x| x.strip_suffix(';')) {
            Some(v) => {
                let pad = &line[..line.len() - line.trim_start().len()];
                code += &format!("{pad}return O3Town {{ {v}, true }};\n");
            }
            None => code += line,
        }
    }
    let used = |name: &str| code.split(|c: char| !c.is_alphanumeric() && c != '_').any(|w| w == name);
    let params: Vec<&str> = src[a + HEAD.len()..body - 1]
        .trim().trim_end_matches(')').split(",\n").map(str::trim)
        .map(|p| p.trim_end_matches("thread float* cityUp = nullptr\n").split(", thread").next().unwrap())
        .filter(|p| !p.starts_with("Surface") && !p.starts_with("float geometry_part"))
        .filter(|p| used(p.split(|c: char| c == ' ' || c == '&').last().unwrap()))
        .collect();
    let names = params.iter()
        .map(|p| p.split(|c: char| c == ' ' || c == '&').last().unwrap())
        .collect::<Vec<_>>().join(", ");
    let helper = format!("struct O3Town {{\n    metal::float4 color;\n    bool complete;\n}};\n\ninline O3Town o3_forward(\n    Surface s_23, metal::float3 p_80, metal::float3 n_28,\n    float dist_19, float footprint_1, float light_5, float vis_3, metal::float3 c_23,\n    {}\n) {{\nmetal::float3 finish = {{}};\n{}\nreturn O3Town {{ metal::float4(c_23, 0.0), false }};\n}}\n\n",
        params.join(",\n    "), code.trim_end());
    let call = format!("const O3Town o3 = o3_forward(s_23, {LIVE}, {names});\nif (o3.complete) {{ return o3.color; }}\nc_23 = o3.color.xyz;\n");
    let landscape = f[..g].replacen("landscape(", "o3_landscape(", 1);
    retarget(format!("{}\n\n{helper}inline {landscape}{call}{}{}", &src[..end], &f[z..], &src[end..]), mixed)
}
