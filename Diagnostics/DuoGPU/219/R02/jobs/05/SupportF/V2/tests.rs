mod admission;
use admission::*;
const U: u64 = 200_000;
fn tile(i: u16, k: u64) -> Upload {
    Upload {
        tile: i,
        world: 8,
        stream: 7,
        version: 5,
        sequence: i.into(),
        charge: k * U,
        owned: 2 * k * U,
    }
}
fn pair<'a>(a: &'a [Upload], b: &'a [Upload]) -> Pair<'a> {
    let step = Step {
        serial: 31,
        attempt: 51,
        snapshot: 551,
        regular: true,
        slots: 4,
        resident: 40 * U,
        limit: LIMIT,
        fresh: a,
    };
    Pair {
        epoch: Epoch {
            arm: Arm::F,
            world: 8,
            stream: 7,
            period: 1,
            library: [2; 32],
            config: 9,
        },
        now: step,
        next: Step {
            serial: 32,
            attempt: 52,
            snapshot: 552,
            fresh: b,
            ..step
        },
        pressure: true,
    }
}
fn proof(p: Pair<'_>) -> Reservation<'_> {
    Reservation {
        pair: p,
        unused: *p.now.fresh.last().unwrap(),
        needed: 0,
        checked: ALL,
        next_slot_reserved: true,
        virtual_active_unchanged: true,
        output_backed: true,
        memory_reserved: 20 * U,
    }
}
fn replay<'a>(m: Mode, p: Pair<'a>, r: Option<Reservation<'a>>) -> Result<Output<'a>, Stop> {
    Ledger::default().commit(m, plan(m, p, r)?, p, r, true)
}
fn verify(p: Pair<'_>, s: Output<'_>, shift: bool) {
    let merged: Vec<_> = s.first.iter().copied().chain(s.later()).collect();
    assert!(merged.iter().eq(p.now.fresh.iter().chain(p.next.fresh)));
    assert_eq!(s.carried.is_some(), shift);
    assert!(s.first.len() <= 2 && s.later().count() <= 2);
    if shift {
        assert_eq!(s.first, &p.now.fresh[..1]);
        assert_eq!(s.later().next(), p.now.fresh.last().copied());
        assert!(
            s.later().map(|t| t.charge).sum::<u64>() < p.now.fresh.iter().map(|t| t.charge).sum()
        );
    } else {
        assert_eq!(s.first, p.now.fresh);
    }
}
#[test]
fn fifo_pressure_epoch_and_switch() {
    let a = [tile(1, 4), tile(2, 2)];
    let b = [tile(3, 2)];
    for arm in [Arm::A, Arm::FS, Arm::F] {
        for period in 0..=1 {
            let mut p = pair(&a, &b);
            p.epoch.arm = arm;
            p.epoch.period = period;
            verify(
                p,
                replay(Mode::default(), p, Some(proof(p))).unwrap(),
                false,
            );
            verify(p, replay(Mode::OneTail, p, None).unwrap(), false);
            verify(p, replay(Mode::OneTail, p, Some(proof(p))).unwrap(), true);
            for k in 0..5 {
                let mut q = p;
                match k {
                    0 => q.now.regular = false,
                    1 => q.next.regular = false,
                    2 => q.pressure = false,
                    3 => q.next.limit -= 4,
                    _ => q.next.slots = 0,
                }
                verify(q, replay(Mode::OneTail, q, Some(proof(q))).unwrap(), false);
            }
        }
    }
}
#[test]
fn each_dependency_and_unknown_veto() {
    let a = [tile(1, 4), tile(2, 2)];
    let p = pair(&a, &[]);
    for k in 0..16 {
        let mut r = proof(p);
        r.needed = 1 << k;
        verify(p, replay(Mode::OneTail, p, Some(r)).unwrap(), false);
        r.needed = 0;
        r.checked ^= 1 << k;
        verify(p, replay(Mode::OneTail, p, Some(r)).unwrap(), false);
    }
    for k in 0..9 {
        let mut r = proof(p);
        match k {
            0 => r.unused = a[0],
            1 => r.unused.version += 1,
            2 => r.next_slot_reserved = false,
            3 => r.output_backed = false,
            4 => r.memory_reserved = r.unused.owned - 1,
            5 => r.virtual_active_unchanged = false,
            6 => r.pair.next.snapshot += 1,
            7 => r.pair.epoch.library[1] = 0,
            _ => r.pair.epoch.period = 0,
        }
        verify(p, replay(Mode::OneTail, p, Some(r)).unwrap(), false);
    }
}
#[test]
fn malformed_rejected_before_admission() {
    for k in 0..16 {
        let mut a = [tile(1, 4), tile(2, 2)];
        match k {
            0 => a[0].version = 0,
            1 => a[0].world = 7,
            2 => a[1].stream = 1,
            3 => a[1].tile = 1,
            4 => a[1].sequence = 1,
            5 => a[1].charge = u64::MAX - 3,
            6 => a[0].charge += 1,
            7 => a[1].tile = 2304,
            8 => a[0].charge = 0,
            _ => {}
        }
        let mut p = pair(&a, &[]);
        match k {
            9 => p.now.resident = LIMIT,
            10 => p.next.attempt += 1,
            11 => p.next.serial += 1,
            12 => p.epoch.period = 2,
            13 => p.now.slots = 167,
            14 => p.next.limit = LIMIT + 1,
            15 => p.now.serial = u64::MAX,
            _ => {}
        }
        assert!(replay(Mode::OneTail, p, Some(proof(p))).is_err());
    }
}
#[test]
fn no_double_spend_or_partial_commit() {
    let a = [tile(1, 4), tile(2, 2)];
    let b = [tile(3, 1)];
    let p = pair(&a, &b);
    let r = Some(proof(p));
    let mut ledger = Ledger::default();
    let make = || plan(Mode::OneTail, p, r).unwrap();
    for k in 0..10 {
        let mut q = p;
        match k {
            0 => q.now.snapshot += 1,
            1 => q.epoch.world += 1,
            2 => q.next.attempt += 1,
            3 => q.next.fresh = &[],
            4 => q.epoch.config += 1,
            5 => q.epoch.arm = Arm::FS,
            6 => q.next.resident += 4,
            _ => {}
        }
        assert!(ledger
            .commit(
                if k == 7 { Mode::Off } else { Mode::OneTail },
                make(),
                q,
                if k == 8 { None } else { r },
                k != 9
            )
            .is_err());
    }
    verify(
        p,
        ledger.commit(Mode::OneTail, make(), p, r, true).unwrap(),
        true,
    );
    assert!(ledger.commit(Mode::OneTail, make(), p, r, true).is_err());
    let mut q = p;
    q.now.serial += 2;
    q.next.serial += 2;
    q.now.attempt += 2;
    q.next.attempt += 2;
    assert!(ledger
        .commit(Mode::Off, plan(Mode::Off, q, None).unwrap(), q, None, true)
        .is_err());
    let c = [tile(4, 1)];
    q.now.fresh = &c;
    q.next.fresh = &[];
    verify(
        q,
        ledger
            .commit(Mode::Off, plan(Mode::Off, q, None).unwrap(), q, None, true)
            .unwrap(),
        false,
    );
}
#[test]
fn exhaustive_small_queue_preserves_prefix_and_drain() {
    for x in 1..=6 {
        for y in 1..=6 {
            for z in 1..=6 {
                let a = [tile(1, x), tile(2, y)];
                let b = [tile(3, z), tile(4, 1)];
                for n in 0..=2 {
                    for m in 0..=2 {
                        let p = pair(&a[..n], &b[..m]);
                        let r = (n > 0).then(|| proof(p));
                        verify(
                            p,
                            replay(Mode::OneTail, p, r).unwrap(),
                            n == 2 && (m == 0 || m == 1 && x > z),
                        );
                    }
                }
            }
        }
    }
}
#[test]
fn anonymous_bounds_tight_on_relaxed_lattice() {
    assert_eq!(anonymous_ceiling(2, u64::MAX - 3, 1, u64::MAX - 3), 0);
    for a in 0..=40 {
        for b in 0..=40 {
            let now = 2 * MIN_CHARGE + 4 * a;
            let next = MIN_CHARGE + 4 * b;
            let x = (MIN_CHARGE..=now - MIN_CHARGE)
                .step_by(4)
                .filter(|&x| next + x < now)
                .max()
                .unwrap_or(0);
            assert_eq!(anonymous_ceiling(2, now, 1, next), x);
            assert_eq!(anonymous_ceiling(2, now, 2, next), 0);
        }
    }
}

#[test]
fn prefix_pair_and_unpaired_last_frame_do_not_overlap() {
    let first = [tile(1, 1)];
    let a = [tile(2, 4), tile(3, 2)];
    let b = [tile(4, 1)];
    let last = [tile(5, 1)];
    let p = pair(&a, &b);
    let r = Some(proof(p));
    let mut q = Ledger::default();
    let head = Step {
        serial: 30,
        attempt: 50,
        fresh: &first,
        ..p.now
    };
    let end = Step {
        serial: 33,
        attempt: 53,
        fresh: &last,
        ..p.next
    };
    assert_eq!(q.pass(p.epoch, head, true).unwrap(), &first);
    let m = Mode::OneTail;
    verify(
        p,
        q.commit(m, plan(m, p, r).unwrap(), p, r, true).unwrap(),
        true,
    );
    assert!(q.pass(p.epoch, p.next, true).is_err());
    assert!(q.pass(p.epoch, end, false).is_err());
    assert!(q
        .pass(
            Epoch {
                stream: 9,
                ..p.epoch
            },
            end,
            true
        )
        .is_err());
    assert_eq!(q.pass(p.epoch, end, true).unwrap(), &last);
}
