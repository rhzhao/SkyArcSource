use super::*;
use companion::*;
use v3_core::{Draw, Totals};

fn frame() -> Frame {
    Frame {
        programs: Programs::R5Frozen,
        serial: 261,
        world: 27,
        seal: 1901,
        command: 18,
        size: SIZE,
        vp: VP.map(f32::to_bits),
        origin: [0; 4],
        period: 1,
        library: 3,
    }
}
fn visits(c: &Case) -> Vec<Visit<'static>> {
    let mut v = vec![Visit {
        object: 201,
        page: 0,
        generation: 0,
        width: 4,
        indices: 300,
        selected: &[(0, 0..3, 0), (1, 3..6, 0)],
    }];
    for (i, p) in c.pages.iter().enumerate() {
        v.push(Visit {
            object: 202 + i,
            page: i + 1,
            generation: p.generation,
            width: p.main_width,
            indices: p.indices,
            selected: &[],
        });
    }
    v
}
fn base() -> Draw {
    Draw {
        object: 201,
        generation: 0,
        width: 4,
        range: 0..6,
    }
}
fn selection<'a>(c: &'a Case, v: &'a [Visit<'a>]) -> Selection<'a> {
    Selection {
        frame: frame(),
        pages: &c.pages,
        visits: v,
        slots: &c.slots,
    }
}
fn empty<'a>(c: &'a Case, draws: &'a [Draw], va: &'a [Vec<u64>]) -> Receipt<'a> {
    Receipt {
        completed: Some(frame()),
        pages: &c.pages,
        tap: Some(&[]),
        draws: Some(draws),
        totals: Totals::default(),
        va,
        vb: None,
    }
}
#[test]
fn zero_compact_slots_preserve_original_base_and_require_va() {
    let c = Case::new(&[]);
    let mut v = visits(&c);
    let d = [base()];
    let va = [vec![1, 1, 2]];
    let r = empty(&c, &d, &va);
    let s = selection(&c, &v);
    assert_eq!(inspect(&s, r, None), Ok(Diagnostic::EmptyVaOnly));
    for bad in [
        Receipt { draws: None, ..r },
        Receipt {
            draws: Some(&[]),
            ..r
        },
        Receipt { tap: None, ..r },
        Receipt {
            completed: None,
            ..r
        },
        Receipt {
            pages: &c.pages[..21],
            ..r
        },
        Receipt { va: &[], ..r },
        Receipt {
            totals: Totals {
                batches: 1,
                ..Totals::default()
            },
            ..r
        },
        Receipt {
            vb: Some(c.capture()),
            ..r
        },
    ] {
        assert!(inspect(&s, bad, None).is_err());
    }
    assert!(inspect(&s, r, Some(&c.plan())).is_err());
    for wrong in [
        vec![vec![1, 2]],
        vec![vec![1, 0, 2]],
        vec![vec![0, 1, 2]],
        vec![vec![1, 1, 0]],
        vec![vec![1, 1, 1, 2]],
        vec![vec![1, 1, 2]; 2],
    ] {
        assert!(inspect(&s, Receipt { va: &wrong, ..r }, None).is_err());
    }
    v[0].selected = &[];
    assert_eq!(
        inspect(
            &selection(&c, &v),
            Receipt {
                draws: Some(&[]),
                ..r
            },
            None
        ),
        Ok(Diagnostic::EmptyVaOnly)
    );
}
#[test]
fn zero_requires_all_visits_and_one_generation() {
    let c = Case::new(&[]);
    let d = [base()];
    let va = [vec![1, 1, 2]];
    let r = empty(&c, &d, &va);
    for n in 0..10 {
        let mut v = visits(&c);
        match n {
            0 => {
                v.pop();
            }
            1 => v.swap(1, 2),
            2 => v[1].generation += 1,
            3 => v[3].width = 4,
            4 => v[4].object = v[3].object,
            5 => v[0].generation = 23,
            6 => v[2].indices -= 3,
            7 => v[2].selected = &[(0, 0..3, 0)],
            8 => v[0].selected = &[(1, 0..3, 0), (2, 6..9, 0)],
            _ => v[1].selected = &[(0, 0..u32::MAX, 0)],
        }
        assert!(inspect(&selection(&c, &v), r, None).is_err(), "fault {n}");
    }
}
#[test]
fn empty_fallback_never_fabricates_a_port_or_final_proof() {
    let c = Case::new(&[]);
    let v = visits(&c);
    let d = [base()];
    let va = [vec![1, 1, 2]];
    let r = empty(&c, &d, &va);
    let mut s = selection(&c, &v);
    let mut run = Sequence::default();
    for serial in 1..=690 {
        s.frame.serial = serial;
        s.frame.command = serial as u64 + 500;
        let r = Receipt {
            completed: Some(s.frame),
            ..r
        };
        assert_eq!(run.push(&s, r, None), Ok(Diagnostic::EmptyVaOnly));
    }
    assert!(!run.controls_complete());
    for bad in [
        Frame {
            serial: 691,
            ..s.frame
        },
        Frame {
            serial: 0,
            ..s.frame
        },
        Frame { seal: 0, ..s.frame },
        Frame {
            period: 0,
            ..s.frame
        },
        Frame {
            world: 0,
            ..s.frame
        },
        Frame {
            size: [1, 2],
            ..s.frame
        },
    ] {
        assert!(inspect(
            &Selection { frame: bad, ..s },
            Receipt {
                completed: Some(bad),
                ..r
            },
            None
        )
        .is_err());
    }
    for stale in [
        Frame {
            serial: 689,
            ..s.frame
        },
        Frame {
            world: 28,
            ..s.frame
        },
        Frame { seal: 1, ..s.frame },
        Frame {
            command: 1,
            ..s.frame
        },
        Frame {
            library: 1,
            ..s.frame
        },
        Frame {
            period: 0,
            ..s.frame
        },
    ] {
        assert!(inspect(
            &s,
            Receipt {
                completed: Some(stale),
                ..r
            },
            None
        )
        .is_err());
    }
}
#[test]
fn nonempty_needs_matching_command_maps_and_clear_tape() {
    let c = two();
    let mut v = visits(&c);
    v[1].selected = &[(0, 0..3, 0)];
    v[2].selected = &[(1, 0..3, 0)];
    let d = [
        base(),
        Draw {
            object: 202,
            generation: 10,
            width: 4,
            range: 0..3,
        },
        Draw {
            object: 203,
            generation: 11,
            width: 4,
            range: 0..3,
        },
    ];
    let p = c.plan();
    let s = selection(&c, &v);
    let b = c.capture();
    let r = Receipt {
        totals: v3_core::coverage(&c.pages, &c.parents, &c.slots).unwrap(),
        vb: Some(b),
        tap: Some(&c.slots),
        ..empty(&c, &d, &c.controls)
    };
    assert_eq!(
        inspect(&s, r, Some(&p)),
        Ok(Diagnostic::Readback(ReadbackOnly {
            slots: 2,
            zero_proposals: 2
        }))
    );
    assert!(inspect(&s, r, None).is_err());
    assert!(inspect(&s, Receipt { vb: None, ..r }, Some(&p)).is_err());
    for x in [
        Capture { full_id: 8, ..b },
        Capture {
            proposed_id: 7,
            ..b
        },
        Capture { full_id: 99, ..b },
        Capture {
            clear: &[vec![1, 1, 0, 1, 2]],
            ..b
        },
    ] {
        assert!(inspect(&s, Receipt { vb: Some(x), ..r }, Some(&p)).is_err());
    }
    let mut wrong = c.slots.clone();
    wrong[1].bounds[3] += 0.01;
    assert!(inspect(
        &s,
        Receipt {
            tap: Some(&wrong),
            ..r
        },
        Some(&p)
    )
    .is_err());
    assert!(inspect(&s, r, Some(&Plan { slots: &wrong, ..p })).is_err());
    let too_many = [vec![1, 4097, 0, 1, 2]];
    assert!(inspect(
        &s,
        Receipt {
            va: &too_many,
            vb: Some(Capture {
                clear: &too_many,
                ..b
            }),
            ..r
        },
        Some(&p)
    )
    .is_err());
}

#[test]
fn discontinuity_poisons_even_if_later_corrected() {
    let c = Case::new(&[]);
    let v = visits(&c);
    let d = [base()];
    let va = [vec![1, 1, 2]];
    let r = empty(&c, &d, &va);
    let mut s = selection(&c, &v);
    for bad in [
        Frame {
            serial: 2,
            command: 19,
            world: 28,
            ..frame()
        },
        Frame {
            serial: 2,
            command: 18,
            ..frame()
        },
        Frame {
            serial: 3,
            command: 19,
            ..frame()
        },
    ] {
        let mut seq = Sequence::default();
        s.frame = Frame {
            serial: 1,
            ..frame()
        };
        seq.push(
            &s,
            Receipt {
                completed: Some(s.frame),
                ..r
            },
            None,
        )
        .unwrap();
        s.frame = bad;
        assert!(seq
            .push(
                &s,
                Receipt {
                    completed: Some(bad),
                    ..r
                },
                None
            )
            .is_err());
        s.frame = Frame {
            serial: 2,
            command: 19,
            ..frame()
        };
        assert!(seq
            .push(
                &s,
                Receipt {
                    completed: Some(s.frame),
                    ..r
                },
                None
            )
            .is_err());
    }
}

#[test]
fn empty_frames_do_not_consume_vb_tickets_or_replace_real_controls() {
    let blank = Case::new(&[]);
    let v = visits(&blank);
    let d = [base()];
    let va = [vec![1, 1, 2]];
    let zero = empty(&blank, &d, &va);
    let mut c = two();
    c.slots[0].plane = 1;
    c.queries[1].opaque_static = false;
    c.rows[1] = Row {
        stamp: STAMP,
        meta: [1, 0, 2, 0],
        z: [0.; 4],
    };
    c.proposed[20] = 3;
    c.controls[0][2] = 1;
    let mut visits_full = visits(&c);
    visits_full[1].selected = &[(0, 0..3, 0)];
    visits_full[2].selected = &[(1, 0..3, 0)];
    let draws = [
        base(),
        Draw {
            object: 202,
            generation: 10,
            width: 4,
            range: 0..3,
        },
        Draw {
            object: 203,
            generation: 11,
            width: 4,
            range: 0..3,
        },
    ];
    let mut run = Sequence::default();
    for serial in 1..=690 {
        assert!(!run.controls_complete());
        if serial == 261 {
            let s = selection(&c, &visits_full);
            let receipt = Receipt {
                totals: v3_core::coverage(&c.pages, &c.parents, &c.slots).unwrap(),
                vb: Some(c.capture()),
                tap: Some(&c.slots),
                ..empty(&c, &draws, &c.controls)
            };
            let wrong = Plan {
                origin: [0.01, 0., 0., 0.],
                ..c.plan()
            };
            assert!(inspect(&s, receipt, Some(&wrong)).is_err());
            let out = run.push(&s, receipt, Some(&c.plan())).unwrap();
            assert_eq!(
                out,
                Diagnostic::Readback(ReadbackOnly {
                    slots: 2,
                    zero_proposals: 1
                })
            );
        } else {
            let f = Frame {
                serial,
                command: serial as u64 + 500,
                ..frame()
            };
            let s = Selection {
                frame: f,
                ..selection(&blank, &v)
            };
            run.push(
                &s,
                Receipt {
                    completed: Some(f),
                    ..zero
                },
                None,
            )
            .unwrap();
        }
    }
    assert!(run.controls_complete());
}

#[test]
fn used_program_credentials_are_optional_only_for_frozen_r5() {
    let c = Case::new(&[]);
    let v = visits(&c);
    let d = [base()];
    let va = [vec![1, 1, 2]];
    let r = empty(&c, &d, &va);
    let mut s = selection(&c, &v);
    for (seq, generation, installed, ok) in [
        (0, 5, 5, false),
        (1, 0, 0, false),
        (4, 5, 4, false),
        (4, 5, 5, true),
    ] {
        s.frame.programs = Programs::R6Used {
            seq,
            generation,
            installed,
        };
        assert!(inspect(&s, r, None).is_err());
        assert_eq!(
            inspect(
                &s,
                Receipt {
                    completed: Some(s.frame),
                    ..r
                },
                None
            )
            .is_ok(),
            ok
        );
    }
}
