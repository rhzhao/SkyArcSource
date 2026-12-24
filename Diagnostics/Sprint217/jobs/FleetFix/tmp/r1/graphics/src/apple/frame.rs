//! Dev frame layout with an Apple-only shadow origin appended at the end.
use crate::{
    period::TimeOfDay,
    session::{Sample, Session},
    world,
};
use bytemuck::{Pod, Zeroable};
use glam::{Mat4, Vec3};

/// Common Globals prefix, then the shared caster/receiver origin.
#[repr(C)]
#[derive(Pod, Zeroable, Clone, Copy, Debug, PartialEq)]
pub(super) struct Uniforms {
    pub vp: [f32; 16],
    pub inv: [f32; 16],
    pub body: [f32; 16],
    pub light: [f32; 16],
    pub district: [f32; 16],
    pub eye: [f32; 4],
    pub origin: [f32; 4],
    pub sun: [f32; 4],
    pub controls: [f32; 4],
    pub tail: [f32; 4],
    pub flap: [f32; 4],
    pub power: [f32; 4],
    pub gear: [f32; 4],
    pub size: [f32; 4],
    pub direction: [f32; 4],
    pub pavement: [[f32; 4]; 3],
    pub flight: [f32; 4],
    pub panel: [f32; 4],
    pub engine: [f32; 4],
    pub seat: [f32; 4],
    pub page: [f32; 4],
    pub system: [f32; 4],
    pub tanks: [f32; 4],
    pub pulse: [f32; 4],
    pub aero: [f32; 4],
    pub climate: [f32; 4],
    pub optics: [f32; 4],
    pub atmosphere: [f32; 4],
    pub canopy_origin: [f32; 4],
    pub parallel_field: [f32; 4],
    pub leaf_center: [f32; 4],
}

/// Cabin camera index in Dev (`settings.camera == 7`).
const CABIN: u8 = 7;
const ECONOMY: i8 = -1;
const RAYS: i8 = 1;

/// Dev `SceneQuality::mirror`: economy has no planar pass, rays use the
/// shared 540→1050 m fade, RT off keeps the period fallback range.
fn mirror_mix(quality: i8, time: TimeOfDay, height: f32) -> f32 {
    if quality <= ECONOMY {
        return 0.;
    }
    let look = time.look();
    if quality >= RAYS {
        look.mirror_with_rays
    } else {
        look.mirror_fallback
    }
    .weight(height)
}

/// Dev `visual_power`: no emission below the boost detent.
fn visual_power(mut power: [f32; 4], lever: f32) -> [f32; 4] {
    power[2] = if lever > 1. {
        power[2].clamp(0., 1.)
    } else {
        0.
    };
    power
}

/// Dev sun shadow frustum around the aircraft (local space).
fn light(sun: Vec3) -> Mat4 {
    Mat4::orthographic_rh(-12., 12., -12., 12., 0.01, 2250.)
        * Mat4::look_at_rh(sun * 32., Vec3::ZERO, Vec3::Y)
}

/// Dev district shadow matrix, quantised to the 192 m focus cell.
fn district(sun: Vec3, focus: Vec3, p: Vec3) -> Mat4 {
    let basis = Mat4::look_to_rh(Vec3::ZERO, -sun, Vec3::Y);
    let cell = ((focus.x / 192.).round(), (focus.z / 192.).round());
    let aim = basis.transform_vector3(Vec3::new(cell.0 * 192., 35., cell.1 * 192.));
    let shift = basis.transform_vector3(p) - (aim * 0.5).round() * 2. - Vec3::Z * 3000.;
    Mat4::orthographic_rh(-2048., 2048., -2048., 2048., 0.01, 6000.)
        * Mat4::from_translation(shift)
        * basis
}

#[allow(clippy::too_many_arguments)]
pub(super) fn make(
    vp: Mat4,
    eye: Vec3,
    s: &Sample,
    session: Option<&Session>,
    dim: [u32; 2],
    time: TimeOfDay,
    quality: i8,
    camera: u8,
) -> Uniforms {
    let quality = quality.clamp(ECONOMY, RAYS);
    let map = session.is_none();
    let cabin = camera == CABIN;
    let quad = session.is_some_and(Session::is_quad);
    let direct = time.direct_sun();
    let look = time.look();
    let sun = time.sun();
    let visibility = session.map_or(0., Session::visibility_m);
    let (focus, _) = s.streaming_focus(camera, eye);
    let empty = sky_sim::Frame {
        tick: 0,
        side_g: 0.,
        state: [0.; 76],
        extra: [0.; 20],
        end: sky_sim::End::Flying,
    };
    let f = session.map_or(&empty, Session::cur);
    // Dev gates condensation on `settings.fx`; native flight always has fx.
    let mist = match session {
        Some(v) if !cabin && !quad => v.mist.back().copied().unwrap_or_default(),
        _ => Default::default(),
    };
    Uniforms {
        page: session.map(|s| s.panel).unwrap_or_default().pack(),
        system: [s.wheel[1], f.state[50], s.wheel[2], f.state[54]],
        tanks: f.state[66..70].try_into().unwrap(),
        pulse: [mist.strength, mist.shed, mist.breakup, mist.phase],
        aero: [mist.wing, f.state[18], f.state[19], s.v.y],
        pavement: sky_world::FIELD,
        parallel_field: sky_world::PARALLEL,
        leaf_center: leaf_center(sun, s.p + eye, 12.),
        climate: [
            session.map_or(0., |v| v.weather as f32),
            session.map_or(0., |v| v.wind()[0]),
            session.map_or(0., |v| v.wind()[2]),
            f.state[26],
        ],
        atmosphere: [
            visibility,
            look.purple_sky,
            if !direct || quality == ECONOMY {
                0.
            } else {
                world::lighting::eclipse(s.p, sun)
            },
            mirror_mix(quality, time, s.p.y + eye.y),
        ],
        optics: [
            // -1: economy, 0: manual RT off, 1: scene rays.
            quality as f32,
            u8::from(super::mobile_profile()) as f32,
            session.map_or(0., |v| v.cloud_drift[0]),
            session.map_or(0., |v| v.cloud_drift[1]),
        ],
        flight: [
            s.p.y,
            f.extra[7] as f32,
            f.extra[8] as f32,
            f.extra[9] as f32,
        ],
        panel: [
            s.v.length(),
            f.extra[10].to_degrees().round().rem_euclid(360.) as f32,
            f.extra[10] as f32,
            f.extra[0] as f32,
        ],
        engine: [
            f.state[48],
            f.state[49],
            f.state[54] / f.state[55].max(1.),
            f.state[17],
        ],
        seat: sky_view::seat_for(s.arc49)
            .extend(if cabin { 1. } else { 0. })
            .to_array(),
        vp: vp.to_cols_array(),
        inv: vp.inverse().to_cols_array(),
        body: Mat4::from_quat(s.q).to_cols_array(),
        light: light(sun).to_cols_array(),
        district: district(sun, focus, s.p).to_cols_array(),
        eye: eye.extend(s.time).to_array(),
        origin: s.p.extend(0.).to_array(),
        // Native has no raster canopy cache: its origin stays at 0.
        canopy_origin: [0., 0., u8::from(map) as f32, look.bits() as f32],
        sun: sun.extend(look.intensity).to_array(),
        controls: s.act,
        flap: [s.flap[0], s.flap[1], s.wheel[0], u8::from(quad) as f32],
        tail: [s.tail[0], s.tail[1], -0.012, 5.52],
        power: visual_power(s.power, f.extra[0] as f32),
        gear: s.visual_gear(session),
        size: [
            dim[0] as f32,
            dim[1] as f32,
            if session.is_some_and(|v| v.live) {
                1.
            } else {
                0.
            },
            if session.is_some_and(|v| v.live && v.finished()) {
                2.
            } else if session.is_some_and(|v| v.paused) {
                1.
            } else {
                0.
            },
        ],
        direction: s.v.normalize_or_zero().extend(0.).to_array(),
    }
}

/// FleetFix R1. The raster fleet is chosen from the Session (map/preview:
/// Arc07). Force the seat uniform, which drives the shader gate and the BLAS
/// slot, to that type. Unreachable in 217 call paths; logged once if hit.
pub(super) fn follow_session(u: &mut Uniforms, pose_arc49: bool, session_arc49: bool) {
    if pose_arc49 == session_arc49 {
        return;
    }
    use std::sync::atomic::{AtomicBool, Ordering};
    static LOGGED: AtomicBool = AtomicBool::new(false);
    if !LOGGED.swap(true, Ordering::Relaxed) {
        eprintln!("SkyArc fleet source mismatch pose={pose_arc49} session={session_arc49}; using session");
    }
    let seat = sky_view::seat_for(session_arc49);
    u.seat[0] = seat.x;
    u.seat[1] = seat.y;
    u.seat[2] = seat.z;
}

#[test]
fn fleetfix_r1_seat_follows_the_session_type() {
    for (pose, session) in [(false, false), (true, true), (true, false), (false, true)] {
        let mut s = Sample::map(Vec3::ZERO, 1.);
        s.arc49 = pose;
        let mut u = make(Mat4::IDENTITY, Vec3::ZERO, &s, None, [64, 64], TimeOfDay::Day, 1, 0);
        // Build 217: the seat follows the pose alone.
        assert_eq!(u.seat[2] < -5., pose);
        let cabin = u.seat[3];
        follow_session(&mut u, pose, session);
        assert_eq!(u.seat[2] < -5., session);
        assert_eq!(u.seat[3], cabin);
        assert_eq!(u.mirror().seat[2], u.seat[2]);
    }
}

// Compute this once. Rasterization, receivers and the CPU cache key must
// agree even if the unrounded eye lies exactly on a half-cell boundary.
pub(super) fn leaf_center(sun: Vec3, eye: Vec3, step: f32) -> [f32; 4] {
    let right = sun.cross(Vec3::Y).normalize();
    let up = right.cross(sun);
    let snap = |a: Vec3| (a.dot(eye) / step).round_ties_even() * step;
    [snap(right), snap(up), snap(sun), 0.]
}

#[test]
fn clear_dusk_keeps_the_entire_canopy_filter_in_bounds() {
    let sun = TimeOfDay::Dusk.sun();
    let right = sun.cross(Vec3::Y).normalize();
    let axes = [right, right.cross(sun), sun];
    for i in -400..=400 {
        let eye = Vec3::new(60., 8., -59.7) * i as f32;
        let center = leaf_center(sun, eye, 120.);
        for (axis, snapped) in axes.into_iter().zip(center) {
            assert_eq!(snapped % 12., 0.);
            let error = (axis.dot(eye) - snapped).abs();
            assert!(error <= 60.01 && error + 620. + 2. < 768.);
        }
    }
}

impl Uniforms {
    /// Planar sea reflection camera (Dev `rev`): reflect about the sea
    /// plane y = -origin.y in local space and flag `origin.w` = 1.
    pub fn mirror(&self) -> Self {
        let y = self.origin[1];
        let reflect =
            Mat4::from_translation(Vec3::Y * (-2. * y)) * Mat4::from_scale(Vec3::new(1., -1., 1.));
        let vp = Mat4::from_cols_array(&self.vp) * reflect;
        let mut rev = *self;
        rev.vp = vp.to_cols_array();
        rev.inv = vp.inverse().to_cols_array();
        rev.eye[1] = -2. * y - self.eye[1];
        rev.origin[3] = 1.;
        rev
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::mem::{offset_of, size_of};

    const TIMES: [TimeOfDay; 4] = [
        TimeOfDay::Day,
        TimeOfDay::Dusk,
        TimeOfDay::Sunset,
        TimeOfDay::Night,
    ];

    fn view() -> Mat4 {
        Mat4::perspective_infinite_reverse_rh(1., 1.5, 0.15)
            * Mat4::look_at_rh(Vec3::new(0., 2., 9.), Vec3::ZERO, Vec3::Y)
    }

    #[test]
    fn layout_matches_common_wgsl_globals() {
        assert_eq!(size_of::<Uniforms>(), 5 * 64 + 28 * 16);
        assert_eq!(size_of::<Uniforms>() % 16, 0);
        assert_eq!(offset_of!(Uniforms, eye), 320);
        assert_eq!(offset_of!(Uniforms, size), 320 + 8 * 16);
        assert_eq!(offset_of!(Uniforms, pavement), 320 + 10 * 16);
        assert_eq!(offset_of!(Uniforms, flight), 320 + 13 * 16);
        assert_eq!(offset_of!(Uniforms, page), 320 + 17 * 16);
        assert_eq!(offset_of!(Uniforms, optics), 320 + 23 * 16);
        assert_eq!(offset_of!(Uniforms, atmosphere), 320 + 24 * 16);
        assert_eq!(offset_of!(Uniforms, canopy_origin), 320 + 25 * 16);
        assert_eq!(offset_of!(Uniforms, parallel_field), 320 + 26 * 16);
        assert_eq!(offset_of!(Uniforms, leaf_center), 320 + 27 * 16);
    }

    #[test]
    fn map_frame_packs_period_and_quality() {
        let s = Sample::map(Vec3::new(120., 400., -800.), 3.5);
        for time in TIMES {
            for quality in [-1, 0, 1] {
                let u = make(view(), Vec3::ZERO, &s, None, [800, 600], time, quality, 0);
                let look = time.look();
                assert_eq!(u.optics[0], quality as f32);
                assert_eq!(u.sun[3], look.intensity);
                assert_eq!(Vec3::from_slice(&u.sun), time.sun());
                assert_eq!(u.canopy_origin, [0., 0., 1., look.bits() as f32]);
                assert_eq!(u.atmosphere[0], 0.);
                assert_eq!(u.atmosphere[1], look.purple_sky);
                assert_eq!(u.size, [800., 600., 0., 0.]);
                assert_eq!(u.eye, [0., 0., 0., 3.5]);
                assert_eq!(u.origin, [120., 400., -800., 0.]);
                assert_eq!(u.page, [7.3, 0., 0., 1.]);
                assert_eq!(u.pavement, sky_world::FIELD);
                assert_eq!(u.parallel_field, sky_world::PARALLEL);
                if quality == -1 || !time.direct_sun() {
                    assert_eq!(u.atmosphere[2], 0.);
                }
            }
        }
    }

    #[test]
    fn mirror_weight_follows_dev_quality() {
        for time in TIMES {
            assert_eq!(mirror_mix(-1, time, 10.), 0.);
            assert!(mirror_mix(1, time, 565.) > 0.99);
            assert_eq!(mirror_mix(1, time, 1051.), 0.);
            assert_eq!(mirror_mix(0, time, 0.), 1.);
            assert_eq!(mirror_mix(0, time, 2171.), 0.);
        }
        // RT off keeps the longer Build156 range except at night.
        assert!(mirror_mix(0, TimeOfDay::Day, 1100.) == 1.);
        assert!(mirror_mix(0, TimeOfDay::Night, 1100.) == 0.);
        let high = Sample::map(Vec3::new(0., 800., 0.), 0.);
        let u = make(
            view(),
            Vec3::Y * 10.,
            &high,
            None,
            [1, 1],
            TimeOfDay::Day,
            1,
            0,
        );
        assert_eq!(u.atmosphere[3], mirror_mix(1, TimeOfDay::Day, 810.));
    }

    #[test]
    fn mirror_reflects_about_the_sea_plane() {
        let s = Sample::map(Vec3::new(0., 300., 0.), 0.);
        let eye = Vec3::new(1., 4., -2.);
        let u = make(view(), eye, &s, None, [4, 4], TimeOfDay::Day, 0, 9);
        let m = u.mirror();
        assert_eq!(m.origin[3], 1.);
        assert_eq!(&m.origin[..3], &u.origin[..3]);
        assert_eq!(m.eye, [1., -2. * 300. - 4., -2., 0.]);
        // A local point on the sea (y = -300) projects where it did.
        let sea = Vec3::new(5., -300., 7.);
        let a = Mat4::from_cols_array(&u.vp).project_point3(sea);
        let b = Mat4::from_cols_array(&m.vp).project_point3(sea);
        assert!((a - b).length() < 1e-4);
        // A point above the sea appears where its reflection did.
        let above = Vec3::new(5., -200., 7.);
        let below = Vec3::new(5., -400., 7.);
        let a = Mat4::from_cols_array(&u.vp).project_point3(below);
        let b = Mat4::from_cols_array(&m.vp).project_point3(above);
        assert!((a - b).length() < 1e-4);
        let id = Mat4::from_cols_array(&m.vp) * Mat4::from_cols_array(&m.inv);
        assert!(id.abs_diff_eq(Mat4::IDENTITY, 1e-3));
        // Everything except the camera is shared.
        let mut same = m;
        same.vp = u.vp;
        same.inv = u.inv;
        same.eye = u.eye;
        same.origin = u.origin;
        assert_eq!(same, u);
    }

    #[test]
    fn panel_pages_survive_replay_and_reset_with_a_new_flight() {
        let mut session = Session::new(0, true);
        let build = |s: &Session| make(view(), Vec3::ZERO, &s.sample(), Some(s), [800, 600],
                                       TimeOfDay::Dusk, 1, CABIN);
        let first = build(&session);
        assert_eq!(first.page, [7.3, 0., 0., 1.]);
        for id in 0..4 {
            session.panel.select(id);
        }
        let mut other = build(&session);
        assert_eq!(other.page, [3., 1., 1., 0.39]);
        assert_eq!(other.mirror().page, other.page);
        other.page = first.page;
        assert_eq!(first, other);
        session.reload(Session::new(1, false));
        assert_eq!(build(&session).page, [3., 1., 1., 0.39]);
        assert_eq!(build(&Session::new(0, true)).page, first.page);
    }


    #[test]
    fn flight_frame_reads_the_session() {
        let session = Session::new(0, true);
        let s = session.sample();
        for camera in [0, CABIN] {
            let u = make(
                view(),
                Vec3::ZERO,
                &s,
                Some(&session),
                [2, 3],
                TimeOfDay::Dusk,
                1,
                camera,
            );
            assert_eq!(u.canopy_origin[2], 0.);
            assert_eq!(u.seat[3], f32::from(u8::from(camera == CABIN)));
            assert_eq!(u.size[2], 1.);
            assert_eq!(u.atmosphere[0], session.visibility_m());
            assert_eq!(u.climate[0], session.weather as f32);
            assert_eq!(u.flight[0], s.p.y);
            assert_eq!(u.body, Mat4::from_quat(s.q).to_cols_array());
            if camera == CABIN {
                assert_eq!(u.pulse, [0.; 4]);
            }
        }
    }

    #[test]
    fn dry_throttle_has_no_emission_even_after_boost() {
        let p = [200., 1., 0.75, 40.];
        for t in [0., 0.29, 0.9, 1.] {
            assert_eq!(visual_power(p, t), [200., 1., 0., 40.]);
        }
        assert_eq!(visual_power(p, 1.2), p);
    }
}
