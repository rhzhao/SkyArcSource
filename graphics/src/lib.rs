//! Shared renderer and game session. Desktop and Apple UI hosts provide drawables.
#![deny(unsafe_op_in_unsafe_fn)]
#[cfg(not(any(target_os = "ios", target_os = "visionos")))]
pub mod capture;
pub mod gpu;
mod harbour;
pub mod hud;
#[cfg(any(target_os = "ios", target_os = "visionos"))]
mod mobile;
pub mod panel;
mod post;
mod preparation;
#[cfg(not(any(target_os = "ios", target_os = "visionos")))]
mod probes;
pub mod session;
mod traffic;
pub mod vapour;
mod world;

#[cfg(any(target_os = "macos",target_os="ios"))]
pub mod studio;

#[cfg(all(any(target_os="macos",target_os="ios"),not(feature="survey143")))]
mod atlas;

#[cfg(all(feature="apple-native", any(target_os="macos",target_os="ios"),not(feature="survey143")))]
pub mod apple;
