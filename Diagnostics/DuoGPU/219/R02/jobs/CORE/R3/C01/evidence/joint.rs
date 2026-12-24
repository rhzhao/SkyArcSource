//! C01 R3 evidence · C01 `Ledger` and C05 `Publisher` compiled together.
//!
//! `c05_world.snapshot.rs` is a byte copy of C05's R3 static draft taken at
//! the time in `c05_world.snapshot.sha256`. Nothing in either file is edited.
//! The only glue is the one line in `mirror`.
#[path = "../budget219.rs"]
mod c01;
#[path = "c05_world.snapshot.rs"]
mod c05;

#[cfg(test)]
mod joint {
    use super::c01::*;
    use super::c05::{Delta, Fail, Part, Pressure, Publisher, Snapshot, ALL_PARTS};

    const MIB: u64 = 1 << 20;
    const SCENE: Owner = Owner("scene");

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
    fn publish(p: &mut Publisher, l: &mut Ledger, d: Delta, rev: u64) -> (Snapshot, Vec<LeaseId>) {
        let g = p.target(d, rev, &[]).unwrap();
        let vv = p.building().unwrap().1;
        let mut leases = Vec::new();
        for part in p.needed() {
            let bind = Bind::part(part as u8, g.0);
            let lease = l
                .admit(SCENE, Class::Snapshot, MIB, bind, Track::Touch)
                .unwrap();
            let job = l.begin_job(Job::Build, g.0).unwrap();
            l.touch(&job, lease.id()).unwrap();
            let job = l.submit(job).unwrap();
            // The fence: deliver only after the build's command buffer ended.
            assert_eq!(l.end(job, Outcome::Completed), Ok(Verdict::Done));
            p.deliver(g, part, vv).unwrap();
            leases.push(lease.id());
        }
        (p.commit().expect("all needed parts delivered"), leases)
    }
    fn frame(l: &mut Ledger, s: &Snap, binds: &[LeaseId], probation: bool, o: Outcome) -> Verdict {
        let t = l.begin_frame(s, probation).unwrap();
        for id in binds {
            l.touch(&t, *id).unwrap();
        }
        let pending = l.submit(t).unwrap();
        l.end(pending, o).unwrap()
    }
    fn retire_all(p: &mut Publisher, l: &mut Ledger) -> usize {
        p.take_retired()
            .iter()
            .map(|r| l.retire_part(r.part as u8, r.gen.0).len())
            .sum()
    }

    #[test]
    fn publish_relight_confirm_then_a_failed_edit_rolls_back_with_no_rebuild() {
        let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
        let mut l = ledger();

        // First commit: everything is new.
        let (s1, first) = publish(&mut p, &mut l, Delta::ALL, 1);
        assert_eq!(first.len(), 7);
        let m1 = mirror(&s1);
        l.advance_with(&m1, How::Publish, Vec::new()).unwrap();
        l.enter(Phase::Flight).unwrap();
        assert_eq!(
            frame(&mut l, &m1, &first, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s1.gen).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), 0);

        // Relight: only the light-dependent parts are rebuilt, the rest inherit.
        let (s2, relit) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        assert_eq!(relit.len(), 2);
        assert_eq!(s2.version(Part::Rt), s1.version(Part::Rt));
        let m2 = mirror(&s2);
        l.advance_with(&m2, How::Publish, Vec::new()).unwrap();
        // Both sides hold the replaced shadow until a frame proves commit 2.
        assert_eq!(retire_all(&mut p, &mut l), 0);
        assert!(l.retire_part(Part::Shadow as u8, s1.gen.0).is_empty());
        let rt = first[Part::Rt as usize];
        assert_eq!(
            frame(
                &mut l,
                &m2,
                &[rt, relit[0], relit[1]],
                true,
                Outcome::Completed
            ),
            Verdict::Confirmed
        );
        p.confirm(s2.gen).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), 2);
        assert_eq!(l.collect().len(), 2);
        l.settled().unwrap();

        // A geometry edit whose first frame fails on the GPU.
        let (s3, rebuilt) = publish(&mut p, &mut l, Delta::GEOM, 3);
        assert_eq!(rebuilt.len(), 7);
        let m3 = mirror(&s3);
        l.advance_with(&m3, How::Publish, Vec::new()).unwrap();
        assert_eq!(
            frame(&mut l, &m3, &rebuilt, true, Outcome::GpuError),
            Verdict::Rollback
        );
        // The only keep-old entry. C05 re-issues commit 2's parts as a new commit.
        let back = p.fail(s3.gen, Fail::Revert).unwrap();
        assert_eq!(back.revert_world_to, Some(2));
        let m4 = mirror(&back.snapshot);
        assert!(m4.gen > m3.gen && m4.parts == m2.parts);
        l.advance_with(&m4, How::Rollback, Vec::new()).unwrap();
        // The failed commit's seven parts go; nothing of commit 2 is rebuilt.
        assert_eq!(retire_all(&mut p, &mut l), 7);
        assert_eq!(l.collect().len(), 7);
        assert_eq!(
            frame(
                &mut l,
                &m4,
                &[rt, relit[0], relit[1]],
                false,
                Outcome::Completed
            ),
            Verdict::Done
        );
        for stale in rebuilt {
            let t = l.begin_frame(&m4, false).unwrap();
            assert_eq!(l.touch(&t, stale), Err(Fault::UnknownLease));
            l.cancel(t).unwrap();
        }
        l.settled().unwrap();
        // A late delivery for the failed commit is refused by the publisher,
        // and a late snapshot is refused by the ledger.
        assert!(p.deliver(s3.gen, Part::Rt, s3.vv).is_err());
        assert!(matches!(l.advance(&m3), Err(Fault::StaleSnapshot { .. })));
        let r = l.report();
        assert_eq!(
            (r.gpu_errors, r.fault_fallbacks, r.behind, r.run_valid),
            (1, 0, 0, false)
        );
    }

    #[test]
    fn pressure_gives_up_the_standby_on_both_sides_and_never_the_snapshot_in_use() {
        let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
        let mut l = ledger();
        let (s1, first) = publish(&mut p, &mut l, Delta::ALL, 1);
        let m1 = mirror(&s1);
        l.advance(&m1).unwrap();
        l.enter(Phase::Flight).unwrap();
        assert_eq!(
            frame(&mut l, &m1, &first, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s1.gen).unwrap();
        let (s2, relit) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        // Memory warning during probation. No level names a part in use.
        for level in [Level::Trim, Level::Shed, Level::Emergency] {
            assert!(l.pressure(level).is_empty(), "{level:?}");
        }
        p.pressure(Pressure::L1);
        // C05 released its standby. Until C01 is told, it still protects it.
        assert_eq!(retire_all(&mut p, &mut l), 0);
        l.forfeit_rollback();
        assert_eq!(l.retire_part(Part::Shadow as u8, s1.gen.0).len(), 1);
        assert_eq!(l.retire_part(Part::Lighting as u8, s1.gen.0).len(), 1);
        assert_eq!(l.collect().len(), 2);
        // With the standby gone a GPU error cannot roll back.
        assert!(p.fail(s2.gen, Fail::Revert).is_err());
        let rt = first[Part::Rt as usize];
        assert_eq!(
            frame(&mut l, &m2, &[rt, relit[0]], true, Outcome::GpuError),
            Verdict::Sticky
        );
        // The snapshot in use is still whole on both sides.
        assert_eq!(p.snapshot(), Some(&s2));
        assert_eq!(l.retire_id(rt), Err(Fault::Active));
        assert_eq!(
            frame(
                &mut l,
                &m2,
                &[rt, relit[0], relit[1]],
                false,
                Outcome::Completed
            ),
            Verdict::Done
        );
    }
}
