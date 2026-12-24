use std::{env, fs, path::PathBuf, process::Command};
fn main() {
    // Invalidate separately for each Apple deployment target, including a
    // host rebuild immediately following a simulator build.
    for name in [
        "MACOSX_DEPLOYMENT_TARGET",
        "IPHONEOS_DEPLOYMENT_TARGET",
        "XROS_DEPLOYMENT_TARGET",
    ] {
        println!("cargo:rerun-if-env-changed={name}");
    }
    let dir = PathBuf::from(env::var_os("OUT_DIR").unwrap()).join("arc");
    for path in [
        "tests/observations.c",
        "native",
        "../../vendor/agy",
        "../../vendor/web-simd",
    ] {
        println!("cargo:rerun-if-changed={path}");
    }
    // Preserve the Web provenance files verbatim and apply the local game changes
    // to a clean, target-specific copy on every rebuild.
    for part in ["src", "include"] {
        fs::create_dir_all(dir.join(part)).unwrap();
        for ent in fs::read_dir(format!("../../vendor/agy/{part}")).unwrap() {
            let file = ent.unwrap();
            if file.path().is_file() {
                fs::copy(file.path(), dir.join(part).join(file.file_name())).unwrap();
            }
        }
    }
    fs::copy(
        "../../vendor/web-simd/simd/simd.h",
        dir.join("include/arc_vectors.h"),
    )
    .unwrap();
    let patch = fs::canonicalize("native/physics.patch").unwrap();
    let applied = Command::new("patch")
        .current_dir(&dir)
        .args(["-s", "-p1", "-F0", "-i"])
        .arg(patch)
        .status()
        .unwrap();
    assert!(
        applied.success(),
        "physics patch no longer applies to the pinned upstream"
    );
    let mut build = cc::Build::new();
    // Only the private SIMD translation units require Clang's ext_vector_type.
    // cc-rs supplies the target SDK, architecture, simulator and archiver flags.
    build
        .compiler("clang")
        .std("c17")
        .include(dir.join("include"))
        .include("native")
        .file("native/airmass.c")
        .file("tests/observations.c")
        .flag("-ffp-contract=off")
        .flag("-fno-fast-math")
        .opt_level(3)
        .warnings_into_errors(true)
        .file("native/sky_bridge.c");
    for file in [
        "AeroAircraft",
        "AeroAtmosphere",
        "AeroPropulsionGear",
        "AeroRigidBody",
        "AeroSurface",
    ] {
        build.file(dir.join("src").join(format!("{file}.c")));
    }
    build.compile("skyarc_abi");
    println!("cargo:rustc-link-lib=m");
}
