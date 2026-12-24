//! 219 · C04 links for C05 (CORE R2): owner runs, untouched-neighbour reuse,
//! shared-material boundary and index alignment after an edit. Pure CPU,
//! read-only over C04 R3 tables (super::c04b219). Not wired to any public
//! file; C05 decides whether to call it. Nothing here changes a draw.
use super::c04b219::{check, runs, Class, Params, Run, SampleId, Table};
use crate::world::Vertex;

/// Content identity of one run, independent of its index offset: every
/// indexed position (bits, -0.0 folded) and material bit in order, the run
/// class and its length. Two runs with the same `Ident` index identical
/// triangles in identical order, so a shifted copy is reusable.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub(crate) struct Ident {
    pub len: u32,
    pub digest: u64,
    pub class: Class,
}

fn fnv(h: &mut u64, x: u32) {
    for b in x.to_le_bytes() {
        *h ^= u64::from(b);
        *h = h.wrapping_mul(0x0000_0100_0000_01b3);
    }
}

pub(crate) fn ident(vertices: &[Vertex], indices: &[u32], r: &Run) -> Option<Ident> {
    let mut h = 0xcbf2_9ce4_8422_2325u64;
    for &i in indices.get(r.ix.start as usize..r.ix.end as usize)? {
        let v = vertices.get(i as usize)?;
        for x in v.p {
            fnv(&mut h, if x == 0. { 0 } else { x.to_bits() });
        }
        fnv(&mut h, v.paint[3].to_bits());
    }
    Some(Ident {
        len: r.ix.end - r.ix.start,
        digest: h,
        class: r.class,
    })
}

/// Reuse plan between the table before and after an edit of one page.
/// Matching is order preserving (a forward merge), never reorders, and a
/// digest match is only a candidate: the caller still checks bytes or the
/// owner remap (JC-R2-01 asks for collision safety).
#[derive(Debug, Default, PartialEq)]
pub(crate) struct Reuse {
    /// (old, new) pairs whose content is identical; new offset may differ.
    pub reused: Vec<(SampleId, SampleId)>,
    /// New runs without an identical old run: rebuild.
    pub rebuilt: Vec<SampleId>,
    /// Old runs without an identical new run: retire.
    pub dropped: Vec<SampleId>,
}

pub(crate) fn reuse(
    old: (&Table, &[Vertex], &[u32]),
    new: (&Table, &[Vertex], &[u32]),
) -> Option<Reuse> {
    let a: Vec<(SampleId, Ident)> = old
        .0
        .samples()
        .map(|(id, r)| ident(old.1, old.2, r).map(|x| (id, x)))
        .collect::<Option<_>>()?;
    let b: Vec<(SampleId, Ident)> = new
        .0
        .samples()
        .map(|(id, r)| ident(new.1, new.2, r).map(|x| (id, x)))
        .collect::<Option<_>>()?;
    let mut out = Reuse::default();
    let (mut i, mut j) = (0, 0);
    while i < a.len() && j < b.len() {
        if a[i].1 == b[j].1 {
            out.reused.push((a[i].0, b[j].0));
            i += 1;
            j += 1;
        } else if b[j..].iter().any(|x| x.1 == a[i].1) {
            out.rebuilt.push(b[j].0);
            j += 1;
        } else {
            out.dropped.push(a[i].0);
            i += 1;
        }
    }
    out.dropped.extend(a[i..].iter().map(|x| x.0));
    out.rebuilt.extend(b[j..].iter().map(|x| x.0));
    Some(out)
}

/// Pinned re-cut of one parent after an edit (untouched neighbours keep
/// their runs). A fresh greedy cut can shift every downstream boundary
/// (merge phase), so a plain rebuild may reuse nothing after the edit.
/// Here runs entirely before `edit` (old index space) are kept, runs
/// entirely after it are shifted by the size change, and only the runs that
/// overlap the edit are re-cut on the new data. Any contiguous partition is
/// a valid C04 cut, so this is as correct as a full rebuild; `None` means
/// rebuild the parent with `runs()` (or the page goes to A).
pub(crate) fn pinned(
    old: &[Run],
    old_parent: std::ops::Range<u32>,
    edit: std::ops::Range<u32>,
    new_len: u32,
    new_vertices: &[Vertex],
    new_indices: &[u32],
    short: bool,
    p: Params,
    wet_line: &impl Fn(f32, f32) -> f32,
) -> Option<Vec<Run>> {
    if !check(old, &old_parent)
        || edit.start < old_parent.start
        || edit.end > old_parent.end
        || edit.start % 3 != 0
        || edit.end % 3 != 0
        || new_len % 3 != 0
    {
        return None;
    }
    let delta = i64::from(new_len) - i64::from(edit.end - edit.start);
    let new_end = u32::try_from(i64::from(old_parent.end) + delta).ok()?;
    let shift = |x: u32| u32::try_from(i64::from(x) + delta).ok();
    let mut out: Vec<Run> = Vec::new();
    let lo = old
        .iter()
        .position(|r| r.ix.end > edit.start)
        .unwrap_or(old.len());
    let hi = old
        .iter()
        .rposition(|r| r.ix.start < edit.end.max(edit.start + 1))
        .map_or(lo, |i| i + 1)
        .max(lo);
    out.extend(old[..lo].iter().cloned());
    let span_start = old
        .get(lo)
        .map_or(edit.start, |r| r.ix.start.min(edit.start));
    let span_end_old = if hi > lo {
        old[hi - 1].ix.end.max(edit.end)
    } else {
        edit.end
    };
    let span = span_start..shift(span_end_old)?;
    if !span.is_empty() {
        out.extend(runs(new_vertices, new_indices, span, short, p, wet_line)?);
    }
    for r in &old[hi..] {
        let mut s = r.clone();
        s.ix = shift(r.ix.start)?..shift(r.ix.end)?;
        if short && s.ix.start % 2 != 0 {
            return None; // parity flipped: let the caller rebuild or keep A
        }
        out.push(s);
    }
    check(&out, &(old_parent.start..new_end)).then_some(out)
}

/// Owner placement: runs that hold only owner triangles, runs that mix the
/// owner with untouched neighbours, and the untouched rest.
#[derive(Debug, Default, PartialEq)]
pub(crate) struct Placement {
    pub owner_only: Vec<SampleId>,
    pub mixed: Vec<SampleId>,
    pub untouched: usize,
}

/// `owned(first_index_of_triangle)` says whether a triangle belongs to the
/// edited owner (C05 maps its owner spans to page index offsets).
pub(crate) fn placement(t: &Table, mut owned: impl FnMut(u32) -> bool) -> Placement {
    let mut p = Placement::default();
    for (id, r) in t.samples() {
        let n = (r.ix.start..r.ix.end)
            .step_by(3)
            .filter(|&i| owned(i))
            .count();
        let all = ((r.ix.end - r.ix.start) / 3) as usize;
        match n {
            0 => p.untouched += 1,
            n if n == all => p.owner_only.push(id),
            _ => p.mixed.push(id),
        }
    }
    p
}

/// What a shared-material replacement k -> k' touches (per referencing face,
/// map-wide; DynamicWorldCache §1). Sets from the frozen 218 source:
/// trace.rs building_surface, facade_glass, append_city window normals and
/// C04 R3 classes.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct Effect {
    /// Material/surface table entry (always, for any change of k or paint).
    pub material: bool,
    /// City BLAS membership changes (into or out of the RT-excluded set).
    pub rt: bool,
    /// G2 glass mask changes (32, 37, 63).
    pub glass: bool,
    /// Vertex normals change (54..=60 store a real normal, others the
    /// sentinel): Geometry part, not only paint.
    pub normals: bool,
    /// C04 run boundaries change (water 31 cuts runs): Segments rebuild.
    pub split: bool,
    /// C04 run flags change (ribbon / ground / water): Segments metadata.
    pub flags: bool,
}

fn rt_out(k: u32) -> bool {
    matches!(k, 24..=28 | 31 | 46 | 47 | 51 | 52)
}
fn glass(k: u32) -> bool {
    matches!(k, 32 | 37 | 63)
}
fn window_normal(k: u32) -> bool {
    (54..=60).contains(&k)
}
fn c04(k: u32) -> (bool, bool, bool) {
    (
        k == 31,
        (24..=28).contains(&k),
        matches!(k, 46 | 48 | 50..=52 | 65..=67),
    )
}

pub(crate) fn material_effect(old: u32, new: u32, paint_changed: bool) -> Effect {
    if old == new {
        return Effect {
            material: paint_changed,
            ..Effect::default()
        };
    }
    let (wo, ro, go) = c04(old);
    let (wn, rn, gn) = c04(new);
    Effect {
        material: true,
        rt: rt_out(old) != rt_out(new),
        glass: glass(old) != glass(new),
        normals: window_normal(old) != window_normal(new),
        split: wo != wn,
        flags: (wo, ro, go) != (wn, rn, gn),
    }
}

/// Parity defence after removing `removed_indices` indices before a parent:
/// on a 16-bit page an odd shift moves every later parent start to an odd
/// offset, which C04 `runs()` rejects and V1 treats as "never trim".
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Parity {
    Unchanged,
    /// 16-bit page, odd shift: later parents become unaligned.
    Flipped,
}

pub(crate) fn parity_after(short: bool, removed_indices: u32) -> Parity {
    if short && removed_indices % 2 == 1 {
        Parity::Flipped
    } else {
        Parity::Unchanged
    }
}

#[cfg(test)]
mod tests {
    use super::super::c04b219::{table, DEFAULT, SEA};
    use super::*;
    use crate::world::Tile;

    fn v(p: [f32; 3], k: f32) -> Vertex {
        Vertex {
            p,
            n: [0.6, -0.8, 0.],
            paint: [0.5, 0.5, 0.5, k],
            part: 3.5,
        }
    }
    fn street(xs: &[f32]) -> (Vec<Vertex>, Vec<u32>) {
        let (mut vs, mut ix) = (vec![], vec![]);
        for &x in xs {
            let i = vs.len() as u32;
            for (dx, dz) in [(0., 0.), (8., 0.), (8., 8.), (0., 8.)] {
                vs.push(v([x + dx, 15., dz], 1.));
            }
            ix.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
        }
        (vs, ix)
    }
    fn tile(far: std::ops::Range<u32>) -> Tile {
        Tile {
            center: glam::Vec3::ZERO,
            radius: 1.,
            reach: f32::INFINITY,
            id: 0,
            far,
        }
    }

    #[test]
    fn plain_rebuild_shows_the_phase_cascade() {
        // 300 plots on a street; the owner is plots 100..110 (60 m wide).
        let xs: Vec<f32> = (0..300).map(|i| i as f32 * 11.).collect();
        let (vs, ix) = street(&xs);
        let n = ix.len() as u32;
        let t0 = table(&vs, &ix, &[tile(0..n)], DEFAULT, 1, SEA).unwrap();
        let owner = 600..660; // indices of plots 100..110
        let p = placement(&t0, |i| owner.contains(&i));
        assert!(!p.owner_only.is_empty() || !p.mixed.is_empty());
        let keep: Vec<f32> = xs
            .iter()
            .enumerate()
            .filter(|(i, _)| !(100..110).contains(i))
            .map(|(_, x)| *x)
            .collect();
        let (vs1, ix1) = street(&keep);
        let n1 = ix1.len() as u32;
        let t1 = table(&vs1, &ix1, &[tile(0..n1)], DEFAULT, 2, SEA).unwrap();
        let r = reuse((&t0, &vs, &ix), (&t1, &vs1, &ix1)).unwrap();
        // Plain greedy rebuild: runs before the edit are reused, but the
        // merge phase after it can shift (this is why `pinned` exists).
        assert!(!r.reused.is_empty() && !r.dropped.is_empty());
        assert_eq!(r.reused.len() + r.dropped.len(), t0.len());
        // Reused pairs keep their order.
        assert!(r
            .reused
            .windows(2)
            .all(|w| w[0].0.run < w[1].0.run && w[0].1.run < w[1].1.run));
    }

    #[test]
    fn pinned_recut_keeps_neighbours() {
        use super::super::c04b219::{runs as cut, DEFAULT, SEA};
        let xs: Vec<f32> = (0..300).map(|i| i as f32 * 11.).collect();
        let (vs, ix) = street(&xs);
        let n = ix.len() as u32;
        let old = cut(&vs, &ix, 0..n, false, DEFAULT, &SEA).unwrap();
        let keep: Vec<f32> = xs
            .iter()
            .enumerate()
            .filter(|(i, _)| !(100..110).contains(i))
            .map(|(_, x)| *x)
            .collect();
        let (vs1, ix1) = street(&keep);
        let n1 = ix1.len() as u32;
        let new = pinned(&old, 0..n, 600..660, 0, &vs1, &ix1, false, DEFAULT, &SEA).unwrap();
        assert!(check(&new, &(0..n1)));
        let touched = old
            .iter()
            .filter(|r| r.ix.end > 600 && r.ix.start < 660)
            .count();
        let kept = old
            .iter()
            .filter(|r| r.ix.end <= 600 || r.ix.start >= 660)
            .count();
        assert_eq!(kept + touched, old.len());
        // Every untouched old run reappears with identical content.
        let id_old: Vec<_> = old
            .iter()
            .filter(|r| r.ix.end <= 600 || r.ix.start >= 660)
            .map(|r| ident(&vs, &ix, r).unwrap())
            .collect();
        let id_new: Vec<_> = new.iter().map(|r| ident(&vs1, &ix1, r).unwrap()).collect();
        assert!(id_old.iter().all(|x| id_new.contains(x)));
        // Short page, odd shift: refused.
        assert!(pinned(&old, 0..n, 600..603, 0, &vs1, &ix1, true, DEFAULT, &SEA).is_none());
    }

    #[test]
    fn identical_tables_reuse_everything() {
        let xs: Vec<f32> = (0..100).map(|i| i as f32 * 11.).collect();
        let (vs, ix) = street(&xs);
        let n = ix.len() as u32;
        let t = table(&vs, &ix, &[tile(0..n)], DEFAULT, 1, SEA).unwrap();
        let r = reuse((&t, &vs, &ix), (&t, &vs, &ix)).unwrap();
        assert_eq!(r.reused.len(), t.len());
        assert!(r.rebuilt.is_empty() && r.dropped.is_empty());
    }

    #[test]
    fn material_boundary() {
        let e = material_effect(0, 0, true);
        assert!(e.material && !e.rt && !e.split && !e.flags);
        assert!(material_effect(33, 32, false).glass);
        assert!(!material_effect(33, 40, false).rt);
        assert!(material_effect(40, 46, false).rt);
        assert!(material_effect(1, 55, false).normals);
        let w = material_effect(48, 31, false);
        assert!(w.split && w.flags && w.rt);
        let g = material_effect(0, 48, false);
        assert!(!g.split && g.flags && !g.rt);
        assert!(material_effect(40, 51, false).rt, "pools are RT-excluded");
    }

    #[test]
    fn parity_defence() {
        assert_eq!(parity_after(false, 9735), Parity::Unchanged);
        assert_eq!(parity_after(true, 9735), Parity::Flipped);
        assert_eq!(parity_after(true, 9732), Parity::Unchanged);
    }
}
