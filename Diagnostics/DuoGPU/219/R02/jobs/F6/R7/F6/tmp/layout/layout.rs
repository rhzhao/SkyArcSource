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
enum Choice {
    Original, // keep the original PSO for this draw
    Specialize(Profile),
}

#[path = "bound.rs"]
pub mod bound;
use bound::{Params, Upload};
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

#[derive(Clone, Copy, PartialEq, Eq)]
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

// Texture 12 is independent of the vehicleColors buffer at slot 7.
// An immutable shared texture may be approved again with the same storage
// and content; the publication that approves it must still be current.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PaintKey {
    pub generation: u64,
    pub storage: Storage,
    pub texture_view: Storage,
    pub content: [u8; 32],
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PaintPass {
    Main,
    Mirror,
    Shock,
}

// Sequence numbers are the encoder and draw positions in the original frame,
// including non-paint draws. They must never be derived from record() calls.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PaintDraw {
    pub pass: PaintPass,
    pub view: u64,
    pub encoder: u64,
    pub ordinal: u64,
    pub role: Draw,
    pub range: RangeKey, // includes the generation and the selected mesh
}

// One immutable list in render order covers all passes, including an
// interleaved main/shock encoder. The collector cannot be cloned or rewound.
pub struct PaintAudit<'a> {
    approved: Option<PaintKey>,
    expected: &'a [PaintDraw],
    next: usize,
    invalid: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PaintPlan<'a> {
    approved: Option<PaintKey>,
    expected: &'a [PaintDraw],
    complete: bool,
}

impl<'a> PaintAudit<'a> {
    pub fn new(approved: Option<PaintKey>, expected: &'a [PaintDraw]) -> Self {
        Self {
            approved: if expected.is_empty() { None } else { approved },
            expected,
            next: 0,
            invalid: false,
        }
    }

    // Capture actual directly at the final binding for this concrete draw.
    // A repeated ordinal is an error even if the source list also repeats it.
    pub fn record(&mut self, actual: PaintDraw, bound: Option<PaintKey>) {
        if self.invalid {
            return;
        }
        if self.expected.get(self.next) != Some(&actual)
            || bound.is_none()
            || bound != self.approved
            || self.expected[0].range.key != actual.range.key
            || self.next != 0 && {
                let last = self.expected[self.next - 1];
                (last.encoder, last.ordinal) >= (actual.encoder, actual.ordinal)
            }
        {
            self.invalid = true;
            return;
        }
        self.next += 1;
    }

    pub fn seal(self) -> PaintPlan<'a> {
        PaintPlan {
            approved: self.approved,
            expected: self.expected,
            complete: !self.invalid && self.next == self.expected.len(),
        }
    }
}

impl PaintPlan<'_> {
    fn valid(&self, raster: Key) -> bool {
        self.complete
            && self.expected.first().is_none_or(|first| {
                first.range.key == raster
                    && self
                        .approved
                        .is_some_and(|k| k.generation == raster.generation)
            })
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub struct RaySet {
    pub vehicle: Key, // slot 6
    pub paint: Key,   // slot 7
    pub sizes: Key,   // slot 20
    pub has_arc49: bool,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub struct FrameSnapshot<'a> {
    // Captured at the publication barrier for the entire frame, before
    // condensation, clouds, aircraft shadow or mirror encoders.
    pub generation: u64,
    pub raster: Key,
    pub mirror: Key,
    pub shadow: Key,
    pub cabin: Key,
    pub rays: Option<RaySet>,
    pub hardware: bool,
    pub paint12: PaintPlan<'a>,
    pub globals: Option<Upload>,
    pub depth: DepthBindings,
    pub fleet_has_arc49: bool,
    pub session_quad: bool,
    pub session_arc49: bool,
    pub camera: u8,
    pub map: bool,
    pub preview: bool,
    pub body: RangeKey, // selected jet/mid or drone, current revision
    pub glass_start: usize,
    pub cut: usize,
    pub len: usize,
    pub visible: bool,
}

// Neither the per-draw caller nor a late job can manufacture this token.
pub struct VerifiedFrame<'a> {
    snapshot: &'a FrameSnapshot<'a>,
    mode: Mode,
    params: Option<Params>,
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
    // 218 evaluates jet_depth per bind. mirror() only changes vp, inv,
    // eye.y and origin.w, none of which enter jet_depth. Different actual
    // targets therefore cannot be explained by a valid mirror transition.
    if !f.paint12.valid(f.raster)
        || f.raster.generation != f.generation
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

fn verify_model(f: &FrameSnapshot, g: Params) -> bool {
    let quad = g.flap_w > 0.5;
    let arc49 = g.seat_z < -5.0;
    let lod = if quad {
        Lod::Quad
    } else if (!f.map && f.camera == 7) || g.eye_len > 37. {
        Lod::Mid
    } else {
        Lod::Jet
    };
    let d = f.depth;
    // 218 jet_depth, including the optional landing texture fallback.
    let landing = g.sun_w > 0.
        && g.sun_y > 0.
        && g.sun_y < 0.25
        && g.gear > 0.9
        && g.power_w < 16.
        && g.flap_w < 0.5
        && g.canopy_origin_z < 0.5
        && g.optics_x >= 0.;
    let selected = if landing {
        d.landing.unwrap_or(d.shadow)
    } else {
        d.shadow
    };
    if ![
        g.optics_x,
        g.eye_len,
        g.sun_y,
        g.sun_w,
        g.power_w,
        g.canopy_origin_z,
        g.flap_w,
        g.seat_z,
        g.seat_w,
        g.origin_w,
        g.pulse[0],
        g.pulse[1],
        g.gear,
    ]
    .iter()
    .all(|x| x.is_finite())
        || ((f.map || f.preview) && (f.session_quad || f.session_arc49))
        || (f.preview && f.hardware)
        || g.canopy_origin_z != u8::from(f.map) as f32
        || g.eye_len < 0.
        || f.body.lod != lod
        || f.hardware != (g.optics_x > 0.5)
        || d.caster != selected
        || f.session_quad != quad
        || f.session_arc49 != arc49
        || (f.session_quad && f.session_arc49)
    {
        return false;
    }
    let resolve = |has_arc49| {
        if quad {
            Aircraft::Quad
        } else if arc49 && has_arc49 {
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

pub fn verify_frame<'a>(
    mode: Mode,
    f: &'a FrameSnapshot<'a>,
) -> Result<VerifiedFrame<'a>, HoldPrevious> {
    verify_resources(f)?;
    // Off must never enter the candidate policy. A policy mismatch makes all
    // draws original for this frame, without holding a valid A1 snapshot.
    let params = if mode == Mode::Off {
        None
    } else {
        f.globals
            .as_ref()
            .and_then(|u| u.decode(f.generation))
            .filter(|&g| verify_model(f, g))
    };
    let mode = if params.is_some() { mode } else { Mode::Off };
    Ok(VerifiedFrame {
        snapshot: f,
        mode,
        params,
    })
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

fn decide(
    frame: &VerifiedFrame<'_>,
    draw: Draw,
    actual: RangeKey,
    proof: Option<Proof<'_>>,
) -> Choice {
    let mode = frame.mode;
    let Some(g) = frame.params else {
        return Choice::Original;
    };
    use Choice::*;
    let f = frame.snapshot;
    if mode == Mode::Off
        || !f.visible
        || f.map
        || f.preview
        || !f.hardware
        || f.camera == 7
        || g.seat_w != 0.
        || g.origin_w != 0.
        || actual != f.body
        || actual.index_start != 0
        || !proof.is_some_and(|p| p.actual == actual && std::ptr::eq(p.frame, frame))
        || f.cut > f.len
        || actual.index_count > f.len
    {
        return Original;
    }
    let shock = g.pulse[0].max(g.pulse[1]) > 0.007;
    let chosen = match (f.raster.model, draw) {
        (Aircraft::Quad, Draw::QuadBody) if f.camera != 0 => {
            let end = if g.gear > 0.01 { f.len } else { f.cut };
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

// A saved choice has no standalone lookup. Revalidate at the PSO boundary
// before the first encoder. A failed check invalidates the plan as a whole.
pub struct Route<'a> {
    frame: &'a VerifiedFrame<'a>,
    actual: RangeKey,
    draw: Draw,
    choice: Choice,
}

pub fn route<'a>(
    frame: &'a VerifiedFrame<'a>,
    draw: Draw,
    actual: RangeKey,
    proof: Option<Proof<'_>>,
) -> Route<'a> {
    Route {
        frame,
        actual,
        draw,
        choice: decide(frame, draw, actual, proof),
    }
}

#[derive(Debug, PartialEq, Eq)]
pub enum Lookup {
    A1Original,
    ProfileAir { uint_at_index_zero: u32 },
}
#[derive(Debug, PartialEq, Eq)]
pub struct Replan;

// A fresh group.select result and its approved publication epoch.
// Branch spelling is exact: main/on is never a profile/on authorization.
pub struct Approval<'a> {
    pub generation: u64,
    pub branch: &'a str,
}

impl Route<'_> {
    pub fn lookup(
        &self,
        current: &VerifiedFrame<'_>,
        approved: Approval<'_>,
        draw: Draw,
        actual: RangeKey,
        live: &FrameSnapshot,
    ) -> Result<Lookup, Replan> {
        if !std::ptr::eq(self.frame, current)
            || current.snapshot.generation != approved.generation
            || !matches!(
                (current.mode, approved.branch),
                (Mode::Off, "A") | (Mode::Split, "profile/split") | (Mode::On, "profile/on")
            )
            || self.draw != draw
            || self.actual != actual
            || live != current.snapshot
        {
            return Err(Replan);
        }
        Ok(match self.choice {
            Choice::Original => Lookup::A1Original,
            Choice::Specialize(value) => Lookup::ProfileAir {
                uint_at_index_zero: value as u32,
            },
        })
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    include!("guards.rs");
    fn frame<'a>(model: Aircraft, generation: u64) -> FrameSnapshot<'a> {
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
        let key = bound::UploadKey {
            generation,
            storage: Storage {
                id: 501,
                incarnation: 1,
                revision: 1,
            },
            offset: 0,
            slot: 1,
        };
        let mut upload = Upload::capture(key, &[0; bound::SIZE], &[0; bound::SIZE]).unwrap();
        for (offset, value) in [
            (688, 1.),
            (320, 37.),
            (356, 0.25),
            (364, 1.),
            (412, if model == Aircraft::Quad { 1. } else { 0. }),
            (
                584,
                if model == Aircraft::Arc49 {
                    -6.0
                } else {
                    -3.51
                },
            ),
            (640, 0.007),
            (380, 0.01),
        ] {
            upload.write(offset, value);
        }
        // Isolated policy fixtures have no actual paint draws. The asset
        // and binding fixtures below provide explicit frozen draw schedules.
        let paint12 = PaintAudit::new(None, &[]).seal();
        FrameSnapshot {
            globals: Some(upload),
            paint12,
            generation,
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
            camera: 1,
            map: false,
            preview: false,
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
    fn paint(generation: u64) -> PaintKey {
        PaintKey {
            generation,
            storage: Storage {
                id: 12,
                incarnation: 3,
                revision: 8,
            },
            texture_view: Storage {
                id: 120,
                incarnation: 2,
                revision: 1,
            },
            content: [49; 32],
        }
    }
    impl FrameSnapshot<'_> {
        fn with(mut self, offset: usize, value: f32) -> Self {
            self.globals.as_mut().unwrap().write(offset, value);
            self
        }
    }
    fn resolved(
        plan: &VerifiedFrame<'_>,
        draw: Draw,
        actual: RangeKey,
        proof: Option<Proof<'_>>,
    ) -> Choice {
        let saved = route(plan, draw, actual, proof);
        match saved
            .lookup(
                plan,
                approval(plan.mode, plan.snapshot.generation),
                draw,
                actual,
                plan.snapshot,
            )
            .unwrap()
        {
            Lookup::A1Original => Choice::Original,
            Lookup::ProfileAir {
                uint_at_index_zero: p,
            } => Choice::Specialize(match p {
                0 => Profile::Generic,
                1 => Profile::Arc07Skin,
                2 => Profile::Arc49Skin,
                3 => Profile::QuadBody,
                _ => panic!(),
            }),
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
    fn select(f: &FrameSnapshot, draw: Draw) -> Choice {
        choose(f, draw, Mode::On)
    }
    fn choose(f: &FrameSnapshot, draw: Draw, mode: Mode) -> Choice {
        let vf = verify_frame(mode, f).unwrap();
        resolved(&vf, draw, f.body, issue(&vf, f.body, valid(f.body)))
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
                assert_eq!(resolved(&vf, draw, f.body, None), Choice::Original);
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
                    resolved(&vf, Draw::Body, key, issue(&vf, key, p)),
                    Choice::Original
                );
            }
            assert_eq!(
                resolved(&vf, Draw::Body, offset, issue(&vf, offset, valid(offset))),
                Choice::Original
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
            (f.with(412, 0.50001)),
            (f.with(584, -5.00001)),
            (f.with(584, f32::NAN)),
            (FrameSnapshot {
                session_quad: true,
                session_arc49: true,

                ..f
            }
            .with(412, 1.)
            .with(584, -6.0)),
        ] {
            original(&bad);
        }
        assert_eq!(
            select(
                &(FrameSnapshot {
                    hardware: false,

                    rays: None,
                    ..f
                }
                .with(688, 0.5)),
                Draw::Body
            ),
            Choice::Original
        );
    }
    #[test]
    fn no_session_uses_default_07_and_preview_disables_rt() {
        for model in [Aircraft::Arc07, Aircraft::Arc49, Aircraft::Quad] {
            let mut f = frame(model, 9);
            f.map = true;
            f = f.with(728, 1.);
            if model != Aircraft::Arc07 {
                original(&f);
            } else {
                assert!(!verify_frame(Mode::On, &f).unwrap().original_only());
            }
            f.preview = true;
            original(&f);
            f = f.with(688, -1.);
            f.hardware = false;
            f.rays = None;
            if model != Aircraft::Arc07 {
                original(&f);
            } else {
                assert!(!verify_frame(Mode::On, &f).unwrap().original_only());
            }
            if model == Aircraft::Arc07 {
                assert_eq!(select(&f, Draw::Body), Choice::Original);
            }
        }
    }
    #[test]
    fn only_coherent_missing_49_falls_back() {
        let mut f = frame(Aircraft::Arc07, 11);
        f.session_arc49 = true;
        f = f.with(584, -6.0);
        original(&f);
        f.fleet_has_arc49 = false;
        original(&f);
        f.rays.as_mut().unwrap().has_arc49 = false;
        assert_eq!(select(&f, Draw::Body), Choice::Original);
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
            let choose = |mode| {
                let plan = verify_frame(mode, &f).unwrap();
                let saved = route(&plan, draw, f.body, issue(&plan, f.body, valid(f.body)));
                saved
                    .lookup(&plan, approval(mode, f.generation), draw, f.body, &f)
                    .unwrap()
            };
            assert_eq!(choose(Mode::Off), Lookup::A1Original);
            assert_eq!(
                choose(Mode::Split),
                Lookup::ProfileAir {
                    uint_at_index_zero: 0
                }
            );
            assert_eq!(
                choose(Mode::On),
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
                assert_eq!(select(&f, d), Choice::Original);
            }
            for skip in [
                (f.with(348, 1.)),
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
                (f.with(588, 1.)),
                FrameSnapshot {
                    visible: false,
                    ..f
                },
            ] {
                assert_eq!(select(&skip, draw), Choice::Original);
            }
            if m == Aircraft::Quad {
                assert_eq!(select(&(f.with(380, 0.011)), draw), Choice::Original);
                assert_eq!(
                    select(&FrameSnapshot { camera: 0, ..f }, draw),
                    Choice::Original
                );
                assert_eq!(
                    select(&FrameSnapshot { cut: 6, ..f }, draw),
                    Choice::Original
                );
            } else {
                assert_eq!(
                    select(&(f.with(640, 0.).with(644, 0.00701)), draw),
                    Choice::Original
                );
                assert_eq!(
                    select(
                        &FrameSnapshot {
                            glass_start: 6,
                            ..f
                        },
                        draw
                    ),
                    Choice::Original
                );
            }
        }
        let f = frame(Aircraft::Arc07, 123);
        assert_eq!(
            select(&(f.with(412, 0.5).with(584, -5.)), Draw::Body),
            Choice::Specialize(Profile::Arc07Skin)
        );
    }

    #[test]
    fn optics_and_lod_are_publication_guards() {
        let f = frame(Aircraft::Arc49, 8);
        for bad in [
            (f.with(320, 37_f32.next_up())),
            f.with(320, f32::INFINITY),
            (f.with(320, f32::NAN)),
            (f.with(688, 0.5)),
            (f.with(688, f32::INFINITY)),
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
        mid = mid.with(320, 37_f32.next_up());
        mid = mid.with(688, 0.5_f32.next_up());
        mid.body.lod = Lod::Mid;
        let verified = verify_frame(Mode::On, &mid).unwrap();
        assert_eq!(
            resolved(
                &verified,
                Draw::Body,
                mid.body,
                issue(&verified, mid.body, valid(f.body))
            ),
            Choice::Original
        );
        assert_eq!(
            select(&mid, Draw::Body),
            Choice::Specialize(Profile::Arc49Skin)
        );
        let mut q = frame(Aircraft::Quad, 8);
        q = q.with(320, 80.);
        assert!(!verify_frame(Mode::On, &q).unwrap().original_only());
        q.body.lod = Lod::Mid;
        original(&q);
    }
    #[test]
    fn depth_predicate_and_actual_binding() {
        let mut f = frame(Aircraft::Arc07, 12);
        f = f.with(380, 0.9_f32.next_up());
        f = f.with(356, 0.25_f32.next_down());
        f = f.with(428, 16_f32.next_down());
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
            &(FrameSnapshot {
                hardware: false,

                rays: None,
                ..landed
            }
            .with(688, 0.))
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
            (f.with(364, 0.)),
            (f.with(356, 0.)),
            (f.with(356, 0.25)),
            (f.with(380, 0.9)),
            (f.with(428, 16.)),
            (f.with(412, 0.5)),
            (FrameSnapshot { map: true, ..f }.with(728, 1.)),
            (FrameSnapshot {
                hardware: false,

                rays: None,
                ..f
            }
            .with(688, -1.)),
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
            resolved(&current, Draw::Body, next.body, Some(old)),
            Choice::Original
        );
        assert_eq!(
            resolved(&current, Draw::Body, next.body, Some(live)),
            Choice::Specialize(Profile::Arc07Skin)
        );
        let duplicate = verify_frame(Mode::On, &next).unwrap();
        assert_eq!(
            resolved(&duplicate, Draw::Body, next.body, Some(live)),
            Choice::Original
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

}
#[derive(Default,Clone,Copy)]
#[repr(C)]
struct Uniforms {
    pub vp: [f32; 16],
    pub inv: [f32; 16],
    pub body: [f32; 16],
    pub light: [f32; 16],
    pub district: [f32; 16],
    pub eye: [f32; 4],
    pub origin: [f32; 4],
    pub sun: [f32; 4],
    pub controls: [f32; 4],
    pub tail: [f32; 4],
    pub flap: [f32; 4],
    pub power: [f32; 4],
    pub gear: [f32; 4],
    pub size: [f32; 4],
    pub direction: [f32; 4],
    pub pavement: [[f32; 4]; 3],
    pub flight: [f32; 4],
    pub panel: [f32; 4],
    pub engine: [f32; 4],
    pub seat: [f32; 4],
    pub page: [f32; 4],
    pub system: [f32; 4],
    pub tanks: [f32; 4],
    pub pulse: [f32; 4],
    pub aero: [f32; 4],
    pub climate: [f32; 4],
    pub optics: [f32; 4],
    pub atmosphere: [f32; 4],
    pub canopy_origin: [f32; 4],
    pub parallel_field: [f32; 4],
    pub leaf_center: [f32; 4],
}

#[test]
fn layout_218() {
    use std::mem::{size_of,offset_of};
    assert_eq!(size_of::<Uniforms>(),bound::SIZE);
    let mut bytes=[0;bound::SIZE];
    macro_rules! set {
        ($field:ident,$i:expr,$val:expr) => {{
            let pos=offset_of!(Uniforms,$field)+4*$i;
            bytes[pos..pos+4].copy_from_slice(&($val as f32).to_le_bytes());
            println!("{}[{}] = byte {}",stringify!($field),$i,pos);
        }};
    }
    set!(eye,0,2); set!(eye,1,3); set!(eye,2,6); set!(origin,3,8);
    set!(sun,1,9); set!(sun,3,10); set!(controls,3,11); set!(gear,3,99);
    set!(flap,3,12); set!(power,3,13); set!(seat,2,14); set!(seat,3,15);
    set!(pulse,0,16); set!(pulse,1,17); set!(optics,0,18); set!(canopy_origin,2,19);
    let key=bound::UploadKey {generation:22,storage:Storage{id:5,incarnation:1,revision:4},offset:0,slot:1};
    let p=Upload::capture(key,&bytes,&bytes).unwrap().decode(22).unwrap();
    assert_eq!([p.eye_len,p.origin_w,p.sun_y,p.sun_w,p.gear,p.flap_w,p.power_w,p.seat_z,
        p.seat_w,p.pulse[0],p.pulse[1],p.optics_x,p.canopy_origin_z],
        [7.,8.,9.,10.,11.,12.,13.,14.,15.,16.,17.,18.,19.]);
}

type Texture = DepthKey;
struct Scene { shadow:Texture, landing_depth:Option<Texture> }
impl Scene {
    fn jet_depth(&self, u: &Uniforms) -> &Texture {
        // The same predicate selects the caster and both receiver passes.
        // No sampling from a previous frame or from the other resolution.
        if u.sun[3] > 0. && u.sun[1] > 0. && u.sun[1] < 0.25 && u.controls[3] > 0.9
            && u.power[3] < 16. && u.flap[3] < 0.5 && u.canopy_origin[2] < 0.5
            && u.optics[0] >= 0.
        {
            return self.landing_depth.as_ref().unwrap_or(&self.shadow);
        }
        &self.shadow
    }
}
impl Uniforms { fn mirror_fields(&self)->Self { let y=self.origin[1]; let mut rev=*self;
        rev.eye[1] = -2. * y - self.eye[1];
        rev.origin[3] = 1.;
        rev
}}
