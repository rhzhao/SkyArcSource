//! C01 R4 evidence: the C06-R3 counterexamples that concern C01, run against
//! the unmodified R3 file. Every test asserts the DEFECTIVE R3 behaviour, so
//! a pass means the finding is reproduced. The fixes are in ../budget219.rs.
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R3/C01/budget219.rs"]
mod r3;

#[cfg(test)]
mod repro {
    use super::r3::*;
    const MIB: u64 = 1 << 20;
    const SCENE: Owner = Owner("scene");
    const RT: u8 = 1;
    const SHADOW: u8 = 3;

    fn snap(gen: u64, geom: u64, light: u64) -> Snap {
        Snap {
            gen,
            vv: [geom, light, 1],
            parts: [geom, geom, geom, light, light, geom, geom, 0],
        }
    }
    fn flying() -> Ledger {
        let mut l = Ledger::new(Limits {
            normal: false,
            arm: "VS",
            variant: false,
            peak: 256 * MIB,
            shed_to: 128 * MIB,
            owners: vec![(SCENE, 256 * MIB)],
            in_flight: 3,
            touch_reclaim: true,
            cooldown: 0,
        });
        l.advance(&snap(1, 1, 1)).unwrap();
        l.enter(Phase::Flight).unwrap();
        l
    }
    fn core(l: &mut Ledger, part: u8, gen: u64) -> Lease {
        l.admit(
            SCENE,
            Class::Snapshot,
            MIB,
            Bind::part(part, gen),
            Track::Touch,
        )
        .unwrap()
    }
    fn frame(l: &mut Ledger, s: &Snap, probation: bool, o: Outcome) -> Verdict {
        let t = l.begin_frame(s, probation).unwrap();
        let p = l.submit(t).unwrap();
        l.end(p, o).unwrap()
    }

    #[test]
    fn c06_r3_01_retiring_before_the_forfeit_loses_the_entry_silently() {
        let mut l = flying();
        let (s1, s2) = (snap(1, 1, 1), snap(2, 1, 2));
        let _shadow1 = core(&mut l, SHADOW, 1);
        frame(&mut l, &s1, true, Outcome::Completed);
        l.advance(&s2).unwrap();
        // The caller has already emptied take_retired(). It gets an empty
        // list back and no sign that a lease was refused.
        assert_eq!(l.retire_part(SHADOW, 1), Vec::<LeaseId>::new());
        assert!(l.report().held > 0);
    }

    #[test]
    fn c06_r3_02_a_late_failure_of_an_old_commit_asks_for_a_second_rollback() {
        let mut l = flying();
        let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
        frame(&mut l, &s1, true, Outcome::Completed);
        l.advance(&s2).unwrap();
        let a = l.begin_frame(&s2, true).unwrap();
        let a = l.submit(a).unwrap();
        let b = l.begin_frame(&s2, true).unwrap();
        let b = l.submit(b).unwrap();
        assert_eq!(l.end(a, Outcome::GpuError), Ok(Verdict::Rollback));
        l.advance_with(
            &Snap {
                gen: 3,
                vv: [3, 3, 1],
                parts: s1.parts,
            },
            How::Rollback,
            Vec::new(),
        )
        .unwrap();
        l.advance(&snap(4, 4, 4)).unwrap();
        // Commit 4 is in use. The stale frame of commit 2 rolls it back.
        assert_eq!(l.end(b, Outcome::GpuError), Ok(Verdict::Rollback));
    }

    #[test]
    fn c06_r3_03_a_drop_sent_as_a_publish_leaks_the_blas_and_asks_for_a_confirm() {
        let mut l = flying();
        let s1 = snap(1, 1, 1);
        let _rt1 = core(&mut l, RT, 1);
        frame(&mut l, &s1, true, Outcome::Completed);
        let mut s2 = Snap { gen: 2, ..s1 };
        (s2.parts[RT as usize], s2.parts[5]) = (0, 0);
        l.advance_with(&s2, How::Publish, Vec::new()).unwrap();
        // R3 has no way to say "this is a drop": commit 1 stays protected.
        assert!(l.retire_part(RT, 1).is_empty());
        assert_eq!(
            frame(&mut l, &s2, false, Outcome::Completed),
            Verdict::Confirmed
        );
    }

    #[test]
    fn c06_r3_06_a_refused_arm_retires_the_blas_in_use_and_rollback_promotes_unproven() {
        let mut l = flying();
        let s1 = snap(1, 1, 1);
        let rt1 = core(&mut l, RT, 1);
        let rt_id = rt1.id();
        let g = l.feature("hiz").unwrap();
        assert_eq!(
            l.arm(g, Bind::part(RT, 1), vec![rt1]),
            Err(Fault::WrongClass(Class::Snapshot))
        );
        // The BLAS of the snapshot in use is now retired.
        let t = l.begin_frame(&s1, false).unwrap();
        assert_eq!(l.touch(&t, rt_id), Err(Fault::Retired));
        l.cancel(t).unwrap();

        let mut l = flying();
        frame(&mut l, &s1, true, Outcome::Completed);
        let s2 = snap(2, 2, 2);
        l.advance(&s2).unwrap();
        // No frame of commit 2 has completed, yet it becomes the kept one.
        assert_eq!(l.advance_with(&s2, How::Rollback, Vec::new()), Ok(()));
        assert_eq!(l.last_good(), Some(s2));

        let mut l = flying();
        frame(&mut l, &s1, true, Outcome::Completed);
        l.advance(&s2).unwrap();
        // A publish revives a part version that only the kept snapshot has.
        let revived = Snap {
            gen: 3,
            vv: [2, 2, 1],
            parts: [3, 1, 3, 3, 3, 3, 3, 0],
        };
        assert_eq!(l.advance(&revived), Ok(()));
    }

    #[test]
    fn c06_r3_09_a_milder_call_after_an_emergency_returns_less() {
        let mut l = flying();
        let rt2 = core(&mut l, RT, 2);
        assert_eq!(l.pressure(Level::Emergency), vec![rt2.id()]);
        assert_eq!(l.pressure(Level::Trim), Vec::<LeaseId>::new());
        assert_eq!(l.level(), Level::Emergency);
    }
}
