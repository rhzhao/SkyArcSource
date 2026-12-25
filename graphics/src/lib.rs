//! Shared renderer and game session. Desktop and Apple UI hosts provide drawables.
#![deny(unsafe_op_in_unsafe_fn)]
#[cfg(not(any(target_os = "ios", target_os = "visionos")))]
#[cfg(feature="dev")]
pub mod capture;
#[cfg(feature="dev")]
pub mod gpu;
mod harbour;

/// Keep the ASCII flight atlas independent of any co-compiled native UI.
#[cfg(feature = "dev")]
pub(crate) fn dev_build_label() -> &'static str {
    concat!("DEV ", env!("CARGO_PKG_VERSION"), " / BUILD ", env!("SKYARC_DEV_BUILD"))
}
#[cfg(feature = "apple-native")]
pub(crate) fn build_label() -> &'static str {
    concat!("A1 ", env!("CARGO_PKG_VERSION"), " · Build ", env!("SKYARC_APPLE_BUILD"))
}
#[cfg(all(test, feature = "dev"))]
#[test]
fn dev_hud_has_its_own_ascii_build() {
    assert!(dev_build_label().bytes().all(|b| (32..127).contains(&b)));
    assert!(dev_build_label().ends_with(env!("SKYARC_DEV_BUILD")));
    #[cfg(feature = "apple-native")]
    assert_ne!(dev_build_label(), build_label());
}
#[cfg(feature="dev")]
pub mod hud;
#[cfg(any(target_os = "ios", target_os = "visionos"))]
#[cfg(feature="dev")]
mod mobile;
#[cfg(any(feature="dev", feature="apple-native"))]
pub mod panel;
#[cfg(feature="dev")]
mod post;
#[cfg(feature="dev")]
mod preparation;
#[cfg(not(any(target_os = "ios", target_os = "visionos")))]
#[cfg(feature="dev")]
mod probes;
pub mod session;
mod traffic;
pub mod vapour;
mod world;
#[cfg(all(test, feature = "dev", target_os = "macos", not(feature = "survey143")))]
mod occlusion259;
mod period;
/// Quality routes for the Mac Dev harness. Never in a shipped build.
#[cfg(all(all(test, feature = "dev", target_os = "macos"), not(feature = "survey143")))]
pub mod devroute;

#[cfg(any(target_os = "macos",target_os="ios"))]
pub mod studio;

#[cfg(all(any(target_os="macos",target_os="ios"),not(feature="survey143")))]
#[cfg(feature="dev")]
mod atlas;

#[cfg(all(feature="apple-native", any(target_os="macos",target_os="ios"),not(feature="survey143")))]
pub mod apple;
