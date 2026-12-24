//! Shared renderer and game session. Desktop and Apple UI hosts provide drawables.
#![deny(unsafe_op_in_unsafe_fn)]
#[cfg(not(any(target_os = "ios", target_os = "visionos")))]
#[cfg(feature="dev")]
pub mod capture;
#[cfg(feature="dev")]
pub mod gpu;
mod harbour;

/// The debug overlay and both bundle packagers use the same build metadata.
#[cfg(any(feature = "dev", feature = "apple-native"))]
pub(crate) fn build_label() -> &'static str {
    if cfg!(feature = "apple-native") {
        concat!("A1 ", env!("CARGO_PKG_VERSION"), " · Build ", env!("SKYARC_APPLE_BUILD"))
    } else {
        concat!("DEV ", env!("CARGO_PKG_VERSION"), " / BUILD ", env!("SKYARC_DEV_BUILD"))
    }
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
mod period;

#[cfg(any(target_os = "macos",target_os="ios"))]
pub mod studio;

#[cfg(all(any(target_os="macos",target_os="ios"),not(feature="survey143")))]
#[cfg(feature="dev")]
mod atlas;

#[cfg(all(feature="apple-native", any(target_os="macos",target_os="ios"),not(feature="survey143")))]
pub mod apple;

#[cfg(test)] #[path="apple/route.rs"] mod flight235;
#[cfg(test)] mod test235;
