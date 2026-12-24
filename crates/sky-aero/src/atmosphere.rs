//! The original dry model retains single-precision layer constants for old recordings.
//! Sim/Arcade integrate a column in geopotential height using double precision.
use crate::{
    math::Vec3,
    types::{Air, Model},
    G,
};

/// The replay, the exact port, and the revised local-flow model share one sampler.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) enum Flow {
    #[default]
    Legacy,
    Reference,
    Local,
}
impl Flow {
    pub fn uses_sections(self) -> bool {
        self != Self::Legacy
    }
}

#[derive(Clone, Copy, Debug)]
pub(crate) struct Heat {
    half_gamma_minus_one: f32,
    pub pressure_power: f32,
    /// Relative to the dry-air mass-flow calibration.
    pub mass_factor: f32,
}
impl Default for Heat {
    fn default() -> Self {
        Self {
            half_gamma_minus_one: 0.2,
            pressure_power: 3.5,
            mass_factor: 1.,
        }
    }
}
impl Heat {
    pub fn total_ratio(self, mach: f32) -> f32 {
        1. + self.half_gamma_minus_one * mach * mach
    }
    // Eckert reference temperature for an approximately adiabatic wall.
    // Use a single bounded recovery fraction, without simulating wall heat storage.
    pub fn film_ratio(self, mach: f32) -> f32 {
        const RECOVERY: f32 = 0.89;
        1. + 0.72 * RECOVERY * self.half_gamma_minus_one * mach * mach
    }
    fn from_mixture(gamma: f64, gas: f64) -> Self {
        if gamma == 1.4 && gas == R_DRY {
            return Self::default();
        }
        Self {
            half_gamma_minus_one: ((gamma - 1.) * 0.5) as f32,
            pressure_power: (gamma / (gamma - 1.)) as f32,
            mass_factor: ((gamma / 1.4) * (R_DRY / gas)).sqrt() as f32,
        }
    }
}

const R_DRY: f64 = 287.05287;
const R_VAPOUR: f64 = 461.5;

// Specific humidity by mass, not relative humidity. Use fixed species heat
// capacities over the narrow temperature range of the game's marine layer.
fn mixture(q: f64) -> (f64, f64) {
    if q <= 0. {
        return (1.4, R_DRY);
    }
    let cp = (1. - q) * (3.5 * R_DRY) + q * 1850.;
    let gas = (1. - q) * R_DRY + q * R_VAPOUR;
    (cp / (cp - gas), gas)
}

pub(crate) fn isa(alt: f32, offset: f32, wind: Vec3) -> Air {
    const R: f32 = 287.05287;
    let h = if alt.is_finite() {
        alt.clamp(-500., 47000.)
    } else {
        0.
    };
    let (t0, p) = if h <= 11000. {
        let t = 288.15 - 0.0065 * h;
        (t, 101325. * (t / 288.15).powf(-G / (R * (-0.0065))))
    } else if h <= 20000. {
        (216.65, 22632.06 * (-G * (h - 11000.) / (R * 216.65)).exp())
    } else if h <= 32000. {
        let t = 216.65 + 0.001 * (h - 20000.);
        (t, 5474.889 * (t / 216.65).powf(-G / (R * 0.001)))
    } else {
        let t = 228.65 + 0.0028 * (h - 32000.);
        (t, 868.0187 * (t / 228.65).powf(-G / (R * 0.0028)))
    };
    let delta = if offset.is_finite() {
        offset.clamp(-45., 45.)
    } else {
        0.
    };
    let t = (t0 + delta).max(150.);
    let rho = p / (R * t);
    Air {
        temperature_k: t,
        pressure_pa: p,
        density_kg_m3: rho,
        speed_of_sound_mps: (1.4 * R * t).sqrt(),
        density_ratio_sigma: rho / 1.225,
        pressure_ratio_delta: p / 101325.,
        temp_ratio_theta: t / 288.15,
        dynamic_viscosity_pa_s: 1.716e-5
            * (t / 273.15).powf(1.5)
            * ((273.15 + 110.4) / (t + 110.4)),
        wind_velocity_world: wind,
        flow: Flow::Legacy,
        heat: Heat::default(),
        arc49: false,
    }
}

pub(crate) fn local(m: &Model, alt: f32) -> Air {
    if m.sky_profile == 0 {
        return isa(alt, m.isa_temp_offset_k, m.ambient_wind_world);
    }
    const RADIUS: f64 = 6356766.;
    const R: f64 = R_DRY;
    const GRAVITY: f64 = 9.80665;
    let z = if alt.is_nan() {
        -500.
    } else {
        f64::from(alt).clamp(-500., 47000.)
    };
    let h = RADIUS * z / (RADIUS + z);
    let mut t = 288.15 + f64::from(m.isa_temp_offset_k);
    let mut p = 101325.;
    let mut bottom = 0.;
    for (top, lapse) in [
        (11000., -0.0065),
        (20000., 0.),
        (32000., 0.001),
        (47000., 0.0028),
    ] {
        let dh = h.min(top) - bottom;
        let upper = t + dh * lapse;
        p *= if lapse == 0. {
            (-GRAVITY * dh / (R * t)).exp()
        } else {
            (upper / t).powf(-GRAVITY / (R * lapse))
        };
        t = upper;
        if h <= top {
            break;
        }
        bottom = top;
    }
    // Humidity here is local. The upstream weather field already attenuates it with altitude.
    let vapour = if m.sky_humidity > 0. {
        let c = t - 273.15;
        (0.08 * p).min(f64::from(m.sky_humidity) * 611.2 * (17.62 * c / (243.12 + c)).exp())
    } else {
        0.
    };
    let rho = ((p - vapour) / R + vapour / R_VAPOUR) / t;
    let flow = match m.aerodynamics {
        crate::Aerodynamics::Reference160 => Flow::Reference,
        crate::Aerodynamics::LocalFlow | crate::Aerodynamics::Battle237 => Flow::Local,
    };
    let (gamma, gas) = if flow == Flow::Local {
        mixture(vapour / (R_VAPOUR * t * rho))
    } else {
        (1.4, R_DRY)
    };
    Air {
        temperature_k: t as f32,
        pressure_pa: p as f32,
        density_kg_m3: rho as f32,
        speed_of_sound_mps: (gamma * p / rho).sqrt() as f32,
        density_ratio_sigma: (rho / 1.225) as f32,
        pressure_ratio_delta: (p / 101325.) as f32,
        temp_ratio_theta: (t / 288.15) as f32,
        dynamic_viscosity_pa_s: (1.458e-6 * t * t.sqrt() / (t + 110.4)) as f32,
        wind_velocity_world: m.ambient_wind_world,
        flow,
        heat: Heat::from_mixture(gamma, gas),
        arc49: m.arc49,
    }
}

fn legacy_cas(mach: f32, pressure: f32) -> f32 {
    if !mach.is_finite() || mach < 1e-4 {
        return 0.;
    }
    let p = if pressure.is_finite() && pressure > 1. {
        pressure
    } else {
        101325.
    };
    let qc = if mach <= 1. {
        p * ((1. + 0.2 * mach * mach).powf(3.5) - 1.)
    } else {
        let m2 = mach * mach;
        let m7 = m2 * m2 * m2 * mach;
        p * (166.92158 * m7 / (7. * m2 - 1.).powf(2.5).max(1e-4) - 1.)
    };
    let term = ((qc / 101325.).max(0.) + 1.).powf(2. / 7.) - 1.;
    340.294 * (5. * term.max(0.)).sqrt()
}

fn pitot(m: f64) -> f64 {
    let m2 = m * m;
    166.92158009316827 * m2 / (7. - 1. / m2).powf(2.5)
}

pub(crate) fn calibrated(mach: f32, pressure: f32, section: bool) -> f32 {
    if !section {
        return legacy_cas(mach, pressure);
    }
    if !(mach > 0. && pressure > 0.) {
        return 0.;
    }
    let m = f64::from(mach);
    let ratio = f64::from(pressure) / 101325.
        * if m <= 1. {
            (3.5 * (0.2 * m * m).ln_1p()).exp_m1()
        } else {
            pitot(m) - 1.
        };
    // Use impact pressure, not true Mach, to choose the inverse at sea level.
    if ratio <= 0.892929158737854 {
        return (340.293988 * (5. * (ratio.ln_1p() * (2. / 7.)).exp_m1()).sqrt()) as f32;
    }
    let (mut lo, mut hi) = (1., (m * 1.1).max(2.));
    for _ in 0..25 {
        let mid = (lo + hi) * 0.5;
        if pitot(mid) < 1. + ratio {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    (340.293988 * ((lo + hi) * 0.5)) as f32
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn moist_air_changes_acoustics_without_changing_pressure() {
        let mut m = Model {
            sky_profile: 1,
            isa_temp_offset_k: 15.,
            ..Model::default()
        };
        let dry = local(&m, 0.);
        m.sky_humidity = 0.90;
        let wet = local(&m, 0.);
        assert_eq!(wet.pressure_pa, dry.pressure_pa);
        assert!(wet.speed_of_sound_mps > dry.speed_of_sound_mps);
        // Independent low-order acoustic approximation, c² ∝ T(1+0.51q).
        let q = (1.0 / f64::from(wet.density_kg_m3) - 1. / f64::from(dry.density_kg_m3))
            / (R_VAPOUR / 101325. * 303.15 - 1. / f64::from(dry.density_kg_m3));
        let expected = (1. + 0.51 * q).sqrt();
        assert!(
            (f64::from(wet.speed_of_sound_mps / dry.speed_of_sound_mps) - expected).abs() < 0.0003
        );
        assert!(wet.heat.total_ratio(1.) < dry.heat.total_ratio(1.));
        assert_eq!(dry.heat.mass_factor, 1.);
        assert!((0.98..1.).contains(&wet.heat.mass_factor));
        m.aerodynamics = crate::Aerodynamics::Reference160;
        let reference = local(&m, 0.);
        assert_eq!(wet.density_kg_m3, reference.density_kg_m3);
        assert!(wet.speed_of_sound_mps < reference.speed_of_sound_mps);
    }
    #[test]
    fn pressure_monotone_and_layer_boundaries_continuous() {
        for delta in [-15., 0., 20.] {
            let m = Model {
                sky_profile: 1,
                isa_temp_offset_k: delta,
                sky_humidity: 1.,
                ..Default::default()
            };
            let mut previous = f32::INFINITY;
            for z in (-500..=47000).step_by(25) {
                let a = local(&m, z as f32);
                assert!(a.pressure_pa > 0. && a.pressure_pa < previous);
                assert!(a.density_kg_m3 > 0. && a.speed_of_sound_mps.is_finite());
                previous = a.pressure_pa;
            }
            for h in [11000., 20000., 32000.] {
                let z = (6356766.0f64 * h / (6356766. - h)) as f32;
                let lo = local(&m, z - 0.05);
                let hi = local(&m, z + 0.05);
                assert!((lo.temperature_k - hi.temperature_k).abs() < 0.002);
                assert!((lo.pressure_pa / hi.pressure_pa - 1.).abs() < 0.00003);
            }
        }
    }
}
