//! Compile the frozen 249 Metal sources for the *target* SDK. No shader
//! translation, shared shader cache or runtime source fallback is involved.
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

pub(super) fn build() {
    let target = env::var("TARGET").unwrap();
    let (sdk, air) = match target.as_str() {
        "aarch64-apple-darwin" | "x86_64-apple-darwin" => ("macosx", "air64-apple-macos13.0"),
        "aarch64-apple-ios" => ("iphoneos", "air64-apple-ios17.0"),
        "aarch64-apple-ios-sim" | "x86_64-apple-ios" => {
            ("iphonesimulator", "air64-apple-ios17.0-simulator")
        }
        _ => panic!("unsupported SkyArc Apple target: {target}"),
    };
    println!("cargo:rerun-if-changed=metal_libraries.rs");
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
    let apple = Path::new("src/apple");
    let msl = apple.join("msl");
    let variants = msl.join("arc07");
    for name in [
        "apple",
        "hardware",
        "daylight",
        "clear_dusk",
        "nocturnal",
        "night",
        "post",
        "composite",
    ] {
        let folder = match name {
            "composite" => apple,
            "post" => msl.as_path(),
            _ => variants.as_path(),
        };
        let src = folder.join(format!("{name}.metal"));
        println!("cargo:rerun-if-changed={}", src.display());
        let object = out.join(format!("{name}.air"));
        let library = out.join(format!("{name}.metallib"));
        // Keep a byte-for-byte copy for the existing source contract tests.
        // Only the binary libraries are embedded in the app.
        fs::copy(&src, out.join(format!("{name}.metal"))).unwrap();
        run(xcrun("metal")
            .args([
                "-std=metal3.0",
                "-target",
                air,
                "-Werror=array-bounds",
                "-c",
            ])
            .arg(&src)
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
