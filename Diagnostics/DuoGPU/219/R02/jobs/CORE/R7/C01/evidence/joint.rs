//! C01 R7 evidence · C01 R7 `Ledger` and C05 R7 `Publisher` (in progress, digest in the log) compiled together.
//!
//! Both files are referenced where their authors keep them; nothing is
//! copied, edited or formatted. Build with `skip_children` if you format
//! this file. The log records both digests at run time.
//!   rustc --edition 2021 --test -A warnings -o tmp/joint_test evidence/joint.rs && tmp/joint_test joint
//! The real K06-340 fixture is C05's; set C05_FIXTURE to use another copy.
#[path = "../budget219.rs"]
mod c01;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R7/C05/static/src/c05_world.rs"]
mod c05;

#[cfg(test)]
mod joint {
    use super::c01::*;
    use super::c05::{
        self, Delta, Edit, Fail, Part, Pressure, Publisher, Snapshot, World, ALL_PARTS,
    };

    const MIB: u64 = 1 << 20;
    const SCENE: Owner = Owner("scene");
    /// sha256 69428e6594e754e756b781dd8119bb7e9efb892446bdac1be1bee1c5b43bbeef, 360,652 bytes.
    const FIXTURE: &str =
        "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R5/C05/static/evidence/k06-340.bin";

    fn mirror(s: &Snapshot) -> Snap {
        let (gen, vv, parts) = s.mirror();
        Snap { gen, vv, parts }
    }
    fn ledger() -> Ledger {
        Ledger::new(Limits {
            normal: false,
            arm: "VS",
            variant: false,
            peak: 256 * MIB,
            shed_to: 128 * MIB,
            owners: vec![(SCENE, 256 * MIB)],
            in_flight: 3,
            touch_reclaim: true,
            cooldown: 0,
        })
    }
    /// target -> admit -> build job -> deliver for every needed part -> commit.
    fn publish(p: &mut Publisher, l: &mut Ledger, d: Delta, rev: u64) -> (Snapshot, usize) {
        let g = p.target(d, rev, &[]).unwrap();
        let vv = p.building().unwrap().1;
        let needed = p.needed();
        for &part in &needed {
            let bind = Bind::part(part as u8, g.0);
            let lease = l
                .admit(SCENE, Class::Snapshot, MIB, bind, Track::Touch)
                .unwrap();
            let job = l.begin_job(Job::Build, g.0).unwrap();
            l.touch(&job, lease.id()).unwrap();
            let job = l.submit(job).unwrap();
            assert_eq!(l.end(job, Outcome::Completed), Ok(Verdict::Done));
            p.deliver(g, part, vv).unwrap();
        }
        (
            p.commit().expect("all needed parts delivered"),
            needed.len(),
        )
    }
    fn frame(l: &mut Ledger, s: &Snap, probation: bool, o: Outcome) -> Verdict {
        let t = l.begin_frame(s, probation).unwrap();
        let pending = l.submit(t).unwrap();
        l.end(pending, o).unwrap()
    }
    fn items(p: &mut Publisher) -> Vec<(u8, u64)> {
        p.take_retired()
            .iter()
            .map(|r| (r.part as u8, r.gen.0))
            .collect()
    }
    fn retire_all(p: &mut Publisher, l: &mut Ledger) -> (usize, usize) {
        let r = l.retire_parts(&items(p));
        (r.retired.len(), r.refused.len())
    }
    /// First commit, proven by one frame.
    fn started() -> (Publisher, Ledger, Snapshot, Snap) {
        let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
        let mut l = ledger();
        let (s1, _) = publish(&mut p, &mut l, Delta::ALL, 1);
        let m1 = mirror(&s1);
        l.advance(&m1).unwrap();
        l.enter(Phase::Flight).unwrap();
        assert_eq!(
            frame(&mut l, &m1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s1.gen).unwrap();
        (p, l, s1, m1)
    }

    #[test]
    fn publish_relight_confirm_then_a_failed_edit_rolls_back_with_no_rebuild() {
        let (mut p, mut l, s1, _) = started();
        let (s2, relit) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        assert_eq!((relit, s2.version(Part::Rt)), (2, s1.version(Part::Rt)));
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s2.gen).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (2, 0));
        assert_eq!(l.collect().len(), 2);
        let (s3, rebuilt) = publish(&mut p, &mut l, Delta::GEOM, 3);
        assert_eq!(rebuilt, 7);
        let m3 = mirror(&s3);
        l.advance(&m3).unwrap();
        assert_eq!(
            frame(&mut l, &m3, true, Outcome::GpuError),
            Verdict::Rollback
        );
        let back = p.fail(s3.gen, Fail::Revert).unwrap();
        let m4 = mirror(&back.snapshot);
        assert!(m4.gen > m3.gen && m4.parts == m2.parts);
        l.advance_with(&m4, How::Rollback, Vec::new()).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (7, 0));
        assert_eq!(l.collect().len(), 7);
        assert_eq!(frame(&mut l, &m4, false, Outcome::Completed), Verdict::Done);
        l.settled().unwrap();
    }

    #[test]
    fn c06_r4_01_after_a_forfeit_the_commit_must_be_confirmed_before_the_next_edit() {
        let (mut p, mut l, _, _) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        // Order: can_forfeit -> publisher.pressure(level, pending) -> take_retired -> try_forfeit.
        p.pressure(Pressure::L1, !l.can_forfeit());
        let r = l.forfeit_rollback(&items(&mut p));
        assert_eq!((r.retired.len(), r.refused.len()), (2, 0));
        assert_eq!(l.collect().len(), 2);
        // Kept, in use, not proven: neither side treats it as last good.
        assert_eq!((p.forfeited(), l.kept_is_proven()), (Some(s2.gen), false));
        assert!(p.target(Delta::LIGHT, 3, &[]).is_err());
        // The completed frame is the confirmation boundary on both sides.
        assert_eq!(
            frame(&mut l, &m2, false, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s2.gen).unwrap();
        assert!(l.kept_is_proven() && p.forfeited().is_none());
        let (s3, _) = publish(&mut p, &mut l, Delta::LIGHT, 3);
        l.advance(&mirror(&s3)).unwrap();
        assert_eq!(
            frame(&mut l, &mirror(&s3), true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s3.gen).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (2, 0));
        l.collect();
        l.settled().unwrap();
    }

    #[test]
    fn c06_r6_01_pressure_between_a_rollback_verdict_and_the_rollback_keeps_the_target() {
        for level in [Pressure::L1, Pressure::L2] {
            let (mut p, mut l, s1, m1) = started();
            let (s2, _) = publish(&mut p, &mut l, Delta::GEOM, 2);
            let m2 = mirror(&s2);
            l.advance(&m2).unwrap();
            assert_eq!(
                frame(&mut l, &m2, true, Outcome::GpuError),
                Verdict::Rollback
            );
            // Pressure arrives before the rollback is carried out.
            assert!(!l.can_forfeit());
            p.pressure(level, !l.can_forfeit());
            assert!(l.try_forfeit(&[]).is_err());
            assert!(l.kept_is_proven() && l.last_good() == Some(m1));
            let back = p.fail(s2.gen, Fail::Revert).unwrap();
            assert!(!p.needs_rebuild());
            let m3 = mirror(&back.snapshot);
            assert_eq!(m3.parts, mirror(&s1).parts);
            l.advance_with(&m3, How::Rollback, Vec::new()).unwrap();
            // The failed commit's seven parts go, once; nothing of S1 does.
            let (retired, refused) = retire_all(&mut p, &mut l);
            assert_eq!((retired, refused), (7, 0));
            assert_eq!(l.collect().len(), 7);
            assert_eq!(frame(&mut l, &m3, false, Outcome::Completed), Verdict::Done);
            // And the next commit goes through.
            let (s4, _) = publish(&mut p, &mut l, Delta::LIGHT, 3);
            let m4 = mirror(&s4);
            l.advance(&m4).unwrap();
            assert_eq!(
                frame(&mut l, &m4, true, Outcome::Completed),
                Verdict::Confirmed
            );
            p.confirm(s4.gen).unwrap();
            retire_all(&mut p, &mut l);
            l.collect();
            l.settled().unwrap();
        }
    }

    #[test]
    fn c06_r6_05_rebuild_then_pressure_then_confirm_retires_the_quarantine_once() {
        let (mut p, mut l, _, _) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::GEOM, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        p.pressure(Pressure::L1, !l.can_forfeit());
        let first = l.try_forfeit(&items(&mut p)).unwrap();
        assert_eq!((first.retired.len(), first.refused.len()), (7, 0));
        // Two frames of the forfeited commit: one fails, one is still out.
        let a = l.begin_frame(&m2, true).unwrap();
        let b = l.begin_frame(&m2, true).unwrap();
        let (a, b) = (l.submit(a).unwrap(), l.submit(b).unwrap());
        assert_eq!(l.end(a, Outcome::GpuError), Ok(Verdict::RebuildRequired));
        assert!(p.fail(s2.gen, Fail::Revert).is_err() && p.needs_rebuild());
        // Full rebuild, and pressure again before its first frame is back.
        let (s3, rebuilt) = publish(&mut p, &mut l, Delta::LIGHT, 3);
        assert_eq!(rebuilt, 7);
        let m3 = mirror(&s3);
        l.advance(&m3).unwrap();
        p.pressure(Pressure::L1, !l.can_forfeit());
        let second = l.try_forfeit(&items(&mut p)).unwrap();
        assert_eq!(second.refused.len(), 0);
        // The late success of the failed commit, now no longer in use, is
        // an ordinary `Done`: it confirms nothing on either side.
        assert_eq!(l.end(b, Outcome::Completed), Ok(Verdict::Done));
        assert!(!l.kept_is_proven());
        assert!(p.confirm(s2.gen).is_err());
        assert_eq!(
            frame(&mut l, &m3, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s3.gen).unwrap();
        assert!(!p.needs_rebuild() && l.kept_is_proven());
        // Everything of the failed commit is retired, once, and collected.
        let (retired, refused) = retire_all(&mut p, &mut l);
        assert_eq!(refused, 0);
        l.collect();
        assert_eq!(
            first.retired.len() + second.retired.len() + retired,
            14,
            "S1 and the failed S2, seven each"
        );
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        l.settled().unwrap();
        // Commits keep flowing.
        let (s4, _) = publish(&mut p, &mut l, Delta::LIGHT, 4);
        let m4 = mirror(&s4);
        l.advance(&m4).unwrap();
        assert_eq!(
            frame(&mut l, &m4, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s4.gen).unwrap();
    }

    #[test]
    fn c06_r5_01_two_frames_of_a_forfeited_commit_one_fails_and_the_late_success_confirms_nothing()
    {
        let (mut p, mut l, _, _) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        p.pressure(Pressure::L1, !l.can_forfeit());
        assert!(l.forfeit_rollback(&items(&mut p)).refused.is_empty());
        let a = l.begin_frame(&m2, true).unwrap();
        let b = l.begin_frame(&m2, true).unwrap();
        let (a, b) = (l.submit(a).unwrap(), l.submit(b).unwrap());
        assert_eq!(l.end(a, Outcome::GpuError), Ok(Verdict::RebuildRequired));
        assert!(p.fail(s2.gen, Fail::Revert).is_err());
        assert!(p.needs_rebuild());
        // B succeeds late. The ledger confirms nothing, so the publisher is never asked to.
        assert_eq!(l.end(b, Outcome::Completed), Ok(Verdict::Late));
        assert!(!l.kept_is_proven());
        assert!(l.begin_frame(&m2, true).is_err());
        assert!(p.needs_rebuild());
    }

    #[test]
    fn c06_r4_01_a_forfeited_commit_that_fails_ends_in_a_full_rebuild_not_a_deadlock() {
        let (mut p, mut l, _, _) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        p.pressure(Pressure::L1, !l.can_forfeit());
        assert!(l.forfeit_rollback(&items(&mut p)).refused.is_empty());
        // Its first frame fails. There is no proven snapshot to return to.
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::GpuError),
            Verdict::RebuildRequired
        );
        assert!(l.begin_frame(&m2, true).is_err());
        assert!(p.fail(s2.gen, Fail::Revert).is_err());
        assert!(p.needs_rebuild());
        // The failure exit: stop drawing, rebuild every part, prove it.
        let (s3, rebuilt) = publish(&mut p, &mut l, Delta::LIGHT, 3);
        assert_eq!(rebuilt, 7);
        let m3 = mirror(&s3);
        l.advance(&m3).unwrap();
        // Until then nothing is a rollback target on either side.
        assert!(!l.kept_is_proven());
        assert_eq!(
            frame(&mut l, &m3, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s3.gen).unwrap();
        assert!(!p.needs_rebuild() && l.kept_is_proven());
        let (retired, refused) = retire_all(&mut p, &mut l);
        assert!(retired >= 7 && refused == 0, "{retired} {refused}");
        l.collect();
        l.settled().unwrap();
    }

    #[test]
    fn c06_r4_03_one_receipt_one_settlement_across_both_sides() {
        let (mut p, mut l, _, _) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        let a = l.begin_frame(&m2, true).unwrap();
        let a = l.submit(a).unwrap();
        let b = l.begin_frame(&m2, true).unwrap();
        let b = l.submit(b).unwrap();
        // Both frames are settled in one batch: failure first, then a success.
        let verdicts = [
            l.end(a, Outcome::GpuError).unwrap(),
            l.end(b, Outcome::Completed).unwrap(),
        ];
        assert_eq!(verdicts, [Verdict::Rollback, Verdict::Late]);
        // Exactly one publisher call follows: the rollback. No confirm.
        let back = p.fail(s2.gen, Fail::Revert).unwrap();
        assert!(p.confirm(s2.gen).is_err());
        l.advance_with(&mirror(&back.snapshot), How::Rollback, Vec::new())
            .unwrap();
        let (s4, _) = publish(&mut p, &mut l, Delta::LIGHT, 3);
        l.advance(&mirror(&s4)).unwrap();
        assert_eq!(
            frame(&mut l, &mirror(&s4), true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s4.gen).unwrap();
    }

    #[test]
    fn c06_r3_03_dropping_rt_holds_the_blas_until_the_reduced_snapshot_is_proven() {
        let (mut p, mut l, s1, _) = started();
        let s2 = p.drop_parts(&[Part::Rt]).unwrap().expect("a new snapshot");
        assert_eq!(
            (s2.version(Part::Rt), s2.version(Part::GlassMask)),
            (None, None)
        );
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        assert_eq!(l.retire_part(Part::Rt as u8, s1.gen.0).refused.len(), 1);
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s2.gen).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (2, 0));
        assert_eq!(l.collect().len(), 2);
        l.settled().unwrap();
        // The first-snapshot rule holds on both sides.
        assert!(Publisher::new(&[Part::Geometry, Part::GlassMask], false).is_err());
    }

    #[test]
    fn real_k06_340_removal_fails_on_its_first_frame_and_the_old_world_stays() {
        let path = std::env::var("C05_FIXTURE").unwrap_or_else(|_| FIXTURE.to_owned());
        let bytes = std::fs::read(&path).expect("C05 fixture");
        assert_eq!(bytes.len(), 360_652);
        let stream = c05::load_fixture(&bytes).unwrap();
        let before = stream.hit_digest();
        let base_rev = stream.rev.max(1);
        let k06 = *stream
            .owners()
            .iter()
            .filter(|o| **o != 0)
            .max_by_key(|o| stream.tris.iter().filter(|t| t.owner == **o).count())
            .unwrap();
        assert_eq!(stream.tris.iter().filter(|t| t.owner == k06).count(), 3245);
        let mut world = World::new(stream);
        let (mut p, mut l, _, m1) = started();
        // The base world is what commit 1 was built from, and it is proven.
        world.mark_published(base_rev).unwrap();
        let edit = world.edit(Edit::Remove { id: k06 }).unwrap();
        // The world may run ahead; marking a revision that was never confirmed is refused later.
        let (s2, _) = publish(&mut p, &mut l, edit.delta, edit.next.rev);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::GpuError),
            Verdict::Rollback
        );
        let back = p.fail(s2.gen, Fail::Revert).unwrap();
        let restored = world.revert_to(back.revert_world_to.unwrap()).unwrap();
        assert_eq!(restored.next.hit_digest(), before);
        let m3 = mirror(&back.snapshot);
        assert_eq!(m3.parts, m1.parts);
        l.advance_with(&m3, How::Rollback, Vec::new()).unwrap();
        retire_all(&mut p, &mut l);
        l.collect();
        l.settled().unwrap();
    }
}
