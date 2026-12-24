#[cfg(all(
    feature = "apple-native",
    any(target_os = "macos", target_os = "ios"),
    not(feature = "survey143")
))]
fn main() {
    sky_arc::apple::run()
}
#[cfg(not(all(
    any(target_os = "macos", target_os = "ios"),
    not(feature = "survey143")
)))]
fn main() {
    eprintln!("Use the current Apple map and an Apple target");
}
