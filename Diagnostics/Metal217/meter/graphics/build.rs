#[cfg(feature = "apple-native")]
mod native_shaders;
#[path = "src/world/lighting/cloud_map.rs"]
mod cloud_map;
fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=src/world/lighting/cloud_map.rs");
    let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
    let (data, records) = cloud_map::generate();
    std::fs::write(out.join("twilight.rg8"), data).unwrap();
    std::fs::write(out.join("twilight.csv"), records).unwrap();
    #[cfg(feature = "apple-native")]
    native_shaders::generate();
}
