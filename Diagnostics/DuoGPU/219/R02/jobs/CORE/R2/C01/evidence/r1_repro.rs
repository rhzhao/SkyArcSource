//! C01 R2 evidence: the C06-R1 counterexamples, run against the unmodified
//! R1 file. Every test asserts the DEFECTIVE R1 behaviour, so a pass means
//! the finding is reproduced. Nothing here is a fix; see ../budget219.rs.
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R1/C01/budget219.rs"]
mod r1;

#[cfg(test)]
mod repro {
    use super::r1::*;
    const MIB: u64 = 1 << 20;
    const DIR: Owner = Owner("solar07.dir");
    const BUILD: Owner = Owner("solar07.build");
    const METER: Owner = Owner("meter");

    fn limits(arm: &'static str) -> Limits {
        Limits {
            normal: false,
            arm,
            peak: 48 * MIB,
            owners: vec![(DIR, 4 * MIB), (BUILD, 16 * MIB), (METER, 24 * MIB)],
            parts: Limits::parts(true),
            in_flight: 3,
        }
    }
    fn world(g: u64) -> Vec<(&'static str, Gen)> {
        Limits::parts(true).into_iter().map(|p| (p, Gen(g))).collect()
    }
    fn flying(arm: &'static str) -> Ledger {
        let mut l = Ledger::new(limits(arm));
        l.publish(Gen(1), &world(1)).unwrap();
        l.enter(Phase::Flight).unwrap();
        l
    }

    #[test]
    fn c06_r1_01_arm_succeeds_during_pressure_and_the_table_is_not_listed() {
        let mut l = flying("G");
        let f = l.feature("solar07.dusk").unwrap();
        let table = l.admit(DIR, Class::Generation, MIB, Some(Gen(1))).unwrap();
        assert!(l.pressure().is_empty());
        assert_eq!(l.arm(f, Gen(1), vec![table]), Ok(()));
        assert!(l.begin_frame().unwrap().candidate(f));
    }

    #[test]
    fn c06_r1_02_meter_memory_is_released_with_no_job_tracking() {
        let mut l = flying("A");
        l.enter(Phase::Meter).unwrap();
        let buffers = l.admit(METER, Class::OnDemand, MIB, None).unwrap();
        // R1 has no way to say that a meter command buffer is still running.
        l.retire(buffers);
        assert_eq!(l.collect().len(), 1);
        assert_eq!(l.enter(Phase::Flight), Ok(()));
    }

    #[test]
    fn c06_r1_03_dropped_frames_exhaust_the_slots_and_any_error_is_permanent() {
        let mut l = flying("G");
        let f = l.feature("hiz").unwrap();
        l.arm(f, Gen(1), Vec::new()).unwrap();
        for _ in 0..3 {
            drop(l.begin_frame().unwrap());
        }
        assert_eq!(l.begin_frame().unwrap_err(), Fault::TooManyFrames);
        let mut l = flying("G");
        let f = l.feature("hiz").unwrap();
        l.arm(f, Gen(1), Vec::new()).unwrap();
        let frame = l.begin_frame().unwrap();
        // The only way to report iOS error code 7 is `ok = false`.
        l.end_frame(frame, false);
        assert_eq!(l.arm(f, Gen(1), Vec::new()), Err(Fault::Sticky(Cause::GpuError)));
    }

    #[test]
    fn c06_r1_07_versioned_scratch_crosses_generations_and_old_leases_look_settled() {
        let mut l = flying("G");
        let scratch = l.admit(BUILD, Class::Transient, MIB, Some(Gen(1))).unwrap();
        let old = l.admit(DIR, Class::Generation, MIB, Some(Gen(1))).unwrap();
        l.publish(Gen(2), &world(2)).unwrap();
        let frame = l.begin_frame().unwrap();
        assert_eq!(l.touch(&frame, &scratch), Ok(()));
        l.retire(scratch);
        l.end_frame(frame, true);
        l.collect();
        // A generation-1 table is still live, yet the ledger reports settled.
        assert_eq!(l.settled(), Ok(()));
        drop(old);
    }

    #[test]
    fn c06_r1_10_a_compiles_twice_and_a_partial_fallback_is_not_flagged() {
        let mut a = Ledger::new(limits("A"));
        a.library(1, "A", "h", false).unwrap();
        assert_eq!(a.library(1, "A", "h", true), Ok(()));
        let mut g = Ledger::new(limits("G"));
        g.library(1, "G", "h", true).unwrap();
        g.library(2, "G", "d", false).unwrap();
        g.library(2, "A", "d0", true).unwrap();
        assert!(!g.report().to_string().contains("mixed"));
    }

    #[test]
    fn c06_r1_13_launch_reentry_overflow_and_unknown_frames() {
        let mut l = flying("A");
        assert_eq!(l.enter(Phase::Launch), Ok(()));
        let mut big = Ledger::new(Limits { peak: u64::MAX, owners: vec![(DIR, u64::MAX)], ..limits("G") });
        let _kept = big.admit(DIR, Class::Generation, 100, Some(Gen(1))).unwrap();
        let overflow = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            big.admit(DIR, Class::Generation, u64::MAX, Some(Gen(1))).is_ok()
        }));
        assert!(overflow.is_err(), "debug build panics on u64 overflow");
        // A frame from another ledger disables this ledger's candidate.
        let mut mine = flying("G");
        let f = mine.feature("hiz").unwrap();
        mine.arm(f, Gen(1), Vec::new()).unwrap();
        let mut other = flying("G");
        let g = other.feature("hiz").unwrap();
        other.arm(g, Gen(1), Vec::new()).unwrap();
        let foreign = other.begin_frame().unwrap();
        mine.end_frame(foreign, false);
        assert_eq!(mine.state(f), State::Failed(Cause::GpuError));
    }
}
