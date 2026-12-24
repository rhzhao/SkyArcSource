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
    HoldPrevious, // invalid snapshot, do not submit an incoherent frame
}

// Equality must be proved for all three bound resources, not just the model id.
// generation identifies the complete published resource set, not the flight tick.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Key {
    pub model: Aircraft,
    pub generation: u64,
}

// Validate the exact submitted index range before it becomes eligible.
// The caller supplies raw (part, paint.w) for each referenced vertex.
// A missing index, a changed generation, or a different LOD invalidates this proof.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RangeKey {
    pub key: Key,
    pub mesh_revision: u64,
    pub index_count: usize,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Proof(RangeKey);

pub fn certify(
    range: RangeKey,
    vertices: impl IntoIterator<Item = Option<(f32, f32)>>,
) -> Option<Proof> {
    if range.index_count == 0 || range.index_count % 3 != 0 {
        return None;
    }
    let mut seen = 0;
    for input in vertices {
        let (part, w) = input?;
        if !part.is_finite() || !w.is_finite() || seen == range.index_count {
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
        seen += 1;
    }
    (seen == range.index_count).then_some(Proof(range))
}

#[derive(Clone, Copy)]
pub struct Snapshot {
    pub body_range: RangeKey,
    pub raster: Key,
    pub vehicle: Key, // bind_for slot 6
    pub paint: Key,   // slot 7
    pub sizes: Key,   // sizes_for slot 20
    pub session_quad: bool,
    pub session_arc49: bool,
    pub flap_w: f32,
    pub seat_z: f32,
    pub seat_w: f32,
    pub origin_w: f32,
    pub camera: u8,
    pub map_or_preview: bool,
    pub hardware: bool,
    pub pulse: [f32; 2],
}

pub fn route(mode: Mode, f: Snapshot, draw: Draw, validated: Option<Proof>) -> Route {
    use Route::*;
    if mode == Mode::Off || f.map_or_preview || !f.hardware {
        return Original;
    }
    // Same ordering as trace::vehicle and scene::bind_rays. Session-derived
    // raster flags and frame-derived RT flags must independently agree.
    if ![
        f.flap_w, f.seat_z, f.seat_w, f.origin_w, f.pulse[0], f.pulse[1],
    ]
    .iter()
    .all(|x| x.is_finite())
        || f.session_quad != (f.flap_w > 0.5)
        || f.session_arc49 != (f.seat_z < -5.0)
        || (f.session_quad && f.session_arc49)
    {
        return HoldPrevious;
    }
    let model = if f.session_quad {
        Aircraft::Quad
    } else if f.session_arc49 {
        Aircraft::Arc49
    } else {
        Aircraft::Arc07
    };
    if model != f.raster.model
        || f.vehicle != f.raster
        || f.paint != f.raster
        || f.sizes != f.raster
    {
        return HoldPrevious;
    }
    let cabin = !f.session_quad && !f.map_or_preview && f.camera == 7;
    if cabin
        || f.seat_w != 0.0
        || f.origin_w != 0.0
        || f.body_range.key != f.raster
        || validated != Some(Proof(f.body_range))
    {
        return Original;
    }
    let shock = f.pulse[0].max(f.pulse[1]) > 0.007;
    let chosen = match (model, draw) {
        (Aircraft::Arc07, Draw::Body) if !shock => Profile::Arc07Skin,
        (Aircraft::Arc49, Draw::Body) if !shock => Profile::Arc49Skin,
        (Aircraft::Quad, Draw::QuadBody) if f.camera != 0 => Profile::QuadBody,
        _ => return Original,
    };
    Specialize(if mode == Mode::Split {
        Profile::Generic
    } else {
        chosen
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn frame(model: Aircraft, generation: u64) -> Snapshot {
        let k = Key { model, generation };
        Snapshot {
            body_range: RangeKey {
                key: k,
                mesh_revision: 1,
                index_count: 3,
            },
            raster: k,
            vehicle: k,
            paint: k,
            sizes: k,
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
            map_or_preview: false,
            hardware: true,
            pulse: [0.007, 0.],
        }
    }
    #[test]
    fn proof_is_for_one_exact_range() {
        for (model, good, bad) in [
            (Aircraft::Arc07, (15., 1.), (2., 1.)),
            (Aircraft::Arc49, (0., 108.), (3., 1.)),
            (Aircraft::Quad, (20., 1.), (21., 1.)),
        ] {
            let range = frame(model, 5).body_range;
            assert!(certify(range, [Some(good); 3]).is_some());
            for invalid in [None, Some(bad), Some((good.0, f32::NAN))] {
                assert_eq!(certify(range, [Some(good), invalid, Some(good)]), None);
            }
            assert_eq!(certify(range, [Some(good); 2]), None);
            assert_eq!(certify(range, [Some(good); 4]), None);
        }
    }

    #[test]
    fn switch_and_restore() {
        for (i, (model, role, profile)) in [
            (Aircraft::Arc07, Draw::Body, Profile::Arc07Skin),
            (Aircraft::Arc49, Draw::Body, Profile::Arc49Skin),
            (Aircraft::Quad, Draw::QuadBody, Profile::QuadBody),
            (Aircraft::Arc07, Draw::Body, Profile::Arc07Skin),
        ]
        .into_iter()
        .enumerate()
        {
            let f = frame(model, i as u64);
            let p = Some(Proof(f.body_range));
            assert_eq!(route(Mode::Off, f, role, p), Route::Original);
            assert_eq!(
                route(Mode::Split, f, role, p),
                Route::Specialize(Profile::Generic)
            );
            assert_eq!(route(Mode::On, f, role, p), Route::Specialize(profile));
            assert_eq!(route(Mode::On, f, role, None), Route::Original);
            assert_eq!(
                route(
                    Mode::On,
                    f,
                    role,
                    Some(Proof(RangeKey {
                        mesh_revision: 99,
                        ..f.body_range
                    }))
                ),
                Route::Original
            );
            for other in [
                Draw::Gear,
                Draw::Outfit,
                Draw::Cockpit,
                Draw::Canopy,
                Draw::Rotor,
                Draw::Mirror,
                Draw::Shadow,
                Draw::Other,
            ] {
                assert_eq!(route(Mode::On, f, other, p), Route::Original);
            }
            for skip in [
                Snapshot { origin_w: 1., ..f },
                Snapshot { seat_w: 1., ..f },
                Snapshot {
                    map_or_preview: true,
                    ..f
                },
                Snapshot {
                    hardware: false,
                    ..f
                },
            ] {
                assert_eq!(route(Mode::On, skip, role, p), Route::Original);
            }
            let old = Key {
                model,
                generation: 99,
            };
            for stale in [
                Snapshot { vehicle: old, ..f },
                Snapshot { paint: old, ..f },
                Snapshot { sizes: old, ..f },
                Snapshot { raster: old, ..f },
                Snapshot {
                    seat_z: f32::NAN,
                    ..f
                },
                Snapshot {
                    flap_w: 1. - f.flap_w,
                    ..f
                },
            ] {
                assert_eq!(route(Mode::On, stale, role, p), Route::HoldPrevious);
            }
        }
    }
    #[test]
    fn preserve_original_thresholds_and_roles() {
        let mut f = frame(Aircraft::Arc07, 123);
        let p = Some(Proof(f.body_range));
        f.seat_z = -5.;
        f.flap_w = 0.5;
        assert_eq!(
            route(Mode::On, f, Draw::Body, p),
            Route::Specialize(Profile::Arc07Skin)
        );
        for skip in [
            Snapshot { camera: 7, ..f },
            Snapshot {
                pulse: [0., 0.00701],
                ..f
            },
        ] {
            assert_eq!(route(Mode::On, skip, Draw::Body, p), Route::Original);
        }
        assert_eq!(
            route(
                Mode::On,
                Snapshot {
                    seat_z: -5.0001,
                    ..f
                },
                Draw::Body,
                p
            ),
            Route::HoldPrevious
        );
        let q = frame(Aircraft::Quad, 124);
        assert_eq!(
            route(
                Mode::On,
                Snapshot { camera: 0, ..q },
                Draw::QuadBody,
                Some(Proof(q.body_range))
            ),
            Route::Original
        );
        assert_eq!(
            route(Mode::On, q, Draw::Body, Some(Proof(q.body_range))),
            Route::Original
        );
    }
}
