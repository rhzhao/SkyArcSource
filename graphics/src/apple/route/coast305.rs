// Arc07 approach reconstructed from the lighthouse, bridge and roller
// coaster in 0669–0671. Approximate, NOT captured device telemetry. Lighting
// is fixed independently for each pass. Use this path for both capture and
// no-readback throughput. The elapsed time between 02 and 03 is estimated.
use super::{Pose, Vec3};
use crate::session::Session;

pub const DURATION: f32 = 12.;

pub fn fly(s: &mut Session, t: f32) -> Pose {
    use glam::Quat;
    let at = |t: f32| {
        let p = [
            Vec3::new(1046., 712., 4602.),
            Vec3::new(1305., 697., 3262.),
            Vec3::new(1701., 514., 952.),
        ];
        let v = [
            Vec3::new(71.55, -3.82, -339.52),
            Vec3::new(65.25, -14.26, -348.66),
            Vec3::new(70.58, -41.83, -342.31),
        ];
        let stamps = [0., 117. / 30., 316. / 30.];
        let i = usize::from(t > stamps[1]);
        let span = stamps[i + 1] - stamps[i];
        let u = ((t - stamps[i]) / span).clamp(0., 1.);
        let pilot = |values: [f32; 3]| {
            let angle = values[i] + (values[i + 1] - values[i]) * u;
            angle.to_radians()
        };
        let dv = p[i + 1] - p[i];
        let a = 3. * dv - span * (2. * v[i] + v[i + 1]);
        let b = span * (v[i] + v[i + 1]) - 2. * dv;
        let pos = p[i] + u * (span * v[i] + u * (a + u * b));
        let vel = v[i] + (u / span) * (2. * a + 3. * u * b);
        let pos = pos + vel * (t - t.clamp(0., stamps[2]));
        let heading = pilot([11.9, 10.6, 11.65]);
        let pitch = pilot([-0.03, -1.7, -6.22]);
        let bank = pilot([-21., -13., 0.]);
        let attitude = Quat::from_rotation_y(-heading)
            * Quat::from_rotation_x(pitch)
            * Quat::from_rotation_z(-bank);
        (pos, vel, attitude, bank, pitch, heading)
    };
    let ticks = 2 + ((t + 2.) * 120.).round() as u32;
    s.puppet();
    s.scripted(ticks, |f| {
        let sec = f.tick.saturating_sub(2) as f32 / 120. - 2.;
        let (p, v, q, bank, pitch, heading) = at(sec);
        let lever = 1.20 - 0.63 * ((sec - 0.25) / 1.5).clamp(0., 1.);
        f.state[..3].copy_from_slice(&p.to_array());
        f.state[3..6].copy_from_slice(&v.to_array());
        f.state[9..13].copy_from_slice(&q.to_array());
        f.state[13] = 0.;
        f.state[14] = lever.min(1.);
        f.state[15] = ((lever - 1.) * 5.).clamp(0., 1.);
        f.state[16] = v.length() / 339.;
        f.state[27] = 0.;
        f.extra[0] = lever as f64;
        f.extra[6] = v.length() as f64;
        f.extra[7] = p.y as f64 - sky_world::relief::floor(p.x as f64, p.z as f64);
        f.extra[8] = bank as f64;
        f.extra[9] = -pitch as f64;
        f.extra[10] = heading as f64;
        f.end = sky_sim::End::Flying;
    });
    let sample = s.sample();
    let (_, _, _, bank, pitch, yaw) = at(s.cur().tick.saturating_sub(2) as f32 / 120. - 2.);
    Pose {
        p: sample.p,
        v: sample.v,
        q: sample.q,
        bank,
        pitch: -pitch,
        yaw,
    }
}
