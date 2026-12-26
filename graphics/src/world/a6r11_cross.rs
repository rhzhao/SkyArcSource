//! A6 r11. Camera-independent guards for two independently switched city ranges.
//! Resolve against raw panes as well as the generated ones. An extra opaque
//! face in the twin is never used to prove another one redundant: its sector
//! may still be showing the original from this eye, or vice versa.
use super::{Class, Face, Mesh, NEXT, Part, START, Tile, face, faces, far, large};
use glam::DVec3;
use std::collections::HashMap;

type Point = DVec3;
const DEPTH: f64 = 0.9; // r10 wall thickness per side
const FLUSH: f64 = 0.001; // same-plane dead band, metres, not an area cutoff

// Only a fitted pane and the original glass that it replaces share an
// owner. All other targets participate independently.
struct Pane {
    fitted_in: Option<usize>,
    p: [Point; 3],
    n: Point,
    edges: [Point; 3],
}

impl Pane {
    fn new(f: &Face, fitted_in: Option<usize>) -> Option<Self> {
        let p = f.p.map(|v| Point::from(v.map(f64::from)));
        let n = (p[1] - p[0]).cross(p[2] - p[0]).try_normalize()?;
        let edges = [0, 1, 2].map(|i| n.cross(p[(i + 1) % 3] - p[i]));
        Some(Self {
            p,
            n,
            edges,
            fitted_in,
        })
    }

    // A necessary test, deliberately conservative for sloping blockers. Check
    // the depth interval and the six in-plane separating axes independently.
    // Neither the target nor its blocker has backface culling in these passes.
    fn reaches(&self, p: &[Point; 3]) -> bool {
        let h = p.map(|q| self.n.dot(q - self.p[0]));
        let lo = h[0].min(h[1]).min(h[2]);
        let hi = h[0].max(h[1]).max(h[2]);
        if lo >= DEPTH || hi <= -DEPTH || (lo >= -FLUSH && hi <= FLUSH) {
            return false;
        }
        for i in 0..3 {
            if p.iter().all(|&q| self.edges[i].dot(q - self.p[i]) <= 0.) {
                return false;
            }
        }
        let winding = self.n.dot((p[1] - p[0]).cross(p[2] - p[0]));
        if winding == 0. {
            return false;
        }
        for i in 0..3 {
            let edge = self.n.cross(p[(i + 1) % 3] - p[i]) * winding.signum();
            if self.p.iter().all(|&q| edge.dot(q - p[i]) <= 0.) {
                return false;
            }
        }
        true
    }
}

#[derive(Default)]
struct Windows {
    panes: Vec<Pane>,
    cells: HashMap<[i32; 3], Vec<u32>>,
}

impl Windows {
    fn add(&mut self, f: &Face, fitted_in: Option<usize>) {
        if far::class(f.k) != Class::Glass {
            return;
        }
        let Some(p) = Pane::new(f, fitted_in) else {
            return;
        };
        let id = self.panes.len() as u32;
        self.panes.push(p);
        // Both sides expand the AABB by 0.5 m; DEPTH is less than their sum.
        for c in far::cubes(f) {
            self.cells.entry(c).or_default().push(id);
        }
    }
    fn hit(&self, f: &Face, fitted_in: Option<usize>) -> bool {
        let p = f.p.map(|v| Point::from(v.map(f64::from)));
        far::cubes(f)
            .filter_map(|c| self.cells.get(&c))
            .flatten()
            .any(|&i| {
                let target = &self.panes[i as usize];
                // A rectangle and its source vanish/appear in the same
                // switch. Counting one as a shield for the other restores
                // the group on top of itself. Keep checking other owners.
                (fitted_in.is_none() || fitted_in != target.fitted_in) && target.reaches(&p)
            })
    }
}

fn source(city: &Mesh, t: &Tile) -> (Vec<Face>, Vec<u32>) {
    let (mut own, mut at) = (Vec::new(), Vec::new());
    faces(city, t, |_| true, &mut own, &mut at);
    (own, at)
}

/// Construct the target set first. A small restored pane is itself a target
/// even when it is behind another pane. It cannot create a new dependency
/// outside this set. Source order and vertex identity are preserved.
pub(super) fn restore(city: &Mesh, parts: &mut [Part], needed: &mut Vec<u32>) {
    let mut windows = Windows::default();
    for t in city.scenery.iter().filter(|t| t.reach > START) {
        for first in t.far.clone().step_by(3) {
            let v = &city.vertices[city.indices[first as usize] as usize];
            if v.part == 3.5
                && far::class(v.paint[3]) == Class::Glass
                && city.indices[first as usize..first as usize + 3]
                    .iter()
                    .all(|&i| city.vertices[i as usize].part == 3.5)
            {
                windows.add(&face(city, first), None);
            }
        }
    }
    for (owner, (at, f, _)) in parts.iter_mut().enumerate() {
        f.stood.sort_unstable();
        for (i, &first) in at.iter().enumerate() {
            let v = &city.vertices[city.indices[first as usize] as usize];
            if far::class(v.paint[3]) == Class::Glass {
                let fitted = f.stood.binary_search(&(i as u32)).is_ok();
                windows.add(&face(city, first), fitted.then_some(owner));
            }
        }
        for q in f.quads.iter().filter(|q| far::class(q.k) == Class::Glass) {
            for ix in [[0, 1, 2], [0, 2, 3]] {
                windows.add(
                    &Face {
                        p: ix.map(|i| q.p[i]),
                        k: q.k,
                        rgb: q.rgb,
                        bent: false,
                    },
                    Some(owner),
                );
            }
        }
    }
    for (owner, (at, f, _)) in parts.iter_mut().enumerate() {
        let own: Vec<_> = at.iter().map(|&i| face(city, i)).collect();
        let pair = far::halves(&own);
        let mut keep = vec![false; own.len()];
        let mut represented = vec![false; own.len()];
        for &i in &f.kept {
            keep[i as usize] = true;
        }
        for &i in &f.stood {
            represented[i as usize] = true;
        }
        for (i, a) in own.iter().enumerate() {
            if keep[i] || far::class(a.k) == Class::Omit {
                continue;
            }
            // Unrepresented glazing survives regardless of its area. A fitted
            // surface can still be a blocker for another pane.
            if (!represented[i] && far::class(a.k) == Class::Glass)
                || windows.hit(a, represented[i].then_some(owner))
            {
                keep[i] = true;
                keep[pair[i] as usize] = true;
            }
        }
        let old = f.kept.len();
        f.kept = keep
            .into_iter()
            .enumerate()
            .filter_map(|(i, b)| b.then_some(i as u32))
            .collect();
        f.stats.restored += f.kept.len() - old;
    }
    // Small 5 km panes and their shields are mandatory even beyond 5 km.
    // next_layer already pairs both halves and closes full's other dependencies.
    for t in city.scenery.iter().filter(|t| t.reach == NEXT) {
        let (own, at) = source(city, t);
        for (a, first) in own.iter().zip(at) {
            if !large(a) && (far::class(a.k) == Class::Glass || windows.hit(a, None)) {
                needed.push(first);
            }
        }
    }
    needed.sort_unstable();
    needed.dedup();
}
