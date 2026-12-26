//! Reuse packed city vertices by redirecting draw indices. No source vertex is
//! moved or rewritten. N = 6 for facade, 7 for a mixed survey city page.
pub type V = [u32; 6];
const NONE: u32 = u32::MAX;
const NEAR: u32 = 96;

fn filled<T: Copy>(n: usize, value: T) -> Option<Vec<T>> {
    let mut v = Vec::new();
    v.try_reserve_exact(n).ok()?;
    v.resize(n, value);
    Some(v)
}

// Geometry keys only. A slot is a hint, never a substitute for a full
// comparison. A table with at least as many empty slots as occupied ones
// bounds workspace and always has a free slot.
fn bucket<const N: usize>(v: &[u32; N]) -> usize {
    let mut h = 0x9e37_79b9_7f4a_7c15u64;
    for w in v {
        h = (h ^ u64::from(*w)).wrapping_mul(0xff51_afd7_ed55_8ccd);
        h ^= h >> 32;
    }
    h as usize
}

fn slot<const N: usize>(v: &[[u32; N]], i: usize, table: &[u32]) -> Option<usize> {
    let mut p = bucket(&v[i]) & (table.len() - 1);
    let mut probes = 0;
    while table[p] != NONE && v[table[p] as usize] != v[i] {
        probes += 1;
        if probes >= 128 {
            return None;
        }
        p = (p + 1) & (table.len() - 1);
    }
    Some(p)
}

pub fn remap(v: &[V], ix: &[u32], mode: &str) -> Option<Vec<u32>> {
    packed(v, ix, mode)
}

pub fn packed<const N: usize>(v: &[[u32; N]], ix: &[u32], mode: &str) -> Option<Vec<u32>> {
    masked(v, ix, mode, None)
}

// Filter before selecting representatives. A forbidden source retains its
// own ID and occupies no slot, including when encountered before a legal
// pair with identical packed bytes.
pub fn masked<const N: usize>(
    v: &[[u32; N]],
    ix: &[u32],
    mode: &str,
    allowed: Option<&[bool]>,
) -> Option<Vec<u32>> {
    if allowed.is_some_and(|p| p.len() != v.len())
        || !matches!(mode, "d04" | "near" | "plane" | "plane_strict")
        || !matches!(N, 6 | 7)
        || v.is_empty()
        || ix.is_empty()
        || ix.len() % 3 != 0
        || v.len() >= NONE as usize
        || ix.len() >= NONE as usize
        || ix.iter().any(|&i| i as usize >= v.len())
    {
        return None;
    }
    let slots = v
        .len()
        .min(ix.len())
        .checked_mul(2)?
        .checked_next_power_of_two()?;
    let mut table = filled(slots, NONE)?;
    let mut out = filled(ix.len(), 0)?;
    match mode {
        "d04" => {
            for (o, &i) in out.iter_mut().zip(ix) {
                if allowed.is_some_and(|p| !p[i as usize]) {
                    *o = i;
                    continue;
                }
                let p = slot(v, i as usize, &table)?;
                if table[p] == NONE {
                    table[p] = i;
                }
                *o = table[p];
            }
        }
        "near" => {
            // The window only limits NEW sharing. Already shared vertices
            // remain shared even across arbitrarily long gaps (rigor20).
            let mut to = filled(v.len(), NONE)?;
            let mut last = filled(v.len(), 0u32)?;
            for (k, (&i, o)) in ix.iter().zip(&mut out).enumerate() {
                if allowed.is_some_and(|p| !p[i as usize]) {
                    *o = i;
                    continue;
                }
                let r = &mut to[i as usize];
                if *r == NONE {
                    let p = slot(v, i as usize, &table)?;
                    let a = table[p];
                    if a == NONE || k as u32 - last[a as usize] > NEAR {
                        table[p] = i;
                    }
                    *r = table[p];
                }
                last[*r as usize] = k as u32;
                *o = *r;
            }
        }
        "plane" | "plane_strict" => {
            flat(v, ix, &mut table, &mut out, mode == "plane_strict", allowed)?
        }
        _ => return None,
    }
    Some(out)
}

// proof13: winding is immaterial. Squashed or invalid triangles have no
// compatible normal, even when paired with each other.
fn normal<const N: usize>(v: &[[u32; N]], c: &[u32]) -> [f32; 3] {
    let [a, b, d] =
        [0, 1, 2].map(|k| [0, 1, 2].map(|j| f64::from(f32::from_bits(v[c[k] as usize][j]))));
    let u = [0, 1, 2].map(|i| b[i] - a[i]);
    let w = [0, 1, 2].map(|i| d[i] - a[i]);
    let n = [
        u[1] * w[2] - u[2] * w[1],
        u[2] * w[0] - u[0] * w[2],
        u[0] * w[1] - u[1] * w[0],
    ];
    // The ratio of the shortest altitude to the longest side is
    // |cross| / longest_side^2. Also require 16 f32 spacings of altitude
    // at the largest absolute coordinate among all nine inputs. A single
    // city-coordinate ULP can otherwise turn a needle by ninety degrees.
    // f64 covers squared products of all finite f32 inputs.
    let squared = |q: [f64; 3]| q[0] * q[0] + q[1] * q[1] + q[2] * q[2];
    let edge2 = squared(u)
        .max(squared(w))
        .max(squared([0, 1, 2].map(|i| d[i] - b[i])));
    let cross2 = squared(n);
    let scale = a
        .into_iter()
        .chain(b)
        .chain(d)
        .map(f64::abs)
        .fold(0., f64::max);
    // Unbiased exponent is max(biased, 1) - 127, with 23 fraction bits.
    // Use the spacing of the top bin at f32::MAX, and 2^-149 at zero.
    let exponent = ((scale as f32).to_bits() >> 23).max(1) as u64;
    let ulp = f64::from_bits((exponent + 1023 - 127 - 23) << 52);
    let floor2 = (1e-12 * edge2).max(256. * ulp * ulp);
    if !cross2.is_finite() || cross2 <= floor2 * edge2 {
        [0.; 3]
    } else {
        let length = cross2.sqrt();
        n.map(|x| (x / length) as f32)
    }
}

fn dot(a: [f32; 3], b: [f32; 3]) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

// Each representative owns a linked list of ALL its source corners. This
// includes triangles later in draw order, even before we visit their first
// corner. Unassigned vertices resolve to themselves.
struct Incidence<'a> {
    ix: &'a [u32],
    to: Vec<u32>,
    head: Vec<u32>,
    next: Vec<u32>,
    normals: Vec<[f32; 3]>,
    strict: bool,
}

impl Incidence<'_> {
    #[inline]
    fn neighbours(&self, c: usize) -> [u32; 2] {
        let base = c / 3 * 3;
        let other = [[1, 2], [2, 0], [0, 1]][c - base];
        other.map(|k| self.to[self.ix[base + k] as usize])
    }

    // The proposed merge can create a new edge pair only if both sides
    // already have a neighbour in common. Test every such pair, even for
    // non-manifold edges. A new self-loop is refused as well.
    fn compatible(&self, i: usize, r: usize, budget: &mut usize) -> Option<bool> {
        let mut a = self.head[i];
        while a != NONE {
            let x = self.neighbours(a as usize);
            if x.contains(&(r as u32)) {
                return Some(false);
            }
            let mut b = self.head[r];
            while b != NONE {
                *budget = budget.checked_sub(1)?;
                let y = self.neighbours(b as usize);
                // Orient both triangles along the common edge. The first
                // neighbour is next in winding order, the second previous.
                let along = x[0] == y[0] || x[1] == y[1];
                let against = x[0] == y[1] || x[1] == y[0];
                if along || against {
                    let cosine = dot(self.normals[a as usize / 3], self.normals[b as usize / 3]);
                    // A triangle lies on the other side iff the edge-oriented
                    // normals oppose. Both modes reject reverse-winding
                    // overlays. Strict additionally rejects same-winding
                    // overlays. Reversing a valid neighbour is always safe.
                    if cosine.abs() <= 0.99999
                        || (against && cosine <= 0.)
                        || (self.strict && along && cosine >= 0.)
                    {
                        return Some(false);
                    }
                }
                b = self.next[b as usize];
            }
            a = self.next[a as usize];
        }
        Some(true)
    }

    fn merge(&mut self, i: usize, r: usize) {
        self.to[i] = r as u32;
        let mut tail = self.head[i] as usize;
        while self.next[tail] != NONE {
            tail = self.next[tail] as usize;
        }
        self.next[tail] = self.head[r];
        self.head[r] = self.head[i];
    }
}

fn flat<const N: usize>(
    v: &[[u32; N]],
    ix: &[u32],
    table: &mut [u32],
    out: &mut [u32],
    strict: bool,
    allowed: Option<&[bool]>,
) -> Option<()> {
    let mut graph = Incidence {
        strict,
        ix,
        to: filled(v.len(), 0u32)?,
        head: filled(v.len(), NONE)?,
        next: filled(ix.len(), NONE)?,
        normals: filled(ix.len() / 3, [0.; 3])?,
    };
    for (i, vertex) in graph.to.iter_mut().enumerate() {
        *vertex = i as u32;
    }
    for (k, &i) in ix.iter().enumerate().rev() {
        graph.next[k] = std::mem::replace(&mut graph.head[i as usize], k as u32);
    }
    for (n, tri) in graph.normals.iter_mut().zip(ix.chunks_exact(3)) {
        *n = normal(v, tri);
    }
    // Cap aggregate candidate and adjacency visits, including pathological
    // fans of coincident triangles. Exhaustion declines the entire page.
    let mut budget = ix.len().checked_mul(64)?;
    let mut older = filled(v.len(), NONE)?;
    let mut last = filled(v.len(), 0u32)?;
    for (k, (&i, o)) in ix.iter().zip(out).enumerate() {
        let i = i as usize;
        if graph.head[i] == k as u32 && allowed.is_none_or(|p| p[i]) {
            let p = slot(v, i, table)?;
            let mut at = table[p];
            let mut best = NONE;
            while at != NONE {
                budget = budget.checked_sub(1)?;
                if (best == NONE || last[at as usize] > last[best as usize])
                    && graph.compatible(i, at as usize, &mut budget)?
                {
                    best = at;
                }
                at = older[at as usize];
            }
            if best == NONE {
                older[i] = std::mem::replace(&mut table[p], i as u32);
            } else {
                graph.merge(i, best as usize);
            }
        }
        *o = graph.to[i];
        last[*o as usize] = k as u32;
    }
    Some(())
}

/// Dense GPU-only vertex numbering in first-use order, with each representative
/// pointing into the ORIGINAL immutable source. All triangle slots remain fixed.
pub struct Dense {
    pub source: Vec<u32>,
    pub index: Vec<u32>,
}

fn room<T>(capacity: usize) -> Option<Vec<T>> {
    let mut v = Vec::new();
    v.try_reserve_exact(capacity).ok()?;
    Some(v)
}

pub fn renumber(n: usize, mut index: Vec<u32>) -> Option<Dense> {
    if index.is_empty() || index.len() % 3 != 0 || n >= NONE as usize {
        return None;
    }
    let mut source = room(n.min(index.len()))?;
    let mut remap = filled(n, NONE)?;
    for i in &mut index {
        let slot = remap.get_mut(*i as usize)?;
        if *slot == NONE {
            *slot = source.len() as u32;
            source.push(*i);
        }
        *i = *slot;
    }
    Some(Dense { source, index })
}

/// Complete equivalence classes of all six GPU words. Stream through the
/// original draw order, producing one ID per packed key without storing a
/// second copy of the packed page. The top 12 bits only filter lookup misses.
pub fn compact(n: usize, ix: &[u32], key: impl Fn(u32) -> V) -> Option<Dense> {
    const ID: u32 = (1 << 20) - 1;
    if n == 0 || n > ID as usize || ix.is_empty() || ix.len() % 3 != 0 || ix.len() >= NONE as usize
    {
        return None;
    }
    let cap = n.min(ix.len());
    let size = (2 * cap).next_power_of_two();
    let mask = size - 1;
    let mut table = filled(size, NONE)?;
    let mut source: Vec<u32> = room(cap)?;
    let mut remap = filled(n, NONE)?;
    let mut index = room(ix.len())?;
    for &i in ix {
        let slot = remap.get_mut(i as usize)?;
        if *slot == NONE {
            let mine = key(i);
            let h = bucket(&mine);
            let tag = ((h as u64 >> 32) as u32) & !ID;
            let mut p = h & mask;
            // Do not stall the upload on a pathological collision chain.
            // An exhausted probe budget declines the whole replacement.
            let mut probes = 0;
            *slot = loop {
                let entry = table[p];
                if entry == NONE {
                    let k = source.len() as u32;
                    table[p] = tag | k;
                    source.push(i);
                    break k;
                }
                let k = entry & ID;
                if (entry & !ID) == tag && key(source[k as usize]) == mine {
                    break k;
                }
                probes += 1;
                if probes >= 128 {
                    return None;
                }
                p = (p + 1) & mask;
            };
        }
        index.push(*slot);
    }
    Some(Dense { source, index })
}
