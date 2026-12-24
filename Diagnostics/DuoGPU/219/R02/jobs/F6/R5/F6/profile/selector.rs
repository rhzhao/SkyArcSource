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

// Storage identity includes allocation lifetime: numeric addresses alone can
// be recycled. Any in-place edit must advance the appropriate revision.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Storage {
    pub id: u64,
    pub incarnation: u64,
    pub revision: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Slice {
    pub vertices: Storage,
    pub indices: Storage,
    pub layout: u64,
    pub vertex_base: usize,
    pub index_base: usize,
    pub decode: u64,
    pub articulate: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RangeKey {
    pub key: Key,
    pub lod: Lod,
    pub slice: Slice,
    pub index_start: usize,
    pub index_count: usize,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct MeshFacts {
    model: Aircraft,
    lod: Lod,
    slice: Slice,
    start: usize,
    count: usize,
}
impl RangeKey {
    fn geometry(self) -> MeshFacts {
        MeshFacts {
            model: self.key.model,
            lod: self.lod,
            slice: self.slice,
            start: self.index_start,
            count: self.index_count,
        }
    }
}
// Call only with immutable, revisioned storage. Offsets are in elements,
// not bytes. Certification records classification only, never frame authority.
pub fn certify(range: RangeKey, indices: &[u32], vertices: &[(f32, f32)]) -> Option<MeshFacts> {
    if range.index_count == 0 || range.index_count % 3 != 0 {
        return None;
    }
    let first = range.slice.index_base.checked_add(range.index_start)?;
    let end = first.checked_add(range.index_count)?;
    for &index in indices.get(first..end)? {
        let &(part, w) = vertices.get(range.slice.vertex_base.checked_add(index as usize)?)?;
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
    Some(range.geometry())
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
    mode: Mode,
}
impl VerifiedFrame<'_> {
    pub fn original_only(&self) -> bool {
        self.mode == Mode::Off
    }
}
#[derive(Debug, PartialEq, Eq)]
pub struct HoldPrevious;

// A1 availability depends only on actual resource coherence. Do not duplicate
// F6 model, quality, LOD or camera policy here.
pub fn verify_resources(f: &FrameSnapshot) -> Result<(), HoldPrevious> {
    let d = f.depth;
    if f.raster.generation != f.generation
        || [f.shadow, f.mirror, f.cabin, f.body.key]
            .iter()
            .any(|k| *k != f.raster)
        || f.hardware != f.rays.is_some()
        || f.rays
            .is_some_and(|r| [r.vehicle, r.paint, r.sizes].iter().any(|k| *k != f.raster))
        || d.shadow.generation != f.generation
        || d.shadow.target != Depth::Shadow512
        || d.landing.is_some_and(|l| {
            l.target != Depth::Landing1536
                || l.generation != f.generation
                || l.resource == d.shadow.resource
        })
        || (d.caster != d.shadow && Some(d.caster) != d.landing)
        || d.main != d.caster
        || d.mirror != d.caster
    {
        return Err(HoldPrevious);
    }
    Ok(())
}

fn verify_model(f: &FrameSnapshot) -> bool {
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
        || d.caster != selected
        || f.session_quad != (f.flap_w > 0.5)
        || f.session_arc49 != (f.seat_z < -5.0)
        || (f.session_quad && f.session_arc49)
    {
        return false;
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
    f.raster.model == resolve(f.fleet_has_arc49)
        && f.rays
            .is_none_or(|rt| resolve(rt.has_arc49) == f.raster.model)
        && !(f.session_arc49 && !f.fleet_has_arc49)
}

pub fn verify_frame(mode: Mode, f: &FrameSnapshot) -> Result<VerifiedFrame<'_>, HoldPrevious> {
    verify_resources(f)?;
    // Off must never enter the candidate policy. A policy mismatch makes all
    // draws original for this frame, without holding a valid A1 snapshot.
    let mode = if mode != Mode::Off && verify_model(f) {
        mode
    } else {
        Mode::Off
    };
    Ok(VerifiedFrame { snapshot: f, mode })
}

// A proof borrows this exact publication plan. A late token cannot be reused
// on a second plan, even when the geometry and resource generation match.
#[derive(Clone, Copy)]
pub struct Proof<'a> {
    frame: &'a VerifiedFrame<'a>,
    actual: RangeKey,
}
pub fn issue<'a>(
    frame: &'a VerifiedFrame<'a>,
    actual: RangeKey,
    facts: Option<MeshFacts>,
) -> Option<Proof<'a>> {
    if frame.original_only() || frame.snapshot.body != actual || facts != Some(actual.geometry()) {
        return None;
    }
    Some(Proof { frame, actual })
}

pub fn route(
    frame: &VerifiedFrame<'_>,
    draw: Draw,
    actual: RangeKey,
    proof: Option<Proof<'_>>,
) -> Route {
    let mode = frame.mode;
    use Route::*;
    let f = frame.snapshot;
    if mode == Mode::Off
        || !f.visible
        || f.map
        || f.preview
        || !f.hardware
        || f.camera == 7
        || f.seat_w != 0.
        || f.origin_w != 0.
        || actual != f.body
        || actual.index_start != 0
        || !proof.is_some_and(|p| p.actual == actual && std::ptr::eq(p.frame, frame))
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
                slice: Slice {
                    vertices: Storage {
                        id: 1,
                        incarnation: 1,
                        revision: 1,
                    },
                    indices: Storage {
                        id: 2,
                        incarnation: 1,
                        revision: 1,
                    },
                    layout: 44,
                    vertex_base: 0,
                    index_base: 0,
                    decode: 218,
                    articulate: 218,
                },
                index_start: 0,
                index_count: 3,
            },
            glass_start: 3,
            cut: 6,
            len: 9,
            visible: true,
        }
    }
    fn valid(range: RangeKey) -> Option<MeshFacts> {
        let v = match range.key.model {
            Aircraft::Arc07 => (15., 1.),
            Aircraft::Arc49 => (0., 108.),
            Aircraft::Quad => (20., 1.),
        };
        certify(range, &[0; 9], &[v])
    }
    fn select(f: &FrameSnapshot, draw: Draw) -> Route {
        choose(f, draw, Mode::On)
    }
    fn choose(f: &FrameSnapshot, draw: Draw, mode: Mode) -> Route {
        let vf = verify_frame(mode, f).unwrap();
        route(&vf, draw, f.body, issue(&vf, f.body, valid(f.body)))
    }
    fn original(f: &FrameSnapshot) {
        for mode in [Mode::Off, Mode::Split, Mode::On] {
            let vf = verify_frame(mode, f).unwrap();
            assert!(vf.original_only());
            assert!(issue(&vf, f.body, valid(f.body)).is_none());
            for draw in [
                Draw::Body,
                Draw::QuadBody,
                Draw::Gear,
                Draw::Outfit,
                Draw::Cockpit,
                Draw::Canopy,
                Draw::Rotor,
                Draw::Mirror,
                Draw::Shadow,
                Draw::Other,
            ] {
                assert_eq!(route(&vf, draw, f.body, None), Route::Original);
            }
        }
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
            let vf = verify_frame(Mode::On, &f).unwrap();
            for p in [
                None,
                valid(offset),
                valid(RangeKey {
                    slice: Slice {
                        layout: 48,
                        ..key.slice
                    },
                    ..key
                }),
            ] {
                assert_eq!(
                    route(&vf, Draw::Body, key, issue(&vf, key, p)),
                    Route::Original
                );
            }
            assert_eq!(
                route(&vf, Draw::Body, offset, issue(&vf, offset, valid(offset))),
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
        ] {
            for mode in [Mode::Off, Mode::Split, Mode::On] {
                assert!(matches!(verify_frame(mode, &bad), Err(HoldPrevious)));
            }
        }
        for bad in [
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
            original(&bad);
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
            if model != Aircraft::Arc07 {
                original(&f);
            } else {
                assert!(!verify_frame(Mode::On, &f).unwrap().original_only());
            }
            f.preview = true;
            original(&f);
            f.optics_x = -1.;
            f.hardware = false;
            f.rays = None;
            if model != Aircraft::Arc07 {
                original(&f);
            } else {
                assert!(!verify_frame(Mode::On, &f).unwrap().original_only());
            }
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
        original(&f);
        f.fleet_has_arc49 = false;
        original(&f);
        f.rays.as_mut().unwrap().has_arc49 = false;
        assert_eq!(select(&f, Draw::Body), Route::Original);
        f.rays.as_mut().unwrap().paint.model = Aircraft::Arc49;
        assert!(verify_resources(&f).is_err());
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
            let choose = |mode| choose(&f, draw, mode);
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
            original(&bad);
        }
        let mut mid = f;
        mid.eye_len = 37_f32.next_up();
        mid.optics_x = 0.5_f32.next_up();
        mid.body.lod = Lod::Mid;
        let verified = verify_frame(Mode::On, &mid).unwrap();
        assert_eq!(
            route(
                &verified,
                Draw::Body,
                mid.body,
                issue(&verified, mid.body, valid(f.body))
            ),
            Route::Original
        );
        assert_eq!(
            select(&mid, Draw::Body),
            Route::Specialize(Profile::Arc49Skin)
        );
        let mut q = frame(Aircraft::Quad, 8);
        q.eye_len = 80.;
        assert!(!verify_frame(Mode::On, &q).unwrap().original_only());
        q.body.lod = Lod::Mid;
        original(&q);
    }
    #[test]
    fn depth_predicate_and_actual_binding() {
        let mut f = frame(Aircraft::Arc07, 12);
        f.gear = 0.9_f32.next_up();
        f.sun_y = 0.25_f32.next_down();
        f.power_w = 16_f32.next_down();
        let d = f.depth;
        let l = d.landing.unwrap();
        original(&f);
        let chosen = DepthBindings {
            caster: l,
            main: l,
            mirror: l,
            ..d
        };
        let landed = FrameSnapshot { depth: chosen, ..f };
        assert!(!verify_frame(Mode::On, &landed).unwrap().original_only());
        assert!(verify_frame(
            Mode::On,
            &FrameSnapshot {
                hardware: false,
                optics_x: 0.,
                rays: None,
                ..landed
            }
        )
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
            assert!(verify_frame(
                Mode::On,
                &FrameSnapshot {
                    depth: incorrect,
                    ..f
                }
            )
            .is_err());
        }
        assert!(verify_frame(
            Mode::On,
            &FrameSnapshot {
                depth: DepthBindings { landing: None, ..d },
                ..f
            }
        )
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
            assert!(!verify_frame(Mode::On, &ordinary).unwrap().original_only());
            original(&FrameSnapshot {
                depth: chosen,
                ..ordinary
            });
        }
    }

    #[test]
    fn immutable_mesh_and_frame_authority() {
        let a = frame(Aircraft::Arc07, 1);
        let mesh = valid(a.body).unwrap();
        let first = verify_frame(Mode::On, &a).unwrap();
        let old = issue(&first, a.body, Some(mesh)).unwrap();
        let v = a.body.slice.vertices;
        let i = a.body.slice.indices;
        let k = a.body.slice;
        let next = frame(Aircraft::Arc07, 2);
        let current = verify_frame(Mode::On, &next).unwrap();
        let live = issue(&current, next.body, Some(mesh)).unwrap();
        assert_eq!(
            route(&current, Draw::Body, next.body, Some(old)),
            Route::Original
        );
        assert_eq!(
            route(&current, Draw::Body, next.body, Some(live)),
            Route::Specialize(Profile::Arc07Skin)
        );
        let duplicate = verify_frame(Mode::On, &next).unwrap();
        assert_eq!(
            route(&duplicate, Draw::Body, next.body, Some(live)),
            Route::Original
        );
        for slice in [
            Slice {
                vertices: Storage { revision: 2, ..v },
                ..k
            },
            Slice {
                indices: Storage { revision: 2, ..i },
                ..k
            },
            Slice {
                vertices: Storage {
                    incarnation: 2,
                    ..v
                },
                ..k
            },
            Slice {
                indices: Storage {
                    incarnation: 2,
                    ..i
                },
                ..k
            },
            Slice {
                vertices: Storage { id: 99, ..v },
                ..k
            },
            Slice {
                indices: Storage { id: 98, ..i },
                ..k
            },
            Slice { layout: 48, ..k },
            Slice {
                vertex_base: 1,
                ..k
            },
            Slice { index_base: 1, ..k },
            Slice { decode: 219, ..k },
            Slice {
                articulate: 219,
                ..k
            },
        ] {
            let mut changed = next;
            changed.body.slice = slice;
            let plan = verify_frame(Mode::On, &changed).unwrap();
            assert!(issue(&plan, changed.body, Some(mesh)).is_none());
        }
        for (start, count) in [(1, 3), (0, 6)] {
            let mut changed = next;
            changed.body.index_start = start;
            changed.body.index_count = count;
            let plan = verify_frame(Mode::On, &changed).unwrap();
            assert!(issue(&plan, changed.body, Some(mesh)).is_none());
        }
        let mut offset = a.body;
        offset.slice.index_base = 1;
        offset.slice.vertex_base = 1;
        assert!(certify(offset, &[99, 0, 0, 0], &[(2., 1.), (15., 1.)]).is_some());
        assert!(certify(offset, &[99, 0, 1, 0], &[(2., 1.), (15., 1.)]).is_none());
        offset.slice.vertex_base = usize::MAX;
        assert!(certify(offset, &[99, 1, 1, 1], &[(0., 1.)]).is_none());
    }
}
