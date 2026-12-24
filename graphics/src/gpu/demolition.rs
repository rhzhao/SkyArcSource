//! Takes fallen buildings out of the city, and puts them back.
//!
//! Everything that shows a building reads one of three buffers: the index buffer of
//! its district page (view, sun map, planar mirror), the reflection grid (glass and
//! water rays, ray-traced sun, street lamps) and the rooftop lamps. sync() edits the
//! first two in place through the queue, so the next submission sees all of them
//! change together and frames in flight keep what they were recorded with.
//!
//! A ward replaces its building as soon as collapse > 0. WallMarks::rubble() draws
//! what is left. Damage alone keeps the original walls and only adds scorch marks.
use super::{Geometry, Gpu};
use crate::world::{reflection::Placed, survey::MirrorFlags, Mesh, Tile};
use sky_battle::{Snapshot, Ward};
use sky_world::battle::{buildings, damage::destructible, Building};
use std::{
    cell::RefCell,
    collections::{BTreeMap, BTreeSet},
};
use wgpu as w;

/// Far below the map. Lamp pools and billboards fade out long before.
const AWAY: f32 = -1e6;
/// Material of a box whose building is gone: plain wall by day and night, no glazing and
/// no lit rooms. Negative like the market screens (-14, -23), but street_contact() still
/// has to pave the lot around this one value. The shaders compare it exactly.
const RUIN: f32 = -9.;
const DUST: [f32; 3] = [0.24, 0.21, 0.17];

/// A run of consecutive triangles in one page, with the indices to restore.
struct Cut {
    page: usize,
    first: usize,
    indices: Vec<u32>,
}
/// Everything in the city buffers that belongs to one building.
#[derive(Default)]
struct Lot {
    cuts: Vec<Cut>,
    shells: Vec<Placed<[[f32; 4]; 3]>>,
    lamps: Vec<Placed<[f32; 4]>>,
    beacons: Vec<Placed<[f32; 4]>>,
}
/// Height of what still stands where a building was, in world metres.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Stump {
    base: f32,
    roof: f32, // of the main mass, where the crown starts
    crown: f32,
    rest: f32, // the crown once everything has come down
}
type Gone = BTreeMap<u32, Stump>;

enum Target {
    Page(usize),
    Grid,
}
struct Edit {
    target: Target,
    first: usize, // in 32-bit words
    words: Vec<u32>,
}

#[derive(Default)]
struct State {
    wards: Vec<Ward>,
    gone: Gone,
    unlit: BTreeSet<u32>,
    rubble: Option<Geometry>,
}
#[derive(Default)]
pub(super) struct City {
    lots: Vec<Lot>, // by building ID
    pages: usize,
    marks: super::wild_fx::WallMarks, // walls that carry the soot of light damage
    now: RefCell<State>,
}

impl City {
    fn lot(&mut self, id: u32) -> &mut Lot {
        let id = id as usize;
        if self.lots.len() <= id {
            self.lots.resize_with(id + 1, Lot::default);
        }
        &mut self.lots[id]
    }

    /// Register the next district page, in the order the pages are drawn. `ids` holds
    /// one building per triangle of the final index order, 0 for none.
    pub(super) fn page(&mut self, page: &Mesh, ids: &[u32]) {
        assert_eq!(ids.len() * 3, page.indices.len());
        let at = self.pages;
        self.pages += 1;
        for (i, (tri, &id)) in page.indices.chunks_exact(3).zip(ids).enumerate() {
            if id == 0 {
                continue;
            }
            let cuts = &mut self.lot(id).cuts;
            match cuts.last_mut() {
                Some(c) if c.page == at && c.first + c.indices.len() == 3 * i => {
                    c.indices.extend_from_slice(tri);
                }
                _ => cuts.push(Cut {
                    page: at,
                    first: 3 * i,
                    indices: tri.to_vec(),
                }),
            }
        }
        self.marks.page(page, ids);
    }

    /// Call after the last page, while `city` still holds its boxes, lamps and lights.
    #[cfg(not(feature = "survey143"))]
    pub(super) fn seal(&mut self, city: &Mesh, owners: crate::world::kovik::CityOwners) {
        let sites = city.reflection_sites();
        assert_eq!(owners.shells.len(), sites.shells.len());
        assert_eq!(owners.lamps.len(), sites.lamps.len());
        assert_eq!(
            owners.lights.len(),
            city.lights.len(),
            "seal() must come before city.lights is taken"
        );
        for (id, shell) in owners.shells.into_iter().zip(sites.shells) {
            if id != 0 {
                self.lot(id).shells.push(shell);
            }
        }
        for (id, lamp) in owners.lamps.into_iter().zip(sites.lamps) {
            if id != 0 {
                self.lot(id).lamps.push(lamp);
            }
        }
        for (i, (id, &record)) in owners.lights.into_iter().zip(&city.lights).enumerate() {
            if id != 0 {
                let at = vec![i as u32];
                self.lot(id).beacons.push(Placed { record, at });
            }
        }
        for cut in self.lots.iter_mut().flat_map(|lot| &mut lot.cuts) {
            cut.indices.shrink_to_fit();
        }
    }

    /// Bring the buffers in line with the snapshot, before any pass is submitted.
    /// Without a snapshot the whole city stands. Returns whether anything changed since
    /// the last call, which invalidates the sun map, and the rubble to draw after
    /// `places` in every pass. places[0] is the base map, the pages follow it.
    pub(super) fn sync(
        &self,
        gpu: &Gpu,
        places: &[Geometry],
        blocks: &w::Buffer,
        snapshot: Option<&Snapshot>,
    ) -> (bool, Option<Geometry>) {
        let wards = known(snapshot.map_or(&[][..], |s| &s.wards[..]));
        let mut now = self.now.borrow_mut();
        if same(&now.wards, &wards) {
            return (false, now.rubble.as_ref().map(share));
        }
        let gone = fallen(&wards);
        for edit in self.edits(&now.gone, &gone) {
            let buffer = match edit.target {
                Target::Page(i) => {
                    let page = &places[i + 1];
                    assert_eq!(page.index_format, w::IndexFormat::Uint32);
                    &page.i
                }
                Target::Grid => blocks,
            };
            let bytes = bytemuck::cast_slice(&edit.words);
            gpu.queue.write_buffer(buffer, 4 * edit.first as u64, bytes);
        }
        now.gone = gone;
        now.rubble = None;
        if !wards.is_empty() {
            let mesh = self.marks.rubble(&wards);
            if !mesh.indices.is_empty() {
                // Every pass draws a page through its scenery ranges.
                assert!(
                    !mesh.scenery.is_empty(),
                    "rubble without scenery is never drawn"
                );
                now.rubble = Some(Geometry::upload(&gpu.device, mesh));
            }
        }
        now.wards = wards;
        (true, now.rubble.as_ref().map(share))
    }

    /// Switch the rooftop lamps of the buildings hidden by the last sync(). `beacons`
    /// is Mesh::lights in its original order and needs COPY_DST.
    pub(super) fn beacons(&self, gpu: &Gpu, beacons: &w::Buffer) {
        let mut now = self.now.borrow_mut();
        let unlit: BTreeSet<u32> = now.gone.keys().copied().collect();
        for (at, record) in self.lamp_edits(&now.unlit, &unlit) {
            let bytes = bytemuck::cast_slice(&record);
            gpu.queue.write_buffer(beacons, 16 * u64::from(at), bytes);
        }
        now.unlit = unlit;
    }

    fn lamp_edits(&self, old: &BTreeSet<u32>, new: &BTreeSet<u32>) -> Vec<(u32, [f32; 4])> {
        let mut out = vec![];
        for id in old.symmetric_difference(new) {
            for lamp in self.lots.get(*id as usize).iter().flat_map(|l| &l.beacons) {
                let [x, _, z, phase] = lamp.record;
                let record = if new.contains(id) {
                    [x, AWAY, z, phase]
                } else {
                    lamp.record
                };
                out.extend(lamp.at.iter().map(|&at| (at, record)));
            }
        }
        out
    }

    fn edits(&self, old: &Gone, new: &Gone) -> Vec<Edit> {
        let mut out = vec![];
        let ids: BTreeSet<u32> = old.keys().chain(new.keys()).copied().collect();
        for id in ids {
            let (was, is) = (old.get(&id), new.get(&id));
            let Some(lot) = self.lots.get(id as usize) else {
                continue;
            };
            if was.is_some() != is.is_some() {
                for cut in &lot.cuts {
                    out.push(Edit {
                        target: Target::Page(cut.page),
                        first: cut.first,
                        // Three equal corners cover no pixel.
                        words: match is {
                            Some(_) => vec![0; cut.indices.len()],
                            None => cut.indices.clone(),
                        },
                    });
                }
                for lamp in &lot.lamps {
                    // Beyond the 34 m reach of a lamp, sideways as well.
                    let record = is.map_or(lamp.record, |_| [AWAY, 0., AWAY, 0.]);
                    write(&mut out, &lamp.at, &[record]);
                }
            }
            if was != is {
                for shell in &lot.shells {
                    let record = is.map_or(shell.record, |s| lowered(shell.record, *s));
                    write(&mut out, &shell.at, &record);
                }
            }
        }
        out
    }
}

fn write(out: &mut Vec<Edit>, at: &[u32], record: &[[f32; 4]]) {
    out.extend(at.iter().map(|&at| Edit {
        target: Target::Grid,
        first: 4 * at as usize,
        words: record.iter().flatten().map(|v| v.to_bits()).collect(),
    }));
}

/// Wards that show, of buildings that exist. rubble() skips broken numbers as well, so
/// nothing is hidden that it would not replace.
fn known(wards: &[Ward]) -> Vec<Ward> {
    wards
        .iter()
        .filter(|w| w.damage.is_finite() && w.collapse.is_finite())
        .filter(|w| w.damage > 0. || w.collapse > 0.)
        .filter(|w| buildings().binary_search_by_key(&w.id, |b| b.id).is_ok())
        .copied()
        .collect()
}
fn same(a: &[Ward], b: &[Ward]) -> bool {
    let key = |w: &Ward| (w.id, w.damage.to_bits(), w.collapse.to_bits(), w.seed);
    a.iter().map(key).eq(b.iter().map(key))
}
fn fallen(wards: &[Ward]) -> Gone {
    wards
        .iter()
        .filter(|w| w.collapse > 0.)
        .filter_map(|w| Some((w.id, stump(destructible(w.id)?, w.collapse))))
        .collect()
}

/// The outline of battle/rubble.rs as one height. Full until the frame gives way, then
/// the fall of an average roof plate, then half of its heap as a mean over the plot.
fn stump(b: &Building, collapse: f32) -> Stump {
    let height = 2. * b.half.y;
    let base = b.center.y - b.half.y;
    let rest = base + 0.5 * (0.16 * height).clamp(0.5, 13.);
    let fall = ((collapse - 0.48) / 0.38).clamp(0., 1.);
    let roof = base + height;
    let crown = rest + (roof - rest) * (1. - fall * fall);
    Stump {
        base,
        roof,
        crown,
        rest,
    }
}

/// Bring a ray box down to the stump. The top follows the crown. The bottom goes to the
/// ground in step with it, since upper storeys and some whole buildings have boxes that
/// start well above the plot. Both edges move without a jump. What stood above the main
/// roof is not part of the rubble and goes at once, as it does in the view. The box never
/// grows upwards or sideways, so the cells that list it and their height bounds stay valid.
fn lowered(record: [[f32; 4]; 3], stump: Stump) -> [[f32; 4]; 3] {
    let [mut center, mut half, mut tint] = record;
    // The pieces drawn instead of the building have no lit windows from the start.
    tint[3] = RUIN;
    let (low, high) = (center[1] - half[1], center[1] + half[1]);
    let top = high.min(stump.crown);
    if top < high {
        let whole = high.min(stump.roof);
        let share = ((whole - top) / (whole - stump.rest)).clamp(0., 1.);
        let bottom = low + (stump.base - low).min(0.) * share;
        center[1] = 0.5 * (top + bottom);
        half[1] = 0.5 * (top - bottom);
        for (c, dust) in tint.iter_mut().zip(DUST) {
            *c += 0.6 * share * (dust - *c);
        }
    }
    [center, half, tint]
}

/// A second handle on the same buffers. The caller chains it to its own pages.
fn share(g: &Geometry) -> Geometry {
    let tiles = |tiles: &[Tile]| -> Vec<Tile> {
        tiles
            .iter()
            .map(|t| Tile {
                center: t.center,
                radius: t.radius,
                reach: t.reach,
                id: t.id,
                far: t.far.clone(),
            })
            .collect()
    };
    Geometry {
        facade: g.facade,
        above_water: MirrorFlags {
            tiles: g.above_water.tiles.clone(),
            scenery: g.above_water.scenery.clone(),
        },
        stems: g.stems.clone(),
        v: g.v.clone(),
        i: g.i.clone(),
        index_format: g.index_format,
        len: g.len,
        cut: g.cut,
        glass_start: g.glass_start,
        casters: g.casters.clone(),
        tiles: tiles(&g.tiles),
        scenery: tiles(&g.scenery),
    }
}

#[cfg(all(test, not(feature = "survey143")))]
mod tests {
    use super::*;
    use crate::world::{self, lighting::Bake};
    use glam::Vec3;

    const FACTORY: u32 = 29;
    const LAKESIDE: u32 = 74;

    fn find(id: u32) -> &'static Building {
        destructible(id).unwrap()
    }
    fn ward(id: u32, collapse: f32) -> Ward {
        Ward {
            id,
            damage: 1.,
            collapse,
            seed: 4,
        }
    }
    fn apply(edits: Vec<Edit>, pages: &mut [Vec<u32>], grid: &mut [[f32; 4]]) {
        for e in edits {
            let words: &mut [u32] = match e.target {
                Target::Page(i) => &mut pages[i],
                Target::Grid => bytemuck::cast_slice_mut(grid),
            };
            words[e.first..e.first + e.words.len()].copy_from_slice(&e.words);
        }
    }
    /// Same box test as city_query(), over the cells the ray passes.
    fn nearest(grid: &[[f32; 4]], from: Vec3, to: Vec3) -> Option<Vec3> {
        let ray = (to - from).normalize();
        let mut best = from.distance(to);
        let mut found = None;
        let steps = (best / 2.) as usize;
        let mut cells: Vec<usize> = (0..=steps)
            .map(|i| from + ray * 2. * i as f32)
            .map(|p| ((p.x + 24576.) / 64.) as usize + 768 * ((p.z + 24576.) / 64.) as usize)
            .collect();
        cells.dedup();
        for cell in cells {
            let h = grid[cell];
            assert!(h[0] as usize + 3 * h[1] as usize <= grid.len());
            for j in 0..h[1] as usize {
                let at = h[0] as usize + 3 * j;
                let (b, e) = (grid[at], grid[at + 1]);
                let local =
                    |v: Vec3| Vec3::new(v.x * b[3] + v.z * e[3], v.y, v.z * b[3] - v.x * e[3]);
                let o = local(from - Vec3::new(b[0], b[1], b[2]));
                let r = local(ray);
                let (mut near, mut far) = (f32::MIN, f32::MAX);
                for k in 0..3 {
                    let d = if r[k].abs() < 1e-6 {
                        1e-6f32.copysign(r[k])
                    } else {
                        r[k]
                    };
                    let (u, v) = ((-e[k] - o[k]) / d, (e[k] - o[k]) / d);
                    near = near.max(u.min(v));
                    far = far.min(u.max(v));
                }
                if near > 0.58 && near < best && near <= far {
                    best = near;
                    found = Some(from + ray * near);
                }
            }
        }
        found
    }

    #[test]
    fn samples_leave_every_buffer_and_come_back_bit_for_bit() {
        let mut mesh = world::map_settlements(true, Bake::Sun(true), Some(127));
        let mut city = City::default();
        let (mut whole, mut names) = (vec![], vec![]);
        let owners = world::kovik::battle_districts(&mut mesh, |page, ids| {
            city.page(&page, &ids);
            whole.push(page.indices);
            names.push(ids);
        });
        city.seal(&mesh, owners);
        let bare = mesh.reflection_grid();
        for shell in city.lots.iter().flat_map(|l| &l.shells) {
            for &at in &shell.at {
                assert_eq!(bare[at as usize..at as usize + 3], shell.record);
            }
        }
        // The stored indices are those of the pages, for every building.
        for cut in city.lots.iter().flat_map(|l| &l.cuts) {
            let at = cut.first..cut.first + cut.indices.len();
            assert_eq!(whole[cut.page][at], cut.indices);
        }
        let count = |id: u32| {
            let lot = &city.lots[id as usize];
            let corners: usize = lot.cuts.iter().map(|c| c.indices.len()).sum();
            (
                corners / 3,
                lot.shells.len(),
                lot.lamps.len(),
                lot.beacons.len(),
            )
        };
        assert_eq!(count(FACTORY), (5270, 1, 0, 0));
        assert_eq!(count(LAKESIDE), (45800, 2, 0, 1));

        let (mut pages, mut grid) = (whole.clone(), bare.clone());
        let mut gone = Gone::new();
        let mut step = |wards: &[Ward], pages: &mut [Vec<u32>], grid: &mut [[f32; 4]]| {
            let next = fallen(&known(wards));
            apply(city.edits(&gone, &next), pages, grid);
            gone = next;
        };
        // Level rays through the upper half of each box, from outside the plot.
        let through = |grid: &[[f32; 4]], id: u32, y: f32| {
            let b = find(id);
            let side = Vec3::new(b.axis.x, 0., b.axis.y) * (b.half.x + 6.);
            let at = Vec3::new(b.center.x, y, b.center.z);
            nearest(grid, at + side, at - side)
        };
        for (id, y) in [(FACTORY, 28.), (LAKESIDE, 60.)] {
            assert!(through(&grid, id, y).is_some(), "{id} has no box at {y}");
        }

        // Scorched only: nothing moves.
        step(
            &[ward(FACTORY, 0.), ward(LAKESIDE, 0.)],
            &mut pages,
            &mut grid,
        );
        assert!(pages == whole && grid == bare);

        // Breached: the mesh is replaced, the volume still stands.
        step(
            &[ward(FACTORY, 0.02), ward(LAKESIDE, 0.3)],
            &mut pages,
            &mut grid,
        );
        for (page, (old, ids)) in pages.iter().zip(whole.iter().zip(&names)) {
            for (i, &id) in ids.iter().enumerate() {
                let tri = 3 * i..3 * i + 3;
                if id == FACTORY || id == LAKESIDE {
                    assert_eq!(page[tri], [0; 3]);
                } else {
                    assert_eq!(page[tri.clone()], old[tri]);
                }
            }
        }
        for (id, y) in [(FACTORY, 28.), (LAKESIDE, 60.)] {
            assert!(through(&grid, id, y).is_some(), "{id} fell early");
        }
        // Same volume, but no lit rooms or glazing in reflections.
        let boxes = |id: u32| city.lots[id as usize].shells.iter();
        let marked = |grid: &[[f32; 4]], id: u32| {
            boxes(id)
                .flat_map(|s| &s.at)
                .all(|&at| grid[at as usize + 2][3] == RUIN)
        };
        assert!(marked(&grid, FACTORY) && marked(&grid, LAKESIDE));
        for shell in boxes(FACTORY).chain(boxes(LAKESIDE)) {
            let at = shell.at[0] as usize;
            assert_eq!(grid[at..at + 2], shell.record[..2]);
        }

        // Ruins: open air above, a low mound on the ground, the same cells.
        step(
            &[ward(FACTORY, 1.), ward(LAKESIDE, 1.)],
            &mut pages,
            &mut grid,
        );
        for (id, y) in [(FACTORY, 28.), (LAKESIDE, 60.)] {
            assert_eq!(through(&grid, id, y), None, "{id} still blocks rays");
            let b = find(id);
            let low = b.center.y - b.half.y + 1.;
            assert!(through(&grid, id, low).is_some(), "{id} left no mound");
            assert!(marked(&grid, id), "{id} may show windows");
        }
        assert_eq!(grid.len(), bare.len());
        assert!(grid[..768 * 768] == bare[..768 * 768], "headers moved");

        // One restored alone, then the other by a restart without wards.
        step(&[ward(LAKESIDE, 1.)], &mut pages, &mut grid);
        assert!(through(&grid, FACTORY, 28.).is_some());
        assert_eq!(through(&grid, LAKESIDE, 60.), None);
        for shell in boxes(FACTORY) {
            assert!(shell.record[2][3] > 0.);
            assert_eq!(grid[shell.at[0] as usize + 2], shell.record[2]);
        }
        step(&[], &mut pages, &mut grid);
        assert!(pages == whole, "indices were not restored");
        assert!(grid == bare, "grid was not restored");

        // The real boxes come down without a jump. That of 29 hangs 11.5 m above its
        // plot, the upper one of 74 starts 30 m up.
        let edges = |r: [[f32; 4]; 3]| (r[0][1] - r[1][1], r[0][1] + r[1][1]);
        let (low, high) = edges(boxes(FACTORY).next().unwrap().record);
        assert!((low - 22.44).abs() < 0.02 && (high - 33.34).abs() < 0.02);
        for id in [FACTORY, LAKESIDE] {
            let b = find(id);
            let base = b.center.y - b.half.y;
            for shell in boxes(id) {
                let whole = edges(shell.record);
                let mut last = whole;
                for i in 1..=1000 {
                    let r = lowered(shell.record, stump(b, i as f32 / 1000.));
                    let next = edges(r);
                    let jump = (next.0 - last.0).abs().max((next.1 - last.1).abs());
                    assert!(jump < 0.35, "{id} at {i}: {last:?} to {next:?}");
                    assert!(next.0 <= last.0 + 1e-3 && next.1 <= last.1 + 1e-3);
                    assert!(next.1 - next.0 > 0.2 && next.1 <= whole.1);
                    let flat = |r: [[f32; 4]; 3]| [r[0][0], r[0][2], r[1][0], r[1][2]];
                    assert_eq!(flat(r), flat(shell.record));
                    last = next;
                }
                assert!((last.0 - base).abs() < 0.01 && last.1 < base + 6.6);
            }
        }

        // Every box that may fall keeps some height and stays below its old top. Nothing
        // but a spire moves before the frame gives way.
        for (id, lot) in city.lots.iter().enumerate() {
            let Some(b) = destructible(id as u32) else {
                continue;
            };
            for shell in &lot.shells {
                let whole = edges(shell.record);
                let held = edges(lowered(shell.record, stump(b, 0.3)));
                let roof = b.center.y + b.half.y;
                assert!((held.0 - whole.0).abs() < 0.01, "{id}");
                assert!((held.1 - whole.1.min(roof)).abs() < 0.01, "{id}");
                for i in 1..=50 {
                    let (low, top) = edges(lowered(shell.record, stump(b, i as f32 / 50.)));
                    assert!(top - low > 0.2 && top <= whole.1 && low <= whole.0 + 0.01);
                }
            }
        }

        // The lamp on the roof of 74.
        let (lit, dark) = (BTreeSet::new(), BTreeSet::from([FACTORY, LAKESIDE]));
        let off = city.lamp_edits(&lit, &dark);
        assert_eq!(off.len(), 1);
        assert_eq!(off[0].1[1], AWAY);
        let on = city.lamp_edits(&dark, &lit);
        assert_eq!(on[0].1, mesh.lights[on[0].0 as usize]);
        assert!(city.lamp_edits(&dark, &dark).is_empty());
    }

    #[test]
    fn stumps_follow_the_rubble_down() {
        for b in buildings().iter().filter(|b| b.id <= 1571).step_by(40) {
            let (base, roof) = (b.center.y - b.half.y, b.center.y + b.half.y);
            assert!((stump(b, 0.32).crown - roof).abs() < 0.01);
            let mut last = f32::MAX;
            for i in 1..=100 {
                let s = stump(b, i as f32 / 100.);
                assert!(s.crown <= last && s.crown > base, "{}", b.id);
                last = s.crown;
            }
            let peak = sky_world::battle::rubble::blocks(b, 1., 4)
                .iter()
                .map(|k| k.center.y + k.half.max_element())
                .fold(f32::MIN, f32::max);
            assert!(last < peak, "{}: mound {last} above the ruin {peak}", b.id);
        }
    }

    #[test]
    fn only_registered_buildings_that_may_fall_are_hidden() {
        let odd = [
            ward(0, 1.),
            ward(58, 1.),   // pulled down before the game starts
            ward(1573, 1.), // landmark, scorch marks only
            ward(FACTORY, f32::NAN),
            ward(FACTORY, f32::INFINITY),
            ward(LAKESIDE, 0.5),
        ];
        let shown = known(&odd);
        let ids: Vec<u32> = shown.iter().map(|w| w.id).collect();
        assert_eq!(ids, [1573, LAKESIDE]);
        assert_eq!(fallen(&shown).into_keys().collect::<Vec<_>>(), [LAKESIDE]);
        assert!(same(&shown, &shown.clone()));
        for change in [
            Ward {
                seed: 5,
                ..shown[1]
            },
            Ward {
                damage: 0.6,
                ..shown[1]
            },
            Ward {
                collapse: 0.51,
                ..shown[1]
            },
        ] {
            assert!(!same(&shown, &[shown[0], change]));
        }
        assert!(known(&[Ward {
            id: FACTORY,
            ..Default::default()
        }])
        .is_empty());
    }

    #[test]
    fn upper_boxes_drop_to_the_ground_and_never_grow() {
        let b = find(LAKESIDE);
        let base = b.center.y - b.half.y;
        let tower = [
            [b.center.x, base + 45., b.center.z, 1.],
            [9., 15., 9., 0.],
            [0.4, 0.2, 0.1, 3.],
        ];
        let [c, e, t] = lowered(tower, stump(b, 0.3));
        assert_eq!([c, e], tower[..2]);
        assert_eq!(t, [0.4, 0.2, 0.1, RUIN]);
        let mut last = f32::MAX;
        for i in 33..=100 {
            let [c, e, t] = lowered(tower, stump(b, i as f32 / 100.));
            assert!(c[1] + e[1] <= last && e[1] > 0.);
            assert_eq!((e[0], e[2]), (9., 9.));
            assert_eq!(t[3], RUIN);
            last = c[1] + e[1];
        }
        let [c, e, _] = lowered(tower, stump(b, 1.));
        assert!((c[1] - e[1] - base).abs() < 0.01 && last < base + 6.6);
        // One that starts below the plot keeps its foot and must not turn inside out.
        let deep = [[0., base + 4., 0., 1.], [9., 6., 9., 0.], [0.; 4]];
        let [c, e, _] = lowered(deep, stump(b, 1.));
        assert!((c[1] - e[1] - (base - 2.)).abs() < 0.01 && c[1] + e[1] < base + 6.6);
        // One lower than the ruin only loses its windows.
        let flat = [[0., base - 1., 0., 1.], [9., 0.8, 9., 0.], [0.; 4]];
        assert_eq!(lowered(flat, stump(b, 1.))[..2], flat[..2]);
    }

    /// The real sync() and beacons() on small buffers, read back from the GPU.
    #[test]
    #[ignore = "Requires a desktop GPU."]
    fn queue_writes_reach_every_buffer_and_are_undone() {
        use crate::gpu::array;
        use w::BufferUsages as Usage;
        let gpu = pollster::block_on(Gpu::open(None, [64, 64]));
        let d = &gpu.device;
        let read = |buffer: &w::Buffer| -> Vec<u32> {
            let copy = d.create_buffer(&w::BufferDescriptor {
                label: None,
                size: buffer.size(),
                usage: Usage::MAP_READ | Usage::COPY_DST,
                mapped_at_creation: false,
            });
            let mut encoder = d.create_command_encoder(&Default::default());
            encoder.copy_buffer_to_buffer(buffer, 0, &copy, 0, buffer.size());
            gpu.queue.submit(Some(encoder.finish()));
            copy.slice(..).map_async(w::MapMode::Read, |r| r.unwrap());
            let _ = d.poll(w::Maintain::Wait);
            let words = bytemuck::cast_slice(&copy.slice(..).get_mapped_range()).to_vec();
            words
        };
        let b = find(LAKESIDE);
        let mesh = || {
            let mut m = Mesh::default();
            for x in [0., 30., 60.] {
                let p = b.center + Vec3::X * x;
                m.face(
                    [p, p + Vec3::X, p + Vec3::new(1., 1., 0.), p + Vec3::Y],
                    [0.3, 0.3, 0.3, 0.],
                    3.5,
                );
            }
            m.sector(0, None, 0.);
            m
        };
        let mut city = City::default();
        city.page(&mesh(), &[0, 0, LAKESIDE, LAKESIDE, 0, 0]);
        let shell = [
            [b.center.x, b.center.y, b.center.z, 1.],
            [9., b.half.y, 9., 0.],
            [0.4, 0.2, 0.1, 3.],
        ];
        let lamp = [1., 2., 3., 4.];
        let lot = city.lot(LAKESIDE);
        lot.shells.push(Placed {
            record: shell,
            at: vec![1, 5],
        });
        lot.lamps.push(Placed {
            record: lamp,
            at: vec![9],
        });
        lot.beacons.push(Placed {
            record: lamp,
            at: vec![1],
        });
        let mut grid = vec![[7f32; 4]; 11];
        grid[1..4].copy_from_slice(&shell);
        grid[5..8].copy_from_slice(&shell);
        grid[9] = lamp;
        let store = Usage::COPY_DST | Usage::COPY_SRC;
        let blocks = array(d, "grid", &grid, Usage::STORAGE | store);
        let beacons = array(
            d,
            "lamps",
            &[[7f32; 4], lamp, [7.; 4]],
            Usage::VERTEX | store,
        );
        let mut page = Geometry::district(d, mesh());
        page.i = array(d, "page", &mesh().indices, Usage::INDEX | store);
        page.index_format = w::IndexFormat::Uint32;
        let places = [Geometry::upload(d, mesh()), page];

        let state = || [read(&places[1].i), read(&blocks), read(&beacons)];
        let sync = |collapse: Option<f32>| {
            let snapshot = collapse.map(|c| Snapshot {
                wards: vec![ward(LAKESIDE, c)],
                ..Default::default()
            });
            let (dirty, rubble) = city.sync(&gpu, &places, &blocks, snapshot.as_ref());
            city.beacons(&gpu, &beacons);
            (dirty, rubble.map_or(0, |g| g.len))
        };
        let before = state();
        assert_eq!(sync(None), (false, 0));
        assert!(state() == before);
        let (dirty, len) = sync(Some(1.));
        assert!(dirty && len > 0);
        assert_eq!(sync(Some(1.)), (false, len));
        let [indices, words, lights] = state();
        assert_eq!(indices[..6], before[0][..6]);
        assert_eq!(indices[6..12], [0; 6]);
        assert_eq!(indices[12..], before[0][12..]);
        let mut want = grid.clone();
        let low = lowered(shell, stump(b, 1.));
        want[1..4].copy_from_slice(&low);
        want[5..8].copy_from_slice(&low);
        want[9] = [AWAY, 0., AWAY, 0.];
        assert_eq!(bytemuck::cast_slice::<u32, f32>(&words), want.concat());
        assert_eq!(f32::from_bits(lights[5]), AWAY);
        assert!(lights[..4] == before[2][..4] && lights[8..] == before[2][8..]);
        assert!(sync(Some(0.6)).0);
        assert_eq!(sync(None), (true, 0));
        assert!(state() == before, "the city was not restored");
    }
}
