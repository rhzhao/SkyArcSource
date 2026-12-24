// CPU-only draft for C03. No PSO creation, state, draw or resource mutation.
// Existing generic dispatch (including shock -> pipes.skin) remains authoritative.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    Off,
    Split,
    On,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Aircraft {
    Arc07,
    Arc49,
    Quad,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u32)]
pub enum Profile {
    Generic = 0,
    Arc07Skin = 1,
    Arc49Skin = 2,
    QuadBody = 3,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Draw {
    Body,
    Gear,
    QuadBody,
    Outfit,
    Cockpit,
    Canopy,
    Rotor,
    Mirror,
    Shadow,
    Other,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Route {
    Original, // keep the original PSO for this draw
    Specialize(Profile),
}

// Equality must be proved for all three bound resources, not just the model id.
// generation identifies the complete published resource set, not the flight tick.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Key {
    pub model: Aircraft,
    pub generation: u64,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Lod {
    Jet,
    Mid,
    Quad,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Depth {
    Shadow512,
    Landing1536,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct DepthKey {
    pub generation: u64,
    pub target: Depth,
    pub resource: u64,
}

#[derive(Clone, Copy)]
pub struct DepthBindings {
    pub shadow: DepthKey,
    pub landing: Option<DepthKey>,
    // Planned texture keys, including for passes skipped by visibility.
    pub caster: DepthKey,
    pub main: DepthKey,
    pub mirror: DepthKey,
}

// Validate the exact submitted index range before it becomes eligible.
// Read raw (part, paint.w) from the same buffers as the submitted draw.
// A missing index, a changed generation, or a different LOD invalidates this proof.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RangeKey {
    pub key: Key,
    pub lod: Lod,
    pub mesh_revision: u64,
    pub index_start: usize,
    pub index_count: usize,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Proof(RangeKey);

pub fn certify(range: RangeKey, indices: &[u32], vertices: &[(f32, f32)]) -> Option<Proof> {
    if range.index_count == 0 || range.index_count % 3 != 0 {
        return None;
    }
    let end = range.index_start.checked_add(range.index_count)?;
    for &index in indices.get(range.index_start..end)? {
        let &(part, w) = vertices.get(index as usize)?;
        if !part.is_finite() || !w.is_finite() {
            return None;
        }
        let valid = match range.key.model {
            Aircraft::Arc07 => (part == 0. || part == 1. || part == 15.) && w < 9.75,
            Aircraft::Arc49 => (part == 0. || part == 1.) && w >= 100. && w - 100. < 9.75,
            Aircraft::Quad => part == 20. && w < 100.,
        };
        if !valid {
            return None;
        }
    }
    Some(Proof(range))
}

#[derive(Clone, Copy)]
pub struct RaySet {
    pub vehicle: Key, // slot 6
    pub paint: Key,   // slot 7
    pub sizes: Key,   // slot 20
    pub has_arc49: bool,
}

#[derive(Clone, Copy)]
pub struct FrameSnapshot {
    // Captured at the publication barrier for the entire frame, before
    // condensation, clouds, aircraft shadow or mirror encoders.
    pub generation: u64,
    pub raster: Key,
    pub mirror: Key,
    pub shadow: Key,
    pub cabin: Key,
    pub rays: Option<RaySet>,
    pub hardware: bool,
    pub optics_x: f32,
    pub eye_len: f32,
    pub sun_y: f32,
    pub sun_w: f32,
    pub power_w: f32,
    pub canopy_origin_z: f32,
    pub depth: DepthBindings,
    pub fleet_has_arc49: bool,
    pub session_quad: bool,
    pub session_arc49: bool,
    pub flap_w: f32,
    pub seat_z: f32,
    pub seat_w: f32,
    pub origin_w: f32,
    pub camera: u8,
    pub map: bool,
    pub preview: bool,
    pub pulse: [f32; 2],
    pub gear: f32,
    pub body: RangeKey, // selected jet/mid or drone, current revision
    pub glass_start: usize,
    pub cut: usize,
    pub len: usize,
    pub visible: bool,
}

// Neither the per-draw caller nor a late job can manufacture this token.
pub struct VerifiedFrame<'a> {
    snapshot: &'a FrameSnapshot,
    fallback: bool,
}

#[derive(Debug, PartialEq, Eq)]
pub struct HoldPrevious;

pub fn verify_frame(f: &FrameSnapshot) -> Result<VerifiedFrame<'_>, HoldPrevious> {
    let lod = if f.session_quad {
        Lod::Quad
    } else if (!f.map && f.camera == 7) || f.eye_len > 37. {
        Lod::Mid
    } else {
        Lod::Jet
    };
    let d = f.depth;
    // 218 jet_depth, including the optional landing texture fallback.
    let landing = f.sun_w > 0.
        && f.sun_y > 0.
        && f.sun_y < 0.25
        && f.gear > 0.9
        && f.power_w < 16.
        && f.flap_w < 0.5
        && f.canopy_origin_z < 0.5
        && f.optics_x >= 0.;
    let selected = if landing {
        d.landing.unwrap_or(d.shadow)
    } else {
        d.shadow
    };
    if ![
        f.optics_x,
        f.eye_len,
        f.sun_y,
        f.sun_w,
        f.power_w,
        f.canopy_origin_z,
        f.flap_w,
        f.seat_z,
        f.seat_w,
        f.origin_w,
        f.pulse[0],
        f.pulse[1],
        f.gear,
    ]
    .iter()
    .all(|x| x.is_finite())
        || ((f.map || f.preview) && (f.session_quad || f.session_arc49))
        || (f.preview && f.hardware)
        || f.canopy_origin_z != u8::from(f.map) as f32
        || f.eye_len < 0.
        || f.body.lod != lod
        || f.hardware != (f.optics_x > 0.5)
        || d.shadow.generation != f.generation
        || d.shadow.target != Depth::Shadow512
        || d.landing.is_some_and(|l| {
            l.target != Depth::Landing1536
                || l.generation != f.generation
                || l.resource == d.shadow.resource
        })
        || [d.caster, d.main, d.mirror].iter().any(|k| *k != selected)
        || f.session_quad != (f.flap_w > 0.5)
        || f.session_arc49 != (f.seat_z < -5.0)
        || (f.session_quad && f.session_arc49)
        || f.raster.generation != f.generation
        || [f.shadow, f.mirror, f.cabin, f.body.key]
            .iter()
            .any(|k| *k != f.raster)
        || f.hardware != f.rays.is_some()
    {
        return Err(HoldPrevious);
    }
    let resolve = |has_arc49| {
        if f.session_quad {
            Aircraft::Quad
        } else if f.session_arc49 && has_arc49 {
            Aircraft::Arc49
        } else {
            Aircraft::Arc07
        }
    };
    if f.raster.model != resolve(f.fleet_has_arc49) {
        return Err(HoldPrevious);
    }
    if let Some(rt) = f.rays {
        if resolve(rt.has_arc49) != f.raster.model
            || [rt.vehicle, rt.paint, rt.sizes]
                .iter()
                .any(|k| *k != f.raster)
        {
            return Err(HoldPrevious);
        }
    }
    // Original fleet[0] / jets[0] fallback, only when both selected 07.
    Ok(VerifiedFrame {
        snapshot: f,
        fallback: f.session_arc49 && !f.fleet_has_arc49,
    })
}

pub fn route(
    mode: Mode,
    frame: &VerifiedFrame<'_>,
    draw: Draw,
    actual: RangeKey,
    proof: Option<Proof>,
) -> Route {
    use Route::*;
    let f = frame.snapshot;
    if mode == Mode::Off
        || frame.fallback
        || !f.visible
        || f.map
        || f.preview
        || !f.hardware
        || f.camera == 7
        || f.seat_w != 0.
        || f.origin_w != 0.
        || actual != f.body
        || actual.index_start != 0
        || proof != Some(Proof(actual))
        || f.cut > f.len
        || actual.index_count > f.len
    {
        return Original;
    }
    let shock = f.pulse[0].max(f.pulse[1]) > 0.007;
    let chosen = match (f.raster.model, draw) {
        (Aircraft::Quad, Draw::QuadBody) if f.camera != 0 => {
            let end = if f.gear > 0.01 { f.len } else { f.cut };
            if end != f.cut || actual.index_count != end {
                return Original;
            }
            Profile::QuadBody
        }
        (Aircraft::Arc07 | Aircraft::Arc49, Draw::Body)
            if !shock && actual.index_count == f.glass_start && f.glass_start <= f.cut =>
        {
            if f.raster.model == Aircraft::Arc49 {
                Profile::Arc49Skin
            } else {
                Profile::Arc07Skin
            }
        }
        _ => return Original,
    };
    Specialize(if mode == Mode::Split {
        Profile::Generic
    } else {
        chosen
    })
}

// No variant for (specialized library, None). On any failed specialization,
// discard the trial group before encoding and select A1 for the entire frame.
#[derive(Debug, PartialEq, Eq)]
pub enum Lookup {
    A1Original,
    ProfileAir { uint_at_index_zero: u32 },
}
impl Route {
    pub fn lookup(self) -> Lookup {
        match self {
            Self::Original => Lookup::A1Original,
            Self::Specialize(value) => Lookup::ProfileAir {
                uint_at_index_zero: value as u32,
            },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn frame(model: Aircraft, generation: u64) -> FrameSnapshot {
        let k = Key { model, generation };
        let shadow = DepthKey {
            generation,
            target: Depth::Shadow512,
            resource: 101,
        };
        let landing = DepthKey {
            generation,
            target: Depth::Landing1536,
            resource: 102,
        };
        FrameSnapshot {
            generation,
            optics_x: 1.,
            eye_len: 37.,
            sun_y: 0.25,
            sun_w: 1.,
            power_w: 0.,
            canopy_origin_z: 0.,
            depth: DepthBindings {
                shadow,
                landing: Some(landing),
                caster: shadow,
                main: shadow,
                mirror: shadow,
            },
            raster: k,
            mirror: k,
            shadow: k,
            cabin: k,
            rays: Some(RaySet {
                vehicle: k,
                paint: k,
                sizes: k,
                has_arc49: true,
            }),
            hardware: true,
            fleet_has_arc49: true,
            session_quad: model == Aircraft::Quad,
            session_arc49: model == Aircraft::Arc49,
            flap_w: if model == Aircraft::Quad { 1. } else { 0. },
            seat_z: if model == Aircraft::Arc49 {
                -6.0
            } else {
                -3.51
            },
            seat_w: 0.,
            origin_w: 0.,
            camera: 1,
            map: false,
            preview: false,
            pulse: [0.007, 0.],
            gear: 0.01,
            body: RangeKey {
                key: k,
                lod: if model == Aircraft::Quad {
                    Lod::Quad
                } else {
                    Lod::Jet
                },
                mesh_revision: 1,
                index_start: 0,
                index_count: 3,
            },
            glass_start: 3,
            cut: 6,
            len: 9,
            visible: true,
        }
    }
    fn valid(range: RangeKey) -> Option<Proof> {
        let v = match range.key.model {
            Aircraft::Arc07 => (15., 1.),
            Aircraft::Arc49 => (0., 108.),
            Aircraft::Quad => (20., 1.),
        };
        certify(range, &[0; 9], &[v])
    }
    fn select(f: &FrameSnapshot, draw: Draw) -> Route {
        route(
            Mode::On,
            &verify_frame(f).unwrap(),
            draw,
            f.body,
            valid(f.body),
        )
    }
    #[test]
    fn exact_subrange_and_invalid_data() {
        for (m, v, bad) in [
            (Aircraft::Arc07, (1., 1.), (2., 1.)),
            (Aircraft::Arc49, (0., 105.), (0., 4.)),
            (Aircraft::Quad, (20., 1.), (21., 1.)),
        ] {
            let f = frame(m, 5);
            let key = f.body;
            let offset = RangeKey {
                index_start: 3,
                ..key
            };
            let indices = [0, 0, 0, 0, 0, 1];
            let vertices = [v, bad];
            assert!(certify(key, &indices, &vertices).is_some());
            assert_eq!(certify(offset, &indices, &vertices), None);
            assert_eq!(certify(offset, &indices, &[v]), None);
            assert_eq!(certify(key, &[0, 0], &[v]), None);
            assert_eq!(certify(key, &[0; 3], &[(v.0, f32::NAN)]), None);
            assert_eq!(
                certify(
                    RangeKey {
                        index_start: usize::MAX,
                        ..key
                    },
                    &indices,
                    &vertices
                ),
                None
            );
            assert_eq!(
                certify(
                    RangeKey {
                        index_count: 2,
                        ..key
                    },
                    &indices,
                    &vertices
                ),
                None
            );
            assert_eq!(
                certify(
                    RangeKey {
                        index_count: 0,
                        ..key
                    },
                    &indices,
                    &vertices
                ),
                None
            );
            let vf = verify_frame(&f).unwrap();
            for p in [
                None,
                valid(offset),
                valid(RangeKey {
                    mesh_revision: 2,
                    ..key
                }),
            ] {
                assert_eq!(route(Mode::On, &vf, Draw::Body, key, p), Route::Original);
            }
            assert_eq!(
                route(Mode::On, &vf, Draw::Body, offset, valid(offset)),
                Route::Original
            );
        }
    }
    #[test]
    fn verify_before_any_pass_even_off() {
        let f = frame(Aircraft::Arc07, 41);
        let old = Key {
            generation: 40,
            ..f.raster
        };
        let rt = f.rays.unwrap();
        for bad in [
            FrameSnapshot {
                generation: 42,
                ..f
            },
            FrameSnapshot { shadow: old, ..f },
            FrameSnapshot { mirror: old, ..f },
            FrameSnapshot { cabin: old, ..f },
            FrameSnapshot {
                body: RangeKey { key: old, ..f.body },
                ..f
            },
            FrameSnapshot { raster: old, ..f },
            FrameSnapshot { rays: None, ..f },
            FrameSnapshot {
                rays: Some(RaySet { vehicle: old, ..rt }),
                ..f
            },
            FrameSnapshot {
                rays: Some(RaySet { paint: old, ..rt }),
                ..f
            },
            FrameSnapshot {
                rays: Some(RaySet { sizes: old, ..rt }),
                ..f
            },
            FrameSnapshot {
                flap_w: 0.50001,
                ..f
            },
            FrameSnapshot {
                seat_z: -5.00001,
                ..f
            },
            FrameSnapshot {
                seat_z: f32::NAN,
                ..f
            },
            FrameSnapshot {
                session_quad: true,
                session_arc49: true,
                flap_w: 1.,
                seat_z: -6.0,
                ..f
            },
        ] {
            assert!(matches!(verify_frame(&bad), Err(HoldPrevious)));
        }
        assert_eq!(
            select(
                &FrameSnapshot {
                    hardware: false,
                    optics_x: 0.5,
                    rays: None,
                    ..f
                },
                Draw::Body
            ),
            Route::Original
        );
    }
    #[test]
    fn no_session_uses_default_07_and_preview_disables_rt() {
        for model in [Aircraft::Arc07, Aircraft::Arc49, Aircraft::Quad] {
            let mut f = frame(model, 9);
            f.map = true;
            f.canopy_origin_z = 1.;
            assert_eq!(verify_frame(&f).is_ok(), model == Aircraft::Arc07);
            f.preview = true;
            assert!(verify_frame(&f).is_err());
            f.optics_x = -1.;
            f.hardware = false;
            f.rays = None;
            assert_eq!(verify_frame(&f).is_ok(), model == Aircraft::Arc07);
            if model == Aircraft::Arc07 {
                assert_eq!(select(&f, Draw::Body), Route::Original);
            }
        }
    }
    #[test]
    fn only_coherent_missing_49_falls_back() {
        let mut f = frame(Aircraft::Arc07, 11);
        f.session_arc49 = true;
        f.seat_z = -6.0;
        assert!(verify_frame(&f).is_err());
        f.fleet_has_arc49 = false;
        assert!(verify_frame(&f).is_err());
        f.rays.as_mut().unwrap().has_arc49 = false;
        assert_eq!(select(&f, Draw::Body), Route::Original);
        f.rays.as_mut().unwrap().paint.model = Aircraft::Arc49;
        assert!(verify_frame(&f).is_err());
    }
    #[test]
    fn model_switch_thresholds_and_host_lookup() {
        for (i, (m, draw, profile)) in [
            (Aircraft::Arc07, Draw::Body, Profile::Arc07Skin),
            (Aircraft::Arc49, Draw::Body, Profile::Arc49Skin),
            (Aircraft::Quad, Draw::QuadBody, Profile::QuadBody),
            (Aircraft::Arc07, Draw::Body, Profile::Arc07Skin),
        ]
        .into_iter()
        .enumerate()
        {
            let mut f = frame(m, i as u64);
            if m == Aircraft::Quad {
                f.cut = 3;
            }
            let vf = verify_frame(&f).unwrap();
            let choose = |mode| route(mode, &vf, draw, f.body, valid(f.body));
            assert_eq!(choose(Mode::Off).lookup(), Lookup::A1Original);
            assert_eq!(
                choose(Mode::Split).lookup(),
                Lookup::ProfileAir {
                    uint_at_index_zero: 0
                }
            );
            assert_eq!(
                choose(Mode::On).lookup(),
                Lookup::ProfileAir {
                    uint_at_index_zero: profile as u32
                }
            );
            for d in [
                Draw::Gear,
                Draw::Outfit,
                Draw::Cockpit,
                Draw::Canopy,
                Draw::Rotor,
                Draw::Mirror,
                Draw::Shadow,
                Draw::Other,
            ] {
                assert_eq!(select(&f, d), Route::Original);
            }
            for skip in [
                FrameSnapshot { origin_w: 1., ..f },
                FrameSnapshot {
                    camera: 7,
                    body: RangeKey {
                        lod: if m == Aircraft::Quad {
                            Lod::Quad
                        } else {
                            Lod::Mid
                        },
                        ..f.body
                    },
                    ..f
                },
                FrameSnapshot { seat_w: 1., ..f },
                FrameSnapshot {
                    visible: false,
                    ..f
                },
            ] {
                assert_eq!(select(&skip, draw), Route::Original);
            }
            if m == Aircraft::Quad {
                assert_eq!(
                    select(&FrameSnapshot { gear: 0.011, ..f }, draw),
                    Route::Original
                );
                assert_eq!(
                    select(&FrameSnapshot { camera: 0, ..f }, draw),
                    Route::Original
                );
                assert_eq!(
                    select(&FrameSnapshot { cut: 6, ..f }, draw),
                    Route::Original
                );
            } else {
                assert_eq!(
                    select(
                        &FrameSnapshot {
                            pulse: [0., 0.00701],
                            ..f
                        },
                        draw
                    ),
                    Route::Original
                );
                assert_eq!(
                    select(
                        &FrameSnapshot {
                            glass_start: 6,
                            ..f
                        },
                        draw
                    ),
                    Route::Original
                );
            }
        }
        let f = frame(Aircraft::Arc07, 123);
        assert_eq!(
            select(
                &FrameSnapshot {
                    seat_z: -5.,
                    flap_w: 0.5,
                    ..f
                },
                Draw::Body
            ),
            Route::Specialize(Profile::Arc07Skin)
        );
    }

    #[test]
    fn optics_and_lod_are_publication_guards() {
        let f = frame(Aircraft::Arc49, 8);
        for bad in [
            FrameSnapshot {
                eye_len: 37_f32.next_up(),
                ..f
            },
            FrameSnapshot { eye_len: -1., ..f },
            FrameSnapshot {
                eye_len: f32::NAN,
                ..f
            },
            FrameSnapshot { optics_x: 0.5, ..f },
            FrameSnapshot {
                optics_x: f32::INFINITY,
                ..f
            },
            FrameSnapshot {
                hardware: false,
                rays: None,
                ..f
            },
            FrameSnapshot { camera: 7, ..f },
            FrameSnapshot { map: true, ..f },
            FrameSnapshot {
                body: RangeKey {
                    lod: Lod::Mid,
                    ..f.body
                },
                ..f
            },
        ] {
            assert!(verify_frame(&bad).is_err());
        }
        let mut mid = f;
        mid.eye_len = 37_f32.next_up();
        mid.optics_x = 0.5_f32.next_up();
        mid.body.lod = Lod::Mid;
        let verified = verify_frame(&mid).unwrap();
        assert_eq!(
            route(Mode::On, &verified, Draw::Body, mid.body, valid(f.body)),
            Route::Original
        );
        assert_eq!(
            select(&mid, Draw::Body),
            Route::Specialize(Profile::Arc49Skin)
        );
        let mut q = frame(Aircraft::Quad, 8);
        q.eye_len = 80.;
        assert!(verify_frame(&q).is_ok());
        q.body.lod = Lod::Mid;
        assert!(verify_frame(&q).is_err());
    }
    #[test]
    fn depth_predicate_and_actual_binding() {
        let mut f = frame(Aircraft::Arc07, 12);
        f.gear = 0.9_f32.next_up();
        f.sun_y = 0.25_f32.next_down();
        f.power_w = 16_f32.next_down();
        let d = f.depth;
        let l = d.landing.unwrap();
        assert!(verify_frame(&f).is_err());
        let chosen = DepthBindings {
            caster: l,
            main: l,
            mirror: l,
            ..d
        };
        let landed = FrameSnapshot { depth: chosen, ..f };
        assert!(verify_frame(&landed).is_ok());
        assert!(verify_frame(&FrameSnapshot {
            hardware: false,
            optics_x: 0.,
            rays: None,
            ..landed
        })
        .is_ok());
        for incorrect in [
            DepthBindings {
                caster: d.shadow,
                ..chosen
            },
            DepthBindings {
                main: d.shadow,
                ..chosen
            },
            DepthBindings {
                mirror: d.shadow,
                ..chosen
            },
            DepthBindings {
                landing: None,
                ..chosen
            },
            DepthBindings {
                main: DepthKey { resource: 103, ..l },
                ..chosen
            },
            DepthBindings {
                shadow: DepthKey {
                    generation: 11,
                    ..d.shadow
                },
                ..chosen
            },
            DepthBindings {
                landing: Some(DepthKey {
                    generation: 11,
                    ..l
                }),
                ..chosen
            },
        ] {
            assert!(verify_frame(&FrameSnapshot {
                depth: incorrect,
                ..f
            })
            .is_err());
        }
        assert!(verify_frame(&FrameSnapshot {
            depth: DepthBindings { landing: None, ..d },
            ..f
        })
        .is_ok());
        for ordinary in [
            FrameSnapshot { sun_w: 0., ..f },
            FrameSnapshot { sun_y: 0., ..f },
            FrameSnapshot { sun_y: 0.25, ..f },
            FrameSnapshot { gear: 0.9, ..f },
            FrameSnapshot { power_w: 16., ..f },
            FrameSnapshot { flap_w: 0.5, ..f },
            FrameSnapshot {
                canopy_origin_z: 1.,
                map: true,
                ..f
            },
            FrameSnapshot {
                hardware: false,
                optics_x: -1.,
                rays: None,
                ..f
            },
        ] {
            assert!(verify_frame(&ordinary).is_ok());
            assert!(verify_frame(&FrameSnapshot {
                depth: chosen,
                ..ordinary
            })
            .is_err());
        }
    }
}
