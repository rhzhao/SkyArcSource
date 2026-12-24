// GE02 • Independent Rust sketch, std only. No Metal calls, no entry point.
// One plan per immutable, already clustered city page. Never mutate the mesh.
use std::{convert::TryFrom, mem::size_of, ops::Range};

#[derive(Debug, Clone, Copy)]
pub enum Error {
    InvalidMesh, InvalidRun, BadTarget, Overflow, OutOfMemory, Inconsistent,
}
type Result<T> = std::result::Result<T, Error>;

#[derive(Clone, Copy)]
pub struct Limits {
    // Pass 65534 until the backend's list-index 0xffff semantics are confirmed.
    pub max_local: u16,
    pub min_triangles: u32,
    pub max_blocks: usize,
    pub min_net_bytes: usize,
}

#[derive(Debug, Clone, Copy, Eq, PartialEq)]
pub enum Width { U16, U32 }
impl Width {
    fn bytes(self) -> usize {
        match self { Self::U16 => 2, Self::U32 => 4 }
    }
}

#[derive(Debug)]
struct Block {
    first: u32, end: u32, // original index units, [first,end)
    offset: usize,        // byte offset of first in the single mixed buffer
    base: i32, width: Width,
}
#[derive(Debug)]
pub struct Layout {
    len: u32, bytes: usize, blocks: Vec<Block>, narrow: u32,
}
pub struct Prepared<'a> {
    source: &'a [u32],
    layout: Layout,
}
#[derive(Debug, Clone, Copy)]
pub struct Draw {
    pub first: u32, // diagnostics only; never a hardware RT primitive id
    pub count: u32, pub byte_offset: usize, pub base_vertex: i32, pub width: Width,
}

fn align4(n: usize) -> Result<usize> {
    Ok(n.checked_add(3).ok_or(Error::Overflow)? & !3usize)
}

fn check_range(r: &Range<u32>, len: u32) -> Result<()> {
    if r.start > r.end || r.end > len || r.start % 3 != 0 || r.end % 3 != 0 {
        return Err(Error::InvalidRun);
    }
    Ok(())
}

// Call BEFORE range-dependent CPU consumers, including MirrorFlags, for validation.
// supply every scenery.far and the caster interval in original units.
pub fn validate(
    src: &[u32], vertices: usize, ranges: impl IntoIterator<Item = Range<u32>>,
) -> Result<()> {
    let len = u32::try_from(src.len()).map_err(|_| Error::Overflow)?;
    if len % 3 != 0 || src.iter().any(|&i| i as usize >= vertices) {
        return Err(Error::InvalidMesh);
    }
    for r in ranges { check_range(&r, len)?; }
    Ok(())
}

// Ok(None) retains the original page; do not cast an invalid mesh to u16.
// Input slices and validation must refer to the same immutable page revision.
pub fn prepare<'a>(
    src: &'a [u32], vertices: usize, lim: Limits,
) -> Result<Option<Prepared<'a>>> {
    validate(src, vertices, std::iter::empty())?;
    if vertices <= 65536 || src.is_empty() || vertices > i32::MAX as usize {
        return Ok(None);
    }
    let old = src.len().checked_mul(4).ok_or(Error::Overflow)?;
    let mut blocks: Vec<Block> = Vec::new();
    let mut first = 0usize;
    let mut narrow = 0u32;
    while first < src.len() {
        let mut end = first;
        let (mut lo, mut hi) = (u32::MAX, 0u32);
        while end < src.len() {
            let (a, b, c) = (src[end], src[end+1], src[end+2]);
            let l = lo.min(a).min(b).min(c);
            let h = hi.max(a).max(b).max(c);
            if h - l > u32::from(lim.max_local) { break; }
            (lo, hi) = (l, h);
            end += 3;
        }
        // A single wide triangle makes no progress in the inner loop.
        let local = end > first && (end - first) / 3 >= lim.min_triangles as usize;
        if end == first { end += 3; }
        let (width, base) = if local {
            narrow += (end - first) as u32;
            (Width::U16, lo as i32)
        } else {
            (Width::U32, 0)
        };
        if width == Width::U32 {
            if let Some(last) = blocks.last_mut() {
                if last.width == Width::U32 {
                    last.end = end as u32;
                    first = end;
                    continue;
                }
            }
        }
        if blocks.len() >= lim.max_blocks { return Ok(None); }
        blocks.try_reserve(1).map_err(|_| Error::OutOfMemory)?;
        blocks.push(Block { first: first as u32, end: end as u32, offset: 0, base, width });
        first = end;
    }
    if narrow == 0 { return Ok(None); }
    let mut bytes = 0usize;
    for b in &mut blocks {
        b.offset = bytes;
        let payload = (b.end - b.first) as usize * b.width.bytes(); // bounded by old
        bytes = align4(bytes.checked_add(payload).ok_or(Error::Overflow)?)?;
    }
    let meta = blocks.capacity().checked_mul(size_of::<Block>()).ok_or(Error::Overflow)?;
    let billed = bytes.checked_add(meta).and_then(|n| n.checked_add(size_of::<Layout>()))
        .ok_or(Error::Overflow)?;
    if billed >= old || old - billed < lim.min_net_bytes { return Ok(None); }
    let layout = Layout { len: src.len() as u32, bytes, blocks, narrow };
    Ok(Some(Prepared { source: src, layout }))
}

impl Prepared<'_> {
    pub fn plan(&self) -> &Layout { &self.layout }

    // Exclusive initialized byte slice of the NEW allocation, no GPU readers.
    // On error discard the entire unpublished allocation. Little-endian indices.
    pub fn encode(self, dst: &mut [u8]) -> Result<Layout> {
        if dst.len() != self.layout.bytes { return Err(Error::BadTarget); }
        for b in &self.layout.blocks {
            let mut p = b.offset;
            for &index in &self.source[b.first as usize..b.end as usize] {
                match b.width {
                    Width::U16 => {
                        let delta = index.checked_sub(b.base as u32).ok_or(Error::Inconsistent)?;
                        let v = u16::try_from(delta).map_err(|_| Error::Inconsistent)?;
                        dst[p..p+2].copy_from_slice(&v.to_le_bytes());
                        p += 2;
                    }
                    Width::U32 => {
                        dst[p..p+4].copy_from_slice(&index.to_le_bytes());
                        p += 4;
                    }
                }
            }
            dst[p..align4(p)?].fill(0);
        }
        Ok(self.layout)
    }
}

impl Layout {
    pub fn bytes(&self) -> usize { self.bytes }
    pub fn blocks(&self) -> usize { self.blocks.len() }
    pub fn narrow_indices(&self) -> u32 { self.narrow }

    // Exactly one invocation per ORIGINAL run, inside its existing PSO/clip state.
    // Encoder must support 2-byte offsets for U16 subranges, 4 for U32, and
    // signed baseVertex with instanceCount=1, baseInstance=0, vertex slot 0 at 0.
    pub fn visit(&self, run: Range<u32>, mut emit: impl FnMut(Draw)) -> Result<()> {
        check_range(&run, self.len)?;
        if run.is_empty() { return Ok(()); }
        let start = self.blocks.partition_point(|b| b.end <= run.start);
        for b in &self.blocks[start..] {
            if b.first >= run.end { break; }
            let first = b.first.max(run.start);
            let end = b.end.min(run.end);
            emit(Draw {
                first, count: end - first,
                byte_offset: b.offset + (first - b.first) as usize * b.width.bytes(),
                base_vertex: b.base, width: b.width,
            });
        }
        Ok(())
    }

    // Offline diagnostic for a recorded pass. Count repeated draws repeatedly.
    // Use separate accumulators per pass and frame, never a union of ranges.
    pub fn impact(&self, run: Range<u32>) -> Result<Impact> {
        let mut x = Impact::default();
        let mut prev = None;
        self.visit(run, |d| {
            let key = (d.width, d.base_vertex);
            if let Some(last) = prev {
                x.extra_draws += 1;
                if last != key { x.internal_key_changes += 1; }
            }
            prev = Some(key);
            if d.width == Width::U16 { x.narrow_indices += u64::from(d.count); }
        })?;
        Ok(x)
    }
}
#[derive(Default, Debug)]
pub struct Impact {
    pub narrow_indices: u64,
    pub extra_draws: u64,
    pub internal_key_changes: u64, // excludes transitions BETWEEN original calls
}

// Optional handoff audit before publication. Compare encoded bytes with the
// original page, without relying on the planner's min/max or the encoder.
impl Layout {
    pub fn audit(&self, src: &[u32], bytes: &[u8]) -> Result<()> {
        if src.len() != self.len as usize || bytes.len() != self.bytes {
            return Err(Error::BadTarget);
        }
        let (mut next, mut pos, mut short) = (0u32, 0usize, 0u32);
        for b in &self.blocks {
            if b.first != next || b.end <= next || b.end > self.len || b.end % 3 != 0
                || b.offset != pos || b.base < 0 || (b.width == Width::U32 && b.base != 0)
            {
                return Err(Error::Inconsistent);
            }
            while next < b.end {
                let read = |k: usize| bytes.get(pos+k).copied().ok_or(Error::Inconsistent);
                let global = match b.width {
                    Width::U16 => {
                        short += 1;
                        b.base as u32 + u32::from(u16::from_le_bytes([read(0)?, read(1)?]))
                    }
                    Width::U32 => u32::from_le_bytes([read(0)?, read(1)?, read(2)?, read(3)?]),
                };
                if global != src[next as usize] { return Err(Error::Inconsistent); }
                next += 1;
                pos += b.width.bytes();
            }
            pos = align4(pos)?;
        }
        if next != self.len || pos != bytes.len() || short != self.narrow {
            return Err(Error::Inconsistent);
        }
        Ok(())
    }
}
