//! SKY259_D02: far terrain under the sea, main image only.
//!
//! The 32 m survey drops a 1024 m tile only if all of it is below -9 m. Tiles
//! on a coast still submit their whole sea bed. With the eye above the waves,
//! a ray to a point below the lowest trough first meets the opaque sea mesh,
//! which is drawn later, passes `GreaterEqual` in reverse Z and overwrites it.
//!
//! The shorter lists are appended to the index buffer. Each is a subsequence
//! of its tile, in the original order. Vertices, the original indices and the
//! ranges in `Tile` stay as they are, so the mirror and streaming do not change.
//! Rays, shadows and contact read the height field, never this buffer.
//!
//! Any doubt selects the original range, per tile: low eye, runtime lens, tile
//! inside the streaming radius, tile past the wave grid or the fog cutoff.
//! The west backdrop reaches past the wave grid and is never shortened.
use super::{stream, Mesh, Tile};
use glam::Vec3;
use std::{borrow::Cow, cell::Cell, ops::Range};

/// Highest vertex of a removable triangle. The lowest trough is -2.68 m at the
/// strong-wave gain, `world::water` allows 3.5 m.
pub(super) const LEVEL: f32 = -4.;
/// The eye must clear the crests (3.34 m) by more than the near plane. At 8.6 m
/// the 0.55 m plane cannot clip the sea on rays up to 86 degrees off axis.
const MIN_EYE: f32 = 12.;
/// grid_axis(1.) = 65 + 850 + 35000, less a margin for rounding.
const REACH: f32 = 35_915. - 16.;
const HALF_TILE: f32 = 512.;
/// A separate range splits a merged draw. Leave tiles alone below 1/16.
const WORTH: usize = 16;

/// Everything that sets the position of a sea vertex. A tide, higher waves or
/// another grid changes this text and disables the filter.
const SEA: [&str; 8] = [
    "packet", "swell", "surface_swell", "swell_fade", "swell_depth", "ocean", "grid_axis", "sea_vs",
];
const SEA_HASH: u64 = 0xc964_319a_e4ab_a164;
/// Text of a top-level function, one-liners included.
fn function<'a>(scene: &'a str, name: &str) -> Option<&'a str> {
    let key = format!("fn {name}(");
    let mut found = scene.match_indices(&key).map(|(at, _)| &scene[at..]);
    let text = found.next()?;
    if found.next().is_some() {
        return None;
    }
    let line = text.lines().next()?;
    if line.ends_with('}') {
        return Some(line);
    }
    Some(&text[..text.find("\n}")? + 2])
}
fn fingerprint(scene: &str) -> Option<u64> {
    let mut hash = 0xcbf2_9ce4_8422_2325u64;
    for name in SEA {
        for b in function(scene, name)?.bytes() {
            hash = (hash ^ u64::from(b)).wrapping_mul(0x100_0000_01b3);
        }
    }
    Some(hash)
}
fn contract(scene: &str) -> bool {
    fingerprint(scene) == Some(SEA_HASH)
        // No cut-out and no depth output. Blending is fixed in gpu.rs.
        && scene.matches("@fragment fn sea_fs(s:Surface)->@location(0) vec4f{").count() == 1
        && function(scene, "sea_fs").is_some_and(|f| !f.contains("discard"))
}

/// Added lists. All keep the triangle order of the tile.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Form {
    /// Coastal tiles without their sea bed. The candidate.
    Cut,
    /// The same picture from one unbroken second list of every tile. No split
    /// draws, about 44 MiB more index data.
    All,
    /// Control: the same tiles read whole copies. Costs the split, saves nothing.
    Same,
    /// Control: as `Same`, with each sea-bed triangle collapsed to one vertex.
    /// `Same` against `Flat` is the cost of the hidden triangles alone.
    Flat,
    /// Deliberate error: also removes dry coast up to 30 m.
    Bad,
}
impl Form {
    fn parse(mode: &str) -> Option<Self> {
        Some(match mode {
            "1" | "cut" => Self::Cut,
            "all" => Self::All,
            "same" => Self::Same,
            "flat" => Self::Flat,
            "bad" => Self::Bad,
            _ => return None,
        })
    }
}

#[derive(Clone, Copy, Default)]
struct Tally {
    frames: u64,
    filtered: u64,
    tiles: u64,
    triangles: u64,
    draws: u64,
    /// Listed tiles that kept the original: streaming radius, grid, fog.
    kept: [u64; 3],
}

pub(super) struct SeaCut {
    /// Highest vertex of what this form removes. The paint reads it.
    pub(super) level: f32,
    /// Same order as `Mesh::tiles`. `None` draws the original range.
    ranges: Box<[Option<Range<u32>>]>,
    tally: Cell<Tally>,
}
impl SeaCut {
    /// `SKY259_D02` = 1 | all | same | flat | bad. Read once per renderer.
    pub(super) fn from_env(m: &mut Mesh, scene: fn() -> Cow<'static, str>) -> Option<Self> {
        let mode = std::env::var_os("SKY259_D02")?;
        if !cfg!(target_os = "macos") {
            return None;
        }
        let Some(form) = mode.to_str().and_then(Form::parse) else {
            eprintln!("SKY259_D02 off: unknown mode {mode:?}");
            return None;
        };
        if !contract(&scene()) {
            eprintln!("SKY259_D02 off: the sea shader changed, original indices");
            return None;
        }
        let before = m.indices.len();
        let cut = Self::build(m, form)?;
        let (mut tiles, mut empty, mut removed) = (0, 0, 0);
        for (t, r) in m.tiles.iter().zip(cut.ranges.iter()) {
            let Some(r) = r else { continue };
            tiles += 1;
            empty += usize::from(r.is_empty());
            removed += (t.far.len() - r.len()) / 3;
        }
        eprintln!(
            "SKY259_D02 {form:?}: {tiles} of {} far tiles redirected ({empty} empty), {removed} triangles removable, {} index bytes added",
            m.tiles.len(),
            (m.indices.len() - before) * 4,
        );
        Some(cut)
    }

    /// Built from the mesh that is uploaded next, once per renderer. New
    /// terrain means a new renderer and a new list. `None` changes nothing.
    fn build(m: &mut Mesh, form: Form) -> Option<Self> {
        let level = if form == Form::Bad { 30. } else { LEVEL };
        let before = m.indices.len();
        let mut ranges = Vec::with_capacity(m.tiles.len());
        for k in 0..m.tiles.len() {
            let far = m.tiles[k].far.start as usize..m.tiles[k].far.end as usize;
            // The bounds that View::range() relies on hold for this survey, not
            // for any mesh. Check them here, so a new layout keeps the original.
            let (center, radius) = (m.tiles[k].center, m.tiles[k].radius);
            let start = m.indices.len();
            let mut removed = 0;
            let mut fits = far.len() % 3 == 0;
            for i in far.clone().step_by(3) {
                if !fits {
                    break;
                }
                let face = [m.indices[i], m.indices[i + 1], m.indices[i + 2]];
                let p = face.map(|v| Vec3::from(m.vertices[v as usize].p));
                // A NaN height compares false and stays.
                if !p.iter().all(|p| p.y < level) {
                    m.indices.extend(face);
                    continue;
                }
                removed += 3;
                fits = p.iter().all(|&p| {
                    let d = (p - center).abs();
                    d.x.max(d.z) <= HALF_TILE && d.length() <= radius
                });
                match form {
                    Form::Same => m.indices.extend(face),
                    Form::Flat => m.indices.extend([face[0]; 3]),
                    _ => {}
                }
            }
            let worth = removed > 0 && removed * WORTH >= far.len();
            if fits && (worth || form == Form::All) {
                ranges.push(Some(start as u32..m.indices.len() as u32));
            } else {
                m.indices.truncate(start);
                ranges.push(None);
            }
        }
        if u32::try_from(m.indices.len()).is_err() {
            m.indices.truncate(before);
            return None;
        }
        Some(Self { level, ranges: ranges.into(), tally: Default::default() })
    }

    /// `eye` and `focus` are world positions. `None` draws every original range.
    pub(super) fn view(&self, eye: Vec3, focus: Vec3, cutoff: f32, tracked: bool) -> Option<View<'_>> {
        let mut tally = self.tally.get();
        tally.frames += 1;
        let safe = !tracked && eye.is_finite() && focus.is_finite() && eye.y >= MIN_EYE;
        tally.filtered += u64::from(safe);
        self.tally.set(tally);
        safe.then_some(View { cut: self, eye, focus, cutoff })
    }
}
impl Drop for SeaCut {
    fn drop(&mut self) {
        let t = self.tally.get();
        eprintln!(
            "SKY259_D02 frames={} filtered={} tiles={} triangles={} draws={} original: near={} grid={} fog={}",
            t.frames, t.filtered, t.tiles, t.triangles, t.draws, t.kept[0], t.kept[1], t.kept[2]
        );
    }
}

pub(super) struct View<'a> {
    cut: &'a SeaCut,
    eye: Vec3,
    focus: Vec3,
    cutoff: f32,
}
impl View<'_> {
    /// `Err` names the first guard that keeps the original, as in `Tally`.
    fn guard(&self, t: &Tile) -> Result<(), usize> {
        let d = (t.center - self.eye).abs();
        // Written so that a NaN fails and keeps the original.
        if !((t.center - self.focus).length_squared() >= stream::DETAIL * stream::DETAIL) {
            Err(0)
        } else if !(d.x.max(d.z) + HALF_TILE <= REACH) {
            Err(1)
        // Sea patches stop at the cutoff, land tiles one radius later.
        } else if !(d.length() + t.radius <= self.cutoff) {
            Err(2)
        } else {
            Ok(())
        }
    }
    /// Whether this frame reads the added list of tile `k`.
    pub(super) fn cuts(&self, k: usize, t: &Tile) -> bool {
        matches!(self.cut.ranges.get(k), Some(Some(_))) && self.guard(t).is_ok()
    }
    fn range(&self, k: usize, t: &Tile) -> Range<u32> {
        let Some(Some(short)) = self.cut.ranges.get(k) else {
            return t.far.clone();
        };
        let mut tally = self.cut.tally.get();
        let guard = self.guard(t);
        match guard {
            Ok(()) => {
                tally.tiles += 1;
                tally.triangles += ((t.far.len() - short.len()) / 3) as u64;
            }
            Err(why) => tally.kept[why] += 1,
        }
        self.cut.tally.set(tally);
        if guard.is_ok() { short.clone() } else { t.far.clone() }
    }
}

/// `gpu::runs` with a choice of range per accepted tile. Same tile order.
pub(super) fn runs<'a>(
    view: Option<&View>,
    tiles: &'a [Tile],
    mut accept: impl FnMut(&'a Tile) -> bool,
    mut draw: impl FnMut(Range<u32>),
) {
    let Some(view) = view else {
        return super::runs(tiles, accept, draw);
    };
    let mut count = 0;
    let mut draw = |r| {
        count += 1;
        draw(r)
    };
    let mut range = 0..0;
    for (k, t) in tiles.iter().enumerate() {
        if !accept(t) {
            continue;
        }
        let ix = view.range(k, t);
        if ix.is_empty() {
            continue;
        }
        if range.end == ix.start {
            range.end = ix.end;
        } else {
            if !range.is_empty() {
                draw(range);
            }
            range = ix;
        }
    }
    if !range.is_empty() {
        draw(range);
    }
    let mut tally = view.cut.tally.get();
    tally.draws += count;
    view.cut.tally.set(tally);
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::{self, Vertex};

    /// Tiles of two triangles, 8 km apart, inside the bounds of a real tile.
    fn mesh(faces: &[[f32; 3]]) -> Mesh {
        let mut m = Mesh::default();
        for (n, f) in faces.iter().enumerate() {
            let x = 8_000. * (n / 2 + 1) as f32;
            for (&y, (dx, dz)) in f.iter().zip([(-500., -500.), (500., -500.), (0., 500.)]) {
                m.indices.push(m.vertices.len() as u32);
                m.vertices.push(Vertex { p: [x + dx, y, dz], n: [0., 1., 0.], paint: [0.; 4], part: 0. });
            }
        }
        for id in 0..faces.len() / 2 {
            m.tiles.push(Tile {
                id,
                center: Vec3::new(8_000. * (id + 1) as f32, 0., 0.),
                radius: 800.,
                reach: f32::INFINITY,
                far: id as u32 * 6..id as u32 * 6 + 6,
            });
        }
        m
    }
    const WET: [f32; 3] = [-9., -30., -4.01];
    const DRY: [f32; 3] = [2., 5., 9.];
    const SHORE: [f32; 3] = [-9., -30., -3.99];
    const HIGH: Vec3 = Vec3::new(0., 100., 0.);

    fn draws(cut: &SeaCut, m: &Mesh, eye: Vec3, cutoff: f32, tracked: bool) -> Vec<Range<u32>> {
        let mut out = vec![];
        let view = cut.view(eye, eye, cutoff, tracked);
        runs(view.as_ref(), &m.tiles, |_| true, |r| out.push(r));
        out
    }

    #[test]
    fn only_whole_wet_triangles_go_and_the_original_prefix_stays() {
        let faces = [DRY, DRY, WET, SHORE, WET, WET, [f32::NAN, -9., -9.], WET];
        let mut m = mesh(&faces);
        let old = m.indices.clone();
        let cut = SeaCut::build(&mut m, Form::Cut).unwrap();
        assert_eq!(m.indices[..old.len()], old[..]);
        assert_eq!(m.indices[old.len()..], [9, 10, 11, 18, 19, 20]);
        assert_eq!(*cut.ranges, [None, Some(24..27), Some(27..27), Some(27..30)]);
        // Tile 0 is dry. Nothing is left of tile 2, so 1 and 3 merge across it.
        assert_eq!(draws(&cut, &m, HIGH, f32::INFINITY, false), [0..6, 24..30]);
        assert_eq!(cut.tally.get().draws, 2);
        assert_eq!(cut.tally.get().triangles, 4);
    }

    #[test]
    fn controls_and_the_unbroken_list_have_the_expected_shape() {
        let faces = [DRY, DRY, WET, SHORE, DRY, DRY, WET, DRY];
        let shape = |form| {
            let mut m = mesh(&faces);
            let cut = SeaCut::build(&mut m, form).unwrap();
            assert_eq!(m.indices[..24], (0..24).collect::<Vec<u32>>()[..]);
            let d = draws(&cut, &m, HIGH, f32::INFINITY, false);
            let ix: Vec<u32> = d.iter().flat_map(|r| &m.indices[r.start as usize..r.end as usize]).copied().collect();
            (d, ix)
        };
        let (cut, few) = shape(Form::Cut);
        let (same, whole) = shape(Form::Same);
        let (flat, collapsed) = shape(Form::Flat);
        let (all, unbroken) = shape(Form::All);
        // Same submissions in both controls, same number as the candidate.
        assert_eq!(same, flat);
        assert_eq!((cut.len(), same.len(), all.len()), (4, 4, 1));
        assert_eq!(whole, (0..24).collect::<Vec<u32>>());
        assert_eq!(few, unbroken);
        // Without its zero-area triangles the collapsed list is the candidate.
        let solid: Vec<u32> = collapsed.chunks_exact(3).filter(|f| f[0] != f[1]).flatten().copied().collect();
        assert_eq!(solid, few);
        assert_ne!(shape(Form::Bad).1, few);
    }

    #[test]
    fn every_doubt_restores_the_original_range() {
        for form in [Form::Cut, Form::All, Form::Same, Form::Flat] {
            let mut m = mesh(&[DRY, WET, DRY, WET]);
            let cut = SeaCut::build(&mut m, form).unwrap();
            for (eye, cutoff, tracked) in [
                (Vec3::Y * 11.9, f32::INFINITY, false),
                (Vec3::Y * -20., f32::INFINITY, false),
                (Vec3::new(0., f32::NAN, 0.), f32::INFINITY, false),
                (HIGH, f32::INFINITY, true),
                (HIGH, 5000., false),
                (HIGH, f32::NAN, false),
                (Vec3::new(-30_000., 100., 0.), f32::INFINITY, false),
            ] {
                assert_eq!(draws(&cut, &m, eye, cutoff, tracked), [0..12], "{form:?} {eye} {cutoff} {tracked}");
            }
        }
        let mut m = mesh(&[DRY, WET, DRY, WET]);
        let cut = SeaCut::build(&mut m, Form::Cut).unwrap();
        assert_eq!(draws(&cut, &m, HIGH, f32::INFINITY, false), [12..18]);
        // Per tile: the first is inside the streaming radius, then the last
        // is behind the fog.
        assert_eq!(draws(&cut, &m, Vec3::new(7_000., 100., 0.), f32::INFINITY, false), [0..6, 15..18]);
        assert_eq!(draws(&cut, &m, HIGH, 12_000., false), [12..15, 6..12]);
        let view = cut.view(HIGH, HIGH, 12_000., false).unwrap();
        assert_eq!([0, 1].map(|k| view.cuts(k, &m.tiles[k])), [true, false]);
        // Wet triangles outside the assumed bounds keep the tile.
        for (axis, by) in [(0, 600.), (2, -1100.), (1, -900.)] {
            let mut m = mesh(&[DRY, WET]);
            m.vertices[4].p[axis] += by;
            let cut = SeaCut::build(&mut m, Form::Cut).unwrap();
            assert_eq!((*cut.ranges).first(), Some(&None), "{axis}");
            assert_eq!(m.indices.len(), 6);
        }
    }

    #[test]
    fn inactive_filter_is_the_original_merge() {
        let m = mesh(&[DRY, WET, DRY, WET, WET, WET]);
        for skip in 0..4 {
            let (mut a, mut b) = (vec![], vec![]);
            super::super::runs(&m.tiles, |t| t.id != skip, |r| a.push(r));
            runs(None, &m.tiles, |t| t.id != skip, |r| b.push(r));
            assert_eq!(a, b);
        }
        for mode in ["", "0", "off", "CUT", "true"] {
            assert_eq!(Form::parse(mode), None);
        }
        assert_eq!(Form::parse("1"), Some(Form::Cut));
    }

    #[test]
    fn a_changed_sea_disables_the_filter() {
        let scene = super::super::SCENE;
        assert!(contract(scene), "{:x?}", fingerprint(scene));
        for (old, new) in [
            ("-g.origin.y,xz.y);", "+g.tide-g.origin.y,xz.y);"),
            ("(1.,1.38,period", "(1.,2.38,period"),
            ("35000.));}", "9000.));}"),
            (",1.,smoothstep(-.8,7.,depth));", ",3.,smoothstep(-.8,7.,depth));"),
            ("fn swell_fade(dist:f32)->f32{return 1.-", "fn swell_fade(dist:f32)->f32{return 9.-"),
            ("@fragment fn sea_fs(s:Surface)->@location(0) vec4f{", "@fragment fn sea_fs(s:Surface)->@location(0) vec4f{\n if s.p.y<0. {discard;}"),
        ] {
            assert!(scene.contains(old), "{old}");
            assert!(!contract(&scene.replace(old, new)), "{new}");
        }
    }

    /// The parts of the proof that live in gpu.rs: an opaque sea, reverse Z,
    /// drawn in the same pass after the far terrain without a condition.
    #[test]
    fn the_sea_pass_is_opaque_and_follows_the_terrain() {
        let gpu = include_str!("../gpu.rs");
        assert!(gpu.contains("pipe(\"sea_vs\", \"sea_fs\", &[], false),"));
        assert!(gpu.contains("depth_write_enabled: shade || (!alpha && vs != \"sky_vs\"),"));
        assert!(gpu.contains("w::CompareFunction::GreaterEqual"));
        let land = gpu.find("        d02::runs(\n            sea_view.as_ref(),").unwrap();
        let sea = gpu.find("\n        p.set_pipeline(&self.sea_pipe);").unwrap();
        let draw = gpu.find("\n        for range in sea {").unwrap();
        assert!(land < sea && sea < draw);
        assert!(!gpu[land..draw].contains("begin_render_pass"));
    }

    #[test]
    fn real_survey_keeps_every_triangle_that_reaches_the_waves() {
        let (mut m, _) = world::terrain_for(world::lighting::Bake::Night);
        let old = m.indices.clone();
        let cut = SeaCut::build(&mut m, Form::Cut).unwrap();
        assert_eq!(m.indices[..old.len()], old[..]);
        assert_eq!(cut.ranges.len(), m.tiles.len());
        let (mut removed, mut highest) = (0, f32::MIN);
        for (t, r) in m.tiles.iter().zip(cut.ranges.iter()) {
            let tile = &old[t.far.start as usize..t.far.end as usize];
            let wet = |f: &[u32]| f.iter().all(|&i| m.vertices[i as usize].p[1] < LEVEL);
            let Some(r) = r else {
                let n = tile.chunks_exact(3).filter(|f| wet(f)).count();
                assert!(n * 3 * WORTH < tile.len(), "tile {} left the assumed bounds", t.id);
                continue;
            };
            let mut kept = m.indices[r.start as usize..r.end as usize].chunks_exact(3);
            for face in tile.chunks_exact(3) {
                if wet(face) {
                    removed += 1;
                    highest = face.iter().map(|&i| m.vertices[i as usize].p[1]).fold(highest, f32::max);
                } else {
                    assert_eq!(kept.next(), Some(face), "tile {}", t.id);
                }
            }
            assert!(kept.next().is_none(), "tile {}", t.id);
        }
        assert!(removed > 100_000 && highest < LEVEL, "{removed} {highest}");
        eprintln!("removed {removed}, highest {highest} m, added {} index bytes", (m.indices.len() - old.len()) * 4);
    }
}
