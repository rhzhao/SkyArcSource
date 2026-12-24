//! 07/S6. One owner per sun/profile. Only the frame owner mutates Tracker.
//! Workers read a Plan, rebuild complete columns from the final city AS stream,
//! and upload privately. A ticket is not permission to modify a live buffer.
use super::layout::{self, DirBuf, Footprint, Rect, View, PAGE_SIDE};
use super::light07::{guard_build, DOMAIN, ORIGIN_LIFT, PAD};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Resource {
    pub id: u64,
    pub version: u64,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Bounds {
    pub lo: [f32; 3],
    pub hi: [f32; 3],
}

impl Bounds {
    fn valid(self) -> bool {
        (0..3).all(|i| self.lo[i] > -DOMAIN && self.lo[i] <= self.hi[i] && self.hi[i] < DOMAIN)
    }

    fn union(self, b: Self) -> Self {
        Self {
            lo: std::array::from_fn(|i| self.lo[i].min(b.lo[i])),
            hi: std::array::from_fn(|i| self.hi[i].max(b.hi[i])),
        }
    }
}

/// Stable IDs, including offscreen objects. Include the versions of shared
/// dependencies on *every* reference, including distant districts. A composite
/// dependency must advance whenever any of its inputs change (e.g. alpha UV).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Object {
    pub id: u64,
    pub revision: u32,
    pub region: u64,
    pub transform: u64,
    pub mesh: Resource,
    pub material: Resource,
    pub visibility: u64,
    pub caster: bool,
    pub receiver: bool,
    pub bounds: Bounds,
}

#[derive(Clone, Copy, Debug)]
pub struct Motion {
    pub id: u64,
    /// Conservative world envelope for the entire edit, including rotation,
    /// deformation or curved motion. May include a subsequently removed object.
    pub swept: Bounds,
}

/// Strictly sorted by stable ID. False if the caller cannot account for all
/// final city triangles after fit(), resource references, or motion envelopes.
/// In that case only a fresh full build is eligible, never a local repair.
#[derive(Debug, Default)]
pub struct Inventory {
    pub objects: Vec<Object>,
    pub complete: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reason {
    Initial,
    Interrupted,
    InputsChanged,
    Incomplete,
    UnexplainedCityChange,
    MissingSweep,
}

/// Old/new object records stay in the plan's two inventories, including
/// tombstones. Footprints are half-open *fine* rectangles in their own view.
pub struct Impact {
    pub id: u64,
    pub swept: Bounds,
    pub old: Option<Footprint>,
    pub new: Option<Footprint>,
    pub affected: Option<Rect>,
}

#[derive(Clone, Debug)]
pub struct Ticket {
    live: Arc<AtomicBool>,
}

impl Ticket {
    /// Cheap cooperative cancellation. Recheck Tracker::current on the owner.
    pub fn cancelled(&self) -> bool {
        !self.live.load(Ordering::Acquire)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    InvalidInput,
    Allocation,
    Stale,
    Mismatch,
}

fn reserved<T>(n: usize) -> Result<Vec<T>, Error> {
    let mut v = Vec::new();
    v.try_reserve_exact(n).map_err(|_| Error::Allocation)?;
    Ok(v)
}

/// Reject a partial refresh of a shared dependency. Mesh and material IDs
/// live in separate namespaces. The scratch list is released before raster.
fn check_references(inventory: &Inventory) -> Result<(), Error> {
    if !inventory.complete {
        return Ok(());
    }
    let mut refs = reserved(inventory.objects.len())?;
    for material in [false, true] {
        refs.clear();
        refs.extend(
            inventory
                .objects
                .iter()
                .map(|o| if material { o.material } else { o.mesh }),
        );
        refs.sort_unstable_by_key(|r: &Resource| r.id);
        if refs
            .windows(2)
            .any(|w| w[0].id == w[1].id && w[0].version != w[1].version)
        {
            return Err(Error::Mismatch);
        }
    }
    Ok(())
}

/// Exact shader coefficients, never reconstructed from a period name.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Projection {
    pub sun: [u32; 3],
    pub axes: [[u32; 3]; 2],
    pub origin: [u32; 2],
    pub pitch: [u32; 2], // one fine cell, metres
    pub fine: [u32; 2],
}

impl Projection {
    pub fn of(v: &View) -> Result<Self, Error> {
        let exact = |x: f64| x.is_finite() && (x as f32) as f64 == x;
        guard_build(v.s).map_err(|_| Error::InvalidInput)?;
        if v.grid
            .iter()
            .any(|&n| n == 0 || n % PAGE_SIDE != 0 || n > 16384)
            || v.d != v.s.map(f64::from)
            || v.u != v.uf.map(f64::from)
            || v.v != v.vf.map(f64::from)
            || !v
                .u
                .into_iter()
                .chain(v.v)
                .all(|x| exact(x) && x.abs() <= 2.)
            || ![v.u0, v.v0]
                .into_iter()
                .all(|x| exact(x) && x.abs() <= 131072.)
            || ![v.dx, v.dy]
                .into_iter()
                .all(|x| exact(x) && (0.0001..=131072.).contains(&x))
        {
            return Err(Error::InvalidInput);
        }
        // Do not allow a malformed custom basis to move a solar ray
        // between columns by more than the SS07 padding.
        let dot = |a: [f64; 3], b: [f64; 3]| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
        if [v.u, v.v]
            .iter()
            .any(|&a| (dot(a, a) - 1.).abs() > 1e-5 || dot(a, v.d).abs() > 1e-6)
            || dot(v.u, v.v).abs() > 1e-6
        {
            return Err(Error::InvalidInput);
        }
        let bits = |x: f64| (x as f32).to_bits();
        Ok(Self {
            sun: v.s.map(f32::to_bits),
            axes: [v.u.map(bits), v.v.map(bits)],
            origin: [v.u0, v.v0].map(bits),
            pitch: [v.dx, v.dy].map(bits),
            fine: v.grid,
        })
    }
}

// Dot-product extrema at AABB corners. Do not clip by camera, district,
// slope, z distance or height: every receiver in a column is a candidate.
fn rect(view: &View, b: Bounds, receiver: bool) -> Option<Rect> {
    let corners: [[f32; 3]; 8] = std::array::from_fn(|i| {
        let mut p = std::array::from_fn(|j| if i & (1 << j) == 0 { b.lo[j] } else { b.hi[j] });
        if receiver {
            p[1] += ORIGIN_LIFT;
        }
        p
    });
    // Slightly outside the SS07 broad phase, including exact contacts.
    view.footprint(&corners, PAD + 1e-6)
}

fn rows(fine: Rect, width: u32) -> impl Iterator<Item = std::ops::Range<usize>> {
    let r = fine.pages();
    (r.y0..r.y1).map(move |y| (y * width + r.x0) as usize..(y * width + r.x1) as usize)
}

/// All inputs not local to one object. Resource is the device/pool epoch,
/// separate from the per-upload binding generation. Never key by pointer.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Inputs {
    pub light: Resource,
    pub projection: Projection,
    pub resource: Resource,
    pub algorithm: u64,
    pub quality: u64,
    pub selection: u64, // final fit/cap/opacity policy
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Key {
    pub inputs: Inputs,
    pub world: u64,
    pub city: u64, // version of the final opaque caster stream
    pub snapshot: u32,
    pub epoch: u32,
}

/// A frame comes from one immutable scene. Validate the independent stamps
/// from the actual bound resources, never derive them from the solar header.
#[derive(Clone, Copy, Debug)]
pub struct Frame {
    pub key: Key,
    pub main: u32,
    pub shadow: u32,
    pub mirror: u32,
    pub geometry: u32,
    pub instances: u32,
    pub materials: u32,
    pub hits: u32,
    pub acceleration: u32,
}

impl Frame {
    pub fn coherent(&self) -> bool {
        self.key.snapshot != 0
            && [
                self.main,
                self.shadow,
                self.mirror,
                self.geometry,
                self.instances,
                self.materials,
                self.hits,
                self.acceleration,
            ]
            .iter()
            .all(|&s| s == self.key.snapshot)
    }
}

struct Scene {
    view: View,
    key: Key,
    inventory: Inventory,
}

pub struct Plan {
    ticket: Ticket,
    base: Option<Arc<Scene>>,
    next: Arc<Scene>,
    reason: Option<Reason>,
    mask: Vec<bool>,
    changes: Vec<Impact>,
    receivers: Vec<u64>,
}

fn footprint(v: &View, o: &Object) -> Option<Footprint> {
    if !o.caster {
        return None;
    }
    Some(Footprint {
        object: o.id,
        version: o.revision,
        rect: rect(v, o.bounds, false)?,
    })
}

impl Plan {
    pub fn ticket(&self) -> &Ticket {
        &self.ticket
    }
    pub fn key(&self) -> Key {
        self.next.key
    }
    pub fn layout_ticket(&self) -> layout::Ticket {
        layout::Ticket {
            snapshot: self.key().snapshot,
            epoch: self.key().epoch,
        }
    }
    pub fn base_key(&self) -> Option<Key> {
        self.base.as_ref().map(|s| s.key)
    }
    pub fn old(&self) -> &[Object] {
        self.base
            .as_ref()
            .map_or(&[], |s| s.inventory.objects.as_slice())
    }
    pub fn new_objects(&self) -> &[Object] {
        &self.next.inventory.objects
    }
    pub fn changes(&self) -> &[Impact] {
        &self.changes
    }
    pub fn receivers(&self) -> &[u64] {
        &self.receivers
    }
    pub fn reason(&self) -> Option<Reason> {
        self.reason
    }
    pub fn all(&self) -> bool {
        self.reason.is_some()
    }
    pub fn dirty(&self) -> impl Iterator<Item = u32> + '_ {
        self.mask
            .iter()
            .enumerate()
            .filter_map(|(i, &d)| d.then_some(i as u32))
    }

    fn collect(&mut self, motion: &[Motion], width: u32) -> Result<(), Error> {
        let v = &self.next.view;
        let baseline = self.base.as_deref();
        let old_view = baseline.map_or(v, |s| &s.view);
        let old = baseline.map_or(&[][..], |s| s.inventory.objects.as_slice());
        let new = &self.next.inventory.objects;
        let (mut a, mut b, mut m) = (0, 0, 0);
        let mut caster_edit = false;
        while a < old.len() || b < new.len() {
            let id = old
                .get(a)
                .map_or(u64::MAX, |o| o.id)
                .min(new.get(b).map_or(u64::MAX, |o| o.id));
            let before = old.get(a).filter(|o| o.id == id);
            let after = new.get(b).filter(|o| o.id == id);
            a += usize::from(before.is_some());
            b += usize::from(after.is_some());
            let path = motion.get(m).filter(|p| p.id == id);
            m += usize::from(path.is_some());
            if before == after && path.is_none() {
                continue;
            }
            let mut swept = match (before, after) {
                (Some(x), Some(y)) => {
                    if path.is_none()
                        && (x.transform != y.transform
                            || x.bounds != y.bounds
                            || x.region != y.region)
                    {
                        self.reason.get_or_insert(Reason::MissingSweep);
                    }
                    x.bounds.union(y.bounds)
                }
                (Some(o), None) | (None, Some(o)) => o.bounds,
                (None, None) => return Err(Error::InvalidInput),
            };
            if let Some(p) = path {
                swept = swept.union(p.swept);
            }
            let casts = before.is_some_and(|o| o.caster) || after.is_some_and(|o| o.caster);
            caster_edit |= casts;
            let affected = if casts { rect(v, swept, false) } else { None };
            if let Some(r) = affected {
                for row in rows(r, width) {
                    self.mask[row].fill(true);
                }
            }
            self.changes.try_reserve(1).map_err(|_| Error::Allocation)?;
            self.changes.push(Impact {
                id,
                swept,
                old: before.and_then(|o| footprint(old_view, o)),
                new: after.and_then(|o| footprint(v, o)),
                affected,
            });
        }
        if m != motion.len() {
            self.reason.get_or_insert(Reason::Incomplete);
        }
        if !caster_edit && baseline.is_some_and(|s| s.key.city != self.next.key.city) {
            self.reason.get_or_insert(Reason::UnexplainedCityChange);
        }
        if self.reason.is_some() {
            self.mask.fill(true);
        }
        // List old and new receivers, including removals. A source edit also
        // changes its own reception even when no caster column changed.
        let affected = |o: &Object| {
            o.receiver
                && (self.reason.is_some()
                    || self.changes.binary_search_by_key(&o.id, |c| c.id).is_ok()
                    || rect(v, o.bounds, true)
                        .is_some_and(|r| rows(r, width).any(|row| self.mask[row].contains(&true))))
        };
        for o in old.iter().chain(new).filter(|o| affected(o)) {
            self.receivers
                .try_reserve(1)
                .map_err(|_| Error::Allocation)?;
            self.receivers.push(o.id);
        }
        self.receivers.sort_unstable();
        self.receivers.dedup();
        Ok(())
    }
}

/// Single owner, including during the final completion/encoding handoff.
/// Keep the prior immutable scene alive on the renderer until its GPU fence.
#[derive(Default)]
pub struct Tracker {
    published: Option<Arc<Scene>>,
    pending: Option<Ticket>,
    latest: Option<Key>,
    ready: bool,
}

impl Drop for Tracker {
    fn drop(&mut self) {
        self.cancel();
    }
}

impl Tracker {
    /// Call on background transition, resource loss or GPU error. An ordinary
    /// edit uses begin() which performs its own invalidation.
    /// No late worker can restore eligibility; resume needs a fresh epoch.
    pub fn cancel(&mut self) {
        self.ready = false;
        if let Some(t) = self.pending.take() {
            t.live.store(false, Ordering::Release);
        }
    }

    pub fn current(&self, t: &Ticket) -> bool {
        self.pending
            .as_ref()
            .is_some_and(|p| Arc::ptr_eq(&p.live, &t.live))
            && !t.cancelled()
    }

    /// Call directly on an edit; superseding an unfinished build forces a full
    /// rebuild because the intermediate motion journal may have been discarded.
    pub fn begin(
        &mut self,
        key: Key,
        view: View,
        inventory: Inventory,
        motion: &[Motion],
    ) -> Result<Plan, Error> {
        let interrupted = !self.ready;
        self.cancel();
        if key.epoch == 0
            || key.snapshot == 0
            || key.world == 0
            || self.latest.is_some_and(|last| {
                key.epoch <= last.epoch
                    || key.world < last.world
                    || (key.world > last.world && key.snapshot == last.snapshot)
                    || (key.world == last.world && key.city != last.city)
            })
        {
            return Err(Error::Stale);
        }
        self.latest = Some(key);
        if Projection::of(&view)? != key.inputs.projection
            || inventory.objects.iter().any(|o| !o.bounds.valid())
            || inventory.objects.windows(2).any(|w| w[0].id >= w[1].id)
            || motion.iter().any(|p| !p.swept.valid())
            || motion.windows(2).any(|w| w[0].id >= w[1].id)
        {
            return Err(Error::InvalidInput);
        }
        check_references(&inventory)?;
        let [width, height] = view.grid.map(|n| n / PAGE_SIDE);
        let count = width.checked_mul(height).ok_or(Error::InvalidInput)?;
        // A v1 DIR is addressed in u32 words. Reject impossible sizes before
        // allocating even the one-byte-per-coarse-entry scratch bitmap.
        if count > (u32::MAX - layout::HEAD_WORDS as u32) / layout::COARSE_WORDS as u32 {
            return Err(Error::InvalidInput);
        }
        let mut mask = reserved(count as usize)?;
        mask.resize(count as usize, false);
        let reason = match self.published.as_deref() {
            None => Some(Reason::Initial),
            Some(s)
                if key.world < s.key.world
                    || (key.world != s.key.world && key.snapshot == s.key.snapshot)
                    || (key.world == s.key.world
                        && (key.city != s.key.city
                            || inventory.objects != s.inventory.objects)) =>
            {
                return Err(Error::Stale)
            }
            Some(_) if interrupted => Some(Reason::Interrupted),
            Some(s) if s.key.inputs != key.inputs => Some(Reason::InputsChanged),
            Some(s) if !s.inventory.complete || !inventory.complete => Some(Reason::Incomplete),
            _ => None,
        };
        let mut plan = Plan {
            ticket: Ticket {
                live: Arc::new(AtomicBool::new(true)),
            },
            base: self.published.clone(),
            next: Arc::new(Scene {
                view,
                key,
                inventory,
            }),
            reason,
            mask,
            changes: Vec::new(),
            receivers: Vec::new(),
        };
        plan.collect(motion, width)?;
        self.pending = Some(plan.ticket.clone());
        Ok(plan)
    }

    /// Run only at a frame boundary after P2 has completed the private upload.
    /// A stale completion must not cancel a newer request or unbind its table.
    pub fn publish(
        &mut self,
        plan: &Plan,
        frame: &Frame,
        dir: &DirBuf,
        pool_words: usize,
    ) -> Result<(), Error> {
        if !self.current(plan.ticket()) {
            return Err(Error::Stale);
        }
        self.cancel();
        if !frame.coherent() || frame.key != plan.key() {
            return Err(Error::Mismatch);
        }
        check_dir(dir, frame.key, pool_words)?;
        self.published = Some(plan.next.clone());
        self.ready = true;
        Ok(())
    }

    /// Optional S4 sun219_checked uniform. Values come from the frame and
    /// the actual bound allocations (word counts, not bytes). Do not derive
    /// them from DIR. None disables the candidate for this complete frame.
    pub fn checked_binding(
        &self,
        frame: &Frame,
        bound: Key,
        dir: &DirBuf,
        dir_words: usize,
        pool_words: usize,
    ) -> Option<[u32; 4]> {
        if self.route(frame) != Route::UseTable
            || bound != frame.key
            || dir.words.len() != dir_words
        {
            return None;
        }
        check_dir(dir, bound, pool_words).ok()?;
        Some([
            frame.acceleration,
            bound.epoch,
            u32::try_from(dir_words).ok()?,
            u32::try_from(pool_words).ok()?,
        ])
    }

    pub fn route(&self, frame: &Frame) -> Route {
        if !frame.coherent() {
            return Route::HoldPreviousScene;
        }
        if self.ready && self.published.as_ref().is_some_and(|s| s.key == frame.key) {
            Route::UseTable
        } else {
            Route::Original
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Route {
    HoldPreviousScene,
    Original,
    UseTable,
}

fn check_dir(dir: &DirBuf, key: Key, pool_words: usize) -> Result<(), Error> {
    let p = key.inputs.projection;
    DirBuf::validate(
        &dir.words,
        pool_words,
        p.sun.map(f32::from_bits),
        key.snapshot,
    )
    .map_err(|_| Error::Mismatch)?;
    let w = &dir.words;
    if w.len() < layout::HEAD_WORDS
        || w[layout::H_EPOCH] != key.epoch
        || w[layout::H_U..layout::H_U + 3] != p.axes[0]
        || w[layout::H_V..layout::H_V + 3] != p.axes[1]
        || [w[layout::H_U + 3], w[layout::H_V + 3]] != p.origin
        || w[layout::H_W..layout::H_DX] != p.fine.map(|n| (n as f32).to_bits())
        || w[layout::H_DX..layout::H_SNAPSHOT] != p.pitch
    {
        return Err(Error::Mismatch);
    }
    Ok(())
}

impl Plan {
    /// Page-aligned fine rectangles, merged along each dirty row. Full builds
    /// can be split into strips by P2 without rescanning the AS once per page.
    pub fn strips(&self) -> impl Iterator<Item = Rect> + '_ {
        let [w, h] = self.next.view.grid;
        let width = (w / PAGE_SIDE) as usize;
        let mut i = 0;
        std::iter::from_fn(move || {
            if self.all() && i == 0 {
                i = self.mask.len();
                return Some(Rect {
                    x0: 0,
                    y0: 0,
                    x1: w,
                    y1: h,
                });
            }
            while i < self.mask.len() && !self.mask[i] {
                i += 1;
            }
            if i == self.mask.len() {
                return None;
            }
            let first = i;
            let row = i / width;
            while i < (row + 1) * width && self.mask[i] {
                i += 1;
            }
            let y0 = row as u32 * PAGE_SIDE;
            Some(Rect {
                x0: (first % width) as u32 * PAGE_SIDE,
                y0,
                x1: (i - row * width) as u32 * PAGE_SIDE,
                y1: y0 + PAGE_SIDE,
            })
        })
    }

    /// Only a private, fresh DIR may be passed. Copy from the exact published
    /// base with its pool still pinned. Clear whole coarse certificates first;
    /// clearing just a fine validity bit would leave a stale coarse winner.
    pub fn directory(
        &self,
        base: Option<(&DirBuf, Key)>,
        page_cap: u32,
        flags: u32,
    ) -> Result<(DirBuf, layout::Dirty), Error> {
        if self.ticket.cancelled() {
            return Err(Error::Stale);
        }
        let k = self.key();
        let mut delta = layout::Dirty::default();
        if self.all() {
            // A full replacement leaves retirement of the complete previous
            // generation (possibly in a different pool) with its original owner.
            let dir = DirBuf::new(&self.next.view, k.snapshot, k.epoch, page_cap, flags)
                .map_err(|_| Error::Allocation)?;
            return Ok((dir, delta));
        }
        let (src, old) = base.ok_or(Error::Mismatch)?;
        if self.base_key() != Some(old) || old.inputs != k.inputs {
            return Err(Error::Mismatch);
        }
        let words = (page_cap as usize)
            .checked_mul(layout::PAGE_WORDS)
            .ok_or(Error::InvalidInput)?;
        check_dir(src, old, words)?;
        if src.words[layout::H_PAGE_CAP] != page_cap || src.words[layout::H_FLAGS] != flags {
            return Err(Error::Mismatch);
        }
        let mut dir = src
            .fork(k.snapshot, k.epoch)
            .map_err(|_| Error::Allocation)?;
        delta.retired = reserved(self.dirty().count())?;
        for r in self.strips() {
            let pages = layout::invalidate(&mut dir, r, &mut delta.retired);
            delta.coarse = Some(delta.coarse.map_or(pages, |prev| prev.union(pages)));
        }
        // P1 preserves the old page number for accounting. After recording
        // retirement detach it, including on incomplete strips, so neither
        // the next commit nor a future generation can retire the slot twice.
        for ci in self.dirty() {
            dir.set(ci as usize, layout::Coarse::UNKNOWN);
        }
        dir.seal_header();
        Ok((dir, delta))
    }
}

/// Owned request for P2's private build. Keep the guard alive through a
/// pending ring upload. P2 must recheck it at pump, not only at raster.
pub struct Upload {
    ticket: Ticket,
    ids: Option<Vec<u32>>,
    key: Key,
    view: View,
}

impl Plan {
    /// Pass the actual key of P2's resident CPU directory. A missing or
    /// different base forces Scope::All, even when its sun happens to match.
    pub fn upload(&self, resident: Option<Key>) -> Result<Upload, Error> {
        if self.ticket.cancelled() {
            return Err(Error::Stale);
        }
        let ids = if !self.all() && resident.is_some() && resident == self.base_key() {
            let mut v = reserved(self.dirty().count())?;
            v.extend(self.dirty());
            Some(v)
        } else {
            None
        };
        Ok(Upload {
            ticket: self.ticket.clone(),
            ids,
            key: self.key(),
            view: self.next.view,
        })
    }
}

impl Upload {
    pub fn live(&self) -> bool {
        !self.ticket.cancelled()
    }
    pub fn key(&self) -> Key {
        self.key
    }
    pub fn view(&self) -> &View {
        &self.view
    }
    /// None = Scope::All, Some(&[]) = validated clean restamp only.
    pub fn coarse(&self) -> Option<&[u32]> {
        self.ids.as_deref()
    }
}
