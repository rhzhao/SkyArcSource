// Included inside the CPU-only meter module. The real process argv goes through
// the manual entry. Fake joins return a full synthetic report, without Metal.
#[test]
fn r8_entry_boundary() {
    let args: Vec<String> = std::env::args().skip_while(|s| s != "--").skip(1).collect();
    let expect = std::env::var("I1_EXPECT_ENTRY").unwrap() == "yes";
    let diag = std::env::var("I1_DIAG_INPUT").unwrap() == "yes";
    assert!(!args.is_empty());
    let mut home = Client {
        active: true,
        ..Default::default()
    };
    home.gpu.ready = true;
    assert!(!home.meter_launch(&args));
    home.meter_action(Button::Developer);
    home.meter_action(Button::Open);
    home.meter_action(Button::Quick);
    assert_eq!(
        home.meter.as_ref().is_some_and(|m| m.task.is_some()),
        expect
    );
    if expect {
        home.meter_action(Button::Stop);
        assert!(!home.meter_tick());
        assert!(home
            .meter
            .as_ref()
            .unwrap()
            .report
            .as_ref()
            .unwrap()
            .retired());
    } else {
        assert_eq!(home.refreshes, 0);
        assert!(!home.dirty && !home.redraw && home.meter.is_none() && home.ui.meter.is_none());
    }
    assert!(home.trial.is_none() && home.session.is_none() && home.gpu.drains == 0);
    if diag {
        for mode in ["quick", "full", "cancel", "fail", "menu"] {
            let mut launch = Client {
                active: true,
                ..Default::default()
            };
            let mut cli = ["--duo", "meter", "--meter", mode, "--run", "Mixed"]
                .map(str::to_string)
                .to_vec();
            if mode != "menu" {
                cli.extend(["--meter-recover", "nora"].map(str::to_string));
            }
            cli.extend(args.clone());
            assert!(launch.meter_launch(&cli));
            assert!(launch.meter.is_none() && launch.trial.is_none() && launch.session.is_none());
            assert!(!launch.meter_tick() && launch.gpu.drains == 0);
        }
    }
}

#[test]
fn r8_recovery_owner() {
    let parent = std::env::var("I1_PARENT").unwrap() == "yes";
    for mode in [Mode::Quick, Mode::Full, Mode::Cancel, Mode::Fail] {
        for fault in [
            "none",
            "run",
            "mode",
            "manual",
            "guard",
            #[cfg(i1_lean)]
            "lean",
            "lost",
            "gpu",
            "old",
            "unrequested",
            "chain",
        ] {
            let mut c = Client {
                active: true,
                rt: true,
                ..Default::default()
            };
            c.gpu.ready = true;
            c.ui.quality = 1;
            let mut r = super::fixture(mode);
            r.saved = true;
            assert!(r.handoff_safe());
            let label = r.run.clone();
            let requested = if fault == "mode" {
                if mode == Mode::Full {
                    Mode::Quick
                } else {
                    Mode::Full
                }
            } else {
                mode
            };
            let args = [
                "--duo",
                "meter",
                "--meter",
                requested.name(),
                "--run",
                &label,
                "--meter-recover",
                "nora",
            ]
            .map(str::to_owned);
            assert!(c.meter_launch(&args));
            let task = c.meter.as_mut().unwrap().task.as_mut().unwrap();
            match fault {
                "run" => r.run.push_str("-stale"),
                "manual" => task.req.automatic = false,
                "guard" => task.req.dvfs_guard = true,
                #[cfg(i1_lean)]
                "lean" => task.req.lean_host = true,
                "lost" => r.missing_callback = Some((4, 0, 1)),
                "gpu" => r.metal_error = Some((5, 7, 1)),
                "old" => r.seal_after = "stale".into(),
                "unrequested" => r.recovery_requested = false,
                "chain" => {
                    r.app_libraries["entry"] = serde_json::json!({
                        "kind":"cold-map","gen":17,"program":52,"committed":true,
                        "gpu":"completed","presented":0.0,"confirmed":true
                    })
                }
                _ => {}
            }
            task.worker = Some(std::thread::spawn(move || r));
            while !task.worker.as_ref().unwrap().is_finished() {
                std::thread::yield_now()
            }
            assert!(!c.meter_tick());
            let accept = fault == "none"
                || (parent && matches!(fault, "run" | "mode" | "manual" | "guard" | "lean"));
            assert_eq!(c.session.is_some(), accept, "{mode:?} {fault}");
            assert_eq!(c.trial.is_some(), accept);
            assert_eq!(c.meter.is_none(), accept);
            if !accept {
                let panel = c.meter.as_ref().unwrap();
                assert!(panel.task.is_none());
                let retained = panel.report.as_ref().unwrap();
                assert!(retained.saved && retained.mode == mode);
                assert_eq!(
                    retained.run,
                    if fault == "run" {
                        format!("{label}-stale")
                    } else {
                        label
                    }
                );
            }
        }
    }
}
