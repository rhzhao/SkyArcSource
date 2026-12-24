// Offscreen only. The second image of a pair forces a fresh shadow map.
// All other inputs, including the simulation tick and the camera, stay fixed.
#[test]
#[ignore = "Mac Metal weather, period switches and full shadow recomputation"]
fn review_conditions() {
    use super::route;
    use std::{env, fs, io::Write};
    let dst = std::path::PathBuf::from(env::var_os("SKYARC_CONDITIONS").unwrap());
    let shots = env::var("SKYARC_CASES").unwrap_or_else(|_| "06,07,10".into());
    let quick = env::var_os("SKYARC_CLEAR_ONLY").is_some();
    let zoom = env::var_os("SKYARC_FOV_CHECK").is_some();
    let rt = env::var_os("SKYARC_RASTER").is_none();
    fs::create_dir(&dst).unwrap();
    let mut log = fs::File::create(dst.join("poses.csv")).unwrap();
    writeln!(
        log,
        "id,pose,weather,visibility,metres,fov,rt,repeat,frame,path,mib"
    )
    .unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(!rt || scene.supports_rt());
        if env::var_os("SKYARC_LEGACY_NIGHT").is_some() {
            assert!(rt && super::mobile_profile());
            scene.legacy_night(&d);
        }
        // Offline derivative probes for the first presented city view only.
        let probe=env::var_os("SKYARC_FIRST_PROBE");
        if let Some(ref path)=probe {
            let source = fs::read_to_string(path).unwrap();
            let mut test = super::pipeline::Programs::experiment(&d, &source).unwrap();
            assert!(rt && quick);
            scene.use_reference();
            scene.swap_experiment(&mut test);
        }
        let mut targets = Targets::new(&d, [1536, 1081]).unwrap();
        let mut seq = 0;
        for shot in shots.split(',') {
            // Invalidate all render targets across a view change, retaining
            // the scene and the city's one-time preparation state.
            if seq > 0 && env::var_os("SKYARC_REPLACE_TARGETS").is_some() {
                targets = Targets::new(&d, targets.size).unwrap();
            }
            let leg = shot.parse::<usize>().unwrap() - 1;
            assert!(leg < 14);
            let tm = route::LEGS[leg].photo;
            let time = route::at(leg, tm);
            let (eye, base_vp) = time.camera(1536. / 1081.);
            let modes: &[(u8, u8)] = if quick {
                &[(0, 0)]
            } else {
                &[(0, 0), (1, 0), (2, 0), (0, 1), (0, 2), (0, 3), (0, 0)]
            };
            let views: &[f32] = if zoom {
                &[43., 27., 15., 65., 43.]
            } else {
                &[43.]
            };
            for (state, &(weather, vis)) in modes.iter().enumerate() {
                let mut flight = Session::new(10, true);
                flight.set_weather(weather);
                flight.visibility = vis;
                route::fly(&mut flight, leg, tm);
                for &fov in views {
                    let scale = (43f32.to_radians() * 0.5).tan() / (fov.to_radians() * 0.5).tan();
                    let vp = Mat4::from_scale(Vec3::new(scale, scale, 1.)) * base_vp;
                    for &period in &[0, 1, 2, 3, 2, 0] {
                        let id = period as usize * 14 + leg + 1;
                        let v = View {
                            eye,
                            vp,
                            pose: flight.sample(),
                            camera: 0,
                            period,
                            quality: 1,
                            preview: false,
                            map: false,
                            rays: rt,
                        };
                        let time = [
                            crate::period::TimeOfDay::Day,
                            crate::period::TimeOfDay::Dusk,
                            crate::period::TimeOfDay::Sunset,
                            crate::period::TimeOfDay::Night,
                        ][period as usize];
                        let u = super::frame::make(
                            vp,
                            eye,
                            &v.pose,
                            Some(&flight),
                            targets.size,
                            time,
                            i8::from(rt),
                            0,
                        );
                        assert_eq!(u.climate[0], weather as f32);
                        assert_eq!(u.atmosphere[0], [0., 16000., 8000., 3500.][vis as usize]);
                        assert_eq!(u.sun[3], [1., 0.24, 0., 0.][period as usize]);
                        assert_eq!(u.canopy_origin[3], if period == 2 { 23. } else { 0. });
                        assert_eq!(u.sun[1] < 0., period == 2);
                        if period >= 2 {
                            assert_eq!(u.atmosphere[2], 0.);
                        }
                        if seq == 0 {
                            if let Ok(mode) = env::var("SKYARC_PREFLIGHT") {
                                let start = Instant::now();
                                objc::rc::autoreleasepool(|| {
                                    if mode == "settle" {
                                        scene.settle_only(&d, &v);
                                        return;
                                    }
                                    let cmd = q.new_command_buffer();
                                    if mode == "town-all" {
                                        assert!(period == 0 && rt);
                                        let setup = Targets::new(&d, targets.size).unwrap();
                                        scene.prime_first(cmd, &setup, &v, &u);
                                    } else if mode != "empty" {
                                        let mut prime = View { ..v };
                                        let size = match mode.as_str() {
                                            "small" => [128, 90],
                                            "quick-day" => [128, 90],
                                            "quick-night" | "night" => {
                                                prime.period = 3;
                                                [128, 90]
                                            }
                                            "full" => targets.size,
                                            _ => panic!("unrecognised preflight mode"),
                                        };
                                        let warm = Targets::new(&d, size).unwrap();
                                        scene.encode(
                                            &d,
                                            cmd,
                                            &warm,
                                            &prime,
                                            Some(&flight),
                                            !mode.starts_with("quick-"),
                                        );
                                    }
                                    cmd.commit();
                                    cmd.wait_until_completed();
                                    assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                                    scene.invalidate_shadows();
                                });
                                eprintln!("PREP {mode} {:?}", start.elapsed());
                            }
                        }
                        for repeat in 0..2 {
                            if repeat == 1 {
                                scene.invalidate_shadows();
                            }
                            objc::rc::autoreleasepool(|| {
                                let cmd = q.new_command_buffer();
                                scene.encode(&d, cmd, &targets, &v, Some(&flight), true);
                                assert!(!scene.streaming());
                                let read =
                                    SampledFrame::take(&d, cmd, &targets, &dst, id as u32, seq);
                                cmd.commit();
                                cmd.wait_until_completed();
                                assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                                let name =
                                    read.path.file_name().unwrap().to_str().unwrap().to_owned();
                                read.save();
                                writeln!(log,"{id:02},{state},{weather},{vis},{},{fov},{rt},{repeat},{seq},{name},{}",
                                         u.atmosphere[0],d.current_allocated_size()/(1<<20)).unwrap();
                            });
                            seq += 1;
                        }
                        if probe.is_some() {
                            assert_eq!(seq, 2);
                            return;
                        }
                    }
                }
            }
        }
        eprintln!("Mac A1 review {seq} frames on {}", d.name());
    });
}

// A-N-N-A or N-A-A-N, sharing one static scene, camera, same wetness,
// cloud map, AS, streaming state and pipeline preparation. No timing here.
#[test]
#[ignore = "compare the two night pipelines on the same Metal scene"]
fn compare_night_libraries() {
    use super::route;
    use std::{env, fs, io::Write};
    let dst = std::path::PathBuf::from(env::var_os("SKYARC_NIGHT_REVIEW").unwrap());
    fs::create_dir(&dst).unwrap();
    let mut log = fs::File::create(dst.join("pairs.csv")).unwrap();
    writeln!(log, "id,weather,visibility,pose,slot,arm,file").unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt() && super::mobile_profile());
        let targets = Targets::new(&d, [1536, 1081]).unwrap();
        let mut other = (None, super::pipeline::Programs::night_town(&d).ok());
        assert!(other.1.is_some());
        let mut current = 'N';
        let mut frame = 0;
        for leg in 0..14 {
            let id = leg as u32 + 43;
            let tm = route::LEGS[leg].photo;
            let (eye, vp) = route::at(leg, tm).camera(1536. / 1081.);
            let states = [(0, 0), (1, 0), (2, 0), (0, 1), (0, 2), (0, 3), (0, 0)];
            for (pose, (weather, visibility)) in states.into_iter().enumerate() {
                let mut flight = Session::new(10, true);
                flight.set_weather(weather);
                flight.visibility = visibility;
                route::fly(&mut flight, leg, tm);
                let v = View {
                    eye, vp, pose: flight.sample(), camera: 0, period: 3,
                    quality: 1, preview: false, map: false, rays: true,
                };
                let order = if (leg + pose) % 2 == 0 { "ANNA" } else { "NAAN" };
                for (slot, arm) in order.chars().enumerate() {
                    if current != arm {
                        scene.swap_night_reference(&mut other);
                        current = arm;
                    }
                    scene.invalidate_shadows();
                    // Retain a separate capture of initial GPU warmup on each route.
                    let pre = pose == 0 && slot == 0;
                    for iter in 0..=usize::from(pre) {
                        objc::rc::autoreleasepool(|| {
                            let cmd = q.new_command_buffer();
                            scene.encode(&d, cmd, &targets, &v, Some(&flight), true);
                            assert!(!scene.streaming());
                            let read = SampledFrame::take(&d, cmd, &targets, &dst, id, frame);
                            cmd.commit();
                            cmd.wait_until_completed();
                            assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                            let index = if pre && iter == 0 { -1 } else { slot as i32 };
                            let name = read.path.file_name().unwrap().to_str().unwrap().to_owned();
                            read.save();
                            writeln!(log, "{id:02},{weather},{visibility},{pose},{index},{arm},{name}").unwrap();
                            frame += 1;
                        });
                    }
                }
            }
        }
    });
}

// L01..08 remain independent of the 56 flight route IDs.
#[test]
#[ignore = "fixed landing light and gear contact captures"]
fn review_airport() {
    let dst = std::path::PathBuf::from(std::env::var_os("SKYARC_LANDING").unwrap());
    std::fs::create_dir(&dst).unwrap();
    let quality: u8 = std::env::var("SKYARC_LANDING_QUALITY").unwrap_or_else(|_|"1".into()).parse().unwrap();
    let rt = quality != 0 && std::env::var_os("SKYARC_RASTER").is_none();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(!rt || scene.supports_rt());
        let targets = Targets::new(&d, [1536,1081]).unwrap();
        let failed=std::env::var_os("M217_FAIL49").is_some();
        assert!(scene.supports_rt_for(false,false) && scene.supports_rt_for(true,false));
        assert_eq!(scene.supports_rt_for(false,true),!failed);
        let side = Vec3::new(-22.,3.2,-3.);
        let rear = Vec3::new(-12.,13.,24.);
        for (i,(period,x,eye)) in [(1,1160.,side),(1,1160.,rear),(0,1160.,side),
            (1,1276.,side),(1,1233.,side),(3,1160.,side),(2,1160.,side),(1,1160.,side)].into_iter().enumerate() {
            let model=[0,1,1,2,0,1,2,0][i];
            let flight = if model==2 {Session::quadcopter(1)} else {
                Session::for_jet(14,true,sky_sim::Profile::Arcade,model==1)
            };
            assert_eq!(flight.is_arc49(),model==1);
            assert_eq!(flight.is_quad(),model==2);
            let mut pose = flight.sample();
            let agl = if i==7 {5.} else {1.84};
            pose.p = Vec3::new(x,sky_world::relief::surface(x as f64,6370.) as f32+agl,6370.);
            pose.q=Quat::from_rotation_x(if i==7 {0.08} else {0.});
            pose.v = Vec3::new(0.,0.,-49.);
            pose.power[0]=49.;
            pose.power[3]=agl;
            pose.act[3]=1.;
            pose.wheel= if i==7 {[0.;4]} else {[0.08,0.16,0.16,0.]};
            let vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(),1536./1081.,0.55)
                * Mat4::look_at_rh(eye, Vec3::new(0.,-0.35,0.),Vec3::Y);
            let v=View{eye,vp,pose,camera:0,period,quality,preview:false,map:false,rays:rt};
            for frame in 0..3 {
                objc::rc::autoreleasepool(||{
                    if frame==2 {scene.invalidate_shadows();}
                    let cmd=q.new_command_buffer();
                    eprintln!("217 sample L{:02}-{frame}",i+1);
                    scene.encode(&d,cmd,&targets,&v,Some(&flight),true);
                    assert!(!scene.streaming());
                    let read=SampledFrame::take(&d,cmd,&targets,&dst,i as u32+1,frame);
                    cmd.commit();
                    cmd.wait_until_completed();
                    assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                    let old_path = read.path.clone();
                    read.save();
                    std::fs::rename(old_path,dst.join(format!("L{:02}-{frame}.bgra",i+1))).unwrap();
                });
            }
        }
    });
}
