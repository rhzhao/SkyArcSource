// Inserted after the frozen test fixtures, in a private temporary driver.
// No edit to the original route, publication, or observer implementations.
pub(super) fn parent_witness(case: usize) {
    lab::init(&["--experiment219".into(), "A".into()], true);
    boot(Mode::On, None, |kind, _, _| {
        assert_eq!(kind, Kind::Ordinary);
        Ok(())
    })
    .unwrap();
    lab::freeze_resources([22, 455, 259, 8366240, 4021377]);
    let p = publish(None);
    let plain = boot(Mode::Off, Some(&p), never).unwrap();
    let good = boot(Mode::On, Some(&p), side_only).unwrap();
    let r = request(good);
    let inject = || {
        assert!(lab::freeze(
            Lib::Night,
            Pick {
                src: A_INPUT[5].0,
                origin: "A",
                sha: A_INPUT[5].1,
                note: "",
            }
        ));
        assert!(healthy(ORDINARY.get().unwrap()).is_err());
        assert_eq!(lab::actual(), "A");
        assert_eq!(lab::partial(), "");
    };
    match case {
        24 | 26 => {
            inject();
            let q = if case == 24 { r } else { request(plain) };
            assert!(matches!(
                q.route(Some(&p), Command::register(true), |_, _| panic!()),
                Decision::A
            ));
            println!("R7 {case} reproduced untrusted ordinary draw decision");
        }
        25 => {
            let mut changed = false;
            let outcome = r.route(Some(&p), Command::register(true), |_, _| {
                if !changed {
                    inject();
                    changed = true;
                }
                true
            });
            assert!(changed && matches!(outcome, Decision::A));
            println!("R7 25 reproduced untrusted fallback during visibility callback");
        }
        31 => {
            let alt = publish(None);
            let a = plan(&p, r);
            let b = plan(&alt, r);
            let (ka, kb) = (a.key(), b.key());
            assert_ne!(ka.command, kb.command);
            let mut slot = Pending::submit(a, ka, &p);
            let mut second = Pending::submit(b, kb, &alt);
            let weak = Arc::downgrade(&p);
            p.revoke();
            drop(p);
            assert_eq!(weak.strong_count(), 1);
            assert!(Pending::complete(&mut slot, kb, &alt, true).is_none());
            assert!(weak.upgrade().is_none() && slot.is_none());
            assert!(Pending::complete(&mut slot, ka, &alt, true).is_none());
            assert!(Pending::complete(&mut second, kb, &alt, true).is_some());
            println!("R7 31 reproduced foreign terminal releasing revoked Weak 1->0 prematurely");
        }
        32 => {
            let a = plan(&p, r);
            let mut wrong = a.key();
            let real = wrong;
            wrong.command += 1;
            let mut slot = Pending::submit(a, real, &p);
            assert!(slot.is_some());
            assert!(Pending::complete(&mut slot, wrong, &p, true).is_none());
            assert!(slot.is_none());
            assert!(Pending::complete(&mut slot, real, &p, true).is_none());
            println!("R7 32 reproduced loss of subsequent valid terminal");
        }
        _ => unreachable!(),
    }
}
