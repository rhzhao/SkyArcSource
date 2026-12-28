//! AL: Day-only, opt-in foliage pass restriction. No Metal or frame history state here.
//! The original LeafKey remains the authoritative T2 event source.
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

fn choose(args: &[String], live: bool, nora: bool) -> Option<Mode> {
    let count = |s: &str| args.iter().filter(|a| a.as_str() == s).count();
    let val = |s: &str| args.windows(2).find(|p| p[0] == s).map(|p| p[1].as_str());
    if count("--j-leaf") != 1
        || count("--only-period") != 1
        || val("--only-period") != Some("0")
        || count("--quality") > 1
        || (count("--quality") == 1 && val("--quality") != Some("1"))
        || live == nora
        || !(if live {
            count("--fly") == 1 && count("--j-live") == 1 && count("--duo") == 0
        } else {
            count("--duo") == 1
                && val("--duo") == Some("nora")
                && count("--j-live") == 0
                && count("--fly") == 0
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
                    | "--j-leaf-snap"
                    | "--cold"
                    | "--j-clock"
                    | "--j-track"
                    | "--j-agl"
            )
        })
    {
        return None;
    }
    match val("--j-leaf")? {
        "audit" => Some(Mode::Audit),
        "pages" => Some(Mode::Pages),
        "cone" => Some(Mode::Cone),
        "combined" => Some(Mode::Combined),
        _ => None,
    }
}

pub(super) fn init(args: &[String], live: bool, nora: bool) {
    let selected = MODE.get_or_init(|| choose(args, live, nora));
    if args.iter().any(|a| a == "--j-leaf") {
        eprintln!("SkyArc j-leaf selected={selected:?}");
    }
}
pub(super) fn enabled() -> bool {
    matches!(MODE.get(), Some(Some(_))) && !STOPPED.load(Ordering::Relaxed)
}
pub(super) fn stop() {
    STOPPED.store(true, Ordering::Relaxed);
}

// Records are constructed from the *actual* unquantized 44-byte tree tail
// before CPU handoff. A worker publishes no cache state, only immutable metadata.
#[derive(Clone, Copy, Default, Debug)]
pub(super) enum Bounds {
    #[default]
    Unknown,
    Empty,
    Cards {
        lo: [f32; 3],
        hi: [f32; 3],
        generation: u64,
    },
}
static NEXT: AtomicU64 = AtomicU64::new(1);
impl Bounds {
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
                return Self::Unknown;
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
        !matches!(self, Self::Unknown)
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

#[derive(Default, Debug)]
struct Counts {
    warm: u64,
    frames: u64,
    eligible: u64,
    raw: u64,
    center_or_program: u64,
    tile_only: u64,
    predicted: u64,
    encoded: u64,
    avoided: u64,
    additional: u64,
    escaped: u64,
    restore: u64,
    light_changed: u64,
    unknown: u64,
    invalidated: u64,
    reloaded: u64,
    candidates: u64,
    empty: u64,
    outside: u64,
    scissored: u64,
}
pub(super) struct Plan<const N: usize> {
    pub redraw: bool,
    pub pages: [u64; N],
    pub scissor: Option<[u32; 4]>,
}
pub(super) struct Cache<const N: usize> {
    mode: Mode,
    last_light: Option<[f32; 4]>,
    streets: bool,
    held: Option<(Rect, [u64; N])>,
    versions: Vec<u64>,
    counts: Counts,
}
impl<const N: usize> Cache<N> {
    pub(super) fn create(streets: Bounds) -> Option<Self> {
        Some(Self::new((*MODE.get()?)?, streets.known()))
    }
    fn new(mode: Mode, streets: bool) -> Self {
        Self {
            mode,
            last_light: None,
            streets,
            held: None,
            versions: vec![0; N * 64],
            counts: Counts::default(),
        }
    }
    pub(super) fn invalidate(&mut self) {
        self.held = None;
        self.last_light = None;
        self.counts.invalidated += 1;
    }
    pub(super) fn report(&self) {
        eprintln!("SkyArc j-leaf {:?} CPU encode {:?}", self.mode, self.counts);
    }
    pub(super) fn plan(
        &mut self,
        measured: bool,
        light: [f32; 4],
        view: Option<View>,
        receivers_known: bool,
        raw_changed: bool,
        same_projection: bool,
        raw: &[u64; N],
        bounds: impl Fn(usize) -> Bounds,
    ) -> Plan<N> {
        let c = &mut self.counts;
        let tick = u64::from(measured);
        // A new direction or intensity invalidates even an unchanged period.
        let light_changed = self
            .last_light
            .replace(light)
            .is_some_and(|old| old != light);
        c.light_changed += u64::from(light_changed) * tick;
        c.warm += 1 - tick;
        c.frames += tick;
        if raw_changed {
            c.raw += tick;
            if same_projection {
                c.tile_only += tick
            } else {
                c.center_or_program += tick
            }
        }
        let cone = self.mode != Mode::Pages;
        let prune = self.mode != Mode::Cone;
        let audit = self.mode == Mode::Audit;
        let domain = view
            .filter(|_| self.streets && receivers_known)
            .and_then(|v| v.domain(cone));
        let mut decision = None;
        if let Some(d) = domain {
            let held = self
                .held
                .as_ref()
                .filter(|_| same_projection && !light_changed);
            let fits = held.filter(|(r, _)| r.contains(d.needed));
            if held.is_some() && fits.is_none() {
                c.escaped += tick;
            }
            let area = fits.map_or_else(|| d.needed.guarded(), |(r, _)| *r);
            let mut pages = *raw;
            let mut valid = true;
            let mut reloaded = false;
            for (w, &bits) in raw.iter().enumerate() {
                let mut remaining = bits;
                while remaining != 0 {
                    let bit = remaining.trailing_zeros() as usize;
                    remaining &= remaining - 1;
                    let id = w * 64 + bit;
                    c.candidates += tick;
                    match bounds(id) {
                        Bounds::Unknown => {
                            valid = false;
                        }
                        Bounds::Empty => {
                            if prune {
                                pages[w] &= !(1 << bit);
                                c.empty += tick;
                            } else {
                                if fits.is_some_and(|(_, old)| old[w] & (1 << bit) != 0)
                                    && self.versions[id] != 0
                                {
                                    reloaded = true;
                                }
                                self.versions[id] = 0;
                            }
                        }
                        Bounds::Cards { lo, hi, generation } => {
                            if prune && !d.overlaps(area, lo, hi) {
                                pages[w] &= !(1 << bit);
                                c.outside += tick;
                                continue;
                            }
                            if fits.is_some_and(|(_, old)| old[w] & (1 << bit) != 0)
                                && self.versions[id] != generation
                            {
                                reloaded = true;
                            }
                            self.versions[id] = generation;
                        }
                    }
                }
            }
            if valid {
                c.eligible += tick;
                if reloaded {
                    c.reloaded += tick;
                }
                let redraw = reloaded || fits.is_none_or(|(_, old)| *old != pages);
                if redraw {
                    self.held = Some((area, pages));
                    if cone {
                        c.scissored += tick;
                    }
                }
                decision = Some(Plan {
                    redraw,
                    pages,
                    scissor: cone.then(|| area.scissor()),
                });
            }
        }
        let mut result = decision.unwrap_or_else(|| {
            let was_partial = self.held.take().is_some();
            if was_partial {
                c.restore += tick;
            }
            if view.is_some() {
                c.unknown += tick;
            }
            Plan {
                redraw: raw_changed || light_changed || was_partial || view.is_some(),
                pages: *raw,
                scissor: None,
            }
        });
        if result.redraw {
            c.predicted += tick;
        }
        if raw_changed && !result.redraw {
            c.avoided += tick;
        }
        if !raw_changed && result.redraw {
            c.additional += tick;
        }
        if audit {
            result = Plan {
                redraw: raw_changed,
                pages: *raw,
                scissor: None,
            };
        }
        if result.redraw {
            c.encoded += tick;
        }
        result
    }
}
