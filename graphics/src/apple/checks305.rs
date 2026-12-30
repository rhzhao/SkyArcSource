//! Explicit Mac Metal checks of T2 and the residential pass, without image readback.
//! Run separately from all timing and capture jobs, with SKYARC_DEV_OUTPUT=t2.
use super::*;

#[test]
#[ignore = "Mac Arc07 hardware RT and MetalFX Temporal"]
fn weather_and_residential_coverage() {
    assert!(super::super::t2::requested());
    let original = super::super::reference_304();
    let asynchronous = env::var_os("SKYARC_ASYNC_PIPES").is_some();
    let held = env::var("SKYARC_BASE_PIPES").as_deref() == Ok("1");
    let suspended = env::var_os("SKYARC_HOLD_CLEAR").is_some();
    let no_city = env::var_os("SKYARC_CITY_FALLBACK").is_some();
    let force_standard = env::var_os("SKYARC_STANDARD_DRAW").is_some();
    let expect_houses = !original && !super::super::reference_houses();
    let mobile = super::super::mobile_profile();
    let no_fx = !super::super::t2::configured();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let start = Instant::now();
        let gate = super::super::render::Gate::default();
        let mut scene = Scene::build(&d, &q, gate.clone()).unwrap();
        let prepared = asynchronous.then(|| scene.clear_probes());
        assert!(scene.supports_rt() && scene.flight294.is_some());
        scene.force_standard = force_standard;
        assert_eq!(scene.t2_ready(), !no_fx);
        let mut targets = Targets::new(&d, INPUT).unwrap();
        if !no_fx {
            targets.install_t2(&d, OUTPUT);
            assert!(targets.t2.is_some());
        }
        let fx = Scaler::new(&d, INPUT, OUTPUT);
        let mut samples = 0;
        let mut fast = 0;
        let mut transitions = 0;
        let mut temporal = 0;
        let mut missing = 0;
        let mut sectors = 0;
        let mut legacy = 0;
        let mut submitted = 0;
        let mut coastal = 0;
        let mut extra = 0;
        let mut paired = 0;
        let mut far_backing = 0;
        let mut fog_checks = 0;
        let mut picks = [false; 4];
        let mut steady = 0;

        let mut s = Session::new(10, true);
        let mut sec = -2.;
        let mut render = |s: &mut Session, v: &View, mode: &str, allow: bool, changed: bool| {
            objc::rc::autoreleasepool(|| {
                let cmd = q.new_command_buffer();
                let empty = mode == "menu" || mode == "preview";
                scene.encode(&d, cmd, &targets, v, (!empty).then_some(&*s), false);
                let _ = scene.t2_output(cmd, &targets, fx.as_ref());
                cmd.commit();
                cmd.wait_until_completed();
                assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                let emitted = scene
                    .flight294
                    .as_ref()
                    .unwrap()
                    .rim
                    .paired_submitted
                    .take();
                let active = scene.clear_pair;
                let want = allow && !held && !original && !no_fx && !no_city && v.period != 3;
                assert_eq!(active, want, "mode={mode} period={}", v.period);
                if no_city {
                    assert!(!scene.selected_city);
                }
                if active {
                    if !picks[v.period as usize] {
                        eprintln!(
                            "305 paired period={} first_seen={:?}",
                            v.period,
                            start.elapsed()
                        );
                    }
                    picks[v.period as usize] = true;
                    fast += 1;
                }
                let [visible, old, main, additional, backing] = scene.housing;
                let kept = expect_houses && !empty && v.quality != 0;
                let supplied = kept && !no_city && !force_standard && s.visibility != 3;
                if !supplied {
                    assert_eq!((emitted, backing), (0, 0), "{mode}");
                }
                if mode == "weather" && s.visibility == 3 {
                    fog_checks += 1;
                }
                if matches!(mode, "weather" | "rt-off" | "cockpit" | "horizon") {
                    assert_eq!(emitted > 0, supplied, "{mode} visibility={}", s.visibility);
                }
                if mode == "horizon" {
                    assert_eq!(backing > 0, supplied, "11.5km backing");
                    far_backing += backing;
                    eprintln!(
                        "305 horizon visibility={} backing={backing} paired_drawn={emitted}",
                        s.visibility
                    );
                }
                assert_eq!(
                    main,
                    if kept { visible } else { old },
                    "{mode}: {visible} {old} {main}"
                );
                if mode == "coast" {
                    coastal += 1;
                    sectors += visible;
                    legacy += old;
                    submitted += main;
                    missing += visible - main;
                    extra += additional;
                    paired += emitted;
                    if coastal == 1 || coastal == 118 || coastal == 317 {
                        eprintln!("305 coast frame={} visible={visible} old={old} main={main} added_triangles={additional}",coastal-1);
                    }
                }
                if let Some(trial) = &targets.t2 {
                    let expected = !no_city
                        && matches!(
                            mode,
                            "coast" | "weather" | "restart" | "mirror" | "async" | "horizon"
                        );
                    let resolved = !trial.ordinary_color_valid();
                    assert_eq!(resolved, expected, "{mode}");
                    if expected {
                        temporal += 1;
                        assert!(scene.selected_city);
                        let reset = trial.resolved_with_reset();
                        if changed {
                            assert!(reset, "first frame did not reset for {mode}");
                        } else if mode != "coast" {
                            assert!(!reset, "history lost on {mode}");
                        }
                        transitions += usize::from(reset);
                        steady += usize::from(!reset);
                    }
                }
                samples += 1;
                active
            })
        };
        if let Some(ready) = prepared {
            assert!(!original && !held && !no_fx && !no_city);
            if suspended {
                for step in 0..3 {
                    let v = coast305(&mut s, sec, 0);
                    assert!(!render(&mut s, &v, "async", false, step == 0));
                    sec += 1. / 60.;
                }
                assert!(!ready());
                gate.set_active(true);
            }
            let mark = Instant::now();
            while !ready() {
                assert!(mark.elapsed().as_secs() < 90);
                std::thread::sleep(std::time::Duration::from_millis(10));
            }
            if suspended {
                for _ in 0..3 {
                    let v = coast305(&mut s, sec, 0);
                    assert!(render(&mut s, &v, "async", true, false));
                    sec += 1. / 60.;
                }
                eprintln!("305 late pair active and temporal history retained");
            }
            for period in 0..3 {
                targets.t2.as_ref().unwrap().restart();
                for step in 0..3 {
                    let v = coast305(&mut s, sec, period);
                    assert!(render(&mut s, &v, "async", true, step == 0));
                    sec += 1. / 60.;
                }
            }
            s = Session::new(10, true);
        }
        if let Some(trial) = &targets.t2 {
            trial.restart();
        }
        for tick in -60..360 {
            let v = coast305(&mut s, tick as f32 / 30., 0);
            render(
                &mut s,
                &v,
                if tick >= 0 { "coast" } else { "restart" },
                true,
                tick == -60,
            );
        }
        for period in [0, 1, 2, 3, 2, 0] {
            s = Session::new(10, true);
            if let Some(trial) = &targets.t2 {
                trial.restart();
            }
            sec = 0.;
            for (w, vis) in [(0, 0), (1, 0), (2, 0), (0, 1), (0, 2), (0, 3), (0, 0)] {
                s.set_weather(w);
                s.visibility = vis;
                for step in 0..3 {
                    let v = coast305(&mut s, sec, period);
                    render(&mut s, &v, "weather", w == 0 && vis == 0, step == 0);
                    sec += 1. / 30.;
                }
            }
        }
        for mode in ["rt-off", "economy", "menu", "preview", "cockpit"] {
            let mut v = coast305(&mut s, sec, 0);
            match mode {
                "rt-off" => v.rays = false,
                "economy" => v.quality = 0,
                "menu" => v.map = true,
                "preview" => v.preview = true,
                _ => v.camera = 7,
            }
            render(&mut s, &v, mode, false, false);
            for step in 0..3 {
                sec += 1. / 30.;
                let v = coast305(&mut s, sec, 0);
                render(&mut s, &v, "restart", true, step == 0);
            }
            sec += 1. / 30.;
        }
        // Outside the 12 s route. Look at the west bank from 11.5 km so
        // the long backing wall must pass both the frustum and range gates.
        for vis in [0, 3] {
            s.visibility = vis;
            if let Some(trial) = &targets.t2 {
                trial.restart();
            }
            let mut v = coast305(&mut s, sec, 0);
            let target = Vec3::new(1239., 24., -276.);
            v.eye = Vec3::ZERO;
            v.pose.p = target + Vec3::new(0., 650., 11500.);
            v.vp = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), ASPECT, 0.55)
                * Mat4::look_at_rh(v.eye, target - v.pose.p, Vec3::Y);
            render(&mut s, &v, "horizon", vis == 0, true);
            sec += 1. / 30.;
        }
        assert_eq!(
            far_backing > 0,
            expect_houses && !force_standard && !no_city
        );
        assert_eq!(fog_checks, 18);
        assert_eq!(coastal, 360);
        assert!(sectors > legacy && legacy > 0);
        assert_eq!(missing == 0, expect_houses);
        assert_eq!(extra > 0, expect_houses);
        assert_eq!(paired > 0, expect_houses && !force_standard && !no_city);
        assert_eq!(
            picks,
            if original || held || no_fx || no_city {
                [false; 4]
            } else {
                [true, true, true, false]
            }
        );
        if !no_fx && !no_city {
            assert!(transitions >= 48 && steady > 360);
        } else {
            assert_eq!((transitions, steady, temporal, fast), (0, 0, 0, 0));
        }
        eprintln!("305 verification frames={samples} temporal={temporal} fast={fast} resets={transitions} coast={coastal} visible={sectors} old={legacy} main={submitted} missing={missing} added_triangles={extra} paired_drawn={paired} standard={force_standard} mobile={mobile}");
    });
}

/// Run with matched data, a generation with no eligible pairs, a pinned old
/// generation, or a stale resource folder. Do not alter the shipping bundle.
#[test]
#[ignore = "Mac Arc07, Metal hardware RT and an explicit geometry fixture"]
fn horizon_and_package_fallbacks() {
    let mode = env::var("SKYARC_GEOMETRY_FIXTURE").unwrap();
    assert!(matches!(mode.as_str(), "matched" | "empty" | "stale"));
    let accepted = mode != "stale";
    let paired = mode == "matched";
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt());
        assert_eq!(scene.flight294.is_some(), accepted);
        if let Some(city) = &scene.flight294 {
            assert_eq!(city.rim.has_pairs(), paired);
        }
        let mut targets = Targets::new(&d, INPUT).unwrap();
        targets.install_t2(&d, OUTPUT);
        assert!(targets.t2.is_some());
        let fx = Scaler::new(&d, INPUT, OUTPUT).unwrap();
        let mut s = Session::new(10, true);
        let mut cases = 0;
        let mut middle_haze = 0;
        let mut clear_backing = 0;
        let mut declined = 0;
        for invalid in [false, true] {
            // Supply a bad width to Rim only. The actual render target and
            // camera are valid, so the fallback can and must draw the city.
            scene.invalid_rim_extent = invalid;
            for range in [10100., 10400., 10700., 11500.] {
                for visibility in [0, 2, 3] {
                    s.visibility = visibility;
                    targets.t2.as_ref().unwrap().restart();
                    let mut v = coast305(&mut s, cases as f32 / 30., 0);
                    let target = Vec3::new(1239., 24., -276.);
                    v.eye = Vec3::ZERO;
                    v.pose.p = target + Vec3::new(0., 650., range);
                    v.vp = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), ASPECT, 0.55)
                        * Mat4::look_at_rh(v.eye, target - v.pose.p, Vec3::Y);
                    let cmd = q.new_command_buffer();
                    scene.encode(&d, cmd, &targets, &v, Some(&s), false);
                    let out = scene.t2_output(cmd, &targets, Some(&fx));
                    assert_eq!([out.width() as u32, out.height() as u32], OUTPUT);
                    cmd.commit();
                    cmd.wait_until_completed();
                    assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                    let [visible, old, drawn, _, backing] = scene.housing;
                    assert_eq!(visible, drawn);
                    let emitted = scene
                        .flight294
                        .as_ref()
                        .map_or(0, |city| city.rim.paired_submitted.take());
                    let extended = paired && !invalid && visibility != 3;
                    if !extended {
                        assert_eq!((emitted, backing), (0, 0));
                    }
                    if accepted && invalid && visibility == 0 {
                        assert!(visible > old);
                        declined += 1;
                    }
                    if visibility == 2 {
                        middle_haze += backing;
                    }
                    if visibility == 0 {
                        clear_backing += backing;
                    }
                    assert_eq!(scene.selected_city, accepted);
                    assert_eq!(
                        !targets.t2.as_ref().unwrap().ordinary_color_valid(),
                        accepted
                    );
                    eprintln!("305 fixture={mode} range={range} visibility={visibility} invalid={invalid} visible={visible} legacy={old} main={drawn} backing={backing} paired={emitted} accelerated={accepted}");
                    cases += 1;
                }
            }
        }
        assert_eq!(cases, 24);
        assert_eq!(declined, if accepted { 4 } else { 0 });
        assert_eq!(clear_backing > 0, paired);
        assert_eq!(middle_haze > 0, paired);
    });
}
