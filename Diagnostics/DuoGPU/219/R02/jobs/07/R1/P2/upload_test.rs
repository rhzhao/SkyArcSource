//! 07/P2 CPU self-test. Builds against the real P1 layout, C02 light07,
//! S1 upper, S2 lower and S3 index sources (see harness.rs). No GPU, no cargo.
use super::index;
use super::layout::{self, DirBuf, Dirty, Policy, PoolBuf, Rect, View, PAGE_SIDE, V};
use super::upload::*;
use std::sync::atomic::{AtomicUsize, Ordering};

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
fn gpu_words(m: &TMem) -> Vec<u32> {
    let b = unsafe { std::slice::from_raw_parts(m.ptr() as *const u32, m.len() / 4) };
    b.to_vec()
}

struct Rng(u64);
impl Rng {
    fn f(&mut self) -> f32 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 40) as f32 / (1u64 << 24) as f32
    }
}

/// Axis-aligned box as 12 triangles (both windings present, like the city).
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
fn city(seed: u64, n: usize) -> Vec<[[f32; 3]; 2]> {
    let mut r = Rng(seed);
    (0..n)
        .map(|_| {
            let x = r.f() * 100.0 - 50.0;
            let z = r.f() * 100.0 - 50.0;
            let w = 3.0 + r.f() * 12.0;
            let d = 3.0 + r.f() * 12.0;
            let h = 4.0 + r.f() * 40.0;
            [[x, 90.0, z], [x + w, 90.0 + h, z + d]]
        })
        .collect()
}
fn tris(boxes: &[[[f32; 3]; 2]]) -> Vec<V> {
    let mut v = Vec::new();
    // Ground slab so many cells have a full-cover caster.
    cube([-60.0, 88.0, -60.0], [60.0, 90.0, 60.0], &mut v);
    for b in boxes {
        cube(b[0], b[1], &mut v);
    }
    v
}
fn view() -> View {
    let s = [0.36f32, 0.8, 0.48];
    let n = (s[0] * s[0] + s[1] * s[1] + s[2] * s[2]).sqrt();
    let s = s.map(|x| x / n);
    View::new(s, [0.0, 96.0, 0.0], [96, 64], 2.0, 2.0).expect("view")
}
fn plan(rows: u32, threads: usize) -> Plan {
    Plan {
        strip_rows: rows,
        threads,
        window: 4,
        focus_row: None,
        first_publish: 0,
    }
}
const CAP: u32 = 512;
const SNAP: u32 = 7;

/// Reference: every strip gets the FULL caster list, serial, same order.
fn reference(v: &View, t: &[V], rows: u32, snap: u32) -> (Vec<u32>, Vec<u32>) {
    let mut dir = DirBuf::new(v, snap, 1, CAP, 0).unwrap();
    let mut pool = PoolBuf::new(CAP).unwrap();
    let mut dirty = Dirty::default();
    let [w, h] = v.grid;
    for y in (0..h).step_by(rows as usize) {
        let r = Rect {
            x0: 0,
            y0: y,
            x1: w,
            y1: (y + rows).min(h),
        };
        let mut hi = vec![0.0; r.w() * r.h()];
        let mut lo = hi.clone();
        index::raster_strip(v, t, r, &mut hi, &mut lo).unwrap();
        index::index_strip(
            dir.ticket(),
            r,
            &hi,
            &lo,
            &mut dir,
            &mut pool,
            &Policy::default(),
            &mut dirty,
        )
        .unwrap();
    }
    dir.seal_header();
    (dir.words, pool.words)
}

/// Decoded per fine cell: (state, coarse hi, coarse lo, Some(page hi, lo, valid bit)).
fn decode(dir: &[u32], pool: &[u32], v: &View) -> Vec<(u32, u32, u32, Option<(u32, u32, bool)>)> {
    let [w, h] = v.grid;
    let cw = w / PAGE_SIDE;
    let mut out = Vec::new();
    for fy in 0..h {
        for fx in 0..w {
            let ci = ((fy >> 3) * cw + (fx >> 3)) as usize;
            let e = &dir[layout::HEAD_WORDS + 4 * ci..][..4];
            let state = e[3] & 3;
            let page = if state != 0 && e[2] != 0 {
                let p = &pool[(e[2] - 1) as usize * layout::PAGE_WORDS..][..layout::PAGE_WORDS];
                assert_eq!(p[0], e[3] >> 2, "page code / seal");
                let k = ((fy & 7) * 8 + (fx & 7)) as usize;
                let valid = (((p[2] as u64) | ((p[3] as u64) << 32)) >> k) & 1 == 1;
                Some((p[4 + 2 * k], p[5 + 2 * k], valid))
            } else {
                None
            };
            out.push((state, e[0], e[1], page));
        }
    }
    out
}

fn live_words(s: &mut Solar<TMem>, serial: u64, snap: u32) -> (Vec<u32>, Vec<u32>) {
    let b = s.acquire(serial, snap).expect("live table");
    assert!(b.certified, "pair of this snapshot");
    assert_eq!(b.snapshot, snap);
    (gpu_words(b.dir), gpu_words(b.pool))
}

#[test]
fn p2_parallel_bands_equal_full_input_serial() {
    let v = view();
    let t = tris(&city(11, 40));
    let (rd, rp) = reference(&v, &t, 8, SNAP);
    // The fixture must exercise every state and real fine pages.
    let dec = decode(&rd, &rp, &v);
    for st in 1..=3 {
        assert!(
            dec.iter().any(|c| c.0 == st),
            "state {st} absent from fixture"
        );
    }
    assert!(
        dec.iter().filter(|c| c.3.is_some()).count() > 256,
        "too few paged cells"
    );
    for (rows, threads) in [(8, 1), (8, 4), (8, 7), (16, 3)] {
        let mut s = Solar::new(alloc(), CAP, 0).unwrap();
        let o = s.build(
            &v,
            &t,
            SNAP,
            Scope::All,
            &plan(rows, threads),
            &Policy::default(),
            &|| true,
        );
        assert!(matches!(o, Outcome::Published { faulted: 0, .. }), "{o:?}");
        let (d, p) = live_words(&mut s, 1, SNAP);
        if rows == 8 {
            // Same strip order and allocation order → identical bytes.
            assert_eq!(d, rd, "DIR bytes rows={rows} threads={threads}");
            assert_eq!(p, rp, "POOL bytes rows={rows} threads={threads}");
        }
        assert_eq!(
            decode(&d, &p, &v),
            decode(&rd, &rp, &v),
            "decoded rows={rows} threads={threads}"
        );
        s.audit().unwrap();
    }
}

#[test]
fn p2_incremental_equals_full_rebuild_and_uploads_less() {
    let v = view();
    let a = city(5, 30);
    let mut b = a.clone();
    // Move box 3 across the block, delete box 5, add a new tower.
    let old3 = b[3];
    b[3][0][0] += 20.0;
    b[3][1][0] += 20.0;
    let old5 = b.remove(5);
    let new = [[10.0, 90.0, -30.0], [16.0, 150.0, -24.0]];
    b.push(new);
    let (ta, tb) = (tris(&a), tris(&b));
    let mut s = Solar::new(alloc(), CAP, 0).unwrap();
    let full = s.build(
        &v,
        &ta,
        1,
        Scope::All,
        &plan(8, 4),
        &Policy::default(),
        &|| true,
    );
    let Outcome::Published {
        bytes: full_bytes, ..
    } = full
    else {
        panic!("{full:?}")
    };
    s.acquire(1, 1).unwrap();
    s.complete(1);
    // S6 role: old ∪ new ∪ swept footprints, padded, as coarse ids.
    let mut rects = Vec::new();
    let fp = |bx: [[f32; 3]; 2]| {
        let mut p = Vec::new();
        cube(bx[0], bx[1], &mut p);
        v.footprint(&p, 0.05)
    };
    let mut swept = old3;
    swept[1][0] = b[3][1][0];
    for bx in [old3, b[3], swept, old5, new] {
        if let Some(r) = fp(bx) {
            rects.push(r.pages());
        }
    }
    let cw = v.grid[0] / 8;
    let mut ids: Vec<u32> = Vec::new();
    for r in rects {
        for cy in r.y0..r.y1 {
            for cx in r.x0..r.x1 {
                ids.push(cy * cw + cx);
            }
        }
    }
    ids.sort_unstable();
    ids.dedup();
    let o = s.build(
        &v,
        &tb,
        2,
        Scope::Coarse(&ids),
        &plan(8, 4),
        &Policy::default(),
        &|| true,
    );
    let Outcome::Published {
        bytes: inc_bytes, ..
    } = o
    else {
        panic!("{o:?}")
    };
    let (d, p) = live_words(&mut s, 2, 2);
    let (rd, rp) = reference(&v, &tb, 8, 2);
    assert_eq!(
        decode(&d, &p, &v),
        decode(&rd, &rp, &v),
        "incremental == full rebuild"
    );
    assert!(
        inc_bytes < full_bytes,
        "incremental {inc_bytes} vs full {full_bytes}"
    );
    // Old snapshot no longer binds; new does.
    assert!(s.acquire(3, 1).map_or(true, |b| !b.certified));
    s.audit().unwrap();
}

#[test]
fn p2_reclaim_waits_for_last_gpu_use() {
    let v = view();
    let a = city(9, 30);
    let mut s = Solar::new(alloc(), CAP, 0).unwrap();
    s.build(
        &v,
        &tris(&a),
        1,
        Scope::All,
        &plan(8, 2),
        &Policy::default(),
        &|| true,
    );
    s.acquire(1, 1).unwrap(); // frame 1 reads gen 1, not completed yet
    let free_after_gen1 = s.free_slots();
    // New snapshot, full rebuild: every gen-1 slot becomes an orphan.
    let mut b = a.clone();
    b[0][1][1] += 30.0;
    s.build(
        &v,
        &tris(&b),
        2,
        Scope::All,
        &plan(8, 2),
        &Policy::default(),
        &|| true,
    );
    let released_before = s.stats.released_slots;
    s.audit().unwrap();
    assert_eq!(s.stats.released_slots, released_before);
    assert!(
        s.free_slots() < free_after_gen1,
        "gen-1 slots must still be held"
    );
    s.complete(1);
    // Frame 1 done, but the AS is still at snapshot 1: gen 1 stays pinned as
    // the previous consistent pair and must still bind.
    assert_eq!(s.stats.released_slots, released_before, "prev pinned");
    assert!(
        s.acquire(2, 1).is_some_and(|b| b.certified),
        "old AS keeps its table"
    );
    s.complete(2);
    assert_eq!(s.stats.released_slots, released_before);
    // AS swaps to snapshot 2: frame 3 binds gen 2, gen 1 unpinned.
    assert!(s.acquire(3, 2).is_some_and(|b| b.certified));
    assert!(
        s.acquire(4, 1).map_or(true, |b| !b.certified),
        "old snapshot no longer served"
    );
    assert_eq!(
        s.stats.released_slots, released_before,
        "nothing freed before completion"
    );
    s.complete(3);
    assert!(
        s.stats.released_slots > released_before,
        "released after the last use of gen 1 completed"
    );
    s.audit().unwrap();
}

#[test]
fn p2_ring_busy_defers_then_pumps() {
    let v = view();
    let t = tris(&city(3, 10));
    let mut s = Solar::new(alloc(), CAP, 0).unwrap();
    let mut serial = 0;
    let mut pending = false;
    for snap in 1..=6u32 {
        let o = s.build(
            &v,
            &t,
            snap,
            Scope::All,
            &plan(16, 2),
            &Policy::default(),
            &|| true,
        );
        if let Outcome::Pending { .. } = o {
            pending = true;
            break;
        }
        serial += 1;
        s.acquire(serial, snap).unwrap(); // never completed
    }
    assert!(
        pending,
        "ring must fill while every generation is in flight"
    );
    let g = s.live_generation();
    s.complete(serial);
    serial += 1;
    // pump happens inside acquire; the pending snapshot is now live.
    let last = s.cpu_dir().map(|d| d.words[16]);
    assert!(s
        .acquire(serial, last.unwrap() + 1)
        .is_some_and(|b| b.certified));
    assert_ne!(s.live_generation(), g);
    s.audit().unwrap();
}

#[test]
fn p2_cancel_leaves_live_and_pool_untouched() {
    let v = view();
    let t = tris(&city(21, 40));
    let mut s = Solar::new(alloc(), CAP, 0).unwrap();
    s.build(
        &v,
        &t,
        1,
        Scope::All,
        &plan(8, 3),
        &Policy::default(),
        &|| true,
    );
    let (d0, p0) = live_words(&mut s, 1, 1);
    s.complete(1);
    let free0 = s.free_slots();
    let g0 = s.live_generation();
    let calls = AtomicUsize::new(0);
    let guard = || calls.fetch_add(1, Ordering::Relaxed) < 6;
    let o = s.build(
        &v,
        &t,
        2,
        Scope::All,
        &plan(8, 3),
        &Policy::default(),
        &guard,
    );
    assert_eq!(o, Outcome::Cancelled);
    assert_eq!(s.live_generation(), g0);
    assert_eq!(s.free_slots(), free0, "aborted candidate slots returned");
    let (d1, p1) = live_words(&mut s, 2, 1);
    assert_eq!(d1, d0);
    assert_eq!(p1, p0, "no GPU-visible byte written by a cancelled build");
    assert!(
        s.acquire(3, 2).map_or(true, |b| !b.certified),
        "stale ticket never published"
    );
    s.audit().unwrap();
}

#[test]
fn p2_progressive_publish_then_final() {
    let v = view();
    let t = tris(&city(17, 40));
    let mut s = Solar::new(alloc(), CAP, 0).unwrap();
    let mut p = plan(8, 3);
    p.focus_row = Some(40);
    p.first_publish = 2;
    let o = s.build(&v, &t, 1, Scope::All, &p, &Policy::default(), &|| true);
    let Outcome::Published { gen, .. } = o else {
        panic!("{o:?}")
    };
    assert_eq!(gen, 2, "intermediate gen 1, final gen 2");
    let (d, pw) = live_words(&mut s, 1, 1);
    let (rd, rp) = reference(&v, &t, 8, 1);
    assert_eq!(decode(&d, &pw, &v), decode(&rd, &rp, &v));
    s.audit().unwrap();
}

#[test]
fn p2_rejects_bad_input_and_keeps_live() {
    let v = view();
    let t = tris(&city(2, 5));
    let mut s = Solar::new(alloc(), CAP, 0).unwrap();
    s.build(
        &v,
        &t,
        1,
        Scope::All,
        &plan(8, 2),
        &Policy::default(),
        &|| true,
    );
    let g = s.live_generation();
    let mut bad = t.clone();
    bad[4][1] = f32::NAN;
    assert!(matches!(
        s.build(
            &v,
            &bad,
            2,
            Scope::All,
            &plan(8, 2),
            &Policy::default(),
            &|| true
        ),
        Outcome::Rejected(_)
    ));
    assert!(matches!(
        s.build(
            &v,
            &t,
            2,
            Scope::All,
            &plan(12, 2),
            &Policy::default(),
            &|| true
        ),
        Outcome::Rejected(_)
    ));
    assert_eq!(s.live_generation(), g);
    assert!(s.acquire(1, 1).is_some_and(|b| b.certified));
}

#[test]
fn p2_shared_build_does_not_block_frames() {
    use std::sync::atomic::AtomicBool;
    use std::sync::Mutex;
    let v = view();
    let a = city(31, 60);
    let cell = Mutex::new(Solar::new(alloc(), CAP, 0).unwrap());
    let o = Solar::build_shared(
        &cell,
        &v,
        &tris(&a),
        1,
        Scope::All,
        &plan(8, 2),
        &Policy::default(),
        &|| true,
    );
    assert!(matches!(o, Outcome::Published { .. }));
    let mut b = a.clone();
    b[2][1][1] += 25.0;
    let tb = tris(&b);
    let done = AtomicBool::new(false);
    let frames = AtomicUsize::new(0);
    std::thread::scope(|sc| {
        sc.spawn(|| {
            let mut serial = 0u64;
            // Frame loop: the AS stays at snapshot 1 until the build returns.
            while !done.load(Ordering::Acquire) {
                serial += 1;
                let mut s = cell.lock().unwrap();
                assert!(
                    s.acquire(serial, 1).is_some_and(|b| b.certified),
                    "old consistent pair stays bound"
                );
                s.audit().unwrap();
                s.complete(serial.saturating_sub(2));
                frames.fetch_add(1, Ordering::Relaxed);
            }
            let mut s = cell.lock().unwrap();
            s.complete(serial);
            s.audit().unwrap();
        });
        let mut p = plan(8, 3);
        p.first_publish = 3;
        // Full rebuild for snapshot 2 while frames run.
        let o = Solar::build_shared(
            &cell,
            &v,
            &tb,
            2,
            Scope::All,
            &p,
            &Policy::default(),
            &|| true,
        );
        assert!(
            matches!(o, Outcome::Published { .. } | Outcome::Pending { .. }),
            "{o:?}"
        );
        done.store(true, Ordering::Release);
    });
    let mut s = cell.lock().unwrap();
    // After the AS swap the new pair binds and equals a full serial build.
    let (d, pw) = live_words(&mut s, 1 << 40, 2);
    let (rd, rp) = reference(&v, &tb, 8, 2);
    assert_eq!(decode(&d, &pw, &v), decode(&rd, &rp, &v));
    assert!(frames.load(Ordering::Relaxed) > 0);
    s.audit().unwrap();
}

#[test]
fn p2_second_job_is_busy() {
    let v = view();
    let t = tris(&city(4, 10));
    let mut s = Solar::new(alloc(), CAP, 0).unwrap();
    let job = s
        .begin(&v, &t, 1, Scope::All, &plan(8, 1), &|| true)
        .ok()
        .unwrap();
    assert!(matches!(
        s.begin(&v, &t, 1, Scope::All, &plan(8, 1), &|| true),
        Err(Outcome::Busy)
    ));
    assert_eq!(
        s.end(job, Err(Outcome::Cancelled), &|| true),
        Outcome::Cancelled
    );
    assert!(s
        .begin(&v, &t, 1, Scope::All, &plan(8, 1), &|| true)
        .is_ok());
}
