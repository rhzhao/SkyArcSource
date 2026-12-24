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

// CPU-only adaptation of glam and bytemuck for the frozen world code.
// Only exact part, paint.w, cut, glass_start, and index topology are asserted.
use std::ops::{Add, Mul, Neg, Range, Sub};
#[derive(Clone, Copy)]
pub(crate) struct Vec3 {
    x: f32,
    y: f32,
    z: f32,
}
const fn v(x: f32, y: f32, z: f32) -> Vec3 {
    Vec3 { x, y, z }
}
impl Vec3 {
    const X: Self = v(1., 0., 0.);
    const Y: Self = v(0., 1., 0.);
    const Z: Self = v(0., 0., 1.);
    const NEG_Z: Self = v(0., 0., -1.);
    fn new(x: f32, y: f32, z: f32) -> Self {
        v(x, y, z)
    }
    fn cross(self, r: Self) -> Self {
        v(
            self.y * r.z - self.z * r.y,
            self.z * r.x - self.x * r.z,
            self.x * r.y - self.y * r.x,
        )
    }
    fn normalize(self) -> Self {
        self * (self.x * self.x + self.y * self.y + self.z * self.z)
            .sqrt()
            .recip()
    }
    fn normalize_or_zero(self) -> Self {
        let n = self.normalize();
        if n.to_array().into_iter().all(f32::is_finite) {
            n
        } else {
            v(0., 0., 0.)
        }
    }
    fn lerp(self, b: Self, u: f32) -> Self {
        self + (b - self) * u
    }
    fn to_array(self) -> [f32; 3] {
        [self.x, self.y, self.z]
    }
}
impl Add for Vec3 {
    type Output = Self;
    fn add(self, b: Self) -> Self {
        v(self.x + b.x, self.y + b.y, self.z + b.z)
    }
}
impl Sub for Vec3 {
    type Output = Self;
    fn sub(self, b: Self) -> Self {
        v(self.x - b.x, self.y - b.y, self.z - b.z)
    }
}
impl Neg for Vec3 {
    type Output = Self;
    fn neg(self) -> Self {
        self * -1.
    }
}
impl Mul<f32> for Vec3 {
    type Output = Self;
    fn mul(self, b: f32) -> Self {
        v(self.x * b, self.y * b, self.z * b)
    }
}

struct Vertex {
    p: [f32; 3],
    n: [f32; 3],
    paint: [f32; 4],
    part: f32,
}
#[derive(Default)]
pub(crate) struct Mesh {
    vertices: Vec<Vertex>,
    indices: Vec<u32>,
    cut: u32,
    glass_start: u32,
}
mod bytemuck {
    use super::Vertex;
    pub fn pod_read_unaligned(bytes: &[u8]) -> Vertex {
        let f = |i: usize| f32::from_le_bytes(bytes[4 * i..4 * i + 4].try_into().unwrap());
        Vertex {
            p: [f(0), f(1), f(2)],
            n: [f(3), f(4), f(5)],
            paint: [f(6), f(7), f(8), f(9)],
            part: f(10),
        }
    }
}
fn load(name: &str) -> Mesh {
    let folder = std::path::PathBuf::from(std::env::var_os("F6_MESH").unwrap());
    decode(&std::fs::read(folder.join(format!("{name}.mesh"))).unwrap())
}
fn nozzle(mesh: &Mesh, indices: &[u32]) -> [usize; 3] {
    let mut counts = [0; 3];
    for tri in indices.chunks_exact(3) {
        let vertices = tri.iter().map(|&i| &mesh.vertices[i as usize]);
        if vertices.clone().all(|v| v.part == 9.) {
            counts[0] += 1;
            for (j, tag) in [(1, 9.), (2, 12.)] {
                if vertices.clone().all(|v| v.paint[3] == tag) {
                    counts[j] += 1;
                }
            }
        }
    }
    counts
}

#[test]
fn asset_switch() {
    use Aircraft::*;
    let mut facts = Vec::new();
    let mut plans = Vec::new();
    for (index, (model, lod, name)) in [
        (Arc07, Lod::Jet, "arc09"),
        (Arc49, Lod::Jet, "arc49"),
        (Quad, Lod::Quad, "Q4"),
        (Arc07, Lod::Mid, "arc09-lod1"),
        (Arc49, Lod::Mid, "arc49-lod1"),
    ]
    .into_iter()
    .enumerate()
    {
        let m = if model == Quad {
            quad::model()
        } else {
            load(name)
        };
        let mut f = frame(model, 1);
        f = f.with(
            320,
            if lod == Lod::Mid {
                37_f32.next_up()
            } else {
                37.
            },
        );
        f.body.lod = lod;
        f.body.slice.vertices.id = 100 + index as u64;
        f.body.slice.indices.id = 200 + index as u64;
        f.len = m.indices.len();
        f.glass_start = m.glass_start as usize;
        f.cut = m.cut as usize;
        f.body.index_count = if model == Quad { f.cut } else { f.glass_start };
        let raw: Vec<_> = m
            .vertices
            .iter()
            .map(|v| {
                assert!(v.p.iter().chain(&v.n).all(|v| v.is_finite()));
                (v.part, v.paint[3])
            })
            .collect();
        let class = certify(f.body, &m.indices, &raw).expect("full real draw range");
        assert!(f.body.index_count > 0 && f.body.index_count <= f.cut && f.cut <= f.len);
        println!(
            "{name} vertices={} indices={} cut={} certified={}",
            raw.len(),
            f.len,
            f.cut,
            f.body.index_count
        );
        if model == Quad {
            assert!(f.len > f.cut);
            assert!(m.indices[f.cut..].iter().all(|&i| raw[i as usize].0 == 21.));
            assert!(certify(
                RangeKey {
                    index_count: f.len,
                    ..f.body
                },
                &m.indices,
                &raw
            )
            .is_none());
        } else {
            let outfit = if model == Arc07 {
                outfit07()
            } else {
                load("arc49-outfit")
            };
            println!(
                "{name} triangles [part9, pure9, pure12] body={:?} gear={:?} outfit={:?}",
                nozzle(&m, &m.indices[..f.glass_start]),
                nozzle(&m, &m.indices[f.cut..]),
                nozzle(&outfit, &outfit.indices)
            );
        }
        // Keep the original immutable asset intact. Mutate only a local copy.
        let mut bad_idx = m.indices.clone();
        bad_idx[0] = raw.len() as u32;
        let mut replacement = f;
        replacement.body.slice.indices.revision += 1;
        assert!(certify(replacement.body, &bad_idx, &raw).is_none());
        assert!(issue(
            &verify_frame(Mode::On, &replacement).unwrap(),
            replacement.body,
            Some(class)
        )
        .is_none());
        let mut bad_v = raw.clone();
        bad_v[m.indices[0] as usize].1 = if model == Arc49 { 0. } else { 100. };
        replacement = f;
        replacement.body.slice.vertices.revision += 1;
        assert!(certify(replacement.body, &m.indices, &bad_v).is_none());
        assert!(issue(
            &verify_frame(Mode::On, &replacement).unwrap(),
            replacement.body,
            Some(class)
        )
        .is_none());
        facts.push(class);
        plans.push(f);
    }
    // Keep all submitted plans alive. Each frame has its own generation.
    let mut sequence = Vec::new();
    for (i, id) in [0, 1, 2, 0, 3, 4, 2, 3].into_iter().enumerate() {
        let geo = plans[id];
        let mut f = frame(geo.raster.model, 100 + i as u64);
        f = f.with(
            320,
            geo.globals.unwrap().decode(geo.generation).unwrap().eye_len,
        );
        f.body = RangeKey {
            key: f.raster,
            ..geo.body
        };
        f.glass_start = geo.glass_start;
        f.cut = geo.cut;
        f.len = geo.len;
        sequence.push((id, f));
    }
    let manifests: Vec<_> = sequence
        .iter()
        .map(|(_, f)| [paint_draw(PaintPass::Main, f.body, 23)])
        .collect();
    for ((_, f), manifest) in sequence.iter_mut().zip(&manifests) {
        if f.raster.model == Arc49 {
            let k = paint(f.generation);
            let mut audit = PaintAudit::new(Some(k), manifest);
            audit.record(paint_draw(PaintPass::Main, f.body, 23), Some(k));
            f.paint12 = audit.seal();
        }
    }
    let verified: Vec<_> = sequence
        .iter()
        .map(|(_, f)| verify_frame(Mode::On, f).unwrap())
        .collect();
    let mut previous = Vec::new();
    let mut previous_routes: Vec<Route> = Vec::new();
    for ((id, f), vf) in sequence.iter().zip(&verified) {
        let (draw, profile) = match f.raster.model {
            Arc07 => (Draw::Body, Profile::Arc07Skin),
            Arc49 => (Draw::Body, Profile::Arc49Skin),
            Quad => (Draw::QuadBody, Profile::QuadBody),
        };
        let token = issue(vf, f.body, Some(facts[*id])).unwrap();
        for saved in &previous_routes {
            assert_eq!(
                saved.lookup(vf, approval(Mode::On, f.generation), draw, f.body, f),
                Err(Replan)
            );
        }
        let saved = route(vf, draw, f.body, Some(token));
        assert_eq!(
            saved.lookup(vf, approval(Mode::On, f.generation), draw, f.body, f),
            Ok(Lookup::ProfileAir {
                uint_at_index_zero: profile as u32
            })
        );
        previous_routes.push(saved);
        for old in &previous {
            assert_eq!(resolved(vf, draw, f.body, Some(*old)), Choice::Original);
        }
        for (i, fact) in facts.iter().enumerate() {
            assert_eq!(issue(vf, f.body, Some(*fact)).is_some(), i == *id);
        }
        assert_eq!(
            resolved(vf, draw, f.body, Some(token)),
            Choice::Specialize(profile)
        );
        for excluded in [
            Draw::Shadow,
            Draw::Mirror,
            Draw::Gear,
            Draw::Cockpit,
            Draw::Rotor,
            Draw::Outfit,
        ] {
            assert_eq!(
                resolved(vf, excluded, f.body, Some(token)),
                Choice::Original
            );
        }
        println!(
            "generation {} {:?} {:?} {:?} rejected {} earlier permits and routes",
            f.generation,
            f.raster.model,
            f.body.lod,
            profile,
            previous.len()
        );
        previous.push(token);
    }
    assert_eq!(previous.len(), 8);
    // Additional policy matrix. These are independent routing inputs, not
    // evidence that all corresponding device passes are drawn.
    let mut cases = 0;
    for (period, w) in [
        ("day", 1.),
        ("dusk", 0.24),
        ("afterglow", 0.),
        ("night", 0.),
    ] {
        for (id, f) in &sequence {
            for (view, shock) in [("main", false), ("main", true), ("mirror", false)] {
                let mut s = frame(f.raster.model, 200 + cases as u64);
                s = s.with(
                    320,
                    f.globals.unwrap().decode(f.generation).unwrap().eye_len,
                );
                s.body = RangeKey {
                    key: s.raster,
                    ..f.body
                };
                s.glass_start = f.glass_start;
                s.cut = f.cut;
                s.len = f.len;
                s = s.with(364, w);
                let draw = if s.session_quad {
                    Draw::QuadBody
                } else {
                    Draw::Body
                };
                s = s.with(348, if view == "mirror" { 1. } else { 0. });
                s = s.with(640, if shock { 0.007_f32.next_up() } else { 0.007 });
                let pass = match (view, shock) {
                    ("mirror", _) => PaintPass::Mirror,
                    (_, true) => PaintPass::Shock,
                    _ => PaintPass::Main,
                };
                let planned = [paint_draw(pass, s.body, 17)];
                if s.raster.model == Arc49 {
                    let k = paint(s.generation);
                    let mut audit = PaintAudit::new(Some(k), &planned);
                    audit.record(paint_draw(pass, s.body, 17), Some(k));
                    s.paint12 = audit.seal();
                }
                let plan = verify_frame(Mode::On, &s).unwrap();
                let token = issue(&plan, s.body, Some(facts[*id])).unwrap();
                let expected = match (view, shock, s.raster.model) {
                    ("mirror", _, _) => Choice::Original,
                    (_, _, Quad) => Choice::Specialize(Profile::QuadBody),
                    (_, true, _) => Choice::Original,
                    (_, _, Arc07) => Choice::Specialize(Profile::Arc07Skin),
                    (_, _, Arc49) => Choice::Specialize(Profile::Arc49Skin),
                };
                let entry = if view == "mirror" {
                    "original proxy"
                } else if shock && !s.session_quad {
                    "skin_fs"
                } else {
                    "air_fs"
                };
                let role = if view == "mirror" { Draw::Mirror } else { draw };
                assert_eq!(resolved(&plan, role, s.body, Some(token)), expected);
                assert_eq!(s.raster.generation, s.generation);
                println!(
                    "matrix {period} {view} gen={} model={:?} entry={entry} route={expected:?}",
                    s.generation, s.raster.model
                );
                cases += 1;
            }
        }
    }
    assert_eq!(cases, 96);
}

pub fn decode(data: &[u8]) -> Mesh {
    decode_parts(data, 0..u32::MAX)
}
fn decode_parts(data: &[u8], parts: Range<u32>) -> Mesh {
    assert_eq!(&data[..8], b"ARC09M01");
    let u = |i| u32::from_le_bytes(data[i..i + 4].try_into().unwrap());
    let mut m = Mesh::default();
    let mut cursor = 12;
    for part in 0..u(8) {
        assert_eq!(u(cursor), part);
        if part == 2 {
            m.glass_start = m.indices.len() as u32;
        }
        if part == 3 {
            m.cut = m.indices.len() as u32;
        }
        let nv = u(cursor + 4) as usize;
        let ni = u(cursor + 8) as usize;
        cursor += 12;
        if !parts.contains(&part) {
            cursor += nv * 44 + ni * 4;
            continue;
        }
        let base = m.vertices.len() as u32;
        for _ in 0..nv {
            m.vertices
                .push(bytemuck::pod_read_unaligned(&data[cursor..cursor + 44]));
            cursor += 44;
        }
        for _ in 0..ni {
            let i = u(cursor);
            assert!((i as usize) < nv);
            m.indices.push(base + i);
            cursor += 4;
        }
    }
    assert_eq!(cursor, data.len());
    m
}

impl Mesh {
    pub(crate) fn face(&mut self, p: [Vec3; 4], col: [f32; 4], kind: f32) {
        let i = self.vertices.len() as u32;
        let n = (p[1] - p[0])
            .cross(p[2] - p[0])
            .normalize_or_zero()
            .to_array();
        self.vertices.extend(p.map(|v| Vertex {
            p: v.to_array(),
            n,
            paint: col,
            part: kind,
        }));
        self.indices.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
    }
    fn block(&mut self, p: Vec3, d: Vec3, c: [f32; 4], kind: f32) {
        let (x, y, z) = (Vec3::X * d.x * 0.5, Vec3::Y * d.y, Vec3::Z * d.z * 0.5);
        for (a, b) in [(x, z), (-z, x), (-x, -z), (z, -x)] {
            self.face(
                [p + a + b, p + a - b, p + a - b + y, p + a + b + y],
                c,
                kind,
            );
        }
        self.face(
            [p + y - x - z, p + y - x + z, p + y + x + z, p + y + x - z],
            c,
            kind,
        );
    }
}
fn outfit07() -> Mesh {
    let mut m = load("outfit");
    for side in [-1., 1.] {
        let lens = if side < 0. { [1., 0.004, 0.001, 11.] } else { [0.002, 1., 0.045, 11.] };
        let base = Vec3::new(side * 7.956, -0.192, 1.94);
        m.block(base, Vec3::new(0.242, 0.174, 0.52), lens, 0.);
        let x = Vec3::X * 0.121;
        let z = Vec3::Z * 0.26;
        m.face([base-x-z, base+x-z, base+x+z, base-x+z], lens, 0.);
        let skin = |x: f32, z: f32| {
            Vec3::new(side*x, 0.080-0.051*(x-4.5)-0.05*(z-1.7), z)
        };
        for i in 0..3 {
            let a = 4.45 + 0.94 * i as f32;
            let b = a + 0.83;
            let mut strip = [skin(a,1.654),skin(a,1.746),skin(b,1.746),skin(b,1.654)];
            if side<0. {strip.reverse();}
            m.face(strip, [0.29,0.79,0.88,10.], 0.);
        }
    }
    m
}

mod quad {
// Arc Q4. Local -Z is the nose. Sections are beveled and taper independently
// so that the battery, arm pivots and gimbal read from the chase camera.
use super::{Mesh, Vec3};
use super::v;
type Paint = [f32; 4];
const SHELL: Paint = [0.64, 0.68, 0.72, 0.];
const GREY: Paint = [0.40, 0.44, 0.48, 0.];
const RIM: Paint = [0.26, 0.29, 0.32, 1.];
const CARBON: Paint = [0.12, 0.14, 0.16, 0.];
const RUBBER: Paint = [0.062, 0.075, 0.087, 0.];
const GLASS: Paint = [0.04, 0.14, 0.23, 2.];
const GREEN: Paint = [0.01, 1., 0.37, 3.];
const RED: Paint = [1., 0.044, 0.01, 3.];
const AMBER: Paint = [1., 0.48, 0.07, 0.];
const BODY: f32 = 20.;
fn loft<const N: usize>(m: &mut Mesh, a: [Vec3; N], b: [Vec3; N], c: Paint, tag: f32) {
    for i in 0..N {
        let j = (i + 1) % N;
        m.face([a[i], a[j], b[j], b[i]], c, tag);
    }
    for ring in [a, b] {
        for i in (1..N - 1).step_by(2) {
            m.face([ring[0], ring[i], ring[i + 1], ring[i + 2]], c, tag);
        }
    }
}
fn strut(m: &mut Mesh, a: Vec3, b: Vec3, wa: f32, wb: f32, h: f32, c: Paint) {
    let d = (b - a).normalize();
    let x = if d.y.abs() > 0.9 {
        Vec3::X
    } else {
        d.cross(Vec3::Y).normalize()
    };
    let y = x.cross(d).normalize();
    let ring = |p, w: f32| {
        [
            (-0.7, 1.),
            (0.7, 1.),
            (1., 0.5),
            (1., -0.55),
            (0.7, -1.),
            (-0.7, -1.),
            (-1., -0.55),
            (-1., 0.5),
        ]
        .map(|(u, t)| p + x * (w * u) + y * (h * t))
    };
    loft(m, ring(a, wa), ring(b, wb), c, BODY);
}
fn drum(m: &mut Mesh, p: Vec3, axis: Vec3, r: f32, h: f32, c: Paint) {
    let u = Vec3::X * r;
    let w = axis.cross(u);
    let ring = |p| {
        std::array::from_fn::<_, 20, _>(|i| {
            let (s, t) = (i as f32 * std::f32::consts::TAU / 20.).sin_cos();
            p + u * s + w * t
        })
    };
    loft(m, ring(p), ring(p + axis * h), c, BODY);
}
pub(crate) fn model() -> Mesh {
    let mut mesh = Mesh::default();
    let m = &mut mesh;
    // Main two-piece magnesium hull and raised removable battery.
    strut(
        m,
        v(0., -0.045, -1.19),
        v(0., -0.05, 1.31),
        0.61,
        0.42,
        0.31,
        RIM,
    );
    strut(
        m,
        v(0., 0.16, -1.31),
        v(0., 0.19, -0.86),
        0.52,
        0.67,
        0.19,
        SHELL,
    );
    strut(
        m,
        v(0., 0.19, -0.86),
        v(0., 0.135, 1.34),
        0.67,
        0.43,
        0.19,
        SHELL,
    );
    strut(
        m,
        v(0., 0.325, -0.59),
        v(0., 0.288, 1.12),
        0.49,
        0.39,
        0.075,
        CARBON,
    );
    strut(
        m,
        v(0., 0.38, -0.56),
        v(0., 0.332, 1.09),
        0.47,
        0.37,
        0.119,
        GREY,
    );
    drum(m, v(0., 0.47, 0.38), Vec3::Y, 0.13, 0.022, CARBON);
    drum(m, v(0., 0.492, 0.38), Vec3::Y, 0.10, 0.012, GREY);
    for i in 0..4 {
        m.block(
            v((i as f32 - 1.5) * 0.092, 0.462, 0.68),
            v(0.064, 0.009, 0.042),
            GREEN,
            BODY,
        );
    }
    for i in -5..=5 {
        m.block(
            v(i as f32 * 0.042, -0.17, 1.317),
            v(0.024, 0.20, 0.026),
            RUBBER,
            BODY,
        );
    }
    m.block(v(0., 0.122, 1.35), v(0.32, 0.053, 0.022), GREEN, BODY);
    // Suspended camera, annular lens barrel and paired optical sensors.
    strut(
        m,
        v(0., -0.38, -1.35),
        v(0., -0.38, -0.79),
        0.303,
        0.26,
        0.255,
        CARBON,
    );
    for (z, r, c) in [
        (-1.35, 0.224, RIM),
        (-1.40, 0.19, RUBBER),
        (-1.45, 0.159, GLASS),
        (-1.5, 0.096, RUBBER),
        (-1.55, 0.073, GLASS),
    ] {
        drum(m, v(0., -0.38, z), Vec3::NEG_Z, r, 0.05, c);
    }
    for x in [-1., 1.] {
        strut(
            m,
            v(x * 0.37, -0.4, -1.02),
            v(x * 0.37, 0., -0.99),
            0.088,
            0.11,
            0.15,
            GREY,
        );
        for z in [-1., 1.] {
            let eye = v(x * 0.316, 0.105, z * 1.331);
            drum(m, eye, Vec3::Z * z, 0.104, 0.041, RUBBER);
            drum(
                m,
                eye + Vec3::Z * z * 0.041,
                Vec3::Z * z,
                0.065,
                0.013,
                GLASS,
            );
            let front = z < 0.;
            let root = v(
                0.49 * x,
                if front { 0.14 } else { -0.135 },
                if front { -0.87 } else { 0.62 },
            );
            let hub = v(x * 1.88, if front { 0.11 } else { 0.005 }, z * 1.52);
            let arm = |t| root.lerp(hub, t);
            drum(m, root - Vec3::Y * 0.146, Vec3::Y, 0.222, 0.292, RIM);
            drum(m, root + Vec3::Y * 0.146, Vec3::Y, 0.17, 0.044, GREY);
            strut(m, arm(0.06), arm(0.98), 0.172, 0.115, 0.106, SHELL);
            strut(m, arm(0.58), arm(0.64), 0.147, 0.144, 0.11, RIM);
            strut(m, arm(0.65), arm(0.69), 0.144, 0.141, 0.11, AMBER);
            let nav = if front { RED } else { GREEN };
            for (h, r, t, c) in [
                (-0.17, 0.185, 0.055, RIM),
                (-0.115, 0.201, 0.047, nav),
                (-0.068, 0.209, 0.182, GREY),
                (0.114, 0.192, 0.044, RUBBER),
                (0.158, 0.18, 0.11, RIM),
                (0.268, 0.145, 0.026, CARBON),
                (0.294, 0.083, 0.088, GREY),
            ] {
                drum(m, hub + Vec3::Y * h, Vec3::Y, r, t, c);
            }
            let leg = if front { hub } else { arm(0.16) };
            let foot = v(leg.x + x * 0.08, -0.80, leg.z + 0.092);
            strut(m, leg, foot, 0.084, 0.056, 0.08, GREY);
            strut(
                m,
                foot - Vec3::Z * 0.124,
                foot + Vec3::Z * 0.124,
                0.065,
                0.065,
                0.07,
                RUBBER,
            );
        }
    }
    // Keep spinning discs after the solid body. They have a separate
    // translucent pass and are excluded from the static reflection tree.
    m.cut = m.indices.len() as u32;
    for x in [-1., 1.] {
        for z in [-1., 1.] {
            let hub = v(x * 1.88, if z < 0. { 0.44 } else { 0.335 }, z * 1.52);
            let u = Vec3::X * 1.23;
            let w = Vec3::Z * 1.23;
            m.face(
                [hub - u - w, hub - u + w, hub + u + w, hub + u - w],
                CARBON,
                21.,
            );
        }
    }
    mesh
}

}
}
