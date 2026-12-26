//! Run separately in the Mac Dev GPU slot. Only geometry buffers are read.
use super::*;

// Deliberately sidestep host rejection for the two malformed cases. These
// records never reach a render pass. Reuse one output and argument buffer
// across the visible, empty and visible-again sequence.
#[test]
#[ignore = "requires the Mac Dev GPU slot"]
fn b261_metal_compact_fault_and_legal_empty() {
    let instance = w::Instance::new(&w::InstanceDescriptor {
        backends: w::Backends::METAL,
        ..Default::default()
    });
    let adapter = pollster::block_on(instance.request_adapter(&Default::default())).unwrap();
    let (d, queue) = pollster::block_on(adapter.request_device(&Default::default(), None)).unwrap();
    let compute = Compute::new(&d).unwrap();
    let sphere = [0., 0., -10., 0.];
    let mut data = Data {
        vertices: vec![],
        indices: vec![],
        clusters: vec![],
    };
    for i in 0..130 {
        let count = if i == 129 { 1 } else { 128 };
        let first = data.indices.len() as u32 / 3;
        data.indices.extend(first * 3..(first + count) * 3);
        data.clusters.push(Cluster {
            bounds: sphere,
            own: sphere,
            parent: sphere,
            first,
            count,
            error: if i == 129 { 2. } else { 0. },
            parent_error: if i == 128 { 2. } else { 1e30 },
        });
    }
    let limit = 129 * 384u32;
    assert_eq!(capacity::capacity(&data.clusters).unwrap(), limit);
    let check = |data: &Data, capacity: u32, broken: bool| {
        let bytes = 4 * u64::from(capacity);
        let output = buffer(
            &d,
            "B261 fault test output",
            bytes,
            U::INDEX | U::STORAGE | U::COPY_SRC | U::COPY_DST,
        );
        let stage = buffer(
            &d,
            "B261 fault readback",
            bytes + 20,
            U::COPY_DST | U::MAP_READ,
        );
        let Batch::Gpu {
            group,
            args,
            dispatch,
            ..
        } = compute.upload(&d, data, &output)
        else {
            unreachable!()
        };
        let classic = std::env::var("SKY261_B_COPY").is_ok_and(|x| x == "classic");
        assert_eq!(dispatch, [1, 2, 1, if classic { 33 } else { 5 }]);
        let fresh = vec![u32::MAX; capacity as usize];
        for (gain, lambda, far) in [
            (1e30, 0., 1e30),
            (1e30, 0., 1.),
            (4., 0., 1e30),
            (4., 0.1, 1e30),
            (1e30, 0., 1e30),
        ] {
            let cut = Cut {
                side: [[1., 0., 0., 1.]; 4],
                eye: [0., 0., 0., gain],
                origin: [0., 0., 0., 0.025],
                extra: [far, lambda, 0., 0.],
            };
            let mut expected = vec![];
            // The first 128 clusters never simplify. For this two-level
            // tail the coarse error is 2 at distance 10. Use the analytic
            // solution even if the optional B3/R2 module isn't installed.
            if !broken && far >= 10.0 {
                expected.extend(0..128 * 384u32);
                if gain * 2.0 <= 10.0 / (1.0 + 10.0 * lambda) {
                    expected.extend(limit..limit + 3);
                } else {
                    expected.extend(128 * 384u32..limit);
                }
            }
            let fail = broken || expected.len() > capacity as usize;
            if fail {
                expected.clear();
            }
            let fields = [expected.len() as u32, u32::from(!fail), 0, 0, 0];
            queue.write_buffer(&output, 0, bytemuck::cast_slice(&fresh));
            queue.write_buffer(&compute.params, 0, bytemuck::bytes_of(&cut));
            let mut encoder = d.create_command_encoder(&Default::default());
            {
                let mut pass = encoder.begin_compute_pass(&Default::default());
                for (pipeline, groups) in compute.steps.iter().zip(dispatch) {
                    pass.set_pipeline(pipeline);
                    pass.set_bind_group(0, &group, &[]);
                    pass.dispatch_workgroups(groups, 1, 1);
                }
            }
            encoder.copy_buffer_to_buffer(&args, 0, &stage, 0, 20);
            encoder.copy_buffer_to_buffer(&output, 0, &stage, 20, bytes);
            queue.submit(Some(encoder.finish()));
            let words = read_u32(&d, &stage);
            assert_eq!(
                &words[..5],
                &fields,
                "gain={gain} lambda={lambda} far={far} broken={broken}"
            );
            assert!(
                &words[5..5 + expected.len()] == expected.as_slice(),
                "compact index order"
            );
            assert!(
                words[5 + expected.len()..].iter().all(|&k| k == u32::MAX),
                "out-of-range write or stale copy"
            );
        }
    };
    check(&data, limit, false);
    check(&data, limit - 1, false);
    data.clusters[129].first = u32::MAX;
    check(&data, limit, true);
    for c in &mut data.clusters {
        c.count = 0;
    }
    check(&data, limit, true);
}
