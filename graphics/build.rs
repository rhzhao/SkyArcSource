#[cfg(feature = "apple-native")]
mod metal_libraries;
#[path = "src/world/lighting/cloud_map.rs"]
mod cloud_map;
fn check_autolink() {
    use std::env::{var, var_os, VarError::NotPresent};
    for key in ["SKYARC_A1_AUTOLINK", "SKYARC_A1_PACING", "SKYARC_JITTER_LAB", "SKYARC_SLOT_LAB"] {
        println!("cargo:rerun-if-env-changed={key}");
    }
    assert!(var_os("SKYARC_A1_PACING").is_none(), "SKYARC_A1_PACING is compiler output only");
    println!("cargo:rustc-check-cfg=cfg(skyarc_autolink)");
    match var("SKYARC_A1_AUTOLINK").as_deref() {
        Err(NotPresent) => return,
        Ok("1") => (),
        _ => panic!("SKYARC_A1_AUTOLINK must be absent or 1"),
    }
    assert!(
        cfg!(all(feature = "apple-native", feature = "a1-flight",
                 not(any(feature = "dev", feature = "a1-bake", feature = "moire-dev", feature = "jitter-lab"))))
            && var("TARGET").as_deref() == Ok("aarch64-apple-ios")
            && var_os("SKYARC_A1_DAY_TOWN").is_none()
            && var("SKYARC_A1_DAY_TOWNLEAF").as_deref() == Ok("1")
            && var_os("SKYARC_SLOT_LAB").is_none()
            && var_os("SKYARC_JITTER_LAB").is_none(),
        "AutoLink requires the explicit ordinary iOS A1 TownLeaf trial"
    );
}

// Opt in on the ordinary A1 device or a Mac A1 QA build only. Reject
// unsupported experiments explicitly, including a stale secondary toggle.
fn check_dusk_town() {
    use std::env::{var, VarError::NotPresent};
    let flag = |key| {
        println!("cargo:rerun-if-env-changed={key}");
        match var(key).as_deref() {
            Ok("1") => Some(true),
            Ok("0") => Some(false),
            Err(NotPresent) => None,
            _ => panic!("{key} must be 0 or 1"),
        }
    };
    println!("cargo:rustc-check-cfg=cfg(skyarc_dusk_town)");
    let town = flag("SKYARC_A1_DUSK_TOWN").unwrap_or(false);
    let sun = flag("SKYARC_A1_DUSK_TOWN_SUN");
    if !town {
        assert!(sun != Some(true), "Dusk sun option requires SKYARC_A1_DUSK_TOWN=1");
        return;
    }
    assert!(
        cfg!(all(feature = "apple-native", feature = "a1-flight",
            not(any(feature = "dev", feature = "a1-bake", feature = "moire-dev", feature = "jitter-lab"))))
            && matches!(var("TARGET").as_deref(),
                Ok("aarch64-apple-ios" | "aarch64-apple-darwin" | "x86_64-apple-darwin")),
        "Dusk Town requires an ordinary iOS or Mac A1 build"
    );
}

// A05 diagnostics only. Ordinary packages get no counter attachments or state.
fn check_dusk_stages() {
    use std::env::{var, VarError::NotPresent};
    println!("cargo:rustc-check-cfg=cfg(skyarc_dusk_stages)");
    println!("cargo:rerun-if-env-changed=SKYARC_DUSK_STAGES");
    match var("SKYARC_DUSK_STAGES").as_deref() {
        Err(NotPresent) | Ok("0") => return,
        Ok("1") => (),
        _ => panic!("SKYARC_DUSK_STAGES must be absent, 0 or 1"),
    }
    assert!(cfg!(all(feature = "apple-native", feature = "a1-flight",
        not(any(feature = "dev", feature = "a1-bake", feature = "moire-dev", feature = "jitter-lab"))))
        && var("TARGET").as_deref() == Ok("aarch64-apple-ios"),
        "Dusk stage diagnostics require the A1 iOS device build");
    println!("cargo:rustc-cfg=skyarc_dusk_stages");
}

fn check_dusk_grid() {
    use std::env::{var, VarError::NotPresent};
    println!("cargo:rustc-check-cfg=cfg(skyarc_dusk_grid)");
    println!("cargo:rerun-if-env-changed=SKYARC_A1_DUSK_GRID");
    println!("cargo:rerun-if-changed=dusk_grid.rs");
    match var("SKYARC_A1_DUSK_GRID").as_deref() {
        Err(NotPresent) | Ok("0") => return,
        Ok("1") => (),
        _ => panic!("SKYARC_A1_DUSK_GRID must be absent, 0 or 1"),
    }
    assert!(
        cfg!(all(feature = "apple-native", feature = "a1-flight",
            not(any(feature = "a1-bake", feature = "dev", feature = "moire-dev", feature = "jitter-lab"))))
            && var("TARGET").as_deref() == Ok("aarch64-apple-ios"),
        "Dusk Grid requires ordinary iOS A1"
    );
    assert!(var("SKYARC_A1_DUSK_STUDY").as_deref()==Ok("1"),
        "This revision only enables the shadow index in the paired experiment");
    println!("cargo:rustc-cfg=skyarc_dusk_grid");
}

fn main() {
    check_dusk_stages();
    check_autolink();
    check_dusk_grid();
    check_dusk_town();
    if cfg!(feature = "moire-dev") {
        assert!(std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos")
            && !cfg!(any(feature = "a1-bake", feature = "a1-flight")),
            "The facade research paths are restricted to Mac Dev builds");
    }
    println!("cargo:rerun-if-changed=Cargo.toml");
    println!("cargo:rerun-if-changed=Info.plist");
    let manifest = include_str!("Cargo.toml");
    for key in ["dev_build", "apple_build"] {
        let value = manifest.lines()
            .find_map(|l| l.strip_prefix(&format!("{key} = ")))
            .expect("missing SkyArc build number")
            .parse::<u32>().expect("invalid SkyArc build number");
        if key == "dev_build" {
            let plist = include_str!("Info.plist");
            assert!(plist.contains(&format!("<key>CFBundleVersion</key><string>{value}</string>")));
            assert!(plist.contains(&format!("<key>CFBundleShortVersionString</key><string>{}</string>", env!("CARGO_PKG_VERSION"))));
        }
        println!("cargo:rustc-env=SKYARC_{}={value}", key.to_uppercase());
    }
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=src/world/lighting/cloud_map.rs");
    let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
    let (data, records) = cloud_map::generate();
    std::fs::write(out.join("twilight.rg8"), data).unwrap();
    std::fs::write(out.join("twilight.csv"), records).unwrap();
    #[cfg(feature = "apple-native")]
    {
        // build.rs runs on the host. Choose one contract for the target's
        // offline libraries and Rust client, including the native A1 build.
        let temporal = !cfg!(feature = "a1-bake")
            && (cfg!(feature = "moire-dev") || cfg!(feature = "a1-flight"));
        println!("cargo:rustc-check-cfg=cfg(skyarc_t2)");
        if temporal {
            println!("cargo:rustc-cfg=skyarc_t2");
        }
        metal_libraries::build(temporal);
    }
}
