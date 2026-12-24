//! Where a wheeled aircraft may roll without ending the flight. Contact
//! physics stays in sky-aero; this only classifies the surface under the
//! wheels. Paved runway and taxi lanes always qualify. Elsewhere only the
//! level, dry ground inside the main airfield reserve (aprons, service
//! driveways and grass infield) qualifies, except under the footprints of
//! buildings, parked aircraft and ground clutter. Seawall banks, water,
//! slopes and every surface outside the airfield remain a crash.
use crate::assist::{rotate, Quat};
use sky_world::{airfield_reserve, pavement, relief::surface, water, Pavement};

/// Tyre contact points in body axes (x right, y up, z aft): strut mounts
/// from sky-aero airframe less the free strut length, nose and both mains.
/// Live handling sets the nose mount at −0.47 m (Legacy uses −0.65 m).
const WHEELS: [[f64; 3]; 3] = [[0., -1.92, -5.2], [-1.95, -2., 0.95], [1.95, -2., 0.95]];
/// Largest grade (rise over run) accepted off the pavement, about 4°.
pub const MAX_GRADE: f64 = 0.07;
/// Dry margin above the local water stage, metres.
const DRY: f64 = 0.5;
const SPAN: f64 = 2.5;

/// Plan footprints [x0, x1, z0, z1] (metres) of solid objects standing on
/// otherwise level airfield ground. apron.bin clusters (geometry over
/// 1.5 m, bounds snapped outward to 6 m cells) and placements from
/// graphics/src/world/{airfield,airfield/concourse,fleet}.rs with about
/// 2 m margin. Parked liners and the satellite piers are in `obstructed`.
const OBSTACLES: [[f32; 4]; 25] = [
    // East landside strip: fire station and freight halls, regional piers
    // with their parked jets and bridges, tower, exhibit liner and kerbs.
    [1302., 1410., 5232., 5340.],
    [1296., 1410., 5394., 5544.],
    [1296., 1410., 5574., 5742.],
    [1299., 1422., 5772., 6102.],
    [1296., 1410., 6174., 6246.],
    [1295., 1422., 6288., 6654.],
    [1314., 1410., 6672., 6852.],
    [1302., 1314., 6726., 6738.],
    [1308., 1314., 6816., 6828.],
    [1296., 1404., 6864., 6960.],
    // West terminal and the vehicles and exhibits on its apron (either
    // build variant: wing or rescue pair at the south hangars).
    [591., 633., 5793., 6531.],
    [651., 669., 6059., 6081.],
    [640., 680., 6178., 6202.],
    [655., 673., 6154., 6164.],
    [682., 698., 6178., 6206.],
    [658., 674., 6244., 6260.],
    [676., 692., 6370., 6386.],
    [682., 692., 5842., 5858.],
    [688., 704., 5974., 5990.],
    [688., 704., 6112., 6140.],
    [694., 710., 6082., 6098.],
    [694., 710., 6286., 6302.],
    [627., 649., 5124., 5174.],
    // Bulk storage and fuel court.
    [581., 641., 5349., 5421.],
    [539., 671., 7245., 7467.],
];
/// Staggered gates of the two east satellites and the west service bays
/// (fleet.rs GATES, BAYS).
const GATES: [f64; 11] = [
    4920., 4984., 5048., 5112., 5176., 7050., 7114., 7178., 7242., 7306., 7370.,
];
const BAYS: [f64; 5] = [5500., 5564., 5628., 5692., 5756.];

/// Whether (x, z) lies under a known building, parked aircraft or vehicle.
pub fn obstructed(x: f64, z: f64) -> bool {
    let inside = |[x0, x1, z0, z1]: [f64; 4]| (x0..=x1).contains(&x) && (z0..=z1).contains(&z);
    // Liners park nose east (fleet-liner.mesh): fuselage and tailplane
    // span ±7 m over the aft 19 m, wings ±18.8 m from 9 m aft of the
    // centre to 6 m ahead. Stand furniture (tug trains at ±21.5 m, buses,
    // masts) shares the wing band. Satellite pier, bridges, hall and
    // kerbside shelters lie east of the bridge rotundas.
    let liner = |cx: f64, c: f64, ahead: f64| {
        inside([cx - 21., cx + 21., c - 9., c + 9.])
            || inside([cx - 12., cx + ahead, c - 24., c + 24.])
    };
    inside([1359., 1522., 4886., 5210.])
        || inside([1359., 1522., 7016., 7404.])
        || GATES.iter().any(|&g| liner(1348., g, 23.))
        // Service masts and tug trains stand west of each bay's liner.
        || BAYS.iter().any(|&b| liner(630., b, 11.) || inside([578., 621., b - 21., b + 21.]))
        // 86 × 124 m halls plus the attached plant rooms and door trim.
        || sky_world::MAINTENANCE_HANGARS.iter().any(|&[cx, cz]| {
            let (u, v) = (f64::from(cx), f64::from(cz));
            inside([u - 45., u + 47., v - 64., v + 73.])
        })
        || OBSTACLES.iter().any(|b| inside(b.map(f64::from)))
}

/// Level, dry ground inside the main airfield reserve.
pub fn level_field(x: f64, z: f64) -> bool {
    if !airfield_reserve(x as f32, z as f32) || obstructed(x, z) {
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
pub(crate) mod tests {
    use super::*;
    const LEVEL: Quat = [0., 0., 0., 1.];
    #[test]
    fn maintenance_halls_and_door_aprons() {
        for [cx, cz] in sky_world::MAINTENANCE_HANGARS {
            let (x, z) = (f64::from(cx), f64::from(cz));
            for dx in [-42., 0., 42.] {
                assert!(!rollable(x + dx, z, LEVEL), "{x} {z} {dx}");
            }
            assert!(!rollable(x - 13., z + 66., LEVEL));
            assert!(rollable(x + 56., z, LEVEL), "{x} {z}");
        }
        assert!(!rollable(510., 5180., LEVEL));
        assert!(rollable(610., 5180., LEVEL));
    }

    pub(crate) fn wheel_or_centre_blocked(x: f64, z: f64, q: Quat) -> bool {
        obstructed(x, z)
            || WHEELS.iter().any(|&w| {
                let [dx, _, dz] = rotate(q, w);
                obstructed(x + dx, z + dz)
            })
    }

    #[test]
    fn paved_and_infield_are_rollable() {
        // Runway centre, parallel runway, taxi lane, open apron between two
        // east satellite stands and on the satellite taxilane, the south
        // hangar door apron, a gap between west service bays, grass between
        // the strips and the grass safety bay.
        for (x, z) in [
            (1160., 6200.),
            (860., 6200.),
            (1276., 7000.),
            (1340., 7338.),
            (1316., 7200.),
            (665., 5180.),
            (640., 5532.),
            (1010., 6400.),
            (1010., 7860.),
        ] {
            assert!(rollable(x, z, LEVEL), "{x} {z}");
        }
        // Obstacles never cut the runways or taxi lanes, whatever they hug.
        for i in 0..=1600 {
            let z = 4600. + 2. * i as f64;
            for x in [1160., 860., 1276., 1044., 976., 744.] {
                assert!(point(x, z), "{x} {z}");
            }
        }
    }
    #[test]
    fn buildings_aircraft_and_clutter_are_not() {
        let mut sites = vec![
            (1400., 7200.), // east satellite pier
            (1330., 7300.), // parked liner at gate 10
            (1450., 5048.), // south transfer hall
            (1330., 6200.), // tower
            (1360., 5470.), // fire station
            (1380., 6450.), // south regional hall
            (1316., 6425.), // exhibit liner
            (612., 6000.),  // west terminal
            (560., 5200.),  // south hangar
            (548., 6800.),  // north hangar
            (610., 5385.),  // bulk storage
            (574., 7420.),  // fuel court
            (630., 5628.),  // west service bay liner
            (660., 6070.),  // rescue exhibit
        ];
        sites.extend(GATES.iter().map(|&g| (1348., g)));
        for (x, z) in sites {
            assert!(obstructed(x, z) && !rollable(x, z, LEVEL), "{x} {z}");
        }
        // The nosewheel straying under a parked wing ends the roll even
        // with the centre of mass still on open apron.
        assert!(!obstructed(1340., 7333.) && !rollable(1340., 7333., LEVEL));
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
