//! 07/P2 R2 minimal repro for N07-01/02/03/08 and RingBusy. STATIC ONLY:
//! not compiled or run in R2 (round rule). Build with tmp/harness/harness.rs
//! once the main thread allows `rustc --test`. K = layout::Ticket here; the
//! host uses S6 `Key`.
use super::layout::{Policy, Ticket, View, V};
use super::upload::*;
use std::sync::atomic::{AtomicBool, Ordering};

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
fn alloc() -> Box<dyn Fn(usize) -> Option<TMem> + Send + Sync> {
    Box::new(|n| Some(TMem(Box::into_raw(vec![0u8; n].into_boxed_slice()))))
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
        cube(
            [x, 90.0, -20.0],
            [x + 5.0, 110.0 + 2.0 * k as f32, -14.0],
            &mut v,
        );
    }
    cube(
        [10.0 + shift, 90.0, 20.0],
        [16.0 + shift, 140.0, 26.0],
        &mut v,
    );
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
const CAP: u32 = 512;

fn full(s: &mut Solar<TMem, Ticket>, tris: &[V], tk: Ticket, live: &dyn Guard) -> Outcome {
    let g = Grant {
        key: tk,
        ticket: tk,
        base: None,
        scope: Scope::All,
        live,
    };
    s.build(&view(), tris, &g, &plan(), &Policy::default())
}

#[test]
fn n07_01_cancelled_stage_never_becomes_live() {
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    assert!(matches!(
        full(&mut s, &scene(0.0), t(1, 1), &|| true),
        Outcome::Staged { .. }
    ));
    assert!(matches!(
        s.activate(t(1, 1), |_, _| true),
        Activate::Live { .. }
    ));
    let free0 = s.free_slots();
    let alive = AtomicBool::new(true);
    let live = || alive.load(Ordering::Acquire);
    assert!(matches!(
        full(&mut s, &scene(9.0), t(2, 2), &live),
        Outcome::Staged { .. }
    ));
    alive.store(false, Ordering::Release); // S6 cancels the grant
    for serial in 1..5 {
        // acquire never publishes; the old pair stays the only bindable one
        let b = s.acquire(serial, 1).unwrap();
        assert!(b.certified && b.ticket == t(1, 1));
        s.complete(serial);
    }
    // S6 publish refuses a stale ticket → verify false → discarded
    assert_eq!(s.activate(t(2, 2), |_, _| false), Activate::Refused);
    assert!(s.staged().is_none());
    assert_eq!(
        s.free_slots(),
        free0,
        "staged pages returned, live pages kept"
    );
    s.audit().unwrap();
}

#[test]
fn n07_02_nothing_bindable_before_s6_verify() {
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    assert!(matches!(
        full(&mut s, &scene(0.0), t(1, 1), &|| true),
        Outcome::Staged { .. }
    ));
    assert!(s.acquire(1, 1).is_none(), "staged is not bindable");
    let mut seen = 0usize;
    let r = s.activate(t(1, 1), |dir, pw| {
        seen = dir.words.len() + pw;
        true
    });
    assert!(matches!(r, Activate::Live { gen: 1 }));
    assert!(seen > 0, "S6 saw the private DIR before the flip");
    assert!(s.acquire(2, 1).is_some_and(|b| b.certified));
}

#[test]
fn n07_03_ticket_only_from_grant() {
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    assert_eq!(
        full(&mut s, &scene(0.0), t(0, 4), &|| true),
        Outcome::Rejected(layout_fault_snapshot())
    );
    assert_eq!(
        full(&mut s, &scene(0.0), t(5, 0), &|| true),
        Outcome::Rejected(layout_fault_snapshot())
    );
    assert!(matches!(
        full(&mut s, &scene(0.0), t(5, 17), &|| true),
        Outcome::Staged { .. }
    ));
    let (dir, tk, _) = s.staged().unwrap();
    assert_eq!(tk, t(5, 17));
    assert_eq!(
        dir.ticket(),
        t(5, 17),
        "DIR carries the S6 epoch, no private counter"
    );
    assert_eq!(
        s.activate(t(5, 16), |_, _| true),
        Activate::Refused,
        "wrong ticket"
    );
    assert!(matches!(
        s.activate(t(5, 17), |_, _| true),
        Activate::Live { .. }
    ));
    assert!(
        s.acquire(1, 0).is_some_and(|b| !b.certified),
        "snapshot 0 never certified"
    );
}
fn layout_fault_snapshot() -> super::layout::Fault {
    super::layout::Fault::Snapshot
}

#[test]
fn n07_08_partial_activation_retires_exactly() {
    let v = view();
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    full(&mut s, &scene(0.0), t(1, 1), &|| true);
    s.activate(t(1, 1), |_, _| true);
    s.acquire(1, 1).unwrap();
    s.complete(1);
    // Move the tower: dirty = old ∪ new ∪ swept footprints as coarse ids.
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
    let base = s.resident();
    let g = Grant {
        key: t(2, 2),
        ticket: t(2, 2),
        base,
        scope: Scope::Coarse(&ids),
        live: &|| true,
    };
    assert!(matches!(
        s.build(&v, &scene(9.0), &g, &plan(), &Policy::default()),
        Outcome::Staged { .. }
    ));
    assert!(matches!(
        s.activate(t(2, 2), |_, _| true),
        Activate::Live { .. }
    ));
    s.acquire(2, 2).unwrap(); // AS swapped: gen 1 unpinned
    s.complete(2);
    // Every slot is either named by the live DIR or free: no leak.
    let named = {
        let b = s.acquire(3, 2).unwrap();
        b.cpu.words[32..b.cpu.words[24] as usize]
            .chunks_exact(4)
            .filter(|e| e[2] != 0)
            .count()
    };
    s.complete(3);
    assert_eq!(s.free_slots() + named, CAP as usize);
    s.audit().unwrap();
}

#[test]
fn ring_busy_does_not_call_verify() {
    let mut s = Solar::<TMem, Ticket>::new(alloc(), CAP, 3, 0).unwrap();
    let mut serial = 0;
    let mut busy = false;
    for k in 1..=8u32 {
        full(&mut s, &scene(k as f32), t(k, k), &|| true);
        let mut called = false;
        match s.activate(t(k, k), |_, _| {
            called = true;
            true
        }) {
            Activate::RingBusy => {
                assert!(
                    !called,
                    "S6 publish must not run when the flip cannot happen"
                );
                busy = true;
                break;
            }
            Activate::Live { .. } => {}
            o => panic!("{o:?}"),
        }
        serial += 1;
        s.acquire(serial, k).unwrap(); // bound, never completed
    }
    assert!(busy);
}
