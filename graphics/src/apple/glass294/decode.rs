//! Little-endian sections of a validated 22-page K14 snapshot. Decode from
//! bytes without assuming the surrounding package aligns any section.
use super::{FacadeVertex, Tile, MAGIC, MAX_VERTICES, OWNERS, REACH};
use glam::Vec3;
use std::mem::size_of;
const STRIDE: usize = size_of::<FacadeVertex>();
const _: () = assert!(STRIDE == 24);

pub(super) struct Support<'a> {
    pub v: &'a [u8],
    pub i: &'a [u8],
    pub spans: Vec<Tile>,
}
pub(super) struct Decoded<'a> {
    pub masks: Vec<(usize, &'a [u8])>,
    pub v: &'a [u8],
    pub target: Vec<Tile>,
    pub exterior: Vec<Tile>,
    pub trim: Support<'a>,
    pub neighbors: Support<'a>,
}
impl<'a> Decoded<'a> {
    pub(super) fn read(bytes: &'a [u8]) -> Result<Self, String> {
        let mut r = Reader(bytes);
        if r.take(MAGIC.len())? != MAGIC {
            return Err("A3T version mismatch".into());
        }
        let mut masks = Vec::new();
        for owner in OWNERS {
            let vertices = r.word()? as usize;
            if vertices == 0 {
                return Err("A3T empty K14 batch".into());
            }
            let begin = r.0;
            let words = r.word()? as usize;
            if words == 0 {
                continue;
            }
            let first = r.word()? as usize;
            let data = r.take(words * 4)?;
            let last = u32::from_le_bytes(data[data.len() - 4..].try_into().unwrap());
            if last == 0 || (first + words) * 32 - last.leading_zeros() as usize > vertices {
                return Err("A3T mask outside K14 batch".into());
            }
            masks.push((owner, &begin[..8 + words * 4]));
        }
        if masks.is_empty() {
            return Err("A3T missing K14 masks".into());
        }
        let v = r.array(STRIDE)?;
        let target = r.spans(0)?;
        let exterior = r.spans(end(&target))?;
        if target.is_empty()
            || target.iter().any(|t| t.reach != REACH || t.far.is_empty())
            || exterior
                .iter()
                .any(|t| t.reach == REACH || t.far.is_empty())
            || end(&target).max(end(&exterior)) as usize != v.len() / STRIDE
        {
            return Err("A3T invalid pane ranges".into());
        }
        let trim = r.support()?;
        let neighbors = r.support()?;
        if trim.spans.len() != target.len()
            || target.iter().zip(&trim.spans).any(|(a, b)| {
                a.center != b.center || a.radius != b.radius || a.reach != b.reach || a.id != b.id
            })
        {
            return Err("A3T mismatched pane and trim bounds".into());
        }
        if !r.0.is_empty() {
            return Err("A3T trailing bytes".into());
        }
        Ok(Self {
            masks,
            v,
            target,
            exterior,
            trim,
            neighbors,
        })
    }
}

fn end(ts: &[Tile]) -> u32 {
    ts.last().map_or(0, |t| t.far.end)
}

struct Reader<'a>(&'a [u8]);
impl<'a> Reader<'a> {
    fn take(&mut self, n: usize) -> Result<&'a [u8], String> {
        let (data, tail) = self.0.split_at_checked(n).ok_or("A3T truncated payload")?;
        self.0 = tail;
        Ok(data)
    }
    fn word(&mut self) -> Result<u32, String> {
        Ok(u32::from_le_bytes(self.take(4)?.try_into().unwrap()))
    }
    fn array(&mut self, stride: usize) -> Result<&'a [u8], String> {
        let count = self.word()? as usize;
        if count > MAX_VERTICES {
            return Err("A3T section exceeds geometry budget".into());
        }
        self.take(count * stride)
    }
    fn spans(&mut self, mut start: u32) -> Result<Vec<Tile>, String> {
        self.array(32)?
            .chunks_exact(32)
            .map(|row| {
                let [x, y, z, radius, reach, id, first, last] =
                    bytemuck::pod_read_unaligned::<[u32; 8]>(row);
                let [x, y, z, radius, reach] = [x, y, z, radius, reach].map(f32::from_bits);
                let center = Vec3::new(x, y, z);
                if !center.is_finite()
                    || !radius.is_finite()
                    || radius <= 0.
                    || !(reach > 0.)
                    || first != start
                    || last < first
                    || last % 3 != 0
                {
                    return Err("A3T invalid source sphere or triangle range".into());
                }
                start = last;
                Ok(Tile {
                    center,
                    radius,
                    reach,
                    id: id as usize,
                    far: first..last,
                })
            })
            .collect()
    }
    fn support(&mut self) -> Result<Support<'a>, String> {
        let v = self.array(STRIDE)?;
        let i = self.array(4)?;
        let spans = self.spans(0)?;
        if end(&spans) as usize != i.len() / 4
            || i.is_empty() != v.is_empty()
            || i.chunks_exact(4)
                .any(|b| u32::from_le_bytes(b.try_into().unwrap()) as usize >= v.len() / STRIDE)
        {
            return Err("A3T invalid support indices".into());
        }
        Ok(Support { v, i, spans })
    }
}
