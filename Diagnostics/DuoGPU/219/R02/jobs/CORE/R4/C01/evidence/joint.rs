//! C01 R4 evidence · C01 `Ledger` and C05 `Publisher` compiled together.
//!
//! Both files are referenced where their authors keep them, nothing is
//! copied or edited. The log records the digest of C05's file at run time.
//! The only glue is the one line in `mirror`.
#[path = "../budget219.rs"]
mod c01;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R4/C05/static/src/c05_world.rs"]
mod c05;

#[cfg(test)]
mod joint {
    use super::c01::*;
    use super::c05::{
        self, Delta, Edit, Fail, Part, Pressure, Publisher, Retired, Snapshot, World, ALL_PARTS,
    };

    const MIB: u64 = 1 << 20;
    const SCENE: Owner = Owner("scene");
    /// C05's real K06-340 triangle stream (sha256 69428e65…43bbeef, 360,652 bytes).
    const FIXTURE: &str =
        "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R3/C05/static/evidence/k06-340.bin";

    fn mirror(s: &Snapshot) -> Snap {
        let (gen, vv, parts) = s.mirror();
        Snap { gen, vv, parts }
    }
    fn pairs(r: &[Retired]) -> Vec<(u8, u64)> {
        r.iter().map(|r| (r.part as u8, r.gen.0)).collect()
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
    fn frame(l: &mut Ledger, s: &Snap, probation: bool, o: Outcome) -> Verdict {
        let t = l.begin_frame(s, probation).unwrap();
        let pending = l.submit(t).unwrap();
        l.end(pending, o).unwrap()
    }
    fn retire_all(p: &mut Publisher, l: &mut Ledger) -> (usize, usize) {
        let r = l.retire_parts(&pairs(&p.take_retired()));
        (r.retired.len(), r.refused.len())
    }
    /// First commit, proven by one frame.
    fn started(rev: u64) -> (Publisher, Ledger, Snapshot, Snap) {
        let mut p = Publisher::new(&ALL_PARTS, false).unwrap();
        let mut l = ledger();
        let (s1, _) = publish(&mut p, &mut l, Delta::ALL, rev);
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
        let (mut p, mut l, s1, _) = started(1);
        let (s2, relit) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        assert_eq!(
            (relit.len(), s2.version(Part::Rt)),
            (2, s1.version(Part::Rt))
        );
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        // Both sides hold the replaced shadow until a frame proves commit 2.
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        assert_eq!(l.retire_part(Part::Shadow as u8, s1.gen.0).refused.len(), 1);
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s2.gen).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (2, 0));
        assert_eq!(l.collect().len(), 2);
        l.settled().unwrap();
        // A geometry edit whose first frame fails on the GPU.
        let (s3, rebuilt) = publish(&mut p, &mut l, Delta::GEOM, 3);
        assert_eq!(rebuilt.len(), 7);
        let m3 = mirror(&s3);
        l.advance(&m3).unwrap();
        assert_eq!(
            frame(&mut l, &m3, true, Outcome::GpuError),
            Verdict::Rollback
        );
        // Retry is not a way to keep a failed probation commit.
        assert!(p.fail(s3.gen, Fail::Retry).is_err());
        let back = p.fail(s3.gen, Fail::Revert).unwrap();
        assert_eq!(back.revert_world_to, Some(2));
        let m4 = mirror(&back.snapshot);
        assert!(m4.gen > m3.gen && m4.parts == m2.parts);
        l.advance_with(&m4, How::Rollback, Vec::new()).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (7, 0));
        assert_eq!(l.collect().len(), 7);
        assert_eq!(frame(&mut l, &m4, false, Outcome::Completed), Verdict::Done);
        l.settled().unwrap();
        assert!(p.deliver(s3.gen, Part::Rt, s3.vv).is_err());
        assert!(matches!(l.advance(&m3), Err(Fault::StaleSnapshot { .. })));
    }

    #[test]
    fn c06_r3_01_pressure_in_probation_then_forfeit_then_retire_and_no_deadlock() {
        let (mut p, mut l, s1, _) = started(1);
        let (s2, _) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        for level in [Level::Trim, Level::Shed, Level::Emergency] {
            assert!(l.pressure(level).is_empty(), "{level:?}");
        }
        // Fixed order: publisher first, then one ledger call that forfeits
        // and retires what the publisher gave up.
        let given_up = p.pressure(Pressure::L1);
        assert_eq!(given_up.len(), 2);
        assert_eq!(p.in_probation(), None);
        let r = l.forfeit_rollback(&pairs(&given_up));
        assert_eq!((r.retired.len(), r.refused.len()), (2, 0));
        // The same entries are still in take_retired(); handing them over
        // again loses nothing and retires nothing twice.
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        assert_eq!(l.collect().len(), 2);
        assert_eq!(
            l.retire_part(Part::Shadow as u8, s1.gen.0),
            Retire::default()
        );
        while l.level() != Level::Normal {
            l.relax().unwrap();
        }
        // The first completed frame is still reported, and C05 takes it.
        assert_eq!(
            frame(&mut l, &m2, false, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s2.gen).unwrap();
        // No deadlock: the next edit goes through on both sides.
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
    fn c06_r3_02_a_late_failure_does_not_touch_the_next_edit() {
        let (mut p, mut l, _, _) = started(1);
        let (s2, _) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        let a = l.begin_frame(&m2, true).unwrap();
        let a = l.submit(a).unwrap();
        let b = l.begin_frame(&m2, true).unwrap();
        let b = l.submit(b).unwrap();
        assert_eq!(l.end(a, Outcome::GpuError), Ok(Verdict::Rollback));
        let back = p.fail(s2.gen, Fail::Revert).unwrap();
        l.advance_with(&mirror(&back.snapshot), How::Rollback, Vec::new())
            .unwrap();
        let (s4, _) = publish(&mut p, &mut l, Delta::LIGHT, 3);
        l.advance(&mirror(&s4)).unwrap();
        // The second frame of the failed commit ends only now.
        assert_eq!(l.end(b, Outcome::GpuError), Ok(Verdict::Late));
        assert_eq!(p.in_probation(), Some(s4.gen));
        assert_eq!(
            frame(&mut l, &mirror(&s4), true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s4.gen).unwrap();
    }

    #[test]
    fn c06_r3_03_dropping_rt_holds_the_blas_until_the_reduced_snapshot_is_proven() {
        let (mut p, mut l, s1, _) = started(1);
        // Not while a build is in progress.
        let g = p.target(Delta::LIGHT, 2, &[]).unwrap();
        assert!(p.drop_parts(&[Part::Rt]).is_err() && p.enable_parts(&[Part::Rt]).is_err());
        p.fail(g, Fail::Revert).unwrap();
        let s2 = p.drop_parts(&[Part::Rt]).unwrap().expect("a new snapshot");
        assert_eq!(
            (s2.version(Part::Rt), s2.version(Part::GlassMask)),
            (None, None)
        );
        let m2 = mirror(&s2);
        // The reduced snapshot is on probation on both sides. Nothing is
        // retired yet, and nothing is lost.
        assert_eq!(p.in_probation(), Some(s2.gen));
        l.advance(&m2).unwrap();
        assert_eq!(retire_all(&mut p, &mut l), (0, 0));
        assert_eq!(l.retire_part(Part::Rt as u8, s1.gen.0).refused.len(), 1);
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::Completed),
            Verdict::Confirmed
        );
        p.confirm(s2.gen).unwrap();
        // Now the BLAS and the glass mask go, on both sides.
        assert_eq!(retire_all(&mut p, &mut l), (2, 0));
        assert_eq!(l.collect().len(), 2);
        assert_eq!(p.in_probation(), None);
        l.settled().unwrap();
        // RT comes back with the next build, not by reviving the old BLAS.
        p.enable_parts(&[Part::Rt]).unwrap();
        let (s3, rebuilt) = publish(&mut p, &mut l, Delta::LIGHT, 2);
        assert!(rebuilt.len() >= 3 && s3.version(Part::Rt) == Some(s3.gen));
        l.advance(&mirror(&s3)).unwrap();
    }

    #[test]
    fn real_k06_340_removal_fails_on_its_first_frame_and_the_old_world_stays() {
        let bytes = std::fs::read(FIXTURE).expect("C05 fixture");
        assert_eq!(bytes.len(), 360_652);
        let stream = c05::load_fixture(&bytes).unwrap();
        let before = stream.hit_digest();
        let k06 = *stream
            .owners()
            .iter()
            .filter(|o| **o != 0)
            .max_by_key(|o| stream.tris.iter().filter(|t| t.owner == **o).count())
            .unwrap();
        assert_eq!(stream.tris.iter().filter(|t| t.owner == k06).count(), 3245);
        let mut world = World::new(stream);
        let (mut p, mut l, s1, m1) = started(1);
        // The base world is what commit 1 was built from, and it is proven.
        world.mark_published();
        let edit = world.edit(Edit::Remove { id: k06 }).unwrap();
        assert!(edit.next.tris.iter().all(|t| t.owner != k06));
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
        assert_eq!(back.snapshot.version(Part::Rt), s1.version(Part::Rt));
    }
}
