// Include directly in apple/review299.rs beside road(). Arc07 test views only.
// Inferred from full-frame references and map landmarks, including the
// visible roll in f160.jpg and seq160.150.jpg for the dusk run.
// The file contains no measured camera or trajectory telemetry.
// 16 • judge38.953.jpg   day 0   south beach toward the far tower and falls.
// 17 • judge97.225.jpg   day 0   old roofs over the wall end toward the lake.
// 18 • judge158.780.jpg  dusk 1  coaster and observation column under low sun.
// The centre is t = 2 s. Negative pre-roll uses the same continuous path.
pub(super) fn recorded(s: &Session, id: u32, t: f32) -> View {
    use glam::Quat;
    // Central camera XZ, AGL, speed, heading, climb, bank, turn rate,
    // pitch above the velocity vector, body heading minus velocity heading.
    // The displayed speeds and AGL are rounded. Angles and world XZ are estimates.
    let (period, a): (u8, [f32; 10]) = match id {
        16 => (
            0,
            [2184., -2490., 160., 315., 19.75, 1.40, 58.0, 2.60, 1.0, 0.6],
        ),
        17 => (
            0,
            [1694., -3004., 48., 220., 43.45, -0.48, 54.9, 5.80, 2.1, 3.0],
        ),
        18 => (
            1,
            [
                1972., -2184., 170., 332., 29.45, 7.48, 97.5, 2.15, -0.2, 3.4,
            ],
        ),
        _ => panic!("unknown Arc07 recording"),
    };
    let [cx, cz, agl, speed, bearing, climb, roll, rate, rise, lead] = a;
    let dt = t - 2.;
    // Eye horizontal offset mixes the rear arm and 0.5 * (0.6 V + 0.4 F)
    // at 27 m. Estimate body yaw from the observed chase bearing.
    let lead0 = lead.to_radians();
    let yaw0 = bearing.to_radians() - (1. - 8.1 / 30.5) * lead0;
    let gamma0 = climb.to_radians();
    // In the dusk reference the jet rolls from right bank through level
    // into a sharp left bank. Estimated from the centre, 160.000, 160.150.
    // Correct for the turn of the nose within the chase view during the roll.
    let progress = if id == 18 {
        (dt * 0.5).clamp(0., 1.)
    } else {
        0.
    };
    let progress = progress * progress * (3. - 2. * progress);
    let bank = roll - 216. * progress;
    let lead = lead0 - 5.2_f32.to_radians() * progress;
    // Let the climb ease off to follow the recorded AGL indications.
    // The path integral below preserves speed while heading and climb change.
    let dive = if id == 18 {
        -1.12_f32.to_radians() * dt.max(0.)
    } else {
        0.
    };
    let gamma = gamma0 + dive;
    let dyaw = rate.to_radians() * dt;
    let yaw = yaw0 + dyaw;
    let yaw_frame = |angle: f32| Quat::from_rotation_y(-angle);
    let frame = |angle: f32, tilt: f32| yaw_frame(angle) * Quat::from_rotation_x(tilt);
    let arc = |angle: f32, delta: f32| {
        let h = delta * 0.5;
        let sinc = if h.abs() < 1e-5 { 1. } else { h.sin() / h };
        yaw_frame(angle + h) * Vec3::NEG_Z * sinc
    };
    // sin(yaw) cos(climb) = (sin(yaw + climb) + sin(yaw - climb)) / 2.
    let integral = (arc(yaw0 + gamma0, dyaw + dive) + arc(yaw0 - gamma0, dyaw - dive)) * 0.5
        + Vec3::Y * arc(gamma0, dive).x;
    // Arc07 camera 0. The sea blend remains off throughout these passes.
    let chase = |angle: f32, elevation: f32, drift: f32, extra: f32| {
        let flat = yaw_frame(angle + drift);
        let body = frame(angle + drift, elevation + rise.to_radians() + extra);
        let d = frame(angle, elevation) * Vec3::NEG_Z;
        let f = body * Vec3::NEG_Z;
        let rear = flat * Vec3::new(0., 5.45, 30.) - Vec3::Y * (16. * d.y);
        let eye = rear.lerp(-(0.6 * d + 0.4 * f) * 27. + Vec3::Y * 4.7, 0.5);
        let target = flat * Vec3::new(0., 0.18, -2.) + Vec3::Y * (2. * f.y);
        (eye, target, d, body)
    };
    let floor = |x: f32, z: f32| sky_world::relief::floor(x as f64, z as f64) as f32;
    let centre = Vec3::new(cx, 0., cz) - chase(yaw0, gamma0, lead0, 0.).0;
    let centre = Vec3::new(centre.x, floor(centre.x, centre.z) + agl, centre.z);
    let mut pose = s.sample();
    assert!(!pose.arc49);
    let (mut eye, target, dir, body) = chase(yaw, gamma, lead, 2.2_f32.to_radians() * progress);
    pose.p = centre + integral * (speed * dt);
    pose.v = dir * speed;
    pose.q = body * Quat::from_rotation_z(-bank.to_radians());
    pose.act[3] = 0.;
    pose.time = match id {
        16 => 38.953,
        17 => 97.225,
        _ => 158.780,
    } + dt;
    pose.power[0] = speed;
    pose.power[3] = pose.p.y - floor(pose.p.x, pose.p.z);
    let world = pose.p + eye;
    eye.y = eye.y.max(floor(world.x, world.z) + 1.3 - pose.p.y);
    let vp = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), ASPECT, 0.55)
        * Mat4::look_at_rh(eye, target, Vec3::Y);
    View {
        pose,
        camera: 0,
        eye,
        vp,
        period,
        quality: 1,
        preview: false,
        map: false,
        rays: true,
    }
}
