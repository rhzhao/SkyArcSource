//! Offline oracle only. Run with --manifest-path crates/sky-aero-sys/Cargo.toml.
//! The old ABI stays outside the workspace and never enters the game link graph.
use sky_aero::{Aircraft, Command, Launch, Profile, Snapshot};
use sky_aero_sys as c;
use std::mem::{align_of, size_of};

extern "C" {
    fn oracle_extra(p: *const c::SkyAero, rig: *mut f32, panels: *mut [f32; 4]) -> u32;
    fn oracle_benches(
        p: *mut c::SkyAero,
        kg: f32,
        h: f32,
        mach: f32,
        alpha: f32,
        pitch: f32,
        throttle: f32,
        out: *mut f32,
    );
}

fn extra(model: &Aircraft, old: &Reference, case: usize, tick: usize) {
    let mut rig = [0.; 10];
    let mut panels = [[0.; 4]; 8];
    // SAFETY: arrays have the capacities required in observations.c.
    let n = unsafe { oracle_extra(old.0, rig.as_mut_ptr(), panels.as_mut_ptr()) } as usize;
    let r = model.rig();
    matches(
        &[
            r.left_flaperon_rad,
            r.right_flaperon_rad,
            r.left_stabilator_rad,
            r.right_stabilator_rad,
            r.left_rudder_rad,
            r.right_rudder_rad,
            r.left_nozzle_pitch_rad,
            r.right_nozzle_pitch_rad,
            r.gear_deploy_ratio,
            r.canopy_open_ratio,
        ],
        &rig,
        case,
        tick,
    );
    assert_eq!(n, panels.len());
    assert_eq!(model.sections().count(), n);
    for ((role, angle, q, separated), expected) in model.sections().zip(panels) {
        matches(
            &[role as u32 as f32, angle, q, separated],
            &expected,
            case,
            tick,
        );
    }
}

fn terrain(x: f32, z: f32) -> f32 {
    if x < -60. {
        f32::NAN
    } else {
        x * 0.003 + z * 0.002
    }
}
extern "C" fn c_terrain(x: f32, z: f32) -> f32 {
    terrain(x, z)
}
fn matches(actual: &[f32], old: &[f32], case: usize, tick: usize) {
    assert_eq!(actual.len(), old.len());
    for (channel, (&a, &b)) in actual.iter().zip(old).enumerate() {
        assert_eq!(
            a.to_bits(),
            b.to_bits(),
            "case {case}, tick {tick}, channel {channel}: {a} vs {b}"
        );
    }
}
struct Reference(*mut c::SkyAero);
impl Drop for Reference {
    fn drop(&mut self) {
        // SAFETY: unique owner, acquired once by sky_create.
        unsafe { c::sky_destroy(self.0) }
    }
}
fn snapshot(reference: &Reference) -> Snapshot {
    let mut s = [0.; c::CHANNELS];
    // SAFETY: reference is an active instance. ABI and lengths are checked at test entry.
    unsafe { c::sky_snapshot(reference.0, s.as_mut_ptr()) };
    s
}
#[test]
fn reference_contract() {
    // SAFETY: the handshake accepts any integer values and never accesses memory.
    unsafe {
        assert_eq!(c::sky_check_abi(c::VERSION + 1, 36, 36, 4, 4, 76), 0);
        assert_eq!(c::sky_check_abi(c::VERSION, 36, 36, 4, 4, 75), 0);
    }
}
#[test]
fn profiles_and_transitions() {
    // SAFETY: check every ABI argument before passing pointers. The C owner
    // copies all inputs. The only persistent function address is c_terrain.
    unsafe {
        assert_eq!(
            c::sky_check_abi(
                c::VERSION,
                size_of::<c::Launch>(),
                size_of::<c::Controls>(),
                align_of::<c::Launch>(),
                align_of::<c::Controls>(),
                c::CHANNELS
            ),
            1
        );
        let profiles = [Profile::Legacy, Profile::Sim, Profile::Arcade];
        for case in 0..18 {
            let (x, y, speed, grounded) = match case / 3 {
                0 => (0., 2., 0., true),
                1 => (-65., 1850., 270., false),
                2 => (20., 10800., 343., false),
                3 => (12., 7., 105., false),
                4 => (0., 10000., 650., false),
                _ => (0., 5., 58., false),
            };
            let l = Launch {
                xyz: [x, y, 0.],
                speed,
                grounded,
                ground_y: 0.,
                heading_deg: 17.,
                fuel_fraction: 0.65,
                temperature_delta: -7.5,
            };
            let mut model = Aircraft::with_ground(l, Some(terrain)).unwrap();
            model.set_aerodynamics(sky_aero::Aerodynamics::Reference160);
            let spec = c::Launch {
                x,
                y,
                z: 0.,
                heading_deg: l.heading_deg,
                speed,
                fuel_fraction: l.fuel_fraction,
                ground_y: 0.,
                grounded: grounded.into(),
                temperature_k_delta: l.temperature_delta,
            };
            let old = Reference(c::sky_create(&spec, Some(c_terrain)));
            let p = old.0;
            assert!(!p.is_null());
            let mut init = model.snapshot().unwrap();
            matches(&init, &snapshot(&old), case, 0);
            if !grounded {
                init[6] = 0.017;
                init[7] = -0.025;
                init[13] = if case >= 15 { 1. } else { 0.25 };
                if case >= 15 {
                    init[4] = -19.;
                }
                model.set_body(&init).unwrap();
                c::sky_body(p, init.as_ptr());
            } else {
                model.cold_start();
                c::sky_cold_start(p);
            }
            let count = if grounded { 1440 } else { 720 };
            for tick in 1..=count {
                if tick == 1 || tick == count / 2 + 1 {
                    let profile = profiles[(case + usize::from(tick != 1)) % 3];
                    c::sky_profile(p, profile as u32);
                    model.handling(profile);
                    let (wx, wz, rh) = if tick == 1 {
                        (1.25, -3., 0.82)
                    } else {
                        (-2., 4., 0.25)
                    };
                    model.environment([wx, 0.1, wz], rh).unwrap();
                    c::sky_environment(p, wx, 0.1, wz, rh);
                    for height in [-500., 0., 8000., 11020., 15000., 20300., 37000., 47000.] {
                        matches(
                            &[model.density(height)],
                            &[c::sky_density(p, height)],
                            case,
                            tick,
                        );
                        for mach in [0., 0.0001, 0.5, 1., 1.1, 2.0, 5.] {
                            let mut out = [0.; 5];
                            c::sky_airdata(p, height, mach, out.as_mut_ptr());
                            matches(&model.airdata(height, mach).unwrap(), &out, case, tick);
                        }
                    }
                }
                match tick {
                    63 | 500 => {
                        model.hold(tick == 63);
                        c::sky_hold(p, (tick == 63).into());
                    }
                    257 => {
                        model.temperature(8.5).unwrap();
                        c::sky_temperature(p, 8.5);
                    }
                    420 => {
                        let amount = if case >= 12 { 0. } else { 0.34 };
                        model.fuel(amount).unwrap();
                        c::sky_fuel(p, amount);
                    }
                    579 => {
                        let mut motion = model.snapshot().unwrap();
                        motion[3] += 0.5;
                        model.apply_motion(&motion).unwrap();
                        c::sky_motion(p, motion.as_ptr());
                    }
                    _ => {}
                }
                let phase = tick as f32 * 0.009;
                let cmd = Command {
                    pitch: if tick < 210 { 0. } else { 0.13 * phase.sin() },
                    roll: 0.2 * phase.cos(),
                    yaw: -0.07 * phase.sin(),
                    throttle: if tick < 500 { 0.55 } else { 0.9 },
                    air_brake: (510..550).contains(&tick),
                    wheel_brake: grounded && tick < 850,
                    gear: grounded || (9..12).contains(&case) || case >= 15 || tick < 130,
                    sas: case < 12 || case % 3 == 1,
                    smooth_trim: case < 12,
                };
                let c_cmd = c::Controls {
                    pitch: cmd.pitch,
                    roll: cmd.roll,
                    yaw: cmd.yaw,
                    throttle: cmd.throttle,
                    air_brake: cmd.air_brake as u8 as f32,
                    wheel_brake: cmd.wheel_brake as u8 as f32,
                    gear: cmd.gear.into(),
                    sas: cmd.sas.into(),
                    smooth_trim: cmd.smooth_trim.into(),
                };
                c::sky_step(p, &c_cmd);
                matches(&model.step(cmd).unwrap(), &snapshot(&old), case, tick);
                extra(&model, &old, case, tick);
            }
        }
    }
}

#[test]
fn historical_still_air_diagnostics_and_payload() {
    let mut model = Aircraft::launch(Launch {
        xyz: [0., 200., 0.],
        speed: 77.,
        heading_deg: 0.,
        ground_y: 0.,
        grounded: false,
        fuel_fraction: 0.5,
        temperature_delta: 0.,
    })
    .unwrap();
    model.set_aerodynamics(sky_aero::Aerodynamics::Reference160);
    let spec = c::Launch {
        x: 0.,
        y: 200.,
        z: 0.,
        heading_deg: 0.,
        speed: 77.,
        fuel_fraction: 0.5,
        temperature_k_delta: 0.,
        ground_y: 0.,
        grounded: 0,
    };
    // SAFETY: spec and all output arrays live for the duration of each synchronous call.
    unsafe {
        let old = Reference(c::sky_create(&spec, None));
        assert!(!old.0.is_null());
        for (i, kg) in [0., 230., 4000.].into_iter().enumerate() {
            model.payload(kg).unwrap();
            for h in [0., 2500., 12000.] {
                for mach in [0., 0.2, 0.91, 1.04, 1.7, 2.1] {
                    for alpha in [-0.6, 0., 0.1, 0.5] {
                        let mut out = [0.; 7];
                        oracle_benches(old.0, kg, h, mach, alpha, 0.11, 0.73, out.as_mut_ptr());
                        matches(
                            &model.wind_tunnel(h, mach, alpha, 0.11).unwrap(),
                            &out[..3],
                            i,
                            0,
                        );
                        matches(&model.engine_bench(h, mach, 0.73).unwrap(), &out[3..], i, 1);
                        matches(&model.snapshot().unwrap(), &snapshot(&old), i, 2);
                    }
                }
            }
        }
    }
}
