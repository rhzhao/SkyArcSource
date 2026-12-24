//! C01 R7 evidence · reproduces C06-R6-01 on the untouched R6 files of both authors.
//! Referenced in place, never formatted through (`skip_children`), never edited.
//!   rustc --edition 2021 --test -A warnings -o tmp/r6_repro_test evidence/r6_repro.rs && tmp/r6_repro_test repro
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R6/C01/budget219.rs"]
mod c01;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R6/C05/static/src/c05_world.rs"]
mod c05;

#[cfg(test)]
mod repro {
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

    /// The order R6 fixed: publisher.pressure -> take_retired -> forfeit_rollback.
    /// A test that passes here asserts the defect.
    #[test]
    fn r6_pressure_after_a_rollback_verdict_leaves_both_sides_with_no_way_out() {
        let (mut p, mut l, _, _) = started();
        let (s2, _) = publish(&mut p, &mut l, Delta::GEOM, 2);
        let m2 = mirror(&s2);
        l.advance(&m2).unwrap();
        assert_eq!(
            frame(&mut l, &m2, true, Outcome::GpuError),
            Verdict::Rollback
        );
        p.pressure(Pressure::L1);
        // The ledger keeps its target and says nothing.
        let r = l.forfeit_rollback(&items(&mut p));
        assert!(r.retired.is_empty() && r.refused.is_empty());
        // The publisher has already dropped that target.
        assert!(p.fail(s2.gen, Fail::Revert).is_err());
        assert!(p.needs_rebuild());
        // It rebuilds; the ledger only accepts the rollback nobody can issue.
        let (s3, rebuilt) = publish(&mut p, &mut l, Delta::LIGHT, 3);
        assert_eq!(rebuilt, 7);
        assert!(matches!(
            l.advance(&mirror(&s3)),
            Err(Fault::RollbackPending { gen }) if gen == m2.gen
        ));
        assert!(l.begin_frame(&m2, true).is_err());
    }
}
