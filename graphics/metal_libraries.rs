//! Offline target-specific Metal compilation for A1.
#[cfg(feature = "facade-history")]
#[path = "facade_history.rs"]
mod facade_history;
#[path="t2b_shader.rs"]
mod t2b_shader;
#[path = "cluster_shader294.rs"]
mod cluster_shader294;
#[path = "glass_shader294.rs"]
mod glass_shader294;
#[path = "clear305.rs"]
mod clear305;
#[path = "dusk_rays.rs"]
mod dusk_rays;
#[path = "dusk_grid.rs"]
mod dusk_grid;
#[path = "dusk_settled.rs"]
mod dusk_settled;
#[path = "dusk_fixed.rs"]
mod dusk_fixed;
#[path = "dusk_boundary.rs"]
mod dusk_boundary;
#[path="dusk_back.rs"]
mod dusk_back;
#[path = "key294.rs"]
mod key294;
#[path = "trail294.rs"]
mod trail294;
use std::{
    env, fs,
    path::{Path, PathBuf},
    process::Command,
};

fn run(command: &mut Command) -> String {
    let output = command
        .output()
        .unwrap_or_else(|e| panic!("{command:?}: {e}"));
    assert!(
        output.status.success(),
        "{command:?} failed:\n{}\n{}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    );
    if !output.stderr.is_empty() {
        eprintln!("{}", String::from_utf8_lossy(&output.stderr));
    }
    String::from_utf8(output.stdout).unwrap()
}

fn dusk_leaf_policy(target: &str, temporal: bool) -> (bool, bool) {
    let selected = |key| {
        println!("cargo:rerun-if-env-changed={key}");
        match env::var(key).as_deref() {
            Ok("1") => true,
            Ok("0") | Err(env::VarError::NotPresent) => false,
            _ => panic!("{key} must be 0 or 1"),
        }
    };
    let leaf = selected("SKYARC_A1_DUSK_LEAF");
    let ab = selected("SKYARC_A1_DUSK_LEAF_AB");
    assert!(!ab || leaf, "Dusk Leaf A/B requires SKYARC_A1_DUSK_LEAF=1");
    assert!(!leaf || (temporal && cfg!(all(feature = "a1-flight",
        not(any(feature = "jitter-lab", feature = "a1-bake", feature = "moire-dev", feature = "dev"))))
        && matches!(target, "aarch64-apple-ios" | "aarch64-apple-darwin" | "x86_64-apple-darwin")),
        "Dusk Leaf requires ordinary macOS or device iOS A1");
    (leaf, ab)
}

pub(super) fn build(temporal: bool) {
    println!("cargo:rustc-check-cfg=cfg(skyarc_day_proof)");
    println!("cargo:rustc-check-cfg=cfg(skyarc_day_townleaf)");
    println!("cargo:rerun-if-env-changed=SKYARC_A1_DAY_TOWNLEAF");
    let target = env::var("TARGET").unwrap();
    println!("cargo:rustc-check-cfg=cfg(skyarc_dusk_leaf)");
    println!("cargo:rustc-check-cfg=cfg(skyarc_dusk_leaf_ab)");
    let (_dusk_leaf, _dusk_leaf_ab) = dusk_leaf_policy(&target, temporal);
    let (sdk, air) = match target.as_str() {
        "aarch64-apple-darwin" | "x86_64-apple-darwin" => ("macosx", "air64-apple-macos13.0"),
        "aarch64-apple-ios" => ("iphoneos", "air64-apple-ios17.0"),
        "aarch64-apple-ios-sim" | "x86_64-apple-ios" => {
            ("iphonesimulator", "air64-apple-ios17.0-simulator")
        }
        _ => panic!("unsupported SkyArc Apple target: {target}"),
    };
    println!("cargo:rerun-if-changed=metal_libraries.rs");
    println!("cargo:rerun-if-changed=dusk_rays.rs");
    println!("cargo:rerun-if-changed=dusk_fixed.rs");
    println!("cargo:rerun-if-changed=dusk_boundary.rs");
    println!("cargo:rerun-if-changed=dusk_back.rs");
    println!("cargo:rerun-if-changed=dusk_settled.rs");
    println!("cargo:rustc-check-cfg=cfg(skyarc_dusk_study)");
    println!("cargo:rerun-if-env-changed=SKYARC_A1_DUSK_STUDY");
    let study = match env::var("SKYARC_A1_DUSK_STUDY").as_deref() {
        Ok("1") => {
            assert!(_dusk_leaf_ab && target == "aarch64-apple-ios");
            assert!(env::var("SKYARC_A1_DUSK_GRID").as_deref()==Ok("1"),
                "A05 study requires the complete set of Dusk arms");
            assert!(cfg!(any()),"A05 trial suite uses the fleet MSL");
            for key in ["SKYARC_A1_DUSK_TOWN", "SKYARC_A1_DUSK_RAYS"] {
                assert!(env::var_os(key).is_none(), "diagnostic dispatch expects the original base");
            }
            println!("cargo:rustc-cfg=skyarc_dusk_study");
            true
        }
        Err(env::VarError::NotPresent) => false,
        _ => panic!("invalid Dusk trial setting"),
    };
    let dusk_mode = dusk_rays::requested(&target, temporal);
    for source in [
        "facade_history.rs",
        "src/apple/msl/facade_history.metal",
        "cluster_shader294.rs",
        "src/gpu/b261/packed.wgsl",
        "trail294.rs",
        "src/apple/msl/trail294.metal",
        "key294.rs",
        "clear305.rs",
        #[cfg(feature = "jitter-lab")]
        "foam305.rs",
        "town305.rs",
        #[cfg(any(feature = "jitter-lab", all(feature = "a1-flight", not(feature = "a1-bake"))))]
        "leaf305.rs",
        "glass_shader294.rs",
    ] {
        println!("cargo:rerun-if-changed={source}");
    }
    for key in ["DEVELOPER_DIR", "SDKROOT", "TOOLCHAINS"] {
        println!("cargo:rerun-if-env-changed={key}");
    }
    let root = run(Command::new("xcrun").args(["--sdk", sdk, "--show-sdk-path"]));
    let xcrun = |tool: &str| {
        let mut cmd = Command::new("xcrun");
        cmd.env("SDKROOT", root.trim()).args(["--sdk", sdk, tool]);
        cmd
    };
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    println!("cargo:rerun-if-env-changed=SKYARC_A1_PACK");
    let pin = out.join("arc294.json");
    if cfg!(feature = "a1-bake") {
        fs::write(pin, b"").unwrap();
    } else {
        let path =
            PathBuf::from(env::var_os("SKYARC_A1_PACK").expect("pre-encode A1 with a1-bake"))
                .join("index.json");
        println!("cargo:rerun-if-changed={}", path.display());
        fs::copy(&path, pin).expect("missing A1 static geometry");
    }
    let apple = Path::new("src/apple");
    let msl = apple.join("msl");
    let variants = msl.join("arc07");
    if temporal {
        println!("cargo:rerun-if-changed=t2b_shader.rs");
        println!("cargo:rerun-if-changed=src/apple/msl/t2.metal");
    }
    let libraries = [
        "clusters",
        "apple",
        "hardware",
        "daylight",
        "clear_dusk",
        "nocturnal",
        "night",
        "post",
        "composite",
    ].into_iter();
    let libraries = libraries.chain(temporal.then_some("t2b"));
    let libraries = libraries.chain((temporal && cfg!(feature = "jitter-lab")).then_some("still"));
    for name in libraries.chain(clear305::LIBS.into_iter().filter(|_| temporal)) {
        let folder = match name {
            "composite" => apple,
            "post" | "t2b" | "still" => msl.as_path(),
            _ => variants.as_path(),
        };
        let src = folder.join(format!("{name}.metal"));
        if !matches!(name, "clusters" | "t2b") && !clear305::LIBS.contains(&name) {
            println!("cargo:rerun-if-changed={}", src.display());
        }
        let object = out.join(format!("{name}.air"));
        let library = out.join(format!("{name}.metallib"));
        let compiled = out.join(format!("{name}.metal"));
        let code = match name {
            _ if clear305::LIBS.contains(&name) => clear305::generate(&out, name),
            "clusters" => cluster_shader294::source(),
            "t2b" => concat!(
                include_str!("src/apple/msl/post.metal"), "\n",
                include_str!("src/apple/composite.metal"), "\n",
                include_str!("src/apple/msl/t2.metal")
            ).to_owned(),
            "apple" | "hardware" | "daylight" | "clear_dusk" | "nocturnal" => {
                let src = fs::read_to_string(&src).unwrap();
                glass_shader294::extend(&key294::apply(&trail294::apply(&src)))
            }
            _ => fs::read_to_string(&src).unwrap(),
        };
        let extra = if temporal
            && matches!(name,"hardware"|"daylight"|"clear_dusk"|"nocturnal") {
            t2b_shader::entries(&code)
        } else { String::new() };
        #[cfg(feature = "facade-history")]
        let code = match name {
            "apple" | "hardware" | "daylight" | "clear_dusk" | "nocturnal" | "night" =>
                facade_history::mark(code),
            "post" => code + "\n" + include_str!("src/apple/msl/facade_history.metal"),
            _ => code,
        };
        let code=code+&extra;
        let code = if name == "dusk_primary" {
            dusk_rays::specialize(code, dusk_mode)
        } else { code };
        #[cfg(all(feature = "a1-flight", not(any(feature = "jitter-lab", feature = "a1-bake"))))]
        if study && name=="dusk_primary" {
            use dusk_rays::Mode;
            let alt = |label: &str, src: String| {
                let lib = out.join(format!("ds_{label}.metallib"));
                let airfile = out.join(format!("ds_{label}.air"));
                let source = out.join(format!("ds_{label}.metal"));
                let full=clear305::append_dusk(&src);
                let full=match label {
                    "scalar"|"tri" => dusk_boundary::transform(&full,label),
                    "fused" => dusk_boundary::transform(&full,"scalar"),
                    _ => full,
                };
                let full=match label {
                    "early"|"lod"|"cut"|"live" => dusk_settled::append(full,label),
                    "slive"|"glive"|"gslive" => dusk_settled::append(full,"live"),
                    _ => full,
                };
                let full=match label {
                    "grid"|"glive"|"gsun"|"gslive" => dusk_grid::specialize(full),
                    _ => full,
                };
                fs::write(&source, full).unwrap();
                run(xcrun("metal").args(["-std=metal3.0","-fpreserve-invariance","-target",air,
                    "-Werror=array-bounds","-c"]).arg(&source).arg("-o").arg(&airfile));
                run(xcrun("metallib").arg(&airfile).arg("-o").arg(&lib));
                assert!(fs::read(lib).unwrap().starts_with(b"MTLB"));
            };
            alt("tree",dusk_back::tree(code.clone()));
            alt("hills",dusk_back::hills(code.clone()));
            alt("dapple",dusk_back::dapple(code.clone()));
            alt("back",dusk_back::apply(code.clone()));
            alt("town",clear305::dusk_city(&code,&out,false));
            let city=clear305::dusk_city(&code,&out,true);
            for label in ["early","lod","cut","live","grid","glive"] { alt(label,code.clone()); }
            for label in ["sun","gsun","slive","gslive"] { alt(label,city.clone()); }
            for label in ["scalar","tri"] { alt(label,city.clone()); }
            alt("fixed",dusk_fixed::specialize(&city,false));
            let combined=dusk_fixed::specialize(&city,true);
            alt("merged",combined.clone());
            alt("fused",combined);
            alt("joint",dusk_back::apply(city));
            alt("detail",dusk_rays::specialize(code.clone(),Mode::Detail));
            alt("tail",dusk_rays::specialize(code.clone(),Mode::Tail));
            alt("both",dusk_rays::specialize(code.clone(),Mode::Both));
            alt("closest",dusk_rays::specialize(code.clone(),Mode::Closest));
            // Upper bound only. Never a candidate or a capture. Preserve tree
            // shadows, sky, terrain masks, aircraft, mirror and time of day.
            for (label, head) in [("townprobe","float town_sun(\n"),("detailprobe","float detail_sun(\n")] {
                let mut partial=code.clone();
                assert_eq!(partial.matches(head).count(),1);
                let start=partial.find(head).unwrap();
                let body=start + partial[start..].find(") {\n").unwrap()+4;
                let end=body+partial[body..].find("\n}\n").unwrap();
                partial.replace_range(body..end,"    return 1.0f;");
                alt(label,partial);
            }
            let mut probe=code.clone();
            for head in ["float town_sun(\n", "float detail_sun(\n"] {
                assert_eq!(probe.matches(head).count(),1);
                let start=probe.find(head).unwrap();
                let body=start + probe[start..].find(") {\n").unwrap()+4;
                let end=body+probe[body..].find("\n}\n").unwrap();
                probe.replace_range(body..end,"    return 1.0f;");
            }
            alt("probe",probe);
        }
        // Label the generated program that actually goes to Metal. Keep
        // rollback and non-device builds separate. Unknown mixes fail closed.
        #[cfg(all(feature = "a1-flight", not(any(feature = "a1-bake", feature = "jitter-lab"))))]
        if name == "day_primary" && target == "aarch64-apple-ios" {
            let variant = match (
                code.matches("= o3_landscape(").count(),
                code.contains("inline O3Town o3_forward("),
                code.matches("t2b_leaf_mask_fs(").count(),
                code.matches("vertex grove_pre_vsOutput grove_pre_vs(").count(),
            ) {
                (0, false, 0, 0) => "base",
                (2, true, 0, 0) => "town",
                (2, true, 1, 1) if temporal => "townleaf",
                _ => panic!("unverified ordinary Day program"),
            };
            assert!(!code.contains("simd_is_helper_thread") && !code.contains("o3_unread"));
            let rollback = env::var("SKYARC_A1_DAY_TOWN").as_deref() == Ok("0");
            assert_eq!(variant == "base", rollback, "Day policy and generated program disagree");
            assert_eq!(variant == "townleaf", clear305::day_crowns_requested(),
                "Day crowns policy and generated program disagree");
            if env::var("SKYARC_A1_AUTOLINK").as_deref() == Ok("1") {
                assert_eq!(variant, "townleaf", "AutoLink requires verified Day TownLeaf");
                println!("cargo:rustc-cfg=skyarc_autolink");
                println!("cargo:rustc-env=SKYARC_A1_PACING=autolink");
            }
            if variant == "townleaf" {
                println!("cargo:rustc-cfg=skyarc_day_townleaf");
            }
            println!("cargo:rustc-cfg=skyarc_day_proof");
            println!("cargo:rustc-env=SKYARC_DAY_PROGRAM={variant}");
        }
        #[cfg(all(feature = "a1-flight", not(any(feature = "jitter-lab", feature = "a1-bake"))))]
        let code = if name == "dusk_primary" && _dusk_leaf {
            let candidate = clear305::append_dusk(&code);
            println!("cargo:rustc-cfg=skyarc_dusk_leaf");
            if _dusk_leaf_ab { println!("cargo:rustc-cfg=skyarc_dusk_leaf_ab"); }
            candidate
        } else { code };
        fs::write(&compiled, code).unwrap();
        let mut metal=xcrun("metal");
        run(metal.args([
                "-std=metal3.0",
                "-fpreserve-invariance",
                "-target",
                air,
                "-Werror=array-bounds",
                "-c",
            ])
            .arg(&compiled)
            .arg("-o")
            .arg(&object));
        run(xcrun("metallib").arg(&object).arg("-o").arg(&library));
        let bytes = fs::read(&library).unwrap();
        assert!(
            bytes.starts_with(b"MTLB") && bytes.len() > 88,
            "bad {sdk} {name} metallib"
        );
    }
}
