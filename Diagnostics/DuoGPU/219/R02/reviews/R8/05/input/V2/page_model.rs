// Isolated CPU trace model. No production encoder, renderer or device dependency.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Pass {
    Main,
    Mirror,
    Other,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Page {
    pub epoch: u64,
    pub frame: u64,
    pub pass: Pass,
    pub encoder: u64,
    pub page: u32,
    pub generation: u64,
    pub vertex: u64,
    pub index: u64,
    pub width: u8,
    pub count: u32,
    pub layout: u64,
    pub exclusive: bool,
    pub planar_encoded: bool,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Binding {
    pub id: u64,
    pub generation: u64,
    pub offset: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Index {
    pub id: u64,
    pub width: u8,
    pub offset: u64,
    pub count: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Foreign {
    Cover,
    Aircraft,
    Unknown,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Op {
    Begin(Page),
    Pipe(u32),
    Bind(Binding),
    Draw(Index),
    Clobber(Foreign),
    End,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Selection {
    pub main: bool,
    pub mirror: bool,
}
type Result<T> = std::result::Result<T, &'static str>;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Effective {
    pub page: Page,
    pub pipe: u32,
    pub binding: Binding,
    pub index: Index,
}

fn valid(p: Page) -> bool {
    [
        p.epoch,
        p.frame,
        p.encoder,
        p.generation,
        p.vertex,
        p.index,
        p.layout,
    ]
    .iter()
    .all(|&x| x != 0)
        && matches!(p.width, 2 | 4)
        && p.vertex != p.index
        && (p.pass != Pass::Mirror || p.planar_encoded)
}

// Only accepts the original A trace: each nonempty draw has its own adjacent bind.
// Construct everything privately. A validation failure returns no partial trace.
pub fn delayed(input: &[Op], select: Selection) -> Result<Vec<Op>> {
    let mut out = Vec::with_capacity(input.len());
    let (mut page, mut pipe, mut bound, mut pending) = (None, None, None, None);
    let mut stamp = None;
    let mut published = std::collections::BTreeMap::new();
    let mut audited = false;
    for &op in input {
        if pending.is_some() && !matches!(op, Op::Draw(_)) {
            return Err("unpaired original bind");
        }
        match op {
            Op::Begin(p) => {
                if !valid(p) || page.is_some() {
                    return Err("page");
                }
                if *stamp.get_or_insert((p.epoch, p.frame)) != (p.epoch, p.frame) {
                    return Err("mixed frame");
                }
                if p.pass != Pass::Other {
                    let identity = (p.generation, p.vertex, p.index, p.width, p.count, p.layout);
                    if *published.entry(p.page).or_insert(identity) != identity {
                        return Err("same page changed within committed frame");
                    }
                }
                page = Some(p);
                bound = None;
                pipe = None;
                audited = p.exclusive
                    && match p.pass {
                        Pass::Main => select.main,
                        Pass::Mirror => select.mirror,
                        Pass::Other => false,
                    };
            }
            Op::Pipe(id) => {
                if page.is_none() || id == 0 {
                    return Err("pipeline");
                }
                // Even a dry/wet/dry switch with equal strides is a binding boundary.
                pipe = Some(id);
                bound = None;
            }
            Op::Clobber(kind) => {
                if page.is_none() {
                    return Err("outside page");
                }
                bound = None;
                pipe = None;
                if kind == Foreign::Unknown {
                    audited = false
                }
            }
            Op::Bind(v) => {
                let p = page.ok_or("binding outside page")?;
                if v.generation != p.generation
                    || v.id != p.vertex
                    || v.offset != 0
                    || pipe.is_none()
                {
                    return Err("binding drift");
                }
                pending = Some(v);
                continue;
            }
            Op::Draw(i) => {
                let p = page.ok_or("draw outside page")?;
                let v = pending.take().ok_or("missing original bind")?;
                if i.id != p.index
                    || i.width != p.width
                    || i.count == 0
                    || i.count % 3 != 0
                    || i.offset % u64::from(i.width) != 0
                    || (i.offset / u64::from(i.width))
                        .checked_add(i.count)
                        .is_none_or(|end| end > u64::from(p.count))
                {
                    return Err("index drift");
                }
                if !audited || bound != Some(v) {
                    out.push(Op::Bind(v))
                }
                bound = Some(v);
            }
            Op::End => {
                page.take().ok_or("unmatched page end")?;
                bound = None;
                pipe = None;
            }
        }
        out.push(op);
    }
    if page.is_some() || pending.is_some() || stamp.is_none() {
        return Err("incomplete page list");
    }
    Ok(out)
}

// Independent interpreter of the state that reaches each draw. It never infers a
// binding from the current page. A slot-0 write destroys the last known binding.
pub fn effective(ops: &[Op]) -> Result<Vec<Effective>> {
    let (mut page, mut pipe, mut slot) = (None, None, None);
    let mut rows = Vec::new();
    for (at, &op) in ops.iter().enumerate() {
        if matches!(op, Op::Bind(_)) && !matches!(ops.get(at + 1), Some(Op::Draw(_))) {
            return Err("spurious bind");
        }
        match op {
            Op::Begin(p) => {
                if page.replace(p).is_some() {
                    return Err("nested");
                };
                slot = None;
                pipe = None;
            }
            Op::End => {
                page.take().ok_or("end")?;
                slot = None;
                pipe = None;
            }
            Op::Clobber(_) => {
                slot = None;
                pipe = None;
            }
            Op::Pipe(id) => {
                pipe = Some(id);
                slot = None;
            }
            Op::Bind(binding) => slot = Some(binding),
            Op::Draw(index) => rows.push(Effective {
                page: page.ok_or("no page")?,
                pipe: pipe.ok_or("no pipeline")?,
                binding: slot.ok_or("lost slot 0")?,
                index,
            }),
        }
    }
    if page.is_some() {
        return Err("unterminated");
    }
    Ok(rows)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Sample {
    pub z_bits: u32,
    pub hit: u64,
    pub rgba: [u32; 4],
}
pub type Fragments = [Option<Sample>; 4];
pub type History = Vec<Fragments>;

// Explicit per-sample synthetic fragments are supplied externally. Compare the
// entire history, including losing hits and equal-Z later writers. No raster claim.
pub fn history(rows: &[Effective], input: &[Fragments]) -> Result<History> {
    if rows.len() != input.len() {
        return Err("incomplete samples");
    }
    let mut target: Fragments = [None; 4];
    let mut out = Vec::new();
    let mut previous = None;
    for (row, frag) in rows.iter().zip(input) {
        // Synthetic targets are distinct at each pass/encoder boundary.
        let current = (row.page.frame, row.page.pass, row.page.encoder);
        if previous != Some(current) {
            target = [None; 4];
            previous = Some(current)
        }
        if row.index.count == 0 {
            return Err("empty draw");
        }
        for (dest, s) in target.iter_mut().zip(frag) {
            if let Some(x) = s {
                let z = f32::from_bits(x.z_bits);
                if !(0.0..=1.0).contains(&z) || x.hit == 0 {
                    return Err("invalid witness");
                }
                if z >= dest.map_or(0., |old| f32::from_bits(old.z_bits)) {
                    *dest = Some(*x)
                }
            }
        }
        out.push(target);
    }
    Ok(out)
}

pub fn compare(original: &[Op], candidate: &[Op], a: &[Fragments], b: &[Fragments]) -> Result<()> {
    let lhs = effective(original)?;
    let rhs = effective(candidate)?;
    if !original
        .iter()
        .filter(|op| !matches!(op, Op::Bind(_)))
        .eq(candidate.iter().filter(|op| !matches!(op, Op::Bind(_))))
        || lhs != rhs
    {
        return Err("different draw order, index or effective state");
    }
    if history(&lhs, a)? != history(&rhs, b)? || a != b {
        return Err("sample drift");
    }
    Ok(())
}
