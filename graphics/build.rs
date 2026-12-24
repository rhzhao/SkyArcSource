#[cfg(feature = "apple-native")]
mod native_shaders;
fn main() {
    #[cfg(feature = "apple-native")]
    native_shaders::generate();
}
