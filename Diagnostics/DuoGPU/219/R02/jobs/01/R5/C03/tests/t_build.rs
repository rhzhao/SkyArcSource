#[path = "../src/lab219_build.rs"]
mod b;
use std::fs;
fn main() {
    // sha256 known vectors
    assert_eq!(b::sha256_hex(b""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    assert_eq!(b::sha256_hex(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    let a1 = std::path::Path::new("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1");
    let out = std::path::Path::new("out"); fs::create_dir_all(out).unwrap();
    for f in b::A_FILES { fs::copy(a1.join(format!("{f}.metal")), out.join(format!("{f}.metal"))).unwrap(); }
    for f in b::A_FILES { println!("A {f} {}", b::sha256_hex(&fs::read(out.join(format!("{f}.metal"))).unwrap())); }
    let hw = fs::read_to_string(out.join("hardware.metal")).unwrap();
    println!("entries={}", b::entries(&hw).len());
    assert_eq!(b::validate(hw.as_bytes(), &hw), Ok(String::new()));
    // fake bench219
    let d = std::path::Path::new("bench219");
    for x in ["G","FS","ZZ"] { fs::create_dir_all(d.join(x)).unwrap(); }
    fs::write(d.join("G/hardware.metal"), &hw).unwrap();                        // same as A: accept
    fs::write(d.join("G/daylight.metal"), hw.replace("terrain_fs(", "terrain_fx(")).unwrap(); // missing entry
    fs::write(d.join("G/clear_dusk.metal"), "").unwrap();                      // empty
    let dl = fs::read_to_string(out.join("daylight.metal")).unwrap();
    fs::write(d.join("G/nocturnal.metal"), dl.replacen("tracer.intersect(", "tracer.intersect(", 1) + "\n// tracer.intersect(\n").unwrap(); // warn
    fs::write(d.join("G/night.metal"), hw.replace("nativeRelief", "nativeX")).unwrap();
    fs::write(d.join("G/extra.metal"), "x").unwrap();
    fs::write(d.join("FS/hardware.metal"), hw.replace("[[buffer(2)]]", "[[buffer(2)]] ").replace("flight", "flight") + "relief_hit(").unwrap();
    let (t, m) = b::build(d, out, true, false);
    println!("{m}");
    println!("{t}");
    assert!(m.contains("accept G hardware") && m.contains("same-as-A"));
    assert!(m.contains("reject G daylight missing entry terrain_fs"));
    assert!(m.contains("reject G clear_dusk empty"));
    assert!(m.contains("accept G nocturnal") && m.contains("tracer.intersect-in-comments=1"));
    assert!(m.contains("reject G night missing nativeRelief"));
    assert!(m.contains("reject G extra.metal unknown file"));
    assert!(m.contains("reject FS hardware software tracing"));
    assert!(m.contains("reject ZZ - unknown arm directory"));
    assert_eq!(t.matches("include_str!").count(), 2);
    let (t2, m2) = b::build(d, out, true, true);
    assert!(m2.starts_with("state off") && !t2.contains("include_str!"));
    let (t3, _) = b::build(d, out, false, false);
    assert!(t3.contains("\"native-off\"") && !t3.contains("include_str!"));
    // N01-R1-11 counter-examples
    let ok = |v: String| b::validate(v.as_bytes(), &hw);
    assert!(ok(hw.clone() + "\n// commit_triangle_intersection( is banned\n/* flight_hit( */\n").is_ok(), "comment must not reject");
    assert_eq!(ok(hw.clone() + "\nvoid x(){ commit_triangle_intersection (); }\n"), Err("commit_triangle_intersection".to_string()));
    let ml = hw.replacen("fragment tree_fsOutput tree_fs(", "  [[early_fragment_tests]]\n  fragment\n  tree_fsOutput\n  tree_fs (", 1);
    assert_ne!(ml, hw);
    assert!(ok(ml).is_ok(), "multi-line entry must pass");
    assert_eq!(ok(hw.replace("distance == closest && candidate < index", "distance <= closest")), Err("missing equal-distance id order".to_string()));
    assert_eq!(ok(hw.replace("terrain_fs(", "terrain_fs_off(") + "\n// fragment X terrain_fs(\n"), Err("missing entry terrain_fs".to_string()));
    let w = ok(hw.clone() + "\n// tracer.intersect(\n").unwrap();
    assert!(w.contains("tracer.intersect-in-comments=1") && !w.contains("=6/A5"), "{w}");
    for f in b::LIBS { let a = fs::read_to_string(out.join(format!("{}.metal", f.0))).unwrap(); assert_eq!(b::entries(&a).len(), 53, "{}", f.0); }
    // N01-R2-07
    let def = hw.replacen("fragment tree_fsOutput tree_fs(", "#define F2_FAST 1\nfragment tree_fsOutput tree_fs(", 1);
    assert!(ok(def).is_ok(), "entry after #define");
    let attr = hw.replacen("fragment tree_fsOutput tree_fs(", "fragment [[max_total_threads_per_threadgroup(128)]] tree_fsOutput tree_fs(", 1);
    assert!(ok(attr).is_ok(), "attribute with parentheses");
    let wrapped = hw.replace("distance == closest && candidate < index", "distance==closest &&\n   candidate<index");
    assert_ne!(wrapped, hw);
    assert!(ok(wrapped).is_ok(), "ORDER whitespace");
    // N01-R3-05 (kept as permanent counter-examples)
    let macro_ml = hw.replacen("fragment tree_fsOutput tree_fs(", "#define CLAMP_WIN(x) \\\n    clamp((x), 0.0f, 1.0f)\nfragment tree_fsOutput tree_fs(", 1);
    assert!(ok(macro_ml.clone()).is_ok(), "entry after multi-line #define");
    let crlf = hw.replacen("fragment tree_fsOutput tree_fs(", "#define W(x) \\\r\n    (x)\r\nfragment tree_fsOutput tree_fs(", 1);
    assert!(ok(crlf).is_ok(), "entry after CRLF continuation");
    let paren = hw.replace("distance == closest && candidate < index", "(distance == closest) && (candidate < index)");
    assert_ne!(paren, hw);
    assert!(ok(paren.clone()).is_ok(), "parenthesised ORDER");
    assert_eq!(ok(hw.replace("distance == closest && candidate < index", "distance == closest && candidate <= index")), Err("missing equal-distance id order".to_string()));
    // J01-R3-03 strict scope (opt-in)
    let st = |v: String| b::validate_scoped(v.as_bytes(), &hw, true);
    assert!(st(hw.clone()).is_ok(), "A passes strict");
    assert!(st(paren).is_ok() && st(macro_ml).is_ok(), "fixed forms pass strict");
    let moved = hw.replace("(distance == closest && candidate < index)", "(false)") + "\nbool fake_order(float distance, float closest, uint candidate, uint index) { return distance == closest && candidate < index; }\n";
    assert!(ok(moved.clone()).is_ok(), "legacy substring rule accepts the moved order");
    assert!(st(moved).unwrap_err().contains("not inside the hit loop"), "strict rejects order outside reflectedHit loop");
    let dead = hw.replace("if (distance < closest || (distance == closest && candidate < index))", "if (false && (distance < closest || (distance == closest && candidate < index)))");
    assert_ne!(dead, hw);
    assert!(st(dead).unwrap_err().contains("constant-false"), "strict rejects dead guard");
    assert!(st(hw.clone() + "\n#if 0\n#endif\n").unwrap_err().contains("#if 0"));
    for f in b::LIBS { let a = fs::read_to_string(out.join(format!("{}.metal", f.0))).unwrap(); assert!(b::order_scope(&b::normalize(&a)).is_ok(), "A {} strict", f.0); }
    let (_, ms) = b::build_scoped(d, out, true, false, true);
    assert!(ms.contains("scope strict"));
    // N01-R4-05 negative controls (permanent): fake code that the R4 strict rule let through
    let no_loop_order = hw.replace("if (distance < closest || (distance == closest && candidate < index))", "if (distance < closest)");
    assert_ne!(no_loop_order, hw);
    let fake_after = no_loop_order.replacen("    return metal::float2(closest, float(index));",
        "    if (distance == closest && candidate < index) {}\n    return metal::float2(closest, float(index));", 1);
    assert_ne!(fake_after, no_loop_order);
    assert!(ok(fake_after.clone()).is_ok(), "legacy rule accepts order after the loop (why strict exists)");
    assert!(st(fake_after).unwrap_err().contains("not inside the hit loop"), "order after the loop rejected");
    let wrong_scene = hw.replacen("query.reset(r, nativeScene, params);", "query.reset(r, nativeRelief, params); (void)nativeScene;", 1);
    assert_ne!(wrong_scene, hw);
    assert!(st(wrong_scene).unwrap_err().contains("without nativeScene"), "reset without nativeScene rejected");
    let decoy = format!("bool my_reflectedHit(float distance, float closest, uint candidate, uint index) {{ while (query.next()) {{ if (distance == closest && candidate < index) {{}} }} return true; }}\n{}", no_loop_order);
    assert!(st(decoy).is_err(), "my_reflectedHit decoy is not the definition");
    let dead2 = hw.replace("if (distance < closest || (distance == closest && candidate < index))", "if ((false) && (distance < closest || (distance == closest && candidate < index)))");
    assert!(st(dead2).unwrap_err().contains("constant-false"), "((false)) guard rejected");
    let dead0 = hw.replace("if (distance < closest || (distance == closest && candidate < index))", "if ((0) && (distance < closest || (distance == closest && candidate < index)))");
    assert!(st(dead0).unwrap_err().contains("constant-false"), "((0)) guard rejected");
    assert!(st(hw.clone() + "\n#if (0)\n#endif\n").unwrap_err().contains("#if 0"), "#if (0) rejected");
    let lit = hw.replacen("query.reset(r, nativeScene, params);", "query.reset(r, nativeScene, params); /*\"reflectedHit(\"*/", 1);
    assert!(st(lit).is_ok(), "literal/comment mentions are not definitions");
    println!("N01-R4-05 negative controls OK");
    println!("N01-R3-05 / J01-R3-03 counter-examples OK");
    println!("N01 counter-examples OK");
    fs::write("table.rs", &t).unwrap();
    println!("BUILD OK");
}
