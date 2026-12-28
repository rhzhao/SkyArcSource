//! O5: tall-tree sunlight kept in a fixed light-space torus. Lab only.
//!
//! Every tree of 4 m or more has a shadow card that is independent of the
//! camera. Keep those cards in `still`, addressed by absolute light-space
//! metres modulo 3072, and render only newly exposed strips and the bounds of
//! changed tiles. The original map is then resolved from it with the original
//! 12 m centre, and shrubs below 4 m are drawn on top by the original PSO.
//! Receivers, the LeafKey and T2 events never see a difference in layout.
use std::sync::atomic::{AtomicU64, Ordering};

/// Texels, and metres, along one side of both maps.
pub(super) const SIDE: i32 = 3072;
const HALF: i32 = SIDE / 2;
pub(super) const TALL: f32 = 4.;
/// Original projection: anything farther sunward than this is clipped there.
const NEAR: f32 = 2048.;
/// A tile returns to the torus only this far inside the clip plane, so the
/// 12 m sun-axis steps cannot toggle it.
const RETURN: f32 = 192.;
/// Work cap, not a measured crossover. Both paths preserve all casters.
const FULL_SHARE: f32 = 0.6;

// AL5. One named experiment only. Parse pairs rather than accepting
// unconsumed options as labels, even if a neighbouring lab also rejects them.
fn requested(args: &[String], live: bool, nora: bool, configured: bool) -> bool {
    if !configured || live == nora {
        return false;
    }
    let count = |k: &str| args.iter().filter(|v| v.as_str() == k).count();
    // LS and the matching S clock/camera control share the complete grammar.
    // Lone S diagnostics keep their existing stage-probe support.
    if count("--townleaf305") != 0 || count("--j-clock") != 0 || count("--j-track") != 0 {
        return live == (count("--j-live") == 1)
            && super::j_al7::route(args).is_some_and(super::j_al7::Arm::still);
    }
    let label = |s: &str| {
        !s.is_empty()
            && s.len() <= 48
            && !s.starts_with('-')
            && s.bytes()
                .all(|c| c.is_ascii_alphanumeric() || c == b'-' || (live && c == b'_'))
    };
    let mut it = args.iter().map(String::as_str).peekable();
    if it.peek().is_some_and(|v| !v.starts_with('-')) {
        it.next();
    }
    while let Some(k) = it.next() {
        if count(k) != 1 {
            return false;
        }
        let correct = match k {
            "--fly" | "--j-stick" | "--j-stages" => live,
            "--j-stages-sim" => live && count("--j-stages") == 1,
            "--scene-display-link" => true,
            "--j-live" => live && it.next().is_some_and(label),
            "--duo" => nora && it.next() == Some("nora"),
            "--run" => nora && it.next().is_some_and(label),
            "--quality" => it.next() == Some("1"),
            "--only-period" => it.next() == Some("0"),
            "--j-still" => it.next() == Some("strips"),
            _ => false,
        };
        if !correct {
            return false;
        }
    }
    count("--j-still") == 1
        && count("--only-period") == 1
        && if live {
            count("--fly") == 1 && count("--j-live") == 1
        } else {
            count("--duo") == 1
        }
}
static SELECTED: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
static STOPPED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
pub(super) fn init(args: &[String], live: bool, nora: bool, configured: bool) {
    let asked = args.iter().any(|a| a == "--j-still");
    SELECTED.get_or_init(|| asked && requested(args, live, nora, configured));
    if asked {
        eprintln!("SkyArc j-still strips enabled={}", enabled());
    }
}
pub(super) fn enabled() -> bool {
    SELECTED.get().copied() == Some(true) && !STOPPED.load(Ordering::Acquire)
}
pub(super) fn stop() {
    STOPPED.store(true, Ordering::Release);
}

/// Half-open rectangle of absolute light-space texels: right, then minus up.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct Rect {
    pub lo: [i32; 2],
    pub hi: [i32; 2],
}
impl Rect {
    pub(super) fn area(self) -> i64 {
        i64::from((self.hi[0] - self.lo[0]).max(0)) * i64::from((self.hi[1] - self.lo[1]).max(0))
    }
    pub(super) fn meet(self, o: Self) -> Option<Self> {
        let r = Self {
            lo: [self.lo[0].max(o.lo[0]), self.lo[1].max(o.lo[1])],
            hi: [self.hi[0].min(o.hi[0]), self.hi[1].min(o.hi[1])],
        };
        (r.lo[0] < r.hi[0] && r.lo[1] < r.hi[1]).then_some(r)
    }
    fn join(self, o: Self) -> Self {
        Self {
            lo: [self.lo[0].min(o.lo[0]), self.lo[1].min(o.lo[1])],
            hi: [self.hi[0].max(o.hi[0]), self.hi[1].max(o.hi[1])],
        }
    }
    /// Physical texel of this window's first texel. The resolve adds the pixel
    /// position and wraps once.
    pub(super) fn torus(self) -> [u32; 2] {
        self.lo.map(|a| a.rem_euclid(SIDE) as u32)
    }
    /// Pieces that lie on a single 3072 m page of the torus.
    pub(super) fn pieces(self) -> impl Iterator<Item = Piece> {
        let span = |k: usize| self.lo[k].div_euclid(SIDE)..=(self.hi[k] - 1).div_euclid(SIDE);
        let (xs, ys) = (span(0), span(1));
        ys.flat_map(move |y| xs.clone().map(move |x| (x, y)))
            .filter_map(move |(x, y)| {
                let lo = [x * SIDE, y * SIDE];
                let page = Self {
                    lo,
                    hi: [lo[0] + SIDE, lo[1] + SIDE],
                };
                self.meet(page).map(|at| Piece { at, page: lo })
            })
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct Piece {
    pub at: Rect,
    pub page: [i32; 2],
}
impl Piece {
    pub(super) fn scissor(self) -> [u64; 4] {
        [
            (self.at.lo[0] - self.page[0]) as u64,
            (self.at.lo[1] - self.page[1]) as u64,
            (self.at.hi[0] - self.at.lo[0]) as u64,
            (self.at.hi[1] - self.at.lo[1]) as u64,
        ]
    }
    /// Shader origin: the page centre, a function of the world alone.
    pub(super) fn origin(self) -> [f32; 2] {
        [(self.page[0] + HALF) as f32, (self.page[1] + HALF) as f32]
    }
}

/// Bounds of the tall cards in one immutable instance tail.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub(super) enum Tall {
    /// No metadata, or a record outside the proven range. Drawn directly.
    #[default]
    Unknown,
    Direct(u64),
    Low(u64),
    /// `count` leading instances are tall. `top` bounds their sun-axis reach.
    Cards {
        rect: Rect,
        top: f32,
        count: u32,
        generation: u64,
    },
    Empty,
}
static NEXT: AtomicU64 = AtomicU64::new(1);
/// The same f32 basis as frame::leaf_center and leaf_space.
fn basis(sun: [f32; 3]) -> [[f32; 3]; 2] {
    let n = (sun[2] * sun[2] + sun[0] * sun[0]).sqrt();
    // cross(sun, +Y), normalized. Then cross(right, sun).
    let r = [-sun[2] / n, 0., sun[0] / n];
    let u = [
        r[1] * sun[2] - r[2] * sun[1],
        r[2] * sun[0] - r[0] * sun[2],
        r[0] * sun[1] - r[1] * sun[0],
    ];
    [r, u]
}
fn dot(a: [f32; 3], b: [f32; 3]) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
impl Tall {
    /// `stems`: root, (height, radius, _) in instance order. `split` is the
    /// end of the leading tall range written by grove::decorate.
    pub(super) fn scan(
        sun: [f32; 3],
        split: usize,
        stems: impl Iterator<Item = ([f32; 3], [f32; 3])>,
    ) -> Self {
        if !((0.99999..=1.00001).contains(&dot(sun, sun)) && (0.1..0.95).contains(&sun[1])) {
            return Self::unsupported();
        }
        let [right, up] = basis(sun);
        let (mut lo, mut hi, mut top) = (
            [f32::INFINITY; 2],
            [f32::NEG_INFINITY; 2],
            f32::NEG_INFINITY,
        );
        let mut n = 0;
        for (i, (p, [h, r, _])) in stems.enumerate() {
            n = i + 1;
            // The partition is load-bearing: a shrub left in the tall range
            // would ignore the moving hub, a tall tree after it would vanish.
            if !p.iter().all(|v| v.abs() <= 32768.)
                || !(0.05..=48.).contains(&h)
                || !(0. ..=48.).contains(&r)
                || (h >= TALL) != (i < split)
            {
                return Self::unsupported();
            }
            if i >= split {
                continue;
            }
            // Side card: +-r along right, 0..h up. Plan card: any yaw of a
            // square of half side r, at .625 h. |up.xz| = sun.y, up.y >= 0.
            let q = r * std::f32::consts::SQRT_2;
            let (x, y) = (dot(right, p), dot(up, p));
            let slope = (up[0] * up[0] + up[2] * up[2]).sqrt();
            let drop = q * slope;
            let v = [-(y + h * up[1].max(0.)) - drop, -y + drop];
            lo = [lo[0].min(x - q), lo[1].min(v[0])];
            hi = [hi[0].max(x + q), hi[1].max(v[1])];
            // A component bound on p alone does not bound dot(sun,p).
            // Keep the whole primitive away from both fixed depth limits.
            let along = dot(sun, p);
            if along - q <= -32766. || along + h + q >= 32766. {
                return Self::unsupported();
            }
            top = top.max(along + h + q);
        }
        if split > n {
            return Self::unsupported();
        }
        if split == 0 {
            return if n == 0 {
                Self::Empty
            } else {
                Self::Low(NEXT.fetch_add(1, Ordering::Relaxed))
            };
        }
        // Two whole texels cover pixel centres, subpixel snapping and f32.
        Self::Cards {
            rect: Rect {
                lo: lo.map(|a| a.floor() as i32 - 2),
                hi: hi.map(|a| a.ceil() as i32 + 2),
            },
            top: top + 1.,
            count: split as u32,
            generation: NEXT.fetch_add(1, Ordering::Relaxed),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Member {
    pub id: usize,
    pub rect: Rect,
    pub top: f32,
    pub generation: u64,
}
pub(super) fn window(center: [f32; 4]) -> Option<Rect> {
    if center[3] != 0.
        || !center[..3]
            .iter()
            .all(|a| a.abs() <= 65536. && a % 12. == 0.)
    {
        return None;
    }
    let whole = |a: f32| (a.abs() <= 65536. && a.fract() == 0.).then_some(a as i32);
    let (x, y) = (whole(center[0])?, whole(-center[1])?);
    Some(Rect {
        lo: [x - HALF, y - HALF],
        hi: [x + HALF, y + HALF],
    })
}
#[derive(Debug, PartialEq)]
pub(super) struct Work {
    pub window: Rect,
    /// Clear the whole attachment first. `rects` is then the full window.
    pub full: bool,
    pub rects: Vec<Rect>,
    /// Sorted ids drawn whole by the original PSO after the resolve. Some of
    /// their crowns may cross the original near plane, which must clip them.
    pub direct: Vec<usize>,
}
#[derive(Default)]
pub(super) struct Cache {
    state: Option<(Rect, Vec<Member>)>,
    spare: Vec<Member>,
    dirty: Vec<Rect>,
    near: Vec<usize>,
}
impl Cache {
    pub(super) fn invalidate(&mut self) {
        self.state = None;
    }
    /// `members` are exactly the drawn casters of this frame's LeafKey with
    /// tall cards. None (a centre off the metre lattice) leaves the torus
    /// describing its old inputs, so a later frame still diffs correctly.
    pub(super) fn plan(&mut self, center: [f32; 4], mut members: Vec<Member>) -> Option<Work> {
        let window = window(center).filter(|_| center[2].is_finite())?;
        members.sort_unstable_by_key(|m| m.id);
        let mut direct = std::mem::take(&mut self.near);
        direct.clear();
        members.retain(|m| {
            let was = self
                .members()
                .binary_search_by_key(&m.id, |a| a.id)
                .is_ok_and(|i| self.members()[i].generation == m.generation);
            let keep = m.top <= center[2] + NEAR - if was { 0. } else { RETURN };
            if !keep && m.rect.meet(window).is_some() {
                direct.push(m.id);
            }
            keep
        });
        let mut dirty = std::mem::take(&mut self.dirty);
        dirty.clear();
        let full = match &self.state {
            None => true,
            Some((old, was)) => match old.meet(window) {
                None => true,
                Some(kept) => {
                    // At most one strip per moving axis, without overlap.
                    for (lo, hi) in [(window.lo[0], kept.lo[0]), (kept.hi[0], window.hi[0])] {
                        if lo < hi {
                            dirty.push(Rect {
                                lo: [lo, window.lo[1]],
                                hi: [hi, window.hi[1]],
                            });
                        }
                    }
                    for (lo, hi) in [(window.lo[1], kept.lo[1]), (kept.hi[1], window.hi[1])] {
                        if lo < hi {
                            dirty.push(Rect {
                                lo: [kept.lo[0], lo],
                                hi: [kept.hi[0], hi],
                            });
                        }
                    }
                    changed(was, &members, |r| dirty.extend(r.meet(kept)));
                    // Bound pairwise CPU merging on cuts that changed many pages.
                    dirty.len() > 24 || {
                        merge(&mut dirty);
                        !disjoint(&mut dirty)
                            || dirty.iter().map(|r| r.area()).sum::<i64>() as f32
                                > FULL_SHARE * window.area() as f32
                    }
                }
            },
        };
        if full {
            dirty.clear();
            dirty.push(window);
        }
        self.spare = self.state.replace((window, members)).map_or_else(Vec::new, |(_, v)| v);
        Some(Work {
            window,
            full,
            rects: dirty,
            direct,
        })
    }
    pub(super) fn members(&self) -> &[Member] {
        self.state.as_ref().map_or(&[], |s| &s.1)
    }
}
/// Old bounds of everything removed, new bounds of everything added, and both
/// for a page that was republished under the same tile id.
fn changed(old: &[Member], new: &[Member], mut emit: impl FnMut(Rect)) {
    let (mut i, mut j) = (0, 0);
    while i < old.len() || j < new.len() {
        match (old.get(i), new.get(j)) {
            (Some(a), Some(b)) if a.id == b.id => {
                if a != b {
                    emit(a.rect);
                    emit(b.rect);
                }
                i += 1;
                j += 1;
            }
            (Some(a), b) if b.is_none_or(|b| a.id < b.id) => {
                emit(a.rect);
                i += 1;
            }
            (_, Some(b)) => {
                emit(b.rect);
                j += 1;
            }
            _ => unreachable!(),
        }
    }
}
/// Join rectangles whose union costs no more than drawing both.
fn merge(rects: &mut Vec<Rect>) {
    'again: loop {
        for i in 0..rects.len() {
            for j in i + 1..rects.len() {
                let both = rects[i].join(rects[j]);
                if both.area() <= rects[i].area() + rects[j].area() {
                    rects[i] = both;
                    rects.swap_remove(j);
                    continue 'again;
                }
            }
        }
        return;
    }
}

// Remove overlap without extending coverage. For every earlier rectangle
// i, replace a later rectangle B by the four disjoint sides of B minus i.
// Already-processed sides stay disjoint from every replacement. On a complex
// cut, bound this work and let the caller replace the result by a full draw.
fn disjoint(rects: &mut Vec<Rect>) -> bool {
    let mut i = 0;
    while i < rects.len() {
        let mut j = i + 1;
        while j < rects.len() {
            let b = rects[j];
            let Some(c) = rects[i].meet(b) else { j += 1; continue; };
            rects.swap_remove(j);
            for (lo, hi) in [
                (b.lo, [c.lo[0], b.hi[1]]),
                ([c.hi[0], b.lo[1]], b.hi),
                ([c.lo[0], b.lo[1]], [c.hi[0], c.lo[1]]),
                ([c.lo[0], c.hi[1]], [c.hi[0], b.hi[1]]),
            ] {
                if lo[0] < hi[0] && lo[1] < hi[1] {
                    rects.push(Rect { lo, hi });
                }
            }
            if rects.len() > 24 { return false; }
        }
        i += 1;
    }
    true
}

// Even low-only and uncertified pages are tracked: neither is in the
// torus, but both contribute to the resolved LeafKey.
impl Tall {
    pub(super) fn unsupported() -> Self {
        Self::Direct(NEXT.fetch_add(1, Ordering::Relaxed))
    }
    pub(super) fn serial(self) -> u64 {
        match self {
            Self::Unknown => u64::MAX,
            Self::Empty => 0,
            Self::Direct(g) | Self::Low(g) | Self::Cards { generation: g, .. } => g,
        }
    }
}

macro_rules! counters {
    ($($name:ident),+ $(,)?) => {
        #[derive(Default,Debug,Clone,Copy)]
        struct Counts {$( $name:u64, )+}
        impl Counts {fn add(&mut self,frame:Self){$( self.$name+=frame.$name; )+}}
    }
}
counters!(
    frames,
    temporal,
    eligible,
    raw,
    reload,
    light,
    restore,
    hit,
    original,
    full,
    partial,
    resolve_only,
    near,
    unknown,
    pieces,
    clear_only,
    plan_ns,
    strips_ns,
    draws
);
pub(super) struct Decision {
    pub redraw: bool,
    pub strong: bool,
    pub work: Option<Work>,
}
pub(super) struct Planner {
    cache: Cache,
    bypass: Vec<usize>,
    last_light: Option<[f32; 4]>,
    serial: Vec<(u64, u64)>,
    epoch: u64,
    resolved: bool,
    pending: Option<Counts>,
    totals: Counts,
    markers: [Counts; 7],
    warm: u64,
    invalidated: u64,
    dropped: u64,
}
impl Planner {
    pub(super) fn new(tiles: usize) -> Self {
        Self {
            cache: Cache::default(),
            bypass: Vec::new(),
            last_light: None,
            serial: vec![(0, 0); tiles],
            epoch: 0,
            resolved: false,
            pending: None,
            totals: Counts::default(),
            markers: [Counts::default(); 7],
            warm: 0,
            invalidated: 0,
            dropped: 0,
        }
    }
    pub(super) fn invalidate(&mut self) {
        self.cache.invalidate();
        self.resolved = false;
        self.last_light = None;
        self.serial.fill((0, 0));
        self.epoch = 0;
        self.invalidated += 1;
        self.dropped += u64::from(self.pending.take().is_some());
    }
    pub(super) fn submit(&mut self, marker: Option<u8>, temporal: bool) {
        let Some(mut c) = self.pending.take() else {
            return;
        };
        c.temporal = u64::from(temporal);
        let bucket = match marker {
            Some(i @ 0..=4) => i as usize,
            Some(i) if i & 0x80 != 0 => 5,
            _ => 6,
        };
        self.totals.add(c);
        self.markers[bucket].add(c);
    }
    // Copied before commit. Only the writer of a committed frame may emit it.
    pub(super) fn receipt(&self, r: &mut super::j_al7::Receipt) {
        let Some(c) = self.pending else { r.valid = false; return; };
        r.ready = c.eligible == 1;
        r.restore = c.restore == 1;
        r.private = self.resolved;
        r.invalidated = self.invalidated;
        r.dropped = self.dropped;
        r.clear_only = c.clear_only == 1;
        r.valid &= c.raw == u64::from(r.raw) && c.light == u64::from(r.light)
            && c.reload == u64::from(r.reloaded > 0)
            && c.hit == u64::from(r.path == 1)
            && c.original + c.full + c.partial + c.resolve_only + c.hit == 1;
        if c.full == 1 { r.path = 3; }
        if c.partial == 1 { r.path = 4; }
        if c.resolve_only == 1 { r.path = 5; }
        r.valid &= (r.path < 3 || r.private) && (r.ready || !r.private);
    }
    pub(super) fn report(&self) {
        eprintln!(
            "SkyArc j-still strips commit {:?} warm={} invalidated={} dropped={}",
            self.totals, self.warm, self.invalidated, self.dropped
        );
        for (name, c) in ["nora", "1", "2", "3", "4", "refresh", "unmarked"]
            .into_iter()
            .zip(&self.markers)
        {
            if c.frames != 0 {
                eprintln!("SkyArc j-still marker={} {:?}", name, c);
            }
        }
    }
    pub(super) fn members(&self) -> &[Member] {
        self.cache.members()
    }
    pub(super) fn recycle(&mut self, work: Work) {
        self.cache.dirty = work.rects;
        self.cache.near = work.direct;
    }
    pub(super) fn encoded(&mut self, pieces: u64, draws: u64, strips_ns: u64) {
        if let Some(c) = self.pending.as_mut() {
            c.pieces += pieces;
            c.clear_only += u64::from(draws == 0);
            c.strips_ns += strips_ns;
            c.draws += draws;
        }
    }
    // Each invocation sees the same page objects the encoder will bind.
    // The only persistent per-page stamp belongs to the most recent key.
    pub(super) fn begin(
        &mut self,
        measured: bool,
        eligible: bool,
        raw_changed: bool,
        light: [f32; 4],
        center: [f32; 4],
        pages: impl Iterator<Item = (usize, Tall)>,
        streets: impl Iterator<Item = (usize, Tall)>,
    ) -> Decision {
        let started = std::time::Instant::now();
        if self.pending.is_some() || self.epoch == u64::MAX {
            self.invalidate();
        }
        let old = self.last_light.replace(light);
        let changed = old.is_some_and(|s| s != light);
        let eligible = measured && eligible && window(center).is_some();
        let restore = self.resolved && !eligible;
        let mut c = Counts {
            frames: 1,
            eligible: u64::from(eligible),
            raw: u64::from(raw_changed),
            light: u64::from(changed),
            restore: u64::from(restore),
            ..Default::default()
        };
        let mut reload = false;
        let mut members = std::mem::take(&mut self.cache.spare);
        let mut direct = std::mem::take(&mut self.bypass);
        members.clear();
        direct.clear();
        let mut collect = |id, tall| match tall {
            Tall::Cards {
                rect,
                top,
                generation,
                ..
            } => members.push(Member {
                id,
                rect,
                top,
                generation,
            }),
            Tall::Direct(_) | Tall::Unknown => direct.push(id),
            Tall::Empty | Tall::Low(_) => {}
        };
        let epoch = self.epoch;
        self.epoch += 1;
        for (id, tall) in pages {
            let entry = &mut self.serial[id];
            reload |= epoch != 0 && entry.0 == epoch && entry.1 != tall.serial();
            *entry = (self.epoch, tall.serial());
            if eligible {
                collect(id, tall);
            }
        }
        c.reload = u64::from(reload);
        let strong = changed || reload;
        let redraw = raw_changed || old.is_none() || strong || restore;
        let work = if redraw && eligible {
            for (id, group) in streets {
                collect(id, group);
            }
            self.cache.plan(center, members).map(|mut w| {
                c.near = w.direct.len() as u64;
                c.unknown = direct.len() as u64;
                w.direct.append(&mut direct);
                w.direct.sort_unstable();
                if w.full {
                    c.full = 1;
                } else if w.rects.is_empty() {
                    c.resolve_only = 1;
                } else {
                    c.partial = 1;
                }
                w
            })
        } else {
            self.cache.spare = members;
            None
        };
        self.bypass = direct;
        if redraw {
            self.resolved = work.is_some();
            if !self.resolved {
                self.cache.invalidate();
                c.original = 1;
            }
        } else {
            c.hit = 1;
        }
        if measured {
            c.plan_ns = started.elapsed().as_nanos() as u64;
            self.pending = Some(c);
        } else {
            self.warm += 1;
        }
        Decision {
            redraw,
            strong,
            work,
        }
    }
}
