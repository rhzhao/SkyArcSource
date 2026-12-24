// Standalone CPU test linked by layout_test.py to the frozen 218 predicate.
// No texture creation. "Texture" is only a typed depth identity.
#[test]
fn mirror_depth_218() {
    let mut cases = 0;
    let mut landing_count = 0;
    let mut invalid = 0;
    let mut policy_fallback = 0;
    for (field, edge) in [
        (364, 0_f32),
        (356, 0.),
        (356, 0.25),
        (380, 0.9),
        (428, 16.),
        (412, 0.5),
        (728, 0.5),
        (688, 0.),
    ] {
        for value in [edge.next_down(), edge, edge.next_up()] {
            let mut u = Uniforms::default();
            u.eye[1] = 5.;
            u.origin[1] = 150.;
            u.sun[3] = 1.;
            u.sun[1] = 0.125;
            u.controls[3] = 1.;
            u.gear[3] = 0.;
            u.power[3] = 3.;
            u.optics[0] = 1.;
            match field {
                364 => u.sun[3] = value,
                356 => u.sun[1] = value,
                380 => u.controls[3] = value,
                428 => u.power[3] = value,
                412 => u.flap[3] = value,
                728 => u.canopy_origin[2] = value,
                688 => u.optics[0] = value,
                _ => unreachable!(),
            }
            let rev = u.mirror_fields();
            assert_eq!((rev.eye[1], rev.origin[3]), (-305., 1.));
            let raw = frame(Aircraft::Arc07, 300 + cases)
                .with(320, 0.)
                .with(324, u.eye[1])
                .with(340, u.origin[1])
                .with(356, u.sun[1])
                .with(364, u.sun[3])
                .with(380, u.controls[3])
                .with(428, u.power[3])
                .with(412, u.flap[3])
                .with(728, u.canopy_origin[2])
                .with(688, u.optics[0]);
            for present in [true, false] {
                let scene = Scene {
                    shadow: raw.depth.shadow,
                    landing_depth: if present { raw.depth.landing } else { None },
                };
                let caster = *scene.jet_depth(&u);
                let main = *scene.jet_depth(&u);
                let mirror = *scene.jet_depth(&rev);
                assert_eq!(caster, main);
                assert_eq!(caster, mirror);
                let mut f = raw;
                if u.optics[0] <= 0.5 {
                    f.hardware = false;
                    f.rays = None;
                }
                f.depth = DepthBindings {
                    caster,
                    main,
                    mirror,
                    shadow: scene.shadow,
                    landing: scene.landing_depth,
                };
                for mode in [Mode::Off, Mode::Split, Mode::On] {
                    let verified =
                        verify_frame(mode, &f).expect("coherent boundary must not freeze A");
                    if mode != Mode::Off && u.canopy_origin[2] == 0. && u.flap[3] <= 0.5 {
                        assert!(!verified.original_only());
                    }
                    cases += 1;
                    if caster.target == Depth::Landing1536 {
                        landing_count += 1;
                    }
                    if present {
                        let other = if caster == scene.shadow {
                            scene.landing_depth.unwrap()
                        } else {
                            scene.shadow
                        };
                        let mixed = FrameSnapshot {
                            depth: DepthBindings {
                                mirror: other,
                                ..f.depth
                            },
                            ..f
                        };
                        assert!(matches!(verify_frame(mode, &mixed), Err(HoldPrevious)));
                        invalid += 1;
                    }
                    if caster.target == Depth::Landing1536 {
                        // Predicted ordinary depth only, all three real keys
                        // still agree. The policy cannot hold a valid A.
                        let changed = f.with(380, 0.9);
                        assert!(verify_frame(mode, &changed).unwrap().original_only());
                        policy_fallback += 1;
                    }
                }
            }
        }
    }
    assert_eq!(cases, 144);
    assert_eq!(invalid, 72);
    assert!(landing_count > 0 && policy_fallback == landing_count);
    println!("218 mirror: {cases} coherent accepted ({landing_count} landing), {invalid} actual mixed textures held, {policy_fallback} policy-only conflicts -> original");
}
