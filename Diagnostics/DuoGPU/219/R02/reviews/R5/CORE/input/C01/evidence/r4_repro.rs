//! C01 R5 evidence: the C06-R4 counterexamples that concern C01's ledger,
//! run against the unmodified R4 file. Every test asserts the DEFECTIVE R4
//! behaviour, so a pass means the finding is reproduced.
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R4/C01/budget219.rs"]
mod r4;

#[cfg(test)]
mod repro {
    use super::r4::*;
    const MIB: u64 = 1 << 20;
    const SCENE: Owner = Owner("scene");
    const RT: u8 = 1;

    fn snap(gen: u64, geom: u64, light: u64) -> Snap {
        Snap {
            gen,
            vv: [geom, light, 1],
            parts: [geom, geom, geom, light, light, geom, geom, 0],
        }
    }
    fn new() -> Ledger {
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
    fn flying() -> Ledger {
        let mut l = new();
        l.advance(&snap(1, 1, 1)).unwrap();
        l.enter(Phase::Flight).unwrap();
        l
    }
    fn frame(l: &mut Ledger, s: &Snap, probation: bool, o: Outcome) -> Verdict {
        let t = l.begin_frame(s, probation).unwrap();
        let p = l.submit(t).unwrap();
        l.end(p, o).unwrap()
    }

    #[test]
    fn c06_r4_01_an_unproven_forfeited_commit_becomes_a_rollback_target() {
        let mut l = flying();
        let (s1, s2, s3) = (snap(1, 1, 1), snap(2, 1, 2), snap(3, 3, 3));
        frame(&mut l, &s1, true, Outcome::Completed);
        l.advance(&s2).unwrap();
        l.forfeit_rollback(&[]);
        l.advance(&s3).unwrap();
        // No frame of commit 2 ever completed, yet commit 3 is told to roll back to it.
        assert_eq!(
            frame(&mut l, &s3, true, Outcome::GpuError),
            Verdict::Rollback
        );
        let reissue = Snap {
            gen: 4,
            vv: [4, 4, 1],
            parts: s2.parts,
        };
        assert_eq!(l.advance_with(&reissue, How::Rollback, Vec::new()), Ok(()));
    }

    #[test]
    fn c06_r4_03_a_late_success_confirms_the_commit_that_just_failed() {
        let mut l = flying();
        let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
        frame(&mut l, &s1, true, Outcome::Completed);
        l.advance(&s2).unwrap();
        let a = l.begin_frame(&s2, true).unwrap();
        let a = l.submit(a).unwrap();
        let b = l.begin_frame(&s2, true).unwrap();
        let b = l.submit(b).unwrap();
        let c = l.begin_frame(&s2, true).unwrap();
        let c = l.submit(c).unwrap();
        assert_eq!(l.end(a, Outcome::GpuError), Ok(Verdict::Rollback));
        // Settled in the same batch, before the caller rolls back.
        assert_eq!(l.end(b, Outcome::Completed), Ok(Verdict::Confirmed));
        assert_eq!(l.last_good(), Some(s2));
        let _ = c;
        // And two failures ask for two rollbacks.
        let mut l = flying();
        frame(&mut l, &s1, true, Outcome::Completed);
        l.advance(&s2).unwrap();
        let a = l.begin_frame(&s2, true).unwrap();
        let a = l.submit(a).unwrap();
        let b = l.begin_frame(&s2, true).unwrap();
        let b = l.submit(b).unwrap();
        assert_eq!(l.end(a, Outcome::GpuError), Ok(Verdict::Rollback));
        assert_eq!(l.end(b, Outcome::GpuError), Ok(Verdict::Rollback));
    }

    #[test]
    fn c06_r4_07_an_arm_before_the_first_snapshot_retires_a_core_part() {
        let mut l = new();
        let f = l.feature("hiz").unwrap();
        let rt = l
            .admit(SCENE, Class::Snapshot, MIB, Bind::part(RT, 1), Track::Touch)
            .unwrap();
        let rt_id = rt.id();
        assert_eq!(l.arm(f, Bind::NONE, vec![rt]), Err(Fault::NoSnapshot));
        // The BLAS of the first snapshot has been released before any frame.
        assert_eq!(l.collect().len(), 1);
        let s1 = snap(1, 1, 1);
        l.advance(&s1).unwrap();
        let t = l.begin_frame(&s1, false).unwrap();
        assert_eq!(l.touch(&t, rt_id), Err(Fault::UnknownLease));
        // A glass mask without ray tracing is accepted as a first snapshot.
        let mut no_rt = s1;
        no_rt.parts[RT as usize] = 0;
        assert_eq!(new().advance(&no_rt), Ok(()));
    }
}
