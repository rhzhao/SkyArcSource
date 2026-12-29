//! A05. Opt-in, single-process Arc07 trajectory from a continuous v2 segment.
//! Camera is relative to the body origin, in world axes. No rendering artifacts
//! or host timestamps are stored. All markers use the same moving scene.
use super::route::Pose;
use glam::{Mat4, Quat, Vec3};

const WIDTH: usize = 23;
const DATA: &[u8] = include_bytes!("dusk364.bin");
include!("dusk364_index.rs");

// A05/370: the separate diagnostic table appends verified slot 3 submissions
// 358..=3374. Its final 422 records are the unmodified 369 HOMES samples.
#[cfg(skyarc_dusk_study)]
const DAYHOMES: Track = Track {
    name: "dayhomes",
    offset: 514648,
    rows: 3017,
    lead: 1796,
    ..HOMES
};

#[derive(Clone, Copy)]
pub(super) struct Track {
    pub name: &'static str,
    origin: u32, // original 120 Hz tick at local t=0
    offset: usize,
    rows: usize,
    lead: usize,
    frames: usize,
    photos: [usize; 4],
    clip: usize,
}

#[derive(Clone, Copy)]
pub(super) struct Replay {
    pub track: Track,
    pub clip: bool,
    pub short: bool,
}

// Do not fall back to Nora or the survey on a mistyped or mixed request.
pub(super) fn parse(args: &[String]) -> Option<Replay> {
    let (program, args) = args.split_first()?;
    if program.is_empty() || program.starts_with('-') {
        return None;
    }
    let mut keys = vec![
        "--duo",
        "--dusk-route",
        "--only-period",
        "--quality",
        "--scene-display-link",
        "--run",
        "--dusk-clip",
        "--dusk-short",
    ];
    let (mut track, mut photos, mut clip, mut short) = (None, false, false, false);
    let mut it = args.iter().map(String::as_str);
    while let Some(key) = it.next() {
        let i = keys.iter().position(|&k| k == key)?;
        keys.swap_remove(i);
        match key {
            "--duo" => {
                photos = match it.next()? {
                    "nora" => false,
                    "nora-photos" => true,
                    _ => return None,
                }
            }
            "--dusk-route" => {
                let name = it.next()?;
                #[cfg(skyarc_dusk_study)]
                if name == DAYHOMES.name
                    && option_env!("SKYARC_APPLE_BUILD") == Some("370")
                    && DATA.len() == DAYHOMES.offset + DAYHOMES.rows * WIDTH * 4
                {
                    track = Some(DAYHOMES);
                    continue;
                }
                track = Some(
                    [RIDGE, HOMES, BRIDGE, WEST]
                        .into_iter()
                        .find(|t| t.name == name)?,
                );
            }
            "--only-period" if matches!(it.next()?, "0" | "1" | "2") => {}
            "--quality" if it.next()? == "1" => {}
            "--scene-display-link" => {}
            "--run" => {
                let name = it.next()?;
                if name.is_empty()
                    || name.len() > 48
                    || name.starts_with('-')
                    || !name.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
                {
                    return None;
                }
            }
            "--dusk-clip" => clip = true,
            "--dusk-short" => short = true,
            _ => return None,
        }
    }
    if keys
        .iter()
        .any(|&k| !matches!(k, "--dusk-clip" | "--dusk-short"))
        || (clip && !photos)
        || (short && photos)
    {
        return None;
    }
    let replay = Replay {
        track: track?,
        clip,
        short,
    };
    #[cfg(skyarc_dusk_study)]
    if replay.track.from_day()
        && (photos || short || !args.windows(2).any(|a| a[0] == "--only-period" && a[1] == "1"))
    {
        return None;
    }
    if short {
        let line = format!(
            "Dusk364 short start={:.5} measured={:.5} end={:.5}\n",
            replay.seconds(0, 0., false),
            replay.track.clip as f32 / 30.,
            replay.end()
        );
        let _ = std::io::Write::write_all(&mut std::io::stderr().lock(), line.as_bytes());
    }
    Some(replay)
}

impl Replay {
    // Keep both local and absolute timestamps identical to the long route.
    // No change to the camera or capture numbering on the full route.
    pub fn seconds(self, submitted: usize, elapsed: f32, photos: bool) -> f32 {
        if self.short {
            ((self.track.clip - 60) as f64 / 30. + if submitted == 0 { 0. } else { elapsed as f64 })
                as f32
        } else {
            self.track.seconds(submitted, elapsed, photos)
        }
    }
    pub fn end(self) -> f32 {
        if self.short {
            (self.track.clip + 90) as f32 / 30.
        } else {
            self.track.end()
        }
    }
    pub fn photo(self, submitted: usize) -> Option<usize> {
        let n = submitted.checked_sub(self.track.lead)?;
        if self.clip {
            let ordinal = n.checked_sub(self.track.clip)?;
            (ordinal < 90).then_some(ordinal + 1)
        } else {
            self.track
                .photos
                .iter()
                .position(|&k| k == n)
                .map(|i| i + 1)
        }
    }
}

struct Point {
    pose: Pose,
    eye: Vec3,
    look: Vec3,
    up: Vec3,
    lever: f32,
    stick: [f32; 2],
}

impl Track {
    #[cfg(skyarc_dusk_study)]
    pub fn from_day(self) -> bool {
        self.offset == DAYHOMES.offset && self.name == DAYHOMES.name
    }

    #[cfg(skyarc_dusk_study)]
    pub fn day_period(self, t: f32) -> Option<u8> {
        // First recorded Dusk sample, relative to 65.9 s. Do not split motion,
        // rewind, stall a drawable or quantize this real-time run to 30 Hz.
        self.from_day().then_some(u8::from(t >= -0.35077223))
    }

    pub fn seconds(self, submitted: usize, elapsed: f32, photos: bool) -> f32 {
        if submitted == 0 || photos {
            (submitted as f32 - self.lead as f32) / 30.
        } else {
            elapsed - self.lead as f32 / 30.
        }
    }
    pub fn end(self) -> f32 {
        self.frames as f32 / 30.
    }
    pub fn marker(self, t: f32) -> usize {
        1 + self
            .photos
            .windows(2)
            .filter(|p| t * 60. >= (p[0] + p[1]) as f32)
            .count()
    }
    fn value(self, i: usize, j: usize) -> f32 {
        let k = self.offset + (i * WIDTH + j) * 4;
        f32::from_le_bytes(DATA[k..k + 4].try_into().unwrap())
    }
    fn at(self, t: f32) -> Point {
        let (mut i, mut j) = (0, self.rows - 1);
        while j > i + 1 {
            let mid = (i + j) / 2;
            if self.value(mid, 0) <= t {
                i = mid;
            } else {
                j = mid;
            }
        }
        let dt = self.value(j, 0) - self.value(i, 0);
        let u = ((t - self.value(i, 0)) / dt).clamp(0., 1.);
        let xyz =
            |n, k: usize| Vec3::new(self.value(n, k), self.value(n, k + 1), self.value(n, k + 2));
        let mix = |k| xyz(i, k).lerp(xyz(j, k), u);
        let quat = |n| {
            Quat::from_xyzw(
                self.value(n, 7),
                self.value(n, 8),
                self.value(n, 9),
                self.value(n, 10),
            )
            .normalize()
        };
        let (a, b) = (quat(i), quat(j));
        let q = a.slerp(if a.dot(b) < 0. { -b } else { b }, u).normalize();
        let (p0, p1, m0, m1) = (xyz(i, 1), xyz(j, 1), xyz(i, 4) * dt, xyz(j, 4) * dt);
        let d = p1 - p0;
        let p = p0 + u * (m0 + u * (3. * d - 2. * m0 - m1 + u * (m0 + m1 - 2. * d)));
        let nose = q * Vec3::NEG_Z;
        let pose = Pose {
            p,
            v: mix(4),
            q,
            bank: (-(q * Vec3::X).y).atan2((q * Vec3::Y).y).to_degrees(),
            pitch: -nose.y.clamp(-1., 1.).asin().to_degrees(),
            yaw: nose.x.atan2(-nose.z).to_degrees(),
        };
        let controls = mix(20);
        Point {
            pose,
            eye: mix(11),
            look: mix(14).normalize(),
            up: mix(17).normalize(),
            lever: controls.x,
            stick: [controls.y, controls.z],
        }
    }
    pub fn camera(self, t: f32, aspect: f32) -> (Vec3, Mat4, u8) {
        let a = self.at(t);
        // Source: view 0, AGL > 41 m throughout. Same FOV and near plane as camera_at.
        let vfov = 2. * ((39f32.to_radians() * 0.5).tan() * (1.42 / aspect).max(1.)).atan();
        let proj = Mat4::perspective_infinite_reverse_rh(vfov, aspect, 0.55);
        (a.eye, proj * Mat4::look_to_rh(a.eye, a.look, a.up), 0)
    }
    #[cfg(any(
        test,
        all(
            target_os = "ios",
            feature = "a1-flight",
            skyarc_t2,
            not(feature = "jitter-lab")
        )
    ))]
    pub fn fly(self, s: &mut crate::session::Session, t: f32) -> Pose {
        if s.cur().tick == 1 {
            // Both origins are exact 30 Hz samples. Prime the original 120 Hz
            // tick directly, avoiding hidden warm-up work on the first frame.
            let first = (self.origin as i32 + (t * 120.).round() as i32) as u32;
            s.puppet();
            // Align wave and shader animation, avoiding an O(original time) preroll.
            s.frames.back_mut().unwrap().tick = first - 1;
            let [wx, _, wz] = s.wind();
            let elapsed = (first - 1) as f32 / 120.;
            s.cloud_drift = [wx * elapsed, wz * elapsed];
        }
        // Fractional phases preserve the native cadence writer and T2 history clock.
        let ticks = (t * 120.).max(-((self.lead * 4) as f32));
        let whole = ticks.ceil() as i32;
        let target = (self.origin as i32 + whole) as u32;
        s.scripted(target, |f| {
            let a = self.at((f.tick as i32 - self.origin as i32) as f32 / 120.);
            let p = a.pose;
            f.state[..3].copy_from_slice(&p.p.to_array());
            f.state[3..6].copy_from_slice(&p.v.to_array());
            f.state[9..13].copy_from_slice(&p.q.to_array());
            // v2 has no internal engine, load, gear, trim or flap channel.
            // Airborne Arc07 proxy follows the recorded lever and stick.
            f.state[13] = 0.;
            f.state[14] = a.lever.min(1.);
            f.state[15] = ((a.lever - 1.) * 5.).clamp(0., 1.);
            f.state[16] = p.mach();
            f.state[27] = 0.;
            f.extra[0] = a.lever as f64;
            f.extra[6] = p.v.length() as f64;
            f.extra[7] = p.agl() as f64;
            f.extra[8] = (p.bank as f64).to_radians();
            f.extra[9] = -(p.pitch as f64).to_radians();
            f.extra[10] = (p.yaw as f64).to_radians();
            let bed = sky_world::relief::surface(p.p.x as f64, p.p.z as f64);
            let sea = sky_sim::sea::flow(
                p.p.y as f64,
                p.v.as_dvec3().to_array(),
                p.q.as_dquat().to_array(),
                bed,
            );
            f.extra[14..19].copy_from_slice(&sea);
            f.end = sky_sim::End::Flying;
        });
        s.blend = (1. + (ticks - whole as f32)).clamp(0., 1.);
        let a = self.at(t);
        s.show_stick(a.stick);
        a.pose
    }
}
