// Follow the original routes through snap boundaries at 30 samples/second.
// At every pose compare the normal cache against forced invalidation.
#[test]
#[ignore = "Mobile RT / dusk canopy transitions"]
fn review_canopy_transitions() {
    use super::route;
    use std::{env, fs, io::Write};
    let dst = std::path::PathBuf::from(env::var_os("SKYARC_CANOPY_TRANSITIONS").unwrap());
    fs::create_dir(&dst).unwrap();
    let mut log = fs::File::create(dst.join("poses.csv")).unwrap();
    writeln!(log, "id,frame,t,x,y,z,moved").unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt() && super::mobile_profile());
        let targets = Targets::new(&d, [1536, 1081]).unwrap();
        let sun = crate::period::TimeOfDay::Dusk.sun();
        for id in [16u32, 17, 19, 20, 21, 27] {
            let leg = (id - 15) as usize;
            let photo = route::LEGS[leg].photo;
            let mut flight = Session::new(10, true);
            let mut prev = None;
            let mut crossings = 0;
            for k in 0..61 {
                let local = photo + (k as f32 - 30.) / 30.;
                route::fly(&mut flight, leg, local);
                let (eye, vp) = route::at(leg, local).camera(1536. / 1081.);
                let pose = flight.sample();
                let center = super::frame::leaf_center(sun, pose.p + eye, 120.);
                let moved = prev.is_some_and(|p| p != center);
                prev = Some(center);
                crossings += u32::from(moved);
                writeln!(
                    log,
                    "{id},{k},{local},{},{},{},{}",
                    center[0],
                    center[1],
                    center[2],
                    u8::from(moved)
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
            eprintln!("Canopy {id} crossed {crossings}");
        }
    });
}
