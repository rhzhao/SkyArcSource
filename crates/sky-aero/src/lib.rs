//! Safe owner of a single C17 simulation. All FFI calls are confined here.
use sky_aero_sys as sys;
use std::{
    mem::{align_of, size_of},
    ptr::NonNull,
};
pub type Snapshot = [f32; sys::CHANNELS];
pub const HZ: u32 = 120;
pub const DT: f64 = 1.0 / HZ as f64;
pub type Result<T> = std::result::Result<T, &'static str>;

#[derive(Clone, Copy, Debug)]
pub struct Launch {
    pub xyz: [f32; 3],
    pub heading_deg: f32,
    pub speed: f32,
    pub ground_y: f32,
    pub grounded: bool,
    pub fuel_fraction: f32,
    pub temperature_delta: f32,
}
#[derive(Default)]
pub struct Command {
    pub pitch: f32,
    pub roll: f32,
    pub yaw: f32,
    pub throttle: f32,
    pub air_brake: bool,
    pub wheel_brake: bool,
    pub gear: bool,
    pub sas: bool,
    pub smooth_trim: bool,
}
#[repr(u32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Profile {
    Legacy,
    Sim,
    Arcade,
}
pub struct Aircraft {
    // The pointer is owned, never cloned or exposed. Mutation needs &mut self.
    handle: NonNull<sys::SkyAero>,
}
impl Aircraft {
    pub fn launch(params: Launch) -> Result<Self> {
        Self::with_ground(params, None)
    }
    /// The callback is a static function. It must not panic or re-enter the caller.
    pub fn with_ground(
        params: Launch,
        query: Option<extern "C" fn(f32, f32) -> f32>,
    ) -> Result<Self> {
        let Launch {
            xyz: [x, y, z],
            heading_deg,
            speed,
            ground_y,
            grounded,
            fuel_fraction,
            temperature_delta,
        } = params;
        if ![x, y, z, ground_y, heading_deg]
            .iter()
            .all(|v| v.is_finite())
            || !(0.0..=1.0).contains(&fuel_fraction)
            || !(-15.0..=20.0).contains(&temperature_delta)
            || !(0.0..=2000.0).contains(&speed)
        {
            return Err("invalid launch");
        }
        let spec = sys::Launch {
            x,
            y,
            z,
            heading_deg,
            speed,
            fuel_fraction,
            ground_y,
            grounded: grounded.into(),
            temperature_k_delta: temperature_delta,
        };
        // SAFETY: the handshake uses only scalar types. It precedes the first
        // struct access. C copies launch data and retains only the optional static function address.
        unsafe {
            if sys::sky_check_abi(
                sys::VERSION,
                size_of::<sys::Launch>(),
                size_of::<sys::Controls>(),
                align_of::<sys::Launch>(),
                align_of::<sys::Controls>(),
                sys::CHANNELS,
            ) != 1
            {
                return Err("mismatched sky ABI");
            }
            Ok(Self {
                handle: NonNull::new(sys::sky_create(&spec, query))
                    .ok_or("native allocation failed")?,
            })
        }
    }
    pub fn snapshot(&self) -> Result<Snapshot> {
        let mut a = [0.0; sys::CHANNELS];
        // SAFETY: construction checks the output size. C only writes to a.
        unsafe { sys::sky_snapshot(self.handle.as_ptr(), a.as_mut_ptr()) }
        if a.iter().all(|v| v.is_finite()) {
            Ok(a)
        } else {
            Err("non-finite native state")
        }
    }
    pub fn step(&mut self, input: Command) -> Result<Snapshot> {
        let Command {
            pitch,
            roll,
            yaw,
            throttle,
            air_brake,
            wheel_brake,
            gear,
            sas,
            smooth_trim,
        } = input;
        if ![pitch, roll, yaw].iter().all(|v| (-1.0..=1.0).contains(v))
            || !(0.0..=1.0).contains(&throttle)
        {
            return Err("invalid native command");
        }
        let cmd = sys::Controls {
            pitch,
            roll,
            yaw,
            throttle,
            air_brake: air_brake as u8 as f32,
            wheel_brake: wheel_brake as u8 as f32,
            gear: gear.into(),
            sas: sas.into(),
            smooth_trim: smooth_trim.into(),
        };
        // SAFETY: unique live handle and a correctly sized borrowed command.
        unsafe { sys::sky_step(self.handle.as_ptr(), &cmd) }
        self.snapshot()
    }
    fn check_motion(a: &Snapshot) -> Result<()> {
        let norm = a[9..13].iter().map(|x| x * x).sum::<f32>();
        if !(0.999..=1.001).contains(&norm) || !a[..13].iter().all(|x| x.is_finite()) {
            return Err("invalid motion");
        }
        Ok(())
    }
    pub fn apply_motion(&mut self, a: &Snapshot) -> Result<()> {
        Self::check_motion(a)?;
        // SAFETY: C copies only the first thirteen components of a full snapshot.
        unsafe { sys::sky_motion(self.handle.as_ptr(), a.as_ptr()) }
        Ok(())
    }
    pub fn set_body(&mut self, a: &Snapshot) -> Result<()> {
        if !a[13..=14].iter().all(|v| (0.0..=1.0).contains(v)) {
            return Err("invalid initial body");
        }
        Self::check_motion(a)?;
        // SAFETY: exclusive live handle, initialized snapshot of checked length.
        unsafe { sys::sky_body(self.handle.as_ptr(), a.as_ptr()) }
        Ok(())
    }
    pub fn handling(&mut self, profile: Profile) {
        // SAFETY: exclusive access to the owned instance and a bounded mode.
        unsafe { sys::sky_profile(self.handle.as_ptr(), profile as u32) }
    }
    pub fn density(&self, altitude: f32) -> f32 {
        // SAFETY: read-only live model, scalar argument, no retained pointers.
        unsafe { sys::sky_density(self.handle.as_ptr(), altitude) }
    }
    /// World-space [east, up, south] m/s. Relative humidity is a fraction.
    pub fn environment(&mut self, wind: [f32; 3], humidity: f32) -> Result<()> {
        if !wind.iter().all(|v| (-150.0..=150.0).contains(v)) || !(0.0..=1.0).contains(&humidity) {
            return Err("invalid atmosphere");
        }
        let [x, y, z] = wind;
        // SAFETY: all inputs are bounded scalars on an exclusively owned model.
        unsafe { sys::sky_environment(self.handle.as_ptr(), x, y, z, humidity) }
        Ok(())
    }
    /// Only called by the parked-game scenario before the first simulation step.
    pub fn cold_start(&mut self) {
        // SAFETY: unique ownership, no other arguments.
        unsafe { sys::sky_cold_start(self.handle.as_ptr()) }
    }
    /// Static temperature K, pressure Pa, density kg/m³, sound speed and CAS m/s.
    pub fn airdata(&self, altitude: f32, mach: f32) -> Result<[f32; 5]> {
        if !altitude.is_finite() || !(0.0..=8.0).contains(&mach) {
            return Err("invalid airdata query");
        }
        let mut sample = [0.; 5];
        // SAFETY: a live read-only model and exactly five writable floats.
        unsafe { sys::sky_airdata(self.handle.as_ptr(), altitude, mach, sample.as_mut_ptr()) }
        Ok(sample)
    }
    pub fn hold(&mut self, on: bool) {
        // SAFETY: exclusive live handle and a scalar flag.
        unsafe { sys::sky_hold(self.handle.as_ptr(), on.into()) }
    }
    pub fn fuel(&mut self, fraction: f32) -> Result<()> {
        if !(0.0..=1.0).contains(&fraction) {
            return Err("invalid fuel preset");
        }
        // SAFETY: exclusive live handle, checked scalar value.
        unsafe { sys::sky_fuel(self.handle.as_ptr(), fraction) }
        Ok(())
    }
    pub fn temperature(&mut self, delta: f32) -> Result<()> {
        if !(-15.0..=20.0).contains(&delta) {
            return Err("invalid temperature");
        }
        // SAFETY: exclusive live handle, checked scalar value.
        unsafe { sys::sky_temperature(self.handle.as_ptr(), delta) }
        Ok(())
    }
}
impl Drop for Aircraft {
    fn drop(&mut self) {
        // SAFETY: sky_create succeeded. This is the sole owning reference.
        unsafe { sys::sky_destroy(self.handle.as_ptr()) }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    fn spec() -> Launch {
        Launch {
            xyz: [137., 8.6, 9380.],
            heading_deg: 0.,
            speed: 242.,
            ground_y: 0.,
            grounded: false,
            fuel_fraction: 4500. / 8200.,
            temperature_delta: 0.,
        }
    }
    #[test]
    fn handle_isolation() {
        let mut a = Aircraft::launch(spec()).unwrap();
        let mut b = Aircraft::launch(spec()).unwrap();
        let mut reference = Aircraft::launch(spec()).unwrap();
        let initial = b.snapshot().unwrap();
        for _ in 0..120 {
            a.step(Command {
                roll: 0.45,
                ..Default::default()
            })
            .unwrap();
            b.step(Command {
                sas: true,
                smooth_trim: true,
                throttle: 0.38,
                ..Default::default()
            })
            .unwrap();
        }
        drop(a);
        assert_eq!(reference.snapshot().unwrap(), initial);
        for _ in 0..120 {
            reference
                .step(Command {
                    sas: true,
                    smooth_trim: true,
                    throttle: 0.38,
                    ..Default::default()
                })
                .unwrap();
        }
        assert_eq!(reference.snapshot().unwrap(), b.snapshot().unwrap());
    }
    #[test]
    fn rejects_nonfinite_before_mutation() {
        let mut a = Aircraft::launch(spec()).unwrap();
        let initial = a.snapshot().unwrap();
        assert!(a
            .step(Command {
                pitch: f32::NAN,
                ..Default::default()
            })
            .is_err());
        assert!(a.apply_motion(&[0.; 76]).is_err());
        assert!(a.fuel(1.2).is_err());
        assert!(a.temperature(f32::INFINITY).is_err());
        assert_eq!(initial, a.snapshot().unwrap());
    }
    #[test]
    fn incompatible_layouts_rejected() {
        // SAFETY: the handshake accepts any integers and touches no memory.
        unsafe {
            assert_eq!(sys::sky_check_abi(sys::VERSION + 1, 36, 36, 4, 4, 76), 0);
            assert_eq!(sys::sky_check_abi(sys::VERSION, 36, 36, 4, 4, 75), 0);
        }
    }
}
