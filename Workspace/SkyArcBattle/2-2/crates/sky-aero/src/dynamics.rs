//! Ground effect, force accumulation and rigid-body integration.
//! Expression order follows the C17 reference so results stay bit-comparable.
use crate::math::{clamp, Quat, Vec3};
use crate::types::{Air, Body, Integrator, Model};
use crate::{atmosphere, propulsion, surface, Ground, G};

const REFERENCE_WINGSPAN_M: f32 = 13.56;

#[derive(Copy, Clone)]
struct Derivative {
    position: Vec3,
    velocity: Vec3,
    orientation: Quat,
    omega: Vec3,
}

/// Wieselsberger / Torenbeek wing-in-ground-effect factors: (induced drag, lift slope).
pub(crate) fn ground_effect(agl: f32) -> (f32, f32) {
    let h = agl.max(0.5);
    let hb = h / REFERENCE_WINGSPAN_M;
    if hb >= 1.25 {
        return (1.0, 1.0);
    }
    let k = 16.0 * hb;
    let k2 = k * k;
    let drag = clamp(k2 / (1.0 + k2), 0.42, 1.0);
    let lift = 1.0 + 0.085 * (-3.2 * hb).exp();
    (drag, lift)
}

/// The pilot inputs are fixed across all trial evaluations of one tick.
#[derive(Clone, Copy)]
pub(crate) struct Step {
    pub yaw: f32,
    pub brake: f32,
    pub dt: f32,
    pub ground: Ground,
}

/// Only the committed pass stores panel and contact results in the model.
/// Return the sampled ground height for instruments at this position.
pub(crate) fn forces(m: &mut Model, b: &mut Body, step: Step, air: &Air, commit: bool) -> f32 {
    let Step {
        yaw,
        brake,
        dt,
        ground,
    } = step;
    b.clear_forces();
    let v_world = b.velocity_world - air.wind_velocity_world;
    let v_body = b.orientation.conjugate().act(v_world);
    let tas = v_body.length();
    let mach = if air.speed_of_sound_mps > 1.0 {
        tas / air.speed_of_sound_mps
    } else {
        0.0
    };
    let (alpha, beta) = if tas > 0.5 {
        (
            (-v_body.y).atan2(-v_body.z),
            clamp(v_body.x / tas, -1.0, 1.0).asin(),
        )
    } else {
        (0.0, 0.0)
    };

    let ground_y = ground.height_at(b.position_world.x, b.position_world.z);
    let agl = (b.position_world.y - ground_y).max(0.5);
    let (ge_drag, ge_lift) = ground_effect(agl);

    // 1. Aerodynamic surfaces. Ground effect acts on horizontal lifting panels.
    let airbrake = m.actuated_airbrake;
    // Legacy ignores the aerodynamics version, as it does for the air model.
    let brake_gain = if m.sky_profile == 0 {
        1.0
    } else {
        m.aerodynamics.brake_gain()
    };
    let state = surface::FlowState {
        angular_velocity: b.angular_velocity_body,
        center: b.center_of_mass_body,
        air,
        velocity_body: v_body,
        mach,
        airbrake,
        brake_gain,
    };
    for s in &mut m.surfaces[..m.surface_count] {
        let (drag, lift) = if s.lift_normal_body.y > 0.75 {
            (ge_drag, ge_lift)
        } else {
            (1.0, 1.0)
        };
        let force = surface::evaluate(s, &state, drag, lift, commit);
        b.add_force_at(force, s.local_position);
    }

    // Parasitic drag of the landing gear and bay doors.
    if m.gear_deploy_ratio > 0.02 && tas > 1.0 {
        let q = 0.5 * air.density_kg_m3 * tas * tas;
        let area = 1.15 * m.gear_deploy_ratio;
        let drag = (-v_body / tas) * (q * area);
        b.add_force_at(drag, Vec3::new(0.0, -0.45, 0.20));
    }

    // 2. Engine thrust.
    for t in &mut m.thrusters[..m.thruster_count] {
        let force = propulsion::force(t, air, tas, mach, alpha, beta, commit);
        b.add_force_at(force, t.local_nozzle_pos);
    }

    // Arc 07 assistance: a small damped moment on every trial body, never a
    // direct write to orientation or velocity after integration.
    if m.sky_profile == 2 && !m.telemetry.weight_on_wheels {
        let authority = clamp((agl - 3.0) / 20.0, 0.0, 1.0);
        let blend = authority * authority * (3.0 - 2.0 * authority);
        let aid = Vec3::new(
            1.8 * m.actuated_pitch,
            -0.72 * m.actuated_yaw,
            -1.1 * m.actuated_roll,
        );
        b.accumulated_torque_body +=
            (aid - b.angular_velocity_body * 0.16) * b.inertia_body * blend;
    }

    // 3. Landing gear contact.
    let deploy = m.gear_deploy_ratio;
    for g in &mut m.gears[..m.gear_count] {
        let mut trial;
        let target = if commit {
            g
        } else {
            trial = *g;
            &mut trial
        };
        propulsion::gear(target, b, deploy, yaw, brake, dt, ground);
    }
    ground_y
}

fn derivative(m: &mut Model, state: &Body, step: Step, air: &Air) -> Derivative {
    let mut b = *state;
    forces(m, &mut b, step, air, false);

    let mut accel = b.accumulated_force_world / b.mass_kg;
    accel.y -= G;

    let omega = b.angular_velocity_body;
    let dq = b.orientation * Quat::new(omega.x, omega.y, omega.z, 0.0);
    let gyro = omega.cross(b.inertia_body * omega);
    Derivative {
        position: b.velocity_world,
        velocity: accel,
        orientation: 0.5 * dq,
        omega: (b.accumulated_torque_body - gyro) * b.inv_inertia_body,
    }
}

/// `start` advanced by `h` along `k`.
fn advance(start: &Body, k: &Derivative, h: f32) -> Body {
    let mut b = *start;
    b.position_world = start.position_world + h * k.position;
    b.velocity_world = start.velocity_world + h * k.velocity;
    b.orientation = (start.orientation + h * k.orientation).normalize();
    b.angular_velocity_body = start.angular_velocity_body + h * k.omega;
    b
}

/// Share the initial atmosphere with controls and the final one with the HUD.
/// Only the middle stages need independent samples at the trial altitudes.
pub(crate) fn integrate(m: &mut Model, step: Step, initial: &Air) -> (Air, f32) {
    let start = m.body;
    let mut body = start;
    let dt = step.dt;
    if m.integrator == Integrator::Euler {
        forces(m, &mut body, step, initial, true);
        body.integrate_euler(dt, true);
        m.body = body;
        // Euler evaluates forces before advancing, so the HUD needs a fresh sample.
        let p = body.position_world;
        let y = step.ground.height_at(p.x, p.z);
        return (atmosphere::local(m, p.y), y);
    }
    let half = 0.5 * dt;
    let k1 = derivative(m, &start, step, initial);
    let mut trial = |k: &Derivative, h: f32| {
        let b = advance(&start, k, h);
        let air = atmosphere::local(m, b.position_world.y);
        derivative(m, &b, step, &air)
    };
    let k2 = trial(&k1, half);
    let k3 = trial(&k2, half);
    let k4 = trial(&k3, dt);

    let w = dt / 6.0;
    body.position_world = start.position_world
        + w * (k1.position + 2.0 * k2.position + 2.0 * k3.position + k4.position);
    body.velocity_world = start.velocity_world
        + w * (k1.velocity + 2.0 * k2.velocity + 2.0 * k3.velocity + k4.velocity);
    body.orientation = (start.orientation
        + w * (k1.orientation + 2.0 * k2.orientation + 2.0 * k3.orientation + k4.orientation))
        .normalize();
    body.angular_velocity_body =
        start.angular_velocity_body + w * (k1.omega + 2.0 * k2.omega + 2.0 * k3.omega + k4.omega);

    // Trial states used the original ground sampler. The committed sampler
    // now sees the updated body height, as does the final instrument pass.
    let ground = step.ground.at(body.position_world.y);
    let air = atmosphere::local(m, body.position_world.y);
    let ground_y = forces(m, &mut body, Step { ground, ..step }, &air, true);
    m.body = body;
    (air, ground_y)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn coasting(integrator: Integrator) -> Model {
        Model {
            body: Body::new(
                1000.0,
                Vec3::new(100.0, 200.0, 300.0),
                Vec3::new(0.0, 500.0, 0.0),
                Vec3::new(10.0, 0.0, -100.0),
                Quat::IDENTITY,
            ),
            integrator,
            ..Model::default()
        }
    }

    #[test]
    fn intermediate_forces_preserve_committed_readings() {
        let mut m = crate::airframe::new(550., 0.75);
        m.sky_profile = 1;
        let air = atmosphere::local(&m, 550.);
        let mut body = m.body;
        let step = Step {
            yaw: 0.,
            brake: 0.,
            dt: crate::DT as f32,
            ground: Ground::default(),
        };
        for velocity in [Vec3::ZERO, Vec3::new(10., -11., -185.)] {
            body.velocity_world = velocity;
            let prev = (
                m.surfaces[0].last_total_force_body,
                m.thrusters[0].fuel_flow_kg_s,
                m.thrusters[0].last_thrust_force_body,
            );
            forces(&mut m, &mut body, step, &air, false);
            assert_eq!(
                prev,
                (
                    m.surfaces[0].last_total_force_body,
                    m.thrusters[0].fuel_flow_kg_s,
                    m.thrusters[0].last_thrust_force_body
                )
            );
            let trial = (body.accumulated_force_world, body.accumulated_torque_body);
            forces(&mut m, &mut body, step, &air, true);
            assert_eq!(
                trial,
                (body.accumulated_force_world, body.accumulated_torque_body)
            );
            assert_ne!(prev.0, m.surfaces[0].last_total_force_body);
        }
    }
    #[test]
    fn battle_air_doubles_only_the_air_brake_drag() {
        use crate::Aerodynamics::{Battle237, LocalFlow};
        // Force along the flight path (N, positive = drag).
        let drag = |profile, version, brake| {
            let mut m = crate::airframe::new(0., 0.6);
            m.sky_profile = profile;
            m.aerodynamics = version;
            m.actuated_airbrake = brake;
            let air = atmosphere::local(&m, 0.);
            let mut b = m.body;
            b.velocity_world = Vec3::new(0., 0., -200.);
            let step = Step {
                yaw: 0.,
                brake: 0.,
                dt: crate::DT as f32,
                ground: Ground {
                    fallback: -1000.,
                    ..Ground::default()
                },
            };
            forces(&mut m, &mut b, step, &air, false);
            b.accumulated_force_world.z
        };
        for profile in [1, 2] {
            let clean = drag(profile, LocalFlow, 0.);
            assert_eq!(clean, drag(profile, Battle237, 0.));
            let old = drag(profile, LocalFlow, 1.) - clean;
            let new = drag(profile, Battle237, 1.) - clean;
            assert!(
                old > 50_000. && (new / old - 2.).abs() < 0.001,
                "{old} {new}"
            );
        }
        assert_eq!(drag(0, LocalFlow, 1.), drag(0, Battle237, 1.));
    }
    #[test]
    fn ground_effect_fades_with_height() {
        assert_eq!(ground_effect(100.0), (1.0, 1.0));
        assert_eq!(ground_effect(-5.0), ground_effect(0.5));
        assert_eq!(ground_effect(f32::NAN), ground_effect(0.5));
        let (low_drag, low_lift) = ground_effect(0.5);
        let (drag, lift) = ground_effect(8.0);
        assert!(low_drag == 0.42 && drag > low_drag && drag < 1.0);
        assert!(low_lift > lift && lift > 1.0);
    }

    #[test]
    fn unpowered_body_falls_under_gravity() {
        let dt = 1.0 / 120.0;
        for integrator in [Integrator::Euler, Integrator::Rk4] {
            let mut m = coasting(integrator);
            let air = atmosphere::local(&m, m.body.position_world.y);
            integrate(
                &mut m,
                Step {
                    yaw: 0.,
                    brake: 0.,
                    dt,
                    ground: Ground::default(),
                },
                &air,
            );
            assert!((m.body.velocity_world.y + G * dt).abs() < 1e-6);
            assert!((m.body.position_world.x - 10.0 * dt).abs() < 1e-6);
            assert_eq!(m.body.orientation.to_array(), [0.0, 0.0, 0.0, 1.0]);
        }
    }

    #[test]
    fn assistance_needs_profile_height_and_flight() {
        let torque = |profile, height, grounded| {
            let mut m = coasting(Integrator::Rk4);
            m.sky_profile = profile;
            m.actuated_pitch = 1.0;
            m.telemetry.weight_on_wheels = grounded;
            let mut b = m.body;
            b.position_world.y = height;
            let air = atmosphere::local(&m, height);
            forces(
                &mut m,
                &mut b,
                Step {
                    yaw: 0.,
                    brake: 0.,
                    dt: 0.01,
                    ground: Ground::default(),
                },
                &air,
                false,
            );
            b.accumulated_torque_body.x
        };
        assert_eq!(torque(2, 500.0, false), 1.8 * 100.0);
        assert_eq!(torque(1, 500.0, false), 0.0);
        assert_eq!(torque(2, 500.0, true), 0.0);
        assert_eq!(torque(2, 2.0, false), 0.0);
    }
}
