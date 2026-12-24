#![allow(dead_code)]
mod binding219;
mod companion;
#[path = "companion_test.rs"]
mod companion_tests;
mod hiz_math;
#[path = "ref_indirect.rs"]
mod indirect;
#[path = "ref_core.rs"]
mod v3_core;
use binding219::*;
use hiz_math::{Layout, Query, Row};
use std::ops::Range;
use v3_core::{Page, Slot, FROZEN, GROUP};

const STAMP: [u32; 4] = [2, 261, 12, 13];
const SIZE: [u32; 2] = [64, 64];
const VP: [f32; 16] = [
    1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 0., 1., 0., 0., 1., 0.,
];
const B: [f32; 6] = [-0.1, -0.1, 4., 0.1, 0.1, 5.];
struct Case {
    pages: Vec<Page>,
    parents: Vec<(usize, usize, Range<u32>)>,
    slots: Vec<Slot>,
    queries: Vec<Query>,
    trace: Vec<Bound>,
    rows: Vec<Row>,
    full: Vec<u8>,
    proposed: Vec<u8>,
    controls: Vec<Vec<u64>>,
}
impl Case {
    fn new(spec: &[(usize, u32, usize)]) -> Self {
        let pages: Vec<_> = FROZEN
            .iter()
            .enumerate()
            .map(|(i, &(tiles, indices))| Page {
                tiles,
                indices,
                generation: i as u64 + 10,
                width: 4,
                main_width: if i == 2 { 2 } else { 4 },
            })
            .collect();
        let mut c = Self {
            pages,
            parents: vec![],
            slots: vec![],
            queries: vec![],
            trace: vec![],
            rows: vec![],
            full: vec![],
            proposed: vec![],
            controls: vec![],
        };
        let layout = Layout::new(SIZE).unwrap();
        for (tile, &(page, start, len)) in spec.iter().enumerate() {
            let parent = start..start + 3 * len as u32;
            c.parents.push((page, tile, parent.clone()));
            for first in parent.clone().step_by(3) {
                let i = c.trace.len() as u32;
                let generation = c.pages[page - 1].generation;
                c.slots.push(Slot {
                    page,
                    tile,
                    parent: parent.clone(),
                    first,
                    count: 3,
                    plane: 0,
                    bounds: B,
                });
                let q = Query {
                    bounds: B,
                    opaque_static: page != 3,
                    generation,
                };
                c.queries.push(q);
                let input = layout.project(&VP, &[0.; 4], q);
                let row = if page == 3 {
                    Row {
                        stamp: STAMP,
                        meta: [i, 0, 2, 0],
                        z: [0.; 4],
                    }
                } else {
                    Row {
                        stamp: STAMP,
                        meta: [i, 1, 1, input[6]],
                        z: [f32::from_bits(input[7]), 0.5, 0.5 / 32768., 0.],
                    }
                };
                c.rows.push(row);
                let full = [3u32, 1, first, 0, 0];
                c.trace.push(Bound {
                    stamp: STAMP,
                    command: 18,
                    page,
                    generation,
                    width: 4,
                    index_offset: 0,
                    first,
                    count: 3,
                    buffer_id: 7,
                    bound_slot: i,
                    byte_offset: 20 * u64::from(i),
                    full,
                    proposal_executed: false,
                });
                c.full.extend(full.into_iter().flat_map(u32::to_le_bytes));
                c.proposed.extend(
                    [if page == 3 { 3 } else { 0 }, 1, first, 0, 0]
                        .into_iter()
                        .flat_map(u32::to_le_bytes),
                );
            }
        }
        for chunk in c.slots.chunks(GROUP) {
            let mut w = vec![0; chunk.len() + 1];
            w[0] = 1;
            w.extend([1, 2]);
            c.controls.push(w);
        }
        c
    }
    fn plan(&self) -> Plan<'_> {
        Plan {
            stamp: STAMP,
            command: 18,
            full_id: 7,
            proposed_id: 8,
            pages: &self.pages,
            parents: &self.parents,
            slots: &self.slots,
            queries: &self.queries,
            size: SIZE,
            vp: VP,
            origin: [0.; 4],
        }
    }
    fn capture(&self) -> Capture<'_> {
        Capture {
            full_id: 7,
            proposed_id: 8,
            reduction_control: STAMP,
            completed_command: Some(18),
            full: Some(&self.full),
            proposed: Some(&self.proposed),
            trace: &self.trace,
            rows: &self.rows,
            clear: &self.controls,
            direct: &self.controls,
            indirect: &self.controls,
        }
    }
    fn check(&self) -> Result<ReadbackOnly, String> {
        audit(&self.plan(), self.capture())
    }
}
fn two() -> Case {
    Case::new(&[(1, 0, 1), (2, 0, 1)])
}

#[test]
fn dual_zero_and_identical_arguments_cannot_hide_swaps() {
    let mut c = two();
    assert_eq!(
        c.check().unwrap(),
        ReadbackOnly {
            slots: 2,
            zero_proposals: 2
        }
    );
    assert_eq!(c.trace[0].full, c.trace[1].full);
    c.trace[0].byte_offset = 20;
    c.trace[1].byte_offset = 0;
    assert!(c.check().is_err());
    c.trace[0].byte_offset = 0;
    c.trace[1].byte_offset = 20;
    c.trace.swap(0, 1);
    assert!(c.check().is_err());
}
#[test]
fn every_binding_field_matters() {
    for k in 0..14 {
        let mut c = two();
        let b = &mut c.trace[0];
        match k {
            0 => b.stamp[2] += 1,
            1 => b.command += 1,
            2 => b.page = 2,
            3 => b.generation += 1,
            4 => b.width = 2,
            5 => b.index_offset = 4,
            6 => b.first += 3,
            7 => b.count += 3,
            8 => b.buffer_id = 8,
            9 => b.bound_slot = 1,
            10 => b.byte_offset = u64::MAX,
            11 => b.proposal_executed = true,
            12 => b.byte_offset = 4,
            _ => b.buffer_id = 0,
        }
        assert!(c.check().is_err(), "field {k}");
    }
    for k in 0..5 {
        let mut c = two();
        c.trace[0].full[k] += 1;
        assert!(c.check().is_err());
        let mut c = two();
        c.full[4 * k] ^= 1;
        assert!(c.check().is_err());
        let mut c = two();
        c.proposed[4 * k] ^= 1;
        assert!(c.check().is_err());
    }
}
#[test]
fn require_complete_nonaliased_maps_and_command() {
    let c = two();
    let r = c.capture();
    assert!(audit(
        &Plan {
            origin: [0., 0., 0., 1.],
            ..c.plan()
        },
        r
    )
    .is_err());
    assert!(audit(
        &Plan {
            vp: [f32::NAN; 16],
            ..c.plan()
        },
        r
    )
    .is_err());
    for changed in [
        Capture {
            reduction_control: [0; 4],
            ..r
        },
        Capture {
            completed_command: None,
            ..r
        },
        Capture {
            completed_command: Some(17),
            ..r
        },
        Capture { full: None, ..r },
        Capture {
            proposed: None,
            ..r
        },
        Capture {
            full: Some(&c.full[..39]),
            ..r
        },
        Capture {
            proposed: Some(&c.proposed[..39]),
            ..r
        },
        Capture {
            full: Some(&[0; 41]),
            ..r
        },
        Capture {
            trace: &c.trace[..1],
            ..r
        },
        Capture {
            rows: &c.rows[..1],
            ..r
        },
        Capture { direct: &[], ..r },
        Capture {
            indirect: &[vec![1, 0, 0, 1, 0]],
            ..r
        },
        Capture {
            direct: &[vec![1, 1, 0, 1, 2]],
            ..r
        },
    ] {
        assert!(audit(&c.plan(), changed).is_err());
    }
    assert!(audit(
        &Plan {
            proposed_id: 7,
            ..c.plan()
        },
        r
    )
    .is_err());
    let keep = Case::new(&[(3, 44313, 1)]);
    assert!(audit(
        &keep.plan(),
        Capture {
            proposed: Some(&keep.full),
            ..keep.capture()
        }
    )
    .is_err());
    assert!(Case::new(&[]).check().is_err());
}
#[test]
fn generation_shape_and_selection_are_independent() {
    for k in 0..10 {
        let mut c = two();
        match k {
            0 => c.pages[1].generation = c.pages[0].generation,
            1 => c.queries[1].generation += 1,
            2 => c.queries[1].bounds[2] += 1.,
            3 => c.parents[0].2.end += 3,
            4 => c.rows[1].stamp[1] += 1,
            5 => c.slots[0].first = u32::MAX,
            6 => c.slots[0].page = 0,
            7 => c.slots[0].count = 0,
            8 => c.pages[2].main_width = 4,
            _ => {
                c.pages.pop();
            }
        }
        assert!(c.check().is_err(), "case {k}");
    }
}
#[test]
fn odd_short_page_exempt_even_when_aligned_copy_exists() {
    let mut c = Case::new(&[(3, 44313, 2), (3, 48639, 1)]);
    assert_eq!(c.check().unwrap().zero_proposals, 0);
    c.proposed[0] = 0;
    assert!(c.check().is_err());
    c.proposed[0] = 3;
    c.queries[0].opaque_static = true;
    assert!(c.check().is_err());
}
#[test]
fn hole_tie_and_bias_must_keep_full_count() {
    for far in [0., two().rows[0].z[0], two().rows[0].z[0] + 1e-7] {
        let mut c = two();
        let r = &mut c.rows[0];
        r.z[1] = far;
        r.z[2] = (far / 32768.).max(1e-9);
        assert!(c.check().is_err());
        c.rows[0].meta[1] = 0;
        c.rows[0].meta[2] = if far == 0. { 5 } else { 6 };
        assert!(c.check().is_err());
        c.proposed[0] = 3;
        assert_eq!(c.check().unwrap().zero_proposals, 1);
    }
}
#[test]
fn second_group_cannot_restart_offset_or_borrow_controls() {
    let mut c = Case::new(&[(1, 0, GROUP + 1)]);
    assert_eq!(c.check().unwrap().slots, 8190);
    c.trace[GROUP].byte_offset = 0;
    assert!(c.check().is_err());
    c.trace[GROUP].byte_offset = 163780;
    c.controls[1][2] = 0;
    assert!(c.check().is_err());
}
