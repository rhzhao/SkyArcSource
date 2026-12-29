//! Offline derivatives of the *final* shipping MSL, including K14, A3T and
//! the T2b reactive outputs. No separate material definitions or data caches.
//! Only fold frame constants checked by Scene before either encoder starts.
use std::{fs, path::Path};
#[cfg(any(feature = "jitter-lab", all(feature = "a1-flight", not(feature = "a1-bake"))))]
#[path = "town305.rs"]
mod town305;
#[cfg(any(feature = "jitter-lab", all(feature = "a1-flight", not(feature = "a1-bake"))))]
#[path = "leaf305.rs"]
mod leaf305;
#[cfg(feature = "jitter-lab")]
#[path = "foam305.rs"]
mod foam305;

pub(super) const LIBS: [&str; 6 + 8 * cfg!(feature = "jitter-lab") as usize] = [
    "day_primary",
    "day_reflection",
    "dusk_primary",
    "dusk_reflection",
    "sunset_primary",
    "sunset_reflection",
    #[cfg(feature = "jitter-lab")]
    "day_primary_helper",
    #[cfg(feature = "jitter-lab")]
    "day_primary_town",
    #[cfg(feature = "jitter-lab")]
    "day_primary_glass",
    #[cfg(feature = "jitter-lab")]
    "day_primary_leaf",
    #[cfg(feature = "jitter-lab")]
    "day_primary_foam",
    #[cfg(feature = "jitter-lab")]
    "dusk_primary_town",
    #[cfg(feature = "jitter-lab")]
    "sunset_primary_town",
    #[cfg(feature = "jitter-lab")]
    "nocturnal_town",
];

fn filter(code: &str, mirror: bool, period: &str) -> String {
    let mut entries = if mirror {
        vec![
            "k14_vs",
            "k14_fs",
            "k14_clip_fs",
            "ridge_vs",
            "ridge_fs",
            "settlement_vs",
            "land_fs",
            "mirror_land_fs",
            "sky_vs",
            "sky_fs",
        ]
    } else {
        vec![
            "k14_vs",
            "settlement_vs",
            "land_vs",
            "ridge_vs",
            "sea_vs",
            "grove_vs",
            "sky_vs",
            "air_vs",
            "traffic_vs",
            "t2b_land_fs",
            "t2b_k14_fs",
            "t2b_terrain_fs",
            "t2b_ridge_fs",
            "t2b_sea_fs",
            "t2b_tree_fs",
            "t2b_sky_fs",
            "t2b_air_fs",
            "t2b_skin_fs",
            "t2b_traffic_fs",
        ]
    };
    if !mirror && period != "day" {
        entries.extend([
            "a3t_stable_vs",
            "a3t_owner_vs",
            "t2b_facade_fs",
            "t2b_a3t_solid_fs",
        ]);
    }
    if matches!(period, "day" | "dusk") {
        if mirror {
            entries.extend(["mixed_facade_fs", "mixed_facade_clip_fs"]);
        } else {
            entries.push("t2b_mixed_facade_fs");
        }
    }
    retain_entries(code, entries)
}

fn retain_entries(code: &str, mut entries: Vec<&str>) -> String {
    let mut out = String::new();
    let mut skip = false;
    for line in code.lines() {
        if line.starts_with("vertex ") || line.starts_with("fragment ") {
            assert!(!skip, "unclosed Metal entry");
            let name = line
                .split_once('(')
                .unwrap()
                .0
                .split_whitespace()
                .last()
                .unwrap();
            if let Some(i) = entries.iter().position(|&x| x == name) {
                entries.swap_remove(i);
            } else {
                skip = true;
            }
        }
        if !skip {
            out.push_str(line);
            out.push('\n');
        }
        if line == "}" {
            skip = false;
        }
    }
    assert!(
        !skip && entries.is_empty(),
        "missing Metal entries: {entries:?}"
    );
    out
}

// The interpolated ridge height is affine across the terrain triangle.
// Retain the fragment clips for the city pages, including K14: overlapping
// coplanar faces on the shoreline must preserve their original depth ties.
fn water_plane(src: &mut String) {
    let vs = "ridge_vs";
    let distance = "_tmp.local.y";
    let output = format!("{vs}Output");
    let start = format!("struct {output} {{");
    let body = src
        .split_once(&start)
        .unwrap()
        .1
        .split_once("\n}\n")
        .unwrap()
        .0;
    assert_eq!(body.matches("\n};").count(), 1);
    let body = body
        .replace("\n};", "\n    float sea_plane [[clip_distance]][1];\n};")
        .replace(&format!(" {vs}("), &format!(" water_{vs}("));
    let body = body.strip_suffix(" };").expect("expected MSL aggregate");
    let entry = format!("\n{start}{body}, {{ {distance} }} }};\n}}\n");
    src.push_str(&entry.replace(&output, &format!("water_{output}")));
}

// Diagnostic twin of the generated Day primary only. Source the exact
// sibling just emitted by metal_libraries, including its K14/T2b edits.
// Only city PSOs use this library. Keep helper lanes alive for derivatives.
#[cfg(feature = "jitter-lab")]
fn day_helper(mut code: String) -> String {
    let ray = "    ray r;\n";
    assert!(!code.contains("simd_is_helper_thread"));
    for (query, bound) in [
        ("airHit", "rayBound"),
        ("nativeAny", "rayBound_1"),
        ("reflectedHit", "rayBound_3"),
        ("reliefHit", "rayBound_4"),
    ] {
        let head = format!("metal::float2 {query}(\n");
        assert_eq!(code.matches(&head).count(), 1, "{query} definition");
        let begin = code.find(&head).unwrap();
        let body = code[begin..].split_once("\n}\n").expect("query end").0;
        let miss = format!("return metal::float2({bound}, -1.0f);");
        let check = format!("if (hit.type == intersection_type::none) {miss}");
        assert_eq!(body.matches(&check).count(), 1, "{query} miss");
        assert_eq!(body.matches(ray).count(), 1, "{query} ray");
        let at = begin + body.find(ray).unwrap();
        code.insert_str(at, &format!("    if (metal::simd_is_helper_thread()) {miss}\n"));
    }
    assert_eq!(code.matches("simd_is_helper_thread()").count(), 4);
    code
}

#[cfg(all(feature = "a1-flight", not(any(feature = "jitter-lab", feature = "a1-bake"))))]
pub(super) fn day_crowns_requested() -> bool {
    match std::env::var("SKYARC_A1_DAY_TOWNLEAF").as_deref() {
        Ok("1") => true,
        Ok("0") | Err(std::env::VarError::NotPresent) => false,
        _ => panic!("SKYARC_A1_DAY_TOWNLEAF must be 0 or 1"),
    }
}

#[cfg(all(feature = "a1-flight", not(any(feature = "jitter-lab", feature = "a1-bake"))))]
pub(super) fn append_dusk(primary: &str) -> String {
    for entry in ["a3t_owner_vs", "a3t_stable_vs", "t2b_a3t_solid_fs", "t2b_tree_fs"] {
        assert_eq!(primary.matches(&format!(" {entry}(")).count(), 1);
    }
    let code = leaf305::append_primary(primary);
    assert!(code.starts_with(primary));
    assert_eq!(code.matches("vertex grove_pre_vsOutput grove_pre_vs(").count(), 1);
    assert_eq!(code.matches("fragment void t2b_leaf_mask_fs(").count(), 1);
    code
}

#[cfg(all(feature = "a1-flight", not(any(feature = "jitter-lab", feature = "a1-bake"))))]
pub(super) fn dusk_city(base: &str, out: &Path, sun: bool) -> String {
    let check = fs::read_to_string(out.join("daylight.metal")).unwrap();
    town305::dusk(base, &check, sun)
}

pub(super) fn generate(out: &Path, name: &str) -> String {
    #[cfg(feature = "jitter-lab")]
    if let Some(arm) = name.strip_prefix("day_primary_") {
        let day = fs::read_to_string(out.join("day_primary.metal")).unwrap();
        return match arm {
            "helper" => day_helper(day),
            "town" => town305::twin(&day, true),
            "glass" => town305::twin(&day, false),
            "leaf" => leaf305::twin(&day),
            "foam" => foam305::twin(&day),
            _ => unreachable!(),
        };
    }
    #[cfg(feature = "jitter-lab")]
    if let Some(base) = name.strip_suffix("_town") {
        // Owner masks replace k14_vs, never k14_fs. Dusk also has pure 3.5 pages.
        let mut entries = vec!["k14_vs", "t2b_k14_fs"];
        if base != "nocturnal" {
            entries.push("a3t_owner_vs");
        }
        if base == "dusk_primary" {
            entries.extend(["settlement_vs", "t2b_mixed_facade_fs"]);
        }
        let src = fs::read_to_string(out.join(format!("{base}.metal"))).unwrap();
        let reference = fs::read_to_string(out.join("daylight.metal")).unwrap();
        town305::check_period(&src, &reference, base, &entries);
        return town305::for_period(&retain_entries(&src, entries), base == "dusk_primary");
    }
    let (period, pass) = name.split_once('_').unwrap();
    let (base, sun) = match period {
        "day" => ("daylight", "1.0f"),
        "dusk" => ("clear_dusk", "0.24f"),
        "sunset" => ("hardware", "0.0f"),
        _ => unreachable!(),
    };
    let mirror = pass == "reflection";
    let sunset = period == "sunset";
    let original = fs::read_to_string(out.join(format!("{base}.metal"))).unwrap();
    let mut code = filter(&original, mirror, period);
    // In T2 the centered facade-history write is never enabled. Reflections
    // use a plain opaque output even when the base library also supports W4.
    if mirror {
        code = code.replace("if (g.canopy_origin.y > 0.0f)", "if (false)");
        water_plane(&mut code);
        // Both dry and clipped variants must agree on shared positions.
        code = code.replace("clip [[position]];", "clip [[position, invariant]];");
    }
    for (field, value) in [
        ("origin.w", if mirror { "1.0f" } else { "0.0f" }),
        ("optics.x", "1.0f"),
        ("canopy_origin.z", "0.0f"),
        ("canopy_origin.w", if sunset { "23.0f" } else { "0.0f" }),
        ("climate.x", "0.0f"),
        ("atmosphere.x", "0.0f"),
        ("atmosphere.y", if sunset { "1.0f" } else { "0.0f" }),
        ("sun.w", sun),
    ] {
        code = code.replace(&format!(" = g.{field};"), &format!(" = {value};"));
        assert!(
            !code.contains(&format!("g.{field}")),
            "unfolded {field} in {name}"
        );
    }
    if sunset {
        code = code.replace(" = g.atmosphere.z;", " = 0.0f;");
        assert!(
            !code.contains("g.atmosphere.z"),
            "unfolded eclipse in {name}"
        );
    }
    assert!(!code.contains("g.canopy_origin.y"), "history in {name}");
    // Build scripts run on macOS. Match the device target, never the host.
    // Only the Day T2 primary consumes this. The lab keeps its original A/B.
    #[cfg(all(feature = "a1-flight", not(any(feature = "jitter-lab", feature = "a1-bake"))))]
    if name == "day_primary" && std::env::var("TARGET").as_deref() == Ok("aarch64-apple-ios") {
        println!("cargo:rerun-if-env-changed=SKYARC_A1_DAY_TOWN");
        match std::env::var("SKYARC_A1_DAY_TOWN").as_deref() {
            Ok("0") => assert!(!day_crowns_requested(), "Day crowns require Town"),
            Ok("1") | Err(std::env::VarError::NotPresent) => {
                let town = town305::twin(&code, true);
                return if day_crowns_requested() { leaf305::append_day(&town) } else { town };
            }
            _ => panic!("SKYARC_A1_DAY_TOWN must be 0 or 1"),
        }
    }
    // Dusk is generated from clear_dusk after K14/A3T, T2 and folding.
    // Keep the entire primary library for subsequent independent leaf edits.
    #[cfg(all(feature = "a1-flight", not(any(feature = "jitter-lab", feature = "a1-bake"))))]
    if name == "dusk_primary" && std::env::var("SKYARC_A1_DUSK_TOWN").as_deref() == Ok("1") {
        let sun = std::env::var("SKYARC_A1_DUSK_TOWN_SUN").as_deref() != Ok("0");
        // Reference is a source-drift guard only. No Day code is emitted.
        let guard = fs::read_to_string(out.join("daylight.metal")).unwrap();
        code = town305::dusk(&code, &guard, sun);
        println!("cargo:rustc-cfg=skyarc_dusk_town");
        println!("cargo:rustc-env=SKYARC_DUSK_PROGRAM={}", if sun { "town-sun" } else { "town" });
    }
    code
}
