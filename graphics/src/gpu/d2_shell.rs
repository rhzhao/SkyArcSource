//! Complete proven atomic structures across Dev distance, weather and tile
//! boundaries. The city, shadow atlas and ray grids retain their own inputs.
//! Only missing raster triangles are added, in source order, per view.
use super::mixsets;
use crate::world::{Mesh, Tile};
use glam::Vec3;
use std::ops::Range;

const BOX: [[u32; 3]; 12] = [
    [0, 1, 2],
    [1, 3, 2],
    [4, 5, 6],
    [5, 7, 6],
    [4, 6, 2],
    [6, 0, 2],
    [7, 5, 1],
    [5, 3, 1],
    [6, 7, 0],
    [7, 1, 0],
    [2, 3, 4],
    [3, 5, 4],
];
type Part = (usize, u32); // tile, original index offset
#[derive(Clone, Copy)]
struct Tri {
    ids: [u32; 3],
    at: Part,
}
struct Shell {
    bounds: Tile,
    parts: Vec<Part>,
}
struct Cap {
    top: [Vec3; 4],
    parts: [Part; 2],
    owner: Option<usize>,
    ambiguous: bool,
}

fn exact(list: &[Tri], ids: [u32; 3]) -> Option<Part> {
    let pos = list.partition_point(|t| t.ids < ids);
    let t = list.get(pos)?;
    (t.ids == ids && list.get(pos + 1).is_none_or(|other| other.ids != ids)).then_some(t.at)
}
fn xyz(m: &Mesh, start: u32, count: usize) -> Option<&[crate::world::Vertex]> {
    let vv = m.vertices.get(start as usize..start as usize + count)?;
    vv.iter()
        .all(|v| v.part == 3.5 && v.paint[3].is_finite() && Vec3::from(v.p).is_finite())
        .then_some(vv)
}
fn volume(points: impl Iterator<Item = Vec3>) -> Option<Tile> {
    let (mut lo, mut hi) = (Vec3::splat(f32::MAX), Vec3::splat(f32::MIN));
    for p in points {
        lo = lo.min(p);
        hi = hi.max(p);
    }
    let center = (lo + hi) * 0.5;
    let radius = (hi - lo).length() * 0.5 + 0.05;
    (center.is_finite() && radius.is_finite()).then_some(Tile {
        center,
        radius,
        id: 0,
        far: 0..0,
        reach: f32::INFINITY,
    })
}
// Require both area and perpendicular width. A long, thin veneer may pass
// the area test by itself. The sign check rejects folded footprints.
fn footprint(p: [Vec3; 4], small: bool) -> bool {
    let (area, width) = if small { (1., 0.75) } else { (3., 1.5) };
    let mut sign = 0.;
    (0..4).all(|i| {
        let a = (p[(i + 1) % 4] - p[i]) * Vec3::new(1., 0., 1.);
        let b = (p[(i + 3) % 4] - p[i]) * Vec3::new(1., 0., 1.);
        let cross = a.cross(b).y;
        if i == 0 {
            sign = cross.signum();
        }
        cross.is_finite()
            && sign * cross >= area
            && cross * cross >= width * width * a.length_squared().max(b.length_squared())
    })
}
impl Cap {
    fn read(m: &Mesh, tri: &[Tri], b: u32) -> Option<Self> {
        let v = xyz(m, b, 4)?;
        if v.iter().any(|v| v.paint[3] != 6.) {
            return None;
        }
        let top = [2, 3, 1, 0].map(|j| Vec3::from(v[j].p));
        if !footprint(top, false) {
            return None;
        }
        let parts = [
            exact(tri, [b, b + 1, b + 2])?,
            exact(tri, [b + 1, b + 3, b + 2])?,
        ];
        Some(Self {
            top,
            parts,
            owner: None,
            ambiguous: false,
        })
    }
    fn register(caps: &mut [Self], p: [Vec3; 4], idx: usize) {
        let Some(u) = (p[1] - p[0]).try_normalize() else {
            return;
        };
        let Some(v) = (p[3] - p[0]).try_normalize() else {
            return;
        };
        let center = p.iter().sum::<Vec3>() * 0.25;
        let mut first: Option<usize> = None;
        for j in 0..caps.len() {
            let q = caps[j].top;
            let delta = q.iter().sum::<Vec3>() * 0.25 - center;
            if delta.x.abs() > 0.01 || delta.z.abs() > 0.01 {
                continue;
            }
            // The fitted cap may have a slight pitch, a different first
            // corner or reversed winding. Insist on all four real corners.
            let rise = if delta.y.abs() < 0.01 { 0. } else { 0.21 };
            if (delta.y - rise).abs() > 0.01 {
                continue;
            }
            if ![(0.44, 0.33), (0.33, 0.44)].iter().any(|&(a, b)| {
                let (x, z) = (u * a, v * b);
                let offset = [-x - z, x - z, x + z, -x + z];
                let expected: [Vec3; 4] =
                    std::array::from_fn(|i| p[i] + offset[i] + Vec3::Y * rise);
                [1, 3].iter().any(|stride| {
                    (0..4).any(|r| {
                        (0..4).all(|i| {
                            q[(i * stride + r) % 4].distance_squared(expected[i]) < 0.01 * 0.01
                        })
                    })
                })
            }) {
                continue;
            }
            if let Some(k) = first {
                caps[k].ambiguous = true;
                caps[j].ambiguous = true;
            }
            first = Some(j);
            if caps[j].owner.replace(idx).is_some() {
                caps[j].ambiguous = true;
            }
        }
    }
}
// The fused packet emits podium, middle storey, seam and upper
// storey consecutively. Never connect neighboring lots by proximity alone.
struct Storey {
    start: u32,
    k: i32,
    top: Vec3,
    floor: Vec3,
    axis: Vec3,
    primary: bool,
    shell: Shell,
}
impl Storey {
    fn supports(&self, next: &Self) -> bool {
        let d = next.floor - self.top;
        next.start.checked_sub(self.start) == Some(8)
            && matches!((self.k, next.k), (7, 1..=5) | (1..=5, 0..=5) | (0, 1..=5))
            && d.x.abs() < 0.02
            && d.z.abs() < 0.02
            && (-0.24..=0.025).contains(&d.y)
            && self.axis.dot(next.axis).abs() > 0.999
    }
}
fn join(storeys: Vec<Storey>) -> Vec<Shell> {
    let mut out = Vec::new();
    let mut it = storeys.into_iter().peekable();
    while let Some(mut s) = it.next() {
        let mut already = s.primary;
        while it.peek().is_some_and(|n| s.supports(n)) {
            let mut n = it.next().unwrap();
            already |= n.primary;
            n.shell.parts.extend(s.shell.parts);
            s = n;
        }
        if already {
            out.push(s.shell);
        }
    }
    out
}
fn fused(m: &Mesh, tri: &[Tri], roofs: bool, small: bool) -> Vec<Shell> {
    let mut out = Vec::new();
    let mut caps = Vec::new();
    let starts = || {
        tri.iter().filter_map(|t| {
            let b = t.ids[0];
            (b <= u32::MAX - 7 && t.ids == [b, b + 1, b + 2]).then_some(b)
        })
    };
    if roofs {
        caps.extend(starts().filter_map(|b| Cap::read(m, tri, b)));
    }
    for b in starts() {
        let Some(vv) = xyz(m, b, 8) else {
            continue;
        };
        let k = vv[0].paint[3];
        if vv.iter().any(|v| v.paint[3] != k) {
            continue;
        }
        let p: [Vec3; 4] = std::array::from_fn(|j| Vec3::from(vv[2 * j].p));
        let height = |j: usize| p[j].y - vv[2 * j + 1].p[1];
        let minimum = match k as i32 {
            0 => 0.2,
            7 => 0.5,
            _ => 2.,
        };
        if !(0..4).all(|j| {
            let a = p[j];
            let b = Vec3::from(vv[2 * j + 1].p);
            a.x == b.x && a.z == b.z && height(j) >= minimum && (k != 0. || height(j) <= 1.)
        }) || !footprint(p, small)
        {
            continue;
        }
        // Additional attachment triangles between the sorted faces are
        // permitted. Each requested oriented face must still be unique.
        let Some(parts) = BOX
            .iter()
            .map(|f| exact(tri, f.map(|i| b + i)))
            .collect::<Option<Vec<_>>>()
        else {
            continue;
        };
        let Some(bounds) = volume(vv.iter().map(|v| Vec3::from(v.p))) else {
            continue;
        };
        if roofs && (1.0..=5.0).contains(&k) {
            Cap::register(&mut caps, p, out.len());
        }
        let axis = ((p[1] - p[0]) * Vec3::new(1., 0., 1.)).normalize();
        let top = p.iter().sum::<Vec3>() * 0.25;
        out.push(Storey {
            start: b,
            k: k as i32,
            top,
            floor: top - Vec3::Y * (0..4).map(height).sum::<f32>() * 0.25,
            axis,
            primary: k != 0. && (0..4).all(|j| height(j) >= 2.),
            shell: Shell { bounds, parts },
        });
    }
    for cap in caps {
        if let Some(index) = cap.owner.filter(|_| !cap.ambiguous) {
            let shell = &mut out[index].shell;
            shell.parts.extend(cap.parts);
        }
    }
    join(out)
}
// KOVIK005: each quad uses four unshared vertices and two triangles.
// Recognize four full upright walls and a coincident top quad. This also
// works across tile boundaries, but never guesses across independent pages.
fn districts(m: &Mesh, tri: &[Tri], small: bool) -> Vec<Shell> {
    let mut out = Vec::new();
    for t in tri {
        let b = t.ids[0];
        if b > u32::MAX - 19 || t.ids != [b, b + 1, b + 2] {
            continue;
        }
        let Some(v) = xyz(m, b, 20) else { continue };
        let k = v[0].paint[3];
        if !matches!(k, 33. | 40.)
            || v[..16].iter().any(|a| a.paint[3] != k)
            || v[16..].iter().any(|a| a.paint[3] != 0.)
        {
            continue;
        }
        let q = |i: usize| Vec3::from(v[i].p);
        let p = [1, 5, 9, 13].map(q);
        if !footprint(p, small)
            || !(0..4).all(|i| {
                let a = q(4 * i);
                let c = p[i];
                a.x == c.x
                    && a.z == c.z
                    && c.y - a.y >= 2.
                    && q(4 * i + 2) == p[(i + 1) % 4]
                    && q(4 * i + 3) == q(((i + 1) % 4) * 4)
            })
            || !(0..4).any(|r| (0..4).all(|i| q(16 + i) == p[(r + 4 - i) % 4]))
        {
            continue;
        }
        let Some(parts) = (0..5)
            .flat_map(|i| {
                let a = b + 4 * i;
                [[a, a + 1, a + 2], [a, a + 2, a + 3]]
            })
            .map(|ids| exact(tri, ids))
            .collect::<Option<Vec<_>>>()
        else {
            continue;
        };
        if let Some(bounds) = volume(v.iter().map(|v| Vec3::from(v.p))) {
            out.push(Shell { bounds, parts });
        }
    }
    out
}

#[derive(PartialEq)]
struct Stamp {
    center: Vec3,
    radius: f32,
    reach: f32,
    far: Range<u32>,
    id: usize,
}
impl From<&Tile> for Stamp {
    fn from(t: &Tile) -> Self {
        Self {
            center: t.center,
            radius: t.radius,
            reach: t.reach,
            far: t.far.clone(),
            id: t.id,
        }
    }
}
struct Tail {
    base: u32,
    slots: Vec<(u32, usize)>,
}
pub(super) struct Guard {
    shells: Vec<Shell>,
    stamps: Box<[Stamp]>,
    page: usize,
    casters: Range<u32>,
    len: u32,
    tail: Option<Tail>,
    #[cfg(all(test, target_os = "macos"))]
    trace: bool,
}
#[derive(Debug, PartialEq)]
pub(super) struct Command {
    pub(super) dry: bool,
    pub(super) pure: bool,
    pub(super) ix: Range<u32>,
}
fn append(out: &mut Vec<Command>, next: Command) {
    if let Some(last) = out
        .last_mut()
        .filter(|q| q.pure == next.pure && q.dry == next.dry && q.ix.end == next.ix.start)
    {
        last.ix.end = next.ix.end;
    } else {
        out.push(next);
    }
}
impl Guard {
    pub(super) fn prepare(m: &mut Mesh, district: bool) -> Option<Self> {
        if !cfg!(all(target_os = "macos", not(feature = "survey143"))) {
            return None;
        }
        let (roofs, small) = match std::env::var("SKY261_D2").as_deref() {
            Ok("1") => (false, false),
            Ok("roof") => (true, false),
            Ok("small") => (false, true),
            _ => return None,
        };
        #[cfg(all(test, target_os = "macos"))]
        if matches!(
            std::env::var("SKY261_A").as_deref(),
            Ok("full" | "glass" | "frame" | "skin")
        ) {
            return None;
        }
        // Avoid sorting the very large set of unrelated k0 details.
        let mut seam = Vec::new();
        if !district {
            seam.resize(m.vertices.len(), false);
            for (j, v) in m.vertices.iter().enumerate() {
                if v.part == 3.5 && (1.0..=5.0).contains(&v.paint[3]) {
                    seam[j.saturating_sub(8)..(j + 9).min(m.vertices.len())].fill(true);
                }
            }
        }
        let mut tri = Vec::new();
        let mut end = m.casters.start;
        for (id, t) in m.scenery.iter().enumerate() {
            let r = &t.far;
            if !m.casters.contains(&r.start) {
                continue;
            }
            if r.start != end || r.end > m.casters.end || r.is_empty() || r.len() % 3 != 0 {
                return None;
            }
            end = r.end;
            let ix = m.indices.get(r.start as usize..r.end as usize)?;
            for (j, item) in ix.chunks_exact(3).enumerate() {
                let v = m.vertices.get(item[0] as usize)?;
                let k = v.paint[3];
                if v.part != 3.5
                    || k.fract() != 0.
                    || !(if district {
                        matches!(k, 0. | 33. | 40.)
                    } else {
                        matches!(k as i32,1..=7|38..=45) || (k == 0. && seam[item[0] as usize])
                    })
                {
                    continue;
                }
                // In these packets small trim vastly outnumbers buildings.
                // Reject non-wall/non-roof quads before sorting their indices.
                if district {
                    let a = Vec3::from(v.p);
                    let c = Vec3::from(m.vertices.get(item[2] as usize)?.p);
                    let h = m.vertices.get(item[1] as usize)?.p[1];
                    if (k == 0. && (a.y - c.y).abs() > 0.05)
                        || (k != 0. && ((a.y - c.y).abs().max((a.y - h).abs()) < 2.))
                    {
                        continue;
                    }
                    if k == 0. && (a - c).length_squared() < 0.5 {
                        continue;
                    }
                }
                tri.push(Tri {
                    ids: [item[0], item[1], item[2]],
                    at: (id, r.start + (j * 3) as u32),
                });
            }
        }
        if end != m.casters.end {
            return None;
        }
        tri.sort_unstable_by_key(|t| t.ids);
        let mut shells = if district {
            districts(m, &tri, small)
        } else {
            fused(m, &tri, roofs, small)
        };
        shells.retain(|s| s.parts.iter().any(|x| x.0 != s.parts[0].0));
        for s in &mut shells {
            // Tight AABB of the matched source faces, including all levels
            // and cap overhangs. Repeated indices are harmless here.
            s.bounds = volume(s.parts.iter().flat_map(|&(_, ix)| {
                m.indices[ix as usize..ix as usize + 3]
                    .iter()
                    .map(|&id| Vec3::from(m.vertices[id as usize].p))
            }))?;
        }
        if shells.is_empty() {
            return None;
        }
        let mut slots: Vec<_> = shells
            .iter()
            .flat_map(|s| s.parts.iter().map(|&(id, ix)| (ix, id)))
            .collect();
        slots.sort_unstable();
        if slots.windows(2).any(|w| w[0].0 == w[1].0) {
            return None;
        }
        let n = slots.len().checked_mul(3)?;
        let base = u32::try_from(m.indices.len()).ok()?;
        let tail = if std::env::var("SKY261_D2_PACK").as_deref() == Ok("1")
            && (base as usize + n) <= u32::MAX as usize
            && m.indices.try_reserve_exact(n).is_ok()
        {
            for &(ix, _) in &slots {
                m.indices.extend_from_within(ix as usize..ix as usize + 3);
            }
            Some(Tail { base, slots })
        } else {
            None
        };
        #[cfg(all(test, target_os = "macos"))]
        let trace = std::env::var("SKY261_D2_TRACE").as_deref() == Ok("1");
        #[cfg(all(test, target_os = "macos"))]
        if trace {
            eprintln!(
                "D2 district={district} tracked={} packed={}",
                shells.len(),
                tail.is_some()
            );
        }
        Some(Self {
            shells,
            stamps: m.scenery.iter().map(Stamp::from).collect(),
            page: m.scenery.as_ptr() as usize,
            casters: m.casters.clone(),
            len: m.indices.len() as u32,
            tail,
            #[cfg(all(test, target_os = "macos"))]
            trace,
        })
    }

    fn consistent(&self, tiles: &[Tile], casters: &Range<u32>, len: u32) -> bool {
        self.page == tiles.as_ptr() as usize
            && &self.casters == casters
            && self.len == len
            && tiles.len() == self.stamps.len()
            && tiles
                .iter()
                .zip(&self.stamps)
                .all(|(t, s)| Stamp::from(t) == *s)
    }

    // Box visibility only answers whether the shell can cross the view
    // planes. Source weather and range tests must not silently drop just
    // the far wall. A roof outside a plane can own a wall inside it.
    fn missing(
        &self,
        tiles: &[Tile],
        projected: impl Fn(&Tile) -> bool,
        view: &impl Fn(&Tile) -> bool,
        range: &impl Fn(&Tile) -> bool,
    ) -> Option<Vec<(u32, usize)>> {
        let mut added = Vec::new();
        for s in &self.shells {
            if !projected(&s.bounds) {
                continue;
            }
            let (mut seen, mut some_view, mut some_range) = (false, false, false);
            let start = added.len();
            for &(id, off) in &s.parts {
                let tile = tiles.get(id)?;
                let (v, r) = (view(tile), range(tile));
                seen |= v && r;
                some_view |= v;
                some_range |= r;
                if !v || !r {
                    added.push((off, id));
                }
            }
            // If a coarse weather sphere admits some original geometry,
            // complete it even when the tighter shell is just past cutoff.
            // If no owner range survives, do not resurrect a retired shell.
            if !seen && !(some_view && some_range && view(&s.bounds)) {
                added.truncate(start);
            }
        }
        added.sort_unstable();
        if added.is_empty() {
            None
        } else {
            Some(added)
        }
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn plan(
        &self,
        tiles: &[Tile],
        casters: &Range<u32>,
        len: u32,
        pure: &[bool],
        fast: bool,
        dry: Option<&[bool]>,
        projected: impl Fn(&Tile) -> bool,
        view: impl Fn(&Tile) -> bool,
        range: impl Fn(&Tile) -> bool,
    ) -> Option<Vec<Command>> {
        if !self.consistent(tiles, casters, len)
            || (fast && pure.len() != tiles.len())
            || dry.is_some_and(|f| f.len() != tiles.len())
        {
            return None;
        }
        let missing = self.missing(tiles, projected, &view, &range)?;
        let mut extra: Vec<(u32, Command)> = Vec::new();
        let mut prev = None;
        for &(source, id) in &missing {
            let start = if let Some(tail) = &self.tail {
                let slot = tail.slots.binary_search(&(source, id)).ok()?;
                tail.base + 3 * slot as u32
            } else {
                source
            };
            // Each addition is a proven part=3.5 face. It has a fixed
            // pipeline; the next unrelated original run cannot choose it.
            let clip = dry.is_some_and(|f| f[id]);
            if let Some((end, cmd)) = extra
                .last_mut()
                .filter(|(_, c)| prev == Some(id) && c.ix.end == start && c.dry == clip)
            {
                *end = source + 3;
                cmd.ix.end = start + 3;
            } else {
                extra.push((
                    source + 3,
                    Command {
                        dry: clip,
                        pure: fast,
                        ix: start..start + 3,
                    },
                ));
            }
            prev = Some(id);
        }
        let mut iter = extra.into_iter().peekable();
        let mut commands = Vec::new();
        let visible = |t: &Tile| view(t) && range(t);
        let mut emit = |dry: bool, is_pure: bool, ix: Range<u32>| {
            while let Some((_, c)) = iter.next_if(|(end, _)| *end <= ix.start) {
                append(&mut commands, c);
            }
            append(
                &mut commands,
                Command {
                    dry,
                    pure: fast && is_pure,
                    ix,
                },
            );
        };
        if let Some(flags) = dry {
            mixsets::mirror_runs(
                tiles,
                flags,
                if fast { pure } else { &[] },
                visible,
                &mut emit,
            );
        } else if fast {
            mixsets::runs(tiles, pure, visible, |p, ix| emit(false, p, ix));
        } else {
            super::runs(tiles, visible, |ix| emit(false, false, ix));
        }
        for (_, c) in iter {
            append(&mut commands, c);
        }
        #[cfg(all(test, target_os = "macos"))]
        if self.trace {
            eprintln!(
                "D2 mirror={} added_triangles={} total_page_draws={}",
                dry.is_some(),
                missing.len(),
                commands.len()
            );
        }
        Some(commands)
    }
}
