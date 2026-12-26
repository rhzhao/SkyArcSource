//! Immutable GPU cut topology, built after all host validation, repairs,
//! batching and optional packing. The leaf stream is generally NOT a prefix.
//! One receipt per cluster stores its certified source span and the cumulative
//! output cursor before this cluster, even if the cluster is a replacement.
//! Only Leaf(0) advances that cursor. Root(1) is always rejected.
use super::Cluster;
use std::collections::HashMap;

#[repr(C)]
#[derive(Clone, Copy, Debug, bytemuck::Pod, bytemuck::Zeroable)]
pub(super) struct Record {
    pub(super) bounds: [f32; 4],
    pub(super) own: u32,
    pub(super) parent: u32,
    pub(super) first: u32,
    pub(super) count: u32,
}

#[repr(C)]
#[derive(Clone, Copy, Debug, bytemuck::Pod, bytemuck::Zeroable)]
pub(super) struct Receipt {
    pub(super) first: u32,
    pub(super) count: u32,
    pub(super) leaf: u32,
    pub(super) own: u32,
    pub(super) parent: u32,
}

pub(super) struct Plan {
    pub(super) records: Vec<Record>,
    pub(super) receipts: Vec<Receipt>,
    pub(super) rules: Vec<[f32; 5]>,
    pub(super) certified: bool,
}

const _: () = assert!(size_of::<Record>() == 32 && size_of::<Receipt>() == 20);

impl Plan {
    pub(super) fn build(clusters: &[Cluster], words: usize, packed: bool, vertices: u32) -> Self {
        let mut records = Vec::with_capacity(clusters.len());
        let mut receipts = Vec::with_capacity(clusters.len() + 1);
        let mut rules = vec![[0.; 5]; 2];
        let mut ids = HashMap::with_capacity(clusters.len() / 3);
        let mut index = |s: [f32; 4], e: f32| {
            if e == 0. {
                return 0;
            }
            if e == 1e30 || e == f32::INFINITY {
                return 1;
            }
            let rule = [s[0], s[1], s[2], s[3], e];
            *ids.entry(rule.map(f32::to_bits)).or_insert_with(|| {
                let id = rules.len() as u32;
                rules.push(rule);
                id
            })
        };

        let mut certified = vertices > 0 && (1..=262_140).contains(&clusters.len());
        let (mut cursor, mut leaf) = (0u32, 0u32);
        for q in clusters {
            let own = index(q.own, q.error);
            let parent = index(q.parent, q.parent_error);
            // One address space for both kernels. Unpacked offsets in the
            // loader are in triangles, packed offsets are already in words.
            let (first, count) = if packed {
                (q.first, q.count)
            } else {
                (
                    q.first.saturating_mul(3),
                    if q.count <= 128 { q.count } else { 0 },
                )
            };
            let n = count & 255;
            let len = match (count >> 8) & 3 {
                0 if n == count => n * 3,
                1 if packed => (n * 3).div_ceil(2),
                2 if packed => n * 2,
                _ => 0,
            };
            certified &= (count >> 8 & !3) < vertices
                && first == cursor
                && n <= 128
                && len > 0
                && own != 1
                && parent != 0;
            records.push(Record {
                bounds: q.bounds,
                own,
                parent,
                first,
                count,
            });
            receipts.push(Receipt {
                first,
                count,
                leaf,
                own,
                parent,
            });
            // At most 262140 records, each producing <=384 indices. Malformed
            // probes bypass the host validator but still use a bounded low byte.
            cursor += len;
            if own == 0 {
                leaf += n * 3;
            }
        }
        certified &= cursor as usize == words && leaf != 0;
        receipts.push(Receipt {
            first: cursor,
            count: vertices,
            leaf,
            own: 0,
            parent: 1,
        });
        Self {
            records,
            receipts,
            rules,
            certified,
        }
    }
}
