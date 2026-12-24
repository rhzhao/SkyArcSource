//! Screen-footprint LOD for SkyArcEngine. Prototype, not wired into any
//! shipping client. Std only, so it builds inside `graphics` or alone.
//!
//! - [`footprint`]: how much geometry a part of the picture deserves
//! - [`dag`]: a continuous cluster hierarchy that supplies exactly that
//! - [`appearance`]: colour of removed details folded into what remains
//! - [`city`]: SkyArc's own rules for what may be reduced
//! - [`simplify`]: the reduction step behind it, written for loose parts
pub mod appearance;
pub mod city;
pub mod dag;
pub mod footprint;
pub mod simplify;
pub mod vec;
