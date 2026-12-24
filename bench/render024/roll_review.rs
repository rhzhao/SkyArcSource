#[test]
#[ignore = "touchdown at 49 m/s through wheel braking, full shadow redraw"]
fn review_rollout() {
    use std::{env, fs, io::Write};
    let dst = std::path::PathBuf::from(env::var_os("SKYARC_ROLLOUT").unwrap());
    fs::create_dir(&dst).unwrap();
    let mut log = fs::File::create(dst.join("roll.csv")).unwrap();
    writeln!(log, "id,tick,x,y,z,speed,agl,grounded,turn,nose,left,right").unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt());
        let targets = Targets::new(&d, [1536, 1081]).unwrap();
        let eye = Vec3::new(22., 3.2, -3.);
        let vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), 1536. / 1081., 0.55)
            * Mat4::look_at_rh(eye, Vec3::new(0., -0.35, 0.), Vec3::Y);
        for (n, x) in [1160., 1276., 1233.].into_iter().enumerate() {
            let id = n as u32 + 1;
            for k in 0..60 {
                let flight = Session::touchdown_sample(x, 1 + k * 4);
                let f = flight.cur();
                let pose = flight.sample();
                writeln!(
                    log,
                    "{id},{},{},{},{},{},{},{},{},{},{},{}",
                    f.tick,
                    pose.p.x,
                    pose.p.y,
                    pose.p.z,
                    pose.power[0],
                    pose.power[3],
                    f.state[27],
                    pose.wheel[3],
                    pose.wheel[0],
                    pose.wheel[1],
                    pose.wheel[2]
                )
                .unwrap();
                let v = View {
                    eye,
                    vp,
                    pose,
                    camera: 0,
                    period: 1,
                    quality: 1,
                    preview: false,
                    map: false,
                    rays: true, detail: Default::default(),
                };
                for j in 0..2 {
                    objc::rc::autoreleasepool(|| {
                        if j == 1 {
                            scene.invalidate_shadows();
                        }
                        let cmd = q.new_command_buffer();
                        scene.encode(&d, cmd, &targets, &v, Some(&flight), true);
                        assert!(!scene.streaming());
                        let read = SampledFrame::take(&d, cmd, &targets, &dst, id, k * 2 + j);
                        cmd.commit();
                        cmd.wait_until_completed();
                        assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                        read.save();
                    });
                }
            }
            assert_eq!(
                Session::touchdown_sample(x, 40 * 120).cur().end,
                sky_sim::End::Landed
            );
        }
    });
}
