use std::{env, path::PathBuf, process::Command};

fn run(cmd: &mut Command) {
    let status = cmd
        .status()
        .unwrap_or_else(|e| panic!("Cannot start {cmd:?}: {e}"));
    assert!(status.success(), "Native compilation failed: {cmd:?}");
}

fn main() {
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    let cc = env::var("CC").unwrap_or_else(|_| "clang".into());
    let mut ar = Command::new(env::var("AR").unwrap_or_else(|_| "ar".into()));
    ar.arg("crs").arg(out.join("libskyarc_abi.a"));
    for var in ["CC", "AR"] {
        println!("cargo:rerun-if-env-changed={var}");
    }
    for dir in ["native", "../../vendor/agy", "../../vendor/web-simd"] {
        println!("cargo:rerun-if-changed={dir}");
    }
    for file in [
        "AeroAircraft",
        "AeroAtmosphere",
        "AeroPropulsionGear",
        "AeroRigidBody",
        "AeroSurface",
        "sky_bridge",
    ] {
        let dir = if file == "sky_bridge" {
            "native"
        } else {
            "../../vendor/agy/src"
        };
        let obj = out.join(format!("{file}.o"));
        let mut cmd = Command::new(&cc);
        cmd.args([
            "-std=c17",
            "-ffp-contract=off",
            "-fno-fast-math",
            "-O3",
            "-fPIC",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I../../vendor/web-simd",
            "-I../../vendor/agy/include",
            "-c",
        ])
        .arg(format!("{dir}/{file}.c"))
        .arg("-o")
        .arg(&obj);
        run(&mut cmd);
        ar.arg(obj);
    }
    run(&mut ar);
    println!("cargo:rustc-link-search=native={}", out.display());
    println!("cargo:rustc-link-lib=static=skyarc_abi");
    println!("cargo:rustc-link-lib=m");
}
