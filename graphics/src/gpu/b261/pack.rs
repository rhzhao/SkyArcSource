//! Immutable source indices for the optional GPU compactor. Original page
//! indices, all draw arguments and the compacted output stay u32. For each
//! cluster, store a word address and an aligned vertex origin. Narrow ranges
//! use two 16-bit indices per word. Wider triangles use three 21-bit offsets
//! per two words. Any other cluster retains all three u32 words.
use super::{Cluster, Data};
pub(super) struct Source {
    pub(super) clusters: Vec<Cluster>,
    pub(super) words: Vec<u32>,
}
const SHORT: u32 = 1;
const TRI: u32 = 2;
// Shared width rule for the sizing pass and the encoder. Shifting can cross
// the four-vertex alignment or exceed the representable 24-bit origin.
#[inline]
fn layout(v: &[u32], shift: u32) -> Result<(u32, u32), &'static str> {
    let (mut lo, mut hi) = (u32::MAX, 0);
    for &id in v {
        lo = lo.min(id);
        hi = hi.max(id);
    }
    let hi = hi.checked_add(shift).ok_or("packed shift overflow")?;
    let base = lo.checked_add(shift).ok_or("packed origin overflow")? & !3;
    Ok(if base >= 1 << 24 || hi - base >= 1 << 21 {
        (0, 0)
    } else if hi - base < 1 << 16 {
        (SHORT, base)
    } else {
        (TRI, base)
    })
}

// Only called at the storage boundary after structural validation.
pub(super) fn bytes(data: &Data, shift: u32) -> Option<u64> {
    let mut words = 0;
    let mut next = 0;
    for c in &data.clusters {
        if !(1..=128).contains(&c.count) || 3 * c.first as usize != next {
            return None;
        }
        let n = 3 * c.count as usize;
        let (tag, _) = layout(data.indices.get(next..next + n)?, shift).ok()?;
        words += match tag {
            SHORT => n.div_ceil(2),
            TRI => c.count as usize * 2,
            _ => n,
        } as u64;
        next += n;
    }
    (next == data.indices.len()).then_some(4 * words)
}

pub(super) fn encode(data: &Data) -> Result<Source, &'static str> {
    let mut out = Source {
        clusters: Vec::with_capacity(data.clusters.len()),
        words: Vec::with_capacity(data.indices.len() * 2 / 3),
    };
    let mut next = 0usize;
    for c in &data.clusters {
        if !(1..=128).contains(&c.count) || 3 * c.first as usize != next {
            return Err("source cluster range");
        }
        let n = c.count as usize * 3;
        let v = data.indices.get(next..next + n).ok_or("source overrun")?;
        next += n;
        let (tag,base)=layout(v,0)?;
        let first = u32::try_from(out.words.len()).map_err(|_| "packed address overflow")?;
        let count = ((base | tag) << 8) | c.count;
        out.clusters.push(Cluster { first, count, ..*c });
        match tag {
            SHORT => {
                for p in v.chunks_exact(2) {
                    out.words.push((p[0] - base) | ((p[1] - base) << 16));
                }
                if n % 2 != 0 {
                    out.words.push(v[n - 1] - base)
                }
            }
            TRI => {
                for t in v.chunks_exact(3) {
                    let (a, b, c) = (t[0] - base, t[1] - base, t[2] - base);
                    out.words.push(a | (b << 21));
                    out.words.push((b >> 11) | (c << 10));
                }
            }
            _ => out.words.extend_from_slice(v),
        }
    }
    if next != data.indices.len() || out.words.is_empty() {
        return Err("incomplete packed stream");
    }
    Ok(out)
}
impl Source {
    // Only the ignored malformed-input GPU test bypasses the host validator.
    // A poisoned stream has zero triangles in a nonempty cluster allocation,
    // so the kernel can explicitly report a fault. Publication rejects it.
    pub(super) fn poison(data: &Data) -> Self {
        let mut clusters = data.clusters.clone();
        for c in &mut clusters {
            c.first = u32::MAX;
            c.count = 0
        }
        Self {
            clusters,
            words: vec![0],
        }
    }
}
#[cfg(test)]
pub(super) fn check(data: &Data, source: &Source) -> [u64; 3] {
    assert_eq!(data.clusters.len(), source.clusters.len());
    let mut kinds = [0u64; 3];
    let mut end = 0;
    for (old, c) in data.clusters.iter().zip(&source.clusters) {
        let tag = (c.count >> 8) & 3;
        let base = (c.count >> 8) & !3;
        let start = c.first as usize;
        let n = 3 * (c.count & 255) as usize;
        assert_eq!(start, end);
        assert_eq!(n, old.count as usize * 3);
        assert_eq!(
            (&old.bounds, &old.own, &old.parent),
            (&c.bounds, &c.own, &c.parent)
        );
        kinds[tag as usize] += n as u64;
        let v = &source.words[start..];
        let expected = &data.indices[old.first as usize * 3..][..n];
        for (j, &index) in expected.iter().enumerate() {
            let decoded = match tag {
                SHORT => base + ((v[j / 2] >> (16 * (j & 1))) & 65535),
                TRI => {
                    let a = v[(j / 3) * 2];
                    let b = v[(j / 3) * 2 + 1];
                    base + match j % 3 {
                        0 => a & 0x1fffff,
                        1 => (a >> 21) | ((b & 1023) << 11),
                        _ => b >> 10,
                    }
                }
                _ => v[j],
            };
            assert_eq!(decoded, index)
        }
        end = start
            + match tag {
                SHORT => n.div_ceil(2),
                TRI => 2 * n / 3,
                _ => n,
            };
    }
    assert_eq!(end, source.words.len());
    kinds
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn b261_packed_boundaries() {
        let mut data = Data {
            vertices: vec![],
            indices: vec![],
            clusters: vec![],
        };
        for n in 1..=128 {
            for (base, width) in [
                (0, 65535),
                (4, 65536),
                (4000000, (1 << 21) - 1),
                (0, 1 << 21),
                ((1 << 24) - 4, 1 << 14),
                (1 << 24, 1),
                (u32::MAX - 8, 6),
            ] {
                let first = data.indices.len() as u32 / 3;
                data.clusters.push(Cluster {
                    bounds: [0.; 4],
                    own: [0.; 4],
                    parent: [0.; 4],
                    error: 0.,
                    parent_error: 1e30,
                    first,
                    count: n,
                });
                for i in 0..n {
                    data.indices
                        .extend([base, base + width, base + i % (width + 1)])
                }
            }
        }
        let source = encode(&data).unwrap();
        assert!(check(&data, &source).iter().all(|&n| n > 0));
        data.indices.pop();
        assert!(encode(&data).is_err());
        data.clusters[3].first = u32::MAX;
        assert!(encode(&data).is_err());
    }
}
