//! Geometry only. Uses no render target. Keep separate from timings.
use super::*;

#[test]
#[ignore = "requires SKY261_B_PACK=1 and the Mac Dev Metal test slot"]
fn b261_packed_metal_formats() {
    let instance = w::Instance::new(&w::InstanceDescriptor {
        backends: w::Backends::METAL,
        ..Default::default()
    });
    let adapter = pollster::block_on(instance.request_adapter(&Default::default())).unwrap();
    let (d, queue) = pollster::block_on(adapter.request_device(&Default::default(), None)).unwrap();
    let compute = Compute::new(&d).unwrap();
    assert!(compute.packed, "Use SKY261_B_PACK=1 and the compact kernel");
    let mut data = Data {
        vertices: vec![],
        indices: vec![],
        clusters: vec![],
    };
    for i in 0..515u32 {
        let count = i % 128 + 1;
        let first = data.indices.len() as u32 / 3;
        let sphere = [(i % 5) as f32 - 2., 0., -10., 0.];
        data.clusters.push(Cluster {
            bounds: sphere,
            own: sphere,
            parent: sphere,
            error: 0.,
            parent_error: SENTINEL,
            first,
            count,
        });
        let (origin, width) = match i % 6 {
            0 => (0, 65535),
            1 => (4, 65536),
            2 => (4_000_000, 2_097_151),
            3 => (800_000, 2_097_152),
            4 => (1 << 24, 512),
            _ => (0x00ff_fff8, 65533),
        };
        for k in 0..count {
            let triple = [origin, origin + width, origin + (k * 183_019 + 111) % width];
            data.indices
                .extend((0..3).map(|j| triple[((j + k) % 3) as usize]));
        }
    }
    let source = pack::encode(&data).unwrap();
    assert!(pack::check(&data, &source).iter().all(|&n| n > 0));
    let bytes = data.indices.len() as u64 * 4;
    let output = buffer(
        &d,
        "packed verification",
        bytes,
        U::STORAGE | U::COPY_SRC | U::COPY_DST | U::INDEX,
    );
    let stage = buffer(
        &d,
        "packed verification readback",
        bytes + 20,
        U::MAP_READ | U::COPY_DST,
    );
    let Batch::Gpu {
        group,
        args,
        dispatch,
        ..
    } = compute.upload(&d, &data, &output)
    else {
        unreachable!()
    };
    let fresh = vec![u32::MAX; data.indices.len()];
    for clip in [10., 0.5, -1.5, -4., 10.] {
        let cut = Cut {
            side: [[1., 0., 0., clip]; 4],
            eye: [0., 0., 0., 10.],
            origin: [0., 0., 0., 0.025],
            extra: [SENTINEL, 0., 0., 0.],
        };
        let mut expected = Vec::new();
        cpu::select(&data.clusters, &data.indices, &cut, &mut expected);
        queue.write_buffer(&compute.params, 0, bytemuck::bytes_of(&cut));
        queue.write_buffer(&output, 0, bytemuck::cast_slice(&fresh));
        let mut encoder = d.create_command_encoder(&Default::default());
        {
            let mut p = encoder.begin_compute_pass(&Default::default());
            for (step, groups) in compute.steps.iter().zip(dispatch) {
                p.set_pipeline(step);
                p.set_bind_group(0, &group, &[]);
                p.dispatch_workgroups(groups, 1, 1);
            }
        }
        encoder.copy_buffer_to_buffer(&args, 0, &stage, 0, 20);
        encoder.copy_buffer_to_buffer(&output, 0, &stage, 20, bytes);
        queue.submit(Some(encoder.finish()));
        let words = read_u32(&d, &stage);
        assert_eq!(&words[..5], &[expected.len() as u32, 1, 0, 0, 0]);
        assert!(
            &words[5..5 + expected.len()] == expected.as_slice(),
            "packing order at {clip}"
        );
        assert!(words[5 + expected.len()..].iter().all(|&v| v == u32::MAX));
    }
}
