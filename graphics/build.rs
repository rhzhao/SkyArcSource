#[path = "src/world/lighting/cloud_map.rs"]
mod cloud_map;
#[cfg(feature = "apple-native")]
mod metal_libraries;
fn main() {
    println!("cargo:rerun-if-changed=Cargo.toml");
    println!("cargo:rerun-if-changed=Info.plist");
    let manifest = include_str!("Cargo.toml");
    for key in ["dev_build", "apple_build"] {
        let value = manifest
            .lines()
            .find_map(|l| l.strip_prefix(&format!("{key} = ")))
            .expect("missing SkyArc build number")
            .parse::<u32>()
            .expect("invalid SkyArc build number");
        if key == "dev_build" {
            let plist = include_str!("Info.plist");
            assert!(plist.contains(&format!(
                "<key>CFBundleVersion</key><string>{value}</string>"
            )));
            assert!(plist.contains(&format!(
                "<key>CFBundleShortVersionString</key><string>{}</string>",
                env!("CARGO_PKG_VERSION")
            )));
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
    metal_libraries::build();
}
