// GS02, standalone Rust design. Single coordinator, no clock, I/O or Metal calls.
// Time is monotonic milliseconds from the host. No tile selection or LOD changes.
use std::collections::{BTreeMap, VecDeque};
use std::sync::{Arc, atomic::{AtomicBool, Ordering}};

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Key {
    pub world: u64,        // non-recycled world/asset namespace
    pub tile: usize,
    pub effect: u32,       // only immutable detailed_map meshes in this pilot
    pub inputs: u64,       // interned, exact transitive input manifest, not a lossy hash
    pub recipe: u64,       // algorithm, layout, precision and quality
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Target {
    pub scene: u64,        // target snapshot, including RT and material bindings
    pub intent: u64,       // new on cut, reversal, teleport or mode change
}
#[derive(Clone, Copy)]
pub struct Hint {
    pub key: Key,
    pub eta_ms: u16,
    pub expires: u64,      // absolute, at most 500 ms from prediction
    pub cpu_peak: u64,     // hard bound including transient allocations
    pub cpu_us: u64,       // admission estimate, not a wall-clock guarantee
}
#[derive(Clone, Copy)]
pub struct Size {
    pub held: u64,         // CPU allocation capacities of the completed result
    pub charge: u64,       // actual geometry::cost, never fed to plan by a hint
    pub copy: u64,         // shared-buffer writes
    pub device_peak: u64,  // additional aligned allocation incl. packing scratch
    pub pack_us: u64,
}
#[derive(Clone, Copy, Default)]
pub struct Slack {
    // Residual after all non-GS02 allocations, pending frees and mandatory reserve.
    // Exclude the scheduler's own charged bytes here. Zero disables extra work.
    pub bytes: u64,
    pub cpu_us: u64,
    pub upload_bytes: u64,
    pub upload_us: u64,
    pub takes_left: u8,    // 2 minus ALL original takes, including stale results
    pub extra_ok: bool,    // CPU, bandwidth, thermal and GPU headroom approved
}
#[derive(Clone, Copy)]
pub struct Fit {
    // Re-read from the authoritative Stream just before each attempted promotion.
    pub slots_left: usize,
    pub charge_left: u64,
    pub still_missing_and_wanted: bool,
}
pub struct Work {
    pub id: u64,
    pub key: Key,
    cancel: Arc<AtomicBool>,
}
impl Work {
    pub fn cancelled(&self) -> bool { self.cancel.load(Ordering::Acquire) }
}
struct Running {
    id: u64,
    hint: Hint,
    cancel: Arc<AtomicBool>,
}
struct Ready<M> {
    mesh: M,
    size: Size,
    expires: u64,
}
struct Upload {
    key: Key,
    target: Target,
    reserved: u64,
    device_peak: u64,
    revoked: bool,
}
pub enum Required<M> {
    // Same try_send, Full, stop and rejection handling as the original stream.
    Original(Key),
    // Same owner must consume synchronously on the frozen shared-buffer path.
    Pack { id: u64, key: Key, mesh: M },
}
#[derive(Debug, PartialEq, Eq)]
pub enum Finish {
    Unknown,   // duplicate or wrong id: no state change
    Discard,   // never install; dispose/charge any remaining physical storage
    Stage,     // hand off to the normal frame-boundary transaction, NOT visible yet
}
pub struct Scheduler<M> {
    target: Option<Target>,
    serial: u64,
    required: VecDeque<Key>,
    hints: VecDeque<Hint>,
    running: Option<Running>, // one spare job, never in the required FIFO
    ready: BTreeMap<Key, Ready<M>>,
    uploads: BTreeMap<u64, Upload>,
    booked: u64,              // running + ready + untransferred pack peak
    slack: Slack,
    original_busy: bool,
    max_ready: usize,
    max_flight: usize,
}
impl<M> Scheduler<M> {
    pub fn new(max_ready: usize, max_flight: usize) -> Self {
        Self {
            target: None, serial: 0, required: VecDeque::new(), hints: VecDeque::new(),
            running: None, ready: BTreeMap::new(), uploads: BTreeMap::new(),
            booked: 0, slack: Slack::default(), original_busy: true, max_ready, max_flight,
        }
    }
    pub fn booked_bytes(&self) -> u64 { self.booked }
    pub fn uploads_in_flight(&self) -> usize { self.uploads.len() }
    fn id(&mut self) -> Option<u64> {
        self.serial = self.serial.checked_add(1)?;
        Some(self.serial)
    }
    fn room(&self, bytes: u64) -> bool {
        self.booked.checked_add(bytes).is_some_and(|v| v <= self.slack.bytes)
    }
    // Once per non-settle advance AFTER original retain and ordinary completion drain.
    // missing = ordered, unique wanted minus active, jobs and this step's rejects.
    // predicted = bounded future-only deltas, excluding jobs, active and current plan.
    // On invalidation call immediately with new target and no hints; never wait for a frame.
    pub fn plan(&mut self, now: u64, target: Target, missing: &[Key], predicted: &[Hint],
                original_busy: bool, slack: Slack) {
        let cut = self.target != Some(target);
        self.target = Some(target);
        self.slack = slack;
        self.slack.takes_left = slack.takes_left.min(2);
        self.original_busy = original_busy;
        self.required.clear();
        self.required.extend(missing.iter().copied());
        for u in self.uploads.values_mut() {
            u.revoked |= u.target != target || !missing.contains(&u.key);
        }
        self.hints.clear();
        let allow = slack.extra_ok && self.booked <= slack.bytes;
        if allow {
            for h in predicted.iter().take(32) {
                if h.eta_ms <= 500 && h.expires > now && h.expires - now <= 500
                    && h.cpu_peak != 0 && h.cpu_us != 0 && !missing.contains(&h.key)
                    && !self.uploads.values().any(|u| u.key == h.key)
                {
                    self.hints.push_back(*h);
                }
            }
            self.hints.make_contiguous().sort_unstable_by_key(|h| (h.eta_ms, h.key));
        }
        let hints = &self.hints;
        let booked = &mut self.booked;
        self.ready.retain(|k, r| {
            let keep = !cut && allow && r.expires > now
                && (missing.contains(k) || hints.iter().any(|h| h.key == *k));
            if !keep { *booked -= r.size.held; }
            keep
        });
        if let Some(r) = &self.running {
            if cut || original_busy || !missing.is_empty() || r.hint.expires <= now
                || !hints.iter().any(|h| h.key == r.hint.key)
            {
                // Even a predicted hit in progress must never block a real request.
                r.cancel.store(true, Ordering::Release);
            }
        }
    }
    pub fn front(&self) -> Option<Key> { self.required.front().copied() }

    // Call in original order. Recompute Fit between calls. If a normal dispatch
    // hits Full, stop for this advance; rebuild from authoritative missing next time.
    pub fn next_required(&mut self, now: u64, fit: Fit) -> Option<Required<M>> {
        let key = self.required.pop_front()?;
        if !fit.still_missing_and_wanted {
            self.original_busy = true; // stop this pass and replan on changed inputs
            return None;
        }
        if let Some(r) = self.ready.remove(&key) {
            let z = r.size;
            if !self.original_busy && self.slack.extra_ok && r.expires > now
                && self.slack.takes_left > 0 && self.uploads.len() < self.max_flight
                && fit.slots_left > 0 && z.charge > 0 && z.charge <= fit.charge_left
                && z.copy <= self.slack.upload_bytes && z.pack_us <= self.slack.upload_us
                && self.room(z.device_peak)
            {
                if let (Some(id), Some(target)) = (self.id(), self.target) {
                    self.booked += z.device_peak;
                    self.slack.takes_left -= 1;
                    self.slack.upload_bytes -= z.copy;
                    self.slack.upload_us -= z.pack_us;
                    self.uploads.insert(id, Upload {
                        key, target, reserved: z.held + z.device_peak,
                        device_peak: z.device_peak, revoked: false,
                    });
                    return Some(Required::Pack { id, key, mesh: r.mesh });
                }
            }
            self.booked -= z.held;
        }
        // Later hits must not jump a queued original request, even if try_send fails.
        self.original_busy = true;
        Some(Required::Original(key))
    }

    // Use only on an independently available low-priority executor. try_send
    // failure is an immediate complete(now, id, None). No waiting in the owner.
    pub fn spare(&mut self, now: u64) -> Option<Work> {
        if self.original_busy || !self.required.is_empty() || self.running.is_some()
            || !self.uploads.is_empty() || self.ready.len() >= self.max_ready
            || !self.slack.extra_ok { return None; }
        while let Some(h) = self.hints.pop_front() {
            if h.expires <= now || self.ready.contains_key(&h.key)
                || h.cpu_us > self.slack.cpu_us || !self.room(h.cpu_peak) { continue; }
            let id = self.id()?;
            self.booked += h.cpu_peak;
            self.slack.cpu_us -= h.cpu_us;
            let cancel = Arc::new(AtomicBool::new(false));
            self.running = Some(Running { id, hint: h, cancel: cancel.clone() });
            return Some(Work { id, key: h.key, cancel });
        }
        None
    }
    // Coordinator receives exactly one terminal event per work item, after scratch
    // is released. A hint never changes Stream.costs, pending, active or shadow keys.
    pub fn complete(&mut self, now: u64, id: u64, result: Option<(M, Size)>) -> bool {
        if self.running.as_ref().map(|r| r.id) != Some(id) { return false; }
        let Some(r) = self.running.take() else { return false };
        self.booked -= r.hint.cpu_peak;
        let Some((mesh, size)) = result else { return false };
        if r.cancel.load(Ordering::Acquire) || now >= r.hint.expires
            || size.held == 0 || size.held > r.hint.cpu_peak || !self.room(size.held)
            || size.copy == 0 || size.device_peak < size.copy || size.pack_us == 0
            || size.charge == 0 || self.ready.contains_key(&r.hint.key) { return false; }
        self.booked += size.held;
        self.ready.insert(r.hint.key, Ready { mesh, size, expires: r.hint.expires });
        true
    }
    // Only at terminal pack/copy, after freeing CPU data and moving any surviving
    // allocations to host accounting (even if discarded). Host rechecks exact key,
    // fit and latest plan under the same owner, then atomically stages or drops.
    pub fn finish(&mut self, id: u64, live: Option<(Target, Key)>, ok: bool) -> Finish {
        let Some(u) = self.uploads.remove(&id) else { return Finish::Unknown };
        self.booked -= u.reserved;
        // No reuse of transferred device capacity in the same tick.
        self.slack.bytes = self.slack.bytes.saturating_sub(u.device_peak);
        if !ok || u.revoked || self.target != Some(u.target) || live != Some((u.target, u.key)) {
            Finish::Discard
        } else { Finish::Stage }
    }
}

// Read-only forecast samples, never committed as camera state. The host runs
// its UNMODIFIED planner on scratch copies (including existing drift) here.
// Feed only the ordered differences to plan(), nearest horizon first.
pub enum Motion {
    Flight { focus: [f32; 3], drift: [f32; 3] },
    // Explicit map interaction with known destination in this intent. No extrapolation
    // from the old aircraft, and no forecast for an idle map or a blind cut.
    MapTarget([f32; 3]),
    None,
}
pub fn forecast(motion: Motion, mut visit: impl FnMut(u16, [f32; 3], [f32; 3])) {
    match motion {
        Motion::Flight { focus, drift } => {
            let [x, y, z] = drift;
            let speed = (x*x + y*y + z*z).sqrt();
            if !speed.is_finite() || speed <= 0.0 || !focus.iter().all(|v| v.is_finite()) {
                return;
            }
            let scale = (430.0 / speed).min(1.0);
            for ms in [200_u16, 500] {
                let dt = (ms as f32 * 0.001) * scale;
                let p = [focus[0] + x*dt, focus[1] + y*dt, focus[2] + z*dt];
                if p.iter().all(|v| v.is_finite()) { visit(ms, p, drift); }
            }
        }
        Motion::MapTarget(p) if p.iter().all(|v| v.is_finite()) => visit(200, p, [0.0; 3]),
        _ => {}
    }
}

// Optional second experiment for a blind cut: preserve FIFO and the two-result
// drain, but skip expansion of obsolete normal requests still sitting in it.
// jobs must be keyed by unique ticket, with a separate live-key dedup index.
// Every dequeued ticket, including a skipped one, yields a terminal message.
pub struct DemandTicket {
    pub id: u64,
    pub target: Target,
    pub key: Key,
    revoked: AtomicBool,
}
impl DemandTicket {
    // One Arc per successful enqueue. Never recycle ids across worker restarts.
    pub fn new(id: u64, target: Target, key: Key) -> Arc<Self> {
        Arc::new(Self { id, target, key, revoked: AtomicBool::new(false) })
    }
    // Coordinator calls before draining completions. Pass full wanted, not missing.
    pub fn reconcile(&self, target: Target, wanted: &[Key]) {
        if self.target != target || !wanted.contains(&self.key) {
            self.revoked.store(true, Ordering::Release);
        }
    }
    pub fn valid(&self) -> bool { !self.revoked.load(Ordering::Acquire) }
    pub fn expand<M>(&self, generate: impl FnOnce(Key) -> M) -> Option<M> {
        if !self.valid() { return None; }
        let mesh = generate(self.key);
        self.valid().then_some(mesh)
    }
    // Late revocation after expand() is possible. Recheck in the owner, also
    // before writing costs, active, foliage keys or any other derived state.
    pub fn accept(&self, live_id: Option<u64>, target: Target, wanted: &[Key]) -> bool {
        self.valid() && live_id == Some(self.id) && self.target == target
            && wanted.contains(&self.key)
    }
}
