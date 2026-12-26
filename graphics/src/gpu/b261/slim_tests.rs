//! This test deliberately enables extra index transfers only in its own Compute.
//! Use no render target. The ordinary Scene and frame recorder keep their usages.
use super::*;

fn sample() -> Data {
    let mut data = Data {
        vertices: Vec::new(),
        indices: vec![],
        clusters: vec![],
    };
    for i in 0..261u32 {
        let count = if i == 260 { 1 } else { 1 + i % 128 };
        let first = data.indices.len() as u32 / 3;
        let x = if i >= 258 { 0. } else { (i % 5) as f32 - 2. };
        let sphere = [x, 0., -10., 0.];
        data.clusters.push(Cluster {
            bounds: sphere,
            own: sphere,
            parent: sphere,
            error: if i == 260 { 2. } else { 0. },
            parent_error: if (258..260).contains(&i) {
                2.
            } else {
                SENTINEL
            },
            first,
            count,
        });
        let span = [65_535u32, 65_536, 2_097_151, 2_097_152, 17][(i % 5) as usize];
        for n in 0..count {
            let mut tri = [0, span, 1 + (n * 181 + 23) % (span - 1)];
            tri.rotate_right((n % 3) as usize);
            data.indices.extend(tri);
        }
    }
    data
}

fn cases() -> [Cut; 6] {
    let cut = |gain, clip| Cut {
        side: [[1., 0., 0., clip]; 4],
        eye: [0., 0., 0., gain],
        origin: [0., 0., 0., 0.025],
        extra: [SENTINEL, 0., 0., 0.],
    };
    [
        cut(SENTINEL, 10.),
        cut(1., 10.),
        cut(1., 0.25),
        cut(1., -1.5),
        cut(SENTINEL, -4.),
        cut(SENTINEL, 10.),
    ]
}

#[test]
fn b261_slim_fixture_checks_three_formats_and_distinct_cuts() {
    let d = sample();
    let src = pack::encode(&d).unwrap();
    let widths = pack::check(&d, &src);
    assert!(widths.iter().all(|&n| n != 0));
    loader::strict_spheres(&d.clusters).unwrap();
    let capacity = capacity::capacity(&d.clusters).unwrap();
    let counts = cases().map(|cut| {
        let mut expected = Vec::new();
        cpu::select(&d.clusters, &d.indices, &cut, &mut expected);
        expected.len() as u32
    });
    assert_eq!(counts[0], capacity);
    assert!(counts.windows(2).take(4).all(|c| c[0] > c[1]));
    assert_eq!((counts[4], counts[5]), (0, capacity));
    let packed = pack::repack(d).unwrap();
    assert!(packed.words == src.words);
    assert_eq!(packed.words.capacity(), packed.words.len());
    let plan = rescue::Plan::build(&packed.clusters, packed.words.len(), true, 2_097_153);
    assert!(plan.certified);
    eprintln!("B1/R8 geometry fixture widths={widths:?} cuts={counts:?}");
}

#[test]
#[ignore = "Mac Dev isolated Metal geometry test. Keep separate from frame timings."]
fn b261_metal_slim_production_roundtrip() {
    let instance = w::Instance::new(&w::InstanceDescriptor {
        backends: w::Backends::METAL,
        ..Default::default()
    });
    let adapter = pollster::block_on(instance.request_adapter(&Default::default()))
        .expect("Mac Metal adapter");
    let (d, queue) = pollster::block_on(adapter.request_device(&Default::default(), None)).unwrap();
    let mut compute = Compute::configured(&d,true,false,true).unwrap();
    assert!(
        compute.packed && compute.slim,
        "the isolated probe must select packed+slim"
    );
    compute.slim_probe = true;
    let mut bad = sample();
    bad.vertices = vec![0u8; FACADE_STRIDE as usize * 4];
    bad.indices.fill(0);
    bad.clusters.last_mut().unwrap().count = 0;
    let memory = share::Memory {
        leaf: true,
        share: true,
    };
    // If the old route is used, slim_calls will still be zero after a valid upload.
    assert!(Page::upload(
        &d,
        Some(&compute),
        bad,
        false,
        Some(vec![0, 1, 2]),
        memory,
        1
    )
    .is_err());
    assert_eq!(compute.slim_calls.get(), 0);
    let mut data = sample();
    let all = data.indices.clone();
    let clusters = data.clusters.clone();
    let reference = pack::encode(&data).unwrap();
    let widths = pack::check(&data, &reference);
    assert!(widths.iter().all(|&n| n > 0));
    let capacity = capacity::capacity(&clusters).unwrap();
    let original = all[..capacity as usize].to_vec();
    let vertices = 1 + all.iter().max().unwrap().to_owned() as usize;
    data.vertices = vec![0u8; FACADE_STRIDE as usize * vertices];
    let page = Page::upload(&d, Some(&compute), data, false, Some(original), memory, 1)
        .expect("production slim page");
    assert_eq!(compute.slim_calls.get(), 1);
    assert_eq!(page.capacity, capacity);
    assert_eq!(page.source_bytes, 4 * reference.words.len() as u64);
    assert_eq!(page.vertices.size(), vertices as u64 * FACADE_STRIDE);
    assert_eq!(
        page.original.as_ref().unwrap().size(),
        u64::from(capacity) * 4
    );
    #[allow(irrefutable_let_patterns)]
    let Batch::Gpu {
        group,
        args,
        dispatch,
        ..
    } = &page.batch
    else {
        panic!("CPU path")
    };
    let bytes = page.output.size();
    let header = args.size();
    assert!(matches!(header, 24 | 40));
    assert_eq!(bytes, 4 * u64::from(capacity));
    let staging = buffer(
        &d,
        "B1 slim index transfer",
        bytes + header,
        U::MAP_READ | U::COPY_DST,
    );
    let poison = vec![u32::MAX; capacity as usize];
    let mut counts = vec![];
    for cut in cases() {
        let mut expected = Vec::new();
        cpu::select(&clusters, &all, &cut, &mut expected);
        queue.write_buffer(&compute.params, 0, bytemuck::bytes_of(&cut));
        queue.write_buffer(&page.output, 0, bytemuck::cast_slice(&poison));
        let mut encoder = d.create_command_encoder(&Default::default());
        {
            let mut pass = encoder.begin_compute_pass(&Default::default());
            for (step, groups) in compute.steps.iter().zip(*dispatch) {
                pass.set_pipeline(step);
                pass.set_bind_group(0, group, &[]);
                pass.dispatch_workgroups(groups, 1, 1);
            }
        }
        encoder.copy_buffer_to_buffer(args, 0, &staging, 0, header);
        encoder.copy_buffer_to_buffer(&page.output, 0, &staging, header, bytes);
        queue.submit(Some(encoder.finish()));
        let values = read_u32(&d, &staging);
        let (cmd, indices) = values.split_at(header as usize / 4);
        assert_eq!(&cmd[..5], &[expected.len() as u32, 1, 0, 0, 0]);
        assert!(
            cmd[5..].iter().all(|&k| k == 0),
            "unexpected recovery {cmd:?}"
        );
        if let Some(i) = expected.iter().zip(indices).position(|(a, b)| a != b) {
            panic!(
                "slim output index {i} CPU={} GPU={}",
                expected[i], indices[i]
            );
        }
        assert_eq!(indices.len(), capacity as usize);
        assert!(
            indices[expected.len()..].iter().all(|&k| k == u32::MAX),
            "stale tail"
        );
        counts.push(expected.len());
    }
    assert_eq!(counts[4], 0);
    assert_eq!(counts[0], counts[5]);
    assert!(counts[0] > counts[1]);
    eprintln!(
        "B1/R8 Metal production path verified. widths={widths:?} indices={counts:?} slim_calls={}",
        compute.slim_calls.get()
    );
}
