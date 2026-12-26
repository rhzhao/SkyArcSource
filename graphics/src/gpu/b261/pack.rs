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

// Complete the range check before the first store. Zero shift and a nonempty
// input make layout total. No caller can observe a partially encoded Data.
fn checked_ranges(data: &Data) -> Result<(), &'static str> {
    let mut next = 0usize;
    if data.indices.is_empty() || data.indices.len() > u32::MAX as usize {
        return Err("slim source extent");
    }
    for c in &data.clusters {
        if !(1..=128).contains(&c.count) || (c.first as usize).checked_mul(3) != Some(next) {
            return Err("slim cluster gap or count");
        }
        next = next
            .checked_add(c.count as usize * 3)
            .ok_or("slim source length")?;
        if next > data.indices.len() {
            return Err("slim source overrun");
        }
    }
    if next != data.indices.len() {
        return Err("slim uncovered suffix");
    }
    Ok(())
}

pub(super) fn repack(mut data: Data) -> Result<Source, &'static str> {
    checked_ranges(&data)?;
    let mut words = std::mem::take(&mut data.indices);
    let mut out = 0usize;
    let mut pos = 0usize;
    for c in &mut data.clusters {
        let end = pos + c.count as usize * 3;
        let (tag, base) = layout(&words[pos..end], 0)?;
        c.first = out as u32;
        c.count |= (base | tag) << 8;
        // Read each complete pair or triangle before storing its encoding.
        debug_assert!(out <= pos);
        match tag {
            SHORT => {
                while end - pos >= 2 {
                    let a = words[pos] - base;
                    let b = words[pos + 1] - base;
                    words[out] = a | (b << 16);
                    pos += 2;
                    out += 1;
                }
                if pos < end {
                    words[out] = words[pos] - base;
                    pos += 1;
                    out += 1;
                }
            }
            TRI => {
                while pos < end {
                    let a = words[pos] - base;
                    let b = words[pos + 1] - base;
                    let z = words[pos + 2] - base;
                    words[out] = a | (b << 21);
                    words[out + 1] = (b >> 11) | (z << 10);
                    pos += 3;
                    out += 2;
                }
            }
            _ => {
                words.copy_within(pos..end, out);
                out += end - pos;
                pos = end;
            }
        }
    }
    // Drop spare Vec capacity before building the rule and recovery tables.
    // The allocator may move this allocation. No pointer is retained.
    words.truncate(out);
    
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("pack.before_shrink",crate::gpu::mem261::v(&words),(0,0),(0,0));
let words = words.into_boxed_slice().into_vec();
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("pack.shrunk",crate::gpu::mem261::v(&words),(0,0),(0,0));

    debug_assert_eq!(words.len(), words.capacity());
    Ok(Source {
        clusters: data.clusters,
        words,
    })
}

#[cfg(test)]
mod repack_tests {
    use super::*;

    fn row(v: &[u32], len: u32, data: &mut Data) {
        let first = u32::try_from(data.indices.len() / 3).unwrap();
        data.clusters.push(Cluster {
            first,
            count: len,
            bounds: [first as f32; 4],
            own: [0.; 4],
            parent: [2.; 4],
            error: 0.,
            parent_error: 1e30,
        });
        for _ in 0..len {
            data.indices.extend_from_slice(v)
        }
    }

    #[test]
    fn b261_repack_mixed_alignment_widths_and_gaps() {
        for seed in 0..32 {
            let mut d = Data {
                vertices: vec![],
                indices: vec![],
                clusters: vec![],
            };
            for i in 1..=128 {
                let v = match (seed + i) % 6 {
                    0 => [0, 1, 2],
                    1 => [7, 65539, 7],
                    2 => [4, 65540, 65540],
                    3 => [(1 << 24) - 1, (1 << 24) + 5, (1 << 24) + 2],
                    4 => [42, (1 << 21) + 42, 45],
                    _ => [1 << 24, (1 << 24) + 1, (1 << 24) + 2],
                };
                row(&v, i, &mut d)
            }
            let source = encode(&d).unwrap();
            let packed = repack(d).unwrap();
            assert_eq!(source.words, packed.words);
            assert_eq!(packed.words.len(), packed.words.capacity());
            assert_eq!(
                bytemuck::cast_slice::<_, u8>(&source.clusters),
                bytemuck::cast_slice::<_, u8>(&packed.clusters)
            );
        }
        for fault in 0..5 {
            let mut d = Data {
                vertices: vec![],
                indices: vec![],
                clusters: vec![],
            };
            row(&[1, 2, 3], 17, &mut d);
            row(&[2, 3, 4], 2, &mut d);
            match fault {
                0 => d.clusters[1].first += 1,
                1 => d.clusters[1].count = 0,
                2 => d.clusters[1].count = 129,
                3 => {
                    d.indices.pop();
                }
                _ => d.indices.push(1),
            }
            assert!(encode(&d).is_err());
            let first = d.clusters[0].count;
            let indices = d.indices.clone();
            assert!(checked_ranges(&d).is_err());
            assert_eq!(first, d.clusters[0].count);
            assert_eq!(indices, d.indices);
            assert!(repack(d).is_err());
        }
    }

    #[test]
    fn b261_slim_late_reject_and_exact_capacity() {
        let mut d = Data {
            vertices: vec![],
            indices: vec![],
            clusters: vec![],
        };
        row(&[100, 101, 102], 2, &mut d);
        row(&[200, 201, 202], 1, &mut d);
        d.clusters[1].count = 0;
        assert!(checked_ranges(&d).is_err());
        assert_eq!((d.clusters[0].count, d.indices[0]), (2, 100));
        assert!(repack(d).is_err());
        let mut big = Data {
            vertices: vec![],
            indices: Vec::with_capacity(384000),
            clusters: vec![],
        };
        for _ in 0..1000 {
            row(&[100, 101, 102], 128, &mut big);
        }
        assert_eq!(big.indices.len(), 384000);
        let old = big.indices.capacity();
        let out = repack(big).unwrap();
        assert_eq!((out.words.len(), out.words.capacity()), (192000, 192000));
        eprintln!(
            "B1/R8 late malformed count rejected before mutation, index capacity {old} -> {} words",
            out.words.capacity()
        );
    }
}
