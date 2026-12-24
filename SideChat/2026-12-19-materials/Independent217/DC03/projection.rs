//! DC03. Standalone planning sketch, no renderer imports, no entry point.
//! Coordinates [x,y,z], y up. Bounds enclose actual shader inputs, not just
//! authored positions. f64 only for CPU metadata. Render math stays FP32.
//! Uses stable f64::next_up/down (Rust 1.86+). No fast math or FTZ here.

#[derive(Clone, Copy, Debug)]
pub struct Span(pub f64, pub f64);

impl Span {
    fn valid(self) -> bool {
        self.0.is_finite() && self.1.is_finite() && self.0 <= self.1
    }
    fn padded(self, r: f64) -> Option<Self> {
        if !self.valid() || !r.is_finite() || r < 0.0 { return None; }
        let s = Self((self.0 - r).next_down(), (self.1 + r).next_up());
        s.valid().then_some(s)
    }
    fn overlaps(self, other: Self) -> bool {
        self.0 <= other.1 && other.0 <= self.1
    }
}

pub type Bounds = [Span; 3];
pub type Rect = [Span; 2];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Gate { Off, Direct, Inconsistent }

// Host and shader must agree for this direct-sun path. Never silently
// turn a malformed active sun into night. Verify period gates separately.
pub fn gate(s: [f32; 3], gain: f32, host_direct: bool) -> Gate {
    if !gain.is_finite() || gain < 0.0 || !s.iter().all(|x| x.is_finite()) {
        return Gate::Inconsistent;
    }
    if gain == 0.0 && !host_direct { return Gate::Off; }
    let n = s.iter().map(|&x| f64::from(x).powi(2)).sum::<f64>();
    if host_direct && gain > 0.0 && s[1] > 0.0 &&
        (n - 1.0).abs() <= 8.0 * f64::from(f32::EPSILON) {
        Gate::Direct
    } else {
        Gate::Inconsistent
    }
}

// One certified swept segment. Split trajectories to reduce false positives.
// Direction intervals enclose all active directions (including shader error).
// For direct centre rays y may touch zero as a limit. For a bundle with
// negative y components use a separate signed-direction contract or All.
#[derive(Clone, Copy, Debug)]
pub struct Sweep {
    pub caster: Bounds,
    pub sun: Bounds,
    pub pad: [f64; 3], // combined spatial support, origin shifts and numeric error
    pub max_t: Option<f64>, // None means unbounded, not an eye-distance cap
}

#[derive(Clone, Copy, Debug)]
pub struct Block {
    pub id: u64,
    pub origins: Bounds, // old/new/swept set of possible receiver query origins
    pub receiver_changed: bool,
}

#[derive(Debug, PartialEq)]
pub enum Dirty {
    All, // invalidate entire effect, including nonresident entries
    Ids(Vec<u64>),
}

#[derive(Debug, PartialEq)]
pub enum Action {
    HoldSnapshot,     // inconsistent data, reject pending jobs
    Dormant,          // direct consumer disabled, retain edit log
    Retire,           // remove direct contribution, drain existing readers
    RebuildAll,       // discard previous direct validity
    CheckBlocks,      // only for unchanged projection/query semantics
}

// For one direct effect. Call on every segment, including intervening
// sunrise/sunset. Radiance and indirect effects have separate keys.
pub fn transition(old: Gate, new: Gate, crossed_off: bool,
                  same_query: bool) -> Action {
    use self::Gate::*;
    match (old, new) {
        (Inconsistent, _) | (_, Inconsistent) => Action::HoldSnapshot,
        (Direct, Off) => Action::Retire,
        (Off, Off) if !crossed_off => Action::Dormant,
        (Off, Off) => Action::Retire,
        (Direct, Direct) if same_query && !crossed_off => Action::CheckBlocks,
        _ => Action::RebuildAll,
    }
}

// Only for the active centre ray. omega encloses angular speed (rad/s)
// throughout this entire segment, dt bounds distance from the sample in
// seconds. residual includes errors of BOTH the sample and the trajectory.
// Split at discontinuities and gate transitions before calling this.
pub fn active_arc(sample: [f32; 3], omega: f64, dt: f64,
                  residual: [f64; 3]) -> Option<Bounds> {
    if gate(sample, 1.0, true) != Gate::Direct ||
       ![omega, dt].iter().chain(residual.iter()).all(|&x| x.is_finite() && x >= 0.0) {
        return None;
    }
    let travel = (omega * dt).next_up().min(2.0);
    let mut axes = [Span(0.0, 0.0); 3];
    for k in 0..3 {
        let v = f64::from(sample[k]);
        axes[k] = Span(v, v).padded((travel + residual[k]).next_up())?;
    }
    axes[1].0 = axes[1].0.max(0.0);
    Some(axes)
}

// Intersect [lo,hi] with a*t <= b. b is an upper enclosure. Division
// by a negative coefficient yields a LOWER bound. Keep equality.
fn constrain(t: &mut Span, a: f64, b: f64) -> Option<bool> {
    if !a.is_finite() || !b.is_finite() { return None; }
    if a == 0.0 { return Some(b >= 0.0); } // includes -0.0
    let q = b / a;
    if !q.is_finite() { return None; }
    if a > 0.0 {
        t.1 = t.1.min(q.next_up());
    } else {
        t.0 = t.0.max(q.next_down());
    }
    Some(t.0 <= t.1)
}

impl Sweep {
    fn valid(&self) -> bool {
        self.sun.iter().all(|s| s.valid()) && self.sun[1].0 >= 0.0 &&
            self.sun[1].1 > 0.0 &&
            self.max_t.map_or(true, |m| m.is_finite() && m >= 0.0) &&
            (0..3).all(|i| self.caster[i].padded(self.pad[i]).is_some())
    }

    // For every axis require t*s.lo <= C.hi-R.lo and
    // -t*s.hi <= R.hi-C.lo at the SAME t. Never normalize an interval.
    fn touches(&self, receiver: Bounds) -> Option<bool> {
        let mut t = Span(0.0, self.max_t.unwrap_or(f64::INFINITY));
        for k in [1, 0, 2] {
            let c = self.caster[k].padded(self.pad[k])?;
            let r = receiver[k];
            let s = self.sun[k];
            if !constrain(&mut t, s.0, (c.1 - r.0).next_up())? ||
               !constrain(&mut t, -s.1, (r.1 - c.0).next_up())? {
                return Some(false);
            }
        }
        Some(true)
    }
}

// Per light, per query family. A negative result ONLY proves disjointness
// from the supplied sweeps. For a changed sun supply ALL possible casters
// with the old, new and intermediate directions. This is not a color key.
pub fn ray_blocks(blocks: &[Block], sweeps: &[Sweep], complete: bool) -> Dirty {
    if !complete || !sweeps.iter().all(Sweep::valid) { return Dirty::All; }
    let mut ids = Vec::new();
    for b in blocks {
        if !b.origins.iter().all(|r| r.valid()) { return Dirty::All; }
        let mut hit = b.receiver_changed;
        for s in sweeps {
            if hit { break; }
            match s.touches(b.origins) {
                Some(v) => hit = v,
                None => return Dirty::All,
            }
        }
        if hit { ids.push(b.id); }
    }
    ids.sort_unstable();
    ids.dedup();
    Dirty::Ids(ids)
}

// Absolute upper bounds for the two sin calls (include implementation
// error), |climate.x|, height, radius and residual vertex error are inputs.
// Conservative 2*r covers BOTH rotated top corners and lateral boughs
// subject to the residual budget. This bounds card vertices, NOT tree_fs
// ellipsoid points, and NOT arbitrary branch physics.
pub fn card_hull(roots: Bounds, h: f64, radius: f64, climate_abs: f64,
                 sin_abs: f64, wind: bool, error: [f64; 3]) -> Option<Bounds> {
    if !roots.iter().all(|v| v.valid()) ||
       ![h, radius, climate_abs, sin_abs].iter().all(|&x| x.is_finite() && x >= 0.0) ||
       !error.iter().all(|&x| x.is_finite() && x >= 0.0) { return None; }
    let mul = |a: f64, b: f64| (a * b).next_up();
    let add = |a: f64, b: f64| (a + b).next_up();
    // Match constants as promoted FP32. Budget GPU intermediate rounding
    // separately via error, including any tip > 1 due to rounded arithmetic.
    let f = |v: f32| f64::from(v);
    let bend = if wind {
        let w = mul(add(sin_abs, mul(f(0.37), sin_abs)),
                    add(1.0, mul(climate_abs, f(0.66))));
        mul(w, f(0.28).min(mul(h, f(0.023))))
    } else { 0.0 };
    let dz = mul(bend, add(f(0.23), mul(f(0.11), sin_abs)));
    let extent = mul(2.0, radius);
    Some([
        roots[0].padded(add(add(extent, bend), error[0]))?,
        Span(roots[1].0, add(roots[1].1, h)).padded(error[1])?,
        roots[2].padded(add(add(extent, dz), error[2]))?,
    ])
}

// Independent raster dependency path. Input rectangles are certified
// CONTINUOUS texel edge coordinates, y already flipped. Read rectangles
// include comparison filter support and address-mode mapping. A page
// includes its closed border. Supply old/new/swept clips, not screen UVs.
#[derive(Clone, Copy, Debug)]
pub struct Footprint {
    pub id: u64,
    pub rect: Rect,
}

#[derive(Clone, Copy)]
pub struct LeafGrid {
    // Enclose actual shader right/up axes, including normalization error.
    pub axes: [Bounds; 2],
    pub center_xy: [f32; 2],
    // Total residual in texels after projection, viewport, rounding, etc.
    pub error: [f64; 2],
}

#[derive(Clone, Copy)]
pub enum Support {
    Write { raster: f64 },
    Read { comparison: f64 },
}

// 1536^2 leafDepth only. Include off-map writes at the edge as harmless
// false positives. Never intersect a read with the viewport before clamping.
// None = unknown -> All. Do NOT filter_map unknown inputs away.
pub fn leaf_rect(g: LeafGrid, world: Bounds, support: Support) -> Option<Rect> {
    let (read, halo) = match support {
        Support::Read { comparison } => (true, comparison),
        Support::Write { raster } => (false, raster),
    };
    if !halo.is_finite() || halo < 0.0 || (read && halo < 1.0) ||
       !g.error.iter().all(|&x| x.is_finite() && x >= 0.0) ||
       !world.iter().all(|s| s.valid()) { return None; }
    let mut result = [Span(0.0, 0.0); 2];
    for j in 0..2 {
        let mut v = Span(0.0, 0.0);
        for k in 0..3 {
            let a = g.axes[j][k];
            let b = world[k];
            if !a.valid() { return None; }
            let p = [a.0*b.0, a.0*b.1, a.1*b.0, a.1*b.1];
            if !p.iter().all(|x| x.is_finite()) { return None; }
            let lo = p.iter().copied().fold(f64::INFINITY, f64::min).next_down();
            let hi = p.iter().copied().fold(f64::NEG_INFINITY, f64::max).next_up();
            v = Span((v.0 + lo).next_down(), (v.1 + hi).next_up());
            if !v.valid() { return None; }
        }
        let c = f64::from(g.center_xy[j]);
        v = Span((v.0 - c).next_down(), (v.1 - c).next_up());
        if j == 1 { v = Span(-v.1, -v.0); }
        v = Span((768.0 + v.0).next_down(), (768.0 + v.1).next_up())
            .padded(g.error[j])?;
        if read {
            v = Span(v.0.clamp(0.5, 1535.5), v.1.clamp(0.5, 1535.5));
        }
        v = v.padded(halo)?;
        result[j] = Span(v.0.clamp(0.0, 1536.0), v.1.clamp(0.0, 1536.0));
    }
    Some(result)
}

pub fn raster_dependents(targets: &[Footprint], writes: &[Rect],
                         same_grid_and_complete: bool) -> Dirty {
    if !same_grid_and_complete ||
        writes.iter().any(|r| !r.iter().all(|s| s.valid())) ||
        targets.iter().any(|t| !t.rect.iter().all(|s| s.valid())) {
        return Dirty::All;
    }
    let mut ids = Vec::new();
    for f in targets {
        if writes.iter().any(|r| (0..2).all(|i| r[i].overlaps(f.rect[i]))) {
            ids.push(f.id);
        }
    }
    ids.sort_unstable();
    ids.dedup();
    Dirty::Ids(ids)
}

// Scheduler serializes publication with edits at a frame boundary.
// A key is an exact ordered dependency tuple, never just a hash or tile ID.
// Instance generation avoids ABA after eviction, deletion or undo.
#[derive(Debug, Eq, PartialEq)]
pub struct Ticket {
    pub snapshot: u128,
    pub slot_generation: u128,
    pub object: u64,
    pub effect: u64,
    pub light: u64,
    pub block: u64,
    pub key: Vec<u64>,
}

pub fn may_stage(done: &Ticket, wanted: &Ticket, verified: bool) -> bool {
    verified && done == wanted
}
