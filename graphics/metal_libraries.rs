//! Offline target-specific Metal compilation for A1.
#[cfg(feature = "facade-history")]
#[path = "facade_history.rs"]
mod facade_history;
#[cfg(all(feature="moire-dev", target_os="macos", not(feature="a1-bake")))]
#[path="t2b_shader.rs"]
mod t2b_shader;
#[path = "cluster_shader294.rs"]
mod cluster_shader294;
#[path = "glass_shader294.rs"]
mod glass_shader294;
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
    for source in [
        "facade_history.rs",
        "src/apple/msl/facade_history.metal",
        "cluster_shader294.rs",
        "src/gpu/b261/packed.wgsl",
        "trail294.rs",
        "src/apple/msl/trail294.metal",
        "key294.rs",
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
    #[cfg(all(feature="moire-dev", target_os="macos", not(feature="a1-bake")))]
    if sdk == "macosx" {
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
    #[cfg(all(feature="moire-dev", target_os="macos", not(feature="a1-bake")))]
    let libraries = libraries.chain((sdk == "macosx").then_some("t2b"));
    for name in libraries {
        let folder = match name {
            "composite" => apple,
            "post" | "t2b" => msl.as_path(),
            _ => variants.as_path(),
        };
        let src = folder.join(format!("{name}.metal"));
        if !matches!(name, "clusters" | "t2b") {
            println!("cargo:rerun-if-changed={}", src.display());
        }
        let object = out.join(format!("{name}.air"));
        let library = out.join(format!("{name}.metallib"));
        let compiled = out.join(format!("{name}.metal"));
        let code = match name {
            "clusters" => cluster_shader294::source(),
            #[cfg(all(feature="moire-dev", target_os="macos", not(feature="a1-bake")))]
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
        #[cfg(all(feature="moire-dev", target_os="macos", not(feature="a1-bake")))]
        let extra = if sdk == "macosx"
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
        #[cfg(all(feature="moire-dev", target_os="macos", not(feature="a1-bake")))]
        let code=code+&extra;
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
