//! AL: Day-only, opt-in foliage pass restriction. No Metal or frame history state here.
//! Scene owns the encoded LeafKey. Keep the baseline mask separate from drawn casters.
use std::sync::{
    atomic::{AtomicU64, Ordering},
    OnceLock,
};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Mode {
    Audit,
    Pages,
    Cone,
    Combined,
}
static STOPPED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
static MODE: OnceLock<Option<Mode>> = OnceLock::new();

fn choose(args: &[String], live: bool, nora: bool, configured: bool) -> Option<Mode> {
    let count = |s: &str| args.iter().filter(|a| a.as_str() == s).count();
    let val = |s: &str| args.windows(2).find(|p| p[0] == s).map(|p| p[1].as_str());
    if count("--townleaf305") != 0 {
        return (configured && nora && !live && super::pipeline::Programs::townleaf_cone_request(args))
            .then_some(Mode::Cone);
    }
    if !configured
        || count("--j-leaf") != 1
        || count("--only-period") != 1
        || val("--only-period") != Some("0")
        || count("--quality") > 1
        || (count("--quality") == 1 && val("--quality") != Some("1"))
        || live == nora
        || count("--j-stages-sim") > 1
        || (count("--j-stages-sim") == 1 && (!live || count("--j-stages") != 1))
        || !(if live {
            count("--fly") == 1
                && count("--j-live") == 1
                && count("--duo") == 0
                && count("--j-stick") <= 1
                && count("--j-stages") <= 1
        } else {
            count("--duo") == 1
                && val("--duo") == Some("nora")
                && count("--j-live") == 0
                && count("--fly") == 0
                && count("--j-stick") == 0
                && count("--j-stages") == 0
        })
        || args.iter().any(|a| {
            matches!(
                a.as_str(),
                "--rt-off"
                    | "--arc49"
                    | "--drone"
                    | "--map"
                    | "--map-only"
                    | "--period"
                    | "--experiment218"
                    | "--full-mirror"
                    | "--photo-weather"
                    | "--mist-test"
                    | "--only-shot"
                    | "--helper305"
                    | "--town305"
                    | "--glass305"
                    | "--verify"
                    | "--verify-tour"
                    | "--check-reflight"
                    | "--j-ga3"
                    | "--leaf305"
                    | "--leafpre305"
                    | "--j-leaf-snap" | "--j-still"
                    | "--cold"
                    | "--j-clock"
                    | "--j-track"
                    | "--j-agl"
                    | "--j-no-trace"
                    | "--no-frame-log"
                    | "--no-cadence"
                    | "--j-aq" | "--j-aq-wall"
            )
        })
    {
        return None;
    }
    // Page pruning can turn an ordinary cone boundary into a strong
    // temporal invalidation. Keep both pruning arms out of real draws.
    let mode = match val("--j-leaf")? {
        "audit" => Mode::Audit,
        "pages" => Mode::Pages,
        "cone" => Mode::Cone,
        "combined" => Mode::Combined,
        _ => return None,
    };
    matches!(mode, Mode::Audit | Mode::Cone).then_some(mode)
}

pub(super) fn init(args: &[String], live: bool, nora: bool, configured: bool) {
    let selected = MODE.get_or_init(|| choose(args, live, nora, configured));
    if args.iter().any(|a| a == "--j-leaf") {
        eprintln!("SkyArc j-leaf selected={selected:?}");
    }
}
pub(super) fn enabled() -> bool {
    matches!(MODE.get(), Some(Some(_))) && !STOPPED.load(Ordering::Acquire)
}
pub(super) fn stop() {
    STOPPED.store(true, Ordering::Release);
}

// Records are constructed from the *actual* unquantized 44-byte tree tail
// before CPU handoff. A worker publishes no cache state, only immutable metadata.
#[derive(Clone, Copy, Default, Debug)]
pub(super) enum Bounds {
    #[default]
    Unknown,
    Unsupported(u64),
    Empty,
    Cards {
        lo: [f32; 3],
        hi: [f32; 3],
        generation: u64,
    },
}
static NEXT: AtomicU64 = AtomicU64::new(1);
impl Bounds {
    pub(super) fn unsupported() -> Self {
        Self::Unsupported(NEXT.fetch_add(1, Ordering::Relaxed))
    }
    fn serial(self) -> u64 {
        match self {
            Self::Empty => 0,
            Self::Unknown => u64::MAX,
            Self::Unsupported(generation) | Self::Cards { generation, .. } => generation,
        }
    }
    pub(super) fn scan(stems: impl Iterator<Item = ([f32; 3], [f32; 3], f32, f32)>) -> Self {
        let mut lo = [f32::INFINITY; 3];
        let mut hi = [f32::NEG_INFINITY; 3];
        for (p, [h, r, _], tile, part) in stems {
            // Also bounds grove.wgsl tree_fs's reconstructed receiver.
            if part != 2.
                || !(0. ..36.).contains(&tile)
                || !p.iter().all(|v| v.abs() <= 32768.)
                || !(0.25..=48.).contains(&h)
                || !(0.05 * h..=32.).contains(&r)
            {
                return Self::unsupported();
            }
            // The elevation card is within radius r. Any yaw of the
            // horizontal square fits sqrt(2)*r. Include both, plus slack.
            let d = 2. * r + 1.;
            let min = [p[0] - d, p[1] - 1., p[2] - d];
            let max = [p[0] + d, p[1] + h + 1., p[2] + d];
            for i in 0..3 {
                lo[i] = lo[i].min(min[i]);
                hi[i] = hi[i].max(max[i]);
            }
        }
        if lo[0].is_infinite() {
            Self::Empty
        } else {
            Self::Cards {
                lo,
                hi,
                generation: NEXT.fetch_add(1, Ordering::Relaxed),
            }
        }
    }
    pub(super) fn known(self) -> bool {
        !matches!(self, Self::Unknown | Self::Unsupported(_))
    }
}
const HALF: i32 = 1536;
const REACH: f64 = 1240.;
// World metres. Includes <=114 m receiver reconstruction, <7 m snap,
// comparison filter, side-plane residual and arithmetic margins.
const PAD: f64 = 140.;
const GUARD: i32 = 32;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Rect {
    lo: [i32; 2],
    hi: [i32; 2],
}
impl Rect {
    fn contains(self, other: Self) -> bool {
        (0..2).all(|j| self.lo[j] <= other.lo[j] && self.hi[j] >= other.hi[j])
    }
    fn guarded(self) -> Self {
        Self {
            lo: self.lo.map(|x| (x - GUARD).max(-HALF)),
            hi: self.hi.map(|x| (x + GUARD).min(HALF)),
        }
    }
    fn scissor(self) -> [u32; 4] {
        // leaf_space has +up, Metal's attachment coordinates have +down.
        [
            (HALF + self.lo[0]) as u32,
            (HALF - self.hi[1]) as u32,
            (self.hi[0] - self.lo[0]) as u32,
            (self.hi[1] - self.lo[1]) as u32,
        ]
    }
}
type V = [f64; 3];
fn dot(a: V, b: V) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: V, b: V) -> V {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
fn unit(a: V) -> Option<V> {
    let n = dot(a, a).sqrt();
    (n.is_finite() && n > 0.25).then(|| a.map(|q| q / n))
}

#[derive(Clone, Copy)]
pub(super) struct View {
    pub eye: [f32; 3],
    pub absolute: [f32; 3],
    pub sun: [f32; 3],
    pub center: [f32; 4],
    pub sides: [[f32; 4]; 4],
}
struct Domain {
    axes: [V; 2],
    center: [f64; 2],
    needed: Rect,
}
impl View {
    fn domain(self, cone: bool) -> Option<Domain> {
        let sun = self.sun.map(f64::from);
        let right = unit(cross(sun, [0., 1., 0.]))?;
        let up = unit(cross(right, sun))?;
        let eye = self.eye.map(f64::from);
        let absolute = self.absolute.map(f64::from);
        let center = self.center.map(f64::from);
        if !absolute.iter().all(|v| v.abs() <= 32768.)
            || !eye.iter().all(|v| v.abs() <= 256.)
            || !(0.999999..=1.000001).contains(&dot(sun, sun))
            || ![right, up, sun]
                .into_iter()
                .enumerate()
                .all(|(j, a)| (dot(a, absolute) - center[j]).abs() <= 6.25)
        {
            return None;
        }
        let mut normals = [[0.; 3]; 4];
        for (n, p) in normals.iter_mut().zip(self.sides) {
            let [x, y, z, d] = p.map(f64::from);
            let len = dot([x, y, z], [x, y, z]).sqrt();
            if !(0.999..=1.001).contains(&len)
                || !d.is_finite()
                || (dot([x, y, z], eye) + d).abs() > 0.25
            {
                return None;
            }
            *n = unit([x, y, z])?;
        }
        // Any visible point relative to the eye has |p| <= REACH and
        // n.p >= -0.251 for every inward side n of the padded perspective.
        // If a.n < 0, split off n: a.p <= REACH*sqrt(1-(a.n)^2)+0.251.
        // Use each necessary halfspace separately. Their minimum is safe.
        let extent = |a: V| {
            let mut support = 1.0f64;
            if cone {
                for n in normals {
                    let cosine = dot(n, a).clamp(-1., 0.);
                    support = support.min((1. - cosine * cosine).sqrt());
                }
            }
            (PAD + REACH * support).ceil() as i32
        };
        let axes = [right, up];
        let needed = Rect {
            lo: axes.map(|a| -extent(a.map(|x| -x))),
            hi: axes.map(extent),
        };
        Some(Domain {
            axes,
            center: [center[0], center[1]],
            needed,
        })
    }
}
impl Domain {
    fn overlaps(&self, rect: Rect, lo: [f32; 3], hi: [f32; 3]) -> bool {
        // Directional projection preserves both light-plane coordinates.
        // No camera/frustum rejection of casters, and no depth cutoff.
        (0..2).all(|j| {
            let a = self.axes[j];
            let mut min = -self.center[j];
            let mut max = min;
            for k in 0..3 {
                let u = a[k] * f64::from(lo[k]);
                let v = a[k] * f64::from(hi[k]);
                min += u.min(v);
                max += u.max(v);
            }
            min <= f64::from(rect.hi[j]) + 8. && max >= f64::from(rect.lo[j]) - 8.
        })
    }
}

// Per-frame data stays local until the matching command buffer is committed.
macro_rules! counters {
    ($($name:ident),+ $(,)?) => {
        #[derive(Default, Debug, Clone, Copy)]
        struct Counts { $( $name: u64, )+ }
        impl Counts {
            fn add(&mut self, frame: Self) { $( self.$name += frame.$name; )+ }
        }
    }
}
counters!(
    frames,
    temporal,
    fallback,
    eligible,
    raw,
    center_or_program,
    tile_only,
    predicted,
    predicted_scissor,
    encoded,
    scissored,
    avoided,
    additional,
    escaped,
    restore,
    light_changed,
    unknown,
    reloaded,
    relevant_reload,
    candidates,
    empty,
    outside,
);
pub(super) struct Plan<const N: usize> {
    pub redraw: bool,
    pub pages: [u64; N],
    pub scissor: Option<[u32; 4]>,
    pub strong: bool,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Coverage {
    Full,
    Partial(Rect),
}
#[derive(Clone, Copy)]
struct Held<const N: usize> {
    coverage: Coverage,
    pages: [u64; N],
}
pub(super) struct Cache<const N: usize> {
    mode: Mode,
    last_light: Option<[f32; 4]>,
    streets: bool,
    // In Audit, held models the hypothetical pass. Scene always owns
    // the actual key, and the actual map is always full in Audit.
    held: Option<Held<N>>,
    last_raw: Option<[u64; N]>,
    versions: Vec<u64>,
    pending: Option<Counts>,
    counts: Counts,
    by_marker: [Counts; 7],
    warm: u64,
    invalidated: u64,
    dropped: u64,
}
impl<const N: usize> Cache<N> {
    pub(super) fn create(streets: Bounds) -> Option<Self> {
        if !enabled() {
            return None;
        }
        Some(Self::new((*MODE.get()?)?, streets.known()))
    }
    fn new(mode: Mode, streets: bool) -> Self {
        Self {
            mode,
            last_light: None,
            streets,
            held: None,
            last_raw: None,
            versions: vec![0; N * 64],
            pending: None,
            counts: Counts::default(),
            by_marker: [Counts::default(); 7],
            warm: 0,
            invalidated: 0,
            dropped: 0,
        }
    }
    pub(super) fn invalidate(&mut self) {
        self.held = None;
        self.last_light = None;
        self.last_raw = None;
        self.invalidated += 1;
        self.dropped += u64::from(self.pending.take().is_some());
    }
    pub(super) fn submit(&mut self, marker: Option<u8>, temporal: bool) {
        let Some(mut frame) = self.pending.take() else {
            return;
        };
        frame.temporal = u64::from(temporal);
        frame.fallback = u64::from(!temporal);
        // Keep live layout refreshes out of the paired intervals.
        let bucket = match marker {
            Some(i @ 0..=4) => usize::from(i),
            Some(i) if i & 0x80 != 0 => 5,
            _ => 6,
        };
        self.counts.add(frame);
        self.by_marker[bucket].add(frame);
    }
    pub(super) fn report(&self) {
        eprintln!(
            "SkyArc j-leaf {:?} commit {:?} warm={} invalidated={} dropped={}",
            self.mode, self.counts, self.warm, self.invalidated, self.dropped
        );
        for (name, c) in ["nora", "1", "2", "3", "4", "refresh", "unmarked"]
            .into_iter()
            .zip(&self.by_marker)
        {
            if c.frames != 0 {
                eprintln!("SkyArc j-leaf {:?} marker={} {:?}", self.mode, name, c);
            }
        }
    }
    pub(super) fn plan(
        &mut self,
        measured: bool,
        light: [f32; 4],
        view: Option<View>,
        receivers_known: bool,
        same_projection: bool,
        raw: &[u64; N],
        bounds: impl Fn(usize) -> Bounds,
    ) -> Plan<N> {
        let mut c = Counts::default();
        let light_changed = self
            .last_light
            .replace(light)
            .is_some_and(|old| old != light);
        let raw_changed = !same_projection || self.last_raw.as_ref() != Some(raw);
        c.frames = 1;
        c.light_changed = u64::from(light_changed);
        c.raw = u64::from(raw_changed);
        c.tile_only = u64::from(raw_changed && same_projection);
        c.center_or_program = u64::from(!same_projection);
        let cone = self.mode != Mode::Pages;
        let prune = self.mode != Mode::Cone;
        let audit = self.mode == Mode::Audit;
        let domain = view
            .filter(|_| measured && self.streets && receivers_known)
            .and_then(|v| v.domain(cone));
        let mut valid = domain.is_some();
        let mut pages = *raw;
        let stable = same_projection && !light_changed;
        let previous = self.held.filter(|_| stable);
        let partial = previous.and_then(|h| match h.coverage {
            Coverage::Partial(r) => Some(r),
            Coverage::Full => None,
        });
        let area = domain.as_ref().map(|d| {
            let fits = partial.filter(|r| r.contains(d.needed));
            c.escaped = u64::from(partial.is_some() && fits.is_none());
            fits.unwrap_or_else(|| d.needed.guarded())
        });
        // Scan raw residents even on a full fallback. A same-ID upload is
        // observable across a snap, a view transition and a metadata failure.
        let mut changed = [0u64; N];
        for (w, &bits) in raw.iter().enumerate() {
            let mut remaining = bits;
            while remaining != 0 {
                let bit = remaining.trailing_zeros() as usize;
                remaining &= remaining - 1;
                let id = w * 64 + bit;
                let mask = 1u64 << bit;
                let b = bounds(id);
                c.candidates += 1;
                if self.last_raw.as_ref().is_some_and(|r| r[w] & mask != 0)
                    && self.versions[id] != b.serial()
                {
                    changed[w] |= mask;
                }
                self.versions[id] = b.serial();
                valid &= b.known();
                if let (true, Some(d), Some(area)) = (prune, domain.as_ref(), area) {
                    match b {
                        Bounds::Empty => {
                            pages[w] &= !mask;
                            c.empty += 1;
                        }
                        Bounds::Cards { lo, hi, .. } if !d.overlaps(area, lo, hi) => {
                            pages[w] &= !mask;
                            c.outside += 1;
                        }
                        _ => {}
                    }
                }
            }
        }
        let reloaded = changed.iter().any(|w| *w != 0);
        let full_dirty = raw_changed || light_changed || reloaded;
        let keep_full = !full_dirty && previous.is_some_and(|h| h.coverage == Coverage::Full);
        let coverage = match area {
            Some(r) if valid && !keep_full => Coverage::Partial(r),
            _ => {
                pages = *raw;
                c.empty = 0;
                c.outside = 0;
                c.escaped = 0;
                Coverage::Full
            }
        };
        // A newly relevant upload and a previously drawn upload becoming
        // irrelevant both invalidate the old generation. Two rejected
        // generations never invalidate a partial map.
        let relevant = (0..N).any(|w| {
            let old = self.held.as_ref().map_or(0, |h| h.pages[w]);
            changed[w] & (old | pages[w]) != 0
        });
        let redraw =
            relevant || previous.is_none_or(|h| h.coverage != coverage || h.pages != pages);
        let scissor = match coverage {
            Coverage::Partial(r) if redraw && cone => Some(r.scissor()),
            _ => None,
        };
        c.eligible = u64::from(valid);
        c.unknown = u64::from(view.is_some() && !valid);
        c.restore = u64::from(partial.is_some() && coverage == Coverage::Full);
        c.reloaded = u64::from(reloaded);
        c.relevant_reload = u64::from(relevant);
        c.predicted = u64::from(redraw);
        c.predicted_scissor = u64::from(scissor.is_some());
        c.avoided = u64::from(raw_changed && !redraw);
        c.additional = u64::from(!raw_changed && redraw);
        self.last_raw = Some(*raw);
        if redraw {
            self.held = Some(Held { coverage, pages });
        }
        let result = if audit {
            Plan {
                redraw: full_dirty,
                pages: *raw,
                scissor: None,
                strong: light_changed || reloaded,
            }
        } else {
            Plan {
                redraw,
                pages,
                scissor,
                strong: light_changed || relevant,
            }
        };
        if measured {
            c.encoded = u64::from(result.redraw);
            c.scissored = u64::from(result.scissor.is_some());
            self.pending = Some(c);
        } else {
            self.warm += 1;
        }
        result
    }
}
