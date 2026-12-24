//! Shared renderer and game session. Desktop and Apple UI hosts provide drawables.
#![deny(unsafe_op_in_unsafe_fn)]
#[cfg(not(any(target_os = "ios", target_os = "visionos")))]
#[cfg(feature="dev")]
pub mod capture;
#[cfg(feature="dev")]
pub mod gpu;
mod harbour;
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
