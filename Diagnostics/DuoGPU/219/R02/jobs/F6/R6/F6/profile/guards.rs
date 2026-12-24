fn approval(mode: Mode, generation: u64) -> Approval<'static> {
    Approval {
        generation,
        branch: match mode {
            Mode::Off => "A",
            Mode::Split => "profile/split",
            Mode::On => "profile/on",
        },
    }
}

#[test]
fn paint12_all_modes_each_real_consumer() {
    use PaintPass::*;
    let base = frame(Aircraft::Arc49, 101);
    let k = paint(101);
    let s = k.storage;
    let mut rejected = 0;
    for mode in [Mode::Off, Mode::Split, Mode::On] {
        for pass in [Main, Mirror, Shock] {
            let mut counts = [0; 3];
            counts[pass as usize] = 1;
            let mut f = base;
            f.paint12 = PaintPlan::new(Some(k), counts);
            assert!(verify_frame(mode, &f).is_err()); // missing binding record
            for bad in [
                None,
                Some(paint(100)),
                Some(PaintKey {
                    storage: Storage { id: 13, ..s },
                    ..k
                }),
                Some(PaintKey {
                    storage: Storage {
                        incarnation: 4,
                        ..s
                    },
                    ..k
                }),
                Some(PaintKey {
                    storage: Storage { revision: 9, ..s },
                    ..k
                }),
                Some(PaintKey {
                    content: [0; 32],
                    ..k
                }),
            ] {
                f.paint12 = PaintPlan::new(Some(k), counts);
                f.paint12.record(pass, bad);
                assert!(matches!(verify_frame(mode, &f), Err(HoldPrevious)));
                rejected += 1;
            }
            for approval in [None, Some(paint(100))] {
                f.paint12 = PaintPlan::new(approval, counts);
                f.paint12.record(pass, approval.or(Some(k)));
                assert!(verify_frame(mode, &f).is_err());
            }
            f.paint12 = PaintPlan::new(Some(k), counts);
            f.paint12.record(pass, Some(k));
            assert!(verify_frame(mode, &f).is_ok());
            f.paint12.record(pass, Some(k));
            assert!(verify_frame(mode, &f).is_err()); // unplanned draw
        }
        let mut f = base;
        f.paint12 = PaintPlan::new(Some(k), [2, 1, 1]);
        f.paint12.record(Main, None);
        for p in [Main, Mirror, Shock] {
            f.paint12.record(p, Some(k));
        }
        assert!(verify_frame(mode, &f).is_err());
        f.paint12 = PaintPlan::new(None, [0; 3]);
        assert!(verify_frame(mode, &f).is_ok());
        let next = frame(Aircraft::Arc49, 102); // same immutable image re-approved
        assert!(verify_frame(mode, &next).is_ok());
    }
    assert_eq!(rejected, 54);
    println!("texture 12: {rejected} missing, stale or wrong bindings rejected with unchanged 6/7/20; count/approval and non-consumer controls passed");
}

#[test]
fn stale_route_cannot_issue_a_specialization() {
    for (model, draw, value) in [
        (Aircraft::Arc07, Draw::Body, 1),
        (Aircraft::Arc49, Draw::Body, 2),
        (Aircraft::Quad, Draw::QuadBody, 3),
    ] {
        let mut f = frame(model, 100);
        if model == Aircraft::Quad {
            f.cut = 3;
        }
        let plan = verify_frame(Mode::On, &f).unwrap();
        let saved = route(&plan, draw, f.body, issue(&plan, f.body, valid(f.body)));
        for wrong in [
            approval(Mode::On, f.generation - 1),
            Approval {
                generation: f.generation,
                branch: "main/on",
            },
            Approval {
                generation: f.generation,
                branch: "profile",
            },
            Approval {
                generation: f.generation,
                branch: "rough/on",
            },
        ] {
            assert_eq!(saved.lookup(&plan, wrong, draw, f.body, &f), Err(Replan));
        }
        for mode in [Mode::On, Mode::Split, Mode::Off] {
            let rebuilt = verify_frame(mode, &f).unwrap();
            assert_eq!(
                saved.lookup(&rebuilt, approval(mode, f.generation), draw, f.body, &f),
                Err(Replan)
            );
            if mode != Mode::On {
                assert_eq!(
                    saved.lookup(&plan, approval(mode, f.generation), draw, f.body, &f),
                    Err(Replan)
                );
            }
            let current = route(
                &rebuilt,
                draw,
                f.body,
                issue(&rebuilt, f.body, valid(f.body)),
            );
            let expected = match mode {
                Mode::On => Lookup::ProfileAir {
                    uint_at_index_zero: value,
                },
                Mode::Split => Lookup::ProfileAir {
                    uint_at_index_zero: 0,
                },
                Mode::Off => Lookup::A1Original,
            };
            assert_eq!(
                current.lookup(&rebuilt, approval(mode, f.generation), draw, f.body, &f),
                Ok(expected)
            );
        }
        assert_eq!(
            saved.lookup(
                &plan,
                approval(Mode::On, f.generation),
                Draw::Gear,
                f.body,
                &f
            ),
            Err(Replan)
        );
        let shifted = RangeKey {
            index_start: 3,
            ..f.body
        };
        assert_eq!(
            saved.lookup(&plan, approval(Mode::On, f.generation), draw, shifted, &f),
            Err(Replan)
        );
        let mut changed = f;
        changed.paint12 = PaintPlan::new(Some(paint(100)), [1, 0, 0]);
        changed.paint12.record(PaintPass::Main, None);
        assert_eq!(
            saved.lookup(
                &plan,
                approval(Mode::On, f.generation),
                draw,
                f.body,
                &changed
            ),
            Err(Replan)
        );
        // Earlier in-flight owner is unaffected.
        assert_eq!(
            saved.lookup(&plan, approval(Mode::On, f.generation), draw, f.body, &f),
            Ok(Lookup::ProfileAir {
                uint_at_index_zero: value
            })
        );
    }
}

#[test]
fn rebind_after_capture_and_upload_identity() {
    let f = frame(Aircraft::Arc49, 102);
    let plan = verify_frame(Mode::On, &f).unwrap();
    let saved = route(
        &plan,
        Draw::Body,
        f.body,
        issue(&plan, f.body, valid(f.body)),
    );
    let (key, bytes) = f.globals.unwrap().parts();
    let mut changed = bytes;
    changed[584..588].copy_from_slice(&(-3.51_f32).to_le_bytes());
    assert!(Upload::capture(key, &bytes, &changed).is_none());
    assert!(Upload::capture(key, &bytes[..764], &bytes[..764]).is_none());
    assert!(Upload::capture(bound::UploadKey { slot: 2, ..key }, &bytes, &bytes).is_none());
    assert!(Upload::capture(
        bound::UploadKey {
            offset: usize::MAX,
            ..key
        },
        &bytes,
        &bytes
    )
    .is_none());
    let s = key.storage;
    for k in [
        bound::UploadKey {
            generation: 101,
            ..key
        },
        bound::UploadKey {
            storage: Storage { id: 777, ..s },
            ..key
        },
        bound::UploadKey {
            storage: Storage {
                incarnation: 2,
                ..s
            },
            ..key
        },
        bound::UploadKey {
            storage: Storage { revision: 2, ..s },
            ..key
        },
        bound::UploadKey { offset: 256, ..key },
    ] {
        let live = FrameSnapshot {
            globals: Upload::capture(k, &bytes, &bytes),
            ..f
        };
        assert_eq!(
            saved.lookup(
                &plan,
                approval(Mode::On, f.generation),
                Draw::Body,
                f.body,
                &live
            ),
            Err(Replan)
        );
        if k.generation != f.generation {
            original(&live);
        }
    }
    for live in [
        FrameSnapshot { globals: None, ..f },
        FrameSnapshot {
            globals: Upload::capture(key, &changed, &changed),
            ..f
        },
        f.with(412, 1.),
        f.with(688, 0.),
        f.with(728, 1.),
        f.with(324, 37.),
    ] {
        original(&live);
        assert_eq!(
            saved.lookup(
                &plan,
                approval(Mode::On, f.generation),
                Draw::Body,
                f.body,
                &live
            ),
            Err(Replan)
        );
    }
    for live in [
        f.with(644, 0.007_f32.next_up()),
        f.with(348, 1.),
        f.with(588, 1.),
    ] {
        assert_eq!(select(&live, Draw::Body), Choice::Original);
        assert_eq!(
            saved.lookup(
                &plan,
                approval(Mode::On, f.generation),
                Draw::Body,
                f.body,
                &live
            ),
            Err(Replan)
        );
    }
    assert_eq!(
        saved.lookup(
            &plan,
            approval(Mode::On, f.generation),
            Draw::Body,
            f.body,
            &f.with(0, 1.)
        ),
        Err(Replan)
    );
}
