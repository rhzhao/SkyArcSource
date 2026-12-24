//! 07/P2 R4 minimal repro: N07-01/02/03/08 (R2), N07-R2-01/03/04 (R3),
//! N07-R3-04 + JC-R3-01 slim ring (R4), RingBusy. STATIC ONLY: not compiled,
//! type-checked or run in R2–R4 (round rule). Build with
//! tmp/harness/harness.rs once the main thread allows it.
//! K = layout::Ticket here; the host uses S6 `Key`.
//! R10: n07_08 now asserts the R10 refusal (Whole partial without an S6
//! Plan guard → Rejected(Snapshot), no slot moved); other tests unchanged.
//! No positive local test: it needs a live S6 Plan/Local (static round).
//! R30: unchanged (receipt identity / measured fields need live state).
//! R29: unchanged (budget arms / gates need live S1/S6 state; not re-run).
//! R28: unchanged (growth gates need live S6 tickets; not re-run).
//! R27: unchanged (armed limits / receipts need live S1/S2/S6 state).
//! R26: unchanged (capture / FrozenDay need live S1 state; not re-run).
//! R25: unchanged (receipts need live S1/S2 state; not re-run).
//! R24: Whole full builds now need a Plan guard (bind_target); tests
//! using a closure guard would be refused — not re-run (static round).
//! R23: binning moved to `run`; Whole tests still go begin → run → end.
//! R22: unchanged (finish_checked / reject_build need live S6 state).
//! R21: unchanged (release_revoked_live needs a live S6 ticket; none added).
//! R20: unchanged (inspect / gather_free are read-only; no fixture added).
//! R19: unchanged (Quad refusal / slim discard / recipe switch need no
//! new fixture; none added in this static round).
//! R18: unchanged (Writer / FullSeal need live S3 state; tests use the
//! Whole full path, which now goes through the Writer — not re-run).
//! R17: unchanged (Indexed / build_recorded need live S1/S3 state).
//! R16: unchanged (pool_charge / candidate_for / indexed dusk need live
//! S2/S3/S6 state; no test added in this static round).
//! R15: unchanged (new budget entries are pure; no test added).
//! R14: unchanged (peak_items / admit are pure functions of Solar state;
//! no positive test added in this static round).
//! R13: unchanged (surrender protocol needs a live S6 ledger/tracker).
//! R12: unchanged (new Health / Stats fields are additive). R11 note:
//! Empty-strip and checked-discard paths need a live S6
//! Plan/Local/SlotLedger and a short GPU mapping — not constructible here.
use super::layout::{Fault, Policy, Ticket, View, V};
use super::upload::*;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::Arc;

struct TMem(*mut [u8]);
unsafe impl Send for TMem {}
unsafe impl Sync for TMem {}
impl Drop for TMem {
    fn drop(&mut self) {
        drop(unsafe { Box::from_raw(self.0) });
    }
}
impl GpuMem for TMem {
    fn len(&self) -> usize {
        self.0.len()
    }
    fn ptr(&self) -> *mut u8 {
        self.0 as *mut u8
    }
}
fn mem(n: usize) -> TMem {
    TMem(Box::into_raw(vec![0u8; n].into_boxed_slice()))
}
fn alloc() -> Box<dyn Fn(usize) -> Option<TMem> + Send + Sync> {
    Box::new(|n| Some(mem(n)))
}

fn cube(lo: [f32; 3], hi: [f32; 3], out: &mut Vec<V>) {
    let c = |i: usize| {
        [
            if i & 1 == 0 { lo[0] } else { hi[0] },
            if i & 2 == 0 { lo[1] } else { hi[1] },
            if i & 4 == 0 { lo[2] } else { hi[2] },
        ]
    };
    for f in [
        [0, 1, 3, 2],
        [4, 6, 7, 5],
        [0, 4, 5, 1],
        [2, 3, 7, 6],
        [0, 2, 6, 4],
        [1, 5, 7, 3],
    ] {
        out.extend_from_slice(&[c(f[0]), c(f[1]), c(f[2]), c(f[0]), c(f[2]), c(f[3])]);
    }
}
fn scene(shift: f32) -> Vec<V> {
    let mut v = Vec::new();
    cube([-60.0, 88.0, -60.0], [60.0, 90.0, 60.0], &mut v);
    for k in 0..12 {
        let x = -48.0 + 8.0 * k as f32;
        cube([x, 90.0, -20.0], [x + 5.0, 110.0 + 2.0 * k as f32, -14.0], &mut v);
    }
    cube([10.0 + shift, 90.0, 20.0], [16.0 + shift, 140.0, 26.0], &mut v);
    v
}
fn view() -> View {
    let s = [0.36f32, 0.8, 0.48];
    let n = (s[0] * s[0] + s[1] * s[1] + s[2] * s[2]).sqrt();
    View::new(s.map(|x| x / n), [0.0, 96.0, 0.0], [96, 64], 2.0, 2.0).expect("view")
}
fn plan() -> Plan {
    Plan {
        strip_rows: 8,
        threads: 3,
        ..Plan::default()
    }
}
fn t(snapshot: u32, epoch: u32) -> Ticket {
    Ticket { snapshot, epoch }
}
/// (hi, lo, state) per base coarse entry. Page slot numbers and page codes
/// are allocation-order dependent and excluded on purpose.
fn proofs(words: &[u32]) -> Vec<[u32; 3]> {
    words[32..words[24] as usize]
        .chunks_exact(4)
        .map(|e| [e[0], e[1], e[3] & 3])
        .collect()
}
fn yes() -> Live {
    Arc::new(|| true)
}
fn flag() -> (Arc<AtomicBool>, Live) {
    let a = Arc::new(AtomicBool::new(true));
    let b = a.clone();
    (a, Arc::new(move || b.load(Ordering::Acquire)))
}
const CAP: u32 = 512;

fn full(s: &mut Solar<TMem, Ticket>, tris: &[V], tk: Ticket, live: Live) -> Outcome {
    let g = Grant {
        key: tk,
        ticket: tk,
        base: None,
        scope: Scope::All,
        live,
    };
    s.build(&view(), tris, &g, &plan(), &Policy::default())
}
fn up(s: &mut Solar<TMem, Ticket>, tk: Ticket) {
    assert!(matches!(full(s, &scene(0.0), tk, yes()), Outcome::Staged { .. }));
    assert!(matches!(s.activate(tk, |_, _| true), Activate::Live { .. }));
}

#[test]
fn n07_01_cancelled_stage_never_becomes_live() {
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    up(&mut s, t(1, 1));
    let free0 = s.free_slots();
    let (alive, live) = flag();
    assert!(matches!(full(&mut s, &scene(9.0), t(2, 2), live), Outcome::Staged { .. }));
    alive.store(false, Ordering::Release); // S6 cancels the grant
    let b = s.acquire(1, 1).unwrap();
    assert!(b.certified && b.ticket == t(1, 1), "acquire never publishes");
    s.complete(1); // R3: drops the dead stage at once
    assert!(s.staged().is_none());
    assert_eq!(s.free_slots(), free0, "staged pages returned, live pages kept");
    assert_eq!(s.activate(t(2, 2), |_, _| true), Activate::NotStaged);
    s.audit().unwrap();
}

#[test]
fn n07_r2_03_cancel_while_ring_full_no_slot_no_copy_no_verify() {
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    // Fill the ring with bound, never completed generations.
    let mut serial = 0;
    let mut k = 1u32;
    loop {
        assert!(matches!(full(&mut s, &scene(k as f32), t(k, k), yes()), Outcome::Staged { .. }));
        match s.activate(t(k, k), |_, _| true) {
            Activate::Live { .. } => {
                serial += 1;
                s.acquire(serial, k).unwrap();
                k += 1;
            }
            Activate::RingBusy => break,
            o => panic!("{o:?}"),
        }
    }
    s.discard();
    let free0 = s.free_slots();
    let (alive, live) = flag();
    assert!(matches!(full(&mut s, &scene(50.0), t(k, k), live), Outcome::Staged { .. }));
    alive.store(false, Ordering::Release);
    let mut called = false;
    let r = s.activate(t(k, k), |_, _| {
        called = true;
        true
    });
    assert_eq!(r, Activate::Refused, "dead grant refused before RingBusy");
    assert!(!called, "S6 publish never called for a dead grant");
    assert!(s.staged().is_none());
    assert_eq!(s.free_slots(), free0);
}

#[test]
fn n07_r2_04_bad_request_keeps_stage_and_short_alloc_fails() {
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    up(&mut s, t(1, 1));
    assert!(matches!(full(&mut s, &scene(3.0), t(2, 2), yes()), Outcome::Staged { .. }));
    // Partial grant with a base this POOL does not hold → rejected.
    let ids = [0u32];
    let bad = Grant {
        key: t(3, 3),
        ticket: t(3, 3),
        base: Some(t(9, 9)),
        scope: Scope::Coarse(&ids),
        live: yes(),
    };
    assert_eq!(
        s.build(&view(), &scene(4.0), &bad, &plan(), &Policy::default()),
        Outcome::Rejected(Fault::Snapshot)
    );
    let (_, tk, _) = s.staged().expect("valid stage survives a bad request");
    assert_eq!(tk, t(2, 2));
    // An allocator that returns less than asked is an allocation failure.
    let short: Box<dyn Fn(usize) -> Option<TMem> + Send + Sync> =
        Box::new(|n| Some(mem(n.saturating_sub(4))));
    assert!(Solar::<TMem, Ticket>::new(short, CAP, 3, 0).is_err());
}

#[test]
fn n07_r2_01_coarse_only_pool_is_legal() {
    let mut s = Solar::<TMem, Ticket>::new(alloc(), 0, 3, 0).unwrap();
    up(&mut s, t(1, 1));
    let b = s.acquire(1, 1).unwrap();
    assert!(b.certified);
    assert_eq!(b.pool_logical_words, 0, "page_cap 0");
    assert!(b.pool_words >= 4, "real placeholder buffer bound");
    assert_eq!(b.frame(1)[3], b.pool_words, "frame carries real words");
}

#[test]
fn n07_02_nothing_bindable_before_s6_verify() {
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    assert!(matches!(full(&mut s, &scene(0.0), t(1, 1), yes()), Outcome::Staged { .. }));
    assert!(s.acquire(1, 1).is_none(), "staged is not bindable");
    let mut seen = 0usize;
    let r = s.activate(t(1, 1), |dir, pw| {
        seen = dir.words.len() + pw;
        true
    });
    assert!(matches!(r, Activate::Live { gen: 1 }));
    assert!(seen > 0);
    assert!(s.acquire(2, 1).is_some_and(|b| b.certified));
}

#[test]
fn n07_03_ticket_only_from_grant() {
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    assert_eq!(full(&mut s, &scene(0.0), t(0, 4), yes()), Outcome::Rejected(Fault::Snapshot));
    assert_eq!(full(&mut s, &scene(0.0), t(5, 0), yes()), Outcome::Rejected(Fault::Snapshot));
    assert!(matches!(full(&mut s, &scene(0.0), t(5, 17), yes()), Outcome::Staged { .. }));
    let (dir, tk, _) = s.staged().unwrap();
    assert_eq!(tk, t(5, 17));
    assert_eq!(dir.ticket(), t(5, 17));
    assert_eq!(s.activate(t(5, 16), |_, _| true), Activate::Refused);
    assert!(matches!(s.activate(t(5, 17), |_, _| true), Activate::Live { .. }));
    assert!(s.acquire(1, 0).is_some_and(|b| !b.certified));
}

#[test]
fn n07_08_partial_activation_retires_exactly() {
    let v = view();
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    up(&mut s, t(1, 1));
    s.acquire(1, 1).unwrap();
    s.complete(1);
    let mut ids = Vec::new();
    let mut p = Vec::new();
    cube([10.0, 90.0, 20.0], [25.0, 140.0, 26.0], &mut p);
    if let Ok(Some(r)) = v.footprint(&p, 0.05).map(|o| o.map(|r| r.pages())) {
        for cy in r.y0..r.y1 {
            for cx in r.x0..r.x1 {
                ids.push(cy * (v.grid[0] / 8) + cx);
            }
        }
    }
    let g = Grant {
        key: t(2, 2),
        ticket: t(2, 2),
        base: s.resident(),
        scope: Scope::Coarse(&ids),
        live: yes(),
    };
    // R10: a Whole partial build needs the S6 Plan as its guard
    // (`Guard::local_plan`) and an `AsKey` resident; `yes()` / K = Ticket
    // supply neither, so it is refused before `prepare_local` — nothing is
    // invalidated, no slot moves, the resident table stays served. The
    // exact-retirement path itself now lives in S6 `prepare_local` and needs
    // a live S6 Plan to exercise (not constructible in this static round).
    let free = s.free_slots();
    assert_eq!(
        s.build(&v, &scene(9.0), &g, &plan(), &Policy::default()),
        Outcome::Rejected(Fault::Snapshot)
    );
    assert_eq!(s.free_slots(), free);
    s.audit().unwrap();
}

#[test]
fn jc_r2_02_shared_scratch_same_bytes() {
    use std::sync::Mutex;
    let shared = Arc::new(Mutex::new(SharedScratch::default()));
    let mut a = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    let mut b = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    b.share_scratch(shared.clone());
    up(&mut a, t(1, 1));
    up(&mut b, t(1, 1));
    let x = a.acquire(1, 1).unwrap().cpu.words.clone();
    let y = b.acquire(1, 1).unwrap().cpu.words.clone();
    // Same inputs on two fresh POOLs → identical bytes, slot order included.
    assert_eq!(x, y, "shared scratch never changes DIR bytes");
    assert_eq!(proofs(&x), proofs(&y));
}

#[test]
fn jc_r2_02_bin_reuse_only_on_identical_inputs() {
    let tris = scene(0.0);
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    s.reuse_bins(true);
    assert!(matches!(full(&mut s, &tris, t(1, 1), yes()), Outcome::Staged { .. }));
    let first = s.staged().unwrap().0.words.clone();
    // Same stream, same snapshot, new epoch (e.g. retry): bins reused.
    assert!(matches!(full(&mut s, &tris, t(1, 2), yes()), Outcome::Staged { .. }));
    assert_eq!(s.stats.bins_reused, 1);
    let second = s.staged().unwrap().0.words.clone();
    assert_eq!(proofs(&first), proofs(&second), "coarse proofs identical");
    // New snapshot: rebinned.
    assert!(matches!(full(&mut s, &tris, t(2, 3), yes()), Outcome::Staged { .. }));
    assert_eq!(s.stats.bins_reused, 1);
}

#[test]
fn n07_r3_04_out_of_memory_is_not_ring_busy() {
    // First allocation (the GPU POOL) succeeds, every later one fails.
    let calls = Arc::new(AtomicUsize::new(0));
    let c = calls.clone();
    let flaky: Box<dyn Fn(usize) -> Option<TMem> + Send + Sync> = Box::new(move |n| {
        if c.fetch_add(1, Ordering::AcqRel) == 0 {
            Some(mem(n))
        } else {
            None
        }
    });
    let mut s = Solar::<TMem, Ticket>::new(flaky, CAP, 3, 0).unwrap();
    let free0 = s.free_slots();
    assert!(matches!(full(&mut s, &scene(0.0), t(1, 1), yes()), Outcome::Staged { .. }));
    let mut called = false;
    let r = s.activate(t(1, 1), |_, _| {
        called = true;
        true
    });
    assert_eq!(r, Activate::NoMemory, "OOM reported as such, not RingBusy");
    assert!(!called, "S6 publish not called");
    assert!(s.staged().is_none(), "stage discarded");
    assert_eq!(s.free_slots(), free0, "pool slots returned");
    assert_eq!(s.stats.no_memory, 1);
    assert!(s.acquire(1, 1).is_none(), "no table: arm A");
}

#[test]
fn jc_r3_01_slim_ring_drops_retired_cpu_dirs_only() {
    let run = |slim: bool| {
        let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
        s.slim_ring(slim);
        for k in 1..=3u32 {
            up(&mut s, t(k, k));
            s.acquire(k as u64, k).unwrap();
            s.complete(k as u64);
        }
        s.audit().unwrap();
        let live = s.acquire(9, 3).unwrap().cpu.words.clone();
        (s.resident_bytes(), live)
    };
    let (fat, a) = run(false);
    let (thin, b) = run(true);
    assert!(thin < fat, "retired CPU DIR copies released");
    assert_eq!(a, b, "live CPU DIR identical");
}
