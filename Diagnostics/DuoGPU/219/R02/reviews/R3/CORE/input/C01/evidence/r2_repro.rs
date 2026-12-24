//! C01 R3 evidence: the C06-R2 counterexamples that concern C01, run against
//! the unmodified R2 file. Every test asserts the DEFECTIVE R2 behaviour, so
//! a pass means the finding is reproduced. The fixes are in ../budget219.rs.
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R2/C01/budget219.rs"]
mod r2;

#[cfg(test)]
mod repro {
    use super::r2::*;
    const MIB: u64 = 1 << 20;
    const DIR: Owner = Owner("solar07.dir");
    const RT: u8 = 1;
    const LIGHT: u8 = 1;
    const RESIDENT: u8 = 2;

    fn limits(arm: &'static str) -> Limits {
        Limits {
            normal: false,
            arm,
            variant: false,
            peak: 64 * MIB,
            owners: vec![(DIR, 32 * MIB)],
            in_flight: 3,
            touch_reclaim: true,
        }
    }
    fn snap(gen: u64, geom: u64, light: u64) -> Snap {
        Snap { gen, vv: [geom, light, 1], parts: [geom, geom, geom, light, light, geom, geom, 0] }
    }
    fn flying() -> Ledger {
        let mut l = Ledger::new(limits("VS"));
        l.advance(&snap(1, 1, 1)).unwrap();
        l.enter(Phase::Flight).unwrap();
        l
    }
    fn lease(l: &mut Ledger, bind: Bind) -> Lease {
        l.admit(DIR, Class::Generation, MIB, bind, Track::Touch).unwrap()
    }

    #[test]
    fn c06_r2_02_pressure_lists_the_blas_of_the_snapshot_in_use() {
        let mut l = flying();
        // R2 has one class for every versioned resource, core parts included.
        let rt = lease(&mut l, Bind::part(RT, 1));
        assert_eq!(l.pressure(), vec![rt.id()]);
    }

    #[test]
    fn c06_r2_03_every_call_order_loses_something() {
        let s2 = snap(2, 2, 2);
        let next = Bind::part(RT, 2);
        // Order A: arm first. The new table is refused and retired.
        let mut l = flying();
        let f = l.feature("solar07.dusk").unwrap();
        let old = lease(&mut l, Bind::part(RT, 1));
        l.arm(f, Bind::part(RT, 1), vec![old]).unwrap();
        let new = lease(&mut l, next);
        assert!(matches!(l.arm(f, next, vec![new]), Err(Fault::Stale { .. })));
        assert_eq!(l.collect().len(), 1);
        // Order B: advance first. A normal edit is booked as a fall.
        l.advance(&s2).unwrap();
        assert_eq!(l.report().features[0], ("solar07.dusk", State::Failed(Cause::Stale), 1));
        // Before any snapshot, any binding is accepted.
        let mut early = Ledger::new(limits("VS"));
        let g = early.feature("hiz").unwrap();
        assert_eq!(early.arm(g, Bind::part(RT, 99), Vec::new()), Ok(()));
    }

    #[test]
    fn c06_r2_04_in_flight_by_tag_misses_an_inherited_part() {
        let mut l = flying();
        let rt = lease(&mut l, Bind::part(RT, 1));
        let s2 = snap(2, 1, 2);
        let t = l.begin_frame(&s2).unwrap();
        l.touch(&t, rt.id()).unwrap();
        let _in_flight = l.submit(t).unwrap();
        // The frame is tracing the commit-1 BLAS, and the query says nothing is.
        assert_eq!(l.in_flight(1), 0);
    }

    #[test]
    fn c06_r2_05_run_valid_survives_a_fallback_and_a_failed_job() {
        let mut l = flying();
        let f = l.feature("segments").unwrap();
        l.arm(f, Bind::NONE, Vec::new()).unwrap();
        l.fail(f, Cause::Bounds);
        let job = l.begin_job(Job::Build, 2).unwrap();
        let job = l.submit(job).unwrap();
        l.end(job, Outcome::GpuError).unwrap();
        assert!(l.report().run_valid);
    }

    #[test]
    fn c06_r2_07_malformed_snapshots_and_part_seven_are_accepted() {
        let mut fresh = Ledger::new(limits("VS"));
        assert_eq!(fresh.advance(&Snap::default()), Ok(()), "commit number 0 as the first snapshot");
        let mut l = Ledger::new(limits("VS"));
        let s2 = Snap { gen: 2, vv: [1, 1, 1], parts: [1, 2, 1, 1, 1, 1, 1, 0] };
        l.advance(&s2).unwrap();
        let mut dropped = s2;
        dropped.parts[RT as usize] = 0;
        assert_eq!(l.advance(&dropped), Ok(()), "same gen, BLAS dropped");
        let back = Snap { gen: 3, vv: [1, 1, 1], parts: [1; 8] };
        assert_eq!(l.advance(&back), Ok(()), "part version went back, part 7 set");
        assert!(l.admit(DIR, Class::Generation, MIB, Bind::part(7, 1), Track::Touch).is_ok());
    }

    #[test]
    fn c06_r2_09_a_third_binding_silently_replaces_the_second() {
        let mut l = flying();
        let three = Bind::part(RT, 1).and(Bind::domain(LIGHT, 1)).and(Bind::domain(RESIDENT, 1));
        let table = lease(&mut l, three);
        // Light moved on. The table depends on light, yet the frame may bind it.
        let relit = snap(2, 1, 2);
        let t = l.begin_frame(&relit).unwrap();
        assert_eq!(l.touch(&t, table.id()), Ok(()));
    }
}
