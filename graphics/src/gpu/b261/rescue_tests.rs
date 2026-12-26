//! No render targets. The integration owner runs ignored Metal probes
//! independently of performance measurements and visual review.
use super::*;

fn district_batch() -> Data {
    let mut data = Data {
        vertices: vec![],
        indices: vec![],
        clusters: vec![],
    };
    // Eleven pages, each leaf stream followed by a replacement. The leaf
    // stream straddles a workgroup boundary. All packing classes occur in it.
    for district in 0..11u32 {
        let sphere = [0., 0., -10., 0.];
        let err = 2. + district as f32 * 0.125;
        for local in 0..13u32 {
            let first = data.indices.len() as u32 / 3;
            let count = match local {
                0 => 128,
                12 => 1,
                _ => local,
            };
            data.clusters.push(Cluster {
                bounds: sphere,
                own: sphere,
                parent: sphere,
                first,
                count,
                error: if local == 12 { err } else { 0. },
                parent_error: if local >= 10 && local != 12 {
                    err
                } else {
                    SENTINEL
                },
            });
            let (lo, width) = match local % 4 {
                0 => (0, 65535),
                1 => (0x00ff_fffc, 65536),
                2 => (1024, (1 << 21) - 1),
                _ => (4096, 1 << 21),
            };
            for j in 0..count {
                data.indices
                    .extend([lo, lo + width, lo + district * 256 + j]);
            }
        }
    }
    data
}

fn source_plan(data: &Data, packed: bool) -> (rescue::Plan, Vec<u32>) {
    let vertices = data.indices.iter().copied().max().unwrap() + 1;
    let (records, words) = if packed {
        let src = pack::encode(data).unwrap();
        assert!(pack::check(data, &src).iter().all(|&n| n > 0));
        (src.clusters, src.words)
    } else {
        (data.clusters.clone(), data.indices.clone())
    };
    let plan = rescue::Plan::build(&records, words.len(), packed, vertices);
    assert!(plan.certified);
    (plan, words)
}

fn cut(gain: f32, far: f32, clip: f32) -> Cut {
    Cut {
        side: [[1., 0., 0., clip]; 4],
        eye: [0., 0., 0., gain],
        origin: [0., 0., 0., 0.025],
        extra: [far, 0., 0., 0.],
    }
}

fn expected(data: &Data, cut: &Cut) -> Vec<u32> {
    let mut v = vec![];
    cpu::select(&data.clusters, &data.indices, cut, &mut v);
    v
}

#[test]
fn b261_recovery_certified_interleaved_routes() {
    let data = district_batch();
    let leaves = expected(&data, &cut(SENTINEL, 10., 0.));
    assert_eq!(
        leaves.len(),
        capacity::capacity(&data.clusters).unwrap() as usize
    );
    assert_ne!(leaves, data.indices[..leaves.len()]);
    for packed in [false, true] {
        let (plan, words) = source_plan(&data, packed);
        assert_eq!(plan.receipts.len(), 144);
        assert_eq!(plan.rules.len(), 13);
        let tail = plan.receipts.last().unwrap();
        assert_eq!(tail.first as usize, words.len());
        assert_eq!(tail.leaf as usize, leaves.len());
        assert!(tail.count > 1 << 24);
        for i in 0..11 {
            let base = 13 * i;
            assert_eq!(plan.records[base + 10].parent, plan.records[base + 12].own);
            assert_eq!(plan.records[base + 11].parent, plan.records[base + 12].own);
            assert_eq!(plan.receipts[base + 12].leaf, plan.receipts[base + 13].leaf);
        }
    }
}

#[test]
fn b261_recovery_ce3_threshold_rejected() {
    let a = [10000., 0., 0., 100.];
    let b = [9900., 0., 0., 200.];
    let near_equal = 1f32.next_up();
    let mut chain = [
        Cluster {
            bounds: a,
            own: a,
            parent: a,
            error: 0.,
            parent_error: 1.,
            first: 0,
            count: 10,
        },
        Cluster {
            bounds: a,
            own: a,
            parent: b,
            error: 1.,
            parent_error: near_equal,
            first: 10,
            count: 10,
        },
        Cluster {
            bounds: b,
            own: b,
            parent: b,
            error: near_equal,
            parent_error: SENTINEL,
            first: 20,
            count: 10,
        },
    ];
    assert!(capacity::capacity(&chain).unwrap_err().contains("spacing"));
    chain[1].parent_error = 1.25;
    chain[2].error = 1.25;
    assert_eq!(capacity::capacity(&chain).unwrap(), 30);
}

// Deliberately bypass host rejection only inside this probe. Check all
// indirect fields, status and untouched guard words beyond the issued range.
#[test]
#[ignore = "requires the Mac Dev GPU slot"]
fn b261_metal_recovery_guarded_batches() {
    let instance = w::Instance::new(&w::InstanceDescriptor {
        backends: w::Backends::METAL,
        ..Default::default()
    });
    let adapter = pollster::block_on(instance.request_adapter(&Default::default())).unwrap();
    let (d, queue) = pollster::block_on(adapter.request_device(&Default::default(), None)).unwrap();
    let compute = Compute::new(&d).unwrap();
    let data = district_batch();
    let limit = capacity::capacity(&data.clusters).unwrap();
    let leaves = expected(&data, &cut(SENTINEL, 10., 0.));
    let check = |limit: u32, trim:[u32;2], plan: &rescue::Plan, words: &[u32], cases: &[(Cut, u32)]| {
        let bytes = u64::from(limit) * 4;
        let output = buffer(
            &d,
            "B261 R4 leaf capacity",
            bytes,
            U::INDEX | U::STORAGE | U::COPY_SRC | U::COPY_DST,
        );
        let stage = buffer(
            &d,
            "B261 R4 diagnostic",
            bytes + 40,
            U::MAP_READ | U::COPY_DST,
        );
        let fresh = vec![u32::MAX; limit as usize];
        let (
            Batch::Gpu {
                args,
                group,
                dispatch,
            },
            _,
        ) = compute.upload_for_shape(&d, plan, words, &output, trim)
        else {
            unreachable!()
        };
        assert_eq!(dispatch, [1, 2, 1, 143u32.div_ceil(compute.copy_width)]);
        let mut cumulative = [0u32;4];
        for &(view, status) in cases {
            queue.write_buffer(&output, 0, bytemuck::cast_slice(&fresh));
            queue.write_buffer(&compute.params, 0, bytemuck::bytes_of(&view));
            let mut encoder = d.create_command_encoder(&Default::default());
            {
                let mut p = encoder.begin_compute_pass(&Default::default());
                for (step, groups) in compute.steps.iter().zip(dispatch) {
                    p.set_pipeline(step);
                    p.set_bind_group(0, &group, &[]);
                    p.dispatch_workgroups(groups, 1, 1);
                }
            }
            encoder.copy_buffer_to_buffer(&args, 0, &stage, 0, 40);
            encoder.copy_buffer_to_buffer(&output, 0, &stage, 40, bytes);
            queue.submit(Some(encoder.finish()));
            let actual = read_u32(&d, &stage);
            let valid = (status & 4) == 0;
            if status != 0 {
                cumulative[usize::from(!valid)] += 1;
                cumulative[2] |= status;
                if cumulative[3] == 0 { cumulative[3] = status; }
            }
            assert_eq!(actual[6..10], cumulative, "cumulative fault counts");
            let answer = if !valid {
                vec![]
            } else if status != 0 {
                leaves.clone()
            } else {
                expected(&data, &view)
            };
            assert_eq!(
                &actual[..6],
                &[answer.len() as u32, u32::from(valid), 0, 0, 0, status],
                "R4 command {view:?}"
            );
            assert!(
                actual[10..10 + answer.len()] == answer,
                "R4 leaf ordering or decode, status={status}"
            );
            assert!(
                actual[10 + answer.len()..].iter().all(|&v| v == u32::MAX),
                "R4 stray index write, status={status}"
            );
        }
    };
    let validate = |plan: &rescue::Plan, words:&[u32], cases:&[(Cut,u32)]| {
        check(limit, [0,0], plan, words, cases)
    };
    let fine = cut(SENTINEL, 10., 0.);
    let coarse = cut(1., 10., 0.);
    let hidden = cut(1., 9.75, 0.);
    let (mut plan, mut words) = source_plan(&data, compute.packed);
    // Short output: reject an oversized draw, then permit a zero draw
    // and reject again. Short offsets or block totals must never be read.
    check(limit - 1, [0,0], &plan, &words, &[(fine,6), (hidden,0), (fine,6)]);
    check(limit + 32, [0,0], &plan, &words, &[(fine,0), (coarse,0)]);
    for trim in [[1,0],[0,1]] {
        check(limit + 32, trim, &plan, &words, &[(fine,4), (hidden,4), (coarse,4)]);
    }
    // Exactly tangent to both a clipping plane and cutoff. Cover legal
    // empty, recovery, and visible-again with the same output allocation.
    validate(
        &plan,
        &words,
        &[
            (fine, 0),
            (hidden, 0),
            (coarse, 0),
            (cut(1., 10., -0.125), 0),
            (fine, 0),
        ],
    );
    if compute.packed {
        let wide = plan.records[1];
        assert_eq!((wide.count >> 8) & 3, 2);
        assert_eq!((wide.count >> 8) & !3, 0x00ff_fffc);
        words[wide.first as usize + 1] |= 1 << 31;
        validate(&plan, &words, &[(fine, 0)]);
        words[wide.first as usize + 1] &= !(1 << 31);
        plan.receipts.last_mut().unwrap().count = 100;
        validate(&plan, &words, &[(fine, 4)]);
        plan.receipts.last_mut().unwrap().count = data.indices.iter().copied().max().unwrap() + 1;
    }
    // Corrupt observed offsets, packed tag, rule and sphere. Recovery must
    // not dereference any of these fields in the copy dispatch.
    plan.records[130].first = u32::MAX;
    plan.records[3].count = u32::MAX;
    plan.records[68].parent = u32::MAX;
    plan.records[67].bounds[3] = -1.;
    validate(&plan, &words, &[(coarse, 1), (fine, 1)]);
    check(limit + 32, [0,0], &plan, &words, &[(fine,1), (coarse,1)]);
    check(limit - 1, [0,0], &plan, &words, &[(coarse,5), (fine,5)]);
    // An independently damaged certificate cannot be used for recovery.
    let (mut plan, words) = source_plan(&data, compute.packed);
    plan.receipts[130].leaf = u32::MAX;
    validate(&plan, &words, &[(coarse, 4)]);
    // Force overlapping accepted cuts by deliberately severing links, with
    // all certified source addresses and leaf destinations still intact.
    let (mut plan, words) = source_plan(&data, compute.packed);
    for (q, r) in plan.records.iter_mut().zip(&mut plan.receipts) {
        if q.own == 0 {
            q.parent = 1;
            r.parent = 1;
        }
    }
    validate(
        &plan,
        &words,
        &[(coarse, 2), (hidden, 0), (fine, 0), (coarse, 2)],
    );
    // Force the same logical inversion as a rounded borderline group, but
    // independent of the target's choice of fused arithmetic.
    let (mut plan, words) = source_plan(&data, compute.packed);
    plan.rules[2][4] = 20.;
    plan.records[12].parent = 3;
    plan.receipts[12].parent = 3;
    validate(&plan, &words, &[(coarse, 8), (hidden, 0), (fine, 0)]);
}
