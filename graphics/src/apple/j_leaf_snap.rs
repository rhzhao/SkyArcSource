//! AL2. Timed Arc07 day flights only. No timer or background shadow builder.
//! Keep the raw flight mask as a safety net and an audit of the 341 decision.
use super::frame;
use crate::world::{Tile, TILE_COUNT};
use glam::Vec3;

type Mask = [u64; TILE_COUNT.div_ceil(64)];
const ZERO: Mask = [0; TILE_COUNT.div_ceil(64)];

fn requested(args: &[String], live: bool, nora: bool) -> Option<u8> {
    let count = |k: &str| args.iter().filter(|v| v.as_str() == k).count();
    let value = |k: &str| args.windows(2).find(|p| p[0] == k).map(|p| p[1].as_str());
    let route = match (live, nora) {
        (true, false) => count("--j-live") == 1 && count("--fly") == 1 && count("--duo") == 0,
        (false, true) => {
            count("--duo") == 1
                && value("--duo") == Some("nora")
                && count("--j-live") == 0
                && count("--fly") == 0
        }
        _ => false,
    };
    if !route
        || count("--j-leaf-snap") != 1
        || count("--only-period") != 1
        || value("--only-period") != Some("0")
        || !(count("--quality") == 0
            || (count("--quality") == 1 && value("--quality") == Some("1")))
        || args.iter().any(|a| {
            matches!(
                a.as_str(),
                "--rt-off"
                    | "--arc49"
                    | "--drone"
                    | "--map"
                    | "--map-only"
                    | "--full-mirror"
                    | "--mist-test"
                    | "--photo-weather"
                    | "--check-reflight"
                    | "--experiment218"
                    | "--verify"
                    | "--verify-tour"
                    | "--period"
                    | "--cold"
                    | "--j-leaf"
                    | "--j-ga3"
                    | "--town305"
                    | "--glass305"
                    | "--helper305"
                    | "--leaf305"
                    | "--leafpre305"
                    | "--j-clock"
                    | "--j-track"
                    | "--j-agl"
            )
        })
    {
        return None;
    }
    match value("--j-leaf-snap") {
        None | Some("48") => Some(48),
        Some(next) if next.starts_with("--") => Some(48),
        Some("72") => Some(72),
        Some("120") => Some(120),
        _ => None,
    }
}

pub(super) struct Plan {
    pub(super) center: [f32; 4],
    original: [f32; 4],
    eye: Vec3,
    hub: Vec3,
    pad: f32,
}
impl Plan {
    fn new(step: u8, sun: Vec3, eye: Vec3, original: [f32; 4]) -> Option<Self> {
        let step = f32::from(step);
        let mut center = frame::leaf_center(sun, eye, step);
        // XY keeps the 12 m lattice. Never move the sunward clipping plane
        // inward. Snapping Z upwards from the original 12 m key to s/2+12
        // bounds its shift by s/2, just like XY. The opposite plane remains
        // well behind the 1240 m receiver range (2048 - 66 > 1240).
        let depth = step * 0.5 + 12.;
        center[2] = (original[2] / depth).ceil() * depth;
        let right = sun.cross(Vec3::Y).normalize();
        let hub = right * center[0] + right.cross(sun) * center[1] + sun * center[2];
        // sqrt(3)*step/2 plus the old depth rounding (<= 6 m) and slack.
        let pad = step * 0.867 + 8.;
        if !eye.is_finite()
            || !hub.is_finite()
            || center[2] < original[2]
            || !center[..3]
                .iter()
                .zip(original)
                .all(|(&a, b)| (a - b).abs() <= step * 0.5)
            || hub.distance_squared(eye) > (pad - 1.).powi(2)
        {
            return None;
        }
        Some(Self {
            center,
            original,
            eye,
            hub,
            pad,
        })
    }

    pub(super) fn select(
        &self,
        tiles: &[Tile],
        active: impl Fn(usize) -> Option<bool>,
    ) -> Selection {
        let mut s = Selection {
            original: self.original,
            raw: ZERO,
            tiles: ZERO,
            empty: 0,
            extra: 0,
            guard: 0,
        };
        for tile in tiles {
            let raw = tile.center.distance_squared(self.eye) <= (tile.radius + 2060.).powi(2);
            let aligned =
                tile.center.distance_squared(self.hub) <= (tile.radius + 2060. + self.pad).powi(2);
            if !raw && !aligned {
                continue;
            }
            // A completed upload, eviction or empty/nonempty transition is
            // tested every frame. Never freeze stream.active at a cell edge.
            let Some(has_trees) = active(tile.id) else {
                continue;
            };
            let bit = 1u64 << (tile.id % 64);
            if raw {
                s.raw[tile.id / 64] |= bit;
            }
            if has_trees {
                s.tiles[tile.id / 64] |= bit;
                s.extra += u32::from(!raw);
                s.guard += u32::from(!aligned);
            } else {
                s.empty += u32::from(raw);
            }
        }
        s
    }
}

pub(super) struct Selection {
    pub(super) tiles: Mask,
    original: [f32; 4],
    raw: Mask,
    empty: u32,
    extra: u32,
    guard: u32,
}

// CPU encode counts, never GPU receipts. The raw comparison is limited to
// eligible snapshots of this one day library, reset on every discontinuity.
#[derive(Default)]
pub(super) struct Run {
    label: String,
    step: u8,
    previous: Option<([f32; 4], Mask)>,
    warm: u32,
    bypass: u32,
    invalid: u32,
    dropped: u32,
    events: [u32; 5],
    raw_build: u32,
    raw_only: u32,
    snap_only: u32,
    empty: u64,
    extra: u64,
    guard: u64,
}
impl Run {
    pub(super) fn new(
        args: &[String],
        label: Option<&str>,
        live: bool,
        nora: bool,
    ) -> Option<Self> {
        if !args.iter().any(|a| a == "--j-leaf-snap") {
            return None;
        }
        let (Some(step), Some(label)) = (requested(args, live, nora), label) else {
            eprintln!("SkyArc j-leaf-snap SKIP expected timed day live or nora [48|72|120]");
            return None;
        };
        eprintln!(
            "SkyArc j-leaf-snap start run={label} xy_m={step} z_m={}",
            step / 2 + 12
        );
        Some(Self {
            label: label.into(),
            step,
            ..Self::default()
        })
    }
    pub(super) fn plan(
        &mut self,
        eligible: bool,
        measured: bool,
        sun: Vec3,
        eye: Vec3,
        original: [f32; 4],
    ) -> Option<Plan> {
        let plan = eligible
            .then(|| Plan::new(self.step, sun, eye, original))
            .flatten();
        if plan.is_none() {
            self.previous = None;
            self.bypass += u32::from(measured);
        }
        plan
    }
    pub(super) fn invalidate(&mut self) {
        self.previous = None;
        self.invalid += 1;
    }
    pub(super) fn dropped(&mut self) {
        self.dropped += 1;
    }
    pub(super) fn record(&mut self, s: Selection, event: u8, measured: bool) {
        let raw = self
            .previous
            .replace((s.original, s.raw))
            .is_none_or(|old| old != (s.original, s.raw));
        if !measured {
            self.warm += 1;
            return;
        }
        self.events[event as usize] += 1;
        self.raw_build += u32::from(raw);
        self.raw_only += u32::from(raw && event == 0);
        self.snap_only += u32::from(!raw && event != 0);
        self.empty += u64::from(s.empty);
        self.extra += u64::from(s.extra);
        self.guard += u64::from(s.guard);
    }
    pub(super) fn finish(self, reason: &str) {
        eprintln!(concat!(
            "SkyArc j-leaf-snap end run={} why={} xy_m={} z_m={} warm={} eligible_encodes={} ",
            "bypass={} hit={} event1={} event4={} raw_build={} raw_only={} snap_only={} ",
            "empty_tile_frames={} extra_tile_frames={} guard_tile_frames={} invalidations={} no_drawable={}"
        ),self.label,reason,self.step,self.step/2+12,self.warm,self.events.iter().sum::<u32>(),
            self.bypass,self.events[0],self.events[1],self.events[4],self.raw_build,self.raw_only,self.snap_only,
            self.empty,self.extra,self.guard,self.invalid,self.dropped);
    }
}
