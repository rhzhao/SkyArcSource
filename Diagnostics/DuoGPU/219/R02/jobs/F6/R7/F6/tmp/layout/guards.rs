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

fn paint_draw(pass: PaintPass, range: RangeKey, ordinal: u64) -> PaintDraw {
    let mirror = pass == PaintPass::Mirror;
    PaintDraw {
        pass,
        view: if mirror { 2 } else { 1 },
        encoder: if mirror { 4 } else { 7 },
        ordinal,
        role: if mirror { Draw::Mirror } else { Draw::Body },
        range,
    }
}

fn collect_paint<'a>(
    expected: &'a [PaintDraw],
    approved: Option<PaintKey>,
    actual: &[(PaintDraw, Option<PaintKey>)],
) -> PaintPlan<'a> {
    let mut audit = PaintAudit::new(approved, expected);
    for &(draw, key) in actual {
        audit.record(draw, key);
    }
    audit.seal()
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
            let a = paint_draw(pass, base.body, 13);
            let plan = [a];
            let check = |approved, observed: &[(PaintDraw, Option<PaintKey>)]| {
                let f = FrameSnapshot {
                    paint12: collect_paint(&plan, approved, observed),
                    ..base
                };
                verify_frame(mode, &f).is_ok()
            };
            assert!(!check(Some(k), &[]));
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
                Some(PaintKey {
                    texture_view: Storage {
                        id: 121,
                        ..k.texture_view
                    },
                    ..k
                }),
            ] {
                assert!(!check(Some(k), &[(a, bad)]));
                rejected += 1;
            }
            assert!(!check(None, &[(a, Some(k))]));
            assert!(!check(Some(paint(100)), &[(a, Some(paint(100)))]));
            assert!(check(Some(k), &[(a, Some(k))]));
            assert!(!check(Some(k), &[(a, Some(k)), (a, Some(k))]));
        }
        assert!(verify_frame(mode, &base).is_ok()); // no paint consumers
        let extra = FrameSnapshot {
            paint12: collect_paint(&[], None, &[(paint_draw(Main, base.body, 1), None)]),
            ..base
        };
        assert!(verify_frame(mode, &extra).is_err());
    }
    assert_eq!(rejected, 63);
    println!("texture 12: {rejected} missing/stale/allocation/revision/content/view failures rejected with unchanged 6/7/20");
}

#[test]
fn equal_count_substitution_reordering_and_identity() {
    use PaintPass::*;
    let base = frame(Aircraft::Arc49, 101);
    let k = Some(paint(101));
    for mode in [Mode::Off, Mode::Split, Mode::On] {
        for pass in [Main, Mirror, Shock] {
            let a = paint_draw(pass, base.body, 13);
            let b = paint_draw(pass, base.body, 21); // same range, non-adjacent original draws
            let verify = |manifest: &[PaintDraw], actual: &[(PaintDraw, Option<PaintKey>)]| {
                let f = FrameSnapshot {
                    paint12: collect_paint(manifest, k, actual),
                    ..base
                };
                verify_frame(mode, &f).is_ok()
            };
            let list = [a, b];
            assert!(verify(&list, &[(a, k), (b, k)]));
            assert!(!verify(&list, &[(a, k), (a, k)])); // A,A masks missing B under old counter
            assert!(!verify(&list, &[(b, k), (a, k)]));
            assert!(!verify(&list, &[(a, None), (b, k), (b, k)]));
            assert!(!verify(
                &list,
                &[
                    (a, k),
                    (
                        b,
                        Some(PaintKey {
                            content: [3; 32],
                            ..paint(101)
                        })
                    )
                ]
            ));
            for wrong in [
                PaintDraw { view: 99, ..b },
                PaintDraw { encoder: 99, ..b },
                PaintDraw { ordinal: 20, ..b },
                PaintDraw {
                    role: Draw::Outfit,
                    ..b
                },
                PaintDraw {
                    pass: if pass == Main { Shock } else { Main },
                    ..b
                },
                PaintDraw {
                    range: RangeKey {
                        index_start: 1,
                        ..base.body
                    },
                    ..b
                },
                PaintDraw {
                    range: RangeKey {
                        key: Key {
                            generation: 100,
                            ..base.raster
                        },
                        ..base.body
                    },
                    ..b
                },
            ] {
                assert!(!verify(&list, &[(a, k), (wrong, k)]));
            }
            // Even corrupt plans cannot bless duplicate or decreasing ordinals.
            assert!(!verify(&[a, a], &[(a, k), (a, k)]));
            assert!(!verify(&[b, a], &[(b, k), (a, k)]));
            let old = paint_draw(pass, frame(Aircraft::Arc49, 100).body, 21);
            assert!(!verify(&[old], &[(old, k)]));
            assert!(!verify(&[a, old], &[(a, k), (old, k)]));
            println!("{mode:?} {pass:?}: A,A and B,A rejected; A,B same-range distinct ordinals accepted");
        }
        let m = paint_draw(Mirror, base.body, 29);
        let s = paint_draw(Shock, base.body, 6);
        let t = PaintDraw {
            role: Draw::Outfit,
            ..paint_draw(Main, base.body, 7)
        };
        let manifest = [m, s, t];
        let f = FrameSnapshot {
            paint12: collect_paint(&manifest, k, &[(m, k), (s, k), (t, k)]),
            ..base
        };
        let plan = verify_frame(mode, &f).unwrap();
        let saved = route(
            &plan,
            Draw::Body,
            f.body,
            issue(&plan, f.body, valid(f.body)),
        );
        let other = PaintDraw { ordinal: 8, ..t };
        let updated = [m, s, other];
        let live = FrameSnapshot {
            paint12: collect_paint(&updated, k, &[(m, k), (s, k), (other, k)]),
            ..base
        };
        assert!(verify_frame(mode, &live).is_ok());
        assert_eq!(
            saved.lookup(&plan, approval(mode, 101), Draw::Body, f.body, &live),
            Err(Replan)
        );
    }
}

#[test]
fn paint_switch_and_coherent_missing_49() {
    use Aircraft::*;
    for mode in [Mode::Off, Mode::Split, Mode::On] {
        for pass in [PaintPass::Main, PaintPass::Mirror, PaintPass::Shock] {
            for (index, model) in [Arc07, Arc49, Quad, Arc07, Arc07].into_iter().enumerate() {
                let generation = 100 + index as u64;
                let mut f = frame(model, generation);
                if index == 4 {
                    f.session_arc49 = true;
                    f = f.with(584, -6.0);
                    f.fleet_has_arc49 = false;
                    f.rays.as_mut().unwrap().has_arc49 = false;
                }
                // Conservatively include a possible consumer even in an unknown material range.
                let event = paint_draw(pass, f.body, 17);
                let manifest = [event];
                let k = Some(paint(generation));
                f.paint12 = collect_paint(&manifest, k, &[(event, k)]);
                let p = verify_frame(mode, &f).unwrap();
                assert_eq!(p.original_only(), mode == Mode::Off || index == 4);
                let old = paint_draw(pass, frame(model, generation - 1).body, 17);
                for bad in [(event, Some(paint(generation - 1))), (old, k)] {
                    let stale = FrameSnapshot {
                        paint12: collect_paint(&manifest, k, &[bad]),
                        ..f
                    };
                    assert!(verify_frame(mode, &stale).is_err());
                }
            }
        }
    }
    println!("paint switch: 45 coherent plans accepted, 90 stale image/draw receipts rejected");
}

#[test]
fn group_approval_survives_policy_mismatch_only_after_a_rebuild() {
    let mut conflict = frame(Aircraft::Arc49, 90);
    conflict.session_arc49 = false;
    let mut missing = frame(Aircraft::Arc07, 91).with(584, -6.0);
    missing.session_arc49 = true;
    missing.fleet_has_arc49 = false;
    missing.rays.as_mut().unwrap().has_arc49 = false;
    let mut checked = 0;
    for f in [conflict, missing] {
        for requested in [Mode::On, Mode::Split] {
            let downgraded = verify_frame(requested, &f).unwrap();
            assert!(downgraded.original_only());
            for draw in [
                Draw::Body,
                Draw::Gear,
                Draw::QuadBody,
                Draw::Outfit,
                Draw::Cockpit,
                Draw::Canopy,
                Draw::Rotor,
                Draw::Mirror,
                Draw::Shadow,
                Draw::Other,
            ] {
                let old = route(&downgraded, draw, f.body, None);
                // Do not use the downgraded mode as the still-active group approval.
                assert_eq!(
                    old.lookup(
                        &downgraded,
                        approval(requested, f.generation),
                        draw,
                        f.body,
                        &f
                    ),
                    Err(Replan)
                );
                let rebuilt = verify_frame(Mode::Off, &f).unwrap();
                assert!(rebuilt.params.is_none());
                assert_eq!(
                    old.lookup(
                        &rebuilt,
                        approval(Mode::Off, f.generation),
                        draw,
                        f.body,
                        &f
                    ),
                    Err(Replan)
                );
                let current = route(&rebuilt, draw, f.body, None);
                assert_eq!(
                    current.lookup(
                        &rebuilt,
                        Approval {
                            generation: f.generation,
                            branch: "A"
                        },
                        draw,
                        f.body,
                        &f
                    ),
                    Ok(Lookup::A1Original)
                );
                checked += 1;
            }
        }
    }
    assert_eq!(checked, 40);
    println!(
        "40 stale candidate approvals -> Replan -> fresh A approval and rebuilt plan -> A1Original"
    );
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
        let missing = [paint_draw(PaintPass::Main, f.body, 15)];
        changed.paint12 = collect_paint(&missing, Some(paint(100)), &[(missing[0], None)]);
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
