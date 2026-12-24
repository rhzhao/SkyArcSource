//! C05 R5 · joint test (R6): this round static Publisher with the newest real
//! C01 budget219.rs (C01 R5), in place. CPU only.
//!   rustc --edition 2021 --test static/joint_test.rs -o tmp/joint && tmp/joint --nocapture
#[path = "../../../R10/C01/budget219.rs"]
#[allow(dead_code)]
mod c01;
#[path = "src/c05_world.rs"]
#[allow(dead_code)]
mod c05;

use c01::{Bind, Class, How, Ledger, Limits, Outcome, Owner, Snap, Track, Verdict};
use c05::{Delta, Fail, Part, Pressure, Publisher, Snapshot, ALL_PARTS};

/// C06-R9-01: the one exclusive hand-over C03 performs. Propose (no state
/// change) -> ledger forfeit under its own permit -> apply only on Ok.
fn hand(l: &mut Ledger, p: &mut Publisher) -> Option<c01::Retire> {
    let h = p.propose_forfeit()?;
    let items = h.items();
    let r = l.forfeit_handover(&items, || p.apply_forfeit(h).is_ok()).ok()?;
    let _ = p.take_retired(); // the same items, already given to the ledger
    Some(r)
}
use std::collections::BTreeMap;

fn ledger() -> Ledger {
    Ledger::new(Limits {
        normal: false,
        arm: "A",
        variant: false,
        peak: 1 << 40,
        shed_to: 1 << 39,
        owners: vec![(Owner("scene"), 1 << 40)],
        in_flight: 3,
        touch_reclaim: true,
        cooldown: 1,
    })
}
fn snap(s: &Snapshot) -> Snap {
    let (gen, vv, parts) = s.mirror();
    Snap { gen, vv, parts }
}
fn build(p: &mut Publisher, d: Delta, rev: u64) -> Snapshot {
    p.target(d, rev, &[]).unwrap();
    let (g, vv) = p.building().unwrap();
    for part in p.needed() {
        p.deliver(g, part, vv).unwrap();
    }
    p.commit().unwrap()
}
/// Admit a Snapshot lease for every part version new in `s`.
fn admit_new(l: &mut Ledger, s: &Snapshot, leases: &mut BTreeMap<(u8, u64), c01::Lease>) {
    for &(part, g) in &s.parts {
        let key = (part as u8, g.0);
        if !leases.contains_key(&key) {
            let lease = l
                .admit(
                    Owner("scene"),
                    Class::Snapshot,
                    1024,
                    Bind::part(key.0, key.1),
                    Track::Touch,
                )
                .unwrap();
            leases.insert(key, lease);
        }
    }
}
/// One frame on `s`: begin, touch every part lease, submit, end.
fn frame(
    l: &mut Ledger,
    s: &Snapshot,
    probation: bool,
    leases: &BTreeMap<(u8, u64), c01::Lease>,
    out: Outcome,
) -> Verdict {
    let t = l.begin_frame(&snap(s), probation).unwrap();
    for &(part, g) in &s.parts {
        l.touch(&t, leases[&(part as u8, g.0)].id()).unwrap();
    }
    let p = l.submit(t).unwrap();
    l.end(p, out).unwrap()
}
fn retire(l: &mut Ledger, p: &mut Publisher) -> usize {
    let mut n = 0;
    for r in p.take_retired() {
        let one = l.retire_part(r.part as u8, r.gen.0);
        assert!(one.refused.is_empty(), "refused {:?}", one.refused);
        n += one.retired.len();
    }
    n
}

#[test]
fn publish_confirm_pressure_forfeit_and_rollback() {
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    // s1: first commit, confirmed by a completed probation frame.
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    assert_eq!(
        frame(&mut l, &s1, true, &leases, Outcome::Completed),
        Verdict::Confirmed
    );
    p.confirm(s1.gen).unwrap();
    assert_eq!(retire(&mut l, &mut p), 0);
    // s2: geometry edit; pressure L1 during probation (C06-R3-01 order).
    let s2 = build(&mut p, Delta::GEOM, 2);
    admit_new(&mut l, &s2, &mut leases);
    l.advance_with(&snap(&s2), How::Publish, vec![]).unwrap();
    let h = p.propose_forfeit().expect("proposal");
    let handed = h.items();
    // Retiring before the forfeit is reported as refused (C01).
    let probe = l.retire_part(handed[0].0, handed[0].1);
    assert!(probe.retired.is_empty() && !probe.refused.is_empty(), "C01 reports the protected lease");
    // Exclusive hand-over: the ledger checks, then runs the publisher's apply.
    let r = l.forfeit_handover(&handed, || p.apply_forfeit(h).is_ok()).unwrap();
    let _ = p.take_retired();
    assert!(r.refused.is_empty());
    let retired = r.retired.len();
    assert_eq!(retired, 7, "every s1 lease retired through retire_part");
    // R5 (C06-R4-01): no new edit before the forfeited commit is confirmed.
    assert!(p.target(Delta::LIGHT, 3, &[]).is_err());
    let v = frame(&mut l, &s2, false, &leases, Outcome::Completed);
    println!("s2 frame after forfeit: {v:?}");
    p.confirm(s2.gen).unwrap();
    let freed = l.collect();
    println!("collected after s2 frames: {}", freed.len());
    assert_eq!(
        freed.len(),
        7,
        "s1 leases physically released once frames completed"
    );
    // s3: light edit; the probation frame fails on the GPU -> rollback.
    let s3 = build(&mut p, Delta::LIGHT, 3);
    admit_new(&mut l, &s3, &mut leases);
    l.advance_with(&snap(&s3), How::Publish, vec![]).unwrap();
    assert_eq!(
        frame(&mut l, &s3, true, &leases, Outcome::GpuError),
        Verdict::Rollback
    );
    assert!(p.fail(s3.gen, Fail::Retry).is_err());
    let fb = p.rollback_to_lkg().unwrap();
    assert_eq!(fb.snapshot.parts, s2.parts, "LKG parts, zero rebuild");
    l.advance_with(&snap(&fb.snapshot), How::Rollback, vec![])
        .unwrap();
    let n = retire(&mut l, &mut p);
    assert_eq!(n, 2, "only s3's fresh Shadow/Lighting leases retired");
    let v = frame(&mut l, &fb.snapshot, false, &leases, Outcome::Completed);
    println!("rollback frame: {v:?}");
    let freed = l.collect();
    assert_eq!(freed.len(), 2);
    // Part-group change refused mid-build, accepted after; RT lease retired.
    p.target(Delta::GEOM, 4, &[]).unwrap();
    assert!(p.drop_parts(&[Part::Rt]).is_err());
    let (g, _) = p.building().unwrap();
    p.fail(g, Fail::Revert).unwrap();
    let d = p.drop_parts(&[Part::Rt]).unwrap().unwrap();
    l.advance_with(&snap(&d), How::Publish, vec![]).unwrap();
    assert_eq!(
        retire(&mut l, &mut p),
        0,
        "nothing retired before the drop is confirmed"
    );
    assert_eq!(
        frame(&mut l, &d, true, &leases, Outcome::Completed),
        Verdict::Confirmed
    );
    p.confirm(d.gen).unwrap();
    assert_eq!(
        retire(&mut l, &mut p),
        2,
        "Rt and GlassMask leases, C01 good has moved"
    );
    frame(&mut l, &d, false, &leases, Outcome::Completed);
    assert_eq!(l.collect().len(), 2);
    println!("joint: ok");
}

#[test]
fn r4_01_forfeited_commit_fails_then_full_rebuild() {
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    assert_eq!(
        frame(&mut l, &s1, true, &leases, Outcome::Completed),
        Verdict::Confirmed
    );
    p.confirm(s1.gen).unwrap();
    let s2 = build(&mut p, Delta::GEOM, 2);
    admit_new(&mut l, &s2, &mut leases);
    l.advance_with(&snap(&s2), How::Publish, vec![]).unwrap();
    let r = hand(&mut l, &mut p).expect("handover");
    assert!(r.refused.is_empty() && r.retired.len() == 7);
    // No new edit on the unconfirmed s2 (C06-R4-01 trigger is refused).
    assert!(p.target(Delta::LIGHT, 3, &[]).is_err());
    // s2's frame fails on the GPU.
    let v = frame(&mut l, &s2, false, &leases, Outcome::GpuError);
    println!("C01 verdict for the forfeited commit's failed frame: {v:?}");
    assert_ne!(v, Verdict::Confirmed);
    assert!(p.fail(s2.gen, Fail::Revert).is_err());
    assert!(p.needs_rebuild() && p.lkg().is_none());
    // Full rebuild, proven by its first frame.
    let s4 = build(&mut p, Delta::LIGHT, 4);
    assert!(
        s4.parts.iter().all(|&(_, g)| g == s4.gen),
        "every part rebuilt"
    );
    admit_new(&mut l, &s4, &mut leases);
    l.advance_with(&snap(&s4), How::Publish, vec![]).unwrap();
    let v4 = frame(&mut l, &s4, true, &leases, Outcome::Completed);
    println!("rebuild first frame: {v4:?}");
    p.confirm(s4.gen).unwrap();
    assert!(!p.needs_rebuild());
    let mut n = 0;
    for r in p.take_retired() {
        n += l.retire_part(r.part as u8, r.gen.0).retired.len();
    }
    println!("retired after rebuild confirm: {n}");
    println!("r4_01 joint: ok");
}

#[test]
fn r5_01_two_frames_in_flight_a_fails_b_succeeds_late() {
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s1, true, &leases, Outcome::Completed), Verdict::Confirmed);
    p.confirm(s1.gen).unwrap();
    let s2 = build(&mut p, Delta::GEOM, 2);
    admit_new(&mut l, &s2, &mut leases);
    l.advance_with(&snap(&s2), How::Publish, vec![]).unwrap();
    assert!(hand(&mut l, &mut p).expect("handover").refused.is_empty());
    // Two frames on s2 in flight.
    let open = |l: &mut Ledger| {
        let t = l.begin_frame(&snap(&s2), false).unwrap();
        for &(part, g) in &s2.parts {
            l.touch(&t, leases[&(part as u8, g.0)].id()).unwrap();
        }
        l.submit(t).unwrap()
    };
    let a = open(&mut l);
    let b = open(&mut l);
    let va = l.end(a, Outcome::GpuError).unwrap();
    println!("A (GpuError): {va:?}");
    assert!(p.fail(s2.gen, Fail::Revert).is_err() && p.needs_rebuild());
    let vb = l.end(b, Outcome::Completed).unwrap();
    println!("B (late Completed): {vb:?}");
    assert_ne!(vb, Verdict::Confirmed, "C01 must not confirm the sealed commit");
    assert!(p.confirm(s2.gen).is_err(), "C05 never confirms a failed generation");
    assert!(p.snapshot().is_none());
    println!("r5_01 joint: ok");
}

#[test]
fn r6_01_rollback_pending_then_pressure_then_rollback() {
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s1, true, &leases, Outcome::Completed), Verdict::Confirmed);
    p.confirm(s1.gen).unwrap();
    let s2 = build(&mut p, Delta::GEOM, 2);
    admit_new(&mut l, &s2, &mut leases);
    l.advance_with(&snap(&s2), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s2, true, &leases, Outcome::GpuError), Verdict::Rollback);
    // Pressure arrives before fail(): ask the ledger first (C06-R6-01).
    assert!(hand(&mut l, &mut p).is_none(), "rollback owed: ledger refuses, apply not run");
    let _ = p.cancel_build(); // L2
    assert_eq!(p.in_probation(), Some(s2.gen), "S1 standby kept for the rollback");
    let fb = p.fail(s2.gen, Fail::Revert).unwrap();
    assert_eq!(fb.snapshot.parts, s1.parts);
    l.advance_with(&snap(&fb.snapshot), How::Rollback, vec![]).unwrap();
    let mut refused = 0;
    for r in p.take_retired() {
        refused += l.retire_part(r.part as u8, r.gen.0).refused.len();
    }
    assert_eq!(refused, 0);
    let v = frame(&mut l, &fb.snapshot, false, &leases, Outcome::Completed);
    println!("frame after rollback under pressure: {v:?}");
    let freed = l.collect();
    let s1_ids: Vec<_> = s1.parts.iter().map(|&(part, g)| leases[&(part as u8, g.0)].id()).collect();
    assert!(freed.iter().all(|f| !s1_ids.contains(&f.id)), "no S1 lease released");
    println!("r6_01 joint: ok (released {})", freed.len());
}

#[test]
fn r6_05_rebuild_pressure_confirm_retires_quarantine_with_no_refusal() {
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s1, true, &leases, Outcome::Completed), Verdict::Confirmed);
    p.confirm(s1.gen).unwrap();
    let s2 = build(&mut p, Delta::GEOM, 2);
    admit_new(&mut l, &s2, &mut leases);
    l.advance_with(&snap(&s2), How::Publish, vec![]).unwrap();
    assert!(hand(&mut l, &mut p).expect("handover").refused.is_empty());
    let v2 = frame(&mut l, &s2, false, &leases, Outcome::GpuError);
    println!("S2 forfeited frame failed: {v2:?}");
    assert!(p.fail(s2.gen, Fail::Revert).is_err() && p.needs_rebuild());
    // Rebuild S3, pressure again before its confirm.
    let s3 = build(&mut p, Delta::LIGHT, 3);
    admit_new(&mut l, &s3, &mut leases);
    l.advance_with(&snap(&s3), How::Publish, vec![]).unwrap();
    let _ = hand(&mut l, &mut p);
    let v3 = frame(&mut l, &s3, false, &leases, Outcome::Completed);
    println!("S3 first frame: {v3:?}");
    p.confirm(s3.gen).unwrap();
    let mut retired = 0;
    let mut refused = 0;
    for r in p.take_retired() {
        let x = l.retire_part(r.part as u8, r.gen.0);
        retired += x.retired.len();
        refused += x.refused.len();
    }
    println!("quarantine handover: retired {retired}, refused {refused}");
    assert_eq!(refused, 0);
    assert!(!p.needs_rebuild());
    // A later edit can still be committed.
    p.target(Delta::LIGHT, 4, &[]).unwrap();
    println!("r6_05 joint: ok");
}

/// Pressure through the exclusive hand-over; L2 also cancels the build.
fn pressure_with_permit(l: &mut Ledger, p: &mut Publisher, level: Pressure) -> (usize, bool) {
    let mut n = 0;
    let mut pending = true;
    if let Some(r) = hand(l, p) {
        pending = false;
        assert!(r.refused.is_empty(), "refused {:?}", r.refused);
        n = r.retired.len();
    }
    if level >= Pressure::L2 {
        for r in p.cancel_build() {
            let _ = l.retire_part(r.part as u8, r.gen.0);
        }
        let _ = p.take_retired();
    }
    (n, pending)
}

#[test]
fn r8_success_then_error_on_a_confirmed_commit_condemn_then_fail() {
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s1, true, &leases, Outcome::Completed), Verdict::Confirmed);
    p.confirm(s1.gen).unwrap();
    // A later frame on the confirmed S1 fails.
    let v = frame(&mut l, &s1, false, &leases, Outcome::GpuError);
    println!("confirmed S1 later frame error: {v:?}");
    // Order (api v9.0): condemn first, then fail only on Ok.
    let c = l.condemn().unwrap();
    assert_eq!(c, s1.gen.0);
    assert!(p.fail(s1.gen, Fail::Revert).is_err() && p.needs_rebuild());
    assert!(p.take_retired().is_empty(), "S1 quarantined, still protected");
    let s2 = build(&mut p, Delta::LIGHT, 2);
    admit_new(&mut l, &s2, &mut leases);
    l.advance_with(&snap(&s2), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s2, true, &leases, Outcome::Completed), Verdict::Confirmed);
    p.confirm(s2.gen).unwrap();
    let mut retired = 0;
    for r in p.take_retired() {
        let x = l.retire_part(r.part as u8, r.gen.0);
        assert!(x.refused.is_empty());
        retired += x.retired.len();
    }
    assert_eq!(retired, 7, "every S1 lease retired once after the rebuild is proven");
    frame(&mut l, &s2, false, &leases, Outcome::Completed);
    assert_eq!(l.collect().len(), 7);
    println!("r8 condemn->fail joint: ok");
}

#[test]
fn r8_rebuild_probation_fails_then_next_rebuild_hands_each_part_once() {
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s1, true, &leases, Outcome::Completed), Verdict::Confirmed);
    p.confirm(s1.gen).unwrap();
    let s2 = build(&mut p, Delta::GEOM, 2);
    admit_new(&mut l, &s2, &mut leases);
    l.advance_with(&snap(&s2), How::Publish, vec![]).unwrap();
    let (n, pending) = pressure_with_permit(&mut l, &mut p, Pressure::L1);
    assert!(!pending && n == 7);
    let v2 = frame(&mut l, &s2, false, &leases, Outcome::GpuError);
    println!("forfeited S2 error: {v2:?}");
    assert!(p.fail(s2.gen, Fail::Revert).is_err());
    assert!(p.take_retired().is_empty());
    let s3 = build(&mut p, Delta::LIGHT, 3);
    admit_new(&mut l, &s3, &mut leases);
    l.advance_with(&snap(&s3), How::Publish, vec![]).unwrap();
    let v3 = frame(&mut l, &s3, true, &leases, Outcome::GpuError);
    println!("rebuild S3 probation error: {v3:?}");
    assert!(p.fail(s3.gen, Fail::Revert).is_err());
    assert!(p.take_retired().is_empty(), "C06-R7-02: drained right after fail, nothing handed");
    let s4 = build(&mut p, Delta::LIGHT, 4);
    admit_new(&mut l, &s4, &mut leases);
    l.advance_with(&snap(&s4), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s4, true, &leases, Outcome::Completed), Verdict::Confirmed);
    p.confirm(s4.gen).unwrap();
    let (mut retired, mut refused) = (0, 0);
    for r in p.take_retired() {
        let x = l.retire_part(r.part as u8, r.gen.0);
        retired += x.retired.len();
        refused += x.refused.len();
    }
    println!("after S4 confirm: retired {retired}, refused {refused}");
    assert_eq!(refused, 0);
    assert_eq!(retired, 14, "S2 and S3 parts, each exactly once");
    println!("r8 rebuild-fail joint: ok");
}

#[test]
fn r8_pressure_before_rollback_uses_the_permit() {
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s1, true, &leases, Outcome::Completed), Verdict::Confirmed);
    p.confirm(s1.gen).unwrap();
    let s2 = build(&mut p, Delta::GEOM, 2);
    admit_new(&mut l, &s2, &mut leases);
    l.advance_with(&snap(&s2), How::Publish, vec![]).unwrap();
    // A build in flight as well (JC-R7-03 uncovered combination).
    p.target(Delta::LIGHT, 3, &[]).unwrap_err(); // probation blocks new edits
    assert_eq!(frame(&mut l, &s2, true, &leases, Outcome::GpuError), Verdict::Rollback);
    let (n, pending) = pressure_with_permit(&mut l, &mut p, Pressure::L2);
    assert!(pending && n == 0, "no permit while the rollback is owed");
    let fb = p.fail(s2.gen, Fail::Revert).unwrap();
    assert_eq!(fb.snapshot.parts, s1.parts);
    l.advance_with(&snap(&fb.snapshot), How::Rollback, vec![]).unwrap();
    for r in p.take_retired() {
        assert!(l.retire_part(r.part as u8, r.gen.0).refused.is_empty());
    }
    let v = frame(&mut l, &fb.snapshot, false, &leases, Outcome::Completed);
    println!("after rollback: {v:?}");
    println!("r8 permit joint: ok");
}

#[test]
fn r8_cross_ledger_same_number_tickets_are_refused() {
    let mut a = ledger();
    let mut b = ledger();
    let mut pa = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut pb = Publisher::new(&ALL_PARTS, false).unwrap();
    let (mut la, mut lb) = (BTreeMap::new(), BTreeMap::new());
    let sa = build(&mut pa, Delta::ALL, 1);
    let sb = build(&mut pb, Delta::ALL, 1);
    admit_new(&mut a, &sa, &mut la);
    admit_new(&mut b, &sb, &mut lb);
    a.advance_with(&snap(&sa), How::Publish, vec![]).unwrap();
    b.advance_with(&snap(&sb), How::Publish, vec![]).unwrap();
    let ta = a.begin_frame(&snap(&sa), true).unwrap();
    let tb = b.begin_frame(&snap(&sb), true).unwrap();
    for &(part, g) in &sb.parts {
        b.touch(&tb, lb[&(part as u8, g.0)].id()).unwrap();
    }
    assert!(b.touch(&ta, lb[&(0u8, sb.gen.0)].id()).is_err(), "foreign ticket touch refused");
    let pa_ = a.submit(ta).unwrap();
    let _pb_ = b.submit(tb).unwrap();
    assert!(b.end(pa_, Outcome::Completed).is_err(), "ledger A's receipt refused by ledger B");
    assert!(b.collect().is_empty(), "nothing released by the foreign receipt");
    println!("r8 cross-ledger joint: ok");
}


#[test]
fn r9_default_ledger_does_not_confirm_an_empty_frame() {
    // C06-R8-02: default construction, no coverage switch touched.
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    let t = l.begin_frame(&snap(&s1), true).unwrap();
    let pend = l.submit(t).unwrap();
    let v = l.end(pend, Outcome::Completed).unwrap();
    println!("default ledger, empty probation frame: {v:?}");
    assert_ne!(v, Verdict::Confirmed, "an empty frame must not confirm under the default configuration");
    // C05 side refuses the same frame independently.
    assert!(c05::check_frame(&s1, 1, &[], true).is_err());
    println!("r9 default empty-frame joint: ok");
}

#[test]
fn r9_stale_proposal_is_refused_inside_the_handover() {
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s1, true, &leases, Outcome::Completed), Verdict::Confirmed);
    p.confirm(s1.gen).unwrap();
    let s2 = build(&mut p, Delta::GEOM, 2);
    admit_new(&mut l, &s2, &mut leases);
    l.advance_with(&snap(&s2), How::Publish, vec![]).unwrap();
    let stale = p.propose_forfeit().expect("proposal");
    let fresh = p.propose_forfeit().expect("proposal");
    // The fresh one is applied through the ledger ...
    let items = fresh.items();
    let r = l.forfeit_handover(&items, || p.apply_forfeit(fresh).is_ok()).unwrap();
    assert_eq!((r.retired.len(), r.refused.len()), (7, 0));
    let _ = p.take_retired();
    // ... the stale twin is refused by the publisher inside the handover,
    // and the ledger stays unchanged.
    let items = stale.items();
    assert!(l.forfeit_handover(&items, || p.apply_forfeit(stale).is_ok()).is_err());
    assert!(p.take_retired().is_empty());
    println!("r9 stale-proposal joint: ok");
}


#[test]
fn r10_rollback_owed_then_stale_true_permit_cannot_drop_the_standby() {
    // C06-R9-01 reproduction: take S2's genuine permit, S2's frame fails
    // (Rollback owed), then try to forfeit with the old permit.
    let mut l = ledger();
    let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
    let mut leases = BTreeMap::new();
    let s1 = build(&mut p, Delta::ALL, 1);
    admit_new(&mut l, &s1, &mut leases);
    l.advance_with(&snap(&s1), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s1, true, &leases, Outcome::Completed), Verdict::Confirmed);
    p.confirm(s1.gen).unwrap();
    let s2 = build(&mut p, Delta::GEOM, 2);
    admit_new(&mut l, &s2, &mut leases);
    l.advance_with(&snap(&s2), How::Publish, vec![]).unwrap();
    assert_eq!(frame(&mut l, &s2, true, &leases, Outcome::GpuError), Verdict::Rollback);
    let h = p.propose_forfeit().expect("proposal");
    let items = h.items();
    let mut ran = false;
    assert!(l.forfeit_handover(&items, || { ran = true; p.apply_forfeit(h).is_ok() }).is_err(), "ledger refuses: rollback owed");
    assert!(!ran, "apply never ran: the publisher did not change");
    assert!(p.take_retired().is_empty(), "standby handed: 0");
    let fb = p.fail(s2.gen, Fail::Revert).unwrap();
    assert_eq!(fb.snapshot.parts, s1.parts);
    l.advance_with(&snap(&fb.snapshot), How::Rollback, vec![]).unwrap();
    let v = frame(&mut l, &fb.snapshot, false, &leases, Outcome::Completed);
    println!("rollback after refused stale permit: {v:?}");
    println!("r10 stale-permit joint: ok");
}
