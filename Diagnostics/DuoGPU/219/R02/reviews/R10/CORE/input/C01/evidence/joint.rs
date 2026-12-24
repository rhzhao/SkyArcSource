//! C01 R10 evidence · C01 R10 `Ledger` and C05 R10 `Publisher`, both pinned (digests in the log), compiled together.
//!
//! Both files are referenced where their authors keep them; nothing is
//! copied, edited or formatted. Build with `skip_children` if you format
//! this file. The log records both digests at run time.
//!   rustc --edition 2021 --test -A warnings -o tmp/joint_test evidence/joint.rs && tmp/joint_test joint
//! The real K06-340 fixture is C05's; set C05_FIXTURE to use another copy.
#[path = "../budget219.rs"]
mod c01;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R10/C05/static/src/c05_world.rs"]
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
        "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R10/C05/static/evidence/k06-340.bin";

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
    /// The frame binds every part of its snapshot (C06-R7-03).
    fn bind_all(l: &mut Ledger, t: &Ticket) {
        for part in 0..7u8 {
            if t.snap().parts[part as usize] != 0 {
                l.touch_part(t, part).unwrap();
            }
        }
    }
    fn frame(l: &mut Ledger, s: &Snap, probation: bool, o: Outcome) -> Verdict {
        let t = l.begin_frame(s, probation).unwrap();
        bind_all(l, &t);
        let pending = l.submit(t).unwrap();
        l.end(pending, o).unwrap()
    }
    /// The only way pressure is applied (C06-R9-01). The publisher proposes
    /// and changes nothing; the ledger, in one exclusive call, checks its own
    /// state, has the publisher commit the proposal, and only then gives up
    /// its kept snapshot. `None`: nothing was forfeited on either side.
    fn squeeze(p: &mut Publisher, l: &mut Ledger, level: Pressure) -> Option<Retire> {
        if matches!(level, Pressure::L2) {
            // L2 cancels the build on its own; the standby is not its business.
            p.cancel_build();
            let r = l.retire_parts(&items(p));
            assert!(r.refused.is_empty());
        }
        let proposal = p.propose_forfeit()?;
        let listed = proposal.items();
        let done = l
            .forfeit_handover(&listed, || p.apply_forfeit(proposal).is_ok())
            .ok();
        if done.is_some() {
            // The publisher lists the same parts in its own queue; they are retired already.
            l.retire_parts(&items(p));
        }
        done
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
        let r = squeeze(&mut p, &mut l, Pressure::L1).unwrap();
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
            assert!(squeeze(&mut p, &mut l, level).is_none());
            assert_eq!(p.in_probation(), Some(s2.gen));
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
    fn c06_r7_01_a_receipt_of_the_old_ledger_cannot_settle_the_new_ledgers_frame() {
        let (_p1, mut old, _, m_old) = started();
        let (_p2, mut new, _, m_new) = started();
        // Same history on both: the next ticket has the same slot and serial.
        let stray = old.begin_frame(&m_old, false).unwrap();
        let mine = new.begin_frame(&m_new, false).unwrap();
        bind_all(&mut new, &mine);
        assert!(new.touch_part(&stray, 0).is_err());
        let (stray, mine) = (old.submit(stray).unwrap(), new.submit(mine).unwrap());
        assert_eq!(new.end(stray, Outcome::GpuError), Err(Fault::ForeignTicket));
        assert_eq!(new.report().gpu_errors, 0);
        assert!(new.kept_is_proven());
        assert_eq!(new.end(mine, Outcome::Completed), Ok(Verdict::Done));
        new.settled().unwrap();
    }

    #[test]
    fn c06_r7_03_an_empty_frame_does_not_confirm_a_rebuilt_commit() {
        let (mut p, mut l, _, _) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::GEOM, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        // A frame that bound nothing, then one that skipped the main geometry.
        let t = l.begin_frame(&m2, true).unwrap();
        let pending = l.submit(t).unwrap();
        assert_eq!(l.end(pending, Outcome::Completed), Ok(Verdict::Unproven));
        let t = l.begin_frame(&m2, true).unwrap();
        for part in 1..7u8 {
            l.touch_part(&t, part).unwrap();
        }
        let pending = l.submit(t).unwrap();
        assert_eq!(l.end(pending, Outcome::Completed), Ok(Verdict::Unproven));
        // Neither side has given up the standby.
        assert_eq!(p.in_probation(), Some(s2.gen));
        assert!(l.kept_is_proven() && l.last_good().map(|g| g.gen) != Some(m2.gen));
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s2.gen).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (7, 0));
        l.collect();
        l.settled().unwrap();
    }

    #[test]
    fn jc_r7_03_success_then_error_on_a_proven_commit_condemn_first_then_fail() {
        let (mut p, mut l, s1, m1) = started();
        assert_eq!(frame(&mut l, &m1, false, Outcome::Completed), Verdict::Done);
        assert_eq!(
            frame(&mut l, &m1, false, Outcome::GpuError),
            Verdict::Sticky
        );
        // Order: the ledger condemns; only then the publisher fails.
        assert_eq!(l.condemn(), Ok(m1.gen));
        let _ = p.fail(s1.gen, Fail::Revert);
        assert!(p.needs_rebuild());
        assert!(l.begin_frame(&m1, false).is_err() && !l.kept_is_proven());
        // Drained at once: nothing of the failed commit is handed out yet.
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        let (s2, rebuilt) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        assert_eq!(rebuilt, 7);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s2.gen).unwrap();
        assert!(!p.needs_rebuild() && l.kept_is_proven());
        assert_eq!(retire_all(&mut p, &mut l), (7, 0));
        assert_eq!(l.collect().len(), 7);
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        l.settled().unwrap();
    }

    #[test]
    fn c06_r7_02_a_rebuild_that_fails_in_probation_hands_over_every_failed_part_once() {
        let (mut p, mut l, _, _) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::GEOM, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        let first = squeeze(&mut p, &mut l, Pressure::L1).unwrap();
        assert_eq!((first.retired.len(), first.refused.len()), (7, 0));
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::GpuError),
            Verdict::RebuildRequired
        );
        assert!(p.fail(s2.gen, Fail::Revert).is_err() && p.needs_rebuild());
        assert_eq!(
            retire_all(&mut p, &mut l),
            (0, 0),
            "drained right after fail"
        );
        // Full rebuild S3. No pressure this time. One bound frame stays out.
        let (s3, rebuilt) = publish(&mut p, &mut l, Delta::LIGHT, 3);
        assert_eq!(rebuilt, 7);
        let m3 = mirror(&s3);
        l.advance(&m3).unwrap();
        let late = l.begin_frame(&m3, true).unwrap();
        bind_all(&mut l, &late);
        let late = l.submit(late).unwrap();
        assert_eq!(
            frame(&mut l, &m3, true, Outcome::GpuError),
            Verdict::RebuildRequired
        );
        assert!(p.fail(s3.gen, Fail::Revert).is_err() && p.needs_rebuild());
        assert_eq!(
            retire_all(&mut p, &mut l),
            (0, 0),
            "drained right after fail"
        );
        // Rebuild again; this one draws.
        let (s4, rebuilt) = publish(&mut p, &mut l, Delta::LIGHT, 4);
        assert_eq!(rebuilt, 7);
        let m4 = mirror(&s4);
        l.advance(&m4).unwrap();
        assert_eq!(
            frame(&mut l, &m4, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s4.gen).unwrap();
        // Both failed commits, seven parts each, once, none refused.
        assert_eq!(retire_all(&mut p, &mut l), (14, 0));
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        // S3's parts are still bound by the frame in flight.
        assert_eq!(l.collect().len(), 14);
        assert!(l.settled().is_err());
        assert_eq!(l.end(late, Outcome::Completed), Ok(Verdict::Done));
        assert_eq!(l.collect().len(), 7);
        assert!(l.collect().is_empty());
        l.settled().unwrap();
        let (s5, _) = publish(&mut p, &mut l, Delta::LIGHT, 5);
        let m5 = mirror(&s5);
        l.advance(&m5).unwrap();
        assert_eq!(
            frame(&mut l, &m5, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s5.gen).unwrap();
    }

    #[test]
    fn c06_r6_05_rebuild_then_pressure_then_confirm_retires_the_quarantine_once() {
        let (mut p, mut l, _, _) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::GEOM, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        let first = squeeze(&mut p, &mut l, Pressure::L1).unwrap();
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
        let second = squeeze(&mut p, &mut l, Pressure::L1).unwrap();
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
        assert!(squeeze(&mut p, &mut l, Pressure::L1)
            .unwrap()
            .refused
            .is_empty());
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
        assert!(squeeze(&mut p, &mut l, Pressure::L1)
            .unwrap()
            .refused
            .is_empty());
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

    fn bound(l: &mut Ledger, s: &Snap) -> Pending {
        let t = l.begin_frame(s, true).unwrap();
        bind_all(l, &t);
        l.submit(t).unwrap()
    }

    /// JC-R9-01, the reviewer's sequence on both real files: two frames of
    /// S2 in flight, the first completes, the second fails.
    #[test]
    fn jc_r9_01_a_late_error_of_the_same_commit_still_rolls_back_to_the_old_scene() {
        let (mut p, mut l, s1, m1) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::GEOM, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        let (f2, f3) = (bound(&mut l, &m2), bound(&mut l, &m2));
        // First success: passed, not proven. Neither side lets the standby go.
        assert_eq!(l.end(f2, Outcome::Completed), Ok(Verdict::Passed));
        assert_eq!(p.in_probation(), Some(s2.gen));
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        assert!(l.collect().is_empty() && l.last_good() == Some(m1));
        assert_eq!(l.end(f3, Outcome::GpuError), Ok(Verdict::Rollback));
        let back = p.fail(s2.gen, Fail::Revert).unwrap();
        let m3 = mirror(&back.snapshot);
        assert_eq!(m3.parts, mirror(&s1).parts);
        l.advance_with(&m3, How::Rollback, Vec::new()).unwrap();
        // Only the failed commit's parts are released.
        assert_eq!(retire_all(&mut p, &mut l), (7, 0));
        assert_eq!(l.collect().len(), 7);
        assert_eq!(frame(&mut l, &m3, false, Outcome::Completed), Verdict::Done);
        l.settled().unwrap();
        // Control: both complete, the second one proves it; a frame opened
        // after the first success is not waited for and its late error is Sticky.
        let (s4, _) = publish(&mut p, &mut l, Delta::GEOM, 3);
        let m4 = mirror(&s4);
        l.advance(&m4).unwrap();
        let (a, b) = (bound(&mut l, &m4), bound(&mut l, &m4));
        assert_eq!(l.end(a, Outcome::Completed), Ok(Verdict::Passed));
        let c = bound(&mut l, &m4);
        assert_eq!(l.end(b, Outcome::Completed), Ok(Verdict::Confirmed));
        p.confirm(s4.gen).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (7, 0));
        assert_eq!(l.end(c, Outcome::GpuError), Ok(Verdict::Sticky));
        // Late error after the boundary: condemn, then fail, then rebuild.
        assert_eq!(l.condemn(), Ok(m4.gen));
        let _ = p.fail(s4.gen, Fail::Revert);
        assert!(p.needs_rebuild());
    }

    /// C06-R9-01: a proposal made before a rollback verdict, a proposal of
    /// another publisher, and a proposal used twice all change nothing.
    #[test]
    fn c06_r9_01_stale_foreign_and_repeated_handovers_leave_the_standby_alone() {
        let (mut p, mut l, s1, m1) = started();
        let (mut other, _, _, _) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::GEOM, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        // A real proposal, taken while it was still good.
        let early = p.propose_forfeit().unwrap();
        let listed = early.items();
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::GpuError),
            Verdict::Rollback
        );
        // Used after the verdict: the ledger refuses first, the publisher is never asked.
        assert!(l
            .forfeit_handover(&listed, || p.apply_forfeit(early).is_ok())
            .is_err());
        assert_eq!(p.in_probation(), Some(s2.gen));
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        assert!(l.last_good() == Some(m1) && l.kept_is_proven());
        // The rollback is carried out and works.
        let back = p.fail(s2.gen, Fail::Revert).unwrap();
        let m3 = mirror(&back.snapshot);
        assert_eq!(m3.parts, mirror(&s1).parts);
        l.advance_with(&m3, How::Rollback, Vec::new()).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (7, 0));
        l.collect();
        // Next commit in probation. A proposal from another publisher: refused by
        // the publisher, and then the ledger does not move either.
        let (s4, _) = publish(&mut p, &mut l, Delta::GEOM, 3);
        let m4 = mirror(&s4);
        l.advance(&m4).unwrap();
        let (o2, _) = {
            let mut scratch = ledger();
            publish(&mut other, &mut scratch, Delta::GEOM, 2)
        };
        let _ = o2;
        let foreign = other.propose_forfeit().unwrap();
        assert_eq!(
            l.forfeit_handover(&foreign.items(), || p.apply_forfeit(foreign).is_ok()),
            Err(Fault::HandoverRefused)
        );
        assert_eq!(p.in_probation(), Some(s4.gen));
        assert!(l.kept_is_proven() && l.collect().is_empty());
        // A good handover, once. The same proposal again is stale.
        let good = p.propose_forfeit().unwrap();
        let again = p.propose_forfeit().unwrap();
        let listed = good.items();
        let r = l
            .forfeit_handover(&listed, || p.apply_forfeit(good).is_ok())
            .unwrap();
        assert_eq!((r.retired.len(), r.refused.len()), (7, 0));
        assert_eq!(
            l.forfeit_handover(&listed, || p.apply_forfeit(again).is_ok()),
            Err(Fault::HandoverRefused)
        );
        assert_eq!(p.forfeited(), Some(s4.gen));
        assert_eq!(
            frame(&mut l, &m4, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s4.gen).unwrap();
        retire_all(&mut p, &mut l);
        l.collect();
        l.settled().unwrap();
    }

    /// JC-R8-02 negative control. A holder list kept apart from the ledger
    /// (here: what the frame really bound) sees a release under a frame in
    /// flight when one ledger touch was forgotten. The ledger cannot.
    #[test]
    fn jc_r8_02_an_independent_holder_list_catches_a_release_the_ledger_allowed() {
        let (mut p, mut l, _, _) = started();
        // Edit by hand, so that the allocations are known outside the ledger.
        let g = p.target(Delta::GEOM, 2, &[]).unwrap();
        let vv = p.building().unwrap().1;
        let mut objects = Vec::new();
        for part in p.needed() {
            let lease = l
                .admit(
                    SCENE,
                    Class::Snapshot,
                    MIB,
                    Bind::part(part as u8, g.0),
                    Track::Touch,
                )
                .unwrap();
            objects.push((part as u8, lease.id()));
            p.deliver(g, part, vv).unwrap();
        }
        let s2 = p.commit().unwrap();
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        assert_eq!(objects.len(), 7);
        // This frame binds all seven objects on the GPU; the encoder forgot
        // to tell the ledger about the main geometry.
        let held: Vec<LeaseId> = objects.iter().map(|o| o.1).collect();
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s2.gen).unwrap();
        let t = l.begin_frame(&m2, false).unwrap();
        for part in 1..7u8 {
            l.touch_part(&t, part).unwrap();
        }
        let late = l.submit(t).unwrap();
        retire_all(&mut p, &mut l);
        l.collect();
        // The next edit replaces everything; the old frame is still out.
        let (s3, _) = publish(&mut p, &mut l, Delta::GEOM, 3);
        let m3 = mirror(&s3);
        l.advance(&m3).unwrap();
        assert_eq!(
            frame(&mut l, &m3, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s3.gen).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (7, 0));
        // The audit runs on what `collect` is about to hand to the releaser.
        let about_to_free: Vec<LeaseId> = l.collect().into_iter().map(|r| r.id).collect();
        let early: Vec<LeaseId> = about_to_free
            .iter()
            .copied()
            .filter(|id| held.contains(id))
            .collect();
        assert_eq!(early, vec![objects[0].1], "the forgotten bind, and only it");
        // Positive control: once the frame is back nothing it held is in use.
        assert_eq!(l.end(late, Outcome::Completed), Ok(Verdict::Done));
        let rest: Vec<LeaseId> = l.collect().into_iter().map(|r| r.id).collect();
        assert_eq!(rest.len(), 6);
        assert!(rest.iter().all(|id| held.contains(id)));
        l.settled().unwrap();
    }

    // ---- JC-R7-03: every sequence of up to DEPTH events, both state machines together ----

    struct Sim {
        p: Publisher,
        l: Ledger,
        cur: Snap,
        rev: u64,
        late: Vec<(Pending, u64)>,
        owed: Vec<(u8, u64)>,
        handed: Vec<(u8, u64)>,
        freed: Vec<LeaseId>,
        trace: String,
        /// A verdict the caller has received and not acted on yet. Pressure
        /// and late receipts may arrive in between; nothing else may.
        owed_verdict: Option<(Verdict, u64)>,
        /// Rollback, RebuildRequired, Sticky, Confirmed, Unproven+Late, forfeits, refused forfeits.
        seen: [u64; 7],
    }

    impl Sim {
        fn new() -> Sim {
            let (p, l, _, m1) = started();
            Sim {
                p,
                l,
                cur: m1,
                rev: 1,
                late: Vec::new(),
                owed: Vec::new(),
                handed: Vec::new(),
                freed: Vec::new(),
                trace: String::new(),
                owed_verdict: None,
                seen: [0; 7],
            }
        }
        /// Everything the publisher hands out is retired once; refusals are kept and retried.
        fn drain(&mut self, extra: Vec<(u8, u64)>) {
            let fresh: Vec<(u8, u64)> = extra.into_iter().chain(items(&mut self.p)).collect();
            // JC-R8-02: what the publisher hands out is not one of its own roots.
            let roots = Publisher::roots_of(&self.p);
            for item in &fresh {
                assert!(
                    !roots.iter().any(|(q, g, _)| (*q as u8, g.0) == *item),
                    "{}: handed out {item:?} while the publisher still holds it: {roots:?}",
                    self.trace
                );
                assert!(
                    !self.handed.contains(item),
                    "{}: part {item:?} handed out twice",
                    self.trace
                );
                self.handed.push(*item);
            }
            let all: Vec<(u8, u64)> = self.owed.drain(..).chain(fresh).collect();
            for (part, gen) in all {
                assert!(
                    self.cur.parts[part as usize] != gen || self.l.rebuild_required().is_some(),
                    "{}: a part of the snapshot in use was handed out: {part} {gen}",
                    self.trace
                );
                if !self.l.retire_part(part, gen).refused.is_empty() {
                    self.owed.push((part, gen));
                }
            }
            for released in self.l.collect() {
                assert!(
                    !self.freed.contains(&released.id),
                    "{}: freed twice",
                    self.trace
                );
                self.freed.push(released.id);
            }
        }
        fn rebuild(&mut self) {
            assert!(self.p.needs_rebuild(), "{}: no rebuild owed", self.trace);
            self.rev += 1;
            let (s, n) = publish(&mut self.p, &mut self.l, Delta::LIGHT, self.rev);
            assert_eq!(n, 7, "{}: a rebuild reused a part", self.trace);
            self.cur = mirror(&s);
            self.l.advance(&self.cur).unwrap_or_else(|e| {
                panic!("{}: ledger refuses the rebuilt commit: {e:?}", self.trace)
            });
        }
        fn settle(&mut self, v: Verdict, gen: u64) {
            match v {
                Verdict::Rollback => self.seen[0] += 1,
                Verdict::RebuildRequired => self.seen[1] += 1,
                Verdict::Sticky => self.seen[2] += 1,
                Verdict::Confirmed => self.seen[3] += 1,
                Verdict::Unproven | Verdict::Late => self.seen[4] += 1,
                _ => {}
            }
            if matches!(
                v,
                Verdict::Rollback | Verdict::RebuildRequired | Verdict::Sticky
            ) {
                // A proven commit can fail twice before the caller acts: the same
                // verdict again is the same debt. Anything else is a finding.
                assert!(
                    self.owed_verdict.is_none() || self.owed_verdict == Some((v, gen)),
                    "{}: {v:?} for {gen} while {:?} is owed",
                    self.trace,
                    self.owed_verdict
                );
                self.owed_verdict = Some((v, gen));
                return;
            }
            self.act(v, gen);
        }
        /// Carry out the verdict that is owed, if any.
        fn finish(&mut self) {
            if let Some((v, gen)) = self.owed_verdict.take() {
                self.act(v, gen);
            }
        }
        fn act(&mut self, v: Verdict, gen: u64) {
            match v {
                Verdict::Confirmed => self.p.confirm(c05::Gen(gen)).unwrap_or_else(|e| {
                    panic!(
                        "{}: ledger confirmed {gen}, publisher refuses: {e}",
                        self.trace
                    )
                }),
                Verdict::Rollback => {
                    let back = self
                        .p
                        .fail(c05::Gen(gen), Fail::Revert)
                        .unwrap_or_else(|e| {
                            panic!(
                                "{}: ledger wants a rollback, publisher has none: {e}",
                                self.trace
                            )
                        });
                    self.cur = mirror(&back.snapshot);
                    self.l
                        .advance_with(&self.cur, How::Rollback, Vec::new())
                        .unwrap_or_else(|e| {
                            panic!("{}: ledger refuses its own rollback: {e:?}", self.trace)
                        });
                }
                Verdict::RebuildRequired => {
                    let _ = self.p.fail(c05::Gen(gen), Fail::Revert);
                    self.rebuild();
                }
                // Proven commit failed: condemn first, fail only if that was accepted.
                Verdict::Sticky => {
                    if self.l.condemn().is_ok() {
                        let _ = self.p.fail(c05::Gen(gen), Fail::Revert);
                        self.rebuild();
                    }
                }
                _ => {}
            }
            self.drain(Vec::new());
        }
        fn open(&mut self) -> Option<Pending> {
            let t = self.l.begin_frame(&self.cur, true).ok()?;
            bind_all(&mut self.l, &t);
            Some(self.l.submit(t).unwrap())
        }
        /// False when the event does not apply in this state.
        fn step(&mut self, event: u8) -> bool {
            self.trace.push_str(
                [
                    "E ",
                    "ok ",
                    "err ",
                    "L1 ",
                    "L2 ",
                    "open ",
                    "late-ok ",
                    "late-err ",
                ][event as usize],
            );
            // Pressure and late receipts can land before the owed verdict is acted on.
            if !matches!(event, 3 | 4 | 6 | 7) {
                self.finish();
            }
            match event {
                0 => {
                    self.rev += 1;
                    let Ok(g) = self.p.target(Delta::LIGHT, self.rev, &[]) else {
                        return false;
                    };
                    let vv = self.p.building().unwrap().1;
                    for part in self.p.needed() {
                        self.l
                            .admit(
                                SCENE,
                                Class::Snapshot,
                                MIB,
                                Bind::part(part as u8, g.0),
                                Track::Touch,
                            )
                            .unwrap();
                        self.p.deliver(g, part, vv).unwrap();
                    }
                    self.cur = mirror(&self.p.commit().unwrap());
                    self.l.advance(&self.cur).unwrap_or_else(|e| {
                        panic!("{}: ledger refuses a commit: {e:?}", self.trace)
                    });
                    self.drain(Vec::new());
                }
                1 | 2 => {
                    let Some(pending) = self.open() else {
                        return false;
                    };
                    let gen = self.cur.gen;
                    let outcome = [Outcome::Completed, Outcome::GpuError][event as usize - 1];
                    let v = self.l.end(pending, outcome).unwrap();
                    self.settle(v, gen);
                }
                3 | 4 => {
                    if event == 4 {
                        self.p.cancel_build();
                    }
                    if let Some(proposal) = self.p.propose_forfeit() {
                        let p = &mut self.p;
                        match self
                            .l
                            .forfeit_handover(&[], || p.apply_forfeit(proposal).is_ok())
                        {
                            Ok(_) => self.seen[5] += 1,
                            Err(_) => self.seen[6] += 1,
                        }
                    }
                    self.drain(Vec::new());
                }
                5 => {
                    if self.late.len() >= 2 {
                        return false;
                    }
                    let Some(pending) = self.open() else {
                        return false;
                    };
                    self.late.push((pending, self.cur.gen));
                }
                _ => {
                    if self.late.is_empty() {
                        return false;
                    }
                    let (pending, gen) = self.late.remove(0);
                    let outcome = [Outcome::Completed, Outcome::GpuError][event as usize - 6];
                    let v = self.l.end(pending, outcome).unwrap();
                    self.settle(v, gen);
                }
            }
            true
        }
        /// Let everything finish, prove the commit in use, and count.
        fn quiesce(&mut self) {
            self.trace.push_str("| ");
            self.finish();
            while self.step(6) {}
            self.finish();
            for _ in 0..3 {
                if self.l.kept_is_proven()
                    && !self.p.needs_rebuild()
                    && self.p.in_probation().is_none()
                {
                    break;
                }
                assert!(self.step(1), "{}: cannot draw", self.trace);
            }
            self.drain(Vec::new());
            assert!(
                self.owed.is_empty(),
                "{}: never retired: {:?}",
                self.trace,
                self.owed
            );
            assert!(
                self.l.kept_is_proven() && !self.p.needs_rebuild(),
                "{}: not back to a proven commit",
                self.trace
            );
            self.l
                .settled()
                .unwrap_or_else(|e| panic!("{}: not settled: {e:?}", self.trace));
            // And an ordinary edit still goes through.
            assert!(
                self.step(0) && self.step(1),
                "{}: cannot continue",
                self.trace
            );
        }
    }

    #[test]
    fn jc_r7_03_every_event_sequence_up_to_depth_five_ends_settled() {
        const DEPTH: u32 = 5;
        const EVENTS: u64 = 8;
        let (mut ran, mut skipped) = (0u64, 0u64);
        let mut seen = [0u64; 7];
        for length in 1..=DEPTH {
            'next: for code in 0..EVENTS.pow(length) {
                let mut sim = Sim::new();
                let mut c = code;
                for _ in 0..length {
                    if !sim.step((c % EVENTS) as u8) {
                        skipped += 1;
                        continue 'next;
                    }
                    c /= EVENTS;
                }
                sim.quiesce();
                ran += 1;
                for (total, one) in seen.iter_mut().zip(sim.seen) {
                    *total += one;
                }
            }
        }
        println!(
            "event enumeration: {ran} sequences ran to a settled end, {skipped} not applicable"
        );
        println!(
            "verdicts acted on: Rollback {} RebuildRequired {} Sticky {} Confirmed {} Unproven/Late {}; forfeits {} refused-while-rollback-owed {}",
            seen[0], seen[1], seen[2], seen[3], seen[4], seen[5], seen[6]
        );
        assert!(ran > 1000 && seen.iter().all(|n| *n > 0), "{seen:?}");
    }
}
