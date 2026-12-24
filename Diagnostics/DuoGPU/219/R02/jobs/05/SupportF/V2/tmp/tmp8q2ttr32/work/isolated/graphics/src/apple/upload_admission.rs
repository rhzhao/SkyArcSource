//! Independent CPU model. Does not run on the renderer, own GPU resources,
//! issue requests or decide visibility. Inputs are immutable, original-order
//! *successful* uploads after the original plan/retention checks.
//! Never reserve by counting hits in a previous frame or projecting a camera.
pub const LIMIT: u64 = 112 * 1024 * 1024;
pub const SLOTS: usize = 168;
// detailed_map: 65x65 Vertex entries, plus at least one padded index word.
// Conservative floor, not an estimate of one item's charge or its RAM size.
pub const MIN_CHARGE: u64 = 65 * 65 * 44 + 4;

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub enum Mode {
    #[default]
    Off,
    OneTail,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Arm {
    A,
    FS,
    F,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Epoch {
    pub world: u64,
    pub stream: u64,
    pub period: u8,
    pub arm: Arm,
    pub library: [u8; 32], // exact F1 R2 source for this arm and period
    pub config: u64,       // pinned quality, camera mode, resources and algorithm
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Upload {
    pub world: u64,
    pub stream: u64,
    pub tile: u16,
    pub version: u64,
    pub sequence: u64, // original successful completion order, globally monotone
    pub charge: u64,   // residency charge, NOT a traffic measurement
    pub owned: u64,    // independent upper bound on held CPU allocation
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Step<'a> {
    pub serial: u64,
    pub attempt: u64,
    pub snapshot: u64, // immutable exact per-frame dependency and selection epoch
    pub regular: bool, // false for settle, capture, diagnostics, map or preview
    // After original evictions, before the original fresh successes. The second
    // step already includes the reserved virtual resident. No double charging.
    pub resident: u64,
    pub slots: usize,
    pub limit: u64,
    pub fresh: &'a [Upload],
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Pair<'a> {
    pub epoch: Epoch,
    pub now: Step<'a>,
    pub next: Step<'a>,
    pub pressure: bool,
}

// Each group must explicitly attest no use. "No main draw" alone proves none
// of the other groups. Done and needed are distinct, unknown always vetoes.
pub const MAIN_AND_LOD: u16 = 1;
pub const MIRROR_GLASS_WATER: u16 = 2;
pub const LEAVES_AND_CASTERS: u16 = 4;
pub const LIGHTS_AND_INDIRECT: u16 = 8;
pub const RT_GEOMETRY_AND_HITS: u16 = 16;
pub const SHARED_MATERIAL: u16 = 32;
pub const SEAMS_AND_EDIT_SWEEP: u16 = 64;
pub const SIMULATION_AND_COLLISION: u16 = 128;
pub const PUBLISH_AND_OBSERVERS: u16 = 256;
pub const ALL: u16 = MAIN_AND_LOD
    | MIRROR_GLASS_WATER
    | LEAVES_AND_CASTERS
    | LIGHTS_AND_INDIRECT
    | RT_GEOMETRY_AND_HITS
    | SHARED_MATERIAL
    | SEAMS_AND_EDIT_SWEEP
    | SIMULATION_AND_COLLISION
    | PUBLISH_AND_OBSERVERS;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Reservation<'a> {
    // Exact, non-predicted, externally guaranteed next input and slot. Must
    // exist BEFORE any action. 221's try_recv() cannot provide this contract.
    pub pair: Pair<'a>,
    pub unused: Upload,
    pub checked: u16,
    pub needed: u16,
    pub next_slot_reserved: bool,
    pub virtual_active_unchanged: bool, // includes keep, costs, jobs, pending
    pub memory_reserved: u64,           // separate headroom after in-flight and queue costs
    pub output_backed: bool,            // guaranteed storage for both complete generations
}
#[derive(Debug, PartialEq, Eq)]
pub enum Stop {
    Stale,
    Invalid,
    Capacity,
    Incomplete,
}

fn sum(step: Step<'_>, epoch: Epoch) -> Result<u64, Stop> {
    if epoch.world == 0
        || epoch.stream == 0
        || epoch.period > 1
        || epoch.library == [0; 32]
        || epoch.config == 0
    {
        return Err(Stop::Invalid);
    }
    if step.serial == 0 || step.attempt == 0 || step.snapshot == 0 {
        return Err(Stop::Invalid);
    }
    if step.limit > LIMIT || step.fresh.len() > 2 || step.slots > SLOTS - step.fresh.len() {
        return Err(Stop::Capacity);
    }
    let mut charge = 0u64;
    for t in step.fresh {
        if t.world != epoch.world || t.stream != epoch.stream {
            return Err(Stop::Stale);
        }
        if t.tile >= 48 * 48
            || t.version == 0
            || t.sequence == 0
            || t.charge < MIN_CHARGE
            || t.charge % 4 != 0
        {
            return Err(Stop::Invalid);
        }
        charge = charge.checked_add(t.charge).ok_or(Stop::Capacity)?;
    }
    if step.resident.checked_add(charge).ok_or(Stop::Capacity)? > step.limit {
        return Err(Stop::Capacity);
    }
    Ok(charge)
}

// Necessary optimistic bound from anonymous per-frame aggregates, with
// exactly two positions per step and no borrowing from outside the pair.
// a suffix x must satisfy next+x < now, and both original items must exist.
pub fn anonymous_ceiling(n: usize, now: u64, m: usize, next: u64) -> u64 {
    if n != 2
        || m > 1
        || now % 4 != 0
        || next % 4 != 0
        || (m == 0) != (next == 0)
        || (m == 1 && next < MIN_CHARGE)
        || now > LIMIT
        || next > LIMIT
    {
        return 0;
    }
    let x = now.saturating_sub(MIN_CHARGE.max(next + 4));
    if x >= MIN_CHARGE {
        x
    } else {
        0
    }
}

#[derive(Debug)]
pub struct Plan<'a> {
    pair: Pair<'a>,
    hold: Option<Reservation<'a>>,
}
#[derive(Debug)]
pub struct Output<'a> {
    pub first: &'a [Upload],
    pub carried: Option<Upload>, // first item of second step, always drained
    pub second: &'a [Upload],
}
impl<'a> Output<'a> {
    pub fn later(&self) -> impl Iterator<Item = Upload> + '_ {
        self.carried.into_iter().chain(self.second.iter().copied())
    }
}

pub fn plan<'a>(
    mode: Mode,
    p: Pair<'a>,
    reservation: Option<Reservation<'a>>,
) -> Result<Plan<'a>, Stop> {
    let e = p.epoch;
    if p.now.serial.checked_add(1) != Some(p.next.serial)
        || p.now.attempt.checked_add(1) != Some(p.next.attempt)
    {
        return Err(Stop::Invalid);
    }
    let a = sum(p.now, e)?;
    let b = sum(p.next, e)?;
    let mut prev = 0;
    let mut seen = [0u16; 4];
    for (i, t) in p.now.fresh.iter().chain(p.next.fresh).enumerate() {
        if t.sequence <= prev || seen[..i].contains(&t.tile) {
            return Err(Stop::Invalid);
        }
        prev = t.sequence;
        seen[i] = t.tile;
    }
    let hold = reservation.filter(|r| {
        if mode != Mode::OneTail
            || !p.pressure
            || !p.now.regular
            || !p.next.regular
            || p.now.limit != p.next.limit
            || r.pair != p
            || !r.next_slot_reserved
            || !r.virtual_active_unchanged
            || !r.output_backed
            || r.checked != ALL
            || r.needed != 0
        {
            return false;
        }
        let cap = anonymous_ceiling(p.now.fresh.len(), a, p.next.fresh.len(), b);
        let x = r.unused;
        cap != 0
            && p.now.fresh.last() == Some(&x)
            && x.charge <= cap
            && x.owned >= MIN_CHARGE - 4
            && x.owned >= (x.charge * 44).div_ceil(60)
            && p.next.slots <= p.now.slots + p.now.fresh.len()
            && p.next.resident <= p.now.resident + a
            && x.owned <= r.memory_reserved
            && p.next.slots > 0
            && p.next.resident >= x.charge
    });
    Ok(Plan { pair: p, hold })
}

impl<'a> Plan<'a> {
    // Single-use transaction over TWO snapshotted steps. Complete validation
    // before exposing an output. No outstanding debt is fed into another
    // pair. A failure emits no partial schedule, not even the first prefix.
    fn finish(
        self,
        live: Pair<'a>,
        confirmed: Option<Reservation<'a>>,
        both_complete: bool,
    ) -> Result<Output<'a>, Stop> {
        if live != self.pair {
            return Err(Stop::Stale);
        }
        if !both_complete {
            return Err(Stop::Incomplete);
        }
        if self.hold.is_some() && self.hold != confirmed {
            return Err(Stop::Stale);
        }
        let carried = self.hold.map(|r| r.unused);
        let k = live.now.fresh.len() - usize::from(carried.is_some());
        Ok(Output {
            first: &live.now.fresh[..k],
            carried,
            second: live.next.fresh,
        })
    }
}

// One ledger per immutable stream epoch. Feed disjoint consecutive pairs, any
// trailing singleton bypasses scheduling. A canceled pair does not advance
// this cursor. Never replay it after a revision: retire the old ledger.
#[derive(Debug, Default)]
pub struct Ledger {
    epoch: Option<Epoch>,
    last_serial: u64,
    last_attempt: u64,
    last_sequence: u64,
}
impl Ledger {
    // No reservation, no lookahead or last input: drain the ordinary head.
    // This lets a disjoint pair start on either parity without skipping work.
    pub fn pass<'a>(
        &mut self,
        e: Epoch,
        s: Step<'a>,
        complete: bool,
    ) -> Result<&'a [Upload], Stop> {
        if !complete {
            return Err(Stop::Incomplete);
        }
        if self.epoch.is_some_and(|old| {
            old != e
                || self.last_serial.checked_add(1) != Some(s.serial)
                || self.last_attempt.checked_add(1) != Some(s.attempt)
        }) {
            return Err(Stop::Stale);
        }
        sum(s, e)?;
        let mut seq = self.last_sequence;
        for (i, t) in s.fresh.iter().enumerate() {
            if seq >= t.sequence || (i == 1 && t.tile == s.fresh[0].tile) {
                return Err(Stop::Invalid);
            }
            seq = t.sequence;
        }
        self.last_sequence = seq;
        self.epoch = Some(e);
        self.last_serial = s.serial;
        self.last_attempt = s.attempt;
        Ok(s.fresh)
    }

    pub fn commit<'a>(
        &mut self,
        mode: Mode,
        plan: Plan<'a>,
        live: Pair<'a>,
        confirmed: Option<Reservation<'a>>,
        both_complete: bool,
    ) -> Result<Output<'a>, Stop> {
        if (mode == Mode::Off && plan.hold.is_some())
            || self.epoch.is_some_and(|e| {
                e != live.epoch
                    || self.last_serial.checked_add(1) != Some(live.now.serial)
                    || self.last_attempt.checked_add(1) != Some(live.now.attempt)
            })
        {
            return Err(Stop::Stale);
        }
        let out = plan.finish(live, confirmed, both_complete)?;
        let mut seq = self.last_sequence;
        for t in out.first.iter().copied().chain(out.later()) {
            if t.sequence <= seq {
                return Err(Stop::Stale);
            }
            seq = t.sequence;
        }
        self.last_sequence = seq;
        self.epoch = Some(live.epoch);
        self.last_serial = live.next.serial;
        self.last_attempt = live.next.attempt;
        Ok(out)
    }
}
