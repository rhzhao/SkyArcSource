//! Independent monitoring checks; no rendering or submission.
#[path = "blocks219.rs"]
mod blocks;
use blocks::*;
const K: Key = Key {
    page: 1,
    generation: 17,
    content: 51,
    vertices: 260,
    widths: [4, 4],
};
const S: Stamp = [8, 9, 10, 11];
const VP: [f32; 16] = [
    1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 0., 1., 0., 0., 1., 0.,
];
fn point(_: u32) -> Option<([f32; 3], bool)> {
    Some(([20., 0., 5.], true))
}
fn run(i: u32) -> Run {
    Run {
        ix: i * 3..i * 3 + 3,
        parent: i as usize,
        bounds: [20., 0., 5., 20., 0., 5.],
        retain: false,
    }
}
fn receipt(runs: &[Run], key: Key) -> Vec<Sample> {
    runs.iter()
        .enumerate()
        .map(|(slot, r)| Sample {
            key,
            stamp: S,
            slot,
            global: slot,
            ix: r.ix.clone(),
            count: 0,
        })
        .collect()
}
fn frame<'a>(key: Key, selected: &'a [bool], samples: &'a [Sample]) -> Frame<'a> {
    Frame {
        key,
        stamp: S,
        vp: VP,
        origin: [0.; 4],
        selected,
        total: samples.len(),
        page_span: 0..samples.len(),
        protocol: Protocol::IndexedR4,
        batches: vec![Batch {
            stamp: S,
            group: 0,
            first: 0,
            len: samples.len(),
            indexed: Some(1),
            ends: [1, 2],
        }],
        samples,
    }
}
#[test]
fn all_references_and_transitive_cross_run_triangles() {
    // r0 and r1 share vertex 64. r1 and r2 share a block but no vertex.
    // r3 is independent. r4 reuses vertex 1 nonlocally and repeats it.
    let ids = [1, 2, 64, 64, 65, 128, 129, 130, 192, 256, 257, 258, 1, 1, 3];
    let mut runs: Vec<_> = (0..5).map(run).collect();
    let parents: Vec<_> = runs.iter().map(|r| r.ix.clone()).collect();
    let samples = receipt(&runs, K);
    let f = frame(K, &[true; 5], &samples);
    let table = Table::build(K, &parents, &ids, &runs, point).unwrap();
    let all = table.monitor(&f, false).unwrap();
    assert_eq!(
        (
            all.blocks,
            all.marked_blocks,
            all.marked_triangles,
            all.references
        ),
        (5, 5, 5, 15)
    );
    assert_eq!((all.multi_run_blocks, all.links, all.mask_bytes), (3, 8, 4));
    assert_eq!((all.tested, all.selected_triangles), (5, 5));
    assert_eq!(all.eligible_triangles, 5);
    assert!(all.kept(260));
    let control = table.monitor(&f, true).unwrap();
    assert_eq!((control.marked_blocks, control.marked_triangles), (0, 0));
    let absent = frame(K, &[true, true, true, true, false], &samples[..4]);
    let partial = table.monitor(&absent, false).unwrap();
    assert_eq!(partial.marked_triangles, 1);
    assert!(partial.kept(1) && partial.kept(192) && !partial.kept(256));
    runs[2].retain = true;
    let veto = Table::build(K, &parents, &ids, &runs, point)
        .unwrap()
        .monitor(&f, false)
        .unwrap();
    assert_eq!(veto.marked_triangles, 1);
    runs[2].retain = false;
    let mixed = Table::build(K, &parents, &ids, &runs, |i| {
        Some(([20., 0., 5.], i != 130))
    })
    .unwrap()
    .monitor(&f, false)
    .unwrap();
    assert_eq!(mixed.marked_triangles, 1);
    runs[2].bounds[0] = 0.;
    let visible = Table::build(K, &parents, &ids, &runs, point)
        .unwrap()
        .monitor(&f, false)
        .unwrap();
    assert_eq!(visible.marked_triangles, 1);
    runs[2].bounds[0] = 20.;
    runs[2].bounds[2] = 0.9;
    let near = Table::build(K, &parents, &ids, &runs, point)
        .unwrap()
        .monitor(&f, false)
        .unwrap();
    assert_eq!(near.marked_triangles, 1);
}
#[test]
fn bad_layout_and_per_command_proof_fail_closed() {
    let ids = [1, 2, 64, 64, 65, 128];
    let runs = [run(0), run(1)];
    let parents = [0..3, 3..6];
    for p in [[0..2, 2..6], [0..3, 4..6], [0..6, 3..6], [0..3, 3..9]] {
        assert!(Table::build(K, &p, &ids, &runs, point).is_none());
    }
    for ix in [1..3, 0..4, 0..0, 0..6, 0..u32::MAX] {
        let mut bad = runs.clone();
        bad[0].ix = ix;
        assert!(Table::build(K, &parents, &ids, &bad, point).is_none());
    }
    let mut broken = ids;
    broken[2] = 260;
    assert!(Table::build(K, &parents, &broken, &runs, point).is_none());
    assert!(Table::build(K, &parents, &ids, &runs, |_| Some(([21., 0., 5.], true))).is_none());
    let table = Table::build(K, &parents, &ids, &runs, point).unwrap();
    let rows = receipt(&runs, K);
    for change in 0..11 {
        let mut bad = rows.clone();
        match change {
            0 => bad[1].key.generation += 1,
            1 => bad[1].stamp[1] += 1,
            2 => bad[1].count = 1,
            3 => bad[1].ix.start = 0,
            4 => bad.swap(0, 1),
            5 => bad.truncate(1),
            6 => bad.push(rows[0].clone()),
            _ => {}
        }
        let mut f = frame(K, &[true, true], &bad);
        match change {
            7 => f.vp[1] = f32::NAN,
            8 => f.key.content += 1,
            9 => f.batches[0].ends = [1, 0],
            10 => f.stamp[0] = 0,
            _ => {}
        }
        assert!(table.monitor(&f, false).is_none());
    }
    let empty = frame(K, &[false, false], &[]);
    assert_eq!(table.monitor(&empty, false).unwrap().marked_blocks, 0);
    assert!(table
        .monitor(&frame(K, &[true, true], &[]), false)
        .is_none());
    let odd = Key {
        page: 3,
        widths: [2, 4],
        ..K
    };
    let t = Table::build(odd, &parents, &ids, &runs, point).unwrap();
    let proof = receipt(&runs, odd);
    let r = t
        .monitor(&frame(odd, &[true, true], &proof), false)
        .unwrap();
    assert_eq!(r.marked_blocks, 0);
    assert!(Table::build(
        Key {
            widths: [2, 2],
            ..K
        },
        &parents,
        &ids,
        &runs,
        point
    )
    .is_none());
}
#[test]
fn randomized_reference_matches_independent_keep_propagation() {
    let mut state = 1023u32;
    let mut next = || {
        state = state.wrapping_mul(1664525).wrapping_add(1013904223);
        state
    };
    for _ in 0..512 {
        let mut ids = Vec::new();
        let mut runs = Vec::new();
        for i in 0..1 + next() % 11 {
            let mut r = run(i);
            r.retain = next() % 7 == 0;
            let mut b = next() % 5;
            for _ in 0..3 {
                if next() % 3 == 0 {
                    b = next() % 5;
                }
                ids.push((b * 64 + next() % 64).min(K.vertices - 1));
            }
            runs.push(r);
        }
        let parents: Vec<_> = runs.iter().map(|r| r.ix.clone()).collect();
        let table = Table::build(K, &parents, &ids, &runs, point).unwrap();
        let samples = receipt(&runs, K);
        let selected = vec![true; runs.len()];
        let r = table
            .monitor(&frame(K, &selected, &samples), false)
            .unwrap();
        let mut keep = [false; 5];
        let mut used = [false; 5];
        for (i, t) in ids.chunks_exact(3).enumerate() {
            for &v in t {
                let b = (v / 64) as usize;
                used[b] = true;
                keep[b] |= runs[i].retain;
            }
        }
        loop {
            let old = keep;
            for tri in ids.chunks_exact(3) {
                if tri.iter().any(|v| keep[(v / 64) as usize]) {
                    for v in tri {
                        keep[(v / 64) as usize] = true;
                    }
                }
            }
            if old == keep {
                break;
            }
        }
        for v in 0..K.vertices {
            let b = (v / 64) as usize;
            assert_eq!(r.kept(v), !used[b] || keep[b]);
        }
    }
}

#[test]
fn global_slots_span_control_batches_even_at_an_uneven_boundary() {
    let ids = [1, 2, 64, 64, 65, 128];
    let runs = [run(0), run(1)];
    let parents = [0..3, 3..6];
    let t = Table::build(K, &parents, &ids, &runs, point).unwrap();
    for split in [3, 8189, 8190] {
        let mut rows = receipt(&runs, K);
        rows[0].global = split - 1;
        rows[1].global = split;
        for bad in 0..13 {
            let mut copies = rows.clone();
            if bad == 11 {
                copies[1].global = split - 1;
            }
            let mut f = frame(K, &[true, true], &copies);
            f.total = split + 4;
            f.page_span = split - 1..split + 1;
            f.batches = vec![
                Batch {
                    stamp: S,
                    group: 0,
                    first: 0,
                    len: split,
                    indexed: Some(1),
                    ends: [1, 2],
                },
                Batch {
                    stamp: S,
                    group: 1,
                    first: split,
                    len: 4,
                    indexed: Some(1),
                    ends: [1, 2],
                },
            ];
            if split == 8190 {
                assert!(t.monitor(&f, false).is_none());
                f.protocol = Protocol::Archive220;
                assert!(t.monitor(&f, false).is_none());
                for g in &mut f.batches {
                    g.indexed = None;
                }
            } else if bad == 12 {
                for n in 0..2 {
                    for missing in [None, Some(0), Some(2)] {
                        f.batches[n].indexed = missing;
                        assert!(t.monitor(&f, false).is_none());
                    }
                    f.batches[n].indexed = Some(1);
                }
            }
            match bad {
                0 => f.batches[0].ends[0] = 0,
                1 => f.batches[1].ends[1] = 0,
                2 => f.batches[1].stamp[1] += 1,
                3 => f.batches[1].first -= 1,
                4 => f.batches[1].first += 1,
                5 => f.batches[1].group = 0,
                6 => f.batches.truncate(1),
                7 => f.batches[0].len = 0,
                8 => f.total -= 1,
                9 => f.page_span.end += 1,
                10 => f.batches[1].len = usize::MAX,
                _ => {}
            }
            assert_eq!(t.monitor(&f, false).is_some(), bad == 12);
        }
    }
    let mut empty = frame(K, &[false, false], &[]);
    empty.batches.clear();
    assert!(t.monitor(&empty, false).is_none());
}
