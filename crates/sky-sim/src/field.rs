//! Where a wheeled aircraft may roll without ending the flight. Contact
//! physics stays in sky-aero; this only classifies the surface under the
//! wheels. Paved runway and taxi lanes always qualify. Elsewhere only the
//! level, dry ground inside the main airfield reserve (aprons, service
//! driveways and grass infield) qualifies. Seawall banks, water, slopes and
//! every surface outside the airfield remain a crash.
use crate::assist::{rotate, Quat};
use sky_world::{airfield_reserve, pavement, relief::surface, water, Pavement};

/// Wheel footprints in body axes (x right, z aft), nose and both mains.
const WHEELS: [[f64; 3]; 3] = [[0., 0., -5.2], [-1.95, 0., 0.95], [1.95, 0., 0.95]];
/// Largest grade (rise over run) accepted off the pavement, about 4°.
pub const MAX_GRADE: f64 = 0.07;
/// Dry margin above the local water stage, metres.
const DRY: f64 = 0.5;
const SPAN: f64 = 2.5;

/// Level, dry ground inside the main airfield reserve.
pub fn level_field(x: f64, z: f64) -> bool {
    if !airfield_reserve(x as f32, z as f32) {
        return false;
    }
    let h = surface(x, z);
    if !(h > water(x, z) + DRY) {
        return false;
    }
    let gx = (surface(x + SPAN, z) - surface(x - SPAN, z)) / (2. * SPAN);
    let gz = (surface(x, z + SPAN) - surface(x, z - SPAN)) / (2. * SPAN);
    gx.hypot(gz) < MAX_GRADE
}
pub fn point(x: f64, z: f64) -> bool {
    pavement(x as f32, z as f32) != Pavement::Outside || level_field(x, z)
}
/// The centre of mass and all three wheels must be over safe ground.
pub fn rollable(x: f64, z: f64, q: Quat) -> bool {
    point(x, z)
        && WHEELS.iter().all(|&w| {
            let [dx, _, dz] = rotate(q, w);
            point(x + dx, z + dz)
        })
}

/// Ground speed (m/s) where pedal authority halves.
const PEDAL_SPEED: f64 = 20.;
const G: f64 = 9.80665;
/// Pedal authority on the ground in the live profiles. Nosewheel and rudder
/// yaw moments both grow with speed squared, so at rollout speed full pedal
/// would lift the outer main gear and drag the opposite wingtip. Fade the
/// pedal with speed and back it off when the measured turn already pulls
/// more than about 0.3 g sideways. Counter-steer uses only the speed fade.
pub fn steer(yaw: f64, s: &[f32; 76]) -> f64 {
    let v = f64::from(s[3]).hypot(f64::from(s[5]));
    let fade = 1. / (1. + (v / PEDAL_SPEED).powi(2));
    // Positive pedal yaws right, which is a negative body y rate.
    let rate = f64::from(s[7]);
    let load = if yaw * rate < 0. {
        1. - crate::assist::smooth(0.3 * G, 0.6 * G, v * rate.abs())
    } else {
        1.
    };
    yaw * fade.max(0.06) * load
}

#[cfg(test)]
mod tests {
    use super::*;
    const LEVEL: Quat = [0., 0., 0., 1.];
    #[test]
    fn paved_and_infield_are_rollable() {
        // Runway centre, parallel runway, taxi lane, east and west aprons,
        // grass between the strips and the grass safety bay.
        for (x, z) in [
            (1160., 6200.),
            (860., 6200.),
            (1276., 7000.),
            (1400., 7200.),
            (560., 5200.),
            (1010., 6400.),
            (1010., 7860.),
        ] {
            assert!(rollable(x, z, LEVEL), "{x} {z}");
        }
    }
    #[test]
    fn sea_seawall_and_far_terrain_are_not() {
        for (x, z) in [
            (137., 9380.),     // open sea
            (1010., 8300.),    // sea beyond the north seawall
            (1010., 3900.),    // sea beyond the south seawall
            (-8172., 5650.),   // rough ground far from the airfield
            (-6800., 4340.),   // west lake
            (5000., 12000.),   // arbitrary terrain
        ] {
            assert!(!rollable(x, z, LEVEL), "{x} {z}");
        }
        // Walk outward across the west seawall: the bank is never rollable.
        let mut seen_bank = false;
        for i in 0..200 {
            let x = 560. - i as f64;
            if surface(x, 6200.) < 23.5 && surface(x, 6200.) > 1. {
                seen_bank = true;
                assert!(!point(x, 6200.), "bank at {x}");
            }
        }
        assert!(seen_bank);
    }
}
