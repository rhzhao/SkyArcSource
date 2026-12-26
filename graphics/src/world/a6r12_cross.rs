//! Opt-in A6R11 +cross. Source faces already represented by the fitter are
//! never candidates. One visibility problem per target face and view side.
use super::{Class, Face, Front, P, apart, class, cubes, dot, normal, side, size, span};
use std::collections::HashMap;

const GAP: f64 = 0.001;
const MAX: f64 = 0.9;
const EPS: f64 = 2e-12; // Twice the area; only for roundoff.
const UNION: f64 = 2e-6; // Twice 1 mm², summed per target, never per strip.
type Poly = Vec<P>;
type Rest = Vec<Poly>;

/// Intersections carry all three coordinates, including the signed depth.
fn split(v: &[P], distance: impl Fn(P) -> f64) -> (Poly, Poly) {
    let (mut yes, mut no) = (vec![], vec![]);
    for (i, &a) in v.iter().enumerate() {
        let b = v[(i + 1) % v.len()];
        let (x, y) = (distance(a), distance(b));
        if x >= 0. {
            yes.push(a);
        }
        if x <= 0. {
            no.push(a);
        }
        if x * y < 0. {
            let at = [0, 1, 2].map(|j| a[j] + (b[j] - a[j]) * (x / (x - y)));
            yes.push(at);
            no.push(at);
        }
    }
    (yes, no)
}

/// Cut the actual tilted triangle to the slab before projecting the result.
/// The two tests on spans below only reject; neither can accept an overlap.
fn footprint(v: &Front, f: &Face, sign: f64, cos_min: f64) -> Option<Poly> {
    let mut t = v.flat(f);
    if apart(&v.own, &t) {
        return None;
    }
    let [lo, hi] = span(&t, 2);
    if (lo * sign).max(hi * sign) <= GAP || (lo * sign).min(hi * sign) >= MAX {
        return None;
    }
    if dot(v.n, normal(&f.p)?.0).abs() < cos_min {
        return None;
    }
    if size(&t) < 0. {
        t.swap(1, 2);
    }
    let a = split(&t, |p| sign * p[2] - GAP).0;
    let b = split(&a, |p| MAX - sign * p[2]).0;
    (size(&b) > EPS).then_some(b)
}

/// A union by difference. Cut the remaining convex pieces with each edge
/// once and keep the outside pieces. Never count the overlap a second time.
fn subtract(left: &mut Rest, p: &[P]) -> f64 {
    let mut removed = 0.;
    for piece in std::mem::take(left) {
        let mark = left.len();
        let mut inside = piece.clone();
        for (j, &a) in p.iter().enumerate() {
            let b = p[(j + 1) % p.len()];
            if a[0] == b[0] && a[1] == b[1] {
                continue;
            }
            let (yes, no) = split(&inside, |q| side(a, b, q));
            if size(&no) > EPS {
                left.push(no);
            }
            inside = yes;
            if inside.len() < 3 {
                break;
            }
        }
        let gain = size(&inside);
        if gain > EPS {
            removed += gain;
        } else {
            left.truncate(mark);
            left.push(piece);
        }
    }
    removed
}

pub(crate) fn choose(
    fixed: &[Face],
    [short, medium]: [usize; 2],
    generated: &[bool],
    front: &[Face],
    nshort: usize,
    pair: &[usize],
    full: bool,
) -> Vec<bool> {
    // IDs 0..n are candidates; subsequent IDs are fixed lids and targets.
    let n = front.len();
    let face = |i: usize| if i < n { &front[i] } else { &fixed[i - n] };
    let tier = |i: usize| {
        if i < n {
            usize::from(i >= nshort)
        } else {
            usize::from(i - n >= short) + usize::from(i - n >= medium)
        }
    };
    let glass = |i| class(face(i).k) == Class::Glass;
    let mut chosen = vec![false; n];
    let mut grid: HashMap<[i32; 3], Vec<u32>> = HashMap::new();
    for (i, f) in front.iter().enumerate() {
        if class(f.k) == Class::Omit {
            continue;
        }
        for cell in cubes(f) {
            grid.entry(cell).or_default().push(i as u32);
        }
    }
    let mut todo = vec![];
    for (i, f) in fixed.iter().enumerate() {
        if class(f.k) == Class::Omit {
            continue;
        }
        let mut near = false;
        for cell in cubes(f) {
            if let Some(v) = grid.get_mut(&cell) {
                v.push((n + i) as u32);
                near = true;
            }
        }
        if near && (glass(n + i) || (full && i < medium)) {
            todo.push(n + i);
        }
    }
    // Test every omitted glass face for visibility. Even if that pane is not
    // extended, the 5/10 km source can still be visible after a shorter cutoff.
    todo.extend((0..n).filter(|&i| glass(i)));
    let mut at = 0;
    while let Some(&id) = todo.get(at) {
        at += 1;
        let Some(view) = Front::of(face(id)) else {
            continue;
        };
        let level = tier(id);
        let pane = glass(id);
        let mut near: Vec<_> = cubes(face(id))
            .filter_map(|c| grid.get(&c))
            .flatten()
            .map(|&i| i as usize)
            .filter(|&i| i != id)
            .collect();
        near.sort_unstable();
        near.dedup();
        for sign in [1., -1.] {
            // Back faces count only across a shorter cutoff, never to keep
            // a hidden pane itself or the rear cladding of its own layer.
            if sign < 0. && (!pane || level == 0) {
                continue;
            }
            let mut hits: Vec<(usize, Vec<Poly>)> = vec![];
            let mut left = vec![view.own.to_vec()];
            let mut known_cover = 0.;
            for &i in &near {
                if i >= n && generated.get(i - n) == Some(&true) {
                    continue;
                }
                let fixed_now = i >= n || chosen[i];
                let layer = tier(i);
                if !fixed_now && ((sign < 0. && layer >= level) || (!pane && layer != 1)) {
                    continue;
                }
                let cos = if pane && layer != level { 0.5 } else { 0.996 };
                let Some(p) = footprint(&view, face(i), sign, cos) else {
                    continue;
                };
                if fixed_now {
                    known_cover += subtract(&mut left, &p);
                    if left.is_empty() {
                        break;
                    }
                } else {
                    // halves() pairs only consecutive source IDs. A quad
                    // contributes one union, including its mate even when
                    // another candidate spans the same diagonal.
                    let first = i.min(pair[i]);
                    if let Some((_, parts)) = hits.last_mut().filter(|(k, _)| *k == first) {
                        parts.push(p);
                    } else {
                        hits.push((first, vec![p]));
                    }
                }
            }
            if left.is_empty() {
                continue;
            }
            let area = |v: &Rest| v.iter().map(|p| size(p)).sum::<f64>();
            // Keep the old size policy for an isolated 5 km pane. Test it
            // as a source target anyway: it can still show after a nearer
            // cutoff. Only a partially occluded pane needs its own extension
            // for the guard, unless selected independently as a blocker.
            let test_pane = pane && sign > 0. && id < n && !chosen[id];
            if hits.is_empty() && !test_pane {
                continue;
            }
            // Largest contribution first; use a stable source ID tie-break.
            let cover =
                |v: &mut Rest, polys: &[Poly]| polys.iter().map(|p| subtract(v, p)).sum::<f64>();
            let mut hits: Vec<_> = hits
                .into_iter()
                .filter_map(|(i, p)| {
                    let gain = cover(&mut left.clone(), &p);
                    (gain > EPS).then_some((gain, i, p))
                })
                .collect();
            hits.sort_unstable_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
            let (mut sum, mut add) = (0., vec![]);
            for (_, i, p) in hits {
                let gain = cover(&mut left, &p);
                if gain > EPS {
                    sum += gain;
                    add.push(i);
                }
                if left.is_empty() {
                    break;
                }
            }
            if test_pane && area(&left) > UNION && (id < nshort || sum + known_cover > UNION) {
                chosen[id] = true;
                chosen[pair[id]] = true;
            }
            if sum <= UNION {
                continue;
            }
            for i in add {
                for j in [i, pair[i]] {
                    if !std::mem::replace(&mut chosen[j], true) && full && !glass(j) {
                        todo.push(j);
                    }
                }
            }
        }
    }
    chosen
}
