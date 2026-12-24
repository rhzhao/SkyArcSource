// Offscreen tests only. Copy beside review.rs in the isolated source fixture.
#[test]
#[ignore = "Mac Metal same-scene before-upscale mirror sampling check"]
fn mirror_sampling_020() {
    use super::{pipeline::Programs, route};
    let dir = std::path::PathBuf::from(std::env::var_os("SKYARC_PLATES").unwrap());
    std::fs::create_dir(&dir).unwrap();
    fn dye(d: &DeviceRef, base: &str, rgb: &str) -> RenderPipelineState {
        let tag = "return covered_fsOutput { metal::float4(0.0, 0.0, 0.0, 0.0) };";
        assert_eq!(base.matches(tag).count(), 1);
        let src = base.replace(
            tag,
            &format!("return covered_fsOutput {{ metal::float4({rgb}, 1.0) }};"),
        );
        Programs::experiment(d, &src).unwrap().covered
    }
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt());
        scene.use_reference();
        let t = Targets::new(&d, [1536, 1081]).unwrap();
        for (i, base) in [
            include_str!(concat!(env!("OUT_DIR"), "/daylight.metal")),
            include_str!(concat!(env!("OUT_DIR"), "/hardware.metal")),
        ]
        .into_iter()
        .enumerate()
        {
            let mut p = Programs::experiment(&d, base).unwrap();
            let mut pink = dye(&d, base, "1., 0., 1.");
            let mut green = dye(&d, base, "0., 1., 0.");
            for id in (1 + i * 28)..=(28 + i * 28) {
                let leg = (id - 1) % 14;
                let mut flight = Session::new(10, true);
                let extra = [
                    7.55, 7.8, 7.85, 7.96, 8.07, 8.2, 8.33, 8.55, 8.73, 8.86, 9.1,
                ];
                let normal = [route::LEGS[leg].photo];
                let times = &if leg == 13 { &extra[..] } else { &normal[..] };
                for &local in *times {
                    route::fly(&mut flight, leg, local);
                    let (eye, vp) = route::at(leg, local).camera(1536. / 1081.);
                    let v = View {
                        eye,
                        vp,
                        pose: flight.sample(),
                        camera: 0,
                        period: ((id - 1) / 14) as u8,
                        quality: 1,
                        preview: false,
                        map: false,
                        rays: true,
                    };
                    for (j, k) in b"AAAAFGPAGPFA".iter().enumerate() {
                        objc::rc::autoreleasepool(|| {
                            if *k == b'P' {
                                std::mem::swap(&mut p.covered, &mut pink);
                            }
                            if *k == b'G' {
                                std::mem::swap(&mut p.covered, &mut green);
                            }
                            scene.swap_experiment(&mut p);
                            scene.full_mirror = *k == b'F';
                            scene.invalidate_shadows();
                            let cmd = q.new_command_buffer();
                            scene.encode(&d, cmd, &t, &v, Some(&flight), true);
                            assert!(!scene.streaming());
                            let frame = (local * 1000.).round() as u32 * 100 + j as u32;
                            let capture = (j >= 3)
                                .then(|| SampledFrame::take(&d, cmd, &t, &dir, id as u32, frame));
                            cmd.commit();
                            cmd.wait_until_completed();
                            assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                            if let Some(sample) = capture {
                                sample.save();
                            }
                            scene.swap_experiment(&mut p);
                            if *k == b'P' {
                                std::mem::swap(&mut p.covered, &mut pink);
                            }
                            if *k == b'G' {
                                std::mem::swap(&mut p.covered, &mut green);
                            }
                        })
                    }
                }
            }
        }
    });
}
