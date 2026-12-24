//! Private ABI mirror of native/sky_bridge.h. Use sky-aero for safe ownership.
use std::ffi::{c_float, c_int};
pub const VERSION: u32 = 2;
pub const CHANNELS: usize = 76;
#[repr(C)]
pub struct SkyAero {
    _opaque: [u8; 0],
}
#[repr(C)]
pub struct Launch {
    pub x: f32,
    pub y: f32,
    pub z: f32,
    pub heading_deg: f32,
    pub speed: f32,
    pub fuel_fraction: f32,
    pub temperature_k_delta: f32,
    pub ground_y: f32,
    pub grounded: u32,
}
#[repr(C)]
pub struct Controls {
    pub pitch: f32,
    pub roll: f32,
    pub yaw: f32,
    pub throttle: f32,
    pub air_brake: f32,
    pub wheel_brake: f32,
    pub gear: u32,
    pub sas: u32,
    pub smooth_trim: u32,
}
extern "C" {
    pub fn sky_check_abi(
        version: u32,
        launch_size: usize,
        controls_size: usize,
        align_launch: usize,
        align_controls: usize,
        channels: usize,
    ) -> c_int;
    pub fn sky_create(
        s: *const Launch,
        query: Option<extern "C" fn(f32, f32) -> f32>,
    ) -> *mut SkyAero;
    pub fn sky_destroy(p: *mut SkyAero);
    pub fn sky_profile(p: *mut SkyAero, mode: u32);
    pub fn sky_step(p: *mut SkyAero, c: *const Controls);
    pub fn sky_snapshot(p: *const SkyAero, out: *mut c_float);
    pub fn sky_density(p: *const SkyAero, height: f32) -> c_float;
    pub fn sky_environment(p: *mut SkyAero, east: f32, up: f32, south: f32, humidity: f32);
    pub fn sky_cold_start(p: *mut SkyAero);
    pub fn sky_airdata(p: *const SkyAero, altitude: f32, mach: f32, out: *mut f32);
    pub fn sky_motion(p: *mut SkyAero, state: *const c_float);
    pub fn sky_body(p: *mut SkyAero, state: *const c_float);
    pub fn sky_hold(p: *mut SkyAero, enabled: u32);
    pub fn sky_fuel(p: *mut SkyAero, fraction: f32);
    pub fn sky_temperature(p: *mut SkyAero, delta: f32);
}
