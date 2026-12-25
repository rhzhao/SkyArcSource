//! D04 lab9. Another numbering of the vertices of a page, nothing else.
//! Standard library only, shared by the renderer and the offline tool.
//!
//! The city stores four vertices per quad, although neighbours often agree in
//! every bit. Such vertices become one, and the GPU may reuse its result. The
//! list of triangles keeps its length, its order and the order of corners.
//!
//! PROMISE  For every corner k: new[index[k]] == old[old_index[k]], all 24
//! bytes. The vertex shader reads nothing else, neither a vertex number nor a
//! value that is flat over a triangle but differs between corners. `prove`
//! checks this for all corners whenever a page is loaded.
//!
//! NOT PROMISED  Equal pixels. B01 has shown that other draws of the same
//! triangles can change some, and other reuse may group them differently.

/// A vertex as the GPU reads it.
pub type V = [u32; 6];
const NONE: u32 = u32::MAX;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Arm {
    /// All equal vertices become one. Least memory, most reuse.
    Weld,
    /// Equal vertices become one only if the last use is at most `NEAR`
    /// corners ago. Memory is read in order, for some more of it.
    Near,
    /// Control: numbers in the order of use, no vertex less.
    Order,
    /// Control: every corner has its own vertex. No reuse at all.
    Split,
}
pub const NEAR: usize = 3 * 1024;
impl Arm {
    pub fn parse(s: &str) -> Option<Self> {
        match s {
            "weld" => Some(Self::Weld),
            "near" => Some(Self::Near),
            "order" => Some(Self::Order),
            "split" => Some(Self::Split),
            _ => None,
        }
    }
    pub fn name(self) -> &'static str {
        match self {
            Self::Weld => "weld",
            Self::Near => "near",
            Self::Order => "order",
            Self::Split => "split",
        }
    }
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Layout {
    /// The old number of each new vertex.
    pub source: Vec<u32>,
    pub index: Vec<u32>,
}

fn slots(vertices: usize) -> usize {
    (vertices * 2).max(16).next_power_of_two()
}
/// Most bytes that `lay` holds at once, its result included. Known before the
/// first of them is taken.
pub fn cost(vertices: usize, corners: usize, arm: Arm) -> u64 {
    let table = match arm {
        Arm::Weld | Arm::Near => slots(vertices),
        Arm::Order => vertices,
        Arm::Split => 0,
    };
    let source = match arm {
        Arm::Weld | Arm::Order => vertices.min(corners),
        Arm::Near | Arm::Split => corners,
    };
    let last = if arm == Arm::Near { corners } else { 0 };
    4 * (table + source + last + corners) as u64
}
fn hash(v: &V) -> usize {
    let mut h = 0x9e37_79b9_7f4a_7c15u64;
    for &w in v {
        h = (h ^ u64::from(w)).wrapping_mul(0xff51_afd7_ed55_8ccd);
        h ^= h >> 32;
    }
    h as usize
}
/// `limit`: bytes, as `cost` counts them.
pub fn lay(v: &[V], old: &[u32], arm: Arm, limit: u64) -> Result<Layout, String> {
    if old.iter().any(|&i| i as usize >= v.len()) {
        return Err("an index outside the page".into());
    }
    // Numbers have to stay below the restart index.
    if old.len() >= NONE as usize || v.len() >= NONE as usize {
        return Err("too many vertices".into());
    }
    let need = cost(v.len(), old.len(), arm);
    if need > limit {
        return Err(format!("needs {need} bytes, {limit} are allowed"));
    }
    // All room at once: growing would hold the old and the new list together.
    let room = match arm {
        Arm::Weld | Arm::Order => v.len().min(old.len()),
        Arm::Near => old.len(),
        Arm::Split => 0,
    };
    let mut source: Vec<u32> = Vec::with_capacity(room);
    let mut index = Vec::with_capacity(old.len());
    match arm {
        Arm::Split => {
            source = old.to_vec();
            index.extend(0..old.len() as u32);
        }
        Arm::Order => {
            let mut to = vec![NONE; v.len()];
            for &i in old {
                let n = &mut to[i as usize];
                if *n == NONE {
                    *n = source.len() as u32;
                    source.push(i);
                }
                index.push(*n);
            }
        }
        Arm::Weld | Arm::Near => {
            let mut table = vec![NONE; slots(v.len())];
            let mask = table.len() - 1;
            let mut last: Vec<u32> = Vec::with_capacity(if arm == Arm::Near { room } else { 0 });
            for (k, &i) in old.iter().enumerate() {
                let mine = &v[i as usize];
                let mut at = hash(mine) & mask;
                // Half of the table is empty at least, so this ends.
                while table[at] != NONE && v[source[table[at] as usize] as usize] != *mine {
                    at = (at + 1) & mask;
                }
                let far = arm == Arm::Near && table[at] != NONE && k - last[table[at] as usize] as usize > NEAR;
                if table[at] == NONE || far {
                    table[at] = source.len() as u32;
                    source.push(i);
                    last.extend((arm == Arm::Near).then_some(0));
                }
                if arm == Arm::Near {
                    last[table[at] as usize] = k as u32;
                }
                index.push(table[at]);
            }
        }
    }
    Ok(Layout { source, index })
}
/// The promise, corner by corner. The number of corners that were compared.
pub fn prove(v: &[V], old: &[u32], new: &Layout) -> Result<usize, String> {
    if old.len() != new.index.len() {
        return Err("another number of corners".into());
    }
    for (k, (&a, &b)) in old.iter().zip(&new.index).enumerate() {
        let was = v.get(a as usize);
        let is = new.source.get(b as usize).and_then(|&s| v.get(s as usize));
        if was.is_none() || was != is {
            return Err(format!("corner {k} differs"));
        }
    }
    Ok(old.len())
}

/// FNV-1a over words, to tell pages apart.
pub fn digest(words: impl IntoIterator<Item = u32>) -> u64 {
    words.into_iter().fold(0xcbf2_9ce4_8422_2325, |h, w| {
        w.to_le_bytes().iter().fold(h, |h, &b| (h ^ u64::from(b)).wrapping_mul(0x100_0000_01b3))
    })
}
pub fn digest_page(v: &[V], ix: &[u32]) -> u64 {
    digest(v.iter().flatten().copied().chain(ix.iter().copied()).chain([v.len() as u32]))
}

/// One line of the plan that the offline tool writes.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Recipe {
    pub page: u64,
    pub arm: Arm,
    pub vertices: u32,
    pub result: u64,
}
pub const HEADER: &str = "SKYLAYOUT1";
pub fn write_plan(list: &[Recipe]) -> String {
    let mut out = format!("{HEADER} {}\n", list.len());
    for r in list {
        out += &format!("{:016x} {} {} {:016x}\n", r.page, r.arm.name(), r.vertices, r.result);
    }
    out
}
pub fn read_plan(text: &str) -> Result<Vec<Recipe>, String> {
    let mut lines = text.lines();
    let count = lines.next().and_then(|l| l.strip_prefix(HEADER)).and_then(|n| n.trim().parse::<usize>().ok());
    let count = count.ok_or("not a plan")?;
    let mut out = vec![];
    for (n, line) in lines.enumerate() {
        let one = |line: &str| -> Option<Recipe> {
            let f: Vec<_> = line.split(' ').collect();
            let &[page, arm, vertices, result] = &f[..] else { return None };
            let hex = |s: &str| (s.len() == 16).then(|| u64::from_str_radix(s, 16).ok()).flatten();
            Some(Recipe { page: hex(page)?, arm: Arm::parse(arm)?, vertices: vertices.parse().ok()?, result: hex(result)? })
        };
        out.push(one(line).ok_or_else(|| format!("line {} is not understood", n + 2))?);
    }
    if out.len() != count {
        return Err(format!("{} lines, {count} announced", out.len()));
    }
    Ok(out)
}
