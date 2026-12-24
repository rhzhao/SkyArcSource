//! G-B diagnostic only. Primitive IDs are *positions* in the final city soup.
//! No retained state, reorder, view filter, or independent publication step.
//! 00 = unknown/conflict, 01 = full AABB clear, 10 = inner triangle clear.
//! These are geometric proposals, not hardware intersection error bounds.

type Point = [f32; 3];
const LEAF: usize = 32;
const NODE_LIMIT: usize = 512;
const PAD: f64 = 1.0 / 32.0;
const LIMIT: f32 = 65536.0;
const FULL: u32 = 1;
const INNER: u32 = 2;
const MAGIC: u32 = 0x47423232;

#[derive(Clone, Copy)]
struct Bounds {
    lo: Point,
    hi: Point,
}

impl Bounds {
    fn from_points(points: &[Point]) -> Self {
        let mut b = Self {
            lo: points[0],
            hi: points[0],
        };
        for p in &points[1..] {
            for k in 0..3 {
                b.lo[k] = b.lo[k].min(p[k]);
                b.hi[k] = b.hi[k].max(p[k]);
            }
        }
        b
    }
    fn merge(self, other: Self) -> Self {
        Self {
            lo: std::array::from_fn(|i| self.lo[i].min(other.lo[i])),
            hi: std::array::from_fn(|i| self.hi[i].max(other.hi[i])),
        }
    }
    fn separate(self, b: Self) -> bool {
        (0..3).any(|i| {
            self.lo[i] as f64 - b.hi[i] as f64 > PAD || b.lo[i] as f64 - self.hi[i] as f64 > PAD
        })
    }
}

// A separating projection of the inset triangle and the *whole* other face
// suffices. No assumption that the other face is a neighbor or coplanar.
// Axis choice affects only coverage. Any finite unit-L1 axis is admissible.
#[derive(Clone, Copy)]
struct Cut {
    axis: [f64; 3],
    lo: f64,
    hi: f64,
}

fn dot(axis: [f64; 3], p: Point) -> f64 {
    axis[0] * p[0] as f64 + axis[1] * p[1] as f64 + axis[2] * p[2] as f64
}

impl Cut {
    fn excludes(self, other: &[Point]) -> bool {
        other.iter().all(|&p| dot(self.axis, p) > self.hi)
            || other.iter().all(|&p| dot(self.axis, p) < self.lo)
    }
}

fn cuts(t: &[Point]) -> Option<[Cut; 3]> {
    let edge = |i: usize, k: usize| t[(i + 1) % 3][k] as f64 - t[i][k] as f64;
    let area = |k: usize| {
        let (x, y) = ((k + 1) % 3, (k + 2) % 3);
        (edge(0, x) * edge(1, y) - edge(0, y) * edge(1, x)).abs()
    };
    let k = (0..3).max_by(|&a, &b| area(a).total_cmp(&area(b)))?;
    if area(k) < 1e-10 {
        return None;
    }
    let (x, y) = ((k + 1) % 3, (k + 2) % 3);
    let mut out = [Cut {
        axis: [0.; 3],
        lo: 0.,
        hi: 0.,
    }; 3];
    for (i, c) in out.iter_mut().enumerate() {
        let norm = edge(i, x).abs() + edge(i, y).abs();
        if norm < 1e-10 {
            return None;
        }
        c.axis[x] = -edge(i, y) / norm;
        c.axis[y] = edge(i, x) / norm;
        let [a, b, d] = std::array::from_fn(|j| dot(c.axis, t[j]));
        // The inset vertices are permutations of (14,1,1)/16. The shader
        // requires all reported weights >= 1/8. Leave extra arithmetic slack
        // well above f64 roundoff for |position| <= 2^16 and |axis|1 ~= 1.
        let bias = (a + b + d) / 16.;
        c.lo = bias + a.min(b).min(d) * (13. / 16.) - (PAD + 1e-7);
        c.hi = bias + a.max(b).max(d) * (13. / 16.) + (PAD + 1e-7);
    }
    Some(out)
}

// Partition temporary IDs only. The AS, material table and mask use the
// original primitive IDs. Split at leaf boundaries on the longest axis.
// select_nth_unstable_by is in-place and needs no second full permutation.
fn partition(points: &[Point], order: &mut [u32]) {
    if order.len() <= LEAF {
        return;
    }
    let mut lo = [f32::INFINITY; 3];
    let mut hi = [f32::NEG_INFINITY; 3];
    for &id in order.iter() {
        let j = id as usize * 3;
        for v in &points[j..j + 3] {
            for k in 0..3 {
                lo[k] = lo[k].min(v[k]);
                hi[k] = hi[k].max(v[k]);
            }
        }
    }
    let k = (0..3)
        .max_by(|&a, &b| (hi[a] - lo[a]).total_cmp(&(hi[b] - lo[b])))
        .unwrap();
    let center = |id: u32| {
        let i = id as usize * 3;
        let a = points[i][k];
        let b = points[i + 1][k];
        let c = points[i + 2][k];
        a.min(b).min(c) + a.max(b).max(c)
    };
    let split = order.len().div_ceil(LEAF) / 2 * LEAF;
    order.select_nth_unstable_by(split, |&a, &b| {
        center(a).total_cmp(&center(b)).then(a.cmp(&b))
    });
    let (left, right) = order.split_at_mut(split);
    partition(points, left);
    partition(points, right);
}

struct Tree<'a> {
    points: &'a [Point],
    order: Vec<u32>,
    nodes: Vec<Bounds>,
    leaves: usize,
}

impl<'a> Tree<'a> {
    fn new(points: &'a [Point]) -> Option<Self> {
        let leaves = points.len().div_ceil(3 * LEAF);
        let mut nodes = Vec::new();
        nodes.try_reserve_exact(leaves * 2).ok()?;
        nodes.resize(
            leaves,
            Bounds {
                lo: [0.; 3],
                hi: [0.; 3],
            },
        );
        let mut order = Vec::new();
        order.try_reserve_exact(points.len() / 3).ok()?;
        order.extend(0..(points.len() / 3) as u32);
        partition(points, &mut order);
        for leaf in order.chunks(LEAF) {
            nodes.push(
                leaf.iter()
                    .map(|&id| {
                        let i = id as usize * 3;
                        Bounds::from_points(&points[i..i + 3])
                    })
                    .reduce(Bounds::merge)?,
            );
        }
        for i in (1..leaves).rev() {
            nodes[i] = nodes[2 * i].merge(nodes[2 * i + 1]);
        }
        Some(Self {
            points,
            order,
            nodes,
            leaves,
        })
    }

    fn classify(&self, id: usize, limit: usize) -> u32 {
        let face = &self.points[id * 3..id * 3 + 3];
        let bounds = Bounds::from_points(face);
        let mut inset = None;
        let mut stack = [0usize; 32]; // <= 2^24 primitives
        stack[0] = 1;
        let mut top = 1;
        let mut remaining = limit;
        while top != 0 {
            if remaining == 0 {
                return 0;
            }
            remaining -= 1;
            top -= 1;
            let i = stack[top];
            if bounds.separate(self.nodes[i]) {
                continue;
            }
            if i < self.leaves {
                stack[top] = 2 * i;
                stack[top + 1] = 2 * i + 1;
                top += 2;
                continue;
            }
            let start = (i - self.leaves) * LEAF;
            let end = (start + LEAF).min(self.points.len() / 3);
            for &raw in &self.order[start..end] {
                let other_id = raw as usize;
                if other_id == id {
                    continue;
                }
                let other = &self.points[other_id * 3..other_id * 3 + 3];
                if bounds.separate(Bounds::from_points(other)) {
                    continue;
                }
                if inset.is_none() {
                    inset = cuts(face);
                }
                let Some(planes) = &inset else {
                    return 0;
                };
                if !planes.iter().any(|plane| plane.excludes(other)) {
                    return 0;
                }
            }
        }
        if inset.is_none() {
            FULL
        } else {
            INNER
        }
    }
}

// Private replay only. The renderer still sees exactly N surface rows.
pub(super) fn build(points: &[Point], n: usize, generation: u32) -> Option<Vec<u32>> {
    if generation == 0
        || n == 0
        || n > (1 << 24)
        || points.len() != n * 3
        || points
            .iter()
            .flatten()
            .any(|x| !x.is_finite() || x.abs() > LIMIT)
    {
        eprintln!("G2 replay fallback: invalid count, domain or generation");
        return None;
    }
    let tree = Tree::new(points).or_else(|| {
        eprintln!("G2 replay fallback: tree allocation");
        None
    })?;
    let rows = n.div_ceil(64);
    let mut tail = Vec::new();
    tail.try_reserve_exact(4 * rows + 8)
        .map_err(|_| eprintln!("G2 replay fallback: mask allocation"))
        .ok()?;
    tail.resize(4 * rows, 0);
    let mut counts = [0usize; 3];
    for id in 0..n {
        let class = tree.classify(id, NODE_LIMIT);
        counts[class as usize] += 1;
        tail[id / 16] |= class << (2 * (id % 16));
    }
    tail.extend_from_slice(&[
        MAGIC,
        n as u32,
        rows as u32,
        !MAGIC,
        generation,
        !generation,
        0,
        0,
    ]);
    eprintln!(
        "G-B proposal only n={n} unknown={} full={} inset={} bytes={}",
        counts[0],
        counts[1],
        counts[2],
        tail.len() * 4
    );
    Some(tail)
}
