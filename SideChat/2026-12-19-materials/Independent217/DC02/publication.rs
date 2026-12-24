// DC02. Standalone design draft, std only. One owner serializes all transitions.
// R owns real immutable resources. Private write destinations never alias live,
// ready, another frame or another job. No GPU work before the submit closure.
// Callbacks only enqueue (Id, End) for this owner. Never wait or re-enter here.
use std::{collections::BTreeMap as Map, sync::Arc};

#[derive(Clone, Copy, Debug, Eq, PartialEq, Ord, PartialOrd)]
pub enum Part {
    Main, Shadow, Reflection, Bindings, Relief,
    CityAs, CityHit, JetAs, JetHit, DroneAs, DroneHit,
    // Extra records for individual receiver/effect or shared pages.
    Local { receiver: u128, effect: u32, page: u32 },
}
use Part::*;
const REQUIRED: [Part; 11] = [
    Main, Shadow, Reflection, Bindings, Relief,
    CityAs, CityHit, JetAs, JetHit, DroneAs, DroneHit,
];

// Exact canonical inputs, not a digest. IDs include object incarnation.
// For the paired parts, order is the final source primitive sequence after fit.
// Retain full descriptors or intern by exact equality, never by hash alone.
#[derive(Clone, Eq, PartialEq)]
pub struct Spec {
    pub dependencies: Arc<[u8]>,
    pub order: Arc<[(u128, u64)]>,
    pub table_bytes: u32, // hit tables only, zero for AS and other parts
}
pub type Plan = Map<Part, Spec>;

fn coherent(p: &Plan) -> bool {
    if REQUIRED.iter().any(|k| !p.contains_key(k))
        || p.values().any(|s| s.dependencies.is_empty()) {
        return false;
    }
    for (a, h, prefix) in [(CityAs, CityHit, 0u32), (JetAs, JetHit, 18), (DroneAs, DroneHit, 18)] {
        let (as_spec, hit) = (&p[&a], &p[&h]);
        let n = as_spec.order.len();
        if n == 0 || n > (1 << 24) || as_spec.order != hit.order
            || as_spec.table_bytes != 0 || hit.table_bytes != (n as u32 + prefix) * 16 {
            return false;
        }
    }
    true
}

// Only seq is printed. Equality is allocation identity while ANY token survives.
// This also separates retries of one part, device restarts and slot reuse.
#[derive(Clone)]
pub struct Id(Arc<u64>);
impl Id {
    fn fresh(seq: u64) -> Self { Self(Arc::new(seq)) }
    pub fn same(&self, other: &Self) -> bool { Arc::ptr_eq(&self.0, &other.0) }
    pub fn seq(&self) -> u64 { *self.0 }
}
pub struct Request {
    generation: Id,
    attempt: Id,
    part: Part,
    spec: Spec,
}
impl Request {
    pub fn inputs(&self) -> (Part, &Spec) { (self.part, &self.spec) }
    pub fn generation(&self) -> &Id { &self.generation }
}

// observed is independently derived from the actual output/order/bindings.
// The backend must attest this, not echo the request into observed.
pub struct Product<R> {
    pub part: Part,
    pub observed: Spec,
    pub resource: R,
}
struct Checked<R> {
    generation: Id,
    product: Arc<Product<R>>,
}
pub struct Snapshot<R> {
    generation: Id,
    parts: Map<Part, Checked<R>>,
}
impl<R> Snapshot<R> {
    pub fn get(&self, part: Part) -> Option<&R> {
        self.parts.get(&part).map(|c| &c.product.resource)
    }
    pub fn generation(&self) -> &Id { &self.generation }
}

struct Build<R> {
    request: Request,
    output: Product<R>,
    _pins: R, // staging, upload inputs, scratch, command and any borrowed parents
}
struct Frame<R> {
    snapshot: Arc<Snapshot<R>>,
    private: R, // view constants, transient targets, drawable, command, uploads
}
struct Flight<T> { id: Id, held: T }
pub enum Sent { Committed, DefinitelyNotSubmitted, Unknown }
pub enum End { Completed, Error, DeviceLost }
#[derive(Debug, Eq, PartialEq)]
pub enum Outcome {
    Rejected, Busy, Stale, Pending, Held, Staged, Published,
    Failed, FrameDone, Redraw, Quarantined, DuplicateOrForeign,
}
use Outcome::*;

pub struct Owner<R> {
    desired: Arc<Plan>,
    generation: Id,
    undo: Vec<Arc<Plan>>,
    redo: Vec<Arc<Plan>>,
    latest: Map<Part, Id>,
    ready: Map<Part, Checked<R>>,
    live: Option<Arc<Snapshot<R>>>,
    build: Option<Flight<Build<R>>>, // independent capacity from presentation
    frames: [Option<Flight<Frame<R>>>; 3],
    lost: bool,
}

impl<R> Owner<R> {
    pub fn new(plan: Plan) -> Option<Self> {
        if !coherent(&plan) { return None; }
        Some(Self {
            desired: Arc::new(plan), generation: Id::fresh(0),
            undo: Vec::new(), redo: Vec::new(), latest: Map::new(),
            ready: Map::new(), live: None, build: None,
            frames: [None, None, None], lost: false,
        })
    }

    // Reuse only previously published, verified, immutable resources with
    // exactly equal effect inputs, including backend epoch and algorithm.
    fn select(&mut self, plan: Arc<Plan>) {
        self.generation = Id::fresh(self.generation.seq().wrapping_add(1));
        self.desired = plan;
        self.latest.clear();
        self.ready.clear();
        if let Some(old) = &self.live {
            for (&k, c) in &old.parts {
                if self.desired.get(&k) == Some(&c.product.observed) {
                    self.ready.insert(k, Checked {
                        generation: self.generation.clone(), product: c.product.clone(),
                    });
                }
            }
        }
        // Never clear GPU pins on cancellation.
    }
    pub fn edit(&mut self, plan: Plan) -> bool {
        if self.lost || !coherent(&plan) { return false; }
        self.undo.push(self.desired.clone());
        self.redo.clear();
        self.select(Arc::new(plan));
        true
    }
    // History stores the desired state (including pending edits). Re-resolve
    // against today's external inputs before changing either stack.
    pub fn undo(&mut self, resolve: impl FnOnce(&Plan) -> Option<Plan>) -> bool {
        if self.lost { return false; }
        let Some(saved) = self.undo.last() else { return false; };
        let Some(plan) = resolve(saved).filter(coherent) else { return false; };
        self.undo.pop();
        self.redo.push(self.desired.clone());
        self.select(Arc::new(plan));
        true
    }
    pub fn redo(&mut self, resolve: impl FnOnce(&Plan) -> Option<Plan>) -> bool {
        if self.lost { return false; }
        let Some(saved) = self.redo.last() else { return false; };
        let Some(plan) = resolve(saved).filter(coherent) else { return false; };
        self.redo.pop();
        self.undo.push(self.desired.clone());
        self.select(Arc::new(plan));
        true
    }

    // Includes outstanding keys. The dispatcher tracks its queued CPU work
    // and retries only after a failure, cancellation or explicit supersession.
    pub fn missing(&self) -> Vec<Part> {
        if self.lost || self.live.as_ref().is_some_and(|s| s.generation.same(&self.generation)) {
            return Vec::new();
        }
        self.desired.keys().copied().filter(|k| !self.ready.contains_key(k)).collect()
    }

    // Issue again to supersede a slow job. An explicit rebuild of a ready
    // component revokes the old candidate, never the currently displayed set.
    pub fn request(&mut self, k: Part) -> Option<Request> {
        if self.lost || self.live.as_ref().is_some_and(|s| s.generation.same(&self.generation)) {
            return None;
        }
        let spec = self.desired.get(&k)?.clone();
        let attempt = Id::fresh(self.generation.seq());
        self.latest.insert(k, attempt.clone());
        self.ready.remove(&k);
        Some(Request { generation: self.generation.clone(), attempt, part: k, spec })
    }
    fn current(&self, r: &Request, out: &Product<R>) -> bool {
        !self.lost && r.generation.same(&self.generation)
            && self.latest.get(&r.part).is_some_and(|a| a.same(&r.attempt))
            && self.desired.get(&r.part) == Some(&r.spec)
            && out.part == r.part && out.observed == r.spec
    }

    // Gate 1. CPU callback arrives. A busy or invalid input may be discarded
    // and requested afresh. The closure receives a distinct submission ID.
    pub fn upload(&mut self, request: Request, output: Product<R>, pins: R,
                  submit: impl FnOnce(Id, &R, &R) -> Sent) -> Outcome {
        if !self.current(&request, &output) { return Stale; }
        if self.build.is_some() { return Busy; }
        let id = Id::fresh(self.generation.seq());
        self.build = Some(Flight { id: id.clone(), held: Build { request, output, _pins: pins } });
        let b = &self.build.as_ref().unwrap().held;
        match submit(id, &b.output.resource, &b._pins) {
            Sent::Committed => Pending,
            Sent::DefinitelyNotSubmitted => { self.build = None; Failed }
            Sent::Unknown => Held, // keep all pins until terminal evidence
        }
    }

    // Gate 2. Only a verified terminal success can enter the unpublished set.
    // verify checks actual data against same-scene reference and resource ABI.
    pub fn finish_build(&mut self, id: &Id, end: End,
                        verify: impl FnOnce(&Plan, &Product<R>) -> bool) -> Outcome {
        if !self.build.as_ref().is_some_and(|f| f.id.same(id)) { return DuplicateOrForeign; }
        if matches!(end, End::DeviceLost) { self.lost = true; return Quarantined; }
        let b = self.build.take().unwrap().held;
        if matches!(end, End::Error) { return Failed; }
        if !self.current(&b.request, &b.output) { return Stale; }
        if !verify(&self.desired, &b.output) { return Rejected; }
        self.latest.remove(&b.request.part);
        self.ready.insert(b.request.part, Checked {
            generation: self.generation.clone(), product: Arc::new(b.output),
        });
        Staged
    }

    // Frame boundary. The independent audit reconciles the plan against the
    // world impact ledger and checks cross-part references. No external swap.
    pub fn publish(&mut self, audit: impl FnOnce(&Plan, &Snapshot<R>) -> bool) -> Outcome {
        if self.lost { return Quarantined; }
        if self.ready.len() != self.desired.len() || !self.latest.is_empty() { return Pending; }
        if !coherent(&self.desired) || !self.desired.iter().all(|(&k, s)| {
            self.ready.get(&k).is_some_and(|c| c.generation.same(&self.generation)
                && c.product.part == k && &c.product.observed == s)
        }) { return Rejected; }
        let next = Snapshot {
            generation: self.generation.clone(), parts: std::mem::take(&mut self.ready),
        };
        if !audit(&self.desired, &next) {
            self.ready = next.parts;
            return Rejected;
        }
        self.live = Some(Arc::new(next));
        Published
    }

    // Bind all passes inside this call. One immutable scene and one frozen
    // view per frame. All writes are private to this frame.
    pub fn frame(&mut self, private: R,
                 submit: impl FnOnce(Id, &Snapshot<R>, &R) -> Sent) -> Outcome {
        if self.lost { return Quarantined; }
        let Some(snapshot) = self.live.clone() else { return Pending; };
        let Some(slot) = self.frames.iter_mut().find(|s| s.is_none()) else { return Busy; };
        let id = Id::fresh(snapshot.generation.seq());
        *slot = Some(Flight { id: id.clone(), held: Frame { snapshot, private } });
        let f = &slot.as_ref().unwrap().held;
        match submit(id, &f.snapshot, &f.private) {
            Sent::Committed => Pending,
            Sent::DefinitelyNotSubmitted => { *slot = None; Failed }
            Sent::Unknown => Held,
        }
    }
    pub fn finish_frame(&mut self, id: &Id, end: End) -> Outcome {
        let Some(i) = self.frames.iter().position(|s| s.as_ref().is_some_and(|f| f.id.same(id)))
            else { return DuplicateOrForeign; };
        if matches!(end, End::DeviceLost) { self.lost = true; return Quarantined; }
        self.frames[i] = None;
        // Never promote a frame's private writes or roll live back on failure.
        match end {
            End::Completed => FrameDone,
            End::Error => Redraw,
            End::DeviceLost => unreachable!(),
        }
    }

    pub fn stop(&mut self) { self.lost = true; }
    // Consume owner only after every queue (including build) has stopped
    // accessing its resources. Timeout, scheduled and device loss do not prove it.
    pub fn retire_after_drain(mut self, backend_proves_idle: impl FnOnce() -> bool)
        -> Result<(), Self> {
        self.stop();
        if !backend_proves_idle() { return Err(self); }
        self.build = None;
        self.frames = [None, None, None];
        Ok(())
    }
}

impl<R> Drop for Owner<R> {
    fn drop(&mut self) {
        // Last-resort containment if the integration destroys a non-drained
        // owner. Deliberate leak of unresolved pins; never a normal exit path.
        if let Some(b) = self.build.take() { std::mem::forget(b); }
        for slot in &mut self.frames {
            if let Some(f) = slot.take() { std::mem::forget(f); }
        }
    }
}
