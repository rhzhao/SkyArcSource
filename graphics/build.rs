#[cfg(feature = "apple-native")]
mod metal_libraries;
#[path = "src/world/lighting/cloud_map.rs"]
mod cloud_map;
fn main() {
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
        // One identity for the host encoder and the two halves of the native reader.
        let field = |key: &str| {
            let prefix = format!("{key} = ");
            manifest.lines().find_map(|line| line.strip_prefix(&prefix))
                .and_then(|s| s.strip_prefix('"')?.strip_suffix('"'))
                .expect("missing A1 pack metadata")
        };
        let generation = field("a1_generation");
        let directory = field("a1_asset_dir");
        let index = field("a1_index");
        assert_eq!(generation.rsplit('/').next(), Some(env!("CARGO_PKG_VERSION")));
        assert!(directory.starts_with("Arc") && directory.chars().all(|c| c.is_ascii_alphanumeric()));
        assert_eq!(index, format!("{}.json", directory.to_ascii_lowercase()));
        println!("cargo:rustc-env=SKYARC_A1_GENERATION={generation}");
        println!("cargo:rustc-env=SKYARC_A1_ASSET_DIR={directory}");
        metal_libraries::build(index, generation);
    }
}
