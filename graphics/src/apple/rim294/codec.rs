//! Fixed-width little-endian words. Preserve f32 bits exactly, never persist
//! Rust Vec/Range layouts. The parent validates the page and payload fingerprints.
//! Decoding checks layout and bounds before making the index buffer public.
use super::*;

const MAGIC: &[u8; 8] = b"RIM294\0\x02";

fn layout(m: &Mesh) -> Result<[u32; 6], String> {
    if !valid_page(m) || m.scenery.is_empty() {
        return Err("rim294 invalid mixed page".into());
    }
    Ok([
        u32::try_from(m.vertices.len()).map_err(|_| "rim294 too many vertices")?,
        m.indices.len() as u32,
        m.casters.start,
        m.casters.end,
        u32::from(m.atlas.ok_or("rim294 missing atlas")?),
        m.scenery.len() as u32,
    ])
}

fn stamp(t: &Tile) -> [u32; 9] {
    [
        t.id as u32,
        ((t.id as u64) >> 32) as u32,
        t.center.x.to_bits(),
        t.center.y.to_bits(),
        t.center.z.to_bits(),
        t.radius.to_bits(),
        t.reach.to_bits(),
        t.far.start,
        t.far.end,
    ]
}

// All counts are u32 and Apple targets are 64-bit. Each tile has a stamp,
// one gate and one start offset. One final offset ends the last piece list.
fn body_size(tiles: usize, counts: [u32; 4]) -> usize {
    let [pieces, ordinary, extra, packed] = counts.map(|v| v as usize);
    4 * (tiles * (9 + 4 + 1) + 1 + pieces * 3 + (ordinary + extra) * 8 + packed)
}

#[cfg(all(feature = "a1-bake", target_os = "macos"))]
pub(super) fn encode(
    m: &Mesh,
    schedule: &Schedule,
    packed: &[u32],
    clip: &ClipList,
) -> Result<Vec<u8>, String> {
    let header = layout(m)?;
    let counts = [
        schedule.pieces.len(),
        clip.ordinary.len(),
        clip.extra.len(),
        packed.len(),
    ];
    if counts.iter().any(|&n| n > u32::MAX as usize)
        || schedule.gates.len() != m.scenery.len()
        || schedule.offsets.len() != m.scenery.len() + 1
    {
        return Err("rim294 inconsistent schedule".into());
    }
    let counts = counts.map(|n| n as u32);
    let mut out = Vec::new();
    out.try_reserve_exact(
        MAGIC.len() + 4 * (header.len() + counts.len()) + body_size(m.scenery.len(), counts),
    )
    .map_err(|_| "rim294 allocation failed")?;
    out.extend_from_slice(MAGIC);
    let mut put = |words: &[u32]| out.extend_from_slice(bytemuck::cast_slice(words));
    put(&header);
    put(&counts);
    for t in &m.scenery {
        put(&stamp(t));
    }
    for g in &schedule.gates {
        put(&[g.c.x, g.c.y, g.c.z, g.r2].map(f32::to_bits));
    }
    for &i in &schedule.offsets {
        put(&[i as u32]);
    }
    for p in &schedule.pieces {
        put(&[p.id as u32, p.ix.start, p.ix.end]);
    }
    for b in clip.ordinary.iter().chain(&clip.extra) {
        put(&[b.ix.start, b.ix.end]);
        put(&b.center.to_array().map(f32::to_bits));
        put(&b.half.to_array().map(f32::to_bits));
    }
    put(packed);
    Ok(out)
}

// The payload may begin at any byte boundary inside the enclosing package.
struct Reader<'a>(&'a [u8]);
impl Reader<'_> {
    fn words<const N: usize>(&mut self) -> Result<[u32; N], String> {
        let (chunk, tail) = self
            .0
            .split_at_checked(N * 4)
            .ok_or("rim294 truncated data")?;
        self.0 = tail;
        Ok(std::array::from_fn(|i| {
            bytemuck::pod_read_unaligned(&chunk[i * 4..i * 4 + 4])
        }))
    }

    fn blocks(&mut self, count: usize, extent: u32) -> Result<Vec<ClipBlock>, String> {
        let mut blocks = reserved(count)?;
        let mut last = 0;
        for _ in 0..count {
            let [start, end] = self.words::<2>()?;
            let center = Vec3::from_array(self.words::<3>()?.map(f32::from_bits));
            let half = Vec3::from_array(self.words::<3>()?.map(f32::from_bits));
            if start < last
                || start >= end
                || end > extent
                || start % 3 != 0
                || end % 3 != 0
                || (end - start) as usize > CLIP_INDICES
                || !finite(center)
                || !finite(half)
                || half.min_element() < 0.
            {
                return Err("rim294 invalid clip block".into());
            }
            blocks.push(ClipBlock {
                ix: start..end,
                center,
                half,
            });
            last = end;
        }
        Ok(blocks)
    }
}

fn reserved<T>(count: usize) -> Result<Vec<T>, String> {
    let mut v = Vec::new();
    v.try_reserve_exact(count)
        .map_err(|_| "rim294 allocation failed")?;
    Ok(v)
}

pub(super) fn decode<'a>(
    m: &Mesh,
    data: &'a [u8],
) -> Result<(Schedule, ClipList, &'a [u8]), String> {
    let mut r = Reader(data.strip_prefix(MAGIC).ok_or("rim294 version mismatch")?);
    let tiles = m.scenery.len();
    if r.words::<6>()? != layout(m)? {
        return Err("rim294 page layout mismatch".into());
    }
    let counts = r.words::<4>()?;
    let [pieces_len, ordinary_len, extra_len, packed] = counts.map(|v| v as usize);
    let eligible = |t: &Tile| t.reach == SHORT && bounded(t, m);
    let ordinary_max: usize = m
        .scenery
        .iter()
        .filter(|t| eligible(t))
        .map(|t| t.far.len().div_ceil(CLIP_INDICES))
        .sum();
    if r.0.len() != body_size(tiles, counts)
        || packed == 0
        || packed > m.indices.len()
        || packed % 3 != 0
        || pieces_len == 0
        || pieces_len > packed / 3
        || ordinary_len > ordinary_max
        || extra_len != packed.div_ceil(CLIP_INDICES)
    {
        return Err("rim294 inconsistent extents".into());
    }
    for t in &m.scenery {
        if r.words::<9>()? != stamp(t) {
            return Err("rim294 tile mismatch".into());
        }
    }
    let mut gates = reserved(tiles)?;
    for _ in 0..tiles {
        let [x, y, z, r2] = r.words::<4>()?.map(f32::from_bits);
        let c = Vec3::new(x, y, z);
        if !finite(c) || !(0.0..=5000.0 * 5000.0).contains(&r2) {
            return Err("rim294 invalid gate".into());
        }
        gates.push(Gate { c, r2 });
    }
    let mut offsets = reserved(tiles + 1)?;
    let mut last = 0;
    for i in 0..=tiles {
        let current = r.words::<1>()?[0] as usize;
        if current < last
            || current > pieces_len
            || (i == 0 && current != 0)
            || (i == tiles && current != pieces_len)
            || (i > 0 && current > last && !eligible(&m.scenery[i - 1]))
        {
            return Err("rim294 invalid tile offsets".into());
        }
        offsets.push(current);
        last = current;
    }
    let mut pieces = reserved(pieces_len)?;
    let mut cursor = 0;
    for (t, pair) in m.scenery.iter().zip(offsets.windows(2)) {
        let first = cursor;
        for _ in pair[0]..pair[1] {
            let [id, start, end] = r.words::<3>()?;
            let id = id as usize;
            let g = gates.get(id & !PAIRED).ok_or("rim294 unknown gate")?;
            if id & PAIRED != 0 && (end <= start || (end - start) % 6 != 0) {
                return Err("rim294 partial pair span".into());
            }
            if start != cursor
                || end <= start
                || end as usize > packed
                || end % 3 != 0
                || SHORT + t.radius + t.center.distance(g.c) + 0.1 >= g.r2.sqrt()
            {
                return Err("rim294 invalid packed piece".into());
            }
            pieces.push(Piece {
                id,
                ix: start..end,
                paired: 0..0,
            });
            cursor = end;
        }
        if (cursor - first) as usize > t.far.len() {
            return Err("rim294 piece span exceeds tile".into());
        }
    }
    if cursor as usize != packed {
        return Err("rim294 uncovered indices".into());
    }
    let ordinary = r.blocks(ordinary_len, m.indices.len() as u32)?;
    let extra = r.blocks(extra_len, packed as u32)?;
    // Chunks with animated/mixed corners are absent only from ordinary.
    let mut candidates = m.scenery.iter().filter(|t| eligible(t)).peekable();
    for b in &ordinary {
        while candidates.peek().is_some_and(|t| t.far.end <= b.ix.start) {
            candidates.next();
        }
        let t = candidates.peek().ok_or("rim294 missing source tile")?;
        if b.ix.start < t.far.start
            || (b.ix.start - t.far.start) as usize % CLIP_INDICES != 0
            || b.ix.len() != CLIP_INDICES.min((t.far.end - b.ix.start) as usize)
        {
            return Err("rim294 source clip extent".into());
        }
    }
    if extra.iter().enumerate().any(|(i, b)| {
        b.ix.start as usize != i * CLIP_INDICES
            || b.ix.end as usize != packed.min((i + 1) * CLIP_INDICES)
    }) || r.0.len() != packed * 4
        || r.0.chunks_exact(4).any(|word| {
            let id = bytemuck::pod_read_unaligned::<u32>(word) as usize;
            !m.vertices.get(id).is_some_and(|v| v.part == 3.5)
        })
    {
        return Err("rim294 invalid packed indices or clips".into());
    }
    Ok((
        Schedule {
            pieces,
            offsets,
            gates,
        },
        ClipList { ordinary, extra },
        r.0,
    ))
}
