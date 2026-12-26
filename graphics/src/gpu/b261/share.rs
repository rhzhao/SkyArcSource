//! Optional exact sharing of the original city vertex stream. Keep the entire
//! DAG prefix, including the vertex numbers used by B6. Every invocation of
//! the original shaders must see the same packed bytes in the same order.
//! No original topology, tile, caster or index range can change.
use super::{Data, FacadeVertex, Mesh};
use crate::world::survey::SurveyVertex;
use bytemuck::Pod;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Memory {
    pub(super) leaf: bool,
    pub(super) share: bool,
}
impl Memory {
    pub(super) fn parse(s: &str) -> Option<Self> {
        let (leaf, share) = match s {
            "" | "0" => (false, false),
            "leaf" => (true, false),
            "share" => (false, true),
            "both" => (true, true),
            _ => return None,
        };
        Some(Self { leaf, share })
    }
}

const EMPTY: u32 = u32::MAX;

// This integer mixing only selects a bucket. All hits, including any
// collisions, require equality of all 24 or 28 bytes.
#[inline(always)]
fn bucket(b: &[u8], mask: usize) -> usize {
    let word = |i: usize| u64::from_ne_bytes(b[i..i + 8].try_into().unwrap());
    let x = word(0).wrapping_mul(0x9e3779b97f4a7c15)
        ^ word(8).wrapping_mul(0xd6e8feb86659fd93)
        ^ word(16).wrapping_mul(0xa0761d6478bd642f);
    let x = if b.len() == 28 {
        x ^ word(20).rotate_left(17)
    } else {
        x
    };
    let x = (x ^ (x >> 31)).wrapping_mul(0x94d049bb133111eb);
    ((x ^ (x >> 32)) as usize) & mask
}

#[inline]
fn locate(slots: &[u32], vertices: &[u8], key: &[u8]) -> usize {
    let mask = slots.len() - 1;
    let mut i = bucket(key, mask);
    loop {
        let slot = slots[i];
        if slot == EMPTY {
            return i;
        }
        let p = slot as usize * key.len();
        if &vertices[p..p + key.len()] == key {
            return i;
        }
        i = (i + 1) & mask;
    }
}

fn remap<P: Pod>(
    data: &mut Data,
    mesh: &Mesh,
    max: u64,
    encode: fn(&crate::world::Vertex) -> P,
) -> Result<Vec<u32>, String> {
    let stride = size_of::<P>();
    let n = data.vertices.len() / stride;
    if !matches!(stride, 24 | 28)
        || data.vertices.len() % stride != 0
        || n == 0
        || n >= EMPTY as usize
        || data.vertices.len() as u64 > max
        || mesh.indices.len() as u64 * 4 > max
        || mesh.vertices.is_empty()
        || mesh.indices.is_empty()
        || mesh
            .indices
            .iter()
            .any(|&i| i as usize >= mesh.vertices.len())
    {
        return Err("invalid original or DAG vertex/index stream".into());
    }
    // Load <= 2/3. At most n distinct records are inserted. Do not keep
    // per-vertex keys or allocate a second copy of the packed DAG.
    let mut slots = vec![EMPTY; (n + n.div_ceil(2)).next_power_of_two()];
    for (id, key) in data.vertices.chunks_exact(stride).enumerate() {
        let slot = locate(&slots, &data.vertices, key);
        if slots[slot] == EMPTY {
            slots[slot] = id as u32
        }
    }
    let mut tail = 0usize;
    let mut mapping = Vec::with_capacity(mesh.vertices.len());
    for v in &mesh.vertices {
        let p = encode(v);
        let id = slots[locate(&slots, &data.vertices, bytemuck::bytes_of(&p))];
        tail += usize::from(id == EMPTY);
        mapping.push(id);
    }
    drop(slots);
    let total = n.checked_add(tail).ok_or("too many shared vertices")?;
    if total >= EMPTY as usize || total as u64 * stride as u64 > max {
        return Err("shared vertex stream exceeds device limits".into());
    }
    // Unmatched originals include the boats and water outside the static
    // replacement. Append each once at full packed precision.
    data.vertices
        .try_reserve_exact(tail * stride)
        .map_err(|e| e.to_string())?;
    for (v, id) in mesh.vertices.iter().zip(&mut mapping) {
        if *id == EMPTY {
            *id = (data.vertices.len() / stride) as u32;
            data.vertices
                .extend_from_slice(bytemuck::bytes_of(&encode(v)));
        }
    }
    debug_assert_eq!(data.vertices.len(), total * stride);
    Ok(mesh.indices.iter().map(|&i| mapping[i as usize]).collect())
}

pub(super) fn original(
    data: &mut Data,
    mesh: &Mesh,
    survey: bool,
    max: u64,
) -> Result<Vec<u32>, String> {
    if survey {
        remap(data, mesh, max, SurveyVertex::quantize)
    } else {
        remap(data, mesh, max, FacadeVertex::encode)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::Vertex;
    #[test]
    fn b261_share_equal_records_tail_and_failures() {
        let a = Vertex {
            p: [1., 2., 3.],
            n: [0., 1., 0.],
            paint: [1., 2., 3., 7.],
            part: 3.5,
        };
        let mut b = a;
        b.paint[3] = 8.;
        let mut c = b;
        c.part = 7.;
        let mut m = Mesh::default();
        m.vertices = vec![a, b, c, a];
        m.indices = vec![3, 0, 1, 1, 2, 3];
        let mut data = Data {
            vertices: bytemuck::bytes_of(&SurveyVertex::quantize(&a)).to_vec(),
            indices: vec![0; 3],
            clusters: vec![],
        };
        assert!(original(&mut data, &m, true, 83).is_err());
        assert_eq!(data.vertices.len(), 28);
        let map = original(&mut data, &m, true, 84).unwrap();
        assert_eq!(map, vec![0, 0, 1, 1, 2, 0]);
        assert_eq!(data.vertices.len(), 84);
        for (&src, &dst) in m.indices.iter().zip(&map) {
            let p = dst as usize * 28;
            assert_eq!(
                &data.vertices[p..p + 28],
                bytemuck::bytes_of(&SurveyVertex::quantize(&m.vertices[src as usize]))
            );
        }
        m.indices[0] = 4;
        assert!(original(&mut data, &m, true, 200).is_err());
        assert!(Memory::parse("unknown").is_none());
    }
}
