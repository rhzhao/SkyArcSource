//! Diagnostic --j-ga3. Only trim continuous ends of a reflected K14 run.
//! No frame history, CPU/GPU synchronization, new GPU resources or extra draws.
use crate::world::Mesh;
use std::{ops::Range, time::Instant};

const LIMIT: f64 = 65536.;
const CHUNK: usize = 1024 * 3;
const TESTS: u32 = 768;
const RUNS: u32 = 384;

#[derive(Default)]
pub(super) struct Page {
    pub blocks: Vec<Block>,
    pub build_us: u64,
}

pub(super) struct Block {
    pub ix: Range<u32>,
    pub center: [f32; 3],
    pub half: [f32; 3],
}

impl Page {
    // The only caller has verified the immutable Arc294 source, remapped
    // stream and facade layout. Never use this for an unverified, deforming
    // or mixed page. Invalid/missing bounds disable trimming of this page.
    pub(super) fn capture(m: &Mesh) -> Self {
        let start = Instant::now();
        let blocks = Self::bounds(m).unwrap_or_default();
        Self {
            blocks,
            build_us: start.elapsed().as_micros() as u64,
        }
    }

    fn bounds(m: &Mesh) -> Option<Vec<Block>> {
        if !m.tiles.is_empty() || m.scenery.is_empty() || m.indices.len() > u32::MAX as usize {
            return None;
        }
        let cap = m
            .indices
            .len()
            .div_ceil(CHUNK)
            .checked_add(m.scenery.len())?;
        if cap > 32768 {
            return None;
        }
        let mut blocks = Vec::new();
        blocks.try_reserve_exact(cap).ok()?;
        let mut end = 0;
        for t in &m.scenery {
            let ix = &t.far;
            if ix.start < end || ix.start % 3 != 0 || ix.end % 3 != 0 {
                return None;
            }
            let ids = m.indices.get(ix.start as usize..ix.end as usize)?;
            end = ix.start;
            for chunk in ids.chunks(CHUNK) {
                let mut lo = [f32::INFINITY; 3];
                let mut hi = [f32::NEG_INFINITY; 3];
                for &i in chunk {
                    let v = m.vertices.get(i as usize)?;
                    if v.part != 3.5 {
                        return None;
                    }
                    for k in 0..3 {
                        let p = v.p[k];
                        if !(p.abs() < LIMIT as f32) {
                            return None;
                        }
                        lo[k] = lo[k].min(p);
                        hi[k] = hi[k].max(p);
                    }
                }
                let start = end;
                end += chunk.len() as u32;
                // Extra 0.5 m encloses f32 center/extent rounding at LIMIT.
                blocks.push(Block {
                    ix: start..end,
                    center: std::array::from_fn(|k| (lo[k] + hi[k]) * 0.5),
                    half: std::array::from_fn(|k| (hi[k] - lo[k]) * 0.5 + 0.5),
                });
            }
        }
        Some(blocks)
    }
}

#[derive(Clone, Copy)]
struct Plane {
    n: [f64; 3],
    c: f64,
}

impl Plane {
    // Upper support over the entire box, including rounding of subtraction
    // and shader matrix products. A negative result excludes all vertices.
    #[inline]
    fn upper(self, p: [f64; 3], h: [f64; 3]) -> f64 {
        let [x, y, z] = self.n;
        x * p[0] + y * p[1] + z * p[2] + self.c + x.abs() * h[0] + y.abs() * h[1] + z.abs() * h[2]
    }
}

#[derive(Default, Debug)]
pub(super) struct Stats {
    pub runs: u32,
    pub input: u64,
    pub missing: u32,
    pub tested: u32,
    pub trimmed: u32,
    pub skipped: u32,
    pub removed: u64,
    pub capped: bool,
}

pub(super) struct Filter {
    origin: [f64; 3],
    behind_near: Plane,
    sides: [Plane; 4],
    pub stats: Stats,
}

impl Filter {
    // Actual jittered reflection uniforms. No division by W, no previous,
    // unjittered, padded, inverse-projected or primary view for rejection.
    pub(super) fn new(vp: &[f32; 16], origin: [f32; 4]) -> Option<Self> {
        if origin[3] != 1.
            || !origin[..3].iter().all(|v| v.abs() < LIMIT as f32)
            || !vp.iter().all(|v| v.is_finite())
            || [vp[2], vp[6], vp[10]] != [0.; 3]
            || !(0.01..=1024.).contains(&vp[14])
            || [vp[12], vp[13], vp[15]].iter().any(|v| v.abs() > 262144.)
        {
            return None;
        }
        let row = |i: usize| -> [f64; 4] { std::array::from_fn(|j| vp[4 * j + i] as f64) };
        let [x, y, w] = [0, 1, 3].map(row);
        let scale2 = |[a, b, c, _]: [f64; 4]| a * a + b * b + c * c;
        if !(0.96..1.04).contains(&scale2(w))
            || [x, y]
                .iter()
                .any(|r| !(0.0025..1024.).contains(&scale2(*r)))
        {
            return None;
        }
        // Bound the two original rows separately, before any cancellation.
        // Both input and origin have abs < LIMIT, even for an unfused VS.
        let error = |[a, b, c, d]: [f64; 4]| {
            64. * f32::EPSILON as f64
                * ((a.abs() + b.abs() + c.abs()) * (2. * LIMIT) + d.abs() + 1.)
        };
        let ew = error(w);
        let sides = [(x, 1.), (x, -1.), (y, 1.), (y, -1.)].map(|(axis, sign)| Plane {
            n: std::array::from_fn(|j| w[j] + sign * axis[j]),
            c: w[3] + sign * axis[3] + ew + error(axis),
        });
        let behind_near = Plane {
            n: [-w[0], -w[1], -w[2]],
            c: vp[14] as f64 + 1. - w[3] + ew,
        };
        Some(Self {
            origin: std::array::from_fn(|i| origin[i] as f64),
            behind_near,
            sides,
            stats: Stats::default(),
        })
    }

    #[inline]
    fn outside(&self, b: &Block) -> bool {
        let p = std::array::from_fn(|j| b.center[j] as f64 - self.origin[j]);
        let h = b.half.map(f64::from);
        // Keep the entire run end when crossing or behind the near plane.
        self.behind_near.upper(p, h) < 0. && self.sides.iter().any(|a| a.upper(p, h) < 0.)
    }

    pub(super) fn trim(&mut self, blocks: &[Block], mut ix: Range<u32>) -> Range<u32> {
        let before = ix.len();
        self.stats.runs += 1;
        self.stats.input += before as u64;
        if blocks.is_empty() {
            self.stats.missing += 1;
            return ix;
        }
        if before < 384 || ix.start % 3 != 0 || ix.end % 3 != 0 {
            return ix;
        }
        if self.stats.runs > RUNS || self.stats.tested >= TESTS {
            self.stats.capped = true;
            return ix;
        }
        let mut l = blocks.partition_point(|b| b.ix.start < ix.start);
        let mut r = blocks.partition_point(|b| b.ix.end <= ix.end);
        for prefix in [true, false] {
            while l < r {
                let b = &blocks[if prefix { l } else { r - 1 }];
                let q = &b.ix;
                if q.is_empty()
                    || q.start % 3 != 0
                    || q.end % 3 != 0
                    || q.start < ix.start
                    || q.end > ix.end
                    || (if prefix {
                        q.start != ix.start
                    } else {
                        q.end != ix.end
                    })
                {
                    break;
                }
                if self.stats.tested >= TESTS {
                    self.stats.capped = true;
                    break;
                }
                self.stats.tested += 1;
                if !self.outside(b) {
                    if prefix {
                        l += 1;
                    }
                    break;
                }
                if prefix {
                    ix.start = q.end;
                    l += 1;
                } else {
                    ix.end = q.start;
                    r -= 1;
                }
            }
        }
        if before > ix.len() {
            self.stats.trimmed += 1;
            self.stats.skipped += u32::from(ix.is_empty());
            self.stats.removed += (before - ix.len()) as u64;
        }
        ix
    }
}

#[derive(Default)]
pub(super) struct Frame {
    pub planar: bool,
    pub eligible: bool,
    pub stats: Option<Stats>,
}

// A single record is emitted when this diagnostic route ends. Draw-time
// accounting uses fixed-size counters. Submission does not imply completion.
#[derive(Default, Debug)]
pub(super) struct Run {
    mode: &'static str,
    submitted: u64,
    temporal: u64,
    planar: u64,
    ineligible: u64,
    invalid_view: u64,
    resolve_fallback: u64,
    active: u64,
    changed: u64,
    capped: u64,
    missing: u64,
    tested: u64,
    runs: u64,
    input: u64,
    removed: u64,
    trimmed: u64,
    skipped: u64,
    // Nora at 0, live markers at 1..=4.
    by_marker: [[u64; 3]; 5],
}

impl Run {
    pub(super) fn new(args: &[String], live: bool, nora: bool, configured: bool) -> Option<Self> {
        let count = |name: &str| args.iter().filter(|s| s.as_str() == name).count();
        let value = |name: &str| {
            args.windows(2)
                .find(|a| a[0] == name)
                .map(|a| a[1].as_str())
        };
        if count("--j-ga3") == 0 {
            return None;
        }
        let ok = count("--j-ga3") == 1
            && count("--townleaf305") == 0
            && configured
            && count("--quality") <= 1
            && (count("--quality") == 0 || value("--quality") == Some("1"))
            && !args.iter().any(|s| {
                matches!(
                    s.as_str(),
                    "--rt-off"
                        | "--arc49"
                        | "--drone"
                        | "--map"
                        | "--verify"
                        | "--verify-tour"
                        | "--check-reflight"
                        | "--full-mirror"
                        | "--cold"
                        | "--period"
                        | "--j-leaf" | "--j-still"
                        | "--j-leaf-snap"
                        | "--helper305"
                        | "--town305"
                        | "--glass305"
                        | "--leaf305"
                        | "--leafpre305"
                        | "--j-aq"
                )
            });
        let mode = match (ok, live, nora) {
            (true, true, false) if count("--duo") == 0 && count("--j-live") == 1 => "live",
            (true, false, true)
                if count("--j-live") == 0
                    && count("--duo") == 1
                    && value("--duo") == Some("nora") =>
            {
                "nora"
            }
            _ => {
                eprintln!("SkyArc GA3 skip mode/configuration, requires j-live or Nora timing, Arc07 quality=1 RT T2");
                return None;
            }
        };
        Some(Self {
            mode,
            ..Self::default()
        })
    }

    pub(super) fn submit(&mut self, frame: Frame, temporal: bool, marker: u8) {
        self.submitted += 1;
        self.temporal += u64::from(temporal);
        self.planar += u64::from(frame.planar);
        if !frame.planar {
            return;
        }
        if !frame.eligible {
            self.ineligible += 1;
            return;
        }
        let Some(s) = frame.stats else {
            self.invalid_view += 1;
            return;
        };
        if !temporal {
            self.resolve_fallback += 1;
            return;
        }
        self.active += 1;
        self.changed += u64::from(s.removed != 0);
        self.capped += u64::from(s.capped);
        self.missing += s.missing as u64;
        self.tested += s.tested as u64;
        self.runs += s.runs as u64;
        self.input += s.input;
        self.removed += s.removed;
        self.trimmed += s.trimmed as u64;
        self.skipped += s.skipped as u64;
        if let Some(row) = self.by_marker.get_mut(marker as usize) {
            row[0] += 1;
            row[1] += s.input;
            row[2] += s.removed;
        }
    }

    pub(super) fn finish<'a>(self, reason: &str, pages: impl Iterator<Item = &'a Page>) {
        let (mut n, mut blocks, mut bytes, mut us) = (0, 0, 0, 0);
        for page in pages {
            n += usize::from(!page.blocks.is_empty());
            blocks += page.blocks.len();
            bytes += page.blocks.capacity() * std::mem::size_of::<Block>();
            us += page.build_us;
        }
        eprintln!(
            concat!(
            "SkyArc GA3 mode={} reason={} pages={} blocks={} bytes={} build_us={} ",
            "submitted={} temporal={} planar={} ineligible={} invalid_view={} resolve_fallback={} ",
            "active={} changed={} capped={} missing={} tested={} runs={} input={} removed={} ",
            "trimmed={} skipped={} marker_active_input_removed={:?}"),
            self.mode,
            reason,
            n,
            blocks,
            bytes,
            us,
            self.submitted,
            self.temporal,
            self.planar,
            self.ineligible,
            self.invalid_view,
            self.resolve_fallback,
            self.active,
            self.changed,
            self.capped,
            self.missing,
            self.tested,
            self.runs,
            self.input,
            self.removed,
            self.trimmed,
            self.skipped,
            self.by_marker
        );
    }
}
