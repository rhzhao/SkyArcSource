#[cfg(test)]
#[test]
fn apple_hit_regions() {
    // Touch surfaces sit under buttons by design; buttons must not overlap.
    let surface = |a: &Hit, w: usize, h: usize| {
        matches!(a.action, Action::Stick(_) | Action::Panel)
            || (a.w >= w as f32 * 0.9 && a.h >= h as f32 * 0.9)
    };
    let mut states = vec![];
    for mode in 0..=2 {
        states.push(Ui {
            mode,
            count: 20,
            ..Ui::default()
        });
    }
    for (drone, left, large, debug, finished) in [
        (false, true, false, true, true),
        (false, false, true, false, false),
        (true, false, false, true, false),
        (true, false, true, false, false),
    ] {
        states.push(Ui {
            mode: 2,
            drone,
            left,
            large,
            debug,
            finished,
            ..Ui::default()
        });
    }
    for flyout in 1..=5 {
        for drone in [false, true] {
            states.push(Ui {
                mode: 2,
                flyout,
                drone,
                scroll: 40.0,
                ..Ui::default()
            });
        }
    }
    states.push(Ui {
        mode: 2,
        loading: true,
        ..Ui::default()
    });
    states.push(Ui {
        mode: 2,
        clean: true,
        ..Ui::default()
    });
    for (w, h) in [(667, 375), (678, 466), (720, 420), (812, 375), (1280, 800)] {
        for state in &states {
            let (px, hits) = paint(state, w, h, 1.);
            assert_eq!(px.len(), 4 * w * h);
            for (i, a) in hits.iter().enumerate() {
                if surface(a, w, h) {
                    continue;
                }
                for b in hits[..i].iter().filter(|b| !surface(b, w, h)) {
                    let x = (a.x + a.w).min(b.x + b.w) - a.x.max(b.x);
                    let y = (a.y + a.h).min(b.y + b.h) - a.y.max(b.y);
                    assert!(
                        x < 0.01 || y < 0.01,
                        "{w}x{h} mode {} flyout {}: {:?} vs {:?}, overlap {x}, {y}",
                        state.mode,
                        state.flyout,
                        a.action,
                        b.action
                    );
                }
            }
            if state.mode == 2 && !state.loading {
                // Buttons are pushed after the stick surface so they win.
                let stick = hits
                    .iter()
                    .position(|h| matches!(h.action, Action::Stick(_)));
                if let Some(z) = stick {
                    assert!(hits[..z].is_empty(), "{w}x{h}: stick under nothing");
                }
                let pause = hits.iter().any(|h| h.action == Action::Pause);
                assert_eq!(pause, !state.clean && state.flyout == 0);
                assert!(hits.iter().any(|h| h.action == Action::Clean) || state.flyout != 0);
            }
        }
    }
}

/// Numbers from TouchControls.swift (Build 158/159) for a landscape phone.
#[cfg(test)]
#[test]
fn legacy_touch_layout() {
    let lay = layout(&Ui::default(), 667.0, 375.0);
    assert!(lay.compact && !lay.slim);
    assert!(lay.gear_beside && !lay.stack_power);
    assert!((lay.pads - 667.0 * 0.164).abs() < 0.01);
    assert!((lay.throttle - lay.pads * 0.93).abs() < 0.01);
    let big = layout(
        &Ui {
            large: true,
            ..Ui::default()
        },
        1280.0,
        800.0,
    );
    assert!(big.stack_power && !big.gear_beside && !big.compact);
    assert_eq!(big.pads, 178.0);

    // Detent at 100 %, full travel 120 %.
    assert_eq!(power_response(100.0 - 100.0 / 1.2, 100.0), 1.0);
    assert_eq!(power_response(0.0, 100.0), 1.2);
    assert_eq!(power_response(100.0, 100.0), 0.0);
    // Dead zone and full deflection.
    assert_eq!(stick_response(2.0, 1.0, 120.0), (0.0, 0.0));
    let (x, y) = stick_response(0.0, 120.0 * 0.355, 120.0);
    assert!(x.abs() < 1e-6 && (y - 1.0).abs() < 1e-5);
    assert_eq!(yaw_response(50.0, 100.0), 0.0);
    assert!((yaw_response(100.0, 100.0) - 1.0).abs() < 1e-6);
    assert!((yaw_response(0.0, 100.0) + 1.0).abs() < 1e-6);
    // Third period shows 暮光; the enum stays Sunset.
    assert_eq!(PERIODS, ["白天", "黄昏", "暮光", "夜晚"]);
}
